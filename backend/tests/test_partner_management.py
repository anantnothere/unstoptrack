"""PART 17–23: partner management, Mini Admin permissions and secure impersonation."""
from sqlalchemy import text

from app.db import SessionLocal
from tests.conftest import fire, login, make_campaign, new_client, partner_id, register_partner, visit

ALL_VIEW = ["partners.view_directory", "partners.view_profile", "partners.view_personal", "partners.view_education",
            "partners.view_campaigns", "partners.view_referrals", "partners.view_financial"]


def active_partner(admin, slug, camp=None):
    register_partner(slug)
    pid = partner_id(admin, f"{slug}@test.dev")
    assert admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"}).status_code == 200
    if camp:
        admin.post(f"/api/admin/campaigns/{camp['id']}/assignments", json={"partner_ids": [pid], "mode": "direct"})
    return pid


def make_mini(admin, slug, permissions, campaign_scope=(), scope_all=False):
    r = admin.post("/api/admin/team", json={"name": f"Mini {slug}", "email": f"{slug}@test.dev", "permissions": permissions,
                                           "campaign_scope": list(campaign_scope), "scope_all": scope_all})
    assert r.status_code == 201, r.text
    token = r.json()["dev_invite_link"].split("token=")[1]
    assert new_client().post("/api/auth/reset-password", json={"token": token, "password": "MiniAdmin123"}).status_code == 200
    return r.json()["id"], login(f"{slug}@test.dev", "MiniAdmin123")


def no_secrets(text_: str):
    low = text_.lower()
    assert "password_hash" not in low and "$2b$" not in text_ and "reset_token" not in low and "token_hash" not in low


def test_directory_search_and_profile(admin):
    camp = make_campaign(admin)
    pa, pb = active_partner(admin, "dira", camp), active_partner(admin, "dirb")
    # TEST 1: all registered partners
    d = admin.get("/api/admin/partners").json()
    assert {pa, pb} <= {r["id"] for r in d["items"]} and d["total"] == 2
    # TEST 2: search by email, partner ID
    assert [r["id"] for r in admin.get("/api/admin/partners", params={"q": "dira@test.dev"}).json()["items"]] == [pa]
    code = d["items"][0]["partner_code"]
    assert admin.get("/api/admin/partners", params={"q": code}).json()["items"][0]["partner_code"] == code
    assert [r["id"] for r in admin.get("/api/admin/partners", params={"campaign_id": camp["id"]}).json()["items"]] == [pa]
    asc = admin.get("/api/admin/partners", params={"sort": "registered_asc"}).json()["items"]
    assert [r["id"] for r in asc] == [pa, pb]
    # TEST 3: complete profile with every section, audited view
    prof = admin.get(f"/api/admin/partners/{pa}").json()
    for section in ("personal", "education", "account", "campaigns", "referrals", "financial", "activity"):
        assert section in prof, section
    assert prof["personal"]["email"] == "dira@test.dev" and prof["account"]["partner_code"].startswith("AFF_")
    assert "Google sign-in is not enabled" in prof["account"]["google_auth"]
    logs = admin.get("/api/admin/audit-logs", params={"action": "partner.profile_viewed"}).json()["items"]
    assert logs and logs[0]["entity_id"] == str(pa)
    # TEST 7: credentials never exposed
    no_secrets(admin.get(f"/api/admin/partners/{pa}").text + admin.get("/api/admin/partners").text
               + admin.get("/api/admin/partners/export.csv").text)


