"""Procurement module: orchestration over the database. Statistics and text
heuristics are in `forecasting_core.procurement`; this reads, converts currency,
saves quotes the person confirmed, and assembles the answers."""
from __future__ import annotations

import json
import logging
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from forecasting_core.procurement import negotiation as neg
from forecasting_core.procurement import price_history as ph
from forecasting_core.procurement import quote_comparison as qc
from forecasting_core.procurement import quote_lines as ql

from backend.auth import warehouse_scope as wscope
from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.fx import service as fx
from backend.modules.procurement import files

log = logging.getLogger(__name__)

MAX_LINES = 2000
DEFAULT_MONTHS = 12
MAX_MONTHS = 60
LLM_TEXT_LIMIT = 12000
BRIEF_MAX_SKUS = 50
MAX_CATALOGUE = 5000


# ── helpers ───────────────────────────────────────────────────────────────────

def _f(v: Any) -> Optional[float]:
    return None if v is None else float(v)


def _day(d: Any) -> float:
    """A date/datetime as a day number for the trend fit."""
    if isinstance(d, datetime):
        d = d.date()
    return float(d.toordinal())


def _months(value: Optional[int]) -> int:
    m = DEFAULT_MONTHS if value is None else int(value)
    if m < 1 or m > MAX_MONTHS:
        raise AppError("procurement_invalid_window", "The window must be between 1 and 60 months.",
                       status_code=422, params={"min": 1, "max": MAX_MONTHS})
    return m


def catalogue(tenant_id: str) -> list[dict]:
    rows = query("""SELECT DISTINCT ON (sku) sku, display_name, moq, unit_cost
                      FROM inventory_stock WHERE tenant_id = %s ORDER BY sku""", (tenant_id,))
    return [{"sku": r["sku"], "display_name": r["display_name"], "moq": _f(r["moq"]),
             "unit_cost": _f(r["unit_cost"])} for r in rows]


# ── reading what was paid (received purchase-order lines) ─────────────────────

Scope = Optional[frozenset]
"""Warehouse names a caller is limited to (`warehouse_scope.scope_names`); None = all."""


def _in_scope(scope: Scope, warehouse: Optional[str]) -> bool:
    if scope is None:
        return True
    target = wscope.effective_name(warehouse).casefold()
    return any(n.strip().casefold() == target for n in scope)


def received_observations(tenant_id: str, months: int, sku: Optional[str] = None,
                          scope: Scope = None) -> tuple[list[dict], int]:
    """One observation per received order line in the window, price in the
    company currency. Foreign-currency lines use the value converted when the
    order was written (`value_base`); a line that could not be converted is left
    out and counted, never priced at its face value. A caller limited to some
    warehouses gets only the lines received into them: every figure built on
    these (gaps, last price paid, trend, a supplier's volume) is then theirs."""
    since = datetime.now(timezone.utc) - timedelta(days=int(months * 30.44))
    params: list = [tenant_id, since]
    sku_sql = ""
    if sku:
        sku_sql = " AND poi.sku = %s"
        params.append(sku)
    rows = query(
        f"""SELECT poi.po_log_id, poi.sku, poi.display_name, poi.supplier, poi.warehouse,
                   poi.received_qty,
                   CASE WHEN poi.currency IS NULL THEN poi.unit_cost
                        ELSE poi.value_base::float8 / NULLIF(poi.final_qty, 0) END AS price,
                   (poi.currency IS NOT NULL AND poi.value_base IS NULL) AS unconverted,
                   pol.received_at
              FROM inventory_po_items poi
              JOIN inventory_po_log pol ON pol.id = poi.po_log_id
             WHERE poi.tenant_id = %s
               AND pol.reception_status IN ('received', 'partial')
               AND poi.status IN ('approved', 'modified')
               AND poi.received_qty IS NOT NULL AND poi.received_qty > 0
               AND pol.received_at IS NOT NULL AND pol.received_at >= %s{sku_sql}
             ORDER BY pol.received_at ASC""", tuple(params))
    out, skipped = [], 0
    for r in rows:
        if not _in_scope(scope, r["warehouse"]):
            continue
        if r["price"] is None or float(r["price"]) <= 0 or not (r["supplier"] or "").strip():
            skipped += 1 if r["unconverted"] else 0
            continue
        out.append({"sku": r["sku"], "name": r["display_name"], "supplier": r["supplier"].strip(),
                    "warehouse": r["warehouse"], "price": float(r["price"]),
                    "qty": float(r["received_qty"]), "at": r["received_at"], "po": r["po_log_id"]})
    return out, skipped


