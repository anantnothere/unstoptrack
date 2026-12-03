"""Centralised configuration. Every deploy-specific value comes from the environment."""
from __future__ import annotations

import os
from functools import lru_cache
from urllib.parse import urlparse


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


class Settings:
    def __init__(self) -> None:
        self.environment = os.getenv("ENVIRONMENT", "development")
        self.is_production = self.environment == "production"
        self.database_url = os.getenv(
            "DATABASE_URL", "postgresql+psycopg://trusttrack:trusttrack@localhost:5432/trusttrack"
        )
        # Render/Heroku style URLs -> psycopg3 driver
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgres://"):]
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgresql://"):]

        self.secret_key = os.getenv("SECRET_KEY", "")
        self.click_id_secret = os.getenv("CLICK_ID_SECRET", "")
        self.ip_hash_salt = os.getenv("IP_HASH_SALT", "")
        if self.is_production:
            for k in ("SECRET_KEY", "CLICK_ID_SECRET", "IP_HASH_SALT"):
                if not os.getenv(k) or len(os.getenv(k, "")) < 32:
                    raise RuntimeError(f"{k} must be set (>=32 chars) in production")
        # Development fallbacks only (never used in production, see check above)
        self.secret_key = self.secret_key or "dev-only-secret-key-change-me-0123456789abcdef"
        self.click_id_secret = self.click_id_secret or "dev-only-click-secret-change-me-0123456789"
        self.ip_hash_salt = self.ip_hash_salt or "dev-only-ip-salt"

        self.session_hours = int(os.getenv("SESSION_HOURS", "12"))
        self.cookie_secure = _bool("COOKIE_SECURE", self.is_production)
        self.cookie_samesite = os.getenv("COOKIE_SAMESITE", "lax")
        # Admin accounts must use two-step sign-in (authenticator app). On by default in production.
        self.require_admin_2fa = _bool("REQUIRE_ADMIN_2FA", self.is_production)
        self.cookie_domain = os.getenv("COOKIE_DOMAIN") or None

        # Public URLs (no trailing slash)
        # On Render, RENDER_EXTERNAL_URL (e.g. https://trusttrack-api.onrender.com) is provided automatically
        self.public_api_url = (os.getenv("PUBLIC_API_URL") or os.getenv("RENDER_EXTERNAL_URL")
                               or "http://localhost:8000").rstrip("/")
        self.public_redirect_url = os.getenv("PUBLIC_REDIRECT_URL", self.public_api_url).rstrip("/")
        self.public_tracker_url = os.getenv("PUBLIC_TRACKER_URL", self.public_api_url).rstrip("/")
        self.frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        self.cors_origins = _list("CORS_ORIGINS", self.frontend_url)

        # Destination hosts a campaign may redirect to (prevents open redirects)
        default_hosts = "unstop.com,www.unstop.com"
        if not self.is_production:
            default_hosts += f",localhost,127.0.0.1,{urlparse(self.public_api_url).hostname}"
        self.allowed_destination_hosts = {h.lower() for h in _list("ALLOWED_DESTINATION_HOSTS", default_hosts)}

        # Demo mode: synthetic Unstop site + demo credentials. Forced off in production
        # unless explicitly enabled AND ALLOW_DEMO_IN_PRODUCTION=true.
        demo = _bool("ENABLE_DEMO", not self.is_production)
        if self.is_production and not _bool("ALLOW_DEMO_IN_PRODUCTION", False):
            demo = False
        self.enable_demo = demo

        # Rate limits (per instance, per client IP)
        self.rl_redirect_per_min = int(os.getenv("RL_REDIRECT_PER_MIN", "120"))
        self.rl_pixel_per_min = int(os.getenv("RL_PIXEL_PER_MIN", "240"))
        self.rl_auth_per_min = int(os.getenv("RL_AUTH_PER_MIN", "20"))
        self.trust_proxy_headers = _bool("TRUST_PROXY_HEADERS", True)

        # SMTP (optional). Without it, reset links are logged (and returned in demo mode).
        self.smtp_host = os.getenv("SMTP_HOST")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER")
        self.smtp_password = os.getenv("SMTP_PASSWORD")
        self.smtp_from = os.getenv("SMTP_FROM", "no-reply@trusttrack.local")

        self.tracker_version = "1.0.0"


@lru_cache
def get_settings() -> Settings:
    return Settings()
