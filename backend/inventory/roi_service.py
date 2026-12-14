"""
ROI tracking service for inventory PO generation.

Logs every PO export and provides cumulative ROI metrics so clients
can see the value StockAI has generated for their operation over time.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone

from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.inventory.value_completeness import completeness
from backend.inventory.warehouse_service import DEFAULT_WAREHOUSE as _DEFAULT_WAREHOUSE

log = logging.getLogger(__name__)

# Statuses that mean "the buyer decided to order this line".
_ORDERED = ("approved", "modified")

# Every money/count figure on the ROI screen, the monthly table and the recap
# describes orders that STAND. A cancelled order (`cancelled_at`, see
# po_cancel_service) is one the buyer abandoned: it must not add to the month's
# orders, units, value or "urgent lines ordered". Reopening clears the column,
# so the order counts again with nothing to rebuild. One constant so the queries
# below cannot disagree on what "standing" means.
_STANDING = "cancelled_at IS NULL"
_STANDING_POL = "pol.cancelled_at IS NULL"

# An order's `total_value` sums only the ordered lines that carry a unit cost
# (a NULL cost annuls the product), and a foreign-currency line with no rate
# (`fx_unconverted_lines`) is left out too. Every reader that prints such a sum
# must also say whether it is the whole order or a floor: 40 ordered lines with
# 6 costed used to print those 6 as THE total, on /impacto's hero and on every
# /pedidos row. Counted from the line table at read time, the same way the
# monthly recap does (see get_month_report): no column, no backfill, and it
# cannot drift from the value it qualifies.
_LINES_WITHOUT_COST_SQL = """(SELECT COUNT(*) FROM inventory_po_items poi
           WHERE poi.po_log_id = inventory_po_log.id
             AND poi.status IN ('approved', 'modified')
             AND poi.unit_cost IS NULL)::int AS lines_without_cost"""


def _with_value_completeness(row: dict) -> dict:
    """Add `total_value_complete` to one purchase-order row that carries
    `lines_without_cost` and `fx_unconverted_lines`. The rule is
    value_completeness.is_value_complete, the one every total uses."""
    c = completeness(lines_without_cost=row.get("lines_without_cost"),
                     lines_unconverted=row.get("fx_unconverted_lines"))
    row["lines_without_cost"] = c["lines_without_cost"]
    row["total_value_complete"] = c["complete"]
    return row

# How long a keyless re-export of the very same list is treated as the same
# order (see `find_recent_identical`).
EXPORT_DEDUP_WINDOW_MINUTES = 15


# ── Calendar months in the TENANT's clock ─────────────────────────────────────
#
# "March" for a Costa Rican buyer starts at 06:00 UTC on March 1st. Cutting the
# months at 00:00 UTC moved the last six hours of every month (and the first six
# of the next) into the wrong recap: an order placed at 7 pm on March 31st was
# reported in April, in the e-mail the company's boss reads. All month maths in
# this module goes through these pure helpers, which take the zone explicitly.

def month_bounds_utc(year: int, month: int, tz) -> tuple[datetime, datetime]:
    """[start, end) of local calendar month (year, month), as UTC instants."""
    nxt_y, nxt_m = (year + 1, 1) if month == 12 else (year, month + 1)
    start = datetime(year, month, 1, tzinfo=tz).astimezone(timezone.utc)
    end = datetime(nxt_y, nxt_m, 1, tzinfo=tz).astimezone(timezone.utc)
    return start, end


def local_month_key(moment: datetime, tz) -> str:
    """'YYYY-MM' of the local calendar month `moment` falls in."""
    local = moment.astimezone(tz)
    return f"{local.year}-{local.month:02d}"


def current_month_start_utc(now: datetime, tz) -> datetime:
    """UTC instant at which the local month containing `now` began."""
    local = now.astimezone(tz)
    return month_bounds_utc(local.year, local.month, tz)[0]


def recent_month_keys(now: datetime, tz, months: int) -> list[str]:
    """The last `months` local calendar months, oldest first, ending with the
    month `now` falls in."""
    local = now.astimezone(tz)
    y, m = local.year, local.month
    keys: list[str] = []
    for _ in range(months):
        keys.append(f"{y}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    keys.reverse()
    return keys


def _tenant_tz(tenant_id: str):
    """The tenant's tzinfo (never raises — falls back to the default zone)."""
    from backend.api.v1.timezone import zoneinfo_of
    return zoneinfo_of(tenant_id)

# SQLSTATE for unique_violation — the losing side of a po_number race.
_UNIQUE_VIOLATION = "23505"


def format_po_number(po_number: int | None, fallback: str) -> str:
    """Human-readable order reference (OC-000123); raw id when unnumbered."""
    return f"OC-{int(po_number):06d}" if po_number else fallback


def _ordered_qty(item: dict) -> float:
    """
    Units actually ordered for a line. When the buyer kept/modified the line we
    use final_qty; we fall back to recommended_qty for legacy callers
    that don't send a final quantity.
    """
    if item.get("final_qty") is not None:
        return float(item.get("final_qty") or 0)
    return float(item.get("recommended_qty") or 0)


def _normalize_decisions(items: list[dict]) -> list[dict]:
    """
    Normalize each buyer decision's status and forbid 0-unit orders.

    A line marked approved/modified but with an ordered quantity <= 0 is not a
    real order (it would create a purchase-order line for 0 units), so it is
    downgraded to 'rejected'. This is the single guard every PO path passes
    through, including the direct API.
    """
    norm: list[dict] = []
    for i in items:
        status = (i.get("status") or "approved").lower()
        if status not in ("approved", "modified", "rejected"):
            status = "approved"
        if status in _ORDERED and _ordered_qty(i) <= 0:
            status = "rejected"
        norm.append({**i, "status": status})
    return norm


def ordered_lines(items: list[dict]) -> list[tuple[dict, float]]:
    """(line, units) for the lines that will be part of the order, read by the
    same rules that write it."""
    return [(i, _ordered_qty(i)) for i in _normalize_decisions(items) if i["status"] in _ORDERED]


def _insert_lines(
    tenant_id: str, header: dict, items: list[dict],
    destination_warehouse: str | None, conn,
) -> None:
    """Every line of a PO, on the caller's transaction.

    Lines without their own warehouse inherit the PO's destination (feature
    5.4); the default warehouse keeps the pre-5.4 behaviour when neither is
    given. `signal` and the decision counters are written for every line,
    including rejected ones, so adoption stays auditable per SKU.
    """
    po_log_id = header["id"]
    for i in items:
        execute(
            """INSERT INTO inventory_po_items
                   (po_log_id, tenant_id, sku, display_name, supplier,
                    supplier_id, signal, recommended_qty, final_qty,
                    unit_cost, status, warehouse,
                    currency, fx_base_currency, fx_rate, fx_rate_date,
                    fx_rate_id, value_base)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s, %s, %s)""",
            (po_log_id, tenant_id, str(i.get("sku") or ""),
             i.get("display_name"), i.get("supplier"),
             i.get("supplier_id"), i.get("signal"),
             float(i.get("recommended_qty") or 0),
             _ordered_qty(i) if i.get("status", "approved") in _ORDERED else 0.0,
             (float(i["unit_cost"]) if i.get("unit_cost") is not None else None),
             i.get("status", "approved"),
             i.get("warehouse") or destination_warehouse or _DEFAULT_WAREHOUSE,
             # Multi-currency (backend/fx): all NULL for a tenant-currency line,
             # which is every line written before the feature existed.
             i.get("currency"), i.get("fx_base_currency"), i.get("fx_rate"),
             i.get("fx_rate_date"), i.get("fx_rate_id"), i.get("value_base")),
            conn=conn,
        )


