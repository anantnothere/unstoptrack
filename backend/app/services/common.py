"""Audit logging, system settings and small shared helpers."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import Request
from sqlalchemy.orm import Session

from ..models import AdminAuditLog, TrackingSetting, User
from ..security import client_ip, ip_hash

DEFAULT_SETTINGS: dict = {
    "fraud_thresholds": {"medium": 30, "high": 60, "critical": 80},
    # Conversions scoring >= this are held (never auto-approved) and open a case
    "fraud_hold_score": 60,
    "auto_approve_low_risk": False,
    "auto_approve_max_score": 20,
    "click_dedupe_minutes": 30,
    "click_flood_per_10min": 20,
    "min_seconds_click_to_conversion": 8,
    "data_retention_days": 180,
    "dashboard_refresh_seconds": 10,
    "consent_required": False,
    "impersonation_default_mode": "view",
    # Partners see only successful (approved/paid) referrals and money, and only completed payouts
    "partner_show_pending": False,
    "impersonation_max_minutes": 30,
    # Trackier-compatible /acquisition: goal_value -> event key, and the event used when no goal is sent
    "trackier_goal_map": {},
    "trackier_default_event": "",
    # Extra URL parameter that carries the Click ID on every partner-link redirect (e.g. "click_id"), besides tt_click_id
    "click_id_param": "",
}


def get_setting(db: Session, key: str):
    row = db.get(TrackingSetting, key)
    if row is None:
        return DEFAULT_SETTINGS.get(key)
    return row.value


def all_settings(db: Session) -> dict:
    out = dict(DEFAULT_SETTINGS)
    for row in db.query(TrackingSetting).all():
        out[row.key] = row.value
    return out


def set_setting(db: Session, key: str, value) -> None:
    row = db.get(TrackingSetting, key)
    if row is None:
        db.add(TrackingSetting(key=key, value=value))
    else:
        row.value = value


def risk_level(score: int, thresholds: dict | None = None) -> str:
    t = thresholds or DEFAULT_SETTINGS["fraud_thresholds"]
    if score >= t["critical"]:
        return "critical"
    if score >= t["high"]:
        return "high"
    if score >= t["medium"]:
        return "medium"
    return "low"


def audit(db: Session, actor: User | None, action: str, entity_type: str | None = None,
          entity_id=None, details: dict | None = None, request: Request | None = None) -> None:
    db.add(AdminAuditLog(
        actor_user_id=actor.id if actor else None,
        actor_label=(actor.public_id or actor.email) if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=_jsonable(details) if details else None,
        ip_hash=ip_hash(client_ip(request)) if request else None,
    ))


def _jsonable(v):
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def now() -> datetime:
    return datetime.now(timezone.utc)


def money(v) -> float:
    return float(v or 0)
