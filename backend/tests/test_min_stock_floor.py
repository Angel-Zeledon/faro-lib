"""The buyer's own minimum stock (`min_stock`) is a floor under the cushion.

Every ERP the target customer uses has a "stock mínimo" and it arrives on
every stock import and sync. It was shown and never used: a SKU below its own
minimum could read OK (business audit 2026-12-07).
"""
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import query_one
from backend.inventory import service as inv_svc
from backend.inventory.service import _aggregate_stock_rows_by_sku, _calc_recommended
from backend.sessions.service import create_session
from backend.tests.test_supplier_review_period import _flat_forecast


def test_the_minimum_floors_the_cushion_in_the_quantity():
    # 10/day x 15 days = 150, no modelled cushion. Minimum 80 -> 150 + 80 - 100.
    assert _calc_recommended(100, 10.0, 0.0, 15, 1, 0.95, min_stock=80) == 130.0
    assert _calc_recommended(100, 10.0, 0.0, 15, 1, 0.95) == 50.0


def test_a_minimum_below_the_modelled_cushion_changes_nothing():
    with_min = _calc_recommended(100, 10.0, 5.0, 15, 1, 0.95, min_stock=1)
    assert with_min == _calc_recommended(100, 10.0, 5.0, 15, 1, 0.95)


def test_the_company_minimum_is_the_sum_of_its_warehouses():
    rows = [{"sku": "A", "warehouse": "principal", "current_stock": 5, "min_stock": 20},
            {"sku": "A", "warehouse": "sur", "current_stock": 7, "min_stock": 15}]
    assert _aggregate_stock_rows_by_sku(rows)["A"]["min_stock"] == 35


def _status(tid, session_id, sku):
    return next(i for i in inv_svc.get_inventory_status(tid, session_id) if i["sku"] == sku)


# Hand-worked cushion: no assumed lead-time spread (conftest).
@pytest.mark.usefixtures("no_lead_time_spread")
def test_a_sku_below_its_minimum_is_flagged_and_ordered_back_above_it(test_tenant):
    """10/day, 15-day lead, assumed weekly cadence: the model reorders at
    220. With 240 on hand the SKU reads OK — until the buyer's minimum of
    100 lifts the reorder point to 320."""
    tid = test_tenant["id"]
    sku = f"SKU-{uuid4().hex[:8].upper()}"
    session_id = create_session(tid, "usr_test", f"min-stock-{uuid4().hex[:6]}")["id"]
    inv_svc.upsert_stock(tid, sku, {"current_stock": 240.0, "lead_time_days": 15, "moq": 1.0})
    session_store.set_forecasts(tid, session_id, {sku: _flat_forecast(10.0)})
    before = _status(tid, session_id, sku)
    assert before["signal"] in ("OK", "SOBRESTOCK") and before["recommended_qty"] == 0

    inv_svc.upsert_stock(tid, sku, {"current_stock": 240.0, "lead_time_days": 15, "moq": 1.0,
                                    "min_stock": 100.0})
    stored = query_one("SELECT min_stock FROM inventory_stock WHERE tenant_id=%s AND sku=%s", (tid, sku))
    assert float(stored["min_stock"]) == 100.0

    after = _status(tid, session_id, sku)
    assert after["signal"] == "PEDIR_PRONTO", after["signal"]
    assert after["recommended_qty"] == pytest.approx(220 + 100 - 240)
    assert after["calc_explanation"]["safety_stock"] == pytest.approx(100.0)
    assert after["calc_explanation"]["min_stock_floor"] == pytest.approx(100.0)
