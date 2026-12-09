"""
ABC with no unit cost, and the service level the safety stock was sized for.

Business-logic audit 2026-12-07 (docs/stability.md):

  * ABC used to value an unpriced SKU at an invented cost of 1. A catalogue with
    no costs was silently ranked by units under a "value" label, and in a mixed
    catalogue every unpriced SKU sank towards C whatever it really moves. Now an
    unpriced SKU is valued at the catalogue's MEDIAN unit cost (so the unpriced
    ones rank by units among themselves and sit where a typical product would),
    a catalogue with no cost at all ranks by units, and the row says its class
    is an estimate (`abc_basis`, `abc_estimated`).
  * The "how it is calculated" footer printed a fixed "(95%)" while the SKU's
    real service level varies; `calc_explanation.service_level` now carries it.

DB-backed: stock rows and forecasts are written for real and read back through
`get_inventory_status`, the function every screen funnels through.
"""
from __future__ import annotations

from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import query_one
from backend.inventory import abc_xyz
from backend.inventory import service as inv_svc
from backend.inventory import service_level_classes as slc
from backend.sessions.service import create_session


def _flat_forecast(per_day: float, n_points: int = 30) -> dict:
    start = date.today()
    return {"lightgbm": {"forecast": [
        {"date": (start + timedelta(days=i)).isoformat(), "value": per_day}
        for i in range(n_points)
    ]}}


def _session(tid: str) -> str:
    return create_session(tid, "usr_test", f"abc-cost-{uuid4().hex[:6]}")["id"]


def _seed(tid: str, sid: str, rows: dict[str, tuple[float, float | None]]) -> None:
    """`{sku: (units per day, unit cost or None)}` -> stock rows + forecasts."""
    for sku, (_, cost) in rows.items():
        fields = {"current_stock": 1000.0, "lead_time_days": 7, "warehouse": "principal"}
        if cost is not None:
            fields["unit_cost"] = cost
        inv_svc.upsert_stock(tid, sku, fields)
    session_store.set_forecasts(tid, sid, {
        sku: _flat_forecast(demand) for sku, (demand, _) in rows.items()
    })


def _by_sku(tid: str, sid: str, service_level: float = 0.95) -> dict[str, dict]:
    return {i["sku"]: i for i in inv_svc.get_inventory_status(tid, sid, service_level)}


def _stored_cost(tid: str, sku: str):
    row = query_one(
        "SELECT unit_cost FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
        (tid, sku))
    return row["unit_cost"]


# ── The pure valuation ───────────────────────────────────────────────────────

class TestDemandValues:
    def test_a_fully_priced_catalogue_is_valued_at_its_own_costs(self):
        values, basis = abc_xyz.demand_values([
            {"sku": "a", "daily_demand": 2.0, "unit_cost": 5.0},
            {"sku": "b", "daily_demand": 3.0, "unit_cost": 1.5},
        ])
        assert values == {"a": 10.0, "b": 4.5}
        assert basis == {"a": "value", "b": "value"}

    def test_no_cost_anywhere_ranks_by_units_and_says_so(self):
        values, basis = abc_xyz.demand_values([
            {"sku": "a", "daily_demand": 2.0, "unit_cost": None},
            {"sku": "b", "daily_demand": 7.0, "unit_cost": 0.0},
        ])
        assert values == {"a": 2.0, "b": 7.0}
        assert basis == {"a": "units", "b": "units"}

    def test_an_unpriced_sku_is_valued_at_the_median_cost_not_at_one(self):
        values, basis = abc_xyz.demand_values([
            {"sku": "p1", "daily_demand": 1.0, "unit_cost": 10.0},
            {"sku": "p2", "daily_demand": 1.0, "unit_cost": 30.0},
            {"sku": "p3", "daily_demand": 1.0, "unit_cost": 20.0},
            {"sku": "u", "daily_demand": 10.0, "unit_cost": None},
        ])
        assert values["u"] == 10.0 * 20.0          # median of 10, 20, 30
        assert basis["u"] == "estimated_cost"
        assert {basis[s] for s in ("p1", "p2", "p3")} == {"value"}

    def test_a_zero_cost_is_a_blank_not_a_free_product(self):
        values, basis = abc_xyz.demand_values([
            {"sku": "p", "daily_demand": 1.0, "unit_cost": 8.0},
            {"sku": "z", "daily_demand": 4.0, "unit_cost": 0.0},
        ])
        assert basis["z"] == "estimated_cost"
        assert values["z"] == 4.0 * 8.0

    def test_unpriced_skus_rank_by_units_among_themselves(self):
        values, _ = abc_xyz.demand_values([
            {"sku": "p1", "daily_demand": 1.0, "unit_cost": 4.0},
            {"sku": "p2", "daily_demand": 1.0, "unit_cost": 6.0},
            {"sku": "u_big", "daily_demand": 9.0, "unit_cost": None},
            {"sku": "u_small", "daily_demand": 3.0, "unit_cost": None},
        ])
        assert values["u_big"] / values["u_small"] == pytest.approx(3.0)


