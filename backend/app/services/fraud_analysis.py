"""Batch fraud analysis over a time window (run on demand from Admin > Fraud Intelligence,
or on a schedule via `python -m scripts.run_fraud_analysis`).

Combines:
  * peer-relative statistics (robust z-scores: median / MAD) on partner behaviour,
  * rule checks (click flooding, bursts, network/device concentration, timing),
  * an unsupervised Isolation Forest over the partner feature matrix,
  * agency-member and campaign-level change detection,
and opens/updates explainable cases. A partner is only escalated when signals from at
least two independent families agree.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..models import FraudCase, FraudModelScore, Partner
from . import fraud_rules
from .common import get_setting, now, risk_level


def _num(v) -> float:
    """JSON-safe float (Postgres JSON rejects NaN/Infinity)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if np.isfinite(f) else 0.0


def _robust_z(s: pd.Series) -> pd.Series:
    med = s.median()
    mad = (s - med).abs().median() or (s.std() or 1.0) / 1.4826 or 1.0
    return (s - med) / (1.4826 * mad)


def run_analysis(db: Session, days: int = 30, include_synthetic: bool = True) -> dict:
    since = now() - timedelta(days=days)
    syn = "" if include_synthetic else "AND NOT is_synthetic"
    clicks = pd.read_sql(text(f"""
        SELECT partner_id,
               count(*) FILTER (WHERE status='valid') AS valid_clicks,
               count(*) FILTER (WHERE status='bot') AS bot_clicks,
               count(*) FILTER (WHERE status='valid' AND NOT is_unique) AS dup_clicks,
               count(*) FILTER (WHERE risk_flags::text LIKE '%click_flood%') AS flood_clicks,
               count(DISTINCT ip_hash) AS distinct_ips,
               max(cnt_ip) AS top_ip_clicks
        FROM (SELECT *, count(*) OVER (PARTITION BY partner_id, ip_hash) AS cnt_ip FROM click_events
              WHERE created_at >= :since AND partner_id IS NOT NULL {syn}) x
        GROUP BY partner_id"""), db.connection(), params={"since": since})
    convs = pd.read_sql(text(f"""
        SELECT partner_id, count(*) AS conversions,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds_from_click) AS median_secs,
               avg(CASE WHEN seconds_from_click < :minsecs THEN 1 ELSE 0 END) AS fast_share,
               avg(CASE WHEN risk_score >= 60 THEN 1 ELSE 0 END) AS high_risk_share,
               count(DISTINCT ip_hash) AS conv_ips,
               count(DISTINCT fingerprint) AS conv_fps
        FROM conversions WHERE created_at >= :since {syn} GROUP BY partner_id"""), db.connection(),
        params={"since": since, "minsecs": int(get_setting(db, "min_seconds_click_to_conversion") or 8)})
    bursts = pd.read_sql(text(f"""
        SELECT partner_id, max(n) AS max_hour, avg(n) AS avg_hour FROM (
          SELECT partner_id, date_trunc('hour', created_at) h, count(*) n FROM conversions
          WHERE created_at >= :since {syn} GROUP BY 1, 2) t GROUP BY partner_id"""), db.connection(), params={"since": since})
    regions = pd.read_sql(text(f"""
        SELECT partner_id, max(n)::float / sum(n) AS top_region_share, sum(n) AS n FROM (
          SELECT partner_id, coalesce(region, country, 'unknown') r, count(*) n FROM click_events
          WHERE created_at >= :since AND status='valid' AND partner_id IS NOT NULL {syn} GROUP BY 1, 2) t
        GROUP BY partner_id"""), db.connection(), params={"since": since})
    dups = pd.read_sql(text("""
        SELECT c.partner_id, count(*) AS dup_pixels FROM pixel_events p JOIN click_events c ON c.click_id = p.click_id
        WHERE p.received_at >= :since AND p.status IN ('duplicate_event','duplicate_conversion') GROUP BY 1"""),
        db.connection(), params={"since": since})

    df = clicks.merge(convs, on="partner_id", how="outer").merge(bursts, on="partner_id", how="left") \
        .merge(regions, on="partner_id", how="left").merge(dups, on="partner_id", how="left").fillna(0)
    if df.empty:
        return {"partners_analysed": 0, "cases_opened_or_updated": 0}
    df["conv_rate"] = df.conversions / df.valid_clicks.clip(lower=1)
    df["top_ip_share"] = df.top_ip_clicks / (df.valid_clicks + df.bot_clicks).clip(lower=1)
    df["burst_ratio"] = df.max_hour / df.avg_hour.clip(lower=1)
    df["conv_ip_diversity"] = df.conv_ips / df.conversions.clip(lower=1)
    df["z_clicks"] = _robust_z(np.log1p(df.valid_clicks))
    df["z_conv_rate"] = _robust_z(df.conv_rate)
    df = df.replace([np.inf, -np.inf], np.nan).fillna(0)

    feature_cols = ["conv_rate", "top_ip_share", "burst_ratio", "fast_share", "bot_clicks", "flood_clicks",
                    "conv_ip_diversity", "top_region_share", "dup_pixels", "z_clicks"]
    iso_scores = np.zeros(len(df))
    if len(df) >= 8:
        from sklearn.ensemble import IsolationForest
        X = df[feature_cols].astype(float).values
        iso = IsolationForest(n_estimators=200, contamination="auto", random_state=0).fit(X)
        raw = -iso.score_samples(X)
        iso_scores = (raw - raw.min()) / ((raw.max() - raw.min()) or 1)
    df["iso"] = iso_scores

    thresholds = get_setting(db, "fraud_thresholds")
    opened = 0
    version = f"iforest-partner-{now().strftime('%Y%m%d%H%M')}"
    for _, r in df.iterrows():
        pid = int(r.partner_id)
        sig: list[dict] = []
        evid = {"window_days": days}
        if r.z_clicks > 3.5 and r.valid_clicks > 200:
            fraud_rules._add(sig, "volume", "abnormal_click_volume", 15,
                             f"Click volume is {r.z_clicks:.1f} robust SDs above the partner median.",
                             {**evid, "valid_clicks": int(r.valid_clicks)})
        if r.flood_clicks >= 20:
            fraud_rules._add(sig, "traffic", "click_flooding", 25,
                             f"{int(r.flood_clicks)} clicks arrived in floods from single sources.", evid)
        if r.bot_clicks >= 20 and r.bot_clicks / max(1, r.valid_clicks + r.bot_clicks) > 0.15:
            fraud_rules._add(sig, "automation", "automated_bot_traffic", 25,
                             f"{int(r.bot_clicks)} clicks ({r.bot_clicks / max(1, r.valid_clicks + r.bot_clicks):.0%}) "
                             "came from automated user agents.", evid)
        if r.top_ip_share > 0.3 and (r.valid_clicks + r.bot_clicks) >= 50:
            fraud_rules._add(sig, "network", "repeated_clicks_suspicious_source", 15,
                             f"{r.top_ip_share:.0%} of clicks come from a single network address.", evid)
        if r.conversions >= 20 and r.z_conv_rate > 3.5 and r.conv_rate > 0.35:
            fraud_rules._add(sig, "conversion", "unusual_click_to_conversion_ratio", 20,
                             f"Conversion rate {r.conv_rate:.0%} vs peer median {df.conv_rate.median():.0%}.", evid)
        if r.conversions >= 10 and r.fast_share > 0.3:
            fraud_rules._add(sig, "timing", "suspicious_conversion_timing", 25,
                             f"{r.fast_share:.0%} of conversions completed within seconds of the click "
                             f"(median {r.median_secs:.0f}s).", evid)
        if r.conversions >= 20 and r.burst_ratio > 8 and r.max_hour >= 12:
            fraud_rules._add(sig, "velocity", "signup_burst", 20,
                             f"Peak hour had {int(r.max_hour)} conversions vs an average of {r.avg_hour:.1f}.", evid)
        if r.conversions >= 15 and r.conv_ip_diversity < 0.3:
            fraud_rules._add(sig, "device", "conversion_device_concentration", 15,
                             f"{int(r.conversions)} conversions from only {int(r.conv_ips)} network addresses.", evid)
        if r.n >= 100 and r.top_region_share > 0.92:
            fraud_rules._add(sig, "geo", "geographic_concentration", 8,
                             f"{r.top_region_share:.0%} of clicks from one region (may be a campus campaign).", evid)
        if r.dup_pixels >= 10:
            fraud_rules._add(sig, "integrity", "repeated_conversion_event_ids", 15,
                             f"{int(r.dup_pixels)} duplicate conversion pixel requests.", evid)
        if r.iso > 0.85 and sig:
            fraud_rules._add(sig, "model", "isolation_forest_outlier", 10,
                             f"Isolation Forest ranks this partner in the most anomalous tail "
                             f"(normalised {r.iso:.2f}) relative to peers.", evid)
        db.add(FraudModelScore(model_version=version, entity_type="partner", partner_id=pid,
                               score=round(_num(r.iso), 4), anomaly_score=round(_num(r.iso), 4),
                               explanation=[{"feature": c, "value": round(_num(r[c]), 4)} for c in feature_cols]))
        if not sig:
            continue
        score, sig = fraud_rules.combine(sig)
        if score >= thresholds["medium"] and len({s["family"] for s in sig}) >= 2:
            fraud_rules.open_or_update_case(db, partner_id=pid, campaign_id=None, score=score, signals=sig,
                                            title="Partner behaviour anomaly", model_score=float(r.iso))
            opened += 1

    opened += _agency_member_anomalies(db, since, thresholds)
    opened += _campaign_changes(db, thresholds)
    opened += _invalid_referral_patterns(db, since)
    db.commit()
    return {"partners_analysed": int(len(df)), "cases_opened_or_updated": opened, "model_version": version}


