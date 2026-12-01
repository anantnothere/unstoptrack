"""Real-time, explainable rule scoring for clicks and conversions.

Design principles:
* Rules are the reliable baseline. Each rule contributes points and a human explanation.
* No single signal can push a conversion past "medium" on its own: shared IPs, campus
  Wi-Fi and fast typists are legitimate. Scores above the medium band require at least two
  independent signal families.
* The ML model (if one is active) only adds a bounded, clearly-labelled advisory component,
  and only when at least one rule already fired.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import ClickEvent, Conversion, FraudCase, FraudFlag, PixelEvent
from .common import get_setting, now, risk_level

SINGLE_SIGNAL_CAP = 55


def click_flags(db: Session, *, ip_h: str, partner_id: int, link_id: int, fp: str) -> tuple[bool, list[dict]]:
    """Returns (is_unique, flags) for a new valid click."""
    t = now()
    dedupe_min = int(get_setting(db, "click_dedupe_minutes") or 30)
    flood = int(get_setting(db, "click_flood_per_10min") or 20)
    flags: list[dict] = []
    dup = db.query(func.count(ClickEvent.id)).filter(
        ClickEvent.referral_link_id == link_id, ClickEvent.ip_hash == ip_h, ClickEvent.fingerprint == fp,
        ClickEvent.created_at >= t - timedelta(minutes=dedupe_min),
    ).scalar() or 0
    is_unique = dup == 0
    if dup >= 3:
        flags.append({"rule": "repeated_clicks_same_source", "count": int(dup) + 1})
    recent_ip = db.query(func.count(ClickEvent.id)).filter(
        ClickEvent.partner_id == partner_id, ClickEvent.ip_hash == ip_h,
        ClickEvent.created_at >= t - timedelta(minutes=10),
    ).scalar() or 0
    if recent_ip + 1 > flood:
        flags.append({"rule": "click_flood", "count": int(recent_ip) + 1, "window_minutes": 10})
    return is_unique, flags


def _add(signals: list, family: str, rule: str, points: int, explanation: str, evidence: dict | None = None):
    signals.append({"family": family, "rule": rule, "points": points, "explanation": explanation,
                    "evidence": evidence or {}})


def score_conversion(db: Session, conv: Conversion, click: ClickEvent, ua_info: dict) -> list[dict]:
    t = now()
    signals: list[dict] = []
    min_secs = int(get_setting(db, "min_seconds_click_to_conversion") or 8)
    secs = conv.seconds_from_click if conv.seconds_from_click is not None else 10**9
    if secs < 2:
        _add(signals, "timing", "instant_conversion", 45,
             f"Conversion fired {secs}s after the click – faster than a human can complete the form.",
             {"seconds_from_click": secs})
    elif secs < min_secs:
        _add(signals, "timing", "short_click_to_conversion", 25,
             f"Conversion {secs}s after click (threshold {min_secs}s).", {"seconds_from_click": secs})

    if ua_info.get("is_bot"):
        _add(signals, "automation", "automated_user_agent", 40,
             "Conversion request came from an automated/headless user agent.", {"user_agent": (conv.user_agent or "")[:120]})

    if click.user_agent and conv.user_agent and click.user_agent != conv.user_agent:
        _add(signals, "device", "browser_changed_since_click", 20,
             "The browser that converted differs from the browser that clicked, although the Click ID "
             "lives in that browser's own storage.", {})
    elif click.ip_hash and conv.ip_hash and click.ip_hash != conv.ip_hash:
        _add(signals, "network", "ip_changed_since_click", 3,
             "IP changed between click and conversion (common on mobile networks; weak signal).", {})

    day = t - timedelta(hours=24)
    if conv.ip_hash:
        same_ip = db.query(func.count(Conversion.id)).filter(
            Conversion.campaign_id == conv.campaign_id, Conversion.ip_hash == conv.ip_hash,
            Conversion.created_at >= day, Conversion.id != conv.id,
        ).scalar() or 0
        if same_ip >= 5:
            _add(signals, "network", "ip_conversion_cluster", 30,
                 f"{same_ip + 1} conversions for this campaign from one network address in 24h. "
                 "Could be a shared campus/office network – verify.", {"count": same_ip + 1})
        elif same_ip >= 2:
            _add(signals, "network", "ip_conversion_cluster", 12,
                 f"{same_ip + 1} conversions from one network address in 24h.", {"count": same_ip + 1})
    if conv.fingerprint:
        same_fp = db.query(func.count(Conversion.id)).filter(
            Conversion.campaign_id == conv.campaign_id, Conversion.fingerprint == conv.fingerprint,
            Conversion.ip_hash == conv.ip_hash, Conversion.created_at >= day, Conversion.id != conv.id,
        ).scalar() or 0
        if same_fp >= 2:
            _add(signals, "device", "same_device_multiple_conversions", 20,
                 f"{same_fp + 1} conversions from the same browser profile and network in 24h.",
                 {"count": same_fp + 1})

    for f in click.risk_flags or []:
        if f.get("rule") == "click_flood":
            _add(signals, "traffic", "originated_from_click_flood", 15,
                 "The originating click was part of a click flood from one source.", f)
        elif f.get("rule") == "repeated_clicks_same_source":
            _add(signals, "traffic", "originated_from_repeated_clicks", 8,
                 "The originating click repeated many times from the same source.", f)

    burst = db.query(func.count(Conversion.id)).filter(
        Conversion.partner_id == conv.partner_id, Conversion.campaign_id == conv.campaign_id,
        Conversion.created_at >= t - timedelta(minutes=10),
    ).scalar() or 0
    if burst >= 15:
        _add(signals, "velocity", "conversion_burst", 20,
             f"{burst} conversions for this partner and campaign in the last 10 minutes.", {"count": int(burst)})

    stuffing = db.query(func.count(PixelEvent.id)).filter(
        PixelEvent.click_id == conv.click_id, PixelEvent.status.in_(["duplicate_event", "duplicate_conversion"]),
    ).scalar() or 0
    if stuffing >= 2:
        _add(signals, "integrity", "repeated_event_attempts", 15,
             f"{stuffing} duplicate conversion attempts were seen for this Click ID.", {"count": int(stuffing)})
    return signals


def combine(signals: list[dict], model_prob: float | None = None) -> tuple[int, list[dict]]:
    total = sum(s["points"] for s in signals)
    families = {s["family"] for s in signals}
    if len(families) <= 1:
        total = min(total, SINGLE_SIGNAL_CAP)
    out = list(signals)
    if model_prob is not None and signals:
        pts = int(round(model_prob * 15))
        if pts:
            out.append({"family": "model", "rule": "ml_advisory", "points": pts,
                        "explanation": f"Advisory model probability {model_prob:.2f} (trained on synthetic data – "
                                       "not validated on confirmed fraud).", "evidence": {"probability": round(model_prob, 3)}})
            total += pts
    if len(families) <= 1:
        # the advisory model must never lift a single-family case past the cap
        total = min(total, SINGLE_SIGNAL_CAP)
    return max(0, min(100, int(total))), out


def apply_conversion_risk(db: Session, conv: Conversion, signals: list[dict], score: int) -> None:
    thresholds = get_setting(db, "fraud_thresholds")
    conv.risk_score = score
    conv.risk_level = risk_level(score, thresholds)
    conv.risk_reasons = [{"rule": s["rule"], "points": s["points"], "explanation": s["explanation"]} for s in signals]
    for s in signals:
        db.add(FraudFlag(entity_type="conversion", rule_key=s["rule"], points=s["points"],
                         partner_id=conv.partner_id, campaign_id=conv.campaign_id, conversion_id=conv.id,
                         click_event_id=conv.click_event_id, evidence={"explanation": s["explanation"], **s["evidence"]}))
    hold = int(get_setting(db, "fraud_hold_score") or 60)
    if score >= hold:
        open_or_update_case(db, partner_id=conv.partner_id, campaign_id=conv.campaign_id, score=score,
                            signals=signals, conversion=conv)


def open_or_update_case(db: Session, *, partner_id: int | None, campaign_id: int | None, score: int,
                        signals: list[dict], conversion: Conversion | None = None, subject: str = "partner",
                        title: str | None = None, model_score: float | None = None, synthetic: bool = False) -> FraudCase:
    from ..security import new_public_code

    thresholds = get_setting(db, "fraud_thresholds")
    case = db.query(FraudCase).filter(
        FraudCase.partner_id == partner_id, FraudCase.campaign_id == campaign_id,
        FraudCase.status.in_(["open", "investigating"]), FraudCase.subject_type == subject,
    ).order_by(FraudCase.id.desc()).first()
    if case is None:
        case = FraudCase(case_code=new_public_code("CASE"), subject_type=subject, partner_id=partner_id,
                         campaign_id=campaign_id, risk_score=score, risk_level=risk_level(score, thresholds),
                         title=title or "Suspicious conversion activity", signals=[], related_click_ids=[],
                         related_conversion_ids=[], is_synthetic=synthetic)
        db.add(case)
    case.risk_score = max(case.risk_score or 0, score)
    case.risk_level = risk_level(case.risk_score, thresholds)
    merged = {s["rule"]: s for s in (case.signals or [])}
    for s in signals:
        if s["rule"] not in merged or s["points"] > merged[s["rule"]]["points"]:
            merged[s["rule"]] = {k: s[k] for k in ("family", "rule", "points", "explanation", "evidence") if k in s}
    case.signals = list(merged.values())
    if conversion is not None:
        case.related_conversion_ids = list(dict.fromkeys((case.related_conversion_ids or []) + [conversion.conversion_code]))[-200:]
        case.related_click_ids = list(dict.fromkeys((case.related_click_ids or []) + [conversion.click_id]))[-200:]
    if model_score is not None:
        case.model_score = model_score
    case.recommended_action = recommend(case.risk_score, case.signals)
    case.uncertainty_note = (
        "Signals are probabilistic. Shared networks (colleges, offices, mobile carriers) and shared devices can "
        "be legitimate. Review the evidence and timeline before confirming fraud."
    )
    db.flush()
    return case


def recommend(score: int, signals: list[dict]) -> str:
    rules = {s["rule"] for s in signals}
    if score >= 80:
        return ("Hold all pending conversions for this partner/campaign, review the timeline and device evidence, "
                "and consider suspending the partner if confirmed.")
    if score >= 60:
        msg = "Keep related conversions pending and review evidence before approving."
        if rules & {"automated_user_agent", "instant_conversion"}:
            msg += " Automation signals present: check whether conversions completed real registrations."
        return msg
    if score >= 30:
        return "Monitor. Approve individually after spot-checking conversions."
    return "No action needed."
