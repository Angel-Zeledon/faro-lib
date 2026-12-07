"""Clearance ("Liquidación") view: what dead capital could be cleared at.

Read-only. It writes nothing, stores no suggestion and approves nothing.

For every SKU core's dead-capital list names (`inventory.dead_capital`, the
same window and the same money at cost as that screen), two things:

* the floor economics — the floor price the company's minimum margin allows,
  the deepest discount that keeps it, and what selling every unit at the floor
  would bring back next to the capital at cost. No demand curve is involved,
  so this holds for a SKU that sells nothing;
* a markdown, ONLY when the SKU has a demand baseline above zero and a
  significant elasticity (its own or its category's). It is the module's own
  optimizer (`recommend_price` in overstock mode) with the target coverage set
  to the chosen clearance horizon — never a second optimizer, and never a
  default elasticity standing in for a measured one. Otherwise the row carries
  the optimizer's hold code and no sales promise.
"""
from __future__ import annotations

import logging
from typing import Optional

from forecasting_core.pricing import floor_economics, units_at

from backend.inventory import dead_capital
from backend.modules.pricing import analysis, context, ledger, recommend
from backend.modules.pricing import settings as cfg_svc
from backend.sessions import planning_service

log = logging.getLogger(__name__)

DEFAULT_WEEKS = 8


def _session_and_entries(tenant_id: str) -> tuple[Optional[dict], Optional[dict], Optional[str], dict]:
    """The usable analysis header (None when there is none), the stored header
    as it is (to say why it is unusable), the session whose forecast is the
    demand baseline, and the per-SKU elasticity entries.

    The analysis's own session wins, as on the recommendations tab, so both
    tabs read the same baseline. Without an analysis the active session still
    gives the stock signal and a forecast baseline."""
    head = analysis.header(tenant_id)
    if head and head["status"] == "ok":
        return head, head, head["session_id"], analysis._load_entries(tenant_id)
    return None, head, planning_service.resolve_active_session(tenant_id), {}


def _markdown(inp: dict, weeks: int) -> tuple[Optional[dict], Optional[str]]:
    """The optimizer's markdown for this horizon, or the code that says why none."""
    if inp["signal"] in recommend.URGENT:
        # The semáforo asks to reorder it: a discount is the opposite advice.
        return None, "stock_signal_urgent"
    settings = {**inp["settings"], "target_coverage_days": float(weeks * 7)}
    rec = recommend._decide({**inp, "settings": settings, "dead_capital": True})
    if rec["action"] != "promotion":
        return None, rec["code"]
    eff = inp["elasticity"]
    q0, p0, p = inp["units_per_day"], inp["current_price"], rec["recommended_price"]
    per_day = units_at(q0, p0, p, eff["elasticity"])
    stock = inp["current_stock"] or 0.0
    return {
        "recommended_price": p, "change_pct": rec["change_pct"], "code": rec["code"],
        "units_per_day": per_day,
        # The less elastic end of the interval sells fewer units at a lower price.
        "units_per_day_low": units_at(q0, p0, p, eff["ci_high"]),
        "units_per_day_high": units_at(q0, p0, p, eff["ci_low"]),
        "days_to_clear": stock / per_day if per_day > 0 else None,
        "coverage_days_now": rec.get("coverage_days_now"),
        "promotion_days": rec.get("promotion_days"),
        "extrapolated": rec.get("extrapolated"),
        "bounds": rec.get("bounds"),
    }, None


def clearance(tenant_id: str, window_days: int = dead_capital.DEFAULT_WINDOW_DAYS,
              weeks: int = DEFAULT_WEEKS) -> dict:
    cfg = cfg_svc.get(tenant_id)
    head, raw_head, session_id, entries = _session_and_entries(tenant_id)
    dead = dead_capital.get_dead_capital(tenant_id, window_days=window_days, session_id=session_id)
    ctx = context.load_inventory_context(tenant_id, session_id)
    # Without a session the context has no sale price; the stock row has it.
    stock_rows = dead_capital._aggregated_current_stock(tenant_id)
    comps = ledger.competitor_summary(tenant_id)
    logged = ledger.latest_logged_prices(tenant_id)

    items, holds = [], {}
    total_capital = total_recovery = 0.0
    with_markdown = 0
    for item in dead["items"]:
        sku = item["sku"]
        c = dict(ctx.get(sku) or {})
        if c.get("sale_price") is None:
            c["sale_price"] = (stock_rows.get(sku) or {}).get("sale_price")
        # Units and cost as the dead-capital list states them, so the capital
        # here is the capital on that screen.
        c.update(current_stock=item["current_stock"], unit_cost=item["unit_cost"],
                 signal=c.get("signal") or item.get("signal"), dead_capital=True,
                 category=c.get("category") or item.get("category"),
                 display_name=c.get("display_name") or item.get("display_name"))
        inp = recommend._inputs(sku, entries.get(sku), c, cfg, comps.get(sku), logged.get(sku))
        econ = floor_economics(units=item["current_stock"], unit_cost=item["unit_cost"],
                               min_margin_pct=cfg["min_margin_pct"], current_price=inp["current_price"])
        if econ["code"] == "no_unit_cost":
            markdown, code = None, "no_unit_cost"
        else:
            markdown, code = _markdown(inp, weeks)
        if markdown:
            with_markdown += 1
        else:
            holds[code] = holds.get(code, 0) + 1
        if econ["capital_at_cost"] is not None:
            total_capital += econ["capital_at_cost"]
            total_recovery += econ["recovery_at_floor"]
        eff = inp["elasticity"]
        items.append({
            "sku": sku, "display_name": c.get("display_name"), "category": c.get("category"),
            "supplier": item.get("supplier"), "signal": inp["signal"],
            "days_still": item["days_still"], "days_still_exact": item["days_still_exact"],
            "current_stock": item["current_stock"], "unit_cost": item["unit_cost"],
            "current_price": inp["current_price"], "price_source": inp["price_source"],
            **{k: econ[k] for k in ("floor_price", "capital_at_cost", "recovery_at_floor",
                                    "recovery_vs_capital", "max_discount_pct", "price_below_floor")},
            "baseline_units_per_day": inp["units_per_day"], "baseline_source": inp["baseline_source"],
            "elasticity": {k: eff.get(k) for k in ("elasticity", "ci_low", "ci_high", "source",
                                                   "significant", "price_min", "price_max")},
            "markdown": markdown, "hold_code": code,
        })

    return {
        "window_days": window_days, "weeks": weeks, "target_coverage_days": weeks * 7,
        "min_margin_pct": cfg["min_margin_pct"], "max_step_pct": cfg["max_step_pct"],
        "analysis": ({k: head[k] for k in ("session_id", "computed_at")} if head else None),
        # An analysis that ran but could not estimate (no price column, …) is
        # not "never analysed": the screen says which, with the same code the
        # elasticity tab shows.
        "analysis_status": (raw_head["status"] if raw_head and raw_head["status"] != "ok" else None),
        "items": items, "sku_count": len(items), "with_markdown": with_markdown, "holds": holds,
        "total_capital_at_cost": round(total_capital, 2),
        "total_recovery_at_floor": round(total_recovery, 2),
        "unpriced_sku_count": sum(1 for i in items if i["capital_at_cost"] is None),
        "excluded_no_history": dead["excluded_no_history"],
    }
