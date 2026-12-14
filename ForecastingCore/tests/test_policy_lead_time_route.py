"""Hand-derived tests for the lead-time sigma estimator with shrinkage (C12)."""
import pytest

from forecasting_core.policy.lead_time_route import (
    LevelStats, SigmaEstimate, resolve_sigma, shrunk_mean, shrunk_sigma,
)

OBS5 = [10, 12, 14, 10, 14]


def test_five_obs_shrunk():
    # mean 12; squared deviations 4+0+4+4+4 = 16; s2 = 16/4 = 4
    # (5*4 + 5*9)/10 = 6.5 -> sqrt = 2.5495 ; weight_own = 5/10
    e = shrunk_sigma(OBS5, 3.0)
    assert e.value == pytest.approx(2.5495, abs=1e-4)
    assert e.n == 5
    assert e.weight_own == pytest.approx(0.5)
    assert e.source == "item_supplier"


def test_ten_obs():
    # same values twice: deviations 32, s2 = 32/9 = 3.5556
    # (10*3.5556 + 5*9)/15 = 80.5556/15 = 5.3704 -> 2.3174
    e = shrunk_sigma(OBS5 * 2, 3.0)
    assert e.value == pytest.approx(2.3174, abs=1e-4)
    assert e.weight_own == pytest.approx(10 / 15)


def test_below_min_obs_returns_none():
    assert shrunk_sigma([10, 12, 14, 10], 3.0) is None


def test_no_parent_uses_own():
    # s2 = 4 -> sigma 2.0
    e = shrunk_sigma(OBS5, None)
    assert e.value == pytest.approx(2.0)
    assert e.weight_own == pytest.approx(1.0)


def test_level_stats_entry_point():
    # s2 = 2^2 = 4 ; (5*4 + 5*9)/10 = 6.5 -> 2.5495
    e = shrunk_sigma(LevelStats("item_supplier", 5, 2.0), 3.0)
    assert e.value == pytest.approx(2.5495, abs=1e-4)
    assert e.value == pytest.approx(shrunk_sigma(OBS5, 3.0).value)
    assert shrunk_sigma(LevelStats("item_supplier", 4, 2.0), 3.0) is None


def test_level_stats_uses_its_own_level_name():
    assert shrunk_sigma(LevelStats("route", 5, 2.0), 3.0).source == "route"


def test_resolve_falls_back():
    # 3 item-supplier obs (unusable) and 6 route obs [10,12,14,10,14,12]:
    # mean 12, deviations 4+0+4+4+4+0 = 16, s2 = 16/5 = 3.2
    # (6*3.2 + 5*9)/11 = 64.2/11 = 5.8364 -> 2.4158 ; parent is supplier sigma 3
    levels = [("item_supplier", [10, 12, 14]), ("route", [10, 12, 14, 10, 14, 12])]
    e = resolve_sigma(levels, 3.0, 15)
    assert e.source == "route"
    assert e.value == pytest.approx(2.4158, abs=1e-4)
    # no usable level, supplier sigma 3
    e = resolve_sigma([("item_supplier", [1, 2])], 3.0, 15)
    assert (e.value, e.source) == (3.0, "supplier")
    # nothing at all, L = 15, default_cv 0.2 -> 3.0
    e = resolve_sigma([], None, 15)
    assert e.value == pytest.approx(3.0)
    assert e.source == "default"


def test_resolve_chain_parent_is_next_level():
    # item_supplier obs: s2 = 4, n 5 ; route LevelStats n 5, sd 2 (s2 4); supplier 3
    # route (parent 3): (20+45)/10 = 6.5 -> 2.5495
    # item_supplier (parent route sigma 2.5495, var 6.5): (5*4 + 5*6.5)/10 = 5.25 -> 2.2913
    levels = [("item_supplier", OBS5), LevelStats("route", 5, 2.0)]
    e = resolve_sigma(levels, 3.0, 15)
    assert e.source == "item_supplier"
    assert e.value == pytest.approx(2.2913, abs=1e-4)


def test_resolve_default_parent_when_no_supplier():
    # 5 obs, s2 4, parent = 0.2*15 = 3 -> 2.5495
    e = resolve_sigma([("item_supplier", OBS5)], None, 15)
    assert e.value == pytest.approx(2.5495, abs=1e-4)


def test_shrunk_mean():
    # (5*12 + 5*15)/10 = 13.5
    assert shrunk_mean(OBS5, 15.0) == pytest.approx(13.5)
    assert shrunk_mean(OBS5, None) == pytest.approx(12.0)
    assert shrunk_mean([1, 2], 15.0) is None


def test_min_obs_floored_at_two():
    # min_obs 0/1 would allow a variance from <2 points; floor at 2
    assert shrunk_sigma([5.0], 3.0, min_obs=0) is None
    assert shrunk_sigma([5.0, 7.0], None, min_obs=1).value == pytest.approx(2 ** 0.5)  # s2 = 2
    assert shrunk_mean([5.0], 3.0, min_obs=0) is None


def test_rejects_negative_inputs():
    with pytest.raises(ValueError):
        shrunk_sigma(LevelStats("route", 5, -1.0), 3.0)
    with pytest.raises(ValueError):
        resolve_sigma([], None, -1)


def test_estimate_is_frozen():
    with pytest.raises(Exception):
        SigmaEstimate(1.0, 1, 1.0, "default").value = 2.0
