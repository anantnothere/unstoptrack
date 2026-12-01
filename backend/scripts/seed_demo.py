"""Seed SYNTHETIC demo data for local development / demos.

    python -m scripts.seed_demo [--reset] [--clicks 100000] [--no-train]

Everything created here is fake. Synthetic clicks/conversions carry is_synthetic=true and a
`synthetic_label` describing the generator pattern (NOT confirmed fraud). Demo credentials are
for local development only; this script refuses to run when ENABLE_DEMO is false.
"""
from __future__ import annotations

import argparse
import sys
from datetime import timedelta
from decimal import Decimal

import numpy as np
from sqlalchemy import insert, text

from app.config import get_settings
from app.db import SessionLocal
from app.models import (
    AdminPermission,
    Agency,
    AgencyMember,
    Campaign,
    CampaignApplication,
    CampaignAssignment,
    ClickEvent,
    CommissionRule,
    Conversion,
    ConversionEventType,
    Earning,
    FraudCase,
    FraudFlag,
    Partner,
    Payout,
    PayoutBatch,
    PixelEvent,
    ReferralLink,
    User,
)
from app.security import hash_password, new_click_id, new_public_code, new_referral_code
from app.services import fraud_analysis, fraud_rules
from app.services.common import now, risk_level
from app.services.synthetic import conversion_features, generate
from scripts.bootstrap import ensure_reference_data

ADMIN = ("admin@trusttrack.dev", "Admin@12345")
MINI = ("mini@trusttrack.dev", "MiniAdmin@123")
STATES = {"Delhi": "Delhi", "Bengaluru": "Karnataka", "Mumbai": "Maharashtra", "Tiruchirappalli": "Tamil Nadu",
          "Jaipur": "Rajasthan", "Kolkata": "West Bengal", "Hyderabad": "Telangana", "Pilani": "Rajasthan", "Lucknow": "Uttar Pradesh"}
PARTNER_PW = "Partner@123"
AGENCY_PW = "Agency@123"

PARTNERS = [
    ("Rahul Sharma", "rahul", "student_ambassador", "IIT Delhi", "Delhi"),
    ("Priya Nair", "priya", "influencer", None, "Bengaluru"),
    ("Arjun Mehta", "arjun", "affiliate", "CareerHub Blog", "Mumbai"),
    ("Sneha Iyer", "sneha", "student_ambassador", "NIT Trichy", "Tiruchirappalli"),
    ("Karan Gupta", "karan", "ambassador", None, "Jaipur"),
    ("Ananya Das", "ananya", "influencer", None, "Kolkata"),
    ("Vikram Rao", "vikram", "affiliate", "TechJobs Weekly", "Hyderabad"),
    ("Meera Joshi", "meera", "student_ambassador", "BITS Pilani", "Pilani"),
    ("Rohan Verma", "rohan", "ambassador", None, "Lucknow"),
    ("Isha Kapoor", "isha", "student_ambassador", "DU North Campus", "Delhi"),  # left pending for the approval demo
]
AGENCIES = [
    ("Campus Connect Media", "agency1", "active", [("Aditi Singh", "aditi"), ("Dev Malhotra", "dev")]),
    ("GrowthLoop Digital", "agency2", "active", [("Nikhil Jain", "nikhil"), ("Pooja Reddy", "pooja")]),
    ("Northstar Influence", "agency3", "pending", []),
]


