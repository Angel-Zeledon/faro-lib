"""
Stock that expires before it can be sold is not available (supply-chain
program, task 8, item 1).

The semáforo judged the SHELF and only capped the order afterwards
(`shelf_life_math.assess`): 300 on hand with 250 of them expiring in 5 days,
selling 10 a day with L = 7 and R = 7, read OK and ordered nothing, while only
100 of those units will ever be sold. The usable stock (on hand minus the
units FEFO says expire first) now drives coverage, the position, the signal
and the quantity; the expiring units are named on the row and in "Ver por qué".

Hand figures for the scenario (supplier declares a 1.1-day lead-time spread,
order cadence 7 days, 95 % cycle service):
    demand over P = 10 x (7 + 7)               = 140
    safety stock  = 1.645 x 10 x 1.1           = 18.1
    usable stock  = 300 - (250 - 5 x 10)        = 100
    order         = 140 + 18.1 - 100 = 58.1     -> 59 (whole units)
    coverage      = 100 / 10 = 10 days < reorder point 15.8 days -> PEDIR_PRONTO
"""
import uuid
from datetime import date, timedelta

import pytest

from backend.db import session_store
from backend.inventory import lot_service as lots
from backend.inventory import service as inv_svc
from backend.inventory import supplier_service as sup_svc
from backend.sessions.service import create_session
from tests.fixtures.planning_sessions import mark_completed


@pytest.fixture
def expiring(test_tenant):
    tid = test_tenant["id"]
    sku = f"EXP-{uuid.uuid4().hex[:6]}"
    supplier = f"Lacteos {uuid.uuid4().hex[:4]}"
    sup_svc.create_supplier(tid, {"name": supplier, "lead_time_std": 1.1,
                                  "review_period_days": 7})
    sid = mark_completed(create_session(tid, "usr_test", f"exp-{uuid.uuid4().hex[:6]}")["id"])
    inv_svc.upsert_stock(tid, sku, {"current_stock": 300.0, "lead_time_days": 7, "moq": 1.0,
                                    "unit_cost": 2.0, "supplier": supplier})
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": (date.today() + timedelta(days=i)).isoformat(), "value": 10.0}
        for i in range(80)]}}})
    return {"tid": tid, "sid": sid, "sku": sku}


def _row(s):
    return next(i for i in inv_svc.get_inventory_status(s["tid"], s["sid"]) if i["sku"] == s["sku"])


def _wh_row(s):
    return next(i for i in inv_svc.get_inventory_status_by_warehouse(s["tid"], s["sid"])
                if i["sku"] == s["sku"] and i["warehouse"] == "principal")


def test_without_lots_300_on_hand_is_ok_and_orders_nothing(expiring):
    row = _row(expiring)
    assert (row["signal"], row["recommended_qty"]) == ("OK", 0.0)
    assert "usable_stock" not in row and "expiring_before_sale_qty" not in row


def test_250_expiring_in_5_days_makes_it_pedir_pronto_for_59(expiring):
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    row = _row(expiring)
    assert row["signal"] == "PEDIR_PRONTO"
    assert row["recommended_qty"] == 59.0
    # The shelf is still 300; what drives the decision is what will sell.
    assert row["current_stock"] == 300.0
    assert row["usable_stock"] == 100.0
    assert row["expiring_before_sale_qty"] == 200.0
    assert row["coverage_days"] == 10.0
    assert row["position_qty"] == 100.0
    # "Ver por qué" adds up: 140 + 18.1 - 300 + 200 = 58.1 -> 59.
    calc = row["calc_explanation"]
    assert calc["current_stock"] == 300.0
    assert calc["expiring_before_sale"] == 200.0
    assert calc["lead_time_demand"] == 140.0
    assert calc["antes_moq"] == pytest.approx(
        calc["lead_time_demand"] + calc["safety_stock"] - 300.0 + 200.0, abs=0.01)
    assert calc["final_qty"] == 59.0


def test_the_per_warehouse_row_reads_the_same_usable_stock(expiring):
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    row = _wh_row(expiring)
    assert (row["signal"], row["recommended_qty"]) == ("PEDIR_PRONTO", 59.0)
    assert row["usable_stock"] == 100.0 and row["expiring_before_sale_qty"] == 200.0


def test_incoming_is_added_to_the_usable_stock_not_the_shelf(expiring):
    """Position = usable on hand + incoming due within P (task 1's position)."""
    from tests.test_inventory_position_signal import _po
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    _po(expiring, 60, generated_days_ago=1)
    row = _row(expiring)
    assert row["position_qty"] == 160.0
    assert row["signal"] == "OK"
    # 140 + 18.1 - 100 - 60 < 0 -> nothing to order
    assert row["recommended_qty"] == 0.0


def test_a_lot_that_sells_in_time_changes_nothing(expiring):
    base = _row(expiring)
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=60), 250, "usr_test")
    row = _row(expiring)
    for key in ("signal", "recommended_qty", "coverage_days", "position_qty", "reorder_point"):
        assert row[key] == base[key], key
    assert row["expiring_before_sale_qty"] == 0.0 and row["usable_stock"] == 300.0


# ── Fix round 1: the optimizer and the sentence read the same usable stock ──

