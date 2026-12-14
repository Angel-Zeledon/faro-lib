"""Hand-derived tests for promo and price known-future regressors (C08)."""
from datetime import date, timedelta

import numpy as np
import pytest

from forecasting_core.features.promo_regressors import FEATURE_NAMES, PromoWindow, promo_features


def _days(start: date, n: int):
    return [start + timedelta(days=i) for i in range(n)]


D = date(2026, 12, 10)


def test_feature_names():
    assert FEATURE_NAMES == ("promo_flag", "promo_depth", "days_to_promo", "post_promo_flag", "price_ratio")


def test_main_fixture():
    dates = _days(D, 7)  # 12-10 .. 12-16
    promo = [PromoWindow(date(2026, 12, 12), date(2026, 12, 13), 0.20)]
    prices = [10, 10, 8, 8, 10, 10, 10]
    f = promo_features(dates, promo, prices)
    assert set(f) == set(FEATURE_NAMES)
    assert f["promo_flag"].tolist() == [0, 0, 1, 1, 0, 0, 0]
    assert f["promo_depth"] == pytest.approx([0, 0, 0.2, 0.2, 0, 0, 0])
    assert f["days_to_promo"].tolist() == [2, 1, 0, 0, 28, 28, 28]
    assert f["post_promo_flag"].tolist() == [0, 0, 0, 0, 1, 1, 1]
    # idx0-1: fewer than 2 previous prices -> 1.0; idx2: non-promo ref [10,10] median 10 -> 8/10;
    # idx3: idx2 is a promo day so ref is still [10,10] -> 0.8; idx4..6: ref all 10 -> 1.0
    assert f["price_ratio"] == pytest.approx([1, 1, 0.8, 0.8, 1.0, 1.0, 1.0])


def test_overlapping_windows():
    dates = _days(D, 6)  # 12-10 .. 12-15
    promo = [
        PromoWindow(date(2026, 12, 11), date(2026, 12, 13), 0.1),
        PromoWindow(date(2026, 12, 12), date(2026, 12, 14), 0.3),
    ]
    f = promo_features(dates, promo)
    assert f["promo_flag"].tolist() == [0, 1, 1, 1, 1, 0]
    assert f["promo_depth"] == pytest.approx([0, 0.1, 0.3, 0.3, 0.3, 0])
    assert f["days_to_promo"].tolist() == [1, 0, 0, 0, 0, 28]
    assert f["post_promo_flag"].tolist() == [0, 0, 0, 0, 0, 1]


def test_two_windows_days_to_promo_uses_next():
    dates = _days(D, 7)  # 12-10 .. 12-16
    promo = [
        PromoWindow(date(2026, 12, 11), date(2026, 12, 11), 0.1),
        PromoWindow(date(2026, 12, 14), date(2026, 12, 14), 0.1),
    ]
    f = promo_features(dates, promo)
    # 12-10: 1 to 12-11; 12-11: 0; 12-12: 2 to 12-14; 12-13: 1; 12-14: 0; then none -> cap
    assert f["days_to_promo"].tolist() == [1, 0, 2, 1, 0, 28, 28]


def test_days_to_promo_is_capped():
    dates = _days(D, 3)
    promo = [PromoWindow(date(2027, 3, 1), date(2027, 3, 2), 0.2)]
    assert promo_features(dates, promo)["days_to_promo"].tolist() == [28, 28, 28]
    assert promo_features(dates, promo, cap_days=10)["days_to_promo"].tolist() == [10, 10, 10]
    # window 12 days ahead of 12-10 with cap 5 -> 5
    near = [PromoWindow(date(2026, 12, 22), date(2026, 12, 23), 0.2)]
    assert promo_features(dates, near, cap_days=5)["days_to_promo"].tolist() == [5, 5, 5]


def test_future_date_in_window_without_price_uses_depth():
    dates = _days(D, 4)  # 12-10 .. 12-13
    promo = [PromoWindow(date(2026, 12, 12), date(2026, 12, 13), 0.2)]
    f = promo_features(dates, promo, [10, 10, None, None])
    assert f["price_ratio"] == pytest.approx([1, 1, 0.8, 0.8])


def test_unsorted_or_duplicate_dates_raise():
    with pytest.raises(ValueError):
        promo_features([D + timedelta(days=1), D], [])
    with pytest.raises(ValueError):
        promo_features([D, D], [])
    with pytest.raises(ValueError):
        promo_features([D, D + timedelta(days=2)], [])  # not daily


def test_known_future_price_list_price():
    dates = _days(D, 3)  # 12-10, 12-11, 12-12
    # price 8 valid from 12-12; previous non-promo prices [10,10] -> 8/10
    f = promo_features(dates, [], [10, 10, 8])
    assert f["price_ratio"] == pytest.approx([1, 1, 0.8])


