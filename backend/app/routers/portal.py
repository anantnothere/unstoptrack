"""Partner / Agency / Agency-member portal. Every query is scoped to the caller's own partner
row(s). Nothing here returns risk scores, fraud flags, or other partners' records."""
from __future__ import annotations

import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import impersonation_of, require_agency_owner, require_promoter
from ..services import permissions as perms
from ..models import (
    AgencyMember,
    Campaign,
    CampaignApplication,
    CampaignAssignment,
    ClickEvent,
    Conversion,
    Earning,
    Partner,
    Payout,
    ReferralLink,
    User,
)
from ..security import new_referral_code
from ..serializers import campaign_out, campaign_public_summary, conversion_partner_out, dt, link_out
from ..services import access, analytics
from ..services.common import audit, get_setting
from .auth import issue_reset

router = APIRouter(prefix="/api/portal", tags=["portal"])


def scope_ids(db: Session, p: Partner) -> list[int]:
    """Agency owners see their whole agency; everyone else sees only themselves."""
    if p.kind == "agency" and p.agency_id:
        return [x.id for x in db.query(Partner).filter(Partner.agency_id == p.agency_id).all()]
    return [p.id]


def _own_campaign(db: Session, cid: int, p: Partner) -> Campaign:
    c = db.get(Campaign, cid)
    if not c or not access.can_view(db, c, p):
        raise HTTPException(404, "Campaign not found")  # 404, not 403: don't leak existence
    return c


# ---------------------------------------------------------------- partner visibility
SUCCESS = ["approved", "paid"]
PENDING_KPIS = {"pending_conversions", "pending_earnings", "approved_earnings", "approved_conversions",
                "rejected_conversions", "reversed_conversions"}


def show_pending(db: Session) -> bool:
    return bool(get_setting(db, "partner_show_pending"))


def pf(db: Session, **kw) -> analytics.Filters:
    """Partner-facing filters. Unless the admin enables it, only successful (approved/paid)
    conversions and their money are ever counted or returned."""
    return analytics.Filters(statuses=None if show_pending(db) else SUCCESS, **kw)


def pkpis(db: Session, f: analytics.Filters) -> dict:
    k = analytics.kpis(db, f, admin=False)
    if not show_pending(db):
        k = {key: v for key, v in k.items() if key not in PENDING_KPIS}
    k["show_pending"] = show_pending(db)
    return k


def pcampaigns(db: Session, f: analytics.Filters) -> list[dict]:
    rows = analytics.by_campaign(db, f)
    if not show_pending(db):
        for r in rows:
            r.pop("pending", None)
            r.pop("approved", None)
    return rows


