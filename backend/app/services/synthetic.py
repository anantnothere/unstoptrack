"""Synthetic click/conversion generator.

ALL OUTPUT IS SYNTHETIC. `synthetic_label` values describe which generator pattern produced a
row ("normal", "bot", "click_flood", ...). They are NOT confirmed fraud and must never be
presented as such.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

UAS_HUMAN = [
    "Mozilla/5.0 (Linux; Android 14; SM-A546E) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 13; Redmi Note 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
]
UAS_BOT = [
    "python-requests/2.32.3",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0 Safari/537.36",
    "curl/8.5.0",
]
REGIONS = ["MH", "DL", "KA", "TN", "UP", "WB", "TG", "GJ", "RJ", "KL"]

PATTERNS = ["normal", "bot", "click_flood", "conversion_stuffing", "signup_burst", "fast_conversion", "network_cluster"]


def _h(x: str) -> str:
    return hashlib.sha256(x.encode()).hexdigest()[:32]


def generate(n_clicks: int = 100_000, partner_ids: list[int] | None = None, campaign_ids: list[int] | None = None,
             days: int = 60, seed: int = 42, fraud_partner_ratio: float = 0.3,
             end: datetime | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (clicks, conversions) DataFrames. Some partners are assigned a fraud pattern
    that generates a share of their traffic; everyone else is normal."""
    rng = np.random.default_rng(seed)
    partner_ids = partner_ids or list(range(1, 41))
    campaign_ids = campaign_ids or list(range(1, 6))
    end = end or datetime.now(timezone.utc)
    start = end - timedelta(days=days)

    n_fraud = max(1, int(len(partner_ids) * fraud_partner_ratio))
    fraud_partners = rng.choice(partner_ids, size=n_fraud, replace=False)
    partner_pattern = {int(p): PATTERNS[1 + i % (len(PATTERNS) - 1)] for i, p in enumerate(fraud_partners)}
    # popularity: heavy-tailed partner traffic
    weights = rng.pareto(1.6, len(partner_ids)) + 0.2
    weights = weights / weights.sum()

    rows = []
    conv_rows = []
    total_seconds = days * 86400
    i = 0
    while i < n_clicks:
        p = int(rng.choice(partner_ids, p=weights))
        c = int(rng.choice(campaign_ids))
        pattern = partner_pattern.get(p, "normal")
        # fraud partners still produce mostly genuine traffic
        if pattern != "normal" and rng.random() > 0.07:
            pattern = "normal"
        # diurnal human traffic (IST evening peaks); bots are uniform
        base_t = start + timedelta(seconds=float(rng.uniform(0, total_seconds)))
        if pattern == "normal":
            hour = int(rng.choice(24, p=_diurnal()))
            base_t = base_t.replace(hour=hour, minute=int(rng.integers(0, 60)))
            if base_t > end:
                base_t -= timedelta(days=1)

        burst = 1
        if pattern in {"click_flood"}:
            burst = int(rng.integers(15, 60))
        elif pattern in {"signup_burst"}:
            burst = int(rng.integers(10, 30))
        elif pattern == "network_cluster":
            burst = int(rng.integers(4, 12))
        burst = min(burst, n_clicks - i)

        shared_ip = f"10.{rng.integers(0, 255)}.{rng.integers(0, 255)}.{rng.integers(1, 255)}"
        shared_ua = UAS_HUMAN[int(rng.integers(0, len(UAS_HUMAN)))]
        for b in range(burst):
            t = base_t + timedelta(seconds=float(b * rng.uniform(1, 20) if burst > 1 else 0))
            if pattern == "bot":
                ua = UAS_BOT[int(rng.integers(0, len(UAS_BOT)))]
                ip = f"52.{rng.integers(0, 4)}.{rng.integers(0, 255)}.{rng.integers(1, 255)}"
            elif pattern in {"click_flood", "network_cluster", "signup_burst"}:
                ua = shared_ua if pattern != "signup_burst" else UAS_HUMAN[int(rng.integers(0, len(UAS_HUMAN)))]
                ip = shared_ip
            else:
                ua = UAS_HUMAN[int(rng.integers(0, len(UAS_HUMAN)))]
                ip = f"{rng.integers(1, 223)}.{rng.integers(0, 255)}.{rng.integers(0, 255)}.{rng.integers(1, 255)}"
            region = REGIONS[0] if pattern in {"network_cluster", "click_flood"} else REGIONS[int(rng.integers(0, len(REGIONS)))]
            fp = _h(ua + ("|lang" if pattern != "bot" else "|"))
            click_key = f"s{seed}-{i}"
            rows.append(dict(click_key=click_key, partner_id=p, campaign_id=c, created_at=t, user_agent=ua,
                             ip_hash=_h("ip" + ip), ip_prefix_hash=_h("net" + ".".join(ip.split(".")[:3])),
                             fingerprint=fp, region=region, synthetic_label=pattern,
                             device_category="mobile" if ("Mobile" in ua or "iPhone" in ua) else "desktop",
                             source="qr" if rng.random() < 0.12 else "link"))

            # conversion behaviour per pattern
            conv_p = {"normal": 0.11, "bot": 0.02, "click_flood": 0.01, "conversion_stuffing": 0.75,
                      "signup_burst": 0.9, "fast_conversion": 0.6, "network_cluster": 0.7}[pattern]
            if rng.random() < conv_p:
                if pattern in {"fast_conversion", "conversion_stuffing", "bot"}:
                    delay = float(rng.uniform(0.3, 6))
                elif pattern == "signup_burst":
                    delay = float(rng.uniform(3, 40))
                else:
                    delay = float(rng.lognormal(mean=5.3, sigma=1.1))  # ~200s median, long tail
                ev = rng.choice(["signup_completed", "event_registration_completed", "competition_registration_completed",
                                 "application_submitted", "payment_completed"], p=[0.5, 0.2, 0.12, 0.13, 0.05])
                conv_ua = ua
                if pattern == "conversion_stuffing" and rng.random() < 0.5:
                    conv_ua = UAS_HUMAN[int(rng.integers(0, len(UAS_HUMAN)))]
                conv_rows.append(dict(click_key=click_key, partner_id=p, campaign_id=c, event_type=str(ev),
                                      created_at=t + timedelta(seconds=delay), seconds_from_click=int(delay),
                                      ip_hash=_h("ip" + ip) if rng.random() > 0.15 else _h("ip2" + ip),
                                      user_agent=conv_ua, fingerprint=_h(conv_ua + "|lang"),
                                      synthetic_label=pattern, duplicate_attempts=int(rng.integers(2, 6)) if pattern == "conversion_stuffing" else 0))
            i += 1
            if i >= n_clicks:
                break

    clicks = pd.DataFrame(rows)
    convs = pd.DataFrame(conv_rows)
    clicks = clicks[clicks.created_at <= end]
    convs = convs[convs.created_at <= end]
    return clicks.reset_index(drop=True), convs.reset_index(drop=True)


