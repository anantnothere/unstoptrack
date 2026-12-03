from datetime import timedelta

from sqlalchemy import text

from app.db import SessionLocal
from app.security import new_click_id
from tests.conftest import (fire, login, make_campaign, new_client, partner_id, register_partner, visit)


def setup_partner(admin, slug="p1", **camp_over):
    camp = make_campaign(admin, **camp_over)
    register_partner(slug)
    pid = partner_id(admin, f"{slug}@test.dev")
    admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
    admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
    c = login(f"{slug}@test.dev", "Partner@123")
    links = {l["channel"]: l for l in c.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"]}
    return camp, pid, c, links


def test_invalid_referral_code(admin):
    r = new_client().get("/r/doesnotexist")
    assert r.status_code == 404
    with SessionLocal() as db:
        assert db.execute(text("SELECT count(*) FROM click_events WHERE status='invalid_code'")).scalar() == 1


def test_qr_redirect_tracked_separately(admin):
    camp, pid, c, links = setup_partner(admin)
    assert links["qr"]["url"] != links["link"]["url"]
    cid = visit(links["qr"]["url"], "203.0.113.1")
    assert cid
    with SessionLocal() as db:
        assert db.execute(text("SELECT source FROM click_events WHERE click_id=:c"), {"c": cid}).scalar() == "qr"
    assert fire("signup_completed", cid, "EVT_qr_1")["status"] == "accepted"
    png = c.get(f"/api/portal/links/{links['qr']['id']}/qr.png")
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    svg = c.get(f"/api/portal/links/{links['qr']['id']}/qr.svg")
    assert svg.status_code == 200 and b"<svg" in svg.content


def test_destination_update_keeps_links_working_and_is_audited(admin):
    camp, pid, c, links = setup_partner(admin)
    body = admin.get(f"/api/admin/campaigns/{camp['id']}").json()["campaign"]
    body.update(destination_url="http://testserver/demo/signup", rules=[
        {"event_type": r["event_type"], "commission_type": r["commission_type"], "amount": r["amount"], "is_active": True} for r in body["rules"]])
    assert admin.put(f"/api/admin/campaigns/{camp['id']}", json=body).status_code == 200
    r = new_client().get(links["qr"]["url"].replace("http://testserver", ""))
    assert r.headers["location"].startswith("http://testserver/demo/signup?tt_click_id=CLK_")
    logs = admin.get("/api/admin/audit-logs", params={"action": "destination_changed"}).json()["items"]
    assert logs and logs[0]["details"]["to"] == "http://testserver/demo/signup"


def test_open_redirect_blocked(admin):
    r = admin.post("/api/admin/campaigns", json={"name": "Evil", "destination_url": "https://evil.example.com/x",
                                                 "status": "active", "visibility": "public", "rules": []})
    assert r.status_code == 422 and "ALLOWED_DESTINATION_HOSTS" in r.text


def test_expired_campaign(admin):
    camp, pid, c, links = setup_partner(admin)
    with SessionLocal() as db:
        db.execute(text("UPDATE campaigns SET end_at = now() - interval '1 day'"))
        db.commit()
    r = new_client().get(links["link"]["url"].replace("http://testserver", ""))
    assert r.status_code == 302 and "tt_click_id" not in r.headers["location"]  # visitor still lands, no attribution
    assert c.post(f"/api/portal/campaigns/{camp['id']}/links").status_code == 403


def test_expired_attribution_window(admin):
    camp, pid, c, links = setup_partner(admin, attribution_window_days=7)
    cid = visit(links["link"]["url"], "203.0.113.2")
    with SessionLocal() as db:
        db.execute(text("UPDATE click_events SET created_at = now() - interval '8 days' WHERE click_id=:c"), {"c": cid})
        db.commit()
    assert fire("signup_completed", cid, "EVT_exp_1")["status"] == "expired"


def test_suspended_partner(admin):
    camp, pid, c, links = setup_partner(admin)
    cid = visit(links["link"]["url"], "203.0.113.3")
    admin.post(f"/api/admin/partners/{pid}/status", json={"action": "suspend", "reason": "test"})
    # session revoked immediately
    assert c.get("/api/portal/overview").status_code in (401, 403)
    # new clicks get no attribution, existing clicks cannot convert
    r = new_client().get(links["link"]["url"].replace("http://testserver", ""))
    assert "tt_click_id" not in r.headers["location"]
    assert fire("signup_completed", cid, "EVT_susp_1")["status"] == "ineligible_click"


def test_missing_and_invalid_inputs(admin):
    camp, pid, c, links = setup_partner(admin)
    cid = visit(links["link"]["url"], "203.0.113.4")
    assert fire("signup_completed", None, "EVT_none_1")["status"] == "missing_click_id"
    assert fire("signup_completed", cid, None)["status"] == "missing_event_id"
    assert fire("signup_completed", cid, "bad id with spaces")["status"] == "missing_event_id"
    assert fire("totally_unknown", cid, "EVT_x_1")["status"] == "invalid_event_type"
    assert fire("DROP TABLE", cid, "EVT_x_2")["status"] == "invalid_event_type"
    assert fire("payment_completed", cid, "EVT_x_3")["status"] == "not_configured"
    # forged / tampered click ids are rejected by signature before any lookup
    forged = cid[:-1] + ("a" if cid[-1] != "a" else "b")
    assert fire("signup_completed", forged, "EVT_x_4")["status"] == "invalid_click_id"
    # a correctly-signed id that was never issued
    assert fire("signup_completed", new_click_id(), "EVT_x_5")["status"] == "invalid_click_id"
    # pixel.gif always returns a GIF
    r = new_client().get("/pixel.gif", params={"event": "nope"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/gif" and "no-store" in r.headers["cache-control"]
    # test events verify installation but create nothing
    assert fire("signup_completed", None, None, test="1")["status"] == "test_received"
    assert admin.get("/api/admin/conversions").json()["total"] == 0
    tracking = admin.get("/api/admin/tracking").json()
    signup = next(e for e in tracking["events"] if e["key"] == "signup_completed")
    assert signup["install_status"] == "verified"
    assert next(e for e in tracking["events"] if e["key"] == "payment_completed")["install_status"] == "receiving_errors"
    assert next(e for e in tracking["events"] if e["key"] == "application_submitted")["install_status"] == "not_verified"


def test_duplicate_pixel_requests_are_idempotent(admin):
    camp, pid, c, links = setup_partner(admin)
    cid = visit(links["link"]["url"], "203.0.113.5")
    results = [fire("signup_completed", cid, "EVT_dup_1")["status"] for _ in range(5)]
    assert results == ["accepted"] + ["duplicate_event"] * 4
    with SessionLocal() as db:
        assert db.execute(text("SELECT count(*) FROM conversions")).scalar() == 1
        assert db.execute(text("SELECT count(*) FROM earnings")).scalar() == 1


def test_first_click_attribution_model(admin):
    camp = make_campaign(admin, attribution_model="first_click")
    ids = []
    for slug in ("fa", "fb"):
        register_partner(slug)
        pid = partner_id(admin, f"{slug}@test.dev")
        admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
        admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
        link = login(f"{slug}@test.dev", "Partner@123").post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"][0]
        ids.append((pid, visit(link["url"], "203.0.113.6")))
    (pa, first), (pb, latest) = ids
    # tracker sends latest as click_id and the history in cids
    assert fire("signup_completed", latest, "EVT_fc_1", cids=f"{first},{latest}")["status"] == "accepted"
    with SessionLocal() as db:
        assert db.execute(text("SELECT partner_id FROM conversions")).scalar() == pa


def test_caps_and_budget(admin):
    camp, pid, c, links = setup_partner(admin, max_conversions=1)
    c1, c2 = visit(links["link"]["url"], "203.0.113.7"), visit(links["link"]["url"], "203.0.113.8")
    assert fire("signup_completed", c1, "EVT_cap_1")["status"] == "accepted"
    assert fire("signup_completed", c2, "EVT_cap_2")["status"] == "cap_reached"


def test_percentage_and_tiered_commission(admin):
    camp, pid, c, links = setup_partner(admin, rules=[
        {"event_type": "payment_completed", "commission_type": "percentage", "amount": 0, "percentage": 10, "max_commission": 100, "is_active": True},
        {"event_type": "signup_completed", "commission_type": "tiered", "amount": 10, "is_active": True,
         "tiers": [{"min_conversions": 0, "amount": 10}, {"min_conversions": 2, "amount": 20}]}])
    k = [visit(links["link"]["url"], f"203.0.113.{30 + i}") for i in range(4)]
    fire("payment_completed", k[0], "EVT_pay_1", value="499")
    fire("payment_completed", k[1], "EVT_pay_2", value="5000")  # capped at 100
    fire("signup_completed", k[2], "EVT_t_1")
    fire("signup_completed", k[3], "EVT_t_2")  # 2nd conversion -> tier 2
    with SessionLocal() as db:
        amounts = [float(x) for x in db.execute(text("SELECT commission_amount FROM conversions ORDER BY id")).scalars()]
    assert amounts == [49.9, 100.0, 10.0, 20.0]


def test_clicks_never_earn(admin):
    camp, pid, c, links = setup_partner(admin)
    for i in range(5):
        visit(links["link"]["url"], f"203.0.113.{60 + i}")
    k = c.get("/api/portal/overview").json()["kpis"]
    assert k["total_clicks"] == 5 and k["total_earnings"] == 0


def test_destination_url_whitespace_is_trimmed(admin):
    c = make_campaign(admin, destination_url="  http://testserver/demo/event  ")
    assert c["destination_url"] == "http://testserver/demo/event"
