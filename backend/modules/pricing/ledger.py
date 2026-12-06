"""The module's own records: the price log and the competitor prices.

Both are things the company TYPES or IMPORTS. Nothing is scraped and nothing is
inferred: a competitor price exists because a person recorded it, with the date
they saw it.
"""
from __future__ import annotations

import math
import statistics
from datetime import date, datetime, timedelta
from typing import Optional

from backend.activity.events import record_event
from backend.db.connection import execute, query, query_one
from backend.errors import AppError

MAX_PRICE = 1e9
MAX_IMPORT_ROWS = 5000
MAX_REJECTED_SHOWN = 50
# A competitor observation older than this is shown, but flagged stale.
STALE_DAYS = 90

_IMPORT_ALIASES = {
    "sku": ("sku", "producto", "codigo", "código", "product", "item", "referencia"),
    "competitor": ("competitor", "competidor", "tienda", "store", "competencia"),
    "price": ("price", "precio", "pvp"),
    "observed_on": ("observed_on", "date", "fecha", "fecha_observacion", "observed"),
    "url": ("url", "link", "enlace"),
}


def known_skus(tenant_id: str) -> set[str]:
    rows = query("SELECT sku FROM inventory_stock WHERE tenant_id = %s", (tenant_id,))
    rows += query("SELECT sku FROM pricing_elasticity WHERE tenant_id = %s", (tenant_id,))
    return {r["sku"] for r in rows}


def _require_sku(tenant_id: str, sku: str) -> None:
    if sku not in known_skus(tenant_id):
        raise AppError("pricing_sku_not_found", "That product is not in your stock or sales data",
                       status_code=404, params={"sku": sku})


def _price(value) -> float:
    try:
        p = float(value)
    except (TypeError, ValueError):
        p = float("nan")
    if not math.isfinite(p) or p <= 0 or p > MAX_PRICE:
        raise AppError("pricing_invalid_price", "The price must be a number greater than zero",
                       status_code=422)
    return p


def _day(value, *, allow_future: bool = False) -> date:
    if value in (None, ""):
        return date.today()
    try:
        d = value if isinstance(value, date) and not isinstance(value, datetime) else (
            value.date() if isinstance(value, datetime) else date.fromisoformat(str(value)[:10]))
    except ValueError:
        raise AppError("pricing_invalid_date", "The date must look like 2026-01-31", status_code=422)
    if not allow_future and d > date.today() + timedelta(days=1):
        raise AppError("pricing_invalid_date", "The date cannot be in the future", status_code=422)
    return d


# ── price log ─────────────────────────────────────────────────────────────────

def latest_logged_price(tenant_id: str, sku: str) -> Optional[dict]:
    return query_one(
        """SELECT price, effective_date, source FROM pricing_price_log
           WHERE tenant_id = %s AND sku = %s
           ORDER BY effective_date DESC, created_at DESC LIMIT 1""", (tenant_id, sku))


def latest_logged_prices(tenant_id: str) -> dict[str, float]:
    rows = query(
        """SELECT DISTINCT ON (sku) sku, price FROM pricing_price_log WHERE tenant_id = %s
           ORDER BY sku, effective_date DESC, created_at DESC""", (tenant_id,))
    return {r["sku"]: float(r["price"]) for r in rows}


