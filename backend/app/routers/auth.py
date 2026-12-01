from __future__ import annotations

import logging
import smtplib
from datetime import timedelta
from email.message import EmailMessage
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import AdminAuditLog, Agency, AgencyMember, EmailToken, ImpersonationSession, LoginEvent, Partner, User
from ..security import (
    IMP_COOKIE,
    SESSION_COOKIE,
    decode_impersonation_token,
    ip_hash,
    client_ip,
    create_session_token,
    hash_password,
    hash_token,
    new_reset_token,
    password_policy_error,
    rate_limiter,
    verify_password,
)
from ..services.common import audit, now

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("trusttrack.auth")

PARTNER_TYPES = {"ambassador", "student_ambassador", "affiliate", "influencer", "other"}


class RegisterIn(BaseModel):
    account_type: Literal["partner", "agency"]
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    partner_type: str = "ambassador"
    phone: str | None = Field(None, max_length=40)
    organization: str | None = Field(None, max_length=200)
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    social_handle: str | None = Field(None, max_length=200)
    audience_size: int | None = Field(None, ge=0, le=1_000_000_000)
    agency_name: str | None = Field(None, max_length=200)
    website: str | None = Field(None, max_length=300)
    bio: str | None = Field(None, max_length=2000)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=8, max_length=128)


def _limit(request: Request, key: str):
    if not rate_limiter.allow(f"auth:{key}:{client_ip(request)}", get_settings().rl_auth_per_min):
        raise HTTPException(429, "Too many attempts. Try again in a minute.")


def user_out(db: Session, u: User, request: Request | None = None) -> dict:
    from ..services import permissions as perms
    out = {"id": u.id, "public_id": u.public_id, "email": u.email, "name": u.name, "role": u.role, "status": u.status}
    if u.role in perms.ADMIN_ROLES:
        out["permissions"] = sorted(perms.permissions_of(db, u))
    sess = getattr(request.state, "impersonation", None) if request else None
    if sess:
        adm = request.state.impersonator
        p = db.query(Partner).filter_by(user_id=u.id).one_or_none()
        out["impersonation"] = {"session": sess.session_code, "mode": sess.mode, "expires_at": sess.expires_at.isoformat(),
                                "reason": sess.reason, "partner_id": sess.target_partner_id,
                                "partner_code": p.partner_code if p else None,
                                "admin": {"name": adm.name, "email": adm.email, "public_id": adm.public_id}}
    p = db.query(Partner).filter_by(user_id=u.id).one_or_none()
    if p:
        out["partner"] = {"id": p.id, "partner_code": p.partner_code, "kind": p.kind, "partner_type": p.partner_type}
        if p.agency_id:
            a = db.get(Agency, p.agency_id)
            out["agency"] = {"id": a.id, "agency_code": a.agency_code, "name": a.name, "status": a.status}
    return out