# Longest idempotency key accepted. A UUID is 36 characters; the bound only
# stops a client from storing an arbitrary blob in an indexed column.
MAX_IDEMPOTENCY_KEY_LEN = 128


def validate_idempotency_key(key: str | None) -> str | None:
    """Normalize a client-supplied idempotency key (None/blank = no key).

    Refused rather than truncated when too long or not printable ASCII: a key
    silently shortened could collide with a different submission's key and
    answer it with the wrong order.
    """
    if key is None:
        return None
    key = key.strip()
    if not key:
        return None
    if len(key) > MAX_IDEMPOTENCY_KEY_LEN or not all(33 <= ord(c) < 127 for c in key):
        raise AppError(
            "po_idempotency_key_invalid",
            f"Idempotency-Key must be 1-{MAX_IDEMPOTENCY_KEY_LEN} printable ASCII characters",
            status_code=422,
            params={"max": MAX_IDEMPOTENCY_KEY_LEN},
        )
    return key


def po_fingerprint(payload: dict) -> str:
    """Stable hash of WHAT was ordered, stored next to the idempotency key.

    Same key + same fingerprint = a replay of the same submission. Same key +
    a different fingerprint = a client bug (a key reused for another order),
    which is refused: answering it with the first order would tell the buyer
    their second order exists when it does not.
    """
    blob = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def find_by_idempotency_key(tenant_id: str, key: str) -> dict | None:
    row = query_one(
        "SELECT * FROM inventory_po_log WHERE tenant_id = %s AND idempotency_key = %s",
        (tenant_id, key),
    )
    return dict(row) if row else None


def find_recent_identical(tenant_id: str, fingerprint: str) -> dict | None:
    """A standing, untouched order with exactly this content, written moments ago.

    This is what makes pressing "Export" again NOT write a second order. The
    export carries no Idempotency-Key (the legacy download has no body, and a
    second click is a new request as far as the browser can tell), so the only
    honest sameness test is the CONTENT: same session, same destination, same
    lines and quantities. Before this, three clicks wrote OC-000010, 11 and 12
    for the same list, tripling the month's orders, units and money, and each
    one counted as stock on its way (stability 2.2, "still live").

    Reused only while the order is still exactly as it was generated: not sent,
    not received, not paid, not cancelled. Once the buyer has acted on it, an
    identical list is a deliberate re-order and gets its own number. The window
    is short for the same reason: tomorrow's identical list is tomorrow's order.
    """
    row = query_one(
        """SELECT * FROM inventory_po_log
            WHERE tenant_id = %s AND idempotency_fingerprint = %s
              AND idempotency_key IS NULL
              AND cancelled_at IS NULL AND sent_at IS NULL AND paid_at IS NULL
              AND reception_status = 'pending'
              AND generated_at >= NOW() - (%s || ' minutes')::interval
            ORDER BY generated_at DESC
            LIMIT 1""",
        (tenant_id, fingerprint, str(EXPORT_DEDUP_WINDOW_MINUTES)),
    )
    return dict(row) if row else None


def _replay_or_conflict(existing: dict, fingerprint: str | None) -> dict:
    """The first order written under this key, marked as a replay — or a 409
    when the key arrives with a different order behind it."""
    if fingerprint is not None and existing.get("idempotency_fingerprint") not in (None, fingerprint):
        raise AppError(
            "po_idempotency_key_reused",
            "This idempotency key was already used for a different purchase order",
            status_code=409,
            params={"po_number": format_po_number(existing.get("po_number"),
                                                  str(existing.get("id") or ""))},
        )
    return {**existing, "replayed": True}


def _write_po_atomically(
    insert_header, tenant_id: str, items: list[dict],
    destination_warehouse: str | None,
    idempotency_key: str | None = None,
    fingerprint: str | None = None,
) -> dict:
    """Write a purchase order's header and its lines as ONE unit.

    Before this, the header was an auto-committing INSERT followed by N
    auto-committing line INSERTs, each wrapped in `except: log.warning(...)`.
    A line that failed to write vanished from the supplier's fill rate, from
    `purchased_value` and from the PDF the supplier receives, while the header
    kept its full `sku_count` and `total_value`: the order said twelve lines and
    the database held eleven, with nothing on screen and nothing in the response
    (stability 11.33).

    Failing the whole generation instead would lose the buyer's cart, which is
    why the swallow was there. Inside a transaction neither happens — the header
    rolls back with its lines and the API returns the error, while the cart is
    still in the browser to retry.

    `po_number` is MAX+1 inside the INSERT, so two orders in the same instant
    can collide on the unique index. That is not a failure of this order: the
    losing side retries on a clean transaction (the poisoned one is already
    rolled back and nothing it wrote survived).

    `idempotency_key` (optional) makes a replay return the FIRST order instead
    of writing a second one. The read before the write is only the fast path;
    the guarantee is the partial unique index on (tenant_id, idempotency_key):
    two identical submissions racing both pass the read, and the loser's INSERT
    blocks on the index until the winner commits, then fails with a unique
    violation — which is resolved here by returning the winner's order. The
    loser's transaction rolled back whole, so none of its lines survive.
    """
    if idempotency_key:
        existing = find_by_idempotency_key(tenant_id, idempotency_key)
        if existing:
            return _replay_or_conflict(existing, fingerprint)

    for attempt in (1, 2):
        try:
            with transaction() as conn:
                header = insert_header(conn)
                if header is None:                      # pragma: no cover
                    raise RuntimeError("purchase order header was not returned")
                _insert_lines(tenant_id, header, items, destination_warehouse, conn)
                return dict(header)
        except Exception as exc:
            if getattr(exc, "pgcode", "") != _UNIQUE_VIOLATION:
                raise
            if idempotency_key:
                existing = find_by_idempotency_key(tenant_id, idempotency_key)
                if existing:
                    return _replay_or_conflict(existing, fingerprint)
            if attempt == 2:
                raise
            log.info("po_number race on tenant=%s — retrying once", tenant_id)
    raise RuntimeError("unreachable")                    # pragma: no cover


