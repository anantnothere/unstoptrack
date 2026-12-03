from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_admin
from ..models import (
    AdminAuditLog,
    Agency,
    AgencyMember,
    CampaignApplication,
    CampaignAssignment,
    ClickEvent,
    ConversionEventType,
    Conversion,
    FraudCase,
    Partner,
    PixelEvent,
    UnmappedPostback,
    User,
)
from ..serializers import dt, partner_admin_out
from ..services import analytics, trackier
from ..services.common import all_settings, audit, get_setting, now, set_setting

router = APIRouter(prefix="/api/admin", tags=["admin"])


def parse_filters(date_from: str | None = None, date_to: str | None = None, campaign_id: int | None = None,
                  partner_id: int | None = None, agency_id: int | None = None, event_type: str | None = None,
                  status: str | None = None, include_synthetic: bool = True) -> analytics.Filters:
    def p(v):
        if not v:
            return None
        try:
            d = datetime.fromisoformat(v)
        except ValueError:
            raise HTTPException(422, f"Invalid date {v}")
        return d if d.tzinfo else d.replace(tzinfo=now().tzinfo)
    to = p(date_to)
    if to and date_to and len(date_to) == 10:
        to = to + timedelta(days=1)
    return analytics.Filters(date_from=p(date_from), date_to=to, campaign_id=campaign_id,
                             partner_ids=[partner_id] if partner_id else None, agency_id=agency_id,
                             event_type=event_type or None, status=status or None, include_synthetic=include_synthetic)


# ---------------------------------------------------------------- overview
@router.get("/overview")
def overview(f: analytics.Filters = Depends(parse_filters), _: User = Depends(require_admin),
             db: Session = Depends(get_db)):
    th = get_setting(db, "fraud_thresholds")
    return {
        "kpis": analytics.kpis(db, f, admin=True),
        "timeseries": analytics.timeseries(db, f),
        "campaigns": analytics.by_campaign(db, f),
        "partners": analytics.by_partner(db, f, limit=10),
        "events": analytics.by_event(db, f),
        "risk": analytics.risk_distribution(db, f, th),
        "refresh_seconds": get_setting(db, "dashboard_refresh_seconds"),
    }