# ── quotes: reading a file ────────────────────────────────────────────────────

def _llm_lines(tenant_id: str, text: str) -> list[dict]:
    """Quotation lines extracted by the AI model from the PDF text. Raises on any
    failure; the caller keeps the heuristic lines and says the model did not answer."""
    from backend.advice import service as advice
    client = advice.get_client(tenant_id)
    if client is None:
        raise RuntimeError("not_configured")
    system = ("You extract the line items of a supplier quotation. Reply with ONLY a JSON object "
              '{"lines":[{"code":str|null,"description":str|null,"quantity":number|null,'
              '"unit_price":number,"currency":str|null,"delivery_days":int|null,"moq":number|null,'
              '"valid_until":"YYYY-MM-DD"|null}]}. Use null for anything not written in the text. '
              "Never invent a value. unit_price is the price of ONE unit, not the line total.")
    reply = advice.call_model(client, system, text[:LLM_TEXT_LIMIT], 3000)
    obj = advice.parse_json_object(reply)
    if not obj or not isinstance(obj.get("lines"), list):
        raise ValueError("unparseable")
    out = []
    for i, raw in enumerate(obj["lines"][:MAX_LINES], start=1):
        if not isinstance(raw, dict):
            continue
        price = ql.parse_number(raw.get("unit_price"))
        if price is None or price <= 0 or not (raw.get("code") or raw.get("description")):
            continue
        dd = ql.parse_number(raw.get("delivery_days"))
        cur = str(raw.get("currency") or "").strip().upper() or None
        out.append({"code": raw.get("code") and str(raw["code"]).strip(),
                    "description": raw.get("description") and str(raw["description"]).strip(),
                    "quantity": ql.parse_number(raw.get("quantity")), "unit_price": price,
                    "currency": cur[:3] if cur else None,
                    "delivery_days": int(dd) if dd is not None and dd >= 0 else None,
                    "moq": ql.parse_number(raw.get("moq")),
                    "valid_until": ql.parse_date(raw.get("valid_until")),
                    "source": f"ai line {i}"})
    return out


def _has_price_header(rows: list[list[Any]]) -> bool:
    return "unit_price" in ql.detect_mapping(rows[ql.find_header_row(rows)]) if rows else False


def _quote_sheet(data: bytes, warnings: list[dict]) -> list[list[Any]]:
    """The rows of the workbook sheet that holds the quotation lines: the first
    one with a price column (a cover sheet of conditions is passed over). Other
    sheets that ALSO have a price column are not read, and the answer names them
    so their lines are not silently missing from the review."""
    sheets = files.read_sheets(data)
    priced = [(name, rows) for name, rows in sheets if _has_price_header(rows)]
    if not priced:
        return sheets[0][1] if sheets else []
    if len(priced) > 1:
        warnings.append({"code": "sheets_ignored",
                         "params": {"used": priced[0][0], "sheets": ", ".join(n for n, _ in priced[1:])}})
    return priced[0][1]


def _column_map(mapping: dict, headers: list[str]) -> dict[str, int]:
    """A person's column choice as {field: column index}. A column is named by its
    index (what the screen sends: it reaches columns whose header is blank or
    repeated) or by its header text. One that is not a column of the file is
    refused rather than read as blank cells."""
    out: dict[str, int] = {}
    for fld, col in mapping.items():
        if fld not in ql.FIELDS or col is None or col == "":
            continue
        if isinstance(col, int) and not isinstance(col, bool) and 0 <= col < len(headers):
            out[fld] = col
        elif isinstance(col, str) and col in headers:
            out[fld] = headers.index(col)
        else:
            raise AppError("procurement_mapping_invalid", "The column mapping names a column the file does not have.",
                           status_code=422, params={"field": fld})
    return out


