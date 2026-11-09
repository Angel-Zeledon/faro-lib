"""Database side of `tests/purchase_orders.mjs` that `lib/e2e_db.py` does not cover.

Four jobs, all against the LOCAL test database of ONE tenant the suite minted:

  make-user <tenant_id> <email> <role>     a verified user of that tenant (role
                                           analyst / viewer); prints
                                           {"id", "email", "password"}. The app's
                                           own invite mails a set-up link and
                                           never returns a password, and the
                                           login is undeliverable (@stockai.demo).
  mark-sent <tenant_id> <po_log_id>        stamp the order as sent, through the
                                           product's own `mark_po_sent`. Locally a
                                           send cannot reach a supplier without
                                           mailing a real address (the instance
                                           SMTP is a live account), so the suite's
                                           suppliers are @stockai.demo — refused by
                                           the transport — and the "it was
                                           delivered" state is set here instead.
  supplier-link <tenant_id> <po_log_id> <supplier>
                                           re-issue the supplier's confirmation
                                           link through the product's
                                           `issue_link` (exactly what a re-send
                                           does: the token rotates) and print the
                                           raw token, which otherwise exists only
                                           inside the e-mail.
  erase <tenant_id>                        whole-tenant erasure at the end of a run.

Anything that is not localhost / 127.0.0.1 is refused, like lib/e2e_db.py.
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
os.environ.setdefault("SECRET_KEY", "e2e-po-helper-placeholder-not-used-for-tokens")
os.environ.setdefault("FRONTEND_URL", "http://localhost:5000")


def _init():
    from backend.db.connection import init_pool
    init_pool(URL)


def _tenant_exists(tenant_id: str) -> None:
    from backend.db.connection import query_one
    if not query_one("SELECT id FROM tenants WHERE id = %s", (tenant_id,)):
        sys.exit(f"no such tenant {tenant_id}")


def make_user(tenant_id: str, email: str, role: str) -> dict:
    assert email.endswith("@stockai.demo"), "test logins must be undeliverable"
    assert role in ("analyst", "viewer"), role
    from backend.db.connection import execute
    from backend.users import service as user_svc
    from backend.users.terms import TERMS_VERSION
    _tenant_exists(tenant_id)
    password = secrets.token_urlsafe(24)
    user = user_svc.create_user(tenant_id=tenant_id, email=email, password=password,
                                role=role, full_name=f"E2E {role.title()}",
                                terms_version=TERMS_VERSION)
    execute("UPDATE users SET email_verified = TRUE WHERE id = %s", (user["id"],))
    return {"id": user["id"], "email": email, "password": password}


def mark_sent(tenant_id: str, po_log_id: str) -> dict:
    from backend.inventory import reception_service as rec_svc
    _tenant_exists(tenant_id)
    rec_svc.mark_po_sent(tenant_id, po_log_id)
    return {"ok": True}


def supplier_link(tenant_id: str, po_log_id: str, supplier: str) -> dict:
    from backend.db.connection import query_one
    from backend.inventory import po_confirmation_service as confirm_svc
    from backend.inventory import reception_service as rec_svc
    _tenant_exists(tenant_id)
    po = rec_svc.get_po(tenant_id, po_log_id)
    if not po:
        sys.exit("no such order in that tenant")
    # Only ever a RE-issue: the request must already exist (the app's send made
    # it), and it keeps the buyer who made it.
    existing = query_one(
        "SELECT created_by FROM po_confirmation_requests "
        "WHERE tenant_id = %s AND po_log_id = %s AND supplier = %s",
        (tenant_id, po_log_id, supplier))
    if not existing:
        sys.exit("the app never issued a link for that order and supplier")
    token, req = confirm_svc.issue_link(tenant_id, po, supplier, existing["created_by"], "es")
    return {"token": token, "request_id": str(req["id"])}


def erase(tenant_id: str) -> dict:
    from backend.tenants.data_export import delete_tenant
    delete_tenant(tenant_id)
    return {"erased": tenant_id}


if __name__ == "__main__":
    _init()
    cmd, args = sys.argv[1], sys.argv[2:]
    fn = {"make-user": make_user, "mark-sent": mark_sent,
          "supplier-link": supplier_link, "erase": erase}.get(cmd)
    if fn is None:
        sys.exit(f"unknown command {cmd}")
    print(json.dumps(fn(*args), default=str))
