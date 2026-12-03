"""Public tracking surface: referral redirect, conversion pixel, tracker script."""
from __future__ import annotations

import base64
import hashlib
import html
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..security import client_ip, rate_limiter
from ..services import postback as pb
from ..services.tracking import EventContext, handle_pixel, handle_redirect, process_event

router = APIRouter(tags=["tracking"])

GIF = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
NO_STORE = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache",
            "Expires": "0", "Referrer-Policy": "no-referrer"}


def _tracker_path() -> Path:
    import os
    env = os.getenv("TRACKER_JS_PATH")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "tracking" / "trusttrack.js"
        if cand.exists():
            return cand
    raise FileNotFoundError("tracking/trusttrack.js not found; set TRACKER_JS_PATH")


@lru_cache
def tracker_source() -> tuple[bytes, str]:
    data = _tracker_path().read_bytes()
    return data, hashlib.sha256(data).hexdigest()


def _error_page(title: str, msg: str, status: int) -> HTMLResponse:
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#F4F6F8;color:#202B3C;display:grid;place-items:center;min-height:100vh}}
.c{{background:#fff;border:1px solid #E5E9EF;border-radius:12px;padding:32px;max-width:420px;margin:16px;text-align:center}}
h1{{color:#174A80;font-size:20px;margin:0 0 8px}}p{{color:#5b6677;font-size:14px;line-height:1.5}}.b{{display:inline-block;width:10px;height:10px;border-radius:50%;background:#FFB900;margin-right:6px}}</style></head>
<body><div class="c"><div style="font-weight:600;color:#174A80;margin-bottom:16px"><span class="b"></span>TrustTrack</div>
<h1>{html.escape(title)}</h1><p>{html.escape(msg)}</p></div></body></html>"""
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


@router.get("/r/{code}", include_in_schema=True)
def referral_redirect(code: str, request: Request, db: Session = Depends(get_db)):
    res = handle_redirect(db, code, request)
    if res.location is None:
        if res.status == "invalid_code":
            return _error_page("Link not found", "This referral link is invalid or has been disabled.", 404)
        return _error_page("Campaign unavailable", "This campaign is not available right now.", 410)
    return RedirectResponse(res.location, status_code=302, headers={**NO_STORE, "X-Robots-Tag": "noindex"})


@router.get("/pixel.gif")
def pixel(request: Request, db: Session = Depends(get_db)):
    """Always returns a valid 1x1 GIF so a page never shows a broken image, whatever the outcome."""
    params = dict(request.query_params)
    try:
        handle_pixel(db, params, request)
    except Exception:  # never break the host page
        import logging
        logging.getLogger("trusttrack.pixel").exception("pixel processing failed")
        db.rollback()
    return Response(GIF, media_type="image/gif", headers=NO_STORE)


@router.get("/pixel.json")
def pixel_json(request: Request, db: Session = Depends(get_db)):
    """Same processing as pixel.gif, returning the outcome. Used by the tracker's debug mode
    and the installation tester. Contains no partner/campaign identifiers."""
    params = dict(request.query_params)
    res = handle_pixel(db, params, request)
    return JSONResponse({"status": res.status, "detail": res.detail, "conversion": res.conversion_code is not None},
                        headers={**NO_STORE, "Access-Control-Allow-Origin": "*"})


POSTBACK_FIELDS = ("click_id", "event", "dedupe_key", "value", "user_ip", "user_agent", "test")


@router.api_route("/postback", methods=["GET", "POST"])
async def postback(request: Request, db: Session = Depends(get_db)):
    """Server-to-server conversion postback (called by Unstop's backend, not a browser).

    Auth: header `X-TrustTrack-Key: ttpk_...` (or `Authorization: Bearer ttpk_...`, or `key=` for GET).
    Fields (JSON body, form body or query string): click_id, event, dedupe_key, optional value,
    user_ip, user_agent, test.
    Every processed request returns HTTP 200 with {"status", ...}; only auth/format problems use 4xx,
    so callers should retry only on network errors or 5xx.
    """
    params: dict = dict(request.query_params)
    if request.method == "POST":
        ctype = request.headers.get("content-type", "")
        try:
            if "application/json" in ctype:
                body = await request.json()
                if not isinstance(body, dict):
                    return JSONResponse({"status": "bad_request", "detail": "JSON body must be an object"}, status_code=400)
                params.update(body)
            else:
                params.update(dict(await request.form()))
        except Exception:
            return JSONResponse({"status": "bad_request", "detail": "Could not parse request body"}, status_code=400)
    params = {k: ("" if v is None else str(v)) for k, v in params.items() if k in POSTBACK_FIELDS or k == "key"}

    auth = request.headers.get("authorization", "")
    raw_key = (request.headers.get("x-trusttrack-key") or (auth[7:].strip() if auth.lower().startswith("bearer ") else None)
               or params.pop("key", None))
    params.pop("key", None)
    key = pb.authenticate(db, raw_key)
    if not key:
        return JSONResponse({"status": "unauthorized", "detail": "Missing, invalid or revoked postback key"}, status_code=401)
    if not rate_limiter.allow(f"postback:{key.id}", 6000):
        return JSONResponse({"status": "rate_limited", "detail": "Too many requests"}, status_code=429)

    event = params.get("event", "").strip()
    dedupe = params.get("dedupe_key", "").strip()
    is_test = params.get("test") in {"1", "true", "True"}
    if not is_test and not dedupe:
        return JSONResponse({"status": "missing_dedupe_key",
                             "detail": "dedupe_key (your own record ID for this action) is required"}, status_code=400)
    fields = {"event": event, "click_id": params.get("click_id", "").strip(), "value": params.get("value", ""),
              "test": "1" if is_test else "", "event_id": pb.event_id_for(event, dedupe) if dedupe else ""}
    ctx = EventContext("postback", pb.clean_ip(params.get("user_ip")), (params.get("user_agent") or "")[:600] or None)
    pb.mark_used(db, key)
    db.commit()
    res = process_event(db, fields, ctx)
    return JSONResponse({"status": res.status, "detail": res.detail, "conversion": res.conversion_code,
                         "event_id": fields["event_id"] or None})


def _script_response(max_age: int) -> Response:
    data, sha = tracker_source()
    return Response(data, media_type="application/javascript; charset=utf-8",
                    headers={"Cache-Control": f"public, max-age={max_age}", "ETag": f'"{sha[:16]}"',
                             "Access-Control-Allow-Origin": "*", "X-TrustTrack-Version": get_settings().tracker_version,
                             "X-Content-Type-Options": "nosniff"})


@router.get("/trusttrack.js")
def tracker_latest():
    return _script_response(300)


@router.get("/v1/trusttrack.js")
def tracker_v1():
    # v1 = stable major version; non-breaking updates ship here with a 1h cache
    return _script_response(3600)
