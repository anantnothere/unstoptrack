"""Idempotent, production-safe reference data: event types, tracker version, and the first
super admin (from ADMIN_EMAIL / ADMIN_PASSWORD env vars, only if no admin exists).

    python -m scripts.bootstrap
"""
from __future__ import annotations

import os
import sys

from app.config import get_settings
from app.db import SessionLocal
from app.models import ConversionEventType, TrackerVersion, User
from app.routers.tracking import tracker_source
from app.security import hash_password, password_policy_error
from app.services.snippets import DEFAULT_EVENTS


def ensure_reference_data(db) -> None:
    for key, name, desc, hint in DEFAULT_EVENTS:
        if not db.query(ConversionEventType).filter_by(key=key).first():
            db.add(ConversionEventType(key=key, name=name, description=desc, placement_hint=hint))
    version = get_settings().tracker_version
    tv = db.query(TrackerVersion).filter_by(version=version).one_or_none()
    try:
        sha = tracker_source()[1]
    except FileNotFoundError:
        sha = None
    if not tv:
        db.query(TrackerVersion).update({TrackerVersion.is_current: False})
        db.add(TrackerVersion(version=version, sha256=sha, is_current=True,
                              changelog="Initial release: click capture, first-party storage, event pixels, de-duplication."))
    else:
        tv.sha256 = sha
    db.commit()


def ensure_admin(db) -> None:
    email, pw = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if db.query(User).filter_by(role="super_admin").first() or not email or not pw:
        return
    if err := password_policy_error(pw):
        sys.exit(f"ADMIN_PASSWORD rejected: {err}")
    db.add(User(email=email.lower(), name=os.getenv("ADMIN_NAME", "Administrator"), role="super_admin",
                status="active", public_id="ADMIN_001", password_hash=hash_password(pw)))
    db.commit()
    print(f"Created super admin {email}")


if __name__ == "__main__":
    with SessionLocal() as db:
        ensure_reference_data(db)
        ensure_admin(db)
    print("bootstrap complete")
