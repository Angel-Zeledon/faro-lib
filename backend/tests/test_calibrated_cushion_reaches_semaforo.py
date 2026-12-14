"""
The calibrated cushion is the one the semáforo plans from.

docs/stability.md 17 (2026-11-09): the engine now publishes, for every
intermittent SKU, a lead-time-demand band calibrated from the SKU's own
realised lead-time sums (`method = "lead_time_sums"`), under the CHAMPION's
name whatever its family — a croston champion included, which used to get no
band at all and fell back to `z*sigma*sqrt(L)` (~50% delivered against 95%).

What this file pins, through `get_inventory_status` / the per-warehouse view
with a real session in the database:

  * the reorder point and the safety stock on the row are the forecast plus
    that published offset — not the classical formula;
  * a supplier's lead-time spread is added in quadrature on top of it, once;
  * the "cannot keep the service level" caveat is dropped only when the
    calibrated band is the one actually used (champion's), and kept otherwise;
  * the semáforo orders below that reorder point and not above it.
"""
import math
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db.connection import query_one
from backend.db import session_store
from backend.inventory import service as inv_svc
from backend.inventory import supplier_service as sup_svc
from backend.inventory.service import _Q90_Z, _z_for
from backend.sessions.service import create_session

# Hand-worked numbers over the lead time alone, with no assumed lead-time
# spread: see conftest.no_review_period and conftest.no_lead_time_spread.
pytestmark = pytest.mark.usefixtures("no_review_period", "no_lead_time_spread")


DAILY = 2.0
LEAD_TIME = 15
OFFSET_95 = 37.5          # published: quantile of 15-day demand = 30 + 37.5 = 67.5


def _sku() -> str:
    return f"SKU-{uuid4().hex[:8].upper()}"


def _flat(model: str, value: float = DAILY, n: int = 40) -> dict:
    start = date.today()
    return {model: {"forecast": [
        {"date": (start + timedelta(days=i)).isoformat(), "value": value,
         # A per-step sigma the classical formula would use: if this number
         # reaches the row, the calibrated band was ignored.
         "q90": value + 1.0}
        for i in range(n)
    ]}}


def _risk(model: str, method: str = "lead_time_sums", offset: float = OFFSET_95) -> dict:
    return {"model": model, "quantiles": [0.5, 0.9, 0.95], "method": method,
            "cumulative_offsets": {str(LEAD_TIME): {"0.5": -4.0, "0.9": offset - 9.0,
                                                    "0.95": offset}}}


def _session(test_tenant, skus: dict) -> str:
    """skus: {sku: (champion model, demand_risk entry or None)}."""
    sid = create_session(test_tenant["id"], "usr_test", f"cushion-{uuid4().hex[:6]}")["id"]
    session_store.set_forecasts(test_tenant["id"], sid, {
        sku: _flat(model) for sku, (model, _) in skus.items()})
    session_store.set_training_result(test_tenant["id"], sid, {
        "metrics": {"rows": [{"sku": sku, "model": model, "type": "statistical",
                              "cost_horizon": 1.0} for sku, (model, _) in skus.items()]},
        "routing": {sku: {"models": [model], "flags": ["intermittent"]}
                    for sku, (model, _) in skus.items()},
        "demand_risk": {sku: risk for sku, (_, risk) in skus.items() if risk},
    })
    return sid


def _stock(test_tenant, sku: str, current: float, supplier: str | None = None) -> None:
    data = {"current_stock": current, "lead_time_days": LEAD_TIME, "moq": 1.0}
    if supplier:
        data["supplier"] = supplier
    inv_svc.upsert_stock(test_tenant["id"], sku, data)
    row = query_one("SELECT current_stock FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
                    (test_tenant["id"], sku))
    assert float(row["current_stock"]) == current


def _rows(test_tenant, sid) -> dict:
    return {r["sku"]: r for r in inv_svc.get_inventory_status(test_tenant["id"], sid)}


