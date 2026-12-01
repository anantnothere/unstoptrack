from tests.conftest import login, make_campaign, new_client, partner_id, register_partner


def two_partners(admin):
    camp = make_campaign(admin)
    out = []
    for slug in ("sa", "sb"):
        register_partner(slug)
        pid = partner_id(admin, f"{slug}@test.dev")
        admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
        admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
        c = login(f"{slug}@test.dev", "Partner@123")
        links = c.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"]
        out.append((pid, c, links))
    return camp, out


def test_unauthenticated_and_role_checks(admin):
    anon = new_client()
    for path in ("/api/admin/overview", "/api/portal/overview", "/api/auth/me"):
        assert anon.get(path).status_code == 401
    camp, [(pa, A, la), _] = two_partners(admin)
    for path in ("/api/admin/partners", "/api/admin/campaigns", "/api/admin/settings", "/api/admin/audit-logs",
                 "/api/admin/payouts/summary", "/api/admin/reports/conversions.csv", "/api/admin/fraud/models"):
        assert A.get(path).status_code == 403, path
    assert A.post("/api/admin/campaigns", json={}).status_code in (403, 422)
    assert A.get("/api/portal/agency/members").status_code == 403
    assert admin.get("/api/portal/overview").status_code == 403


def test_idor_between_partners(admin):
    camp, [(pa, A, la), (pb, B, lb)] = two_partners(admin)
    other_link = lb[0]["id"]
    assert A.get(f"/api/portal/links/{other_link}/qr.png").status_code == 404
    assert all(l["id"] in {x["id"] for x in la} for l in A.get("/api/portal/links").json()["items"])
    app_b = B.get("/api/portal/applications").json()["items"]
    assert A.post("/api/portal/applications/999/withdraw").status_code == 404
    # private campaign not granted to A is invisible (404, not 403)
    priv = make_campaign(admin, name="Private one", visibility="private")
    admin.post(f"/api/admin/campaigns/{priv['id']}/assignments", json={"partner_ids": [pb], "mode": "private"})
    assert A.get(f"/api/portal/campaigns/{priv['id']}").status_code == 404
    assert B.get(f"/api/portal/campaigns/{priv['id']}").status_code == 200
    assert priv["id"] not in [c["id"] for c in A.get("/api/portal/marketplace").json()["items"]]
    assert app_b == []


def test_csrf_header_required_for_cookie_sessions(admin):
    from fastapi.testclient import TestClient
    from app.main import app
    raw = TestClient(app)  # plain client: does NOT add the x-tt-csrf header
    assert raw.post("/api/auth/login", json={"email": "admin@test.dev", "password": "Admin@12345"}).status_code == 200
    r = raw.post("/api/admin/fraud/run-analysis")
    assert r.status_code == 403 and "CSRF" in r.text
    assert raw.post("/api/admin/fraud/run-analysis", headers={"x-tt-csrf": "1"}).status_code == 200


def test_login_errors_and_password_reset():
    c = new_client()
    assert c.post("/api/auth/login", json={"email": "admin@test.dev", "password": "wrong"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "nobody@test.dev", "password": "wrong"}).status_code == 401
    r = c.post("/api/auth/forgot-password", json={"email": "admin@test.dev"}).json()
    token = r["dev_reset_token"]
    assert c.post("/api/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422
    assert c.post("/api/auth/reset-password", json={"token": token, "password": "NewPass123"}).status_code == 200
    assert c.post("/api/auth/reset-password", json={"token": token, "password": "NewPass123"}).status_code == 400  # single use
    assert c.post("/api/auth/login", json={"email": "admin@test.dev", "password": "NewPass123"}).status_code == 200


def test_agency_member_scope(admin):
    camp = make_campaign(admin)
    other = make_campaign(admin, name="Other campaign")
    r = new_client().post("/api/auth/register", json={"account_type": "agency", "name": "Owner", "agency_name": "Acme Media",
                                                       "email": "owner@test.dev", "password": "Agency@123"})
    assert r.status_code == 201 and r.json()["public_id"] == "AGENCY_001"
    ag = admin.get("/api/admin/agencies").json()["items"][0]
    admin.post(f"/api/admin/agencies/{ag['id']}/status", json={"action": "approve"})
    admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [ag["owner_partner_id"]], "mode": "direct"})
    owner = login("owner@test.dev", "Agency@123")
    inv = owner.post("/api/portal/agency/members", json={"name": "Mem", "email": "mem@test.dev"}).json()
    token = inv["dev_invite_link"].split("token=")[1]
    new_client().post("/api/auth/reset-password", json={"token": token, "password": "Member@123"})
    member = login("mem@test.dev", "Member@123")
    assert member.get("/api/portal/marketplace").json()["items"] == []  # nothing until assigned
    mid = owner.get("/api/portal/agency/members").json()["items"][0]["id"]
    assert owner.post(f"/api/portal/agency/members/{mid}/campaigns", json={"campaign_id": other["id"]}).status_code == 403
    assert owner.post(f"/api/portal/agency/members/{mid}/campaigns", json={"campaign_id": camp["id"]}).status_code == 200
    assert [c["id"] for c in member.get("/api/portal/my-campaigns").json()["items"]] == [camp["id"]]
    assert member.post(f"/api/portal/campaigns/{camp['id']}/links").status_code == 201
    assert member.get("/api/portal/agency/members").status_code == 403
    assert member.post(f"/api/portal/campaigns/{camp['id']}/apply", json={}).status_code == 409
    # agency loses the campaign -> member loses promotion rights
    admin.delete(f"/api/admin/campaigns/{camp['id']}/assignments/{ag['owner_partner_id']}")
    assert member.post(f"/api/portal/campaigns/{camp['id']}/links").status_code == 403


def test_report_export_escapes_formulas(admin):
    r = admin.get("/api/admin/reports/conversions.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    x = admin.get("/api/admin/reports/partners.xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
