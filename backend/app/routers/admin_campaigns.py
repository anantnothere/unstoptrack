from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_admin
from ..models import (
    Campaign,
    CampaignApplication,
    CampaignAssignment,
    CommissionRule,
    Conversion,
    ConversionEventType,
    Partner,
    ReferralLink,
    User,
)
from ..serializers import campaign_out, dt, link_out, partner_admin_out
from ..services import analytics
from ..services.common import audit
from ..services.tracking import validate_destination

router = APIRouter(prefix="/api/admin/campaigns", tags=["admin-campaigns"])


class RuleIn(BaseModel):
    event_type: str
    commission_type: Literal["fixed", "percentage", "tiered"] = "fixed"
    amount: Decimal = Field(Decimal("0"), ge=0, le=1_000_000)
    percentage: Decimal | None = Field(None, ge=0, le=100)
    max_commission: Decimal | None = Field(None, ge=0)
    tiers: list[dict] | None = None
    description: str | None = Field(None, max_length=300)
    is_active: bool = True

    @field_validator("tiers")
    @classmethod
    def _tiers(cls, v):
        if v is None:
            return v
        out = []
        for t in v:
            try:
                out.append({"min_conversions": int(t["min_conversions"]), "amount": float(t["amount"])})
            except (KeyError, ValueError, TypeError):
                raise ValueError("Each tier needs min_conversions and amount")
            if out[-1]["min_conversions"] < 0 or out[-1]["amount"] < 0:
                raise ValueError("Tier values must be non-negative")
        return sorted(out, key=lambda t: t["min_conversions"])


class CampaignIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    campaign_code: str | None = Field(None, pattern=r"^[A-Z0-9_]{3,32}$")
    description: str | None = Field(None, max_length=5000)
    brand: str | None = Field(None, max_length=160)
    destination_url: str = Field(max_length=1000)
    banner_url: str | None = Field(None, max_length=1000)
    category: str | None = Field(None, max_length=80)
    campaign_type: str | None = Field(None, max_length=80)
    start_at: datetime | None = None
    end_at: datetime | None = None
    status: Literal["draft", "active", "paused", "ended", "archived"] = "draft"
    target_audience: str | None = Field(None, max_length=2000)
    visibility: Literal["public", "private", "invite_only", "direct"] = "public"
    max_budget: Decimal | None = Field(None, ge=0)
    max_conversions: int | None = Field(None, ge=0)
    attribution_window_days: int = Field(30, ge=1, le=365)
    attribution_model: Literal["last_click", "first_click"] = "last_click"
    eligibility: dict | None = None
    terms: str | None = Field(None, max_length=10000)
    rules: list[RuleIn] = []


def _apply_rules(db: Session, c: Campaign, rules: list[RuleIn]):
    seen = set()
    existing = {r.event_type.key: r for r in c.rules}
    for r in rules:
        et = db.query(ConversionEventType).filter_by(key=r.event_type).one_or_none()
        if not et:
            raise HTTPException(422, f"Unknown event type {r.event_type}")
        if r.commission_type == "percentage" and r.percentage is None:
            raise HTTPException(422, "Percentage rules need a percentage")
        if r.commission_type == "tiered" and not r.tiers:
            raise HTTPException(422, "Tiered rules need tiers")
        seen.add(et.key)
        row = existing.get(et.key)
        if row is None:
            row = CommissionRule(event_type_id=et.id, campaign=c)
            row.event_type = et
            db.add(row)
        row.commission_type, row.amount, row.percentage = r.commission_type, r.amount, r.percentage
        row.max_commission, row.tiers, row.description, row.is_active = r.max_commission, r.tiers, r.description, r.is_active
    for key, row in existing.items():
        if key not in seen:
            row.is_active = False  # keep history; stop accepting this event


def _validate(body: CampaignIn):
    body.destination_url = body.destination_url.strip()  # pasted URLs often carry stray spaces
    if body.banner_url:
        body.banner_url = body.banner_url.strip()
    if err := validate_destination(body.destination_url):
        raise HTTPException(422, err)
    if body.start_at and body.end_at and body.end_at <= body.start_at:
        raise HTTPException(422, "End date must be after start date")