def _diurnal() -> np.ndarray:
    w = np.array([1, .6, .4, .3, .3, .5, 1, 2, 3, 4, 4.5, 5, 5, 5, 5, 5.5, 6, 7, 8, 9, 9, 8, 5, 2.5], dtype=float)
    return w / w.sum()


# ---------------------------------------------------------------- features
FEATURES = [
    "log_seconds_from_click", "is_bot_ua", "ua_changed", "ip_changed", "same_ip_conv_24h", "same_fp_conv_24h",
    "partner_conv_10min", "click_source_repeat_10min", "hour_of_day", "is_mobile", "duplicate_attempts",
]


def conversion_features(clicks: pd.DataFrame, convs: pd.DataFrame) -> pd.DataFrame:
    """Feature engineering on the generator output. Mirrors fraud_ml.live_features()."""
    from ..security import BOT_RE

    c = convs.merge(clicks[["click_key", "user_agent", "ip_hash"]].rename(
        columns={"user_agent": "click_ua", "ip_hash": "click_ip"}), on="click_key", how="left")
    c = c.sort_values("created_at", kind="stable").reset_index(drop=True)
    f = pd.DataFrame(index=c.index)
    f["log_seconds_from_click"] = np.log1p(c.seconds_from_click.clip(lower=0))
    f["is_bot_ua"] = c.user_agent.fillna("").map(lambda u: 1 if BOT_RE.search(u) else 0)
    f["ua_changed"] = (c.user_agent != c.click_ua).astype(int)
    f["ip_changed"] = (c.ip_hash != c.click_ip).astype(int)
    f["same_ip_conv_24h"] = _rolling_count(c, ["campaign_id", "ip_hash"], "24h")
    f["same_fp_conv_24h"] = _rolling_count(c, ["campaign_id", "fingerprint", "ip_hash"], "24h")
    f["partner_conv_10min"] = _rolling_count(c, ["partner_id", "campaign_id"], "10min")
    ck = clicks.sort_values("created_at", kind="stable").reset_index(drop=True)
    ck["rep"] = _rolling_count(ck, ["partner_id", "ip_hash"], "10min")
    f["click_source_repeat_10min"] = c.click_key.map(dict(zip(ck.click_key, ck.rep))).fillna(0)
    f["hour_of_day"] = c.created_at.dt.hour
    f["is_mobile"] = c.user_agent.fillna("").str.contains("Mobile|iPhone|Android").astype(int)
    f["duplicate_attempts"] = c.duplicate_attempts.fillna(0)
    f["label"] = (c.synthetic_label != "normal").astype(int)
    f["synthetic_label"] = c.synthetic_label
    return f


def _rolling_count(df: pd.DataFrame, keys: list[str], window: str) -> pd.Series:
    s = pd.Series(1, index=df.index)
    tmp = df[keys + ["created_at"]].copy()
    tmp["one"] = s
    tmp = tmp.set_index("created_at")
    out = tmp.groupby(keys)["one"].rolling(window).sum() - 1
    out = out.reset_index(level=list(range(len(keys))), drop=True)
    # align back by position (groupby/rolling preserves per-group order)
    res = pd.Series(0.0, index=df.index)
    order = df.sort_values(keys + ["created_at"], kind="stable").index
    res.loc[order] = out.values if len(out) == len(order) else 0
    return res
