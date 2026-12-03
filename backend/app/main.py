from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import get_settings
from .db import SessionLocal
from .routers import admin_campaigns, admin_core, admin_ops, admin_partners, admin_team, auth, demo, portal, tracking

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("trusttrack")
settings = get_settings()

app = FastAPI(title="Unstop TrustTrack API", version="1.0.0",
              docs_url=None if settings.is_production else "/docs", redoc_url=None,
              openapi_url=None if settings.is_production else "/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["content-type", "x-tt-csrf", "authorization"],
)

_metrics = {"requests": 0, "errors": 0, "started": time.time()}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    _metrics["requests"] += 1
    t = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        _metrics["errors"] += 1
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if response.status_code >= 500:
        _metrics["errors"] += 1
    _log_impersonated_action(request, response.status_code)
    dur = (time.perf_counter() - t) * 1000
    if dur > 1500:
        log.warning("slow request %s %s %.0fms", request.method, request.url.path, dur)
    return response


def _log_impersonated_action(request: Request, status: int) -> None:
    """Every state-changing request made while impersonating is recorded as an ADMIN action
    (actor = the administrator), never as an action by the partner."""
    sess = getattr(request.state, "impersonation", None)
    if not sess or request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    from .models import AdminAuditLog, ImpersonationSession
    try:
        with SessionLocal() as db:
            admin = request.state.impersonator
            db.add(AdminAuditLog(actor_user_id=admin.id, actor_label=admin.public_id or admin.email,
                                 action="impersonation.action", entity_type="partner", entity_id=str(sess.target_partner_id),
                                 details={"session": sess.session_code, "mode": sess.mode, "method": request.method,
                                          "path": request.url.path, "status": status,
                                          "outcome": "allowed" if status < 400 else "blocked"}))
            if status < 400:
                db.query(ImpersonationSession).filter_by(id=sess.id).update(
                    {ImpersonationSession.action_count: ImpersonationSession.action_count + 1})
            db.commit()
    except Exception:  # pragma: no cover
        log.exception("failed to log impersonated action")


for r in (auth.router, admin_partners.router, admin_partners.imp_router, admin_team.router, admin_core.router, admin_campaigns.router, admin_campaigns.event_router, admin_ops.router,
          portal.router, portal.agency, tracking.router, demo.router):
    app.include_router(r)


@app.get("/health")
def health():
    """Liveness + DB readiness + tracker availability. Used by Render health checks."""
    out = {"status": "ok", "environment": settings.environment, "tracker_version": settings.tracker_version,
           "uptime_s": int(time.time() - _metrics["started"]), "requests": _metrics["requests"],
           "errors": _metrics["errors"]}
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            last = db.execute(text("SELECT max(received_at) FROM pixel_events")).scalar()
            out["last_pixel_event"] = last.isoformat() if last else None
        out["database"] = "ok"
    except Exception as e:  # pragma: no cover
        out.update(status="degraded", database=f"error: {type(e).__name__}")
    try:
        tracking.tracker_source()
        out["tracker_script"] = "ok"
    except FileNotFoundError:
        out.update(status="degraded", tracker_script="missing")
    return JSONResponse(out, status_code=200 if out["status"] == "ok" else 503)


@app.get("/")
def root():
    return {"service": "Unstop TrustTrack", "health": "/health"}
