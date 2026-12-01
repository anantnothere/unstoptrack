"""Partner Management (Main Admin + permissioned Mini Admins) and admin impersonation."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import _session_user, end_session, require_admin, require_any_admin, require_perm
from ..models import (
    AdminAuditLog,
    Agency,
    Campaign,
    CampaignApplication,
    CampaignAssignment,
    ClickEvent,
    Conversion,
    EmailToken,
    Earning,
    FraudCase,
    ImpersonationSession,
    LoginEvent,
    Partner,
    PartnerNote,
    Payout,
    ReferralLink,
    User,
)
from ..security import IMP_COOKIE, create_impersonation_token, decode_impersonation_token, hash_token, new_public_code, new_reset_token
from ..serializers import dt, link_out
from ..services import access, analytics
from ..services import permissions as perms
from ..services.common import audit, get_setting, now
from .auth import send_mail

router = APIRouter(prefix="/api/admin/partners", tags=["partner-management"])
imp_router = APIRouter(tags=["impersonation"])

INDIVIDUAL_TYPES = {"ambassador", "student_ambassador", "affiliate", "influencer", "other"}
EDITABLE = ["name", "phone", "organization", "department", "course", "year_of_study", "graduation_year", "city",
            "state", "country", "designation", "partner_type", "social_handle", "audience_size", "bio", "photo_url"]


def _get_partner(db: Session, admin: User, pid: int) -> Partner:
    p = db.get(Partner, pid)
    # out-of-scope partners are indistinguishable from missing ones
    if not p or not perms.in_scope(db, admin, pid):
        raise HTTPException(404, "Partner not found")
    return p


def mask_email(e: str | None) -> str | None:
    if not e or "@" not in e:
        return e
    local, dom = e.split("@", 1)
    return (local[:2] + "•" * max(1, len(local) - 2)) + "@" + dom


def mask_value(v) -> str | None:
    if v is None:
        return None
    s = str(v)
    return "•" * max(0, len(s) - 4) + s[-4:] if len(s) > 4 else "••••"


def _stats(db: Session, ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    conv = dict((pid, (n, amt)) for pid, n, amt in db.query(
        Conversion.partner_id, func.count(Conversion.id),
        func.coalesce(func.sum(Conversion.commission_amount), 0)).filter(
        Conversion.partner_id.in_(ids), Conversion.status.in_(["approved", "paid"])).group_by(Conversion.partner_id).all()) \
        if ids else {}
    camps = dict(db.query(CampaignAssignment.partner_id, func.count(CampaignAssignment.id)).filter(
        CampaignAssignment.partner_id.in_(ids), CampaignAssignment.status == "active").group_by(CampaignAssignment.partner_id).all())
    return {pid: {"successful_referrals": conv.get(pid, (0, 0))[0], "earnings": float(conv.get(pid, (0, 0))[1]),
                  "active_campaigns": camps.get(pid, 0)} for pid in ids}


def directory_row(p: Partner, granted: set[str], st: dict) -> dict:
    u = p.user
    personal, edu = "partners.view_personal" in granted, "partners.view_education" in granted
    row = {"id": p.id, "partner_code": p.partner_code, "name": u.name, "status": u.status, "kind": p.kind,
           "partner_type": p.partner_type, "agency_name": p.agency.name if p.agency else None,
           "created_at": dt(p.created_at), "last_login_at": dt(u.last_login_at),
           "email": u.email if personal else mask_email(u.email), "phone": p.phone if personal else mask_value(p.phone),
           "city": p.city if personal else None, "state": p.state if personal else None,
           "organization": p.organization if edu else None, "department": p.department if edu else None,
           "campaign_participation": st.get("active_campaigns") if "partners.view_campaigns" in granted else None,
           "successful_referrals": st.get("successful_referrals") if "partners.view_referrals" in granted else None,
           "earnings": st.get("earnings") if "partners.view_financial" in granted else None}
    # legacy fields used by other admin screens (campaign assignment dialog, filters)
    row["user_id"] = u.id
    row["stats"] = {"conversions": st.get("successful_referrals", 0)} if "partners.view_referrals" in granted else None
    return row


def _directory_query(db: Session, admin: User, q, status, partner_type, kind, campaign_id, college,
                     registered_from, registered_to, agency_id):
    query = db.query(Partner).join(User, User.id == Partner.user_id)
    cond = perms.scope_filter(db, admin)
    if cond is not None:
        query = query.filter(cond)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(User.name.ilike(like), User.email.ilike(like), Partner.partner_code.ilike(like),
                                 User.public_id.ilike(like)))
    if status:
        query = query.filter(User.status == status)
    elif not kind:
        query = query.filter(User.status != "removed")
    if partner_type:
        query = query.filter(Partner.partner_type == partner_type)
    if kind:
        query = query.filter(Partner.kind == kind)
    else:
        query = query.filter(Partner.kind != "agency")
    if agency_id:
        query = query.filter(Partner.agency_id == agency_id)
    if college:
        query = query.filter(Partner.organization.ilike(f"%{college}%"))
    if campaign_id:
        query = query.filter(Partner.id.in_(db.query(CampaignAssignment.partner_id).filter(
            CampaignAssignment.campaign_id == campaign_id, CampaignAssignment.status.in_(["active", "invited", "visible"]))))
    for val, op in ((registered_from, ">="), (registered_to, "<")):
        if val:
            try:
                d = datetime.fromisoformat(val)
            except ValueError:
                raise HTTPException(422, f"Invalid date {val}")
            d = d if d.tzinfo else d.replace(tzinfo=now().tzinfo)
            if op == "<" and len(val) == 10:
                d += timedelta(days=1)
            query = query.filter(Partner.created_at >= d if op == ">=" else Partner.created_at < d)
    return query


@router.get("")
def directory(q: str | None = None, status: str | None = None, partner_type: str | None = None, kind: str | None = None,
              campaign_id: int | None = None, college: str | None = None, registered_from: str | None = None,
              registered_to: str | None = None, agency_id: int | None = None,
              sort: Literal["registered_desc", "registered_asc", "name", "last_login"] = "registered_desc",
              page: int = 1, page_size: int = Query(50, ge=1, le=500),
              admin: User = Depends(require_perm("partners.view_directory")), db: Session = Depends(get_db)):
    query = _directory_query(db, admin, q, status, partner_type, kind, campaign_id, college, registered_from,
                             registered_to, agency_id)
    order = {"registered_desc": Partner.created_at.desc(), "registered_asc": Partner.created_at.asc(),
             "name": User.name.asc(), "last_login": User.last_login_at.desc().nullslast()}[sort]
    total = query.count()
    rows = query.order_by(order, Partner.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    granted = perms.permissions_of(db, admin)
    st = _stats(db, [p.id for p in rows])
    return {"total": total, "items": [directory_row(p, granted, st.get(p.id, {})) for p in rows],
            "permissions": sorted(granted)}


@router.get("/export.csv")
def export(request: Request, q: str | None = None, status: str | None = None, partner_type: str | None = None,
           kind: str | None = None, campaign_id: int | None = None, college: str | None = None,
           registered_from: str | None = None, registered_to: str | None = None,
           admin: User = Depends(require_perm("partners.export")), db: Session = Depends(get_db)):
    if not perms.has(db, admin, "partners.view_directory"):
        raise HTTPException(403, "Missing permission: partners.view_directory")
    rows = _directory_query(db, admin, q, status, partner_type, kind, campaign_id, college, registered_from,
                            registered_to, None).order_by(Partner.created_at.desc()).limit(50000).all()
    granted = perms.permissions_of(db, admin)
    st = _stats(db, [p.id for p in rows])
    data = [directory_row(p, granted, st.get(p.id, {})) for p in rows]
    cols = ["partner_code", "name", "email", "phone", "organization", "department", "city", "state", "created_at",
            "partner_type", "status", "campaign_participation", "successful_referrals", "earnings", "last_login_at"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in data:
        w.writerow(["" if r[c] is None else ("'" + str(r[c]) if str(r[c])[:1] in "=+-@" else r[c]) for c in cols])
    audit(db, admin, "partner.directory_exported", "partner", None, {"rows": len(data), "columns": cols}, request)
    db.commit()
    return StreamingResponse(io.BytesIO(buf.getvalue().encode()), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="trusttrack_partners.csv"'})


# ---------------------------------------------------------------- profile
def _activity(db: Session, p: Partner, limit: int = 100) -> list[dict]:
    rows = db.query(AdminAuditLog).filter(or_(
        (AdminAuditLog.entity_type == "partner") & (AdminAuditLog.entity_id == str(p.id)),
        (AdminAuditLog.entity_type == "user") & (AdminAuditLog.entity_id == str(p.user_id)),
    )).order_by(AdminAuditLog.id.desc()).limit(limit).all()
    return [{"action": r.action, "actor": r.actor_label, "details": r.details, "created_at": dt(r.created_at)} for r in rows]


@router.get("/{pid}")
def profile(pid: int, request: Request, admin: User = Depends(require_perm("partners.view_profile")),
            db: Session = Depends(get_db)):
    p = _get_partner(db, admin, pid)
    u = p.user
    g = perms.permissions_of(db, admin)
    out: dict = {"id": p.id, "partner_code": p.partner_code, "name": u.name, "status": u.status, "kind": p.kind,
                 "permissions": sorted(g), "is_main_admin": perms.is_main_admin(admin)}
    if "partners.view_personal" in g:
        out["personal"] = {"name": u.name, "email": u.email, "phone": p.phone, "photo_url": p.photo_url,
                           "registered_at": dt(p.created_at), "date_of_birth": None, "gender": None,
                           "city": p.city, "state": p.state, "country": p.country, "social_handle": p.social_handle,
                           "audience_size": p.audience_size, "bio": p.bio}
    if "partners.view_education" in g:
        out["education"] = {"organization": p.organization, "department": p.department, "course": p.course,
                            "year_of_study": p.year_of_study, "graduation_year": p.graduation_year,
                            "designation": p.designation}
    status_hist = [a for a in _activity(db, p, 300) if a["action"].split(".")[-1] in
                   {"approve", "reject", "suspend", "reactivate", "suspended", "reactivated", "removed", "restored", "approved", "rejected"}]
    out["account"] = {
        "partner_code": p.partner_code, "public_id": u.public_id, "account_type": p.partner_type, "kind": p.kind,
        "agency": {"id": p.agency.id, "name": p.agency.name, "code": p.agency.agency_code} if p.agency else None,
        "registered_at": dt(p.created_at), "status": u.status,
        "email_verified": u.email_verified_at is not None, "email_verified_at": dt(u.email_verified_at),
        "phone_verified": p.phone_verified_at is not None,
        "auth_provider": u.auth_provider,
        "google_auth": "Not linked: Google sign-in is not enabled on TrustTrack (password accounts only)",
        "last_login_at": dt(u.last_login_at), "removed_at": dt(p.removed_at), "removal_reason": p.removal_reason,
        "status_history": status_hist,
        "eligible_partner_type": p.partner_type,
    }
    if "partners.view_campaigns" in g:
        assigns = db.query(CampaignAssignment).filter_by(partner_id=p.id).all()
        apps = db.query(CampaignApplication).filter_by(partner_id=p.id).all()
        per = {r["id"]: r for r in analytics.by_campaign(db, analytics.Filters(partner_ids=[p.id]))}
        def cstate(c: Campaign, a_status: str) -> str:
            if a_status == "blocked":
                return "restricted"
            if c.status in {"ended", "archived"} or (c.end_at and c.end_at < now()):
                return "completed"
            return "active" if a_status == "active" else a_status
        out["campaigns"] = {
            "applications": [{"id": a.id, "campaign_id": a.campaign_id, "campaign_name": a.campaign.name, "status": a.status,
                              "created_at": dt(a.created_at)} for a in apps],
            "assignments": [{"campaign_id": a.campaign_id, "campaign_name": a.campaign.name, "campaign_code": a.campaign.campaign_code,
                             "status": a.status, "state": cstate(a.campaign, a.status), "source": a.source,
                             "in_scope": perms.campaign_in_scope(db, admin, a.campaign_id),
                             "referrals": per.get(a.campaign_id, {}).get("approved", 0),
                             "conversions": per.get(a.campaign_id, {}).get("conversions", 0),
                             "earnings": per.get(a.campaign_id, {}).get("earnings", 0.0) if "partners.view_financial" in g else None}
                            for a in assigns],
        }
    if "partners.view_referrals" in g:
        links = db.query(ReferralLink).filter_by(partner_id=p.id).all()
        clicks = dict(db.query(ClickEvent.referral_link_id, func.count(ClickEvent.id)).filter(
            ClickEvent.referral_link_id.in_([l.id for l in links] or [-1]), ClickEvent.status == "valid")
            .group_by(ClickEvent.referral_link_id).all())
        k = analytics.kpis(db, analytics.Filters(partner_ids=[p.id]), admin=False)
        out["referrals"] = {
            "links": [{**link_out(l), "clicks": clicks.get(l.id, 0), "qr_reference": l.qr_reference} for l in links],
            "successful_referrals": k["successful_conversions"], "total_clicks": k["total_clicks"],
            "attribution": {"pending": k["pending_conversions"], "approved": k["approved_conversions"],
                            "paid": k["paid_conversions"], "rejected": k["rejected_conversions"],
                            "reversed": k["reversed_conversions"], "conversion_rate": k["conversion_rate"]},
        }
    if "partners.view_financial" in g:
        e = dict(db.query(Earning.status, func.coalesce(func.sum(Earning.amount), 0)).filter(Earning.partner_id == p.id)
                 .group_by(Earning.status).all())
        pays = db.query(Payout).filter_by(partner_id=p.id).order_by(Payout.id.desc()).all()
        pd = p.payout_details or {}
        out["financial"] = {
            "eligible_earnings": float(e.get("approved", 0)) + float(e.get("paid", 0)),
            "pending_earnings": float(e.get("pending", 0)), "paid": float(e.get("paid", 0)),
            "payouts": [{"payout_code": x.payout_code, "amount": float(x.amount), "status": x.status, "reference": x.reference,
                         "created_at": dt(x.created_at), "paid_at": dt(x.paid_at)} for x in pays],
            "payout_method": p.payout_method,
            "payout_details_masked": {k: mask_value(v) for k, v in pd.items()},
            "payout_verified": any(x.status == "paid" for x in pays),
            "can_reveal": perms.is_main_admin(admin),
        }
    out["activity"] = {
        "events": _activity(db, p),
        "logins": [{"success": l.success, "detail": l.detail, "created_at": dt(l.created_at)}
                   for l in db.query(LoginEvent).filter_by(user_id=u.id).order_by(LoginEvent.id.desc()).limit(30)],
        "notes": [{"id": n.id, "body": n.body, "author": (db.get(User, n.author_id).name if n.author_id else "system"),
                   "created_at": dt(n.created_at)} for n in db.query(PartnerNote).filter_by(partner_id=p.id).order_by(PartnerNote.id.desc())],
    }
    if perms.is_main_admin(admin):  # fraud intelligence stays Main-Admin only
        out["fraud_cases"] = [{"id": c.id, "case_code": c.case_code, "risk_score": c.risk_score, "risk_level": c.risk_level,
                               "status": c.status, "title": c.title}
                              for c in db.query(FraudCase).filter_by(partner_id=p.id).order_by(FraudCase.id.desc())]
    if "partners.assign_campaigns" in g:
        out["assignable_campaigns"] = [{"id": c.id, "name": c.name, "visibility": c.visibility}
                                       for c in db.query(Campaign).filter(Campaign.status.in_(["active", "paused"])).order_by(Campaign.id)
                                       if perms.campaign_in_scope(db, admin, c.id) and access.eligible_by_type(c, p)]
    out["impersonation_history"] = [
        {"session_code": s.session_code, "admin": s.admin.name, "mode": s.mode, "reason": s.reason,
         "started_at": dt(s.started_at), "ended_at": dt(s.ended_at), "end_reason": s.end_reason, "actions": s.action_count}
        for s in db.query(ImpersonationSession).filter_by(target_partner_id=p.id).order_by(ImpersonationSession.id.desc()).limit(20)]
    audit(db, admin, "partner.profile_viewed", "partner", p.id, {"partner_code": p.partner_code}, request)
    db.commit()
    return out


@router.get("/{pid}/payout-details")
def reveal_payout(pid: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Unmasked payout identifiers: Main Admin only, always audited."""
    p = _get_partner(db, admin, pid)
    audit(db, admin, "partner.payout_details_revealed", "partner", p.id, None, request)
    db.commit()
    return {"payout_method": p.payout_method, "payout_details": p.payout_details or {}}


