"""Finish an invitation the way the invited person would, for the browser suite.

`POST /users` (the admin "invite" action) creates the account with a random
password nobody sees and mails a setup link. A test login ends in
@stockai.demo, which the email transport refuses, so the link never arrives.
This stands in for the person clicking it: it sets a password and marks the
mailbox verified — exactly what the link's page does — and prints the password
to the calling suite only.

  activate_user.py <tenant_id> <user_id>   ->  {"password": "..."}

Same safety rule as `tests/lib/e2e_db.py`: anything that is not a localhost
database is refused.
"""
import json
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

URL = os.environ.get("DATABASE_URL") or ""
if urlparse(URL).hostname not in ("localhost", "127.0.0.1"):
    sys.exit(f"refusing to run against a non-local database: {urlparse(URL).hostname}")
os.environ.setdefault("SECRET_KEY", "e2e-db-helper-placeholder-not-used-for-tokens")
os.environ.setdefault("FRONTEND_URL", "http://localhost:5000")


def main(tenant_id: str, user_id: str) -> dict:
    from backend.db.connection import init_pool
    init_pool(URL)
    from backend.users import service as user_svc

    user = user_svc.get_user(tenant_id, user_id)
    if not user:
        sys.exit("no such user in that tenant")
    assert user["email"].endswith("@stockai.demo"), "test logins must be undeliverable"
    password = secrets.token_urlsafe(24)
    user_svc.update_password(tenant_id, user_id, password)
    user_svc.mark_verified(tenant_id, user_id)
    return {"password": password}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2])))
