"""
Inventory intelligence service.

Combines inventory_stock (current levels) with session forecast data
to produce per-SKU signals, ABC-XYZ classification, and order recommendations.
"""

import math
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.db.connection import query, query_one, execute
from backend.errors import AppError
from backend.formatting import money, format_days as _format_days, format_coverage, format_coverage_en
from backend.inventory.defaults import (
    DEFAULT_LEAD_TIME_CV,
    DEFAULT_LEAD_TIME_DAYS,
    DEFAULT_MOQ,
    DEFAULT_REVIEW_PERIOD_DAYS,
    SOURCE_DEFAULT,
    SOURCE_FILE,
    SOURCE_LEARNED,
    SOURCE_SUPPLIER_RULE,
    SOURCE_USER,
)
from backend.inventory.supplier_key import by_supplier_key, name_key, supplier_key
from backend.planning import clock
from backend.inventory import abc_xyz as _abc_xyz
from backend.inventory import signal_thresholds as _sig_th
from backend.inventory import service_target as _svc_target
from backend.inventory import forecast_adjustment_service as _fa_svc
from backend.inventory.service_target import SERVICE_TARGET_CYCLE, SERVICE_TARGET_FILL_RATE

log = logging.getLogger(__name__)


def _tenant_currency(tenant_id: str) -> dict:
    """The tenant's currency setting, for the money this module writes into
    Spanish sentences and PDFs. Imported lazily: the reader lives in the API
    layer and this module is imported by it.

    Every caller resolves this ONCE per document or briefing and passes the dict
    down — it is a DB read, so calling it inside a per-SKU loop would add one
    query per row.
    """
    from backend.api.v1.currency import currency_of
    return currency_of(tenant_id)


# Z-scores for common service levels, kept as the exact values the product has
# always used at those four points so a tenant's numbers do not move under it.
_Z = {0.90: 1.282, 0.95: 1.645, 0.97: 1.881, 0.99: 2.326}


def _z_for(service_level: float) -> float:
    """The normal quantile for a service level — for ANY service level.

    This was a dict lookup with a default, and the default was 1.645. The API
    accepts any level in [0.5, 0.999] (`inventory.py` Query bounds), the
    defaults cascade lets a tenant store 0.98 per SKU, and every one of those
    values that was not one of the four keys silently got the z of 95%. A
    buyer who deliberately raised a critical SKU to 98% got a 95% cushion and
    no way to notice: the number is correct-looking, just smaller than asked.

    Now: the four known points are returned verbatim, and anything else is
    computed with the Acklam rational approximation of the inverse normal CDF
    (|error| < 1.15e-9 over the whole domain). It stays pure Python on purpose
    — `backend/` may not import numpy or scipy outside the three modules the
    layering test allows, and the engine is not reachable from here.
    """
    if service_level in _Z:
        return _Z[service_level]
    # Outside the meaningful range the answer is not a cushion, it is a bug
    # upstream. Clamped rather than raised: this runs inside the 08:00 alert
    # loop, where an exception would cost a tenant their whole digest.
    p = min(max(float(service_level), 0.5), 0.999999)
    return _inverse_normal_cdf(p)


# Acklam's algorithm. The coefficients are the published ones; they are not
# derived here and must not be "tidied".
_A = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
_B = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01)
_C = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
_D = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
      3.754408661907416e+00)
_P_LOW = 0.02425


