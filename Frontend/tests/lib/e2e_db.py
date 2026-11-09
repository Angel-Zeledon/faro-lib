"""Database side of the browser suites that start from an empty company.

Two jobs, both talking to the LOCAL test database only:

  make-tenant <company> <email>   mint a verified admin on a fresh tenant and
                                  print {"tenant_id", "email", "password"} as
                                  JSON. The password is random and is returned
                                  to the calling suite only, never logged.
  select <tenant_id> <sql>        run ONE read-only statement with the tenant id
                                  bound as %(t)s and print the rows as JSON.

The target is DATABASE_URL (default: the local stockai_demo_check database).
Anything that is not localhost / 127.0.0.1 is refused, so a stray environment
variable can never point a suite at a real installation.
"""
import json
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

DEFAULT_URL = "postgresql://postgres:postgres@localhost:5545/stockai_demo_check?sslmode=disable"
URL = os.environ.get("DATABASE_URL") or DEFAULT_URL
if urlparse(URL).hostname not in ("localhost", "127.0.0.1"):
    sys.exit(f"refusing to run against a non-local database: {urlparse(URL).hostname}")
os.environ["DATABASE_URL"] = URL
# Importing backend settings insists on these two. This script never signs a
# token or builds a link, so placeholders are enough and the running API keeps
# its own real values.
os.environ.setdefault("SECRET_KEY", "e2e-db-helper-placeholder-not-used-for-tokens")
os.environ.setdefault("FRONTEND_URL", "http://localhost:5000")


def make_tenant(name: str, email: str) -> dict:
    assert email.endswith("@stockai.demo"), "test logins must be undeliverable"
    from backend.db.connection import execute, init_pool
    init_pool(URL)
    from backend.tenants.service import create_tenant
    from backend.users import service as user_svc
    from backend.users.terms import TERMS_VERSION

    tenant = create_tenant(name)
    # Corporate lifts the commercial ceilings; the flow under test is not about plans.
    execute("UPDATE tenants SET tier = 'corporate', tier_source = 'manual' WHERE id = %s",
            (tenant["id"],))
    password = secrets.token_urlsafe(24)
    user = user_svc.create_user(tenant_id=tenant["id"], email=email, password=password,
                                role="admin", full_name="E2E From Zero",
                                terms_version=TERMS_VERSION)
    execute("UPDATE users SET email_verified = TRUE WHERE id = %s", (user["id"],))
    return {"tenant_id": tenant["id"], "email": email, "password": password}


def select(tenant_id: str, sql: str) -> list:
    if not re.match(r"^\s*select\b", sql, re.I) or ";" in sql.strip().rstrip(";"):
        sys.exit("only a single SELECT is allowed")
    import psycopg2
    import psycopg2.extras
    conn = psycopg2.connect(URL, cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        conn.set_session(readonly=True, autocommit=True)
        with conn.cursor() as cur:
            cur.execute(sql, {"t": tenant_id})
            return cur.fetchall()
    finally:
        conn.close()


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "make-tenant":
        out = make_tenant(sys.argv[2], sys.argv[3])
    elif cmd == "select":
        out = select(sys.argv[2], sys.argv[3])
    else:
        sys.exit(f"unknown command {cmd}")
    print(json.dumps(out, default=str))
