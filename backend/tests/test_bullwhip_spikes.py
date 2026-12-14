"""The proactive "upcoming spike" alert does not fire on noise or on weekly
batches (supply-chain audit 2026-12-13, task 4).

It used to compare the single highest forecast point with the lead-time mean,
so it fired on pure Poisson noise (+25..46%) and, on a distribution centre's
sell-in (each week's demand dispatched in one Monday batch), on every Monday
(+400..900%). Each alert tells a buyer to order ahead of a peak; firing on
those is the bullwhip itself. A spike now needs a WEEK of elevated demand, an
excess beyond the model's own error, and no weekly cycle.

All DB access is avoided by passing `items` and `forecasts` (offline).
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

import pytest

pytestmark = pytest.mark.offline

Z90 = 1.2816


def _poisson(rng: random.Random, lam: float) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _points(values: list[float], start: date, sigma: float | None) -> list[dict]:
    out = []
    for i, v in enumerate(values, start=1):
        p = {"date": (start + timedelta(days=i)).isoformat(), "value": float(v)}
        if sigma is not None:
            p["q90"] = float(v) + Z90 * sigma          # honest OOF band -> sigma
        out.append(p)
    return out


def _spikes(values: list[float], lead: int, sigma: float | None = None):
    from backend.inventory import service
    today = date.today()
    forecasts = {"SKU": {"lightgbm": {"forecast": _points(values, today, sigma)}}}
    items = [{"sku": "SKU", "display_name": "SKU", "has_forecast": True,
              "daily_demand": sum(values[:lead]) / max(1, len(values[:lead])),
              "lead_time_days": lead, "signal": "OK"}]
    return service.get_demand_spikes("t", "s", items=items, forecasts=forecasts)


def _sell_in_curve(seed: int, offset: int, horizon: int = 28) -> list[float]:
    """Poisson(10) a day, all of a week dispatched in ONE Monday batch;
    `offset` shifts which forecast step falls on the Monday."""
    rng = random.Random(seed)
    out: list[float] = []
    while len(out) < horizon + 7:
        week = sum(_poisson(rng, 10) for _ in range(7))
        out += [float(week)] + [0.0] * 6
    return out[offset:offset + horizon]


@pytest.mark.parametrize("offset", range(7))
@pytest.mark.parametrize("lead", [3, 7, 8, 10, 15])
@pytest.mark.parametrize("sigma", [None, 20.0])
def test_weekly_sell_in_batches_are_not_a_spike(offset, lead, sigma):
    for seed in range(5):
        assert _spikes(_sell_in_curve(seed, offset), lead, sigma) == [], (
            f"seed={seed} offset={offset} lead={lead}: a weekly batch was reported as a spike")


@pytest.mark.parametrize("lead", [3, 8, 10, 15])
def test_flat_poisson_noise_is_not_a_spike(lead):
    """A forecast of flat Poisson(10) demand wobbles around 10 (the LightGBM
    curves recorded below move with a standard deviation of ~1.2), and its
    honest error band says sigma ~ sqrt(10)."""
    sigma = math.sqrt(10)
    for seed in range(20):
        rng = random.Random(1000 + seed)
        curve = [max(0.0, rng.gauss(10.0, 1.5)) for _ in range(28)]
        assert _spikes(curve, lead, sigma) == [], f"seed={seed} lead={lead}: noise reported as a spike"


# The auditor's scenario (scratchpad audit p4, bullwhip_synth.py): a year of
# Poisson(10) sell-out and the same demand dispatched as one Monday batch a
# week, trained through ForecastEngine (LightGBM, 4 walk-forward folds, 28-day
# horizon), history ending on two different weekdays. These are the curves the
# engine produced, as [forecast, q90] per step. The old rule fired on all of
# them; none is a spike.
RECORDED = {
    "sellout_end_sun": [
        [9.79, 14.4], [8.01, 12.61], [9.14, 13.75], [9.87, 14.48], [10.02, 14.63], [9.23, 13.83],
        [11.8, 16.4], [6.98, 11.59], [9.39, 14.0], [10.46, 15.07], [10.81, 15.42], [10.89, 15.5],
        [10.48, 15.08], [9.48, 14.09], [11.53, 16.14], [9.46, 14.07], [11.5, 16.11], [9.81, 14.42],
        [10.73, 15.34], [10.99, 15.6], [9.32, 13.93], [12.32, 16.93], [9.79, 14.4], [9.59, 14.2],
        [9.81, 14.42], [9.85, 14.46], [9.73, 14.34], [10.33, 14.94]],
    "sellout_end_thu": [
        [9.09, 13.67], [8.16, 12.74], [7.62, 12.2], [9.25, 13.82], [10.37, 14.94], [8.03, 12.6],
        [10.23, 14.81], [9.96, 14.54], [9.35, 13.93], [11.05, 15.63], [7.92, 12.5], [9.66, 14.24],
        [8.21, 12.79], [12.08, 16.65], [10.82, 15.4], [10.44, 15.02], [9.85, 14.42], [9.95, 14.53],
        [8.99, 13.57], [11.35, 15.93], [9.76, 14.34], [10.67, 15.25], [11.35, 15.93], [10.8, 15.37],
        [10.26, 14.84], [9.3, 13.88], [10.95, 15.53], [9.66, 14.24]],
    "sellin_end_sun": [
        [68.33, 72.74], [0.0, 4.42], [0.0, 4.42], [0.0, 4.42], [0.0, 4.42], [0.0, 4.42], [0.0, 4.42],
        [67.77, 72.19], [0.0, 4.42], [0.11, 4.52], [0.15, 4.57], [0.11, 4.52], [0.11, 4.52],
        [0.19, 4.61], [65.51, 69.92], [0.0, 4.42], [0.17, 4.59], [0.15, 4.57], [0.11, 4.52],
        [0.1, 4.51], [0.3, 4.71], [66.1, 70.51], [0.0, 4.42], [0.14, 4.55], [0.16, 4.58],
        [0.18, 4.6], [0.18, 4.59], [0.08, 4.49]],
    "sellin_end_thu": [
        [0.04, 4.73], [0.0, 4.69], [0.0, 4.69], [68.28, 72.97], [0.0, 4.69], [0.0, 4.69], [0.0, 4.69],
        [0.0, 4.69], [0.0, 4.69], [0.0, 4.69], [67.72, 72.41], [0.0, 4.69], [0.03, 4.72],
        [0.11, 4.8], [0.06, 4.75], [0.05, 4.74], [0.03, 4.72], [65.5, 70.18], [0.0, 4.69],
        [0.23, 4.92], [0.13, 4.82], [0.05, 4.74], [0.02, 4.71], [0.15, 4.84], [66.14, 70.83],
        [0.0, 4.69], [0.03, 4.72], [0.1, 4.79]],
}


@pytest.mark.parametrize("name", sorted(RECORDED))
@pytest.mark.parametrize("lead", [3, 7, 8, 10, 15])
def test_recorded_engine_forecasts_raise_no_spike(name, lead):
    from backend.inventory import service
    today = date.today()
    pts = [{"date": (today + timedelta(days=i + 1)).isoformat(), "value": v, "q90": q}
           for i, (v, q) in enumerate(RECORDED[name])]
    items = [{"sku": "SKU", "has_forecast": True, "lead_time_days": lead, "signal": "OK"}]
    assert service.get_demand_spikes(
        "t", "s", items=items, forecasts={"SKU": {"lightgbm": {"forecast": pts}}}) == []


@pytest.mark.parametrize("sigma", [None, math.sqrt(20)])
def test_a_real_sustained_60pct_step_is_a_spike(sigma):
    values = [20.0] * 20 + [32.0] * 70          # +60% from day 21, held to the horizon
    alerts = _spikes(values, 10, sigma)
    assert len(alerts) == 1
    a = alerts[0]
    assert a["uplift_pct"] == 60
    assert a["baseline_diaria"] == 20.0 and a["peak_value"] == 32.0
    assert a["days_until_peak"] == 21          # the first day of the higher level


def test_a_step_inside_the_model_error_is_not_a_spike():
    """+30% over 7 days is above the relative bar but inside 2 sigma of the
    model's own daily error: not evidence of a peak."""
    values = [10.0] * 20 + [13.0] * 20
    assert _spikes(values, 10, sigma=3.0) == []
    assert len(_spikes(values, 10, sigma=None)) == 1     # no sigma: relative bar only


