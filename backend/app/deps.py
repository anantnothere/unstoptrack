"""Authentication and authorization dependencies. Authorization is always enforced here,
on the backend – the frontend only mirrors it for navigation.

Impersonation
-------------
An admin's own session (tt_session) is never replaced. Impersonation adds a second,
short-lived signed cookie (tt_imp) that points at a server-side ImpersonationSession row.
On every request with tt_imp we re-validate: row not ended/expired, the admin's *current*
session cookie belongs to the initiating admin with the same token_version, the admin is
still active and still holds the permission, the target is still an active promoter.
If anything fails the session is ended and the request falls back to the admin identity.
While impersonating, the request is evaluated *as the partner*, so every admin endpoint
fails its role check: impersonation can never reach admin functionality.
"""
from __future__ import annotations

import re

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import AgencyMember, ImpersonationSession, Partner, User
from .security import CSRF_HEADER, IMP_COOKIE, SESSION_COOKIE, decode_impersonation_token, decode_session_token
from .services import permissions as perms
from .services.common import now

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# Support/Manage mode allow-list: (method, path regex, sensitive -> needs explicit confirmation)
MANAGE_ALLOWED: list[tuple[str, re.Pattern, bool]] = [
    ("PUT", re.compile(r"^/api/portal/profile$"), True),
    ("POST", re.compile(r"^/api/portal/campaigns/\d+/links$"), False),
    ("POST", re.compile(r"^/api/portal/links/\d+/regenerate$"), True),
    ("POST", re.compile(r"^/api/portal/campaigns/\d+/apply$"), True),
    ("POST", re.compile(r"^/api/portal/applications/\d+/withdraw$"), True),
    ("POST", re.compile(r"^/api/portal/campaigns/\d+/invitation$"), True),
]
ALWAYS_ALLOWED = {("POST", "/api/impersonation/end")}


def _session_user(db: Session, request: Request) -> tuple[User | None, bool]:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token, via_cookie = auth[7:].strip(), False
    else:
        token, via_cookie = request.cookies.get(SESSION_COOKIE), True
    if not token:
        raise HTTPException(401, "Not authenticated")
    data = decode_session_token(token)
    if not data:
        raise HTTPException(401, "Session expired or invalid")
    user = db.get(User, int(data["sub"]))
    if not user or user.token_version != data.get("tv"):
        raise HTTPException(401, "Session revoked")
    return user, via_cookie


def end_session(db: Session, sess: ImpersonationSession, reason: str) -> None:
    if sess.ended_at is None:
        sess.ended_at = now()
        sess.end_reason = reason
        from .services.common import audit
        audit(db, sess.admin, "impersonation.ended", "partner", sess.target_partner_id,
              {"session": sess.session_code, "partner_user_id": sess.target_user_id, "end_reason": reason,
               "actions": sess.action_count})
        db.commit()


def _resolve_impersonation(db: Session, request: Request, admin: User) -> tuple[User, ImpersonationSession] | None:
    raw = request.cookies.get(IMP_COOKIE)
    if not raw:
        return None
    data = decode_impersonation_token(raw)
    sess = db.get(ImpersonationSession, int(data["sid"])) if data else None
    if not sess or sess.ended_at is not None:
        return None
    if sess.admin_user_id != admin.id or data.get("aid") != admin.id:
        return None  # cookie does not belong to the admin currently signed in
    bad = None
    if sess.expires_at <= now():
        bad = "expired"
    elif admin.status != "active" or admin.token_version != sess.admin_token_version:
        bad = "revoked"
    else:
        need = "partners.impersonate_manage" if sess.mode == "manage" else "partners.impersonate_view"
        if not (perms.has(db, admin, need) and perms.in_scope(db, admin, sess.target_partner_id)):
            bad = "revoked"
    target = db.get(User, sess.target_user_id)
    if not bad and (not target or target.status != "active" or target.role not in {"partner", "agency", "agency_member"}):
        bad = "target_inactive"
    if bad:
        end_session(db, sess, bad)
        return None
    return target, sess


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user, via_cookie = _session_user(db, request)
    # CSRF: cookie-authenticated state changes must carry a custom header, which a
    # cross-site form/image cannot set without a CORS preflight we do not allow.
    if via_cookie and request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(403, "Missing CSRF header")
    if user.status != "active":
        raise HTTPException(403, f"Account is {user.status}")

    if via_cookie and user.role in perms.ADMIN_ROLES:
        resolved = _resolve_impersonation(db, request, user)
        if resolved:
            target, sess = resolved
            request.state.impersonation = sess
            request.state.impersonator = user
            _enforce_impersonation_mode(request, sess)
            return target
    return user


def _enforce_impersonation_mode(request: Request, sess: ImpersonationSession) -> None:
    method, path = request.method, request.url.path
    if method in SAFE_METHODS or (method, path) in ALWAYS_ALLOWED:
        return
    if sess.mode != "manage":
        raise HTTPException(403, "View-only impersonation: changes are disabled")
    for m, rx, sensitive in MANAGE_ALLOWED:
        if m == method and rx.match(path):
            if sensitive and request.headers.get("x-tt-confirm") != "1":
                raise HTTPException(428, "confirmation_required: This changes the partner's account on their behalf. Confirm to continue.")
            return
    raise HTTPException(403, "This action is not permitted during impersonation")


def impersonation_of(request: Request) -> ImpersonationSession | None:
    return getattr(request.state, "impersonation", None)


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Main Admin only (everything outside Partner Management)."""
    if user.role != "super_admin":
        raise HTTPException(403, "Main Admin access required")
    _require_second_factor(user)
    return user


def _require_second_factor(user: User) -> None:
    from .services import mfa
    if mfa.required_for(user) and not mfa.is_enabled(user):
        raise HTTPException(403, "two_factor_setup_required: Set up two-step sign-in to continue.")


def require_any_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in perms.ADMIN_ROLES:
        raise HTTPException(403, "Administrator access required")
    _require_second_factor(user)
    return user


def require_perm(perm: str):
    def dep(user: User = Depends(require_any_admin), db: Session = Depends(get_db)) -> User:
        if not perms.has(db, user, perm):
            raise HTTPException(403, f"Missing permission: {perm}")
        return user
    return dep


def require_promoter(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Partner:
    """Any promoting account (partner, agency owner, agency member). Returns its Partner row."""
    if user.role not in {"partner", "agency", "agency_member"}:
        raise HTTPException(403, "Partner access required")
    partner = db.query(Partner).filter(Partner.user_id == user.id).one_or_none()
    if not partner:
        raise HTTPException(403, "No partner profile")
    if user.role == "agency_member":
        m = db.query(AgencyMember).filter(AgencyMember.user_id == user.id).one_or_none()
        if not m or m.status != "active" or m.agency.status != "active":
            raise HTTPException(403, "Agency membership inactive")
    if user.role == "agency" and partner.agency and partner.agency.status != "active":
        raise HTTPException(403, "Agency not active")
    return partner


def require_agency_owner(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Partner:
    if user.role != "agency":
        raise HTTPException(403, "Agency owner access required")
    return require_promoter(user, db)
