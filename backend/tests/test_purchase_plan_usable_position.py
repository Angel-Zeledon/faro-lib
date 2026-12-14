"""
The constrained purchase plan reads the semáforo's inventory position
(supply-chain program, task 8, fix round 1).

`purchase_plan_service.build_lines` built its own position from the SHELF
plus EVERY unit on order: units expiring before they sell counted as
headroom, an order landing after the protection interval held the plan down,
and the "order soon" line measured its days to the reorder point on the
shelf. It now reads the row's `position_qty` — usable on hand + incoming due
within P, Task 1's definition — and falls back to usable + incoming only
when the row carries none.
"""
import math

from backend.inventory import purchase_plan_service as pps

HOLD = 0.2


def _need_row(**kw):
    row = {"sku": "NEED", "signal": "PEDIR_PRONTO", "supplier": "Lacteos", "recommended_qty": 59,
           "calc_explanation": {"daily_demand": 10.0, "antes_moq": 58.1}, "lead_time_days": 7,
           "current_stock": 300.0, "usable_stock": 100.0, "position_qty": 100.0,
           "incoming_qty": 500.0, "unit_cost": 2.0, "moq": 1}
    row.update(kw)
    return row


def _lines(rows):
    lines, _ = pps.build_lines(rows, {}, {}, {}, HOLD, None)
    return {ln.key: ln for ln in lines}


def test_headroom_and_wait_read_the_position_not_the_shelf_plus_every_order():
    line = _lines([_need_row()])["NEED"]
    limit_days = min(7 * 3.0, pps.MAX_COVERAGE_DAYS)
    assert line.max_qty == math.floor(10.0 * (7 + limit_days) - 100.0)
    # (stock left when it lands + the need) / daily: (max(0, 100 - 70) + 59) / 10
    assert math.isclose(line.holding_per_unit, 2.0 * HOLD / 365.0 * (30 + 59) / 10.0)


def test_without_a_position_it_is_usable_plus_incoming():
    line = _lines([_need_row(position_qty=None, incoming_qty=20.0)])["NEED"]
    limit_days = min(7 * 3.0, pps.MAX_COVERAGE_DAYS)
    assert line.max_qty == math.floor(10.0 * (7 + limit_days) - 120.0)


def test_order_soon_measures_days_to_the_reorder_point_on_the_position():
    soon = {"sku": "SOON", "signal": "OK", "supplier": "Lacteos", "recommended_qty": 0,
            "calc_explanation": {"daily_demand": 10.0}, "lead_time_days": 7,
            "current_stock": 300.0, "usable_stock": 100.0, "position_qty": 200.0,
            "incoming_qty": 100.0, "reorder_point": 158.0, "unit_cost": 2.0, "moq": 1}
    line = _lines([_need_row(), soon])["SOON"]
    # (200 - 158) / 10 = 4.2 days: inside the default 14-day joint window.
    # On the shelf it was (300 - 158) / 10 = 14.2 and the line was never offered.
    assert line.early_days == 4.2
    assert line.need_qty == math.ceil(158 + 10 * pps.DEFAULT_JOINT_WINDOW_DAYS - 200)
