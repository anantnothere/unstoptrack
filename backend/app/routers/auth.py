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
    create_mfa_token,
    decode_impersonation_token,
    decode_mfa_token,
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
from ..services import mfa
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
        out["two_factor"] = {"enabled": mfa.is_enabled(u), "required": mfa.required_for(u)}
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
    email = body.email.lower()
    u = db.query(User).filter_by(email=email).one_or_none()

    def record(success: bool, detail: str):
        if u:
            db.add(LoginEvent(user_id=u.id, success=success, detail=detail, ip_hash=ip_hash(client_ip(request)),
                              user_agent=request.headers.get("user-agent", "")[:300]))
        db.commit()

    # Locked sign-ins are refused before the password is checked, and unknown emails lock the same way.
    if mfa.is_locked(u, email):
        record(False, "locked")
        raise HTTPException(429, LOCKED_MSG)
    if not u or not verify_password(body.password, u.password_hash):
        mfa.record_failure(u, email)
        record(False, "bad_password")
        raise HTTPException(401, "Invalid email or password")
    if u.status == "pending":
        record(False, "pending")
        raise HTTPException(403, "Your account is awaiting administrator approval")
    if u.status != "active":
        record(False, u.status)
        raise HTTPException(403, f"Your account is {u.status}" if u.status != "removed" else "This account has been deactivated")
    if mfa.is_enabled(u):
        record(True, "password_ok_awaiting_code")
        return {"mfa_required": True, "mfa_token": create_mfa_token(u.id, u.token_version)}
    mfa.clear_failures(u)
    u.last_login_at = now()
    record(True, "ok")
    set_session_cookie(response, u)
    return {"user": user_out(db, u)}


LOCKED_MSG = "Too many failed sign-in attempts. Try again in 15 minutes, or reset your password."


class MfaLoginIn(BaseModel):
    mfa_token: str = Field(max_length=1000)
    code: str = Field(max_length=32)


@router.post("/login/mfa")
def login_mfa(body: MfaLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Second step: an authenticator code (or a recovery code) turns the password proof into a session."""
    _limit(request, "login")
    data = decode_mfa_token(body.mfa_token)
    u = db.get(User, int(data["sub"])) if data else None
    if not u or u.token_version != data.get("tv") or u.status != "active" or not mfa.is_enabled(u):
        raise HTTPException(401, "Your sign-in expired. Enter your email and password again.")
    if mfa.is_locked(u, u.email):
        raise HTTPException(429, LOCKED_MSG)
    how = mfa.verify_second_factor(u, body.code)
    ev = dict(user_id=u.id, ip_hash=ip_hash(client_ip(request)), user_agent=request.headers.get("user-agent", "")[:300])
    if not how:
        mfa.record_failure(u, u.email)
        db.add(LoginEvent(success=False, detail="bad_code", **ev))
        db.commit()
        raise HTTPException(401, "That code didn't work. Check the 6-digit code in your authenticator app.")
    mfa.clear_failures(u)
    u.last_login_at = now()
    db.add(LoginEvent(success=True, detail="ok_recovery_code" if how == "recovery" else "ok_2fa", **ev))
    if how == "recovery":
        audit(db, u, "auth.recovery_code_used", "user", u.id, {"left": len(u.recovery_codes or [])}, request)
    db.commit()
    set_session_cookie(response, u)
    return {"user": user_out(db, u), "recovery_codes_left": len(u.recovery_codes or []) if how == "recovery" else None}


# ---------------------------------------------------------------- two-step sign-in management
def _self(request: Request, user: User) -> User:
    if getattr(request.state, "impersonation", None):
        raise HTTPException(403, "Not available while viewing another account")
    return user


class CodeIn(BaseModel):
    code: str = Field(max_length=32)


class DisableIn(CodeIn):
    password: str = Field(max_length=128)


def _status(u: User) -> dict:
    return {"enabled": mfa.is_enabled(u), "required": mfa.required_for(u),
            "enabled_at": u.totp_enabled_at.isoformat() if u.totp_enabled_at else None,
            "recovery_codes_left": len(u.recovery_codes or []) if mfa.is_enabled(u) else 0}


@router.get("/2fa")
def two_factor_status(request: Request, user: User = Depends(get_current_user)):
    return _status(_self(request, user))


@router.post("/2fa/setup")
def two_factor_setup(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    u = _self(request, user)
    if mfa.is_enabled(u):
        raise HTTPException(409, "Two-step sign-in is already on")
    secret = mfa.new_secret()
    u.totp_pending_enc = mfa.encrypt(secret)
    db.commit()
    uri = mfa.provisioning_uri(secret, u.email)
    return {"secret": " ".join(secret[i:i + 4] for i in range(0, len(secret), 4)), "otpauth_uri": uri, "qr": mfa.qr_svg_data_uri(uri)}


@router.post("/2fa/enable")
def two_factor_enable(body: CodeIn, request: Request, response: Response, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    u = _self(request, user)
    secret = mfa.decrypt(u.totp_pending_enc)
    if not secret:
        raise HTTPException(409, "Start the setup again")
    step = mfa.match_step(secret, body.code)
    if step is None:
        raise HTTPException(422, "That code didn't match. Check your phone's time is set automatically, then try the newest code.")
    plain, hashed = mfa.new_recovery_codes()
    u.totp_secret_enc, u.totp_pending_enc = u.totp_pending_enc, None
    u.totp_enabled_at, u.totp_last_step, u.recovery_codes = now(), step, hashed
    u.token_version += 1  # every other session must sign in again with a code
    audit(db, u, "auth.2fa_enabled", "user", u.id, None, request)
    db.commit()
    set_session_cookie(response, u)
    return {**_status(u), "recovery_codes": plain}


@router.post("/2fa/recovery-codes")
def two_factor_new_codes(body: CodeIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    u = _self(request, user)
    if not mfa.is_enabled(u):
        raise HTTPException(409, "Two-step sign-in is off")
    secret = mfa.decrypt(u.totp_secret_enc)
    if not secret or mfa.match_step(secret, body.code) is None:
        raise HTTPException(422, "That code didn't match")
    plain, hashed = mfa.new_recovery_codes()
    u.recovery_codes = hashed
    audit(db, u, "auth.2fa_recovery_codes_regenerated", "user", u.id, None, request)
    db.commit()
    return {**_status(u), "recovery_codes": plain}


@router.post("/2fa/disable")
def two_factor_disable(body: DisableIn, request: Request, response: Response, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    u = _self(request, user)
    if mfa.required_for(u):
        raise HTTPException(409, "Two-step sign-in is required for admin accounts")
    if not verify_password(body.password, u.password_hash) or not mfa.verify_second_factor(u, body.code):
        raise HTTPException(422, "Password or code is incorrect")
    mfa.reset(u)
    u.token_version += 1
    audit(db, u, "auth.2fa_disabled", "user", u.id, None, request)
    db.commit()
    set_session_cookie(response, u)
    return _status(u)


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
    mfa.clear_failures(u)  # a fresh password lifts a lockout (two-step sign-in stays on)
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
