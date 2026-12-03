"""Trackier-compatible /acquisition endpoint: Unstop's existing TrackierService works by changing only
TRACKIER_BASE_URL and TRACKIER_SECURITY_TOKEN."""
from tests.conftest import login, make_campaign, new_client, partner_id, register_partner, visit

SERVER = {"x-forwarded-for": "10.0.0.5", "user-agent": "GuzzleHttp/7"}


def setup(admin, **camp):
    c = make_campaign(admin, **camp)
    register_partner("trk")
    pid = partner_id(admin, "trk@test.dev")
    admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
    admin.post(f"/api/admin/campaigns/{c['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
    link = login("trk@test.dev", "Partner@123").post(f"/api/portal/campaigns/{c['id']}/links").json()["items"][0]["url"]
    key = admin.post("/api/admin/postback-keys", json={"name": "Unstop (Trackier format)"}).json()["key"]
    return c, link, key


def acq(params, method="get"):
    c = new_client()
    if method == "get":
        return c.get("/acquisition", params=params, headers=SERVER)
    if method == "json":
        return c.post("/acquisition", json=params, headers=SERVER)
    return c.post("/acquisition", data=params, headers=SERVER)


def test_trackier_format_with_goal_mapping(admin):
    c, link, key = setup(admin)
    r = admin.put("/api/admin/settings", json={"trackier_goal_map": {"registration": "event_registration_completed"},
                                               "trackier_default_event": "signup_completed"})
    assert r.status_code == 200, r.text
    cids = [visit(link, f"203.0.113.{70 + i}") for i in range(4)]

    # auth via security_token, like TrackierService
    assert acq({"click_id": cids[0], "goal_value": "registration", "txn_id": "R1"}).status_code == 401
    assert acq({"click_id": cids[0], "goal_value": "registration", "txn_id": "R1", "security_token": "ttpk_nope"}).status_code == 401

    r1 = acq({"click_id": cids[0], "goal_value": "registration", "txn_id": "REG-1", "security_token": key,
              "sub1": "x", "currency": "INR", "campaign_id": "99"}).json()
    assert r1["success"] and r1["status"] == "accepted" and r1["event"] == "event_registration_completed"
    # retry with the same txn_id is counted once
    again = acq({"click_id": cids[0], "goal_value": "registration", "txn_id": "REG-1", "security_token": key}).json()
    assert again["success"] and again["status"] == "duplicate_event"
    # no goal_value -> default event; POST form + JSON both work
    r2 = acq({"click_id": cids[1], "txn_id": "U-2", "security_token": key}, method="form").json()
    assert r2["status"] == "accepted" and r2["event"] == "signup_completed"
    # a TrustTrack event name works directly as goal_value; no txn_id still de-duplicates per click
    r3 = acq({"click_id": cids[2], "goal_value": "application_submitted", "security_token": key}, method="json").json()
    assert r3["status"] == "accepted"
    assert acq({"click_id": cids[2], "goal_value": "application_submitted", "security_token": key}).json()["status"] == "duplicate_event"
    # an unmapped goal is held, not lost
    r4 = acq({"click_id": cids[3], "goal_value": "mystery", "txn_id": "M1", "security_token": key}).json()
    assert r4["success"] and r4["status"] == "pending_goal_mapping"

    convs = admin.get("/api/admin/conversions").json()["items"]
    assert len(convs) == 3
    srcs = admin.get("/api/admin/tracking").json()["by_source"]
    assert srcs["postback"]["accepted"] == 3


def test_settings_reject_unknown_events(admin):
    assert admin.put("/api/admin/settings", json={"trackier_goal_map": {"reg": "no_such_event"}}).status_code == 422
    assert admin.put("/api/admin/settings", json={"trackier_default_event": "no_such_event"}).status_code == 422
    assert admin.put("/api/admin/settings", json={"trackier_default_event": ""}).status_code == 200


def test_click_id_macro_in_destination(admin):
    c, link, key = setup(admin, destination_url="http://testserver/demo/event?click_id={click_id}&utm_source=tt")
    r = new_client().get(link.replace("http://testserver", ""), headers={"x-forwarded-for": "203.0.113.90"})
    loc = r.headers["location"]
    cid = loc.split("tt_click_id=")[1]
    assert f"click_id={cid}&" in loc and "{click_id}" not in loc and "%7B" not in loc
    res = acq({"click_id": cid, "goal_value": "signup_completed", "txn_id": "S9", "security_token": key}).json()
    assert res["status"] in {"accepted", "suspicious_hold"} or res["success"], res


def test_unmapped_goal_is_held_then_counted_when_mapped(admin):
    c, link, key = setup(admin)
    cids = [visit(link, f"203.0.113.{100 + i}") for i in range(2)]
    r = acq({"click_id": cids[0], "goal_value": "comp_reg", "txn_id": "C-1", "sale_amount": "0", "security_token": key}).json()
    assert r["success"] and r["status"] == "pending_goal_mapping"
    # retry is not held twice
    acq({"click_id": cids[0], "goal_value": "comp_reg", "txn_id": "C-1", "security_token": key})
    acq({"click_id": cids[1], "goal_value": "comp_reg", "txn_id": "C-2", "security_token": key})
    assert admin.get("/api/admin/conversions").json()["total"] == 0
    held = admin.get("/api/admin/trackier/unmapped").json()["items"]
    assert held == [{"goal": "comp_reg", "count": 2, "last": held[0]["last"]}]

    out = admin.put("/api/admin/settings", json={"trackier_goal_map": {"comp_reg": "event_registration_completed"}}).json()
    assert out["replayed"] == {"processed": 2, "accepted": 2}
    assert admin.get("/api/admin/trackier/unmapped").json()["items"] == []
    assert admin.get("/api/admin/conversions").json()["total"] == 2
    # the original retry after mapping is a duplicate, not a second conversion
    assert acq({"click_id": cids[0], "goal_value": "comp_reg", "txn_id": "C-1", "security_token": key}).json()["status"] == "duplicate_event"


def test_click_id_param_added_to_every_link(admin):
    c, link, key = setup(admin)
    assert admin.put("/api/admin/settings", json={"click_id_param": "bad param!"}).status_code == 422
    assert admin.put("/api/admin/settings", json={"click_id_param": "click_id"}).status_code == 200
    loc = new_client().get(link.replace("http://testserver", ""), headers={"x-forwarded-for": "203.0.113.120"}).headers["location"]
    cid = loc.split("tt_click_id=")[1]
    assert f"click_id={cid}" in loc.replace("tt_click_id", "")
