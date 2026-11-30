"""The inventory side of a price decision: signal, stock, cost, forecast demand.

Read-only over core. One function so the recommendation, its approval check and
the simulator all see the same facts, and so tests can stand in for it.
"""
from __future__ import annotations

import logging
from typing import Optional

from backend.inventory import dead_capital
from backend.inventory import service as inv
from backend.sessions import planning_service

log = logging.getLogger(__name__)


def load_inventory_context(tenant_id: str, session_id: Optional[str]) -> dict[str, dict]:
    """`{sku: {signal, daily_demand, coverage_days, current_stock, unit_cost,
    sale_price, category, display_name, has_forecast, dead_capital}}`.

    Stock rows without a forecast are included with no demand: the module then
    says "no baseline", it does not guess one.
    """
    out: dict[str, dict] = {}
    if session_id:
        period = (planning_service.period_of_session(tenant_id, session_id)
                  or planning_service.get_planning(tenant_id).get("period", "daily"))
        for row in inv.get_inventory_status(tenant_id, session_id, period=period):
            out[row["sku"]] = {
                "signal": row.get("signal"),
                "daily_demand": row.get("daily_demand") if row.get("has_forecast") else None,
                "coverage_days": row.get("coverage_days"),
                "current_stock": row.get("current_stock"),
                "unit_cost": row.get("unit_cost"),
                "sale_price": row.get("sale_price"),
                "category": row.get("category"),
                "display_name": row.get("display_name"),
                "has_forecast": bool(row.get("has_forecast")),
                "dead_capital": False,
            }
    try:
        for item in dead_capital.get_dead_capital(tenant_id)["items"]:
            ctx = out.setdefault(item["sku"], {
                "signal": None, "daily_demand": None, "coverage_days": None,
                "current_stock": item.get("current_stock"), "unit_cost": item.get("unit_cost"),
                "sale_price": None, "category": item.get("category"),
                "display_name": item.get("display_name"), "has_forecast": False,
            })
            ctx["dead_capital"] = True
    except Exception as exc:  # the dead-capital view is an extra; never block pricing on it
        log.warning("pricing: dead capital unavailable tenant=%s: %s", tenant_id, exc)
    return out