def log_po_generation(
    tenant_id: str, session_id: str, items: list[dict],
    destination_warehouse: str | None = None,
    decisions_recorded: bool = True,
    idempotency_key: str | None = None,
    cost_center_id: str | None = None,
    chain_escalate: bool = False,
    source: str | None = None,
) -> dict:
    """
    Called every time a user exports a PO.
    Records the buyer's actual decisions per line for ROI / adoption tracking.

    items: list of decision dicts. Each may carry:
        sku, display_name, supplier, signal,
        recommended_qty (what StockAI suggested),
        final_qty        (what the buyer kept),
        unit_cost,
        status ∈ approved | modified | rejected.

    `decisions_recorded=False` is the legacy server-side CSV export: the caller
    sent no per-line decisions, so the endpoint re-derived every actionable line
    and this function's normalizer defaults them all to 'approved'.

    The ORDER is still real and is still recorded — the buyer downloaded a file
    and will act on it. What is NOT real is the adoption reading, so the four
    decision counters stay at 0 for these rows, exactly as `create_manual_po`
    already does for orders written from scratch.

    Without this, a tenant working from /inventario saw 100% adoption, in green,
    permanently: every actionable line was logged as approved because nobody had
    said otherwise, and 'rejected' was unreachable by construction. A download is
    evidence the buyer took the list away, not evidence they agreed with every
    line on it — and the difference is the whole meaning of the metric.

    `idempotency_key`: see `_write_po_atomically`. A replay comes back with
    `replayed: True` and writes nothing.

    `source` overrides the stored origin of the order. Only the purchasing
    autopilot passes it ('autopilot', see po_autopilot_service): the order is
    written by this same function, and /pedidos tells it apart by the value.
    """
    # Normalize status + forbid 0-unit orders (see _normalize_decisions).
    norm = _normalize_decisions(items)
    fingerprint = po_fingerprint({
        "kind": "forecast", "session_id": session_id,
        "destination_warehouse": destination_warehouse,
        "decisions_recorded": decisions_recorded,
        "lines": [{**{k: i.get(k) for k in ("sku", "supplier", "supplier_id", "status",
                                             "final_qty", "recommended_qty", "unit_cost",
                                             "warehouse")},
                   # Only when set: an order with no currency hashes exactly as
                   # it did before multi-currency, so a replay across the
                   # upgrade is still a replay.
                   **({"currency": i["currency"]} if i.get("currency") else {})}
                  for i in norm],
        # Only when set, so the fingerprint of every order without a center is
        # what it always was; the same cart for another center is another order.
        **({"cost_center_id": cost_center_id} if cost_center_id else {}),
        # Same rule: only when set, so every other order hashes as before.
        **({"source": source} if source else {}),
    })

    # No key: fall back to the content. A keyed submission keeps its own,
    # stricter contract (`_write_po_atomically`).
    if not idempotency_key:
        recent = find_recent_identical(tenant_id, fingerprint)
        if recent:
            return {**recent, "replayed": True}

    ordered = [i for i in norm if i["status"] in _ORDERED]

    if decisions_recorded:
        suggested_count = len(norm)
        approved_count  = len(ordered)
        modified_count  = sum(1 for i in norm if i["status"] == "modified")
        rejected_count  = sum(1 for i in norm if i["status"] == "rejected")
    else:
        suggested_count = approved_count = modified_count = rejected_count = 0

    # Header aggregates describe the *order* (approved/modified lines only).
    # NOT `approved_count`, which is a DECISION counter and is deliberately 0
    # when no decisions were recorded — the order still has as many lines as it
    # has, and /pedidos reads this to show the buyer their own order.
    sku_count         = len(ordered)
    total_units       = sum(_ordered_qty(i) for i in ordered)
    skus_order_now     = sum(1 for i in ordered if i.get("signal") == "PEDIR_YA")
    skus_order_soon = sum(1 for i in ordered if i.get("signal") == "PEDIR_PRONTO")

    # total_value: sum of (units ordered × unit_cost) where cost is available.
    value_parts: list[float] = []
    for i in ordered:
        cost = i.get("unit_cost")
        if cost is not None:
            value_parts.append(_ordered_qty(i) * float(cost))
    total_value: float | None = sum(value_parts) if value_parts else None

    # Multi-currency: lines priced in a currency other than the tenant's are
    # converted at the rate in force today and the rate is recorded on each line.
    # `total_value` is then the order's value in the tenant's own currency over
    # the lines that could be valued (the same "only lines that carry a price"
    # rule as above); `fx_unconverted_lines` says how many costed foreign lines
    # had no rate. With no foreign line this changes nothing, byte for byte.
    from backend.fx import service as fx_service
    fx = fx_service.price_lines(tenant_id, norm,
                                ordered=[i["status"] in _ORDERED for i in norm])
    if fx["foreign"]:
        total_value = float(fx["total"]) if fx["total"] is not None else None

    def _insert(conn=None) -> dict | None:
        # po_number is computed inside the INSERT so number and row commit
        # atomically. Volume is human-driven, so MAX+1 contention is rare;
        # the unique index catches the race and we retry once.
        return query_one(
            """INSERT INTO inventory_po_log
                   (tenant_id, session_id, source, sku_count, total_units, total_value,
                    skus_order_now, skus_order_soon,
                    suggested_count, approved_count, modified_count, rejected_count,
                    destination_warehouse, idempotency_key, idempotency_fingerprint,
                    fx_unconverted_lines, po_number, cost_center_id, chain_escalate)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       (SELECT COALESCE(MAX(po_number), 0) + 1
                          FROM inventory_po_log WHERE tenant_id = %s), %s, %s)
               RETURNING *""",
            (tenant_id, session_id,
             # 'forecast' is the column default and means "the buyer decided
             # line by line". 'export' says the rows came from a download with
             # no decisions attached, so a later reader can tell why this order
             # contributes nothing to adoption.
             source or ("forecast" if decisions_recorded else "export"),
             sku_count, total_units, total_value,
             skus_order_now, skus_order_soon,
             suggested_count, approved_count, modified_count, rejected_count,
             destination_warehouse, idempotency_key, fingerprint,
             fx["unconverted"], tenant_id,
             cost_center_id, bool(chain_escalate)),
            conn=conn,
        )

    # Header and lines commit together or not at all — see _write_po_atomically.
    # The old fallback return (a dict built from the locals, for when the INSERT
    # came back empty) is gone with it: a header that was not written is not an
    # order, and handing one back is what let the caller log a PO that does not
    # exist.
    record = _write_po_atomically(_insert, tenant_id, norm, destination_warehouse,
                                  idempotency_key=idempotency_key, fingerprint=fingerprint)
    # After the write, on purpose: the check can say something about the order,
    # never stop it.
    if not record.get("replayed"):
        record["warnings"] = po_rule_warnings(tenant_id, ordered)
    return record


_QTY_TOLERANCE = 1e-6