def _inverse_normal_cdf(p: float) -> float:
    """Φ⁻¹(p) for 0 < p < 1."""
    if p < _P_LOW:
        q = math.sqrt(-2 * math.log(p))
        return (((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
               ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1)
    if p <= 1 - _P_LOW:
        q = p - 0.5
        r = q * q
        return (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q / \
               (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1)
    q = math.sqrt(-2 * math.log(1 - p))
    return -(((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
             ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1)


# ── Fill rate (P2) — see backend/inventory/service_target.py ─────────────────
# The bisection bracket for z. G(-4) ~ 4.0 and G(5) ~ 5e-8: a target outside
# that range is answered with the bound rather than an exception (this runs in
# the 08:00 alert loop, same reasoning as `_z_for`'s clamp).
_FILL_RATE_Z_LOW = -4.0
_FILL_RATE_Z_HIGH = 5.0
_FILL_RATE_BISECTION_STEPS = 80


def _normal_loss(z: float) -> float:
    """Standard normal loss function G(z) = phi(z) - z * (1 - Phi(z)): the
    expected units short per unit of sigma when the cushion is z sigmas.
    Pure Python (`math.erfc`) for the same layering reason as `_z_for`."""
    pdf = math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
    tail = 0.5 * math.erfc(z / math.sqrt(2.0))
    return pdf - z * tail


def _z_for_fill_rate(fill_rate: float, sigma_p: float, cycle_demand: float) -> Optional[float]:
    """The z whose expected shortage per cycle, sigma_p * G(z), equals
    (1 - fill_rate) * cycle_demand — i.e. the cushion that serves `fill_rate`
    of the units demanded in one order cycle.

    None when the question has no answer: no variability (sigma_p <= 0, there
    is nothing to cushion) or no demand in the cycle (a share of zero units is
    undefined). The caller then keeps the cycle formula.

    z may come out NEGATIVE — a fill rate that a cycle's own stock already
    serves on average. It is returned as solved; the safety stock built from
    it is floored at 0 by the caller, exactly as the cushion always was."""
    if sigma_p <= 0 or cycle_demand <= 0:
        return None
    # Same domain clamp as `_z_for`: below 50% is not a target, it is a typo.
    fr = min(max(float(fill_rate), 0.5), 0.999999)
    target = (1.0 - fr) * float(cycle_demand) / float(sigma_p)
    lo, hi = _FILL_RATE_Z_LOW, _FILL_RATE_Z_HIGH
    if target >= _normal_loss(lo):
        return lo
    if target <= _normal_loss(hi):
        return hi
    # G is strictly decreasing, so plain bisection converges; 80 halvings of
    # a width-9 bracket is far below any unit that matters.
    for _ in range(_FILL_RATE_BISECTION_STEPS):
        mid = 0.5 * (lo + hi)
        if _normal_loss(mid) > target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


_SIGNAL_PRIORITY = {"PEDIR_YA": 0, "PEDIR_PRONTO": 1, "OK": 2, "SOBRESTOCK": 3, "SIN_DATOS": 4}


# ── Status ordering (server-side paging) ──────────────────────────────────────

STATUS_SORT_PATTERN = (
    "^(urgency|sku|coverage|value|recommended|signal|name|stock|demand_lt|qty|"
    "lead_time|moq|abc_xyz|decision|supplier_urgency)$"
)


def _num(field: str):
    """Sort key for a numeric field: a missing value counts as -inf, so it leads
    an ascending sort and trails a descending one, as the table always did."""
    return lambda i: i.get(field) if i.get(field) is not None else float("-inf")


_COLUMN_SORT_KEYS = {
    "signal":      lambda i: _SIGNAL_PRIORITY.get(i["signal"], 99),
    "name":        lambda i: (i.get("display_name") or i.get("sku") or "").lower(),
    "sku":         lambda i: str(i.get("sku") or ""),
    "stock":       _num("current_stock"),
    "coverage":    _num("coverage_days"),
    "demand_lt":   _num("lead_time_demand"),
    "qty":         _num("recommended_qty"),
    "recommended": _num("recommended_qty"),
    "lead_time":   _num("lead_time_days"),
    "moq":         _num("moq"),
    "abc_xyz":     lambda i: i.get("abc_xyz") or "ZZ",
    "value":       _num("inventory_value"),
}


def sort_status_items(items: list[dict], sort: str, order: Optional[str] = None) -> list[dict]:
    """Orders the (already filtered) status rows for a page.

    `urgency` is the service's own order. `decision` puts everything that needs
    a purchasing decision ahead of OK / SIN_DATOS rows (the simple view).
    `supplier_urgency` keeps each supplier's rows together, suppliers holding the
    most urgent product first, so a page boundary never scatters a group. Column
    sorts take `order`; with `order` omitted the original defaults hold
    (coverage ascending, value and recommended descending).
    """
    if sort == "urgency":
        return items
    if sort == "decision":
        return sorted(items, key=lambda i: i["signal"] in ("OK", "SIN_DATOS"))
    if sort == "supplier_urgency":
        best: dict[str, int] = {}
        for i in items:
            k = i.get("supplier") or ""
            best[k] = min(best.get(k, 99), _SIGNAL_PRIORITY.get(i["signal"], 99))
        return sorted(items, key=lambda i: (best[i.get("supplier") or ""],
                                            (i.get("supplier") or "").casefold(),
                                            i.get("supplier") or ""))
    if order is None:
        if sort == "coverage":
            return sorted(items, key=lambda i: (i.get("coverage_days") is None, i.get("coverage_days") or 0))
        if sort == "value":
            return sorted(items, key=lambda i: -(i.get("inventory_value") or 0))
        if sort == "recommended":
            return sorted(items, key=lambda i: -(i.get("recommended_qty") or 0))
    by_sku = sorted(items, key=lambda i: str(i.get("sku") or ""))   # stable tiebreak, always ascending
    return sorted(by_sku, key=_COLUMN_SORT_KEYS[sort], reverse=(order == "desc"))


# ── CRUD ──────────────────────────────────────────────────────────────────────

def upsert_stock(
    tenant_id: str,
    sku: str,
    data: dict,
    conn: Optional[Any] = None,
    source: str = SOURCE_USER,
) -> dict:
    """
    `conn`: optional shared connection from db.connection.transaction(). When
    provided, every DB call this function makes runs on THAT connection and
    does not commit — the caller's transaction() commits once for the whole
    block (used by reception_service.receive_po to make a reception
    atomic). When omitted (the default), behavior is exactly as before: each
    DB call opens its own pooled connection and auto-commits immediately.

    `source`: WHO supplied these values, one of backend.inventory.defaults'
    VALUE_SOURCES. Only the provenance columns of the fields actually present in
    `data` are stamped, so a reception that updates current_stock never claims
    authorship of the lead time. Defaults to 'user' because this function is the
    chokepoint every human-driven write path funnels through; the dataset sync
    and the CSV import pass 'file' explicitly.

    This stamp is the whole point of the provenance migration: with
    `lead_time_days INT NOT NULL DEFAULT 15` alone, a SKU the buyer deliberately
    set to 15 and a SKU nobody ever opened were the same row. Now the first
    reports 'user' and the second 'default', and the explanation stops claiming
    a lead time was configured when it was assumed.
    """
    # A SKU of nothing but spaces is not a SKU. `PUT /inventory/stock/%20%20%20`
    # answered 200 and left a row whose code renders as nothing at all: it
    # cannot be found in the list, cannot be searched for, and cannot be deleted
    # from the UI. Refused at the chokepoint every write path funnels through,
    # so the bulk import and the transfer path get the same answer as the
    # screen. Non-blank SKUs are NOT trimmed — that would silently merge
    # " SKU-1 " into an existing "SKU-1" and take its stock with it.
    if not str(sku or "").strip():
        raise AppError("sku_blank", "SKU cannot be blank", status_code=422)

    allowed = {
        "display_name", "current_stock", "min_stock",
        "lead_time_days", "unit_cost", "moq", "supplier", "notes",
        "service_level",
        "sale_price", "category", "family", "brand", "unit_of_measure", "barcode",
        "warehouse", "case_pack", "unit_volume_m3", "unit_weight_kg", "shelf_life_days",
    }

    # warehouse is NOT NULL with a DB default of 'principal', but the ON CONFLICT
    # target now includes it, so the INSERT must always supply a value.
    if "warehouse" not in data:
        data = {**data, "warehouse": "principal"}

    safe = {k: v for k, v in data.items() if k in allowed}
    if not safe:
        raise ValueError("No valid fields to update")
    # 0 means "does not expire" (the column holds NULL, never 0).
    if "shelf_life_days" in safe and not safe["shelf_life_days"]:
        safe["shelf_life_days"] = None

    # Numeric floor guard — mirrors the _DATASET_STOCK_MIN sanitization applied
    # in sync_stock_from_dataset. upsert_stock is the one chokepoint every
    # direct (non-HTTP) caller (bulk_upsert, receive_po, demo/seed scripts)
    # funnels through; PUT/PATCH /stock already reject out-of-range values via
    # Pydantic's ge=0, but a direct call bypasses that entirely. Without this,
    # a 0/negative lead_time_days/current_stock/moq would corrupt the
    # reorder-point math the same way an unvalidated dataset column would (see
    # _DATASET_STOCK_MIN's docstring above). Out-of-range fields are dropped
    # (not the whole call rejected) so a partially-bad payload still saves the
    # fields that are valid, same graceful-degradation behavior as the sync path.
    for col, floor in _DATASET_STOCK_MIN.items():
        if col not in safe or safe[col] is None:
            continue
        try:
            numeric_val = float(safe[col])
        except (TypeError, ValueError):
            continue
        if numeric_val < floor:
            log.warning(
                "upsert_stock: dropped out-of-range %s=%r (floor=%s) sku=%s tenant=%s",
                col, safe[col], floor, sku, tenant_id,
            )
            del safe[col]
    if not safe:
        raise ValueError("No valid fields to update")

    # CHOKEPOINT: max_skus and max_locations must be enforced here, not
    # per-caller. Every write path (PUT /stock, PATCH /stock, POST /bulk,
    # receive_po, dataset sync, demo/seed scripts) funnels through this
    # function before it can create a new (tenant_id, sku, warehouse) row and
    # auto-create a warehouse via _ensure_warehouse below. Checking per-caller
    # was whack-a-mole — PATCH /stock/{sku} was missed for BOTH limits because
    # it 404-checks get_stock() without a warehouse filter, so it never knew
    # the target (sku, warehouse) pair was new. This runs BEFORE any
    # INSERT/UPDATE for this row, so a blocked call leaves the DB completely
    # unchanged (no partial write).
    from backend.entitlements.service import enforce_limit
    from backend.inventory import warehouse_service as wh_svc
    # Normalize-at-write, BEFORE the max_locations check below: ' norte ' must
    # resolve to an existing 'Norte' so it neither counts as a new location
    # nor creates case-variant duplicate warehouse/stock rows. This also
    # canonicalizes the name _ensure_warehouse (only reachable through here)
    # auto-creates further down.
    safe["warehouse"] = wh_svc.resolve_canonical_name(tenant_id, safe["warehouse"])
    # These chokepoint reads intentionally do NOT take `conn`: warehouse_service
    # is a separate module this fix doesn't own, and count_stock's role here is
    # only a pre-write sanity check, not a value this call's own writes below
    # depend on for correctness. When receive_po calls this inside a
    # transaction(), the outer pre-checks in receive_po already enforced the
    # limits for the WHOLE batch of writes before the transaction opened, so
    # this per-row check staying on its own connection is redundant-but-safe,
    # not a bypass.
    is_new_row = not get_stock(tenant_id, sku, warehouse=safe["warehouse"], conn=conn)
    # Only a SKU the tenant stocks nowhere yet adds to `max_skus` (distinct
    # SKUs, see `count_stock`); the same SKU in another warehouse does not.
    if is_new_row and not get_stock(tenant_id, sku, conn=conn):
        # On `conn` when there is one: under a limit_guard, the count, the check
        # and the INSERT below are one transaction holding one lock, which is
        # the only arrangement in which this ceiling actually holds. Without a
        # conn it degrades to the old read-then-write, which is correct for one
        # caller at a time and beatable by two.
        enforce_limit(tenant_id, "max_skus", count_stock(tenant_id, conn=conn), conn=conn)
    if not wh_svc.get_warehouse_by_name(tenant_id, safe["warehouse"]):
        enforce_limit(tenant_id, "max_locations", wh_svc.count_warehouses(tenant_id),
                      conn=conn)

    # Stamp provenance for exactly the tracked fields this call actually writes.
    # Added to `safe` (not written separately) so the value and its provenance
    # land in the SAME statement — they can never disagree, not even if the
    # process dies between two writes.
    from backend.inventory.defaults import PROVENANCE_FIELDS, VALUE_SOURCES
    from backend.inventory.stock_defaults_service import _provenance_column

    if source not in VALUE_SOURCES:
        raise ValueError(f"source must be one of {sorted(VALUE_SOURCES)}")
    for field in PROVENANCE_FIELDS:
        if field in safe:
            safe[_provenance_column(field)] = source

    cols   = ", ".join(safe.keys())
    values = list(safe.values())
    phs    = ", ".join(["%s"] * len(safe))
    # warehouse is the conflict target, never itself assignable in the update
    # clause; when it's the ONLY field supplied, upd_parts is empty and the
    # SET clause must fall back to just touching updated_at (an empty
    # "SET , updated_at = NOW()" is a SQL syntax error).
    upd_parts = [f"{k} = EXCLUDED.{k}" for k in safe if k != "warehouse"]
    upd = (", ".join(upd_parts) + ", ") if upd_parts else ""

    execute(
        f"""INSERT INTO inventory_stock (tenant_id, sku, {cols}, updated_at)
            VALUES (%s, %s, {phs}, NOW())
            ON CONFLICT (tenant_id, sku, warehouse) DO UPDATE
            SET {upd}updated_at = NOW()""",
        (tenant_id, sku, *values),
        conn=conn,
    )
    _ensure_warehouse(tenant_id, safe["warehouse"], conn=conn)

    row = get_stock(tenant_id, sku, warehouse=safe["warehouse"], conn=conn)

    # Auto-snapshot when current_stock is updated, stamped with the warehouse
    # the level belongs to — `safe["warehouse"]` is the canonical name this
    # write landed on, not the spelling the caller sent.
    if "current_stock" in safe and row:
        _record_snapshot(tenant_id, sku, float(safe["current_stock"]), conn=conn,
                         warehouse=safe["warehouse"])

    return row


def _ensure_warehouse(tenant_id: str, name: str, conn: Optional[Any] = None) -> None:
    """Auto-create a `warehouses` row the first time a warehouse name is seen for
    this tenant. Best-effort: a warehouse-insert hiccup must never fail the
    stock write it's attached to.

    `name` is expected to already be canonical: the only caller (upsert_stock)
    runs it through warehouse_service.resolve_canonical_name before the
    chokepoint checks, so a case-variant of an existing warehouse never
    reaches this INSERT.

    `conn`: see upsert_stock's docstring — when provided, runs on the caller's
    shared transaction connection instead of its own auto-committing one.
    """
    try:
        # is_default on the tenant's FIRST warehouse, decided inside the same
        # statement so this stays one round-trip on the stock-write path. Without
        # it every row kept is_default = false and "which is the default" fell
        # through to name precedence — an answer that moves when a warehouse is
        # renamed. See warehouse_service.create_warehouse for the other path.
        execute(
            "INSERT INTO warehouses (tenant_id, name, is_default) "
            "SELECT %s, %s, NOT EXISTS ("
            "    SELECT 1 FROM warehouses WHERE tenant_id = %s"
            ") "
            "ON CONFLICT (tenant_id, name) DO NOTHING",
            (tenant_id, name, tenant_id),
            conn=conn,
        )
    except Exception as e:
        log.warning("_ensure_warehouse: failed to upsert warehouse=%s tenant=%s err=%s", name, tenant_id, e)


def count_stock(tenant_id: str, conn: Optional[Any] = None) -> int:
    """How many distinct SKUs the tenant stocks — what the `max_skus` ceiling
    counts. Distinct SKUs, not (sku, warehouse) rows (supply-chain program,
    task 8): 5,000 products in 40 stores are 5,000 SKUs, not 200,000.

    `conn` matters when this count is about to be enforced as a ceiling: it
    has to be read on the same connection that holds the tenant's limit_guard
    lock and will perform the write, or the count and the write are two
    different moments again."""
    row = query_one(
        "SELECT COUNT(DISTINCT sku) AS c FROM inventory_stock WHERE tenant_id = %s",
        (tenant_id,), conn=conn,
    )
    return row["c"] if row else 0


def new_skus(existing_keys: set, candidate_keys) -> set:
    """The SKUs among `candidate_keys` ((sku, warehouse) pairs about to be
    written) that the tenant does not stock in ANY warehouse yet — what a
    write adds to the `max_skus` count. A known SKU in a new warehouse adds
    nothing (see `count_stock`)."""
    known = {sku for sku, _ in existing_keys}
    return {sku for sku, _ in candidate_keys} - known


def list_stock_keys(tenant_id: str, conn: Optional[Any] = None) -> set:
    """(sku, warehouse) pairs already present for this tenant — the same
    conflict target `upsert_stock` writes to, used to tell how many rows a
    bulk import would actually ADD (vs. update in place).

    `conn` when the answer is about to be enforced as a ceiling: read outside
    the lock, "how many of these are new" is already stale by the time it is
    checked."""
    rows = query(
        "SELECT sku, warehouse FROM inventory_stock WHERE tenant_id = %s",
        (tenant_id,), conn=conn,
    )
    return {(r["sku"], r["warehouse"]) for r in rows}


def list_stock_warehouses(
    tenant_id: str, sku: str, conn: Optional[Any] = None
) -> list[str]:
    """Every warehouse this SKU actually has a stock row in, ordered.

    Exists because "does this SKU exist?" and "which row am I about to write?"
    are two different questions, and PATCH /stock/{sku} used to answer the
    second with the first: it 404-checked `get_stock()` with no warehouse
    filter — which finds the row wherever it lives — and then wrote through
    `upsert_stock`, which falls back to `principal` when no warehouse is
    supplied. A SKU that only lived in 'Norte' therefore passed the existence
    check on the Norte row and CREATED a second row in 'principal'. The Norte
    row stayed put, the consolidated view summed both, and the coverage the
    semáforo reads was inflated by units that do not exist — a SKU that should
    have read PEDIR_YA reads OK and never gets bought.
    """
    rows = query(
        "SELECT warehouse FROM inventory_stock WHERE tenant_id = %s AND sku = %s "
        "ORDER BY warehouse",
        (tenant_id, sku),
        conn=conn,
    )
    return [r["warehouse"] for r in rows]


def get_stock(
    tenant_id: str, sku: str, warehouse: Optional[str] = None, conn: Optional[Any] = None
) -> Optional[dict]:
    """
    `conn`: see upsert_stock's docstring — pass the transaction() connection
    to read back a row this SAME transaction just wrote (needed because an
    uncommitted write is invisible to any other connection).
    """
    if warehouse is not None:
        return query_one(
            "SELECT * FROM inventory_stock WHERE tenant_id = %s AND sku = %s AND warehouse = %s",
            (tenant_id, sku, warehouse),
            conn=conn,
        )
    return query_one(
        "SELECT * FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
        (tenant_id, sku),
        conn=conn,
    )


def list_stock(tenant_id: str) -> list[dict]:
    return query(
        "SELECT * FROM inventory_stock WHERE tenant_id = %s ORDER BY sku",
        (tenant_id,),
    )


def list_stock_page(
    tenant_id: str, limit: int = 50, offset: int = 0,
    q: Optional[str] = None, warehouse: Optional[str] = None,
) -> dict:
    """One page of stock rows. `total` counts the filtered set, so a screen can
    say "51-100 of 4,812" without having loaded the other 4,700."""
    where, params = "tenant_id = %s", [tenant_id]
    if q and q.strip():
        where += " AND (sku ILIKE %s OR display_name ILIKE %s OR category ILIKE %s OR supplier ILIKE %s)"
        like = f"%{q.strip()}%"
        params += [like, like, like, like]
    if warehouse:
        where += " AND warehouse = %s"
        params.append(warehouse)
    rows = query(
        f"SELECT * FROM inventory_stock WHERE {where} ORDER BY sku, warehouse LIMIT %s OFFSET %s",
        (*params, limit, offset),
    )
    total = query_one(f"SELECT COUNT(*) AS n FROM inventory_stock WHERE {where}", tuple(params))
    return {"items": rows, "total": int(total["n"]) if total else 0,
            "limit": limit, "offset": offset}


def delete_stock(tenant_id: str, sku: str) -> None:
    execute(
        "DELETE FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
        (tenant_id, sku),
    )


def _tenant_zone(tenant_id: str):
    """The tenant's tzinfo (never raises — falls back to the default zone).
    Imported lazily: the reader lives in the API layer."""
    from backend.api.v1.timezone import zoneinfo_of
    return zoneinfo_of(tenant_id)


def tenant_today(tenant_id: str, now: Optional[datetime] = None) -> date:
    """The tenant's calendar day — the one clock the semáforo reads.

    `today` used to be the SERVER's local date while an order's `ordered_at`
    was its UTC date: on a UTC server a Costa Rican order placed at 9 pm was
    dated tomorrow, and from 6 pm on `today` had already rolled over, so an
    arrival could be judged a day off (Wave A polish, Task 1 minor). Both are
    the tenant's calendar date now (`api/v1/timezone.py`, default Costa Rica).
    """
    now = now or clock.now()
    return now.astimezone(_tenant_zone(tenant_id)).date()


def get_incoming_detail(tenant_id: str) -> list[dict]:
    """THE definition of "stock already on its way" — one row per open source.

    Every consumer (the semáforo's recommended quantity, /compras, /inventario,
    the optimizer's opening position, the daily alerts and the exports) reads
    this through `get_incoming_qty`, so there is exactly one rule:

      · Purchase orders: every line the buyer ordered ('approved'/'modified')
        on a PO that can still take goods in (`RECEIVABLE_STATES`: pending,
        partial, not_received), counting only what has NOT arrived yet
        (final_qty − received_qty, never below 0 per line).
      · Transfers in transit from another of the tenant's own warehouses,
        credited to the DESTINATION only (the origin already lost the units at
        send time inside `transfer_service.create_transfer`'s transaction).

    Whether the PO was ever *sent through StockAI* (`sent_at`) is deliberately
    NOT part of the rule. It used to be: only POs stamped by the in-app send
    counted. But the everyday path is "Descargar orden de compra" — a CSV the
    buyer mails or WhatsApps from their own phone — which never stamps
    `sent_at`. Mobile QA, 2026-10-01: 426 units of SKU-001 on OC-000001/2,
    downloaded and pending, and the panel still said "Pedir pronto, 63
    unidades". The buyer orders the same units twice, which is real money.
    /pedidos, the reception nudge and the overdue list (`get_overdue_receptions`)
    already treated a generated PO as a commitment — this was the one reader
    that disagreed with them.

    `not_received` stays included: it means "nothing had arrived when I
    looked", not "this will never arrive".

    A CANCELLED PO (`cancelled_at` set, `po_cancel_service`) is not on its way
    and never counts, whatever its reception status says.

    A line LONG overdue stops counting (business audit 2026-12-07): a PO weeks
    past its expected arrival used to reduce the next order in full forever, so
    a supplier who will never deliver hid a real need. A line keeps counting
    while it is late by up to its own lead time again, and drops out after
    that — see `incoming_split` for the rule and `get_incoming_excluded` for
    the lines it left out (the status rows name them).

    Rows: {sku, warehouse, qty, kind: 'po'|'transfer', reference, source_id}.
    `reference` is the human order number (OC-000123) for a PO and the origin
    warehouse for a transfer.
    """
    return incoming_split(tenant_id)[0]


def get_incoming_excluded(tenant_id: str) -> list[dict]:
    """Open PO lines `get_incoming_detail` no longer counts because they are
    overdue by more than their own lead time. See `incoming_split`."""
    return incoming_split(tenant_id)[1]


def incoming_split(
    tenant_id: str, now: Optional[datetime] = None,
) -> tuple[list[dict], list[dict]]:
    """(counted, excluded): the open sources `get_incoming_detail` counts, and
    the open PO lines it leaves out for being long overdue.

    The rule, per PO line, with the same clock and lead time the overdue list
    uses (`reception_service.get_overdue_receptions`):

      expected arrival = the date the supplier promised and a person accepted
                         (`po_confirmation_service`), when there is one; else
                         `order_clock(po)` + the supplier's effective lead time
                         (`reception_service._effective_lead_time`);
      cut-off          = expected arrival + that same lead time.

    Past the cut-off the line stops counting as incoming. "Late by a few days"
    is normal and still on its way; late by a whole lead time again means the
    supplier is not going to deliver on any schedule the plan can trust, and
    the need it was hiding is real. Receiving or cancelling the PO keeps
    working exactly as before (it leaves the open set either way).

    A line without a supplier has no lead time of its own and no overdue
    verdict anywhere (the overdue list skips it too), so it keeps counting.
    Transfers between the tenant's own warehouses are not touched.

    Excluded rows: {sku, warehouse, qty, kind: 'po', reference, source_id,
    supplier, expected_arrival (ISO date), days_late, lead_time_days}.

    Counted rows also carry what decides WHEN they land, for the semáforo's
    inventory position (`incoming_due_within`): a PO row has `ordered_at`
    (ISO date of `order_clock`) and `promised_arrival` (the accepted promise,
    ISO date, or None) — lines of one PO with different promises are separate
    rows; a transfer row has `expected_arrival` (ISO date, or None for one
    sent before the lane froze it).
    """
    from backend.inventory import po_confirmation_service as confirm_svc
    from backend.inventory.reception_service import (
        RECEIVABLE_STATES, effective_lead_times, order_clock)
    from backend.inventory.roi_service import format_po_number
    from backend.inventory.warehouse_service import DEFAULT_WAREHOUSE

    now = now or clock.now()
    # Calendar dates below are the TENANT's (see `tenant_today`), the same
    # clock the semáforo compares them with.
    tz = _tenant_zone(tenant_id)
    out: list[dict] = []
    excluded: list[dict] = []

    # A PO whose approval was REJECTED is not on its way (task 8): rejecting
    # does not cancel the order (`po_approval_service`), and it cannot be sent
    # (`assert_sendable`), so its units used to hold the next order down for
    # nothing. Pending or approved approvals still count — the buyer committed.
    lines = query(
        """SELECT poi.id AS item_id, poi.sku, poi.warehouse, poi.supplier,
                  pol.id AS po_log_id, pol.po_number, pol.generated_at, pol.sent_at,
                  COALESCE(poi.final_qty, 0) AS final_qty,
                  COALESCE(poi.received_qty, 0) AS received_qty
             FROM inventory_po_items poi
             JOIN inventory_po_log pol ON pol.id = poi.po_log_id
            WHERE poi.tenant_id = %s
              AND pol.tenant_id = %s
              AND pol.reception_status IN %s
              AND pol.cancelled_at IS NULL
              AND COALESCE(pol.approval_status, '') <> 'rejected'
              AND poi.status IN ('approved', 'modified')
              AND poi.final_qty > COALESCE(poi.received_qty, 0)
            ORDER BY pol.po_number NULLS LAST, pol.id, poi.sku, poi.id""",
        (tenant_id, tenant_id, tuple(RECEIVABLE_STATES)),
    )
    po_ids = sorted({r["po_log_id"] for r in lines})
    # What the supplier said it will really send, once the answer binds: a
    # declined line is 0, an accepted change to fewer units is that quantity
    # (`po_confirmation_service.supplier_line_caps`). Pending = that, never
    # more than ordered, minus what already arrived.
    caps = confirm_svc.supplier_line_caps(tenant_id, po_ids) if lines else {}
    for r in lines:
        ordered = float(r["final_qty"])
        if r["item_id"] in caps:
            ordered = min(ordered, caps[r["item_id"]])
        r["qty"] = max(0.0, ordered - float(r["received_qty"]))
    lines = [r for r in lines if float(r["qty"] or 0) > 0]
    accepted = (confirm_svc.accepted_promises(
        tenant_id, sorted({r["po_log_id"] for r in lines})) if lines else {})
    # Every supplier's effective lead time in one batch (task 8), not one
    # lookup per supplier inside the loop.
    lead_by_supplier = {
        key: float(days) for key, (days, _src) in effective_lead_times(
            tenant_id, {(r.get("supplier") or "").strip() for r in lines
                        if (r.get("supplier") or "").strip()}).items()}

    # One row per (PO, sku, warehouse), as before; insertion order keeps the
    # PO-number order of the query.
    counted_rows: dict[tuple, dict] = {}
    excluded_rows: dict[tuple, dict] = {}
    for r in lines:
        qty = float(r["qty"])
        po_log_id = str(r["po_log_id"])
        warehouse = r["warehouse"] or DEFAULT_WAREHOUSE
        supplier = (r.get("supplier") or "").strip()
        started = order_clock(r)
        promised = ((accepted.get((r["po_log_id"], supplier)) or {}).get(r["item_id"])
                    if supplier else None)
        key = (po_log_id, r["sku"], warehouse, promised)
        base = {
            "sku": r["sku"],
            "warehouse": warehouse,
            "kind": "po",
            "reference": format_po_number(r["po_number"], po_log_id),
            "source_id": po_log_id,
        }
        stale = None
        if supplier and started is not None:
            lead_time = lead_by_supplier[supplier_key(supplier)]
            expected = started + timedelta(days=lead_time)
            if promised is not None:
                expected = datetime.combine(promised, datetime.min.time(), tzinfo=timezone.utc)
            if now > expected + timedelta(days=lead_time):
                stale = {
                    "supplier": supplier,
                    "expected_arrival": expected.date().isoformat(),
                    "days_late": (now - expected).days,
                    "lead_time_days": round(lead_time, 1),
                }
        if stale is None:
            row = counted_rows.setdefault(key, {
                **base, "qty": 0.0,
                "ordered_at": (started.astimezone(tz).date().isoformat()
                               if started is not None else None),
                "promised_arrival": promised.isoformat() if promised is not None else None,
            })
            row["qty"] += qty
        else:
            row = excluded_rows.setdefault(key, {**base, "qty": 0.0, **stale})
            row["qty"] += qty
            row["days_late"] = max(row["days_late"], stale["days_late"])
    out.extend(counted_rows.values())
    excluded.extend(excluded_rows.values())

    for r in query(
        """SELECT tri.sku, trl.to_warehouse AS warehouse, trl.id AS transfer_id,
                  trl.from_warehouse, trl.expected_arrival,
                  SUM(GREATEST(tri.qty_sent - COALESCE(tri.qty_received, 0), 0)) AS qty
             FROM inventory_transfer_items tri
             JOIN inventory_transfer_log trl ON trl.id = tri.transfer_id
            WHERE tri.tenant_id = %s
              AND trl.status IN ('in_transit', 'partial')
            GROUP BY tri.sku, trl.to_warehouse, trl.id, trl.from_warehouse,
                     trl.expected_arrival
            ORDER BY trl.id""",
        (tenant_id,),
    ):
        qty = float(r["qty"] or 0)
        if qty > 0:
            out.append({
                "sku": r["sku"],
                "warehouse": r["warehouse"] or DEFAULT_WAREHOUSE,
                "qty": qty,
                "kind": "transfer",
                "reference": r["from_warehouse"],
                "source_id": str(r["transfer_id"]),
                "expected_arrival": (_tenant_date(r["expected_arrival"], tz)
                                     if r.get("expected_arrival") else None),
            })

    return out, excluded


def _tenant_date(value, tz) -> str:
    """ISO calendar date of a stored instant in the tenant's zone; a naive
    value (a DATE column, or a timestamp without zone) is taken as is."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(tz).date().isoformat()
    return (value.date() if isinstance(value, datetime) else value).isoformat()


def incoming_due_within(
    detail: list[dict], today: date, lead_time_days: float, protection_days: float,
) -> float:
    """Units of `detail` (counted `incoming_split` rows of ONE sku, or one
    (sku, warehouse)) expected to land within `protection_days` of `today`:
    the part of "already on its way" that belongs in the inventory position
    the semáforo judges.

    Expected arrival, per row: the accepted promise when there is one; else
    the order date + `lead_time_days`, the lead time the semáforo uses for
    this SKU; a transfer's frozen `expected_arrival`. A row with no date at
    all (a transfer sent before the lane froze it) is in transit between the
    company's own warehouses and counts. A late row that `incoming_split`
    still counts is due now, so it counts too.

    Why the cut. The position used to be the shelf alone, so a SKU with 50
    units and 300 landing tomorrow read PEDIR_YA in the 8:00 email, the
    morning briefing and the stockout webhook (supply-chain audit
    2026-12-13, S3). Counting every open order instead would let an order
    expected in two months silence an alert about next week: units that land
    after the protection interval cannot protect it.
    """
    horizon = today + timedelta(days=max(0.0, float(protection_days)))
    due = 0.0
    for d in detail:
        expected: Optional[date] = None
        if d.get("kind") == "po":
            if d.get("promised_arrival"):
                expected = date.fromisoformat(d["promised_arrival"])
            elif d.get("ordered_at"):
                expected = (date.fromisoformat(d["ordered_at"])
                            + timedelta(days=float(lead_time_days)))
        elif d.get("expected_arrival"):
            expected = date.fromisoformat(d["expected_arrival"])
        if expected is None or expected <= horizon:
            due += float(d["qty"])
    return due


def excluded_by_key(excluded: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """{(sku, warehouse): [{reference, qty, days_late, expected_arrival,
    supplier}, ...]} — the long-overdue lines the status row names."""
    out: dict[tuple[str, str], list[dict]] = {}
    for d in excluded:
        out.setdefault((d["sku"], d["warehouse"]), []).append({
            "reference": d["reference"],
            "qty": round(float(d["qty"]), 2),
            "days_late": int(d["days_late"]),
            "expected_arrival": d["expected_arrival"],
            "lead_time_days": d["lead_time_days"],
            "supplier": d["supplier"],
        })
    return out


def sum_incoming(detail: list[dict]) -> dict[tuple[str, str], float]:
    """Collapse `get_incoming_detail` rows to {(sku, warehouse): qty}."""
    incoming: dict[tuple[str, str], float] = {}
    for d in detail:
        key = (d["sku"], d["warehouse"])
        incoming[key] = incoming.get(key, 0.0) + float(d["qty"])
    return incoming


def incoming_sources_by_key(
    detail: list[dict],
) -> dict[tuple[str, str], list[dict]]:
    """{(sku, warehouse): [{kind, reference, qty}, ...]} — what the screen
    prints next to the quantity ("426 en camino: OC-000001, OC-000002").

    One entry per order: `incoming_split` keeps the lines of one PO with
    different accepted promises as separate rows (they land on different
    days, which the position needs), and the list used to name that PO once
    per promise. Their quantities are summed here, in first-seen order."""
    out: dict[tuple[str, str], list[dict]] = {}
    seen: dict[tuple, dict] = {}
    for d in detail:
        key = (d["sku"], d["warehouse"])
        order = (key, d["kind"], d.get("source_id") or d["reference"])
        if order in seen:
            seen[order]["qty"] = round(seen[order]["qty"] + float(d["qty"]), 2)
            continue
        entry = {"kind": d["kind"], "reference": d["reference"],
                 "qty": round(float(d["qty"]), 2)}
        seen[order] = entry
        out.setdefault(key, []).append(entry)
    return out


def get_incoming_qty(tenant_id: str) -> dict[tuple[str, str], float]:
    """Units already on their way, per (sku, warehouse). The rule lives in
    `get_incoming_detail`; this is its per-key total."""
    return sum_incoming(get_incoming_detail(tenant_id))


# Dataset columns we recognize as inventory data when present in an uploaded file.
_DATASET_STOCK_FLOAT_COLS = {"current_stock", "min_stock", "unit_cost", "moq", "service_level", "sale_price"}
_DATASET_STOCK_INT_COLS   = {"lead_time_days"}
_DATASET_STOCK_STR_COLS   = {"supplier", "notes", "display_name", "category", "family", "brand", "unit_of_measure", "barcode"}
_DATASET_STOCK_COLS = _DATASET_STOCK_FLOAT_COLS | _DATASET_STOCK_INT_COLS | _DATASET_STOCK_STR_COLS

# Minimum valid value per numeric dataset column, mirroring the ge=0/ge=1
# bounds StockUpsert/StockPatch enforce on every OTHER inventory write path
# (PUT /stock, PATCH /stock, POST /bulk). sync_stock_from_dataset is the one
# path that parses a numeric column straight out of a user's sales-history
# file with no Pydantic validation in front of it — without this floor, a
# stray 0 in a "lead_time_days" column would collapse every _calc_signal
# threshold to 0 (every lead-time multiple is 0), permanently misreporting
# the SKU as SOBRESTOCK regardless of real coverage and silently hiding a
# stockout risk. A stray negative current_stock/moq would similarly corrupt
# the reorder-point math. Columns not listed here (e.g. service_level) have
# no hard floor: an out-of-range value just falls back to the default z-score
# (see get_inventory_status), which is a documented, harmless fallback.
_DATASET_STOCK_MIN = {
    "current_stock": 0.0, "min_stock": 0.0, "unit_cost": 0.0, "sale_price": 0.0,
    "moq": 1.0, "lead_time_days": 1,
}


# Quick Start wizard field -> inventory_stock column. The wizard collects these
# under CANONICAL_FIELDS names ("inventory", "lead_time", "cost", "price") while
# inventory_stock stores them under its own. Nothing translated between the two,
# so for every canonical_v1 session — i.e. the whole onboarding path — this sync
# read the file looking for column names the wizard never produces and seeded
# nothing. Verified on a completed training whose mapping had price mapped:
# inventory_stock came out with 0 rows.
_CANONICAL_TO_STOCK = {
    "inventory": "current_stock",
    "lead_time": "lead_time_days",
    "cost":      "unit_cost",
    "price":     "sale_price",
}


def _mapped_canonical_columns(canonical_mapping: Optional[dict]) -> dict:
    """{canonical column -> stock column} for fields the user ACTUALLY mapped.

    The filter is the whole point, not a nicety. `apply_canonical_defaults`
    broadcasts a default into every unmapped canonical column — inventory 0,
    lead_time 7 — so those columns are always present in the DataFrame. Reading
    them unconditionally would write current_stock=0 across the entire catalogue
    of every tenant and fire PEDIR_YA on all of it. A field counts only when the
    mapping names a real source column for it.
    """
    if not canonical_mapping:
        return {}
    return {
        field: stock_col
        for field, stock_col in _CANONICAL_TO_STOCK.items()
        if canonical_mapping.get(field)
    }


def sync_stock_from_dataset(
    tenant_id: str,
    df,
    group_col: Optional[str],
    date_col: str,
    canonical_mapping: Optional[dict] = None,
    store_col: Optional[str] = None,
    report: Optional[dict] = None,
) -> int:
    """
    If the uploaded dataset contains recognized inventory columns (current_stock,
    lead_time_days, unit_cost, moq, supplier, notes, display_name,
    min_stock, service_level), seed/update inventory_stock with the most
    recent value per SKU. This is what lets a Quick Start upload actually
    control what /inventory shows, instead of /inventory silently falling back
    to whatever was entered manually in a previous session.

    `store_col`: the mapped store column, when the session has one. For a SKU
    sold in several stores, its stock is the SUM of each store's latest stock
    reading — the latest single row is one store's shelf, and buying the
    network's demand against it over-orders. `report`, when given, is filled
    with what that did (see `stock_summed_over_stores`), for the run findings.
    """
    from fastapi import HTTPException
    from backend.dataframes.stock import last_row_per_group, stock_summed_over_stores

    # Pandas extraction lives at the boundary: latest row per SKU with raw
    # (unfloored) values, NaN cells dropped. Empty / no-recognized-columns
    # datasets come back as [].
    canonical_cols = _mapped_canonical_columns(canonical_mapping)
    # A file whose own header already says "current_stock" keeps winning: the
    # canonical alias is only consulted for a field the native name did not
    # supply, so this can add data but never override it.
    wanted = set(_DATASET_STOCK_COLS) | set(canonical_cols)
    raw_entries = last_row_per_group(df, group_col, date_col, wanted)

    # Several stores per SKU: replace the one-store stock with the network's.
    # Which column carries the stock follows the same precedence as above.
    stock_src = None
    if df is not None and "current_stock" in getattr(df, "columns", []):
        stock_src = "current_stock"
    elif df is not None and "inventory" in canonical_cols and "inventory" in df.columns:
        stock_src = "inventory"
    if store_col and stock_src:
        summed = stock_summed_over_stores(df, group_col, store_col, date_col, stock_src)
        if summed["by_sku"]:
            raw_entries = [
                (sku, {**raw, stock_src: summed["by_sku"][sku]}
                 if sku in summed["by_sku"] else raw)
                for sku, raw in raw_entries
            ]
            if report is not None:
                report.update({k: v for k, v in summed.items() if k != "by_sku"})

    # Resolve the per-SKU payload with the numeric floors up front (before the
    # max_skus check), exactly as before — only the pandas extraction moved out.
    entries: list[tuple[str, dict]] = []
    for sku, raw in raw_entries:
        data: dict = {}
        renamed = {
            canonical_cols[k]: v for k, v in raw.items()
            if k in canonical_cols and canonical_cols[k] not in raw
        }
        for col, val in {**renamed, **{k: v for k, v in raw.items()
                                       if k in _DATASET_STOCK_COLS}}.items():
            if col in _DATASET_STOCK_FLOAT_COLS:
                parsed_float = float(val)
                floor = _DATASET_STOCK_MIN.get(col)
                if floor is not None and parsed_float < floor:
                    continue
                data[col] = parsed_float
            elif col in _DATASET_STOCK_INT_COLS:
                parsed_int = int(val)
                floor = _DATASET_STOCK_MIN.get(col)
                if floor is not None and parsed_int < floor:
                    continue
                data[col] = parsed_int
            else:
                data[col] = str(val)
        if not data:
            continue
        entries.append((sku, data))

    if not entries:
        return 0

    # CHOKEPOINT (pre-loop): this is the PRIMARY way SKUs enter StockAI (Quick
    # Start upload), yet unlike PUT /stock and POST /bulk it had no max_skus
    # check at all — a Starter tenant could seed thousands of SKUs in one
    # upload. Computed BEFORE the loop, atomically over the WHOLE dataset, so
    # a blocked sync leaves inventory_stock completely unchanged rather than
    # inserting rows until the per-row upsert_stock chokepoint finally objects
    # partway through (mirrors POST /bulk's pre-loop max_locations/max_skus
    # checks). Dataset rows never carry an explicit warehouse (not in
    # _DATASET_STOCK_COLS), so every new key lands in "principal".
    existing_keys = list_stock_keys(tenant_id)

    # A price is not an inventory count.
    #
    # `current_stock` is NOT NULL DEFAULT 0, so CREATING a stock row for a SKU
    # whose dataset said nothing about stock materialises a 0 — and the semáforo
    # cannot tell that 0 from an empty shelf. Measured on a real upload: a file
    # whose only inventory-ish mapping was `precio_unitario` seeded 200 rows with
    # a sale_price and current_stock = 0, and every one of the 200 came out
    # "PEDIR YA" for a catalogue nobody had ever counted.
    #
    # So a row is only CREATED when the dataset says something about what is on
    # the shelf or how it is replenished. Price-only data still UPDATES a row
    # that already exists — that is useful and invents nothing.
    _STOCK_DEFINING = {"current_stock", "lead_time_days", "min_stock", "moq"}
    filtered: list[tuple[str, dict]] = []
    skipped_no_stock_signal = 0
    for sku, data in entries:
        if (sku, "principal") in existing_keys or (_STOCK_DEFINING & data.keys()):
            filtered.append((sku, data))
        else:
            skipped_no_stock_signal += 1
    if skipped_no_stock_signal:
        log.info(
            "sync_stock_from_dataset: %d SKU(s) not created — the file carried no "
            "stock, lead time, min stock or MOQ for them (tenant=%s)",
            skipped_no_stock_signal, tenant_id,
        )
    entries = filtered
    if not entries:
        return 0

    adding = new_skus(existing_keys, {(sku, "principal") for sku, _ in entries})
    from backend.entitlements.service import enforce_limit
    enforce_limit(tenant_id, "max_skus", count_stock(tenant_id), adding=len(adding))

    count = 0
    for sku, data in entries:
        try:
            # 'file' provenance: these values came off the user's upload, which
            # is their data — not our assumption — but also not something they
            # typed on the SKU card. The distinction matters for the copy: "el
            # lead time que venía en tu archivo" is a claim we can actually back.
            upsert_stock(tenant_id, sku, data, source=SOURCE_FILE)
            count += 1
        except HTTPException:
            # A plan-limit 403 from the per-row chokepoint must propagate, not
            # be swallowed as a skipped row — see the bare-except note this
            # replaces. The pre-loop check above should make this unreachable
            # in practice; this is defense in depth for future callers.
            raise
        except Exception as e:
            log.warning("sync_stock_from_dataset: skipped sku=%s err=%s", sku, e)
    return count


# Columns a re-import ALWAYS refreshes, even under only_fill_missing.
#
# current_stock is a measurement, not a configuration: refreshing it is the
# entire reason a distributor re-uploads their ERP export, and a stale quantity
# is strictly worse than a fresh one. Protecting it would have made
# only_fill_missing turn the stock importer into a no-op for every SKU that
# already exists — a silent failure worse than the overwrite it prevents.
# Everything else under only_fill_missing is protected: see _fields_to_fill.
_ALWAYS_REFRESHED_ON_IMPORT = frozenset({"current_stock"})


def _fields_to_fill(existing: Optional[dict], data: dict, source: str) -> dict:
    """The subset of `data` a fill-missing import is allowed to write.

    "Did the user set this?" is exactly what the provenance columns answer, so
    they are the decision input rather than a bare NULL check — which could not
    have worked anyway for lead_time_days / moq / service_level, since all three
    are NOT NULL with a schema default and are therefore *never* null.

      - a value whose `<field>_set_by` is 'user' survives a file import: a lead
        time the buyer corrected by hand in March must not be silently reverted
        by April's ERP export;
      - a value that came from a previous 'file' import, or that nobody ever set,
        IS refreshed — that is the import doing its job;
      - a write whose own source is 'user' (a human editing) may overwrite
        anything, so this guard never blocks the buyer themselves;
      - fields with no provenance column (supplier, category, notes, …) fall back
        to the plain "only if currently empty" rule.
    """
    if existing is None:
        return data

    from backend.inventory.defaults import PROVENANCE_FIELDS
    from backend.inventory.stock_defaults_service import _provenance_column

    out: dict = {}
    for field, value in data.items():
        if field in _ALWAYS_REFRESHED_ON_IMPORT or field == "warehouse":
            out[field] = value
            continue
        if field in PROVENANCE_FIELDS:
            owner = existing.get(_provenance_column(field))
            if owner == SOURCE_USER and source != SOURCE_USER:
                continue
            out[field] = value
            continue
        current = existing.get(field)
        if current is None or (isinstance(current, str) and not current.strip()):
            out[field] = value
    return out


def bulk_upsert(
    tenant_id: str,
    rows: list[dict],
    source: str = SOURCE_FILE,
    only_fill_missing: bool = False,
    failures: Optional[list[dict]] = None,
) -> int:
    """Upsert multiple SKUs from a CSV/bulk import. Returns count saved.

    `failures`, when a list is passed, collects one entry per row that was read
    from the file and did NOT reach the database: `{sku, warehouse, error}`.
    The count already shrank for those rows, so the number was never a lie —
    but "83 products imported" after a clean 120-row preview was the only
    signal the user got, and it named neither the 37 rows nor a reason
    (stability 11.34). The caller decides what to do with them; passing
    nothing keeps the old behaviour for every other caller.

    `source` defaults to 'file' because that is what this function is for — a
    stock CSV the user uploaded. Callers that are replaying values the user
    typed (none today) can override it.

    `only_fill_missing` makes a re-import additive: it fills what is unset and
    refreshes what a previous import set, but never overwrites a value the buyer
    edited by hand. Without it a monthly ERP re-export silently erases every
    manual correction accumulated since the last one — the same class of quiet
    data loss the provenance columns exist to make visible. Defaults to False so
    every existing caller behaves exactly as before.
    """
    from fastapi import HTTPException

    count = 0
    for row in rows:
        sku = row.get("sku", "").strip()
        if not sku:
            continue
        try:
            data = {k: v for k, v in row.items() if k != "sku"}
            if only_fill_missing:
                # Read the row ONCE here rather than inside upsert_stock: the
                # decision needs the provenance columns, and skipping the write
                # entirely when nothing survives the filter keeps updated_at
                # honest (an import that changed nothing did not touch the row).
                # Resolve the warehouse name the same way upsert_stock will, or
                # a case-variant (' norte ') would miss the existing row and be
                # treated as brand new — i.e. overwrite everything.
                from backend.inventory import warehouse_service as _wh_svc
                warehouse = _wh_svc.resolve_canonical_name(
                    tenant_id, data.get("warehouse") or "principal")
                data = _fields_to_fill(
                    get_stock(tenant_id, sku, warehouse=warehouse), data, source)
                if not {k for k in data if k != "warehouse"}:
                    continue
            upsert_stock(tenant_id, sku, data, source=source)
            count += 1
        except HTTPException:
            # A plan-limit 403 from the per-row chokepoint must propagate, not
            # be swallowed as a skipped row. The caller (POST /bulk) already
            # runs a pre-loop max_skus/max_locations check, so this should be
            # unreachable in practice — defense in depth for future callers.
            raise
        except Exception as e:
            log.warning("bulk_upsert: skipped sku=%s err=%s", sku, e)
            if failures is not None:
                # The reason is a CODE, not the driver's sentence: the exception
                # text is English prose from psycopg2 and would land on a
                # Spanish screen verbatim. The row and its warehouse are what
                # the user needs to find it in their file.
                # Same shape as every other row error in this channel
                # (`_row_error` in api/v1/inventory.py): a stable `code` the UI
                # renders through i18n, its params, and an English fallback.
                # The driver's own sentence is never the message — it is
                # English prose that would land on a Spanish screen verbatim.
                failures.append({
                    "row":    None,
                    "sku":    sku,
                    "code":   "inventory_import_row_write_failed",
                    "params": {"warehouse": (row.get("warehouse") or "").strip() or None},
                    "error":  "inventory_import_row_write_failed",
                })
    return count


# ── Stock snapshots ───────────────────────────────────────────────────────────

def _record_snapshot(
    tenant_id: str, sku: str, current_stock: float, conn: Optional[Any] = None,
    warehouse: Optional[str] = None,
) -> None:
    """Record a point-in-time stock level. Called automatically on upsert.

    `warehouse` is the location this level belongs to. It was missing until
    2026-09-16, and without it one SKU's rows were a single interleaved series
    across every warehouse (stability 11.15). Rows written before that carry
    NULL and are read as tenant-wide totals, which is what they are.

    `conn`: see upsert_stock's docstring.
    """
    try:
        execute(
            "INSERT INTO inventory_snapshots (tenant_id, sku, current_stock, warehouse) "
            "VALUES (%s, %s, %s, %s)",
            (tenant_id, sku, current_stock, warehouse),
            conn=conn,
        )
    except Exception as e:
        log.warning("snapshot record failed sku=%s: %s", sku, e)


def get_stock_history(
    tenant_id: str, sku: str, days: int = 30, warehouse: Optional[str] = None,
) -> list[dict]:
    """Stock snapshots for the last N days, oldest first.

    Two readings, and the difference is the whole point of 11.15:

    * `warehouse` given — only that location's rows, in the order they were
      written. A location's own history starts when the column landed
      (2026-09-16); older rows have no warehouse and are not attributed to one.
    * `warehouse` omitted — the TENANT-WIDE level, which is a sum across
      locations and not a list of their rows interleaved. Per-warehouse rows are
      collapsed to one value per location per day (the last of that day) and
      summed; legacy rows, which were already tenant-wide totals, join that
      series unchanged. Before this, principal at 500 and Norte at 20 produced
      `500, 20, 500, 20` and `_calc_demand_trend` read the difference as real
      consumption.
    """
    since = clock.now() - timedelta(days=days)

    if warehouse:
        rows = query(
            """SELECT current_stock, recorded_at
               FROM inventory_snapshots
               WHERE tenant_id = %s AND sku = %s AND recorded_at >= %s
                 AND warehouse = %s
               ORDER BY recorded_at ASC""",
            (tenant_id, sku, since, warehouse),
        )
        return [{"stock": r["current_stock"], "date": r["recorded_at"].isoformat()}
                for r in rows]

    return [{"stock": level, "date": at.isoformat()}
            for at, level in tenant_wide_history(tenant_id, sku, since)]


def get_stock_history_batch(
    tenant_id: str, skus: list[str], days: int = 14,
) -> dict[str, list[dict]]:
    """`get_stock_history(tenant_id, sku, days)` (tenant-wide reading) for MANY
    SKUs in three queries instead of three per SKU.

    The status pass used to call the single-SKU reader once per row: at 2,500
    SKUs that was 7,500 round trips and ~80% of the request. The per-SKU
    arithmetic is the very same `tenant_wide_daily_levels`, only fed from
    grouped rows, so each SKU's series is identical to the one-at-a-time answer
    (the equality is asserted in test_status_snapshot.py).
    """
    if not skus:
        return {}
    since = clock.now() - timedelta(days=days)
    wanted = list(dict.fromkeys(skus))

    rows_by_sku: dict[str, list[dict]] = {}
    for r in query(
        """SELECT sku, warehouse, current_stock, recorded_at
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at >= %s
             AND warehouse IS NOT NULL
           ORDER BY recorded_at ASC""",
        (tenant_id, wanted, since),
    ):
        rows_by_sku.setdefault(r["sku"], []).append(r)

    opening_by_sku: dict[str, dict[str, float]] = {}
    for r in query(
        """SELECT DISTINCT ON (sku, warehouse) sku, warehouse, current_stock
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at < %s
             AND warehouse IS NOT NULL
           ORDER BY sku, warehouse, recorded_at DESC""",
        (tenant_id, wanted, since),
    ):
        opening_by_sku.setdefault(r["sku"], {})[r["warehouse"]] = float(r["current_stock"])

    legacy_by_sku: dict[str, list[dict]] = {}
    for r in query(
        """SELECT sku, current_stock, recorded_at
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at >= %s
             AND warehouse IS NULL""",
        (tenant_id, wanted, since),
    ):
        legacy_by_sku.setdefault(r["sku"], []).append(r)

    out: dict[str, list[dict]] = {}
    for sku in wanted:
        points = tenant_wide_daily_levels(
            rows_by_sku.get(sku, []), opening_by_sku.get(sku, {}),
        ) + [(r["recorded_at"], float(r["current_stock"])) for r in legacy_by_sku.get(sku, [])]
        points.sort(key=lambda p: p[0])
        out[sku] = [{"stock": level, "date": at.isoformat()} for at, level in points]
    return out


def tenant_wide_history(
    tenant_id: str, sku: str, since: datetime,
) -> list[tuple[datetime, float]]:
    """The tenant-wide stock level of one SKU since `since`, oldest first, one
    point per day — see `tenant_wide_daily_levels`. The single reader every
    "how did this SKU's total stock move" question should go through."""
    # Every per-warehouse write in the window, plus each warehouse's last level
    # BEFORE the window — the level it still held when the window opened.
    rows = query(
        """SELECT warehouse, current_stock, recorded_at
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = %s AND recorded_at >= %s
             AND warehouse IS NOT NULL
           ORDER BY recorded_at ASC""",
        (tenant_id, sku, since),
    )
    opening = query(
        """SELECT DISTINCT ON (warehouse) warehouse, current_stock
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = %s AND recorded_at < %s
             AND warehouse IS NOT NULL
           ORDER BY warehouse, recorded_at DESC""",
        (tenant_id, sku, since),
    )
    # Written before the column existed: already tenant-wide.
    legacy = query(
        """SELECT current_stock, recorded_at
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = %s AND recorded_at >= %s
             AND warehouse IS NULL""",
        (tenant_id, sku, since),
    )
    points = tenant_wide_daily_levels(
        rows, {r["warehouse"]: float(r["current_stock"]) for r in opening},
    ) + [(r["recorded_at"], float(r["current_stock"])) for r in legacy]
    points.sort(key=lambda p: p[0])
    return points


def _stored_tenant_zone(tenant_id: str):
    """The timezone the tenant STORED, as a tzinfo; UTC when it stored none.

    Not `api.v1.timezone.timezone_of`, which answers the app's display default
    (Costa Rica) for a tenant that never chose — right for labelling a clock
    hour, wrong for deciding which calendar day a stock count belongs to.
    """
    from backend.api.v1.timezone import SUPPORTED, to_zoneinfo
    from backend.tenants.service import get_settings
    try:
        name = (get_settings(tenant_id) or {}).get("timezone")
    except Exception as e:  # noqa: BLE001 - a day boundary, never a failed read
        log.warning("tenant timezone read failed for %s: %s", tenant_id, e)
        name = None
    if not name or name not in SUPPORTED:
        return timezone.utc
    return to_zoneinfo(name, tenant_id)


def tenant_wide_daily_levels(
    rows: list[dict], opening: Optional[dict] = None,
) -> list[tuple[datetime, float]]:
    """One tenant-wide stock level per day, from per-warehouse snapshot rows.

    `rows` are `{warehouse, current_stock, recorded_at}` ordered by time;
    `opening` is each warehouse's level before the first row.

    A day's total is the sum of EVERY warehouse's latest known level as of the
    end of that day — not only of the warehouses that happened to be written
    that day. The SQL this replaced summed the latter, so principal written on
    Monday (500) and Norte on Wednesday (20) came out as the series 500, 20: a
    480-unit "fall" in a tenant whose stock never moved, read by the demand
    trend as consumption and by dead capital as movement — the very artefact
    stability 11.15 set out to remove (math audit 2026-10-01).
    """
    levels: dict[str, float] = dict(opening or {})
    out: list[tuple[datetime, float]] = []
    current_day = None
    last_at = None
    for r in rows:
        day = r["recorded_at"].date()
        if current_day is not None and day != current_day:
            out.append((last_at, sum(levels.values())))
        current_day = day
        last_at = r["recorded_at"]
        levels[r["warehouse"]] = float(r["current_stock"])
    if current_day is not None:
        out.append((last_at, sum(levels.values())))
    return out


def company_stock_by_day(
    tenant_id: str, skus: list[str], start: date, end: date,
) -> dict[str, dict[date, float]]:
    """{sku: {day: company-wide stock at the end of that day}} for `start..end`
    (inclusive), read from `inventory_snapshots`.

    The stock evidence censored-demand recovery uses when the sales file has no
    stock column of its own (`backend/workers/runner.py`). A day appears ONLY
    if at least one snapshot of that SKU was written on it — a day with no
    snapshot is absent, never filled, because "we did not look" is not "the
    shelf was empty".

    The level of a day is `tenant_wide_daily_levels`' reading: the sum of every
    warehouse's latest known level at the end of that day, each warehouse's
    level before `start` included as its opening. Summing only the warehouses
    written that day would read "Norte counted 0 today, principal (500 units)
    not recounted" as a company-wide stockout. Rows with no warehouse (written
    before 2026-09-16) are already company-wide totals and join as they are;
    when one day has both kinds, the day's latest reading wins.

    Days are the tenant's own calendar days when it STORED a timezone
    (`settings.timezone`, set on the timezone screen): a count taken at 8 pm in
    Costa Rica is that day's closing stock, not the next UTC day's. A tenant
    that never stored one is bucketed in UTC — deliberately not the app's
    display default (Costa Rica), because guessing a zone the tenant never
    chose would shift every late reading by a day with nothing to show for it.
    """
    if not skus or start > end:
        return {}
    tz = _stored_tenant_zone(tenant_id)
    wanted = list(dict.fromkeys(str(s) for s in skus))
    since = datetime.combine(start, datetime.min.time(), tzinfo=tz)
    until = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=tz)

    rows_by_sku: dict[str, list[dict]] = {}
    for r in query(
        """SELECT sku, warehouse, current_stock, recorded_at
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s)
             AND recorded_at >= %s AND recorded_at < %s
             AND warehouse IS NOT NULL
           ORDER BY sku, recorded_at ASC""",
        (tenant_id, wanted, since, until),
    ):
        # In the tenant's zone BEFORE grouping: `tenant_wide_daily_levels`
        # closes a day on `recorded_at.date()`.
        rows_by_sku.setdefault(r["sku"], []).append(
            {**r, "recorded_at": r["recorded_at"].astimezone(tz)})

    legacy_by_sku: dict[str, list[dict]] = {}
    for r in query(
        """SELECT sku, current_stock, recorded_at
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s)
             AND recorded_at >= %s AND recorded_at < %s
             AND warehouse IS NULL""",
        (tenant_id, wanted, since, until),
    ):
        legacy_by_sku.setdefault(r["sku"], []).append(r)

    if not rows_by_sku and not legacy_by_sku:
        return {}

    opening_by_sku: dict[str, dict[str, float]] = {}
    for r in query(
        """SELECT DISTINCT ON (sku, warehouse) sku, warehouse, current_stock
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at < %s
             AND warehouse IS NOT NULL
           ORDER BY sku, warehouse, recorded_at DESC""",
        (tenant_id, list(rows_by_sku), since),
    ):
        opening_by_sku.setdefault(r["sku"], {})[r["warehouse"]] = float(r["current_stock"])

    out: dict[str, dict[date, float]] = {}
    for sku in set(rows_by_sku) | set(legacy_by_sku):
        points = tenant_wide_daily_levels(
            rows_by_sku.get(sku, []), opening_by_sku.get(sku, {}),
        ) + [(r["recorded_at"], float(r["current_stock"]))
             for r in legacy_by_sku.get(sku, [])]
        points.sort(key=lambda p: p[0])
        by_day: dict[date, float] = {}
        for at, level in points:
            by_day[at.astimezone(tz).date()] = level   # latest wins
        out[sku] = by_day
    return out


# ── ABC-XYZ classification ────────────────────────────────────────────────────

def _classify_xyz(cv: Optional[float]) -> str:
    """X = predictable, Y = moderate, Z = erratic — from the engine's per-series
    CV. The cut-offs live in `abc_xyz.py`, the one definition."""
    return _abc_xyz.classify_xyz(cv)


def _classify_abc(items: list[dict]) -> tuple[dict[str, str], dict[str, str]]:
    """A = top 80% cumulative value, B = next 15%, C = rest.

    Returns `({sku: class}, {sku: basis})`. The value is demand x unit cost;
    a SKU with no cost is valued at the catalogue's median cost, and a
    catalogue with no cost at all is ranked by units (`abc_xyz.demand_values`
    - never at an invented cost of 1). The math is `abc_xyz`, pure and tested
    on its own.
    """
    values, basis = _abc_xyz.demand_values(items)
    return _abc_xyz.classify_abc(values.items()), basis


# ── Signal calculation ────────────────────────────────────────────────────────

# norm.ppf(0.9). The engine writes q90 = value + 1.2816 * residual_std, so
# dividing the q90 spread by this recovers the residual sigma exactly.
_Q90_Z = 1.2816


def _point_sigma(p: dict) -> float:
    """One standard deviation of the forecast error at a single step.

    `upper` is NOT a sigma. When quantile models are fitted the engine sets
    upper = p90 from the quantile model itself, which is fitted on the training
    set and is therefore far too tight: measured over the demo tenant's 8,240
    points, xgboost's upper spread is 43% narrower than its own honest q90.
    Treating that as sigma and multiplying by z(service_level) again produced a
    safety stock that depended on which model happened to win rather than on
    the service level the buyer asked for — roughly 89% effective coverage on
    xgboost against 98% on lightgbm, for the same 95% setting.

    `q90` is built from OUT-OF-FOLD residuals (trainer._wfv collects them per
    fold), so it is the honest one. Legacy sessions predate the quantile keys;
    those fall back to the old spread so they keep working.
    """
    value = float(p.get("value") or 0.0)
    q90 = p.get("q90")
    if q90 is not None:
        return max(0.0, (float(q90) - value) / _Q90_Z)
    upper = p.get("upper")
    if upper is None:
        return 0.0
    # `upper` is the TOP of a band, not a sigma. The engine has always written
    # it as roughly the 90th percentile, so returning the raw spread here handed
    # the caller ~1.28 sigma and the caller multiplied by z(service_level)
    # again — a configured 95% service level was really being served at ~98%,
    # and nothing in the product said so. Dividing by the same z the q90 branch
    # uses makes both branches return the same quantity.
    return max(0.0, (float(upper) - value) / _Q90_Z)


def _pick_model(model_forecasts: dict, preferred: Optional[str]) -> dict:
    """The models to plan from: the best one for this SKU when we know it.

    Averaging every model was pulling the purchase quantity toward the weakest
    one — on the demo tenant, prophet at 10.9% WAPE dragging on xgboost at
    3.7% — and it also averaged `ensemble` alongside the very models it is
    built from, counting them twice. It disagreed with the headline accuracy
    too, since that is computed from each SKU's BEST model.
    """
    # The chosen model must actually carry points. A metrics row can name a
    # model whose forecast failed to store, and narrowing to it would leave the
    # SKU with zero demand — which reads as "well stocked" and drops it off the
    # semáforo silently. Pooling is a worse number; disappearing is a worse bug.
    if preferred:
        chosen = model_forecasts.get(preferred)
        if chosen and (chosen.get("forecast") or []):
            return {preferred: chosen}
    return model_forecasts


def _avg_daily_forecast(
    model_forecasts: dict, lead_time: int, preferred_model: Optional[str] = None,
) -> tuple[float, float]:
    """
    Returns (avg_daily_demand, avg_daily_std) over the first `lead_time`
    forecast steps of this SKU's best model (all models when it is unknown).
    """
    all_values: list[float] = []
    all_stds:   list[float] = []

    for model_data in _pick_model(model_forecasts, preferred_model).values():
        pts = model_data.get("forecast", [])[:lead_time]
        if not pts:
            continue
        all_values.extend([p.get("value") or 0.0 for p in pts])
        all_stds.extend([_point_sigma(p) for p in pts])

    if not all_values:
        return 0.0, 0.0

    avg_daily = sum(all_values) / len(all_values)
    avg_std   = sum(all_stds) / len(all_stds) if all_stds else 0.0
    return max(0.0, avg_daily), max(0.0, avg_std)


def _avg_forecast_curve(
    model_forecasts: dict, max_steps: int = 90, preferred_model: Optional[str] = None,
) -> list[dict]:
    """
    Per-step forecast curve for this SKU's best model, aligned by step index and
    returned chronologically as [{step, date, value}]. Falls back to averaging
    every model when the best one is unknown. Dates come from whichever model
    provides them (all models share the same horizon).

    Same selection as `_avg_daily_forecast` on purpose: the curve the buyer
    reads has to be the one the recommended quantity came from.
    """
    step_values: dict[int, list[float]] = {}
    step_dates:  dict[int, str] = {}
    for model_data in _pick_model(model_forecasts, preferred_model).values():
        pts = model_data.get("forecast", []) or []
        for idx, p in enumerate(pts[:max_steps]):
            v = p.get("value")
            if v is None:
                continue
            step_values.setdefault(idx, []).append(float(v))
            if idx not in step_dates and p.get("date"):
                step_dates[idx] = str(p["date"])[:10]

    curve: list[dict] = []
    for idx in sorted(step_values):
        vals = step_values[idx]
        if vals:
            curve.append({"step": idx, "date": step_dates.get(idx), "value": sum(vals) / len(vals)})
    return curve


# ── Period-aware planning (multi-period Phase C) ──────────────────────────────
# A period-trained session (Phase A) forecasts PER-PERIOD demand: a weekly
# session's forecast values are units/week, a monthly session's are units/month.
# Coverage therefore comes out in periods, and the signal must be judged against
# the lead time expressed in that SAME period. This map is the only conversion
# factor; every helper below is plain arithmetic (no pandas).
_DAYS_PER_PERIOD = {"daily": 1, "weekly": 7, "monthly": 30}

# The coverage unit the API exposes for each period, mirroring _COVERAGE_UNIT in
# backend/api/v1/inventory.py. Kept here (not imported) so the service layer
# never depends on the API layer.
_COVERAGE_UNIT = {"daily": "day", "weekly": "week", "monthly": "month"}


def _days_per_period(period: Optional[str]) -> int:
    """Calendar days in one bucket of `period`. Unknown/legacy -> 1 (daily), so
    a bad value degrades to today's day-based math rather than raising."""
    return _DAYS_PER_PERIOD.get(period or "daily", 1)


def _coverage_unit(period: Optional[str]) -> str:
    """The active period's coverage unit (day/week/month). Unknown/legacy ->
    'day', matching how _days_per_period degrades to daily."""
    return _COVERAGE_UNIT.get(period or "daily", "day")


def _lead_time_in_periods(lead_time_days: float, period: str) -> float:
    """Lead time expressed in the active period's units. Kept float so the
    signal thresholds stay precise (a 15-day lead time is 2.14 weeks). For
    `daily` this is exactly float(lead_time_days) — the identity that keeps the
    daily semáforo byte-identical to before Phase C."""
    return float(lead_time_days) / _days_per_period(period)


def _steps_for_lead_time(lead_time_days: float, period: str) -> int:
    """How many forecast buckets to average when estimating per-period demand:
    the lead time rounded UP to whole periods, at least one (a sub-period lead
    time still needs one bucket to average). For `daily` this equals
    int(lead_time_days) for any positive integer lead time."""
    return max(1, math.ceil(float(lead_time_days) / _days_per_period(period)))


def _calc_signal(coverage_days: float, lead_time: float, reorder_point_days: float,
                 thresholds: Optional[dict] = None) -> str:
    """Classifies days-of-stock-cover into the four persisted signals.

    stability.md 17c: the ordering boundary is now the reorder point itself,
    not an arbitrary multiple of the lead time. The reorder point (lead-time
    demand + safety stock) already answers "how much cover do I need to
    survive the wait for a replenishment" — a flat `1.2 * lead_time` ignored
    it and could sit BELOW the reorder point for any SKU whose safety stock
    exceeded `0.2 * lead_time * avg_daily`, i.e. most volatile/intermittent
    SKUs. In that band the old code reported OK and zeroed the recommendation
    for a SKU that was, by its own reorder point, already due to be ordered.

    Four-way split, `reorder_point_days` being the reorder point expressed in
    the same days-of-cover unit as `coverage_days` (reorder_point / avg_daily):

    - `coverage_days >= 9990` (the 9999-day sentinel for `avg_daily <= 0`, no
      measurable demand) -> SOBRESTOCK, unchanged from before this fix. A
      dead/discontinued SKU with any stock at all is overstock, never an
      ordering signal — there is nothing to order it FOR. The sentinel cannot
      tell "units nobody buys" from an EMPTY shelf nobody buys from (0 / 0
      lands on it too), and this function never sees the stock: BOTH callers
      (`_compute_inventory_status`, `get_inventory_status_by_warehouse`)
      override the result to OK when `avg_daily <= 0 and current_stock <= 0`
      (math audit O2a, test_math_audit_open_thresholds.py). A new caller
      must do the same.
    - `coverage_days < 0.5 * lead_time` -> PEDIR_YA. Unchanged: PEDIR_YA has
      always meant "already in trouble" — less than half a lead time of cover
      — independent of the safety cushion. Half a lead time is always <= the
      reorder point in days (reorder_point_days = lead_time + SS/avg_daily >=
      lead_time > 0.5 * lead_time for any SS >= 0), so this sub-band always
      sits inside "at or below the reorder point" and never contradicts it.
    - `coverage_days <= reorder_point_days` -> PEDIR_PRONTO. The new boundary:
      at or below the reorder point, the incoming shipment would not land
      before the shelf runs out — "time to place the order."
    - Between the reorder point and `sobrestock_at` -> OK; at or above it ->
      SOBRESTOCK. `sobrestock_at` is the GREATER of `3 * lead_time` (the
      original flat threshold, kept as the floor for the common case of a
      small safety stock, so a stable SKU's classification does not move) and
      `2 * reorder_point_days` (so a genuinely volatile SKU, whose own reorder
      point can already sit past 3 lead times, still gets a real, non-empty OK
      band instead of an inverted one).

    The two lead-time multiples above (0.5 and 3) are the DEFAULTS of
    `signal_thresholds`; the buyer can configure them per tenant, supplier or
    category. `thresholds` is what `signal_thresholds.resolve_signal_thresholds`
    returned for this SKU — every production caller passes it. The middle
    boundary stays the reorder point whatever is configured, so no setting can
    bring back the 17c defect of an OK below the reorder point, and the bounds
    in `signal_thresholds.FACTOR_BOUNDS` (order-now < 1) keep PEDIR_YA inside
    the ordering band.
    """
    th = thresholds or _sig_th.DEFAULT_THRESHOLDS
    if coverage_days >= 9990:
        return "SOBRESTOCK"
    if coverage_days < lead_time * th["order_now_factor"]:
        return "PEDIR_YA"
    if coverage_days <= reorder_point_days:
        return "PEDIR_PRONTO"
    sobrestock_at = max(
        lead_time * th["overstock_factor"],
        reorder_point_days * _sig_th.OVERSTOCK_REORDER_POINT_MULTIPLE,
    )
    if coverage_days < sobrestock_at:
        return "OK"
    return "SOBRESTOCK"


# Series classes whose cushion was MEASURED unable to keep the service level the
# buyer configured (stability.md 17b): on intermittent demand the lead-time sum
# is zero-inflated and skewed, and four modelling attempts — per-horizon bands
# twice, stratified banks, a parametric compound model — delivered ~50% against
# a nominal 95%. Until something measures better, the row SAYS so instead of
# printing a percentage it does not keep ("degrade out loud", CLAUDE.md).
# A code, not a sentence: the frontend renders it in the reader's language.
_SERVICE_LEVEL_CAVEAT_BY_FLAG = {"intermittent": "intermittent_demand"}

# Demand-risk methods the engine publishes for a series that the caveat above
# would otherwise flag, and that were MEASURED keeping the service level on
# that class (stability.md 17, 2026-11-09): the quantile of the SKU's own
# realised lead-time sums, calibrated to within ~2 points of nominal on the
# intermittent catalogue. A row whose cushion came from one of these keeps its
# percentage without a caveat; a session trained before it existed (no
# `method`), or a SKU the engine could not calibrate, still says so.
_CALIBRATED_RISK_METHODS = {"lead_time_sums"}


def _service_level_caveats(
    result: dict, best_model: Optional[dict[str, str]] = None,
) -> dict[str, str]:
    """{sku: caveat code} from the run's stored routing plan.

    `routing[sku]["flags"]` is the engine's multi-label series classification
    (`ForecastEngine.get_routing_plan`), stored with every training result. A
    session trained before flags were stored yields {} — no caveat is invented
    for a series nobody classified.

    No caveat when the SKU's published demand risk is a calibrated method
    (`_CALIBRATED_RISK_METHODS`) AND belongs to the model the purchase is
    computed from (`best_model`) — the same pairing the reorder point itself
    insists on before it reads the band. A band from another model is not used,
    so it cannot lift the caveat either.
    """
    risk = result.get("demand_risk") or {}
    caveats: dict[str, str] = {}
    for sku, plan in (result.get("routing") or {}).items():
        if not isinstance(plan, dict):
            continue
        entry = risk.get(sku) if isinstance(risk, dict) else None
        if (isinstance(entry, dict)
                and entry.get("method") in _CALIBRATED_RISK_METHODS
                and best_model is not None
                and entry.get("model") == best_model.get(str(sku))):
            continue
        flags = set(plan.get("flags") or [])
        for flag, code in _SERVICE_LEVEL_CAVEAT_BY_FLAG.items():
            if flag in flags:
                caveats[str(sku)] = code
                break
    return caveats


def _measured_safety_stock(
    risk: Optional[dict], lead_time: float, service_level: float,
) -> Optional[float]:
    """
    Safety stock read off the engine's measured cumulative error, or None.

    `z * sigma * sqrt(L)` is an approximation of the quantile of demand over the
    lead time, and it assumes the per-bucket forecast errors are normal and
    independent. Neither holds: demand is non-negative and skewed, and a
    forecast that runs high today runs high tomorrow, so the errors compound
    faster than `sqrt(L)`. When the engine ran a rolling-origin backtest it
    measured the cumulative error at each lead time directly, and that number
    needs no assumptions at all.

    This covers DEMAND uncertainty only — the spread of cumulative demand over
    a lead time assumed FIXED at its mean. Lead-time uncertainty (the supplier
    sometimes takes longer) is a separate, independent source of variance that
    this band says nothing about; `_safety_stock` adds it back in quadrature
    rather than treating this measurement as the whole cushion.

    Returns None whenever the measurement is absent — the caller then keeps the
    classical formula rather than pretending.
    """
    if not risk:
        return None
    offsets = risk.get("cumulative_offsets") or {}
    if not offsets:
        return None

    horizons = sorted(int(h) for h in offsets if str(h).isdigit())
    if not horizons:
        return None
    wanted = max(1, int(math.ceil(float(lead_time))))
    key = wanted if wanted in horizons else max(
        [h for h in horizons if h <= wanted] or [horizons[0]]
    )
    band = offsets.get(str(key)) or {}
    if not band:
        return None

    try:
        target = float(service_level)
        levels = {float(q): float(v) for q, v in band.items()}
    except (TypeError, ValueError):
        return None

    # The quantile the buyer asked for. The engine measures a handful of levels
    # (0.5 / 0.9 / 0.95 by default) and the API accepts any level in
    # [0.5, 0.999]; this used to return the NEAREST measured level verbatim, so
    # a SKU raised to 99% got exactly the 95% cushion — the same defect the
    # `_z_for` docstring records fixing for the classical path (stability
    # 2026-09-14), re-opened on the measured one (math audit 2026-10-01).
    # An exactly measured level is used as is; otherwise the nearest measured
    # level ABOVE the median is rescaled by z(target) / z(measured), which
    # keeps the measured spread and only assumes the tail keeps its shape.
    exact = [q for q in levels if abs(q - target) < 1e-6]
    if exact:
        offset = levels[exact[0]]
    else:
        upper = [q for q in levels if q > 0.5]
        if not upper:
            return None
        nearest = min(upper, key=lambda q: abs(q - target))
        offset = levels[nearest] * (_z_for(target) / _z_for(nearest))

    # A lead time the backtest did not reach. This used to reuse the longest
    # measured horizon's offset unchanged — as if no uncertainty accumulated
    # after it, which no demand process does: a 60-day importer was cushioned
    # for 30 days of error. Cumulative error grows at LEAST like sqrt(L)
    # (exactly so for independent errors, faster for persistent ones), so
    # sqrt(wanted / key) is the conservative extension, never an inflation.
    if key != wanted:
        offset *= math.sqrt(wanted / key)
    return max(0.0, offset)


def _ceil_to_multiple(value: float, step: float = 1.0) -> float:
    """Round `value` UP to a whole multiple of `step` (1 = whole units).

    The value is rounded to 6 decimals BEFORE the ceil: a need that is a whole
    number of boxes up to float noise (0.1 * 3 * 160 = 48.00000000000001) must
    not cost a whole extra box (72 instead of 48). One helper for the MOQ floor,
    the case rounding and `/optimize`, so the three can never disagree.
    """
    step = float(step)
    if step <= 0:
        return float(round(value, 6))
    return float(math.ceil(round(float(value), 6) / step - 1e-9) * step)


def _calc_recommended(
    current_stock: float,
    avg_daily: float,
    avg_std: float,
    lead_time: int,
    moq: float,
    service_level: float = 0.95,
    risk: Optional[dict] = None,
    risk_scale: float = 1.0,
    incoming: float = 0.0,
    lead_time_std: float = 0.0,
    review_period: float = 0.0,
    case_pack: Optional[float] = None,
    min_stock: float = 0.0,
    service_target: str = SERVICE_TARGET_CYCLE,
) -> float:
    """How much to order, against the INVENTORY POSITION rather than the shelf.

    `incoming` is what is already on its way and not yet received: purchase
    orders the buyer has sent, and stock transferred from another warehouse of
    theirs. Without it the buyer was told to order the same units again every
    day until they physically arrived — and in a multi-warehouse tenant a single
    internal move produced TWO of those, because the origin loses the stock at
    send time and the destination does not gain it until reception.

    Measured before this: 200 units sent San José -> Cartago, and one second
    later StockAI asked for 250 more at the origin and 90 more at the destination,
    for a company that already owned 430.

    Defaults to 0.0 so every caller that has nothing on order behaves exactly as
    before.

    `lead_time_std` is the supplier's lead-time standard deviation, ALREADY in
    the active period's units (see `_lead_time_in_periods` — the same
    conversion `lead_time` itself went through). Defaults to 0.0, which makes
    `_safety_stock`'s combined-variance term vanish and reproduces exactly
    today's number — see `_safety_stock` for why.

    `review_period` is how often this buyer actually orders from this
    supplier, ALREADY in the active period's units — same conversion, same
    reason. stability.md 17/19.3: an order-up-to level sized on the lead time
    alone is exactly one review period short, because the position is back at
    the reorder point the moment a shipment lands and the next chance to react
    is not until the next review. The PROTECTION INTERVAL the order has to
    last through is therefore `lead_time + review_period`, not `lead_time`
    alone — it replaces `lead_time` in BOTH the demand term below and the
    safety-stock term `_safety_stock` computes, so the cushion also covers the
    longer wait, not only the bigger mean. The argument defaults to 0.0 for
    callers outside the semáforo; the semáforo always passes the resolved
    cadence (`_resolve_review_period_days`: declared, learned, else weekly).

    `case_pack` rounds the order up to the supplier's whole boxes and
    `min_stock` floors the cushion at the buyer's own minimum (see
    `_min_stock_floor`).

    `service_target` is what `service_level` means for this company
    (`service_target.py`): the default `cycle` is today's number exactly;
    `fill_rate` sizes the cushion on units served — see `_safety_stock`.
    """
    protection_interval = lead_time + max(0.0, review_period)
    lead_time_demand = avg_daily * protection_interval
    safety_stock = _safety_stock(
        avg_std, protection_interval, service_level, risk, risk_scale,
        avg_daily=avg_daily, lead_time_std=lead_time_std,
        review_period=review_period, service_target=service_target,
    )
    # The buyer's own minimum (`min_stock`) is a floor under the cushion — see
    # `_min_stock_floor`.
    safety_stock = max(safety_stock, max(0.0, float(min_stock or 0.0)))
    raw = max(0.0, lead_time_demand + safety_stock - current_stock - max(0.0, incoming))
    if moq and moq > 0 and raw > 0:
        # MOQ is a MINIMUM ORDER QUANTITY — a floor under the order — not a pack
        # multiple. It used to be applied as `ceil(raw/moq) * moq`, which is the
        # arithmetic for "the supplier only ships in boxes of this size", a
        # concept this product does not have a field for and never asked the
        # user about.
        #
        # The gap between the two is not cosmetic. Needing 520 with a MOQ of 500
        # asked for 1000 — a 92% overshoot, with a button to turn it into a
        # purchase order. Every SKU whose need lands just past a multiple was
        # over-ordered by up to a full MOQ, on money the buyer does not get back
        # until the units sell.
        #
        # `raw > 0` keeps "nothing to order" meaning nothing: the old ceil
        # returned 0 for a raw of 0 and this must too, or a well-stocked SKU
        # would be handed a full minimum order out of nowhere.
        #
        # The ceil to whole units is kept — you cannot buy 96.15 units, and the
        # old expression rounded there as a side effect of the MOQ arithmetic.
        # Dropping it here would have started emitting fractional order lines.
        raw = max(_ceil_to_multiple(raw), float(moq))
    if case_pack and case_pack > 0 and raw > 0:
        # Distributors buy in the supplier's boxes and sell in units (business
        # audit 2026-12-07). The box size has been a product field
        # (`case_pack`) for a while, but only the optional constrained plan
        # read it: the main recommendation said "37" for a product that comes
        # 24 to a box, and every line had to be fixed by hand before it could
        # be sent. Round UP to whole boxes, after the MOQ floor — the order
        # still has to cover the need. `_ceil_to_multiple` absorbs float noise.
        raw = _ceil_to_multiple(raw, float(case_pack))
    return float(round(raw, 2))


def _fill_rate_z(
    avg_std: float, lead_time: float, service_level: float,
    risk: Optional[dict], avg_daily: float, lead_time_std: float,
    review_period: float, service_target: str,
) -> Optional[tuple[float, float]]:
    """(z, sigma_P) when the cushion is sized as a FILL RATE, else None.

    THE single decision of whether the fill-rate formula applies, read by both
    `_safety_stock` (the number) and `_service_target_used` (the label on "Ver
    por qué"), so the label can never name a definition the number did not use.

    Applies only when ALL of these hold — otherwise the cycle formula stands:

    * the company chose `fill_rate`;
    * the demand term is the CLASSICAL one. The measured path
      (`_measured_safety_stock`) reads a quantile offset off the engine's
      backtest at a few levels (0.5/0.9/0.95), not a sigma. Expected units
      short need the whole tail of that distribution, which three points do
      not give without assuming its shape — precisely what the measured path
      exists not to assume. So a SKU with a measured band keeps its cycle
      cushion even under `fill_rate`, and its breakdown says `cycle`;
    * the cycle has variability (sigma_P > 0) and demand (Q > 0) — see
      `_z_for_fill_rate`.

    sigma_P is the protection-interval spread `_safety_stock` already uses
    (demand over L+R plus the lead-time term, in quadrature). Q, the demand
    of one order cycle, is `avg_daily * review_period`; with no review period
    the order cycle is the lead time (`lead_time` here is then L alone).
    """
    if service_target != SERVICE_TARGET_FILL_RATE:
        return None
    if _measured_safety_stock(risk, lead_time, service_level) is not None:
        return None
    sigma_p = math.sqrt(
        (avg_std * math.sqrt(max(0.0, lead_time))) ** 2
        + (avg_daily * max(0.0, lead_time_std)) ** 2
    )
    cycle_len = review_period if review_period and review_period > 0 else lead_time
    z = _z_for_fill_rate(service_level, sigma_p, avg_daily * cycle_len)
    if z is None:
        return None
    return z, sigma_p


def _service_target_used(
    avg_std: float, lead_time: float, service_level: float,
    risk: Optional[dict], avg_daily: float, lead_time_std: float,
    review_period: float, service_target: str,
) -> str:
    """Which definition actually sized this cushion, for the breakdown."""
    applied = _fill_rate_z(avg_std, lead_time, service_level, risk, avg_daily,
                           lead_time_std, review_period, service_target)
    return SERVICE_TARGET_FILL_RATE if applied is not None else SERVICE_TARGET_CYCLE


def _safety_stock(
    avg_std: float, lead_time: float, service_level: float,
    risk: Optional[dict] = None, risk_scale: float = 1.0,
    avg_daily: float = 0.0, lead_time_std: float = 0.0,
    review_period: float = 0.0, service_target: str = SERVICE_TARGET_CYCLE,
) -> float:
    """The cushion above lead-time demand: measured when we have it, modelled
    when we do not. One function so the recommendation, the reorder point and
    the explanation breakdown can never disagree about the number.

    Two independent sources of variance feed the cushion — demand is
    uncertain even over a FIXED lead time, and the lead time itself is
    uncertain even for AVERAGE demand — and they combine in quadrature
    (variances add, standard deviations do not):

        sigma_LT = sqrt(L * avg_std^2 + avg_daily^2 * lead_time_std^2)
        safety_stock = z * sigma_LT

    which is algebraically `sqrt((z*avg_std*sqrt(L))^2 + (z*avg_daily*lead_time_std)^2)`
    — the classical term this function has always returned, plus a second
    term for a supplier who does not always take exactly `lead_time`.
    `lead_time_std=0.0` zeroes that second term and reproduces the old number
    exactly; since 2026-12-13 it only happens when a spread of 0 is declared
    or learned — otherwise `_resolve_lead_time_std` assumes
    DEFAULT_LEAD_TIME_CV x L, labelled `default`.

    `_measured_safety_stock` replaces the DEMAND term only (it already covers
    demand uncertainty over the lead time, measured rather than assumed) —
    the lead-time term is still added in quadrature on top of it, not
    discarded, because the two protect against different things.

    `risk_scale` splits a whole-SKU band across warehouses, mirroring how the
    per-warehouse view already splits `avg_std` (and `avg_daily`, for this
    term) by that warehouse's share. The lead-time term is built from
    already-scaled inputs at the per-warehouse call site, so it needs no
    separate scaling of its own — only the measured (whole-SKU) band does.

    `service_target='fill_rate'` (the company's choice, `service_target.py`)
    reads `service_level` as the share of demanded UNITS served instead of
    the probability of no stock-out per cycle: z is solved from the normal
    loss function so that sigma_P * G(z) = (1 - fill_rate) * Q (see
    `_fill_rate_z` for when it applies and what Q is), and the cushion is
    z * sigma_P, floored at 0. `review_period` only matters there — it is
    already inside `lead_time` (the protection interval) for the cycle path.
    """
    fill_rate = _fill_rate_z(avg_std, lead_time, service_level, risk, avg_daily,
                             lead_time_std, review_period, service_target)
    if fill_rate is not None:
        z_fr, sigma_p = fill_rate
        return max(0.0, z_fr * sigma_p)
    z = _z_for(service_level)
    lead_time_term = z * avg_daily * max(0.0, lead_time_std)
    measured = _measured_safety_stock(risk, lead_time, service_level)
    if measured is not None:
        demand_term = measured * float(risk_scale)
    else:
        demand_term = z * avg_std * math.sqrt(lead_time)
    return math.sqrt(demand_term ** 2 + lead_time_term ** 2)


def _safety_stock_method(risk: Optional[dict], lead_time: float, service_level: float) -> str:
    """Which method set the demand term of the cushion, for the "why" screen.

    `normal` is the classical `z * sigma * sqrt(L)`. Anything else is the
    engine's measured band and names the way it was measured:
    `lead_time_sums` (the series' own realised lead-time demand, used for
    intermittent / lumpy SKUs), `residual_bank` or `statistical_backtest`.
    Decided by the SAME test `_safety_stock` uses, so the label can never say
    "measured" over a number that came from the formula."""
    if _measured_safety_stock(risk, lead_time, service_level) is None:
        return "normal"
    return str((risk or {}).get("method") or "measured")


def _min_stock_floor(stock: Optional[dict]) -> float:
    """The minimum the buyer keeps on the shelf (`min_stock`, units), as a
    floor under the safety stock.

    Every LatAm ERP has a "stock mínimo" field and buyers set it on purpose:
    the display minimum a shop front needs, a contract with a key customer,
    a product they will not be seen without (business audit 2026-12-07). It
    came in on every stock import and sync, was shown on the product card —
    and no calculation read it, so a SKU sitting below its own minimum could
    read OK. As a floor under the cushion it moves the reorder point, the
    signal and the quantity together: the order is sized so that the stock
    is not planned to drop below the minimum before the next one lands."""
    if not stock:
        return 0.0
    try:
        return max(0.0, float(stock.get("min_stock") or 0.0))
    except (TypeError, ValueError):
        return 0.0


# Signals for which recommending an order is meaningful. On any other signal
# (OK / SOBRESTOCK / SIN_DATOS) the semáforo says stock is sufficient, so the
# suggested quantity MUST be 0 — otherwise a healthy SKU shows "order N".
_ORDERING_SIGNALS = ("PEDIR_YA", "PEDIR_PRONTO")


def _gate_recommended_by_signal(signal: str, recommended: float) -> float:
    """Zero the recommendation unless the signal actually calls for ordering."""
    if signal in _ORDERING_SIGNALS:
        return float(recommended)
    return 0.0


# Minimum receptions before the learned average is allowed to replace the
# configured lead time. With a single observation, one freak delivery (a public
# holiday, a strike, a stranded truck) would rewrite that supplier's lead time
# for ALL of their SKUs, moving the signal because of an accident. Three is the
# point where the average starts describing the supplier, not the incident.
#
# Consistency note: the deviation alert (`supplier_health_service`) requires >=6
# receptions before accusing a supplier of running late. It is right to be
# stricter — accusing costs more than adjusting. But trusting at n=1 while
# accusing at n=6 was a contradiction.
MIN_LEAD_TIME_OBSERVATIONS = 3


def get_learned_lead_times(tenant_id: str) -> dict[str, float]:
    """
    REAL lead time per supplier, learned from recorded PO receptions
    (`supplier_lead_time_obs`, written by reception_service.receive_po),
    weighted toward the recent ones (`lead_time_stats` — a plain all-time
    average kept planning a supplier that slowed down at its old speed).
    Keys are `supplier_key` names (trim, spaces, case, accents) so a stock row
    that spells the supplier differently still finds it.
    Suppliers with fewer than MIN_LEAD_TIME_OBSERVATIONS receptions are absent
    from the map — the caller then falls back to the lead time configured on the
    SKU, which is the honest answer while the evidence is still thin.
    """
    from backend.inventory.lead_time_stats import supplier_lead_time_stats
    return by_supplier_key({
        name: float(mean)
        for name, (mean, _std, n) in supplier_lead_time_stats(tenant_id).items()
        if n >= MIN_LEAD_TIME_OBSERVATIONS
    })


def get_learned_lead_time_stds(tenant_id: str) -> dict[str, float]:
    """
    Standard deviation of REAL lead times per supplier, learned from the same
    `supplier_lead_time_obs` receptions `get_learned_lead_times` averages —
    one more aggregate (STDDEV_SAMP instead of AVG) over a query that already
    runs, gated on the SAME MIN_LEAD_TIME_OBSERVATIONS threshold so a supplier
    without enough receptions to trust its learned MEAN lead time does not get
    a learned SPREAD either. That spread is what `_safety_stock` needs for the
    lead-time-variance term of the combined-variance formula; the mean alone
    (what this function's sibling returns) only feeds `lead_time_days` demand.

    Keys are `supplier_key` names, like `get_learned_lead_times`. Absent
    here means "not enough evidence yet" — the caller falls back to the
    supplier's configured `lead_time_std`.
    """
    from backend.inventory.lead_time_stats import supplier_lead_time_stats
    return by_supplier_key({
        name: float(std)
        for name, (_mean, std, n) in supplier_lead_time_stats(tenant_id).items()
        if n >= MIN_LEAD_TIME_OBSERVATIONS and std is not None
    })


def _resolve_lead_time_std(
    supplier: Optional[str],
    learned_stds: dict[str, float],
    configured_stds: dict[str, float],
    lead_time_days: float,
) -> tuple[float, str]:
    """(DAYS, source): the lead-time standard deviation the safety-stock
    formula uses for a SKU's supplier, in priority order:

      (a) `learned` — the standard deviation of that supplier's real
          receptions, once MIN_LEAD_TIME_OBSERVATIONS of them exist
          (`learned_stds` — already gated on that threshold by
          `get_learned_lead_time_stds`, exactly like the learned MEAN);
      (b) `supplier_rule` — the `lead_time_std` declared on the supplier card
          (`configured_stds`, from `supplier_service.get_lead_time_std_map`;
          NULL there means not declared and is absent from the map);
      (c) `default` — our assumption, `DEFAULT_LEAD_TIME_CV x lead_time_days`,
          also for a SKU with no supplier at all.

    (c) used to be 0, which sized the cushion as if every delivery landed on
    the exact day, while the column's own DEFAULT 3 (and the form's pre-fill)
    put a 3-day spread nobody declared on every supplier card — S2 of the
    supply-chain audit 2026-12-13. Both read as data; neither was.

    Names match through `supplier_key` (trim, spaces, case, accents), the key
    both maps are built on.
    """
    key = supplier_key(supplier)
    if key:
        learned = learned_stds.get(key)
        if learned is not None:
            return max(0.0, learned), SOURCE_LEARNED
        configured = configured_stds.get(key)
        if configured is not None:
            return max(0.0, configured), SOURCE_SUPPLIER_RULE
    return DEFAULT_LEAD_TIME_CV * max(0.0, float(lead_time_days)), SOURCE_DEFAULT


def _resolve_review_period_days(
    supplier: Optional[str],
    review_period_map: dict[str, float],
) -> float:
    """The order cadence (DAYS) this buyer uses with a SKU's supplier — how
    long the order placed today has to last past the lead time, because the
    next chance to react is not until the next order.

    `review_period_map` holds the declared cadence, or the one learned from
    the buyer's own purchase orders (`supplier_service.
    get_effective_review_periods`). Anything else — no supplier, a supplier
    with neither — is planned on `DEFAULT_REVIEW_PERIOD_DAYS` and labelled an
    assumption by `_resolve_review_period_source`. It used to fall to 0
    ("no cadence"), which planned every SKU as if bought every day; see the
    constant's note.
    """
    if not supplier:
        return float(DEFAULT_REVIEW_PERIOD_DAYS)
    value = review_period_map.get(supplier_key(supplier))
    return float(value) if value and value > 0 else float(DEFAULT_REVIEW_PERIOD_DAYS)


def _resolve_review_period_source(
    supplier: Optional[str],
    review_period_sources: dict[str, str],
) -> str:
    """Where `_resolve_review_period_days` got its number: `user` (declared on
    the supplier card), `learned` (the order book) or `default`."""
    if not supplier:
        return SOURCE_DEFAULT
    return review_period_sources.get(supplier_key(supplier), SOURCE_DEFAULT)


def get_supplier_observation_counts(tenant_id: str) -> dict[str, int]:
    """
    Recorded receptions per supplier, INCLUDING the ones still below
    MIN_LEAD_TIME_OBSERVATIONS.

    `get_learned_lead_times` deliberately drops those — thin evidence must not
    move a recommendation — but that is exactly why the UI needs this map: to
    show progress towards the threshold it has to see the counts the planner is
    still ignoring, otherwise "we will adjust the lead time on our own" is a
    promise with no visible progress bar.

    Keyed by `supplier_key` of the free-text supplier name on the PO lines
    (spellings that differ only in spaces, case or accents add up) — a supplier
    with no ficha in `suppliers` still accumulates observations and still gets
    its lead time learned.
    """
    rows = query(
        """SELECT LOWER(supplier) AS supplier, COUNT(*)::int AS n
           FROM supplier_lead_time_obs
           WHERE tenant_id = %s
           GROUP BY LOWER(supplier)""",
        (tenant_id,),
    )
    counts: dict[str, int] = {}
    for r in rows:
        key = supplier_key(r.get("supplier"))
        if key:
            counts[key] = counts.get(key, 0) + int(r["n"])
    return counts


def resolve_lead_time(
    configured: int,
    supplier: Optional[str],
    learned_by_supplier: dict[str, float],
    configured_source: str = SOURCE_USER,
) -> tuple[int, str, Optional[float]]:
    """
    The lead time a recommendation is actually built on.

    Prefers the lead time LEARNED from this supplier's real receptions over the
    one typed into the SKU card — a supplier who says 7 days but consistently
    delivers in 12 must not keep producing recommendations that assume 7.
    Evidence outranks declaration; that ordering is unchanged.

    `configured_source` is where the fallback value came from, already resolved
    by the SKU > supplier-rule > category > global > system cascade
    (`stock_defaults_service.resolve_field`). It is passed through untouched
    when the evidence does not fire.

    Returns (lead_time_days, source, learned_raw). `source` is one of the five
    values in `backend.inventory.defaults` — user | file | supplier_rule |
    learned | default. It used to be 'learned' | 'configured', where
    'configured' was a lie for every tenant who had configured nothing: the DB
    could not tell a chosen 15 from an untouched one, so the UI said
    "configurado por ti" about a number we invented.
    """
    if supplier:
        learned = learned_by_supplier.get(supplier_key(supplier))
        if learned is not None and learned > 0:
            return max(1, int(round(learned))), SOURCE_LEARNED, round(learned, 1)
    return configured, configured_source, None


def calc_unit_margin(
    sale_price: Optional[float],
    unit_cost: Optional[float],
) -> Optional[float]:
    """
    Gross margin per unit. None (not 0) when either side is missing — the cart
    summary must be able to tell "this SKU contributes 0 margin" apart from
    "we don't know this SKU's margin", and report the second as excluded.
    A negative margin (selling below cost) is reported as-is, never clamped:
    hiding it would make a loss-making order look profitable.
    """
    if sale_price is None or unit_cost is None:
        return None
    return round(float(sale_price) - float(unit_cost), 2)


def _english_days(n: float) -> str:
    """Day count that agrees in number, in English. `formatting.format_days` is
    the Spanish sibling; the explanation's fallback text must stay English (see
    CLAUDE.md — no Spanish string literals in backend logic)."""
    rounded = round(n)
    return "1 day" if rounded == 1 else f"{rounded:,.0f} days"


# Which of the five provenance values the explanation is describing decides the
# clause about the lead time. 'default' is the one that used to lie.
_LEAD_TIME_CLAUSE_EN = {
    SOURCE_LEARNED: "your supplier takes {days} to deliver (learned from their real deliveries)",
    SOURCE_USER:    "your supplier takes {days} to deliver (lead time you configured)",
    SOURCE_FILE:    "your supplier takes {days} to deliver (lead time from your file)",
    "supplier_rule": "your supplier takes {days} to deliver (rule for this {scope})",
    SOURCE_DEFAULT: "we assume {days} because you have not configured this supplier yet",
}


def usable_on_hand_for(lots: Optional[list], current_stock: float, daily_demand: float,
                       unit_cost: Optional[float], today: date) -> tuple[float, float, Optional[dict]]:
    """`(usable on hand, units expiring before they sell, expiry summary|None)`
    for one product (or one product in one warehouse): on hand minus what FEFO
    says expires before it can sell at `daily_demand` units a DAY (supply-chain
    program, task 8).

    The ONE place that reading is made: the aggregated semáforo, the
    per-warehouse semáforo and the optimizer's opening balance all call it,
    so /hoy and /planning cannot judge the same shelf two ways. Without lots
    the shelf is all usable and the summary is None.
    """
    if not lots:
        return float(current_stock), 0.0, None
    from backend.inventory import shelf_life_math as _shelf
    at_risk, info = _shelf.expiry_assessment(lots, current_stock, daily_demand, unit_cost, today)
    return _shelf.usable_on_hand(current_stock, at_risk), at_risk, info


def build_explanation(
    current_stock: float,
    daily_demand: float,
    coverage_days: Optional[float],
    lead_time: int,
    lead_time_source: str,
    reorder_point: float,
    signal: str,
    lead_time_rule_scope: Optional[str] = None,
    review_period_days: float = 0.0,
    period: str = "daily",
    review_period_source: str = SOURCE_USER,
    expiring_before_sale: float = 0.0,
    incoming_due: float = 0.0,
    covered_by_incoming: bool = False,
) -> dict:
    """
    The reasoning behind a recommendation, as a STRUCTURED value:
    ``{"code": ..., "params": {...}, "text": "<English fallback>"}``.

    Two things changed here and both matter.

    1. It no longer claims the lead time was configured when it was assumed.
       When `lead_time_source` is 'default' the sentence says "we assume 15 days
       because you have not configured this supplier yet" — the honest version of
       what the product used to assert. This sentence is the one we use to earn
       the buyer's trust; getting it wrong is worse than not showing it.

    2. It no longer returns a hardcoded Spanish sentence. The business reasoning
       still lives here (it IS business logic, not presentation), but it leaves
       as a stable code plus its parameters, and the frontend renders the Spanish
       from `translations.ts` — the pattern `AppError` established for errors,
       and what CLAUDE.md requires of every user-facing string.

    `text` is the English fallback, shown only by a client that has no mapping
    for `code`.

    `review_period_days` (stability.md 17/19.3) is the order cadence this
    buyer declared for the supplier, in DAYS. 0.0 (no cadence declared, the
    overwhelming majority of tenants today) keeps the exact code and sentence
    this function has always returned — a screen that has never heard of a
    review period must not change. A positive value switches to
    `inventory_explain_reorder_review` and names the protection interval —
    "covers you until your next order, expected in N days" — because a
    quantity that grew for a new reason and says nothing about it is worse
    than one that did not grow: CLAUDE.md's silent-failures lens applies to a
    NUMBER, not only to a missing send. A client that only knows the older
    code (frontend not yet updated for this — see the module's own comment on
    graceful degradation) falls back to this English `text` rather than
    rendering nothing.
    """
    scope = lead_time_rule_scope or "supplier"

    # The sentence says "you sell X a day, so it lasts you N days". On a weekly
    # or monthly tenant `daily_demand` is per WEEK/MONTH and `coverage_days` is
    # in weeks/months, so a weekly buyer read "you sell 70 a day, it lasts you
    # 3 days" about 10 a day and 3 weeks (math audit 2026-10-01). Converted to
    # calendar days here, the unit the sentence names and the lead time is in.
    dpp = _days_per_period(period)
    daily_demand = float(daily_demand) / dpp
    if coverage_days is not None:
        coverage_days = float(coverage_days) * dpp

    if daily_demand <= 0:
        # No projected sales at all: coverage is effectively unlimited, saying
        # "it lasts you N days" would be nonsense.
        params = {"current_stock": round(float(current_stock), 2)}
        return {
            "code": "inventory_explain_no_demand",
            "params": params,
            "text": (
                f"You have {current_stock:,.0f} units and the forecast projects no sales "
                f"for this product, so there is nothing to replenish right now."
            ),
        }

    # Units on the shelf that expire before they can sell (task 8). Named only
    # when there are some: "Te quedan 300 unidades, de las cuales 200 vencen
    # antes de venderse" — the coverage below is what the other 100 last.
    expiring = round(float(expiring_before_sale or 0.0), 2)
    params = {
        "current_stock": round(float(current_stock), 2),
        "daily_demand": round(float(daily_demand), 2),
        # None means "coverage runs past the forecast horizon" — a real state,
        # not a missing value, and the copy has its own clause for it.
        "coverage_days": round(float(coverage_days), 1) if coverage_days is not None else None,
        "lead_time_days": int(lead_time),
        "lead_time_source": lead_time_source,
        # Which level of the SKU > supplier > category > global cascade won, so
        # the copy can state the precedence explicitly instead of leaving the
        # buyer to guess why this SKU shows this number.
        "lead_time_rule_scope": lead_time_rule_scope,
        "reorder_point": round(float(reorder_point), 2),
        "signal": signal,
    }
    if expiring > 0:
        params["expiring_before_sale"] = expiring
        params["usable_stock"] = round(float(current_stock) - expiring, 2)
    # The shelf alone would order, the units due within the protection
    # interval bring the position to OK (`covered_by_incoming`): without this
    # clause the sentence read "it lasts you 2 days, reorder at 300" next to a
    # quiet signal (Wave A polish, Task 1 minor).
    covered = bool(covered_by_incoming) and float(incoming_due or 0.0) > 0
    if covered:
        params["covered_by_incoming"] = True
        params["incoming_due"] = round(float(incoming_due), 2)

    coverage_en = (
        f"it lasts you {_english_days(coverage_days)}"
        if coverage_days is not None
        else "coverage runs past the forecast horizon"
    )
    lead_en = _LEAD_TIME_CLAUSE_EN.get(
        lead_time_source, _LEAD_TIME_CLAUSE_EN[SOURCE_DEFAULT]
    ).format(days=_english_days(lead_time), scope=scope)
    of_which = (f", {expiring:,.0f} of which expire before they sell," if expiring > 0 else "")
    base = (
        f"You have {current_stock:,.0f} units{of_which} and sell {daily_demand:,.1f} per day, "
        f"so {coverage_en}. Since {lead_en}, you should reorder when stock drops to "
        f"{reorder_point:,.0f} units"
    )
    if signal == "PEDIR_YA":
        text = base + " — you are already below that point, which is why it shows as urgent."
    elif signal == "PEDIR_PRONTO":
        text = base + " — you are getting close to that point, so it is worth ordering this week."
    elif covered:
        text = base + (f" — but {float(incoming_due):,.0f} units already on their way land "
                       f"before you need them, so there is nothing to order now.")
    else:
        text = base + "."

    review_period_days = float(review_period_days or 0.0)
    if review_period_days <= 0:
        # No declared cadence: byte-identical to before this feature existed.
        return {"code": "inventory_explain_reorder", "params": params, "text": text}

    protection_interval = lead_time + review_period_days
    params["review_period_days"] = round(review_period_days, 2)
    params["review_period_source"] = review_period_source
    params["protection_interval_days"] = round(protection_interval, 2)
    text += (
        f" That quantity is sized to last until your NEXT order, not just until this "
        f"one arrives: you order from this supplier roughly every "
        f"{_english_days(review_period_days)}, so it has to cover "
        f"{_english_days(protection_interval)} of demand in total "
        f"({_english_days(lead_time)} for this shipment to arrive, plus "
        f"{_english_days(review_period_days)} before you place the next one)."
    )
    if review_period_source == SOURCE_DEFAULT:
        text += (" You have not told us how often you order from this supplier and "
                 "your orders do not show it yet, so we assume once a week.")
    elif review_period_source == SOURCE_LEARNED:
        text += " That cadence is what your own purchase orders to this supplier show."
    return {"code": "inventory_explain_reorder_review", "params": params, "text": text}


def _aggregate_stock_rows_by_sku(
    stock_rows: list[dict], default_warehouse: str | None = None,
) -> dict[str, dict]:
    """
    Collapse per-warehouse inventory_stock rows into one summary row per SKU:
    current_stock is SUMMED across warehouses (true total stock the tenant
    holds); every other field (lead_time_days, unit_cost, supplier,
    etc.) is taken from a single deterministic representative row (the
    default warehouse if present, else the casefolded-alphabetically-first
    warehouse — warehouse_service.name_precedence_key) — those are per-SKU
    catalog attributes, not per-warehouse quantities, so picking one is
    correct as long as it's deterministic.

    `default_warehouse` is the tenant's ANCHORED default — `warehouses.is_default`
    — and when given it wins over the name ordering. It has to, because
    `warehouse_service.get_demand_shares` already resolves the default that way,
    and the two answers were not the same one.

    Concretely: a tenant whose first warehouse was "Bodega Sur" carries
    is_default there, while the name key puts DEFAULT_WAREHOUSE ("principal")
    first. So 100% of a SKU's demand was attributed to Bodega Sur while the
    aggregated row took that SKU's cost, lead time, MOQ and supplier — and with
    them the headline "valor en bodega" — from principal. Two warehouses, one
    row, and no way to tell from the screen which one it was describing.
    `get_demand_shares`' own comment claimed the question was "answered
    identically everywhere"; this parameter is what makes that true.

    Omitting it falls back to the name key alone, which is what callers holding
    nothing but stock rows can do — that is why it is optional rather than
    required, and why the aggregation itself still issues no query.
    """
    from backend.inventory.warehouse_service import name_precedence_key

    def _key(row: dict) -> tuple:
        wh = row.get("warehouse")
        # The anchored default sorts ahead of everything; the rest keep the
        # shared name ordering so ties stay deterministic.
        return (wh != default_warehouse,) + name_precedence_key(wh)

    by_sku: dict[str, list[dict]] = {}
    for r in stock_rows:
        by_sku.setdefault(r["sku"], []).append(r)

    result: dict[str, dict] = {}
    for sku, rows in by_sku.items():
        rows_sorted = sorted(rows, key=_key)
        representative = dict(rows_sorted[0])
        representative["current_stock"] = sum(float(r["current_stock"] or 0) for r in rows)
        # Each warehouse's minimum is its own shelf: the company's is their sum.
        representative["min_stock"] = sum(float(r.get("min_stock") or 0) for r in rows)
        # Shelf life is typed on whichever row the buyer edited: when the
        # representative has none, the first row that does speaks for the SKU.
        if representative.get("shelf_life_days") is None:
            representative["shelf_life_days"] = next(
                (r["shelf_life_days"] for r in rows_sorted[1:] if r.get("shelf_life_days")), None)
        # Same rule for the box size: a catalogue attribute typed on whichever
        # row the buyer edited. Without it the panel said 37 where the
        # constrained plan (`purchase_plan_service._product_attributes`, which
        # searches every row) said 48 for the same SKU.
        if not (representative.get("case_pack") or 0) > 0:
            representative["case_pack"] = next(
                (r["case_pack"] for r in rows_sorted[1:]
                 if (r.get("case_pack") or 0) > 0), representative.get("case_pack"))
        result[sku] = representative
    return result


# ── Main status calculation ───────────────────────────────────────────────────

def get_inventory_status(tenant_id: str, session_id: str, service_level: float = 0.95,
                         period: str = "daily", *,
                         forecasts: Optional[dict] = None) -> list[dict]:
    """
    Merges inventory_stock with session forecast.
    Includes ABC-XYZ classification, stock trend, and order recommendation.

    `period` (multi-period Phase C): the active planning grain. The session's
    forecast values are per-period demand at that grain, so coverage comes out
    in periods and the signal is judged against the lead time in periods. The
    default "daily" reproduces today's output byte-for-byte (the period helpers
    are the identity for daily).

    Thin public wrapper (positional signature frozen — API + alert/snapshot
    callers): the actual work, including preloaded-data reuse, lives in
    _compute_inventory_status below.
    """
    return _compute_inventory_status(tenant_id, session_id, service_level, period=period,
                                     forecasts=forecasts)


def get_stock_only_status(tenant_id: str, service_level: float = 0.95, period: str = "daily",
                          stock_rows: Optional[list] = None) -> list[dict]:
    """Every stock row of a tenant that has NO completed forecast yet.

    Stock arrives before sales history more often than not: a customer who
    connects the ERP first had 300 synced rows in `inventory_stock` and an
    Inventario screen that said "0 SKUs". This lists them with what is known
    (quantity, warehouses, supplier, cost) and the honest SIN_DATOS signal —
    no demand, no coverage, no recommended quantity, because there is no
    forecast to derive one from. A customer commitment still raises its own
    order signal exactly as it does for any SKU without a forecast.

    Never feeds planning: it is not a session, writes nothing to the
    recommendation log and is only served when the caller asks for it.
    `stock_rows` lets a warehouse-scoped caller pass its own rows."""
    if stock_rows is None:
        stock_rows = list_stock(tenant_id)
    items = _compute_inventory_status(tenant_id, None, service_level, period=period,
                                      stock_rows=stock_rows)
    by_sku: dict[str, list[dict]] = {}
    for r in stock_rows:
        by_sku.setdefault(r["sku"], []).append({
            "warehouse": r.get("warehouse"),
            "current_stock": float(r["current_stock"]) if r.get("current_stock") is not None else None,
        })
    for item in items:
        # ABC ranks by value moved; with no demand there is no ranking to state
        # (every row would read "C", a verdict nobody made).
        item["abc"] = "?"
        item["abc_xyz"] = "?"
        item["abc_basis"] = None
        item["abc_estimated"] = False
        item["warehouses"] = sorted(by_sku.get(item["sku"], []), key=lambda w: str(w["warehouse"] or ""))
    return items


def _compute_inventory_status(
    tenant_id: str, session_id: Optional[str], service_level: float = 0.95,
    *,
    forecasts: Optional[dict] = None,
    stock_rows: Optional[list] = None,
    learned_lead_times: Optional[dict] = None,
    incoming_detail: Optional[list] = None,
    period: str = "daily",
    signal_threshold_patch: Optional[tuple] = None,
) -> list[dict]:
    """
    Implementation of get_inventory_status. The keyword-only args accept
    preloaded data (raw get_forecasts blob, list_stock rows,
    get_learned_lead_times map, get_incoming_detail rows) so
    run_daily_inventory_alerts can fetch each ONCE per tenant and share them
    with get_inventory_status_by_warehouse instead of double-fetching; None
    means fetch here as always. Inputs are never mutated (rollup_by_sku copies).

    `signal_threshold_patch` = (scope_type, scope_value, triple-or-None) is the
    settings preview asking "what would the semáforo say if these multipliers
    were saved". It is applied to the rule index the SAME resolver reads, and a
    patched pass is never written to the recommendation log — it describes a
    hypothetical, not what the tenant was told.
    """
    from backend.db import session_store
    from backend.inventory.series import rollup_by_sku

    # No session (get_stock_only_status): no forecast exists, so every stock
    # row is listed and none can get a demand-driven signal.
    stock_only = session_id is None
    if forecasts is None:
        forecasts = {} if stock_only else (session_store.get_forecasts(tenant_id, session_id) or {})
    # Store-keyed sessions ("sku│store") collapse to per-SKU totals here — this
    # view is the whole-tenant aggregate; the per-warehouse view is
    # get_inventory_status_by_warehouse. Legacy dicts pass through unchanged.
    forecasts = rollup_by_sku(forecasts)

    # Try to pull CV per SKU from the quality report stored in training_result
    cv_by_sku: dict[str, Optional[float]] = {}
    # And which model actually won for each SKU, so the recommendation is
    # computed from that one instead of the mean of every model trained.
    best_model: dict[str, str] = {}
    # Measured cumulative demand uncertainty per SKU, when the engine produced
    # it. Absent for older sessions and for champions that ran no rolling-origin
    # backtest — the safety stock falls back to the classical formula.
    demand_risk: dict[str, dict] = {}
    service_level_caveats: dict[str, str] = {}
    try:
        result = {} if stock_only else (session_store.get_training_result(tenant_id, session_id) or {})
        quality: dict = result.get("data_quality") or {}
        for sku_key, q in quality.items():
            if isinstance(q, dict):
                cv_by_sku[str(sku_key)] = q.get("cv")
        best_model = best_model_by_sku((result.get("metrics") or {}).get("rows") or [])
        service_level_caveats = _service_level_caveats(result, best_model)
        demand_risk = {
            str(k): v for k, v in (result.get("demand_risk") or {}).items()
            if isinstance(v, dict)
        }
    except Exception as e:
        log.debug("cv_by_sku lookup failed for session=%s: %s", session_id, e)

    if stock_rows is None:
        stock_rows = list_stock(tenant_id)
    # One query for the whole request, not one per row: which warehouse
    # represents a SKU must be the same warehouse that owns its demand (see
    # _aggregate_stock_rows_by_sku).
    from backend.inventory import warehouse_service as _wh
    stock_map = _aggregate_stock_rows_by_sku(
        stock_rows, _wh.get_default_warehouse_name(tenant_id),
    )

    # What is already on its way: open purchase orders and transfers in
    # transit (see get_incoming_detail for the one rule). One query pair for
    # the whole tenant, never inside the SKU loop. Long-overdue PO lines are
    # left out of the count (incoming_split) and named on the row instead, so
    # "Ver por qué" says why they stopped counting — only when loaded here; a
    # caller that preloaded the detail (the alert loop) names none.
    incoming_excluded: dict = {}
    if incoming_detail is None:
        incoming_detail, _incoming_stale = incoming_split(tenant_id)
        incoming_excluded = excluded_by_key(_incoming_stale)
    incoming_qty = sum_incoming(incoming_detail)
    incoming_sources = incoming_sources_by_key(incoming_detail)

    # Scope strictly to the SKUs forecast in THIS session. inventory_stock is a
    # tenant-wide table (no session_id column) that accumulates rows from every
    # session ever run for this tenant, so it must never be the source of which
    # SKUs to display — only of the stock fields to enrich a SKU already present
    # in the active session's forecasts. Otherwise, stale/unrelated SKUs from
    # past sessions leak into sessions that never uploaded them.
    # A SKU with an open commitment is listed even with no forecast of its own
    # (a new product a customer already ordered): it never reached the loop, so
    # the commitment was invisible. No forecast is invented for it below.
    from backend.inventory import committed_demand_service as _cd_all
    _committed_skus = _cd_all.active_by_sku(tenant_id)
    all_skus = sorted(set(forecasts.keys()) | set(_committed_skus.keys()))
    if stock_only:
        # Without a session there is no "this session's SKUs" to scope to: the
        # stock rows themselves are the catalogue the person has.
        all_skus = sorted(set(all_skus) | set(stock_map.keys()))

    # Forecast by analogy: a product the engine could not train (too little
    # history) can be planned from the products a person said it sells like.
    # Empty for a tenant that defined none, which leaves every row as it was.
    # A failure here must not take the status screen down, but it is logged and
    # the products stay SIN_DATOS exactly as before (never a guessed number).
    analogy_serving: dict = {}
    analogy_retired: dict = {}
    analogy_unavailable: dict = {}
    try:
        from backend.inventory import analogy_service as _an_svc
        _analogies = _an_svc.active_by_sku(tenant_id)
        if _analogies:
            analogy_serving, analogy_retired, analogy_unavailable = \
                _an_svc.plan_analogies(_analogies, forecasts, best_model)
            if analogy_retired and signal_threshold_patch is None:
                # First time the trained model is seen to have taken over: say
                # so on the ledger, once.
                _an_svc.mark_superseded(
                    tenant_id,
                    [a["id"] for a in analogy_retired.values() if not a.get("superseded_at")],
                    session_id)
            all_skus = sorted(set(all_skus) | set(analogy_serving) | set(analogy_unavailable))
    except Exception:
        log.exception("forecast by analogy skipped for tenant=%s", tenant_id)
        analogy_serving, analogy_retired, analogy_unavailable = {}, {}, {}

    # Real lead times learned from recorded receptions, one query for the whole
    # tenant (never per SKU inside the loop).
    if learned_lead_times is None:
        learned_lead_times = get_learned_lead_times(tenant_id)

    # How many receptions each supplier has recorded so far — including the
    # ones still short of the threshold, which `learned_lead_times` filters out.
    # Without it the UI can say "we assumed this lead time" but not "and here is
    # what has to happen for us to stop assuming it".
    try:
        observation_counts = get_supplier_observation_counts(tenant_id)
    except Exception as e:
        log.debug("supplier observation counts failed tenant=%s: %s", tenant_id, e)
        observation_counts = {}

    # Per-SKU primary supplier (sku_suppliers), one query for the whole tenant.
    # The stock row's free-text supplier still wins when set — it is what the
    # buyer typed on the SKU card — but a SKU with no name there now inherits
    # its configured primary instead of showing "sin proveedor".
    from backend.inventory import supplier_service as _sup_svc
    from backend.inventory import stock_defaults_service as _sd_svc
    try:
        primary_suppliers = _sup_svc.get_primary_suppliers_map(tenant_id)
    except Exception as e:
        log.debug("primary supplier map lookup failed tenant=%s: %s", tenant_id, e)
        primary_suppliers = {}

    # Lead-time VARIABILITY, for the safety-stock formula's lead-time-variance
    # term (stability.md 17a): the standard deviation of the same receptions
    # `learned_lead_times` averages, and — for suppliers thin on receptions —
    # the `lead_time_std` configured on the supplier record. Two more
    # tenant-wide queries, never per SKU.
    learned_lead_time_stds = get_learned_lead_time_stds(tenant_id)
    try:
        configured_lead_time_stds = _sup_svc.get_lead_time_std_map(tenant_id)
    except Exception as e:
        log.debug("configured lead-time std lookup failed tenant=%s: %s", tenant_id, e)
        configured_lead_time_stds = {}

    # Order cadence per supplier (stability.md 17/19.3): how often this buyer
    # actually places an order with this supplier, which the protection
    # interval needs alongside the lead time (see `_calc_recommended`):
    # declared, else learned from the order book, else the assumed weekly
    # cycle. Tenant-wide queries, never per SKU.
    try:
        review_period_map, review_period_sources = _sup_svc.get_effective_review_periods(tenant_id)
    except Exception as e:
        log.debug("review period map lookup failed tenant=%s: %s", tenant_id, e)
        review_period_map, review_period_sources = {}, {}

    # Supplier/category/global planning rules, one query for the whole tenant.
    # A distributor configures 12 suppliers, not 2.000 SKUs — this is where that
    # configuration enters the recommendation.
    rule_index = _sd_svc.build_rule_index(tenant_id)
    if signal_threshold_patch is not None:
        rule_index = _sig_th.patch_rule_index(rule_index, *signal_threshold_patch)
    # What the service level means for this company (cycle | fill_rate) —
    # company-wide, read off the rule index already in hand (no query).
    service_target = _svc_target.resolve_service_target(rule_index)

    # Declared events (stability.md 19.5): a saved "Semana Santa, x1.8,
    # 24th-31st" must reach the decision itself, not just the what-if
    # simulator. One tenant-wide query for the events plus one per active
    # event for its overrides — never per SKU, same discipline as every
    # other tenant-wide map above.
    today = tenant_today(tenant_id)
    active_events = _active_events_window(tenant_id, today)
    overrides_by_event: dict[str, dict] = {
        ev["id"]: _index_overrides(get_event_multipliers(tenant_id, ev["id"]))
        for ev in active_events if not ev.get("_promotion")
    }
    # Manual forecast adjustments ("+15%, promotion", by who): one query for the
    # whole tenant, applied beside the events below and always named on the row.
    adjustments_by_sku = {} if stock_only else _fa_svc.active_by_sku(tenant_id, session_id, today)
    # Orders customers placed ahead of time: units inside the protection interval
    # are added on top of the forecast and named on the row. Empty for a tenant
    # that recorded none, which leaves every number below exactly as it was.
    from backend.inventory import committed_demand_service as _cd_svc
    committed_by_sku = _committed_skus

    # Per-SKU views of the incoming maps, built ONCE. The loop used to scan
    # every (sku, warehouse) key for every SKU — quadratic in the catalogue.
    # Iteration order of the source dicts is preserved so the float sums and
    # the order of the source lists are the same as before.
    incoming_by_sku: dict[str, float] = {}
    for (i_sku, _w), q in incoming_qty.items():
        incoming_by_sku[i_sku] = incoming_by_sku.get(i_sku, 0) + q
    incoming_sources_by_sku: dict[str, list] = {}
    for (i_sku, _w), srcs in incoming_sources.items():
        incoming_sources_by_sku.setdefault(i_sku, []).extend(srcs)
    incoming_excluded_by_sku: dict[str, list] = {}
    for (i_sku, _w), srcs in incoming_excluded.items():
        incoming_excluded_by_sku.setdefault(i_sku, []).extend(srcs)
    # The same rows with their arrival dates, for the position the signal reads.
    incoming_detail_by_sku: dict[str, list] = {}
    for d in incoming_detail:
        incoming_detail_by_sku.setdefault(d["sku"], []).append(d)

    # Sparkline history for every SKU that has stock: three queries for the
    # whole catalogue, not three per row.
    history_by_sku: dict[str, list[dict]] = {}
    try:
        history_by_sku = get_stock_history_batch(
            tenant_id, [k for k in all_skus if k in stock_map], days=14)
    except Exception as e:
        log.debug("stock history sparkline batch failed tenant=%s: %s", tenant_id, e)

    items: list[dict] = []
    # Lots with expiry dates (empty for a company that does not use them).
    from backend.inventory import lot_service as _lots
    from backend.inventory import shelf_life_math as _shelf
    lots_by_sku = _lots.status_lots(tenant_id)

    for sku in all_skus:
        stock = stock_map.get(sku)
        model_forecasts = forecasts.get(sku, {})
        # Where this row's demand comes from. A trained model, or - only while
        # there is none - the analogy a person defined (never presented as a
        # trained forecast: the row says so and is low confidence).
        forecast_source = "trained" if model_forecasts else None
        analogy_applied: list[dict] = []
        if not model_forecasts and sku in analogy_serving:
            model_forecasts = analogy_serving[sku]["model_forecasts"]
            forecast_source = "analogy"
            analogy_applied = [analogy_serving[sku]["applied"]]

        primary           = primary_suppliers.get(sku) or {}
        supplier          = (stock.get("supplier") if stock else None) or primary.get("supplier_name")
        supplier_id       = (primary.get("supplier_id")
                             if supplier_key(supplier) == supplier_key(primary.get("supplier_name"))
                             else None)
        category          = stock.get("category") if stock else None
        # SKU > supplier rule > category rule > global rule > system default,
        # reporting which level won. A stock row whose lead_time_days is 15
        # only because that is the schema default does NOT count as configured —
        # that is exactly what the provenance columns exist to distinguish.
        _lt_cfg, lead_time_config_source, lead_time_rule_scope = _sd_svc.resolve_field(
            "lead_time_days", stock, rule_index, supplier=supplier, category=category,
        )
        lead_time_config = int(_lt_cfg if _lt_cfg is not None else DEFAULT_LEAD_TIME_DAYS)
        lead_time, lead_time_source, lead_time_learned = resolve_lead_time(
            lead_time_config, supplier, learned_lead_times, lead_time_config_source,
        )
        if lead_time_source == SOURCE_LEARNED:
            # Receptions beat the cascade outright, so the rule scope no longer
            # describes where the number came from.
            lead_time_rule_scope = None
        current_stock = float(stock["current_stock"]) if stock else None
        _moq_val, moq_source, moq_rule_scope = _sd_svc.resolve_field(
            "moq", stock, rule_index, supplier=supplier, category=category,
        )
        moq = float(_moq_val if _moq_val is not None else DEFAULT_MOQ)

        has_forecast = bool(model_forecasts)
        has_stock    = stock is not None and current_stock is not None
        analogy_note = analogy_unavailable.get(sku)
        if analogy_applied and not has_stock:
            # The semaphore cannot run without a stock figure, so the analogy
            # moved nothing on this row: say so instead of claiming it applied.
            analogy_note = {"analogy_id": analogy_applied[0]["analogy_id"],
                            "references_missing": [], "reason": "no_stock"}
            analogy_applied, forecast_source = [], None
        adjustments_applied: list[dict] = []
        committed_applied: list[dict] = []
        committed_only: Optional[dict] = None

        _sl_val, service_level_source, service_level_rule_scope = _sd_svc.resolve_field(
            "service_level", stock, rule_index, supplier=supplier, category=category,
        )
        _cost_val, unit_cost_source, _ = _sd_svc.resolve_field(
            "unit_cost", stock, rule_index, supplier=supplier, category=category,
        )
        # The caller-supplied `service_level` is the tenant-wide preference; it
        # outranks the hardcoded system default but not a per-SKU value or a
        # rule, so it only applies when the cascade fell all the way through.
        # Preserves the pre-provenance behavior exactly.
        sku_service_level = (
            float(service_level) if service_level_source == SOURCE_DEFAULT
            else float(_sl_val)
        )
        # The semáforo's lead-time multipliers for this SKU: supplier >
        # category > tenant > defaults, resolved as one triple.
        sku_thresholds = _sig_th.resolve_signal_thresholds(
            rule_index, supplier=supplier, category=category,
        )

        # Company-wide for this SKU: the aggregated row sums every warehouse's
        # stock, so it must sum every warehouse's incoming too. Hoisted above the
        # branch so a row without a forecast still reports what is on its way.
        sku_incoming = incoming_by_sku.get(sku, 0)
        shelf_days = stock.get("shelf_life_days") if stock else None
        shelf_note = expiry_info = None
        # Order cadence (stability.md 17/19.3), in DAYS, resolved ONCE for the
        # row: the event window, the committed orders, the cushion, the
        # explanation and the no-forecast cover all read this one value.
        review_period_days = _resolve_review_period_days(supplier, review_period_map)

        if has_forecast and has_stock:
            # Per-period demand: average over as many forecast buckets as the
            # lead time spans in periods, and judge the signal against the lead
            # time expressed in the same period. For daily all three helpers are
            # the identity, so this path is byte-identical to before Phase C.
            lt_periods = _lead_time_in_periods(lead_time, period)
            steps = _steps_for_lead_time(lead_time, period)
            avg_daily, avg_std = _avg_daily_forecast(
                model_forecasts, steps, best_model.get(sku)
            )
            # Declared events (stability.md 19.5): when the lead-time window
            # starting TODAY overlaps a saved event, the demand that drives
            # the reorder point and the recommended quantity carries that
            # event's multiplier — blended for however much of the window
            # the event actually covers (see `_event_demand_multiplier`).
            # `avg_daily` itself stays the plain forecast (what the model
            # actually predicts, shown as "daily_demand"); `avg_daily_eff` is
            # what plans against it. Only the MEAN demand is scaled — the
            # model's own measured spread (avg_std / the demand_risk band)
            # describes ordinary conditions and scaling it would invent data
            # this product has no basis for; the lead-time-variance term
            # still grows with it because that term is already `z * avg_daily
            # * lead_time_std`, proportional to demand by construction.
            # The multiplier applied is what this SKU's own forecast does not
            # already carry for those dates (see `_event_demand_multiplier`).
            #
            # The window is the PROTECTION PERIOD P = L + R, the days the order
            # has to cover, not the lead time alone: an event or an adjustment
            # counts on the days it covers inside P, once, so the demand over P
            # is the sum of the daily adjusted forecast (Task 9).
            window_days = lead_time + review_period_days
            event_mult, events_applied, event_daily = _event_demand_multiplier_daily(
                {"sku": sku, "family": stock.get("family") if stock else None,
                 "category": category},
                today, window_days, active_events, overrides_by_event,
                model_forecasts=model_forecasts, preferred_model=best_model.get(sku),
                period=period,
            ) if active_events else (1.0, [], {})
            # A person's adjustment of this product's forecast (who/why on the
            # row): the same day-by-day arithmetic over P as an event. A
            # "promotion" adjustment on a declared event's dates is not
            # stacked on it: on those days the larger of the two applies.
            stacked_mult, adjustments_applied = _fa_svc.stack_with_events(
                adjustments_by_sku.get(sku), today, window_days,
                event_mult, events_applied, event_daily, active_events)
            avg_daily_eff = avg_daily * stacked_mult
            # Committed customer orders due inside the protection interval, as an
            # extra rate that adds exactly their units over that interval (see
            # committed_demand_service). Only evaluated when the SKU has any.
            _committed_units = 0.0
            if committed_by_sku.get(sku):
                _committed_units, committed_applied = _cd_svc.committed_units(
                    committed_by_sku[sku], today, window_days)
                avg_daily_eff += _cd_svc.extra_rate(
                    _committed_units,
                    lt_periods + _lead_time_in_periods(review_period_days, period))
            # USABLE stock (supply-chain program, task 8): on hand minus the
            # units FEFO says expire before they can be sold. It, not the
            # shelf, drives coverage, the position, the signal and the
            # quantity — 300 on hand with 200 about to expire is 100 that will
            # sell. Equal to the shelf for a product without lots.
            usable_stock, at_risk_units, expiry_info = usable_on_hand_for(
                lots_by_sku.get(sku), current_stock, avg_daily_eff / _days_per_period(period),
                float(stock["unit_cost"]) if stock.get("unit_cost") is not None else None,
                today)
            coverage_days = usable_stock / avg_daily_eff if avg_daily_eff > 0 else 9999.0
            # The measured band belongs to ONE model's forecast. Pairing it with
            # a different model's point forecast would mix a global model's
            # error distribution with, say, prophet's numbers — a plausible
            # figure describing nothing.
            sku_risk = demand_risk.get(sku)
            if sku_risk and sku_risk.get("model") != best_model.get(sku):
                sku_risk = None
            # Lead-time variance term (stability.md 17a): DAYS, resolved per
            # supplier, then converted into the same period units as lt_periods
            # — the exact conversion `lead_time` itself already went through.
            lt_std_days, lt_std_source = _resolve_lead_time_std(
                supplier, learned_lead_time_stds, configured_lead_time_stds, lead_time,
            )
            lt_std_periods = _lead_time_in_periods(lt_std_days, period)
            # Order cadence (resolved above), into this period's units — the
            # same conversion the lead time itself and its std went through.
            review_periods = _lead_time_in_periods(review_period_days, period)
            # The PROTECTION INTERVAL an order has to last through: the lead
            # time plus the review period (declared, learned from the order
            # book, or the assumed weekly cycle) — see `_calc_recommended`.
            protection_interval = lt_periods + review_periods
            # Reorder point ahead of the signal (stability.md 17c): the signal's
            # ordering boundary IS the reorder point, so it must exist before
            # `_calc_signal` is called, not after.
            _demand_lt  = round(avg_daily_eff * protection_interval, 2)
            _safety_model = _safety_stock(
                avg_std, protection_interval, sku_service_level, sku_risk,
                avg_daily=avg_daily_eff, lead_time_std=lt_std_periods,
                review_period=review_periods, service_target=service_target,
            )
            _min_floor = _min_stock_floor(stock)
            _safety      = round(max(_safety_model, _min_floor), 2)
            reorder_point = round(_demand_lt + _safety, 2)
            reorder_point_days = reorder_point / avg_daily_eff if avg_daily_eff > 0 else 9999.0
            # `_calc_signal`'s own `lead_time` argument stays the PLAIN lead
            # time (not the protection interval): PEDIR_YA keeps meaning "less
            # than half a LEAD TIME of cover" regardless of order cadence, and
            # that invariant (reorder_point_days >= lead_time > 0.5*lead_time)
            # only strengthens once the reorder point also carries the review
            # period — see `_calc_signal`'s docstring.
            # The signal reads the INVENTORY POSITION (supply-chain audit
            # 2026-12-13, S3): the shelf plus what is due within the protection
            # interval (`incoming_due_within`). `coverage_days` stays the
            # (usable) shelf alone, for display.
            incoming_due = incoming_due_within(
                incoming_detail_by_sku.get(sku, []), today, lead_time,
                lead_time + review_period_days)
            position_qty = usable_stock + incoming_due
            position_coverage = position_qty / avg_daily_eff if avg_daily_eff > 0 else 9999.0
            signal = _calc_signal(position_coverage, lt_periods, reorder_point_days,
                                  sku_thresholds)
            # Math audit 2026-10-01: no stock and no forecast demand is an
            # empty shelf nobody is selling from, not overstock. The 9999
            # coverage sentinel means "dead SKU WITH stock"; without stock there
            # is nothing to order and nothing tied up, so the signal is OK.
            if avg_daily_eff <= 0 and current_stock <= 0:
                signal = "OK"
            # What the shelf alone would say, asked only when something is due
            # (with nothing on its way the position IS the shelf: one
            # `_calc_signal` call per row, as before).
            # - covered_by_incoming: the shelf would order, what is on its way
            #   brings the position to OK. /compras says so instead of listing it.
            # - excess_from_incoming (R-1, 2026-12-13): the position is
            #   SOBRESTOCK but the shelf is not. The excess is projected from an
            #   order still on its way — reduce or cancel it — not stock on
            #   the shelf, and screens must not call it shelf overstock.
            shelf_signal = (
                _calc_signal(coverage_days, lt_periods, reorder_point_days, sku_thresholds)
                if position_qty > usable_stock else signal)
            covered_by_incoming = signal == "OK" and shelf_signal in _ORDERING_SIGNALS
            excess_from_incoming = signal == "SOBRESTOCK" and shelf_signal != "SOBRESTOCK"
            # R-2: the quantity subtracts the SAME incoming the position counts
            # (due within the protection interval). An order landing after it
            # cannot protect this interval, so it must not zero the order either.
            # Sized against the usable stock (task 8), never the shelf.
            recommended = _calc_recommended(
                usable_stock, avg_daily_eff, avg_std, lt_periods, moq,
                sku_service_level, risk=sku_risk, incoming=incoming_due,
                lead_time_std=lt_std_periods, review_period=review_periods,
                case_pack=(stock.get("case_pack") if stock else None),
                min_stock=_min_floor, service_target=service_target,
            )
            recommended = _gate_recommended_by_signal(signal, recommended)
            # Shelf life: never recommend more than can sell before it expires.
            # None for a SKU with no shelf life, which leaves the row as it was.
            if shelf_days:
                recommended, shelf_note = _shelf.cap_to_shelf_life(
                    shelf_days, avg_daily_eff / _days_per_period(period),
                    # The incoming the POSITION counts (due within the
                    # protection interval, R-2), not every open order: one
                    # landing after the interval cannot protect it, so it must
                    # not shrink what may be bought for it (Wave A polish).
                    _shelf.usable_stock(current_stock, at_risk_units, incoming_due),
                    recommended, moq,
                    case_pack=(stock.get("case_pack") if stock else None))
            inventory_value = (
                round(current_stock * float(stock["unit_cost"]), 2)
                if stock.get("unit_cost") is not None else None
            )
            # The breakdown is a sum the buyer can redo by hand:
            #   daily demand x protection days = LT demand; + safety - stock
            #   - incoming = before rounding. Three things kept it from adding
            #   up (math audit 2026-10-01): `daily_demand` was per PERIOD on a
            #   weekly tenant (70/"day" x 14 days = "140"); it was the plain
            #   forecast while LT demand used the event-adjusted rate; and the
            #   units already on their way were subtracted from `final_qty`
            #   but missing from the steps, so "before rounding 150" was
            #   followed by an order of 50.
            _antes_moq   = round(max(0.0, _demand_lt + _safety - usable_stock
                                     - max(0.0, incoming_due)), 2)
            calc_explanation = {
                "daily_demand":    round(avg_daily_eff / _days_per_period(period), 2),
                # The step of the sum: only what lands within the protection
                # interval. The rest is still on its way (`incoming_qty` on the
                # row) but cannot protect this interval, so it is named apart.
                "incoming":        round(max(0.0, float(incoming_due)), 2),
                "incoming_beyond_protection": round(
                    max(0.0, float(sku_incoming) - float(incoming_due)), 2),
                # Open PO lines NOT subtracted above: overdue by more than their
                # own lead time, so no longer trusted to arrive (incoming_split).
                # Empty when none.
                "incoming_excluded": list(incoming_excluded_by_sku.get(sku, [])),
                "lead_time_days":    lead_time,
                # Where the lead time came from, so the breakdown labels it the
                # same way /hoy does — now across all five real sources, not the
                # old learned/configured pair that called an untouched row
                # "configured".
                "lead_time_source":  lead_time_source,
                "lead_time_rule_scope": lead_time_rule_scope,
                # The lead-time spread the cushion was sized with, in DAYS, and
                # where it came from: learned | supplier_rule | default.
                "lead_time_std_days": round(lt_std_days, 2),
                "lead_time_std_source": lt_std_source,
                "lead_time_demand": _demand_lt,
                # `lead_time_demand` split into its parts, in units over the
                # protection interval: what the plain forecast sells, what the
                # declared events add on the days they cover, what manual
                # adjustments add on theirs, and the committed customer orders.
                # They add up to `lead_time_demand`.
                "base_demand_over_protection": round(avg_daily * protection_interval, 2),
                "event_units": round(avg_daily * (event_mult - 1.0) * protection_interval, 2),
                "adjustment_units": round(
                    avg_daily * (stacked_mult - event_mult) * protection_interval, 2),
                "committed_units": round(_committed_units, 2),
                "safety_stock":      _safety,
                # Which method set it (see `_safety_stock_method`).
                "safety_stock_method": _safety_stock_method(
                    sku_risk, protection_interval, sku_service_level),
                # Set when the buyer's own minimum, not the model, set the cushion.
                "min_stock_floor": (_min_floor if _min_floor > _safety_model else None),
                "current_stock":      current_stock,
                "antes_moq":         _antes_moq,
                "moq":               moq,
                # The supplier's box: `final_qty` is rounded up to whole boxes.
                "case_pack":         (float(stock["case_pack"]) if stock and stock.get("case_pack") else None),
                "final_qty":    recommended,
                # Order cadence (stability.md 17/19.3), in DAYS (not periods —
                # this is what a date is built from). 0 = no declared cadence;
                # `lead_time_days + review_period_days` is the protection
                # interval this quantity was actually sized to cover, which is
                # what "Ver por qué" has to name or the number just grows with
                # nothing explaining why.
                "review_period_days":      round(review_period_days, 2),
                "review_period_source":    _resolve_review_period_source(supplier, review_period_sources),
                "protection_interval_days": round(lead_time + review_period_days, 2),
                # The service level the safety stock above was sized for: this
                # SKU's own (SKU > rule > tenant preference), so the breakdown
                # names the real target instead of a fixed 95%.
                "service_level":   sku_service_level,
                # What that percentage MEANT for this cushion: `cycle` (no
                # stock-out per order cycle) or `fill_rate` (share of units
                # served). It is the definition actually USED — a SKU whose
                # cushion came from the measured band says `cycle` even when
                # the company chose fill rate (see `_fill_rate_z`), and
                # `service_target_configured` carries the company's choice so
                # the footer can say why the two differ.
                "service_target": _service_target_used(
                    avg_std, protection_interval, sku_service_level, sku_risk,
                    avg_daily_eff, lt_std_periods, review_periods, service_target),
                "service_target_configured": service_target,
                # Which declared event(s) moved this number and by how much —
                # empty when none apply. A number that silently changed is
                # worse than one that did not change at all (CLAUDE.md /
                # silent-failures): this is what lets "Ver por qué" name the
                # event instead of leaving the buyer to notice the quantity
                # moved on its own.
                "events_applied": events_applied,
                # Manual forecast adjustments that moved this number: who, by
                # how much, why. Empty when none apply.
                "adjustments_applied": adjustments_applied,
                # Customer orders placed ahead of time that moved this number:
                # who, when, how many units. Empty when none apply.
                "committed_applied": committed_applied,
                # An analogy stood in for the model: named here so the
                # breakdown never reads as a trained forecast. Empty otherwise.
                "analogy_applied": analogy_applied,
            }
            if shelf_note is not None:
                calc_explanation["shelf_life"] = shelf_note
            if expiry_info is not None:
                # "Vence antes de venderse": the step between the shelf and
                # the usable stock, so the sum still adds up by hand
                # (LT demand + safety - stock + this - incoming = before rounding).
                calc_explanation["expiring_before_sale"] = round(at_risk_units, 2)
            if recommended <= 0:
                # Enough stock: keep the numbers (the what-if simulator needs
                # them) but flag it so the tooltip shows "no ordering needed".
                calc_explanation["suficiente"] = True

            # Reorder point: the stock level at which an order must be placed so
            # the shipment arrives before the shelf empties (lead-time demand
            # plus the safety cushion). Computed earlier now, ahead of the
            # signal — see the comment above `_demand_lt`.
            explanation_obj = build_explanation(
                # The SHELF, as the buyer counts it; the units that expire
                # before they sell are named in their own clause, and the
                # coverage (computed on what is left) still adds up.
                current_stock=current_stock,
                expiring_before_sale=current_stock - usable_stock,
                # The effective (event-adjusted) rate: `coverage_days` and
                # `reorder_point` below were both computed from it, and the
                # sentence's own arithmetic (current_stock / daily_demand ==
                # coverage_days) must hold even when an event is moving the
                # number — a mismatched sentence would look like a second bug,
                # not the one line explaining the first.
                daily_demand=avg_daily_eff,
                coverage_days=round(coverage_days, 1) if coverage_days < 9990 else None,
                lead_time=lead_time,
                lead_time_source=lead_time_source,
                reorder_point=reorder_point,
                signal=signal,
                lead_time_rule_scope=lead_time_rule_scope,
                review_period_days=review_period_days,
                review_period_source=_resolve_review_period_source(supplier, review_period_sources),
                period=period,
                incoming_due=incoming_due,
                covered_by_incoming=covered_by_incoming,
            )
        else:
            avg_daily = avg_std = None
            coverage_days = None
            position_qty = position_coverage = None
            usable_stock = None
            covered_by_incoming = excess_from_incoming = False
            lt_std_days = lt_std_source = None
            signal = "SIN_DATOS"
            recommended = None
            if lots_by_sku.get(sku) and has_stock:
                # No forecast: only lots already past their date can be called
                # lost; nothing is projected.
                _, expiry_info = _shelf.expiry_assessment(
                    lots_by_sku[sku], current_stock, None,
                    float(stock["unit_cost"]) if stock.get("unit_cost") is not None else None,
                    today)
            # What the stock is worth is stock x cost: it needs no forecast. A
            # company that imported stock with costs and had not trained yet
            # read "Valor inventario —" over products whose every unit and
            # cost were on file.
            inventory_value = (
                round(current_stock * float(stock["unit_cost"]), 2)
                if has_stock and stock.get("unit_cost") is not None else None
            )
            calc_explanation = None
            reorder_point = None
            explanation_obj = None
            # No forecast or no stock row: the semaphore cannot run, but a
            # commitment must not vanish with it. Show its units and, when the
            # stock plus incoming does not cover it, say an order is needed.
            # No forecast is invented (see committed_demand_service).
            if committed_by_sku.get(sku):
                _cover = _cd_svc.cover_without_forecast(
                    committed_by_sku[sku], today, lead_time,
                    review_period_days,
                    current_stock if has_stock else None, sku_incoming, moq)
                committed_applied = _cover["applied"]
                committed_only = _cover
                if _cover["signal"]:
                    signal = _cover["signal"]
                    recommended = _cover["recommended"]

        # Recent stock history (last 14 days, at most 10 points for sparkline)
        history: list[dict] = history_by_sku.get(sku, [])[-10:] if has_stock else []

        # "__all__" is the internal sentinel used when the dataset has no SKU/group
        # column (single-series session) — it must never surface unexplained as a SKU
        # name in the UI, so give it a friendly label traceable to its real cause.
        # English: the frontend recognises the sentinel and renders its own label
        # (`inventory.single_series_label`); this is the fallback for a client
        # that does not.
        display_name = stock.get("display_name") if stock else None
        if sku == "__all__" and not display_name:
            display_name = "Single series (no SKU column)"

        items.append({
            "sku":                sku,
            "display_name":       display_name,
            "current_stock":       current_stock,
            "min_stock":       float(stock["min_stock"]) if stock else 0.0,
            "lead_time_days":     lead_time,
            # Which lead time the recommendation actually used, and where it came
            # from: user | file | supplier_rule | learned | default. 'default'
            # is the honest answer the schema could not express before, and the
            # one the UI badges as an assumption of ours rather than the
            # tenant's data.
            "lead_time_source":     lead_time_source,
            # supplier | category | global — set only when a stock_defaults rule
            # won, so the copy can state the precedence instead of leaving the
            # buyer to guess why this SKU shows this number.
            "lead_time_rule_scope": lead_time_rule_scope,
            "lead_time_configured": lead_time_config,
            "lead_time_learned":  lead_time_learned,
            # The lead-time spread behind the cushion and its provenance
            # (learned | supplier_rule | default); None without a forecast.
            "lead_time_std_days":   round(lt_std_days, 2) if lt_std_days is not None else None,
            "lead_time_std_source": lt_std_source,
            # State of the lead-time learning for THIS SKU's supplier: how many
            # of their deliveries we have recorded and how many we need before
            # the learned average replaces the configured value. Shipping the
            # threshold with the data keeps the UI from hardcoding a number that
            # could disagree with the one the planner actually applies.
            "lead_time_observations": observation_counts.get(
                supplier_key(supplier), 0),
            "lead_time_observations_needed": MIN_LEAD_TIME_OBSERVATIONS,
            "reorder_point":        reorder_point,
            # English fallback sentence; the frontend renders Spanish from
            # `explanation_code` + `explanation_params` (CLAUDE.md — no Spanish
            # string literals in backend logic).
            "explanation":          (explanation_obj or {}).get("text"),
            "explanation_code":     (explanation_obj or {}).get("code"),
            "explanation_params":   (explanation_obj or {}).get("params"),
            "unit_cost":     float(stock["unit_cost"]) if stock and stock.get("unit_cost") is not None else None,
            "unit_cost_source":   unit_cost_source,
            "moq":                moq,
            "moq_source":         moq_source,
            "moq_rule_scope":     moq_rule_scope,
            "service_level":      sku_service_level,
            # Set when this SKU's cushion was measured unable to keep that
            # service level (see _SERVICE_LEVEL_CAVEAT_BY_FLAG); None otherwise.
            "service_level_caveat": service_level_caveats.get(sku),
            "service_level_source": service_level_source,
            "service_level_rule_scope": service_level_rule_scope,
            "supplier":          supplier,
            "notes":              stock.get("notes") if stock else None,
            "sale_price":       float(stock["sale_price"]) if stock and stock.get("sale_price") is not None else None,
            # Per-unit gross margin — None when price or cost is missing, which
            # is what lets the cart report "N SKUs sin precio/costo" instead of
            # silently counting them as zero-margin.
            "unit_margin":    calc_unit_margin(
                float(stock["sale_price"]) if stock and stock.get("sale_price") is not None else None,
                float(stock["unit_cost"]) if stock and stock.get("unit_cost") is not None else None,
            ),
            # Set only when the supplier came from the SKU's configured primary;
            # a free-text name on the stock row has no id to resolve to.
            "supplier_id":       supplier_id,
            "category":          stock.get("category") if stock else None,
            # Grouping between category and SKU; event multipliers can target it.
            "family":             stock.get("family") if stock else None,
            "brand":              stock.get("brand") if stock else None,
            "unit_of_measure":      stock.get("unit_of_measure") if stock else None,
            "barcode":      stock.get("barcode") if stock else None,
            # What the constrained purchase plan reads (purchase_plan_service);
            # carried here so the product row can show and edit them.
            "case_pack":      stock.get("case_pack") if stock else None,
            "unit_volume_m3": stock.get("unit_volume_m3") if stock else None,
            "unit_weight_kg": stock.get("unit_weight_kg") if stock else None,
            "has_forecast":       has_forecast,
            "has_stock":          has_stock,
            "daily_demand":     round(avg_daily, 4) if avg_daily is not None else None,
            # `_demand_lt`, not a second computation. This line used to be
            # `avg_daily * lead_time` — per-PERIOD demand multiplied by
            # CALENDAR DAYS — while the reorder point and the "cómo se calcula"
            # breakdown both used `avg_daily * lt_periods`. Both values reached
            # the same screen from the same dict: for a weekly tenant with 10
            # units/week and a 14-day lead time the "Demanda LT" column read
            # 140 and expanding that very row read 20. Factor of 7 weekly, 30
            # monthly, and the CSV export inherited the wrong one.
            "lead_time_demand":  _demand_lt if avg_daily is not None else None,
            "coverage_days":     round(coverage_days, 1) if coverage_days is not None and coverage_days < 9990 else None,
            # The inventory position the signal was judged on: the shelf plus
            # what lands within the protection interval, and its cover.
            "position_qty":      round(position_qty, 2) if position_qty is not None else None,
            "position_coverage_days": (round(position_coverage, 1)
                                       if position_coverage is not None and position_coverage < 9990
                                       else None),
            # True when the shelf alone would say PEDIR_* and the position does
            # not: never critical/warning, shown as covered by what is coming.
            "covered_by_incoming": covered_by_incoming,
            # SOBRESTOCK on the position only: the excess is an order still on
            # its way (reduce or cancel it), not stock on the shelf.
            "excess_from_incoming": excess_from_incoming,
            # What the position is worth at unit cost; None without a cost.
            # The briefing ranks projected excess by it.
            "position_value": (round(position_qty * float(stock["unit_cost"]), 2)
                               if position_qty is not None and stock
                               and stock.get("unit_cost") is not None else None),
            "signal":             signal,
            # The multipliers this signal was judged by, and which rule they
            # came from (default | global | supplier | category). Shipped with
            # the row so no screen restates a threshold it could get wrong.
            "signal_thresholds":  sku_thresholds,
            "recommended_qty": recommended,
            "adjustments_applied": adjustments_applied,
            "committed_applied": committed_applied,
            # Where the demand came from: "trained" (a model fitted on this
            # product), "analogy" (a person's "it sells like A and B"; never a
            # trained forecast) or None (no forecast). `analogy_applied` names
            # the references, factor and band widening; `analogy_retired` says a
            # trained model has since taken over; `analogy_unavailable` that an
            # analogy exists but none of its references has a forecast.
            "forecast_source": forecast_source,
            "low_confidence": forecast_source == "analogy",
            "analogy_applied": analogy_applied,
            "analogy_retired": ({"analogy_id": analogy_retired[sku]["id"],
                                 "retired_at": (analogy_retired[sku].get("superseded_at")
                                               or today.isoformat())}
                                if sku in analogy_retired else None),
            "analogy_unavailable": analogy_note,
            # Already on its way: open POs + transfers in transit. Exposed so
            # the UI can say "N units arriving (OC-000123)" instead of leaving
            # the buyer to wonder why the quantity dropped.
            "incoming_qty": round(float(sku_incoming), 2),
            "incoming_sources": list(incoming_sources_by_sku.get(sku, [])),
            # Open PO lines left out of `incoming_qty` for being long overdue.
            "incoming_excluded": list(incoming_excluded_by_sku.get(sku, [])),
            "inventory_value":   inventory_value,
            "n_models":           len(model_forecasts),
            "xyz":               _classify_xyz(cv_by_sku.get(sku)),
            "stock_history":     history,
            "calc_explanation":  calc_explanation,
            "demand_trend_pct":  None,  # populated by morning_briefing; None by default in status
        })
        # Optional shelf-life fields exist only on products that use them, so
        # every other row is byte-for-byte what it was.
        if shelf_days:
            items[-1]["shelf_life_days"] = int(shelf_days)
        if expiry_info is not None:
            items[-1]["expiry"] = expiry_info
            if usable_stock is not None:
                # What the semáforo judged instead of the shelf (task 8): the
                # units on hand that will sell, and those that expire first.
                items[-1]["usable_stock"] = round(usable_stock, 2)
                items[-1]["expiring_before_sale_qty"] = round(current_stock - usable_stock, 2)
        if committed_only is not None:
            # This row's signal came from its commitments alone (no forecast or
            # no stock row). Named so no screen mistakes it for the semaphore's
            # verdict: how many units no stock covers, and whether the stock
            # figure was missing (then counted as zero and no quantity given).
            items[-1]["committed_only"] = True
            items[-1]["committed_shortfall"] = committed_only["shortfall"]
            items[-1]["committed_stock_unknown"] = committed_only["stock_unknown"]

    # ABC classification across all items (needs demand info so done after building list)
    abc_map, abc_basis = _classify_abc(items)
    for item in items:
        item["abc"] = abc_map.get(item["sku"], "?")
        item["abc_xyz"] = f"{item['abc']}{item['xyz']}" if item["xyz"] != "?" else item["abc"]
        # What the class rests on: value | estimated_cost | units. Anything but
        # `value` is an estimate (no cost on file for this SKU, or for any SKU),
        # and the screen marks the class as such instead of presenting a
        # units ranking as a money ranking.
        item["abc_basis"] = abc_basis.get(item["sku"])
        item["abc_estimated"] = item["abc_basis"] not in (None, _abc_xyz.ABC_BASIS_VALUE)

    items.sort(key=lambda x: (_SIGNAL_PRIORITY.get(x["signal"], 5), x["coverage_days"] or 9999))

    # Write down what we just told this tenant. Nothing else in the product
    # does: stock is snapshotted, purchase orders are logged, overstock and
    # accuracy are snapshotted — the RECOMMENDATION was not, so "what did it
    # cost me to ignore you" and "why is today's number different" were both
    # unanswerable (docs/stability.md 19, items 4 and 7).
    #
    # This function is the one chokepoint every caller funnels through, which
    # is why the recorder rides here — and also why it is guarded. Every screen
    # load, the assistant, the MCP tools and the public API all land in this
    # function, so an unguarded write would rewrite the whole catalogue's log
    # on every read. The table's natural key is one row per tenant per SKU per
    # DAY, so the first look of the day is what gets written down.
    #
    # It can never break the read: the recommendation is the product, the log
    # is a record of it.
    if signal_threshold_patch is not None or stock_only:
        # A preview of unsaved multipliers, or a stock list with no forecast
        # behind it: no recommendation was made, so there is nothing to log.
        return items
    try:
        from backend.inventory import recommendation_log
        if not recommendation_log.already_recorded(tenant_id):
            recommendation_log.record_recommendations(
                tenant_id, session_id, items, period=period)
    except Exception:
        log.exception("recommendation log: not recorded for tenant=%s", tenant_id)

    return items


# ── Per-warehouse status + network transfer pass (feature 5.4) ───────────────

# Minimum days of coverage a donor warehouse must keep AFTER donating for the
# network pass to suggest a transfer instead of a purchase (spec 5.4 §2).
TRANSFER_MIN_DONOR_COVERAGE_DAYS = 30.0


def stores_without_warehouse(tenant_id: str, session_id: str,
                             forecasts: Optional[dict] = None) -> list[str]:
    """Stores named in the session's sales forecast that match no warehouse of
    the company (same name normaliser the per-warehouse view joins with). Their
    demand is shown under the store's own name with no stock behind it, so the
    inventory screen lists them instead of letting them pass as warehouses."""
    from backend.db import session_store
    from backend.inventory import warehouse_service as wh_svc
    from backend.inventory.series import stores_in

    if forecasts is None:
        forecasts = session_store.get_forecasts(tenant_id, session_id) or {}
    stores = stores_in(forecasts)
    if not stores:
        return []
    known = {name_key(w["name"]) for w in wh_svc.list_warehouses(tenant_id)}
    return sorted(s for s in stores if name_key(s) not in known)


def get_inventory_status_by_warehouse(
    tenant_id: str, session_id: str, service_level: float = 0.95, period: str = "daily",
    *,
    forecasts: Optional[dict] = None,
    stock_rows: Optional[list] = None,
    learned_lead_times: Optional[dict] = None,
    lanes: Optional[dict] = None,
    incoming_detail: Optional[list] = None,
) -> list[dict]:
    """
    Per-(sku, warehouse) semaphore rows (feature 5.4).

    Demand per warehouse comes from, in order of preference:
      1. store-keyed session forecasts ("sku│store"), store matched to the
         warehouse name case-insensitively;
      2. the SKU-global forecast split by warehouses.demand_share fractions.

    Each row gets the same signal/recommendation math as the aggregated
    status, then _network_transfer_pass() converts purchases into transfer
    suggestions where another warehouse can donate.

    `forecasts` / `stock_rows` / `learned_lead_times` / `lanes` /
    `incoming_detail`: optional preloaded data (raw get_forecasts blob,
    list_stock rows, get_learned_lead_times map, transfer_lane_service.lane_map,
    get_incoming_detail rows).
    When provided, the corresponding fetch is skipped — the daily alert
    loop computes the aggregated AND per-warehouse status for the same
    tenant/session back-to-back, and without this the forecasts blob (can be
    MBs) plus both DB reads were fetched twice per tenant. Inputs are never
    mutated, so a caller can safely share them across both calls.
    """
    from backend.db import session_store
    from backend.inventory import warehouse_service as wh_svc
    from backend.inventory import stock_defaults_service as _sd_svc
    from backend.inventory import supplier_service as _sup_svc
    from backend.inventory.series import stores_in, for_store, split_key

    if forecasts is None:
        forecasts = session_store.get_forecasts(tenant_id, session_id) or {}
    if stock_rows is None:
        stock_rows = list_stock(tenant_id)
    if learned_lead_times is None:
        learned_lead_times = get_learned_lead_times(tenant_id)
    rule_index = _sd_svc.build_rule_index(tenant_id)
    # Same company-wide definition of the service level as the aggregated view.
    service_target = _svc_target.resolve_service_target(rule_index)

    # The primary-supplier map, for the same reason the aggregated view loads
    # it: a SKU with a blank `supplier` on its stock row still has a supplier
    # configured under /proveedores, and that name is what every supplier-scoped
    # rule and the learned lead time are keyed on. Without it these rows
    # resolved `supplier = None` and silently lost the learned lead time, the
    # supplier rule for lead_time_days, moq and service_level — so one SKU in
    # one warehouse could read PEDIR_YA on the "Todas" tab and PEDIR_PRONTO on
    # the warehouse tab of the same page.
    try:
        primary_suppliers = _sup_svc.get_primary_suppliers_map(tenant_id)
    except Exception as e:
        log.debug("primary supplier map lookup failed tenant=%s: %s", tenant_id, e)
        primary_suppliers = {}

    # Same lead-time-variability maps as the aggregated view (stability.md
    # 17a) — learned spread first, configured `lead_time_std` fallback. Was
    # previously reached through `_sup_svc` with no local import in THIS
    # function, so `primary_suppliers` above silently fell back to `{}` on
    # every call (the bare NameError was swallowed by the `except Exception`
    # around it). Fixed by the import added above; this map needs that same
    # name.
    learned_lead_time_stds = get_learned_lead_time_stds(tenant_id)
    try:
        configured_lead_time_stds = _sup_svc.get_lead_time_std_map(tenant_id)
    except Exception as e:
        log.debug("configured lead-time std lookup failed tenant=%s: %s", tenant_id, e)
        configured_lead_time_stds = {}

    # Order cadence per supplier (stability.md 17/19.3), same map the
    # aggregated view loads — see `_compute_inventory_status`.
    try:
        review_period_map, review_period_sources = _sup_svc.get_effective_review_periods(tenant_id)
    except Exception as e:
        log.debug("review period map lookup failed tenant=%s: %s", tenant_id, e)
        review_period_map, review_period_sources = {}, {}

    # Same best-model-per-SKU selection as the aggregated view. These rows must
    # not disagree with it: a warehouse row and the tenant total for the same
    # SKU would otherwise be computed from different models.
    best_model: dict[str, str] = {}
    demand_risk: dict[str, dict] = {}
    service_level_caveats: dict[str, str] = {}
    try:
        _res = session_store.get_training_result(tenant_id, session_id) or {}
        best_model = best_model_by_sku((_res.get("metrics") or {}).get("rows") or [])
        service_level_caveats = _service_level_caveats(_res, best_model)
        demand_risk = {
            str(k): v for k, v in (_res.get("demand_risk") or {}).items()
            if isinstance(v, dict)
        }
    except Exception as e:
        log.debug("best_model lookup failed for session=%s: %s", session_id, e)

    incoming_excluded: dict = {}
    if incoming_detail is None:
        incoming_detail, _incoming_stale = incoming_split(tenant_id)
        incoming_excluded = excluded_by_key(_incoming_stale)
    incoming_qty = sum_incoming(incoming_detail)
    incoming_sources = incoming_sources_by_key(incoming_detail)
    # The same rows with their arrival dates, for the position the signal reads.
    incoming_detail_by_pair: dict[tuple[str, str], list] = {}
    for d in incoming_detail:
        incoming_detail_by_pair.setdefault((d["sku"], d["warehouse"]), []).append(d)

    _wh_rows = wh_svc.list_warehouses(tenant_id)
    warehouses = [w["name"] for w in _wh_rows] or [wh_svc.DEFAULT_WAREHOUSE]
    # A commitment names its warehouse by ID; this view works in names.
    wh_id_by_name = {w["name"]: str(w["id"]) for w in _wh_rows}
    store_names = stores_in(forecasts)
    # The same normaliser every join on a free-text name uses (accents, spaces,
    # case, "S.A."): "Sucursal Peña" in the sales and "sucursal pena" on the
    # warehouse card are one place. First name in sorted order wins a clash.
    wh_by_lower: dict[str, str] = {}
    for w in sorted(warehouses):
        wh_by_lower.setdefault(name_key(w), w)

    shares: dict[str, float] = {}
    per_wh_forecasts: dict[str, dict] = {}
    if store_names:
        demand_mode = "store"
        for store in store_names:
            wh = wh_by_lower.get(name_key(store), store)
            per_wh_forecasts[wh] = for_store(forecasts, store)
        # Only the SKU names are needed here — per-warehouse rows read their
        # forecasts from per_wh_forecasts, so a full rollup_by_sku (which
        # deep-copies every forecast point) would be pure waste on this path.
        sku_forecasts = {split_key(k)[0]: True for k in forecasts}
    else:
        demand_mode = "share"
        shares = wh_svc.get_demand_shares(tenant_id)
        sku_forecasts = forecasts

    stock_by_pair = {(r["sku"], r.get("warehouse") or wh_svc.DEFAULT_WAREHOUSE): r
                     for r in stock_rows}
    all_skus = sorted(sku_forecasts.keys())

    # Does this tenant actually keep stock per warehouse, or does every unit it
    # has recorded sit in ONE location while its demand is split across several?
    #
    # The second shape is what an ERP sync produces today: `fetch_stock` in both
    # providers hardcodes `warehouse="principal"` while `fetch_sales` reads the
    # real branch off each invoice (stability 11.5). Every branch then has
    # demand and no stock row, and `current_stock or 0.0` turned "we were never
    # told" into "there are none" — PEDIR_YA at full reorder quantity for the
    # entire catalogue at every branch, with the goods sitting in principal.
    #
    # A missing row is not a zero, and this is where the product already knows
    # how to say so: SIN_DATOS. Scoped deliberately to the one-location case,
    # because a tenant who DOES maintain stock per warehouse means it when a
    # pair has no row.
    stocked_warehouses = {wh for (_s, wh) in stock_by_pair}
    stock_is_single_location = len(stocked_warehouses) == 1 and len(warehouses) > 1

    # Declared events (stability.md 19.5): the SAME rule as the aggregated
    # view (_compute_inventory_status), reusing its own helpers rather than
    # a second implementation of "does an event overlap this decision
    # window" — see the module comments above _active_events_window for why
    # that duplication is exactly how the two views drifted apart before.
    # Tenant-wide, fetched ONCE here — never per (sku, warehouse) row.
    today = tenant_today(tenant_id)
    active_events = _active_events_window(tenant_id, today)
    overrides_by_event: dict[str, dict] = {
        ev["id"]: _index_overrides(get_event_multipliers(tenant_id, ev["id"]))
        for ev in active_events if not ev.get("_promotion")
    }
    # Manual forecast adjustments ("+15%, promotion", by who): one query for the
    # whole tenant, applied beside the events below and always named on the row.
    adjustments_by_sku = _fa_svc.active_by_sku(tenant_id, session_id, today)
    # Customer orders placed ahead of time, same ledger and rules as the
    # aggregated view. (This function used the names below without ever defining
    # them: every warehouse row with a forecast and stock raised NameError.)
    from backend.inventory import committed_demand_service as _cd_svc
    committed_by_sku = _cd_svc.active_by_sku(tenant_id)
    # A SKU with a commitment is listed even with no forecast of its own.
    all_skus = sorted(set(all_skus) | set(committed_by_sku))
    # Shelf life, per warehouse (business audit 2026-12-07): the aggregated
    # view capped the order at what sells before it expires, this view did
    # not, so a warehouse could be told to buy stock it would throw away.
    # Each warehouse is judged with ITS OWN lots and its own demand share.
    from backend.inventory import lot_service as _lots
    from backend.inventory import shelf_life_math as _shelf
    lots_by_pair: dict[tuple[str, str], list[dict]] = {}
    for _sku, _sku_lots in _lots.status_lots(tenant_id).items():
        for _lot in _sku_lots:
            lots_by_pair.setdefault((_sku, _lot.get("warehouse") or ""), []).append(_lot)

    items: list[dict] = []
    for sku in all_skus:
        for wh in warehouses:
            stock = stock_by_pair.get((sku, wh))
            shelf_note = expiry_info = None
            if demand_mode == "store":
                model_forecasts = per_wh_forecasts.get(wh, {}).get(sku, {})
                share = 1.0
            else:
                model_forecasts = sku_forecasts.get(sku, {})
                share = shares.get(wh, 0.0)
            # Pairs with neither stock nor demand don't exist for this tenant.
            # A commitment that NAMES this warehouse keeps the pair alive: the
            # customer order is real even where nobody records stock or demand
            # (otherwise it vanished from the only view that names the warehouse).
            _named_here = any(
                c.get("warehouse_id") and c.get("warehouse_id") == wh_id_by_name.get(wh)
                for c in committed_by_sku.get(sku, ()))
            if stock is None and (not model_forecasts or share == 0.0) and not _named_here:
                continue

            # Identical resolution to the aggregated view (see the primary map
            # above): stock row first, configured primary supplier second.
            primary  = primary_suppliers.get(sku) or {}
            supplier = (stock.get("supplier") if stock else None) or primary.get("supplier_name")
            category = stock.get("category") if stock else None
            # Same SKU > supplier > category > global > system cascade as the
            # aggregated view; the per-warehouse rows must not disagree with it.
            _lt_cfg, lt_cfg_source, lead_time_rule_scope = _sd_svc.resolve_field(
                "lead_time_days", stock, rule_index, supplier=supplier, category=category)
            lead_time_config = int(_lt_cfg if _lt_cfg is not None else DEFAULT_LEAD_TIME_DAYS)
            lead_time, lead_time_source, _ = resolve_lead_time(
                lead_time_config, supplier, learned_lead_times, lt_cfg_source)
            if lead_time_source == SOURCE_LEARNED:
                lead_time_rule_scope = None
            current_stock = float(stock["current_stock"]) if stock else 0.0
            # "Nobody ever recorded stock for this SKU in this warehouse", as
            # opposed to "there are none". See stock_is_single_location above.
            stock_unknown_here = stock is None and stock_is_single_location
            _moq_val, _, _ = _sd_svc.resolve_field(
                "moq", stock, rule_index, supplier=supplier, category=category)
            moq = float(_moq_val if _moq_val is not None else DEFAULT_MOQ)
            # Same resolver as the aggregated view — one source of truth for
            # the semáforo's multipliers (stability.md 3.5's lesson).
            sku_thresholds = _sig_th.resolve_signal_thresholds(
                rule_index, supplier=supplier, category=category)
            # Hoisted above the branch: a row with no demand of its own still
            # has units on the way, and the buyer needs to see them before they
            # order more into a warehouse that already has a truck coming.
            wh_incoming = incoming_qty.get((sku, wh), 0.0)
            committed_only = None
            # Order cadence, resolved ONCE for the row (as in the aggregated view).
            review_period_days = _resolve_review_period_days(supplier, review_period_map)

            if model_forecasts and share > 0.0 and not stock_unknown_here:
                _sl_val, sl_source, _ = _sd_svc.resolve_field(
                    "service_level", stock, rule_index, supplier=supplier, category=category)
                sku_service_level = (
                    float(service_level) if sl_source == SOURCE_DEFAULT else float(_sl_val))
                # Per-period demand + period lead time (identity for daily).
                lt_periods = _lead_time_in_periods(lead_time, period)
                steps = _steps_for_lead_time(lead_time, period)
                avg_daily, avg_std = _avg_daily_forecast(
                    model_forecasts, steps, best_model.get(sku)
                )
                avg_daily *= share
                avg_std *= share
                # Declared events (stability.md 19.5): applied HERE, AFTER
                # the share/store split, not before — reusing the aggregate
                # view's own helpers (_active_events_window,
                # _event_demand_multiplier), never a second implementation of
                # the overlap/blend math.
                #
                # Why after the split rather than before: multiplying a
                # whole-SKU total by a scalar and then splitting it equals
                # splitting first and multiplying each part by the same
                # scalar — the two orders are mathematically identical AS
                # LONG AS every warehouse uses the same multiplier. They
                # don't necessarily: the multiplier depends on `lead_time`
                # (how much of the event window falls inside the decision
                # window), and lead_time is resolved PER WAREHOUSE here — a
                # warehouse can carry its own stock row's supplier, and thus
                # its own learned/configured lead time, independent of the
                # aggregated row's. Applying the multiplier post-split, with
                # THIS row's own already-resolved `lead_time`, is what keeps
                # this row's number honest for the warehouse it actually
                # describes.
                #
                # Consequence for whether the per-warehouse rows sum exactly
                # to the aggregate: when every warehouse resolves the SAME
                # lead time as the aggregated row (the common case — one
                # supplier per SKU), the multiplier is identical everywhere,
                # it factors out of the sum, and
                # sum(avg_daily_wh) * mult == mult * sum(avg_daily_wh) ==
                # the aggregate's avg_daily_eff exactly. When warehouses
                # disagree on supplier/lead time, each row's event-window
                # overlap can differ and the rows sum only approximately —
                # that is a pre-existing property of per-warehouse lead-time
                # resolution (see the "which is the default warehouse"
                # comments elsewhere in this file), not something this
                # change introduces.
                #
                # Only the MEAN demand is scaled, matching the aggregate:
                # avg_std (the model's own measured spread) is left alone —
                # scaling it would invent data this product has no basis
                # for — while the lead-time-variance term below still grows
                # with the event because it is already `z * avg_daily *
                # lead_time_std`, proportional to demand by construction.
                window_days = lead_time + review_period_days
                event_mult, events_applied, event_daily = _event_demand_multiplier_daily(
                    {"sku": sku, "family": stock.get("family") if stock else None,
                     "category": category, "warehouse": wh},
                    today, window_days, active_events, overrides_by_event,
                    model_forecasts=model_forecasts, preferred_model=best_model.get(sku),
                    period=period,
                ) if active_events else (1.0, [], {})
                stacked_mult, adjustments_applied = _fa_svc.stack_with_events(
                    adjustments_by_sku.get(sku), today, window_days,
                    event_mult, events_applied, event_daily, active_events)
                avg_daily_eff = avg_daily * stacked_mult
                # Committed customer orders, scoped to THIS warehouse: ones naming
                # it count in full, unassigned ones by its share of the SKU's
                # demand. In store mode every store has its own forecast and
                # share is 1.0, so an unassigned order is NOT repeated in each
                # store (that would count it once per store): it only counts
                # where a warehouse is named, and in the company-wide view.
                committed_applied = []
                if committed_by_sku.get(sku):
                    _committed_units, committed_applied = _cd_svc.committed_units(
                        committed_by_sku[sku], today, window_days,
                        warehouse_id=wh_id_by_name.get(wh, wh),
                        share=0.0 if demand_mode == "store" else share)
                    avg_daily_eff += _cd_svc.extra_rate(
                        _committed_units,
                        lt_periods + _lead_time_in_periods(review_period_days, period))
                sku_risk = demand_risk.get(sku)
                if sku_risk and sku_risk.get("model") != best_model.get(sku):
                    sku_risk = None
                # Same resolution as the aggregated view (stability.md 17a):
                # DAYS, per supplier, then into this period's units.
                lt_std_days, lt_std_source = _resolve_lead_time_std(
                    supplier, learned_lead_time_stds, configured_lead_time_stds, lead_time,
                )
                lt_std_periods = _lead_time_in_periods(lt_std_days, period)
                # Order cadence (resolved above): same period conversion as
                # the aggregated view.
                review_periods = _lead_time_in_periods(review_period_days, period)
                protection_interval = lt_periods + review_periods
                # Usable stock (task 8), with THIS warehouse's own lots: the
                # same reading as the aggregated row (see there).
                usable_stock, at_risk_units, expiry_info = usable_on_hand_for(
                    lots_by_pair.get((sku, wh)), current_stock,
                    avg_daily_eff / _days_per_period(period),
                    (float(stock["unit_cost"])
                     if stock and stock.get("unit_cost") is not None else None),
                    today)
                coverage_days = usable_stock / avg_daily_eff if avg_daily_eff > 0 else 9999.0
                # Reorder point ahead of the signal (stability.md 17c): the
                # signal's ordering boundary IS the reorder point.
                # The cushion inside it (model safety stock, or the buyer's own
                # minimum when that is larger), UNROUNDED: the reorder point is
                # rounded once, exactly as before the cushion was carried on
                # the row. The row's `safety_stock` is that cushion rounded for
                # display, and is what the optimizer holds this warehouse's
                # projected stock at or above
                # (`optimizer_service.build_optimization_input`).
                wh_safety_raw = max(
                    _safety_stock(avg_std, protection_interval, sku_service_level,
                                  sku_risk, share,
                                  avg_daily=avg_daily_eff, lead_time_std=lt_std_periods,
                                  review_period=review_periods,
                                  service_target=service_target),
                    _min_stock_floor(stock))
                wh_safety = round(wh_safety_raw, 2)
                reorder_point = round(avg_daily_eff * protection_interval + wh_safety_raw, 2)
                reorder_point_days = reorder_point / avg_daily_eff if avg_daily_eff > 0 else 9999.0
                # `lt_periods` (plain lead time), not the protection interval —
                # see the identical comment at the aggregated call site. The
                # signal reads this warehouse's inventory position, exactly as
                # the aggregated row reads the company's.
                incoming_due = incoming_due_within(
                    incoming_detail_by_pair.get((sku, wh), []), today, lead_time,
                    lead_time + review_period_days)
                position_qty = usable_stock + incoming_due
                position_coverage = (position_qty / avg_daily_eff
                                     if avg_daily_eff > 0 else 9999.0)
                signal = _calc_signal(position_coverage, lt_periods, reorder_point_days,
                                      sku_thresholds)
                # Empty shelf with no demand: OK, not SOBRESTOCK (see the
                # aggregated call site).
                if avg_daily_eff <= 0 and current_stock <= 0:
                    signal = "OK"
                # Same three readings as the aggregated row (see there).
                shelf_signal = (
                    _calc_signal(coverage_days, lt_periods, reorder_point_days, sku_thresholds)
                    if position_qty > usable_stock else signal)
                covered_by_incoming = signal == "OK" and shelf_signal in _ORDERING_SIGNALS
                excess_from_incoming = (signal == "SOBRESTOCK"
                                        and shelf_signal != "SOBRESTOCK")
                recommended = _calc_recommended(
                    usable_stock, avg_daily_eff, avg_std, lt_periods, moq,
                    sku_service_level, risk=sku_risk, risk_scale=share,
                    incoming=incoming_due, lead_time_std=lt_std_periods,
                    review_period=review_periods,
                    case_pack=(stock.get("case_pack") if stock else None),
                    min_stock=_min_stock_floor(stock), service_target=service_target)
                recommended = _gate_recommended_by_signal(signal, recommended)
                wh_shelf_days = stock.get("shelf_life_days") if stock else None
                if wh_shelf_days:
                    recommended, shelf_note = _shelf.cap_to_shelf_life(
                        wh_shelf_days, avg_daily_eff / _days_per_period(period),
                        # Due within the interval, as at the aggregated row.
                        _shelf.usable_stock(current_stock, at_risk_units, incoming_due),
                        recommended, moq,
                        case_pack=(stock.get("case_pack") if stock else None))
            else:
                avg_daily = avg_std = None
                coverage_days = None
                position_qty = position_coverage = None
                usable_stock = None
                covered_by_incoming = excess_from_incoming = False
                lt_std_days = lt_std_source = None
                signal = "SIN_DATOS"
                recommended = None
                reorder_point = None
                wh_safety = None
                events_applied = []
                adjustments_applied = []
                committed_applied = []
                committed_only = None
                # No demand of its own here, or no stock figure: the commitments
                # still count and can still say an order is needed.
                if committed_by_sku.get(sku):
                    committed_only = _cd_svc.cover_without_forecast(
                        committed_by_sku[sku], today, lead_time,
                        review_period_days,
                        (current_stock if stock is not None and not stock_unknown_here
                         else None),
                        wh_incoming, moq, warehouse_id=wh_id_by_name.get(wh, wh),
                        share=0.0 if demand_mode == "store" else share)
                    committed_applied = committed_only["applied"]
                    if committed_only["signal"]:
                        signal = committed_only["signal"]
                        recommended = committed_only["recommended"]

            items.append({
                "sku": sku,
                "warehouse": wh,
                "warehouse_id": wh_id_by_name.get(wh),
                "display_name": stock.get("display_name") if stock else None,
                "supplier": supplier,
                "current_stock": current_stock if stock else None,
                "lead_time_days": lead_time,
                "lead_time_source": lead_time_source,
                "lead_time_rule_scope": lead_time_rule_scope,
                "moq": moq,
                "daily_demand": round(avg_daily, 4) if avg_daily is not None else None,
                "coverage_days": (round(coverage_days, 1)
                                  if coverage_days is not None and coverage_days < 9990
                                  else None),
                # Same position fields as the aggregated row (see there).
                "position_qty": round(position_qty, 2) if position_qty is not None else None,
                "position_coverage_days": (round(position_coverage, 1)
                                           if position_coverage is not None
                                           and position_coverage < 9990 else None),
                "covered_by_incoming": covered_by_incoming,
                "excess_from_incoming": excess_from_incoming,
                "position_value": (round(position_qty * float(stock["unit_cost"]), 2)
                                   if position_qty is not None and stock
                                   and stock.get("unit_cost") is not None else None),
                "lead_time_std_days": (round(lt_std_days, 2)
                                       if lt_std_days is not None else None),
                "lead_time_std_source": lt_std_source,
                "reorder_point": reorder_point,
                # Units, the cushion `reorder_point` carries (None without a signal).
                "safety_stock": wh_safety,
                "signal": signal,
                "signal_thresholds": sku_thresholds,
                # Why this row has no signal, when the reason is something the
                # buyer can fix. A code, not a sentence: the frontend renders it
                # (inventory.no_stock_record_here) in the reader's language.
                "sin_datos_reason": ("stock_not_recorded_in_this_warehouse"
                                     if stock_unknown_here else None),
                # Which declared event(s) moved this row and by how much — the
                # same shape as the aggregated view's
                # `calc_explanation.events_applied` (stability.md 19.5), so
                # the "Ver por qué" panel can name the event here too, not
                # just on the aggregate row. Empty when none apply.
                "events_applied": events_applied,
                "adjustments_applied": adjustments_applied,
                "committed_applied": committed_applied,
                "recommended_qty": recommended,
                # Already on its way: open POs + transfers in transit. Exposed so
                # the UI can say "N units arriving (OC-000123)" instead of
                # leaving the buyer to wonder why the quantity dropped.
                "incoming_qty": round(float(wh_incoming), 2),
                "incoming_sources": incoming_sources.get((sku, wh), []),
                # Open PO lines left out of `incoming_qty` for being long
                # overdue (incoming_split); the aggregated view names them in
                # calc_explanation.incoming_excluded.
                "incoming_excluded": incoming_excluded.get((sku, wh), []),
                "recommended_action": None,
                "transfer_suggestion": None,
                # Why a possible transfer LOST against buying (structured
                # {reason_code, params}; the frontend renders the sentence).
                "transfer_rejected_reason": None,
                # An OPTION, not the recommendation: a donor that can cover part
                # of the need. Set by _network_transfer_pass when the full
                # transfer was refused for being too small but its lane is still
                # sound. See its "Move what there is, buy the rest" note.
                "partial_transfer": None,
                "unit_cost": (float(stock["unit_cost"])
                              if stock and stock.get("unit_cost") is not None else None),
                "service_level_caveat": service_level_caveats.get(sku),
            })
            if committed_only is not None:
                items[-1]["committed_only"] = True
                items[-1]["committed_shortfall"] = committed_only["shortfall"]
                items[-1]["committed_stock_unknown"] = committed_only["stock_unknown"]
            # Same keys the aggregated row carries for shelf life (its cap
            # note lives in calc_explanation.shelf_life; this row has no
            # calc_explanation, so the note sits at the top level).
            if stock and stock.get("shelf_life_days"):
                items[-1]["shelf_life_days"] = int(stock["shelf_life_days"])
            if shelf_note is not None:
                items[-1]["shelf_life"] = shelf_note
            if expiry_info is not None:
                items[-1]["expiry"] = expiry_info
                # Same usable-stock keys as the aggregated row (task 8).
                items[-1]["usable_stock"] = round(usable_stock, 2)
                items[-1]["expiring_before_sale_qty"] = round(current_stock - usable_stock, 2)

    if lanes is None:
        from backend.inventory import transfer_lane_service as lane_svc
        lanes = lane_svc.lane_map(tenant_id)
    _network_transfer_pass(items, period, lanes=lanes)
    items.sort(key=lambda x: (_SIGNAL_PRIORITY.get(x["signal"], 5),
                              x["coverage_days"] or 9999))
    return items


def _evaluate_transfer_lane(
    lane: dict, qty: float, needy: dict, donor: dict,
) -> tuple[bool, str, dict]:
    """
    Time- and money-aware verdict for ONE candidate transfer (PENDIENTES #2).
    Returns (accepted, reason_code, params) — never a rendered sentence: the
    frontend turns the structured reason into Spanish via i18n.

    A transfer only wins when it beats BUYING on both axes:
      1. Time — the lane must arrive strictly sooner than the supplier would
         (`lane_days < purchase_days`). A move that takes as long as (or longer
         than) the purchase solves nothing: reason `transfer_too_slow`.
      2. Money — total lane cost (qty * cost_per_unit + fixed_cost) must be
         strictly below what buying the same qty costs. Only checked when a
         positive unit cost is known (the needy row's, else the donor's);
         with no cost on file the money test is skipped rather than guessed.
         Reason when it loses: `transfer_more_expensive`.

    `saving` is None when no unit cost is known — the transfer is then accepted
    on the time argument alone and the UI must not claim a figure it doesn't
    have.
    """
    lane_days = int(lane["lead_time_days"])
    purchase_days = int(needy.get("lead_time_days") or 0)
    params: dict = {
        "from_warehouse": donor["warehouse"],
        "qty": round(qty, 2),
        "lane_days": lane_days,
        "purchase_days": purchase_days,
        # Whether `lane_days` and the costs below were CONFIGURED or are the
        # documented fallback for an unconfigured pair — transfer_lane_service
        # resolves those to 1 day and zero cost and calls that "deliberately
        # optimistic". The flag rode on the resolved lane and never reached the
        # UI, so a measured lane and an invented one rendered identically, and
        # the optimistic default is precisely the one that wins comparisons.
        "lane_is_default": bool(lane.get("is_default")),
    }
    if lane_days >= purchase_days:
        return False, "transfer_too_slow", params

    transfer_cost = qty * float(lane["cost_per_unit"]) + float(lane["fixed_cost"])
    unit_cost = needy.get("unit_cost")
    if unit_cost is None:
        unit_cost = donor.get("unit_cost")
    if unit_cost is None or float(unit_cost) <= 0:
        # No unit cost anywhere, so the money test never ran. The transfer is
        # still accepted — arriving sooner is a real argument on its own — but
        # under its OWN code, because the caller used to return
        # "transfer_faster_and_cheaper" here and the UI duly told the buyer the
        # move "costs less than buying". It compared nothing. `saving` stays
        # None, which the copy for this code must not print.
        return True, "transfer_faster_price_unknown", {**params, "saving": None}

    purchase_cost = qty * float(unit_cost)
    if transfer_cost >= purchase_cost:
        return False, "transfer_more_expensive", {
            **params,
            "transfer_cost": round(transfer_cost, 2),
            "purchase_cost": round(purchase_cost, 2),
        }
    saving = round(purchase_cost - transfer_cost, 2)
    return True, "transfer_faster_and_cheaper", {**params, "saving": saving}


def _network_transfer_pass(
    items: list[dict], period: str = "daily",
    lanes: Optional[dict] = None,
) -> None:
    """
    Convert purchase recommendations into transfer suggestions where another
    warehouse of the same SKU can donate (spec 5.4 §2). Mutates items in place.

    A donor qualifies iff after donating qty = min(need, surplus):
      - its stock stays >= its own reorder point,
      - its remaining coverage stays >= the post-donation floor, and
      - it can cover >= 80% of the need (below that the purchase stands).
    Donors are then tried best-coverage-first against the LANE rules
    (_evaluate_transfer_lane): the first one whose lane arrives sooner than the
    supplier and costs less than buying wins. When every candidate loses, the
    row stays an "order" and carries `transfer_rejected_reason`
    ({reason_code, params}) explaining why — the losing verdict of the
    best-coverage candidate.

    `lanes`: preloaded transfer_lane_service.lane_map ({(from,to): lane}).
    Pairs absent from it resolve to the documented default lane (1 day, free),
    which is what keeps tenants that never configured a lane on exactly the
    pre-feature behavior.

    `period` (multi-period Phase C): items carry per-period demand
    (`daily_demand`) and thus period-unit coverage, exactly like the rest of the
    status path. The TRANSFER_MIN_DONOR_COVERAGE_DAYS floor is a *day* threshold,
    so it is converted into the active period here (30 days -> ~4.3 weeks) to
    keep the "don't strand the donor" guard physically equivalent across
    periods. For daily _days_per_period is 1, so `min_cov` == 30.0 and this path
    is byte-identical to before. The exposed `coverage_unit` lets the UI label
    the value in the active period's unit instead of hardcoding "days".
    Lane lead times stay in DAYS on purpose: they are compared against the
    SKU's purchase lead time, which is also a day count on these rows.
    """
    from backend.inventory.transfer_lane_service import lane_for

    lanes = lanes or {}
    min_cov = TRANSFER_MIN_DONOR_COVERAGE_DAYS / _days_per_period(period)
    unit = _coverage_unit(period)

    by_sku: dict[str, list[dict]] = {}
    for it in items:
        by_sku.setdefault(it["sku"], []).append(it)

    for sku, rows in by_sku.items():
        needy = [r for r in rows
                 if r["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")
                 and (r.get("recommended_qty") or 0) > 0]
        for r in needy:
            r["recommended_action"] = "order"
            need = float(r["recommended_qty"])
            candidates: list[dict] = []
            # Why each warehouse holding this SKU was ruled out BEFORE the lane
            # rules got a say. Without this the row just said "order" while a
            # sister warehouse visibly held hundreds of units, and
            # `transfer_rejected_reason` stayed null — the buyer could see the
            # stock and not the reason, which is the one thing this feature owes
            # them. Ordered by how much the buyer needs to hear it.
            near_miss: Optional[dict] = None
            # Best donor that can cover only PART of the need (see below).
            partial: Optional[dict] = None
            for d in rows:
                if d is r or not d.get("current_stock"):
                    continue
                daily = d.get("daily_demand") or 0.0
                reorder = d.get("reorder_point") or 0.0
                donatable = min(need, float(d["current_stock"]) - reorder)
                if daily > 0:
                    donatable = min(
                        donatable,
                        float(d["current_stock"]) - daily * min_cov)
                if donatable <= 0:
                    # It HAS stock, it just cannot spare any: lending would push
                    # the donor under its own safety floor.
                    if near_miss is None:
                        near_miss = {
                            "reason_code": "transfer_donor_would_run_short",
                            "params": {
                                "from_warehouse": d["warehouse"],
                                "donor_stock": round(float(d["current_stock"]), 2),
                                "donor_coverage_days": (
                                    round(float(d["current_stock"]) / daily, 1)
                                    if daily > 0 else None),
                                "min_coverage_days": round(min_cov, 1),
                            },
                        }
                    continue
                # Move whole units of whatever this SKU is counted in. The
                # purchase side gets integers for free (its MOQ ceiling rounds
                # up), so the same table read "Pedir 174" next to "Transferir
                # 132.95" — and nobody moves 0.95 of a bottle. FLOOR, never
                # ceil: the donor cannot lend more than it can spare. A SKU sold
                # by weight keeps its fractions through its own moq.
                #
                # The step is ONE unit. It was the SKU's `moq`, from when MOQ was
                # read as a pack multiple; since 2026-08-12 it is the SUPPLIER'S
                # minimum order, which says nothing about moving goods between
                # two of the buyer's own warehouses. With a minimum of 500, a
                # sister warehouse able to spare 450 lent 0 and the buyer was
                # told to purchase all 520 — and a spare of 900 against a need
                # of 520 moved only 500 (math audit 2026-10-01). A fractional
                # MOQ (a SKU sold by weight) still sets a finer step.
                moq_val = float(r.get("moq") or 0)
                step = moq_val if 0 < moq_val < 1 else 1.0
                donatable = math.floor(donatable / step) * step
                if donatable <= 0:
                    continue
                after = float(d["current_stock"]) - donatable
                cov_after = after / daily if daily > 0 else 9999.0
                if cov_after < min_cov:
                    if near_miss is None:
                        near_miss = {
                            "reason_code": "transfer_donor_would_run_short",
                            "params": {
                                "from_warehouse": d["warehouse"],
                                "donor_stock": round(float(d["current_stock"]), 2),
                                "donor_coverage_days": round(cov_after, 1),
                                "min_coverage_days": round(min_cov, 1),
                            },
                        }
                    continue
                # A donation that doesn't materially cover the need never
                # replaced the order (pre-feature rule, unchanged) — but the
                # buyer is told, because "move 100 of the 174 I need" is a
                # decision they may well want to take by hand.
                if donatable < 0.8 * need:
                    near_miss = {
                        "reason_code": "transfer_donation_too_small",
                        "params": {
                            "from_warehouse": d["warehouse"],
                            "qty": round(donatable, 2),
                            "need": round(need, 2),
                        },
                    }
                    # Keep the largest one: the purchase stands, but moving part
                    # of it is a decision the buyer can take, and they can only
                    # take it if we offer it. Attached after the main loop, and
                    # only if the lane rules accept it.
                    if not partial or donatable > partial["qty"]:
                        partial = {"donor": d, "qty": donatable}
                    continue
                candidates.append({"donor": d, "qty": donatable, "cov_after": cov_after})

            # Best post-donation coverage first: the donor least hurt by the
            # move gets the first shot at the lane rules.
            candidates.sort(key=lambda c: -c["cov_after"])
            rejection: Optional[dict] = None
            for c in candidates:
                lane = lane_for(lanes, c["donor"]["warehouse"], r["warehouse"])
                accepted, reason_code, params = _evaluate_transfer_lane(
                    lane, c["qty"], r, c["donor"])
                if not accepted:
                    if rejection is None:
                        rejection = {"reason_code": reason_code, "params": params}
                    continue
                r["recommended_action"] = "transfer"
                r["transfer_suggestion"] = {
                    "from_warehouse": c["donor"]["warehouse"],
                    "qty": round(c["qty"], 2),
                    # None = donor has no measurable demand ("ample coverage"),
                    # matching how coverage_days is nulled at this boundary —
                    # the 9999 sentinel must never cross the API.
                    "donor_coverage_days_after": (
                        round(c["cov_after"], 1)
                        if c["cov_after"] < 9990 else None
                    ),
                    # The unit the value above is expressed in (day/week/month),
                    # mirroring the status envelope's `coverage_unit` so the UI
                    # renders "N semanas" under a weekly horizon, not "N días".
                    "coverage_unit": unit,
                    # Structured explanation ({reason_code, params}); the
                    # frontend renders the Spanish sentence.
                    "reason_code": reason_code,
                    "params": params,
                    "lane_days": lane["lead_time_days"],
                }
                rejection = None
                break
            # A lane verdict outranks a pre-lane filter: it describes a donor
            # that could actually have lent, which is the more useful answer.
            if rejection is not None:
                r["transfer_rejected_reason"] = rejection
            elif r["recommended_action"] == "order" and near_miss is not None:
                r["transfer_rejected_reason"] = near_miss

            # "Move what there is, buy the rest." The full transfer was refused
            # because it would not close the gap, which is the right call for a
            # RECOMMENDATION — but the units next door are real and the buyer may
            # well want them. Offered as an extra, never as the recommendation:
            # `recommended_action` stays "order" and `recommended_qty` is
            # untouched. Accepting it creates a transfer, and the purchase then
            # shrinks on its own, because in-transit stock nets out of the next
            # recommendation (see _calc_recommended's `incoming`).
            if (r["recommended_action"] == "order" and partial
                    and r["transfer_suggestion"] is None):
                lane = lane_for(lanes, partial["donor"]["warehouse"], r["warehouse"])
                accepted, reason_code, params = _evaluate_transfer_lane(
                    lane, partial["qty"], r, partial["donor"])
                if accepted:
                    r["partial_transfer"] = {
                        "from_warehouse": partial["donor"]["warehouse"],
                        "qty": round(partial["qty"], 2),
                        "remaining_qty": round(max(0.0, need - partial["qty"]), 2),
                        "lane_days": lane["lead_time_days"],
                        "reason_code": reason_code,
                        "params": params,
                    }


# ── Per-product event multipliers ────────────────────────────────────────────
# A single multiplier per event is a false simplification: on Black
# Friday electronics spike and milk does not move. These overrides
# allow tuning per SKU, per product family or per category; resolution order
# is sku > family > category > the event's multiplier — narrowest wins.

_MULTIPLIER_SCOPES = ("sku", "family", "category")


def get_event_multipliers(tenant_id: str, event_id: str) -> list[dict]:
    return query(
        """SELECT * FROM inventory_event_multipliers
           WHERE tenant_id = %s AND event_id = %s
           ORDER BY scope, scope_value""",
        (tenant_id, event_id),
    )


def set_event_multiplier(
    tenant_id: str, event_id: str, scope: str, scope_value: str, multiplier: float,
) -> dict:
    """Upsert one override. `scope` is one of 'sku', 'family' or 'category'."""
    if scope not in _MULTIPLIER_SCOPES:
        raise ValueError(f"scope must be one of {sorted(_MULTIPLIER_SCOPES)}")
    if multiplier <= 0:
        raise ValueError("multiplier must be greater than 0")
    value = (scope_value or "").strip()
    # Categories and families are deliberately stored lower-cased. The unique
    # index is case-sensitive but `_index_overrides` compares in lower case:
    # without this, "Lacteos" and "lacteos" create TWO rows that collide on read
    # and one is silently lost (which one depends on the Postgres collation).
    # Normalising on write is what makes the ON CONFLICT genuinely idempotent.
    if scope in ("category", "family"):
        value = value.lower()
    if not value:
        raise ValueError("scope_value cannot be empty")

    mid = f"em_{__import__('uuid').uuid4().hex[:12]}"
    execute(
        """INSERT INTO inventory_event_multipliers
             (id, tenant_id, event_id, scope, scope_value, multiplier)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (tenant_id, event_id, scope, scope_value)
             DO UPDATE SET multiplier = EXCLUDED.multiplier""",
        (mid, tenant_id, event_id, scope, value, multiplier),
    )
    return query_one(
        """SELECT * FROM inventory_event_multipliers
           WHERE tenant_id = %s AND event_id = %s AND scope = %s AND scope_value = %s""",
        (tenant_id, event_id, scope, value),
    )


def delete_event_multiplier(tenant_id: str, override_id: str) -> bool:
    existing = query_one(
        "SELECT id FROM inventory_event_multipliers WHERE id = %s AND tenant_id = %s",
        (override_id, tenant_id),
    )
    if not existing:
        return False
    execute(
        "DELETE FROM inventory_event_multipliers WHERE id = %s AND tenant_id = %s",
        (override_id, tenant_id),
    )
    return True


def _index_overrides(rows: list[dict]) -> dict:
    """Overrides indexed for O(1) resolution. Family/category are
    case-insensitive; unknown scopes are ignored rather than crashing a whole
    event because one legacy row carries a retired scope."""
    idx: dict = {s: {} for s in _MULTIPLIER_SCOPES}
    for r in rows:
        scope = r["scope"]
        if scope not in idx:
            continue
        key = r["scope_value"]
        if scope in ("category", "family"):
            key = key.strip().lower()
        idx[scope][key] = float(r["multiplier"])
    return idx


def _resolve_multiplier(item: dict, base: float, idx: dict) -> tuple[float, str]:
    """Returns (multiplier, source): the narrowest override that matches wins,
    sku > family > category, falling back to the event's own multiplier."""
    sku = item.get("sku")
    if sku is not None and sku in idx.get("sku", {}):
        return idx["sku"][sku], "sku"
    fam = (item.get("family") or "").strip().lower()
    if fam and fam in idx.get("family", {}):
        return idx["family"][fam], "family"
    cat = (item.get("category") or "").strip().lower()
    if cat and cat in idx.get("category", {}):
        return idx["category"][cat], "category"
    return base, "event"


# ── Declared events reaching the standing recommendation (stability.md 19.5) ─
# Until this, inventory_events / inventory_event_multipliers only fed the
# event SIMULATOR (simulate_event_impact below): a tenant could declare
# "Semana Santa, x1.8, 24th to 31st", save it, and the semáforo asked for the
# same quantity the next day regardless. The functions below let
# _compute_inventory_status see a saved event when it overlaps the window a
# decision is being made for RIGHT NOW — the lead-time window starting today.
# A recommendation is forward-looking: an event that already ended, or one
# whose window opens after the order would already have arrived, must not
# move it.

def _active_events_window(tenant_id: str, today: date) -> list[dict]:
    """Active events whose date range has not entirely passed, fetched ONCE
    per call — not per SKU. _compute_inventory_status walks hundreds of SKUs
    and every one of them checks the same small handful of declared events,
    the same shape as the other tenant-wide maps above (learned_lead_times,
    incoming_qty, rule_index). A future event is still returned here (its
    start may or may not fall inside any given SKU's lead-time window, which
    is what `_event_window_overlap_days` decides per SKU); a past one
    (end_date < today) never is, which is what keeps a lapsed event from
    ever reaching a forward-looking decision."""
    events = query(
        """SELECT * FROM inventory_events
           WHERE tenant_id = %s AND active IS TRUE AND end_date >= %s
           ORDER BY start_date""",
        (tenant_id, today),
    )
    # Planned promotions travel the same road (one more tenant-wide query):
    # event-shaped dicts marked `_promotion`, resolved per SKU further down.
    # A company with none gets exactly the list above.
    from backend.inventory import promotion_service as _promo_svc
    promos = _promo_svc.event_shaped(tenant_id, today)
    return events + promos if promos else events


def _event_window_overlap_days(today: date, lead_time_days: float, event: dict) -> int:
    """
    Calendar-day overlap between the DECISION window — [today, today +
    lead_time_days), the days an order placed right now would actually have
    to cover — and the declared event's [start_date, end_date] (inclusive).

    Deliberately calendar arithmetic, not period arithmetic: an event is a
    fact about the CALENDAR (Semana Santa runs the 24th to the 31st
    regardless of whether this tenant plans in days, weeks or months). The
    period conversion happens one level up, when this day COUNT becomes a
    FRACTION of the lead time (see `_event_demand_multiplier`) — the same
    trap `lead_time_demand`'s own comment already documents: multiplying a
    PER-PERIOD figure by a raw CALENDAR-day count silently produces a number
    off by 7x (weekly) or 30x (monthly). Working in day counts on both sides
    of the ratio, and only ever using the RATIO downstream, sidesteps that
    the same way.

    A future event whose start sits at or beyond the end of the decision
    window (start_date >= today + lead_time_days) returns 0 — that is what
    keeps "far in the future" from moving today's decision; a past event
    never reaches this call at all (`_active_events_window` excludes it).
    """
    window_start = today
    window_end = today + timedelta(days=max(0.0, lead_time_days))  # exclusive
    ev_start = event["start_date"]
    ev_end_exclusive = event["end_date"] + timedelta(days=1)
    overlap_start = max(window_start, ev_start)
    overlap_end = min(window_end, ev_end_exclusive)
    return max(0, (overlap_end - overlap_start).days)


# The forecast's own lift on event days is measured against "ordinary" days:
# the four weeks before the decision window when the stored forecast reaches
# back that far, otherwise the forecast's own horizon. Fewer ordinary days
# than this and nothing is measured (lift 1, the declared multiplier in full).
_EVENT_LIFT_REFERENCE_DAYS = 28
_EVENT_LIFT_MIN_ORDINARY_DAYS = 7


class _ForecastDays:
    """One SKU's planning forecast spread over calendar days, built once per
    SKU and only when a declared event touches its window.

    A coarse bucket gives each of its days the bucket's value (a ratio of
    per-period values is the same ratio), and a bucket that contains ANY
    event day is never "ordinary": a week holding three days of Navidad
    carries Navidad's lift on all seven of its days.
    """

    def __init__(self, curve: list[dict], period: str, events: list[dict]):
        from backend.inventory.what_if_service import bucket_span
        grain = period if period in ("weekly", "monthly") else "daily"
        self.value: dict[date, float] = {}
        self.bucket: dict[date, date] = {}
        for p in curve:
            if p.get("value") is None or not p.get("date"):
                continue
            try:
                label = date.fromisoformat(str(p["date"])[:10])
            except ValueError:
                continue
            first, last = bucket_span(label, grain)
            d = first
            while d <= last:
                self.value[d] = float(p["value"])
                self.bucket[d] = label
                d += timedelta(days=1)
        self.tainted: set[date] = set()
        if self.value:
            lo, hi = min(self.value), max(self.value)
            for ev in events:
                d, end = max(ev["start_date"], lo), min(ev["end_date"], hi)
                while d <= end:
                    if d in self.bucket:
                        self.tainted.add(self.bucket[d])
                    d += timedelta(days=1)

    def _ordinary(self, days) -> list[float]:
        return [self.value[d] for d in days
                if d in self.value and self.bucket[d] not in self.tainted]

    def lift(self, event_days: list[date], today: date) -> float:
        """Mean forecast on `event_days` over the mean forecast on ordinary
        days: how much of the event the model already predicts. Never below
        1 (a model that does not lift the date leaves the declared multiplier
        whole, exactly as before), and 1 when it cannot be measured."""
        on_event = [self.value[d] for d in event_days if d in self.value]
        if not on_event:
            return 1.0
        ref = self._ordinary(today - timedelta(days=k)
                             for k in range(1, _EVENT_LIFT_REFERENCE_DAYS + 1))
        if len(ref) < _EVENT_LIFT_MIN_ORDINARY_DAYS:
            ref = self._ordinary(sorted(self.value))
        if len(ref) < _EVENT_LIFT_MIN_ORDINARY_DAYS:
            return 1.0
        ref_mean = sum(ref) / len(ref)
        if ref_mean <= 0:
            return 1.0
        return max(1.0, (sum(on_event) / len(on_event)) / ref_mean)


def _event_demand_multiplier(
    item: dict, today: date, lead_time_days: float, events: list[dict],
    overrides_by_event: dict[str, dict], *,
    model_forecasts: Optional[dict] = None, preferred_model: Optional[str] = None,
    period: str = "daily",
) -> tuple[float, list[dict]]:
    """`_event_demand_multiplier_daily` without the per-day factors."""
    mult, applied, _daily = _event_demand_multiplier_daily(
        item, today, lead_time_days, events, overrides_by_event,
        model_forecasts=model_forecasts, preferred_model=preferred_model, period=period)
    return mult, applied


def _event_demand_multiplier_daily(
    item: dict, today: date, lead_time_days: float, events: list[dict],
    overrides_by_event: dict[str, dict], *,
    model_forecasts: Optional[dict] = None, preferred_model: Optional[str] = None,
    period: str = "daily",
) -> tuple[float, list[dict], dict[date, float]]:
    """
    Combined demand multiplier for THIS sku over the order window, blended by
    how much of that window each active event actually covers.

    The window is the PROTECTION PERIOD P = L + R the order is sized for
    (callers pass `lead_time + review period`; the parameter keeps its old name
    because the arithmetic does not care what the window is called). An event
    counts on the days it covers inside it, so `rate * P * (multiplier - 1)` is
    exactly the units the events add: one in the review period counts, one past
    P does not (Task 9, 2026-12-13). The third return value is each covered
    day's factor, which `forecast_adjustment_service.stack_with_events` needs to
    apply the "larger of the two" rule day by day.

    Partial overlap: a 15-day lead time that covers 4 event days and 11
    ordinary ones must NOT be scaled by the full multiplier for all 15 — that
    overstates the order by treating 11 ordinary days as if they were also
    Semana Santa. `fraction = days / lead_time_days` is a plain ratio of
    calendar days on both sides, so it is correct at ANY planning grain
    without a second conversion: `lead_time_days` here is the same DAYS
    figure `_lead_time_in_periods` converts for the rest of the pipeline, not
    periods, and a fraction of days stays the same fraction regardless of
    what bucket the forecast itself is expressed in.
    `blended = 1 + fraction * (multiplier - 1)` is the multiplier that,
    applied to the WHOLE window's demand, gives the same total extra units as
    applying the real multiplier to only the overlapping days and leaving the
    rest at the baseline rate — e.g. x1.8 over 4 of 15 days blends to
    ~1.213, not 1.8.

    Declared calendar events are not counted twice (stability.md, "Event
    multipliers vs learned seasonality"):

    * Overlapping events do not multiply each other. Aguinaldo x1.9 and
      Navidad x2.2 both describe the same December against ordinary days;
      on a day both cover, the day's factor is the larger one (x2.2), not
      x4.18. Each event's `blended_multiplier` is its share of the window's
      extra demand, and the calendar factor is 1 + the sum of those shares.
    * The forecast `avg_daily` comes from already predicts the event when the
      model learned it (calendar features, Prophet holidays). The declared
      multiplier is a figure against ordinary days, so only the part the
      forecast does not already carry is applied:
      `applied = max(1, declared / model_lift)`, `model_lift` measured on
      this SKU's own planning forecast (`_ForecastDays.lift`). A model that
      does not see the date measures ~1 and gets the full multiplier, as
      before. A declared dip (multiplier below 1) is applied as declared.

    Planned promotions are a separate channel, unchanged: the model never
    sees promotion columns and their uplift is already measured against
    ordinary days around them, so on a day both cover their multipliers
    compound (day by day; the old product of the two window blends also
    multiplied days only one of them covered).

    Returns (multiplier, applied, daily) where `applied` lists one entry per event
    that actually touched this window — enough for the "Ver por qué" panel to
    name it, never a silent change to the number.
    """
    if lead_time_days <= 0:
        return 1.0, [], {}
    weights = _fa_svc.window_weights(today, lead_time_days)
    window = [d for d, _w in weights]
    daily: dict[date, float] = {}
    calendar: list[dict] = []       # declared events touching the window
    applied: list[dict] = []
    for ev in events:
        overlap_days = _event_window_overlap_days(today, lead_time_days, ev)
        if overlap_days <= 0:
            continue
        entry = {
            "event_id":           ev["id"],
            "event_name":         ev["name"],
            "multiplier_source":  None,
            "overlap_days":       overlap_days,
            "window_days":        int(math.ceil(lead_time_days)),
        }
        if ev.get("_promotion"):
            # A planned promotion: its multiplier is the uplift learned for this
            # SKU (or the one typed), and only SKUs in its scope are touched.
            from backend.inventory import promotion_service as _promo_svc
            resolved = _promo_svc.resolve_for_item(ev, item)
            if resolved is None:
                continue
            sku_mult, mult_source, promo_extra = resolved
            fraction = min(1.0, overlap_days / float(lead_time_days))
            blended = 1.0 + fraction * (sku_mult - 1.0)
            for d in window:
                if ev["start_date"] <= d <= ev["end_date"]:
                    daily[d] = daily.get(d, 1.0) * sku_mult
            entry.update({
                "multiplier": sku_mult, "multiplier_source": mult_source,
                "declared_multiplier": sku_mult, "model_lift": None,
                "applied_multiplier": sku_mult,
                "blended_multiplier": round(blended, 4), **promo_extra,
            })
            applied.append(entry)
            continue
        idx = overrides_by_event.get(ev["id"]) or {s: {} for s in _MULTIPLIER_SCOPES}
        sku_mult, mult_source = _resolve_multiplier(item, float(ev["multiplier"]), idx)
        entry.update({
            # The multiplier actually resolved for THIS sku (event-wide, or
            # its sku/family/category override) and where it came from.
            "multiplier": sku_mult, "multiplier_source": mult_source,
            "declared_multiplier": sku_mult,
        })
        days = [d for d in window if ev["start_date"] <= d <= ev["end_date"]]
        calendar.append({"entry": entry, "mult": sku_mult, "days": days, "won": 0})
        applied.append(entry)

    # Day by day, the largest declared multiplier covering the day governs it.
    # A neutral x1.0 entry (the catalog ships several) says nothing about the
    # day, so it never takes a day from a declared dip.
    winner_by_day: dict[date, dict] = {}
    for d in window:
        best = None
        for c in calendar:
            if c["mult"] != 1.0 and c["days"] and c["days"][0] <= d <= c["days"][-1] and (
                    best is None or c["mult"] > best["mult"]):
                best = c
        if best is not None:
            winner_by_day[d] = best
            best["won"] += 1

    forecast_days: Optional[_ForecastDays] = None
    for c in calendar:
        entry, declared = c["entry"], c["mult"]
        lift = None
        if declared > 1.0:
            if forecast_days is None:
                curve = (_avg_forecast_curve(model_forecasts, max_steps=10_000,
                                             preferred_model=preferred_model)
                         if model_forecasts else [])
                forecast_days = _ForecastDays(curve, period, events)
            lift = forecast_days.lift(c["days"], today)
            applied_mult = max(1.0, declared / lift)
        else:
            applied_mult = declared
        blended = 1.0 + min(1.0, c["won"] / float(lead_time_days)) * (applied_mult - 1.0)
        for d, winner in winner_by_day.items():
            if winner is c:
                daily[d] = daily.get(d, 1.0) * applied_mult
        superseded_by = None
        if c["won"] == 0 and c["days"] and c["days"][0] in winner_by_day:
            superseded_by = winner_by_day[c["days"][0]]["entry"]["event_name"]
        entry.update({
            "model_lift": round(lift, 4) if lift is not None else None,
            "applied_multiplier": round(applied_mult, 4),
            # Days of the window this event governs (the others went to a
            # larger overlapping event, named in `superseded_by` when it lost
            # every day).
            "days_applied": c["won"],
            "superseded_by": superseded_by,
            # What was actually applied to the window's demand, after
            # blending for partial overlap — the number that explains why the
            # recommendation moved by less than the raw multiplier suggests.
            "blended_multiplier": round(blended, 4),
        })
    daily = {d: f for d, f in daily.items() if f != 1.0}
    extra = sum(w * (daily.get(d, 1.0) - 1.0) for d, w in weights)
    return 1.0 + extra / float(lead_time_days), applied, daily


def build_multiplier_explanation(event: Optional[dict], base: float,
                                 overrides: list[dict]) -> dict:
    """
    The "why" behind the multiplier, so the UI never shows a x2.2 with no
    justification. Returned structured (not as a backend-assembled sentence)
    so the frontend can translate and lay it out however it wants.
    """
    from_catalog = bool(event and event.get("catalog_key"))
    return {
        "base_multiplier": base,
        # 'catalog' = estimate preloaded by StockAI; 'user' = set by the
        # administrator (or edited on top of the estimate).
        "source": "catalog" if from_catalog else "user",
        "reason": (event or {}).get("notes"),
        "editable": True,
        "es_estimacion": from_catalog,
        "active_overrides": len(overrides),
        "overrides_by_sku": sum(1 for o in overrides if o["scope"] == "sku"),
        "overrides_by_family": sum(1 for o in overrides if o["scope"] == "family"),
        "overrides_by_category": sum(1 for o in overrides if o["scope"] == "category"),
    }


# ── Promotion / event impact simulator (feature 2.3) ─────────────────────────

def simulate_event_impact(
    tenant_id: str,
    session_id: str,
    start_date,
    end_date,
    multiplier: float,
    event_name: Optional[str] = None,
    event_id: Optional[str] = None,
    period: str = "daily",
) -> dict:
    """
    Project what a demand event (promo, season) does to each SKU:
    extra units to sell, whether current stock survives it, how much to order
    and the latest date to place that order (event start − lead time).

    When the event has per-SKU or per-category overrides, each product uses its
    own multiplier and the row reports which one applied and where it came
    from, so that the recomendación siempre se pueda explicar.

    Pure read — nothing is persisted. Uses the same per-SKU daily demand the
    semáforo uses, so the simulation is consistent with the rest of the app.
    """
    from datetime import date as _date, timedelta

    # These three used to be `ValueError`s that the endpoint re-raised as
    # `HTTPException(422, detail=str(e))`, which put two problems on the wire:
    # the messages were hardcoded SPANISH inside backend logic (CLAUDE.md
    # forbids it — the backend returns a code, the frontend renders the
    # Spanish), and an unparseable date escaped as Python's own
    # "Invalid isoformat string: 'ayer'", in English, naming an internal
    # function to a distributor. Structured codes fix both at once.
    def _parse(value, field: str):
        if not isinstance(value, str):
            return value
        try:
            return _date.fromisoformat(value)
        except ValueError:
            raise AppError(
                "event_date_invalid",
                f"'{field}' must be a date written as YYYY-MM-DD.",
                status_code=422,
                params={"field": field, "value": str(value)[:32]},
            )

    start_date = _parse(start_date, "start_date")
    end_date = _parse(end_date, "end_date")
    if end_date < start_date:
        raise AppError(
            "event_end_before_start",
            "The event ends before it starts.",
            status_code=422,
            params={"start": str(start_date), "end": str(end_date)},
        )
    if multiplier <= 0:
        raise AppError(
            "event_multiplier_not_positive",
            "The multiplier must be greater than 0.",
            status_code=422,
            params={"multiplier": multiplier},
        )

    # The tenant's calendar day, the semáforo's clock (`tenant_today`).
    today = tenant_today(tenant_id)
    event_days = (end_date - start_date).days + 1
    days_until_start = max(0, (start_date - today).days)

    # Per-SKU / per-category overrides, when the simulation runs off a saved event.
    override_rows = get_event_multipliers(tenant_id, event_id) if event_id else []
    idx = _index_overrides(override_rows)

    # Read at the tenant's own grain, like every screen. Without it a weekly
    # tenant's per-week demand was multiplied by the event's CALENDAR days, so
    # the simulated extra units were off by the ratio between the two.
    items = get_inventory_status(tenant_id, session_id, period=period)
    rows: list[dict] = []

    for it in items:
        daily = it.get("daily_demand")
        if not daily or daily <= 0:
            continue  # nothing to simulate without a forecast

        lead_time = int(it.get("lead_time_days") or DEFAULT_LEAD_TIME_DAYS)
        moq       = float(it.get("moq") or 1)
        stock     = it.get("current_stock")
        cost      = it.get("unit_cost")

        # Each product can carry its own multiplier.
        sku_mult, mult_source = _resolve_multiplier(it, multiplier, idx)

        baseline_units = daily * event_days
        event_units    = baseline_units * sku_mult
        extra_units    = event_units - baseline_units

        # Stock projected to the event start: today's stock minus normal
        # consumption until then (floored at 0).
        stock_at_start = None
        deficit = None
        order = None
        if stock is not None:
            stock_at_start = max(0.0, float(stock) - daily * days_until_start)
            deficit = max(0.0, event_units - stock_at_start)
            if deficit > 0:
                order = math.ceil(deficit / moq) * moq

        order_by = start_date - timedelta(days=lead_time)
        late = order_by < today  # ordering today would still arrive mid/after event

        rows.append({
            "sku":               it["sku"],
            "display_name":      it.get("display_name"),
            "supplier":         it.get("supplier"),
            "category":         it.get("category"),
            # Which multiplier applied to THIS product and why: without it
            # the row cannot be explained once overrides are in play.
            "multiplier":     round(sku_mult, 2),
            "multiplier_source": mult_source,
            "daily_demand":    round(daily, 2),
            "baseline_units":    round(baseline_units, 1),
            "event_units":       round(event_units, 1),
            "extra_units":       round(extra_units, 1),
            "current_stock":      stock,
            "stock_al_inicio":   round(stock_at_start, 1) if stock_at_start is not None else None,
            "deficit":           round(deficit, 1) if deficit is not None else None,
            "qty_to_order":    order,
            "order_value":      round(order * float(cost), 2) if (order and cost is not None) else None,
            "lead_time_days":    lead_time,
            "order_by":          order_by.isoformat(),
            "llega_tarde":       late,
            "en_risk":         bool(deficit and deficit > 0),
        })

    # Riskiest first: SKUs that need an order, largest deficit on top
    rows.sort(key=lambda r: (not r["en_risk"], -(r["deficit"] or 0)))

    at_risk = [r for r in rows if r["en_risk"]]
    total_to_order = sum(r["qty_to_order"] or 0 for r in at_risk)
    total_value = sum(r["order_value"] or 0 for r in at_risk)
    earliest_order_by = min((r["order_by"] for r in at_risk), default=None)

    event_row = get_event(tenant_id, event_id) if event_id else None
    # How many SKUs ran with each multiplier: shows at a glance whether
    # the catalog's x2.2 hit everything or only what it should.
    desglose: dict[str, dict] = {}
    for r in rows:
        k = f"{r['multiplier']}|{r['multiplier_source']}"
        d = desglose.setdefault(k, {
            "multiplier": r["multiplier"],
            "source":        r["multiplier_source"],
            "skus":          0,
        })
        d["skus"] += 1

    return {
        "event_name":  event_name,
        "event_id":    event_id,
        "start_date":  start_date.isoformat(),
        "end_date":    end_date.isoformat(),
        "event_days":  event_days,
        "multiplier":  multiplier,
        "explanation": build_multiplier_explanation(event_row, multiplier, override_rows),
        "multipliers_applied": sorted(
            desglose.values(), key=lambda d: -d["skus"]
        ),
        "items":       rows,
        "summary": {
            "skus_simulados":     len(rows),
            "skus_at_risk":     len(at_risk),
            "extra_units":     round(sum(r["extra_units"] for r in rows), 1),
            "total_to_order":        round(total_to_order, 1),
            "total_order_value": round(total_value, 2),
            "order_before":     earliest_order_by,
            "any_order_late": any(r["llega_tarde"] for r in at_risk),
        },
    }


# ── Events (temporadas / promociones) ────────────────────────────────────────

def list_events(tenant_id: str) -> list[dict]:
    return query(
        "SELECT * FROM inventory_events WHERE tenant_id = %s ORDER BY start_date",
        (tenant_id,),
    )


def get_event(tenant_id: str, event_id: str) -> Optional[dict]:
    return query_one(
        "SELECT * FROM inventory_events WHERE tenant_id = %s AND id = %s",
        (tenant_id, event_id),
    )


def get_upcoming_events(tenant_id: str, days_ahead: int = 60) -> list[dict]:
    """
    Events starting within the next N days (for dashboard banner).
    Only *active* events — a switched-off calendar event must not raise alerts.
    """
    today = tenant_today(tenant_id)
    return query(
        """SELECT * FROM inventory_events
           WHERE tenant_id = %s AND start_date <= %s::date + %s
             AND end_date >= %s::date
             AND active IS TRUE
           ORDER BY start_date""",
        (tenant_id, today, days_ahead, today),
    )


def create_event(tenant_id: str, data: dict) -> dict:
    eid = f"ev_{__import__('uuid').uuid4().hex[:12]}"
    execute(
        """INSERT INTO inventory_events (id, tenant_id, name, start_date, end_date, multiplier, notes)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (eid, tenant_id, data["name"], data["start_date"], data["end_date"],
         data.get("multiplier", 1.0), data.get("notes")),
    )
    return query_one("SELECT * FROM inventory_events WHERE id = %s", (eid,))


def update_event(tenant_id: str, event_id: str, data: dict) -> Optional[dict]:
    allowed = {"name", "start_date", "end_date", "multiplier", "notes", "active"}
    safe = {k: v for k, v in data.items() if k in allowed}
    if not safe:
        return query_one("SELECT * FROM inventory_events WHERE id = %s AND tenant_id = %s", (event_id, tenant_id))
    cols = ", ".join(f"{k} = %s" for k in safe)
    execute(
        f"UPDATE inventory_events SET {cols} WHERE id = %s AND tenant_id = %s",
        (*safe.values(), event_id, tenant_id),
    )
    return query_one("SELECT * FROM inventory_events WHERE id = %s AND tenant_id = %s", (event_id, tenant_id))


def delete_event(tenant_id: str, event_id: str) -> None:
    execute("DELETE FROM inventory_events WHERE id = %s AND tenant_id = %s", (event_id, tenant_id))


# ── LatAm commercial calendar seeding (feature 3.4) ──────────────────────────

def seed_calendar_events(
    tenant_id: str,
    country: str = "CR",
    years: Optional[list[int]] = None,
) -> dict:
    """
    Materialise the LatAm commercial-events catalog into `inventory_events`
    for this tenant. Idempotent: re-running inserts only the occurrences that
    are missing (unique index on tenant_id + catalog_key), and never touches
    the `active` flag of rows the user already switched off.

    Returns a summary so the caller can tell "seeded 40" from "already there".
    """
    from backend.inventory import calendar_catalog as cat

    country = (country or "CR").upper()
    if country not in cat.SUPPORTED_COUNTRIES:
        raise AppError(
            "calendar_country_unsupported",
            f"No calendar catalog for country '{country}'. "
            f"Available: {', '.join(cat.SUPPORTED_COUNTRIES)}",
            params={"country": country,
                    "available": ", ".join(cat.SUPPORTED_COUNTRIES)},
        )

    occurrences = cat.build_occurrences(country, years)
    existing = {
        r["catalog_key"] for r in query(
            "SELECT catalog_key FROM inventory_events "
            "WHERE tenant_id = %s AND catalog_key IS NOT NULL",
            (tenant_id,),
        )
    }

    inserted = 0
    for occ in occurrences:
        if occ.catalog_key in existing:
            continue
        eid = f"ev_{__import__('uuid').uuid4().hex[:12]}"
        execute(
            """INSERT INTO inventory_events
                 (id, tenant_id, name, start_date, end_date, multiplier, notes,
                  catalog_key, country, source, active)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'catalog', TRUE)
               ON CONFLICT (tenant_id, catalog_key)
                 WHERE catalog_key IS NOT NULL
                 DO NOTHING""",
            (eid, tenant_id, occ.name, occ.start_date, occ.end_date,
             occ.multiplier, occ.notes, occ.catalog_key, country),
        )
        inserted += 1

    return {
        "country":       country,
        "inserted":      inserted,
        "already_present": len(occurrences) - inserted,
        "total_catalog": len(occurrences),
    }


def get_catalog_state(tenant_id: str, country: str = "CR") -> dict[str, dict]:
    """
    Per catalog entry: how many occurrences are seeded, how many are active and
    when the next one starts. Keyed by the catalog entry key (the part of
    `catalog_key` before the first colon) so the UI can render one row per
    event rather than one per occurrence.
    """
    rows = query(
        """SELECT split_part(catalog_key, ':', 1) AS entry_key,
                  COUNT(*)                                         AS total,
                  COUNT(*) FILTER (WHERE active IS TRUE)           AS active,
                  MIN(start_date) FILTER (WHERE end_date >= %s::date
                                            AND active IS TRUE)    AS next_start
             FROM inventory_events
            WHERE tenant_id = %s AND catalog_key IS NOT NULL
              AND (country = %s OR country IS NULL)
            GROUP BY 1""",
        (tenant_today(tenant_id), tenant_id, (country or "CR").upper()),
    )
    return {
        r["entry_key"]: {
            "total":      int(r["total"]),
            "active":     int(r["active"]),
            "next_start": r["next_start"].isoformat() if r["next_start"] else None,
        }
        for r in rows
    }


def set_event_active(tenant_id: str, event_id: str, active: bool) -> Optional[dict]:
    """Switch a calendar event on/off without deleting it."""
    execute(
        "UPDATE inventory_events SET active = %s WHERE id = %s AND tenant_id = %s",
        (bool(active), event_id, tenant_id),
    )
    return get_event(tenant_id, event_id)


def set_catalog_group_active(tenant_id: str, catalog_prefix: str, active: bool) -> int:
    """
    Switch every occurrence of one catalog entry (e.g. all 24 `co_quincena_15`
    rows across both seeded years) at once — toggling 24 rows one by one would
    be a miserable UI. Returns how many rows matched.
    """
    rows = query(
        "SELECT id FROM inventory_events "
        "WHERE tenant_id = %s AND catalog_key LIKE %s",
        (tenant_id, f"{catalog_prefix}:%"),
    )
    if not rows:
        return 0
    execute(
        "UPDATE inventory_events SET active = %s "
        "WHERE tenant_id = %s AND catalog_key LIKE %s",
        (bool(active), tenant_id, f"{catalog_prefix}:%"),
    )
    return len(rows)


# ── PDF report ────────────────────────────────────────────────────────────────

def _pdf_text(value) -> str:
    """Escape user-supplied text for reportlab's Paragraph.

    Paragraph parses its argument as XML-like markup, so a product named
    "Tuerca <M8> & arandela" or a session id with "<" made the whole
    document fail ("paraparser: syntax error") — a 500 for the one file the
    buyer forwards. Every name, note or id from data goes through here;
    only the template's own <b>/<font> tags stay as markup.
    """
    from xml.sax.saxutils import escape
    return escape(str(value))


def generate_inventory_pdf(tenant_id: str, session_id: str, service_level: float = 0.95,
                           period: str = "daily") -> bytes:
    """
    Generates a one-page executive summary PDF in Spanish.
    Returns raw bytes ready for StreamingResponse.

    `period` had no parameter at all, so this document was always computed as
    daily. It is the artifact the buyer forwards to other people — the one copy
    of these numbers that leaves the app — and for a weekly or monthly tenant it
    disagreed with every screen it was printed from. Default "daily" keeps every
    existing caller byte-identical; the endpoint resolves the real one.
    """
    from io import BytesIO
    from datetime import date
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
    )
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER

    items = get_inventory_status(tenant_id, session_id, service_level, period)

    # Resolved once for the whole document (one DB read), then handed to every
    # amount it renders — the report is read by whoever the buyer forwards it to,
    # so it must carry the currency that company actually trades in.
    currency = _tenant_currency(tenant_id)

    # ── Color palette ──────────────────────────────────────────────────────
    RED    = colors.HexColor("#ef4444")
    AMBER  = colors.HexColor("#f59e0b")
    GREEN  = colors.HexColor("#22c55e")
    BLUE   = colors.HexColor("#3b82f6")
    INDIGO = colors.HexColor("#6366f1")
    DARK   = colors.HexColor("#0f172a")
    BORDER = colors.HexColor("#e2e8f0")

    SIGNAL_COLORS = {
        "PEDIR_YA": RED, "PEDIR_PRONTO": AMBER,
        "OK": GREEN, "SOBRESTOCK": BLUE, "SIN_DATOS": colors.grey,
    }
    # This document is downloaded and forwarded, so the frontend never renders
    # it: its Spanish comes from the backend copy catalog, keyed in English.
    from backend.notifications.locale import render_es, render_date, coverage_short
    SIGNAL_LABELS = {
        "PEDIR_YA":     render_es("inventory_pdf_signal_order_now"),
        "PEDIR_PRONTO": render_es("inventory_pdf_signal_order_soon"),
        "OK":           render_es("inventory_pdf_signal_ok"),
        "SOBRESTOCK":   render_es("inventory_pdf_signal_overstock"),
        "SIN_DATOS":    render_es("inventory_pdf_signal_no_data"),
    }

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        topMargin=1.8*cm, bottomMargin=1.5*cm,
        leftMargin=1.8*cm, rightMargin=1.8*cm,
    )

    H1 = ParagraphStyle("H1", fontSize=18, fontName="Helvetica-Bold",
                        textColor=DARK, spaceAfter=2)
    H2 = ParagraphStyle("H2", fontSize=10, fontName="Helvetica-Bold",
                        textColor=INDIGO, spaceAfter=6, spaceBefore=12,
                        textTransform="uppercase")
    SMALL = ParagraphStyle("SMALL", fontSize=8, fontName="Helvetica",
                           textColor=colors.HexColor("#64748b"))
    CELL  = ParagraphStyle("CELL", fontSize=8, fontName="Helvetica", textColor=DARK)
    CELL_BOLD = ParagraphStyle("CELL_BOLD", fontSize=8, fontName="Helvetica-Bold", textColor=DARK)

    story = []

    # ── Header ─────────────────────────────────────────────────────────────
    today_str = render_date(date.today())
    header_data = [[
        Paragraph(f"<b>{render_es('inventory_pdf_title')}</b>", H1),
        Paragraph(f"<font color='#64748b'>"
                  f"{render_es('inventory_pdf_generated_on', date=today_str)}</font>", SMALL),
    ]]
    header_table = Table(header_data, colWidths=["70%", "30%"])
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("ALIGN",  (1, 0), (1, 0), "RIGHT"),
    ]))
    story.append(header_table)
    story.append(HRFlowable(width="100%", thickness=2, color=INDIGO, spaceAfter=12))

    # ── KPI row ─────────────────────────────────────────────────────────────
    total   = len(items)
    urgent  = sum(1 for i in items if i["signal"] == "PEDIR_YA")
    warning = sum(1 for i in items if i["signal"] == "PEDIR_PRONTO")
    ok      = sum(1 for i in items if i["signal"] == "OK")
    over    = sum(1 for i in items if i["signal"] == "SOBRESTOCK")
    value   = sum(i["inventory_value"] for i in items if i.get("inventory_value") or 0)

    kpi_table_data = [[
        [Paragraph(f"<b><font color='#{c}'>{n}</font></b>",
                   ParagraphStyle("kn", fontSize=20, fontName="Helvetica-Bold", alignment=TA_CENTER)),
         Paragraph(l, ParagraphStyle("kl", fontSize=7.5, alignment=TA_CENTER,
                                     textColor=colors.HexColor("#64748b")))]
        for n, l, c in [
            (total,   render_es("inventory_pdf_kpi_total"),     "6366f1"),
            (urgent,  render_es("inventory_pdf_kpi_urgent"),    "ef4444"),
            (warning, render_es("inventory_pdf_kpi_warning"),   "f59e0b"),
            (ok,      render_es("inventory_pdf_kpi_ok"),        "22c55e"),
            (over,    render_es("inventory_pdf_kpi_overstock"), "3b82f6"),
            (money(value, currency=currency) if value else "—",
             render_es("inventory_pdf_kpi_value"), "6366f1"),
        ]
    ]]
    kpi_row = [[Table([[v] for v in cell], colWidths=["100%"]) for cell in kpi_table_data[0]]]
    kpi_t = Table(kpi_row, colWidths=[doc.width / 6] * 6)
    kpi_t.setStyle(TableStyle([
        ("BOX",    (0, 0), (-1, -1), 0.5, BORDER),
        ("GRID",   (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",    (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(kpi_t)
    story.append(Spacer(1, 10))

    # ── Urgent SKUs table ──────────────────────────────────────────────────
    critical_items = [i for i in items if i["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")][:20]
    if critical_items:
        story.append(Paragraph(render_es("inventory_pdf_section_action"), H2))
        tdata = [[
            Paragraph(f"<b>{render_es('inventory_pdf_col_sku')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_name')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_signal')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_stock')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_coverage')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_order')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_supplier')}</b>", CELL_BOLD),
        ]]
        row_styles = []
        for idx, item in enumerate(critical_items):
            sig_color = SIGNAL_COLORS.get(item["signal"], colors.grey)
            sig_label = _pdf_text(SIGNAL_LABELS.get(item["signal"], item["signal"]))
            tdata.append([
                Paragraph(_pdf_text(item["sku"]), CELL),
                Paragraph(_pdf_text(item.get("display_name") or "—"), CELL),
                Paragraph(sig_label, ParagraphStyle("sig", fontSize=8,
                          fontName="Helvetica-Bold", textColor=sig_color)),
                Paragraph(f"{item['current_stock']:,.0f}" if item.get("current_stock") is not None else "—", CELL),
                # In the planning period's unit: the figure is in weeks on a
                # weekly tenant, and this printed "4 días" for 4 weeks (math
                # audit 2026-10-01). The email already said "4 semanas".
                Paragraph(format_coverage(item["coverage_days"], period) if item.get("coverage_days") is not None else "—", CELL),
                Paragraph(f"<b>{item['recommended_qty']:,.0f}</b>" if item.get("recommended_qty") else "—",
                          ParagraphStyle("qty", fontSize=8, fontName="Helvetica-Bold", textColor=GREEN)),
                Paragraph(_pdf_text(item.get("supplier") or "—"), CELL),
            ])
            if idx % 2 == 0:
                row_styles.append(("BACKGROUND", (0, idx+1), (-1, idx+1), colors.HexColor("#f8fafc")))

        cws = [2.2*cm, 3.5*cm, 2.5*cm, 2.2*cm, 2.4*cm, 2.0*cm, 3.2*cm]
        t = Table(tdata, colWidths=cws)
        ts = TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",    (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
        for s in row_styles:
            ts.add(*s)
        t.setStyle(ts)
        story.append(t)
        story.append(Spacer(1, 8))

    # ── All SKUs compact table ─────────────────────────────────────────────
    remaining = [i for i in items if i["signal"] not in ("PEDIR_YA", "PEDIR_PRONTO")]
    if remaining:
        story.append(Paragraph(render_es("inventory_pdf_section_rest"), H2))
        small_data = [[
            Paragraph(f"<b>{render_es('inventory_pdf_col_sku')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_name')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_signal')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_coverage')}</b>", CELL_BOLD),
            Paragraph(f"<b>{render_es('inventory_pdf_col_abc_xyz')}</b>", CELL_BOLD),
        ]]
        for item in remaining[:30]:
            small_data.append([
                Paragraph(_pdf_text(item["sku"]), CELL),
                Paragraph(_pdf_text(item.get("display_name") or "—"), CELL),
                Paragraph(SIGNAL_LABELS.get(item["signal"], "—"),
                          ParagraphStyle("s2", fontSize=8, textColor=SIGNAL_COLORS.get(item["signal"], colors.grey))),
                Paragraph(coverage_short(item["coverage_days"], period) if item.get("coverage_days") is not None else "—", CELL),
                Paragraph(_pdf_text(item.get("abc_xyz") or "—"), CELL),
            ])
        st = Table(small_data, colWidths=[3*cm, 5*cm, 3.2*cm, 3*cm, 2*cm])
        st.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",    (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(st)

    # ── Footer ─────────────────────────────────────────────────────────────
    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER))
    story.append(Paragraph(
        render_es("inventory_pdf_footer", session=_pdf_text(session_id[:8]),
                  level=f"{service_level*100:.0f}"),
        ParagraphStyle("footer", fontSize=7, textColor=colors.HexColor("#94a3b8"), alignment=TA_CENTER),
    ))

    doc.build(story)
    return buf.getvalue()


# ── Decision Centre helpers ───────────────────────────────────────────────────

def _calc_demand_trend(tenant_id: str, sku: str, avg_daily: float, days: int = 14,
                       period: str = "daily") -> Optional[float]:
    """
    Returns % change in actual demand vs forecast.
    Positive = demand is running above forecast (risk of stockout).
    Negative = demand is below forecast (risk of overstock).
    Uses stock snapshot history to estimate actual consumption.
    Returns None if insufficient data or change is not significant (< 15%).

    `avg_daily` is the forecast per bucket of `period` (per WEEK on a weekly
    tenant), so it is converted to a per-day rate before being compared with
    a consumption measured over calendar days.

    Three things this used to get wrong (math audit 2026-10-01):

    * The expected consumption was `avg_daily * len(history)` — the number of
      SNAPSHOTS, not the days they span. Snapshots are written on every stock
      write, not once a day: four writes spread over 14 days expected 4 days
      of sales against 14 days of real consumption and reported "+250%".
    * The forecast was per period and the window in days, so every weekly
      tenant read "-86% below forecast" on every SKU.
    * Consumption was `first - last`, so a reception inside the window
      cancelled the sales against it. It is now the sum of the FALLS between
      consecutive levels; a rise is a reception or an adjustment, not demand.
    """
    if avg_daily <= 0:
        return None

    history = get_stock_history(tenant_id, sku, days=days)
    if len(history) < 4:
        return None

    try:
        first_at = datetime.fromisoformat(history[0]['date'])
        last_at = datetime.fromisoformat(history[-1]['date'])
    except (TypeError, ValueError):
        return None
    elapsed_days = (last_at - first_at).total_seconds() / 86400.0
    if elapsed_days < 1.0:
        return None

    levels = [float(h['stock']) for h in history]
    actual_depletion = sum(
        max(0.0, prev - cur) for prev, cur in zip(levels, levels[1:])
    )

    per_day = avg_daily / _days_per_period(period)
    expected_depletion = per_day * elapsed_days

    if expected_depletion <= 0:
        return None

    trend_pct = ((actual_depletion - expected_depletion) / expected_depletion) * 100

    # Only flag if significant (>= 15%)
    return round(trend_pct, 1) if abs(trend_pct) >= 15 else None


def count_stocked_outside(tenant_id: str, listed: set) -> int:
    """Distinct stocked SKUs (any warehouse) that are not in `listed`.

    The status list is scoped to the active session's SKUs on purpose (stale
    rows from old sessions must not leak in); this count is how the screen says
    what that scoping leaves out — e.g. a product that arrived by sync after
    the session was trained."""
    rows = query("SELECT DISTINCT sku FROM inventory_stock WHERE tenant_id = %s", (tenant_id,))
    return sum(1 for r in rows if r["sku"] not in listed)


def get_excluded_skus(tenant_id: str, session_id: str) -> list[dict]:
    """SKUs uploaded but left out of the forecast (recorded at training time)."""
    from backend.db import session_store
    result = session_store.get_training_result(tenant_id, session_id) or {}
    return result.get("excluded_skus") or []


# Bullwhip guards on the proactive spike alert (supply-chain audit 2026-12-13).
# Comparing the single highest forecast point with the lead-time mean fired on
# pure noise (+25..46%) and, on a distribution centre's weekly sell-in batches,
# on every Monday (+400..900%) — each one an instruction to order ahead of a
# peak that is not there, which is the bullwhip itself.
_SPIKE_WINDOW_DAYS = 7          # a spike is a WEEK of elevated demand, not a day
_SPIKE_SIGMA_MULTIPLE = 2.0     # ...whose excess is beyond the model's own error
_SPIKE_CYCLE_ACF = 0.6          # ...and that is not a weekly cycle
_SPIKE_CYCLE_LAG = 7


def _lag_autocorrelation(values: list[float], lag: int) -> float:
    """Sample autocorrelation of `values` at `lag` (0.0 when undefined)."""
    n = len(values)
    if n <= lag:
        return 0.0
    mean = sum(values) / n
    dev = [v - mean for v in values]
    den = sum(d * d for d in dev)
    if den <= 0:
        return 0.0
    return sum(dev[i] * dev[i + lag] for i in range(n - lag)) / den


def _weekly_cycle_measurable(n_points: int) -> bool:
    """Whether a curve of `n_points` has the two full weeks of day-to-day
    changes `_is_weekly_cycle` reads (15 points)."""
    return n_points - 1 >= 2 * _SPIKE_CYCLE_LAG


_SPIKE_REPEAT_CORR = 0.8        # week 2 vs week 1, on a curve too short for (c)
_SPIKE_REPEAT_TOLERANCE = 0.25  # ...and no day pair apart by more than this x level


def _second_week_repeats_the_first(values: list[float]) -> bool:
    """On a curve too short for `_is_weekly_cycle` (< 15 points) but holding
    two weeks: True when the 7 day pairs (day i, day i + 7) correlate >= 0.8
    AND no pair differs by more than a quarter of the curve's level (its mean
    over the two weeks). Weekly batching repeats its week; a step does not:
    one of its weeks is flat (no correlation), or the pairs differ by the step.
    False when there are not two weeks, or a week is flat (undefined)."""
    lag = _SPIKE_CYCLE_LAG
    if len(values) < 2 * lag:
        return False
    first, second = values[:lag], values[lag:2 * lag]
    level = sum(first + second) / (2 * lag)
    if level <= 0:
        return False
    if max(abs(a - b) for a, b in zip(first, second)) > _SPIKE_REPEAT_TOLERANCE * level:
        return False
    m1, m2 = sum(first) / lag, sum(second) / lag
    d1 = [a - m1 for a in first]
    d2 = [b - m2 for b in second]
    den = math.sqrt(sum(a * a for a in d1) * sum(b * b for b in d2))
    if den <= 0:
        return False
    return sum(a * b for a, b in zip(d1, d2)) / den >= _SPIKE_REPEAT_CORR


def _is_weekly_cycle(values: list[float]) -> bool:
    """True when the curve repeats every 7 days (weekly batches, weekday
    pattern). Measured on the day-to-day CHANGES, not the levels: a real
    sustained step correlates with itself at every lag (lag-7 autocorrelation
    0.63 on a 90-day horizon), so on the levels a genuine new level would be
    mistaken for a cycle; its changes are one jump and correlate with nothing.
    A batch every Monday repeats in its changes too (~0.9)."""
    changes = [b - a for a, b in zip(values, values[1:])]
    if not _weekly_cycle_measurable(len(values)):
        return False
    return _lag_autocorrelation(changes, _SPIKE_CYCLE_LAG) >= _SPIKE_CYCLE_ACF


def _peak_window(curve: list[dict], width: int) -> tuple[float, dict]:
    """The `width`-step window with the highest mean: (that mean, the highest
    point inside it). Ties go to the earliest window."""
    width = max(1, min(width, len(curve)))
    best_mean, best_start = None, 0
    for start in range(len(curve) - width + 1):
        m = sum(c["value"] for c in curve[start:start + width]) / width
        if best_mean is None or m > best_mean:
            best_mean, best_start = m, start
    window = curve[best_start:best_start + width]
    return float(best_mean or 0.0), max(window, key=lambda c: c["value"])


def get_demand_spikes(
    tenant_id: str,
    session_id: str,
    service_level: float = 0.95,
    uplift_threshold: float = 0.25,
    items: Optional[list[dict]] = None,
    forecasts: Optional[dict] = None,
    period: str = "daily",
) -> list[dict]:
    """
    Proactive demand alerts — the value Excel can't give.

    Detects a demand peak the model projects within the forecast horizon and,
    given each SKU's lead time, computes the *latest date to order* so the spike
    is covered. Lets the buyer act on a peak the forecast sees BEFORE the stock
    semaphore turns red.

    Honest about its limits: only fires for peaks still in the future (relative
    to today) and within whatever horizon the session was trained for. If the
    forecast horizon is shorter than the lead time, the alert says "the peak
    arrives inside your lead time — order now if you haven't".

    A spike needs all three (supply-chain audit 2026-12-13):
      (a) the highest 7-day mean of the curve exceeds the lead-time mean by
          `uplift_threshold` (and by at least one unit);
      (b) that excess is more than 2 sigma of the daily forecast error, when
          the forecast carries one;
      (c) the curve is not a weekly cycle (lag-7 autocorrelation >= 0.6).
    The alert reports what was judged: `peak_value` is that 7-day mean,
    `baseline_diaria` the lead-time mean, and `peak_date` the highest day of
    the week in question.

    (c) needs two full weeks of day-to-day changes, i.e. a daily curve of at
    least 15 points; a 14-day horizon has 14. On such a curve the baseline
    stays the lead-time mean, and the alert is skipped only when week 2
    repeats week 1 (`_second_week_repeats_the_first`: the 7 day pairs
    correlate >= 0.8 and none differs by more than a quarter of the curve's
    level), which is what weekly batching looks like; a real step does not
    repeat its first week (Wave A polish, fix round 1 ruling).
    """
    from datetime import date as _date

    if items is None:
        # Only reached by a caller that did not already have the status in hand.
        # The briefing (the one real caller) passes `items`, computed at the
        # tenant's grain — this path exists so a direct call cannot silently
        # compute a different one.
        items = get_inventory_status(tenant_id, session_id, service_level, period)
    if forecasts is None:
        from backend.db import session_store
        forecasts = session_store.get_forecasts(tenant_id, session_id) or {}

    # The spike has to be the one the recommendation will be computed from, so
    # this reads the same best model per SKU as the semáforo does.
    best_model: dict[str, str] = {}
    try:
        from backend.db import session_store as _ss
        _res = _ss.get_training_result(tenant_id, session_id) or {}
        best_model = best_model_by_sku((_res.get("metrics") or {}).get("rows") or [])
    except Exception as e:
        log.debug("best_model lookup failed for session=%s: %s", session_id, e)

    items_by_sku = {i["sku"]: i for i in items}
    # The tenant's calendar day, the semáforo's clock (`tenant_today`).
    today = tenant_today(tenant_id)
    alerts: list[dict] = []

    for sku, model_forecasts in forecasts.items():
        item = items_by_sku.get(sku)
        if not item or not item.get("has_forecast"):
            continue

        curve = _avg_forecast_curve(model_forecasts, preferred_model=best_model.get(sku))
        if len(curve) < 2:
            continue

        lead = int(item.get("lead_time_days") or DEFAULT_LEAD_TIME_DAYS)
        days_per_step = _days_per_period(period)
        lt_steps = _steps_for_lead_time(lead, period)
        # The lead-time mean of the SAME curve the window is read from, so both
        # sides of the comparison are one model in one unit.
        lt_points = curve[:lt_steps]
        baseline = sum(c["value"] for c in lt_points) / len(lt_points)
        if not baseline or baseline <= 0:
            continue

        # (a) a week of elevated demand, not one high point.
        window_steps = max(1, math.ceil(_SPIKE_WINDOW_DAYS / days_per_step))
        window_mean, peak = _peak_window(curve, window_steps)
        excess = window_mean - baseline
        uplift = excess / baseline
        # Require both a relative and a small absolute jump (avoids noise on
        # tiny-volume SKUs where +30% is still < 1 unit).
        if uplift < uplift_threshold or excess < 1:
            continue
        # (b) beyond the model's own daily error, when it measured one.
        _, sigma = _avg_daily_forecast(model_forecasts, lt_steps, best_model.get(sku))
        if sigma > 0 and excess <= _SPIKE_SIGMA_MULTIPLE * sigma:
            continue
        # (c) a weekly cycle (sell-in batches, weekday pattern) is not a spike.
        # Too short to measure it (< 15 daily points): a second week that
        # repeats the first is the same evidence, read directly.
        if days_per_step == 1:
            values = [c["value"] for c in curve]
            if (_is_weekly_cycle(values) if _weekly_cycle_measurable(len(values))
                    else _second_week_repeats_the_first(values)):
                continue

        peak_date: Optional[object] = None
        days_until = peak["step"] + 1
        if peak.get("date"):
            try:
                peak_date = _date.fromisoformat(peak["date"])
                days_until = (peak_date - today).days
            except Exception as e:
                log.debug("peak date parse failed sku=%s date=%r: %s", sku, peak.get("date"), e)
                peak_date = None

        # Skip peaks already in the past (stale session run long after training).
        if days_until <= 0:
            continue

        order_by = (peak_date - timedelta(days=lead)) if peak_date else None
        already_late = bool(order_by and order_by <= today)

        alerts.append({
            "sku":             sku,
            "display_name":    item.get("display_name") or sku,
            "supplier":       item.get("supplier"),
            "baseline_diaria": round(baseline, 1),
            "peak_value":      round(window_mean, 1),
            "uplift_pct":      round(uplift * 100),
            "peak_date":       peak_date.isoformat() if peak_date else None,
            "days_until_peak": days_until,
            "lead_time_days":  lead,
            "order_by_date":   order_by.isoformat() if order_by else None,
            "already_late":    already_late,
            "signal":          item.get("signal"),
        })

    # Most actionable first: ones you're already late for, then soonest deadline.
    alerts.sort(key=lambda a: (not a["already_late"], a["days_until_peak"]))
    return alerts[:8]


def generate_recommendations(items: list[dict], period: str = "daily",
                             currency: dict | None = None) -> list[dict]:
    """
    Generates plain-language, actionable recommendations from inventory status items.
    Each recommendation has: priority (1=critical), sku, name, rec_type, signal,
    plus two ways to say the same thing — `text_code`/`text_params` and
    `action_code`/`action_params`, which the frontend renders through the
    catalogue in the reader's language, and `text`/`action`, an English sentence
    kept only as the fallback for a frontend older than this API.

    `currency` is the tenant's currency setting, resolved once by the caller: the
    OVERSTOCK sentence quotes an amount, and that amount is pre-formatted here
    (in `text` and in `text_params['amount']`) because only the backend knows the
    tenant's setting. Omitting it renders the anchor market's colón.

    `period` (multi-period Phase C): the active planning grain. A period-trained
    session reports coverage in that grain's unit (a weekly session's
    coverage_days of 3 means 3 WEEKS), so the coverage figures travel in that
    unit and the optimal ceiling is compared in the same unit. Lead time stays in
    real calendar days — a supplier takes N days regardless of the planning
    grain, which is why `lead_days` is a separate param from `days`.
    """
    days_per_period = _days_per_period(period)
    recs: list[dict] = []

    for item in items:
        sku      = item['sku']
        name     = item.get('display_name') or sku
        signal   = item['signal']
        days     = item.get('coverage_days')
        lead     = item.get('lead_time_days', DEFAULT_LEAD_TIME_DAYS)
        qty      = item.get('recommended_qty') or 0
        # Raw, with no article and no preposition attached. Spanish needs the
        # contraction `a + el = al` and a named supplier takes no article at all,
        # so this used to be carried twice, pre-declined. Both forms belong to
        # the catalogue now: a supplier and no supplier get their own key.
        supplier = item.get('supplier')
        abc      = item.get('abc', '?')
        trend    = item.get('demand_trend_pct')
        value    = item.get('inventory_value')

        if signal == 'PEDIR_YA' and days is not None:
            recs.append({
                'priority': 1, 'sku': sku, 'name': name,
                'rec_type': 'STOCKOUT_RISK',
                'text': (
                    f"Order {name} TODAY — you have {format_coverage_en(days, period)} of stock "
                    f"and {supplier or 'the supplier'} takes {round(lead)} days to deliver. "
                    f"If you do not act today it runs out before the order arrives."
                ),
                # Raw numbers, never pre-formatted words: `format_coverage`
                # and `_format_days` emit Spanish nouns ("días", "semanas"), so
                # interpolating them would smuggle Spanish into whatever
                # language the reader chose. The frontend has coverageUnitLabel
                # for exactly this.
                'text_params': {
                    'name': name, 'days': round(days), 'lead_days': round(lead),
                    'supplier': supplier or '',
                },
                # Grammar belongs to the catalogue, not to the data: a param
                # carrying "a Acme" rendered as "Order 216 units a Acme" the
                # moment the UI was English, and an unnamed supplier fell back to
                # the Spanish words "el proveedor" inside an English sentence.
                # Each case gets its own key and the name travels raw.
                'text_code': 'STOCKOUT_RISK' if supplier else 'STOCKOUT_RISK_NO_SUPPLIER',
                'action': (f"Order {qty:.0f} units from {supplier or 'the supplier'}"
                           if qty > 0 else "Issue an urgent order"),
                'action_code': ('order_qty_from_supplier' if supplier else 'order_qty_from_generic')
                               if qty > 0 else 'order_urgent',
                'action_params': {'qty': f"{qty:.0f}", 'supplier': supplier or ''},
                'signal': signal,
            })

        elif signal == 'PEDIR_PRONTO' and days is not None:
            recs.append({
                'priority': 2, 'sku': sku, 'name': name,
                'rec_type': 'REORDER_SOON',
                'text': (
                    f"{name} has {format_coverage_en(days, period)} of coverage against a lead "
                    f"time of {round(lead)} days. Issue the order this week to keep the safety buffer."
                ),
                'text_params': {
                    'name': name, 'days': round(days), 'lead_days': round(lead),
                },
                'action': f"Order {qty:.0f} units before Friday" if qty > 0 else "Plan the order",
                'action_code': 'order_qty_by_friday' if qty > 0 else 'plan_order',
                'action_params': {'qty': f"{qty:.0f}"},
                'signal': signal,
            })

        if trend is not None:
            if trend >= 15:
                recs.append({
                    'priority': 3, 'sku': sku, 'name': name,
                    'rec_type': 'DEMAND_UP',
                    'text': (
                        f"Real demand for {name} is running {trend:.0f}% above the forecast. "
                        f"Consider raising the safety stock or bringing the next order forward."
                    ),
                    'text_params': {'name': name, 'pct': f"{trend:.0f}"},
                    'action': "Review the safety stock",
                    'action_code': 'review_safety_stock',
                    'action_params': {},
                    'signal': signal,
                })
            elif trend <= -15:
                recs.append({
                    'priority': 4, 'sku': sku, 'name': name,
                    'rec_type': 'DEMAND_DOWN',
                    'text': (
                        f"Demand for {name} is {abs(trend):.0f}% below the forecast. "
                        f"Check whether you lost a key customer or the trend really changed."
                    ),
                    'text_params': {'name': name, 'pct': f"{abs(trend):.0f}"},
                    'action': "Review with the sales team",
                    'action_code': 'review_with_sales',
                    'action_params': {},
                    'signal': signal,
                })

        # Shelf overstock only: "pausing the next order frees X" is about
        # stock on the shelf. Projected excess is an order already placed.
        if (signal == 'SOBRESTOCK' and not item.get('excess_from_incoming')
                and abc in ('A', 'B') and days is not None and value):
            # `days` is coverage in the active period's unit; the "óptimo" ceiling
            # is the SKU's configured overstock factor (3 by default) times the
            # lead time expressed in that SAME unit, so the excess is a
            # coherent period figure (mixing weeks against day-count lead was the
            # weekly-mode bug that produced "-12 días más de lo óptimo").
            lead_periods = lead / days_per_period
            overstock_factor = (
                (item.get("signal_thresholds") or {}).get("overstock_factor")
                or _sig_th.DEFAULT_OVERSTOCK_FACTOR
            )
            excess = days - lead_periods * overstock_factor
            # What pausing can free is the capital in the units ABOVE the
            # ceiling, not the whole shelf. This quoted `value` — every unit
            # on hand — so a SKU one day past its ceiling "would free" 100% of
            # its stock value; the excess is `excess / days` of it, the same
            # coverage arithmetic the sentence itself prints (math audit
            # 2026-10-01).
            freed = value * max(0.0, excess) / days if days > 0 else 0.0
            recs.append({
                'priority': 5, 'sku': sku, 'name': name,
                'rec_type': 'OVERSTOCK',
                'text': (
                    f"{name} has {format_coverage_en(days, period)} of coverage "
                    f"({format_coverage_en(excess, period)} more than optimal). Pausing the next order "
                    f"would free {money(freed, currency=currency)} of working capital."
                ),
                'text_params': {
                    'name': name, 'days': round(days), 'excess': round(excess),
                    'amount': money(freed, currency=currency),
                },
                'action': "Pause the next order",
                'action_code': 'pause_next_order',
                'action_params': {},
                'signal': signal,
            })

    # Deduplicate by sku+rec_type, keep highest priority
    seen: dict = {}
    for r in sorted(recs, key=lambda x: x['priority']):
        key = f"{r['sku']}_{r['rec_type']}"
        if key not in seen:
            seen[key] = r

    return list(seen.values())[:20]  # top 20 recommendations


# Ranking metric for choosing the model each SKU is bought from, best first.
#
# Repeated here as a literal rather than imported because the layering keeps
# forecasting_core out of this module — the authority is
# `forecasting_core/evaluation/metrics.py:CHAMPION_METRIC_ORDER`, and
# `backend/tests/test_champion_metric_parity.py` asserts the two are equal so
# the duplication cannot silently drift. Same arrangement as
# DEFAULT_LEAD_TIME_DAYS.
#
# The drift is not hypothetical: this list started at ("cost", "wape") while the
# engine had already moved to ("cost_horizon", ...), and on a real 13-SKU
# session the two layers then disagreed on 8 of them. The engine computed its
# recommendations from one model, the semáforo and the order quantity came from
# another, and the accuracy on screen described a third.
_CHAMPION_METRICS = ("cost_horizon", "cost", "wape", "mae")


def _champion_metric(rows: list[dict]) -> str:
    for metric in _CHAMPION_METRICS:
        if any(r.get(metric) is not None for r in rows):
            return metric
    return "wape"


def best_model_by_sku(rows: list[dict]) -> dict[str, str]:
    """{sku: the model its purchase is computed from}, by lowest asymmetric cost.

    This used to rank by WAPE. WAPE, like MAE, is symmetric: it scores a
    forecast that runs 10% under exactly as well as one that runs 10% over, so
    it crowned models that were wrong in the expensive direction as readily as
    in the cheap one. Ranking by `cost` picks the model whose mistakes are the
    affordable kind.

    `compute_session_accuracy` reports the WAPE of whichever model this
    function picked, so the accuracy on screen still describes the forecast the
    orders came from — the invariant the old shared-rule comment was protecting.

    Baselines are excluded: they exist to be beaten, and buying from a naive
    forecast because it happened to win would be a bug, not a fallback.

    A lead under 10% on one validation window is inside the noise, so a near-tie
    is settled by each model's record over every SKU (see `champion.py`).
    """
    metric = _champion_metric(rows)
    scores: dict[str, dict[str, float]] = {}
    for r in rows:
        if r.get("type") == "baseline":
            continue
        score, model = r.get(metric), r.get("model")
        if score is None or not model:
            continue
        per_model = scores.setdefault(str(r.get("sku")), {})
        m = str(model)
        if m not in per_model or float(score) < per_model[m]:
            per_model[m] = float(score)
    # The engine's own rule, not a copy: a near-tie goes to the model with the
    # better record across the whole session (forecasting_core.evaluation.champion).
    # `rows` must therefore be the session's WHOLE metrics table; a caller that
    # passes one SKU's rows gets the plain minimum and can disagree with the
    # catalogue-wide decision.
    from forecasting_core.evaluation.champion import select_champions
    return select_champions(scores)


# A WAPE at or above this is the engine's `sum|e| / (0 + 1e-8)` — a validation
# window with no demand at all — not an error rate: a real one would need errors
# a million times the units actually sold.
_WAPE_UNDEFINED = 1e6


def compute_session_accuracy(rows: list[dict], items: list[dict]) -> Optional[float]:
    """Session-level accuracy: 1 - WAPE of the model each SKU is bought from.

    Not the best WAPE available for that SKU — the WAPE of the model that
    actually produced the numbers on screen. Those were the same thing while the
    champion was chosen by WAPE; now that it is chosen by asymmetric cost they
    can differ, and reporting the better one would be advertising a forecast
    nobody is using.

    Baseline rows (naive & friends) are scored for reference only and must not
    drag the headline number down. The aggregate is weighted by each SKU's
    daily demand so low-volume SKUs don't dominate; falls back to a plain mean
    when no demand weights are available. Clamped at 0 (WAPE can exceed 1).

    A SKU scoring wape == 0 AND mae == 0 is left out entirely. WAPE divides by
    the total real demand in the validation window, so a window with no demand
    gives 0/0 — an error of zero over a scale of zero. That is not a perfect
    forecast, it is the absence of anything to be accurate about, and the SKU
    screen has always refused to print it. Measured on a real session: every one
    of seven models (including the naive baselines) scored exactly 0/0, the
    demand weight was unknown so the weighted branch fell through to the plain
    mean, and the purchasing panel told the buyer "Precisión promedio 100.0%"
    directly above a suggested order of 130 units.
    """
    champions = best_model_by_sku(rows)
    best_wape: dict[str, float] = {}
    for r in rows:
        if r.get('type') == 'baseline':
            continue
        wape = r.get('wape')
        if wape is None:
            continue
        if float(wape) == 0.0 and float(r.get('mae') or 0.0) == 0.0:
            continue
        # The other face of the same 0/0: no demand in the window but a
        # forecast that was not exactly zero. The engine divides by
        # `sum|y| + 1e-8`, so 30 days of 0.3 against 30 zeros scores a WAPE of
        # 900,000,000 — and one such dead SKU, at any weight, took the session's
        # "Precisión promedio" from 89% to 0% (math audit 2026-10-01). A WAPE
        # that large only exists as that epsilon; it measures nothing.
        if not math.isfinite(float(wape)) or float(wape) >= _WAPE_UNDEFINED:
            continue
        sku = str(r.get('sku'))
        if champions.get(sku) == r.get('model'):
            best_wape[sku] = float(wape)
        elif sku not in champions and (sku not in best_wape or wape < best_wape[sku]):
            # No champion (e.g. every row for this SKU lacks the ranking
            # metric): fall back to the old best-of rule rather than dropping
            # the SKU out of the headline entirely.
            best_wape[sku] = float(wape)
    if not best_wape:
        return None
    weights = {str(i.get('sku')): float(i.get('daily_demand') or 0.0) for i in items}
    total_weight = sum(weights.get(s, 0.0) for s in best_wape)
    if total_weight > 0:
        avg_wape = sum(w * weights.get(s, 0.0) for s, w in best_wape.items()) / total_weight
    elif items and all(i.get('daily_demand') is not None for i in items):
        # Demand is known for every SKU and it is zero everywhere. WAPE divides
        # by total real demand, so it collapses to 0 and this would report a
        # triumphant 100% over a catalog that never sold anything — there is no
        # scale to be accurate against. Only claimed when the information is
        # COMPLETE: a single unknown (None) means we cannot rule out real sales,
        # so those fall through to the plain mean instead of hiding a number.
        return None
    else:
        avg_wape = sum(best_wape.values()) / len(best_wape)
    return round(max(0.0, 1.0 - avg_wape), 4)


def get_morning_briefing(tenant_id: str, session_id: str, service_level: float = 0.95,
                         period: str = "daily") -> dict:
    """
    Returns everything needed for the daily operations briefing:
    - risks: SKUs with PEDIR_YA signal
    - warnings: SKUs with PEDIR_PRONTO signal
    - overstocked: SKUs with SOBRESTOCK, ordered by value
    - demand_changes: SKUs with significant demand trend
    - recommendations: plain-language action items
    - kpis: summary metrics

    `period` (multi-period Phase C): the active planning period the session was
    trained at. Coverage and the signal are judged in that unit — `/hoy` must
    pass it or a weekly/monthly session's per-period demand is misread as daily
    and everything flags PEDIR_YA. Default "daily" is byte-identical to before.
    """
    items = get_inventory_status(tenant_id, session_id, service_level, period)

    # Compute demand trend for each item that has forecast + stock data
    for item in items:
        avg = item.get('daily_demand')
        if avg and avg > 0 and item.get('has_stock') and item.get('has_forecast'):
            item['demand_trend_pct'] = _calc_demand_trend(
                tenant_id, item['sku'], avg, days=14, period=period,
            )
        else:
            item['demand_trend_pct'] = None

    # Money at risk ("what to order first"): annotation + ordering only, the
    # signals and quantities are untouched. Rows with no price/cost carry None
    # and sort after valued ones in their previous order.
    from backend.inventory import money_at_risk as _mar
    for item in items:
        if item['signal'] not in ('PEDIR_YA', 'PEDIR_PRONTO'):
            continue
        stock_now = item.get('current_stock')
        stocked_out = bool(item.get('has_stock')) and stock_now is not None and stock_now <= 0
        amount, basis = _mar.money_at_risk(
            item.get('daily_demand'),
            _lead_time_in_periods(item.get('lead_time_days') or 0, period),
            item.get('coverage_days'),
            item.get('sale_price'),
            item.get('unit_cost'),
            in_stockout=stocked_out,
        )
        item['money_at_risk'] = amount
        item['money_at_risk_basis'] = basis

    risks      = _mar.sort_by_money_at_risk(i for i in items if i['signal'] == 'PEDIR_YA')
    warnings   = _mar.sort_by_money_at_risk(i for i in items if i['signal'] == 'PEDIR_PRONTO')
    # The shelf alone would call for an order, what is already on its way
    # covers it (supply-chain audit 2026-12-13, S3): not a risk, not a
    # warning, but /compras still shows it so the buyer sees why it is quiet.
    covered = [i for i in items if i.get('covered_by_incoming')]
    # Overstock ranked by what each row ties up. Shelf overstock: the stock
    # value. Projected excess (`excess_from_incoming`, R-1): the POSITION
    # value — the shelf may hold almost nothing while the order on its way is
    # the excess, and the action is to reduce or cancel that order.
    def _overstock_value(i: dict) -> float:
        if i.get('excess_from_incoming'):
            return float(i.get('position_value') or 0)
        return float(i.get('inventory_value') or 0)

    # A projected excess with no unit cost has no value to rank by, but the
    # order on its way is still the excess and can still be reduced or
    # cancelled: it is listed after the valued rows, with no value (Wave A
    # polish, Task 1 minor). Shelf overstock without a cost stays out, as before.
    valued_over = [i for i in items if i['signal'] == 'SOBRESTOCK' and _overstock_value(i)]
    unpriced_excess = [i for i in items if i['signal'] == 'SOBRESTOCK'
                       and i.get('excess_from_incoming') and not _overstock_value(i)]
    overstocked = sorted(valued_over, key=_overstock_value, reverse=True) + unpriced_excess
    demand_changes = [i for i in items if i.get('demand_trend_pct') is not None]

    # The forecasts blob (can be MBs) is fetched ONCE here and shared by the
    # demand-spike scan and the transfer-suggestion pass below.
    from backend.db import session_store
    try:
        briefing_forecasts = session_store.get_forecasts(tenant_id, session_id) or {}
    except Exception as e:
        log.warning("briefing forecasts fetch failed session=%s: %s", session_id, e)
        briefing_forecasts = {}

    # Proactive: future demand peaks the forecast sees, with order-by dates.
    demand_spikes: list[dict] = []
    try:
        demand_spikes = get_demand_spikes(
            tenant_id, session_id, service_level,
            items=items, forecasts=briefing_forecasts, period=period,
        )
    except Exception as e:
        log.warning("get_demand_spikes failed for session=%s: %s", session_id, e)

    # Network transfer suggestions (feature 5.4): folded into the briefing so
    # /hoy renders them without a second full by-warehouse status request —
    # the landing page used to double-run the heaviest inventory computation.
    transfer_suggestions: list[dict] = []
    try:
        from backend.inventory import warehouse_service as wh_svc
        if wh_svc.count_warehouses(tenant_id) >= 2:
            wh_items = get_inventory_status_by_warehouse(
                tenant_id, session_id, service_level, period,
                forecasts=briefing_forecasts,
            )
            transfer_suggestions = [
                i for i in wh_items if i.get("recommended_action") == "transfer"
            ]
    except Exception as e:
        log.warning("briefing transfer suggestions failed session=%s: %s", session_id, e)

    recs = generate_recommendations(items, period, _tenant_currency(tenant_id))

    # Pull session-level forecast accuracy if available
    avg_accuracy: Optional[float] = None
    try:
        result = session_store.get_training_result(tenant_id, session_id) or {}
        metrics = result.get('metrics', {})
        avg_accuracy = compute_session_accuracy(metrics.get('rows', []), items)
    except Exception as e:
        log.debug("session accuracy lookup failed session=%s: %s", session_id, e)

    total_value    = sum(i['inventory_value'] for i in items if i.get('inventory_value') or 0)
    # Capital on the SHELF: projected excess is an order still on its way.
    overstock_val  = sum(i['inventory_value'] for i in overstocked
                         if (i.get('inventory_value') or 0) and not i.get('excess_from_incoming'))
    # How many products the value above could be computed from at all. Without
    # it, a catalogue where nobody recorded a unit cost reports "₡0 en bodega" —
    # which reads as "your stock is worth nothing" when the truth is that we
    # were never told what it cost. The inventory screen already distinguishes
    # the two ("SKUs con costo registrado"); the purchasing panel could not,
    # because this number arrived with no denominator.
    valued_skus    = sum(1 for i in items if i.get('inventory_value'))

    # Session name
    try:
        from backend.sessions.service import get_session
        sess = get_session(tenant_id, session_id) or {}
        session_name = sess.get('name', session_id[:8])
    except Exception as e:
        log.debug("session name lookup failed session=%s: %s", session_id, e)
        session_name = session_id[:8]

    return {
        # The tenant's calendar day, the semaforo's clock (`tenant_today`).
        'date':         tenant_today(tenant_id).isoformat(),
        'session_id':   session_id,
        'session_name': session_name,
        'has_data':     bool(items),
        # Active planning grain + its coverage unit, so every consumer (the
        # narrative, the /hoy cards) labels the per-period coverage figures in
        # the right noun instead of a hardcoded "días".
        'period':         period,
        'coverage_unit':  _coverage_unit(period),
        'risks':        risks[:10],
        'warnings':     warnings[:10],
        'covered_by_incoming': covered[:10],
        'overstocked':  overstocked[:10],
        'demand_changes': demand_changes[:8],
        'demand_spikes': demand_spikes,
        'transfer_suggestions': transfer_suggestions,
        'excluded_skus': get_excluded_skus(tenant_id, session_id),
        'recommendations': recs,
        'kpis': {
            'total_skus':           len(items),
            'order_now':             len(risks),
            'order_soon':         len(warnings),
            'ok':                   sum(1 for i in items if i['signal'] == 'OK'),
            # Every SKU in SOBRESTOCK, as /status, the dashboard summary and
            # scenarios count it. `overstocked` keeps only the ones with a cost
            # (it feeds the capital figure), so counting it read "0 in
            # overstock" on the demo tenant beside a SOBRESTOCK row with no
            # cost on file (math audit 2026-10-01).
            'overstock':           sum(1 for i in items if i['signal'] == 'SOBRESTOCK'),
            'sin_datos':            sum(1 for i in items if i['signal'] == 'SIN_DATOS'),
            'avg_accuracy':         avg_accuracy,
            'total_inventory_value': round(total_value, 2),
            'valued_skus':          valued_skus,
            'capital_in_overstock':  round(overstock_val, 2),
            'demand_alerts':        len(demand_changes),
            'demand_spikes':        len(demand_spikes),
        },
    }


# ── Alert logic ───────────────────────────────────────────────────────────────

def get_tenants_with_active_sessions() -> list[dict]:
    """Returns all tenants that have at least one session that drives planning."""
    from backend.sessions.planning_scope import planning_sql
    return query(
        f"""SELECT DISTINCT s.tenant_id, t.name AS tenant_name,
                  MAX(s.updated_at) AS last_session_at
           FROM sessions s
           JOIN tenants t ON t.id = s.tenant_id
           WHERE {planning_sql("s")}
           GROUP BY s.tenant_id, t.name""",
    )


def get_latest_completed_session(tenant_id: str) -> Optional[dict]:
    """The newest session that may drive planning (never a back-test or an
    archived one), or None."""
    from backend.sessions.planning_scope import planning_sql
    return query_one(
        f"""SELECT id AS session_id FROM sessions
           WHERE tenant_id = %s AND {planning_sql()}
           ORDER BY updated_at DESC LIMIT 1""",
        (tenant_id,),
    )


# WHO gets an alert. This read 'admin', 'manager' in all three functions below
# and in freshness_service — and `manager` is not a role this product has ever
# had: VALID_ROLES is {admin, analyst, viewer} (users/roles.py) and the users
# column defaults to 'analyst' (db/migrations.py), which is also what the invite
# dialog proposes. So every alert went to admins only, while /mi-cuenta invited
# ANY role to link their WhatsApp "to receive inventory alerts", walked them
# through the OTP and showed them a green "Verificado". They then received
# nothing, on either channel, and were not even written to activity_logs — so
# the alert bell was empty too, and a person excluded from every digest looked
# exactly like a quiet week.
#
# `viewer` stays out on purpose: it is the read-only role, and a stockout digest
# is a call to action addressed to whoever can act on it.
#
# Two more filters, both of which were missing:
#   * ACTIVE users only. A deactivated or suspended user cannot sign in, and
#     kept receiving the company's stock and money figures by e-mail.
#   * COMPANY-WIDE users only for company-wide digests. The daily alert, the
#     monthly recap and the freshness reminder are company totals — the same
#     totals the screens refuse a warehouse-scoped user
#     (`wscope.require_company_wide`). A scoped user is withheld from them and
#     told so in their activity log (`record_digest_withheld`), rather than sent
#     figures for warehouses they may not see.
_ALERT_ROLES_SQL = "role IN ('admin', 'analyst') AND status = 'active'"
# NULL (and a stored JSON null) = every warehouse; see auth/warehouse_scope.py.
_COMPANY_WIDE_SQL = "(warehouse_scope IS NULL OR warehouse_scope = 'null'::jsonb)"

# The activity-log action written when a company-wide digest is withheld from
# a warehouse-scoped user (rendered by the frontend as enum.activity_<action>).
DIGEST_WITHHELD_ACTION = "company_digest_withheld"


def get_tenant_admin_emails(tenant_id: str) -> list[str]:
    """E-mail addresses for a COMPANY-WIDE digest: active, unscoped admins/analysts."""
    rows = query(
        f"""SELECT email FROM users
           WHERE tenant_id = %s AND {_ALERT_ROLES_SQL} AND {_COMPANY_WIDE_SQL}
           AND email IS NOT NULL""",
        (tenant_id,),
    )
    return [r["email"] for r in rows]


def get_tenant_admin_whatsapps(tenant_id: str) -> list[str]:
    """E.164 numbers of active, unscoped admins/analysts who opted into WhatsApp alerts."""
    rows = query(
        f"""SELECT whatsapp_number FROM users
           WHERE tenant_id = %s AND {_ALERT_ROLES_SQL} AND {_COMPANY_WIDE_SQL}
           AND whatsapp_number IS NOT NULL AND whatsapp_number <> ''""",
        (tenant_id,),
    )
    return [r["whatsapp_number"] for r in rows]


def get_tenant_alert_recipients(tenant_id: str, *, include_scoped: bool = False) -> list[dict]:
    """
    Active admins/analysts with the identity needed to attribute a delivery
    outcome. The email/WhatsApp lists above return bare contact strings, which
    cannot be written to activity_logs (user_id is NOT NULL) — this returns the
    user row.

    Company-wide users only, unless `include_scoped`: pass it ONLY for a digest
    whose content is not warehouse-dimensioned (the supplier lead-time alert,
    whose scorecard every scoped user already reads on screen).
    """
    scope_sql = "" if include_scoped else f" AND {_COMPANY_WIDE_SQL}"
    return [
        dict(r) for r in query(
            f"""SELECT id, email, whatsapp_number FROM users
               WHERE tenant_id = %s AND {_ALERT_ROLES_SQL}{scope_sql}""",
            (tenant_id,),
        )
    ]


def get_scoped_alert_recipients(tenant_id: str) -> list[dict]:
    """Active admins/analysts limited to some warehouses — the people a
    company-wide digest is withheld from."""
    return [
        dict(r) for r in query(
            f"""SELECT id, email, whatsapp_number FROM users
               WHERE tenant_id = %s AND {_ALERT_ROLES_SQL} AND NOT {_COMPANY_WIDE_SQL}""",
            (tenant_id,),
        )
    ]


def record_digest_withheld(tenant_id: str, digest: str) -> int:
    """Tell each warehouse-scoped recipient, in their own activity log, that a
    company-wide digest went out without them and why. Without this row the
    missing e-mail reads as "nothing to report" — the silence this module's
    delivery log exists to rule out. Returns how many users were withheld.
    Never raises."""
    try:
        scoped = get_scoped_alert_recipients(tenant_id)
    except Exception as e:  # pragma: no cover - the lookup must not abort a digest
        log.warning("digest withheld lookup failed tenant=%s: %s", tenant_id, e)
        return 0
    for r in scoped:
        record_notification_delivery(
            tenant_id, r["id"], DIGEST_WITHHELD_ACTION, True,
            context={"digest": digest, "reason": "warehouse_scope"},
        )
    return len(scoped)


def record_notification_delivery(
    tenant_id: str,
    user_id: str,
    action: str,
    delivered: bool,
    context: Optional[dict] = None,
) -> None:
    """
    Write the outcome of one outbound alert to the recipient's activity log.

    Chosen over a log-only warning because the failure mode is invisible by
    construction: when SMTP credentials expire the alerts simply stop, and the
    user reads "no alerts" as "no problems" — server logs are not something
    they can see. activity_logs is already per-user, already queryable from
    /me/activity, and already carries a `status` column, so a failed delivery
    surfaces in a screen the user opens. Successes are recorded too: without
    them the absence of a failed row is ambiguous (nothing wrong vs. loop never
    ran). Never raises — an unwritable audit row must not abort the alert loop.
    """
    from backend.activity.service import log_action
    try:
        log_action(
            tenant_id, user_id, action,
            context=context or {},
            status="success" if delivered else "failed",
        )
    except Exception as e:  # pragma: no cover - audit write must never break alerting
        log.warning("notification activity log failed user=%s action=%s: %s", user_id, action, e)


def _stockout_webhook_pass(tenant_id: str, items: list[dict], *, session_id: str,
                           **inputs) -> Optional[list[dict]]:
    """Emit `stockout.imminent` for every SKU (per warehouse when the tenant has
    several) that newly entered PEDIR_YA since the last daily pass. Never raises:
    a webhook problem must not cost the tenant its alert email.

    Returns the per-warehouse status rows when it had to compute them, so the
    caller can reuse them; None otherwise.
    """
    from backend.inventory import warehouse_service as wh_svc
    from backend.webhooks import service as hooks
    try:
        if not hooks.subscribers(tenant_id, "stockout.imminent"):
            hooks.run_transition(tenant_id, "stockout", "stockout.imminent", {})
            return None
        multi = wh_svc.count_warehouses(tenant_id) >= 2
        rows = (get_inventory_status_by_warehouse(tenant_id, session_id, **inputs)
                if multi else items)
        hooks.stockout_transitions(
            tenant_id, rows, default_warehouse=wh_svc.get_default_warehouse_name(tenant_id))
        return rows if multi else None
    except Exception as e:  # noqa: BLE001
        log.error("inventory_alert: stockout webhooks failed tenant=%s: %s", tenant_id, e,
                  exc_info=True)
        return None


def run_daily_inventory_alerts() -> None:
    """
    Called once per day by the scheduler.
    For each tenant with a completed session, checks for PEDIR_YA SKUs
    and sends an alert email to admin/manager users.
    """
    from backend.notifications.email import send_inventory_alert_email
    from backend.config import settings

    tenants = get_tenants_with_active_sessions()
    log.info("inventory_alert: checking %d tenants", len(tenants))

    from backend.db import session_store
    from backend.sessions import planning_service
    from backend.sessions.planning_service import resolve_active_session

    for tenant in tenants:
        tid = tenant["tenant_id"]
        try:
            # Alert on the same session the app shows: the newest family's
            # active-period session (falls back to latest-completed for
            # family-less tenants — identical to the old behavior for them).
            sid = resolve_active_session(tid)
            if not sid:
                continue

            # Fetch the shared inputs ONCE per tenant: the aggregated status
            # and (for multi-warehouse tenants) the per-warehouse status both
            # need the same forecasts blob (can be MBs), stock rows and
            # learned lead times — before this, each call re-fetched all
            # three itself.
            forecasts = session_store.get_forecasts(tid, sid) or {}
            stock_rows = list_stock(tid)
            learned_lead_times = get_learned_lead_times(tid)
            # The rows, not the totals: the signal needs WHEN each one lands
            # (the inventory position counts only what is due in time).
            incoming_detail = get_incoming_detail(tid)

            # The SAME period the screens use. `resolve_active_session` above
            # deliberately returns the session the app is showing — and this
            # loop then read it as if it were daily, because `period` defaults
            # to "daily" in the signature and nobody passed one.
            #
            # For a weekly tenant that inverts the verdict: a SKU with 4 weeks
            # of cover against a 2-week lead time is OK on screen, and the
            # same numbers read as days are 4 against 14 — PEDIR_YA. The buyer
            # got an 8:00 email calling a SKU critical, opened /inventario, and
            # saw green. Every HTTP entry point passes the period
            # (api/v1/inventory.py:693); the two schedulers were the gap.
            period = planning_service.get_planning(tid).get("period", "daily")

            items = _compute_inventory_status(
                tid, sid,
                forecasts=forecasts, stock_rows=stock_rows,
                learned_lead_times=learned_lead_times,
                incoming_detail=incoming_detail,
                period=period,
            )
            critical = [i for i in items if i["signal"] == "PEDIR_YA"]
            warning  = [i for i in items if i["signal"] == "PEDIR_PRONTO"]

            # `stockout.imminent` webhooks: before the "nothing at risk" early
            # exit below, because a SKU LEAVING PEDIR_YA must be noticed too (it
            # is what lets the next entry count as a new transition). Its
            # per-warehouse rows are reused by the scoped digest, not recomputed.
            webhook_wh_items = _stockout_webhook_pass(
                tid, items,
                forecasts=forecasts, stock_rows=stock_rows,
                learned_lead_times=learned_lead_times,
                incoming_detail=incoming_detail, period=period, session_id=sid,
            )

            # Users limited to some warehouses get the digest of THEIR
            # warehouses (notifications/scoped_digest.py), so the tenant-wide
            # "nothing at risk" verdict must not end the run for them: the
            # aggregate can be fine while one warehouse is out.
            scoped_recipients = get_scoped_alert_recipients(tid)
            company_has_alert = bool(critical or warning)
            if not company_has_alert and not scoped_recipients:
                continue

            # Transfer suggestions (feature 5.4): only meaningful — and only
            # computed — for tenants with 2+ warehouses.
            from backend.inventory import warehouse_service as wh_svc
            transfer_count = 0
            wh_items = webhook_wh_items
            scoped_error: Optional[Exception] = None
            if scoped_recipients and wh_items is None:
                # The exact computation their screens read. A failure here must
                # reach them as a failed row (below) without costing the
                # company digest its send.
                try:
                    wh_items = get_inventory_status_by_warehouse(
                        tid, sid,
                        forecasts=forecasts, stock_rows=stock_rows,
                        learned_lead_times=learned_lead_times,
                        incoming_detail=incoming_detail,
                        period=period,
                    )
                except Exception as e:
                    scoped_error = e
                    log.error("inventory_alert: scoped status failed tenant=%s: %s", tid, e)
            if company_has_alert and wh_svc.count_warehouses(tid) >= 2:
                try:
                    company_wh_items = wh_items if wh_items is not None else \
                        get_inventory_status_by_warehouse(
                            tid, sid,
                            forecasts=forecasts, stock_rows=stock_rows,
                            learned_lead_times=learned_lead_times,
                            incoming_detail=incoming_detail,
                            period=period,          # same reason as above
                        )
                    transfer_count = sum(
                        1 for i in company_wh_items if i.get("recommended_action") == "transfer")
                except Exception as e:
                    log.debug("alert transfer count failed tenant=%s: %s", tid, e)

            app_url = getattr(settings, "frontend_url", "http://localhost:3000")
            inventory_url = f"{app_url}/hoy"

            # Full lists on purpose: the notification layer trims the rendered
            # rows itself, after counting, so the digest reports every SKU at
            # risk instead of the ten it had room to list.
            from backend.notifications import email as email_mod
            # Company totals: active, unscoped recipients only. A warehouse-
            # scoped buyer gets the digest of their own warehouses below.
            recipients = get_tenant_alert_recipients(tid) if company_has_alert else []

            # The same advice the /compras panel shows (backend/advice/), read
            # once per tenant as one of the company-wide recipients. Never
            # raises: without it the digest goes out exactly as before.
            advice = None
            if recipients:
                from backend.advice.digest import advice_for_digest
                advice = advice_for_digest(tid, recipients[0]["id"], app_url, language="es")

            for r in recipients:
                if not r.get("email"):
                    continue
                delivered = send_inventory_alert_email(
                    to=r["email"],
                    critical_items=critical,
                    warning_items=warning,
                    inventory_url=inventory_url,
                    period=period,      # so coverage reads "4 semanas", not "4 días"
                    # This message carries the TENANT's identity to the tenant's
                    # own buyer, so it leaves through the tenant's transport when
                    # it configured one. Without this argument the override is
                    # stored, shown as in effect, and never used — which is the
                    # failure this whole layer exists to prevent.
                    tenant_id=tid,
                    advice=advice,
                )
                if not delivered:
                    log.warning("alert email not delivered to=%s", r["email"])
                record_notification_delivery(
                    tid, r["id"], "inventory_alert_email", delivered,
                    context={
                        "channel": "email",
                        "recipient": r["email"],
                        "critical": len(critical),
                        "warning": len(warning),
                        **({} if delivered else {"reason": email_mod.failure_reason(tid)}),
                    },
                )

            # WhatsApp channel — highest open-rate in LatAm; opt-in per user
            # via users.whatsapp_number. No-op when Twilio isn't configured.
            from backend.notifications import whatsapp as wa_mod
            from backend.notifications.whatsapp import build_inventory_alert_text, send_whatsapp
            text = build_inventory_alert_text(
                critical, warning, inventory_url,
                transfer_count=transfer_count,
                period=period,
                advice=advice,
            )
            for r in recipients:
                number = (r.get("whatsapp_number") or "").strip()
                if not number:
                    continue
                delivered = send_whatsapp(number, text, tenant_id=tid, plan_gated=True)
                if not delivered:
                    log.warning("alert whatsapp not delivered to=%s", number)
                record_notification_delivery(
                    tid, r["id"], "inventory_alert_whatsapp", delivered,
                    context={
                        "channel": "whatsapp",
                        "recipient": number,
                        "critical": len(critical),
                        "warning": len(warning),
                        **({} if delivered else {"reason": wa_mod.failure_reason(tid)}),
                    },
                )

            if scoped_recipients and scoped_error is not None:
                for r in scoped_recipients:
                    record_notification_delivery(
                        tid, r["id"], "inventory_alert_email", False,
                        context={"channel": "email", "recipient": r.get("email"),
                                 "reason": "scoped_digest_failed"},
                    )
            elif scoped_recipients:
                from backend.notifications.scoped_digest import send_scoped_inventory_alerts
                send_scoped_inventory_alerts(
                    tid, scoped_recipients, wh_items or [],
                    inventory_url=inventory_url, period=period,
                )

        except Exception as e:
            log.error("inventory_alert: tenant=%s error=%s", tid, e)
            # A crash BEFORE any send (a corrupt forecasts blob, an unreadable
            # stock table) used to leave this tenant with no email and no row
            # anywhere — and silence is what a normal day looks like, so "the
            # digest broke" was indistinguishable from "nothing is urgent".
            # record_notification_delivery's own docstring makes the argument:
            # without a failed row, absence is ambiguous. Write one per
            # recipient so it shows up in /me/activity, where they can see it.
            try:
                for r in get_tenant_alert_recipients(tid, include_scoped=True) or []:
                    record_notification_delivery(
                        tid, r["id"], "inventory_alert_email", False,
                        context={"channel": "email", "recipient": r.get("email"),
                                 "reason": "digest_failed"},
                    )
            except Exception as inner:  # the recipient lookup itself may be what broke
                log.error("inventory_alert: tenant=%s could not record failure: %s",
                          tid, inner)


def _sum_overstock_value(items: list[dict]) -> float:
    """Total inventory_value of SKUs currently flagged SOBRESTOCK."""
    return sum(
        (i.get("inventory_value") or 0)
        for i in items
        # Shelf overstock only: projected excess is an order still on its way.
        if i.get("signal") == "SOBRESTOCK" and not i.get("excess_from_incoming")
    )


def run_monthly_overstock_snapshot() -> None:
    """
    Called once a month by the scheduler (day 1). For each tenant with a
    completed session, records the current total SOBRESTOCK value so the
    ROI monthly view can compute capital freed month over month.
    """
    tenants = get_tenants_with_active_sessions()
    log.info("overstock_snapshot: checking %d tenants", len(tenants))

    from backend.sessions import planning_service
    from backend.sessions.planning_service import resolve_active_session

    for tenant in tenants:
        tid = tenant["tenant_id"]
        try:
            sid = resolve_active_session(tid)
            if not sid:
                continue

            # Read at the tenant's own planning grain, like every screen does.
            # Without this a weekly session was classified as daily, so the
            # SOBRESTOCK population this snapshot measures was not the one the
            # app calls overstocked — and the monthly difference between two
            # such snapshots is what /impacto headlines as "capital liberado".
            period = planning_service.get_planning(tid).get("period", "daily")
            items = get_inventory_status(tid, sid, period=period)
            overstock_value = _sum_overstock_value(items)

            execute(
                """INSERT INTO inventory_overstock_snapshots
                       (tenant_id, session_id, overstock_value)
                   VALUES (%s, %s, %s)""",
                (tid, sid, overstock_value),
            )
        except Exception as e:
            log.error("overstock_snapshot: tenant=%s error=%s", tid, e)