def test_impersonation_flow(admin):
    camp = make_campaign(admin)
    pa = active_partner(admin, "impa", camp)
    pb = active_partner(admin, "impb", camp)
    b_client = login("impb@test.dev", "Partner@123")
    b_link = b_client.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"][0]["id"]

    assert admin.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "x"}).status_code == 422  # reason required
    # TEST 4: start (default mode = view) and see the partner dashboard
    r = admin.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "Partner reported missing earnings"})
    assert r.status_code == 200 and r.json()["redirect"] == "/partner" and r.json()["mode"] == "view"
    me = admin.get("/api/auth/me").json()
    # TEST 5: banner data – partner identity + original admin identity
    assert me["role"] == "partner" and me["email"] == "impa@test.dev"
    assert me["impersonation"]["admin"]["public_id"] == "ADMIN_001" and me["impersonation"]["mode"] == "view"
    for path in ("/api/portal/overview", "/api/portal/my-campaigns", "/api/portal/marketplace", "/api/portal/links",
                 "/api/portal/applications", "/api/portal/profile", "/api/portal/earnings", "/api/portal/payouts"):
        assert admin.get(path).status_code == 200, path
    no_secrets(admin.get("/api/auth/me").text + admin.get("/api/portal/profile").text)

    # TEST 15: no admin access, no other partner's data, no nesting
    assert admin.get("/api/admin/overview").status_code == 403
    assert admin.get("/api/admin/partners").status_code == 403
    assert admin.get("/api/admin/fraud/cases").status_code == 403
    assert admin.post(f"/api/admin/partners/{pb}/impersonate", json={"reason": "nested attempt"}).status_code == 403
    assert admin.get(f"/api/portal/links/{b_link}/qr.png").status_code == 404
    # view-only: changes blocked, attempts logged as admin actions
    assert admin.post(f"/api/portal/campaigns/{camp['id']}/links").status_code == 403
    assert admin.put("/api/portal/profile", json={"city": "Pune"}).status_code == 403
    assert admin.post("/api/auth/logout-all").status_code == 403

    # TEST 6: exit restores admin
    r = admin.post("/api/impersonation/end")
    assert r.json()["redirect"] == f"/admin/partners/{pa}"
    me = admin.get("/api/auth/me").json()
    assert me["role"] == "super_admin" and "impersonation" not in me
    assert admin.get("/api/admin/overview").status_code == 200
    with SessionLocal() as db:
        s = db.execute(text("SELECT reason, mode, ended_at, end_reason FROM impersonation_sessions")).one()
    assert s.reason == "Partner reported missing earnings" and s.ended_at and s.end_reason == "exited"
    actions = admin.get("/api/admin/audit-logs", params={"action": "impersonation"}).json()["items"]
    kinds = [a["action"] for a in actions]
    assert "impersonation.started" in kinds and "impersonation.ended" in kinds
    blocked = [a for a in actions if a["action"] == "impersonation.action"]
    assert blocked and all(a["actor"] == "ADMIN_001" and a["details"]["outcome"] == "blocked" for a in blocked)


def test_support_mode_actions_are_confirmed_and_attributed_to_admin(admin):
    camp = make_campaign(admin)
    pa = active_partner(admin, "supa", camp)
    admin.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "Help regenerate link", "mode": "manage"})
    # non-sensitive allowed action
    links = admin.post(f"/api/portal/campaigns/{camp['id']}/links")
    assert links.status_code == 201
    # sensitive actions need explicit confirmation
    assert admin.put("/api/portal/profile", json={"city": "Pune"}).status_code == 428
    assert admin.put("/api/portal/profile", json={"city": "Pune"}, headers={"x-tt-confirm": "1"}).status_code == 200
    # payout controls cannot be bypassed
    r = admin.put("/api/portal/profile", json={"payout_method": "upi", "payout_details": {"upi_id": "evil@upi"}},
                  headers={"x-tt-confirm": "1"})
    assert r.status_code == 403
    link_id = links.json()["items"][0]["id"]
    old = links.json()["items"][0]["code"]
    new = admin.post(f"/api/portal/links/{link_id}/regenerate", headers={"x-tt-confirm": "1"}).json()["code"]
    assert new != old
    # actions outside the allow-list are refused
    assert admin.post("/api/portal/agency/members", json={"name": "X", "email": "x@test.dev"}).status_code == 403
    admin.post("/api/impersonation/end")
    acts = [a for a in admin.get("/api/admin/audit-logs", params={"action": "impersonation.action"}).json()["items"]
            if a["details"]["outcome"] == "allowed"]
    assert len(acts) >= 3 and all(a["actor"] == "ADMIN_001" for a in acts)
    # eligibility still enforced: a campaign the partner is not approved for cannot be promoted
    other = make_campaign(admin, name="Not assigned")
    admin.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "check access", "mode": "manage"})
    assert admin.post(f"/api/portal/campaigns/{other['id']}/links").status_code == 403