def record_price(tenant_id: str, user_id: str, sku: str, price, effective_date=None,
                 note: Optional[str] = None, *, source: str = "manual",
                 recommendation_id: Optional[str] = None, conn=None,
                 skip_sku_check: bool = False) -> dict:
    sku = (sku or "").strip()
    if not sku:
        raise AppError("pricing_sku_not_found", "A product is required", status_code=404)
    if not skip_sku_check:
        _require_sku(tenant_id, sku)
    p = _price(price)
    day = _day(effective_date)
    # The entry in force just before this one's date (not simply the newest entry:
    # a backdated price sits between two others).
    prev = query_one(
        """SELECT price FROM pricing_price_log WHERE tenant_id = %s AND sku = %s AND effective_date <= %s
           ORDER BY effective_date DESC, created_at DESC LIMIT 1""", (tenant_id, sku, day), conn=conn)
    previous = float(prev["price"]) if prev else None
    row = query_one(
        """INSERT INTO pricing_price_log (tenant_id, sku, price, previous_price, effective_date,
                                          source, recommendation_id, note, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
        (tenant_id, sku, p, previous, day, source, recommendation_id,
         (note or "").strip()[:500] or None, user_id), conn=conn)
    # The entry that follows in time now replaces this one, not what came before it.
    query("""UPDATE pricing_price_log SET previous_price = %s WHERE id = (
               SELECT id FROM pricing_price_log WHERE tenant_id = %s AND sku = %s AND id <> %s
                  AND effective_date > %s ORDER BY effective_date ASC, created_at ASC LIMIT 1)""",
          (p, tenant_id, sku, row["id"], day), conn=conn)
    if source == "manual":
        record_event(tenant_id, user_id, "pricing.price_recorded", resource=row["id"],
                     details={"sku": sku, "price": p})
    return row


def list_price_log(tenant_id: str, sku: Optional[str] = None, limit: int = 200) -> list[dict]:
    if sku:
        return query("""SELECT * FROM pricing_price_log WHERE tenant_id = %s AND sku = %s
                        ORDER BY effective_date DESC, created_at DESC LIMIT %s""",
                     (tenant_id, sku, limit))
    return query("""SELECT * FROM pricing_price_log WHERE tenant_id = %s
                    ORDER BY effective_date DESC, created_at DESC LIMIT %s""", (tenant_id, limit))


# ── competitor prices ─────────────────────────────────────────────────────────

def add_competitor_price(tenant_id: str, user_id: str, sku: str, competitor: str, price,
                         observed_on=None, url: Optional[str] = None) -> dict:
    sku, competitor = (sku or "").strip(), (competitor or "").strip()
    if not competitor or len(competitor) > 120:
        raise AppError("pricing_invalid_competitor", "Name the competitor (up to 120 characters)",
                       status_code=422)
    _require_sku(tenant_id, sku)
    p = _price(price)
    day = _day(observed_on)
    row = query_one(
        """INSERT INTO pricing_competitor_prices (tenant_id, sku, competitor, price, observed_on, url,
                                                  source, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, 'manual', %s) RETURNING *""",
        (tenant_id, sku, competitor, p, day, (url or "").strip()[:500] or None, user_id))
    record_event(tenant_id, user_id, "pricing.competitor_prices_recorded", resource=row["id"],
                 details={"competitor": competitor, "pricing_rows": 1})
    return row


def _find(header: list[str], field: str) -> Optional[str]:
    by_norm = {str(h).strip().lower().replace(" ", "_"): h for h in header}
    return next((by_norm[a] for a in _IMPORT_ALIASES[field] if a in by_norm), None)


def _cell_text(value) -> str:
    """A cell as the text the person typed. Excel hands a code column with a
    blank cell back as floats, and str() would turn the product 12345 into
    "12345.0" — an unknown product (same rule as `stock_import.apply_mapping`)."""
    if value is None:
        return ""
    if isinstance(value, float) and not isinstance(value, bool) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _price_reader(values: list):
    """How this file writes its prices, decided once for the whole column with
    the stock importer's rule (`backend/utils/stock_import.py`): a decimal comma
    anywhere ("12,50") makes the dot a thousands separator; a dot followed by one
    or two digits ("9.50") makes it a decimal point. When neither settles it, a
    cell like "1.250" is 1250 or 1.25 and the row is refused, never guessed."""
    from backend.utils import stock_import

    samples = [str(v) for v in values if isinstance(v, str) and v.strip()]
    decimal_comma = stock_import.has_decimal_comma(samples)
    unsettled = bool(stock_import.dot_is_ambiguous(samples))

    def read(raw) -> float:
        if isinstance(raw, str) and unsettled and stock_import.dot_is_ambiguous([raw]):
            raise AppError("ambiguous_price", "a dot before three digits: thousands or decimals")
        return _price(stock_import.parse_number(raw, decimal_comma=decimal_comma))
    return read


def import_competitor_prices(tenant_id: str, user_id: str, filename: str, content: bytes) -> dict:
    """Import a CSV/Excel of `sku, competitor, price[, date][, url]` rows.

    Valid rows are stored; invalid ones are listed with the reason and never
    stored, so one typo does not lose a file and nothing is silently dropped.
    """
    from backend.dataframes.io import read_rows

    name = (filename or "").lower()
    fmt = "excel" if name.endswith((".xlsx", ".xls")) else "csv"
    try:
        rows = read_rows(content, fmt)
    except Exception:
        raise AppError("pricing_import_unreadable", "The file could not be read as CSV or Excel",
                       status_code=422)
    if not rows:
        raise AppError("pricing_import_empty", "The file has no rows", status_code=422)
    if len(rows) > MAX_IMPORT_ROWS:
        raise AppError("pricing_import_too_large", f"At most {MAX_IMPORT_ROWS} rows per import",
                       status_code=413, params={"max": MAX_IMPORT_ROWS})
    header = list(rows[0].keys())
    cols = {f: _find(header, f) for f in _IMPORT_ALIASES}
    missing = [f for f in ("sku", "competitor", "price") if not cols[f]]
    if missing:
        raise AppError("pricing_import_columns", "The file needs sku, competitor and price columns",
                       status_code=422, params={"missing": ",".join(missing)})
    known = known_skus(tenant_id)
    read_price = _price_reader([r.get(cols["price"]) for r in rows])
    good, rejected = [], []
    for i, r in enumerate(rows, start=2):  # row 1 is the header
        try:
            sku = _cell_text(r.get(cols["sku"]))
            comp = _cell_text(r.get(cols["competitor"]))
            if sku not in known:
                raise AppError("unknown_sku", "unknown product")
            if not comp or len(comp) > 120:
                raise AppError("invalid_competitor", "competitor")
            p = read_price(r.get(cols["price"]))
            day = _day(r.get(cols["observed_on"]) if cols["observed_on"] else None)
            url = str(r.get(cols["url"]) or "").strip()[:500] if cols["url"] else ""
            good.append((tenant_id, sku, comp, p, day, url or None, user_id))
        except AppError as e:
            code = {"pricing_invalid_price": "invalid_price", "pricing_invalid_date": "invalid_date"}.get(
                e.code, e.code)
            rejected.append({"row": i, "code": code})
    for g in good:
        execute("""INSERT INTO pricing_competitor_prices
                   (tenant_id, sku, competitor, price, observed_on, url, source, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, 'import', %s)""", g)
    if good:
        record_event(tenant_id, user_id, "pricing.competitor_prices_recorded",
                     details={"competitor": "import", "pricing_rows": len(good)})
    return {"imported": len(good), "rejected_count": len(rejected),
            "rejected": rejected[:MAX_REJECTED_SHOWN]}


def latest_competitor_prices(tenant_id: str, sku: Optional[str] = None) -> list[dict]:
    """The newest observation of each (sku, competitor)."""
    args: tuple = (tenant_id,)
    extra = ""
    if sku:
        extra, args = " AND sku = %s", (tenant_id, sku)
    return query(
        f"""SELECT DISTINCT ON (sku, competitor) id, sku, competitor, price, observed_on, url, source
            FROM pricing_competitor_prices WHERE tenant_id = %s{extra}
            ORDER BY sku, competitor, observed_on DESC, created_at DESC""", args)


def competitor_history(tenant_id: str, sku: str, limit: int = 200) -> list[dict]:
    return query("""SELECT id, sku, competitor, price, observed_on, url, source
                    FROM pricing_competitor_prices WHERE tenant_id = %s AND sku = %s
                    ORDER BY observed_on DESC, created_at DESC LIMIT %s""", (tenant_id, sku, limit))


def competitor_summary(tenant_id: str) -> dict[str, dict]:
    """`{sku: {low, high, median, n, newest, stale}}` over the latest price of each
    competitor, for the guard-rails and the position table."""
    by_sku: dict[str, list[dict]] = {}
    for r in latest_competitor_prices(tenant_id):
        by_sku.setdefault(r["sku"], []).append(r)
    out = {}
    cutoff = date.today() - timedelta(days=STALE_DAYS)
    for sku, rows in by_sku.items():
        prices = [float(r["price"]) for r in rows]
        newest = max(r["observed_on"] for r in rows)
        out[sku] = {"low": min(prices), "high": max(prices), "median": statistics.median(prices),
                    "n": len(prices), "newest": str(newest), "stale": newest < cutoff}
    return out


def position(our_price: Optional[float], summary: Optional[dict]) -> Optional[dict]:
    """Where our price sits against the competitors on file. None without data."""
    if not summary or not our_price:
        return None
    where = ("below_all" if our_price < summary["low"] - 1e-9
             else "above_all" if our_price > summary["high"] + 1e-9 else "within")
    return {**summary, "our_price": our_price, "where": where,
            "gap_vs_low_pct": round((our_price / summary["low"] - 1) * 100, 2),
            "gap_vs_median_pct": round((our_price / summary["median"] - 1) * 100, 2)}