def parse_file(tenant_id: str, filename: str, data: bytes, mapping: Optional[dict] = None,
               use_llm: bool = False) -> dict:
    """Read a quotation file into lines for a person to review. Writes nothing."""
    files.check_size(data)
    kind = files.kind_of(filename)
    warnings: list[dict] = []
    result: dict[str, Any] = {"kind": kind, "headers": None, "mapping": None, "header": None}
    if kind == "pdf":
        text = files.read_pdf_text(data)
        parsed = ql.parse_text_lines(text)
        lines, skipped = parsed["lines"], parsed["skipped"]
        result["header"] = parsed["header"]
        if use_llm:
            try:
                ai = _llm_lines(tenant_id, text)
                if ai:
                    lines, skipped = ai, 0
                else:
                    warnings.append({"code": "ai_found_nothing", "params": {}})
            except Exception as exc:  # noqa: BLE001 — optional step; the heuristic lines stay
                log.info("procurement: AI extraction unavailable: %s", exc)
                warnings.append({"code": "ai_unavailable", "params": {}})
    else:
        rows = _quote_sheet(data, warnings) if kind == "excel" else files.read_table(data, kind)
        idx_map = None
        if mapping:
            headers = [str(c or "") for c in (rows[ql.find_header_row(rows)] if rows else [])]
            idx_map = _column_map(mapping, headers)
        t = ql.extract_from_table(rows, idx_map)
        lines, skipped = t["lines"], t["skipped"]
        result.update(headers=t["headers"], mapping=t["mapping"])
    if not (result["header"] or {}).get("currency"):
        # A table (or the AI) states the currency per line. The quote is saved in
        # ONE currency, so it travels up to the header the screen pre-fills; two
        # currencies are said out loud instead of one being picked for all lines.
        named = sorted({ln["currency"] for ln in lines if re.fullmatch(r"[A-Z]{3}", ln.get("currency") or "")})
        if len(named) == 1:
            result["header"] = {**(result["header"] or {"valid_until": None, "delivery_days": None}),
                                "currency": named[0]}
        elif len(named) > 1:
            warnings.append({"code": "mixed_currencies", "params": {"currencies": ", ".join(named)}})
    if len(lines) > MAX_LINES:
        warnings.append({"code": "lines_truncated", "params": {"max": MAX_LINES}})
        lines = lines[:MAX_LINES]
    if not lines:
        warnings.append({"code": "no_lines_found", "params": {}})
    cat = catalogue(tenant_id)
    matched = ql.match_lines(lines, cat)
    result.update(lines=matched, skipped=skipped, warnings=warnings, fields=list(ql.FIELDS),
                  catalogue=[{"sku": c["sku"], "name": c["display_name"]} for c in cat[:MAX_CATALOGUE]])
    return result


# ── quotes: saving what a person confirmed ────────────────────────────────────

MAX_AMOUNT = 1e12      # well inside NUMERIC(20, 4): a bigger figure is a typo, not a price