def _agency_member_anomalies(db: Session, since, thresholds) -> int:
    rows = db.execute(text("""
        SELECT p.agency_id, p.id AS partner_id, count(c.id) AS conv,
               avg(c.risk_score) AS avg_risk
        FROM partners p LEFT JOIN conversions c ON c.partner_id = p.id AND c.created_at >= :since
        WHERE p.agency_id IS NOT NULL GROUP BY 1, 2"""), {"since": since}).mappings().all()
    df = pd.DataFrame(rows)
    n = 0
    if df.empty:
        return 0
    for agency_id, g in df.groupby("agency_id"):
        total = g.conv.sum()
        if total < 30 or len(g) < 2:
            continue
        for _, r in g.iterrows():
            share = r.conv / total
            if share > 0.7 and (r.avg_risk or 0) > 25:
                sig = []
                fraud_rules._add(sig, "agency", "agency_member_dominance", 15,
                                 f"One member generated {share:.0%} of the agency's conversions.", {"agency_id": int(agency_id)})
                fraud_rules._add(sig, "risk", "elevated_member_risk", 15,
                                 f"Member's average conversion risk score is {r.avg_risk:.0f}.", {})
                score, sig = fraud_rules.combine(sig)
                fraud_rules.open_or_update_case(db, partner_id=int(r.partner_id), campaign_id=None, score=score,
                                                signals=sig, title="Agency member anomaly")
                n += 1
    return n


