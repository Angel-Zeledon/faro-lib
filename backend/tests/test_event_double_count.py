"""
Declared events are not counted twice (docs/stability.md, "Event multipliers vs
learned seasonality").

Two ways the same December used to be counted more than once:

  * the forecast `avg_daily` comes from had already learned the peak (calendar
    features, Prophet holidays), and the declared x2.2 — a figure against
    ORDINARY days — was multiplied on top of it in full;
  * Aguinaldo x1.9 and Navidad x2.2, two names for the same December, multiplied
    each other (x4.18).

Now the day's factor is the largest declared multiplier covering it, and only
the part the SKU's own forecast does not already carry is applied:
`applied = max(1, declared / model_lift)`.

Real status computation against Postgres, hand-worked numbers. Forecast points
carry no `upper`/`q90` and no supplier is set, so the safety and lead-time-
variance terms are 0 and `recommended = avg_daily * factor * lead_time - stock`.
"""
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.inventory import service as inv_svc
from backend.sessions.service import create_session

# Hand-worked numbers: no order cadence and no assumed lead-time spread.
pytestmark = pytest.mark.usefixtures("no_review_period", "no_lead_time_spread")

LEAD_TIME = 20
STOCK = 50.0


def _sku() -> str:
    return f"SKUDC-{uuid4().hex[:8].upper()}"


def _forecast(values: list[float]) -> dict:
    start = date.today()
    return {"lightgbm": {"forecast": [
        {"date": (start + timedelta(days=i)).isoformat(), "value": v}
        for i, v in enumerate(values)
    ]}}


def _setup(test_tenant, values: list[float], warehouse: str | None = None) -> tuple[str, str]:
    tid = test_tenant["id"]
    sku = _sku()
    session_id = create_session(tid, "usr_test", f"event-dc-{uuid4().hex[:6]}")["id"]
    row = {"current_stock": STOCK, "lead_time_days": LEAD_TIME, "moq": 1}
    if warehouse:
        row["warehouse"] = warehouse
    inv_svc.upsert_stock(tid, sku, row)
    session_store.set_forecasts(tid, session_id, {sku: _forecast(values)})
    return sku, session_id


def _event(test_tenant, name: str, days: int, multiplier: float) -> None:
    today = date.today()
    inv_svc.create_event(test_tenant["id"], {
        "name": name, "start_date": today, "end_date": today + timedelta(days=days - 1),
        "multiplier": multiplier,
    })


def _row(test_tenant, session_id, sku) -> dict:
    by_sku = {i["sku"]: i for i in inv_svc.get_inventory_status(test_tenant["id"], session_id)}
    assert sku in by_sku
    return by_sku[sku]


def _entry(row: dict, name: str) -> dict:
    # The aggregate row carries them under calc_explanation, a warehouse row flat.
    applied = (row.get("calc_explanation") or {}).get("events_applied", row.get("events_applied"))
    found = [e for e in applied if e["event_name"] == name]
    assert len(found) == 1, applied
    return found[0]


class TestForecastThatAlreadyLearnedTheEvent:
    def test_only_the_remainder_of_the_declared_multiplier_is_applied(self, test_tenant):
        # 20 event days forecast at 20/day, then 20 ordinary days at 10/day:
        # the model already expects x2.0 on the event.
        sku, sid = _setup(test_tenant, [20.0] * 20 + [10.0] * 20)
        _event(test_tenant, "Navidad", 20, 2.2)

        row = _row(test_tenant, sid, sku)
        nav = _entry(row, "Navidad")
        assert nav["declared_multiplier"] == pytest.approx(2.2)
        assert nav["model_lift"] == pytest.approx(2.0)
        assert nav["applied_multiplier"] == pytest.approx(1.1)
        # avg_daily = 20 over the 20-day window; 20 * 1.1 * 20 - 50 = 390.
        # Counted twice it was 20 * 2.2 * 20 - 50 = 830.
        assert row["recommended_qty"] == pytest.approx(390.0)

    def test_a_forecast_that_already_exceeds_the_declared_lift_adds_nothing(self, test_tenant):
        sku, sid = _setup(test_tenant, [30.0] * 20 + [10.0] * 20)
        _event(test_tenant, "Navidad", 20, 2.2)

        row = _row(test_tenant, sid, sku)
        nav = _entry(row, "Navidad")
        assert nav["model_lift"] == pytest.approx(3.0)
        assert nav["applied_multiplier"] == pytest.approx(1.0)
        assert row["recommended_qty"] == pytest.approx(30.0 * LEAD_TIME - STOCK)