def _ok_number(v: Any, *, positive: bool = False) -> bool:
    """A real, finite number in range. NaN and infinity pass every `< 0` test, so
    they are refused here, before they reach a column or a ranking."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f) and abs(f) <= MAX_AMOUNT and (f > 0 if positive else f >= 0)


def _date_or_none(v: Any, code: str) -> Optional[date]:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise AppError(code, "A date is not valid (use YYYY-MM-DD).", status_code=422,
                       params={"value": str(v)[:20]})


def save_quote(tenant_id: str, user_id: str, body: dict) -> dict:
    supplier = (body.get("supplier_name") or "").strip()
    if not supplier:
        raise AppError("procurement_supplier_required", "The quotation needs a supplier name.", status_code=422)
    raw_lines = body.get("lines") or []
    if not raw_lines or len(raw_lines) > MAX_LINES:
        raise AppError("procurement_lines_invalid", "A quotation needs between 1 and 2000 lines.",
                       status_code=422, params={"max": MAX_LINES})
    base = fx.base_currency(tenant_id)
    currency = fx.clean_line_currency(body.get("currency"), base)
    shipment = body.get("shipment_cost")
    if shipment is not None and not _ok_number(shipment):
        raise AppError("procurement_shipment_invalid", "The shipment cost cannot be negative.", status_code=422)
    known = {c["sku"] for c in catalogue(tenant_id)}
    clean = []
    for i, ln in enumerate(raw_lines, start=1):
        price = ln.get("unit_price")
        if price is None or not _ok_number(price, positive=True):
            raise AppError("procurement_line_price_invalid", "Every line needs a unit price above zero.",
                           status_code=422, params={"line": i})
        for k in ("quantity", "moq"):
            if ln.get(k) is not None and not _ok_number(ln[k]):
                raise AppError("procurement_line_number_invalid", "Quantities cannot be negative.",
                               status_code=422, params={"line": i, "field": k})
        sku = (ln.get("sku") or None)
        if sku and sku not in known:
            raise AppError("procurement_unknown_sku", "A line points to a product that does not exist.",
                           status_code=422, params={"line": i, "sku": sku})
        clean.append((i, ln, sku))
    quote_valid = _date_or_none(body.get("valid_until"), "procurement_date_invalid")
    token = (body.get("client_token") or "").strip()[:100] or None
    with transaction() as conn:
        q = query_one(
            """INSERT INTO procurement_quotes (tenant_id, supplier_name, quote_ref, currency,
                   source_filename, source_kind, valid_until, shipment_cost, notes, created_by, client_token)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (tenant_id, client_token) WHERE client_token IS NOT NULL DO NOTHING
               RETURNING id""",
            (tenant_id, supplier[:200], (body.get("quote_ref") or None), currency,
             (body.get("source_filename") or None), body.get("source_kind") or "manual",
             quote_valid, shipment, (body.get("notes") or None), user_id, token), conn=conn)
        if q is None:                       # the same confirmation arrived twice: answer with the first
            first = query_one("SELECT id FROM procurement_quotes WHERE tenant_id = %s AND client_token = %s",
                              (tenant_id, token), conn=conn)
            return {**get_quote(tenant_id, first["id"]), "deduplicated": True}
        for i, ln, sku in clean:
            execute(
                """INSERT INTO procurement_quote_lines (tenant_id, quote_id, line_no, code, description,
                       sku, match_method, match_confidence, quantity, unit_price, delivery_days, moq, valid_until)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (tenant_id, q["id"], i, ln.get("code"), ln.get("description"), sku,
                 ("manual" if sku and ln.get("match_method") in (None, "none") else (ln.get("match_method") or "none")),
                 ln.get("match_confidence") or 0, ln.get("quantity"), ln["unit_price"],
                 ln.get("delivery_days"), ln.get("moq"),
                 _date_or_none(ln.get("valid_until"), "procurement_date_invalid")), conn=conn)
    return get_quote(tenant_id, q["id"])


def _quote_dict(r: dict) -> dict:
    return {"id": r["id"], "supplier_name": r["supplier_name"], "quote_ref": r["quote_ref"],
            "currency": r["currency"], "source_filename": r["source_filename"],
            "source_kind": r["source_kind"],
            "valid_until": r["valid_until"].isoformat() if r.get("valid_until") else None,
            "shipment_cost": _f(r["shipment_cost"]), "notes": r["notes"],
            "created_at": r["created_at"].isoformat() if r.get("created_at") else None}


def list_quotes(tenant_id: str) -> list[dict]:
    rows = query("""SELECT q.*, (SELECT COUNT(*) FROM procurement_quote_lines l WHERE l.quote_id = q.id)::int AS n_lines,
                           (SELECT COUNT(*) FROM procurement_quote_lines l WHERE l.quote_id = q.id AND l.sku IS NULL)::int AS n_unmatched
                      FROM procurement_quotes q WHERE q.tenant_id = %s ORDER BY q.created_at DESC LIMIT 500""",
                 (tenant_id,))
    return [{**_quote_dict(r), "n_lines": r["n_lines"], "n_unmatched": r["n_unmatched"]} for r in rows]


