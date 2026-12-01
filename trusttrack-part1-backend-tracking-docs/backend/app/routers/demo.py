"""Synthetic Unstop sandbox (development / demo only). Lets the full referral -> conversion
flow be exercised before Unstop installs the tracker. Disabled when ENABLE_DEMO is false."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from ..config import get_settings

router = APIRouter(prefix="/demo", tags=["demo"], include_in_schema=False)
SITE = Path(__file__).resolve().parent.parent / "demo_site"
PAGES = {"": "index.html", "signup": "signup.html", "event": "event.html", "competition": "competition.html",
         "apply": "apply.html", "pay": "pay.html", "pixel-test": "pixel-test.html", "success": "success.html"}


@router.get("/{page:path}")
def demo_page(page: str):
    s = get_settings()
    if not s.enable_demo:
        raise HTTPException(404, "Not found")
    name = PAGES.get(page.strip("/"))
    if not name:
        raise HTTPException(404, "Not found")
    shell = (SITE / "_layout.html").read_text()
    body = (SITE / name).read_text()
    html = shell.replace("{{BODY}}", body).replace("{{TRACKER_URL}}", s.public_tracker_url) \
        .replace("{{FRONTEND_URL}}", s.frontend_url)
    return HTMLResponse(html, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})
