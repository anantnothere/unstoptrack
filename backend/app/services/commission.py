"""Commission calculation and conversion status transitions (transaction-safe)."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import CommissionRule, Conversion, Earning

TWO = Decimal("0.01")


def calculate(db: Session, rule: CommissionRule, partner_id: int, order_value: Decimal | None) -> Decimal:
    """Clicks never earn. Only a conversion event with an active rule produces commission."""
    if not rule.is_active:
        return Decimal("0.00")
    if rule.commission_type == "fixed":
        amt = Decimal(rule.amount or 0)
    elif rule.commission_type == "percentage":
        if order_value is None or order_value <= 0:
            amt = Decimal("0")
        else:
            amt = Decimal(order_value) * Decimal(rule.percentage or 0) / Decimal(100)
        if rule.max_commission is not None:
            amt = min(amt, Decimal(rule.max_commission))
    elif rule.commission_type == "tiered":
        # tier by number of non-rejected conversions the partner already has for this rule
        prior = db.query(func.count(Conversion.id)).filter(
            Conversion.partner_id == partner_id,
            Conversion.campaign_id == rule.campaign_id,
            Conversion.event_type_id == rule.event_type_id,
            Conversion.status.in_(["pending", "approved", "paid"]),
        ).scalar() or 0
        tiers = sorted(rule.tiers or [], key=lambda t: t.get("min_conversions", 0))
        amt = Decimal(rule.amount or 0)
        ordinal = prior + 1  # this conversion's position, e.g. tier {min_conversions: 51} applies from the 51st
        for t in tiers:
            if ordinal >= int(t.get("min_conversions", 0)):
                amt = Decimal(str(t.get("amount", 0)))
    else:
        amt = Decimal(rule.amount or 0)
    return max(amt, Decimal("0")).quantize(TWO, rounding=ROUND_HALF_UP)


ALLOWED_TRANSITIONS = {
    "pending": {"approved", "rejected"},
    "approved": {"rejected", "reversed"},
    "rejected": {"approved"},
    "paid": {"reversed"},
    "reversed": set(),
}


def transition(db: Session, conv: Conversion, target: str, reason: str | None, actor_id: int | None) -> None:
    """Move a conversion and its ledger together. Caller commits. Row is locked FOR UPDATE."""
    db.refresh(conv, with_for_update=True)
    if target not in ALLOWED_TRANSITIONS.get(conv.status, set()):
        raise HTTPException(409, f"Cannot move conversion from {conv.status} to {target}")
    earning = db.query(Earning).filter_by(conversion_id=conv.id, kind="commission").with_for_update().one_or_none()
    prev = conv.status
    conv.status = target
    conv.status_reason = reason
    conv.reviewed_by = actor_id
    if earning is None:
        return
    if target == "approved":
        earning.status = "approved"
    elif target == "rejected":
        if earning.payout_id is not None:
            raise HTTPException(409, "Earning is in a payout batch; reverse it instead")
        earning.status = "rejected"
    elif target == "reversed":
        if prev == "paid":
            # money already left: book a clawback deducted from the next payout
            exists = db.query(Earning).filter_by(conversion_id=conv.id, kind="clawback").one_or_none()
            if not exists:
                db.add(Earning(partner_id=conv.partner_id, conversion_id=conv.id, campaign_id=conv.campaign_id,
                               kind="clawback", amount=-Decimal(earning.amount), status="approved"))
        else:
            if earning.payout_id is not None:
                raise HTTPException(409, "Earning is in an unpaid payout batch; fail that payout first")
            earning.status = "reversed"
