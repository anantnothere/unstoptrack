"""Server-to-server postback: Unstop's backend reports a confirmed conversion directly.

Same pipeline as the browser pixel (attribution window, campaign rules, caps, de-duplication,
fraud scoring). The event ID is built exactly like the browser tracker builds it from a
dedupe_key, so if one registration arrives through BOTH the pixel and the postback it is
counted once.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
import secrets

from sqlalchemy.orm import Session

from ..models import PostbackKey
from .common import now

KEY_PREFIX = "ttpk_"
_SAFE = re.compile(r"[^A-Za-z0-9_\-:.]")


def new_key() -> tuple[str, str, str]:
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    return raw, raw[:12], hash_key(raw)


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def authenticate(db: Session, raw: str | None) -> PostbackKey | None:
    if not raw or not raw.startswith(KEY_PREFIX) or len(raw) > 100:
        return None
    k = db.query(PostbackKey).filter_by(key_hash=hash_key(raw)).one_or_none()
    if not k or k.revoked_at is not None:
        return None
    return k


def mark_used(db: Session, k: PostbackKey) -> None:
    k.last_used_at = now()
    k.use_count = (k.use_count or 0) + 1


def event_id_for(event: str, dedupe_key: str) -> str:
    """Identical to trusttrack.js: "EVT_" + event + "_" + safe(dedupe_key)."""
    return f"EVT_{event}_{_SAFE.sub('-', str(dedupe_key))[:80]}"


def clean_ip(v: str | None) -> str | None:
    if not v:
        return None
    try:
        return str(ipaddress.ip_address(v.strip()))
    except ValueError:
        return None