def po_rule_warnings(tenant_id: str, ordered: list[dict]) -> list[dict]:
    """Non-blocking notes on ordered lines that break their SKU's purchase rules.

    The buyer may edit a quantity freely (that is what `modified` is for), and
    the order is theirs to place: this only says, per line, when the final
    quantity is under the SKU's minimum (`below_moq`) or is not a whole number
    of the supplier's boxes (`not_case_multiple`) — the same MOQ and box the
    panel rounded with (`optimizer_service.resolve_planning_inputs`, one
    resolution path), so the warning and the recommendation cannot disagree.

    A SKU with no stock row has no rules to break. If the rules cannot be read
    the order stands and the failure goes to the log — a missing warning must
    not look like a clean order, so it is logged, never swallowed quietly.
    """
    skus = sorted({str(i["sku"]) for i in ordered if i.get("sku")})
    if not skus:
        return []
    try:
        from backend.inventory.optimizer_service import resolve_planning_inputs
        rows = query("SELECT * FROM inventory_stock WHERE tenant_id = %s AND sku = ANY(%s)",
                     (tenant_id, skus))
        rules = resolve_planning_inputs(tenant_id, rows, learned_lead_times={})
    except Exception:
        log.warning("PO purchase-rule check failed tenant=%s", tenant_id, exc_info=True)
        return []

    out: list[dict] = []
    for item in ordered:
        rule = rules.get(str(item.get("sku")))
        qty = _ordered_qty(item)
        if not rule or qty <= 0:
            continue
        base = {"sku": item.get("sku"), "qty": qty}
        moq = float(rule.get("moq") or 0)
        case_pack = float(rule.get("case_pack") or 0)
        if moq > 0 and qty < moq - _QTY_TOLERANCE:
            out.append({**base, "code": "below_moq", "moq": moq})
        if case_pack > 0 and abs(qty / case_pack - round(qty / case_pack)) > _QTY_TOLERANCE:
            out.append({**base, "code": "not_case_multiple", "case_pack": case_pack})
    return out


def create_manual_po(
    tenant_id: str, supplier: dict, lines: list[dict],
    destination_warehouse: str | None = None,
    idempotency_key: str | None = None,
    external_ref: str | None = None,
) -> dict:
    """
    A purchase order the buyer wrote from scratch — no forecast session behind
    it. `external_ref` is the number another system gave it (an imported
    file's order column), kept so the buyer recognises it. Rows carry session_id NULL and source='manual'; adoption counters stay
    at 0 so manual orders never inflate the recommendation-adoption metrics.

    lines: [{sku, qty, unit_cost?, display_name?}], every qty > 0 (validated
    at the API layer).
    """
    total_units = sum(float(l["qty"]) for l in lines)
    value_parts = [
        float(l["qty"]) * float(l["unit_cost"])
        for l in lines if l.get("unit_cost") is not None
    ]
    total_value: float | None = sum(value_parts) if value_parts else None
    fingerprint = po_fingerprint({
        "kind": "manual", "supplier_id": supplier["id"],
        "destination_warehouse": destination_warehouse,
        "lines": [{**{k: l.get(k) for k in ("sku", "qty", "unit_cost")},
                   **({"currency": l["currency"]} if l.get("currency") else {})}
                  for l in lines],
    }) if idempotency_key else None

    # A line typed without a name takes the catalogue's: the order, its PDF and
    # the supplier's portal named the product by its code alone ("SKU-006").
    unnamed = sorted({str(l["sku"]) for l in lines if not (l.get("display_name") or "").strip()})
    names = {r["sku"]: r["display_name"] for r in query(
        """SELECT DISTINCT ON (sku) sku, display_name FROM inventory_stock
            WHERE tenant_id = %s AND sku = ANY(%s) AND COALESCE(display_name, '') <> ''
            ORDER BY sku, updated_at DESC NULLS LAST""",
        (tenant_id, unnamed))} if unnamed else {}

    items = [{
        "sku":             str(l["sku"]),
        "display_name":    (l.get("display_name") or "").strip() or names.get(str(l["sku"])),
        "supplier":        supplier["name"],
        "supplier_id":     supplier["id"],
        "signal":          None,
        "recommended_qty": 0,
        "final_qty":       float(l["qty"]),
        "unit_cost":       l.get("unit_cost"),
        "status":          "approved",
        "currency":        l.get("currency"),
    } for l in lines]
    # Multi-currency, as in `log_po_generation`.
    from backend.fx import service as fx_service
    fx = fx_service.price_lines(tenant_id, items)
    if fx["foreign"]:
        total_value = float(fx["total"]) if fx["total"] is not None else None

    def _insert(conn=None) -> dict | None:
        return query_one(
            """INSERT INTO inventory_po_log
                   (tenant_id, session_id, source, sku_count, total_units,
                    total_value, destination_warehouse, idempotency_key,
                    idempotency_fingerprint, fx_unconverted_lines, external_ref, po_number)
               VALUES (%s, NULL, 'manual', %s, %s, %s, %s, %s, %s, %s, %s,
                       (SELECT COALESCE(MAX(po_number), 0) + 1
                          FROM inventory_po_log WHERE tenant_id = %s))
               RETURNING *""",
            (tenant_id, len(lines), total_units, total_value,
             destination_warehouse, idempotency_key, fingerprint,
             fx["unconverted"], ((external_ref or "").strip()[:80] or None), tenant_id),
            conn=conn,
        )

    # A manual order is typed line by line, so a line lost on the way to the
    # database is a line the buyer wrote and nobody will ever see again. Same
    # transaction as the forecast path.
    return _write_po_atomically(_insert, tenant_id, items, destination_warehouse,
                                idempotency_key=idempotency_key, fingerprint=fingerprint)


