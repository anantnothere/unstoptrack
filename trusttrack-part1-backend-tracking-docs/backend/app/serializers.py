"""Explicit output shapes. Partner-facing serializers deliberately omit risk/fraud fields."""
from __future__ import annotations

from .models import Campaign, CommissionRule, Conversion, Partner, Payout, ReferralLink
from .services.tracking import referral_url


def dt(v):
    return v.isoformat() if v else None


def rule_out(r: CommissionRule) -> dict:
    return {"id": r.id, "event_type": r.event_type.key, "event_name": r.event_type.name,
            "commission_type": r.commission_type, "amount": float(r.amount or 0),
            "percentage": float(r.percentage) if r.percentage is not None else None,
            "max_commission": float(r.max_commission) if r.max_commission is not None else None,
            "tiers": r.tiers, "description": r.description, "is_active": r.is_active}


def campaign_out(c: Campaign, admin: bool = False) -> dict:
    out = {
        "id": c.id, "campaign_code": c.campaign_code, "name": c.name, "description": c.description, "brand": c.brand,
        "banner_url": c.banner_url, "category": c.category, "campaign_type": c.campaign_type,
        "start_at": dt(c.start_at), "end_at": dt(c.end_at), "status": c.status, "target_audience": c.target_audience,
        "visibility": c.visibility, "attribution_window_days": c.attribution_window_days,
        "attribution_model": c.attribution_model, "eligibility": c.eligibility, "terms": c.terms,
        "rules": [rule_out(r) for r in c.rules if admin or r.is_active],
    }
    if admin:
        out.update({"destination_url": c.destination_url, "max_budget": float(c.max_budget) if c.max_budget is not None else None,
                    "max_conversions": c.max_conversions, "created_at": dt(c.created_at), "updated_at": dt(c.updated_at)})
    return out


def campaign_public_summary(c: Campaign) -> dict:
    """Marketplace card before approval: no commission rule details beyond headline."""
    rules = [r for r in c.rules if r.is_active]
    top = max((float(r.amount or 0) for r in rules), default=0)
    return {"id": c.id, "campaign_code": c.campaign_code, "name": c.name, "description": c.description,
            "brand": c.brand, "banner_url": c.banner_url, "category": c.category, "campaign_type": c.campaign_type,
            "start_at": dt(c.start_at), "end_at": dt(c.end_at), "status": c.status, "visibility": c.visibility,
            "target_audience": c.target_audience, "eligibility": c.eligibility,
            "headline_commission": top, "events": [r.event_type.name for r in rules]}


def link_out(l: ReferralLink) -> dict:
    return {"id": l.id, "code": l.code, "url": referral_url(l.code), "channel": l.channel, "status": l.status,
            "campaign_id": l.campaign_id, "campaign_name": l.campaign.name, "campaign_code": l.campaign.campaign_code,
            "created_at": dt(l.created_at)}


def conversion_partner_out(v: Conversion) -> dict:
    # NOTE: no risk_score / risk_level / risk_reasons for partners
    status_label = {"pending": "Pending review", "approved": "Approved", "paid": "Paid", "rejected": "Not eligible",
                    "reversed": "Reversed"}[v.status]
    return {"conversion_code": v.conversion_code, "campaign_id": v.campaign_id, "campaign_name": v.campaign.name,
            "event_type": v.event_type, "status": v.status, "status_label": status_label,
            "commission_amount": float(v.commission_amount), "created_at": dt(v.created_at)}


def conversion_admin_out(v: Conversion) -> dict:
    return {"id": v.id, "conversion_code": v.conversion_code, "click_id": v.click_id, "event_id": v.event_id,
            "partner_id": v.partner_id, "partner_code": v.partner.partner_code, "partner_name": v.partner.user.name,
            "campaign_id": v.campaign_id, "campaign_name": v.campaign.name, "campaign_code": v.campaign.campaign_code,
            "event_type": v.event_type, "status": v.status, "status_reason": v.status_reason,
            "commission_amount": float(v.commission_amount),
            "order_value": float(v.order_value) if v.order_value is not None else None,
            "seconds_from_click": v.seconds_from_click, "risk_score": v.risk_score, "risk_level": v.risk_level,
            "risk_reasons": v.risk_reasons, "is_synthetic": v.is_synthetic, "created_at": dt(v.created_at)}


def partner_admin_out(p: Partner) -> dict:
    u = p.user
    return {"id": p.id, "partner_code": p.partner_code, "user_id": u.id, "public_id": u.public_id, "name": u.name,
            "email": u.email, "status": u.status, "kind": p.kind, "partner_type": p.partner_type,
            "agency_id": p.agency_id, "agency_name": p.agency.name if p.agency else None, "phone": p.phone,
            "organization": p.organization, "city": p.city, "social_handle": p.social_handle,
            "audience_size": p.audience_size, "bio": p.bio, "created_at": dt(p.created_at),
            "last_login_at": dt(u.last_login_at)}


def payout_out(p: Payout) -> dict:
    return {"id": p.id, "payout_code": p.payout_code, "batch_id": p.batch_id, "partner_id": p.partner_id,
            "partner_code": p.partner.partner_code, "partner_name": p.partner.user.name, "amount": float(p.amount),
            "status": p.status, "method": p.method, "reference": p.reference, "created_at": dt(p.created_at),
            "paid_at": dt(p.paid_at)}
