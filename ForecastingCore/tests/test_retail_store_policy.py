"""Presentation stock, store delivery calendar and new-store forecast (D2-02). Hand-derived values."""
from datetime import date

import pytest

from forecasting_core.retail.delivery_calendar import (
    deliveries,
    next_delivery,
    order_to_delivery,
    review_period_days,
)
from forecasting_core.retail.new_store import blended_forecast, clone_forecast, initial_fill
from forecasting_core.retail.presentation import presentation_order_up_to

MON_THU = 0b0001001  # bit 0 = Monday, bit 3 = Thursday


def test_up_to_floor_and_cap():
    # base = max(12+18, 36) = 36, cap = 40+10 = 50
    r = presentation_order_up_to(safety_stock=12, cycle_stock=18, display_min=36, shelf_max=40, backroom_max=10)
    assert r.level == pytest.approx(36.0) and r.floor_applied and not r.capped
    # base 60 > cap 50
    r = presentation_order_up_to(safety_stock=20, cycle_stock=40, display_min=36, shelf_max=40, backroom_max=10)
    assert r.level == pytest.approx(50.0) and r.capped and not r.floor_applied
    # promo display is added after the cap and only in promo: 36 + 24
    r = presentation_order_up_to(safety_stock=12, cycle_stock=18, display_min=36, shelf_max=40, backroom_max=10,
                                 promo_display=24, in_promo=True)
    assert r.level == pytest.approx(60.0)
    # capped 50 + 24
    r = presentation_order_up_to(safety_stock=20, cycle_stock=40, display_min=36, shelf_max=40, backroom_max=10,
                                 promo_display=24, in_promo=True)
    assert r.level == pytest.approx(74.0)
    # promo display ignored outside a promo
    r = presentation_order_up_to(safety_stock=12, cycle_stock=18, display_min=36, shelf_max=40, backroom_max=10,
                                 promo_display=24, in_promo=False)
    assert r.level == pytest.approx(36.0)


def test_convenience_no_backroom():
    r = presentation_order_up_to(safety_stock=20, cycle_stock=40, display_min=0, shelf_max=40, backroom_max=0)
    assert r.level == pytest.approx(40.0) and r.capped


def test_display_exceeds_shelf():
    # effective display min = min(36, 30) = 30; base = max(10, 30) = 30; cap 30
    r = presentation_order_up_to(safety_stock=4, cycle_stock=6, display_min=36, shelf_max=30)
    assert r.level == pytest.approx(30.0) and r.display_exceeds_shelf
    # with a backroom the shelf still bounds the display floor: base = max(10, 30) = 30, cap 40
    r = presentation_order_up_to(safety_stock=4, cycle_stock=6, display_min=36, shelf_max=30, backroom_max=10)
    assert r.level == pytest.approx(30.0) and r.display_exceeds_shelf


def test_no_shelf_no_cap():
    r = presentation_order_up_to(safety_stock=100, cycle_stock=200)
    assert r.level == pytest.approx(300.0) and not r.capped and not r.display_exceeds_shelf


def test_deliveries_mon_thu():
    # 2027-01-04 is a Monday
    assert deliveries(date(2027, 1, 4), MON_THU, [], 4) == [
        date(2027, 1, 4), date(2027, 1, 7), date(2027, 1, 11), date(2027, 1, 14)]
    assert review_period_days(date(2027, 1, 4), MON_THU, []) == 3
    assert review_period_days(date(2027, 1, 7), MON_THU, []) == 4
    # an iterable of weekday numbers means the same
    assert deliveries(date(2027, 1, 4), [0, 3], [], 2) == [date(2027, 1, 4), date(2027, 1, 7)]


def test_holiday_shifts_delivery():
    hol = [date(2027, 1, 7)]
    assert deliveries(date(2027, 1, 4), MON_THU, hol, 3) == [date(2027, 1, 4), date(2027, 1, 8), date(2027, 1, 11)]
    assert review_period_days(date(2027, 1, 4), MON_THU, hol) == 4
    assert review_period_days(date(2027, 1, 8), MON_THU, hol) == 3


def test_holiday_collapses_duplicates():
    # Thu 01-07 and Fri 01-08 both holidays -> Thu delivery moves to Sat 01-09; no duplicate
    hol = [date(2027, 1, 7), date(2027, 1, 8)]
    assert deliveries(date(2027, 1, 4), MON_THU, hol, 3) == [date(2027, 1, 4), date(2027, 1, 9), date(2027, 1, 11)]


def test_order_to_delivery():
    # Friday 01-08 + 1 day = Saturday -> first Mon/Thu delivery is Monday 01-11
    assert order_to_delivery(date(2027, 1, 8), lead_days=1, delivery_weekdays=MON_THU, holidays=[]) == date(2027, 1, 11)
    assert next_delivery(date(2027, 1, 4), MON_THU, []) == date(2027, 1, 4)


def test_no_delivery_days_rejected():
    with pytest.raises(ValueError):
        next_delivery(date(2027, 1, 4), 0, [])


def test_new_store():
    # mean of references (100+140)/2 = 120, x 0.5 = 60
    assert clone_forecast([100, 140], scale_factor=0.5) == pytest.approx(60.0)
    assert initial_fill(24, 60) == pytest.approx(144.0)  # 24 + 2*60
    assert blended_forecast(60, 80, 4) == pytest.approx(70.0)  # w = 0.5
    assert blended_forecast(60, 80, 8) == pytest.approx(80.0)
    assert blended_forecast(60, 80, 12) == pytest.approx(80.0)  # w capped at 1
    assert blended_forecast(60, 80, 0) == pytest.approx(60.0)
    with pytest.raises(ValueError):
        clone_forecast([], scale_factor=1.0)


def test_deliveries_agree_with_next_delivery_after_holiday_shift():
    # Thu 2027-01-07 is a holiday: that delivery moves to Fri 01-08, so a list starting on 01-08 must include it
    hol = [date(2027, 1, 7)]
    assert deliveries(date(2027, 1, 8), MON_THU, hol, 2) == [date(2027, 1, 8), date(2027, 1, 11)]
    assert next_delivery(date(2027, 1, 8), MON_THU, hol) == date(2027, 1, 8)
