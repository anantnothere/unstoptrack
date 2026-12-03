"""Admin team: the Main Admin creates Mini Admins and controls each permission and scope."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import end_session, require_admin
from ..models import AdminPermission, Campaign, ImpersonationSession, User
from ..serializers import dt
from ..services import permissions as perms
from ..security import hash_password, password_policy_error
from ..services import mfa
from ..services.common import audit, now
from .auth import issue_reset

router = APIRouter(prefix="/api/admin/team", tags=["admin-team"])


def _out(db: Session, u: User) -> dict:
    g = db.get(AdminPermission, u.id)
    return {"id": u.id, "public_id": u.public_id, "name": u.name, "email": u.email, "role": u.role, "status": u.status,
            "last_login_at": dt(u.last_login_at), "created_at": dt(u.created_at),
            "two_factor_enabled": mfa.is_enabled(u), "locked": bool(u.locked_until and u.locked_until > now()),
            "permissions": sorted(perms.permissions_of(db, u)), "scope_all": u.role == "super_admin" or bool(g and g.scope_all),
            "campaign_scope": (g.campaign_scope if g else []) if u.role == "mini_admin" else None}


@router.get("")
def list_team(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).filter(User.role.in_(perms.ADMIN_ROLES)).order_by(User.id).all()
    return {"items": [_out(db, u) for u in users], "catalog": perms.PARTNER_PERMISSIONS,
            "campaigns": [{"id": c.id, "name": c.name} for c in db.query(Campaign).order_by(Campaign.id).all()]}


class GrantIn(BaseModel):
    permissions: list[str] = []
    scope_all: bool = False
    campaign_scope: list[int] = []


class CreateIn(GrantIn):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    # Optional: set the password yourself (account is active at once). Without it an invite link is issued.
    password: str | None = Field(default=None, max_length=128)


def _validate(db: Session, body: GrantIn):
    unknown = set(body.permissions) - perms.ALL_PERMISSIONS
    if unknown:
        raise HTTPException(422, f"Unknown permissions: {sorted(unknown)}")
    if body.campaign_scope and db.query(Campaign).filter(Campaign.id.in_(body.campaign_scope)).count() != len(set(body.campaign_scope)):
        raise HTTPException(422, "Unknown campaign in scope")


@router.post("", status_code=201)
def create(body: CreateIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    _validate(db, body)
    if body.password and (err := password_policy_error(body.password)):
        raise HTTPException(422, err)
    email = body.email.lower()
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "A user with this email already exists")
    u = User(email=email, name=body.name, role="mini_admin", status="active" if body.password else "invited")
    if body.password:
        u.password_hash = hash_password(body.password)
        u.email_verified_at = now()
    db.add(u)
    db.flush()
    u.public_id = f"ADMIN_{u.id:03d}"
    db.add(AdminPermission(user_id=u.id, permissions=sorted(set(body.permissions)), scope_all=body.scope_all,
                           campaign_scope=sorted(set(body.campaign_scope)), created_by=admin.id))
    raw = None if body.password else issue_reset(db, u, hours=72, purpose="invite")
    audit(db, admin, "admin_team.created", "user", u.id,
          body.model_dump(exclude={"email", "password"}) | {"email": email, "password_set_by_admin": bool(body.password)}, request)
    db.commit()
    out = _out(db, u)
    s = get_settings()
    if raw and s.enable_demo and not s.smtp_host:
        out["dev_invite_link"] = f"{s.frontend_url}/accept-invite?token={raw}"
    return out


@router.put("/{uid}")
def update(uid: int, body: GrantIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.role != "mini_admin":
        raise HTTPException(404, "Mini Admin not found")
    _validate(db, body)
    g = db.get(AdminPermission, uid) or AdminPermission(user_id=uid, created_by=admin.id)
    before = {"permissions": g.permissions, "scope_all": g.scope_all, "campaign_scope": g.campaign_scope}
    g.permissions, g.scope_all, g.campaign_scope = sorted(set(body.permissions)), body.scope_all, sorted(set(body.campaign_scope))
    db.merge(g)
    # Permissions are re-read from the DB on every request, so revocations apply immediately.
    audit(db, admin, "admin_team.permissions_changed", "user", uid, {"before": before, "after": body.model_dump()}, request)
    db.commit()
    return _out(db, u)


class StatusIn(BaseModel):
    action: Literal["suspend", "reactivate"]


@router.post("/{uid}/status")
def set_status(uid: int, body: StatusIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.role != "mini_admin":
        raise HTTPException(404, "Mini Admin not found")
    if body.action == "suspend":
        u.status = "suspended"
        u.token_version += 1  # old sessions (and their impersonations) stop working immediately
        for s in db.query(ImpersonationSession).filter_by(admin_user_id=u.id, ended_at=None).all():
            end_session(db, s, "revoked")
    else:
        if u.status != "suspended":
            raise HTTPException(409, f"Account is {u.status}")
        u.status = "active"
    audit(db, admin, f"admin_team.{body.action}", "user", uid, None, request)
    db.commit()
    return _out(db, u)


class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)


@router.post("/{uid}/password")
def set_password(uid: int, body: PasswordIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.role != "mini_admin":
        raise HTTPException(404, "Mini Admin not found")
    if err := password_policy_error(body.password):
        raise HTTPException(422, err)
    u.password_hash = hash_password(body.password)
    u.token_version += 1  # signs them out everywhere; they log in again with the new password
    mfa.clear_failures(u)
    if u.status == "invited":
        u.status = "active"
        u.email_verified_at = u.email_verified_at or now()
    audit(db, admin, "admin_team.password_set", "user", uid, None, request)
    db.commit()
    return _out(db, u)


@router.post("/{uid}/reset-2fa")
def reset_two_factor(uid: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """For a mini admin who lost their phone: they set up two-step sign-in again at their next sign-in."""
    u = db.get(User, uid)
    if not u or u.role != "mini_admin":
        raise HTTPException(404, "Mini Admin not found")
    mfa.reset(u)
    mfa.clear_failures(u)
    u.token_version += 1
    audit(db, admin, "admin_team.2fa_reset", "user", uid, None, request)
    db.commit()
    return _out(db, u)
