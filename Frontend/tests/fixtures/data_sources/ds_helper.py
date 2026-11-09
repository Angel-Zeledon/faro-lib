"""Setup and teardown for `tests/data_sources.mjs` that the screens cannot do.

Everything a USER does in that suite goes through the browser. This helper only
builds the world around it, on the LOCAL database server only:

  make-viewer <tenant_id> <email>   a verified viewer on the suite's own tenant
                                    (prints {"email", "password"}). The suite
                                    is about data sources, not about inviting
                                    people, and an invite mails a setup link.
  erp-create <db>                   the "customer database": CREATE DATABASE
                                    <db> and its tables (sales + stock), with
                                    the exact rows the suite counts on.
  erp-exec <db> <sql>               change the customer's data between syncs.
  erp-rows <db> <sql>               read it back (JSON).
  erp-drop <db>                     DROP DATABASE <db>.
  erase-tenant <tenant_id>          whole-tenant erasure at the end of a run.

A database name must start with `e2e_erp_`, so this can never touch another
session's database (`erp_cliente` belongs to someone else). Any host that is
not localhost / 127.0.0.1 is refused.
"""
import json
import os
import re
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

URL = os.environ.get("DATABASE_URL") or "postgresql://postgres:postgres@localhost:5545/forecasting"
_u = urlparse(URL)
if _u.hostname not in ("localhost", "127.0.0.1"):
    sys.exit(f"refusing to run against a non-local database: {_u.hostname}")
os.environ["DATABASE_URL"] = URL
os.environ.setdefault("SECRET_KEY", "e2e-db-helper-placeholder-not-used-for-tokens")
os.environ.setdefault("FRONTEND_URL", "http://localhost:5000")

SKUS = ("00123", "A-7", "B-15")
FIRST_DAY = date(2026, 9, 1)
LAST_DAY = date(2026, 10, 31)


def qty(day: date, sku_index: int) -> int:
    """Deterministic quantities; the suite recomputes nothing, it only counts."""
    return (day - FIRST_DAY).days % 7 + 2 + sku_index * 3


def _erp_conn(db: str, autocommit: bool = True):
    import psycopg2
    if not re.fullmatch(r"e2e_erp_[a-z0-9_]{4,40}", db):
        sys.exit(f"refusing database name {db!r}: it must start with e2e_erp_")
    conn = psycopg2.connect(host=_u.hostname, port=_u.port or 5432, user=_u.username,
                            password=_u.password, dbname=db)
    conn.autocommit = autocommit
    return conn


def _server_conn():
    import psycopg2
    conn = psycopg2.connect(host=_u.hostname, port=_u.port or 5432, user=_u.username,
                            password=_u.password, dbname="postgres")
    conn.autocommit = True
    return conn


def erp_create(db: str) -> dict:
    if not re.fullmatch(r"e2e_erp_[a-z0-9_]{4,40}", db):
        sys.exit("bad name")
    srv = _server_conn()
    with srv.cursor() as cur:
        cur.execute(f'CREATE DATABASE "{db}"')
    srv.close()
    conn = _erp_conn(db)
    rows = []
    d = FIRST_DAY
    while d <= LAST_DAY:
        for i, s in enumerate(SKUS):
            rows.append((d.isoformat(), s, qty(d, i)))
        d += timedelta(days=1)
    with conn.cursor() as cur:
        cur.execute("CREATE TABLE ventas (fecha DATE NOT NULL, sku TEXT NOT NULL, cantidad NUMERIC NOT NULL)")
        cur.executemany("INSERT INTO ventas (fecha, sku, cantidad) VALUES (%s,%s,%s)", rows)
        cur.execute("CREATE TABLE existencias (sku TEXT PRIMARY KEY, existencia NUMERIC NOT NULL, bodega TEXT NOT NULL)")
        cur.executemany("INSERT INTO existencias VALUES (%s,%s,%s)",
                        [("00123", 40, "principal"), ("A-7", 12, "principal"), ("B-15", 0, "principal")])
    conn.close()
    return {"db": db, "sales_rows": len(rows)}


def erp_exec(db: str, sql: str) -> dict:
    conn = _erp_conn(db)
    with conn.cursor() as cur:
        cur.execute(sql)
        n = cur.rowcount
    conn.close()
    return {"rowcount": n}


def erp_rows(db: str, sql: str) -> list:
    import psycopg2.extras
    conn = _erp_conn(db)
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql)
        out = cur.fetchall()
    conn.close()
    return out


def erp_drop(db: str) -> dict:
    if not re.fullmatch(r"e2e_erp_[a-z0-9_]{4,40}", db):
        sys.exit("bad name")
    srv = _server_conn()
    with srv.cursor() as cur:
        cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()", (db,))
        cur.execute(f'DROP DATABASE IF EXISTS "{db}"')
    srv.close()
    return {"dropped": db}


def make_viewer(tenant_id: str, email: str) -> dict:
    assert email.endswith("@stockai.demo"), "test logins must be undeliverable"
    from backend.db.connection import execute, init_pool
    init_pool(URL)
    from backend.users import service as user_svc
    from backend.users.terms import TERMS_VERSION
    password = secrets.token_urlsafe(24)
    user = user_svc.create_user(tenant_id=tenant_id, email=email, password=password,
                                role="viewer", full_name="E2E Viewer",
                                terms_version=TERMS_VERSION)
    execute("UPDATE users SET email_verified = TRUE WHERE id = %s", (user["id"],))
    return {"email": email, "password": password}


def erase_tenant(tenant_id: str) -> dict:
    from backend.db.connection import init_pool
    init_pool(URL)
    from backend.tenants.data_export import delete_tenant
    delete_tenant(tenant_id)
    return {"erased": tenant_id}


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    fn = {"erp-create": erp_create, "erp-exec": erp_exec, "erp-rows": erp_rows,
          "erp-drop": erp_drop, "make-viewer": make_viewer,
          "erase-tenant": erase_tenant}.get(cmd)
    if not fn:
        sys.exit(f"unknown command {cmd}")
    print(json.dumps(fn(*args), default=str))
