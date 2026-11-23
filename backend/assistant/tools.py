"""The assistant's tools. Every one of them reads; none of them writes.

`docs/assistant-actions.md`: a model cannot hold a confirmation or an undo
token, so it is never handed a write. When the user asks for something that
changes the account, the model answers with the screen that does it (see
`DEEP_LINKS` in `core.py`, and `get_app_guide` for which button starts it),
and the person does it there.

Two walls keep that true, both in `backend/tests/test_assistant.py`:

  * every handler here touches the account only through `AccountData`, and
  * every function `AccountData` calls resolves to a FastAPI route served as
    exactly `{GET}` (or to one of its two named SELECT helpers).

A descriptor is plain data (name, description, JSON Schema) so the same entry
serialises to DeepSeek's `tools` array today and to MCP's `tools/list` the day
the external MCP server wants it (`backend/mcp/catalog.py` keeps its own,
narrower catalogue for API-key callers; it is not wired to this one).

Results are JSON-able dicts, capped in size: a tool result goes back into the
prompt, and a 3,000-SKU list would blow the window and come back truncated
mid-row with nobody told.
"""
from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

from backend.assistant.account import AccountData

log = logging.getLogger(__name__)

MAX_RESULT_CHARS = 5000

_SIGNALS = ("PEDIR_YA", "PEDIR_PRONTO", "OK", "SOBRESTOCK", "SIN_DATOS")
_URGENCY = {s: i for i, s in enumerate(("PEDIR_YA", "PEDIR_PRONTO", "SIN_DATOS", "SOBRESTOCK", "OK"))}


class ToolInputError(ValueError):
    """The model asked for something malformed; the message goes back to it."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[AccountData, dict[str, Any]], dict[str, Any]]

    def openai_spec(self) -> dict[str, Any]:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters,
        }}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn").strip()


def _clamp(value: Any, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(float(value))))
    except (TypeError, ValueError):
        return default


def _product_row(i: dict) -> dict:
    """The fields of a semáforo row worth a model's tokens."""
    keep = ("sku", "display_name", "signal", "current_stock", "coverage_days",
            "daily_demand", "recommended_qty", "incoming_qty", "reorder_point",
            "supplier", "lead_time_days", "lead_time_source", "lead_time_learned",
            "unit_cost", "unit_cost_source", "moq", "inventory_value",
            "sale_price", "unit_margin", "abc", "demand_trend_pct", "category")
    return {k: i.get(k) for k in keep if i.get(k) is not None}


# Words a person says around a product reference that are not part of it
# ("Aceite 900 ml número 24", "el producto SKU 24"). User-input vocabulary,
# like the CSV header aliases (CLAUDE.md, Language).
_FILLER_WORDS = frozenset({
    "numero", "number", "num", "nro", "no", "sku", "codigo", "code", "producto",
    "product", "el", "la", "los", "las", "de", "del", "the", "of", "o", "do", "da",
})


def _sku_number(code: str) -> int | None:
    """The trailing number of a SKU code: "SKU-024" -> 24."""
    m = re.search(r"(\d+)\D*$", str(code or ""))
    return int(m.group(1)) if m else None


def _resolve_sku(data: AccountData, ref: str, extra_codes: tuple[str, ...] = ()) -> str | None:
    """A SKU code or a product name (as a person types it) to one SKU.

    Exact code, exact name, then a unique substring; last, word by word, where
    a spoken number may name the code ("Aceite Vegetal 900 ml número 24" is the
    one Aceite Vegetal 900 ml whose code ends in 24). Never a guess: anything
    but exactly one candidate is None. `extra_codes` are SKU codes known from
    elsewhere (a forecast run's products with no stock row)."""
    ref_n = _norm(ref)
    if not ref_n:
        return None
    rows = list(data.stock_rows or data.status_items)
    known = {str(r.get("sku")) for r in rows}
    rows += [{"sku": c} for c in extra_codes if c not in known]
    for r in rows:
        if _norm(r.get("sku")) == ref_n:
            return str(r["sku"])
    # Two products may share a name: an exact name is an answer only when it
    # names one SKU (a SKU repeats once per warehouse, so count codes).
    exact = {str(r["sku"]) for r in rows if _norm(r.get("display_name")) == ref_n}
    if len(exact) == 1:
        return exact.pop()
    hits = [r for r in rows if ref_n in _norm(r.get("display_name")) or ref_n in _norm(r.get("sku"))]
    if len({str(h["sku"]) for h in hits}) == 1:
        return str(hits[0]["sku"])
    tokens = [w for w in re.findall(r"[a-z0-9]+", ref_n) if w not in _FILLER_WORDS]
    words = [w for w in tokens if not w.isdigit()]
    numbers = [w for w in tokens if w.isdigit()]
    if not tokens:
        return None
    found = set()
    for r in rows:
        name, code = _norm(r.get("display_name")), _norm(r.get("sku"))
        hay = f"{code} {name}"
        if not all(w in hay for w in words):
            continue
        if all(n in name or n in code or _sku_number(code) == int(n) for n in numbers):
            found.add(str(r["sku"]))
    if len(found) == 1:
        return found.pop()
    # Several share the words: a number that names exactly one code decides.
    if numbers and found:
        by_code = {s for s in found if any(_sku_number(s) == int(n) for n in numbers)}
        if len(by_code) == 1:
            return by_code.pop()
    return None


# ── Handlers ─────────────────────────────────────────────────────────────────

def find_products(data: AccountData, args: dict) -> dict:
    query = _norm(args.get("query"))
    if not query:
        raise ToolInputError("query is required")
    limit = _clamp(args.get("limit"), 8, 1, 25)
    words = [w for w in re.findall(r"[a-z0-9]+", query) if len(w) >= 2]
    seen, hits = set(), []
    for r in data.stock_rows:
        sku = str(r.get("sku") or "")
        if sku in seen:
            continue
        hay = _norm(f"{r.get('sku')} {r.get('display_name')} {r.get('category') or ''} {r.get('supplier') or ''}")
        if query in hay or (words and all(w in hay for w in words)):
            seen.add(sku)
            hits.append({"sku": sku, "display_name": r.get("display_name"),
                         "supplier": r.get("supplier"), "warehouse": r.get("warehouse")})
    return {"query": args.get("query"), "matches": hits[:limit], "total_matches": len(hits),
            "note": None if hits else "No product in this account matches. Do not guess a SKU."}


