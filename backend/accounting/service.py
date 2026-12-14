"""Accounting systems kept in step with StockAI (beta, read-only).

A connection reads two things from QuickBooks Online or Xero and writes NOTHING
back to it:

* **Inventory items** (quantity on hand and purchase cost) go into the stock
  through the inventory sync's push path (`commerce.stock_push`, shared with the
  online-store connectors): one push profile per connection, a dry run before it
  is enabled, and every snapshot meets the same safety brake as a stock file. A
  product the accounting system stops listing is never zeroed.
* **Suppliers** (QuickBooks vendors, Xero contacts marked as suppliers) are
  matched to StockAI's by name, case aside, and created only when no supplier of
  that name exists, active or not: never duplicated, never overwritten. A
  QuickBooks item's preferred vendor becomes its primary supplier only when the
  product has no supplier yet.

Guards, in the order a run meets them:

1. "Probar conexión" must pass (`accounting_test_required`), and the first
   import needs a preview (`accounting_preview_required`): what would change is
   shown before anything is written.
2. The plan's SKU ceiling is checked BEFORE anything is written: an import that
   would pass it is refused whole with the product's own limit error
   (`PLAN_LIMIT_REACHED`), never truncated.
3. An empty item list is never applied (`accounting_items_empty`).
4. A refused or revoked authorisation STOPS the connection; anything else
   retries next interval.
5. Credentials are Fernet-encrypted (`datasources.secrets`) and never leave the API.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets as pysecrets
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException

from backend.accounting import quickbooks, xero
from backend.accounting.oauth2 import REFRESH_MARGIN_S
from backend.activity.events import record_event
from backend.commerce import stock_push
from backend.db.connection import _json, execute, query, query_one
from backend.errors import AppError
from backend.sales_sync import service as sales_sync

log = logging.getLogger(__name__)

VENDORS = ("quickbooks", "xero")
MAX_CONNECTIONS_PER_TENANT = 3
LEASE_MINUTES = 30
OAUTH_TTL_MINUTES = 15
SAMPLE = 8
STATUS_ERROR, STATUS_BLOCKED = "error", "blocked"
WAITING = ("pending_oauth", "choose_company")
PUSHED_FIELDS = ("sku", "current_stock", "display_name", "unit_cost")

_BLOCKING = frozenset({
    "accounting_auth_failed", "accounting_token_refresh_failed", "accounting_scope_missing",
    "accounting_not_configured", "accounting_organisation_disconnected", "data_source_credentials_unreadable",
})

_SETTING_KEYS = {
    "quickbooks": ("quickbooks_client_id", "quickbooks_client_secret",
                   ("QUICKBOOKS_CLIENT_ID", "QUICKBOOKS_CLIENT_SECRET")),
    "xero": ("xero_client_id", "xero_client_secret", ("XERO_CLIENT_ID", "XERO_CLIENT_SECRET")),
}


def _bad(code: str, message: str, status: int = 400, **params: Any) -> AppError:
    return AppError(code, message, status_code=status, params=params or None)


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


# ── Which vendors this installation can offer ────────────────────────────────

def app_credentials(vendor: str, tenant_id: Optional[str] = None) -> tuple[str, str]:
    """(client id, client secret) of the installation's own app; ('', '') when
    the operator has not configured it."""
    from backend.service_config.resolver import effective
    keys = _SETTING_KEYS.get(vendor)
    if not keys:
        return "", ""
    cfg = effective(tenant_id)
    return str(getattr(cfg, keys[0]) or ""), str(getattr(cfg, keys[1]) or "")


def _sandbox(tenant_id: Optional[str]) -> bool:
    from backend.service_config.resolver import effective
    return bool(getattr(effective(tenant_id), "quickbooks_sandbox", False))


def _missing(vendor: str, tenant_id: Optional[str]) -> list[str]:
    cid, secret = app_credentials(vendor, tenant_id)
    return [n for n, val in zip(_SETTING_KEYS[vendor][2], (cid, secret)) if not val]


def vendors(tenant_id: str) -> list[dict]:
    """Every connector, whether this installation can offer it, and what is
    missing when it cannot (the screen says so before anybody clicks)."""
    return [{"vendor": v, "available": not _missing(v, tenant_id), "missing": _missing(v, tenant_id),
             "beta": True} for v in VENDORS]


def require_configured(vendor: str, tenant_id: str) -> tuple[str, str]:
    missing = _missing(vendor, tenant_id)
    if missing:
        raise _bad("accounting_not_configured", "This connector is not set up on this installation.", 409,
                   vendor=vendor, missing=", ".join(missing))
    return app_credentials(vendor, tenant_id)


# ── Rows ─────────────────────────────────────────────────────────────────────

def get(tenant_id: str, connection_id: str) -> dict:
    row = query_one("SELECT * FROM accounting_connections WHERE id = %s AND tenant_id = %s",
                    (connection_id, tenant_id))
    if not row:
        raise _bad("accounting_connection_not_found", "Accounting connection not found", 404)
    return dict(row)


def public(row: dict) -> dict:
    """The connection as the API shows it: no credentials, no one-time hashes."""
    hidden = {"credentials_enc", "oauth_state_hash", "oauth_binding_hash", "lease_until"}
    out = {k: _iso(v) for k, v in row.items() if k not in hidden}
    out["has_credentials"] = bool(row.get("credentials_enc"))
    out["running"] = bool(row.get("lease_until")) and query_one(
        "SELECT 1 AS x FROM accounting_connections WHERE id = %s AND lease_until > NOW()",
        (row["id"],)) is not None
    return out


def list_connections(tenant_id: str) -> list[dict]:
    rows = query("SELECT * FROM accounting_connections WHERE tenant_id = %s AND status <> 'pending_oauth' "
                 "ORDER BY created_at", (tenant_id,)) or []
    return [public(dict(r)) for r in rows]


def _creds(row: dict) -> dict:
    from backend.datasources import secrets
    raw = row.get("credentials_enc")
    if not raw:
        raise _bad("accounting_auth_failed", "This connection has no credentials.", 409)
    return json.loads(secrets.decrypt(raw))


def connector_for(row: dict):
    """The vendor client for a stored connection. A refresh runs under the stored
    credentials' lock and is written back before the next call uses it."""
    from backend.commerce.tokens import stored_refresh_guard
    vendor = row["vendor"]
    if vendor not in VENDORS:
        raise _bad("accounting_vendor_unknown", "Unknown accounting system.", 422, vendor=str(vendor)[:20])
    cid, secret = require_configured(vendor, row["tenant_id"])
    creds = _creds(row)
    guard = stored_refresh_guard("accounting_connections", row["id"], REFRESH_MARGIN_S)
    if vendor == "quickbooks":
        return quickbooks.QuickBooks(creds, client_id=cid, client_secret=secret,
                                     sandbox=_sandbox(row["tenant_id"]), guard=guard)
    return xero.Xero(creds, client_id=cid, client_secret=secret, guard=guard)


