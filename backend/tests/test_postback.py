"""Server-to-server postback: auth, attribution, de-duplication with the pixel, fraud neutrality."""
from sqlalchemy import text

from app.db import SessionLocal
from tests.conftest import UA_CHROME, fire, login, make_campaign, new_client, partner_id, register_partner, visit

SERVER_UA = "python-httpx/0.27 (Unstop backend)"


def setup(admin, **camp):
    c = make_campaign(admin, **camp)
    register_partner("pbp")
    pid = partner_id(admin, "pbp@test.dev")
    admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
    admin.post(f"/api/admin/campaigns/{c['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
    link = login("pbp@test.dev", "Partner@123").post(f"/api/portal/campaigns/{c['id']}/links").json()["items"][0]["url"]
    key = admin.post("/api/admin/postback-keys", json={"name": "Unstop backend"}).json()["key"]
    return c, pid, link, key


def post(key, body, *, server_ip="10.0.0.5", headers=None, method="json"):
    h = {"x-forwarded-for": server_ip, "user-agent": SERVER_UA}
    if key:
        h["x-trusttrack-key"] = key
    h.update(headers or {})
    c = new_client()
    if method == "json":
        return c.post("/postback", json=body, headers=h)
    if method == "form":
        return c.post("/postback", data=body, headers=h)
    return c.get("/postback", params=body, headers=h)


def test_keys_are_admin_only_shown_once_and_revocable(admin):
    r = admin.post("/api/admin/postback-keys", json={"name": "Unstop prod"}).json()
    assert r["key"].startswith("ttpk_") and len(r["key"]) > 40
    listed = admin.get("/api/admin/postback-keys").json()["items"][0]
    assert "key" not in listed and listed["key_prefix"] == r["key"][:12]
    with SessionLocal() as db:  # only the hash is stored
        assert r["key"] not in str(db.execute(text("SELECT * FROM postback_keys")).all())
    register_partner("pbx")
    pid = partner_id(admin, "pbx@test.dev")
    admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
    pc = login("pbx@test.dev", "Partner@123")
    assert pc.get("/api/admin/postback-keys").status_code == 403
    assert pc.post("/api/admin/postback-keys", json={"name": "x" * 5}).status_code == 403
    # revoke -> rejected
    assert post(r["key"], {"event": "signup_completed", "test": True}).json()["status"] == "test_received"
    admin.post(f"/api/admin/postback-keys/{r['id']}/revoke")
    assert post(r["key"], {"event": "signup_completed", "test": True}).status_code == 401
    acts = [a["action"] for a in admin.get("/api/admin/audit-logs", params={"action": "postback_key"}).json()["items"]]
    assert "postback_key.created" in acts and "postback_key.revoked" in acts


def test_auth_required(admin):
    c, pid, link, key = setup(admin)
    cid = visit(link, "203.0.113.40")
    body = {"click_id": cid, "event": "signup_completed", "dedupe_key": "u1"}
    assert post(None, body).status_code == 401
    assert post("ttpk_wrong", body).status_code == 401
    assert post(key.replace("ttpk_", "xx_"), body).status_code == 401
    assert admin.get("/api/admin/conversions").json()["total"] == 0


def test_postback_attributes_conversion_in_all_formats(admin):
    c, pid, link, key = setup(admin)
    cids = [visit(link, f"203.0.113.{50 + i}") for i in range(4)]
    r1 = post(key, {"click_id": cids[0], "event": "signup_completed", "dedupe_key": "user-1001"})
    assert r1.status_code == 200 and r1.json()["status"] == "accepted" and r1.json()["conversion"].startswith("CONV_")
    assert r1.json()["event_id"] == "EVT_signup_completed_user-1001"
    r2 = post(key, {"click_id": cids[1], "event": "event_registration_completed", "dedupe_key": "reg 77/a"}, method="form")
    assert r2.json()["status"] == "accepted" and r2.json()["event_id"] == "EVT_event_registration_completed_reg-77-a"
    r3 = post(None, {"click_id": cids[2], "event": "signup_completed", "dedupe_key": "user-1003", "key": key}, method="get")
    assert r3.json()["status"] == "accepted"
    r4 = post(None, {"click_id": cids[3], "event": "signup_completed", "dedupe_key": "user-1004"},
              headers={"authorization": f"Bearer {key}"})
    assert r4.json()["status"] == "accepted"
    convs = admin.get("/api/admin/conversions").json()["items"]
    assert len(convs) == 4 and {v["partner_id"] for v in convs} == {pid} and {v["campaign_id"] for v in convs} == {c["id"]}
    amounts = sorted(v["commission_amount"] for v in convs)
    assert amounts == [5.0, 5.0, 5.0, 15.0]
    log = admin.get("/api/admin/tracking/pixel-events").json()["items"]
    assert {e["source"] for e in log} == {"postback"}
    track = admin.get("/api/admin/tracking").json()
    assert track["by_source"]["postback"]["accepted"] == 4 and track["postback_endpoint"].endswith("/postback")


def test_same_registration_via_pixel_and_postback_counts_once(admin):
    c, pid, link, key = setup(admin)
    cid = visit(link, "203.0.113.60")
    # browser tracker builds event_id = EVT_<event>_<dedupe_key>; server sends the same dedupe_key
    assert fire("signup_completed", cid, "EVT_signup_completed_user-55", ip="203.0.113.60")["status"] == "accepted"
    r = post(key, {"click_id": cid, "event": "signup_completed", "dedupe_key": "user-55"})
    assert r.json()["status"] == "duplicate_event"
    assert post(key, {"click_id": cid, "event": "signup_completed", "dedupe_key": "user-55"}).json()["status"] == "duplicate_event"
    assert admin.get("/api/admin/conversions").json()["total"] == 1
    with SessionLocal() as db:  # replayed/retried postbacks are not "stuffing"
        assert db.execute(text("SELECT count(*) FROM fraud_flags WHERE rule_key='repeated_conversion_event'")).scalar() == 0


def test_server_ip_and_ua_never_cause_false_fraud_flags(admin):
    c, pid, link, key = setup(admin)
    # 8 different students, all reported from Unstop's single server IP with a non-browser UA
    for i in range(8):
        cid = visit(link, f"198.51.100.{10 + i}", ua=UA_CHROME)
        assert post(key, {"click_id": cid, "event": "signup_completed", "dedupe_key": f"stu-{i}"}).json()["status"] == "accepted"
    convs = admin.get("/api/admin/conversions").json()["items"]
    assert max(v["risk_score"] for v in convs) == 0, [v["risk_reasons"] for v in convs]


def test_student_ip_and_ua_enable_fraud_signals(admin):
    c, pid, link, key = setup(admin)
    cid = visit(link, "198.51.100.90", ua=UA_CHROME, age_seconds=0)
    r = post(key, {"click_id": cid, "event": "signup_completed", "dedupe_key": "bot-1",
                   "user_ip": "198.51.100.90", "user_agent": "python-requests/2.31"})
    assert r.json()["status"] == "accepted"
    conv = admin.get("/api/admin/conversions").json()["items"][0]
    rules = {x["rule"] for x in conv["risk_reasons"]}
    assert {"instant_conversion", "automated_user_agent"} <= rules and conv["risk_level"] in {"high", "critical"}


def test_validation_and_edge_cases(admin):
    c, pid, link, key = setup(admin)
    cid = visit(link, "203.0.113.70")
    assert post(key, {"click_id": cid, "event": "signup_completed"}).status_code == 400  # no dedupe_key
    assert post(key, {"event": "signup_completed", "dedupe_key": "u9"}).json()["status"] == "missing_click_id"
    assert post(key, {"click_id": "CLK_fake", "event": "signup_completed", "dedupe_key": "u9"}).json()["status"] == "invalid_click_id"
    assert post(key, {"click_id": cid, "event": "nope_event", "dedupe_key": "u9"}).json()["status"] == "invalid_event_type"
    assert post(key, {"click_id": cid, "event": "payment_completed", "dedupe_key": "o1"}).json()["status"] == "not_configured"
    assert post(key, {"click_id": cid, "event": "signup_completed", "test": True}).json()["status"] == "test_received"
    # caller cannot inject its own event_id or other fields
    r = post(key, {"click_id": cid, "event": "signup_completed", "dedupe_key": "u10", "event_id": "HIJACK_123456"})
    assert r.json()["event_id"] == "EVT_signup_completed_u10"
    bad = new_client().post("/postback", content=b"[1,2]", headers={"x-trusttrack-key": key, "content-type": "application/json"})
    assert bad.status_code == 400
    with SessionLocal() as db:
        db.execute(text("UPDATE campaigns SET status='ended'"))
        db.commit()
    # attribution still honours the window for clicks made while the campaign ran
    cid2 = cid
    assert post(key, {"click_id": cid2, "event": "event_registration_completed", "dedupe_key": "r5"}).json()["status"] == "accepted"