def get_quote(tenant_id: str, quote_id: str) -> dict:
    q = query_one("SELECT * FROM procurement_quotes WHERE tenant_id = %s AND id = %s", (tenant_id, quote_id))
    if not q:
        raise AppError("procurement_quote_not_found", "Quotation not found.", status_code=404)
    lines = query("SELECT * FROM procurement_quote_lines WHERE tenant_id = %s AND quote_id = %s ORDER BY line_no",
                  (tenant_id, quote_id))
    return {**_quote_dict(q), "lines": [{
        "id": l["id"], "line_no": l["line_no"], "code": l["code"], "description": l["description"],
        "sku": l["sku"], "match_method": l["match_method"], "match_confidence": _f(l["match_confidence"]),
        "quantity": _f(l["quantity"]), "unit_price": _f(l["unit_price"]), "delivery_days": l["delivery_days"],
        "moq": _f(l["moq"]), "valid_until": l["valid_until"].isoformat() if l.get("valid_until") else None,
    } for l in lines]}


def delete_quote(tenant_id: str, quote_id: str) -> dict:
    q = get_quote(tenant_id, quote_id)
    execute("DELETE FROM procurement_quotes WHERE tenant_id = %s AND id = %s", (tenant_id, quote_id))
    return q


# ── comparison ────────────────────────────────────────────────────────────────

def _scorecard_by_supplier(tenant_id: str) -> dict[str, dict]:
    from backend.inventory import reception_service
    return {(r.get("supplier") or "").strip().lower(): r
            for r in reception_service.get_supplier_scorecard(tenant_id)}


def _open_quote_lines(tenant_id: str, today: date, sku: Optional[str] = None) -> list[dict]:
    """The latest still-valid line per (supplier, SKU), joined with its quote."""
    params: list = [tenant_id, today, today]
    sku_sql = ""
    if sku:
        sku_sql = " AND l.sku = %s"
        params.append(sku)
    rows = query(
        f"""SELECT DISTINCT ON (LOWER(q.supplier_name), l.sku)
                   l.id AS quote_line_id, l.quote_id, l.sku, l.code, l.description, l.quantity,
                   l.unit_price, l.delivery_days, l.moq, q.supplier_name, q.currency, q.shipment_cost,
                   q.quote_ref, q.created_at,
                   COALESCE(l.valid_until, q.valid_until) AS valid_until
              FROM procurement_quote_lines l
              JOIN procurement_quotes q ON q.id = l.quote_id
             WHERE l.tenant_id = %s AND l.sku IS NOT NULL
               AND (q.valid_until IS NULL OR q.valid_until >= %s)
               AND (l.valid_until IS NULL OR l.valid_until >= %s){sku_sql}
             ORDER BY LOWER(q.supplier_name), l.sku, q.created_at DESC""", tuple(params))
    return rows


def _shipment_shares(tenant_id: str, quote_ids: set[str]) -> dict[str, Optional[dict]]:
    """quote_id -> {"total_value": money value of its priced lines in quote currency} when every line has a
    quantity (the shipment cost can then be spread by value), else None."""
    if not quote_ids:
        return {}
    rows = query("""SELECT quote_id, SUM(quantity * unit_price) AS value, COUNT(*) AS n,
                           COUNT(quantity) FILTER (WHERE quantity > 0) AS n_qty
                      FROM procurement_quote_lines WHERE tenant_id = %s AND quote_id = ANY(%s)
                     GROUP BY quote_id""", (tenant_id, sorted(quote_ids)))
    return {r["quote_id"]: ({"value": float(r["value"])} if r["n"] == r["n_qty"] and r["value"] else None)
            for r in rows}


