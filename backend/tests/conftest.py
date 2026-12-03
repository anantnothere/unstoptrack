"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL, default trusttrack_test)."""
import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://trusttrack:trusttrack@localhost:5432/trusttrack_test")
os.environ.setdefault("ENABLE_DEMO", "true")
os.environ.setdefault("PUBLIC_API_URL", "http://testserver")
os.environ.setdefault("RL_REDIRECT_PER_MIN", "100000")
os.environ.setdefault("RL_PIXEL_PER_MIN", "100000")
os.environ.setdefault("RL_AUTH_PER_MIN", "100000")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import Base, SessionLocal, get_engine
from app.main import app
from app.models import User
from app.security import hash_password, rate_limiter
from scripts.bootstrap import ensure_reference_data

UA_CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UA_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
ADMIN_PW = "Admin@12345"


@pytest.fixture(scope="session", autouse=True)
def schema():
    eng = get_engine()
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield


@pytest.fixture(autouse=True)
def clean_db():
    rate_limiter.reset()
    from app.services import mfa
    mfa.reset_memory()
    with SessionLocal() as db:
        tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
        db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        db.commit()
        ensure_reference_data(db)
        db.add(User(email="admin@test.dev", name="Admin", role="super_admin", status="active", public_id="ADMIN_001",
                    password_hash=hash_password(ADMIN_PW)))
        db.commit()
    from app.services import fraud_ml
    fraud_ml._cache.update(version=None, bundle=None)
    yield


class Client(TestClient):
    """TestClient that sends the CSRF header like the real frontend."""

    def request(self, method, url, **kw):
        headers = kw.pop("headers", None) or {}
        headers.setdefault("x-tt-csrf", "1")
        headers.setdefault("user-agent", UA_CHROME)
        return super().request(method, url, headers=headers, **kw)


def new_client() -> Client:
    return Client(app, follow_redirects=False)


def login(email: str, password: str) -> Client:
    c = new_client()
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def admin() -> Client:
    return login("admin@test.dev", ADMIN_PW)


def register_partner(slug: str, partner_type: str = "student_ambassador") -> dict:
    c = new_client()
    r = c.post("/api/auth/register", json={"account_type": "partner", "name": f"{slug.title()} Test",
                                           "email": f"{slug}@test.dev", "password": "Partner@123",
                                           "partner_type": partner_type})
    assert r.status_code == 201, r.text
    return r.json()


def partner_id(admin: Client, email: str) -> int:
    items = admin.get("/api/admin/partners", params={"q": email}).json()["items"]
    return items[0]["id"]


def approve(admin: Client, pid: int):
    r = admin.post(f"/api/admin/partners/{pid}/status", json={"action": "approve"})
    assert r.status_code == 200, r.text


def make_campaign(admin: Client, **over) -> dict:
    body = {
        "name": "Unstop Hackathon 2027", "destination_url": "http://testserver/demo/event", "status": "active",
        "visibility": "public", "attribution_window_days": 30,
        "rules": [{"event_type": "signup_completed", "commission_type": "fixed", "amount": 5, "is_active": True},
                  {"event_type": "event_registration_completed", "commission_type": "fixed", "amount": 15, "is_active": True},
                  {"event_type": "application_submitted", "commission_type": "fixed", "amount": 25, "is_active": True}],
    }
    body.update(over)
    r = admin.post("/api/admin/campaigns", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def visit(link_url: str, ip: str, ua: str = UA_CHROME, age_seconds: int = 120) -> str | None:
    """Simulates a visitor clicking a referral link; returns the Click ID (or None).
    `age_seconds` backdates the click to model the time a real person spends on the form
    before converting (otherwise every test conversion would look 'instant')."""
    c = new_client()
    path = link_url.replace("http://testserver", "")
    r = c.get(path, headers={"x-forwarded-for": ip, "user-agent": ua})
    if r.status_code != 302:
        return None
    loc = r.headers["location"]
    cid = loc.split("tt_click_id=")[1] if "tt_click_id=" in loc else None
    if cid and age_seconds:
        with SessionLocal() as db:
            db.execute(text("UPDATE click_events SET created_at = created_at - make_interval(secs => :s) WHERE click_id=:c"),
                       {"s": age_seconds, "c": cid})
            db.commit()
    return cid


def fire(event: str, click_id: str | None, event_id: str | None, ip: str = "203.0.113.9", ua: str = UA_CHROME, **extra):
    c = new_client()
    params = {"event": event, **extra}
    if click_id:
        params["click_id"] = click_id
    if event_id:
        params["event_id"] = event_id
    r = c.get("/pixel.json", params=params, headers={"x-forwarded-for": ip, "user-agent": ua})
    assert r.status_code == 200
    return r.json()