def test_the_response_shape_is_unchanged():
    values = [20.0] * 20 + [32.0] * 20
    (a,) = _spikes(values, 10)
    assert set(a) == {"sku", "display_name", "supplier", "baseline_diaria", "peak_value",
                      "uplift_pct", "peak_date", "days_until_peak", "lead_time_days",
                      "order_by_date", "already_late", "signal"}


# -- A curve too short for the weekly-cycle test (Wave A polish, Task 4 minor) --
# Rule (c) needs two full weeks of day-to-day changes (15 points). A 14-day
# horizon has 14. Ruling (fix round 1): the baseline stays the lead-time mean;
# on such a curve the alert is skipped only when week 2 repeats week 1 (the
# 7 day pairs correlate >= 0.8 AND no pair differs by more than a quarter of
# the curve's level), which is what weekly batching looks like.

@pytest.mark.parametrize("offset", range(7))
@pytest.mark.parametrize("lead", [1, 3, 5])
def test_a_14_day_curve_of_weekly_batches_is_not_a_spike(offset, lead):
    # 5 a day of steady sales plus a batch of 70 one day a week.
    values = [5.0 + (70.0 if (i + offset) % 7 == 0 else 0.0) for i in range(14)]
    assert _spikes(values, lead) == [], f"offset={offset} lead={lead}"