def get_roi_summary(tenant_id: str) -> dict:
    """
    Returns accumulated ROI metrics across all time for a given tenant.
    """
    # `active_days` counts the days the buyer actually DID something, which is
    # what the screen's "days active" figure claims. It used to be the span
    # between the first and last order, so a tenant who ordered once and came
    # back a year later read "365 days active" after using StockAI on two days. A
    # distinct-day count cannot overstate: it is bounded by the days they showed
    # up.
    #
    # This rationale lives OUT here rather than inside the SQL: the guard in
    # test_no_spanish_in_backend_logic scans string literals, and quoting the
    # screen's own Spanish label inside the query tripped it — correctly, since
    # it cannot tell a comment from copy once both are inside the same string.
    tz = _tenant_tz(tenant_id)
    agg = query_one(
        """SELECT
               COUNT(*)::int                    AS total_pos_generated,
               COALESCE(SUM(skus_order_now), 0)::int  AS urgent_lines_ordered,
               COALESCE(SUM(total_units), 0)    AS total_units_ordered,
               SUM(total_value)                 AS ordered_value,
               COALESCE(SUM(fx_unconverted_lines), 0)::int AS fx_unconverted_lines,
               COALESCE(SUM(suggested_count), 0)::int AS total_suggested,
               COALESCE(SUM(approved_count), 0)::int  AS total_approved,
               COALESCE(SUM(rejected_count), 0)::int  AS total_rejected,
               MIN(generated_at)                AS first_po_at,
               MAX(generated_at)                AS last_po_at,
               COUNT(DISTINCT (generated_at AT TIME ZONE %s)::date)::int AS active_days
           FROM inventory_po_log
           WHERE tenant_id = %s AND """ + _STANDING,
        (str(tz), tenant_id),
    )

    # How much of the ordered volume `ordered_value` covers (see
    # _LINES_WITHOUT_COST_SQL). The hero printed the costed part as the total.
    coverage = query_one(
        """SELECT COUNT(*)::int              AS n_lines,
                  COUNT(poi.unit_cost)::int  AS n_lines_costed
           FROM inventory_po_items poi
           JOIN inventory_po_log pol ON pol.id = poi.po_log_id
           WHERE poi.tenant_id = %s
             AND poi.status IN ('approved', 'modified')
             AND """ + _STANDING_POL,
        (tenant_id,),
    ) or {}
    n_lines = int(coverage.get("n_lines") or 0)
    value_cov = completeness(
        lines_without_cost=n_lines - int(coverage.get("n_lines_costed") or 0),
        lines_unconverted=(agg.get("fx_unconverted_lines") if agg else 0),
        ordered_lines=n_lines,
    )

    now = datetime.now(tz=timezone.utc)

    # Month boundaries in the TENANT's clock (see month_bounds_utc).
    local_now = now.astimezone(tz)
    this_month_start = current_month_start_utc(now, tz)
    prev_y, prev_m = ((local_now.year - 1, 12) if local_now.month == 1
                      else (local_now.year, local_now.month - 1))
    last_month_start = month_bounds_utc(prev_y, prev_m, tz)[0]

    this_month_count_row = query_one(
        "SELECT COUNT(*)::int AS cnt FROM inventory_po_log "
        "WHERE tenant_id = %s AND " + _STANDING + " AND generated_at >= %s",
        (tenant_id, this_month_start),
    )
    last_month_count_row = query_one(
        """SELECT COUNT(*)::int AS cnt FROM inventory_po_log
           WHERE tenant_id = %s AND """ + _STANDING + """
             AND generated_at >= %s AND generated_at < %s""",
        (tenant_id, last_month_start, this_month_start),
    )

    first_po_at = agg.get("first_po_at") if agg else None
    last_po_at  = agg.get("last_po_at")  if agg else None

    # Counted in SQL as distinct calendar days with a generated order — see the
    # comment on the aggregate. Deliberately NOT the first-to-last span: that
    # number grows while the buyer is away, which is the opposite of what a
    # figure called "days active" is read to mean.
    # Counted in SQL as distinct calendar days with a generated order — see the
    # comment on the aggregate. Deliberately NOT the first-to-last span: that
    # number grows while the buyer is away, which is the opposite of what a
    # figure called "days active" is read to mean.
    active_days = int(agg.get("active_days") or 0) if agg else 0

    total_suggested = int(agg.get("total_suggested") or 0) if agg else 0
    total_approved  = int(agg.get("total_approved")  or 0) if agg else 0
    total_rejected  = int(agg.get("total_rejected")  or 0) if agg else 0
    # Adoption rate: of the recommendations the buyer actually acted on, what
    # share did they keep/order? Only defined once we have decision data — older
    # rows (pre-decision-tracking) contribute 0 to both sides and don't distort it.
    adoption_rate = (total_approved / total_suggested) if total_suggested > 0 else None

    return {
        "total_pos_generated":      int(agg.get("total_pos_generated") or 0) if agg else 0,
        # Order LINES flagged "order now" that the buyer ordered — a count of
        # what they did, not of stockouts avoided (never observable).
        "urgent_lines_ordered":     int(agg.get("urgent_lines_ordered") or 0) if agg else 0,
        "total_units_ordered":      float(agg.get("total_units_ordered") or 0) if agg else 0.0,
        # Units x unit cost of what was ordered. None (never 0) when no order
        # carried a cost: "unknown" must not read as "nothing was ordered".
        "ordered_value":            (float(agg["ordered_value"])
                                      if agg and agg.get("ordered_value") is not None else None),
        # False when some ordered line was left out of `ordered_value` (no unit
        # cost, or a foreign currency with no rate): the figure is then a floor
        # and the screen prints "≥". Same rule as the monthly recap's
        # `managed_purchase_value_complete`.
        "ordered_value_complete":   value_cov["complete"],
        "ordered_lines_without_cost": value_cov["lines_without_cost"],
        "ordered_lines_unconverted":  value_cov["lines_unconverted"],
        "total_suggested":          total_suggested,
        "total_approved":           total_approved,
        "total_rejected":           total_rejected,
        "adoption_rate":            adoption_rate,
        "first_po_at":              first_po_at.isoformat() if isinstance(first_po_at, datetime) else (str(first_po_at) if first_po_at else None),
        "last_po_at":               last_po_at.isoformat()  if isinstance(last_po_at,  datetime) else (str(last_po_at)  if last_po_at  else None),
        "active_days":              active_days,
        "pos_this_month":           int(this_month_count_row.get("cnt") or 0) if this_month_count_row else 0,
        "pos_last_month":           int(last_month_count_row.get("cnt") or 0) if last_month_count_row else 0,
    }


def get_po_history(tenant_id: str, limit: int = 20) -> list[dict]:
    """Returns recent PO generation events for the history panel."""
    rows = query(
        # `sent_at` rides along so the history can show whether an order was
        # ever sent — and so the screen can offer to undo that send, which it
        # cannot decide without knowing.
        """SELECT id, session_id, source, generated_at, sku_count, total_units,
                  total_value, skus_order_now, skus_order_soon,
                  reception_status, received_at, po_number, sent_at,
                  paid_at, cancelled_at, cancel_reason, balance_closed_at,
                  destination_warehouse, approval_status, approved_amount,
                  fx_unconverted_lines, external_ref,
                  """ + _LINES_WITHOUT_COST_SQL + """
           FROM inventory_po_log
           WHERE tenant_id = %s
           ORDER BY generated_at DESC
           LIMIT %s""",
        (tenant_id, limit),
    )
    result = []
    for row in rows:
        r = dict(row)
        # Serialize datetimes to ISO strings for JSON
        for k in ("generated_at", "received_at", "paid_at", "cancelled_at", "balance_closed_at"):
            if isinstance(r.get(k), datetime):
                r[k] = r[k].isoformat()
        result.append(_with_value_completeness(r))
    return result


PO_FILTERS = ("all", "unpaid", "paid", "cancelled")

# Mirrors `reception_service.RECEIVABLE_STATES` and the frontend's
# `OPEN_RECEPTION_STATUSES`: an order that has not (fully) arrived.
_OPEN_RECEPTION = ("pending", "partial", "not_received")


