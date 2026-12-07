"""Price elasticity and price recommendations on data with a KNOWN answer."""
import numpy as np
import pytest

from forecasting_core.pricing import (
    bounds, estimate_elasticity, estimate_elasticity_pooled, recommend_price, simulate_price,
)


def synthetic(e=-1.5, n=420, seed=1, base_units=40.0, price_levels=(8.0, 9.0, 10.0, 11.0, 12.0),
              block=9, sigma=0.08, promo_every=None):
    """Daily sales from a constant-elasticity curve with weekday + yearly seasonality."""
    rng = np.random.default_rng(seed)
    start = np.datetime64("2025-01-01")
    dates = start + np.arange(n)
    levels = rng.choice(price_levels, size=n // block + 1)
    prices = np.repeat(levels, block)[:n].astype(float)
    dow = (dates.astype(int) + 3) % 7
    dow_eff = np.array([1.0, 1.0, 1.05, 1.1, 1.3, 1.5, 0.8])[dow]
    month = dates.astype("datetime64[M]").astype(int) % 12
    season = 1.0 + 0.3 * np.sin(2 * np.pi * month / 12)
    promo = np.zeros(n, bool)
    if promo_every:
        promo[::promo_every] = True
    lift = np.where(promo, 1.4, 1.0)
    mu = base_units * (prices / 10.0) ** e * dow_eff * season * lift
    units = mu * np.exp(rng.normal(0, sigma, n))
    return dates, units, prices, promo


def test_recovers_known_elasticity_within_tolerance():
    d, u, p, promo = synthetic(e=-1.5)
    r = estimate_elasticity(d, u, p, promo)
    assert r["status"] == "ok"
    assert r["elasticity"] == pytest.approx(-1.5, abs=0.15)
    assert r["ci_low"] < -1.5 < r["ci_high"]
    assert r["ci_high"] < 0
    assert {"trend", "day_of_week", "month"} <= set(r["controls"])
    assert r["price_min"] == 8.0 and r["price_max"] == 12.0


@pytest.mark.parametrize("true_e", [-0.6, -2.5])
def test_recovers_other_elasticities(true_e):
    d, u, p, promo = synthetic(e=true_e, seed=7)
    r = estimate_elasticity(d, u, p, promo)
    assert r["status"] == "ok"
    assert r["elasticity"] == pytest.approx(true_e, abs=0.2)


def test_promo_flag_keeps_a_promotion_from_biasing_the_price_effect():
    d, u, p, promo = synthetic(e=-1.5, seed=3, promo_every=6)
    with_flag = estimate_elasticity(d, u, p, promo)
    assert "promo" in with_flag["controls"]
    assert with_flag["elasticity"] == pytest.approx(-1.5, abs=0.2)


def test_refuses_when_price_never_moved():
    d, u, _, _ = synthetic()
    r = estimate_elasticity(d, u, np.full(len(d), 10.0))
    assert r["status"] == "refused" and r["code"] == "no_price_variation"
    assert r["elasticity"] is None


def test_refuses_when_price_moved_only_on_a_couple_of_days():
    d, u, _, _ = synthetic()
    p = np.full(len(d), 10.0)
    p[100] = 9.0
    r = estimate_elasticity(d, u, p)
    assert r["code"] == "no_price_variation"


def test_refuses_with_too_few_observations():
    d, u, p, _ = synthetic(n=60)
    r = estimate_elasticity(d[:12], u[:12], p[:12])
    assert r["code"] == "insufficient_observations"


def test_refuses_when_price_is_fully_explained_by_the_month():
    d, u, _, _ = synthetic(n=420)
    month = d.astype("datetime64[M]").astype(int) % 12
    p = 8.0 + month * 0.5          # a price that is a pure function of the month
    r = estimate_elasticity(d, u, p)
    assert r["status"] == "refused"
    assert r["code"] == "price_collinear_with_controls"


def test_refuses_without_a_valid_price():
    d, u, _, _ = synthetic(n=40)
    r = estimate_elasticity(d, u, np.zeros(len(d)))
    assert r["code"] == "no_price"


def test_zero_sales_days_are_dropped_and_counted():
    d, u, p, _ = synthetic()
    u = u.copy()
    u[:10] = 0
    r = estimate_elasticity(d, u, p)
    assert r["status"] == "ok" and r["n_zero_units"] == 10


def test_pooled_recovers_the_category_elasticity_when_each_sku_varies_little():
    groups = []
    for k in range(6):
        # Each SKU only ever moves between two close prices, too little alone.
        d, u, p, _ = synthetic(e=-1.5, n=120, seed=20 + k, base_units=20 + 10 * k,
                               price_levels=(9.8, 10.0, 10.2), block=12, sigma=0.05)
        groups.append({"dates": d, "units": u, "prices": p})
    r = estimate_elasticity_pooled(groups)
    assert r["status"] == "ok" and r["n_skus"] == 6
    assert r["elasticity"] == pytest.approx(-1.5, abs=0.5)
    assert r["ci_low"] < -1.5 < r["ci_high"]


def test_pooled_refuses_when_nothing_moves():
    d, u, _, _ = synthetic(n=120)
    r = estimate_elasticity_pooled([{"dates": d, "units": u, "prices": np.full(len(d), 5.0)}] * 3)
    assert r["code"] == "no_price_variation"


# ---------------------------------------------------------------- recommendations

ARGS = dict(current_price=10.0, unit_cost=6.0, units_per_day=20.0, elasticity=-2.0,
            ci_low=-2.6, ci_high=-1.4, current_stock=100.0, min_margin_pct=0.0,
            max_step_pct=10.0)


def test_recommendation_is_margin_maximizing_and_never_below_cost():
    # e = -2 -> unconstrained optimum is c*e/(1+e) = 12, capped by the 10% step.
    r = recommend_price(**ARGS)
    assert r["action"] == "raise" and r["recommended_price"] == 11.0
    assert r["recommended_price"] >= ARGS["unit_cost"]
    assert r["delta"]["margin"] > 0
    # The same price at the two ends of the elasticity interval brackets the gain.
    assert r["delta_if_elasticity_low"]["margin"] < r["delta"]["margin"] < r["delta_if_elasticity_high"]["margin"]


def test_floor_is_cost_plus_minimum_margin_even_for_a_strong_discount_case():
    r = recommend_price(**{**ARGS, "current_price": 6.5, "elasticity": -0.4,
                           "ci_low": -0.6, "ci_high": -0.2, "min_margin_pct": 20.0,
                           "max_step_pct": 50.0})
    # cost 6 / (1 - 0.2) = 7.5 is the floor: the 6.5 price is below it, so no price
    # under 7.5 may ever be suggested.
    assert r["action"] == "raise" and r["recommended_price"] == 9.75


@pytest.mark.parametrize("signal", ["PEDIR_YA", "PEDIR_PRONTO"])
def test_never_discounts_a_sku_about_to_run_out(signal):
    # Elastic enough that a cut would lift margin if it were allowed.
    r = recommend_price(**{**ARGS, "current_price": 12.0, "elasticity": -4.0,
                           "ci_low": -5.0, "ci_high": -3.0, "signal": signal})
    assert r["bounds"]["low"] >= 12.0
    assert r["action"] == "hold" and r["recommended_price"] is None  # cutting is the only gain, and it is barred


def test_urgent_signal_wins_over_overstock_flag():
    r = recommend_price(**{**ARGS, "signal": "PEDIR_YA", "overstock": True, "current_stock": 5000})
    assert r["recommended_price"] is None or r["recommended_price"] >= 10.0


def test_overstock_gets_the_smallest_markdown_that_reaches_the_target_coverage():
    r = recommend_price(**{**ARGS, "signal": "SOBRESTOCK", "current_stock": 2400.0,
                           "target_coverage_days": 90.0, "max_step_pct": 30.0})
    assert r["action"] == "promotion" and r["code"] == "markdown_reaches_target"
    assert 7.0 <= r["recommended_price"] < 10.0
    assert r["coverage_days_new"] <= 90.0 < r["coverage_days_now"]
    one_cent_higher = r["recommended_price"] + 0.01
    assert 2400.0 / (20.0 * (one_cent_higher / 10.0) ** -2.0) > 90.0  # one cent less discount misses it
    assert r["promotion_days"] >= 1


def test_overstock_reports_when_the_target_cannot_be_reached_within_guardrails():
    r = recommend_price(**{**ARGS, "signal": "SOBRESTOCK", "current_stock": 100000.0,
                           "max_step_pct": 10.0})
    assert r["action"] == "promotion" and r["code"] == "target_not_reached"
    assert r["recommended_price"] >= 9.0 - 1e-9


def test_dead_capital_flag_triggers_a_markdown_without_the_overstock_signal():
    r = recommend_price(**{**ARGS, "signal": "OK", "overstock": True, "current_stock": 2000.0,
                           "max_step_pct": 30.0})
    assert r["action"] == "promotion"


def test_competitor_band_caps_the_price():
    r = recommend_price(**{**ARGS, "competitor_low": 9.0, "competitor_high": 10.0,
                           "competitor_band_pct": 0.0})
    assert r["recommended_price"] is None or r["recommended_price"] <= 10.0


def test_no_recommendation_when_elasticity_is_not_significant():
    r = recommend_price(**{**ARGS, "elasticity": -0.3, "ci_low": -1.2, "ci_high": 0.6})
    assert r["action"] == "hold" and r["code"] == "elasticity_not_significant"
    assert r["recommended_price"] is None


@pytest.mark.parametrize("missing,code", [("unit_cost", "no_unit_cost"),
                                          ("units_per_day", "no_demand_baseline"),
                                          ("elasticity", "no_elasticity"),
                                          ("current_price", "no_current_price")])
def test_missing_inputs_are_a_code_not_a_guess(missing, code):
    r = recommend_price(**{**ARGS, missing: None})
    assert r["action"] == "hold" and r["code"] == code and r["recommended_price"] is None


def test_guardrails_conflict_is_reported():
    r = recommend_price(**{**ARGS, "competitor_low": 5.0, "competitor_high": 5.5,
                           "competitor_band_pct": 0.0, "unit_cost": 7.0})
    assert r["code"] == "guardrails_conflict"


def test_bounds_name_the_binding_rules():
    b = bounds(current_price=10.0, unit_cost=9.5, min_margin_pct=0.0, max_step_pct=10.0, signal=None)
    assert b["low"] == 9.5 and b["low_rule"] == "cost" and b["high"] == 11.0 and b["high_rule"] == "step"


# ---------------------------------------------------------------- simulator

def test_simulator_matches_the_curve_by_hand():
    s = simulate_price(current_price=10.0, new_price=11.0, unit_cost=6.0, units_per_day=20.0,
                       elasticity=-2.0, ci_low=-2.6, ci_high=-1.4, current_stock=200.0,
                       observed_min=9.0, observed_max=12.0, horizon_days=30)
    q_new = 20.0 * 1.1 ** -2.0
    assert s["expected"]["units"] == pytest.approx(q_new * 30)
    assert s["expected"]["margin"] == pytest.approx(q_new * 30 * 5.0)
    assert s["current"]["margin"] == pytest.approx(20.0 * 30 * 4.0)
    assert s["coverage_days_now"] == pytest.approx(10.0)
    assert s["coverage_days_new"] == pytest.approx(200.0 / q_new)
    assert s["warnings"] == []


def test_simulator_warns_instead_of_silently_allowing():
    s = simulate_price(current_price=10.0, new_price=5.0, unit_cost=6.0, units_per_day=20.0,
                       elasticity=-0.3, ci_low=-1.0, ci_high=0.4, observed_min=9.0, observed_max=12.0)
    assert {"below_cost", "outside_observed_price_range", "elasticity_not_significant"} <= set(s["warnings"])
    no_cost = simulate_price(current_price=10.0, new_price=9.0, unit_cost=None, units_per_day=20.0,
                             elasticity=-1.0)
    assert "no_unit_cost" in no_cost["warnings"] and no_cost["expected"]["margin"] is None


# ── Clearance floor economics (2026-12-06) ────────────────────────────────────

def test_clearance_floor_is_the_same_floor_the_recommendation_uses():
    from forecasting_core.pricing import floor_economics
    f = floor_economics(units=50.0, unit_cost=6.0, min_margin_pct=20.0, current_price=10.0)
    # 6 / (1 - 0.20) = 7.50, the `cost` floor of `bounds`.
    assert f["floor_price"] == 7.5
    assert f["floor_price"] == bounds(current_price=10.0, unit_cost=6.0, min_margin_pct=20.0,
                                      max_step_pct=50.0, signal=None)["low"]
    assert f["max_discount_pct"] == 25.0
    assert f["capital_at_cost"] == pytest.approx(300.0)
    assert f["recovery_at_floor"] == pytest.approx(375.0)
    assert f["recovery_vs_capital"] == pytest.approx(75.0)
    assert f["price_below_floor"] is False and f["code"] is None


def test_clearance_floor_rounds_up_to_the_cent_so_it_never_dips_under_the_margin():
    from forecasting_core.pricing import floor_economics
    f = floor_economics(units=3.0, unit_cost=1.0, min_margin_pct=10.0, current_price=2.0)
    assert f["floor_price"] == 1.12          # 1 / 0.9 = 1.111…, rounded UP
    assert f["max_discount_pct"] == 44.0


def test_clearance_with_a_price_already_under_the_floor_allows_no_discount():
    from forecasting_core.pricing import floor_economics
    f = floor_economics(units=10.0, unit_cost=6.0, min_margin_pct=20.0, current_price=7.0)
    assert f["price_below_floor"] is True and f["max_discount_pct"] == 0.0


def test_clearance_without_a_price_still_gives_the_floor_but_no_discount():
    from forecasting_core.pricing import floor_economics
    f = floor_economics(units=10.0, unit_cost=6.0, min_margin_pct=0.0, current_price=None)
    assert f["floor_price"] == 6.0 and f["recovery_at_floor"] == pytest.approx(60.0)
    assert f["max_discount_pct"] is None and f["code"] == "no_current_price"


@pytest.mark.parametrize("cost", [None, 0.0, -1.0])
def test_clearance_without_a_cost_is_a_code_never_a_zero(cost):
    from forecasting_core.pricing import floor_economics
    f = floor_economics(units=10.0, unit_cost=cost, min_margin_pct=10.0, current_price=9.0)
    assert f["code"] == "no_unit_cost"
    for key in ("floor_price", "capital_at_cost", "recovery_at_floor", "recovery_vs_capital",
                "max_discount_pct"):
        assert f[key] is None, key
