"""Hand-derived tests for store sigma and network rollup (C06)."""
import math

import pytest

from forecasting_core.policy.store_sigma import rollup_locations, store_sigma


def test_sqrt_scaling_not_linear():
    # 100 * sqrt(0.1) = 31.6228 ; linear would be 10 ; ratio 31.6228/10 = 3.1623
    r = store_sigma(100, 0.1)
    assert r.value == pytest.approx(31.6228, abs=1e-4)
    assert r.method == "pooled_sqrt_share"
    assert r.value / (100 * 0.1) == pytest.approx(3.1623, abs=1e-4)


def test_blend_with_own():
    # n=26 -> w = 26/(26+26) = 0.5 ; 0.5*40 + 0.5*31.6228 = 20 + 15.8114 = 35.8114
    r = store_sigma(100, 0.1, own_sigma=40, n_obs=26)
    assert r.value == pytest.approx(35.8114, abs=1e-4)
    assert r.method == "blended"
    assert r.weight_own == pytest.approx(0.5)
    # n=4 < 8 -> own ignored
    r2 = store_sigma(100, 0.1, own_sigma=40, n_obs=4)
    assert r2.value == pytest.approx(31.6228, abs=1e-4)
    assert r2.weight_own == 0


def test_single_location_unchanged():
    one = store_sigma(100, 1.0)
    assert one.value == 100 and one.method == "pooled"
    assert store_sigma(100, 0.0).value == 0


def test_ss_ratio_matches_finding():
    # SS = z*sigma*sqrt(L+R) ; sqrt(14) cancels -> ratio = sigma_sqrt/sigma_linear = 31.6228/10 = 3.1623
    z, root = 1.645, math.sqrt(14)
    ss_sqrt = z * store_sigma(100, 0.1).value * root
    ss_lin = z * (100 * 0.1) * root
    assert ss_sqrt / ss_lin == pytest.approx(3.1623, abs=1e-4)


def test_rollup_hides_nothing():
    rows = [
        {"location": "A", "signal": "PEDIR_YA", "current_stock": 0, "position_qty": 0, "avg_daily_eff": 5},
        {"location": "B", "signal": "SOBRESTOCK", "current_stock": 500, "position_qty": 500, "avg_daily_eff": 5},
    ]
    v = rollup_locations(rows, aggregate_signal="SOBRESTOCK")
    assert v.worst_signal == "PEDIR_YA"
    assert v.stockout_locations == ["A"]
    assert v.below_reorder_locations == ["A"]
    assert v.network_position == 500            # 0 + 500
    assert v.network_coverage_days == 50.0      # 500 / (5+5)
    assert v.hidden_by_aggregate is True


def test_rollup_all_ok():
    rows = [
        {"location": "A", "signal": "OK", "current_stock": 50, "position_qty": 50, "avg_daily_eff": 5},
        {"location": "B", "signal": "OK", "current_stock": 60, "position_qty": 60, "avg_daily_eff": 5},
    ]
    v = rollup_locations(rows, aggregate_signal="OK")
    assert v.hidden_by_aggregate is False
    assert v.stockout_locations == [] and v.below_reorder_locations == []
    assert v.worst_signal == "OK"
    assert v.network_coverage_days == 11.0      # 110 / 10


def test_rollup_zero_demand_coverage_none():
    rows = [{"location": "A", "signal": "OK", "current_stock": 5, "position_qty": 5, "avg_daily_eff": 0}]
    assert rollup_locations(rows).network_coverage_days is None