class TestFlatForecastKeepsTheDeclaredMultiplier:
    def test_flat_forecast_applies_the_full_declared_multiplier(self, test_tenant):
        sku, sid = _setup(test_tenant, [10.0] * 40)
        _event(test_tenant, "Navidad", 20, 2.2)

        row = _row(test_tenant, sid, sku)
        nav = _entry(row, "Navidad")
        assert nav["model_lift"] == pytest.approx(1.0)
        assert nav["applied_multiplier"] == pytest.approx(2.2)
        assert nav["blended_multiplier"] == pytest.approx(2.2)
        assert row["recommended_qty"] == pytest.approx(10.0 * 2.2 * LEAD_TIME - STOCK)

    def test_no_ordinary_days_to_compare_against_means_the_full_multiplier(self, test_tenant):
        # The whole forecast lies inside the event: nothing to measure a lift
        # against, so the declared figure applies whole, as before.
        sku, sid = _setup(test_tenant, [20.0] * 20)
        _event(test_tenant, "Navidad", 30, 2.2)

        row = _row(test_tenant, sid, sku)
        nav = _entry(row, "Navidad")
        assert nav["model_lift"] == pytest.approx(1.0)
        assert row["recommended_qty"] == pytest.approx(20.0 * 2.2 * LEAD_TIME - STOCK)


class TestOverlappingEventsDoNotCompound:
    def test_aguinaldo_and_navidad_on_the_same_days_take_the_larger_not_the_product(
        self, test_tenant,
    ):
        sku, sid = _setup(test_tenant, [10.0] * 40)
        _event(test_tenant, "Aguinaldo", 20, 1.9)
        _event(test_tenant, "Navidad", 20, 2.2)

        row = _row(test_tenant, sid, sku)
        # 10 * 2.2 * 20 - 50 = 390, not 10 * 4.18 * 20 - 50 = 786.
        assert row["recommended_qty"] == pytest.approx(390.0)
        nav, agu = _entry(row, "Navidad"), _entry(row, "Aguinaldo")
        assert nav["days_applied"] == LEAD_TIME and nav["blended_multiplier"] == pytest.approx(2.2)
        assert agu["days_applied"] == 0
        assert agu["superseded_by"] == "Navidad"
        assert agu["blended_multiplier"] == pytest.approx(1.0)

    def test_partial_overlap_splits_the_days_between_events(self, test_tenant):
        # Navidad x2.2 on days 0-9, a smaller x1.5 on days 0-19: the first ten
        # days are Navidad's, the last ten the x1.5's.
        sku, sid = _setup(test_tenant, [10.0] * 40)
        _event(test_tenant, "Navidad", 10, 2.2)
        _event(test_tenant, "Feria", 20, 1.5)

        row = _row(test_tenant, sid, sku)
        assert _entry(row, "Navidad")["days_applied"] == 10
        assert _entry(row, "Feria")["days_applied"] == 10
        # (10 * 2.2 + 10 * 1.5) days * 10 units - 50 = 320.
        assert row["recommended_qty"] == pytest.approx(10.0 * (10 * 2.2 + 10 * 1.5) - STOCK)


class TestPerWarehouseRowAgreesWithTheAggregate:
    def test_warehouse_row_applies_the_same_residual_multiplier(self, test_tenant):
        sku, sid = _setup(test_tenant, [20.0] * 20 + [10.0] * 20, warehouse="Norte")
        _event(test_tenant, "Navidad", 20, 2.2)

        agg = _row(test_tenant, sid, sku)
        wh_rows = [i for i in inv_svc.get_inventory_status_by_warehouse(test_tenant["id"], sid)
                   if i["sku"] == sku]
        assert len(wh_rows) == 1
        wh = wh_rows[0]
        wh_nav = _entry(wh, "Navidad")
        assert wh_nav["model_lift"] == pytest.approx(2.0)
        assert wh_nav["applied_multiplier"] == pytest.approx(1.1)
        assert wh["recommended_qty"] == pytest.approx(agg["recommended_qty"])
        assert wh["recommended_qty"] == pytest.approx(390.0)