def test_impersonation_expiry_and_revocation(admin):
    camp = make_campaign(admin)
    pa = active_partner(admin, "expa", camp)
    mid, mini = make_mini(admin, "miniimp", ALL_VIEW + ["partners.impersonate_view"], scope_all=True)
    assert mini.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "support ticket 42"}).status_code == 200
    assert mini.get("/api/auth/me").json()["role"] == "partner"
    # expired sessions fall back to the admin identity
    with SessionLocal() as db:
        db.execute(text("UPDATE impersonation_sessions SET expires_at = now() - interval '1 minute'"))
        db.commit()
    assert mini.get("/api/auth/me").json()["role"] == "mini_admin"
    # revoking the permission ends a live session at the next request
    mini.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "support ticket 43"})
    admin.put(f"/api/admin/team/{mid}", json={"permissions": ALL_VIEW, "scope_all": True, "campaign_scope": []})
    assert mini.get("/api/auth/me").json()["role"] == "mini_admin"
    # suspending the admin kills their session entirely
    admin.post(f"/api/admin/team/{mid}/status", json={"action": "suspend"})
    assert mini.get("/api/auth/me").status_code == 401
    with SessionLocal() as db:
        reasons = [r[0] for r in db.execute(text("SELECT end_reason FROM impersonation_sessions ORDER BY id"))]
    assert reasons == ["expired", "revoked"]


def test_edit_is_confirmed_and_audited(admin):
    pa = active_partner(admin, "edita")
    assert admin.put(f"/api/admin/partners/{pa}", json={"city": "Pune"}).status_code == 422  # reason required
    r = admin.put(f"/api/admin/partners/{pa}", json={"reason": "Partner emailed correction", "city": "Pune",
                                                    "organization": "COEP", "graduation_year": 2027, "partner_type": "influencer"})
    assert set(r.json()["changed"]) == {"city", "organization", "graduation_year", "partner_type"}
    log = admin.get("/api/admin/audit-logs", params={"action": "partner.edited"}).json()["items"][0]
    assert log["actor"] == "ADMIN_001" and log["details"]["reason"] == "Partner emailed correction"
    assert log["details"]["changes"]["city"] == {"from": None, "to": "Pune"}
    # email change requires the new inbox to confirm; nothing changes until then
    r = admin.post(f"/api/admin/partners/{pa}/email-change", json={"new_email": "new.edita@test.dev", "reason": "typo"}).json()
    assert admin.get(f"/api/admin/partners/{pa}").json()["personal"]["email"] == "edita@test.dev"
    token = r["dev_verification_link"].split("token=")[1]
    assert new_client().post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert new_client().post("/api/auth/verify-email", json={"token": token}).status_code == 400  # single use
    prof = admin.get(f"/api/admin/partners/{pa}").json()
    assert prof["personal"]["email"] == "new.edita@test.dev" and prof["account"]["email_verified"]
    login("new.edita@test.dev", "Partner@123")
    # admins can never set passwords: there is no such field
    assert admin.put(f"/api/admin/partners/{pa}", json={"reason": "x" * 5, "password": "hacked123"}).json()["changed"] == []


def test_suspend_reactivate_remove_restore(admin):
    camp = make_campaign(admin)
    pa = active_partner(admin, "lifea", camp)
    pc = login("lifea@test.dev", "Partner@123")
    link = pc.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"][0]["url"]
    fire("signup_completed", visit(link, "203.0.113.70"), "EVT_life_1")
    # TEST 9: suspend -> no access
    assert admin.post(f"/api/admin/partners/{pa}/status", json={"action": "suspend"}).status_code == 422  # reason needed
    assert admin.post(f"/api/admin/partners/{pa}/status", json={"action": "suspend", "reason": "investigation"}).status_code == 200
    assert pc.get("/api/portal/overview").status_code in (401, 403)
    assert new_client().post("/api/auth/login", json={"email": "lifea@test.dev", "password": "Partner@123"}).status_code == 403
    assert admin.post(f"/api/admin/partners/{pa}/impersonate", json={"reason": "look at suspended"}).status_code == 409
    # TEST 10: reactivate keeps history and still-valid campaign access
    assert admin.post(f"/api/admin/partners/{pa}/status", json={"action": "reactivate"}).status_code == 200
    pc = login("lifea@test.dev", "Partner@123")
    assert admin.get("/api/admin/conversions", params={"partner_id": pa}).json()["total"] == 1
    assert [c["id"] for c in pc.get("/api/portal/my-campaigns").json()["items"]] == [camp["id"]]
    # TEST 11: remove -> preview, confirmation, history kept, login blocked
    prev = admin.get(f"/api/admin/partners/{pa}/removal-preview").json()
    assert prev["referral_activity"]["conversions"] == 1 and prev["outstanding"]["unpaid_commission"] == 5.0
    assert admin.post(f"/api/admin/partners/{pa}/status", json={"action": "remove", "reason": "left program"}).status_code == 422
    code = prev["partner"]["partner_code"]
    assert admin.post(f"/api/admin/partners/{pa}/status", json={"action": "remove", "reason": "left program",
                                                               "confirm_partner_code": code}).status_code == 200
    r = new_client().post("/api/auth/login", json={"email": "lifea@test.dev", "password": "Partner@123"})
    assert r.status_code == 403 and "deactivated" in r.text
    with SessionLocal() as db:
        assert db.execute(text("SELECT count(*) FROM conversions")).scalar() == 1
        assert db.execute(text("SELECT count(*) FROM earnings")).scalar() == 1
        assert db.execute(text("SELECT count(*) FROM click_events")).scalar() >= 1
    assert admin.get("/api/admin/partners").json()["total"] == 0  # hidden from the active directory
    assert admin.get("/api/admin/partners", params={"status": "removed"}).json()["total"] == 1
    # restore: login works again, but campaign access is NOT silently regained
    assert admin.post(f"/api/admin/partners/{pa}/status", json={"action": "restore"}).status_code == 200
    pc = login("lifea@test.dev", "Partner@123")
    assert pc.get("/api/portal/my-campaigns").json()["items"] == []
    assert pc.post(f"/api/portal/campaigns/{camp['id']}/links").status_code == 403
    kinds = {a["action"] for a in admin.get("/api/admin/audit-logs", params={"action": "partner."}).json()["items"]}
    assert {"partner.suspended", "partner.reactivated", "partner.removed", "partner.restored"} <= kinds