def _check_limits(tenant_id: str) -> None:
    n = query_one("SELECT COUNT(*) AS n FROM accounting_connections WHERE tenant_id = %s "
                  "AND status <> 'pending_oauth'", (tenant_id,))
    if n and n["n"] >= MAX_CONNECTIONS_PER_TENANT:
        raise _bad("accounting_too_many", "Too many accounting connections", 409, max=MAX_CONNECTIONS_PER_TENANT)


def _update_row(tenant_id: str, connection_id: str, updates: dict) -> dict:
    sets = ", ".join(f"{k} = %s" for k in updates)
    return dict(query_one(f"UPDATE accounting_connections SET {sets}, updated_at = NOW() "
                          "WHERE id = %s AND tenant_id = %s RETURNING *",
                          (*updates.values(), connection_id, tenant_id)))


def _clean_name(value: Any, default: str) -> str:
    return str(value or "").strip()[:100] or default


# ── Connecting (OAuth 2.0) ───────────────────────────────────────────────────

def _h(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def redirect_uri() -> str:
    from backend.config import settings
    return f"{settings.frontend_url.rstrip('/')}/api/v1/accounting/oauth/callback"


def oauth_start(tenant_id: str, user_id: str, vendor: str, body: dict) -> tuple[dict, str]:
    """Begin the vendor's authorisation. Returns (response, binding cookie value).
    The `state` is single-use and bound to this browser by the cookie, so a link
    started by somebody else cannot connect a company file into the wrong account."""
    if vendor not in VENDORS:
        raise _bad("accounting_vendor_unknown", "Unknown accounting system.", 422, vendor=str(vendor)[:20])
    cid, _ = require_configured(vendor, tenant_id)
    _check_limits(tenant_id)
    execute("DELETE FROM accounting_connections WHERE tenant_id = %s AND status = 'pending_oauth' "
            "AND (oauth_started_at < NOW() - make_interval(mins => %s) OR created_by = %s)",
            (tenant_id, OAUTH_TTL_MINUTES, user_id))
    state, binding = pysecrets.token_urlsafe(32), pysecrets.token_urlsafe(24)
    url = (quickbooks.authorize_url(cid, redirect_uri(), state) if vendor == "quickbooks"
           else xero.authorize_url(cid, redirect_uri(), state))
    row = query_one(
        """INSERT INTO accounting_connections (tenant_id, vendor, name, status, oauth_state_hash,
               oauth_binding_hash, oauth_started_at, created_by)
           VALUES (%s,%s,%s,'pending_oauth',%s,%s,NOW(),%s) RETURNING id""",
        (tenant_id, vendor, _clean_name(body.get("name"), "QuickBooks" if vendor == "quickbooks" else "Xero"),
         _h(state), _h(binding), user_id))
    return {"connection_id": row["id"], "authorize_url": url}, binding


def _attach(pending: dict, creds: dict, company_ref: str, company_name: Optional[str]) -> dict:
    """Give the pending connection its company. Authorising a company file that is
    already connected renews that connection's credentials instead of adding a
    second one."""
    from backend.datasources import secrets
    enc = secrets.encrypt(json.dumps(creds))
    same = query_one("SELECT * FROM accounting_connections WHERE tenant_id = %s AND vendor = %s "
                     "AND company_ref = %s AND id <> %s",
                     (pending["tenant_id"], pending["vendor"], company_ref, pending["id"]))
    if same:
        execute("DELETE FROM accounting_connections WHERE id = %s", (pending["id"],))
        return dict(query_one(
            "UPDATE accounting_connections SET credentials_enc = %s, "
            "status = CASE WHEN status = 'blocked' THEN 'ok' ELSE status END, "
            "next_run_at = CASE WHEN status = 'blocked' THEN NOW() ELSE next_run_at END, "
            "last_error_code = NULL, last_error_params = NULL, updated_at = NOW() "
            "WHERE id = %s RETURNING *", (enc, same["id"])))
    row = dict(query_one(
        "UPDATE accounting_connections SET credentials_enc = %s, company_ref = %s, company_name = %s, "
        "company_choices = NULL, status = 'untested', updated_at = NOW() WHERE id = %s RETURNING *",
        (enc, company_ref, (company_name or "")[:200] or None, pending["id"])))
    record_event(row["tenant_id"], row.get("created_by") or "system", "accounting.connected", resource=row["id"],
                 details={"connection_name": row["name"], "vendor": row["vendor"]})
    return row


def oauth_finish(state: str, binding: Optional[str], code: str, realm_id: Optional[str] = None) -> dict:
    """The vendor sent the person back with a code. Consumes the state (once),
    exchanges the code, stores the credentials. Returns the connection row; a Xero
    authorisation that reached several organisations waits in `choose_company`."""
    if not state or not binding or not code:
        raise _bad("accounting_oauth_state_invalid", "The authorisation could not be matched. Start again.", 409)
    pending = query_one(
        """UPDATE accounting_connections SET oauth_state_hash = NULL, oauth_binding_hash = NULL
            WHERE oauth_state_hash = %s AND oauth_binding_hash = %s AND status = 'pending_oauth'
              AND oauth_started_at > NOW() - make_interval(mins => %s) RETURNING *""",
        (_h(state), _h(binding), OAUTH_TTL_MINUTES))
    if not pending:
        raise _bad("accounting_oauth_state_invalid", "The authorisation could not be matched. Start again.", 409)
    pending = dict(pending)
    try:
        cid, secret = require_configured(pending["vendor"], pending["tenant_id"])
        if pending["vendor"] == "quickbooks":
            creds = quickbooks.exchange_code(cid, secret, code, redirect_uri(), realm_id or "")
            return _attach(pending, creds, creds["realm_id"], None)
        creds = xero.exchange_code(cid, secret, code, redirect_uri())
        orgs = xero.organisations(creds)
        if not orgs:
            raise _bad("accounting_no_organisation", "The authorisation reached no Xero organisation.", 409)
    except AppError:
        execute("DELETE FROM accounting_connections WHERE id = %s", (pending["id"],))
        raise
    if len(orgs) == 1:
        return _attach(pending, {**creds, "tenant_id": orgs[0]["id"]}, orgs[0]["id"], orgs[0]["name"])
    from backend.datasources import secrets
    return dict(query_one(
        "UPDATE accounting_connections SET credentials_enc = %s, status = 'choose_company', "
        "company_choices = %s, updated_at = NOW() WHERE id = %s RETURNING *",
        (secrets.encrypt(json.dumps(creds)), _json(orgs), pending["id"])))


def choose_company(tenant_id: str, connection_id: str, company_id: str) -> dict:
    """The person picks which of the authorised Xero organisations this is."""
    row = get(tenant_id, connection_id)
    if row["status"] != "choose_company":
        raise _bad("accounting_company_already_chosen", "This connection already has its company.", 409)
    choice = next((c for c in row.get("company_choices") or [] if c.get("id") == company_id), None)
    if not choice:
        raise _bad("accounting_company_unknown", "That organisation was not part of the authorisation.", 422)
    creds = {**_creds(row), "tenant_id": choice["id"]}
    return public(_attach(row, creds, choice["id"], choice.get("name")))


# ── Testing and previewing ───────────────────────────────────────────────────

def _require_company(row: dict) -> None:
    if row["status"] == "pending_oauth":
        raise _bad("accounting_oauth_pending", "Finish the authorisation first.", 409)
    if row["status"] == "choose_company":
        raise _bad("accounting_company_choice_required", "Choose which organisation to connect first.", 409)


def _require_tested(row: dict) -> None:
    _require_company(row)
    if not row.get("tested_at"):
        raise _bad("accounting_test_required", "Test the connection before importing.", 409)


def test(tenant_id: str, connection_id: str) -> dict:
    """"Probar conexión": the staged probe. A pass unlocks the preview and import;
    the company's name the vendor reports is kept for the screen."""
    row = get(tenant_id, connection_id)
    _require_company(row)
    try:
        result = connector_for(row).probe()
    except AppError as exc:
        result = {"ok": False, "failed_step": "auth", "facts": {},
                  "steps": [{"id": "auth", "status": "failed", "code": exc.code, "params": exc.params or {}}]}
    name = (result.get("facts") or {}).get("company_name")
    execute("UPDATE accounting_connections SET last_test = %s, tested_at = CASE WHEN %s THEN NOW() ELSE NULL END, "
            "company_name = COALESCE(%s, company_name), "
            "status = CASE WHEN %s AND status IN ('untested','blocked','error') THEN 'tested' ELSE status END, "
            "updated_at = NOW() WHERE id = %s",
            (_json(result), bool(result["ok"]), (str(name)[:200] if name else None), bool(result["ok"]),
             connection_id))
    return result


def _ceiling(tenant_id: str, adding: int) -> dict:
    """{max, current, adding, exceeds} for the plan's SKU ceiling (max None =
    no ceiling). The same count and limit `enforce_limit` uses."""
    from backend.config import settings
    from backend.entitlements.service import tenant_limits
    from backend.inventory.service import count_stock
    current = int(count_stock(tenant_id))
    if settings.testing_mode:
        return {"max": None, "current": current, "adding": adding, "exceeds": False}
    tenant = query_one("SELECT * FROM tenants WHERE id = %s", (tenant_id,)) or {"quota": {}}
    top = tenant_limits(tenant).get("max_skus")
    return {"max": top, "current": current, "adding": adding,
            "exceeds": top is not None and current + adding > top}


def _plan(tenant_id: str, items: list[dict], vendors_read: list[dict]) -> dict:
    """What an import would change, computed from StockAI's own rows; writes nothing."""
    from backend.inventory import supplier_service as sup
    from backend.inventory_sync.mapper import DEFAULT_WAREHOUSE
    wh, allow_new = stock_push.target_warehouse(tenant_id)
    ambiguous = wh is None and not allow_new
    here = {r["sku"]: r for r in query(
        "SELECT sku, current_stock, unit_cost FROM inventory_stock WHERE tenant_id = %s AND warehouse = %s",
        (tenant_id, wh or DEFAULT_WAREHOUSE)) or []}
    new, stock, cost = [], [], []
    for i in items:
        before = here.get(i["sku"])
        if before is None:
            new.append(i["sku"])
            continue
        if abs(float(before["current_stock"] or 0) - float(i["current_stock"])) > 1e-9:
            stock.append({"sku": i["sku"], "before": before["current_stock"], "after": i["current_stock"]})
        if "unit_cost" in i and (before["unit_cost"] is None
                                 or abs(float(before["unit_cost"]) - float(i["unit_cost"])) > 1e-9):
            cost.append({"sku": i["sku"], "before": before["unit_cost"], "after": i["unit_cost"]})
    create, matched, inactive, seen = [], 0, 0, set()
    for v in vendors_read:
        if v["name"].casefold() in seen:
            continue
        seen.add(v["name"].casefold())
        existing = sup.find_supplier_by_name_any_state(tenant_id, v["name"])
        if not existing:
            create.append(v["name"])
        elif existing.get("active") is False:
            inactive += 1
        else:
            matched += 1
    changed = {s["sku"] for s in stock} | {c["sku"] for c in cost}
    return {
        "warehouse": wh or (DEFAULT_WAREHOUSE if allow_new else None), "warehouse_ambiguous": ambiguous,
        "items": {"read": len(items), "new": len(new), "new_sample": new[:SAMPLE],
                  "stock_changes": len(stock), "stock_sample": stock[:SAMPLE],
                  "cost_changes": len(cost), "cost_sample": cost[:SAMPLE],
                  "unchanged": len(items) - len(new) - len(changed)},
        # `max_skus` counts distinct SKUs: a product already stocked in
        # another warehouse is a new row here but not a new SKU.
        "ceiling": _ceiling(tenant_id, len(set(new) - {
            r["sku"] for r in query("SELECT DISTINCT sku FROM inventory_stock WHERE tenant_id = %s",
                                    (tenant_id,)) or []})),
        "suppliers": {"read": len(vendors_read), "create": len(create), "create_sample": create[:SAMPLE],
                      "matched": matched, "matched_inactive": inactive},
    }


def preview(tenant_id: str, connection_id: str) -> dict:
    """What an import would bring and change, WITHOUT writing anything to the
    stock or the suppliers. Only marks the connection as previewed."""
    row = get(tenant_id, connection_id)
    _require_tested(row)
    conn = connector_for(row)
    items, item_report = conn.read_items()
    vendor_rows, vendor_report = conn.read_vendors()
    out = _plan(tenant_id, items, vendor_rows)
    out["items"]["report"] = item_report.to_dict()
    out["suppliers"]["report"] = vendor_report.to_dict()
    execute("UPDATE accounting_connections SET previewed_at = NOW(), updated_at = NOW() WHERE id = %s",
            (connection_id,))
    return out


# ── Importing ────────────────────────────────────────────────────────────────

def claim_due(limit: int = 5) -> list[dict]:
    return query(
        """UPDATE accounting_connections SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id IN (
                SELECT id FROM accounting_connections
                 WHERE enabled AND status NOT IN ('blocked','pending_oauth','choose_company')
                   AND next_run_at <= NOW() AND (lease_until IS NULL OR lease_until < NOW())
                 ORDER BY next_run_at LIMIT %s FOR UPDATE SKIP LOCKED)
        RETURNING *""", (LEASE_MINUTES, limit)) or []


def apply_now(tenant_id: str, connection_id: str) -> dict:
    """"Importar" (the first import) and "Sincronizar ahora". The first one needs
    a preview. Honours the lease so two runs never overlap. A run the SKU ceiling
    refuses raises the product's own 403 after recording its state."""
    row = get(tenant_id, connection_id)
    _require_tested(row)
    if not row.get("last_ok_at") and not row.get("previewed_at"):
        raise _bad("accounting_preview_required", "Look at the preview before the first import.", 409)
    leased = query(
        """UPDATE accounting_connections SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id = %s AND tenant_id = %s AND (lease_until IS NULL OR lease_until < NOW()) RETURNING *""",
        (LEASE_MINUTES, connection_id, tenant_id))
    if not leased:
        raise _bad("accounting_running", "This connection is already importing.", 409)
    return run(dict(leased[0]), raise_limit=True)


def _enforce_ceiling(tenant_id: str, items: list[dict], warehouse: Optional[str]) -> None:
    """Refuse the whole import when its new products would pass the plan's SKU
    ceiling: the same `PLAN_LIMIT_REACHED` a manual create gets, before anything
    is written. Never a silent truncation."""
    from backend.entitlements.service import enforce_limit
    from backend.inventory.service import count_stock
    # `max_skus` counts distinct SKUs: one already stocked in ANY warehouse
    # adds nothing, even when this import lands it in a new one.
    known = {r["sku"] for r in query("SELECT DISTINCT sku FROM inventory_stock WHERE tenant_id = %s",
                                     (tenant_id,)) or []}
    adding = len({i["sku"] for i in items} - known)
    if adding:
        enforce_limit(tenant_id, "max_skus", int(count_stock(tenant_id)), adding=adding)


def _apply_suppliers(tenant_id: str, vendor_rows: list[dict]) -> dict:
    from backend.inventory import supplier_service as sup
    out = {"created": 0, "matched": 0, "matched_inactive": 0}
    seen: set[str] = set()
    for v in vendor_rows:
        key = v["name"].casefold()
        if key in seen:
            continue
        seen.add(key)
        existing = sup.find_supplier_by_name_any_state(tenant_id, v["name"])
        if existing:
            out["matched_inactive" if existing.get("active") is False else "matched"] += 1
            continue
        data = {"name": v["name"]}
        if v.get("email"):
            data["email"] = v["email"][:200]
        if v.get("phone"):
            data["phone"] = v["phone"][:60]
        try:
            sup.create_supplier(tenant_id, data)
            out["created"] += 1
        except AppError as exc:
            if exc.code not in ("supplier_name_taken", "supplier_name_taken_by_deactivated"):
                raise
            out["matched"] += 1                       # created by somebody else meanwhile
    return out


def _link_suppliers(tenant_id: str, items: list[dict], vendor_rows: list[dict]) -> int:
    """A QuickBooks item's preferred vendor becomes its primary supplier, only for
    a product that has no supplier yet."""
    from backend.inventory import supplier_service as sup
    names = {v["ref"]: v["name"] for v in vendor_rows}
    linked = 0
    for i in items:
        name = names.get(i.get("supplier_ref") or "") or i.get("supplier_name")
        if not name:
            continue
        if query_one("SELECT 1 AS x FROM sku_suppliers WHERE tenant_id = %s AND sku = %s LIMIT 1",
                     (tenant_id, i["sku"])):
            continue
        if not query_one("SELECT 1 AS x FROM inventory_stock WHERE tenant_id = %s AND sku = %s LIMIT 1",
                         (tenant_id, i["sku"])):
            continue
        supplier = sup.get_supplier_by_name(tenant_id, name)
        if supplier:
            sup.upsert_sku_supplier(tenant_id, i["sku"], supplier["id"], {"is_primary": True})
            linked += 1
    return linked


def _event_held(row: dict, code: str) -> None:
    last = (row.get("last_stats") or {}).get("stock") or {}
    if last.get("state") == "held" and last.get("code") == code:
        return
    record_event(row["tenant_id"], "system", "accounting.stock_held", resource=row["id"],
                 details={"connection_name": row["name"]}, reason="accounting_stock_held",
                 reason_params={"connection_name": row["name"], "code": code}, status="error")


def _push_stock(row: dict, items: list[dict]) -> dict:
    """Never raises: the stock failing must not undo the suppliers that arrived."""
    tenant_id, user_id = row["tenant_id"], row.get("created_by") or "system"
    try:
        profile = stock_push.ensure_profile(tenant_id, user_id, row.get("stock_profile_id"),
                                            f"{row['name']} (accounting)", int(row["interval_minutes"]),
                                            fields=PUSHED_FIELDS, suffix=row["id"])
        if profile["id"] != row.get("stock_profile_id"):
            execute("UPDATE accounting_connections SET stock_profile_id = %s WHERE id = %s",
                    (profile["id"], row["id"]))
            row["stock_profile_id"] = profile["id"]
        rows = [{k: v for k, v in i.items() if k in PUSHED_FIELDS} for i in items]
        result = stock_push.push_snapshot(tenant_id, user_id, profile, rows, f"ac-{row['id'][:8]}")
    except AppError as exc:
        held = exc.code == "inventory_sync_paused"
        if held:
            _event_held(row, exc.code)
        return {"state": "held" if held else "error", "code": exc.code}
    if result.get("status") == "braked":
        code = str(result.get("error_code") or "braked")
        _event_held(row, code)
        return {"state": "held", "code": code, "rejected": result.get("rejected")}
    if result.get("status") != "success":
        return {"state": "error", "code": str(result.get("error_code") or "failed")}
    return {"state": "ok", "created": result.get("created"), "updated": result.get("updated"),
            "rejected": result.get("rejected")}


def run(row: dict, *, raise_limit: bool = False) -> dict:
    """One import of one connection. A failure becomes its state; the only thing
    re-raised is the SKU ceiling's 403 for a person who clicked (`raise_limit`)."""
    stats: dict[str, Any] = {"error": None}
    tenant_id = row["tenant_id"]
    try:
        conn = connector_for(row)
        items, item_report = conn.read_items()
        vendor_rows, vendor_report = conn.read_vendors()
        stats.update(items_read=len(items), vendors_read=len(vendor_rows),
                     items_report=item_report.to_dict(), vendors_report=vendor_report.to_dict())
        warehouse, allow_new = stock_push.target_warehouse(tenant_id)
        if items and warehouse is None and not allow_new:
            raise _bad("accounting_warehouse_ambiguous",
                       "There are several warehouses and none is the default, so the stock has nowhere to go.",
                       409)
        if items:
            _enforce_ceiling(tenant_id, items, warehouse)
        stats["suppliers"] = _apply_suppliers(tenant_id, vendor_rows)
        if not items:
            stats["stock"] = {"state": "held", "code": "accounting_items_empty"}
            _event_held(row, "accounting_items_empty")
        else:
            stats["stock"] = _push_stock(row, items)
            if stats["stock"]["state"] == "ok":
                stats["linked"] = _link_suppliers(tenant_id, items, vendor_rows)
        _succeed(row, stats)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        if detail.get("code") != "PLAN_LIMIT_REACHED":
            raise
        err = _bad("accounting_sku_ceiling", "The import would pass the plan's SKU ceiling; nothing was written.",
                   403, current=detail.get("current"), max=detail.get("max"))
        stats["error"] = err.code
        _fail(row, err)
        if raise_limit:
            raise
    except AppError as exc:
        stats["error"] = exc.code
        _fail(row, exc)
    except Exception as exc:  # noqa: BLE001 - the last net: the state must say it failed
        log.exception("accounting import %s failed", row.get("id"))
        stats["error"] = "accounting_sync_failed"
        _fail(row, AppError("accounting_sync_failed", "The import failed", status_code=500,
                            params={"detail": type(exc).__name__}))
    return stats


# ── Settings, removal ────────────────────────────────────────────────────────

def update(tenant_id: str, connection_id: str, body: dict) -> dict:
    row = get(tenant_id, connection_id)
    updates: dict[str, Any] = {}
    if body.get("name"):
        updates["name"] = _clean_name(body["name"], row["name"])
    if body.get("interval_minutes") is not None:
        updates["interval_minutes"] = sales_sync._check_interval(body["interval_minutes"])
    if body.get("enabled") is not None:
        enabled = bool(body["enabled"])
        if enabled and not row.get("last_ok_at"):
            raise _bad("accounting_first_import_required", "Run the first import before turning this on.", 409)
        updates["enabled"] = enabled
        if enabled and row["status"] == STATUS_BLOCKED:
            updates.update(status="ok", next_run_at=datetime.now(timezone.utc))
    if not updates:
        return public(row)
    return public(_update_row(tenant_id, connection_id, updates))


def delete(tenant_id: str, connection_id: str) -> dict:
    """Stop and forget the connection and its credentials. The stock, costs and
    suppliers already imported stay."""
    row = get(tenant_id, connection_id)
    if row.get("lease_until") and query_one(
            "SELECT 1 AS x FROM accounting_connections WHERE id = %s AND lease_until > NOW()", (connection_id,)):
        raise _bad("accounting_running", "This connection is importing; wait for it to finish.", 409)
    if row.get("stock_profile_id"):
        try:
            from backend.inventory_sync import profiles
            profiles.set_enabled(tenant_id, row["stock_profile_id"], False)
        except AppError:
            log.warning("accounting %s: could not switch its stock profile off", connection_id)
    execute("DELETE FROM accounting_connections WHERE id = %s AND tenant_id = %s", (connection_id, tenant_id))
    return row


# ── State ────────────────────────────────────────────────────────────────────

def _succeed(row: dict, stats: dict) -> None:
    recovered = row.get("status") in (STATUS_ERROR, STATUS_BLOCKED) and row.get("last_error_code")
    execute(
        """UPDATE accounting_connections SET status = 'ok', enabled = TRUE, last_run_at = NOW(),
                  last_ok_at = NOW(), last_error_code = NULL, last_error_params = NULL, last_stats = %s,
                  lease_until = NULL, updated_at = NOW(), next_run_at = NOW() + make_interval(secs => %s)
            WHERE id = %s""",
        (_json(stats), sales_sync._delay_seconds(row), row["id"]))
    stock, made = stats.get("stock") or {}, (stats.get("suppliers") or {}).get("created") or 0
    if made or stock.get("created") or stock.get("updated") or stats.get("linked"):
        # History, once per run that changed something: a quiet re-read every six
        # hours is not an event.
        record_event(row["tenant_id"], "system", "accounting.sync_applied", resource=row["id"],
                     details={"connection_name": row["name"], "items": stats.get("items_read"),
                              "suppliers_created": made})
    if recovered:
        record_event(row["tenant_id"], "system", "accounting.recovered", resource=row["id"],
                     details={"connection_name": row["name"]})


def _fail(row: dict, exc: AppError) -> None:
    blocked = exc.code in _BLOCKING
    execute(
        """UPDATE accounting_connections SET status = %s, last_run_at = NOW(), last_error_code = %s,
                  last_error_params = %s, lease_until = NULL, updated_at = NOW(),
                  next_run_at = NOW() + make_interval(secs => %s)
            WHERE id = %s""",
        (STATUS_BLOCKED if blocked else STATUS_ERROR, exc.code, _json(exc.params or {}),
         sales_sync._delay_seconds(row), row["id"]))
    if row.get("last_error_code") != exc.code:       # once per change of state
        record_event(row["tenant_id"], "system",
                     "accounting.blocked" if blocked else "accounting.sync_failed", resource=row["id"],
                     details={"connection_name": row["name"]},
                     reason="accounting_sync_stopped" if blocked else "accounting_sync_failing",
                     reason_params={"connection_name": row["name"], "code": exc.code}, status="error")