def campaigns_spec(base: str):
    return [
        dict(code="CAMP_0001", name="Unstop Hackathon 2027", category="Hackathon", type="Event", vis="public",
             dest=f"{base}/demo/event", desc="Promote India's largest student hackathon. Earn for every signup, "
             "event registration and successful application.", rules=[("signup_completed", "fixed", 5),
             ("event_registration_completed", "fixed", 15), ("application_submitted", "fixed", 25)]),
        dict(code="CAMP_0002", name="Campus Ambassador Drive", category="Ambassador", type="Signup", vis="public",
             dest=f"{base}/demo/signup", desc="Grow sign-ups on campus.", rules=[("signup_completed", "fixed", 8),
             ("competition_registration_completed", "fixed", 20)]),
        dict(code="CAMP_0003", name="Summer Internship Fair", category="Internship", type="Application", vis="private",
             dest=f"{base}/demo/apply", desc="Private campaign for selected partners.",
             rules=[("signup_completed", "fixed", 5), ("application_submitted", "fixed", 30)]),
        dict(code="CAMP_0004", name="Premium Mock Test Series", category="Learning", type="Sales", vis="invite_only",
             dest=f"{base}/demo/pay", desc="Invite-only paid product campaign (10% of order value, max ₹100).",
             rules=[("payment_completed", "percentage", 10)]),
        dict(code="CAMP_0005", name="Women in Tech Challenge", category="Competition", type="Competition", vis="direct",
             dest=f"{base}/demo/competition", desc="Directly assigned to selected partners. Tiered payouts.",
             rules=[("competition_registration_completed", "tiered", 12), ("signup_completed", "fixed", 4)]),
    ]


def reset(db):
    tables = ["impersonation_sessions", "login_events", "partner_notes", "email_tokens", "admin_permissions", "fraud_case_notes", "fraud_model_scores", "fraud_flags", "fraud_cases", "pixel_events", "earnings",
              "payouts", "payout_batches", "conversions", "click_events", "referral_links", "campaign_applications",
              "campaign_assignments", "commission_rules", "campaigns", "agency_members", "partners", "agencies",
              "admin_audit_logs", "users", "tracking_settings"]
    db.execute(text("TRUNCATE " + ", ".join(tables) + " RESTART IDENTITY CASCADE"))
    db.commit()


