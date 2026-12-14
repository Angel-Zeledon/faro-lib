"""Fresh-food newsvendor maths (D2-01). Expectations are hand-derived."""
from datetime import date, timedelta

import pytest

from forecasting_core.retail.newsvendor import (
    critical_ratio,
    empirical_quantile_order,
    fresh_order_quantity,
    waste_and_availability,
    weekday_factors,
)

# z(0.30) = -0.5244005 (standard normal quantile)
FACTORS = [0.8, 0.9, 0.9, 1.0, 1.2, 1.4, 0.8]


def test_critical_ratio():
    # cu / (cu + co) = 0.30 / (0.30 + 0.70)
    assert critical_ratio(margin=0.30, waste_cost=0.70) == pytest.approx(0.30, abs=1e-9)
    assert critical_ratio(margin=0.5, waste_cost=0.5) == pytest.approx(0.5, abs=1e-9)
    with pytest.raises(ValueError):
        critical_ratio(margin=0.0, waste_cost=0.7)
    with pytest.raises(ValueError):
        critical_ratio(margin=-1.0, waste_cost=0.7)
    with pytest.raises(ValueError):
        critical_ratio(margin=0.3, waste_cost=0.0)


def test_normal_quantile_order():
    # Q = 100 + (-0.5244005) * 20 = 89.51199
    r = fresh_order_quantity(base_mean=100, base_sd=20, factors=[1.0] * 7, start_weekday=0,
                             days_covered=1, critical_ratio=0.30)
    assert r.quantity == pytest.approx(89.511990, abs=1e-5)
    assert r.z == pytest.approx(-0.5244005, abs=1e-6)
    assert r.days_covered == 1


def test_weekday_factors():
    start = date(2027, 1, 4)  # Monday
    week = [40, 45, 45, 50, 60, 70, 40]
    data = [(start + timedelta(days=i), float(week[i % 7])) for i in range(14)]
    assert weekday_factors(data) == pytest.approx([0.8, 0.9, 0.9, 1.0, 1.2, 1.4, 0.8], abs=1e-9)
    short = [(start + timedelta(days=i), float(week[i % 7])) for i in range(10)]
    assert weekday_factors(short) == [1.0] * 7


def test_friday_cover_three_days():
    # Fri, Sat, Sun factors 1.2, 1.4, 0.8 -> mean 50*3.4 = 170
    # sd = 10*sqrt(1.44+1.96+0.64) = 10*sqrt(4.04) = 20.099751
    # Q = 170 - 0.5244005*20.099751 = 159.459680 ; minus 20 on hand = 139.459680
    r = fresh_order_quantity(base_mean=50, base_sd=10, factors=FACTORS, start_weekday=4,
                             days_covered=3, critical_ratio=0.30, usable_on_hand=20)
    assert r.mean == pytest.approx(170.0, abs=1e-9)
    assert r.sd == pytest.approx(20.099751, abs=5e-7)
    assert r.quantity == pytest.approx(139.459680, abs=5e-6)


def test_shelf_life_caps_days():
    # 2 days: Fri+Sat -> mean 130, sd 10*sqrt(3.4)=18.439089
    # Q = 130 - 0.5244005*18.439089 = 120.330532
    r = fresh_order_quantity(base_mean=50, base_sd=10, factors=FACTORS, start_weekday=4,
                             days_covered=3, critical_ratio=0.30, shelf_life_days=2)
    assert r.days_covered == 2
    assert r.mean == pytest.approx(130.0, abs=1e-9)
    assert r.sd == pytest.approx(18.439089, abs=5e-7)
    assert r.quantity == pytest.approx(120.330532, abs=5e-6)


def test_quantity_floored_at_zero():
    r = fresh_order_quantity(base_mean=10, base_sd=1, factors=[1.0] * 7, start_weekday=0,
                             days_covered=1, critical_ratio=0.5, usable_on_hand=50)
    assert r.quantity == 0.0


def test_empirical_quantile():
    # position 0.3*(5-1)=1.2 -> 90 + 0.2*(100-90) = 92
    assert empirical_quantile_order([80, 90, 100, 110, 120], 0.30) == pytest.approx(92.0, abs=1e-9)
    assert empirical_quantile_order([80, 90, 100, 110, 120], 0.30, usable_on_hand=30) == pytest.approx(62.0)


def test_waste_and_availability():
    waste, avail = waste_and_availability(received=100, sold=88, days=28, stockout_days=2)
    assert waste == pytest.approx(0.12, abs=1e-9)
    assert avail == pytest.approx(26 / 28, abs=1e-9)  # 0.928571
    assert waste_and_availability(received=0, sold=0, days=28, stockout_days=0)[0] is None
