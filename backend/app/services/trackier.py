"""Trackier compatibility: goal_value -> TrustTrack event, and holding postbacks whose goal is not
mapped yet so they can be counted once the admin maps the goal."""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import ConversionEventType, UnmappedPostback
from . import postback as pb
from .common import get_setting
from .tracking import EventContext, process_event

MAX_HELD = 50_000


def active_events(db: Session) -> set[str]:
    return {k for (k,) in db.query(ConversionEventType.key).filter(ConversionEventType.is_active.is_(True)).all()}


def resolve_goal(db: Session, goal: str) -> str:
    """Mapping first (exact, then case-insensitive), then the goal itself if it is already an event name,
    then the default event when no goal is sent."""
    goal = (goal or "").strip()
    mapping = get_setting(db, "trackier_goal_map") or {}
    if goal in mapping:
        return mapping[goal]
    low = {k.lower(): v for k, v in mapping.items()}
    if goal.lower() in low:
        return low[goal.lower()]
    if not goal:
        return get_setting(db, "trackier_default_event") or ""
    return goal


def hold(db: Session, *, goal: str, click_id: str, dedupe: str, value: str,
         user_ip: str | None, user_agent: str | None) -> bool:
    """Keeps a postback for an unmapped goal. Returns False if it cannot be held."""
    if not click_id or not dedupe or db.query(func.count(UnmappedPostback.id)).scalar() >= MAX_HELD:
        return False
    if db.query(UnmappedPostback.id).filter_by(goal=goal[:100], dedupe_key=dedupe[:128]).first():
        return True  # retry of one already held
    db.add(UnmappedPostback(goal=goal[:100], click_id=click_id[:80], dedupe_key=dedupe[:128], value=(value or "")[:40] or None,
                            user_ip=pb.clean_ip(user_ip), user_agent=(user_agent or "")[:600] or None))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return True


def summary(db: Session) -> list[dict]:
    rows = (db.query(UnmappedPostback.goal, func.count(UnmappedPostback.id), func.max(UnmappedPostback.received_at))
            .group_by(UnmappedPostback.goal).order_by(func.max(UnmappedPostback.received_at).desc()).limit(100).all())
    return [{"goal": g, "count": n, "last": last.isoformat() if last else None} for g, n, last in rows]


def replay(db: Session) -> dict:
    """Runs held postbacks whose goal now maps to an active event through the normal pipeline
    (attribution window, caps, fraud and de-duplication all apply as of now)."""
    known = active_events(db)
    done = {"processed": 0, "accepted": 0}
    for goal in [g for (g,) in db.query(UnmappedPostback.goal).distinct().all()]:
        event = resolve_goal(db, goal)
        if event not in known:
            continue
        for row in db.query(UnmappedPostback).filter_by(goal=goal).order_by(UnmappedPostback.id).all():
            data = dict(click_id=row.click_id, dedupe_key=row.dedupe_key, value=row.value or "",
                        user_ip=row.user_ip, user_agent=row.user_agent)
            db.delete(row)
            db.commit()
            fields = {"event": event, "click_id": data["click_id"], "value": data["value"], "test": "",
                      "event_id": pb.event_id_for(event, data["dedupe_key"])}
            res = process_event(db, fields, EventContext("postback", data["user_ip"], data["user_agent"]))
            done["processed"] += 1
            done["accepted"] += res.status == "accepted"
    return done