@pytest.mark.parametrize("offset", range(7))
def test_a_14_day_weekly_pattern_with_noise_is_not_a_spike(offset):
    rng = random.Random(offset)
    week = [5.0 + (70.0 if (i + offset) % 7 == 0 else 0.0) for i in range(7)]
    values = week + [v + rng.uniform(-1.0, 1.0) for v in week]
    assert _spikes(values, 1) == []


def test_a_real_step_on_a_14_day_curve_is_still_a_spike():
    values = [10.0] * 7 + [30.0] * 7
    (a,) = _spikes(values, 3)
    # Lead-time baseline (10), the higher week (30): +200 %.
    assert a["baseline_diaria"] == 10.0 and a["peak_value"] == 30.0
    assert a["uplift_pct"] == 200


def test_a_50pct_step_from_day_1_on_a_14_day_curve_is_a_spike():
    values = [10.0] + [15.0] * 13
    (a,) = _spikes(values, 1)
    assert a["baseline_diaria"] == 10.0 and a["peak_value"] == 15.0
    assert a["uplift_pct"] == 50


@pytest.mark.parametrize("lead", [1, 2, 3])
def test_a_tripling_from_day_3_on_a_14_day_curve_is_a_spike(lead):
    values = [10.0] * 3 + [30.0] * 11
    (a,) = _spikes(values, lead)
    assert a["baseline_diaria"] == 10.0 and a["peak_value"] == 30.0


def test_days_until_the_peak_count_from_the_tenants_today(monkeypatch):
    """Fix round 1: the spike alert counts from the tenant's calendar day."""
    from backend.inventory import service
    monkeypatch.setattr(service, "tenant_today",
                        lambda _tid, now=None: date.today() + timedelta(days=3))
    (a,) = _spikes([20.0] * 20 + [32.0] * 70, 10)
    assert a["days_until_peak"] == 18          # day 21 of the curve, 3 days on
