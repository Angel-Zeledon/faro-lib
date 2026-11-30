"""
Policy backtest of the safety-stock method on lumpy demand.

The normal cushion `z * sigma * sqrt(L)` assumes the lead-time demand is bell
shaped. On lumpy demand (rare, large orders) it is not, so the cushion is too
small and the buyer's fill rate falls short of the service level they asked for.
The empirical cushion (the quantile of the series' own lead-time sums) is the
method the product uses for intermittent SKUs; this file replays BOTH over the
same real demand with `simulate_policy` and pins the two fill rates.
"""
import numpy as np
import pytest

from forecasting_core.business.policy_backtest import simulate_policy
from forecasting_core.evaluation.lead_time_demand import (
    intermittent_lead_time_offsets, lead_time_sums,
)
from scipy import stats

LEAD = 7
REVIEW = 1
SERVICE = 0.95


def _lumpy(rng, n, p=0.05, mean_size=40.0):
    occurs = rng.random(n) < p
    sizes = np.ceil(rng.exponential(mean_size, n))
    return np.where(occurs, sizes, 0.0)


def _pooled(seeds, n_hist, n_future, p, mean_size):
    """Pooled over many SKUs: share of lead-time windows the reorder point
    covered (the quantity the service level promises), units filled, and
    buckets with no stock-out, for each cushion."""
    names = ("normal", "empirical")
    acc = {k: {"short": 0.0, "stockout": 0, "buckets": 0, "covered": 0, "windows": 0}
           for k in names}
    total = 0.0
    horizon = LEAD + REVIEW
    for seed in seeds:
        rng = np.random.default_rng(seed)
        demand = _lumpy(rng, n_hist + n_future, p, mean_size)
        history, future = demand[:n_hist], demand[n_hist:]
        rate, sigma = float(history.mean()), float(history.std())
        forecast = np.full(horizon + 2, rate)
        ss = {
            "normal": stats.norm.ppf(SERVICE) * sigma * np.sqrt(horizon),
            "empirical": intermittent_lead_time_offsets(
                history, forecast, [horizon], [SERVICE], seed=seed)[horizon][SERVICE],
        }
        sums = lead_time_sums(future, horizon)
        total += float(future.sum())
        for name, v in ss.items():
            res = simulate_policy(
                future, np.full(future.size + horizon, rate), LEAD, v,
                initial_stock=rate * horizon + v, review_period=REVIEW)
            a = acc[name]
            a["short"] += res.units_short
            a["stockout"] += res.stockout_buckets
            a["buckets"] += res.n_buckets
            a["covered"] += int((sums <= rate * horizon + v + 1e-9).sum())
            a["windows"] += sums.size
    return {k: {"coverage": a["covered"] / a["windows"],
                "fill_rate": 1 - a["short"] / total,
                "in_stock": 1 - a["stockout"] / a["buckets"]} for k, a in acc.items()}


CONFIGS = ((0.3, 3.0), (0.2, 5.0), (0.12, 4.0), (0.08, 3.0), (0.05, 10.0))


@pytest.mark.parametrize("p,mean_size", CONFIGS)
def test_empirical_cushion_reaches_the_service_level_the_normal_one_misses(p, mean_size):
    r = _pooled(range(25), 800, 1600, p, mean_size)
    # Out-of-sample share of lead-time windows the reorder point covered, at a
    # promised 95%. Measured (seeds fixed): normal 0.926-0.933, empirical
    # 0.943-0.951.
    assert r["normal"]["coverage"] < 0.94, r
    assert r["empirical"]["coverage"] >= 0.94, r
    assert abs(r["empirical"]["coverage"] - SERVICE) < 0.012, r
    assert r["empirical"]["coverage"] - r["normal"]["coverage"] >= 0.008, r


@pytest.mark.parametrize("p,mean_size", CONFIGS)
def test_the_empirical_policy_also_fills_more_units_and_stocks_out_less(p, mean_size):
    r = _pooled(range(25), 800, 1600, p, mean_size)
    assert r["empirical"]["fill_rate"] > r["normal"]["fill_rate"] + 0.01, r
    assert r["empirical"]["in_stock"] > r["normal"]["in_stock"], r


def test_advisor_uses_the_empirical_quantile_only_for_intermittent_history():
    from forecasting_core.business.inventory import InventoryAdvisor

    rng = np.random.default_rng(3)
    lumpy = _lumpy(rng, 600, 0.08, 30.0)
    smooth = rng.poisson(20, 600).astype(float)
    forecast = np.full(30, float(lumpy.mean()))
    adv = InventoryAdvisor(SERVICE, LEAD)

    base = adv.recommend("A", forecast, current_stock=50.0, demand_std=5.0)
    withhist = adv.recommend("A", forecast, current_stock=50.0, demand_std=5.0,
                             demand_history=lumpy)
    assert base.details["safety_stock_method"] == "normal"
    assert withhist.details["safety_stock_method"] == "empirical_lead_time_demand"
    expected = float(np.quantile(lead_time_sums(lumpy, LEAD), SERVICE))
    assert withhist.reorder_point == pytest.approx(expected, rel=0.08)
    assert withhist.safety_stock != base.safety_stock

    # A smooth SKU is byte-identical with or without its history.
    f2 = np.full(30, float(smooth.mean()))
    a = adv.recommend("B", f2, current_stock=50.0, demand_std=4.0)
    b = adv.recommend("B", f2, current_stock=50.0, demand_std=4.0, demand_history=smooth)
    assert a == b


def test_advisor_without_history_is_unchanged_by_the_new_argument():
    from forecasting_core.business.inventory import InventoryAdvisor

    adv = InventoryAdvisor(SERVICE, LEAD)
    fc = np.full(30, 4.0)
    r = adv.recommend("C", fc, current_stock=10.0, demand_std=2.0)
    z = float(stats.norm.ppf(SERVICE))
    assert r.safety_stock == pytest.approx(round(z * 2.0 * np.sqrt(LEAD), 2))
    assert r.reorder_point == pytest.approx(round(4.0 * LEAD + z * 2.0 * np.sqrt(LEAD), 2))