def get_product(data: AccountData, args: dict) -> dict:
    ref = args.get("sku") or args.get("product") or ""
    sku = _resolve_sku(data, ref)
    if not sku:
        return {"found": False, "query": ref,
                "note": "No single product matches; call find_products to list candidates."}
    row = next((i for i in data.status_items if str(i.get("sku")) == sku), None)
    out: dict[str, Any] = {"found": True, "sku": sku,
                           "coverage_unit": data.coverage_unit}
    if row:
        out["status"] = _product_row(row)
        if row.get("explanation"):
            out["why"] = row["explanation"]
    else:
        out["status"] = None
        out["note"] = ("Product is in the catalogue but not in the current stock signals "
                       "(no forecast for it yet, or excluded from training).")
    suppliers = data.sku_suppliers(sku)
    if suppliers:
        out["suppliers"] = [{k: s.get(k) for k in ("supplier_name", "name", "is_primary",
                                                   "unit_cost", "lead_time_days", "moq")
                             if s.get(k) is not None} for s in suppliers[:5]]
    return out


# A WAPE at or above this is the engine's 0/0 sentinel, not an error rate
# (inventory/service.py _WAPE_UNDEFINED; the screen's `championError`).
_WAPE_UNDEFINED = 1e6
_METRIC_KEYS = ("wape", "mae", "rmse", "bias", "mape", "cost", "cost_horizon")


def _round(v: Any, nd: int = 4) -> Any:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return round(f, nd) if math.isfinite(f) else None


def _accuracy_pct(row: dict | None) -> int | None:
    """1 - WAPE as a whole percentage, exactly as /pronosticos prints it
    (`championError` in Frontend/src/components/forecast/shared.ts): None for a
    WAPE that measures nothing (0/0 or the engine's sentinel)."""
    if not row or row.get("wape") is None:
        return None
    try:
        wape, mae = float(row["wape"]), float(row.get("mae") or 0)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(wape) or wape >= _WAPE_UNDEFINED or (wape == 0 and mae == 0):
        return None
    return max(0, math.floor((1 - wape) * 100 + 0.5))


def _ranked_models(rows: list[dict]) -> tuple[str, list[dict]]:
    """This product's models in the order /pronosticos' metrics table lists
    them: by the metric the champion is chosen with (the engine's order:
    cost_horizon, cost, wape, mae — the first any row carries), lowest first,
    rows without it last. Baselines stay listed but out of the race."""
    from backend.inventory.service import _champion_metric
    metric = _champion_metric(rows)

    def key(r: dict):
        v = r.get(metric)
        try:
            f = float(v)
            return (0, f) if math.isfinite(f) else (1, 0.0)
        except (TypeError, ValueError):
            return (1, 0.0)
    out = []
    for i, r in enumerate(sorted(rows, key=key), 1):
        row = {"rank": i, "model": r.get("model")}
        if r.get("type") == "baseline":
            row["baseline"] = True
        row.update({k: _round(r.get(k)) for k in _METRIC_KEYS if r.get(k) is not None})
        acc = _accuracy_pct(r)
        if acc is not None:
            row["accuracy_pct"] = acc
        out.append(row)
    return metric, out


def _forecast_codes(data: AccountData) -> tuple[str, ...]:
    """The products of the active run (the list /pronosticos draws)."""
    rows = (data.training_results.get("metrics") or {}).get("rows") or []
    return tuple(dict.fromkeys(str(r["sku"]) for r in rows if r.get("sku")))


def _display_name(data: AccountData, sku: str) -> str | None:
    for r in data.stock_rows:
        if str(r.get("sku")) == sku and r.get("display_name"):
            return str(r["display_name"])
    return None


def _active_run(data: AccountData) -> dict:
    sid = data.planning.get("active_session_id")
    run = next((s for s in data.session_library() if s.get("session_id") == sid), None) or {}
    return {"session_id": sid, "name": run.get("name")} if sid else {}


def get_forecast(data: AccountData, args: dict) -> dict:
    """What /pronosticos shows for one product: the model its orders come from
    (the champion), that model's measured error, every model it was compared
    with in the screen's order, and the forecast over the horizon."""
    ref = args.get("sku") or args.get("product") or ""
    if not data.planning.get("active_session_id"):
        return {"found": False, "note": "There is no completed forecast yet (upload sales and "
                                        "train one in My sales)."}
    sku = _resolve_sku(data, ref)
    if not sku:
        sku = _resolve_sku(data, ref, _forecast_codes(data))
    if not sku:
        return {"found": False, "query": ref,
                "note": "No single product matches; call find_products first."}
    fc = data.forecast(sku)
    if not fc or not fc.get("model"):
        return {"found": False, "sku": sku,
                "note": "This product was not part of the active forecast run (or the run "
                        "could not be read): there is no forecast for it."}
    pts = [p for p in (fc.get("forecast") or []) if isinstance(p, dict) and p.get("value") is not None]
    hist = [p for p in (fc.get("historical") or []) if isinstance(p, dict) and p.get("value") is not None]
    metrics = [m for m in (fc.get("metrics") or []) if isinstance(m, dict)]
    ranked_by, ranked = _ranked_models(metrics)
    chosen = fc.get("model")
    chosen_row = next((m for m in metrics if m.get("model") == chosen), None)
    champion: dict[str, Any] = {"model": chosen}
    if chosen_row:
        champion.update({k: _round(chosen_row.get(k)) for k in _METRIC_KEYS
                         if chosen_row.get(k) is not None})
        champion["accuracy_pct"] = _accuracy_pct(chosen_row)
    out: dict[str, Any] = {
        "found": True, "sku": sku, "display_name": _display_name(data, sku),
        "run": _active_run(data),
        "champion": champion,
        "ranked_by": ranked_by,
        "models_ranked": ranked[:8],
        "models_compared": len(ranked),
        "granularity": fc.get("applied_granularity"),
        "horizon": {"periods": len(pts),
                    "from": pts[0].get("date") if pts else None,
                    "to": pts[-1].get("date") if pts else None},
        "forecast_next": [
            {"date": p.get("date"), "value": round(float(p["value"]), 1),
             **({"p10": _round(p["p10"], 1), "p90": _round(p["p90"], 1)}
                if p.get("p10") is not None and p.get("p90") is not None
                and p.get("p10") != p.get("p90") else {})}
            for p in pts[:12]],
        "forecast_total": round(sum(float(p["value"]) for p in pts), 1) if pts else None,
        "recent_actuals": [{"date": p.get("date"), "value": round(float(p["value"]), 1)}
                           for p in hist[-8:]],
    }
    top = next((r for r in ranked if not r.get("baseline")), None)
    if top and top.get("model") != chosen:
        out["note"] = (f"{chosen} is the model the orders come from: a near-tie with "
                       f"{top.get('model')} on this product was settled by each model's "
                       "record across the whole run.")
    return out