def comparison(tenant_id: str, sku: Optional[str] = None, scope: Scope = None) -> dict:
    today = fx.today_utc()
    base = fx.base_currency(tenant_id)
    lines = _open_quote_lines(tenant_id, today, sku)
    foreign = {l["currency"] for l in lines if l["currency"]}
    rates = fx.rates_for(tenant_id, base, foreign, today)
    shares = _shipment_shares(tenant_id, {l["quote_id"] for l in lines})
    score = _scorecard_by_supplier(tenant_id)
    names = {c["sku"]: c for c in catalogue(tenant_id)}
    obs, _ = received_observations(tenant_id, MAX_MONTHS, sku, scope)
    last_paid: dict[str, float] = {}
    for o in obs:
        last_paid[o["sku"]] = o["price"]          # ascending by date: the last one wins

    per_sku: dict[str, list[dict]] = defaultdict(list)
    for l in lines:
        rate = None
        if l["currency"]:
            row = rates.get(l["currency"])
            rate = Decimal(row["rate"]) if row else None
        else:
            rate = Decimal(1)
        price = _f(l["unit_price"])
        price_base = float(Decimal(str(price)) * rate) if rate is not None else None
        qty = _f(l["quantity"])
        ship_base = None
        share = shares.get(l["quote_id"])
        if l["shipment_cost"] is not None and rate is not None and share and qty:
            ship_base = float(Decimal(str(l["shipment_cost"])) * rate) * (qty * price / share["value"])
        sc = score.get((l["supplier_name"] or "").strip().lower()) or {}
        per_sku[l["sku"]].append({
            "quote_line_id": l["quote_line_id"], "quote_id": l["quote_id"], "supplier": l["supplier_name"],
            "quote_ref": l["quote_ref"], "currency": l["currency"] or base, "unit_price": price,
            "unit_price_base": round(price_base, 4) if price_base is not None else None,
            "unconverted": price_base is None, "quantity": qty, "moq": _f(l["moq"]),
            "delivery_days": l["delivery_days"],
            "landed_unit_base": (round(v, 4) if (v := qc.landed_unit_price(price_base, qty, ship_base)) is not None else None),
            "valid_until": l["valid_until"].isoformat() if l["valid_until"] else None,
            "on_time_rate": sc.get("on_time_rate"), "on_time_measurable": bool(sc.get("on_time_measurable")),
            "fill_rate": sc.get("fill_rate"), "fill_measurable": bool(sc.get("fill_rate_measurable")),
            "n_receptions": sc.get("n_receptions"),
        })
    skus = []
    for s, options in sorted(per_sku.items()):
        cmp = qc.compare_options(options, last_paid.get(s))
        skus.append({"sku": s, "name": (names.get(s) or {}).get("display_name"), **cmp})
    skus.sort(key=lambda r: -(r["savings_vs_last_paid"] or 0))
    unmatched = query_one(
        """SELECT COUNT(*)::int AS n FROM procurement_quote_lines l JOIN procurement_quotes q ON q.id = l.quote_id
            WHERE l.tenant_id = %s AND l.sku IS NULL AND (q.valid_until IS NULL OR q.valid_until >= %s)""",
        (tenant_id, today))["n"]
    total = sum(r["savings_vs_last_paid"] for r in skus if (r["savings_vs_last_paid"] or 0) > 0)
    return {"base_currency": base, "skus": skus, "unmatched_lines": unmatched,
            "total_savings_vs_last_paid": round(total, 2)}


# ── price gaps and forecast ───────────────────────────────────────────────────

def price_gaps(tenant_id: str, months: Optional[int], min_gap_pct: float = 1.0, scope: Scope = None) -> dict:
    m = _months(months)
    obs, unconverted = received_observations(tenant_id, m, scope=scope)
    gaps = ph.price_gaps(obs, min_gap_pct)
    for g in gaps:
        for r in g["groups"]:
            if r.get("last_at") is not None:
                r["last_at"] = r["last_at"].isoformat()
    return {"months": m, "base_currency": fx.base_currency(tenant_id), "gaps": gaps,
            "total_savings": round(sum(g["savings"] for g in gaps), 2),
            "n_observations": len(obs), "unconverted_lines": unconverted}


def _forecast_points(obs: list[dict]) -> list[tuple[float, float]]:
    return [(_day(o["at"]), o["price"]) for o in obs]


