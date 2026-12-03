"""PART 20 mandatory end-to-end flow (steps 1–30), entirely through the public HTTP surface."""
from sqlalchemy import text

from app.db import SessionLocal
from tests.conftest import (UA_IPHONE, fire, login, make_campaign, new_client, partner_id, register_partner, visit)


def test_full_referral_to_conversion_flow(admin):
    # 1-3. Admin logs in, creates and publishes a public campaign
    camp = make_campaign(admin, status="draft")
    assert admin.post(f"/api/admin/campaigns/{camp['id']}/status", json={"status": "active"}).status_code == 200

    # 4-6. Two partners register and are approved
    register_partner("alpha"); register_partner("beta")
    assert new_client().post("/api/auth/login", json={"email": "alpha@test.dev", "password": "Partner@123"}).status_code == 403  # pending
    pa, pb = partner_id(admin, "alpha@test.dev"), partner_id(admin, "beta@test.dev")
    for pid in (pa, pb):
        assert admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"}).status_code == 200
    A, B = login("alpha@test.dev", "Partner@123"), login("beta@test.dev", "Partner@123")

    # 7. Partner A applies; partner A cannot generate links before approval
    market = A.get("/api/portal/marketplace").json()["items"]
    assert [m["id"] for m in market] == [camp["id"]] and market[0]["access"] == "apply"
    assert A.post(f"/api/portal/campaigns/{camp['id']}/links").status_code == 403
    app_id = A.post(f"/api/portal/campaigns/{camp['id']}/apply", json={"pitch": "campus reach"}).json()["id"]

    # 8. Admin approves A. (B is assigned directly so both can promote the same campaign.)
    assert admin.post(f"/api/admin/applications/{app_id}/decision", json={"action": "approve"}).status_code == 200
    assert admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [pb], "mode": "direct"}).json()["assigned"] == [pb]

    # 9-12. Both generate links: different URLs, same destination
    la = {l["channel"]: l for l in A.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"]}
    lb = {l["channel"]: l for l in B.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"]}
    assert la["link"]["url"] != lb["link"]["url"]
    ra = new_client().get(la["link"]["url"].replace("http://testserver", ""), headers={"x-forwarded-for": "198.51.100.1"})
    rb = new_client().get(lb["link"]["url"].replace("http://testserver", ""), headers={"x-forwarded-for": "198.51.100.2"})
    assert ra.headers["location"].split("?")[0] == rb.headers["location"].split("?")[0] == "http://testserver/demo/event"

    # 13-16. Two users click; each gets a distinct, signed Click ID
    cid_a = visit(la["link"]["url"], "203.0.113.10")
    cid_b = visit(lb["link"]["url"], "203.0.113.20", UA_IPHONE)
    assert cid_a and cid_b and cid_a != cid_b

    # 17. (Browser capture is covered by tracking/tests/tracker.e2e.mjs; here the pixel carries the IDs.)
    # 18-21. User A signs up, user B registers for the event -> pixels fire
    ra = fire("signup_completed", cid_a, "EVT_signup_userA_1", ip="203.0.113.10")
    rb = fire("event_registration_completed", cid_b, "EVT_evreg_userB_1", ip="203.0.113.20", ua=UA_IPHONE)
    assert ra["status"] == "accepted" and rb["status"] == "accepted"

    # 22-23. Correct partner and campaign attribution
    with SessionLocal() as db:
        rows = db.execute(text("SELECT click_id, partner_id, campaign_id, event_type, commission_amount, status FROM conversions ORDER BY id")).all()
    assert [(r.click_id, r.partner_id, r.campaign_id, r.event_type) for r in rows] == [
        (cid_a, pa, camp["id"], "signup_completed"), (cid_b, pb, camp["id"], "event_registration_completed")]

    # Pending conversions are not shown to partners until an admin approves them
    assert A.get("/api/portal/conversions").json()["total"] == 0
    assert "pending_earnings" not in A.get("/api/portal/overview").json()["kpis"]
    ids = [x["id"] for x in admin.get("/api/admin/conversions").json()["items"]]
    assert len(admin.post("/api/admin/conversions/bulk", json={"ids": ids, "status": "approved"}).json()["updated"]) == 2

    # 24-25. Each partner sees only their own conversion
    ca, cb = A.get("/api/portal/conversions").json(), B.get("/api/portal/conversions").json()
    assert ca["total"] == 1 and ca["items"][0]["event_type"] == "signup_completed"
    assert cb["total"] == 1 and cb["items"][0]["event_type"] == "event_registration_completed"
    assert A.get("/api/portal/overview").json()["kpis"]["total_clicks"] == 2  # A: the redirect probe + user A
    # 26. Admin sees both
    assert admin.get("/api/admin/conversions").json()["total"] == 2

    # 27. Earnings: ₹5 signup, ₹15 event registration – earned once approved, never "paid" until paid out
    ea, eb = A.get("/api/portal/earnings").json()["summary"], B.get("/api/portal/earnings").json()["summary"]
    assert (ea["total"], ea["paid"], eb["total"]) == (5.0, 0.0, 15.0) and "pending" not in ea

    # 28. Duplicate events are prevented (reload of success page, and new event_id for same click+event)
    assert fire("signup_completed", cid_a, "EVT_signup_userA_1")["status"] == "duplicate_event"
    assert fire("signup_completed", cid_a, "EVT_signup_userA_2")["status"] == "duplicate_conversion"
    assert admin.get("/api/admin/conversions").json()["total"] == 2
    # ...while a *different* event type on the same click is allowed
    assert fire("application_submitted", cid_a, "EVT_app_userA_1")["status"] == "accepted"

    # 29. Suspicious traffic is flagged: headless bot converting instantly
    bot_cid = visit(la["link"]["url"], "192.0.2.50", ua="Mozilla/5.0 HeadlessChrome/131.0")
    assert bot_cid is None  # bot clicks never receive a Click ID
    human_cid = visit(la["link"]["url"], "192.0.2.51", age_seconds=0)
    r = fire("event_registration_completed", human_cid, "EVT_sus_1", ip="192.0.2.51", ua="python-requests/2.32")
    assert r["status"] == "accepted"
    flagged = admin.get("/api/admin/conversions", params={"min_risk": 60}).json()["items"]
    assert len(flagged) == 1 and flagged[0]["risk_level"] in {"high", "critical"}
    assert {x["rule"] for x in flagged[0]["risk_reasons"]} >= {"automated_user_agent", "instant_conversion"}
    assert admin.get("/api/admin/fraud/cases").json()["items"], "a case should be opened"

    # 30. Partners cannot access fraud intelligence, and portal payloads have no risk data
    for path in ("/api/admin/fraud/overview", "/api/admin/fraud/cases", "/api/admin/conversions", "/api/admin/overview"):
        assert A.get(path).status_code == 403
    body = A.get("/api/portal/conversions").text + A.get("/api/portal/live").text + A.get("/api/portal/overview").text
    assert "risk" not in body.lower() and "fraud" not in body.lower()