def _campaign_changes(db: Session, thresholds) -> int:
    rows = db.execute(text("""
        SELECT campaign_id,
               count(*) FILTER (WHERE created_at >= now() - interval '24 hours') AS last24,
               count(*) FILTER (WHERE created_at < now() - interval '24 hours'
                                  AND created_at >= now() - interval '8 days') / 7.0 AS daily_avg
        FROM conversions GROUP BY campaign_id""")).mappings().all()
    n = 0
    for r in rows:
        if r["last24"] >= 25 and r["last24"] > 4 * max(1.0, float(r["daily_avg"] or 0)):
            sig = []
            fraud_rules._add(sig, "campaign", "campaign_conversion_spike", 25,
                             f"{r['last24']} conversions in 24h vs a 7-day daily average of {float(r['daily_avg']):.1f}.", {})
            fraud_rules._add(sig, "velocity", "campaign_velocity", 10, "Sudden step-change in campaign volume.", {})
            score, sig = fraud_rules.combine(sig)
            fraud_rules.open_or_update_case(db, partner_id=None, campaign_id=int(r["campaign_id"]), score=score,
                                            signals=sig, subject="campaign", title="Campaign-level conversion spike")
            n += 1
    return n


def _invalid_referral_patterns(db: Session, since) -> int:
    rows = db.execute(text("""
        SELECT ip_hash, count(*) n, count(DISTINCT referral_code) codes FROM click_events
        WHERE status='invalid_code' AND created_at >= :since GROUP BY ip_hash HAVING count(*) >= 25"""),
        {"since": since}).mappings().all()
    if not rows:
        return 0
    sig = []
    fraud_rules._add(sig, "integrity", "repeated_invalid_referrals", 20,
                     f"{len(rows)} network sources probed invalid referral codes "
                     f"(max {max(r['n'] for r in rows)} attempts, {max(r['codes'] for r in rows)} distinct codes).",
                     {"sources": len(rows)})
    fraud_rules._add(sig, "automation", "code_enumeration", 15, "Pattern resembles referral-code enumeration.", {})
    score, sig = fraud_rules.combine(sig)
    fraud_rules.open_or_update_case(db, partner_id=None, campaign_id=None, score=score, signals=sig,
                                    subject="network", title="Invalid referral code probing")
    return 1


def partner_case_count(db: Session) -> int:
    return db.query(FraudCase).filter(FraudCase.status.in_(["open", "investigating"])).count()