def main():
    s = get_settings()
    if not s.enable_demo:
        sys.exit("Refusing to seed demo data: ENABLE_DEMO is false (production).")
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--clicks", type=int, default=100_000)
    ap.add_argument("--no-train", action="store_true")
    a = ap.parse_args()
    db = SessionLocal()
    if a.reset:
        reset(db)
    ensure_reference_data(db)
    if db.query(User).filter_by(email=ADMIN[0]).first():
        sys.exit("Demo data already present. Use --reset to recreate.")

    ev = {e.key: e for e in db.query(ConversionEventType).all()}
    admin = User(email=ADMIN[0], name="TrustTrack Admin", role="super_admin", status="active", public_id="ADMIN_001",
                 password_hash=hash_password(ADMIN[1]))
    db.add(admin)
    db.flush()
    admin.email_verified_at = now()
    pw_partner, pw_agency = hash_password(PARTNER_PW), hash_password(AGENCY_PW)

    partners: list[Partner] = []
    for i, (name, slug, ptype, org, city) in enumerate(PARTNERS):
        u = User(email=f"{slug}@trusttrack.dev", name=name, role="partner",
                 status="pending" if slug == "isha" else "active", password_hash=pw_partner)
        db.add(u); db.flush()
        student = ptype == "student_ambassador"
        p = Partner(user_id=u.id, kind="individual", partner_type=ptype, organization=org, city=city,
                    state=STATES.get(city), country="India", phone=f"+91 98{i:02d}0 {12345 + i * 7}",
                    department="Computer Science" if student else None, course="B.Tech" if student else None,
                    year_of_study=(i % 4) + 1 if student else None, graduation_year=2027 + (i % 3) if student else None,
                    designation=None if student else "Content Creator",
                    social_handle=f"@{slug}", audience_size=int(500 + i * 1700), payout_method="upi",
                    payout_details={"upi_id": f"{slug}@upi"}, created_at=now() - timedelta(days=90 - i))
        db.add(p); db.flush()
        p.partner_code = u.public_id = f"AFF_{p.id:04d}"
        partners.append(p)

    agency_partners: list[Partner] = []
    member_partners: list[Partner] = []
    for name, slug, status, members in AGENCIES:
        u = User(email=f"{slug}@trusttrack.dev", name=f"{name} Owner", role="agency", status=status, password_hash=pw_agency)
        db.add(u); db.flush()
        ag = Agency(owner_user_id=u.id, name=name, website=f"https://{slug}.example", city="Mumbai", status=status)
        db.add(ag); db.flush()
        ag.agency_code = u.public_id = f"AGENCY_{ag.id:03d}"
        op = Partner(user_id=u.id, kind="agency", partner_type="agency", agency_id=ag.id, payout_method="bank_transfer")
        db.add(op); db.flush()
        op.partner_code = f"AFF_{op.id:04d}"
        agency_partners.append(op)
        for mname, mslug in members:
            mu = User(email=f"{mslug}@trusttrack.dev", name=mname, role="agency_member", status="active",
                      password_hash=pw_agency)
            db.add(mu); db.flush()
            mp = Partner(user_id=mu.id, kind="agency_member", partner_type="agency", agency_id=ag.id)
            db.add(mp); db.flush()
            mp.partner_code = f"AFF_{mp.id:04d}"
            mu.public_id = f"AGM_{mp.id:04d}"
            db.add(AgencyMember(agency_id=ag.id, user_id=mu.id, partner_id=mp.id, status="active", title="Campaign Executive"))
            member_partners.append(mp)

    camps: list[Campaign] = []
    for spec in campaigns_spec(s.public_api_url):
        c = Campaign(campaign_code=spec["code"], name=spec["name"], description=spec["desc"], brand="Unstop",
                     destination_url=spec["dest"], category=spec["category"], campaign_type=spec["type"],
                     start_at=now() - timedelta(days=75), end_at=now() + timedelta(days=120), status="active",
                     visibility=spec["vis"], attribution_window_days=30,
                     attribution_model="first_click" if spec["code"] == "CAMP_0003" else "last_click",
                     target_audience="College students and early-career professionals in India",
                     max_budget=Decimal("500000"), terms="No incentivised, automated or misleading promotion. "
                     "Self-referrals are not eligible. TrustTrack may withhold commission on invalid activity.",
                     created_by=admin.id, eligibility={"partner_types": []})
        db.add(c); db.flush()
        for key, ctype, amount in spec["rules"]:
            r = CommissionRule(campaign_id=c.id, event_type_id=ev[key].id, commission_type=ctype, amount=Decimal(amount))
            if ctype == "percentage":
                r.percentage, r.max_commission, r.amount = Decimal(amount), Decimal("100"), Decimal("0")
            if ctype == "tiered":
                r.tiers = [{"min_conversions": 0, "amount": 12}, {"min_conversions": 51, "amount": 15},
                           {"min_conversions": 201, "amount": 18}]
            db.add(r)
        camps.append(c)
    db.flush()

    mini = User(email=MINI[0], name="Meena (Campus Ops)", role="mini_admin", status="active", password_hash=hash_password(MINI[1]),
                email_verified_at=now())
    db.add(mini); db.flush()
    mini.public_id = f"ADMIN_{mini.id:03d}"
    db.add(AdminPermission(user_id=mini.id, scope_all=False, campaign_scope=[camps[0].id], created_by=admin.id, permissions=[
        "partners.view_directory", "partners.view_profile", "partners.view_personal", "partners.view_education",
        "partners.view_campaigns", "partners.view_referrals", "partners.impersonate_view"]))
    for u_ in db.query(User).filter(User.status == "active").all():
        u_.email_verified_at = u_.email_verified_at or now()

    active_individuals = [p for p in partners if p.user.status == "active"]
    active_agency = [p for p in agency_partners if p.user.status == "active"]

    def assign(c, p, source="application", status="active"):
        db.add(CampaignAssignment(campaign_id=c.id, partner_id=p.id, source=source, status=status, assigned_by=admin.id))

    # Hackathon: most partners approved through applications
    for p in active_individuals[:7] + active_agency:
        db.add(CampaignApplication(campaign_id=camps[0].id, partner_id=p.id, status="approved", pitch="Strong campus network.",
                                   reviewed_by=admin.id, reviewed_at=now() - timedelta(days=60)))
        assign(camps[0], p)
    for p in active_individuals[7:9]:
        db.add(CampaignApplication(campaign_id=camps[0].id, partner_id=p.id, status="applied", pitch="Keen to promote."))
    for p in active_individuals[2:8] + active_agency[:1]:
        db.add(CampaignApplication(campaign_id=camps[1].id, partner_id=p.id, status="approved", reviewed_by=admin.id,
                                   reviewed_at=now() - timedelta(days=50)))
        assign(camps[1], p)
    db.add(CampaignApplication(campaign_id=camps[1].id, partner_id=active_individuals[8].id, status="rejected",
                               internal_notes="Audience mismatch.", reviewed_by=admin.id, reviewed_at=now()))
    for p in active_individuals[:3]:
        assign(camps[2], p, source="private")
    assign(camps[2], active_individuals[3], source="private", status="visible")
    for p in active_individuals[1:4] + active_agency[1:2]:
        assign(camps[3], p, source="invite")
    assign(camps[3], active_individuals[5], source="invite", status="invited")
    for p in [active_individuals[0], active_individuals[4], active_individuals[6]] + active_agency:
        assign(camps[4], p, source="direct")
    db.flush()
    # agency members get the agency's campaigns
    for mp in member_partners:
        owner = next(p for p in agency_partners if p.agency_id == mp.agency_id)
        for asg in db.query(CampaignAssignment).filter_by(partner_id=owner.id, status="active").all():
            db.add(CampaignAssignment(campaign_id=asg.campaign_id, partner_id=mp.id, source="agency", status="active"))
    db.flush()

    links: dict[tuple[int, int, str], ReferralLink] = {}
    for asg in db.query(CampaignAssignment).filter_by(status="active").all():
        for ch in ("link", "qr"):
            l = ReferralLink(code=new_referral_code(), partner_id=asg.partner_id, campaign_id=asg.campaign_id, channel=ch,
                             created_at=now() - timedelta(days=70))
            db.add(l)
            links[(asg.partner_id, asg.campaign_id, ch)] = l
    db.commit()
    print(f"Users, {len(camps)} campaigns, {len(links)} referral links created")

    # ---------------------------------------------------------------- synthetic traffic
    pairs = sorted({(pid, cid) for (pid, cid, _) in links})
    pids = sorted({p for p, _ in pairs})
    rng = np.random.default_rng(11)
    clicks, convs = generate(n_clicks=a.clicks, partner_ids=pids, campaign_ids=[c.id for c in camps], days=60,
                             seed=2027, fraud_partner_ratio=0.45, end=now() - timedelta(hours=1))
    # constrain each click to a campaign the partner is actually approved for
    allowed = {p: [c for (pp, c) in pairs if pp == p] for p in pids}
    clicks["campaign_id"] = [c if (p, c) in set(pairs) else int(rng.choice(allowed[p]))
                             for p, c in zip(clicks.partner_id, clicks.campaign_id)]
    camp_by_key = dict(zip(clicks.click_key, clicks.campaign_id))
    convs["campaign_id"] = convs.click_key.map(camp_by_key)
    print(f"Generated {len(clicks)} synthetic clicks / {len(convs)} conversions; inserting…")

    click_rows = []
    for r in clicks.itertuples(index=False):
        l = links[(r.partner_id, r.campaign_id, r.source)]
        is_bot = r.synthetic_label == "bot"
        click_rows.append(dict(
            click_id=None if is_bot else new_click_id(), referral_code=l.code, referral_link_id=l.id,
            partner_id=r.partner_id, campaign_id=r.campaign_id, source=r.source, status="bot" if is_bot else "valid",
            is_unique=r.synthetic_label not in {"click_flood"}, landing_url=None, device_category=r.device_category,
            browser="Chrome" if "Chrome" in r.user_agent else ("Safari" if "Safari" in r.user_agent else "Other"),
            os="Android" if "Android" in r.user_agent else ("iOS" if "iPhone" in r.user_agent else "Windows"),
            user_agent=r.user_agent, ip_hash=r.ip_hash, ip_prefix_hash=r.ip_prefix_hash, country="IN", region=r.region,
            fingerprint=r.fingerprint, risk_flags=[{"rule": "click_flood", "count": 20}] if r.synthetic_label == "click_flood" else None,
            is_synthetic=True, synthetic_label=r.synthetic_label, created_at=r.created_at.to_pydatetime()))
    key_to_click: dict[str, tuple[int, str]] = {}
    for i in range(0, len(click_rows), 5000):
        chunk = click_rows[i:i + 5000]
        res = db.execute(insert(ClickEvent).returning(ClickEvent.id, ClickEvent.click_id, sort_by_parameter_order=True), chunk)
        for (cid, clk), key in zip(res.all(), clicks.click_key.iloc[i:i + 5000]):
            key_to_click[key] = (cid, clk)
    db.commit()
    print("Clicks inserted")

    convs = convs.sort_values("created_at", kind="stable").reset_index(drop=True)
    feats = conversion_features(clicks, convs)  # same stable ordering as convs
    rules = {(r.campaign_id, r.event_type.key): r for r in db.query(CommissionRule).all()}
    camp_events = {c.id: [r.event_type.key for r in c.rules] for c in camps}
    tier_counter: dict = {}
    conv_rows, earn_rows, pixel_rows, risky = [], [], [], []
    seen = set()
    t_now = now()
    for i, r in enumerate(convs.itertuples(index=False)):
        click_db_id, click_id = key_to_click.get(r.click_key, (None, None))
        if not click_id:
            continue  # bot clicks never receive a Click ID -> no attribution
        evk = r.event_type if r.event_type in camp_events[r.campaign_id] else camp_events[r.campaign_id][0]
        if (click_db_id, evk) in seen:
            continue
        seen.add((click_db_id, evk))
        rule = rules[(r.campaign_id, evk)]
        f = feats.iloc[i]
        sig = []
        if f.log_seconds_from_click < np.log1p(2):
            fraud_rules._add(sig, "timing", "instant_conversion", 45, "Conversion within 2s of click.")
        elif f.log_seconds_from_click < np.log1p(8):
            fraud_rules._add(sig, "timing", "short_click_to_conversion", 25, "Conversion within 8s of click.")
        if f.ua_changed:
            fraud_rules._add(sig, "device", "browser_changed_since_click", 20, "Converting browser differs from clicking browser.")
        if f.same_ip_conv_24h >= 5:
            fraud_rules._add(sig, "network", "ip_conversion_cluster", 30, f"{int(f.same_ip_conv_24h)+1} conversions from one network in 24h.")
        elif f.same_ip_conv_24h >= 2:
            fraud_rules._add(sig, "network", "ip_conversion_cluster", 12, f"{int(f.same_ip_conv_24h)+1} conversions from one network in 24h.")
        if f.same_fp_conv_24h >= 2:
            fraud_rules._add(sig, "device", "same_device_multiple_conversions", 20, "Same browser profile converted repeatedly.")
        if f.partner_conv_10min >= 15:
            fraud_rules._add(sig, "velocity", "conversion_burst", 20, "Conversion burst for partner/campaign.")
        if f.duplicate_attempts >= 2:
            fraud_rules._add(sig, "integrity", "repeated_event_attempts", 15, f"{int(f.duplicate_attempts)} duplicate attempts.")
        if r.synthetic_label == "click_flood":
            fraud_rules._add(sig, "traffic", "originated_from_click_flood", 15, "Originating click was part of a flood.")
        score, sig = fraud_rules.combine(sig)
        if rule.commission_type == "percentage":
            value = Decimal(int(rng.choice([199, 299, 499, 999])))
            amount = min(value * Decimal("0.10"), Decimal("100")).quantize(Decimal("0.01"))
        elif rule.commission_type == "tiered":
            n = tier_counter[(r.partner_id, r.campaign_id)] = tier_counter.get((r.partner_id, r.campaign_id), 0) + 1
            amount = Decimal(next(t["amount"] for t in reversed(rule.tiers) if n >= t["min_conversions"]))
            value = None
        else:
            amount, value = Decimal(rule.amount), None
        created = r.created_at.to_pydatetime()
        age = (t_now - created).days
        if score >= 60:
            status = "rejected" if age > 10 and rng.random() < 0.6 else "pending"
        elif age > 7:
            status = "approved" if rng.random() < 0.96 else "rejected"
        else:
            status = "pending"
        code = new_public_code("CONV") + f"{i:05d}"
        conv_rows.append(dict(conversion_code=code, click_event_id=click_db_id, click_id=click_id, partner_id=r.partner_id,
                              campaign_id=r.campaign_id, event_type_id=rule.event_type_id, event_type=evk,
                              event_id=f"EVT_{evk}_SYN{i:06d}", status=status, commission_amount=amount, order_value=value,
                              seconds_from_click=int(r.seconds_from_click), ip_hash=r.ip_hash, user_agent=r.user_agent,
                              fingerprint=r.fingerprint, risk_score=score, risk_level=risk_level(score),
                              risk_reasons=[{k: s_[k] for k in ("rule", "points", "explanation")} for s_ in sig] or None,
                              status_reason="Synthetic review" if status == "rejected" else None,
                              is_synthetic=True, synthetic_label=r.synthetic_label, created_at=created, updated_at=created))
        if score >= 60:
            risky.append((r.partner_id, r.campaign_id, score, sig, code, click_id))
    ids = []
    for i in range(0, len(conv_rows), 5000):
        res = db.execute(insert(Conversion).returning(Conversion.id, sort_by_parameter_order=True), conv_rows[i:i + 5000])
        ids += [x[0] for x in res.all()]
    for cid, row in zip(ids, conv_rows):
        earn_rows.append(dict(partner_id=row["partner_id"], conversion_id=cid, campaign_id=row["campaign_id"],
                              kind="commission", amount=row["commission_amount"], status=row["status"],
                              created_at=row["created_at"]))
        pixel_rows.append(dict(received_at=row["created_at"], click_id=row["click_id"], event_type=row["event_type"],
                               event_id=row["event_id"], status="accepted", conversion_id=cid, tracker_version="1.0.0",
                               is_synthetic=True))
        if row["synthetic_label"] == "conversion_stuffing":
            for k in range(2):
                pixel_rows.append(dict(received_at=row["created_at"] + timedelta(seconds=5 + k), click_id=row["click_id"],
                                       event_type=row["event_type"], event_id=row["event_id"] + f"-dup{k}",
                                       status="duplicate_conversion", detail="Click already converted", tracker_version="1.0.0",
                                       is_synthetic=True))
    flag_rows = []
    for cid, row in zip(ids, conv_rows):
        for rr in row["risk_reasons"] or []:
            flag_rows.append(dict(entity_type="conversion", rule_key=rr["rule"], points=rr["points"],
                                  partner_id=row["partner_id"], campaign_id=row["campaign_id"], conversion_id=cid,
                                  click_event_id=row["click_event_id"], evidence={"explanation": rr["explanation"], "synthetic": True},
                                  created_at=row["created_at"]))
    for i in range(0, len(flag_rows), 5000):
        db.execute(insert(FraudFlag), flag_rows[i:i + 5000])
    for i in range(0, len(earn_rows), 5000):
        db.execute(insert(Earning), earn_rows[i:i + 5000])
    for i in range(0, len(pixel_rows), 5000):
        db.execute(insert(PixelEvent), pixel_rows[i:i + 5000])
    # some invalid-code probing for the network detector
    db.execute(insert(ClickEvent), [dict(referral_code=new_referral_code(), status="invalid_code", ip_hash="synthetic-prober",
                                         is_synthetic=True, synthetic_label="code_probe",
                                         created_at=t_now - timedelta(hours=int(rng.integers(1, 200)))) for _ in range(60)])
    db.commit()
    print(f"{len(conv_rows)} conversions, {len(earn_rows)} earnings, {len(pixel_rows)} pixel events inserted")

    # ---------------------------------------------------------------- payouts for older approved earnings
    for month_back in (2, 1):
        cutoff = t_now - timedelta(days=30 * month_back - 5)
        rows = db.execute(text("""SELECT partner_id, sum(amount) FROM earnings WHERE status='approved' AND payout_id IS NULL
                                  AND created_at < :c GROUP BY 1"""), {"c": cutoff}).all()
        if not rows:
            continue
        batch = PayoutBatch(batch_code=new_public_code("BATCH"), status="completed", note="Synthetic monthly payout",
                            created_by=admin.id, created_at=cutoff + timedelta(days=3), total_amount=sum(Decimal(a) for _, a in rows))
        db.add(batch); db.flush()
        for pid, amt in rows:
            p = Payout(payout_code=new_public_code("PAY"), batch_id=batch.id, partner_id=pid, amount=amt, status="paid",
                       method="upi", reference=f"SYNTH-UTR-{rng.integers(10**9, 10**10)}", created_by=admin.id,
                       created_at=cutoff + timedelta(days=3), paid_at=cutoff + timedelta(days=4))
            db.add(p); db.flush()
            db.execute(text("""UPDATE earnings SET status='paid', payout_id=:p WHERE partner_id=:pid AND status='approved'
                               AND payout_id IS NULL AND created_at < :c"""), {"p": p.id, "pid": pid, "c": cutoff})
        db.execute(text("""UPDATE conversions SET status='paid' FROM earnings e WHERE e.conversion_id = conversions.id
                           AND e.status='paid' AND conversions.status='approved'"""))
    db.commit()
    print("Payout history created")

    # ---------------------------------------------------------------- fraud cases
    for pid, cid, score, sig, code, click_id in risky[-400:]:
        conv = db.query(Conversion).filter_by(conversion_code=code).one()
        fraud_rules.open_or_update_case(db, partner_id=pid, campaign_id=cid, score=score, signals=sig, conversion=conv,
                                        synthetic=True)
    db.commit()
    res = fraud_analysis.run_analysis(db, days=60)
    db.query(FraudCase).update({FraudCase.is_synthetic: True})
    db.commit()
    print("Fraud analysis:", res)

    if not a.no_train:
        from app.services.fraud_ml import train
        m = train(db, n_clicks=100_000)
        print("Trained advisory model", m.version, m.metrics["xgb"])

    db.close()
    print("\nDemo credentials (LOCAL DEVELOPMENT ONLY):")
    print(f"  Admin:   {ADMIN[0]} / {ADMIN[1]}")
    print(f"  Mini Admin (view + view-only impersonation, scope: CAMP_0001): {MINI[0]} / {MINI[1]}")
    print(f"  Partner: rahul@trusttrack.dev / {PARTNER_PW}  (also priya, arjun, sneha, karan, ananya, vikram, meera, rohan)")
    print(f"  Agency:  agency1@trusttrack.dev / {AGENCY_PW}  (members: aditi@, dev@trusttrack.dev / {AGENCY_PW})")


if __name__ == "__main__":
    main()