def list_products(data: AccountData, args: dict) -> dict:
    signal = (args.get("signal") or "").strip().upper() or None
    if signal and signal not in _SIGNALS:
        raise ToolInputError(f"Unknown signal {signal!r}; valid: {', '.join(_SIGNALS)}")
    supplier = _norm(args.get("supplier"))
    limit = _clamp(args.get("limit"), 15, 1, 40)
    items = data.status_items
    if signal:
        items = [i for i in items if i.get("signal") == signal]
    if supplier:
        items = [i for i in items if supplier in _norm(i.get("supplier"))]
    items.sort(key=lambda i: (_URGENCY.get(i.get("signal"), 9),
                              float("inf") if i.get("coverage_days") is None else i["coverage_days"]))
    out = {"total_matching": len(items), "coverage_unit": data.coverage_unit,
           "items": [_product_row(i) for i in items[:limit]]}
    if signal == "SOBRESTOCK" and not supplier:
        # The figure "how much money is in overstock" asks for, as the Purchasing
        # Panel totals it: read off the summary instead, the answer had no tool
        # and so no screen to open (production 2026-11-12).
        capital = ((data.briefing or {}).get("kpis") or {}).get("capital_in_overstock")
        if capital is not None:
            out["capital_in_overstock"] = _round(capital, 2)
    if not items and supplier:
        out["note"] = ("The filter matched nothing. That is NOT the same as 'nothing to "
                       "order' — check the supplier spelling or call without the filter.")
    elif not items and signal:
        # A signal-only filter has no spelling to check: "no product is SIN_DATOS"
        # is the answer, and the old supplier hint made the model hedge on it.
        out["note"] = f"No product has the signal {signal} right now."
    if not data.status_items:
        out["note"] = "No stock signals available (no completed forecast or no stock loaded)."
    return out


def get_supplier(data: AccountData, args: dict) -> dict:
    name = _norm(args.get("name"))
    if not name:
        raise ToolInputError("name is required")
    match = lambda s: name in _norm(s)  # noqa: E731
    card = next((s for s in data.suppliers if match(s.get("name"))), None)
    score = next((s for s in data.scorecard if match(s.get("supplier"))), None)
    alert = next((a for a in (data.lead_time_alerts or []) if match(a.get("supplier"))), None)
    if not (card or score):
        return {"found": False, "name": args.get("name"),
                "known_suppliers": [s.get("name") for s in data.suppliers[:20]]}
    products = [_product_row(i) for i in data.status_items if match(i.get("supplier"))]
    overdue = [o for o in data.overdue_pos if match(o.get("supplier"))]
    out: dict[str, Any] = {"found": True}
    if card:
        out["card"] = {k: card.get(k) for k in ("name", "lead_time_days", "lead_time_set_by",
                                                "lead_time_std", "payment_terms", "active")
                       if k in card}
    if score:
        out["performance"] = score
    else:
        out["performance"] = None
        out["note"] = "No receptions recorded for this supplier yet: real lead time and reliability are unknown."
    if alert:
        out["lead_time_alert"] = alert
    out["products"] = products[:15]
    out["products_total"] = len(products)
    out["overdue_orders"] = overdue[:10]
    return out


def _value_fields(p: dict) -> dict:
    """An order's value with whether it is the whole order. When some ordered
    line is left out of `total_value` (no unit cost, or a foreign currency with
    no rate) the figure is a floor and the model must say "at least" — the same
    rule as /pedidos (value_completeness)."""
    return {
        "total_value": p.get("total_value"),
        "total_value_is_floor": (p.get("total_value") is not None
                                 and p.get("total_value_complete") is False),
        "lines_without_cost": int(p.get("lines_without_cost") or 0),
        "lines_unconverted": int(p.get("fx_unconverted_lines") or 0),
    }


def list_purchase_orders(data: AccountData, args: dict) -> dict:
    from backend.inventory.roi_service import format_po_number
    status = (args.get("status") or "open").lower()
    if status not in ("open", "overdue", "all"):
        raise ToolInputError("status must be open, overdue or all")
    limit = _clamp(args.get("limit"), 10, 1, 30)
    overdue_ids = {o.get("po_log_id") for o in data.overdue_pos}
    rows = data.po_history
    if status == "open":
        rows = [p for p in rows if p.get("reception_status") in ("pending", "partial")]
    elif status == "overdue":
        rows = [p for p in rows if p.get("id") in overdue_ids]
    out = []
    for p in rows[:limit]:
        out.append({
            "reference": format_po_number(p.get("po_number"), p.get("id")),
            "reception_status": p.get("reception_status"),
            "sku_count": p.get("sku_count"), "total_units": p.get("total_units"),
            **_value_fields(p),
            "created": str(p.get("generated_at") or "")[:10],
            "sent": str(p.get("sent_at") or "")[:10] or None,
            "overdue": p.get("id") in overdue_ids,
        })
    return {"status": status, "orders": out, "total": len(rows),
            "overdue_lines": [o for o in data.overdue_pos if o.get("po_log_id") in {p.get("id") for p in rows[:limit]}]}


def get_purchase_order(data: AccountData, args: dict) -> dict:
    from backend.inventory.roi_service import format_po_number
    ref = str(args.get("reference") or "").strip()
    digits = re.sub(r"\D", "", ref)
    po = None
    for p in data.po_history:
        if ref and (ref == p.get("id") or ref.upper() == format_po_number(p.get("po_number"), p.get("id"))):
            po = p
            break
        if digits and p.get("po_number") is not None and int(digits) == int(p["po_number"]):
            po = p
            break
    if not po:
        return {"found": False, "reference": ref,
                "note": "No order with that reference among the latest 50. Call list_purchase_orders."}
    detail = data.po_items(po["id"])
    lines = detail.get("items") or detail.get("lines") or []
    return {
        "found": True,
        "reference": format_po_number(po.get("po_number"), po.get("id")),
        "reception_status": po.get("reception_status"),
        "created": str(po.get("generated_at") or "")[:10],
        "sent": str(po.get("sent_at") or "")[:10] or None,
        **_value_fields(po),
        "lines": [{k: l.get(k) for k in ("sku", "display_name", "supplier", "final_qty",
                                          "received_qty", "unit_cost", "warehouse", "status")
                   if l.get(k) is not None} for l in lines[:25]],
        "overdue": [o for o in data.overdue_pos if o.get("po_log_id") == po["id"]],
        "link": "/pedidos",
    }


