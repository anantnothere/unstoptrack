"""Passwords, sessions, signed tracking identifiers, privacy hashing, rate limiting."""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import get_settings

SESSION_COOKIE = "tt_session"
IMP_COOKIE = "tt_imp"
CSRF_HEADER = "x-tt-csrf"


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt(rounds=12))


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        # constant-ish time to avoid user enumeration
        bcrypt.checkpw(b"x", _DUMMY_HASH)
        return False
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def password_policy_error(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain letters and numbers"
    return None


# ---------------------------------------------------------------- sessions
def create_session_token(user_id: int, role: str, token_version: int) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "tv": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=s.session_hours)).timestamp()),
        "typ": "session",
    }
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_session_token(token: str) -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if data.get("typ") != "session":
        return None
    return data


def create_mfa_token(user_id: int, token_version: int) -> str:
    """Short-lived proof that the password step passed; exchanged for a session with a valid code."""
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "tv": token_version, "typ": "mfa", "iat": int(now.timestamp()),
               "exp": int((now + timedelta(minutes=5)).timestamp())}
    return jwt.encode(payload, get_settings().secret_key, algorithm="HS256")


def decode_mfa_token(token: str) -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == "mfa" else None


def create_impersonation_token(session_id: int, admin_id: int, expires_at: datetime) -> str:
    payload = {"sid": session_id, "aid": admin_id, "typ": "impersonation",
               "iat": int(datetime.now(timezone.utc).timestamp()), "exp": int(expires_at.timestamp())}
    return jwt.encode(payload, get_settings().secret_key, algorithm="HS256")


def decode_impersonation_token(token: str) -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == "impersonation" else None


def new_reset_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# ---------------------------------------------------------------- identifiers
_B32 = "abcdefghijkmnpqrstuvwxyz23456789"  # no ambiguous chars


def random_code(n: int) -> str:
    return "".join(secrets.choice(_B32) for _ in range(n))


def _b36(n: int) -> str:
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while n:
        n, r = divmod(n, 36)
        out = chars[r] + out
    return out or "0"


def _sign(value: str, length: int = 10) -> str:
    mac = hmac.new(get_settings().click_id_secret.encode(), value.encode(), hashlib.sha256).digest()
    return base64.b32encode(mac).decode().lower().rstrip("=")[:length]


def new_click_id() -> str:
    """CLK_<time36>_<random>_<hmac>. The HMAC lets the pixel endpoint reject forged IDs
    before touching the database. It carries no partner/campaign data: those are resolved
    server-side from the stored click."""
    body = f"CLK_{_b36(int(time.time() * 1000))}_{random_code(10)}"
    return f"{body}_{_sign(body)}"


CLICK_ID_RE = re.compile(r"^CLK_[0-9a-z]{6,12}_[a-z2-9]{10}_[a-z2-7]{10}$")


def verify_click_id(click_id: str | None) -> bool:
    if not click_id or not CLICK_ID_RE.match(click_id):
        return False
    body, sig = click_id.rsplit("_", 1)
    return hmac.compare_digest(_sign(body), sig)


def new_referral_code() -> str:
    return random_code(10)


def new_public_code(prefix: str) -> str:
    return f"{prefix}_{_b36(int(time.time() * 1000)).upper()}{random_code(4).upper()}"


# ---------------------------------------------------------------- privacy
def client_ip(request) -> str:
    s = get_settings()
    if s.trust_proxy_headers:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        xr = request.headers.get("x-real-ip")
        if xr:
            return xr.strip()
    return request.client.host if request.client else "0.0.0.0"


def ip_hash(ip: str) -> str:
    return hashlib.sha256((get_settings().ip_hash_salt + "|" + ip).encode()).hexdigest()[:32]


def ip_prefix_hash(ip: str) -> str:
    """Hash of the /24 (IPv4) or /48 (IPv6) network – lets us spot subnet concentration
    without storing raw addresses."""
    try:
        addr = ipaddress.ip_address(ip)
        net = ipaddress.ip_network(f"{ip}/{24 if addr.version == 4 else 48}", strict=False)
        return ip_hash("net:" + str(net))
    except ValueError:
        return ip_hash("net:unknown")


def fingerprint(ua: str, accept_lang: str) -> str:
    return hashlib.sha256((get_settings().ip_hash_salt + "|fp|" + ua + "|" + accept_lang).encode()).hexdigest()[:24]


# ---------------------------------------------------------------- user agent
BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|headless|phantom|python-requests|python-urllib|curl/|wget|httpclient|"
    r"scrapy|go-http-client|java/|libwww|okhttp|axios|node-fetch|puppeteer|selenium|playwright|"
    r"facebookexternalhit|preview|monitor|uptime",
    re.I,
)


def parse_user_agent(ua: str | None) -> dict:
    ua = ua or ""
    low = ua.lower()
    if not ua:
        device = "unknown"
    elif "ipad" in low or "tablet" in low:
        device = "tablet"
    elif "mobi" in low or "android" in low or "iphone" in low:
        device = "mobile"
    else:
        device = "desktop"
    browser = "Other"
    for name, pat in (("Edge", "edg/"), ("Opera", "opr/"), ("Samsung", "samsungbrowser"), ("Chrome", "chrome/"),
                      ("Firefox", "firefox/"), ("Safari", "safari/")):
        if pat in low:
            browser = name
            break
    os_name = "Other"
    for name, pat in (("Android", "android"), ("iOS", "iphone"), ("iOS", "ipad"), ("Windows", "windows"),
                      ("macOS", "mac os"), ("Linux", "linux")):
        if pat in low:
            os_name = name
            break
    return {"device": device, "browser": browser, "os": os_name, "is_bot": bool(not ua or BOT_RE.search(ua))}


# ---------------------------------------------------------------- rate limiting
class RateLimiter:
    """Sliding-window limiter, per process. For multi-instance deployments place a shared
    limiter (e.g. Redis or the CDN/WAF) in front; this still protects each instance."""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self._hits) > 50000:  # bound memory
                for k in list(self._hits)[:10000]:
                    if not self._hits[k]:
                        del self._hits[k]
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()
