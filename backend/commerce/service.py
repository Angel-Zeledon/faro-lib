"""Online stores kept in step with StockAI (beta, read-only).

A connection reads two things from a store and writes NOTHING back to it:

* **Sales** go into ONE dataset per connection, kept the way `sales_sync` keeps a
  database's: loaded in full once, then every `interval_minutes` the last
  `window_days` are re-read and swapped in (`dataframes.sales_merge.replace_window`),
  so a cancelled order disappears and two lines of one product are two rows. The
  window, the shrink brake and the re-forecast wake are `sales_sync`'s own
  functions and constants, not copies.
* **Stock** (opt-in) goes through the inventory sync's push path
  (`inventory_sync.ingest`): a profile with `source_kind = push`, previewed (dry
  run) before it is enabled, and every snapshot passes the same safety brake as a
  stock file does.

Guards, in the order a run meets them:

1. A connection must pass "Probar conexión" before it syncs: `commerce_test_required`.
2. An empty answer is never applied: a window that empties fails with
   `sales_sync_window_shrank` and the stored history stays; an empty stock read is
   held (`commerce_stock_empty`) and nothing is pushed.
3. A line with no SKU is reported and left out, never given an invented one.
4. Credentials failures and a revoked authorisation STOP the connection (retrying
   a refused token only locks the account); everything else retries next interval.
5. Credentials are Fernet-encrypted (`datasources.secrets`) and never leave the API.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import secrets as pysecrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from backend.activity.events import record_event
from backend.commerce import base, mercadolibre, tiendanube
from backend.commerce.shopify import Shopify, normalize_domain
from backend.db.connection import _json, execute, query, query_one
from backend.errors import AppError
from backend.sales_sync import service as sales_sync

log = logging.getLogger(__name__)

VENDORS = ("shopify", "mercadolibre", "tiendanube")
OAUTH_VENDORS = ("mercadolibre", "tiendanube")
MAX_CONNECTIONS_PER_TENANT = 5
LEASE_MINUTES = 30
OAUTH_TTL_MINUTES = 15
PART_ROWS = 5000
STATUS_OK, STATUS_ERROR, STATUS_BLOCKED = "ok", "error", "blocked"
DATE_COLUMN = "date"

_BLOCKING = frozenset({
    "commerce_auth_failed", "commerce_token_refresh_failed", "commerce_scope_missing",
    "commerce_shop_not_found", "commerce_not_configured", "commerce_dataset_missing",
    "commerce_shopify_domain_invalid", "sales_append_columns_differ", "sales_sync_date_column_missing",
    "data_source_credentials_unreadable",
})

_SETTING_KEYS = {
    "mercadolibre": ("mercadolibre_client_id", "mercadolibre_client_secret",
                     ("MERCADOLIBRE_CLIENT_ID", "MERCADOLIBRE_CLIENT_SECRET")),
    "tiendanube": ("tiendanube_client_id", "tiendanube_client_secret",
                   ("TIENDANUBE_CLIENT_ID", "TIENDANUBE_CLIENT_SECRET")),
}


def _bad(code: str, message: str, status: int = 400, **params: Any) -> AppError:
    return AppError(code, message, status_code=status, params=params or None)


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


# ── Which vendors this installation can offer ────────────────────────────────

def app_credentials(vendor: str, tenant_id: Optional[str] = None) -> tuple[str, str]:
    """(client id, client secret) of the installation's own app for an OAuth
    vendor; ('', '') when the operator has not configured it."""
    from backend.service_config.resolver import effective
    keys = _SETTING_KEYS.get(vendor)
    if not keys:
        return "", ""
    cfg = effective(tenant_id)
    return str(getattr(cfg, keys[0]) or ""), str(getattr(cfg, keys[1]) or "")


def vendors(tenant_id: str) -> list[dict]:
    """Every connector, whether it can be used here, and what is missing when it
    cannot (the screen says so before anybody types)."""
    out = []
    for v in VENDORS:
        if v == "shopify":
            out.append({"vendor": v, "available": True, "auth": "token", "missing": [], "beta": True})
            continue
        cid, secret = app_credentials(v, tenant_id)
        names = _SETTING_KEYS[v][2]
        missing = [n for n, val in zip(names, (cid, secret)) if not val]
        out.append({"vendor": v, "available": not missing, "auth": "oauth", "missing": missing, "beta": True})
    return out


def require_configured(vendor: str, tenant_id: str) -> tuple[str, str]:
    cid, secret = app_credentials(vendor, tenant_id)
    if not cid or not secret:
        names = _SETTING_KEYS[vendor][2]
        raise _bad("commerce_not_configured",
                   "This connector is not set up on this installation.", 409,
                   vendor=vendor, missing=", ".join(n for n, val in zip(names, (cid, secret)) if not val))
    return cid, secret


# ── Rows ─────────────────────────────────────────────────────────────────────

def get(tenant_id: str, connection_id: str) -> dict:
    row = query_one("SELECT * FROM commerce_connections WHERE id = %s AND tenant_id = %s",
                    (connection_id, tenant_id))
    if not row:
        raise _bad("commerce_connection_not_found", "Store connection not found", 404)
    return dict(row)


def public(row: dict) -> dict:
    """The connection as the API shows it: no credentials, no one-time hashes."""
    hidden = {"credentials_enc", "oauth_state_hash", "oauth_binding_hash", "lease_until"}
    out = {k: _iso(v) for k, v in row.items() if k not in hidden}
    out["has_credentials"] = bool(row.get("credentials_enc"))
    out["running"] = bool(row.get("lease_until")) and query_one(
        "SELECT 1 AS x FROM commerce_connections WHERE id = %s AND lease_until > NOW()", (row["id"],)) is not None
    out["dataset_name"] = None
    if row.get("sales_dataset_id"):
        d = query_one("SELECT name, row_count FROM datasets WHERE id = %s AND tenant_id = %s",
                      (row["sales_dataset_id"], row["tenant_id"]))
        if d:
            out["dataset_name"], out["dataset_rows"] = d["name"], d["row_count"]
    return out


def list_connections(tenant_id: str) -> list[dict]:
    rows = query("SELECT * FROM commerce_connections WHERE tenant_id = %s AND status <> 'pending_oauth' "
                 "ORDER BY created_at", (tenant_id,)) or []
    return [public(dict(r)) for r in rows]


def _creds(row: dict) -> dict:
    from backend.datasources import secrets
    raw = row.get("credentials_enc")
    if not raw:
        raise _bad("commerce_auth_failed", "This connection has no credentials.", 409)
    return json.loads(secrets.decrypt(raw))


def _refresh_guard(connection_id: str):
    """Serialise MercadoLibre token refreshes of one connection across processes.

    The sync worker, a "Probar conexión" and a preview can all find the token
    expired at once; the refresh token is single-use, so the loser would be told
    the authorisation is revoked and the connection blocked. The stored
    credentials are locked (`FOR UPDATE`) for the refresh: a caller that arrives
    second reads the pair the first one stored and spends nothing."""
    from backend.datasources import secrets
    from backend.db.connection import transaction

    def guard(current: dict, do_refresh) -> dict:
        import time
        with transaction() as conn:
            r = query_one("SELECT credentials_enc FROM commerce_connections WHERE id = %s FOR UPDATE",
                          (connection_id,), conn=conn)
            if not r or not r.get("credentials_enc"):
                return do_refresh(current)           # deleted meanwhile: nothing to store
            stored = json.loads(secrets.decrypt(r["credentials_enc"]))
            if (stored.get("refresh_token") != current.get("refresh_token")
                    and int(stored.get("expires_at") or 0) - time.time() > mercadolibre.REFRESH_MARGIN_S):
                return stored                         # somebody else just refreshed
            fresh = do_refresh(stored)
            execute("UPDATE commerce_connections SET credentials_enc = %s, updated_at = NOW() WHERE id = %s",
                    (secrets.encrypt(json.dumps(fresh)), connection_id), conn=conn)
            return fresh
    return guard


def connector_for(row: dict) -> base.Connector:
    """The vendor client for a stored connection. A refreshed MercadoLibre token
    is written back before the next call uses it (refresh tokens are single-use)."""
    creds = _creds(row)
    vendor = row["vendor"]
    if vendor == "shopify":
        return Shopify(creds)
    if vendor == "tiendanube":
        return tiendanube.Tiendanube(creds)
    if vendor == "mercadolibre":
        cid, secret = require_configured(vendor, row["tenant_id"])
        return mercadolibre.MercadoLibre(creds, client_id=cid, client_secret=secret,
                                         guard=_refresh_guard(row["id"]))
    raise _bad("commerce_vendor_unknown", "Unknown store vendor.", 422, vendor=str(vendor)[:20])


def _check_limits(tenant_id: str) -> None:
    n = query_one("SELECT COUNT(*) AS n FROM commerce_connections WHERE tenant_id = %s "
                  "AND status <> 'pending_oauth'", (tenant_id,))
    if n and n["n"] >= MAX_CONNECTIONS_PER_TENANT:
        raise _bad("commerce_too_many", "Too many store connections", 409, max=MAX_CONNECTIONS_PER_TENANT)


def _int_in(value: Any, lo: int, hi: int, code: str, label: str) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = lo - 1
    if not lo <= v <= hi:
        raise _bad(code, f"{label} must be between {lo} and {hi}", 422, min=lo, max=hi)
    return v


def _settings_from(body: dict) -> dict:
    out: dict[str, Any] = {}
    if body.get("interval_minutes") is not None:
        out["interval_minutes"] = sales_sync._check_interval(body["interval_minutes"])
    if body.get("window_days") is not None:
        out["window_days"] = sales_sync._check_window(body["window_days"])
    if body.get("history_days") is not None:
        out["history_days"] = _int_in(body["history_days"], 7, 1095, "commerce_history_invalid", "History")
    if body.get("reforecast_on_change") is not None:
        out["reforecast_on_change"] = bool(body["reforecast_on_change"])
    if body.get("sync_stock") is not None:
        out["sync_stock"] = bool(body["sync_stock"])
    return out


# ── Connecting ───────────────────────────────────────────────────────────────

def _clean_name(body: dict, default: str) -> str:
    name = str(body.get("name") or "").strip()[:100]
    return name or default


def create_shopify(tenant_id: str, user_id: str, body: dict) -> dict:
    """Save a Shopify connection from the pasted domain and token. Nothing is
    read yet: the person tests it, then starts the first sync."""
    domain = normalize_domain(body.get("shop_domain"))
    token = str(body.get("access_token") or "").strip()
    if not token:
        raise _bad("commerce_auth_failed", "Paste the Admin API access token.", 422)
    _check_limits(tenant_id)
    if query_one("SELECT 1 AS x FROM commerce_connections WHERE tenant_id = %s AND vendor = 'shopify' "
                 "AND shop_ref = %s", (tenant_id, domain)):
        raise _bad("commerce_exists", "This store is already connected.", 409)
    from backend.datasources import secrets
    row = query_one(
        """INSERT INTO commerce_connections (tenant_id, vendor, name, shop_ref, credentials_enc, status,
               sync_stock, created_by)
           VALUES (%s,'shopify',%s,%s,%s,'untested',%s,%s) RETURNING *""",
        (tenant_id, _clean_name(body, domain), domain,
         secrets.encrypt(json.dumps({"shop_domain": domain, "access_token": token})),
         bool(body.get("sync_stock", False)), user_id))
    updates = _settings_from({k: v for k, v in body.items() if k != "sync_stock"})
    if updates:
        row = _update_row(tenant_id, row["id"], updates)
    record_event(tenant_id, user_id, "commerce.connected", resource=row["id"],
                 details={"connection_name": row["name"], "vendor": "shopify"})
    return public(dict(row))


def probe_credentials(vendor: str, body: dict) -> dict:
    """"Probar conexión" for credentials that are not saved yet (Shopify's form):
    the staged probe, nothing stored."""
    if vendor != "shopify":
        raise _bad("commerce_oauth_required", "This connector is authorised through the store, not pasted.",
                   409, vendor=vendor)
    conn = Shopify({"shop_domain": body.get("shop_domain"), "access_token": body.get("access_token")})
    return conn.probe()


def test(tenant_id: str, connection_id: str) -> dict:
    """"Probar conexión": the staged probe on a saved connection. A pass is what
    unlocks the first sync; the result is kept for the screen."""
    row = get(tenant_id, connection_id)
    try:
        result = connector_for(row).probe()
    except AppError as exc:
        result = {"ok": False, "failed_step": "auth", "facts": {},
                  "steps": [{"id": "auth", "status": "failed", "code": exc.code, "params": exc.params or {}}]}
    execute("UPDATE commerce_connections SET last_test = %s, tested_at = CASE WHEN %s THEN NOW() ELSE NULL END, "
            "status = CASE WHEN %s THEN CASE WHEN status IN ('untested','blocked','error') THEN 'tested' "
            "ELSE status END ELSE status END, updated_at = NOW() WHERE id = %s",
            (_json(result), bool(result["ok"]), bool(result["ok"]), connection_id))
    return result


def _update_row(tenant_id: str, connection_id: str, updates: dict) -> dict:
    sets = ", ".join(f"{k} = %s" for k in updates)
    return query_one(f"UPDATE commerce_connections SET {sets}, updated_at = NOW() "
                     "WHERE id = %s AND tenant_id = %s RETURNING *",
                     (*updates.values(), connection_id, tenant_id))


def update(tenant_id: str, connection_id: str, body: dict) -> dict:
    row = get(tenant_id, connection_id)
    updates = _settings_from(body)
    if body.get("name"):
        updates["name"] = _clean_name(body, row["name"])
    if body.get("enabled") is not None:
        enabled = bool(body["enabled"])
        if enabled and not row.get("sales_dataset_id"):
            raise _bad("commerce_first_sync_required", "Run the first sync before turning this on.", 409)
        updates["enabled"] = enabled
        if enabled and row["status"] == STATUS_BLOCKED:
            updates.update(status="ok", next_run_at=datetime.now(timezone.utc))
    if not updates:
        return public(row)
    return public(dict(_update_row(tenant_id, connection_id, updates)))


def delete(tenant_id: str, connection_id: str) -> dict:
    """Stop and forget the connection and its credentials. The sales dataset, the
    stock already pushed and every forecast stay (sessions and data are permanent)."""
    row = get(tenant_id, connection_id)
    if row.get("lease_until") and query_one(
            "SELECT 1 AS x FROM commerce_connections WHERE id = %s AND lease_until > NOW()", (connection_id,)):
        raise _bad("commerce_running", "This connection is syncing; wait for it to finish.", 409)
    if row.get("stock_profile_id"):
        try:
            from backend.inventory_sync import profiles
            profiles.set_enabled(tenant_id, row["stock_profile_id"], False)
        except AppError:
            log.warning("commerce %s: could not switch its stock profile off", connection_id)
    execute("DELETE FROM commerce_connections WHERE id = %s AND tenant_id = %s", (connection_id, tenant_id))
    return row


# ── OAuth (MercadoLibre, Tiendanube) ─────────────────────────────────────────

def _h(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def redirect_uri() -> str:
    from backend.config import settings
    return f"{settings.frontend_url.rstrip('/')}/api/v1/commerce/oauth/callback"


def oauth_start(tenant_id: str, user_id: str, vendor: str, body: dict) -> tuple[dict, str]:
    """Begin the vendor's authorisation. Returns (response, binding cookie value).
    The `state` is single-use and bound to this browser by the cookie, so a link
    started by somebody else cannot connect a store into the wrong company."""
    if vendor not in OAUTH_VENDORS:
        raise _bad("commerce_vendor_unknown", "That connector does not use an authorisation screen.", 422)
    cid, _ = require_configured(vendor, tenant_id)
    _check_limits(tenant_id)
    # Expired starts, and this person's earlier unfinished ones (a new start
    # supersedes them), so repeated clicks cannot pile rows up.
    execute("DELETE FROM commerce_connections WHERE tenant_id = %s AND status = 'pending_oauth' "
            "AND (oauth_started_at < NOW() - make_interval(mins => %s) OR created_by = %s)",
            (tenant_id, OAUTH_TTL_MINUTES, user_id))
    state, binding = pysecrets.token_urlsafe(32), pysecrets.token_urlsafe(24)
    country = str(body.get("country") or "").upper() or None
    if vendor == "mercadolibre":
        url = mercadolibre.authorize_url(country or "", cid, redirect_uri(), state)
    else:
        url = tiendanube.authorize_url(cid, state)
    row = query_one(
        """INSERT INTO commerce_connections (tenant_id, vendor, name, status, sync_stock, oauth_state_hash,
               oauth_binding_hash, oauth_started_at, oauth_country, created_by)
           VALUES (%s,%s,%s,'pending_oauth',%s,%s,%s,NOW(),%s,%s) RETURNING id""",
        (tenant_id, vendor, _clean_name(body, vendor), bool(body.get("sync_stock", False)),
         _h(state), _h(binding), country, user_id))
    return {"connection_id": row["id"], "authorize_url": url}, binding


def oauth_finish(state: str, binding: Optional[str], code: str) -> dict:
    """The vendor sent the person back with a code. Consumes the state (once),
    exchanges the code, stores the credentials. Returns the connection row.
    Authorising a store that is already connected renews that connection's
    credentials instead of adding a second one."""
    if not state or not binding or not code:
        raise _bad("commerce_oauth_state_invalid", "The authorisation could not be matched. Start again.", 409)
    pending = query_one(
        """UPDATE commerce_connections SET oauth_state_hash = NULL, oauth_binding_hash = NULL
            WHERE oauth_state_hash = %s AND oauth_binding_hash = %s AND status = 'pending_oauth'
              AND oauth_started_at > NOW() - make_interval(mins => %s) RETURNING *""",
        (_h(state), _h(binding), OAUTH_TTL_MINUTES))
    if not pending:
        raise _bad("commerce_oauth_state_invalid", "The authorisation could not be matched. Start again.", 409)
    tenant_id, vendor = pending["tenant_id"], pending["vendor"]
    try:
        cid, secret = require_configured(vendor, tenant_id)
        if vendor == "mercadolibre":
            creds = mercadolibre.exchange_code(cid, secret, code, redirect_uri())
            shop_ref = creds.get("user_id") or ""
        else:
            creds = tiendanube.exchange_code(cid, secret, code)
            shop_ref = creds["store_id"]
        if not shop_ref:
            raise _bad("commerce_bad_response", "The store did not identify itself.", 502)
    except AppError:
        execute("DELETE FROM commerce_connections WHERE id = %s", (pending["id"],))
        raise
    from backend.datasources import secrets
    enc = secrets.encrypt(json.dumps(creds))
    same = query_one("SELECT * FROM commerce_connections WHERE tenant_id = %s AND vendor = %s AND shop_ref = %s "
                     "AND id <> %s", (tenant_id, vendor, shop_ref, pending["id"]))
    if same:
        execute("DELETE FROM commerce_connections WHERE id = %s", (pending["id"],))
        row = query_one("UPDATE commerce_connections SET credentials_enc = %s, "
                        "status = CASE WHEN status = 'blocked' THEN 'ok' ELSE status END, "
                        "next_run_at = CASE WHEN status = 'blocked' THEN NOW() ELSE next_run_at END, "
                        "last_error_code = NULL, last_error_params = NULL, updated_at = NOW() "
                        "WHERE id = %s RETURNING *", (enc, same["id"]))
        return dict(row)
    row = query_one("UPDATE commerce_connections SET credentials_enc = %s, shop_ref = %s, status = 'untested', "
                    "updated_at = NOW() WHERE id = %s RETURNING *", (enc, shop_ref, pending["id"]))
    record_event(tenant_id, pending.get("created_by") or "system", "commerce.connected", resource=row["id"],
                 details={"connection_name": row["name"], "vendor": vendor})
    return dict(row)


# ── Reading ──────────────────────────────────────────────────────────────────

def _require_tested(row: dict) -> None:
    if not row.get("tested_at"):
        raise _bad("commerce_test_required", "Test the connection before syncing.", 409)


def preview(tenant_id: str, connection_id: str) -> dict:
    """What a sync would bring, WITHOUT writing anything: a bounded read of the
    last days of orders and the first stock rows, with what could not be used."""
    row = get(tenant_id, connection_id)
    _require_tested(row)
    conn = connector_for(row)
    since = (datetime.now(timezone.utc).date() - timedelta(days=min(int(row["history_days"]), 30))).isoformat()
    sales, sales_report = conn.read_sales(since, limit=2000)
    out: dict[str, Any] = {
        "since": since,
        "sales": {"rows": len(sales), "skus": len({r["sku"] for r in sales}),
                  "first_date": min((r["date"] for r in sales), default=None),
                  "last_date": max((r["date"] for r in sales), default=None),
                  "sample": sales[:5], "report": sales_report.to_dict()},
    }
    stock, stock_report = conn.read_stock(limit=2000)
    out["stock"] = {"rows": len(stock), "sample": stock[:5], "report": stock_report.to_dict(),
                    "enabled": bool(row["sync_stock"])}
    return out


def _write_sales_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=base.SALES_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


# ── Running ──────────────────────────────────────────────────────────────────

def claim_due(limit: int = 5) -> list[dict]:
    return query(
        """UPDATE commerce_connections SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id IN (
                SELECT id FROM commerce_connections
                 WHERE enabled AND status NOT IN ('blocked','pending_oauth') AND next_run_at <= NOW()
                   AND (lease_until IS NULL OR lease_until < NOW())
                 ORDER BY next_run_at LIMIT %s FOR UPDATE SKIP LOCKED)
        RETURNING *""", (LEASE_MINUTES, limit)) or []


def run_now(tenant_id: str, connection_id: str) -> dict:
    """"Sync now" (and the first sync). Honours the lease so two runs never overlap."""
    row = get(tenant_id, connection_id)
    if row["status"] == "pending_oauth":
        raise _bad("commerce_oauth_pending", "Finish the authorisation first.", 409)
    _require_tested(row)
    leased = query(
        """UPDATE commerce_connections SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id = %s AND tenant_id = %s AND (lease_until IS NULL OR lease_until < NOW()) RETURNING *""",
        (LEASE_MINUTES, connection_id, tenant_id))
    if not leased:
        raise _bad("commerce_running", "This connection is already syncing.", 409)
    return run(dict(leased[0]))


def _create_dataset(tenant_id: str, user_id: str, row: dict, rows: list[dict]) -> tuple[str, int]:
    """The first load: a new dataset holding every order line read."""
    from backend.datasets.service import _enforce_dataset_size
    from backend.storage import paths
    from backend.utils.ids import generate_id
    dataset_id = generate_id("ds")
    dst = paths.dataset_dir(tenant_id, dataset_id)
    dst.mkdir(parents=True, exist_ok=True)
    file_path = dst / "data.csv"
    try:
        _write_sales_csv(file_path, rows)
        size = file_path.stat().st_size
        _enforce_dataset_size(tenant_id, size)
    except Exception:
        for p in dst.glob("*"):
            p.unlink(missing_ok=True)
        try:
            dst.rmdir()
        except OSError:
            pass
        raise
    name = f"{row['name']} (online)"[:120]
    execute(
        """INSERT INTO datasets (id, tenant_id, name, description, original_filename, file_type, file_path,
               size_bytes, row_count, column_count, source_type, connection_status, uploaded_by,
               uploaded_at, updated_at)
           VALUES (%s,%s,%s,%s,%s,'csv',%s,%s,%s,%s,'file','connected',%s,NOW(),NOW())""",
        (dataset_id, tenant_id, name, f"{row['vendor']} orders", f"{name}.csv", str(file_path), size,
         len(rows), len(base.SALES_COLUMNS), user_id))
    return dataset_id, size


def _discard_dataset(tenant_id: str, dataset_id: str) -> None:
    """Remove a dataset this module created seconds ago and no one has read."""
    from backend.storage import paths
    execute("DELETE FROM datasets WHERE id = %s AND tenant_id = %s", (dataset_id, tenant_id))
    folder = paths.dataset_dir(tenant_id, dataset_id)
    for p in folder.glob("*"):
        p.unlink(missing_ok=True)
    try:
        folder.rmdir()
    except OSError:
        pass


def _initial_load(row: dict, conn: base.Connector, stats: dict) -> None:
    from backend.datasources import service as ds
    since = (datetime.now(timezone.utc).date() - timedelta(days=int(row["history_days"]))).isoformat()
    rows, report = conn.read_sales(since)
    stats["read_rows"] = len(rows)
    stats["report"] = report.to_dict()
    if not rows:
        raise _bad("commerce_no_sales", "The store returned no sales for that period, so nothing was loaded.",
                   409, since=since)
    dataset_id, _ = _create_dataset(row["tenant_id"], row.get("created_by") or "system", row, rows)
    newest = max(r["date"] for r in rows)
    won = query_one("UPDATE commerce_connections SET sales_dataset_id = %s, latest_date = %s, enabled = TRUE "
                    "WHERE id = %s AND sales_dataset_id IS NULL RETURNING id", (dataset_id, newest, row["id"]))
    if not won:
        # A second run (the lease of a very long read had lapsed) loaded first. Its
        # dataset is the connection's; this one was never shared, so it is dropped.
        _discard_dataset(row["tenant_id"], dataset_id)
        raise _bad("commerce_running", "This connection is already syncing.", 409)
    row["sales_dataset_id"], row["latest_date"], row["enabled"] = dataset_id, newest, True
    ds._track_new_sales(row["tenant_id"], dataset_id)
    stats.update(initial_load=True, total_rows=len(rows), latest_date=newest, changed=True)


def _lock_if_still_leased(row: dict, conn) -> bool:
    """Lock the connection row inside the caller's transaction and say whether this
    run still owns it: no other run has claimed it since (a claim writes a new
    `lease_until`). The lock is held until the transaction ends, so a claim cannot
    slip in between this check and the swap that follows."""
    return query_one("SELECT 1 AS x FROM commerce_connections WHERE id = %s "
                     "AND lease_until IS NOT DISTINCT FROM %s FOR UPDATE",
                     (row["id"], row.get("lease_until")), conn=conn) is not None


def _window_sync(row: dict, conn: base.Connector, stats: dict) -> bool:
    """Re-read the window and swap it in. Returns whether the data changed."""
    from backend.dataframes.sales_merge import SalesMergeError, replace_window
    from backend.datasets.service import _enforce_dataset_size
    from backend.datasources import service as ds
    tenant_id = row["tenant_id"]
    target = query_one("SELECT file_path, name, original_filename FROM datasets WHERE id = %s AND tenant_id = %s",
                       (row["sales_dataset_id"], tenant_id))
    if not target or not target.get("file_path") or not Path(target["file_path"]).is_file():
        raise _bad("commerce_dataset_missing", "The data this connection feeds was deleted.", 409)
    since = sales_sync._since(row)
    rows, report = conn.read_sales(since)
    stats["read_rows"], stats["report"] = len(rows), report.to_dict()
    existing = Path(target["file_path"])
    incoming = existing.with_name("incoming.csv")
    try:
        _write_sales_csv(incoming, rows)
        try:
            content, merged = replace_window(str(existing), str(incoming), date_col=DATE_COLUMN, since=since)
        except SalesMergeError as exc:
            raise _bad(exc.code, str(exc), 409, **exc.params) from None
        stats.update(merged)
        before, after = merged["window_rows_before"], merged["window_rows_after"]
        if before > 0 and (after == 0 or (before >= sales_sync.SHRINK_MIN_ROWS
                                          and after < before * sales_sync.SHRINK_RATIO)):
            raise _bad("sales_sync_window_shrank",
                       "The store returned far fewer sales for days already loaded", 409,
                       since=since, before=before, after=after)
        if content is None:
            return False
        from backend.db.connection import transaction
        _enforce_dataset_size(tenant_id, len(content))
        with transaction() as conn:
            if not _lock_if_still_leased(row, conn):
                raise _bad("commerce_running", "This connection is already syncing.", 409)
            ds.swap_dataset_file(tenant_id, row["sales_dataset_id"], content, ".csv",
                                 target.get("original_filename") or f"{target.get('name')}.csv",
                                 compress_previous=True, conn=conn)
        ds._track_new_sales(tenant_id, row["sales_dataset_id"])
        return True
    finally:
        incoming.unlink(missing_ok=True)
        incoming.with_name(incoming.name + ".tmp").unlink(missing_ok=True)


def run(row: dict) -> dict:
    """One run of one connection. Never raises: a failure becomes its state.
    Returns the run's stats (with `error` set when it failed)."""
    tenant_id = row["tenant_id"]
    stats: dict[str, Any] = {"error": None}
    try:
        conn = connector_for(row)
        first = not row.get("sales_dataset_id")
        if first:
            _initial_load(row, conn, stats)
            changed = True
        else:
            changed = _window_sync(row, conn, stats)
            stats["changed"] = changed
        _succeed(row, stats, changed=changed)
        if changed:
            record_event(tenant_id, "system", "commerce.sync_applied", resource=row["id"],
                         details={"connection_name": row["name"], "rows": stats.get("total_rows"),
                                  "latest_date": stats.get("latest_date")})
            if row.get("reforecast_on_change", True):
                stats["reforecast"] = sales_sync.wake_forecasts(tenant_id, row["sales_dataset_id"])
        if row.get("sync_stock"):
            stats["stock"] = _sync_stock(row, conn)
    except AppError as exc:
        stats["error"] = exc.code
        if exc.code != "commerce_running":      # the other run owns the state and the lease
            _fail(row, exc)
    except Exception as exc:  # noqa: BLE001 - the last net: the state must say it failed
        log.exception("commerce sync %s failed", row.get("id"))
        stats["error"] = "commerce_sync_failed"
        _fail(row, AppError("commerce_sync_failed", "The sync failed", status_code=500,
                            params={"detail": type(exc).__name__}))
    return stats


# ── Stock, through the inventory sync ────────────────────────────────────────

def _ensure_profile(row: dict) -> dict:
    from backend.inventory_sync import profiles
    tenant_id = row["tenant_id"]
    if row.get("stock_profile_id"):
        existing = profiles.get(tenant_id, row["stock_profile_id"])
        if existing:
            return existing
    name = f"{row['name']} (online store)"[:100]
    if query_one("SELECT 1 AS x FROM inventory_sync_profiles WHERE tenant_id = %s AND name = %s",
                 (tenant_id, name)):
        name = f"{name[:90]} ({row['id'][:6]})"
    # The store's stock is ONE total per SKU, so it needs ONE warehouse to land in:
    # a company with none yet gets it created (as the first stock file does); a
    # company with a default warehouse, or only one, uses that; with several and no
    # default, the rows are refused (`unknown_warehouse`) and the stock is held
    # rather than guessed into the wrong place.
    houses = query("SELECT name, is_default FROM warehouses WHERE tenant_id = %s", (tenant_id,)) or []
    chosen = next((h["name"] for h in houses if h["is_default"]), None) or (
        houses[0]["name"] if len(houses) == 1 else None)
    profile = profiles.create(tenant_id, row.get("created_by") or "system", {
        "name": name, "source_kind": "push", "stock_model": "snapshot",
        "allow_new_warehouses": not houses, "default_warehouse": chosen,
        "mapping": {"sku": {"column": "sku"}, "current_stock": {"column": "current_stock"},
                    "display_name": {"column": "display_name"}},
        # A SKU the store does not list is never zeroed because it is absent.
        "missing_policy": "ignore", "negative_policy": "reject", "duplicate_policy": "reject",
        "interval_minutes": max(profiles.min_interval(), int(row["interval_minutes"])),
    })
    execute("UPDATE commerce_connections SET stock_profile_id = %s WHERE id = %s", (profile["id"], row["id"]))
    row["stock_profile_id"] = profile["id"]
    return profile


def _stock_state(row: dict, state: str, stats: dict, *, event: Optional[tuple[str, str]] = None) -> dict:
    execute("UPDATE commerce_connections SET stock_state = %s, stock_stats = %s, updated_at = NOW() "
            "WHERE id = %s", (state, _json(stats), row["id"]))
    if event and row.get("stock_state") != state:
        record_event(row["tenant_id"], "system", "commerce.stock_held", resource=row["id"],
                     details={"connection_name": row["name"]}, reason="commerce_stock_held",
                     reason_params={"connection_name": row["name"], "code": event[0]}, status="error")
    return {"state": state, **stats}


def _sync_stock(row: dict, conn: base.Connector) -> dict:
    """Push the store's stock as one full snapshot through the inventory sync.
    Never raises: stock failing must not undo sales that arrived."""
    from uuid import uuid4

    from backend.inventory_sync import ingest, profiles
    tenant_id, user_id = row["tenant_id"], row.get("created_by") or "system"
    try:
        rows, report = conn.read_stock()
    except AppError as exc:
        return _stock_state(row, "error", {"code": exc.code}, event=None)
    stats: dict[str, Any] = {"rows": len(rows), "report": report.to_dict()}
    if not rows:
        # Brake on an empty answer: a store that suddenly lists nothing is a broken
        # read or a revoked scope far more often than an empty warehouse.
        return _stock_state(row, "held", {**stats, "code": "commerce_stock_empty"},
                            event=("commerce_stock_empty", "held"))
    try:
        profile = _ensure_profile(row)
        if not profile.get("enabled"):
            ingest.ingest(tenant_id, user_id, profile["id"], batch_id=f"preview-{uuid4().hex[:16]}",
                          rows=rows[:2000], dry_run=True)
            profiles.set_enabled(tenant_id, profile["id"], True)
        key = f"cm-{row['id'][:8]}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        pieces = [rows[i:i + PART_ROWS] for i in range(0, len(rows), PART_ROWS)]
        out: dict = {}
        for n, piece in enumerate(pieces, start=1):
            out = ingest.ingest(tenant_id, user_id, profile["id"], batch_id=f"{key}-{n}", rows=piece,
                                snapshot_id=key, last=(n == len(pieces)))
        result = out.get("run") or {}
    except AppError as exc:
        return _stock_state(row, "held" if exc.code == "inventory_sync_paused" else "error",
                            {**stats, "code": exc.code}, event=(exc.code, "held"))
    if result.get("status") == "braked":
        return _stock_state(row, "held", {**stats, "code": str(result.get("error_code") or "braked"),
                                          "rejected": result.get("rejected"),
                                          "rejected_sample": result.get("rejected_sample")},
                            event=(str(result.get("error_code") or "braked"), "held"))
    if result.get("status") != "success":
        return _stock_state(row, "error", {**stats, "code": str(result.get("error_code") or "failed")})
    stats.update(created=result.get("created"), updated=result.get("updated"),
                 rejected=result.get("rejected"))
    return _stock_state(row, "ok", stats)


# ── State ────────────────────────────────────────────────────────────────────

def _succeed(row: dict, stats: dict, *, changed: bool) -> None:
    recovered = row.get("status") in (STATUS_ERROR, STATUS_BLOCKED) and row.get("last_error_code")
    execute(
        """UPDATE commerce_connections SET status = 'ok', last_run_at = NOW(), last_ok_at = NOW(),
                  last_changed_at = CASE WHEN %s THEN NOW() ELSE last_changed_at END,
                  latest_date = COALESCE(%s::date, latest_date), last_error_code = NULL,
                  last_error_params = NULL, last_stats = %s, lease_until = NULL, updated_at = NOW(),
                  next_run_at = NOW() + make_interval(secs => %s)
            WHERE id = %s""",
        (changed, stats.get("latest_date"), _json(stats), sales_sync._delay_seconds(row), row["id"]))
    if recovered:
        record_event(row["tenant_id"], "system", "commerce.recovered", resource=row["id"],
                     details={"connection_name": row["name"]})


def _fail(row: dict, exc: AppError) -> None:
    blocked = exc.code in _BLOCKING
    execute(
        """UPDATE commerce_connections SET status = %s, last_run_at = NOW(), last_error_code = %s,
                  last_error_params = %s, lease_until = NULL, updated_at = NOW(),
                  next_run_at = NOW() + make_interval(secs => %s)
            WHERE id = %s""",
        (STATUS_BLOCKED if blocked else STATUS_ERROR, exc.code, _json(exc.params or {}),
         sales_sync._delay_seconds(row), row["id"]))
    if row.get("last_error_code") != exc.code:       # once per change of state
        record_event(row["tenant_id"], "system",
                     "commerce.blocked" if blocked else "commerce.sync_failed", resource=row["id"],
                     details={"connection_name": row["name"]},
                     reason="commerce_sync_stopped" if blocked else "commerce_sync_failing",
                     reason_params={"connection_name": row["name"], "code": exc.code}, status="error")
