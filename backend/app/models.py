"""SQLAlchemy models. Monetary values use Numeric(12,2); all timestamps are timezone-aware UTC."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


TS = DateTime(timezone=True)


# ---------------------------------------------------------------- identity
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(160))
    # super_admin | partner | agency | agency_member
    role: Mapped[str] = mapped_column(String(32), index=True)
    # pending | active | rejected | suspended | invited
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    reset_token_hash: Mapped[str | None] = mapped_column(String(128), index=True)
    reset_expires_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(TS)
    email_verified_at: Mapped[datetime | None] = mapped_column(TS)
    auth_provider: Mapped[str] = mapped_column(String(20), default="password", server_default="password")
    # two-step sign-in (TOTP). Secrets are stored encrypted; recovery codes as SHA-256 hashes.
    totp_secret_enc: Mapped[str | None] = mapped_column(Text)
    totp_pending_enc: Mapped[str | None] = mapped_column(Text)
    totp_enabled_at: Mapped[datetime | None] = mapped_column(TS)
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    recovery_codes: Mapped[list | None] = mapped_column(JSONType)
    # account lockout after repeated failed sign-ins
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(TS)

    partner: Mapped["Partner | None"] = relationship(back_populates="user", uselist=False)

    __table_args__ = (
        CheckConstraint("role in ('super_admin','mini_admin','partner','agency','agency_member')", name="ck_user_role"),
    )


class Agency(Base):
    __tablename__ = "agencies"
    id: Mapped[int] = mapped_column(primary_key=True)
    agency_code: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(String(300))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)

    owner: Mapped[User] = relationship(foreign_keys=[owner_user_id])
    members: Mapped[list["AgencyMember"]] = relationship(back_populates="agency")


class Partner(Base):
    """A promoting account that owns referral links and earns commission.

    Individual ambassadors/affiliates/influencers, agency owners (kind='agency') and
    agency members (kind='agency_member') each have exactly one Partner row. This keeps
    attribution uniform: every click and conversion points at one partner_id.
    """

    __tablename__ = "partners"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_code: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    # individual | agency | agency_member
    kind: Mapped[str] = mapped_column(String(32), default="individual")
    # ambassador | student_ambassador | affiliate | influencer | agency | other
    partner_type: Mapped[str] = mapped_column(String(40), default="ambassador", index=True)
    agency_id: Mapped[int | None] = mapped_column(ForeignKey("agencies.id"), index=True)
    phone: Mapped[str | None] = mapped_column(String(40))
    organization: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(120))
    social_handle: Mapped[str | None] = mapped_column(String(200))
    audience_size: Mapped[int | None] = mapped_column(Integer)
    bio: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str | None] = mapped_column(String(80), default="India")
    department: Mapped[str | None] = mapped_column(String(160))
    course: Mapped[str | None] = mapped_column(String(160))
    year_of_study: Mapped[int | None] = mapped_column(Integer)
    graduation_year: Mapped[int | None] = mapped_column(Integer)
    designation: Mapped[str | None] = mapped_column(String(160))
    photo_url: Mapped[str | None] = mapped_column(String(1000))
    phone_verified_at: Mapped[datetime | None] = mapped_column(TS)
    removed_at: Mapped[datetime | None] = mapped_column(TS)
    removal_reason: Mapped[str | None] = mapped_column(String(500))
    payout_method: Mapped[str | None] = mapped_column(String(40))
    payout_details: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)

    user: Mapped[User] = relationship(back_populates="partner")
    agency: Mapped[Agency | None] = relationship()


class AgencyMember(Base):
    __tablename__ = "agency_members"
    id: Mapped[int] = mapped_column(primary_key=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("agencies.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), unique=True)
    title: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(32), default="invited")  # invited|active|removed
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)

    agency: Mapped[Agency] = relationship(back_populates="members")
    user: Mapped[User] = relationship()
    partner: Mapped[Partner] = relationship()


# ---------------------------------------------------------------- campaigns
class ConversionEventType(Base):
    __tablename__ = "conversion_event_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    placement_hint: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class Campaign(Base):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_code: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(String(160))
    destination_url: Mapped[str] = mapped_column(String(1000))
    banner_url: Mapped[str | None] = mapped_column(String(1000))
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    campaign_type: Mapped[str | None] = mapped_column(String(80))
    start_at: Mapped[datetime | None] = mapped_column(TS)
    end_at: Mapped[datetime | None] = mapped_column(TS)
    # draft | active | paused | ended | archived
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    target_audience: Mapped[str | None] = mapped_column(Text)
    # public | private | invite_only | direct
    visibility: Mapped[str] = mapped_column(String(32), default="public", index=True)
    max_budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    max_conversions: Mapped[int | None] = mapped_column(Integer)
    attribution_window_days: Mapped[int] = mapped_column(Integer, default=30)
    attribution_model: Mapped[str] = mapped_column(String(32), default="last_click")  # last_click|first_click
    eligibility: Mapped[dict | None] = mapped_column(JSONType)  # {"partner_types": [...], "notes": "..."}
    terms: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)

    rules: Mapped[list["CommissionRule"]] = relationship(back_populates="campaign", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("visibility in ('public','private','invite_only','direct')", name="ck_campaign_visibility"),
        CheckConstraint("attribution_model in ('last_click','first_click')", name="ck_campaign_attr_model"),
    )


class CommissionRule(Base):
    __tablename__ = "commission_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    event_type_id: Mapped[int] = mapped_column(ForeignKey("conversion_event_types.id"))
    # fixed | percentage | tiered
    commission_type: Mapped[str] = mapped_column(String(32), default="fixed")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    max_commission: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # cap for percentage rules
    tiers: Mapped[list | None] = mapped_column(JSONType)  # [{"min_conversions": 0, "amount": 10}, ...]
    description: Mapped[str | None] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    campaign: Mapped[Campaign] = relationship(back_populates="rules")
    event_type: Mapped[ConversionEventType] = relationship()

    __table_args__ = (UniqueConstraint("campaign_id", "event_type_id", name="uq_rule_campaign_event"),)


class CampaignAssignment(Base):
    """Grants a partner access to a campaign.

    status: visible (private grant – may apply) | invited (invite-only, awaiting accept)
            | active (may generate links) | declined | removed
    """

    __tablename__ = "campaign_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    source: Mapped[str] = mapped_column(String(32))  # direct|invite|private|application|agency
    status: Mapped[str] = mapped_column(String(32), index=True)
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)

    campaign: Mapped[Campaign] = relationship()
    partner: Mapped[Partner] = relationship()

    __table_args__ = (UniqueConstraint("campaign_id", "partner_id", name="uq_assignment"),)


class CampaignApplication(Base):
    __tablename__ = "campaign_applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    # applied | under_review | approved | rejected | withdrawn
    status: Mapped[str] = mapped_column(String(32), default="applied", index=True)
    pitch: Mapped[str | None] = mapped_column(Text)
    internal_notes: Mapped[str | None] = mapped_column(Text)  # admin-only
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)

    campaign: Mapped[Campaign] = relationship()
    partner: Mapped[Partner] = relationship()

    __table_args__ = (UniqueConstraint("campaign_id", "partner_id", name="uq_application"),)


# ---------------------------------------------------------------- tracking
class ReferralLink(Base):
    __tablename__ = "referral_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(16), default="link")  # link | qr
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | disabled
    qr_reference: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)

    partner: Mapped[Partner] = relationship()
    campaign: Mapped[Campaign] = relationship()

    __table_args__ = (UniqueConstraint("partner_id", "campaign_id", "channel", name="uq_link_partner_campaign_channel"),)


class ClickEvent(Base):
    __tablename__ = "click_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    click_id: Mapped[str | None] = mapped_column(String(80), unique=True, index=True)
    referral_code: Mapped[str] = mapped_column(String(80), index=True)
    referral_link_id: Mapped[int | None] = mapped_column(ForeignKey("referral_links.id"), index=True)
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("partners.id"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    source: Mapped[str] = mapped_column(String(16), default="link")  # link | qr
    # valid | bot | invalid_code | campaign_inactive | partner_inactive | rate_limited
    status: Mapped[str] = mapped_column(String(32), index=True)
    is_unique: Mapped[bool] = mapped_column(Boolean, default=True)
    landing_url: Mapped[str | None] = mapped_column(String(1200))
    referrer: Mapped[str | None] = mapped_column(String(1000))
    device_category: Mapped[str | None] = mapped_column(String(16))
    browser: Mapped[str | None] = mapped_column(String(40))
    os: Mapped[str | None] = mapped_column(String(40))
    user_agent: Mapped[str | None] = mapped_column(String(600))
    ip_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    ip_prefix_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    country: Mapped[str | None] = mapped_column(String(8))
    region: Mapped[str | None] = mapped_column(String(80))
    fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    risk_flags: Mapped[list | None] = mapped_column(JSONType)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    synthetic_label: Mapped[str | None] = mapped_column(String(40))  # generator label, NOT confirmed fraud
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)

    __table_args__ = (Index("ix_click_partner_created", "partner_id", "created_at"),)


class PixelEvent(Base):
    """Raw log of every request received by /pixel.gif (accepted or not)."""

    __tablename__ = "pixel_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    received_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    click_id: Mapped[str | None] = mapped_column(String(80), index=True)
    event_type: Mapped[str | None] = mapped_column(String(64), index=True)
    event_id: Mapped[str | None] = mapped_column(String(128), index=True)
    # accepted | duplicate_event | duplicate_conversion | missing_click_id | invalid_click_id | expired
    # | invalid_event_type | not_configured | missing_event_id | ineligible_click | cap_reached
    # | campaign_inactive | rate_limited | test_received
    status: Mapped[str] = mapped_column(String(40), index=True)
    detail: Mapped[str | None] = mapped_column(String(300))
    conversion_id: Mapped[int | None] = mapped_column(ForeignKey("conversions.id", ondelete="SET NULL"))
    page_url: Mapped[str | None] = mapped_column(String(1200))
    user_agent: Mapped[str | None] = mapped_column(String(600))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    tracker_version: Mapped[str | None] = mapped_column(String(20))
    is_test: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", index=True)
    source: Mapped[str] = mapped_column(String(16), default="pixel", server_default="pixel", index=True)  # pixel | postback


class Conversion(Base):
    __tablename__ = "conversions"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversion_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    click_event_id: Mapped[int] = mapped_column(ForeignKey("click_events.id"), index=True)
    click_id: Mapped[str] = mapped_column(String(80), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    event_type_id: Mapped[int] = mapped_column(ForeignKey("conversion_event_types.id"))
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    # pending | approved | rejected | reversed | paid
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    order_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    seconds_from_click: Mapped[int | None] = mapped_column(Integer)
    ip_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    user_agent: Mapped[str | None] = mapped_column(String(600))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    risk_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    risk_level: Mapped[str] = mapped_column(String(16), default="low", index=True)
    risk_reasons: Mapped[list | None] = mapped_column(JSONType)
    status_reason: Mapped[str | None] = mapped_column(String(300))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    synthetic_label: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)

    partner: Mapped[Partner] = relationship()
    campaign: Mapped[Campaign] = relationship()

    __table_args__ = (
        # One payable conversion per click per event type (signup then event registration is fine)
        UniqueConstraint("click_event_id", "event_type_id", name="uq_conversion_click_event"),
        Index("ix_conv_partner_created", "partner_id", "created_at"),
    )


class Earning(Base):
    """Commission ledger. One 'commission' row per conversion; 'clawback' rows reverse paid money."""

    __tablename__ = "earnings"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    conversion_id: Mapped[int] = mapped_column(ForeignKey("conversions.id"), index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="commission")  # commission | clawback
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # pending | approved | rejected | reversed | paid
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    payout_id: Mapped[int | None] = mapped_column(ForeignKey("payouts.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("conversion_id", "kind", name="uq_earning_conversion_kind"),)


class PayoutBatch(Base):
    __tablename__ = "payout_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_code: Mapped[str] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="processing")  # processing|completed
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    note: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class Payout(Base):
    __tablename__ = "payouts"
    id: Mapped[int] = mapped_column(primary_key=True)
    payout_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("payout_batches.id"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(16), default="processing")  # processing | paid | failed
    method: Mapped[str | None] = mapped_column(String(40))
    reference: Mapped[str | None] = mapped_column(String(160))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(TS)

    partner: Mapped[Partner] = relationship()


# ---------------------------------------------------------------- fraud
class FraudFlag(Base):
    __tablename__ = "fraud_flags"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20), index=True)  # click|conversion|partner|campaign
    rule_key: Mapped[str] = mapped_column(String(64), index=True)
    points: Mapped[int] = mapped_column(Integer)
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("partners.id"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    conversion_id: Mapped[int | None] = mapped_column(ForeignKey("conversions.id", ondelete="CASCADE"), index=True)
    click_event_id: Mapped[int | None] = mapped_column(ForeignKey("click_events.id", ondelete="CASCADE"))
    case_id: Mapped[int | None] = mapped_column(ForeignKey("fraud_cases.id", ondelete="SET NULL"), index=True)
    evidence: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class FraudCase(Base):
    __tablename__ = "fraud_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_code: Mapped[str] = mapped_column(String(40), unique=True)
    subject_type: Mapped[str] = mapped_column(String(20))  # partner | campaign | conversion
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("partners.id"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    risk_score: Mapped[int] = mapped_column(Integer, index=True)
    risk_level: Mapped[str] = mapped_column(String(16), index=True)
    # open | investigating | legitimate | confirmed_fraud | closed
    status: Mapped[str] = mapped_column(String(24), default="open", index=True)
    title: Mapped[str] = mapped_column(String(240))
    signals: Mapped[list | None] = mapped_column(JSONType)  # [{rule, points, explanation, evidence}]
    related_click_ids: Mapped[list | None] = mapped_column(JSONType)
    related_conversion_ids: Mapped[list | None] = mapped_column(JSONType)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    uncertainty_note: Mapped[str | None] = mapped_column(Text)
    model_score: Mapped[float | None] = mapped_column()
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)

    partner: Mapped[Partner | None] = relationship()
    campaign: Mapped[Campaign | None] = relationship()


class FraudCaseNote(Base):
    __tablename__ = "fraud_case_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("fraud_cases.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class FraudModel(Base):
    __tablename__ = "fraud_models"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(40), unique=True)
    algorithm: Mapped[str] = mapped_column(String(60))
    features: Mapped[list] = mapped_column(JSONType)
    metrics: Mapped[dict | None] = mapped_column(JSONType)
    training_data: Mapped[str] = mapped_column(String(200))  # e.g. "synthetic:100000"
    validation_status: Mapped[str] = mapped_column(String(40), default="synthetic_only_not_validated")
    artifact: Mapped[bytes] = mapped_column(LargeBinary)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class FraudModelScore(Base):
    __tablename__ = "fraud_model_scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    model_version: Mapped[str] = mapped_column(String(40), index=True)
    entity_type: Mapped[str] = mapped_column(String(20))
    conversion_id: Mapped[int | None] = mapped_column(ForeignKey("conversions.id", ondelete="CASCADE"), index=True)
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("partners.id"), index=True)
    score: Mapped[float] = mapped_column()
    anomaly_score: Mapped[float | None] = mapped_column()
    explanation: Mapped[list | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


# ---------------------------------------------------------------- admin/system
class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    actor_label: Mapped[str | None] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict | None] = mapped_column(JSONType)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class TrackingSetting(Base):
    __tablename__ = "tracking_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict | list | int | str | None] = mapped_column(JSONType)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class TrackerVersion(Base):
    __tablename__ = "tracker_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(20), unique=True)
    sha256: Mapped[str | None] = mapped_column(String(64))
    changelog: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    released_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


# ---------------------------------------------------------------- admin team & partner management
class AdminPermission(Base):
    """Permission matrix + scope for Mini Admins. The Main Admin (super_admin) implicitly has everything."""

    __tablename__ = "admin_permissions"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    permissions: Mapped[list] = mapped_column(JSONType, default=list)
    scope_all: Mapped[bool] = mapped_column(Boolean, default=False)
    campaign_scope: Mapped[list] = mapped_column(JSONType, default=list)  # campaign ids
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class ImpersonationSession(Base):
    __tablename__ = "impersonation_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_code: Mapped[str] = mapped_column(String(40), unique=True)
    admin_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    admin_token_version: Mapped[int] = mapped_column(Integer)
    target_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    mode: Mapped[str] = mapped_column(String(16))  # view | manage
    reason: Mapped[str] = mapped_column(String(500))
    started_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(TS)
    ended_at: Mapped[datetime | None] = mapped_column(TS)
    end_reason: Mapped[str | None] = mapped_column(String(40))  # exited | expired | revoked | logout
    action_count: Mapped[int] = mapped_column(Integer, default=0)

    admin: Mapped[User] = relationship(foreign_keys=[admin_user_id])
    target: Mapped[User] = relationship(foreign_keys=[target_user_id])


class LoginEvent(Base):
    __tablename__ = "login_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    success: Mapped[bool] = mapped_column(Boolean)
    detail: Mapped[str | None] = mapped_column(String(80))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class PartnerNote(Base):
    __tablename__ = "partner_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class EmailToken(Base):
    """Single-use email verification / email-change tokens (hash stored, never the token)."""

    __tablename__ = "email_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # verify | change
    new_email: Mapped[str | None] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(String(500))
    expires_at: Mapped[datetime] = mapped_column(TS)
    used_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class PostbackKey(Base):
    """Secret keys for server-to-server postbacks. Only a SHA-256 hash is stored; the key itself
    is shown once at creation."""

    __tablename__ = "postback_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    key_prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(TS)
    use_count: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(TS)
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class UnmappedPostback(Base):
    """Trackier-format postbacks whose goal_value is not yet matched to a TrustTrack event. Kept so
    nothing is lost while the admin sets up the mapping; replayed as soon as the goal is mapped."""

    __tablename__ = "unmapped_postbacks"
    __table_args__ = (UniqueConstraint("goal", "dedupe_key", name="uq_unmapped_goal_dedupe"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    received_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    goal: Mapped[str] = mapped_column(String(100), index=True)
    click_id: Mapped[str] = mapped_column(String(80))
    dedupe_key: Mapped[str] = mapped_column(String(128))
    value: Mapped[str | None] = mapped_column(String(40))
    user_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(600))