def set_session_cookie(response: Response, u: User) -> None:
    s = get_settings()
    response.set_cookie(SESSION_COOKIE, create_session_token(u.id, u.role, u.token_version), httponly=True,
                        secure=s.cookie_secure, samesite=s.cookie_samesite, max_age=s.session_hours * 3600,
                        domain=s.cookie_domain, path="/")


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, "register")
    if err := password_policy_error(body.password):
        raise HTTPException(422, err)
    email = body.email.lower()
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "An account with this email already exists")
    if body.account_type == "agency" and not body.agency_name:
        raise HTTPException(422, "Agency name is required")
    role = "partner" if body.account_type == "partner" else "agency"
    u = User(email=email, name=body.name.strip(), role=role, status="pending", password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    agency = None
    if role == "agency":
        agency = Agency(owner_user_id=u.id, name=body.agency_name.strip(), website=body.website,
                        contact_phone=body.phone, city=body.city, description=body.bio, status="pending")
        db.add(agency)
        db.flush()
        agency.agency_code = f"AGENCY_{agency.id:03d}"
        u.public_id = agency.agency_code
    p = Partner(user_id=u.id, kind="agency" if agency else "individual",
                partner_type="agency" if agency else (body.partner_type if body.partner_type in PARTNER_TYPES else "other"),
                agency_id=agency.id if agency else None, phone=body.phone, organization=body.organization,
                city=body.city, state=body.state, social_handle=body.social_handle, audience_size=body.audience_size, bio=body.bio)
    db.add(p)
    db.flush()
    p.partner_code = f"AFF_{p.id:04d}"
    if not agency:
        u.public_id = p.partner_code
    audit(db, u, "account.registered", "user", u.id, {"role": role}, request)
    db.commit()
    return {"message": "Registration received. An administrator will review your account.", "public_id": u.public_id}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _limit(request, "login")
    u = db.query(User).filter_by(email=body.email.lower()).one_or_none()

    def record(success: bool, detail: str):
        if u:
            db.add(LoginEvent(user_id=u.id, success=success, detail=detail, ip_hash=ip_hash(client_ip(request)),
                              user_agent=request.headers.get("user-agent", "")[:300]))
            db.commit()

    if not u or not verify_password(body.password, u.password_hash):
        record(False, "bad_password")
        raise HTTPException(401, "Invalid email or password")
    if u.status == "pending":
        record(False, "pending")
        raise HTTPException(403, "Your account is awaiting administrator approval")
    if u.status != "active":
        record(False, u.status)
        raise HTTPException(403, f"Your account is {u.status}" if u.status != "removed" else "This account has been deactivated")
    u.last_login_at = now()
    record(True, "ok")
    set_session_cookie(response, u)
    return {"user": user_out(db, u)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    data = decode_impersonation_token(request.cookies.get(IMP_COOKIE) or "")
    if data:
        from ..deps import end_session
        sess = db.get(ImpersonationSession, int(data["sid"]))
        if sess:
            end_session(db, sess, "logout")
    response.delete_cookie(IMP_COOKIE, path="/", domain=s.cookie_domain)
    response.delete_cookie(SESSION_COOKIE, path="/", domain=s.cookie_domain)
    return {"ok": True}


@router.post("/logout-all")
def logout_all(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if getattr(request.state, "impersonation", None):
        raise HTTPException(403, "Not permitted during impersonation")
    user.token_version += 1
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", domain=get_settings().cookie_domain)
    return {"ok": True}


@router.get("/me")
def me(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_out(db, user, request)


def send_mail(to: str, subject: str, body: str) -> bool:
    s = get_settings()
    if not s.smtp_host:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password or "")
        smtp.send_message(msg)
    return True


def issue_reset(db: Session, u: User, hours: int = 1, purpose: str = "reset") -> str:
    raw, h = new_reset_token()
    u.reset_token_hash = h
    u.reset_expires_at = now() + timedelta(hours=hours)
    path = "reset-password" if purpose == "reset" else "accept-invite"
    link = f"{get_settings().frontend_url}/{path}?token={raw}"
    sent = False
    try:
        sent = send_mail(u.email, "TrustTrack password" if purpose == "reset" else "You're invited to TrustTrack",
                         f"Use this link within {hours}h:\n\n{link}\n")
    except Exception:
        log.exception("mail delivery failed")
    if not sent:
        log.warning("Email delivery not configured; %s link for user %s generated", purpose, u.id)
    return raw


@router.post("/forgot-password")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, "forgot")
    u = db.query(User).filter_by(email=body.email.lower()).one_or_none()
    out = {"message": "If the account exists, a reset link has been sent."}
    if u and u.status in {"active", "pending"}:
        raw = issue_reset(db, u)
        db.commit()
        if get_settings().enable_demo and not get_settings().smtp_host:
            out["dev_reset_token"] = raw  # development only: no email server configured
    return out


@router.post("/reset-password")
def reset(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, "reset")
    if err := password_policy_error(body.password):
        raise HTTPException(422, err)
    u = db.query(User).filter_by(reset_token_hash=hash_token(body.token)).one_or_none()
    if not u or not u.reset_expires_at or u.reset_expires_at < now():
        raise HTTPException(400, "Reset link is invalid or has expired")
    u.password_hash = hash_password(body.password)
    u.reset_token_hash = None
    u.reset_expires_at = None
    u.token_version += 1  # sign out other sessions
    if u.email_verified_at is None:
        u.email_verified_at = now()  # the link reached this inbox
    if u.status == "invited":  # agency member / mini admin accepting invite
        u.status = "active"
        m = db.query(AgencyMember).filter_by(user_id=u.id).one_or_none()
        if m and m.status == "invited":
            m.status = "active"
    audit(db, u, "account.password_set", "user", u.id, None, request)
    db.commit()
    return {"message": "Password updated. You can now sign in."}


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


@router.post("/verify-email")
def verify_email(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    """Confirms an email verification or an admin-initiated email change (single use, 48h)."""
    _limit(request, "verify")
    t = db.query(EmailToken).filter_by(token_hash=hash_token(body.token)).one_or_none()
    if not t or t.used_at or t.expires_at < now():
        raise HTTPException(400, "Link is invalid or has expired")
    u = db.get(User, t.user_id)
    t.used_at = now()
    detail = {"purpose": t.purpose}
    if t.purpose == "change":
        if db.query(User).filter(User.email == t.new_email, User.id != u.id).first():
            raise HTTPException(409, "That email is already in use")
        detail.update({"from": u.email, "to": t.new_email, "requested_by": t.requested_by, "reason": t.reason})
        u.email = t.new_email
        u.token_version += 1  # sign out sessions bound to the old address
    u.email_verified_at = now()
    p = db.query(Partner).filter_by(user_id=u.id).one_or_none()
    db.add(AdminAuditLog(
        actor_user_id=u.id, actor_label=u.public_id or u.email,
        action="partner.email_changed" if t.purpose == "change" else "partner.email_verified",
        entity_type="partner" if p else "user", entity_id=str(p.id if p else u.id), details=detail))
    db.commit()
    return {"message": "Email address updated and verified." if t.purpose == "change" else "Email address verified."}