@router.get("")
def list_campaigns(status: str | None = None, visibility: str | None = None, q: str | None = None,
                   _: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = db.query(Campaign)
    if status:
        query = query.filter(Campaign.status == status)
    if visibility:
        query = query.filter(Campaign.visibility == visibility)
    if q:
        query = query.filter(Campaign.name.ilike(f"%{q}%"))
    rows = query.order_by(Campaign.id.desc()).all()
    stats = {r["id"]: r for r in analytics.by_campaign(db, analytics.Filters())}
    out = []
    for c in rows:
        n_partners = db.query(CampaignAssignment).filter_by(campaign_id=c.id, status="active").count()
        pending_apps = db.query(CampaignApplication).filter(CampaignApplication.campaign_id == c.id,
                                                            CampaignApplication.status.in_(["applied", "under_review"])).count()
        out.append({**campaign_out(c, admin=True), "stats": stats.get(c.id), "active_partners": n_partners,
                    "pending_applications": pending_apps})
    return {"items": out}


@router.post("", status_code=201)
def create_campaign(body: CampaignIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    _validate(body)
    if body.campaign_code and db.query(Campaign).filter_by(campaign_code=body.campaign_code).first():
        raise HTTPException(409, "Campaign ID already exists")
    data = body.model_dump(exclude={"rules"})
    c = Campaign(**data, created_by=admin.id)
    db.add(c)
    db.flush()
    if not c.campaign_code:
        c.campaign_code = f"CAMP_{c.id:04d}"
    _apply_rules(db, c, body.rules)
    audit(db, admin, "campaign.create", "campaign", c.id, {"name": c.name, "visibility": c.visibility}, request)
    db.commit()
    db.refresh(c)
    return campaign_out(c, admin=True)


@router.get("/{cid}")
def get_campaign(cid: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(Campaign, cid) or _404()
    f = analytics.Filters(campaign_id=c.id)
    assigns = db.query(CampaignAssignment).filter_by(campaign_id=c.id).all()
    links = db.query(ReferralLink).filter_by(campaign_id=c.id).all()
    return {
        "campaign": campaign_out(c, admin=True), "kpis": analytics.kpis(db, f, admin=False),
        "timeseries": analytics.timeseries(db, f), "partners": analytics.by_partner(db, f, limit=50),
        "events": analytics.by_event(db, f),
        "assignments": [{"id": a.id, "status": a.status, "source": a.source, "created_at": dt(a.created_at),
                         "partner": partner_admin_out(a.partner)} for a in assigns],
        "links": [{**link_out(l), "partner_code": l.partner.partner_code, "partner_name": l.partner.user.name}
                  for l in links],
    }


@router.put("/{cid}")
def update_campaign(cid: int, body: CampaignIn, request: Request, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    c = db.get(Campaign, cid) or _404()
    _validate(body)
    before = {"destination_url": c.destination_url, "status": c.status, "visibility": c.visibility}
    if body.campaign_code and body.campaign_code != c.campaign_code:
        if db.query(Campaign).filter_by(campaign_code=body.campaign_code).first():
            raise HTTPException(409, "Campaign ID already exists")
    for k, v in body.model_dump(exclude={"rules"}).items():
        if k == "campaign_code" and not v:
            continue
        setattr(c, k, v)
    _apply_rules(db, c, body.rules)
    changes = {k: {"from": before[k], "to": getattr(c, k)} for k in before if before[k] != getattr(c, k)}
    audit(db, admin, "campaign.update", "campaign", c.id, {"changes": changes}, request)
    if "destination_url" in changes:
        # QR codes & links keep working – the redirect mapping now points at the new destination
        audit(db, admin, "campaign.destination_changed", "campaign", c.id, changes["destination_url"], request)
    db.commit()
    db.refresh(c)
    return campaign_out(c, admin=True)


class CampaignStatusIn(BaseModel):
    status: Literal["draft", "active", "paused", "ended", "archived"]


@router.post("/{cid}/status")
def set_status(cid: int, body: CampaignStatusIn, request: Request, admin: User = Depends(require_admin),
               db: Session = Depends(get_db)):
    c = db.get(Campaign, cid) or _404()
    old = c.status
    c.status = body.status
    audit(db, admin, "campaign.status", "campaign", c.id, {"from": old, "to": body.status}, request)
    db.commit()
    return campaign_out(c, admin=True)


@router.delete("/{cid}")
def delete_campaign(cid: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Hard-delete only campaigns without tracking history; otherwise archive."""
    c = db.get(Campaign, cid) or _404()
    has_history = db.query(Conversion).filter_by(campaign_id=c.id).first() is not None or \
        db.query(ReferralLink).filter_by(campaign_id=c.id).first() is not None
    if has_history:
        c.status = "archived"
        audit(db, admin, "campaign.archive", "campaign", c.id, {"reason": "has tracking history"}, request)
        db.commit()
        return {"archived": True}
    db.query(CampaignAssignment).filter_by(campaign_id=c.id).delete()
    db.query(CampaignApplication).filter_by(campaign_id=c.id).delete()
    db.delete(c)
    audit(db, admin, "campaign.delete", "campaign", cid, {"name": c.name}, request)
    db.commit()
    return {"deleted": True}


class AssignIn(BaseModel):
    partner_ids: list[int] = Field(min_length=1, max_length=1000)
    mode: Literal["direct", "invite", "private"] = "direct"


@router.post("/{cid}/assignments")
def assign(cid: int, body: AssignIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """direct -> active immediately; invite -> partner must accept; private -> partner can see & apply."""
    c = db.get(Campaign, cid) or _404()
    target = {"direct": "active", "invite": "invited", "private": "visible"}[body.mode]
    done, skipped = [], []
    for pid in set(body.partner_ids):
        p = db.get(Partner, pid)
        if not p or p.user.status != "active" or p.kind == "agency_member":
            skipped.append(pid)
            continue
        a = db.query(CampaignAssignment).filter_by(campaign_id=c.id, partner_id=pid).one_or_none()
        if a and a.status == "active" and target != "active":
            skipped.append(pid)
            continue
        if a:
            a.status, a.source, a.assigned_by = target, body.mode, admin.id
        else:
            db.add(CampaignAssignment(campaign_id=c.id, partner_id=pid, source=body.mode, status=target, assigned_by=admin.id))
        done.append(pid)
    audit(db, admin, f"campaign.assign.{body.mode}", "campaign", c.id, {"partner_ids": done}, request)
    db.commit()
    return {"assigned": done, "skipped": skipped}


@router.delete("/{cid}/assignments/{pid}")
def unassign(cid: int, pid: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.query(CampaignAssignment).filter_by(campaign_id=cid, partner_id=pid).one_or_none() or _404()
    a.status = "removed"
    # members whose access flows through this agency lose it too (enforced in access.can_promote)
    audit(db, admin, "campaign.unassign", "campaign", cid, {"partner_id": pid}, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- event types
event_router = APIRouter(prefix="/api/admin/event-types", tags=["admin-events"])


class EventTypeIn(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{3,64}$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(None, max_length=1000)
    placement_hint: str | None = Field(None, max_length=2000)
    is_active: bool = True


@event_router.get("")
def list_event_types(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"items": [{"id": e.id, "key": e.key, "name": e.name, "description": e.description,
                       "placement_hint": e.placement_hint, "is_active": e.is_active}
                      for e in db.query(ConversionEventType).order_by(ConversionEventType.id).all()]}


@event_router.post("", status_code=201)
def create_event_type(body: EventTypeIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(ConversionEventType).filter_by(key=body.key).first():
        raise HTTPException(409, "Event key exists")
    e = ConversionEventType(**body.model_dump())
    db.add(e)
    audit(db, admin, "event_type.create", "event_type", body.key, body.model_dump(), request)
    db.commit()
    return {"id": e.id, "key": e.key}


@event_router.put("/{eid}")
def update_event_type(eid: int, body: EventTypeIn, request: Request, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    e = db.get(ConversionEventType, eid) or _404()
    if body.key != e.key:
        raise HTTPException(422, "Event keys are immutable (installed snippets depend on them)")
    e.name, e.description, e.placement_hint, e.is_active = body.name, body.description, body.placement_hint, body.is_active
    audit(db, admin, "event_type.update", "event_type", e.key, body.model_dump(), request)
    db.commit()
    return {"ok": True}


def _404():
    raise HTTPException(404, "Not found")
