"""Single source of truth for which campaigns a promoting account may see, apply to and
promote. Every partner/agency endpoint goes through these helpers."""
from __future__ import annotations

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import Campaign, CampaignAssignment, Partner
from .common import now

VISIBLE_ASSIGNMENT_STATES = {"visible", "invited", "active"}


def campaign_is_live(c: Campaign) -> bool:
    t = now()
    if c.status != "active":
        return False
    if c.start_at and c.start_at > t:
        return False
    if c.end_at and c.end_at < t:
        return False
    return True


def eligible_by_type(c: Campaign, p: Partner) -> bool:
    types = (c.eligibility or {}).get("partner_types") or []
    return not types or p.partner_type in types


def assignment(db: Session, campaign_id: int, partner_id: int) -> CampaignAssignment | None:
    return db.query(CampaignAssignment).filter_by(campaign_id=campaign_id, partner_id=partner_id).one_or_none()


def visible_campaigns_query(db: Session, p: Partner):
    """Campaigns a promoter may see in the marketplace / My Campaigns."""
    assigned_ids = db.query(CampaignAssignment.campaign_id).filter(
        CampaignAssignment.partner_id == p.id,
        CampaignAssignment.status.in_(VISIBLE_ASSIGNMENT_STATES),
    )
    q = db.query(Campaign).filter(Campaign.status.in_(["active", "paused", "ended"]))
    if p.kind == "agency_member":
        # members only see what their agency assigned to them
        return q.filter(Campaign.id.in_(assigned_ids))
    blocked = db.query(CampaignAssignment.campaign_id).filter(CampaignAssignment.partner_id == p.id,
                                                             CampaignAssignment.status == "blocked")
    return q.filter(or_(Campaign.visibility == "public", Campaign.id.in_(assigned_ids)), ~Campaign.id.in_(blocked))


def can_view(db: Session, c: Campaign, p: Partner) -> bool:
    if c.status not in {"active", "paused", "ended"}:
        return False
    a = assignment(db, c.id, p.id)
    if a and a.status == "blocked":
        return False  # restricted by an administrator
    if a and a.status in VISIBLE_ASSIGNMENT_STATES:
        return True
    if p.kind == "agency_member":
        return False
    return c.visibility == "public" and eligible_by_type(c, p)


def can_promote(db: Session, c: Campaign, p: Partner) -> tuple[bool, str]:
    """May this promoter generate/use referral links for the campaign right now?"""
    if not campaign_is_live(c):
        return False, "Campaign is not currently active"
    if p.user.status != "active":
        return False, "Account is not active"
    a = assignment(db, c.id, p.id)
    if not a or a.status != "active":
        return False, "You are not approved for this campaign"
    if p.kind == "agency_member":
        # the agency itself must still hold an active assignment
        owner_partner = db.query(Partner).filter(Partner.kind == "agency", Partner.agency_id == p.agency_id).one_or_none()
        if not owner_partner:
            return False, "Agency not found"
        oa = assignment(db, c.id, owner_partner.id)
        if not oa or oa.status != "active":
            return False, "Your agency is no longer approved for this campaign"
    return True, "ok"


def apply_mode(db: Session, c: Campaign, p: Partner) -> str:
    """What the promoter can do from the marketplace: apply | accept_invite | approved | none."""
    a = assignment(db, c.id, p.id)
    if a and a.status == "active":
        return "approved"
    if a and a.status == "invited":
        return "accept_invite"
    if a and a.status == "blocked":
        return "none"
    if p.kind == "agency_member":
        return "none"
    if c.visibility == "public" and eligible_by_type(c, p):
        return "apply"
    if a and a.status == "visible":
        return "apply"
    return "none"
