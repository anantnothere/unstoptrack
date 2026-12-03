"""Admin: tracking & pixels, click intelligence, conversions, fraud intelligence, payouts, reports."""
from __future__ import annotations

import csv
import io
import threading
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal, get_db
from ..deps import require_admin
from ..models import (
    ClickEvent,
    Conversion,
    ConversionEventType,
    Earning,
    FraudCase,
    FraudCaseNote,
    FraudFlag,
    FraudModel,
    FraudModelScore,
    Partner,
    Payout,
    PayoutBatch,
    PixelEvent,
    PostbackKey,
    TrackerVersion,
    User,
)
from ..security import new_public_code
from ..serializers import conversion_admin_out, dt, payout_out
from ..services import analytics, commission, fraud_analysis
from ..services.common import audit, get_setting, now
from ..services.snippets import event_snippet, global_snippet, noscript_note, tracker_url
from .admin_core import parse_filters

router = APIRouter(prefix="/api/admin", tags=["admin-ops"])


# ---------------------------------------------------------------- tracking & pixels
@router.get("/tracking")
def tracking_overview(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = get_settings()
    stats = {r["event_type"]: r for r in db.execute(text("""
        SELECT event_type, count(*) total,
               count(*) FILTER (WHERE status='accepted') accepted,
               count(*) FILTER (WHERE status IN ('duplicate_event','duplicate_conversion')) duplicates,
               count(*) FILTER (WHERE status NOT IN ('accepted','duplicate_event','duplicate_conversion','test_received')) failed,
               count(*) FILTER (WHERE status='test_received') tests,
               max(received_at) last_received,
               max(received_at) FILTER (WHERE status IN ('accepted','test_received') AND NOT is_synthetic) last_verified
        FROM pixel_events GROUP BY event_type""")).mappings().all()}
    current = db.query(TrackerVersion).filter_by(is_current=True).one_or_none()
    events = []
    for e in db.query(ConversionEventType).order_by(ConversionEventType.id).all():
        st = stats.get(e.key) or {}
        verified = st.get("last_verified")
        events.append({
            "key": e.key, "name": e.name, "description": e.description, "placement_hint": e.placement_hint,
            "is_active": e.is_active, "snippet": event_snippet(e.key),
            "endpoint": f"{s.public_tracker_url}/pixel.gif?event={e.key}",
            "total": st.get("total", 0), "accepted": st.get("accepted", 0), "duplicates": st.get("duplicates", 0),
            "failed": st.get("failed", 0), "tests": st.get("tests", 0), "last_received": dt(st.get("last_received")),
            # Verified only when an actual request has been received – never because a snippet exists
            "install_status": "verified" if verified else ("receiving_errors" if st.get("total") else "not_verified"),
            "last_verified": dt(verified),
        })
    totals = db.execute(text("""SELECT count(*) total, count(*) FILTER (WHERE status='accepted') accepted,
        count(*) FILTER (WHERE status IN ('duplicate_event','duplicate_conversion')) duplicates,
        count(*) FILTER (WHERE status NOT IN ('accepted','duplicate_event','duplicate_conversion','test_received')) failed,
        max(received_at) last FROM pixel_events""")).mappings().one()
    return {
        "tracker_url": tracker_url(), "tracker_url_latest": tracker_url(versioned=False),
        "tracker_version": current.version if current else s.tracker_version,
        "tracker_versions": [{"version": v.version, "sha256": v.sha256, "is_current": v.is_current,
                              "released_at": dt(v.released_at), "changelog": v.changelog}
                             for v in db.query(TrackerVersion).order_by(TrackerVersion.id.desc()).all()],
        "pixel_endpoint": f"{s.public_tracker_url}/pixel.gif", "redirect_base": f"{s.public_redirect_url}/r/",
        "global_snippet": global_snippet(), "noscript_note": noscript_note(), "events": events,
        "totals": {**dict(totals), "last": dt(totals["last"])},
        "test_page": f"{s.public_api_url}/demo/pixel-test" if s.enable_demo else None,
        "postback_endpoint": f"{s.public_tracker_url}/postback",
        "trackier_base_url": s.public_tracker_url,
        "by_source": {r["source"]: dict(r) | {"last": dt(r["last"])} for r in db.execute(text("""
            SELECT source, count(*) total, count(*) FILTER (WHERE status='accepted') accepted,
                   count(*) FILTER (WHERE status NOT IN ('accepted','duplicate_event','duplicate_conversion','test_received')) failed,
                   max(received_at) last
            FROM pixel_events WHERE NOT is_synthetic GROUP BY source""")).mappings().all()},
        "demo_enabled": s.enable_demo,
    }


@router.get("/tracking/pixel-events")
def pixel_events(status: str | None = None, event_type: str | None = None, click_id: str | None = None,
                 page: int = 1, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(PixelEvent)
    if status:
        q = q.filter(PixelEvent.status == status)
    if event_type:
        q = q.filter(PixelEvent.event_type == event_type)
    if click_id:
        q = q.filter(PixelEvent.click_id == click_id)
    total = q.count()
    rows = q.order_by(PixelEvent.id.desc()).offset((page - 1) * 100).limit(100).all()
    return {"total": total, "items": [{"id": p.id, "received_at": dt(p.received_at), "click_id": p.click_id,
                                       "source": p.source,
                                       "event_type": p.event_type, "event_id": p.event_id, "status": p.status,
                                       "detail": p.detail, "is_test": p.is_test, "page_url": p.page_url,
                                       "tracker_version": p.tracker_version} for p in rows]}


# ---------------------------------------------------------------- postback keys
def _key_out(k: PostbackKey) -> dict:
    return {"id": k.id, "name": k.name, "key_prefix": k.key_prefix, "created_at": dt(k.created_at),
            "last_used_at": dt(k.last_used_at), "use_count": k.use_count, "revoked_at": dt(k.revoked_at),
            "active": k.revoked_at is None}


@router.get("/postback-keys")
def list_postback_keys(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"items": [_key_out(k) for k in db.query(PostbackKey).order_by(PostbackKey.id.desc()).all()]}


class PostbackKeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)


@router.post("/postback-keys", status_code=201)
def create_postback_key(body: PostbackKeyIn, request: Request, admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
    from ..services import postback as pb
    raw, prefix, h = pb.new_key()
    k = PostbackKey(name=body.name.strip(), key_prefix=prefix, key_hash=h, created_by=admin.id)
    db.add(k)
    db.flush()
    audit(db, admin, "postback_key.created", "postback_key", k.id, {"name": k.name, "prefix": prefix}, request)
    db.commit()
    # The full key is returned ONCE. Only its hash is stored.
    return {**_key_out(k), "key": raw}


@router.post("/postback-keys/{kid}/revoke")
def revoke_postback_key(kid: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    k = db.get(PostbackKey, kid) or _404()
    if k.revoked_at is None:
        k.revoked_at, k.revoked_by = now(), admin.id
        audit(db, admin, "postback_key.revoked", "postback_key", k.id, {"name": k.name, "prefix": k.key_prefix}, request)
        db.commit()
    return _key_out(k)


# ---------------------------------------------------------------- clicks
@router.get("/clicks")
def clicks(status: str | None = None, source: str | None = None, q: str | None = None, page: int = 1,
           f: analytics.Filters = Depends(parse_filters), _: User = Depends(require_admin), db: Session = Depends(get_db)):
    where = f.where("c", "click")
    params = dict(f.params)
    extra = ""
    if status:
        extra += " AND c.status = :st"; params["st"] = status
    if source:
        extra += " AND c.source = :src"; params["src"] = source
    if q:
        extra += " AND (c.click_id = :q OR c.referral_code = :q)"; params["q"] = q
    params.update({"off": (page - 1) * 100})
    rows = db.execute(text(f"""
        SELECT c.id, c.click_id, c.referral_code, c.status, c.is_unique, c.source, c.device_category, c.browser, c.os,
               c.country, c.region, c.risk_flags, c.is_synthetic, c.created_at, p.partner_code, cp.name AS campaign_name
        FROM click_events c LEFT JOIN partners p ON p.id = c.partner_id LEFT JOIN campaigns cp ON cp.id = c.campaign_id
        WHERE {where} {extra} ORDER BY c.id DESC LIMIT 100 OFFSET :off"""), params).mappings().all()
    summary = db.execute(text(f"""
        SELECT c.status, count(*) n FROM click_events c WHERE {where} GROUP BY 1"""), f.params).mappings().all()
    devices = db.execute(text(f"""
        SELECT coalesce(c.device_category,'unknown') device, count(*) n FROM click_events c
        WHERE c.status='valid' AND {where} GROUP BY 1"""), f.params).mappings().all()
    sources = db.execute(text(f"""
        SELECT c.source, count(*) n FROM click_events c WHERE c.status='valid' AND {where} GROUP BY 1"""), f.params).mappings().all()
    hours = db.execute(text(f"""
        SELECT extract(hour from c.created_at)::int h, count(*) n FROM click_events c
        WHERE c.status='valid' AND {where} GROUP BY 1 ORDER BY 1"""), f.params).mappings().all()
    return {"items": [{**dict(r), "created_at": dt(r["created_at"])} for r in rows],
            "by_status": [dict(r) for r in summary], "by_device": [dict(r) for r in devices],
            "by_source": [dict(r) for r in sources], "by_hour": [dict(r) for r in hours]}


# ---------------------------------------------------------------- conversions
@router.get("/conversions")
def conversions(min_risk: int | None = None, q: str | None = None, page: int = 1, page_size: int = Query(50, le=500),
                f: analytics.Filters = Depends(parse_filters), _: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = db.query(Conversion)
    if f.date_from:
        query = query.filter(Conversion.created_at >= f.date_from)
    if f.date_to:
        query = query.filter(Conversion.created_at < f.date_to)
    if f.campaign_id:
        query = query.filter(Conversion.campaign_id == f.campaign_id)
    if f.partner_ids:
        query = query.filter(Conversion.partner_id.in_(f.partner_ids))
    if f.agency_id:
        query = query.filter(Conversion.partner_id.in_(db.query(Partner.id).filter(Partner.agency_id == f.agency_id)))
    if f.event_type:
        query = query.filter(Conversion.event_type == f.event_type)
    if f.status:
        query = query.filter(Conversion.status == f.status)
    if not f.include_synthetic:
        query = query.filter(Conversion.is_synthetic.is_(False))
    if min_risk is not None:
        query = query.filter(Conversion.risk_score >= min_risk)
    if q:
        query = query.filter((Conversion.conversion_code == q) | (Conversion.click_id == q) | (Conversion.event_id == q))
    total = query.count()
    rows = query.order_by(Conversion.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "items": [conversion_admin_out(v) for v in rows]}


@router.get("/conversions/{conv_id}")
def conversion_detail(conv_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    v = db.get(Conversion, conv_id) or _404()
    click = db.get(ClickEvent, v.click_event_id)
    pixels = db.query(PixelEvent).filter(PixelEvent.click_id == v.click_id).order_by(PixelEvent.id).all()
    scores = db.query(FraudModelScore).filter_by(conversion_id=v.id).all()
    return {"conversion": conversion_admin_out(v),
            "click": {"click_id": click.click_id, "created_at": dt(click.created_at), "source": click.source,
                      "device": click.device_category, "browser": click.browser, "os": click.os,
                      "referrer": click.referrer, "status": click.status, "risk_flags": click.risk_flags},
            "pixel_events": [{"received_at": dt(p.received_at), "event_type": p.event_type, "event_id": p.event_id,
                              "status": p.status, "detail": p.detail} for p in pixels],
            "model_scores": [{"model_version": s.model_version, "score": s.score, "anomaly_score": s.anomaly_score,
                              "explanation": s.explanation} for s in scores]}


class ConvActionIn(BaseModel):
    status: Literal["approved", "rejected", "reversed"]
    reason: str | None = Field(None, max_length=300)


@router.post("/conversions/{conv_id}/status")
def conversion_status(conv_id: int, body: ConvActionIn, request: Request, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    v = db.get(Conversion, conv_id) or _404()
    old = v.status
    commission.transition(db, v, body.status, body.reason, admin.id)
    audit(db, admin, f"conversion.{body.status}", "conversion", v.conversion_code, {"from": old, "reason": body.reason}, request)
    db.commit()
    return conversion_admin_out(v)


class BulkConvIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=2000)
    status: Literal["approved", "rejected", "reversed"]
    reason: str | None = Field(None, max_length=300)


@router.post("/conversions/bulk")
def conversion_bulk(body: BulkConvIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ok, failed = [], []
    for cid in body.ids:
        v = db.get(Conversion, cid)
        if not v:
            failed.append({"id": cid, "error": "not found"}); continue
        try:
            with db.begin_nested():
                commission.transition(db, v, body.status, body.reason, admin.id)
            ok.append(cid)
        except HTTPException as e:
            failed.append({"id": cid, "error": e.detail})
    audit(db, admin, f"conversion.bulk_{body.status}", "conversion", None, {"ids": ok, "reason": body.reason}, request)
    db.commit()
    return {"updated": ok, "failed": failed}


# ---------------------------------------------------------------- fraud intelligence
@router.get("/fraud/overview")
def fraud_overview(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    th = get_setting(db, "fraud_thresholds")
    f = analytics.Filters(date_from=now() - timedelta(days=30))
    top_rules = db.execute(text("""SELECT rule_key, count(*) n, sum(points) pts FROM fraud_flags
        WHERE created_at >= now() - interval '30 days' GROUP BY 1 ORDER BY n DESC LIMIT 12""")).mappings().all()
    sus_partners = db.execute(text("""
        SELECT p.id, p.partner_code, u.name, u.status, count(v.id) conversions,
               count(v.id) FILTER (WHERE v.risk_score >= :high) flagged, round(avg(v.risk_score)) avg_risk,
               max(v.risk_score) max_risk,
               (SELECT max(fc.risk_score) FROM fraud_cases fc WHERE fc.partner_id = p.id AND fc.status IN ('open','investigating')) case_score
        FROM partners p JOIN users u ON u.id = p.user_id
        JOIN conversions v ON v.partner_id = p.id AND v.created_at >= now() - interval '30 days'
        GROUP BY p.id, u.name, u.status HAVING count(v.id) FILTER (WHERE v.risk_score >= :high) > 0
            OR (SELECT count(*) FROM fraud_cases fc WHERE fc.partner_id = p.id AND fc.status IN ('open','investigating')) > 0
        ORDER BY flagged DESC, avg_risk DESC LIMIT 25"""), {"high": th["high"]}).mappings().all()
    sus_campaigns = db.execute(text("""
        SELECT cp.id, cp.campaign_code, cp.name, count(v.id) conversions,
               count(v.id) FILTER (WHERE v.risk_score >= :high) flagged, round(avg(v.risk_score)) avg_risk
        FROM campaigns cp JOIN conversions v ON v.campaign_id = cp.id AND v.created_at >= now() - interval '30 days'
        GROUP BY cp.id HAVING count(v.id) > 0 ORDER BY flagged DESC LIMIT 10"""), {"high": th["high"]}).mappings().all()
    cases = db.query(FraudCase.status, func.count(FraudCase.id)).group_by(FraudCase.status).all()
    model = db.query(FraudModel).filter_by(is_active=True).one_or_none()
    return {
        "thresholds": th, "risk_distribution": analytics.risk_distribution(db, f, th),
        "timeseries": analytics.timeseries(db, analytics.Filters(date_from=now() - timedelta(days=30))),
        "top_rules": [dict(r) for r in top_rules],
        "suspicious_partners": [{**dict(r), "avg_risk": float(r["avg_risk"] or 0)} for r in sus_partners],
        "suspicious_campaigns": [{**dict(r), "avg_risk": float(r["avg_risk"] or 0)} for r in sus_campaigns],
        "case_counts": {s: n for s, n in cases},
        "flagged_conversions_30d": db.query(Conversion).filter(Conversion.risk_score >= th["high"],
                                                               Conversion.created_at >= now() - timedelta(days=30)).count(),
        "active_model": _model_out(model) if model else None,
    }


def _case_out(c: FraudCase, full: bool = False) -> dict:
    out = {"id": c.id, "case_code": c.case_code, "subject_type": c.subject_type, "title": c.title,
           "risk_score": c.risk_score, "risk_level": c.risk_level, "status": c.status,
           "partner": {"id": c.partner.id, "partner_code": c.partner.partner_code, "name": c.partner.user.name,
                       "status": c.partner.user.status} if c.partner else None,
           "campaign": {"id": c.campaign.id, "name": c.campaign.name, "code": c.campaign.campaign_code} if c.campaign else None,
           "signal_count": len(c.signals or []), "is_synthetic": c.is_synthetic,
           "created_at": dt(c.created_at), "updated_at": dt(c.updated_at)}
    if full:
        out.update({"signals": c.signals, "related_click_ids": c.related_click_ids,
                    "related_conversion_ids": c.related_conversion_ids, "recommended_action": c.recommended_action,
                    "uncertainty_note": c.uncertainty_note, "model_score": c.model_score})
    return out


@router.get("/fraud/cases")
def fraud_cases(status: str | None = None, level: str | None = None, _: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    q = db.query(FraudCase)
    if status:
        q = q.filter(FraudCase.status == status)
    if level:
        q = q.filter(FraudCase.risk_level == level)
    return {"items": [_case_out(c) for c in q.order_by(FraudCase.risk_score.desc(), FraudCase.id.desc()).limit(300).all()]}


@router.get("/fraud/cases/{case_id}")
def fraud_case(case_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(FraudCase, case_id) or _404()
    convs = []
    if c.related_conversion_ids:
        convs = db.query(Conversion).filter(Conversion.conversion_code.in_(c.related_conversion_ids)).all()
    elif c.partner_id:
        convs = db.query(Conversion).filter(Conversion.partner_id == c.partner_id) \
            .order_by(Conversion.risk_score.desc()).limit(50).all()
    timeline = []
    if c.partner_id:
        rows = db.execute(text("""
            SELECT date_trunc('hour', created_at) h, count(*) n, count(*) FILTER (WHERE risk_score >= 60) flagged
            FROM conversions WHERE partner_id = :p AND created_at >= now() - interval '14 days'
            GROUP BY 1 ORDER BY 1"""), {"p": c.partner_id}).mappings().all()
        timeline = [{"t": dt(r["h"]), "conversions": r["n"], "flagged": r["flagged"]} for r in rows]
    flags = db.query(FraudFlag).filter(
        (FraudFlag.case_id == c.id) | ((FraudFlag.partner_id == c.partner_id) & (FraudFlag.partner_id.isnot(None)))
    ).order_by(FraudFlag.id.desc()).limit(100).all()
    notes = db.query(FraudCaseNote).filter_by(case_id=c.id).order_by(FraudCaseNote.id).all()
    return {"case": _case_out(c, full=True), "conversions": [conversion_admin_out(v) for v in convs],
            "timeline": timeline,
            "flags": [{"rule": f.rule_key, "points": f.points, "entity_type": f.entity_type, "evidence": f.evidence,
                       "created_at": dt(f.created_at)} for f in flags],
            "notes": [{"id": n.id, "body": n.body, "author": db.get(User, n.author_id).name if n.author_id else "system",
                       "created_at": dt(n.created_at)} for n in notes]}


class CaseActionIn(BaseModel):
    action: Literal["investigate", "mark_legitimate", "confirm_fraud", "close", "reject_conversions",
                    "approve_conversions", "suspend_partner"]
    note: str | None = Field(None, max_length=4000)


@router.post("/fraud/cases/{case_id}/action")
def case_action(case_id: int, body: CaseActionIn, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    c = db.get(FraudCase, case_id) or _404()
    result = {}
    if body.action == "investigate":
        c.status = "investigating"
    elif body.action == "mark_legitimate":
        c.status = "legitimate"
    elif body.action == "confirm_fraud":
        c.status = "confirmed_fraud"
    elif body.action == "close":
        c.status = "closed"
    elif body.action in {"reject_conversions", "approve_conversions"}:
        target = "rejected" if body.action == "reject_conversions" else "approved"
        n = 0
        for v in db.query(Conversion).filter(Conversion.conversion_code.in_(c.related_conversion_ids or [])).all():
            if v.status == "pending" or (target == "rejected" and v.status == "approved"):
                commission.transition(db, v, target, f"Fraud case {c.case_code}", admin.id)
                n += 1
        result["conversions_updated"] = n
    elif body.action == "suspend_partner":
        if not c.partner:
            raise HTTPException(400, "Case has no partner")
        u = c.partner.user
        if u.status == "active":
            u.status = "suspended"
            u.token_version += 1
    if body.note:
        db.add(FraudCaseNote(case_id=c.id, author_id=admin.id, body=body.note))
    audit(db, admin, f"fraud_case.{body.action}", "fraud_case", c.case_code, {"note": body.note, **result}, request)
    db.commit()
    return {"case": _case_out(c, full=True), **result}


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("/fraud/cases/{case_id}/notes")
def case_note(case_id: int, body: NoteIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(FraudCase, case_id) or _404()
    db.add(FraudCaseNote(case_id=c.id, author_id=admin.id, body=body.body))
    audit(db, admin, "fraud_case.note", "fraud_case", c.case_code, None, request)
    db.commit()
    return {"ok": True}


@router.post("/fraud/run-analysis")
def run_analysis(request: Request, days: int = 30, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    res = fraud_analysis.run_analysis(db, days=days)
    audit(db, admin, "fraud.run_analysis", None, None, res, request)
    db.commit()
    return res


def _model_out(m: FraudModel) -> dict:
    return {"id": m.id, "version": m.version, "algorithm": m.algorithm, "features": m.features, "metrics": m.metrics,
            "training_data": m.training_data, "validation_status": m.validation_status, "is_active": m.is_active,
            "created_at": dt(m.created_at)}


@router.get("/fraud/models")
def models(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"items": [_model_out(m) for m in db.query(FraudModel).order_by(FraudModel.id.desc()).all()],
            "training": _training_state}


_training_state = {"running": False, "last_error": None}


@router.post("/fraud/models/train")
def train_model(request: Request, n_clicks: int = Query(100_000, ge=5000, le=300_000), admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    if _training_state["running"]:
        raise HTTPException(409, "Training already running")
    audit(db, admin, "fraud.model_train", None, None, {"n_clicks": n_clicks}, request)
    db.commit()

    def job():
        _training_state.update(running=True, last_error=None)
        s = SessionLocal()
        try:
            from ..services.fraud_ml import train
            train(s, n_clicks=n_clicks)
        except Exception as e:  # surfaced in the UI
            _training_state["last_error"] = str(e)
        finally:
            s.close()
            _training_state["running"] = False

    threading.Thread(target=job, daemon=True).start()
    return {"started": True}


@router.post("/fraud/models/{mid}/activate")
def activate_model(mid: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(FraudModel, mid) or _404()
    db.query(FraudModel).update({FraudModel.is_active: False})
    m.is_active = True
    audit(db, admin, "fraud.model_activate", "fraud_model", m.version, None, request)
    db.commit()
    return _model_out(m)


@router.post("/fraud/models/deactivate")
def deactivate_models(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    db.query(FraudModel).update({FraudModel.is_active: False})
    audit(db, admin, "fraud.model_deactivate", None, None, None, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- earnings & payouts
@router.get("/payouts/summary")
def payout_summary(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT p.id partner_id, p.partner_code, u.name, u.status, p.payout_method,
               coalesce(sum(e.amount) FILTER (WHERE e.status='pending'),0) pending,
               coalesce(sum(e.amount) FILTER (WHERE e.status='approved' AND e.payout_id IS NULL),0) payable,
               coalesce(sum(e.amount) FILTER (WHERE e.status='paid'),0) paid
        FROM partners p JOIN users u ON u.id = p.user_id JOIN earnings e ON e.partner_id = p.id
        GROUP BY p.id, u.name, u.status ORDER BY payable DESC""")).mappings().all()
    batches = db.query(PayoutBatch).order_by(PayoutBatch.id.desc()).limit(50).all()
    return {"partners": [{**dict(r), "pending": float(r["pending"]), "payable": float(r["payable"]), "paid": float(r["paid"])}
                         for r in rows],
            "totals": {"pending": sum(float(r["pending"]) for r in rows), "payable": sum(float(r["payable"]) for r in rows),
                       "paid": sum(float(r["paid"]) for r in rows)},
            "batches": [{"id": b.id, "batch_code": b.batch_code, "status": b.status, "total_amount": float(b.total_amount),
                         "note": b.note, "created_at": dt(b.created_at)} for b in batches]}


class BatchIn(BaseModel):
    partner_ids: list[int] | None = None  # None = every partner with a positive payable balance
    min_amount: Decimal = Field(Decimal("1"), ge=0)
    note: str | None = Field(None, max_length=300)


@router.post("/payouts/batches", status_code=201)
def create_batch(body: BatchIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(Earning.partner_id, func.sum(Earning.amount)).filter(Earning.status == "approved", Earning.payout_id.is_(None))
    if body.partner_ids:
        q = q.filter(Earning.partner_id.in_(body.partner_ids))
    balances = {pid: Decimal(a) for pid, a in q.group_by(Earning.partner_id).all() if Decimal(a) >= body.min_amount}
    if not balances:
        raise HTTPException(409, "No approved, unpaid balances to pay")
    batch = PayoutBatch(batch_code=new_public_code("BATCH"), note=body.note, created_by=admin.id,
                        total_amount=sum(balances.values()))
    db.add(batch)
    db.flush()
    for pid, amount in balances.items():
        partner = db.get(Partner, pid)
        if partner.user.status == "suspended":
            continue  # held: suspended partners are not paid automatically
        p = Payout(payout_code=new_public_code("PAY"), batch_id=batch.id, partner_id=pid, amount=amount,
                   method=partner.payout_method, created_by=admin.id)
        db.add(p)
        db.flush()
        # lock and attach exactly the ledger rows summed above
        rows = db.query(Earning).filter(Earning.partner_id == pid, Earning.status == "approved",
                                        Earning.payout_id.is_(None)).with_for_update().all()
        total = sum(Decimal(e.amount) for e in rows)
        p.amount = total
        for e in rows:
            e.payout_id = p.id
    db.flush()
    batch.total_amount = db.query(func.coalesce(func.sum(Payout.amount), 0)).filter(Payout.batch_id == batch.id).scalar()
    audit(db, admin, "payout.batch_create", "payout_batch", batch.batch_code, {"total": batch.total_amount}, request)
    db.commit()
    return {"batch_id": batch.id, "batch_code": batch.batch_code, "total_amount": float(batch.total_amount)}


@router.get("/payouts")
def list_payouts(batch_id: int | None = None, status: str | None = None, _: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    q = db.query(Payout)
    if batch_id:
        q = q.filter(Payout.batch_id == batch_id)
    if status:
        q = q.filter(Payout.status == status)
    return {"items": [payout_out(p) for p in q.order_by(Payout.id.desc()).limit(500).all()]}


class PayoutActionIn(BaseModel):
    action: Literal["mark_paid", "mark_failed"]
    reference: str | None = Field(None, max_length=160)


@router.post("/payouts/{pid}/action")
def payout_action(pid: int, body: PayoutActionIn, request: Request, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    p = db.query(Payout).filter_by(id=pid).with_for_update().one_or_none() or _404()
    if p.status != "processing":
        raise HTTPException(409, f"Payout is already {p.status}")
    earnings = db.query(Earning).filter_by(payout_id=p.id).with_for_update().all()
    if body.action == "mark_paid":
        if not body.reference:
            raise HTTPException(422, "A transaction reference is required")
        p.status, p.reference, p.paid_at = "paid", body.reference, now()
        for e in earnings:
            e.status = "paid"
            conv = db.get(Conversion, e.conversion_id)
            if e.kind == "commission" and conv.status == "approved":
                conv.status = "paid"
    else:
        p.status = "failed"
        for e in earnings:
            e.payout_id = None  # back to payable balance
    _maybe_complete_batch(db, p.batch_id)
    audit(db, admin, f"payout.{body.action}", "payout", p.payout_code, {"reference": body.reference,
                                                                        "amount": p.amount}, request)
    db.commit()
    return payout_out(p)


def _maybe_complete_batch(db: Session, batch_id: int | None):
    if not batch_id:
        return
    open_ = db.query(Payout).filter_by(batch_id=batch_id, status="processing").count()
    if open_ == 0:
        db.get(PayoutBatch, batch_id).status = "completed"


# ---------------------------------------------------------------- reports / exports
REPORTS = {
    "conversions": """SELECT v.conversion_code, v.created_at, p.partner_code, u.name partner_name, cp.campaign_code,
        cp.name campaign_name, v.event_type, v.status, v.commission_amount, v.order_value, v.risk_score, v.risk_level,
        v.click_id, v.event_id, v.is_synthetic FROM conversions v JOIN partners p ON p.id=v.partner_id
        JOIN users u ON u.id=p.user_id JOIN campaigns cp ON cp.id=v.campaign_id WHERE {w} ORDER BY v.id DESC LIMIT 200000""",
    "clicks": """SELECT c.click_id, c.created_at, p.partner_code, cp.campaign_code, c.status, c.is_unique, c.source,
        c.device_category, c.browser, c.os, c.country, c.region, c.is_synthetic FROM click_events c
        LEFT JOIN partners p ON p.id=c.partner_id LEFT JOIN campaigns cp ON cp.id=c.campaign_id
        WHERE {w} ORDER BY c.id DESC LIMIT 200000""",
    "partners": None,
    "payouts": """SELECT py.payout_code, b.batch_code, p.partner_code, u.name partner_name, py.amount, py.status, py.method,
        py.reference, py.created_at, py.paid_at FROM payouts py JOIN partners p ON p.id=py.partner_id
        JOIN users u ON u.id=p.user_id LEFT JOIN payout_batches b ON b.id=py.batch_id ORDER BY py.id DESC""",
}


@router.get("/reports/{kind}.{fmt}")
def export_report(kind: str, fmt: Literal["csv", "xlsx"], request: Request,
                  f: analytics.Filters = Depends(parse_filters), admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    if kind not in REPORTS:
        raise HTTPException(404, "Unknown report")
    if kind == "partners":
        rows = analytics.by_partner(db, f, limit=100000)
    else:
        alias = {"conversions": "v", "clicks": "c"}.get(kind)
        w = f.where(alias, "conv" if alias == "v" else "click") if alias else "TRUE"
        rows = [dict(r) for r in db.execute(text(REPORTS[kind].format(w=w)), f.params).mappings().all()]
    audit(db, admin, "report.export", "report", kind, {"format": fmt, "rows": len(rows)}, request)
    db.commit()
    cols = list(rows[0].keys()) if rows else ["no_data"]
    fname = f"trusttrack_{kind}_{now().strftime('%Y%m%d_%H%M')}.{fmt}"
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(v) for k, v in r.items()})
        data, mt = buf.getvalue().encode(), "text/csv"
    else:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = kind
        ws.append(cols)
        for r in rows:
            ws.append([_cell(r.get(c)) for c in cols])
        out = io.BytesIO()
        wb.save(out)
        data, mt = out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return StreamingResponse(io.BytesIO(data), media_type=mt,
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


def _cell(v):
    if hasattr(v, "isoformat"):
        return v.replace(tzinfo=None).isoformat(sep=" ", timespec="seconds") if hasattr(v, "tzinfo") else v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, str) and v[:1] in {"=", "+", "-", "@"}:
        return "'" + v  # CSV/Excel formula injection guard
    return v


def _404():
    raise HTTPException(404, "Not found")