def test_the_optimizer_opens_on_the_semaforos_usable_stock(expiring, client, auth_headers):
    """/planning used to open the MILP on the shelf (300) and planned nothing
    while /hoy said PEDIR_PRONTO 59. Both now read the same usable stock (one
    helper, same lots, same daily demand)."""
    from backend.inventory import optimizer_service as opt_svc
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    wh = _wh_row(expiring)
    inp = opt_svc.build_optimization_input(expiring["tid"], expiring["sid"], horizon_days=30)
    assert inp.stock0[(expiring["sku"], "principal")] == wh["usable_stock"] == 100.0

    # Same opening balance, so the plan buys what the usable stock cannot
    # cover over its 30 days plus the safety stock it must still hold at the
    # end (fix round 2): 300 of demand + 18.1 - 100 usable = 218.1 -> 219
    # (the floor is held in whole units, ceil(18.1) = 19). It planned 0 on
    # the shelf's 300, and 200 before the floor existed.
    plan = client.get(f"/api/v1/inventory/optimize?session_id={expiring['sid']}&horizon_days=30",
                      headers=auth_headers)
    assert plan.status_code == 200, plan.text
    qty = sum(o["qty"] for o in plan.json()["data"]["orders"] if o["sku"] == expiring["sku"])
    assert qty == 219


def test_a_short_horizon_is_extended_to_lead_time_plus_review(expiring, client, auth_headers):
    """Fix round 1 ruling (optimizer horizon): a 7-day request is extended to
    the SKU's reach, L + R = 7 + 7 = 14 days, because the forecast holds 80.
    Fix round 2: the MILP holds the Panel's safety stock (18.1, the per-
    warehouse row's own figure) from the first day an order can land, so it
    buys the Panel's quantity: 10 x 14 + 18.1 - 100 = 58.1 -> 59 (MOQ 1, no
    case pack; the floor is held in whole units, 19, and 140 + 19 - 100 = 59).
    It bought 40 before the floor existed."""
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    plan = client.get(f"/api/v1/inventory/optimize?session_id={expiring['sid']}&horizon_days=7",
                      headers=auth_headers)
    assert plan.status_code == 200, plan.text
    data = plan.json()["data"]
    assert data["effective_horizon_days"] == 14
    line = next(o for o in data["orders"] if o["sku"] == expiring["sku"])
    assert line["sized_like_panel"] is False and line["qty"] == 59
    assert line["qty"] == _row(expiring)["recommended_qty"]
    # Day 7 ends at 100 - 70 = 30 >= 18.1 before anything lands; every later
    # day is held at the floor, so it is met.
    assert line["safety_stock"] == _wh_row(expiring)["safety_stock"] == 18.1
    assert line["safety_stock_met"] is True and line["safety_stock_shortfall"] == 0.0


def test_a_floor_the_lead_time_cannot_reach_is_flagged_on_the_line(
        expiring, client, auth_headers):
    """Fix round 2: the line says when the plan leaves stock under the safety
    stock. With 50 on hand (no lots) and 10 a day the shelf ends day 4 at 10
    (8.1 under 18.1) and days 5..7 at 0, and nothing bought can land before
    day 8 — the supplier's lead time is the cap. Flag: not met, 18.1 under at
    worst.

    Quantity: days 6 and 7 are lost sales in the model (no backorders), so
    from day 8 it buys 7 x 10 + the floor in whole units, 19 = 89."""
    supplier = _row(expiring)["supplier"]
    inv_svc.upsert_stock(expiring["tid"], expiring["sku"], {
        "current_stock": 50.0, "lead_time_days": 7, "moq": 1.0, "unit_cost": 2.0,
        "supplier": supplier})
    plan = client.get(f"/api/v1/inventory/optimize?session_id={expiring['sid']}&horizon_days=7",
                      headers=auth_headers)
    assert plan.status_code == 200, plan.text
    line = next(o for o in plan.json()["data"]["orders"] if o["sku"] == expiring["sku"])
    assert line["sized_like_panel"] is False and line["qty"] == 89
    assert line["safety_stock"] == 18.1
    assert line["safety_stock_met"] is False
    assert line["safety_stock_shortfall"] == 18.1
    # The dip is before any order can land (days 5-7 < lead time 7).
    assert line["safety_stock_shortfall_phase"] == "before_arrival"


def test_a_reach_past_the_forecast_plans_exactly_the_semaforos_59(
        expiring, client, auth_headers):
    """When the forecast is shorter than lead time + review period the horizon
    cannot reach, and the SKU gets the Panel's own quantity: the same 59 /hoy
    shows."""
    session_store.set_forecasts(expiring["tid"], expiring["sid"], {expiring["sku"]: {
        "lightgbm": {"forecast": [
            {"date": (date.today() + timedelta(days=i)).isoformat(), "value": 10.0}
            for i in range(7)]}}})
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    assert _row(expiring)["recommended_qty"] == 59.0
    plan = client.get(f"/api/v1/inventory/optimize?session_id={expiring['sid']}&horizon_days=7",
                      headers=auth_headers)
    assert plan.status_code == 200, plan.text
    line = next(o for o in plan.json()["data"]["orders"] if o["sku"] == expiring["sku"])
    assert line["sized_like_panel"] is True and line["qty"] == 59


def test_the_sentence_counts_the_shelf_and_names_what_expires(expiring):
    lots.create_lot(expiring["tid"], expiring["sku"], "principal", "L1",
                    date.today() + timedelta(days=5), 250, "usr_test")
    p = _row(expiring)["explanation_params"]
    # "Te quedan 300 unidades, de las cuales 200 vencen antes de venderse, y
    # vendes 10 al día, así que te alcanza para 10 días".
    assert p["current_stock"] == 300.0
    assert p["expiring_before_sale"] == 200.0
    assert p["usable_stock"] == 100.0
    assert p["coverage_days"] == 10.0


def test_without_expiring_units_the_sentence_has_no_such_clause(expiring):
    p = _row(expiring)["explanation_params"]
    assert p["current_stock"] == 300.0
    assert "expiring_before_sale" not in p and "usable_stock" not in p
