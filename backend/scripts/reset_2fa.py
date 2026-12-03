"""Emergency reset of two-step sign-in (and lockout) for one account, e.g. the Main Admin lost their phone
and their recovery codes. Run it in the server's shell (Render: service > Shell):

    python -m scripts.reset_2fa admin@example.com

The account then signs in with its password and sets up two-step sign-in again.
"""
from __future__ import annotations

import sys

from app.db import SessionLocal
from app.models import AdminAuditLog, User
from app.services import mfa


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    email = sys.argv[1].strip().lower()
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one_or_none()
        if not u:
            print(f"No account with email {email}")
            return 1
        mfa.reset(u)
        mfa.clear_failures(u)
        u.token_version += 1
        db.add(AdminAuditLog(actor_user_id=None, actor_label="server-shell", action="auth.2fa_reset_from_shell",
                             entity_type="user", entity_id=str(u.id)))
        db.commit()
    print(f"Two-step sign-in reset for {email}. They can now sign in with their password and set it up again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
