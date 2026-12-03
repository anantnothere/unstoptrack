"""Two-step sign-in (TOTP, RFC 6238) and account lockout.

* TOTP secrets are encrypted at rest with a key derived from SECRET_KEY.
* A code can be used only once (the last accepted time step is stored).
* Recovery codes are single-use and stored as SHA-256 hashes.
* Lockout: 5 failed passwords or codes lock the sign-in for 15 minutes. Unknown emails are
  counted the same way (in memory), so the response never reveals whether an account exists.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import segno
from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..models import User

ISSUER = "Unstop TrustTrack"
STEP = 30
DIGITS = 6
MAX_FAILED = 5
LOCK_MINUTES = 15
RECOVERY_CODES = 10


# ---------------------------------------------------------------- encryption at rest
def _fernet() -> Fernet:
    key = hashlib.sha256(b"trusttrack-totp:" + get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


# ---------------------------------------------------------------- TOTP
def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    n = (struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** DIGITS)
    return str(n).zfill(DIGITS)


def match_step(secret: str, code: str, at: float | None = None, window: int = 1) -> int | None:
    """Returns the matching time step (allowing ±1 step of clock drift), or None."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != DIGITS:
        return None
    now_step = int((at if at is not None else time.time()) // STEP)
    for step in range(now_step - window, now_step + window + 1):
        if hmac.compare_digest(_code_at(secret, step), code):
            return step
    return None


def provisioning_uri(secret: str, account: str) -> str:
    return (f"otpauth://totp/{quote(ISSUER)}:{quote(account)}?secret={secret}"
            f"&issuer={quote(ISSUER)}&algorithm=SHA1&digits={DIGITS}&period={STEP}")


def qr_svg_data_uri(uri: str) -> str:
    return segno.make(uri, error="m").svg_data_uri(scale=5, border=2)


# ---------------------------------------------------------------- recovery codes
def _norm(code: str) -> str:
    return "".join(ch for ch in (code or "").lower() if ch.isalnum())


def new_recovery_codes() -> tuple[list[str], list[str]]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    plain = ["".join(secrets.choice(alphabet) for _ in range(4)) + "-" + "".join(secrets.choice(alphabet) for _ in range(4))
             for _ in range(RECOVERY_CODES)]
    return plain, [hashlib.sha256(_norm(c).encode()).hexdigest() for c in plain]


def use_recovery_code(u: User, code: str) -> bool:
    h = hashlib.sha256(_norm(code).encode()).hexdigest()
    codes = list(u.recovery_codes or [])
    for stored in codes:
        if hmac.compare_digest(stored, h):
            codes.remove(stored)
            u.recovery_codes = codes
            return True
    return False


def verify_second_factor(u: User, code: str) -> str | None:
    """Accepts an authenticator code (once) or a recovery code. Returns 'totp' / 'recovery' / None."""
    secret = decrypt(u.totp_secret_enc)
    if secret:
        step = match_step(secret, code)
        if step is not None and (u.totp_last_step is None or step > u.totp_last_step):
            u.totp_last_step = step
            return "totp"
    if "-" in (code or "") or len(_norm(code)) == 8:
        if use_recovery_code(u, code):
            return "recovery"
    return None


def is_enabled(u: User) -> bool:
    return u.totp_enabled_at is not None and bool(u.totp_secret_enc)


def required_for(u: User) -> bool:
    return get_settings().require_admin_2fa and u.role in {"super_admin", "mini_admin"}


def reset(u: User) -> None:
    u.totp_secret_enc = u.totp_pending_enc = None
    u.totp_enabled_at = None
    u.totp_last_step = None
    u.recovery_codes = None


# ---------------------------------------------------------------- lockout
_unknown: dict[str, tuple[int, float]] = {}
_lock = threading.Lock()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def is_locked(u: User | None, email: str) -> bool:
    if u is not None:
        return bool(u.locked_until and u.locked_until > _utcnow())
    with _lock:
        n, until = _unknown.get(email, (0, 0.0))
        return until > time.time()


def record_failure(u: User | None, email: str) -> None:
    if u is not None:
        u.failed_logins = (u.failed_logins or 0) + 1
        if u.failed_logins >= MAX_FAILED:
            u.locked_until = _utcnow() + timedelta(minutes=LOCK_MINUTES)
            u.failed_logins = 0
        return
    with _lock:
        n, until = _unknown.get(email, (0, 0.0))
        n += 1
        if n >= MAX_FAILED:
            _unknown[email] = (0, time.time() + LOCK_MINUTES * 60)
        else:
            _unknown[email] = (n, until)
        if len(_unknown) > 50_000:  # bound memory
            _unknown.clear()


def clear_failures(u: User) -> None:
    u.failed_logins = 0
    u.locked_until = None


def reset_memory() -> None:
    with _lock:
        _unknown.clear()