@router.get("/live")
def live(since: str | None = None, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Lightweight poll endpoint: latest persisted events and open alerts."""
    t = datetime.fromisoformat(since) if since else now() - timedelta(minutes=30)
    clicks = db.query(ClickEvent).filter(ClickEvent.created_at > t, ClickEvent.partner_id.isnot(None)) \
        .order_by(ClickEvent.id.desc()).limit(15).all()
    convs = db.query(Conversion).filter(Conversion.created_at > t).order_by(Conversion.id.desc()).limit(15).all()
    alerts = db.query(FraudCase).filter(FraudCase.status.in_(["open", "investigating"]), FraudCase.updated_at > t) \
        .order_by(FraudCase.updated_at.desc()).limit(10).all()
    return {
        "server_time": now().isoformat(),
        "clicks": [{"click_id": c.click_id, "status": c.status, "partner_id": c.partner_id, "campaign_id": c.campaign_id,
                    "source": c.source, "device": c.device_category, "created_at": dt(c.created_at)} for c in clicks],
        "conversions": [{"conversion_code": v.conversion_code, "event_type": v.event_type, "partner_code": v.partner.partner_code,
                         "campaign_name": v.campaign.name, "status": v.status, "risk_level": v.risk_level,
                         "commission_amount": float(v.commission_amount), "created_at": dt(v.created_at)} for v in convs],
        "alerts": [{"id": a.id, "case_code": a.case_code, "title": a.title, "risk_score": a.risk_score,
                    "risk_level": a.risk_level, "updated_at": dt(a.updated_at)} for a in alerts],
    }


# Partner directory/profile/status endpoints live in admin_partners.py (permission-based).

class StatusIn(BaseModel):
    action: Literal["approve", "reject", "suspend", "reactivate"]
    reason: str | None = Field(None, max_length=500)


TRANSITIONS = {"approve": ({"pending"}, "active"), "reject": ({"pending"}, "rejected"),
               "suspend": ({"active"}, "suspended"), "reactivate": ({"suspended", "rejected"}, "active")}


def _set_user_status(db: Session, admin: User, u: User, action: str, reason: str | None, request: Request):
    allowed, target = TRANSITIONS[action]
    if u.role == "super_admin":
        raise HTTPException(400, "Cannot change an administrator this way")
    if u.status not in allowed:
        raise HTTPException(409, f"Cannot {action} an account that is {u.status}")
    u.status = target
    if target in {"suspended", "rejected"}:
        u.token_version += 1  # revoke sessions immediately
    audit(db, admin, f"user.{action}", "user", u.id, {"reason": reason, "public_id": u.public_id}, request)


# ---------------------------------------------------------------- agencies
def agency_out(db: Session, a: Agency) -> dict:
    owner_partner = db.query(Partner).filter_by(user_id=a.owner_user_id).one_or_none()
    members = db.query(AgencyMember).filter_by(agency_id=a.id).all()
    return {"id": a.id, "agency_code": a.agency_code, "name": a.name, "website": a.website, "city": a.city,
            "contact_phone": a.contact_phone, "description": a.description, "status": a.status,
            "owner": {"name": a.owner.name, "email": a.owner.email, "status": a.owner.status},
            "owner_partner_id": owner_partner.id if owner_partner else None,
            "member_count": len([m for m in members if m.status != "removed"]), "created_at": dt(a.created_at)}


@router.get("/agencies")
def list_agencies(status: str | None = None, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(Agency)
    if status:
        q = q.filter(Agency.status == status)
    items = []
    for a in q.order_by(Agency.id.desc()).all():
        ids = [p.id for p in db.query(Partner).filter_by(agency_id=a.id).all()]
        items.append({**agency_out(db, a), "kpis": analytics.kpis(db, analytics.Filters(partner_ids=ids), admin=False)})
    return {"items": items}


@router.get("/agencies/{aid}")
def agency_detail(aid: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.get(Agency, aid) or _404()
    ids = [p.id for p in db.query(Partner).filter_by(agency_id=a.id).all()]
    f = analytics.Filters(partner_ids=ids)
    members = db.query(AgencyMember).filter_by(agency_id=a.id).all()
    return {"agency": agency_out(db, a), "kpis": analytics.kpis(db, f, admin=False),
            "partners": analytics.by_partner(db, f, limit=100), "campaigns": analytics.by_campaign(db, f),
            "members": [{"id": m.id, "name": m.user.name, "email": m.user.email, "status": m.status,
                         "partner_code": m.partner.partner_code, "partner_id": m.partner_id} for m in members]}


@router.post("/agencies/{aid}/status")
def agency_status(aid: int, body: StatusIn, request: Request, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    a = db.get(Agency, aid) or _404()
    _set_user_status(db, admin, a.owner, body.action, body.reason, request)
    a.status = a.owner.status
    if a.status != "active":
        for m in db.query(AgencyMember).filter_by(agency_id=a.id).all():
            m.user.token_version += 1
    db.commit()
    return agency_out(db, a)


# ---------------------------------------------------------------- users
@router.get("/users")
def list_users(role: str | None = None, status: str | None = None, q: str | None = None,
               _: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if status:
        query = query.filter(User.status == status)
    if q:
        query = query.filter(or_(User.name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    return {"items": [{"id": u.id, "public_id": u.public_id, "name": u.name, "email": u.email, "role": u.role,
                       "status": u.status, "created_at": dt(u.created_at), "last_login_at": dt(u.last_login_at)}
                      for u in query.order_by(User.id.desc()).limit(500).all()]}


# ---------------------------------------------------------------- applications
@router.get("/applications")
def list_applications(status: str | None = None, campaign_id: int | None = None, _: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    q = db.query(CampaignApplication)
    if status:
        q = q.filter(CampaignApplication.status == status)
    if campaign_id:
        q = q.filter(CampaignApplication.campaign_id == campaign_id)
    out = []
    for a in q.order_by(CampaignApplication.id.desc()).limit(500).all():
        out.append({"id": a.id, "status": a.status, "pitch": a.pitch, "internal_notes": a.internal_notes,
                    "created_at": dt(a.created_at), "reviewed_at": dt(a.reviewed_at),
                    "campaign": {"id": a.campaign.id, "name": a.campaign.name, "code": a.campaign.campaign_code,
                                 "visibility": a.campaign.visibility},
                    "partner": partner_admin_out(a.partner)})
    return {"items": out}


class AppDecisionIn(BaseModel):
    action: Literal["approve", "reject", "under_review"]
    internal_notes: str | None = Field(None, max_length=2000)


@router.post("/applications/{app_id}/decision")
def decide_application(app_id: int, body: AppDecisionIn, request: Request, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    a = db.get(CampaignApplication, app_id) or _404()
    if a.status in {"withdrawn"}:
        raise HTTPException(409, "Application was withdrawn")
    if body.internal_notes is not None:
        a.internal_notes = body.internal_notes
    target = {"approve": "approved", "reject": "rejected", "under_review": "under_review"}[body.action]
    a.status = target
    a.reviewed_by = admin.id
    a.reviewed_at = now()
    asg = db.query(CampaignAssignment).filter_by(campaign_id=a.campaign_id, partner_id=a.partner_id).one_or_none()
    if target == "approved":
        if asg:
            asg.status, asg.source = "active", "application"
        else:
            db.add(CampaignAssignment(campaign_id=a.campaign_id, partner_id=a.partner_id, source="application",
                                      status="active", assigned_by=admin.id))
    elif target == "rejected" and asg and asg.status == "active" and asg.source == "application":
        asg.status = "removed"
    audit(db, admin, f"application.{body.action}", "campaign_application", a.id,
          {"campaign_id": a.campaign_id, "partner_id": a.partner_id}, request)
    db.commit()
    return {"id": a.id, "status": a.status}


# ---------------------------------------------------------------- settings & audit
class SettingsIn(BaseModel):
    fraud_thresholds: dict | None = None
    fraud_hold_score: int | None = Field(None, ge=0, le=100)
    impersonation_default_mode: Literal["view", "manage"] | None = None
    partner_show_pending: bool | None = None
    impersonation_max_minutes: int | None = Field(None, ge=5, le=120)
    auto_approve_low_risk: bool | None = None
    auto_approve_max_score: int | None = Field(None, ge=0, le=100)
    click_dedupe_minutes: int | None = Field(None, ge=1, le=1440)
    click_flood_per_10min: int | None = Field(None, ge=2, le=10000)
    min_seconds_click_to_conversion: int | None = Field(None, ge=0, le=3600)
    data_retention_days: int | None = Field(None, ge=7, le=3650)
    dashboard_refresh_seconds: int | None = Field(None, ge=3, le=600)
    consent_required: bool | None = None
    trackier_goal_map: dict[str, str] | None = None
    trackier_default_event: str | None = Field(None, max_length=64)
    click_id_param: str | None = Field(None, pattern=r"^[A-Za-z0-9_\-]{0,40}$")


@router.get("/settings")
def get_settings_api(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return all_settings(db)


@router.put("/settings")
def put_settings(body: SettingsIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_none=True)
    if "fraud_thresholds" in data:
        t = data["fraud_thresholds"]
        try:
            m, h, c = int(t["medium"]), int(t["high"]), int(t["critical"])
        except (KeyError, ValueError, TypeError):
            raise HTTPException(422, "Thresholds need medium, high, critical")
        if not 0 < m < h < c <= 100:
            raise HTTPException(422, "Thresholds must satisfy 0 < medium < high < critical <= 100")
        data["fraud_thresholds"] = {"medium": m, "high": h, "critical": c}
    if data.get("click_id_param") == "tt_click_id":
        data["click_id_param"] = ""
    if "trackier_goal_map" in data or "trackier_default_event" in data:
        known = {k for (k,) in db.query(ConversionEventType.key).all()}
        gm = {str(g).strip(): str(e).strip() for g, e in (data.get("trackier_goal_map") or {}).items() if str(g).strip()}
        if len(gm) > 100 or any(len(g) > 100 for g in gm):
            raise HTTPException(422, "Too many or too long Trackier goals")
        bad = sorted({e for e in gm.values() if e not in known}
                     | ({data["trackier_default_event"]} - known - {""} if "trackier_default_event" in data else set()))
        if bad:
            raise HTTPException(422, f"Unknown event: {', '.join(bad)}")
        if "trackier_goal_map" in data:
            data["trackier_goal_map"] = gm
    for k, v in data.items():
        set_setting(db, k, v)
    audit(db, admin, "settings.update", "settings", None, data, request)
    db.commit()
    out = all_settings(db)
    if "trackier_goal_map" in data or "trackier_default_event" in data:
        out["replayed"] = trackier.replay(db)
    return out


@router.get("/trackier/unmapped")
def trackier_unmapped(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Goal values received from Unstop that are not mapped yet (their postbacks are held)."""
    return {"items": trackier.summary(db)}


@router.post("/settings/purge")
def purge_old_data(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Privacy retention: strip user agents and network hashes older than the retention window."""
    days = int(get_setting(db, "data_retention_days") or 180)
    cutoff = now() - timedelta(days=days)
    n1 = db.query(ClickEvent).filter(ClickEvent.created_at < cutoff, ClickEvent.user_agent.isnot(None)) \
        .update({ClickEvent.user_agent: None, ClickEvent.ip_hash: None, ClickEvent.ip_prefix_hash: None,
                 ClickEvent.fingerprint: None, ClickEvent.referrer: None}, synchronize_session=False)
    n2 = db.query(PixelEvent).filter(PixelEvent.received_at < cutoff).update(
        {PixelEvent.user_agent: None, PixelEvent.ip_hash: None}, synchronize_session=False)
    db.query(UnmappedPostback).filter(UnmappedPostback.received_at < cutoff).delete(synchronize_session=False)
    audit(db, admin, "privacy.purge", "settings", None, {"days": days, "clicks": n1, "pixels": n2}, request)
    db.commit()
    return {"clicks_anonymised": n1, "pixel_events_anonymised": n2, "cutoff": cutoff.isoformat()}


@router.get("/audit-logs")
def audit_logs(action: str | None = None, page: int = 1, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(AdminAuditLog)
    if action:
        q = q.filter(AdminAuditLog.action.ilike(f"%{action}%"))
    total = q.count()
    rows = q.order_by(AdminAuditLog.id.desc()).offset((page - 1) * 100).limit(100).all()
    return {"total": total, "items": [{"id": r.id, "actor": r.actor_label, "action": r.action,
                                       "entity_type": r.entity_type, "entity_id": r.entity_id, "details": r.details,
                                       "created_at": dt(r.created_at)} for r in rows]}


def _404():
    raise HTTPException(404, "Not found")