def price_forecast(tenant_id: str, sku: str, horizons: Optional[list[int]] = None, scope: Scope = None) -> dict:
    obs, _ = received_observations(tenant_id, 36, sku, scope)
    name = next((o["name"] for o in obs if o.get("name")), None)
    try:
        res = ph.forecast_price(_forecast_points(obs), tuple(horizons or (30, 60, 90)))
    except ph.InsufficientPriceHistory as exc:
        raise AppError("procurement_insufficient_price_history",
                       "Not enough received purchases of this product to estimate a price trend.",
                       status_code=422, params={"sku": sku, "n_observations": exc.n_observations,
                                                "span_days": round(exc.span_days),
                                                "min_observations": ph.MIN_OBSERVATIONS,
                                                "min_span_days": ph.MIN_SPAN_DAYS})
    return {"sku": sku, "name": name, "base_currency": fx.base_currency(tenant_id), "method": "theil_sen",
            "history": [{"at": o["at"].date().isoformat(), "price": o["price"], "supplier": o["supplier"]}
                        for o in obs[-120:]], **res}


# ── negotiation brief ─────────────────────────────────────────────────────────

def list_suppliers(tenant_id: str) -> list[str]:
    rows = query("""SELECT name FROM (
                      SELECT name FROM suppliers WHERE tenant_id = %s AND active = TRUE
                      UNION SELECT DISTINCT supplier FROM inventory_po_items WHERE tenant_id = %s AND supplier <> ''
                      UNION SELECT supplier_name FROM procurement_quotes WHERE tenant_id = %s) s
                     WHERE name IS NOT NULL ORDER BY LOWER(name)""", (tenant_id, tenant_id, tenant_id))
    seen, out = set(), []
    for r in rows:
        k = r["name"].strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(r["name"].strip())
    return out


def negotiation_facts(tenant_id: str, supplier: str, months: int, premium: float, scope: Scope = None) -> dict:
    key = supplier.strip().lower()
    obs, unconverted = received_observations(tenant_id, months, scope=scope)
    own = [o for o in obs if o["supplier"].lower() == key]
    if own:
        supplier = own[-1]["supplier"]            # the spelling the company's own orders use
    others = [o for o in obs if o["supplier"].lower() != key]
    total_value = sum(o["price"] * o["qty"] for o in obs)
    own_value = sum(o["price"] * o["qty"] for o in own)
    names = {c["sku"]: c for c in catalogue(tenant_id)}

    # Cheapest alternative per SKU: the other suppliers' last received price...
    alt: dict[str, tuple[float, str, str]] = {}
    last_by: dict[tuple[str, str], float] = {}
    for o in others:                                    # ascending by date
        last_by[(o["sku"], o["supplier"])] = o["price"]
    for (s, sup), price in last_by.items():
        if s not in alt or price < alt[s][0]:
            alt[s] = (price, sup, "paid")
    # ...or an open quote of another supplier, whichever is lower.
    today = fx.today_utc()
    base = fx.base_currency(tenant_id)
    qlines = [l for l in _open_quote_lines(tenant_id, today) if (l["supplier_name"] or "").strip().lower() != key]
    rates = fx.rates_for(tenant_id, base, {l["currency"] for l in qlines if l["currency"]}, today)
    for l in qlines:
        rate = Decimal(1) if not l["currency"] else (Decimal(rates[l["currency"]]["rate"]) if l["currency"] in rates else None)
        if rate is None:
            continue
        price = float(Decimal(str(_f(l["unit_price"]))) * rate)
        if l["sku"] not in alt or price < alt[l["sku"]][0]:
            alt[l["sku"]] = (price, l["supplier_name"], "quote")

    per_sku: dict[str, list[dict]] = defaultdict(list)
    for o in own:
        per_sku[o["sku"]].append(o)
    ranked = sorted(per_sku.items(), key=lambda kv: -sum(o["price"] * o["qty"] for o in kv[1]))
    sku_rows = []
    for s, os_ in ranked[:BRIEF_MAX_SKUS]:
        bench = alt.get(s)
        trend = None
        try:
            trend = ph.forecast_price(_forecast_points(os_))
            trend = {k: trend[k] for k in ("trend", "change_pct_per_30_days", "n_observations")}
        except ph.InsufficientPriceHistory:
            pass
        row = neg.sku_position({
            "sku": s, "name": (names.get(s) or {}).get("display_name") or os_[-1].get("name"),
            "own_price": round(os_[-1]["price"], 4), "own_qty": sum(o["qty"] for o in os_),
            "own_value": round(sum(o["price"] * o["qty"] for o in os_), 2),
            "benchmark_price": round(bench[0], 4) if bench else None,
            "benchmark_supplier": bench[1] if bench else None,
            "benchmark_source": bench[2] if bench else None, "trend": trend}, premium)
        sku_rows.append(row)
    sc = _scorecard_by_supplier(tenant_id).get(key)
    perf = None
    if sc:
        perf = {"on_time_rate": sc.get("on_time_rate"), "on_time_measurable": bool(sc.get("on_time_measurable")),
                "fill_rate": sc.get("fill_rate"), "fill_measurable": bool(sc.get("fill_rate_measurable")),
                "n_receptions": sc.get("n_receptions"), "lead_time_real_avg": sc.get("lead_time_real_avg"),
                "lead_time_declared": sc.get("lead_time_declarado")}
    return {
        "supplier": supplier.strip(), "window_months": months, "base_currency": base,
        "walk_away_premium_pct": premium, "unconverted_lines": unconverted,
        "volume": {"value": round(own_value, 2) if own else None, "qty": round(sum(o["qty"] for o in own), 2),
                   "n_orders": len({o["po"] for o in own}), "n_skus": len(per_sku),
                   "share_pct": round(100 * own_value / total_value, 1) if total_value > 0 and own else None},
        "performance": perf, "skus": sku_rows,
    }


