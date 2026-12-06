"""Price recommendations, their approval, and the what-if simulator.

The arithmetic is `forecasting_core.pricing`; this module gathers the facts a
decision needs (price, cost, stock signal, forecast demand, competitors, the
company's guard-rails), stores what a person is asked to approve, and, on
approval, records the price in the module's own log. The stock row's sale price
changes ONLY when the company turned that option on.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from forecasting_core.pricing import recommend_price, simulate_price

from backend.activity.events import record_event
from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.inventory import service as inv
from backend.modules.pricing import analysis, context, ledger
from backend.modules.pricing import settings as cfg_svc

log = logging.getLogger(__name__)

MAX_STORED = 1000
URGENT = ("PEDIR_YA", "PEDIR_PRONTO")


def _inputs(sku: str, entry: Optional[dict], ctx: Optional[dict], cfg: dict,
            comp: Optional[dict], logged_price: Optional[float]) -> dict:
    """Everything one SKU's decision rests on, with where each number came from."""
    entry = entry or {}
    ctx = ctx or {}
    eff = analysis.effective(entry) if entry else {
        "elasticity": None, "ci_low": None, "ci_high": None, "source": None,
        "significant": False, "code": "no_analysis_for_sku"}
    own = entry.get("own") or {}
    recent_price = entry.get("recent_price") or own.get("price_last")
    if logged_price:
        price, price_source = logged_price, "price_log"
    elif ctx.get("sale_price"):
        price, price_source = float(ctx["sale_price"]), "sale_price"
    elif recent_price:
        price, price_source = float(recent_price), "sales_file"
    else:
        price, price_source = None, None
    if ctx.get("daily_demand") and ctx["daily_demand"] > 0:
        base, base_source = float(ctx["daily_demand"]), "forecast"
    elif entry.get("recent_units_per_day"):
        base, base_source = float(entry["recent_units_per_day"]), "sales_history"
    else:
        base, base_source = None, None
    units = base
    # The baseline was measured at the recent selling price; at another current
    # price the same curve says what it would be.
    if (base and price and recent_price and eff["elasticity"] is not None
            and abs(price / recent_price - 1) > 0.005):
        units = base * (price / recent_price) ** eff["elasticity"]
    cost = ctx.get("unit_cost")
    return {
        "sku": sku, "elasticity": eff, "current_price": price, "price_source": price_source,
        "unit_cost": float(cost) if cost is not None else None,
        "below_cost": bool(price and cost and price < cost),
        "units_per_day": units, "baseline_units_per_day": base, "baseline_source": base_source,
        "baseline_price": recent_price,
        "signal": ctx.get("signal"), "dead_capital": bool(ctx.get("dead_capital")),
        "current_stock": ctx.get("current_stock"), "coverage_days": ctx.get("coverage_days"),
        "category": ctx.get("category") or entry.get("category_name"),
        "display_name": ctx.get("display_name"),
        "competitor": comp, "settings": {k: cfg[k] for k in cfg_svc.DEFAULTS},
    }


def _decide(inp: dict) -> dict:
    cfg = inp["settings"]
    comp = inp["competitor"]
    eff = inp["elasticity"]
    band = cfg["competitor_band_pct"] if comp else None
    return recommend_price(
        current_price=inp["current_price"], unit_cost=inp["unit_cost"],
        units_per_day=inp["units_per_day"], elasticity=eff.get("elasticity"),
        ci_low=eff.get("ci_low"), ci_high=eff.get("ci_high"),
        signal=inp["signal"], overstock=inp["dead_capital"], current_stock=inp["current_stock"],
        min_margin_pct=cfg["min_margin_pct"], max_step_pct=cfg["max_step_pct"],
        competitor_low=comp["low"] if comp else None, competitor_high=comp["high"] if comp else None,
        competitor_band_pct=band, observed_min=eff.get("price_min"), observed_max=eff.get("price_max"),
        target_coverage_days=cfg["target_coverage_days"])


def _gather(tenant_id: str) -> tuple[dict, dict, dict, dict, dict]:
    head = analysis.require_analysis(tenant_id)
    entries = analysis._load_entries(tenant_id)
    ctx = context.load_inventory_context(tenant_id, head["session_id"])
    return (head, entries, ctx, ledger.competitor_summary(tenant_id), ledger.latest_logged_prices(tenant_id))


def _row(r: dict) -> dict:
    return {**r, "payload": r["payload"]}