def list_committed_demand(data: AccountData, args: dict) -> dict:
    ledger = data.committed_demand  # the read happens here, so `missing` is filled below
    if "committed_demand" in data.missing:
        return {"error": "Customer commitments could not be read right now. "
                         "Tell the user they are unavailable; do not say there are none."}
    limit = _clamp(args.get("limit"), 15, 1, 40)
    customer = _norm(args.get("customer"))
    sku = _norm(args.get("sku"))
    items = list(ledger.get("items") or [])
    if customer:
        items = [i for i in items if customer in _norm(i.get("customer"))]
    if sku:
        items = [i for i in items if sku == _norm(i.get("sku"))]
    if args.get("at_risk_only"):
        items = [i for i in items if i.get("at_risk")]
    keep = ("sku", "customer", "delivery_date", "quantity", "probability", "warehouse_id",
            "overdue", "at_risk", "shortfall", "latest_safe_order_date", "order_date_passed",
            "on_top_of_base")
    out: dict[str, Any] = {
        "total_matching": len(items),
        "items": [{k: i.get(k) for k in keep if k in i} for i in items[:limit]],
        "by_customer": list(ledger.get("by_customer") or [])[:15],
        "note": ("at_risk=null means the product has no stock recorded, so nobody can say "
                 "whether it is covered. shortfall is units short after stock and incoming, "
                 "earliest delivery date first."),
    }
    if not items:
        out["note"] = ("No open commitment matches." if (customer or sku or args.get("at_risk_only"))
                       else "No open customer commitments are recorded.")
    return out


def get_recent_activity(data: AccountData, args: dict) -> dict:
    limit = _clamp(args.get("limit"), 10, 1, 30)
    return {"items": [{"when": str(a.get("created_at") or "")[:16], "action": a.get("action"),
                       "status": a.get("status"), "resource": a.get("resource")}
                      for a in data.activity(limit)]}


# ── The analysis screens (2026-11-10) ────────────────────────────────────────
#
# Voice mode's "know any figure the app shows without going there". Each tool
# reads the same GET its screen reads (through AccountData) and passes its
# figures on as they are — a percentage the screen derives is derived by the
# screen's own rule, never a second formula.

_SCOPE_REFUSED = "warehouse_scope_company_totals"


def _unavailable(data: AccountData, key: str, what: str) -> dict | None:
    """The error a tool returns when its read failed, naming why. None when
    the read worked. A refusal for a warehouse-scoped user is said as such —
    the screen refuses the same figure — never as "there is none"."""
    code = data.missing.get(key)
    if not code:
        return None
    if code == _SCOPE_REFUSED:
        return {"error": f"{what} are company-wide totals, and this user only has access to "
                         "some warehouses: the screen does not show them to this user either. "
                         "Say so; do not estimate them."}
    return {"error": f"{what} could not be read right now ({code}). Tell the user they are "
                     "unavailable; do not say there are none."}


def _pick(d: dict | None, keys: tuple[str, ...]) -> dict:
    return {k: _round(d.get(k)) if isinstance(d.get(k), float) else d.get(k)
            for k in keys if d and d.get(k) is not None}


_RUN_KEYS = ("session_id", "name", "status", "dataset_name", "horizon", "granularity",
             "sku_count", "models", "is_backtest", "backtest_holdout_periods",
             "failure_reason")

# What a run's `accuracy` is, said wherever a tool hands it out. Production's
# model (2026-11-13) read a bare "accuracy": 0.95 as "the forecast is 95%
# accurate against real sales" on a tenant with no real sales in the forecast
# period at all: the field's NAME has to carry when it was measured.
TRAINING_ACCURACY_MEANING = (
    "accuracy_at_training is 1 - mean WAPE of each product's champion model, a fraction, "
    "measured WHEN THE RUN WAS TRAINED on a held-out slice of its own past sales. It is NOT "
    "how the forecast did against the real sales that came after it: never call it a "
    "comparison with real sales, and when you say it, say it was measured at training.")


def _run_row(s: dict, active_id: str | None) -> dict:
    row = _pick(s, _RUN_KEYS)
    if s.get("accuracy") is not None:
        row["accuracy_at_training"] = _round(s["accuracy"])
    row["created"] = str(s.get("created_at") or "")[:10]
    if s.get("session_id") == active_id:
        row["active"] = True
    if s.get("archived_at"):
        row["archived"] = True
    return row


def list_forecast_runs(data: AccountData, args: dict) -> dict:
    """/historial: the forecast runs, newest first; which one planning uses,
    and how that one is doing against the sales that arrived after it."""
    limit = _clamp(args.get("limit"), 8, 1, 20)
    name = _norm(args.get("name"))
    active_id = data.planning.get("active_session_id")
    runs = data.session_library(archived="active", limit=20)
    failed = _unavailable(data, "session_library:active:False:20", "Forecast runs")
    if failed:
        return failed
    if name:
        runs = [s for s in runs if name in _norm(s.get("name")) or name in _norm(s.get("dataset_name"))]
    out: dict[str, Any] = {
        "active_session_id": active_id,
        "runs": [_run_row(s, active_id) for s in runs[:limit]],
        "total": len(runs),
        "note": TRAINING_ACCURACY_MEANING,
    }
    tracking = data.accuracy_tracking if active_id else {}
    if tracking:
        reading = _pick(tracking, (
            "status", "baseline_wape", "realised_wape", "degradation_pct", "bias",
            "n_points", "n_skus", "compared_from", "compared_to"))
        try:
            realised = float(tracking["realised_wape"])
        except (KeyError, TypeError, ValueError):
            realised = math.nan
        if math.isfinite(realised):
            # Said as a fraction, like accuracy_at_training, so the two read alike
            # and the model never has to subtract one from 1 itself.
            reading["accuracy_vs_real_sales"] = _round(max(0.0, 1 - realised))
        reading["meaning"] = (
            "The active run's forecast graded against the real sales that came after it "
            "(compared_from..compared_to): realised_wape and accuracy_vs_real_sales are that "
            "comparison; baseline_wape is its error at training.")
        out["active_run_tracking"] = reading
    elif active_id:
        out["active_run_vs_real_sales"] = (
            "Not in this result: no reading of the active run against sales that came after "
            "it is stored. accuracy_at_training is not that comparison. For how the forecast "
            "is doing against real sales, call get_backtest.")
    if not runs:
        out["note"] = "No forecast run matches." if name else "No forecast has been trained yet."
    return out