def get_po_history_page(
    tenant_id: str, limit: int = 50, offset: int = 0,
    status: str = "all", q: Optional[str] = None,
) -> dict:
    """One page of the PO history, filtered and counted on the server.

    `get_po_history` returns the newest N and the screen filtered those N in
    the browser, so a tenant with more orders than N could not reach the rest
    and a filter ("unpaid") silently searched only what happened to be loaded.
    `total` counts the filtered set; `awaiting_reception` counts the whole
    tenant, because the header badge answers a different question than the
    table's filter and must not change with it.
    """
    clauses = ["tenant_id = %s"]
    params: list = [tenant_id]
    if status == "unpaid":
        clauses.append("sent_at IS NOT NULL AND paid_at IS NULL AND cancelled_at IS NULL")
    elif status == "paid":
        clauses.append("paid_at IS NOT NULL")
    elif status == "cancelled":
        clauses.append("cancelled_at IS NOT NULL")
    if q and q.strip():
        # The ERP's own number finds the order too: it is the one the buyer knows.
        clauses.append("(CAST(po_number AS TEXT) ILIKE %s OR id ILIKE %s OR external_ref ILIKE %s)")
        like = f"%{q.strip()}%"
        params += [like, like, like]
    where = " AND ".join(clauses)

    rows = query(
        f"""SELECT id, session_id, source, generated_at, sku_count, total_units,
                   total_value, skus_order_now, skus_order_soon,
                   reception_status, received_at, po_number, sent_at,
                   paid_at, cancelled_at, cancel_reason,
                   destination_warehouse, approval_status, approved_amount,
                   fx_unconverted_lines, external_ref,
                   {_LINES_WITHOUT_COST_SQL}
              FROM inventory_po_log
             WHERE {where}
             ORDER BY generated_at DESC, id DESC
             LIMIT %s OFFSET %s""",
        (*params, limit, offset),
    )
    total = query_one(f"SELECT COUNT(*) AS n FROM inventory_po_log WHERE {where}", tuple(params))
    awaiting = query_one(
        """SELECT COUNT(*) AS n FROM inventory_po_log
            WHERE tenant_id = %s AND cancelled_at IS NULL
              AND COALESCE(reception_status, 'pending') IN %s""",
        (tenant_id, _OPEN_RECEPTION),
    )
    items = []
    for row in rows:
        r = dict(row)
        for k in ("generated_at", "received_at", "paid_at", "cancelled_at"):
            if isinstance(r.get(k), datetime):
                r[k] = r[k].isoformat()
        items.append(_with_value_completeness(r))
    return {
        "items": items,
        "total": int(total["n"]) if total else 0,
        "limit": limit, "offset": offset,
        "awaiting_reception": int(awaiting["n"]) if awaiting else 0,
    }


def _next_month_key(key: str) -> str:
    """'2026-06' -> '2026-07'."""
    y, m = (int(p) for p in key.split("-"))
    return f"{y + 1}-01" if m == 12 else f"{y}-{m + 1:02d}"


# Why `capital_freed` is None, for the UI to say the right sentence.
#   measured     a drop was measured; the amount is in `capital_freed`
#   not_measured one of the two monthly snapshots does not exist
#   grew         both snapshots exist and overstock went UP
CAPITAL_MEASURED = "measured"
CAPITAL_NOT_MEASURED = "not_measured"
CAPITAL_GREW = "grew"


def _capital_freed_during(
    key: str, snap_by_month: dict[str, float],
) -> tuple[float | None, str]:
    """
    Overstock reduction during calendar month `key`, and WHY it is what it is.

    Derived strictly from two measured snapshots: the one opening the month and
    the one opening the next month. No modelling, no assumptions — a difference
    of two measurements.

    The status is the whole point of the second return value. This used to
    answer `None` to two completely different questions — "we never took one of
    the measurements" and "we took both and your overstock GREW" — and the UI,
    having only the None, printed *"Necesitamos dos mediciones mensuales
    seguidas"* for both. A tenant whose dead stock had just grown was told we
    lacked data. The column was structurally incapable of reporting anything but
    good news, which is exactly the shape of a vanity metric.

    An increase still does not go in `capital_freed`: that field is a reduction,
    and a negative reduction is a different quantity wearing its name.
    """
    nxt = _next_month_key(key)
    if key not in snap_by_month or nxt not in snap_by_month:
        return None, CAPITAL_NOT_MEASURED
    delta = snap_by_month[key] - snap_by_month[nxt]
    if delta > 0:
        return round(delta, 2), CAPITAL_MEASURED
    return None, CAPITAL_GREW


def get_monthly_summary(tenant_id: str, months: int = 6) -> list[dict]:
    """
    Last `months` calendar months (most recent first): orders generated,
    stockout risks acted on, managed value, adoption rate, and overstock
    capital freed.

    Capital-freed attribution: snapshots are taken on day 1 of each month, so
    the snapshot stamped month M measures the overstock *at the start* of M.
    The reduction that happened *during* M is therefore
    snapshot(M) - snapshot(M+1) — not snapshot(M-1) - snapshot(M). Every other
    figure in a row describes activity during M, so the capital figure has to
    describe the same window or the row mixes two different months.
    Stays None until two consecutive snapshots exist, and when overstock grew.
    """
    now = datetime.now(tz=timezone.utc)
    tz = _tenant_tz(tenant_id)
    month_keys = recent_month_keys(now, tz, months)          # oldest first
    first_y, first_m = (int(p) for p in month_keys[0].split("-"))
    window_start = month_bounds_utc(first_y, first_m, tz)[0]

    po_rows = query(
        """SELECT date_trunc('month', generated_at AT TIME ZONE %s) AS month,
                  COUNT(*)::int                          AS pos_count,
                  COALESCE(SUM(skus_order_now), 0)::int    AS skus_order_now,
                  SUM(total_value)                        AS total_value,
                  COALESCE(SUM(fx_unconverted_lines), 0)::int AS fx_unconverted_lines,
                  COALESCE(SUM(suggested_count), 0)::int  AS total_suggested,
                  COALESCE(SUM(approved_count), 0)::int   AS total_approved
           FROM inventory_po_log
           WHERE tenant_id = %s AND """ + _STANDING + """ AND generated_at >= %s
           GROUP BY month""",
        (str(tz), tenant_id, window_start),
    )
    po_by_month = {r["month"].strftime("%Y-%m"): r for r in po_rows}

    # Ordered lines without a unit cost, per local month: the month's
    # `total_value` leaves them out (see _LINES_WITHOUT_COST_SQL).
    uncosted_rows = query(
        """SELECT date_trunc('month', pol.generated_at AT TIME ZONE %s) AS month,
                  COUNT(*)::int AS n_lines,
                  (COUNT(*) - COUNT(poi.unit_cost))::int AS lines_without_cost
           FROM inventory_po_items poi
           JOIN inventory_po_log pol ON pol.id = poi.po_log_id
           WHERE poi.tenant_id = %s
             AND poi.status IN ('approved', 'modified')
             AND """ + _STANDING_POL + """ AND pol.generated_at >= %s
           GROUP BY month""",
        (str(tz), tenant_id, window_start),
    )
    uncosted_by_month = {r["month"].strftime("%Y-%m"): r for r in uncosted_rows}

    snap_rows = query(
        """SELECT date_trunc('month', recorded_at AT TIME ZONE 'UTC') AS month,
                  AVG(overstock_value) AS overstock_value
           FROM inventory_overstock_snapshots
           WHERE tenant_id = %s
           GROUP BY month""",
        (tenant_id,),
    )
    snap_by_month = {r["month"].strftime("%Y-%m"): float(r["overstock_value"]) for r in snap_rows}

    result: list[dict] = []
    for key in month_keys:
        po = po_by_month.get(key)
        pos_count       = int(po["pos_count"]) if po else 0
        skus_order_now   = int(po["skus_order_now"]) if po else 0
        # None = no order of the month carried a unit cost (or there was no
        # order): unknown, which is not the same statement as "0 spent".
        total_value     = (float(po["total_value"])
                           if po and po["total_value"] is not None else None)
        total_suggested = int(po["total_suggested"]) if po else 0
        total_approved  = int(po["total_approved"]) if po else 0
        adoption_rate = (total_approved / total_suggested) if total_suggested > 0 else None

        capital_freed, capital_status = _capital_freed_during(key, snap_by_month)

        lines = uncosted_by_month.get(key)
        value_cov = completeness(
            lines_without_cost=lines["lines_without_cost"] if lines else 0,
            lines_unconverted=po["fx_unconverted_lines"] if po else 0,
            ordered_lines=int(lines["n_lines"]) if lines else 0,
        )

        result.append({
            "month":            key,
            "pos_count":        pos_count,
            "urgent_lines_ordered": skus_order_now,
            "total_value":      round(total_value, 2) if total_value is not None else None,
            # False when the month's value is a floor (see value_completeness).
            "total_value_complete": value_cov["complete"],
            "lines_without_cost": value_cov["lines_without_cost"],
            "lines_unconverted":  value_cov["lines_unconverted"],
            "adoption_rate":    adoption_rate,
            "capital_freed":    capital_freed,
            "capital_freed_status": capital_status,
        })

    result.reverse()  # most recent first
    return result