# ── Through the status every screen reads ───────────────────────────────────

class TestStatusMarksEstimatedClasses:
    def test_mixed_catalogue_places_the_unpriced_sku_by_typical_cost(self, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        tag = uuid4().hex[:6]
        p1, p2, p3, u = (f"{n}-{tag}" for n in ("p1", "p2", "p3", "u"))
        _seed(tid, sid, {p1: (1.0, 10.0), p2: (1.0, 30.0), p3: (1.0, 20.0), u: (10.0, None)})

        items = _by_sku(tid, sid)

        # Valued at the median cost (20) the unpriced SKU moves 200/day, the
        # most of the catalogue: an A. At the old invented cost of 1 it moved
        # 10/day and fell to B behind products selling a tenth of its units.
        assert items[u]["abc"] == "A"
        assert items[u]["abc_basis"] == "estimated_cost"
        assert items[u]["abc_estimated"] is True
        # Values 200 / 30 / 20 / 10 of 260: cumulative before each 0, .77, .88, .96.
        assert (items[p2]["abc"], items[p3]["abc"], items[p1]["abc"]) == ("A", "B", "C")
        for sku in (p1, p2, p3):
            assert items[sku]["abc_basis"] == "value"
            assert items[sku]["abc_estimated"] is False
        # Classifying invents nothing in the data: the unpriced row stays unpriced.
        assert _stored_cost(tid, u) in (None, 0)

    def test_catalogue_with_no_cost_ranks_by_units_and_says_so(self, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        tag = uuid4().hex[:6]
        big, small = f"big-{tag}", f"small-{tag}"
        _seed(tid, sid, {big: (50.0, None), small: (1.0, None)})

        items = _by_sku(tid, sid)

        assert items[big]["abc"] == "A"
        assert items[small]["abc"] == "C"
        for sku in (big, small):
            assert items[sku]["abc_basis"] == "units"
            assert items[sku]["abc_estimated"] is True
            assert _stored_cost(tid, sku) in (None, 0)

    def test_service_level_panel_values_the_unpriced_sku_like_the_ranking(self, test_tenant):
        """The per-class share must add up to the letters the SKU column shows:
        it reads the same valuation, not a second `cost or 1.0`."""
        tid = test_tenant["id"]
        sid = _session(tid)
        tag = uuid4().hex[:6]
        _seed(tid, sid, {
            f"p1-{tag}": (1.0, 10.0), f"p2-{tag}": (1.0, 30.0),
            f"p3-{tag}": (1.0, 20.0), f"u-{tag}": (10.0, None),
        })

        out = slc.get_suggestions(tid, sid)

        shares = {row["abc"]: row["value_share"] for row in out["classes"]}
        # A = u (200) + p2 (30) of 260; at cost 1 it would have been 30 of 70.
        assert shares["A"] == pytest.approx(round(230 / 260, 4))
        assert shares["B"] == pytest.approx(round(20 / 260, 4))
        assert shares["C"] == pytest.approx(round(10 / 260, 4))


class TestCalcExplanationNamesTheRealServiceLevel:
    def test_footer_level_is_the_skus_own_not_a_fixed_95(self, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        tag = uuid4().hex[:6]
        own, inherited = f"own-{tag}", f"inh-{tag}"
        _seed(tid, sid, {own: (5.0, 2.0), inherited: (5.0, 2.0)})
        inv_svc.upsert_stock(tid, own, {"service_level": 0.99, "warehouse": "principal"})
        stored = query_one(
            "SELECT service_level FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
            (tid, own))
        assert float(stored["service_level"]) == pytest.approx(0.99)

        items = _by_sku(tid, sid, service_level=0.90)

        # The buyer's own level on one SKU; the tenant-wide preference on the other.
        assert items[own]["calc_explanation"]["service_level"] == pytest.approx(0.99)
        assert items[inherited]["calc_explanation"]["service_level"] == pytest.approx(0.90)
        # The same number the row's own service level reports: one source.
        for sku in (own, inherited):
            assert items[sku]["calc_explanation"]["service_level"] == items[sku]["service_level"]
