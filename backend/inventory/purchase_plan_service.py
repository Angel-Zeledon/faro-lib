"""The constrained purchase plan: the Panel's recommendations, fixed the way a
buyer fixes them in Excel, in one optimisation.

The Panel (`service._compute_inventory_status`) recommends one quantity per
product and knows only that product's MOQ. Before that list becomes purchase
orders a buyer still has to: keep it inside the money left in the period
(purchase budgets), round to whole cases, step up to a supplier's price break
when it pays, reach the supplier's minimum order, fit whole containers/trucks,
and bring forward products from the same supplier that will need ordering
soon so they ride the same shipment. This module reads every one of those
numbers from the database and hands them to the engine's
`forecasting_core.business.purchase_constraints.plan_purchases`, which solves
them together and says which constraint bound and what it cost.

What it does NOT do:
  * it changes no recommendation. The Panel's quantity, signal, safety stock
    and reorder point are read, never recomputed (`_safety_stock` and
    `_measured_safety_stock` are consumed through the status rows);
  * it creates no order. The plan is a proposal the buyer applies to the cart;
    the order is written by the same `log_po_generation` as always;
  * it never treats a missing cost as zero (a line a budget scopes with no
    cost is left out and named).

Numbers per line, all from the status row the Panel itself renders:
  need        ceil(calc_explanation.antes_moq): the units needed BEFORE the MOQ
              floor — the MOQ is a constraint here, so the plan can say what it
              added;
  max_qty     the coverage guard price breaks already use
              (`price_break_service`): no more than min(lead time x overstock
              factor, 90 days) of stock once the order lands;
  holding     unit cost x holding rate (the session's business_cfg, 20% a year
              by default, as the optimizer) per day each unit above the need
              waits before it starts selling.
A SOON line is an OK product of a supplier that already has something to
order, which reaches its reorder point within the supplier's review period
(14 days when none is declared, or `window_days`). Its quantity is what the
Panel would recommend at the end of that window — `reorder point + daily
demand x window - position` — ordered now instead.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Optional

from backend.db.connection import query
from backend.errors import AppError
from backend.planning import clock

DEFAULT_JOINT_WINDOW_DAYS = 14
DEFAULT_HOLDING_COST_PCT = 0.20
MAX_COVERAGE_DAYS = 90.0
_ORDER_SIGNALS = ("PEDIR_YA", "PEDIR_PRONTO")


def _pos(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _product_attributes(tenant_id: str, default_warehouse: Optional[str]) -> dict[str, dict]:
    """case_pack / unit volume / unit weight per SKU: the default warehouse's
    row first, else the first row that has the value (they are catalogue
    attributes, typed on whichever row the buyer edited)."""
    rows = query(
        "SELECT sku, warehouse, case_pack, unit_volume_m3, unit_weight_kg FROM inventory_stock "
        "WHERE tenant_id = %s AND (case_pack IS NOT NULL OR unit_volume_m3 IS NOT NULL "
        "OR unit_weight_kg IS NOT NULL) ORDER BY sku, warehouse", (tenant_id,))
    out: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: (r["sku"], r["warehouse"] != default_warehouse,
                                         r["warehouse"] or "")):
        attrs = out.setdefault(r["sku"], {})
        for k in ("case_pack", "unit_volume_m3", "unit_weight_kg"):
            if attrs.get(k) is None and _pos(r.get(k)) is not None:
                attrs[k] = float(r[k])
    return out


def _supplier_terms(tenant_id: str) -> dict[str, dict]:
    rows = query(
        "SELECT id, name, review_period_days, min_order_value, min_order_units, "
        "shipment_capacity_m3, shipment_capacity_kg, shipment_cost "
        "FROM suppliers WHERE tenant_id = %s AND active = TRUE", (tenant_id,))
    return {str(r["name"]).strip().casefold(): r for r in rows if r.get("name")}


def _price_tiers(tenant_id: str) -> dict[tuple[str, str], list]:
    from forecasting_core.business.purchase_constraints import PriceTier
    from backend.inventory import price_break_service as pb_svc
    out: dict[tuple[str, str], list] = {}
    for r in pb_svc.list_price_breaks(tenant_id):
        out.setdefault((r["supplier_id"], r["sku"]), []).append(
            PriceTier(float(r["min_qty"]), float(r["unit_price"])))
    return out


def _holding_pct(tenant_id: str, session_id: str) -> float:
    from backend.db import session_store
    cfg = session_store.get_field(tenant_id, session_id, "business_cfg") or {}
    try:
        pct = float(cfg.get("holding_cost_pct", DEFAULT_HOLDING_COST_PCT))
    except (TypeError, ValueError):
        pct = DEFAULT_HOLDING_COST_PCT
    return pct if math.isfinite(pct) and pct >= 0 else DEFAULT_HOLDING_COST_PCT


def build_lines(rows: list[dict], attrs: dict[str, dict], suppliers: dict[str, dict],
                tiers: dict[tuple[str, str], list], holding_pct: float,
                window_days: Optional[int]) -> tuple[list, dict[str, dict]]:
    """Status rows -> engine lines. Pure (no DB): every input is passed in.
    Returns (lines, {key: the row's display data})."""
    from forecasting_core.business.purchase_constraints import (
        KIND_NEED, KIND_SOON, PlanLine)

    need_suppliers = {
        (r.get("supplier") or "").strip().casefold() for r in rows
        if r.get("signal") in _ORDER_SIGNALS and float(r.get("recommended_qty") or 0) > 0}

    lines = []
    shown: dict[str, dict] = {}
    for r in rows:
        sku = r.get("sku")
        if not sku:
            continue
        signal = r.get("signal")
        supplier = (r.get("supplier") or "").strip() or None
        sup_key = (supplier or "").casefold()
        sup = suppliers.get(sup_key) or {}
        calc = r.get("calc_explanation") or {}
        d_day = float(calc.get("daily_demand") or 0.0)
        lead = float(r.get("lead_time_days") or 0.0)
        # The semáforo's inventory position (task 8): USABLE on hand (the shelf
        # minus what expires before it sells) plus only what lands within the
        # protection interval (Task 1). It drives the headroom, the wait before
        # an extra unit sells and the "order soon" days below; the shelf plus
        # every unit on order counted stock that will spoil and orders that
        # arrive too late. A row without a position (no forecast) falls back to
        # usable + everything on order.
        usable = r.get("usable_stock")
        usable = float(usable if usable is not None else (r.get("current_stock") or 0.0))
        position = r.get("position_qty")
        position = (float(position) if position is not None
                    else usable + max(0.0, float(r.get("incoming_qty") or 0.0)))
        p0 = _pos(r.get("unit_cost"))
        moq = float(r.get("moq") or 1.0)
        a = attrs.get(sku, {})
        supplier_id = r.get("supplier_id") or sup.get("id")
        line_tiers = tuple(tiers.get((supplier_id, sku), [])) if supplier_id else ()

        factor = float(((r.get("signal_thresholds") or {}).get("overstock_factor")) or 3.0)
        limit_days = min(lead * factor, MAX_COVERAGE_DAYS) if lead > 0 else MAX_COVERAGE_DAYS
        max_qty = (math.floor(d_day * (lead + limit_days) - position)
                   if d_day > 0 else None)
        daily_hold = (p0 or 0.0) * holding_pct / 365.0

        if signal in _ORDER_SIGNALS and float(r.get("recommended_qty") or 0) > 0:
            before_moq = calc.get("antes_moq")
            need = (math.ceil(float(before_moq) - 1e-9)
                    if before_moq is not None and float(before_moq) > 0
                    else math.ceil(float(r["recommended_qty"]) - 1e-9))
            # Shelf life already cut the Panel's quantity to what sells before it
            # expires; the plan reads `antes_moq`, so it applies the same cut
            # (absent for every product without a shelf life).
            shelf = calc.get("shelf_life")
            if shelf is not None:
                if float(shelf["capped_qty"]) <= 0:
                    continue
                need = min(need, math.floor(float(shelf["capped_qty"])))
            # Days a unit above the need waits before it starts selling: the
            # stock left when the order lands plus the needed units ahead of it.
            wait = ((max(0.0, position - d_day * lead) + need) / d_day) if d_day > 0 else 365.0
            lines.append(PlanLine(
                key=sku, sku=sku, supplier=supplier, kind=KIND_NEED, signal=signal,
                need_qty=float(need), unit_cost=p0, sale_price=_pos(r.get("sale_price")),
                moq=moq, case_pack=a.get("case_pack"), unit_volume=a.get("unit_volume_m3"),
                unit_weight=a.get("unit_weight_kg"), max_qty=max_qty,
                holding_per_unit=daily_hold * wait, price_tiers=line_tiers))
        elif (signal == "OK" and supplier and sup_key in need_suppliers and d_day > 0
              and r.get("reorder_point") is not None):
            window = float(window_days or sup.get("review_period_days") or DEFAULT_JOINT_WINDOW_DAYS)
            rop = float(r["reorder_point"])
            days_to_rop = (position - rop) / d_day
            if not (0 < days_to_rop <= window):
                continue
            target = math.ceil(rop + d_day * window - position - 1e-9)
            if target <= 0:
                continue
            lines.append(PlanLine(
                key=sku, sku=sku, supplier=supplier, kind=KIND_SOON, signal=signal,
                need_qty=float(target), unit_cost=p0, sale_price=_pos(r.get("sale_price")),
                moq=moq, case_pack=a.get("case_pack"), unit_volume=a.get("unit_volume_m3"),
                unit_weight=a.get("unit_weight_kg"), max_qty=max_qty,
                holding_per_unit=daily_hold * (window + target / d_day),
                early_holding_per_unit=daily_hold * days_to_rop,
                early_days=round(days_to_rop, 1), price_tiers=line_tiers))
        else:
            continue
        shown[sku] = {
            "display_name": r.get("display_name"), "recommended_qty": r.get("recommended_qty"),
            "moq": moq, "case_pack": a.get("case_pack"), "category": r.get("category"),
            "supplier_id": supplier_id,
        }
    return lines, shown


def supplier_terms_for(lines: list, suppliers: dict[str, dict]) -> list:
    from forecasting_core.business.purchase_constraints import SupplierTerms
    out = []
    for name in sorted({ln.supplier for ln in lines if ln.supplier}):
        s = suppliers.get(name.casefold())
        if not s:
            continue
        out.append(SupplierTerms(
            supplier=name, min_order_value=_pos(s.get("min_order_value")),
            min_order_units=_pos(s.get("min_order_units")),
            capacity_volume=_pos(s.get("shipment_capacity_m3")),
            capacity_weight=_pos(s.get("shipment_capacity_kg")),
            shipment_cost=_pos(s.get("shipment_cost")) or 0.0))
    return out


def budget_caps(tenant_id: str, lines: list, shown: dict[str, dict], default_warehouse: str,
                today: date) -> tuple[list, list[dict], list[dict]]:
    """Every active budget running today, as a cap over the lines its scope
    matches. Returns (caps, descriptions, warnings)."""
    from forecasting_core.business.purchase_constraints import BudgetCap
    from backend.inventory import purchase_budget_math as bm
    from backend.inventory import purchase_budget_service as pb

    warnings: list[dict] = []
    caps, described = [], []
    live = [r for r in pb._current_rows(tenant_id)
            if r["active"] and r["period_start"] <= today <= r["period_end"]]
    if not live:
        return caps, described, warnings
    currency = pb._tenant_currency(tenant_id)
    for row in live:
        if row["scope_type"] == "cost_center":
            # A recommendation belongs to no cost center until it is ordered.
            warnings.append({"code": "budget_cost_center_not_applied",
                             "params": {"root_id": row["root_id"]}})
            continue
        if (row.get("currency") or currency) != currency:
            warnings.append({"code": "budget_currency_not_applied",
                             "params": {"root_id": row["root_id"], "currency": row["currency"]}})
            continue
        matcher = bm.scope_matcher(row["scope_type"], pb._scope_names(tenant_id, row))
        keys = frozenset(
            ln.key for ln in lines
            if matcher({"warehouse": default_warehouse, "supplier": ln.supplier,
                        "supplier_id": shown.get(ln.key, {}).get("supplier_id"),
                        "category": shown.get(ln.key, {}).get("category")}))
        free = pb.free_money(tenant_id, row, today)["free"]
        caps.append(BudgetCap(key=row["root_id"], remaining=float(free), line_keys=keys))
        described.append({"root_id": row["root_id"], "scope_type": row["scope_type"],
                          "scope_value": row["scope_value"], "amount": float(row["amount"]),
                          "currency": row["currency"], "free": float(free),
                          "period_start": row["period_start"].isoformat(),
                          "period_end": row["period_end"].isoformat()})
    return caps, described, warnings


def plan(user, session_id: Optional[str] = None, window_days: Optional[int] = None,
         today: Optional[date] = None) -> dict:
    """The constrained plan over the tenant's current recommendations."""
    from forecasting_core.business.purchase_constraints import plan_purchases
    from backend.inventory import optimizer_service as opt_svc
    from backend.inventory import service as svc
    from backend.inventory import warehouse_service as wh_svc
    from backend.sessions import planning_service

    tenant_id = user.tenant_id
    today = today or clock.today()
    period = planning_service.get_planning(tenant_id).get("period", "daily")
    if not session_id:
        session_id = planning_service.resolve_active_session(tenant_id)
        if not session_id:
            raise AppError("no_completed_session", "No completed session for this tenant yet",
                           status_code=400)
    rows = svc.get_inventory_status(tenant_id, session_id, period=period)
    default_wh = wh_svc.get_default_warehouse_name(tenant_id)
    suppliers = _supplier_terms(tenant_id)
    lines, shown = build_lines(rows, _product_attributes(tenant_id, default_wh), suppliers,
                               _price_tiers(tenant_id), _holding_pct(tenant_id, session_id),
                               window_days)
    caps, budgets_described, warnings = budget_caps(tenant_id, lines, shown, default_wh, today)

    with opt_svc.solve_slot():
        result = plan_purchases(lines, supplier_terms_for(lines, suppliers), caps)

    out = result.as_dict()
    for line in out["lines"]:
        line.update(shown.get(line["key"], {}))
    by_root = {b["root_id"]: b for b in budgets_described}
    for b in out["budgets"]:
        b.update(by_root.get(b["key"], {}))
    out["warnings"] = [*warnings, *out["warnings"]]
    out["session_id"] = session_id
    out["window_days"] = window_days
    out["summary"] = {
        "need_lines": sum(1 for ln in out["lines"] if ln["kind"] == "need"),
        "planned_lines": sum(1 for ln in out["lines"] if ln["planned_qty"] > 0),
        "brought_forward": sum(1 for ln in out["lines"]
                               if ln["kind"] == "soon" and ln["planned_qty"] > 0),
        "value": round(sum(ln["value"] or 0.0 for ln in out["lines"]), 2),
        "unknown_cost_lines": sum(1 for ln in out["lines"]
                                  if ln["planned_qty"] > 0 and ln["value"] is None),
        "uncovered_lines": sum(1 for ln in out["lines"] if ln["uncovered_qty"] > 0),
        # Products the semáforo cannot judge (no stock on record): with any of
        # them, an empty plan means "we cannot tell", not "nothing to order".
        "products": len(rows),
        "products_without_stock": sum(1 for r in rows if r.get("signal") == "SIN_DATOS"),
    }
    return out