# ── Monthly recap ("what StockAI did for you last month") ────────────────────────
#
# Provenance of every figure below. Each one is a straight aggregation of rows
# the product already writes; none is modelled, extrapolated or assumed.
#
#   orders_generated        COUNT(inventory_po_log) in the TENANT'S calendar
#                           month, cancelled orders excluded (a reopened order
#                           counts again).
#   recommendations_shown   SUM(suggested_count) — lines that reached this log,
#                           i.e. lines the buyer DECIDED on. Recommendations
#                           they never acted on are not recorded anywhere, so
#                           this is not "everything StockAI put in front of them"
#                           and the copy must not claim it is. Counting those
#                           would mean persisting what was displayed, which the
#                           product does not do.
#   recommendations_followed SUM(approved_count)  — lines kept or modified.
#   adoption_rate           followed / shown, None when nothing was shown.
#   urgent_lines_ordered    SUM(skus_order_now) over ordered lines: PEDIR_YA
#                           LINES the buyer actually ordered — lines, not
#                           distinct SKUs, so the same 30 urgent products
#                           ordered monthly for a year sum to 360. This is NOT
#                           "stockouts avoided" (we never observe the
#                           counterfactual) and NOT "handled on time" (nothing
#                           here checks the order arrived).
#   managed_purchase_value  SUM(total_value), i.e. units x unit cost. None (not
#                           0) when no line carried a unit cost, so a tenant
#                           without cost data is told the figure is unavailable
#                           instead of being shown a fake zero.
#   managed_purchase_value_complete
#                           False when some ordered line is left out of the
#                           figure above — no unit cost, or a foreign currency
#                           with no rate — which makes it a floor. Without it a
#                           partial sum was indistinguishable from a total. The
#                           rule is value_completeness.is_value_complete.
#   managed_purchase_lines_without_cost / _unconverted
#                           How many ordered lines of each kind are left out.
#   capital_freed           See _capital_freed_during: difference of two
#                           measured overstock snapshots. NOT attributable to
#                           StockAI — overstock also falls on sales, shrinkage,
#                           SKU deletion and retraining — so the copy says what
#                           moved, not who moved it.
#   capital_freed_status    Why capital_freed is what it is: measured /
#                           not_measured / grew. A single None conflated "no
#                           measurement" with "your overstock went up".
#
# Deliberately NOT computed: any single "StockAI saved you $X" headline, and any
# count of "stockouts avoided". Both require assumptions we cannot ground in
# tenant data (lost margin per stockout, holding-cost rate, the counterfactual
# of not ordering). Inventing them would put an unfalsifiable number in front of
# the customer's boss.

_MIN_ORDERS_FOR_REPORT = 1


def get_month_report(tenant_id: str, year: int, month: int) -> dict:
    """
    Recap of one calendar month for a tenant.

    `has_sufficient_history` is False when the tenant generated no purchase
    order in the month. In that case every metric is None and callers must show
    an honest "not enough history yet" state — never zeros dressed up as
    achievements. The monthly email is skipped entirely for such tenants.
    """
    key = f"{year}-{month:02d}"
    # The month is the TENANT's calendar month, not the UTC one (see
    # month_bounds_utc). Cancelled orders are not part of what was ordered.
    tz = _tenant_tz(tenant_id)
    start, end = month_bounds_utc(year, month, tz)
    nxt_y, nxt_m = (year + 1, 1) if month == 12 else (year, month + 1)

    agg = query_one(
        """SELECT COUNT(*)::int                          AS orders_generated,
                  COALESCE(SUM(suggested_count), 0)::int  AS recommendations_shown,
                  COALESCE(SUM(approved_count), 0)::int   AS recommendations_followed,
                  COALESCE(SUM(skus_order_now), 0)::int    AS urgent_lines_ordered,
                  SUM(total_value)                        AS managed_purchase_value,
                  COALESCE(SUM(fx_unconverted_lines), 0)::int AS fx_unconverted_lines
           FROM inventory_po_log
           WHERE tenant_id = %s AND """ + _STANDING + """
             AND generated_at >= %s AND generated_at < %s""",
        (tenant_id, start, end),
    ) or {}

    orders_generated = int(agg.get("orders_generated") or 0)

    # How much of the month's ordered volume the money figure above actually
    # covers. `total_value` per PO sums only the lines that carried a unit cost
    # — a NULL cost annuls the product — so 40 ordered lines with 6 costed
    # reported those 6 as the month's managed purchasing, and it looked exact:
    # ₡30M could read as ₡2,1M. The all-missing case was already handled (None,
    # not 0); the PARTIAL case was not, and partial is the common one while a
    # tenant is still filling in costs.
    #
    # Derived from the line table at read time rather than stored on the header:
    # `inventory_po_items` already carries every line's unit_cost, so this needs
    # no column and no backfill, and it cannot drift from the value it qualifies.
    coverage = query_one(
        """SELECT COUNT(*)::int              AS n_lines,
                  COUNT(poi.unit_cost)::int  AS n_lines_costed
           FROM inventory_po_items poi
           JOIN inventory_po_log pol ON pol.id = poi.po_log_id
           WHERE poi.tenant_id = %s
             AND poi.status IN ('approved', 'modified')
             AND """ + _STANDING_POL + """
             AND pol.generated_at >= %s AND pol.generated_at < %s""",
        (tenant_id, start, end),
    ) or {}
    #
    # A costed foreign line with no exchange rate is left out of the sum too, so
    # it makes the figure a floor exactly like a missing cost. This recap used
    # to count only the costs, and mailed such a month as a complete total while
    # /impacto showed the same month as "≥" (stability O4). One rule now:
    # value_completeness.
    n_lines = int(coverage.get("n_lines") or 0)
    value_cov = completeness(
        lines_without_cost=n_lines - int(coverage.get("n_lines_costed") or 0),
        lines_unconverted=agg.get("fx_unconverted_lines"),
        ordered_lines=n_lines,
    )

    # Overstock snapshots opening this month and the next one. These stay on
    # the UTC calendar on purpose: a snapshot is a measurement the worker takes
    # at 00:05 UTC on the 1st and stamps with that instant, so its month is the
    # UTC month it was taken for, whatever the tenant's clock says then.
    snap_rows = query(
        """SELECT date_trunc('month', recorded_at AT TIME ZONE 'UTC') AS month,
                  AVG(overstock_value) AS overstock_value
           FROM inventory_overstock_snapshots
           WHERE tenant_id = %s AND recorded_at >= %s AND recorded_at < %s
           GROUP BY month""",
        (tenant_id, datetime(year, month, 1, tzinfo=timezone.utc), datetime(
            nxt_y + 1 if nxt_m == 12 else nxt_y,
            1 if nxt_m == 12 else nxt_m + 1, 1, tzinfo=timezone.utc,
        )),
    )
    snap_by_month = {
        r["month"].strftime("%Y-%m"): float(r["overstock_value"]) for r in snap_rows
    }
    capital_freed, capital_status = _capital_freed_during(key, snap_by_month)

    if orders_generated < _MIN_ORDERS_FOR_REPORT:
        return {
            "month": key,
            "has_sufficient_history": False,
            "orders_generated": 0,
            "recommendations_shown": 0,
            "recommendations_followed": 0,
            "adoption_rate": None,
            "urgent_lines_ordered": None,
            "managed_purchase_value": None,
            "managed_purchase_value_complete": False,
            "managed_purchase_lines_without_cost": 0,
            "managed_purchase_lines_unconverted": 0,
            "capital_freed": capital_freed,
            "capital_freed_status": capital_status,
        }

    shown    = int(agg.get("recommendations_shown") or 0)
    followed = int(agg.get("recommendations_followed") or 0)
    raw_value = agg.get("managed_purchase_value")

    return {
        "month": key,
        "has_sufficient_history": True,
        "orders_generated": orders_generated,
        "recommendations_shown": shown,
        "recommendations_followed": followed,
        "adoption_rate": (followed / shown) if shown > 0 else None,
        "urgent_lines_ordered": int(agg.get("urgent_lines_ordered") or 0),
        "managed_purchase_value": (
            round(float(raw_value), 2) if raw_value is not None else None
        ),
        "managed_purchase_value_complete": value_cov["complete"],
        # The two kinds of ordered line the value above leaves out; the recap
        # names both when the value is a floor.
        "managed_purchase_lines_without_cost": value_cov["lines_without_cost"],
        "managed_purchase_lines_unconverted": value_cov["lines_unconverted"],
        "capital_freed": capital_freed,
        "capital_freed_status": capital_status,
    }


