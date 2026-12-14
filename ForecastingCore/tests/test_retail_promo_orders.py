"""Promo build, post-promo dip and leftover projection (D2-06). Hand-derived values."""
from datetime import date, timedelta

import pytest

from forecasting_core.retail.promo_orders import (
    arrival_deadline,
    projected_leftover,
    promo_daily_demand,
    promo_extra_cover,
)

START, END = date(2027, 3, 1), date(2027, 3, 14)


def _demand(**kw):
    return promo_daily_demand(10.0, start=START, end=END, uplift_pct=80, dip_days=7, dip_pct=15, **kw)


def test_profile_totals():
    d = _demand()
    promo = [v for k, v in d.items() if START <= k <= END]
    dip = [v for k, v in d.items() if k > END]
    assert len(promo) == 14 and sum(promo) == pytest.approx(252.0)  # 14 * 18
    assert len(dip) == 7 and sum(dip) == pytest.approx(59.5)  # 7 * 8.5
    assert min(d) == START and max(d) == date(2027, 3, 21)  # default horizon: start .. end + dip_days
    assert sum(d.values()) == pytest.approx(311.5)


def test_horizon_end_pads_with_base_and_clips():
    d = _demand(horizon_end=date(2027, 3, 24))
    assert d[date(2027, 3, 24)] == pytest.approx(10.0)  # outside = base
    assert sum(d.values()) == pytest.approx(311.5 + 3 * 10.0)
    d = _demand(horizon_end=date(2027, 3, 10))
    assert max(d) == date(2027, 3, 10)


def test_arrival_deadline():
    assert arrival_deadline(START, 4) == date(2027, 2, 25)


def test_extra_cover():
    # 4 days of (18 - 10) = 32
    assert promo_extra_cover(10.0, _demand(), start=START, days=4) == pytest.approx(32.0)


def test_leftover():
    r = projected_leftover(400, _demand())
    assert r.leftover == pytest.approx(88.5) and r.shortfall == 0.0 and r.on == date(2027, 3, 21)
    r = projected_leftover(300, _demand())
    assert r.leftover == 0.0 and r.shortfall == pytest.approx(11.5)


def test_input_validation():
    with pytest.raises(ValueError, match="empty"):
        projected_leftover(100, {})
    with pytest.raises(ValueError, match="end"):
        promo_daily_demand(10.0, start=END, end=START, uplift_pct=80)
    with pytest.raises(ValueError, match="dip_pct"):
        promo_daily_demand(10.0, start=START, end=END, uplift_pct=80, dip_days=3, dip_pct=101)
    # a 100 % dip is allowed (zero demand)
    d = promo_daily_demand(10.0, start=START, end=END, uplift_pct=80, dip_days=1, dip_pct=100)
    assert d[date(2027, 3, 15)] == 0.0