class TestTheRowPlansFromTheCalibratedBand:

    def test_reorder_point_is_forecast_plus_the_published_offset(self, test_tenant):
        sku = _sku()
        _stock(test_tenant, sku, 50.0)
        sid = _session(test_tenant, {sku: ("croston", _risk("croston"))})
        row = _rows(test_tenant, sid)[sku]
        assert row["calc_explanation"]["safety_stock"] == pytest.approx(OFFSET_95)
        assert row["reorder_point"] == pytest.approx(DAILY * LEAD_TIME + OFFSET_95)
        classical = _z_for(0.95) * (1.0 / _Q90_Z) * math.sqrt(LEAD_TIME)
        assert abs(row["calc_explanation"]["safety_stock"] - classical) > 5, (
            "the row carries the classical cushion, not the calibrated one")

    def test_the_semaforo_orders_below_that_reorder_point_and_not_above(self, test_tenant):
        below, above = _sku(), _sku()
        _stock(test_tenant, below, 60.0)    # 60 < 67.5: below the reorder point
        _stock(test_tenant, above, 75.0)    # 75 > 67.5
        sid = _session(test_tenant, {below: ("croston", _risk("croston")),
                                     above: ("croston", _risk("croston"))})
        rows = _rows(test_tenant, sid)
        assert rows[below]["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")
        assert rows[below]["recommended_qty"] == pytest.approx(
            math.ceil(DAILY * LEAD_TIME + OFFSET_95 - 60.0))
        assert rows[above]["signal"] == "OK"
        assert rows[above]["recommended_qty"] == 0

    def test_a_supplier_spread_is_added_once_in_quadrature(self, test_tenant):
        sku, name = _sku(), f"Prov-{uuid4().hex[:6]}"
        sup_svc.create_supplier(test_tenant["id"], {"name": name, "lead_time_days": LEAD_TIME,
                                                    "lead_time_std": 3.0})
        stored = query_one("SELECT lead_time_std FROM suppliers WHERE tenant_id = %s AND name = %s",
                           (test_tenant["id"], name))
        assert float(stored["lead_time_std"]) == 3.0
        _stock(test_tenant, sku, 50.0, supplier=name)
        sid = _session(test_tenant, {sku: ("croston", _risk("croston"))})
        row = _rows(test_tenant, sid)[sku]
        lead_time_term = _z_for(0.95) * DAILY * 3.0
        assert row["calc_explanation"]["safety_stock"] == pytest.approx(
            math.sqrt(OFFSET_95 ** 2 + lead_time_term ** 2), abs=0.01)

    def test_the_per_warehouse_rows_use_the_same_band(self, test_tenant):
        sku = _sku()
        _stock(test_tenant, sku, 50.0)
        sid = _session(test_tenant, {sku: ("croston", _risk("croston"))})
        rows = [r for r in inv_svc.get_inventory_status_by_warehouse(test_tenant["id"], sid)
                if r["sku"] == sku]
        assert rows
        assert sum(r["reorder_point"] for r in rows) == pytest.approx(
            DAILY * LEAD_TIME + OFFSET_95, abs=0.05)


class TestTheCaveatFollowsTheBand:

    def test_a_calibrated_champion_band_lifts_the_caveat(self, test_tenant):
        sku = _sku()
        _stock(test_tenant, sku, 50.0)
        sid = _session(test_tenant, {sku: ("croston", _risk("croston"))})
        assert _rows(test_tenant, sid)[sku]["service_level_caveat"] is None
        wh = [r for r in inv_svc.get_inventory_status_by_warehouse(test_tenant["id"], sid)
              if r["sku"] == sku]
        assert wh and all(r["service_level_caveat"] is None for r in wh)

    def test_no_band_keeps_the_caveat(self, test_tenant):
        sku = _sku()
        _stock(test_tenant, sku, 50.0)
        sid = _session(test_tenant, {sku: ("croston", None)})
        assert _rows(test_tenant, sid)[sku]["service_level_caveat"] == "intermittent_demand"

    def test_an_uncalibrated_band_keeps_the_caveat(self, test_tenant):
        """A pooled residual bank on an intermittent SKU is exactly what 17b
        measured at ~50%: its presence must not silence the warning."""
        sku = _sku()
        _stock(test_tenant, sku, 50.0)
        sid = _session(test_tenant, {sku: ("croston", _risk("croston", method="residual_bank"))})
        assert _rows(test_tenant, sid)[sku]["service_level_caveat"] == "intermittent_demand"

    def test_a_band_from_another_model_keeps_the_caveat(self, test_tenant):
        """The band is not used when it is not the champion's, so it cannot
        vouch for the row either."""
        sku = _sku()
        _stock(test_tenant, sku, 50.0)
        sid = _session(test_tenant, {sku: ("croston", _risk("lightgbm"))})
        row = _rows(test_tenant, sid)[sku]
        assert row["service_level_caveat"] == "intermittent_demand"
        assert row["calc_explanation"]["safety_stock"] != pytest.approx(OFFSET_95)
