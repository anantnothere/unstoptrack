"""TrustTrack attribution engine: referral redirect -> Click ID -> pixel -> conversion.

Trust model:
* The browser only ever carries a referral code (in the URL) and an opaque, HMAC-signed
  Click ID. Partner and campaign are ALWAYS resolved server-side from the database.
* A pixel request is evidence, not proof. Conversions start as `pending` and only become
  payable after approval (manual, or auto-approval of low-risk events if enabled).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from fastapi import Request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    Campaign,
    ClickEvent,
    CommissionRule,
    Conversion,
    ConversionEventType,
    Earning,
    FraudFlag,
    Partner,
    PixelEvent,
    ReferralLink,
)
from ..security import (
    client_ip,
    fingerprint,
    ip_hash,
    ip_prefix_hash,
    new_click_id,
    new_public_code,
    parse_user_agent,
    rate_limiter,
    verify_click_id,
)
from . import commission, fraud_rules
from .access import campaign_is_live, can_promote
from .common import get_setting, now

log = logging.getLogger("trusttrack.tracking")

EVENT_ID_RE = re.compile(r"^[A-Za-z0-9_\-:.]{6,128}$")
EVENT_KEY_RE = re.compile(r"^[a-z0-9_]{3,64}$")


# ---------------------------------------------------------------- destinations
def validate_destination(url: str) -> str | None:
    """Returns an error message if the destination is not an approved host."""
    try:
        p = urlparse(url)
    except ValueError:
        return "Invalid URL"
    if p.scheme not in {"http", "https"} or not p.hostname:
        return "Destination must be an absolute http(s) URL"
    s = get_settings()
    if s.is_production and p.scheme != "https":
        return "Destination must use https"
    host = p.hostname.lower()
    if not any(host == h or host.endswith("." + h) for h in s.allowed_destination_hosts):
        return f"Host '{host}' is not in ALLOWED_DESTINATION_HOSTS"
    return None


CLICK_MACRO = re.compile(r"\{click_id\}|%7Bclick_id%7D", re.IGNORECASE)


def with_click_id(url: str, click_id: str | None) -> str:
    """Appends tt_click_id, and fills a Trackier-style {click_id} macro if the destination has one
    (e.g. https://unstop.com/c/x?click_id={click_id}) so an existing click-ID reader keeps working."""
    if not click_id:
        return CLICK_MACRO.sub("", url)
    url = CLICK_MACRO.sub(click_id, url)
    p = urlparse(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k != "tt_click_id"]
    q.append(("tt_click_id", click_id))
    return urlunparse(p._replace(query=urlencode(q)))


def resolve_trackier_goal(db: Session, goal: str) -> str:
    """Trackier goal_value -> TrustTrack event key. Mapping first, then the goal itself if it is
    already an event name, then the default event when no goal is sent."""
    goal = (goal or "").strip()
    mapping = get_setting(db, "trackier_goal_map") or {}
    if goal in mapping:
        return mapping[goal]
    low = {k.lower(): v for k, v in mapping.items()}
    if goal.lower() in low:
        return low[goal.lower()]
    if not goal:
        return get_setting(db, "trackier_default_event") or ""
    return goal


def referral_url(code: str) -> str:
    return f"{get_settings().public_redirect_url}/r/{code}"


# ---------------------------------------------------------------- redirect
@dataclass
class RedirectResult:
    location: str | None
    status: str
    click_id: str | None = None


def handle_redirect(db: Session, code: str, request: Request) -> RedirectResult:
    s = get_settings()
    ip = client_ip(request)
    ua = request.headers.get("user-agent", "")[:600]
    info = parse_user_agent(ua)
    iph = ip_hash(ip)
    base = dict(
        referral_code=code[:80], user_agent=ua, device_category=info["device"], browser=info["browser"],
        os=info["os"], ip_hash=iph, ip_prefix_hash=ip_prefix_hash(ip),
        referrer=(request.headers.get("referer") or "")[:1000] or None,
        country=(request.headers.get("cf-ipcountry") or request.headers.get("x-vercel-ip-country") or None),
        region=(request.headers.get("x-vercel-ip-country-region") or None),
        fingerprint=fingerprint(ua, request.headers.get("accept-language", "")),
    )
    limited = not rate_limiter.allow(f"redirect:{ip}", s.rl_redirect_per_min)

    link = db.query(ReferralLink).filter(ReferralLink.code == code).one_or_none() if len(code) <= 40 else None
    if link is None or link.status != "active":
        if not limited:  # don't let invalid-code floods fill the table
            db.add(ClickEvent(status="invalid_code", **base))
            db.commit()
        return RedirectResult(None, "invalid_code")

    campaign: Campaign = link.campaign
    partner: Partner = link.partner
    common = dict(referral_link_id=link.id, partner_id=partner.id, campaign_id=campaign.id, source=link.channel,
                  landing_url=campaign.destination_url[:1200], **base)

    if campaign.status in {"draft", "archived"}:
        db.add(ClickEvent(status="campaign_inactive", **common))
        db.commit()
        return RedirectResult(None, "campaign_unavailable")

    # Re-validate the stored destination on every hop (defence in depth)
    if validate_destination(campaign.destination_url):
        log.error("campaign %s has a disallowed destination", campaign.id)
        return RedirectResult(None, "campaign_unavailable")

    if limited:
        db.add(ClickEvent(status="rate_limited", **common))
        db.commit()
        return RedirectResult(campaign.destination_url, "rate_limited")
    if not campaign_is_live(campaign):
        db.add(ClickEvent(status="campaign_inactive", **common))
        db.commit()
        return RedirectResult(campaign.destination_url, "campaign_inactive")
    ok, _ = can_promote(db, campaign, partner)
    if not ok:
        db.add(ClickEvent(status="partner_inactive", **common))
        db.commit()
        return RedirectResult(campaign.destination_url, "partner_inactive")
    if info["is_bot"]:
        db.add(ClickEvent(status="bot", is_unique=False, risk_flags=[{"rule": "bot_user_agent"}], **common))
        db.commit()
        return RedirectResult(campaign.destination_url, "bot")

    is_unique, flags = fraud_rules.click_flags(db, ip_h=iph, partner_id=partner.id, link_id=link.id,
                                               fp=base["fingerprint"])
    cid = new_click_id()
    db.add(ClickEvent(click_id=cid, status="valid", is_unique=is_unique, risk_flags=flags or None, **common))
    db.commit()
    return RedirectResult(with_click_id(campaign.destination_url, cid), "valid", cid)


# ---------------------------------------------------------------- pixel
@dataclass
class PixelResult:
    status: str
    detail: str | None = None
    conversion_code: str | None = None


@dataclass
class EventContext:
    """Who/where the conversion signal came from.

    pixel:    the student's own browser called /pixel.gif, so IP and user agent are the student's.
    postback: Unstop's SERVER called /postback. The request IP/UA are Unstop's server, so they are
              never used for fraud signals; only the student's IP/UA if Unstop passes them explicitly.
    """
    source: str                      # "pixel" | "postback"
    ip: str | None                   # the student's IP (None if unknown)
    user_agent: str | None           # the student's browser UA (None if unknown)
    accept_language: str = ""

    @classmethod
    def from_browser(cls, request: Request) -> "EventContext":
        return cls("pixel", client_ip(request), request.headers.get("user-agent", "")[:600],
                   request.headers.get("accept-language", ""))


def _log_pixel(db: Session, params: dict, ctx: EventContext, status: str, detail: str | None = None,
               conversion_id: int | None = None, is_test: bool = False) -> None:
    db.add(PixelEvent(
        click_id=(params.get("click_id") or None) and params["click_id"][:80],
        event_type=(params.get("event") or None) and params["event"][:64],
        event_id=(params.get("event_id") or None) and params["event_id"][:128],
        status=status, detail=detail, conversion_id=conversion_id,
        page_url=(params.get("url") or "")[:1200] or None, user_agent=ctx.user_agent or None,
        ip_hash=ip_hash(ctx.ip) if ctx.ip else None, tracker_version=(params.get("v") or "")[:20] or None,
        is_test=is_test, source=ctx.source,
    ))
    db.commit()


def _candidate_clicks(db: Session, params: dict) -> list[ClickEvent]:
    """The tracker sends the active Click ID plus a short history (`cids`). Only correctly
    signed IDs are looked up."""
    ids: list[str] = []
    for raw in [params.get("click_id") or ""] + (params.get("cids") or "").split(","):
        raw = raw.strip()
        if raw and raw not in ids and verify_click_id(raw):
            ids.append(raw)
    if not ids:
        return []
    rows = db.query(ClickEvent).filter(ClickEvent.click_id.in_(ids[:6])).all()
    return sorted(rows, key=lambda c: c.created_at)


def handle_pixel(db: Session, params: dict, request: Request) -> PixelResult:
    ctx = EventContext.from_browser(request)
    if not rate_limiter.allow(f"pixel:{ctx.ip}", get_settings().rl_pixel_per_min):
        return PixelResult("rate_limited")  # not logged: protects the DB from floods
    return process_event(db, params, ctx)


def process_event(db: Session, params: dict, ctx: EventContext) -> PixelResult:
    """Shared conversion pipeline for the browser pixel and the server-to-server postback."""
    event_key = (params.get("event") or "").strip()
    event_id = (params.get("event_id") or "").strip()
    click_id = (params.get("click_id") or "").strip()
    is_test = params.get("test") in {"1", "true"}

    def done(status, detail=None, conv_id=None, code=None):
        _log_pixel(db, params, ctx, status, detail, conv_id, is_test)
        return PixelResult(status, detail, code)

    if not EVENT_KEY_RE.match(event_key):
        return done("invalid_event_type", "Malformed event name")
    et = db.query(ConversionEventType).filter_by(key=event_key).one_or_none()
    if not et or not et.is_active:
        return done("invalid_event_type", f"Unknown or inactive event '{event_key}'")
    if is_test:
        return done("test_received", "Installation test – no conversion created")
    if not event_id:
        return done("missing_event_id", "event_id is required for de-duplication")
    if not EVENT_ID_RE.match(event_id):
        return done("missing_event_id", "Malformed event_id")
    if not click_id and not params.get("cids"):
        return done("missing_click_id", "No Click ID stored in this browser (organic or expired)" if ctx.source == "pixel"
                    else "No click_id sent (the visitor did not arrive through a partner link)")
    if click_id and not verify_click_id(click_id):
        return done("invalid_click_id", "Click ID signature check failed")

    clicks = [c for c in _candidate_clicks(db, params) if c.status == "valid"]
    if not clicks:
        return done("invalid_click_id", "Click ID not found or click was not valid")

    # Choose the attributable click: most recent valid, unexpired click; then apply the
    # campaign's attribution model among clicks for that same campaign.
    t = now()
    def live(c: ClickEvent) -> bool:
        camp = db.get(Campaign, c.campaign_id)
        return camp is not None and c.created_at >= t - timedelta(days=camp.attribution_window_days)

    unexpired = [c for c in clicks if live(c)]
    if not unexpired:
        return done("expired", "Attribution window elapsed")
    latest = unexpired[-1]
    campaign = db.get(Campaign, latest.campaign_id)
    same_campaign = [c for c in unexpired if c.campaign_id == campaign.id]
    click = same_campaign[0] if campaign.attribution_model == "first_click" else same_campaign[-1]

    # Existing event id (page reload / retry) -> idempotent no-op
    existing = db.query(Conversion).filter(Conversion.event_id == event_id).one_or_none()
    if existing:
        return done("duplicate_event", f"event_id already recorded as {existing.conversion_code}", existing.id)

    rule = (db.query(CommissionRule)
            .filter_by(campaign_id=campaign.id, event_type_id=et.id, is_active=True).one_or_none())
    if not rule:
        return done("not_configured", f"Campaign {campaign.campaign_code} does not track '{event_key}'")

    prior = db.query(Conversion).filter_by(click_event_id=click.id, event_type_id=et.id).one_or_none()
    if prior:
        # Same click + same event type with a NEW event id: possible conversion stuffing.
        db.add(FraudFlag(entity_type="conversion", rule_key="repeated_conversion_event", points=10,
                         partner_id=prior.partner_id, campaign_id=prior.campaign_id, conversion_id=prior.id,
                         evidence={"explanation": "A second, different event_id arrived for an already-converted "
                                                  "click and event type.", "event_id": event_id}))
        return done("duplicate_conversion", f"Click already converted for '{event_key}'", prior.id)

    partner = db.get(Partner, click.partner_id)
    if partner.user.status != "active":
        return done("ineligible_click", "Partner account is not active")

    order_value = None
    if params.get("value"):
        try:
            order_value = Decimal(params["value"]).quantize(Decimal("0.01"))
            if order_value < 0 or order_value > Decimal("10000000"):
                order_value = None
        except (InvalidOperation, ValueError):
            order_value = None

    ua = ctx.user_agent or None
    # Unknown UA (server postback without the student's UA) is "no signal", not "bot"
    ua_info = parse_user_agent(ua) if ua else {"device": None, "browser": None, "os": None, "is_bot": False}
    try:
        # Lock the campaign row so caps are enforced under concurrency
        campaign = db.query(Campaign).filter(Campaign.id == campaign.id).with_for_update().one()
        if campaign.max_conversions is not None:
            n = db.query(func.count(Conversion.id)).filter(
                Conversion.campaign_id == campaign.id, Conversion.status.in_(["pending", "approved", "paid"])).scalar()
            if n >= campaign.max_conversions:
                db.rollback()
                return done("cap_reached", "Campaign conversion limit reached")
        amount = commission.calculate(db, rule, partner.id, order_value)
        if campaign.max_budget is not None:
            spent = db.query(func.coalesce(func.sum(Earning.amount), 0)).filter(
                Earning.campaign_id == campaign.id, Earning.status.in_(["pending", "approved", "paid"])).scalar()
            if Decimal(spent) + amount > Decimal(campaign.max_budget):
                db.rollback()
                return done("cap_reached", "Campaign budget exhausted")

        conv = Conversion(
            conversion_code=new_public_code("CONV"), click_event_id=click.id, click_id=click.click_id,
            partner_id=partner.id, campaign_id=campaign.id, event_type_id=et.id, event_type=et.key,
            event_id=event_id, status="pending", commission_amount=amount, order_value=order_value,
            seconds_from_click=int((t - click.created_at).total_seconds()),
            ip_hash=ip_hash(ctx.ip) if ctx.ip else None, user_agent=ua,
            fingerprint=fingerprint(ua, ctx.accept_language) if ua else None,
        )
        db.add(conv)
        db.flush()
        db.add(Earning(partner_id=partner.id, conversion_id=conv.id, campaign_id=campaign.id, kind="commission",
                       amount=amount, status="pending"))

        signals = fraud_rules.score_conversion(db, conv, click, ua_info)
        model_prob = None
        try:
            from .fraud_ml import score_conversion_probability
            model_prob = score_conversion_probability(db, conv, click)
        except Exception:  # model problems must never break tracking
            log.exception("model scoring failed")
        score, signals = fraud_rules.combine(signals, model_prob)
        fraud_rules.apply_conversion_risk(db, conv, signals, score)

        if (get_setting(db, "auto_approve_low_risk") and score <= int(get_setting(db, "auto_approve_max_score") or 20)):
            commission.transition(db, conv, "approved", "Auto-approved (low risk)", None)
        db.commit()
    except IntegrityError:
        # Concurrent duplicate (same event_id or same click+event) – first writer wins
        db.rollback()
        return done("duplicate_event", "Concurrent duplicate rejected")

    return done("accepted", None, conv.id, conv.conversion_code)
