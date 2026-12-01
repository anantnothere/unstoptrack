"""Admin permission matrix and partner scope.

* Main Admin (role super_admin) holds every permission over every partner.
* Mini Admin (role mini_admin) holds only the permissions explicitly granted in
  admin_permissions, and only over partners inside their scope (scope_all, or partners
  assigned to / applying for a campaign in campaign_scope).
Every check here runs on the backend for every request.
"""
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import AdminPermission, CampaignApplication, CampaignAssignment, Partner, User

PARTNER_PERMISSIONS: dict[str, str] = {
    "partners.view_directory": "View partner directory",
    "partners.view_profile": "View partner profiles",
    "partners.view_personal": "View personal information",
    "partners.view_education": "View educational information",
    "partners.view_campaigns": "View campaign participation",
    "partners.view_referrals": "View referral information",
    "partners.view_financial": "View financial information",
    "partners.edit": "Edit partner details",
    "partners.approve": "Approve partner registrations",
    "partners.suspend": "Suspend partners",
    "partners.reactivate": "Reactivate partners",
    "partners.remove": "Remove partners",
    "partners.restore": "Restore removed partners",
    "partners.assign_campaigns": "Assign campaigns",
    "partners.unassign_campaigns": "Remove campaign assignments",
    "partners.export": "Export partner information",
    "partners.impersonate_view": "Impersonate partners — View Only",
    "partners.impersonate_manage": "Impersonate partners — Support / Manage",
}
ALL_PERMISSIONS = set(PARTNER_PERMISSIONS)
ADMIN_ROLES = {"super_admin", "mini_admin"}


def is_main_admin(u: User) -> bool:
    return u.role == "super_admin"


def grant(db: Session, u: User) -> AdminPermission | None:
    return db.get(AdminPermission, u.id) if u.role == "mini_admin" else None


def permissions_of(db: Session, u: User) -> set[str]:
    if u.role == "super_admin":
        return set(ALL_PERMISSIONS)
    if u.role != "mini_admin":
        return set()
    g = grant(db, u)
    return set(g.permissions or []) & ALL_PERMISSIONS if g else set()


def has(db: Session, u: User, perm: str) -> bool:
    return perm in permissions_of(db, u)


def scope_filter(db: Session, u: User):
    """SQL condition limiting Partner rows to the admin's scope (None = unrestricted)."""
    if u.role == "super_admin":
        return None
    g = grant(db, u)
    if not g:
        return Partner.id == -1
    if g.scope_all:
        return None
    camps = [int(c) for c in (g.campaign_scope or [])] or [-1]
    assigned = select(CampaignAssignment.partner_id).where(CampaignAssignment.campaign_id.in_(camps))
    applied = select(CampaignApplication.partner_id).where(CampaignApplication.campaign_id.in_(camps))
    return or_(Partner.id.in_(assigned), Partner.id.in_(applied))


def in_scope(db: Session, u: User, partner_id: int) -> bool:
    cond = scope_filter(db, u)
    if cond is None:
        return True
    return db.query(Partner.id).filter(Partner.id == partner_id, cond).first() is not None


def campaign_in_scope(db: Session, u: User, campaign_id: int) -> bool:
    if u.role == "super_admin":
        return True
    g = grant(db, u)
    return bool(g and (g.scope_all or int(campaign_id) in {int(c) for c in (g.campaign_scope or [])}))