def _backtest_session(data: AccountData, ref: str) -> dict | None:
    runs = data.session_library(archived="all", completed_only=True, limit=50)
    if ref:
        ref_n = _norm(ref)
        exact = [s for s in runs if s.get("session_id") == ref or _norm(s.get("name")) == ref_n]
        if exact:
            return exact[0]
        hits = [s for s in runs if ref_n in _norm(s.get("name"))]
        return hits[0] if len(hits) == 1 else None
    backtests = [s for s in runs if s.get("is_backtest")]
    if backtests:
        return backtests[0]
    active = data.planning.get("active_session_id")
    return next((s for s in runs if s.get("session_id") == active), None) or (runs[0] if runs else None)


_FVA_STATUS_NOTE = {
    "no_later_upload": "No sales file uploaded after this run reaches its forecast period yet.",
    "no_overlap": "The later sales do not overlap the forecast period.",
    "no_matching_series": "The later sales have none of this run's products.",
    "no_forecast": "This run stored no forecast to compare.",
}


def get_backtest(data: AccountData, args: dict) -> dict:
    """/precision: a run's forecast against what actually sold — for a back-test,
    the periods it held out. Pooled error and verdict, then the products."""
    ref = str(args.get("session") or "").strip()
    run = _backtest_session(data, ref)
    if not run:
        failed = _unavailable(data, "session_library:all:True:50", "Forecast runs")
        if failed:
            return failed
        names = [s.get("name") for s in data.session_library(
            archived="all", completed_only=True, limit=50)[:10]]
        return {"found": False, "query": ref or None, "completed_runs": names,
                "note": "No single completed run matches." if ref else "No completed forecast run yet."}
    sid = run["session_id"]
    fva = data.forecast_vs_actual(sid)
    failed = _unavailable(data, f"forecast_vs_actual:{sid}", "The comparison with real sales")
    if failed:
        return failed
    out: dict[str, Any] = {
        "found": True, "session_id": sid, "session_name": run.get("name"),
        "is_backtest": bool(fva.get("is_backtest") or run.get("is_backtest")),
        "holdout_periods": fva.get("backtest_holdout_periods") or run.get("backtest_holdout_periods"),
        "status": fva.get("status"), "frequency": fva.get("target_freq"),
        "forecast_from": fva.get("forecast_from"), "forecast_to": fva.get("forecast_to"),
    }
    src = fva.get("source") or {}
    if src:
        out["compared_against"] = _pick(src, ("name", "first_date", "last_date"))
    if fva.get("status") in _FVA_STATUS_NOTE:
        out["note"] = _FVA_STATUS_NOTE[fva["status"]]
    result = fva.get("result") or {}
    agg = result.get("aggregate") or {}
    if agg:
        out["overall"] = {**_pick(agg, ("n_skus", "n_points", "wape", "mape", "bias",
                                        "total_forecast", "total_actual")),
                          "verdict": _pick(agg.get("verdict"), ("level", "direction"))}
        out["bias_meaning"] = "bias > 0: the forecast ran HIGH; < 0: it ran LOW."
    skus = [s for s in (result.get("skus") or []) if isinstance(s, dict)]
    keys = ("sku", "n_points", "wape", "mape", "bias", "total_forecast", "total_actual")
    sku_ref = str(args.get("sku") or "").strip()
    if sku_ref and skus:
        codes = tuple(str(s.get("sku")) for s in skus)
        code = _resolve_sku(data, sku_ref, codes)
        row = next((s for s in skus if str(s.get("sku")) == code), None)
        if row:
            out["product"] = {**_pick(row, keys), "display_name": _display_name(data, code),
                              "points": [_pick(p, ("date", "forecast", "actual"))
                                         for p in (row.get("points") or [])[:12]]}
        else:
            out["product"] = None
            out["product_note"] = "That product is not among the compared products of this run."
    elif skus:
        rated = sorted((s for s in skus if s.get("wape") is not None), key=lambda s: float(s["wape"]))
        out["worst_products"] = [_pick(s, keys) for s in rated[::-1][:5]]
        out["best_products"] = [_pick(s, keys) for s in rated[:3]]
    out["compared_with_real_sales"] = bool(agg or skus)
    if not agg and not skus:
        # Measured on production's model (2026-11-12): with nothing graded, "which
        # product is forecast worst" was answered "no tengo datos" and no figure
        # at all, though the run's accuracy at training was one call away.
        # 2026-11-13: and "how are sales against the forecast" was then answered
        # with that training figure as if it were the comparison.
        if run.get("accuracy") is not None:
            out["accuracy_at_training"] = _round(run["accuracy"])
        out["nothing_graded"] = (
            "There are no real sales in this run's forecast period to compare with yet: the "
            "forecast has NOT been compared with real sales, so nobody can say how it is doing "
            "against them, and none can be named the worst or best forecast product. Say that "
            "first, in one sentence, as a fact about the data ('no product has real sales to "
            "compare with yet'), not as something you cannot do. Then, as the closest figure, "
            "you may give accuracy_at_training, saying it "
            "was measured when the forecast was trained (on a held-out slice of its own past "
            "sales), never as a result against real sales; or one product's WAPE from "
            "get_forecast.")
    others = [s.get("name") for s in data.session_library(archived="all", completed_only=True, limit=50)
              if s.get("is_backtest") and s.get("session_id") != sid][:5]
    if others:
        out["other_backtests"] = others
    return out


