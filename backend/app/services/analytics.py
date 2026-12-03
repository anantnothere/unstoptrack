"""Dashboard metrics computed from the database. Partner-scoped callers must always pass
partner_ids – there is no code path that returns another partner's rows to a promoter."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from .common import now


@dataclass
class Filters:
    date_from: datetime | None = None
    date_to: datetime | None = None
    campaign_id: int | None = None
    partner_ids: list[int] | None = None  # None = all (admin only)
    agency_id: int | None = None
    event_type: str | None = None
    status: str | None = None
    statuses: list[str] | None = None  # restrict conversions to these statuses (partner-facing views)
    include_synthetic: bool = True
    params: dict = field(default_factory=dict)

    def where(self, alias: str, kind: str) -> str:
        """kind: 'click' | 'conv'"""
        c = []
        p = self.params
        if self.date_from:
            c.append(f"{alias}.created_at >= :date_from"); p["date_from"] = self.date_from
        if self.date_to:
            c.append(f"{alias}.created_at < :date_to"); p["date_to"] = self.date_to
        if self.campaign_id:
            c.append(f"{alias}.campaign_id = :campaign_id"); p["campaign_id"] = self.campaign_id
        if self.partner_ids is not None:
            c.append(f"{alias}.partner_id = ANY(:partner_ids)"); p["partner_ids"] = list(self.partner_ids) or [-1]
        if self.agency_id:
            c.append(f"{alias}.partner_id IN (SELECT id FROM partners WHERE agency_id = :agency_id)")
            p["agency_id"] = self.agency_id
        if not self.include_synthetic:
            c.append(f"NOT {alias}.is_synthetic")
        if kind == "conv":
            if self.event_type:
                c.append(f"{alias}.event_type = :event_type"); p["event_type"] = self.event_type
            if self.statuses is not None:
                c.append(f"{alias}.status = ANY(:statuses)"); p["statuses"] = list(self.statuses) or ["-"]
            if self.status:
                c.append(f"{alias}.status = :status"); p["status"] = self.status
        return " AND ".join(c) or "TRUE"


def kpis(db: Session, f: Filters, admin: bool) -> dict:
    cw, vw = f.where("c", "click"), f.where("v", "conv")
    clicks = db.execute(text(f"""
        SELECT count(*) FILTER (WHERE c.status='valid') AS total_clicks,
               count(*) FILTER (WHERE c.status='valid' AND c.is_unique) AS unique_clicks,
               count(*) FILTER (WHERE c.status='valid' AND c.source='qr') AS qr_clicks,
               count(*) FILTER (WHERE c.status<>'valid') AS filtered_clicks
        FROM click_events c WHERE c.partner_id IS NOT NULL AND {cw}"""), f.params).mappings().one()
    conv = db.execute(text(f"""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE v.status='pending') AS pending,
               count(*) FILTER (WHERE v.status='approved') AS approved,
               count(*) FILTER (WHERE v.status='paid') AS paid,
               count(*) FILTER (WHERE v.status='rejected') AS rejected,
               count(*) FILTER (WHERE v.status='reversed') AS reversed,
               count(*) FILTER (WHERE v.risk_score >= 60) AS flagged,
               count(DISTINCT v.click_id) AS referrals,
               coalesce(sum(v.commission_amount) FILTER (WHERE v.status IN ('pending','approved','paid')), 0) AS total_earnings,
               coalesce(sum(v.commission_amount) FILTER (WHERE v.status='pending'), 0) AS pending_earnings,
               coalesce(sum(v.commission_amount) FILTER (WHERE v.status='approved'), 0) AS approved_earnings,
               coalesce(sum(v.commission_amount) FILTER (WHERE v.status='paid'), 0) AS paid_earnings
        FROM conversions v WHERE {vw}"""), f.params).mappings().one()
    successful = conv["approved"] + conv["paid"]
    out = {
        "total_clicks": clicks["total_clicks"], "unique_clicks": clicks["unique_clicks"], "qr_clicks": clicks["qr_clicks"],
        "total_conversions": conv["total"], "total_referrals": conv["referrals"],
        "successful_conversions": successful, "pending_conversions": conv["pending"],
        "approved_conversions": conv["approved"], "paid_conversions": conv["paid"],
        "rejected_conversions": conv["rejected"], "reversed_conversions": conv["reversed"],
        "conversion_rate": round(100 * conv["total"] / clicks["total_clicks"], 2) if clicks["total_clicks"] else 0.0,
        "total_earnings": float(conv["total_earnings"]), "pending_earnings": float(conv["pending_earnings"]),
        "approved_earnings": float(conv["approved_earnings"]), "paid_earnings": float(conv["paid_earnings"]),
    }
    if admin:
        out["filtered_clicks"] = clicks["filtered_clicks"]
        out["flagged_conversions"] = conv["flagged"]
        org = db.execute(text("""
            SELECT (SELECT count(*) FROM partners p JOIN users u ON u.id=p.user_id WHERE p.kind <> 'agency') AS total_partners,
                   (SELECT count(*) FROM partners p JOIN users u ON u.id=p.user_id WHERE p.kind <> 'agency' AND u.status='active') AS active_partners,
                   (SELECT count(*) FROM agencies) AS total_agencies,
                   (SELECT count(*) FROM agencies WHERE status='active') AS active_agencies,
                   (SELECT count(*) FROM campaigns WHERE status='active') AS active_campaigns,
                   (SELECT coalesce(sum(amount),0) FROM earnings WHERE status IN ('pending','approved') AND payout_id IS NULL) AS liability,
                   (SELECT coalesce(sum(amount),0) FROM payouts WHERE status='paid') AS total_payouts,
                   (SELECT count(*) FROM fraud_cases WHERE status IN ('open','investigating')) AS open_cases
        """)).mappings().one()
        out.update({k: (float(v) if k in {"liability", "total_payouts"} else v) for k, v in org.items()})
        out["commission_liability"] = out.pop("liability")
    return out


def timeseries(db: Session, f: Filters, days: int = 30) -> list[dict]:
    start = f.date_from or (now() - timedelta(days=days))
    end = f.date_to or now()
    f.params.update({"ts_start": start, "ts_end": end})
    cw, vw = f.where("c", "click"), f.where("v", "conv")
    rows = db.execute(text(f"""
        WITH d AS (SELECT generate_series(date_trunc('day', CAST(:ts_start AS timestamptz)),
                                          date_trunc('day', CAST(:ts_end AS timestamptz)), interval '1 day') AS bucket),
        ck AS (SELECT date_trunc('day', c.created_at) AS bucket, count(*) n FROM click_events c
               WHERE c.status='valid' AND c.created_at >= :ts_start AND {cw} GROUP BY 1),
        cv AS (SELECT date_trunc('day', v.created_at) AS bucket, count(*) n,
                      coalesce(sum(v.commission_amount) FILTER (WHERE v.status IN ('pending','approved','paid')),0) earn,
                      count(*) FILTER (WHERE v.risk_score >= 60) flagged
               FROM conversions v WHERE v.created_at >= :ts_start AND {vw} GROUP BY 1)
        SELECT d.bucket, coalesce(ck.n,0) clicks, coalesce(cv.n,0) conversions, coalesce(cv.earn,0) earnings,
               coalesce(cv.flagged,0) flagged
        FROM d LEFT JOIN ck USING (bucket) LEFT JOIN cv USING (bucket) ORDER BY d.bucket"""), f.params).mappings().all()
    return [{"date": r["bucket"].date().isoformat(), "clicks": r["clicks"], "conversions": r["conversions"],
             "earnings": float(r["earnings"]), "flagged": r["flagged"]} for r in rows]


def by_campaign(db: Session, f: Filters) -> list[dict]:
    cw, vw = f.where("c", "click"), f.where("v", "conv")
    rows = db.execute(text(f"""
        WITH ck AS (SELECT c.campaign_id, count(*) FILTER (WHERE c.status='valid') clicks,
                           count(*) FILTER (WHERE c.status='valid' AND c.source='qr') qr_clicks
                    FROM click_events c WHERE c.partner_id IS NOT NULL AND {cw} GROUP BY 1),
             cv AS (SELECT v.campaign_id, count(*) conversions,
                           count(*) FILTER (WHERE v.status='pending') pending,
                           count(*) FILTER (WHERE v.status IN ('approved','paid')) approved,
                           coalesce(sum(v.commission_amount) FILTER (WHERE v.status IN ('pending','approved','paid')),0) earnings
                    FROM conversions v WHERE {vw} GROUP BY 1)
        SELECT cp.id, cp.campaign_code, cp.name, cp.status, coalesce(ck.clicks,0) clicks, coalesce(ck.qr_clicks,0) qr_clicks,
               coalesce(cv.conversions,0) conversions, coalesce(cv.pending,0) pending, coalesce(cv.approved,0) approved,
               coalesce(cv.earnings,0) earnings
        FROM campaigns cp LEFT JOIN ck ON ck.campaign_id=cp.id LEFT JOIN cv ON cv.campaign_id=cp.id
        WHERE ck.campaign_id IS NOT NULL OR cv.campaign_id IS NOT NULL
        ORDER BY conversions DESC, clicks DESC"""), f.params).mappings().all()
    return [{**dict(r), "earnings": float(r["earnings"]),
             "conversion_rate": round(100 * r["conversions"] / r["clicks"], 2) if r["clicks"] else 0.0} for r in rows]


def by_partner(db: Session, f: Filters, limit: int = 20) -> list[dict]:
    cw, vw = f.where("c", "click"), f.where("v", "conv")
    f.params["lim"] = limit
    rows = db.execute(text(f"""
        WITH ck AS (SELECT c.partner_id, count(*) FILTER (WHERE c.status='valid') clicks
                    FROM click_events c WHERE c.partner_id IS NOT NULL AND {cw} GROUP BY 1),
             cv AS (SELECT v.partner_id, count(*) conversions, avg(v.risk_score) avg_risk,
                           coalesce(sum(v.commission_amount) FILTER (WHERE v.status IN ('pending','approved','paid')),0) earnings
                    FROM conversions v WHERE {vw} GROUP BY 1)
        SELECT p.id, p.partner_code, u.name, p.kind, coalesce(ck.clicks,0) clicks, coalesce(cv.conversions,0) conversions,
               coalesce(cv.earnings,0) earnings, coalesce(cv.avg_risk,0) avg_risk
        FROM partners p JOIN users u ON u.id = p.user_id
        LEFT JOIN ck ON ck.partner_id=p.id LEFT JOIN cv ON cv.partner_id=p.id
        WHERE ck.partner_id IS NOT NULL OR cv.partner_id IS NOT NULL
        ORDER BY conversions DESC, clicks DESC LIMIT :lim"""), f.params).mappings().all()
    return [{**dict(r), "earnings": float(r["earnings"]), "avg_risk": round(float(r["avg_risk"]), 1),
             "conversion_rate": round(100 * r["conversions"] / r["clicks"], 2) if r["clicks"] else 0.0} for r in rows]


def by_event(db: Session, f: Filters) -> list[dict]:
    vw = f.where("v", "conv")
    rows = db.execute(text(f"""
        SELECT v.event_type, count(*) n,
               coalesce(sum(v.commission_amount) FILTER (WHERE v.status IN ('pending','approved','paid')),0) earnings
        FROM conversions v WHERE {vw} GROUP BY 1 ORDER BY n DESC"""), f.params).mappings().all()
    return [{"event_type": r["event_type"], "conversions": r["n"], "earnings": float(r["earnings"])} for r in rows]


def risk_distribution(db: Session, f: Filters, thresholds: dict) -> list[dict]:
    vw = f.where("v", "conv")
    f.params.update({"t_med": thresholds["medium"], "t_high": thresholds["high"], "t_crit": thresholds["critical"]})
    r = db.execute(text(f"""
        SELECT count(*) FILTER (WHERE v.risk_score < :t_med) low,
               count(*) FILTER (WHERE v.risk_score >= :t_med AND v.risk_score < :t_high) medium,
               count(*) FILTER (WHERE v.risk_score >= :t_high AND v.risk_score < :t_crit) high,
               count(*) FILTER (WHERE v.risk_score >= :t_crit) critical
        FROM conversions v WHERE {vw}"""), f.params).mappings().one()
    return [{"level": k, "count": r[k]} for k in ("low", "medium", "high", "critical")]
