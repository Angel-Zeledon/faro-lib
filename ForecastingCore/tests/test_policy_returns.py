"""Hand-derived tests for return rate and resaleable inflow (C10)."""
import pytest

from forecasting_core.policy.returns import demand_under_policy, resaleable_inflow, return_rate


def test_return_rate():
    assert return_rate([600, 400], [120, 80]) == pytest.approx(0.2)   # 200 / 1000
    # last 1 period: 80 / 400 = 0.2 ; use unequal data to see the window bite
    assert return_rate([600, 400], [60, 80], window=1) == pytest.approx(0.2)  # 80/400
    assert return_rate([600, 400], [60, 80]) == pytest.approx(0.14)           # 140/1000
    assert return_rate([600, 400], [60, 80], window=5) == pytest.approx(0.14)  # window > len


def test_demand_under_policy():
    assert demand_under_policy(1000, 200, "net") == pytest.approx(800)
    assert demand_under_policy(1000, 200, "gross") == pytest.approx(1000)
    with pytest.raises(ValueError):
        demand_under_policy(1000, 200, "other")


def test_inflow_without_history():
    # offset = 14 + 7 = 21 -> days 1..21 have no source sale (0); day 22 uses forecast day 1
    # 100 * 0.2 * 0.7 = 14 for days 22..30
    out = resaleable_inflow([100.0] * 30, 0.2, 0.7, return_lag_days=14, inspection_days=7)
    assert out[1:22] == [0.0] * 21
    assert out[22:] == pytest.approx([14.0] * 9)


def test_inflow_with_history():
    hist = [50.0] * 25
    out = resaleable_inflow([100.0] * 30, 0.2, 0.7, return_lag_days=14, inspection_days=7, history=hist)
    # day 1 -> tau = -20 -> history index 24 - 20 = 4 -> 50 * 0.2 * 0.7 = 7
    assert out[1] == pytest.approx(7.0)
    # day 21 -> tau 0 -> history index 24 -> 50 -> 7
    assert out[21] == pytest.approx(7.0)
    # day 22 -> tau 1 -> forecast day 1 = 100 -> 14
    assert out[22] == pytest.approx(14.0)


def test_history_shorter_than_offset_gives_zero_before_it():
    out = resaleable_inflow([10.0] * 5, 0.5, 1.0, return_lag_days=3, inspection_days=0, history=[8.0])
    # offset 3: day1 tau -2 -> idx -2 missing -> 0; day2 tau -1 -> idx -1 -> 0; day3 tau 0 -> idx 0 = 8 -> 4
    # day4 tau 1 -> 10 -> 5 ; day5 tau 2 -> 10 -> 5
    assert out == pytest.approx([0.0, 0.0, 0.0, 4.0, 5.0, 5.0])


def test_zero_rate_zero_inflow():
    assert resaleable_inflow([100.0] * 5, 0.0, 0.7, return_lag_days=1) == [0.0] * 6
    assert resaleable_inflow([100.0] * 5, -0.1, 0.7, return_lag_days=1) == [0.0] * 6


def test_share_bounds():
    with pytest.raises(ValueError):
        resaleable_inflow([1.0], 0.2, 1.1, return_lag_days=1)
    with pytest.raises(ValueError):
        resaleable_inflow([1.0], 0.2, -0.1, return_lag_days=1)


def test_inflow_indexing():
    out = resaleable_inflow([100.0] * 30, 0.2, 0.7, return_lag_days=1)
    assert len(out) == 31
    assert out[0] == 0.0


def test_rate_none_gives_zeros():
    assert return_rate([0, 0], [0, 0]) is None
    assert resaleable_inflow([5.0, 5.0], None, 0.7, return_lag_days=0) == [0.0, 0.0, 0.0]


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        resaleable_inflow([1.0], 0.2, 0.5, return_lag_days=-1)
    with pytest.raises(ValueError):
        resaleable_inflow([1.0], 0.2, 0.5, return_lag_days=1, inspection_days=-1)
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            resaleable_inflow([1.0], bad, 0.5, return_lag_days=1)
    with pytest.raises(ValueError):
        return_rate([1, 2, 3], [1, 2])