def get_impact(data: AccountData, args: dict) -> dict:
    """/impacto's headline: what the purchase orders added up to, all time and
    month by month."""
    summary = data.roi
    failed = _unavailable(data, "roi", "Impact figures")
    if failed:
        return failed
    monthly = data.roi_monthly
    out = {
        # First, before any figure: production's model (2026-11-12/13) answered
        # "how much have we saved with StockAI" with ordered_value, the orders'
        # COST, whichever routing line it was given. roi_service computes no
        # "saved" headline on purpose (its module notes say why).
        "not_savings": (
            "No figure here is money saved. ordered_value and total_value are what the purchase "
            "orders placed through StockAI cost: money spent, not saved. capital_freed is a "
            "measured drop in overstock value during a month, which StockAI does not claim as "
            "its doing. StockAI computes no 'money saved' figure. Asked what was saved, say "
            "there is no such figure, do not quote ordered_value or total_value in that answer "
            "(not even next to 'it is not a saving'), and call get_what_if: it replays recent "
            "sales with StockAI's policy vs a simple rule (lost sales, capital tied up), the "
            "closest answer."),
        "all_time": _pick(summary, (
        "total_pos_generated", "urgent_lines_ordered", "total_units_ordered", "ordered_value",
        "ordered_value_complete", "ordered_lines_without_cost", "total_suggested",
        "total_approved", "total_rejected", "adoption_rate", "first_po_at", "last_po_at",
        "pos_this_month", "pos_last_month")),
        "months": [_pick(m, ("month", "pos_count", "urgent_lines_ordered", "total_value",
                             "total_value_complete", "adoption_rate", "capital_freed",
                             "capital_freed_status")) for m in monthly[-6:]],
        "note": ("adoption_rate is a fraction of suggested lines that were ordered. When "
                 "ordered_value_complete is false the value is a floor: say 'at least'.")}
    return out


def get_what_if(data: AccountData, args: dict) -> dict:
    """/impacto's what-if: the last months of real sales replayed with StockAI's
    policy and with a simple rule, set against what the records show."""
    months = _clamp(args.get("months"), 6, 1, 12)
    w = data.what_if(months)
    failed = _unavailable(data, "what_if", "The what-if replay")
    if failed:
        return failed
    side = ("skus", "total_demand", "units_short", "fill_rate", "lost_sales_value",
            "stockout_buckets", "avg_inventory", "capital_tied_up", "orders_placed",
            "units_ordered")
    if w.get("status") != "ok":
        return {"status": w.get("status"), "max_months": w.get("max_months"),
                "note": "The replay could not run for this reason; say it, do not estimate."}
    actual = w.get("actual") or {}
    return {
        "status": "ok", "months": months, "grain": w.get("grain"),
        "window": w.get("window"), "skus_simulated": w.get("skus_simulated"),
        "stockai_policy": _pick(w.get("stockai"), side),
        "simple_rule": _pick(w.get("simple_rule"), side),
        "observed": ({"skus": w.get("actual_skus"),
                      "observed": _pick(actual.get("observed"), side),
                      "stockai_on_same_skus": _pick(actual.get("stockai"), side)}
                     if actual else None),
        # "How much would I have saved" has no single figure: the screen sets the
        # sides next to each other. The model subtracted them ("151 mil", which
        # appears nowhere) on production's model, 2026-11-12.
        # The fields arrive as bare numbers. On production's model avg_inventory
        # (units) was read out as colones, and "how many sales did I lose" was
        # answered with the SIMULATED StockAI side's lost sales as if they were
        # the user's own (eval, 2026-11-13). Each figure's unit and each side's
        # nature are therefore stated with the data.
        "field_units": {
            "total_demand": "units demanded in the window",
            "units_short": "units of demand that could not be served",
            "fill_rate": "fraction of demand served (0.996 = 99.6%)",
            "lost_sales_value": "money, in the account's currency: sale price of the units short",
            "stockout_buckets": "number of periods with a stockout",
            "avg_inventory": "UNITS on hand on an average period, summed over products. Never money",
            "capital_tied_up": "money, in the account's currency: average stock value at unit cost",
            "orders_placed": "number of purchase orders",
            "units_ordered": "units",
        },
        "sides": (
            f"stockai_policy and simple_rule are SIMULATED: the last {months} months of real sales "
            "replayed with each policy. They are not what happened. What the records show really "
            "happened is observed.observed, only for observed.skus products (null when no record "
            "covers the window). Asked what the user actually lost, had or spent, answer from "
            "observed.observed; if it has no such figure, say the records do not show it, and give "
            "a simulated figure only labelled as what StockAI's policy would have had. Always say "
            f"the window ({months} months)."
        ),
        "note": ("A simulation over recorded sales with stated assumptions, not a promise. "
                 "Money totals cover only products with a price. "
                 "There is no 'saved' figure: compare the sides with each figure as written "
                 "(e.g. capital tied up with StockAI's policy vs with the simple rule); never "
                 "subtract them."),
    }


def list_supplier_scorecard(data: AccountData, args: dict) -> dict:
    """/proveedores' scorecard: every supplier with receptions, real lead time
    against declared, on-time and fill rate."""
    limit = _clamp(args.get("limit"), 12, 1, 30)
    rows = data.scorecard
    failed = _unavailable(data, "scorecard", "Supplier scorecards")
    if failed:
        return failed
    keep = ("supplier", "n_receptions", "lead_time_real_min", "lead_time_real_max",
            "lead_time_real_avg", "lead_time_declarado", "deviation_days", "on_time_rate",
            "fill_rate", "promise_kept_rate", "purchased_value", "purchased_value_complete",
            "last_reception")
    return {"suppliers": [_pick(r, keep) for r in rows[:limit]], "total": len(rows),
            "note": ("lead_time_declarado is the declared lead time in days; rates are "
                     "fractions. Only suppliers with at least one reception are scored."
                     if rows else "No reception recorded yet: no supplier can be scored.")}


def get_data_status(data: AccountData, args: dict) -> dict:
    """/archivos and the freshness strip: which sales files and connections the
    account has, how old the data behind the forecast is, and sync state."""
    src = data.data_sources
    failed = _unavailable(data, "data_sources", "Data sources")
    if failed:
        return failed
    items = [_pick(s, ("name", "source_type", "connection_status", "original_filename",
                       "row_count", "column_count", "uploaded_at", "updated_at"))
             for s in (src.get("items") or [])[:12]]
    fr = data.freshness
    out: dict[str, Any] = {"sources": items, "total_sources": src.get("total", len(items))}
    if fr:
        out["freshness"] = {"semaphore": fr.get("semaphore"),
                            "degraded_by": fr.get("degraded_by"),
                            "sales": _pick(fr.get("sales"), ("session_name", "trained_at",
                                                             "age_days", "state")),
                            "stock": _pick(fr.get("stock"), ("updated_at", "age_days", "state",
                                                             "tracked_skus"))}
    syncs = data.sales_syncs
    if syncs:
        out["sales_syncs"] = [_pick(s, ("source_name", "enabled", "status", "running", "latest_date", "last_run_at",
                                        "last_ok_at", "last_error_code", "next_run_at"))
                              for s in syncs[:5]]
    return out