def generate(tenant_id: str, user_id: str) -> dict:
    """Compute a suggestion for every SKU and store the actionable ones for a
    person to approve. Earlier open suggestions are superseded: a list of
    stale prices is worse than none."""
    head, entries, ctx, comps, logged = _gather(tenant_id)
    cfg = cfg_svc.get(tenant_id)
    made, holds = [], {}
    for sku, entry in entries.items():
        inp = _inputs(sku, entry, ctx.get(sku), cfg, comps.get(sku), logged.get(sku))
        rec = _decide(inp)
        if rec["action"] == "hold":
            holds[rec["code"]] = holds.get(rec["code"], 0) + 1
            continue
        made.append((sku, inp, rec))
    made.sort(key=lambda t: -abs(t[2]["delta"]["margin"]))
    made = made[:MAX_STORED]
    with transaction() as conn:
        query("UPDATE pricing_recommendations SET status = 'superseded', decided_at = NOW() "
              "WHERE tenant_id = %s AND status = 'proposed'", (tenant_id,), conn=conn)
        for sku, inp, rec in made:
            query(
                """INSERT INTO pricing_recommendations
                   (tenant_id, sku, session_id, action, current_price, recommended_price, payload, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                (tenant_id, sku, head["session_id"], rec["action"], inp["current_price"],
                 rec["recommended_price"], json.dumps({"inputs": inp, "result": rec}, default=str),
                 user_id), conn=conn)
    return {"created": len(made), "holds": holds, "skus_considered": len(entries)}


def list_recommendations(tenant_id: str, status: str = "proposed", limit: int = 200) -> list[dict]:
    return [_row(r) for r in query(
        """SELECT * FROM pricing_recommendations WHERE tenant_id = %s AND status = %s
           ORDER BY created_at DESC, sku LIMIT %s""", (tenant_id, status, limit))]


def _get_row(tenant_id: str, rec_id: str, conn=None, lock: bool = False) -> dict:
    row = query_one("SELECT * FROM pricing_recommendations WHERE id = %s AND tenant_id = %s"
                    + (" FOR UPDATE" if lock else ""), (rec_id, tenant_id), conn=conn)
    if not row:
        raise AppError("pricing_recommendation_not_found", "Recommendation not found", status_code=404)
    return row


def _stale_reason(tenant_id: str, rec: dict, cfg: dict) -> Optional[str]:
    """Why an open suggestion no longer holds. The guard-rails are re-run on
    today's facts, not trusted from when it was made."""
    ctx = context.load_inventory_context(tenant_id, rec["session_id"]).get(rec["sku"]) or {}
    price = float(rec["recommended_price"])
    cost = ctx.get("unit_cost")
    if cost is None or cost <= 0:
        return "no_unit_cost"
    if price < cost / max(1 - cfg["min_margin_pct"] / 100.0, 0.01) - 0.005:
        return "below_cost_floor"
    now = ledger.latest_logged_prices(tenant_id).get(rec["sku"]) or ctx.get("sale_price")
    if now is not None and abs(float(now) - float(rec["current_price"])) > 0.005:
        return "price_changed"
    if ctx.get("signal") in URGENT and price < float(rec["current_price"]) - 0.005:
        return "stock_signal"
    return None


def _write_sale_price(tenant_id: str, sku: str, price: float, conn) -> Optional[str]:
    """Put the price on every stock row of the SKU. None when written, else why not."""
    warehouses = inv.list_stock_warehouses(tenant_id, sku, conn=conn)
    if not warehouses:
        return "no_stock_row"
    for wh in warehouses:
        inv.upsert_stock(tenant_id, sku, {"sale_price": price, "warehouse": wh}, conn=conn)
    return None


def approve(tenant_id: str, user_id: str, rec_id: str) -> dict:
    cfg = cfg_svc.get(tenant_id)
    with transaction() as conn:
        rec = _get_row(tenant_id, rec_id, conn=conn, lock=True)
        if rec["status"] != "proposed":
            raise AppError("pricing_recommendation_not_open", "That suggestion was already decided or replaced",
                           status_code=409, params={"status": rec["status"]})
        reason = _stale_reason(tenant_id, rec, cfg)
        if reason:
            raise AppError(f"pricing_stale_{reason}",
                           "The facts changed since this suggestion was made; generate new ones",
                           status_code=409, params={"reason": reason})
        price = float(rec["recommended_price"])
        ledger.record_price(tenant_id, user_id, rec["sku"], price, None, None,
                            source="recommendation", recommendation_id=rec["id"], conn=conn,
                            skip_sku_check=True)
        write_reason = None
        written = False
        if cfg["write_sale_price"]:
            write_reason = _write_sale_price(tenant_id, rec["sku"], price, conn)
            written = write_reason is None
        query("""UPDATE pricing_recommendations SET status = 'approved', decided_by = %s,
                 decided_at = NOW(), sale_price_written = %s WHERE id = %s""",
              (user_id, written, rec["id"]), conn=conn)
    record_event(tenant_id, user_id, "pricing.recommendation_approved", resource=rec["id"],
                 details={"sku": rec["sku"], "price": price})
    if written:
        record_event(tenant_id, user_id, "pricing.sale_price_written", resource=rec["id"],
                     details={"sku": rec["sku"], "price": price})
    return {"recommendation": _row(_get_row(tenant_id, rec_id)), "sale_price_written": written,
            "sale_price_skipped_reason": write_reason if cfg["write_sale_price"] else "option_off"}


def dismiss(tenant_id: str, user_id: str, rec_id: str) -> dict:
    with transaction() as conn:
        rec = _get_row(tenant_id, rec_id, conn=conn, lock=True)
        if rec["status"] != "proposed":
            raise AppError("pricing_recommendation_not_open", "That suggestion was already decided or replaced",
                           status_code=409, params={"status": rec["status"]})
        query("UPDATE pricing_recommendations SET status = 'dismissed', decided_by = %s, "
              "decided_at = NOW() WHERE id = %s", (user_id, rec["id"]), conn=conn)
    return _row(_get_row(tenant_id, rec_id))


def _sku_inputs(tenant_id: str, sku: str) -> tuple[dict, dict]:
    head = analysis.require_analysis(tenant_id)
    entry = analysis.entry_for(tenant_id, sku)
    if entry is None and sku not in ledger.known_skus(tenant_id):
        raise AppError("pricing_sku_not_found", "That product is not in your stock or sales data",
                       status_code=404, params={"sku": sku})
    ctx = context.load_inventory_context(tenant_id, head["session_id"])
    cfg = cfg_svc.get(tenant_id)
    inp = _inputs(sku, entry, ctx.get(sku), cfg, ledger.competitor_summary(tenant_id).get(sku),
                  ledger.latest_logged_prices(tenant_id).get(sku))
    return inp, entry or {}


def sku_detail(tenant_id: str, sku: str) -> dict:
    inp, entry = _sku_inputs(tenant_id, sku)
    return {
        "sku": sku, "inputs": inp, "own": entry.get("own"), "category": entry.get("category"),
        "recommendation": _decide(inp),
        "position": ledger.position(inp["current_price"], inp["competitor"]),
        "competitor_prices": ledger.latest_competitor_prices(tenant_id, sku),
        "price_log": ledger.list_price_log(tenant_id, sku, 50),
    }


def simulate(tenant_id: str, sku: str, new_price, elasticity=None, horizon_days: int = 30) -> dict:
    inp, _entry = _sku_inputs(tenant_id, sku)
    p_new = ledger._price(new_price)
    eff = dict(inp["elasticity"])
    source = eff.get("source")
    if elasticity is not None:
        try:
            e = float(elasticity)
        except (TypeError, ValueError):
            e = 0.0
        if not (-10.0 <= e < 0.0):
            raise AppError("pricing_invalid_elasticity", "The elasticity must be between -10 and 0",
                           status_code=422)
        eff, source = {"elasticity": e, "ci_low": None, "ci_high": None}, "user"
    if eff.get("elasticity") is None:
        raise AppError("pricing_no_elasticity", "This product has no elasticity estimate",
                       status_code=409, params={"code": eff.get("code")})
    if not inp["current_price"] or not inp["units_per_day"]:
        raise AppError("pricing_no_baseline", "There is no current price or demand baseline for this product",
                       status_code=409, params={"sku": sku})
    if not 1 <= int(horizon_days) <= 365:
        raise AppError("pricing_invalid_horizon", "The horizon is 1 to 365 days", status_code=422)
    # A cost of 0 is a cost nobody entered: the recommendation holds on it with
    # `no_unit_cost`, so the simulator must not show the revenue as margin.
    cost = inp["unit_cost"] if inp["unit_cost"] is not None and inp["unit_cost"] > 0 else None
    try:
        out = simulate_price(
            current_price=inp["current_price"], new_price=p_new, unit_cost=cost,
            units_per_day=inp["units_per_day"], elasticity=eff["elasticity"],
            ci_low=eff.get("ci_low"), ci_high=eff.get("ci_high"), current_stock=inp["current_stock"],
            observed_min=eff.get("price_min"), observed_max=eff.get("price_max"),
            horizon_days=int(horizon_days))
    except OverflowError:   # a price so far from today's that the demand curve leaves float range
        raise AppError("pricing_invalid_price", "The price must be a number greater than zero",
                       status_code=422) from None
    comp, band = inp["competitor"], inp["settings"]["competitor_band_pct"]
    if comp and band is not None and p_new > comp["high"] * (1 + band / 100.0):
        out["warnings"].append("above_competitor_band")
    if inp["signal"] in URGENT and p_new < inp["current_price"]:
        out["warnings"].append("discount_on_urgent_stock")
    out["elasticity_source"] = source
    out["inputs"] = {k: inp[k] for k in ("current_price", "price_source", "unit_cost", "units_per_day",
                                         "baseline_source", "signal", "current_stock")}
    out["inputs"]["unit_cost"] = cost
    out["elasticity"] = eff.get("elasticity")
    return out