def test_restricted_campaign(admin):
    camp = make_campaign(admin)
    pa = active_partner(admin, "resta")
    assert admin.delete(f"/api/admin/partners/{pa}/assignments/{camp['id']}", params={"restrict": True}).status_code == 200
    pc = login("resta@test.dev", "Partner@123")
    assert pc.get("/api/portal/marketplace").json()["items"] == []
    assert pc.post(f"/api/portal/campaigns/{camp['id']}/apply", json={}).status_code == 404


def test_mini_admin_permissions_and_scope(admin):
    c1, c2 = make_campaign(admin, name="Scoped A"), make_campaign(admin, name="Scoped B")
    pin, pout = active_partner(admin, "inscope", c1), active_partner(admin, "outscope", c2)
    _, viewer = make_mini(admin, "viewer", ["partners.view_directory", "partners.view_profile"], campaign_scope=[c1["id"]])
    # scope: only partners in their campaigns
    assert [r["id"] for r in viewer.get("/api/admin/partners").json()["items"]] == [pin]
    assert viewer.get(f"/api/admin/partners/{pout}").status_code == 404
    prof = viewer.get(f"/api/admin/partners/{pin}").json()
    assert "personal" not in prof and "financial" not in prof and "fraud_cases" not in prof
    row = viewer.get("/api/admin/partners").json()["items"][0]
    assert row["email"] != "inscope@test.dev" and row["earnings"] is None  # masked without permission
    # TEST 12 & 13: no impersonation/edit/suspend/remove without explicit grants
    assert viewer.post(f"/api/admin/partners/{pin}/impersonate", json={"reason": "curious look"}).status_code == 403
    assert viewer.put(f"/api/admin/partners/{pin}", json={"reason": "edit", "city": "X"}).status_code == 403
    for action, body in (("suspend", {"reason": "r12"}), ("remove", {"reason": "r12"}), ("approve", {})):
        assert viewer.post(f"/api/admin/partners/{pin}/status", json={"action": action, **body}).status_code == 403
    assert viewer.post(f"/api/admin/partners/{pin}/assignments", json={"campaign_id": c1["id"]}).status_code == 403
    assert viewer.get("/api/admin/partners/export.csv").status_code == 403
    assert viewer.get(f"/api/admin/partners/{pin}/payout-details").status_code == 403
    # TEST 14: everything outside partner management stays Main-Admin only
    for path in ("/api/admin/overview", "/api/admin/campaigns", "/api/admin/fraud/overview", "/api/admin/team",
                 "/api/admin/settings", "/api/admin/conversions"):
        assert viewer.get(path).status_code == 403, path
    assert viewer.post("/api/admin/team", json={"name": "Esc", "email": "esc@test.dev",
                                                "permissions": ["partners.edit"]}).status_code == 403
    # granting edit within scope works; assigning outside scope does not
    _, editor = make_mini(admin, "editor", ["partners.view_directory", "partners.edit", "partners.assign_campaigns"],
                          campaign_scope=[c1["id"]])
    assert editor.put(f"/api/admin/partners/{pin}", json={"reason": "fix city", "city": "Delhi"}).status_code == 200
    assert editor.put(f"/api/admin/partners/{pout}", json={"reason": "fix city", "city": "Delhi"}).status_code == 404
    assert editor.post(f"/api/admin/partners/{pin}/assignments", json={"campaign_id": c2["id"]}).status_code == 404
    # partners themselves get nothing
    pc = login("inscope@test.dev", "Partner@123")
    for path in ("/api/admin/partners", f"/api/admin/partners/{pin}", "/api/admin/team"):
        assert pc.get(path).status_code == 403
    assert pc.post(f"/api/admin/partners/{pout}/impersonate", json={"reason": "escalate!"}).status_code == 403