def get_usage_limits(data: AccountData, args: dict) -> dict:
    """/mi-cuenta (usage and limits): the plan tier, each ceiling and how much of it is used."""
    e = data.entitlements
    failed = _unavailable(data, "entitlements", "Plan limits")
    if failed:
        return failed
    limits, usage = e.get("limits") or {}, e.get("usage") or {}
    return {
        "tier": e.get("tier"), "read_only": e.get("read_only"),
        "trial": e.get("trial"),
        "ceilings": [{"limit": k, "max": v, "used": usage.get(k)} for k, v in limits.items()],
        "paid_features": e.get("features"),
        # An unlimited ceiling answered alone ("sin límite") left out what the
        # user has today (production 2026-11-12).
        "note": "max null means no ceiling on this plan: say so, and how many are used.",
    }


def list_demand_plans(data: AccountData, args: dict) -> dict:
    """/plan-de-demanda: the frozen demand plan versions and their sign-off."""
    limit = _clamp(args.get("limit"), 8, 1, 20)
    plans = data.demand_plans
    failed = _unavailable(data, "demand_plans", "Demand plans")
    if failed:
        return failed
    items = plans.get("items") or []
    return {"plans": [_pick(p, ("name", "status", "session_name", "granularity", "first_period",
                                "last_period", "horizon_periods", "sku_count", "totals",
                                "created_at", "created_by_name")) for p in items[:limit]],
            "total": len(items),
            "note": None if items else "No demand plan version has been frozen."}


def get_app_guide(data: AccountData, args: dict) -> dict:
    """Where and how a task is done in the app (`app_map.guide`): the screen,
    the button that starts it, what it opens and who may do it. Reads no
    account data — it is the app's own map."""
    from backend.assistant import app_map
    topic = str(args.get("topic") or "").strip()
    if not topic:
        raise ToolInputError("topic is required: the task in the user's words")
    lang = getattr(data, "language", None)
    role = getattr(getattr(data, "user", None), "role", None) or "viewer"
    matches = app_map.guide(topic[:200], lang, role)
    if not matches:
        return {"matches": [], "note": "No screen of the app matches that task. Say so; do not "
                                       "guess a screen."}
    return {"matches": matches, "role": role,
            "note": "Name the screen and the exact button label (in quotes) the user presses, "
                    "then what it asks for. Labels are exactly what the screen shows."}


# ── The catalogue ────────────────────────────────────────────────────────────

_PRODUCT_ARG = {"type": "string", "description": "SKU code or product name as the user wrote it."}