def previous_month(now: datetime) -> tuple[int, int]:
    """(year, month) of the calendar month that closed before `now`."""
    return (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)


def last_closed_month_for(now: datetime, tz) -> tuple[int, int]:
    """(year, month) of the latest calendar month that has fully ended in `tz`
    at the instant `now`. West of UTC the local month ends hours after the UTC
    one, so at 00:05 UTC on the 1st a Costa Rican tenant's last month is still
    open and its last CLOSED month is the one before."""
    return previous_month(now.astimezone(tz))


def run_monthly_roi_emails(now: datetime | None = None) -> int:
    """
    Send the previous month's recap to every tenant that has enough history.

    Called on the 1st of each month by the worker, right after the overstock
    snapshot: that snapshot is what closes the previous month's capital-freed
    figure, so the order matters.

    Tenants without a single purchase order in the month are skipped — they get
    no email at all rather than a recap full of zeros. Sends are deduped through
    inventory_roi_email_log so a worker restart cannot mail anyone twice.
    Returns the number of tenants actually mailed.
    """
    from backend.config import settings
    from backend.inventory.service import (
        get_tenant_admin_emails,
        get_tenant_alert_recipients,
        get_tenants_with_active_sessions,
        record_digest_withheld,
        record_notification_delivery,
    )
    from backend.notifications import email as email_mod
    from backend.notifications.email import send_monthly_roi_email

    now = now or datetime.now(tz=timezone.utc)

    app_url = getattr(settings, "frontend_url", "http://localhost:3000")
    roi_url = f"{app_url}/inventory/roi"

    tenants = get_tenants_with_active_sessions()
    log.info("roi_email: checking %d tenants", len(tenants))

    sent_count = 0
    for tenant in tenants:
        tid = tenant["tenant_id"]
        try:
            # The month this tenant has finished, in ITS calendar: the worker
            # runs this at 00:05 UTC and again once every supported zone has
            # rolled over, so a tenant is mailed as soon as its month is closed
            # and never with a recap that still has hours to go.
            year, month = last_closed_month_for(now, _tenant_tz(tid))
            month_key = f"{year}-{month:02d}"
            already = query_one(
                "SELECT id FROM inventory_roi_email_log WHERE tenant_id = %s AND month = %s",
                (tid, month_key),
            )
            if already:
                continue

            report = get_month_report(tid, year, month)
            if not report["has_sufficient_history"]:
                continue

            # Company-wide money: active, unscoped admins/analysts only (the
            # /impacto screen refuses a warehouse-scoped user the same figures).
            emails = get_tenant_admin_emails(tid)
            record_digest_withheld(tid, "monthly_roi")
            if not emails:
                continue

            # Recipient → user id, so a failed recap lands in that user's own
            # activity feed. An address with no user row (only reachable when
            # the recipient list is stubbed) is still mailed, just unattributed.
            user_id_by_email = {
                r["email"]: r["id"] for r in get_tenant_alert_recipients(tid) if r.get("email")
            }

            # One read per tenant, not per recipient: every admin of the same
            # company reads the same money in the same currency.
            from backend.api.v1.currency import currency_of
            tenant_currency = currency_of(tid)

            delivered = 0
            for email in emails:
                ok_sent = send_monthly_roi_email(to=email, report=report, roi_url=roi_url,
                                                 currency=tenant_currency,
                                                 tenant_id=tid)
                if ok_sent:
                    delivered += 1
                else:
                    log.warning("roi_email not delivered to=%s", email)
                uid = user_id_by_email.get(email)
                if uid:
                    record_notification_delivery(
                        tid, uid, "monthly_roi_email", ok_sent,
                        context={
                            "channel": "email",
                            "recipient": email,
                            "month": month_key,
                            # Tenant-scoped: see the note in service.py — the
                            # bare call reads the instance config and can name
                            # the wrong cause.
                            **({} if ok_sent else {"reason": email_mod.failure_reason(tid)}),
                        },
                    )

            if delivered:
                execute(
                    """INSERT INTO inventory_roi_email_log (tenant_id, month, recipients)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (tenant_id, month) DO NOTHING""",
                    (tid, month_key, delivered),
                )
                sent_count += 1
        except Exception as e:
            log.error("roi_email: tenant=%s error=%s", tid, e)

    return sent_count