def test_partners_see_only_successful_referrals_and_completed_payouts(admin):
    camp = make_campaign(admin)
    pa = active_partner(admin, "visa", camp)
    pc = login("visa@test.dev", "Partner@123")
    link = pc.post(f"/api/portal/campaigns/{camp['id']}/links").json()["items"][0]["url"]
    for i in range(3):
        fire("signup_completed", visit(link, f"203.0.113.{120 + i}"), f"EVT_vis_{i}")
    ids = [x["id"] for x in admin.get("/api/admin/conversions").json()["items"]]
    admin.post(f"/api/admin/conversions/{ids[0]}/status", json={"status": "approved"})
    admin.post(f"/api/admin/conversions/{ids[1]}/status", json={"status": "rejected"})
    # one approved, one rejected, one pending: the partner sees only the approved one, everywhere
    assert pc.get("/api/portal/conversions").json()["total"] == 1
    assert pc.get("/api/portal/conversions", params={"status": "pending"}).json()["total"] == 0
    k = pc.get("/api/portal/overview").json()["kpis"]
    assert k["successful_conversions"] == 1 and k["total_earnings"] == 5.0 and k["show_pending"] is False
    assert not {"pending_conversions", "pending_earnings", "approved_earnings", "rejected_conversions"} & set(k)
    assert [r for r in pc.get("/api/portal/live").json()["recent"] if r["status"] != "approved"] == []
    camp_row = pc.get("/api/portal/my-campaigns").json()["items"][0]["stats"]
    assert "pending" not in camp_row and camp_row["conversions"] == 1
    assert pc.get("/api/portal/earnings").json()["summary"] == {"total": 5.0, "paid": 0.0, "show_pending": False}
    body = (pc.get("/api/portal/overview").text + pc.get("/api/portal/performance").text + pc.get("/api/portal/earnings").text)
    assert '"pending' not in body
    # the admin can switch the old behaviour back on
    admin.put("/api/admin/settings", json={"partner_show_pending": True})
    assert pc.get("/api/portal/conversions").json()["total"] == 3
    assert pc.get("/api/portal/overview").json()["kpis"]["pending_conversions"] == 1


def test_main_admin_sets_mini_admin_password_directly(admin):
    weak = admin.post("/api/admin/team", json={"name": "Weak", "email": "weakpw@test.dev", "password": "short",
                                               "permissions": ["partners.view_directory"]})
    assert weak.status_code == 422
    r = admin.post("/api/admin/team", json={"name": "Direct", "email": "directpw@test.dev", "password": "Direct12345",
                                            "permissions": ["partners.view_directory"], "scope_all": True})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "active" and "dev_invite_link" not in r.json()
    mini = login("directpw@test.dev", "Direct12345")
    assert mini.get("/api/admin/partners").status_code == 200
    assert mini.post(f"/api/admin/team/{r.json()['id']}/password", json={"password": "Hacker12345"}).status_code == 403
    # main admin changes the password: old session ends, new password works
    assert admin.post(f"/api/admin/team/{r.json()['id']}/password", json={"password": "Changed12345"}).status_code == 200
    assert mini.get("/api/admin/partners").status_code == 401
    assert new_client().post("/api/auth/login", json={"email": "directpw@test.dev", "password": "Direct12345"}).status_code == 401
    login("directpw@test.dev", "Changed12345")
    # the secret never reaches the audit log
    with SessionLocal() as db:
        assert not db.execute(text("SELECT count(*) FROM admin_audit_logs WHERE details::text LIKE '%Direct12345%'")).scalar()