# ---------------------------------------------------------------- overview & live
@router.get("/overview")
def overview(p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    f = pf(db, partner_ids=scope_ids(db, p))
    return {"kpis": pkpis(db, f), "timeseries": analytics.timeseries(db, f),
            "campaigns": pcampaigns(db, f), "events": analytics.by_event(db, f),
            "refresh_seconds": get_setting(db, "dashboard_refresh_seconds")}


@router.get("/live")
def live(p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    ids = scope_ids(db, p)
    f = pf(db, partner_ids=ids)
    q = db.query(Conversion).filter(Conversion.partner_id.in_(ids))
    if not show_pending(db):
        q = q.filter(Conversion.status.in_(SUCCESS))
    recent = q.order_by(Conversion.id.desc()).limit(8).all()
    return {"kpis": pkpis(db, f), "recent": [conversion_partner_out(v) for v in recent]}


# ---------------------------------------------------------------- marketplace & applications
@router.get("/marketplace")
def marketplace(q: str | None = None, category: str | None = None, p: Partner = Depends(require_promoter),
                db: Session = Depends(get_db)):
    query = access.visible_campaigns_query(db, p).filter(Campaign.status == "active")
    if q:
        query = query.filter(Campaign.name.ilike(f"%{q}%") | Campaign.description.ilike(f"%{q}%"))
    if category:
        query = query.filter(Campaign.category == category)
    apps = {a.campaign_id: a for a in db.query(CampaignApplication).filter_by(partner_id=p.id).all()}
    out = []
    for c in query.order_by(Campaign.id.desc()).all():
        if not access.can_view(db, c, p):
            continue
        a = apps.get(c.id)
        out.append({**campaign_public_summary(c), "access": access.apply_mode(db, c, p),
                    "application_status": a.status if a else None})
    cats = sorted({c["category"] for c in out if c["category"]})
    return {"items": out, "categories": cats}


@router.get("/campaigns/{cid}")
def campaign_detail(cid: int, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    c = _own_campaign(db, cid, p)
    mode = access.apply_mode(db, c, p)
    a = db.query(CampaignApplication).filter_by(campaign_id=c.id, partner_id=p.id).one_or_none()
    data = campaign_public_summary(c)
    if mode == "approved":
        data = campaign_out(c)  # full commission rules only once approved
        f = pf(db, partner_ids=[p.id], campaign_id=c.id)
        data["my_stats"] = pkpis(db, f)
        data["links"] = [link_out(l) for l in db.query(ReferralLink).filter_by(campaign_id=c.id, partner_id=p.id).all()]
    else:
        data["terms"] = c.terms
    return {**data, "access": mode, "application": {"id": a.id, "status": a.status, "pitch": a.pitch,
                                                     "created_at": dt(a.created_at)} if a else None}


class ApplyIn(BaseModel):
    pitch: str | None = Field(None, max_length=2000)


@router.post("/campaigns/{cid}/apply", status_code=201)
def apply(cid: int, body: ApplyIn, request: Request, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    c = _own_campaign(db, cid, p)
    if access.apply_mode(db, c, p) != "apply":
        raise HTTPException(409, "This campaign does not accept applications from you")
    if c.status != "active":
        raise HTTPException(409, "Campaign is not accepting applications")
    a = db.query(CampaignApplication).filter_by(campaign_id=c.id, partner_id=p.id).one_or_none()
    if a and a.status in {"applied", "under_review", "approved"}:
        raise HTTPException(409, f"Application already {a.status}")
    if a:  # re-apply after rejection/withdrawal
        a.status, a.pitch, a.reviewed_at, a.reviewed_by = "applied", body.pitch, None, None
    else:
        a = CampaignApplication(campaign_id=c.id, partner_id=p.id, pitch=body.pitch, status="applied")
        db.add(a)
    db.commit()
    return {"id": a.id, "status": a.status}


@router.post("/applications/{app_id}/withdraw")
def withdraw(app_id: int, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    a = db.query(CampaignApplication).filter_by(id=app_id, partner_id=p.id).one_or_none()
    if not a:
        raise HTTPException(404, "Not found")
    if a.status not in {"applied", "under_review"}:
        raise HTTPException(409, f"Cannot withdraw an application that is {a.status}")
    a.status = "withdrawn"
    db.commit()
    return {"id": a.id, "status": a.status}


@router.get("/applications")
def my_applications(p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    rows = db.query(CampaignApplication).filter_by(partner_id=p.id).order_by(CampaignApplication.id.desc()).all()
    return {"items": [{"id": a.id, "status": a.status, "pitch": a.pitch, "created_at": dt(a.created_at),
                       "reviewed_at": dt(a.reviewed_at), "campaign": {"id": a.campaign.id, "name": a.campaign.name}}
                      for a in rows]}  # internal_notes intentionally excluded


class InviteDecisionIn(BaseModel):
    action: Literal["accept", "decline"]


@router.post("/campaigns/{cid}/invitation")
def invitation(cid: int, body: InviteDecisionIn, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    a = access.assignment(db, cid, p.id)
    if not a or a.status != "invited":
        raise HTTPException(404, "No pending invitation")
    a.status = "active" if body.action == "accept" else "declined"
    db.commit()
    return {"status": a.status}


# ---------------------------------------------------------------- my campaigns & links
@router.get("/my-campaigns")
def my_campaigns(p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    rows = db.query(CampaignAssignment).filter(CampaignAssignment.partner_id == p.id,
                                               CampaignAssignment.status.in_(["active", "invited"])).all()
    stats = {r["id"]: r for r in pcampaigns(db, pf(db, partner_ids=[p.id]))}
    out = []
    for a in rows:
        c = a.campaign
        if c.status in {"draft", "archived"}:
            continue
        ok, why = access.can_promote(db, c, p)
        links = db.query(ReferralLink).filter_by(campaign_id=c.id, partner_id=p.id).all()
        out.append({**(campaign_out(c) if a.status == "active" else campaign_public_summary(c)),
                    "assignment_status": a.status, "can_promote": ok, "promote_note": None if ok else why,
                    "stats": stats.get(c.id), "links": [link_out(l) for l in links]})
    return {"items": out}


@router.post("/campaigns/{cid}/links", status_code=201)
def generate_links(cid: int, request: Request, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    c = _own_campaign(db, cid, p)
    ok, why = access.can_promote(db, c, p)
    if not ok:
        raise HTTPException(403, why)
    out = []
    for channel in ("link", "qr"):
        l = db.query(ReferralLink).filter_by(campaign_id=c.id, partner_id=p.id, channel=channel).one_or_none()
        if not l:
            for _ in range(5):
                try:
                    with db.begin_nested():
                        l = ReferralLink(code=new_referral_code(), partner_id=p.id, campaign_id=c.id, channel=channel)
                        db.add(l)
                        db.flush()
                        if channel == "qr":
                            l.qr_reference = f"QR_{c.campaign_code}_{p.partner_code}"
                    break
                except IntegrityError:
                    l = db.query(ReferralLink).filter_by(campaign_id=c.id, partner_id=p.id, channel=channel).one_or_none()
                    if l:
                        break
        out.append(l)
    db.commit()
    return {"items": [link_out(l) for l in out]}


@router.post("/links/{link_id}/regenerate")
def regenerate_link(link_id: int, request: Request, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    """Issues a new code for this link (the old URL / printed QR stops working). History is kept:
    past clicks retain their original referral_code."""
    l = db.query(ReferralLink).filter_by(id=link_id, partner_id=p.id).one_or_none()
    if not l:
        raise HTTPException(404, "Not found")
    ok, why = access.can_promote(db, l.campaign, p)
    if not ok:
        raise HTTPException(403, why)
    old = l.code
    for _ in range(5):
        try:
            with db.begin_nested():
                l.code = new_referral_code()
                db.flush()
            break
        except IntegrityError:
            continue
    audit(db, p.user, "partner.link_regenerated", "partner", p.id, {"link_id": l.id, "old_code": old, "new_code": l.code}, request)
    db.commit()
    return link_out(l)


@router.get("/links")
def my_links(p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    rows = db.query(ReferralLink).filter_by(partner_id=p.id).order_by(ReferralLink.id.desc()).all()
    clicks = dict(db.query(ClickEvent.referral_link_id, func.count(ClickEvent.id))
                  .filter(ClickEvent.referral_link_id.in_([l.id for l in rows] or [-1]), ClickEvent.status == "valid")
                  .group_by(ClickEvent.referral_link_id).all())
    return {"items": [{**link_out(l), "clicks": clicks.get(l.id, 0),
                       "can_promote": access.can_promote(db, l.campaign, p)[0]} for l in rows]}


@router.get("/links/{link_id}/qr.{fmt}")
def qr(link_id: int, fmt: Literal["png", "svg"], download: bool = False, p: Partner = Depends(require_promoter),
       db: Session = Depends(get_db)):
    l = db.query(ReferralLink).filter_by(id=link_id, partner_id=p.id).one_or_none()
    if not l:
        raise HTTPException(404, "Not found")
    import segno
    from ..services.tracking import referral_url

    q = segno.make(referral_url(l.code), error="m")
    buf = io.BytesIO()
    if fmt == "png":
        q.save(buf, kind="png", scale=12, border=3, dark="#174A80", light="#FFFFFF")
        mt = "image/png"
    else:
        q.save(buf, kind="svg", scale=10, border=3, dark="#174A80", light="#FFFFFF", xmldecl=False)
        mt = "image/svg+xml"
    headers = {"Cache-Control": "private, max-age=3600"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="trusttrack_{l.campaign.campaign_code}_{l.code}.{fmt}"'
    return Response(buf.getvalue(), media_type=mt, headers=headers)


# ---------------------------------------------------------------- performance, earnings, payouts
@router.get("/conversions")
def my_conversions(campaign_id: int | None = None, status: str | None = None, page: int = 1,
                   p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    ids = scope_ids(db, p)
    q = db.query(Conversion).filter(Conversion.partner_id.in_(ids))
    if not show_pending(db):
        q = q.filter(Conversion.status.in_(SUCCESS))
    if campaign_id:
        q = q.filter(Conversion.campaign_id == campaign_id)
    if status:
        q = q.filter(Conversion.status == status)
    total = q.count()
    rows = q.order_by(Conversion.id.desc()).offset((page - 1) * 50).limit(50).all()
    return {"total": total, "items": [{**conversion_partner_out(v), "partner_code": v.partner.partner_code} for v in rows]}


@router.get("/performance")
def performance(campaign_id: int | None = None, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    f = pf(db, partner_ids=scope_ids(db, p), campaign_id=campaign_id)
    out = {"kpis": pkpis(db, f), "timeseries": analytics.timeseries(db, f, days=60),
           "campaigns": pcampaigns(db, f), "events": analytics.by_event(db, f)}
    if p.kind == "agency":
        rows = analytics.by_partner(db, f, limit=500)
        out["members"] = [{k: r[k] for k in ("id", "partner_code", "name", "kind", "clicks", "conversions",
                                             "earnings", "conversion_rate")} for r in rows]  # no avg_risk
    return out


def _financial_guard(request: Request, db: Session):
    if impersonation_of(request) and not perms.has(db, request.state.impersonator, "partners.view_financial"):
        raise HTTPException(403, "Your admin role cannot view this partner's financial information")


@router.get("/earnings")
def earnings(request: Request, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    _financial_guard(request, db)
    ids = scope_ids(db, p)
    rows = db.query(Earning.status, func.coalesce(func.sum(Earning.amount), 0)).filter(Earning.partner_id.in_(ids)) \
        .group_by(Earning.status).all()
    by = {s: float(a) for s, a in rows}
    payable_unbatched = db.query(func.coalesce(func.sum(Earning.amount), 0)).filter(
        Earning.partner_id.in_(ids), Earning.status == "approved", Earning.payout_id.is_(None)).scalar()
    in_payout = db.query(func.coalesce(func.sum(Earning.amount), 0)).filter(
        Earning.partner_id.in_(ids), Earning.status == "approved", Earning.payout_id.isnot(None)).scalar()
    f = pf(db, partner_ids=ids)
    if show_pending(db):
        summary = {"pending": by.get("pending", 0.0), "approved": by.get("approved", 0.0),
                   "paid": by.get("paid", 0.0), "available_for_payout": float(payable_unbatched),
                   "processing_payout": float(in_payout),
                   "total": by.get("pending", 0.0) + by.get("approved", 0.0) + by.get("paid", 0.0)}
    else:  # only money that is earned (approved) or already paid
        summary = {"total": by.get("approved", 0.0) + by.get("paid", 0.0), "paid": by.get("paid", 0.0)}
    summary["show_pending"] = show_pending(db)
    return {"summary": summary, "by_campaign": pcampaigns(db, f), "timeseries": analytics.timeseries(db, f, days=60)}


@router.get("/payouts")
def payouts(request: Request, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    _financial_guard(request, db)
    ids = scope_ids(db, p)
    q = db.query(Payout).filter(Payout.partner_id.in_(ids))
    if not show_pending(db):
        q = q.filter(Payout.status == "paid")  # processing payouts stay internal until completed
    rows = q.order_by(Payout.id.desc()).all()
    return {"items": [{"payout_code": x.payout_code, "amount": float(x.amount), "status": x.status, "method": x.method,
                       "reference": x.reference, "partner_code": x.partner.partner_code,
                       "created_at": dt(x.created_at), "paid_at": dt(x.paid_at)} for x in rows]}


# ---------------------------------------------------------------- profile
class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=160)
    phone: str | None = Field(None, max_length=40)
    organization: str | None = Field(None, max_length=200)
    city: str | None = Field(None, max_length=120)
    social_handle: str | None = Field(None, max_length=200)
    audience_size: int | None = Field(None, ge=0)
    bio: str | None = Field(None, max_length=2000)
    state: str | None = Field(None, max_length=120)
    country: str | None = Field(None, max_length=80)
    department: str | None = Field(None, max_length=160)
    course: str | None = Field(None, max_length=160)
    year_of_study: int | None = Field(None, ge=1, le=10)
    graduation_year: int | None = Field(None, ge=1950, le=2100)
    designation: str | None = Field(None, max_length=160)
    payout_method: Literal["upi", "bank_transfer"] | None = None
    payout_details: dict | None = None


@router.get("/profile")
def profile(p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    u = p.user
    pd = p.payout_details or {}
    masked = {k: (v[:2] + "•" * max(0, len(v) - 4) + v[-2:] if isinstance(v, str) and len(v) > 4 else v) for k, v in pd.items()}
    return {"name": u.name, "email": u.email, "public_id": u.public_id, "role": u.role, "partner_code": p.partner_code,
            "partner_type": p.partner_type, "kind": p.kind, "phone": p.phone, "organization": p.organization,
            "city": p.city, "social_handle": p.social_handle, "audience_size": p.audience_size, "bio": p.bio,
            "state": p.state, "country": p.country, "department": p.department, "course": p.course,
            "year_of_study": p.year_of_study, "graduation_year": p.graduation_year, "designation": p.designation,
            "email_verified": p.user.email_verified_at is not None,
            "payout_method": p.payout_method, "payout_details_masked": masked,
            "agency": {"name": p.agency.name, "agency_code": p.agency.agency_code} if p.agency else None,
            "created_at": dt(p.created_at)}


@router.put("/profile")
def update_profile(body: ProfileIn, request: Request, p: Partner = Depends(require_promoter), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_none=True)
    if impersonation_of(request) and ("payout_method" in data or "payout_details" in data):
        # payout controls cannot be bypassed through impersonation
        raise HTTPException(403, "Payout details cannot be changed during impersonation")
    if "name" in data:
        p.user.name = data.pop("name")
    if "payout_details" in data:
        pdx = {k: str(v)[:120] for k, v in data["payout_details"].items()
               if k in {"upi_id", "account_name", "account_number", "ifsc", "bank_name"}}
        data["payout_details"] = pdx
    for k, v in data.items():
        setattr(p, k, v)
    db.commit()
    return profile(p, db)


# ---------------------------------------------------------------- agency owner: members
agency = APIRouter(prefix="/api/portal/agency", tags=["agency"])


class MemberInviteIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    title: str | None = Field(None, max_length=120)


@agency.get("/members")
def members(owner: Partner = Depends(require_agency_owner), db: Session = Depends(get_db)):
    rows = db.query(AgencyMember).filter_by(agency_id=owner.agency_id).all()
    stats = {r["id"]: r for r in analytics.by_partner(db, pf(db, partner_ids=[m.partner_id for m in rows]), limit=1000)}
    out = []
    for m in rows:
        asg = db.query(CampaignAssignment).filter_by(partner_id=m.partner_id).filter(CampaignAssignment.status == "active").all()
        s = stats.get(m.partner_id) or {}
        out.append({"id": m.id, "partner_id": m.partner_id, "partner_code": m.partner.partner_code, "name": m.user.name,
                    "email": m.user.email, "title": m.title, "status": m.status,
                    "campaigns": [{"id": a.campaign_id, "name": a.campaign.name} for a in asg],
                    "clicks": s.get("clicks", 0), "conversions": s.get("conversions", 0), "earnings": s.get("earnings", 0.0)})
    return {"items": out}


@agency.post("/members", status_code=201)
def invite_member(body: MemberInviteIn, request: Request, owner: Partner = Depends(require_agency_owner),
                  db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "A user with this email already exists")
    u = User(email=email, name=body.name, role="agency_member", status="invited")
    db.add(u)
    db.flush()
    mp = Partner(user_id=u.id, kind="agency_member", partner_type="agency", agency_id=owner.agency_id)
    db.add(mp)
    db.flush()
    mp.partner_code = f"AFF_{mp.id:04d}"
    u.public_id = f"AGM_{mp.id:04d}"
    db.add(AgencyMember(agency_id=owner.agency_id, user_id=u.id, partner_id=mp.id, title=body.title, status="invited"))
    raw = issue_reset(db, u, hours=72, purpose="invite")
    audit(db, owner.user, "agency.member_invite", "user", u.id, {"agency_id": owner.agency_id}, request)
    db.commit()
    out = {"message": "Invitation created", "partner_code": mp.partner_code}
    s = get_settings()
    if s.enable_demo and not s.smtp_host:
        out["dev_invite_link"] = f"{s.frontend_url}/accept-invite?token={raw}"
    return out


@agency.delete("/members/{mid}")
def remove_member(mid: int, request: Request, owner: Partner = Depends(require_agency_owner), db: Session = Depends(get_db)):
    m = db.query(AgencyMember).filter_by(id=mid, agency_id=owner.agency_id).one_or_none()
    if not m:
        raise HTTPException(404, "Not found")
    m.status = "removed"
    m.user.status = "suspended"
    m.user.token_version += 1
    for a in db.query(CampaignAssignment).filter_by(partner_id=m.partner_id).all():
        a.status = "removed"
    audit(db, owner.user, "agency.member_remove", "user", m.user_id, None, request)
    db.commit()
    return {"ok": True}


class MemberCampaignIn(BaseModel):
    campaign_id: int


@agency.post("/members/{mid}/campaigns")
def assign_member(mid: int, body: MemberCampaignIn, request: Request, owner: Partner = Depends(require_agency_owner),
                  db: Session = Depends(get_db)):
    m = db.query(AgencyMember).filter_by(id=mid, agency_id=owner.agency_id).one_or_none()
    if not m or m.status == "removed":
        raise HTTPException(404, "Member not found")
    oa = access.assignment(db, body.campaign_id, owner.id)
    if not oa or oa.status != "active":
        raise HTTPException(403, "Your agency is not approved for this campaign")
    a = access.assignment(db, body.campaign_id, m.partner_id)
    if a:
        a.status, a.source = "active", "agency"
    else:
        db.add(CampaignAssignment(campaign_id=body.campaign_id, partner_id=m.partner_id, source="agency",
                                  status="active", assigned_by=owner.user_id))
    audit(db, owner.user, "agency.member_assign", "campaign", body.campaign_id, {"member_partner_id": m.partner_id}, request)
    db.commit()
    return {"ok": True}


@agency.delete("/members/{mid}/campaigns/{cid}")
def unassign_member(mid: int, cid: int, request: Request, owner: Partner = Depends(require_agency_owner),
                    db: Session = Depends(get_db)):
    m = db.query(AgencyMember).filter_by(id=mid, agency_id=owner.agency_id).one_or_none()
    if not m:
        raise HTTPException(404, "Member not found")
    a = access.assignment(db, cid, m.partner_id)
    if a:
        a.status = "removed"
    audit(db, owner.user, "agency.member_unassign", "campaign", cid, {"member_partner_id": m.partner_id}, request)
    db.commit()
    return {"ok": True}