def test_no_prices_gives_ones():
    f = promo_features(_days(D, 4), [])
    assert f["price_ratio"] == pytest.approx([1, 1, 1, 1])


def test_none_price_gives_one():
    f = promo_features(_days(D, 4), [], [10, 10, None, 10])
    assert f["price_ratio"] == pytest.approx([1, 1, 1, 1])


def test_future_dates_from_planned_promos_only():
    dates = _days(D, 6)  # prices known only for the first two days
    promo = [PromoWindow(date(2026, 12, 13), date(2026, 12, 14), 0.25)]
    f = promo_features(dates, promo, [10, 10, None, None, None, None])
    # 12-12 outside window -> 1.0; 12-13/12-14 inside -> 1 - 0.25 = 0.75; 12-15 outside -> 1.0
    assert f["price_ratio"] == pytest.approx([1, 1, 1.0, 0.75, 0.75, 1.0])


def test_post_promo_dip_days_limit():
    dates = _days(D, 8)
    promo = [PromoWindow(date(2026, 12, 10), date(2026, 12, 10), 0.1)]
    f = promo_features(dates, promo, dip_days=3)
    # ends 12-10: dip on 12-11, 12-12, 12-13
    assert f["post_promo_flag"].tolist() == [0, 1, 1, 1, 0, 0, 0, 0]


def test_promo_prices_never_enter_reference():
    dates = _days(D, 6)
    promo = [PromoWindow(date(2026, 12, 12), date(2026, 12, 13), 0.2)]
    f = promo_features(dates, promo, [10, 10, 8, 8, 10, 10])
    # idx4 ref = [10,10] only (8s excluded): median 10 -> 1.0, not a fake rise vs median(10,10,8,8)=9
    assert f["price_ratio"][4] == pytest.approx(1.0)


def test_reference_is_median_not_mean():
    # t=3: previous non-promo [10,12,20] -> median 12 (mean 14): 30/12 = 2.5
    # t=2: previous [10,12] -> median 11: 20/11
    f = promo_features(_days(D, 4), [], [10, 12, 20, 30])
    assert f["price_ratio"] == pytest.approx([1, 1, 20 / 11, 2.5])


def test_single_previous_price_falls_back_to_one():
    # only 1 previous price < price_min_obs (2) -> 1.0, not 20/10
    f = promo_features(_days(D, 2), [], [10, 20])
    assert f["price_ratio"] == pytest.approx([1, 1])
    f = promo_features(_days(D, 2), [], [10, 20], price_min_obs=1)
    assert f["price_ratio"] == pytest.approx([1, 2.0])


def test_old_price_outside_price_window_is_dropped():
    # price_window=2 -> t=3 looks at positions 1,2 = [100,10], median 55 -> 20/55
    # (an unbounded window would give median(100,100,10)=100 -> 0.2)
    f = promo_features(_days(D, 4), [], [100, 100, 10, 20], price_window=2)
    assert f["price_ratio"][3] == pytest.approx(20 / 55)
    f = promo_features(_days(D, 4), [], [100, 100, 10, 20])
    assert f["price_ratio"][3] == pytest.approx(0.2)


def test_non_finite_prices_are_unknown():
    f = promo_features(_days(D, 4), [], [10, float("nan"), 10, 20])
    # nan is skipped as a reference and as a price: t=1 -> 1.0 ; t=3 ref [10,10] -> 2.0
    assert f["price_ratio"] == pytest.approx([1, 1, 1, 2.0])
    g = promo_features(_days(D, 4), [], [10, 10, float("inf"), float("-inf")])
    assert g["price_ratio"] == pytest.approx([1, 1, 1, 1])


def test_non_positive_reference_falls_through():
    # reference median 0 -> no division ; outside a window -> 1.0
    f = promo_features(_days(D, 3), [], [0, 0, 5])
    assert f["price_ratio"] == pytest.approx([1, 1, 1])
    # inside a window with depth 0.2 -> 1 - depth
    promo = [PromoWindow(date(2026, 12, 12), date(2026, 12, 12), 0.2)]
    g = promo_features(_days(D, 3), promo, [0, 0, 5])
    assert g["price_ratio"] == pytest.approx([1, 1, 0.8])


def test_prices_none_uses_one_minus_depth_inside_window():
    promo = [PromoWindow(date(2026, 12, 11), date(2026, 12, 12), 0.3)]
    f = promo_features(_days(D, 4), promo)
    assert f["price_ratio"] == pytest.approx([1, 0.7, 0.7, 1])