TOOLS: tuple[Tool, ...] = (
    Tool("find_products",
         "Search this account's products by name, SKU, category or supplier. Use it "
         "when the user names a product loosely and you need its SKU.",
         {"type": "object", "properties": {
             "query": {"type": "string", "description": "Words to search for."},
             "limit": {"type": "integer", "minimum": 1, "maximum": 25}},
          "required": ["query"], "additionalProperties": False},
         find_products),
    Tool("get_product",
         "One product's live stock-signal row: stock, cover, signal, recommended order, "
         "supplier and lead time (with where each assumption came from), plus why.",
         {"type": "object", "properties": {"sku": _PRODUCT_ARG},
          "required": ["sku"], "additionalProperties": False},
         get_product),
    Tool("get_forecast",
         "A product's forecast as the Forecasts screen shows it: the winning (champion) model "
         "its orders come from with its error (WAPE, accuracy %), every model compared ranked "
         "best first, the horizon, the forecast for the next periods and recent actual sales "
         "(recent_actuals: what the product really sold in its latest periods - the answer to "
         "'how much did X sell lately').",
         {"type": "object", "properties": {"sku": _PRODUCT_ARG},
          "required": ["sku"], "additionalProperties": False},
         get_forecast),
    Tool("list_products",
         "Products filtered by stock signal and/or supplier, most urgent first. "
         "Signals: PEDIR_YA (order now), PEDIR_PRONTO (order soon), OK, SOBRESTOCK, "
         "SIN_DATOS (no stock on record: unknown, not safe). Use signal PEDIR_YA for 'what do I "
         "order today' and PEDIR_PRONTO for 'what do I order this week'.",
         {"type": "object", "properties": {
             "signal": {"type": "string", "enum": list(_SIGNALS)},
             "supplier": {"type": "string"},
             "limit": {"type": "integer", "minimum": 1, "maximum": 40}},
          "additionalProperties": False},
         list_products),
    Tool("get_supplier",
         "A supplier's card, real performance learned from receptions (lead time, on-time "
         "rate, fill rate), lead-time alerts, the products it supplies and overdue orders. Use "
         "it for 'how long does X take to deliver' and 'is X punctual'.",
         {"type": "object", "properties": {"name": {"type": "string"}},
          "required": ["name"], "additionalProperties": False},
         get_supplier),
    Tool("list_purchase_orders",
         "Purchase orders: open (pending/partial), overdue, or all recent ones. Use "
         "status=overdue for 'which orders are late'.",
         {"type": "object", "properties": {
             "status": {"type": "string", "enum": ["open", "overdue", "all"]},
             "limit": {"type": "integer", "minimum": 1, "maximum": 30}},
          "additionalProperties": False},
         list_purchase_orders),
    Tool("get_purchase_order",
         "One purchase order by reference (e.g. OC-000012 or 12): lines, quantities, "
         "what was received and whether it is overdue.",
         {"type": "object", "properties": {"reference": {"type": "string"}},
          "required": ["reference"], "additionalProperties": False},
         get_purchase_order),
    Tool("list_committed_demand",
         "Open customer commitments (orders placed months or years ahead): which ones the "
         "stock plus incoming will NOT cover, how many units short, and the latest safe date "
         "to order. Optionally filter by customer, SKU or only the ones at risk.",
         {"type": "object", "properties": {
             "customer": {"type": "string"},
             "sku": {"type": "string"},
             "at_risk_only": {"type": "boolean"},
             "limit": {"type": "integer", "minimum": 1, "maximum": 40}},
          "additionalProperties": False},
         list_committed_demand),
    Tool("get_recent_activity",
         "What this user did recently in StockAI (uploads, orders, receptions, alerts).",
         {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 30}},
          "additionalProperties": False},
         get_recent_activity),
    Tool("list_forecast_runs",
         "The forecast runs (training sessions), newest first: which one planning uses, its "
         "dataset, horizon, granularity, products, models and accuracy at training (measured "
         "when trained, not against real sales), and how the active one is tracking against "
         "later sales when a reading exists.",
         {"type": "object", "properties": {
             "name": {"type": "string", "description": "Part of a run or dataset name."},
             "limit": {"type": "integer", "minimum": 1, "maximum": 20}},
          "additionalProperties": False},
         list_forecast_runs),
    Tool("get_backtest",
         "Forecast vs reality (the Precision screen): a run's forecast graded against sales that "
         "really happened — a back-test's held-out periods by default — with pooled WAPE, bias "
         "and verdict, the worst and best products, or one product's figures. Which product "
         "is forecast worst or best is only known here. For ONE named product's accuracy "
         "('how accurate is X's forecast') call get_forecast first: its WAPE is there even "
         "when no real sales overlap a forecast yet.",
         {"type": "object", "properties": {
             "session": {"type": "string", "description": "Run name or id; default: the latest back-test."},
             "sku": _PRODUCT_ARG},
          "additionalProperties": False},
         get_backtest),
    Tool("get_impact",
         "The Impact screen's figures: purchase orders generated, units and value ordered, "
         "urgent lines ordered, recommendation adoption, all time and per month. Use it for "
         "'what has StockAI done for us'. Its money figures are what the orders COST, never a "
         "saving: for 'how much have we saved' call get_what_if instead.",
         {"type": "object", "properties": {}, "additionalProperties": False},
         get_impact),
    Tool("get_what_if",
         "The Impact screen's what-if: the last months of real sales replayed with StockAI's "
         "policy vs a simple rule vs what the records show (fill rate, units short, lost sales, "
         "average inventory, capital tied up). Use it for 'how much would I have saved' and "
         "'how many sales did I lose to stockouts'.",
         {"type": "object", "properties": {"months": {"type": "integer", "minimum": 1, "maximum": 12}},
          "additionalProperties": False},
         get_what_if),
    Tool("list_supplier_scorecard",
         "Every supplier's scorecard: receptions, real vs declared lead time, on-time rate, "
         "fill rate, promises kept and value purchased. Use it for 'which supplier is the most "
         "punctual / the slowest'.",
         {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 30}},
          "additionalProperties": False},
         list_supplier_scorecard),
    Tool("get_data_status",
         "The sales files and database connections (Data sources screen), how old the sales and "
         "stock behind the forecast are, and the state of automatic sales syncs. Use it for 'is "
         "my data up to date' and 'when did my sales last sync'.",
         {"type": "object", "properties": {}, "additionalProperties": False},
         get_data_status),
    Tool("get_usage_limits",
         "The plan's tier and every usage ceiling (products, users, warehouses, saved forecasts, "
         "API keys, trainings and voice calls per day) with how much of each is used. Use it for "
         "'what plan do I have' and 'how many more products or users can I add'.",
         {"type": "object", "properties": {}, "additionalProperties": False},
         get_usage_limits),
    Tool("list_demand_plans",
         "Frozen demand plan versions: status (draft/submitted/approved), periods, products "
         "and totals.",
         {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 20}},
          "additionalProperties": False},
         list_demand_plans),
    Tool("get_app_guide",
         "Where and how something is done in the StockAI app: which screen, the exact label of "
         "the button that starts it, what that opens and asks for, and who may do it. Call it "
         "for every how / where / can-I question about USING the app (connect a database, "
         "upload sales, add a supplier, receive an order, invite a user, change the plan, "
         "create an API key...). Pass the task in the user's own words.",
         {"type": "object", "properties": {
             "topic": {"type": "string", "description": "The task, in the user's words."}},
          "required": ["topic"], "additionalProperties": False},
         get_app_guide),
)

BY_NAME: dict[str, Tool] = {t.name: t for t in TOOLS}


def openai_specs() -> list[dict]:
    return [t.openai_spec() for t in TOOLS]


@dataclass(frozen=True)
class ToolRun:
    """One tool call's outcome: the text the model reads (capped at
    MAX_RESULT_CHARS), whether it ran, and the result as the handler returned it
    — whole, so what the call was about (`links.derive`) survives a cap that
    cut the text mid-row."""
    text: str
    ok: bool
    result: dict


def call_tool(data: AccountData, name: str, raw_args: str | dict | None) -> ToolRun:
    """Run one tool call.

    Never raises: an unknown name, unparseable arguments or a failing read all
    come back to the model as an error object it can react to, and the caller
    logs them. A name outside the catalogue — `approve_po`, say — runs nothing.
    """
    tool = BY_NAME.get(name)
    if tool is None:
        result = {"error": f"Unknown tool {name!r}. You cannot change anything in "
                           "the account; point the user to the screen that does it."}
        return ToolRun(json.dumps(result), False, result)
    try:
        try:
            args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
        except json.JSONDecodeError:
            args = None
        if not isinstance(args, dict):
            raise ToolInputError("arguments must be a JSON object")
        result = tool.handler(data, args)
        ok = True
    except ToolInputError as exc:
        # Our own sentence about the arguments. Nothing else an exception says is
        # for the model: it would repeat it to the person.
        result, ok = {"error": str(exc)}, False
    except Exception as exc:  # noqa: BLE001 — a read failed; the model must not invent around it
        log.warning("assistant tool %s failed: %s", name, exc, exc_info=exc)
        result, ok = {"error": "The data could not be read. "
                               "Tell the user it is unavailable right now."}, False
    text = json.dumps(result, default=str, ensure_ascii=False)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + ' …"(truncated: narrow the request)"'
    return ToolRun(text, ok, result if isinstance(result, dict) else {})


def run_tool(data: AccountData, name: str, raw_args: str | dict | None) -> tuple[str, bool]:
    """`call_tool` as (JSON result text, ok)."""
    run = call_tool(data, name, raw_args)
    return run.text, run.ok
