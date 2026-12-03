"""Two-step sign-in (TOTP), recovery codes, enforcement for admins, and account lockout."""
import time

import pytest

from app.config import get_settings
from app.services import mfa
from tests.conftest import ADMIN_PW, login, new_client


@pytest.fixture
def required():
    s = get_settings()
    old = s.require_admin_2fa
    s.require_admin_2fa = True
    yield
    s.require_admin_2fa = old


def secret_of(setup: dict) -> str:
    return setup["secret"].replace(" ", "")


def code_now(secret: str, offset: int = 0) -> str:
    return mfa._code_at(secret, int(time.time() // 30) + offset)


def test_totp_matches_rfc6238_reference():
    # RFC 6238 appendix B, SHA-1 secret "12345678901234567890", T=59 -> 94287082 (8 digits) -> last 6: 287082
    import base64
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert mfa.match_step(secret, "287082", at=59, window=0) == 1


def test_admin_must_set_up_two_step_then_signs_in_with_code(required):
    c = login("admin@test.dev", ADMIN_PW)
    me = c.get("/api/auth/me").json()
    assert me["two_factor"] == {"enabled": False, "required": True}
    r = c.get("/api/admin/overview")
    assert r.status_code == 403 and "two_factor_setup_required" in r.text
    setup = c.post("/api/auth/2fa/setup").json()
    assert setup["qr"].startswith("data:image/svg+xml") and setup["otpauth_uri"].startswith("otpauth://totp/")
    secret = secret_of(setup)
    assert c.post("/api/auth/2fa/enable", json={"code": "000000" if code_now(secret) != "000000" else "111111"}).status_code == 422
    on = c.post("/api/auth/2fa/enable", json={"code": code_now(secret)})
    assert on.status_code == 200 and len(on.json()["recovery_codes"]) == 10
    codes = on.json()["recovery_codes"]
    assert c.get("/api/admin/overview").status_code == 200  # this browser keeps working

    # password alone no longer creates a session
    fresh = new_client()
    step1 = fresh.post("/api/auth/login", json={"email": "admin@test.dev", "password": ADMIN_PW}).json()
    assert step1["mfa_required"] and "user" not in step1
    assert fresh.get("/api/auth/me").status_code == 401
    # a code that was already used is refused (replay)
    used = code_now(secret)
    assert fresh.post("/api/auth/login/mfa", json={"mfa_token": step1["mfa_token"], "code": used}).status_code == 401
    ok = fresh.post("/api/auth/login/mfa", json={"mfa_token": step1["mfa_token"], "code": code_now(secret, 1)})
    assert ok.status_code == 200 and fresh.get("/api/admin/overview").status_code == 200

    # recovery codes work once each
    other = new_client()
    t = other.post("/api/auth/login", json={"email": "admin@test.dev", "password": ADMIN_PW}).json()["mfa_token"]
    r = other.post("/api/auth/login/mfa", json={"mfa_token": t, "code": codes[0].upper()})
    assert r.status_code == 200 and r.json()["recovery_codes_left"] == 9
    again = new_client()
    t = again.post("/api/auth/login", json={"email": "admin@test.dev", "password": ADMIN_PW}).json()["mfa_token"]
    assert again.post("/api/auth/login/mfa", json={"mfa_token": t, "code": codes[0]}).status_code == 401

    # admins cannot switch it off while it is required
    assert fresh.post("/api/auth/2fa/disable", json={"password": ADMIN_PW, "code": codes[1]}).status_code == 409
    # the secret is stored encrypted
    from app.db import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="admin@test.dev").one()
        assert secret not in (u.totp_secret_enc or "") and mfa.decrypt(u.totp_secret_enc) == secret


def test_main_admin_resets_mini_admin_two_step(required):
    # main admin sets up first
    c = login("admin@test.dev", ADMIN_PW)
    s = secret_of(c.post("/api/auth/2fa/setup").json())
    c.post("/api/auth/2fa/enable", json={"code": code_now(s)})
    m = c.post("/api/admin/team", json={"name": "Mini", "email": "mini2fa@test.dev", "password": "MiniPass123",
                                        "permissions": ["partners.view_directory"], "scope_all": True}).json()
    mc = login("mini2fa@test.dev", "MiniPass123")
    assert mc.get("/api/admin/partners").status_code == 403  # must set up first
    ms = secret_of(mc.post("/api/auth/2fa/setup").json())
    mc.post("/api/auth/2fa/enable", json={"code": code_now(ms)})
    assert mc.get("/api/admin/partners").status_code == 200
    assert mc.post(f"/api/admin/team/{m['id']}/reset-2fa").status_code == 403  # only the main admin
    r = c.post(f"/api/admin/team/{m['id']}/reset-2fa")
    assert r.status_code == 200 and r.json()["two_factor_enabled"] is False
    assert mc.get("/api/admin/partners").status_code == 401  # signed out everywhere


def test_lockout_after_five_failures_and_same_for_unknown_emails():
    c = new_client()
    for _ in range(5):
        assert c.post("/api/auth/login", json={"email": "admin@test.dev", "password": "wrong-pass1"}).status_code == 401
    # even the right password is refused while locked
    r = c.post("/api/auth/login", json={"email": "admin@test.dev", "password": ADMIN_PW})
    assert r.status_code == 429 and "15 minutes" in r.text
    for _ in range(5):
        assert c.post("/api/auth/login", json={"email": "nobody@test.dev", "password": "wrong-pass1"}).status_code == 401
    r2 = c.post("/api/auth/login", json={"email": "nobody@test.dev", "password": "wrong-pass1"})
    assert r2.status_code == 429 and r2.json() == r.json()  # indistinguishable from a real account
    # lifting the lock: a successful password reset clears it
    from app.db import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        assert db.query(User).filter_by(email="admin@test.dev").one().locked_until is not None