# ---------------------------------------------------------------- edit
class EditIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    name: str | None = Field(None, min_length=2, max_length=160)
    phone: str | None = Field(None, max_length=40)
    organization: str | None = Field(None, max_length=200)
    department: str | None = Field(None, max_length=160)
    course: str | None = Field(None, max_length=160)
    year_of_study: int | None = Field(None, ge=1, le=10)
    graduation_year: int | None = Field(None, ge=1950, le=2100)
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    country: str | None = Field(None, max_length=80)
    designation: str | None = Field(None, max_length=160)
    partner_type: str | None = None
    social_handle: str | None = Field(None, max_length=200)
    audience_size: int | None = Field(None, ge=0)
    bio: str | None = Field(None, max_length=2000)
    photo_url: str | None = Field(None, max_length=1000)


@router.put("/{pid}")
def edit(pid: int, body: EditIn, request: Request, admin: User = Depends(require_perm("partners.edit")),
         db: Session = Depends(get_db)):
    p = _get_partner(db, admin, pid)
    data = body.model_dump(exclude_unset=True)
    reason = data.pop("reason")
    if "partner_type" in data:
        if p.kind != "individual":
            raise HTTPException(422, "Account type of agency accounts cannot be changed here")
        if data["partner_type"] not in INDIVIDUAL_TYPES:
            raise HTTPException(422, "Invalid account type")
    if "photo_url" in data and data["photo_url"] and not str(data["photo_url"]).startswith("https://"):
        raise HTTPException(422, "Photo URL must be https")
    changes = {}
    for k, v in data.items():
        old = p.user.name if k == "name" else getattr(p, k)
        if isinstance(v, str):
            v = v.strip() or None
        if old != v:
            changes[k] = {"from": old, "to": v}
            if k == "name":
                p.user.name = v
            else:
                setattr(p, k, v)
    if "phone" in changes:
        p.phone_verified_at = None  # a new number is unverified
    if "partner_type" in changes:
        recheck_eligibility(db, admin, p, request, "account type changed")
    if changes:
        audit(db, admin, "partner.edited", "partner", p.id, {"partner_code": p.partner_code, "reason": reason,
                                                            "changes": changes}, request)
    db.commit()
    return {"changed": list(changes)}


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("/{pid}/notes", status_code=201)
def add_note(pid: int, body: NoteIn, request: Request, admin: User = Depends(require_perm("partners.edit")),
             db: Session = Depends(get_db)):
    p = _get_partner(db, admin, pid)
    db.add(PartnerNote(partner_id=p.id, author_id=admin.id, body=body.body))
    audit(db, admin, "partner.note_added", "partner", p.id, None, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- verification & email change
def _issue_email_token(db: Session, u: User, purpose: str, admin: User, new_email: str | None = None,
                       reason: str | None = None) -> str:
    db.query(EmailToken).filter_by(user_id=u.id, purpose=purpose, used_at=None).update({EmailToken.used_at: now()})
    raw, h = new_reset_token()
    db.add(EmailToken(user_id=u.id, purpose=purpose, new_email=new_email, token_hash=h, requested_by=admin.id,
                      reason=reason, expires_at=now() + timedelta(hours=48)))
    link = f"{get_settings().frontend_url}/verify-email?token={raw}"
    to = new_email or u.email
    try:
        send_mail(to, "Confirm your email for TrustTrack", f"Confirm this email address within 48h:\n\n{link}\n")
    except Exception:
        pass
    return link


class EmailChangeIn(BaseModel):
    new_email: EmailStr
    reason: str = Field(min_length=3, max_length=500)


@router.post("/{pid}/email-change")
def request_email_change(pid: int, body: EmailChangeIn, request: Request,
                         admin: User = Depends(require_perm("partners.edit")), db: Session = Depends(get_db)):
    """Starts the email-change workflow. The address only changes after the owner of the NEW
    inbox clicks the verification link. Nothing changes immediately; no identity provider is touched."""
    p = _get_partner(db, admin, pid)
    new = body.new_email.lower()
    if db.query(User).filter(User.email == new).first():
        raise HTTPException(409, "That email is already in use")
    link = _issue_email_token(db, p.user, "change", admin, new, body.reason)
    audit(db, admin, "partner.email_change_requested", "partner", p.id,
          {"from": p.user.email, "to": new, "reason": body.reason}, request)
    db.commit()
    out = {"message": f"Verification sent to {new}. The email changes only after it is confirmed."}
    if get_settings().enable_demo and not get_settings().smtp_host:
        out["dev_verification_link"] = link
    return out


@router.post("/{pid}/send-verification")
def send_verification(pid: int, request: Request, admin: User = Depends(require_perm("partners.edit")),
                      db: Session = Depends(get_db)):
    p = _get_partner(db, admin, pid)
    link = _issue_email_token(db, p.user, "verify", admin)
    audit(db, admin, "partner.email_verification_sent", "partner", p.id, None, request)
    db.commit()
    out = {"message": "Verification email sent"}
    if get_settings().enable_demo and not get_settings().smtp_host:
        out["dev_verification_link"] = link
    return out


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/{pid}/verify-phone")
def verify_phone(pid: int, body: ReasonIn, request: Request, admin: User = Depends(require_perm("partners.edit")),
                 db: Session = Depends(get_db)):
    """No SMS provider is integrated: phone verification is a recorded manual procedure
    (e.g. call-back) with the verifying admin and reason in the audit log."""
    p = _get_partner(db, admin, pid)
    if not p.phone:
        raise HTTPException(422, "No phone number on file")
    p.phone_verified_at = now()
    audit(db, admin, "partner.phone_verified_manually", "partner", p.id, {"reason": body.reason}, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- status lifecycle
class StatusIn(BaseModel):
    action: Literal["approve", "reject", "suspend", "reactivate", "remove", "restore"]
    reason: str | None = Field(None, max_length=500)
    confirm_partner_code: str | None = None


STATUS_RULES = {
    "approve": ("partners.approve", {"pending"}, "active", "partner.approved"),
    "reject": ("partners.approve", {"pending"}, "rejected", "partner.rejected"),
    "suspend": ("partners.suspend", {"active"}, "suspended", "partner.suspended"),
    "reactivate": ("partners.reactivate", {"suspended", "rejected"}, "active", "partner.reactivated"),
    "remove": ("partners.remove", {"pending", "active", "suspended", "rejected", "invited"}, "removed", "partner.removed"),
    "restore": ("partners.restore", {"removed"}, "active", "partner.restored"),
}


def recheck_eligibility(db: Session, admin: User | None, p: Partner, request: Request | None, why: str) -> list[int]:
    """Campaign access is re-validated, never assumed: drop assignments that are no longer valid."""
    dropped = []
    for a in db.query(CampaignAssignment).filter(CampaignAssignment.partner_id == p.id,
                                                 CampaignAssignment.status.in_(["active", "invited", "visible"])).all():
        c = a.campaign
        if c.status == "archived" or not access.eligible_by_type(c, p):
            a.status = "removed"
            dropped.append(c.id)
    if dropped:
        audit(db, admin, "partner.campaign_access_revalidated", "partner", p.id, {"removed_campaigns": dropped, "why": why}, request)
    return dropped


def end_target_sessions(db: Session, user_id: int, reason: str):
    for s in db.query(ImpersonationSession).filter(ImpersonationSession.target_user_id == user_id,
                                                   ImpersonationSession.ended_at.is_(None)).all():
        end_session(db, s, reason)


@router.get("/{pid}/removal-preview")
def removal_preview(pid: int, admin: User = Depends(require_perm("partners.remove")), db: Session = Depends(get_db)):
    p = _get_partner(db, admin, pid)
    k = analytics.kpis(db, analytics.Filters(partner_ids=[p.id]), admin=False)
    owed = db.query(func.coalesce(func.sum(Earning.amount), 0)).filter(
        Earning.partner_id == p.id, Earning.status.in_(["pending", "approved"])).scalar()
    in_payout = db.query(func.count(Payout.id)).filter(Payout.partner_id == p.id, Payout.status == "processing").scalar()
    return {"partner": {"id": p.id, "partner_code": p.partner_code, "name": p.user.name, "email": p.user.email,
                        "status": p.user.status},
            "campaigns": [{"name": a.campaign.name, "status": a.status} for a in
                          db.query(CampaignAssignment).filter_by(partner_id=p.id).all()],
            "referral_activity": {"clicks": k["total_clicks"], "conversions": k["total_conversions"],
                                  "successful": k["successful_conversions"], "pending": k["pending_conversions"]},
            "outstanding": {"unpaid_commission": float(owed), "payouts_processing": int(in_payout)},
            "what_happens": ["Login is blocked and all sessions are revoked", "Campaign access is withdrawn (not restored automatically)",
                             "Referral links stop attributing new conversions",
                             "Conversions, commission, payouts, audit logs and attribution history are kept",
                             "The account can be restored later"]}


@router.post("/{pid}/status")
def change_status(pid: int, body: StatusIn, request: Request, admin: User = Depends(require_any_admin),
                  db: Session = Depends(get_db)):
    perm, allowed, target, event = STATUS_RULES[body.action]
    if not perms.has(db, admin, perm):
        raise HTTPException(403, f"Missing permission: {perm}")
    p = _get_partner(db, admin, pid)
    u = p.user
    if u.role not in {"partner", "agency", "agency_member"}:
        raise HTTPException(400, "Not a partner account")
    if u.status not in allowed:
        raise HTTPException(409, f"Cannot {body.action} an account that is {u.status}")
    if body.action in {"suspend", "remove", "reject"} and not (body.reason and len(body.reason.strip()) >= 3):
        raise HTTPException(422, "A reason is required")
    if body.action == "remove" and body.confirm_partner_code != p.partner_code:
        raise HTTPException(422, "Type the Partner ID to confirm removal")
    prev = u.status
    u.status = target
    detail = {"partner_code": p.partner_code, "from": prev, "to": target, "reason": body.reason}
    if target in {"suspended", "removed", "rejected"}:
        u.token_version += 1  # revoke every session immediately
        end_target_sessions(db, u.id, "target_inactive")
    if body.action == "remove":
        p.removed_at, p.removal_reason = now(), body.reason
        withdrawn = []
        for a in db.query(CampaignAssignment).filter(CampaignAssignment.partner_id == p.id,
                                                     CampaignAssignment.status.in_(["active", "invited", "visible"])).all():
            a.status = "removed"
            withdrawn.append(a.campaign_id)
        db.query(CampaignApplication).filter(CampaignApplication.partner_id == p.id,
                                             CampaignApplication.status.in_(["applied", "under_review"])) \
            .update({CampaignApplication.status: "withdrawn"}, synchronize_session=False)
        detail["campaign_access_withdrawn"] = withdrawn
    if body.action == "restore":
        p.removed_at = None
        detail["note"] = "Campaign access is NOT restored; reassign or let the partner re-apply."
    if body.action in {"reactivate", "restore"}:
        detail["revalidated_removed"] = recheck_eligibility(db, admin, p, request, body.action)
    if p.kind == "agency" and p.agency:
        p.agency.status = target
    audit(db, admin, event, "partner", p.id, detail, request)
    db.commit()
    return {"status": u.status}


# ---------------------------------------------------------------- campaign access
class AssignIn(BaseModel):
    campaign_id: int
    mode: Literal["direct", "invite", "private"] = "direct"


@router.post("/{pid}/assignments")
def assign(pid: int, body: AssignIn, request: Request, admin: User = Depends(require_perm("partners.assign_campaigns")),
           db: Session = Depends(get_db)):
    p = _get_partner(db, admin, pid)
    c = db.get(Campaign, body.campaign_id)
    if not c or not perms.campaign_in_scope(db, admin, c.id):
        raise HTTPException(404, "Campaign not found")
    if p.user.status != "active":
        raise HTTPException(409, "Only active partners can be assigned")
    if not access.eligible_by_type(c, p):
        raise HTTPException(409, "Partner is not eligible for this campaign")
    if p.kind == "agency_member":
        raise HTTPException(409, "Agency members are assigned by their agency")
    target = {"direct": "active", "invite": "invited", "private": "visible"}[body.mode]
    a = access.assignment(db, c.id, p.id)
    if a:
        a.status, a.source, a.assigned_by = target, body.mode, admin.id
    else:
        db.add(CampaignAssignment(campaign_id=c.id, partner_id=p.id, source=body.mode, status=target, assigned_by=admin.id))
    audit(db, admin, "partner.campaign_assigned", "partner", p.id, {"campaign_id": c.id, "mode": body.mode}, request)
    db.commit()
    return {"ok": True}


@router.delete("/{pid}/assignments/{cid}")
def unassign(pid: int, cid: int, request: Request, restrict: bool = False,
             admin: User = Depends(require_perm("partners.unassign_campaigns")), db: Session = Depends(get_db)):
    """restrict=true marks the campaign as Restricted: the partner cannot see or re-apply to it."""
    p = _get_partner(db, admin, pid)
    if not perms.campaign_in_scope(db, admin, cid):
        raise HTTPException(404, "Campaign not found")
    a = access.assignment(db, cid, p.id)
    if a:
        a.status = "blocked" if restrict else "removed"
    elif restrict:
        db.add(CampaignAssignment(campaign_id=cid, partner_id=p.id, source="restriction", status="blocked", assigned_by=admin.id))
    else:
        raise HTTPException(404, "No assignment")
    audit(db, admin, "partner.campaign_restricted" if restrict else "partner.campaign_unassigned", "partner", p.id,
          {"campaign_id": cid}, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- impersonation
class ImpersonateIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    mode: Literal["view", "manage"] | None = None


@router.post("/{pid}/impersonate")
def start_impersonation(pid: int, body: ImpersonateIn, request: Request, response: Response,
                        admin: User = Depends(require_any_admin), db: Session = Depends(get_db)):
    if getattr(request.state, "impersonation", None):
        raise HTTPException(403, "Already impersonating")
    mode = body.mode or get_setting(db, "impersonation_default_mode") or "view"
    need = "partners.impersonate_manage" if mode == "manage" else "partners.impersonate_view"
    if not perms.has(db, admin, need):
        raise HTTPException(403, f"Missing permission: {need}")
    p = _get_partner(db, admin, pid)
    target = p.user
    if target.role not in {"partner", "agency", "agency_member"}:
        raise HTTPException(403, "Only partner accounts can be impersonated")
    if target.status != "active":
        raise HTTPException(409, f"Cannot impersonate an account that is {target.status}")
    # one impersonation per admin at a time
    for s in db.query(ImpersonationSession).filter_by(admin_user_id=admin.id, ended_at=None).all():
        end_session(db, s, "replaced")
    minutes = max(5, min(int(get_setting(db, "impersonation_max_minutes") or 30), 120))
    sess = ImpersonationSession(session_code=new_public_code("IMP"), admin_user_id=admin.id,
                                admin_token_version=admin.token_version, target_user_id=target.id, target_partner_id=p.id,
                                mode=mode, reason=body.reason.strip(), expires_at=now() + timedelta(minutes=minutes))
    db.add(sess)
    db.flush()
    audit(db, admin, "impersonation.started", "partner", p.id,
          {"session": sess.session_code, "mode": mode, "reason": sess.reason, "partner_code": p.partner_code,
           "expires_at": sess.expires_at}, request)
    db.commit()
    s = get_settings()
    response.set_cookie(IMP_COOKIE, create_impersonation_token(sess.id, admin.id, sess.expires_at), httponly=True,
                        secure=s.cookie_secure, samesite=s.cookie_samesite, max_age=minutes * 60, domain=s.cookie_domain, path="/")
    return {"session": sess.session_code, "mode": mode, "expires_at": dt(sess.expires_at),
            "redirect": "/agency" if target.role in {"agency", "agency_member"} else "/partner"}


@imp_router.post("/api/impersonation/end")
def stop_impersonation(request: Request, response: Response, db: Session = Depends(get_db)):
    """Ends impersonation and restores the admin view. Authenticated by the admin's own session."""
    admin, via_cookie = _session_user(db, request)
    if via_cookie and request.headers.get("x-tt-csrf") != "1":
        raise HTTPException(403, "Missing CSRF header")
    data = decode_impersonation_token(request.cookies.get(IMP_COOKIE) or "")
    redirect = "/admin/partners"
    if data:
        sess = db.get(ImpersonationSession, int(data["sid"]))
        if sess and sess.admin_user_id == admin.id:
            end_session(db, sess, "exited")
            redirect = f"/admin/partners/{sess.target_partner_id}"
    s = get_settings()
    response.delete_cookie(IMP_COOKIE, path="/", domain=s.cookie_domain)
    return {"ok": True, "redirect": redirect}


@imp_router.get("/api/admin/impersonation-sessions")
def impersonation_sessions(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(ImpersonationSession).order_by(ImpersonationSession.id.desc()).limit(200).all()
    return {"items": [{"session_code": s.session_code, "admin": s.admin.name, "admin_id": s.admin.public_id,
                       "partner": s.target.name, "partner_user_id": s.target_user_id, "partner_id": s.target_partner_id,
                       "mode": s.mode, "reason": s.reason, "started_at": dt(s.started_at), "expires_at": dt(s.expires_at),
                       "ended_at": dt(s.ended_at), "end_reason": s.end_reason, "actions": s.action_count} for s in rows]}
