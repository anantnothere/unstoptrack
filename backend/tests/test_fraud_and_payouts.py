from sqlalchemy import text

from app.db import SessionLocal
from app.services import fraud_rules
from tests.conftest import fire, login, make_campaign, partner_id, register_partner, visit


def setup(admin):
    camp = make_campaign(admin)
    register_partner("fz")
    pid = partner_id(admin, "fz@test.dev")
    admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
    admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
    c = login("fz@test.dev", "Partner@123")
    link = c.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"][0]["url"]
    return camp, pid, c, link


def test_single_signal_never_exceeds_medium():
    sig = []
    fraud_rules._add(sig, "timing", "instant_conversion", 45, "x")
    fraud_rules._add(sig, "timing", "short_click_to_conversion", 25, "y")
    score, _ = fraud_rules.combine(sig)
    assert score == fraud_rules.SINGLE_SIGNAL_CAP < 60


def test_shared_ip_alone_is_not_high_risk(admin):
    camp, pid, c, link = setup(admin)
    # A campus network: many legitimate users behind one IP
    for i in range(6):
        cid = visit(link, "198.51.100.77")
        fire("signup_completed", cid, f"EVT_campus_{i}", ip="198.51.100.77")
    scores = admin.get("/api/admin/conversions").json()["items"]
    assert max(s["risk_score"] for s in scores) < 60


def test_click_flood_and_analysis(admin):
    camp, pid, c, link = setup(admin)
    for _ in range(25):
        visit(link, "192.0.2.99")
    clicks = admin.get("/api/admin/clicks", params={"q": ""}).json()
    assert any(any(f["rule"] == "click_flood" for f in (r["risk_flags"] or [])) for r in clicks["items"])
    r = admin.post("/api/admin/fraud/run-analysis")
    assert r.status_code == 200 and r.json()["partners_analysed"] >= 1


def test_case_actions_are_audited(admin):
    camp, pid, c, link = setup(admin)
    cid = visit(link, "192.0.2.10", age_seconds=0)
    fire("signup_completed", cid, "EVT_bot_1", ua="python-requests/2.31")
    case = admin.get("/api/admin/fraud/cases").json()["items"][0]
    r = admin.post(f"/api/admin/fraud/cases/{case['id']}/action", json={"action": "reject_conversions", "note": "bot"})
    assert r.json()["conversions_updated"] == 1
    admin.post(f"/api/admin/fraud/cases/{case['id']}/action", json={"action": "suspend_partner"})
    assert admin.get(f"/api/admin/partners/{pid}").json()["status"] == "suspended"
    actions = [a["action"] for a in admin.get("/api/admin/audit-logs").json()["items"]]
    assert "fraud_case.reject_conversions" in actions and "fraud_case.suspend_partner" in actions
    assert c.get("/api/portal/overview").status_code in (401, 403)


def test_ml_model_trains_and_scores(admin):
    r = admin.post("/api/admin/fraud/models/train", params={"n_clicks": 5000})
    assert r.status_code == 200
    import time
    for _ in range(120):
        st = admin.get("/api/admin/fraud/models").json()
        if not st["training"]["running"] and st["items"]:
            break
        time.sleep(0.5)
    m = st["items"][0]
    assert m["is_active"] and m["validation_status"] == "synthetic_only_not_validated"
    camp, pid, c, link = setup(admin)
    cid = visit(link, "192.0.2.11", age_seconds=0)
    fire("signup_completed", cid, "EVT_ml_1", ua="python-requests/2.31")
    conv = admin.get("/api/admin/conversions").json()["items"][0]
    detail = admin.get(f"/api/admin/conversions/{conv['id']}").json()
    assert detail["model_scores"] and 0 <= detail["model_scores"][0]["score"] <= 1


def test_commission_lifecycle_and_payouts(admin):
    camp, pid, c, link = setup(admin)
    cids = [visit(link, f"203.0.113.{100 + i}") for i in range(3)]
    for i, cid in enumerate(cids):
        fire("signup_completed", cid, f"EVT_pay_{i}")
    ids = [x["id"] for x in admin.get("/api/admin/conversions").json()["items"]]
    # Pending is never payable
    assert admin.post("/api/admin/payouts/batches", json={}).status_code == 409
    r = admin.post("/api/admin/conversions/bulk", json={"ids": ids, "status": "approved"}).json()
    assert len(r["updated"]) == 3
    # invalid transition rejected
    assert admin.post(f"/api/admin/conversions/{ids[0]}/status", json={"status": "approved"}).status_code == 409
    e = c.get("/api/portal/earnings").json()["summary"]
    assert (e["total"], e["paid"]) == (15.0, 0.0) and "available_for_payout" not in e
    batch = admin.post("/api/admin/payouts/batches", json={}).json()
    assert c.get("/api/portal/payouts").json()["items"] == []  # processing payouts are not shown to partners
    assert batch["total_amount"] == 15.0
    assert admin.post("/api/admin/payouts/batches", json={}).status_code == 409  # no double batching
    payout = admin.get("/api/admin/payouts", params={"batch_id": batch["batch_id"]}).json()["items"][0]
    assert admin.post(f"/api/admin/payouts/{payout['id']}/action", json={"action": "mark_paid"}).status_code == 422  # needs reference
    assert admin.post(f"/api/admin/payouts/{payout['id']}/action", json={"action": "mark_paid", "reference": "UTR123"}).status_code == 200
    assert admin.post(f"/api/admin/payouts/{payout['id']}/action", json={"action": "mark_paid", "reference": "UTR123"}).status_code == 409
    e = c.get("/api/portal/earnings").json()["summary"]
    assert (e["paid"], e["total"]) == (15.0, 15.0)
    assert [p["status"] for p in c.get("/api/portal/payouts").json()["items"]] == ["paid"]
    # Reverse a paid conversion -> clawback deducted from next balance
    assert admin.post(f"/api/admin/conversions/{ids[0]}/status", json={"status": "reversed"}).status_code == 200
    with SessionLocal() as db:
        bal = db.execute(text("SELECT sum(amount) FROM earnings WHERE status='approved' AND payout_id IS NULL")).scalar()
    assert float(bal) == -5.0
    # reversing twice is impossible
    assert admin.post(f"/api/admin/conversions/{ids[0]}/status", json={"status": "reversed"}).status_code == 409


def test_model_cannot_lift_single_signal_past_cap():
    sig = []
    fraud_rules._add(sig, "timing", "instant_conversion", 45, "x")
    score, out = fraud_rules.combine(sig, model_prob=1.0)
    assert score == fraud_rules.SINGLE_SIGNAL_CAP and any(s["rule"] == "ml_advisory" for s in out)
