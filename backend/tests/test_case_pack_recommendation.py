"""The main recommendation is rounded up to the supplier's whole boxes.

Distributors buy in boxes and sell in units (business audit 2026-12-07). The
box size (`case_pack`) was a product field that only the optional constrained
plan read: the daily recommendation said 37 for a product that ships 24 to a
box, and every line had to be fixed by hand before the order could go out.
"""
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import query_one
from backend.inventory import service as inv_svc
from backend.inventory.service import _calc_recommended
from backend.inventory import shelf_life_math as shelf
from backend.sessions.service import create_session
from backend.tests.test_supplier_review_period import _flat_forecast


class TestCalcRecommendedCasePack:

    def test_need_is_rounded_up_to_whole_boxes(self):
        # 10/day over 15 days = 150 - 113 on hand = 37 -> two boxes of 24.
        assert _calc_recommended(113, 10.0, 0.0, 15, 1, 0.95, case_pack=24) == 48.0
        assert _calc_recommended(113, 10.0, 0.0, 15, 1, 0.95) == 37.0

    def test_an_exact_number_of_boxes_is_not_rounded_again(self):
        assert _calc_recommended(102, 10.0, 0.0, 15, 1, 0.95, case_pack=24) == 48.0

    def test_boxes_apply_after_the_minimum_order(self):
        # Need 37, minimum 50, boxes of 24 -> 72 (the minimum is not a box multiple).
        assert _calc_recommended(113, 10.0, 0.0, 15, 50, 0.95, case_pack=24) == 72.0

    def test_nothing_to_order_stays_nothing(self):
        assert _calc_recommended(500, 10.0, 0.0, 15, 1, 0.95, case_pack=24) == 0.0

    def test_shelf_life_cap_rounds_down_to_boxes_that_sell_in_time(self):
        cap = {"cap": 40, "shelf_life_days": 10}
        qty, note = shelf.apply_cap(48.0, cap, 1, case_pack=24)
        assert qty == 24.0 and note["capped_qty"] == 24.0 and not note["below_moq"]

    def test_shelf_life_cap_below_one_box_orders_nothing_and_says_so(self):
        qty, note = shelf.apply_cap(48.0, {"cap": 20, "shelf_life_days": 10}, 1, case_pack=24)
        assert qty == 0.0 and note["below_moq"]


# Hand-worked cushion: no assumed lead-time spread (conftest).
@pytest.mark.usefixtures("no_lead_time_spread")
def test_status_row_orders_whole_boxes_and_names_the_box(test_tenant):
    tid = test_tenant["id"]
    sku = f"SKU-{uuid4().hex[:8].upper()}"
    session_id = create_session(tid, "usr_test", f"case-pack-{uuid4().hex[:6]}")["id"]
    inv_svc.upsert_stock(tid, sku, {"current_stock": 120.0, "lead_time_days": 15, "moq": 1.0,
                                    "case_pack": 24})
    stored = query_one("SELECT case_pack FROM inventory_stock WHERE tenant_id=%s AND sku=%s", (tid, sku))
    assert float(stored["case_pack"]) == 24.0
    session_store.set_forecasts(tid, session_id, {sku: _flat_forecast(10.0)})
    row = next(i for i in inv_svc.get_inventory_status(tid, session_id) if i["sku"] == sku)
    # 10/day over 15 + 7 (assumed weekly cadence) = 220 - 120 = 100 -> 5 boxes of 24.
    assert row["calc_explanation"]["antes_moq"] == pytest.approx(100.0)
    assert row["recommended_qty"] == pytest.approx(120.0)
    assert row["calc_explanation"]["case_pack"] == 24.0