def negotiation_brief(tenant_id: str, supplier: str, months: Optional[int] = None,
                      premium: Optional[float] = None, narrative: bool = False, lang: str = "es",
                      scope: Scope = None) -> dict:
    supplier = (supplier or "").strip()
    if not supplier:
        raise AppError("procurement_supplier_required", "A supplier name is required.", status_code=422)
    m = _months(months)
    prem = neg.DEFAULT_WALK_AWAY_PREMIUM_PCT if premium is None else float(premium)
    if not (0 <= prem <= 50):          # also refuses NaN, which passes both `<` and `>`
        raise AppError("procurement_invalid_premium", "The walk-away premium must be between 0 and 50.",
                       status_code=422, params={"min": 0, "max": 50})
    facts = negotiation_facts(tenant_id, supplier, m, prem, scope)
    findings = neg.build_findings(facts)
    text = neg.render_english(facts["supplier"], findings)
    out = {**facts, "findings": findings, "text": text, "narrative": None, "narrative_status": None}
    if narrative:
        out["narrative"], out["narrative_status"] = _narrative(tenant_id, facts, text, lang)
    return out


def _narrative(tenant_id: str, facts: dict, text: str, lang: str) -> tuple[Optional[str], str]:
    from backend.advice import service as advice
    client = advice.get_client(tenant_id)
    if client is None:
        return None, "not_configured"
    language = {"es": "Spanish", "pt": "Brazilian Portuguese"}.get(lang, "English")
    system = (f"You write a short negotiation brief for a buyer, in {language}. Use ONLY the facts "
              "given; every number you write must appear in them. Never invent a price, a percentage "
              "or a promise. Cover: leverage (volume), performance, price versus alternatives with the "
              "target and walk-away prices, and a recommended opening position. Max 220 words.")
    compact = {k: facts[k] for k in ("supplier", "window_months", "base_currency", "volume", "performance")}
    compact["skus"] = [{k: s.get(k) for k in ("sku", "name", "own_price", "benchmark_price", "benchmark_supplier",
                                              "gap_pct", "target_price", "walk_away_price", "potential_saving")}
                       for s in facts["skus"][:15]]
    try:
        reply = advice.call_model(client, system, json.dumps({"facts": compact, "findings": text},
                                                             default=str), 700)
        return (reply.strip() or None), ("ok" if reply.strip() else "llm_error")
    except Exception as exc:  # noqa: BLE001 — the rule-based brief stands on its own
        log.info("procurement: narrative unavailable: %s", exc)
        return None, "llm_error"
