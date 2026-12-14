"""
Fix round 3 of the Wave A polish (controller ruling), on the MILP's
safety-stock floor and its sizing:

1. a cart bigger than the solver's variable budget keeps the MILP for the SKUs
   that fit (highest forecast value first) and sizes only the rest like the
   Panel, instead of sending everything to the greedy fallback;
2. carrying the cushion on the per-warehouse row does not round the reorder
   point twice;
3. the optimize flow reads the per-warehouse status once;
5. the shortfall says whether it falls before or after the order can arrive.
"""
from dataclasses import replace
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute
from backend.inventory import optimizer_service as opt_svc
from backend.inventory import service as inv_svc
from tests.fixtures.planning_sessions import completed


@pytest.fixture
def test_session(test_session):
    return completed(test_session)


def _forecast(tid, sid, skus, *, per_period=10.0, steps=30):
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "value": per_period,
         "lower": per_period, "upper": per_period}
        for i in range(steps)]}} for sku in skus})


def _plan(tid, sid, horizon_days=14):
    stock_rows = inv_svc.list_stock(tid)
    planning = opt_svc.resolve_planning_inputs(tid, stock_rows)
    inp = opt_svc.build_optimization_input(
        tid, sid, horizon_days, stock_rows=stock_rows, period="daily", planning=planning)
    result = opt_svc.solve(inp)
    return inp, result, opt_svc.serialize_optimization_result(
        inp, result, stock_rows, horizon_days=horizon_days, planning=planning)


def _supplier(tid):
    name = f"Weekly-{uuid4().hex[:6]}"
    execute("INSERT INTO suppliers (tenant_id, name, review_period_days) "
            "VALUES (%s, %s, 7)", (tid, name))
    return name


# 1 ─────────────────────────────────────────────────────────────────────────

def test_a_cart_over_the_variable_budget_keeps_the_milp_for_what_fits(
        test_tenant, test_session):
    """1 warehouse, 14 days, 100 SKUs with a floor: 4 variables per bucket each
    (order, inv, short, below) = 56 a SKU over 14 buckets. The ceiling of 5000
    fits floor(5000 / 56) = 89, so 11 SKUs are Panel-sized: the 11 of lowest
    forecast value (same 10 a day, unit cost 10 + i, so the cheapest ones)."""
    tid, sid = test_tenant["id"], test_session["id"]
    supplier = _supplier(tid)
    skus = [f"BUD-{i:03d}-{uuid4().hex[:4]}" for i in range(100)]
    for i, sku in enumerate(skus):
        inv_svc.upsert_stock(tid, sku, {
            "unit_cost": 10.0 + i, "moq": 1, "warehouse": "principal",
            "current_stock": 0, "lead_time_days": 7, "supplier": supplier})
    _forecast(tid, sid, skus)

    inp, result, out = _plan(tid, sid, 14)

    assert len(inp.skus) == 89
    assert set(inp.skus) == set(skus[11:]), "the cheapest-to-forecast 11 are the ones dropped"
    assert result.status == "optimal", "no 'approximate plan' for a cart that merely is big"
    panel = [o for o in out["orders"] if o["sized_like_panel"]]
    assert {o["sku"] for o in panel} == set(skus[:11])
    assert all(o["panel_reason"] == "size" for o in panel)
    assert out["size_limited_lines"] == 11
    assert out["extended_lines"] == 0
    solved = [o for o in out["orders"] if not o["sized_like_panel"]]
    assert len(solved) == 89


# 2 ─────────────────────────────────────────────────────────────────────────

def test_the_reorder_point_is_rounded_once(test_tenant, test_session, monkeypatch):
    """Fractional case: 0.333 a day over P = 7 lead + 7 review = 14 days is
    4.662; with a 0.0049 cushion the reorder point is round(4.662 + 0.0049, 2)
    = round(4.6669, 2) = 4.67. Rounding the cushion first (0.0) would give
    round(4.662, 2) = 4.66 — the double rounding this guards against."""
    tid, sid, sku = test_tenant["id"], test_session["id"], f"RP-{uuid4().hex[:6]}"
    inv_svc.upsert_stock(tid, sku, {
        "unit_cost": 10.0, "moq": 1, "warehouse": "principal", "current_stock": 1,
        "lead_time_days": 7, "supplier": _supplier(tid)})
    _forecast(tid, sid, [sku], per_period=0.333)
    monkeypatch.setattr(inv_svc, "_safety_stock", lambda *a, **k: 0.0049)
    row = next(r for r in inv_svc.get_inventory_status_by_warehouse(tid, sid)
               if r["sku"] == sku and r["warehouse"] == "principal")
    assert row["reorder_point"] == 4.67
    assert row["safety_stock"] == 0.0   # the display value is rounded on its own


# 3 ─────────────────────────────────────────────────────────────────────────

def test_the_optimize_flow_reads_the_per_warehouse_status_once(
        test_tenant, test_session, client, auth_headers, monkeypatch):
    tid, sid, sku = test_tenant["id"], test_session["id"], f"CALL-{uuid4().hex[:6]}"
    inv_svc.upsert_stock(tid, sku, {
        "unit_cost": 10.0, "moq": 1, "warehouse": "principal", "current_stock": 0,
        "lead_time_days": 7, "supplier": _supplier(tid)})
    _forecast(tid, sid, [sku])
    calls = []
    real = inv_svc.get_inventory_status_by_warehouse

    def spy(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(inv_svc, "get_inventory_status_by_warehouse", spy)
    resp = client.get(f"/api/v1/inventory/optimize?session_id={sid}&horizon_days=14",
                      headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert any(o["sku"] == sku for o in resp.json()["data"]["orders"])
    assert len(calls) == 1


# 5 ─────────────────────────────────────────────────────────────────────────

def test_the_shortfall_names_the_phase_it_falls_in(test_tenant, test_session):
    """No stock, lead 7: the first 7 buckets end at 0, under the cushion, and
    nothing can land yet -> "before_arrival". The plan itself then holds the
    floor. A dip in a bucket after the lead time is "after_arrival": the same
    result with a shortfall written into bucket 9 (> lead 7)."""
    tid, sid, sku = test_tenant["id"], test_session["id"], f"PH-{uuid4().hex[:6]}"
    inv_svc.upsert_stock(tid, sku, {
        "unit_cost": 10.0, "moq": 1, "warehouse": "principal", "current_stock": 0,
        "lead_time_days": 7, "supplier": _supplier(tid)})
    _forecast(tid, sid, [sku])
    inp, result, out = _plan(tid, sid, 14)
    line = next(o for o in out["orders"] if o["sku"] == sku)
    assert line["safety_stock_met"] is False
    assert line["safety_stock_shortfall_phase"] == "before_arrival"

    after = replace(result, floor_shortfalls={
        **result.floor_shortfalls, (sku, "principal", 9): line["safety_stock"] + 1})
    stock_rows = inv_svc.list_stock(tid)
    out2 = opt_svc.serialize_optimization_result(
        inp, after, stock_rows, horizon_days=14,
        planning=opt_svc.resolve_planning_inputs(tid, stock_rows))
    line2 = next(o for o in out2["orders"] if o["sku"] == sku)
    assert line2["safety_stock_shortfall"] == line["safety_stock"] + 1
    assert line2["safety_stock_shortfall_phase"] == "after_arrival"
