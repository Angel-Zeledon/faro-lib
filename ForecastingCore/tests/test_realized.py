import pytest

from forecasting_core.evaluation.realized import (
    BIAS_NOTABLE, MIN_POINTS_FOR_VERDICT, compare_forecast_to_actuals, verdict_for,
)


def _days(n, f, a):
    return ({f"2026-01-{d:02d}": f for d in range(1, n + 1)},
            {f"2026-01-{d:02d}": a for d in range(1, n + 1)})


def test_metrics_wape_mape_bias_by_hand():
    out = compare_forecast_to_actuals(
        {"A": {"d1": 12.0, "d2": 8.0}}, {"A": {"d1": 10.0, "d2": 10.0}})
    a = out["aggregate"]
    assert a["wape"] == pytest.approx(4 / 20)          # |2|+|-2| over 20
    assert a["mape"] == pytest.approx((0.2 + 0.2) / 2)
    assert a["bias"] == pytest.approx(0.0)              # over and under cancel
    assert a["total_forecast"] == 20 and a["total_actual"] == 20


def test_bias_sign_positive_when_forecast_runs_high():
    f, a = _days(10, 15.0, 10.0)
    out = compare_forecast_to_actuals({"A": f}, {"A": a})
    assert out["aggregate"]["bias"] == pytest.approx(0.5)
    v = out["aggregate"]["verdict"]
    assert v["direction"] == "over" and v["level"] == "poor"


def test_bias_negative_means_under_forecasting():
    f, a = _days(10, 8.0, 10.0)
    v = compare_forecast_to_actuals({"A": f}, {"A": a})["aggregate"]["verdict"]
    assert v["direction"] == "under" and v["level"] == "good"   # wape 0.2


def test_only_dates_in_both_are_compared_and_missing_is_not_zero():
    out = compare_forecast_to_actuals(
        {"A": {"d1": 5.0, "d2": 5.0, "d3": 5.0}}, {"A": {"d1": 5.0}})
    assert out["aggregate"]["n_points"] == 1
    assert out["skipped_points"] == 2
    assert out["aggregate"]["wape"] == 0.0


def test_zero_actual_volume_gives_undefined_wape_not_a_crash():
    out = compare_forecast_to_actuals({"A": {"d1": 3.0}}, {"A": {"d1": 0.0}})
    assert out["aggregate"]["wape"] is None and out["aggregate"]["mape"] is None
    assert out["aggregate"]["verdict"]["level"] == "no_data"


def test_no_overlap_is_no_data():
    out = compare_forecast_to_actuals({"A": {"d1": 3.0}}, {"B": {"d1": 3.0}})
    assert out["aggregate"]["verdict"]["level"] == "no_data"
    assert out["skus"] == [] and out["skipped_points"] == 1


def test_few_points_are_too_little_to_judge():
    f, a = _days(MIN_POINTS_FOR_VERDICT - 1, 10.0, 10.0)
    v = compare_forecast_to_actuals({"A": f}, {"A": a})["aggregate"]["verdict"]
    assert v["level"] == "too_little"


def test_skus_sorted_worst_first_and_series_summed_by_date():
    out = compare_forecast_to_actuals(
        {"good": {"d1": 10.0, "d2": 10.0}, "bad": {"d1": 30.0, "d2": 30.0}},
        {"good": {"d1": 10.0, "d2": 10.0}, "bad": {"d1": 10.0, "d2": 10.0}})
    assert [s["sku"] for s in out["skus"]] == ["bad", "good"]
    assert out["aggregate"]["series"][0] == {"date": "d1", "forecast": 40.0, "actual": 20.0}
    assert out["aggregate"]["n_skus"] == 2


def test_verdict_levels_cover_thresholds():
    assert verdict_for(0.20, 0.0, 10)["level"] == "good"
    assert verdict_for(0.21, 0.0, 10)["level"] == "fair"
    assert verdict_for(0.40, 0.0, 10)["level"] == "fair"
    assert verdict_for(0.41, 0.0, 10)["level"] == "poor"
    assert verdict_for(0.1, BIAS_NOTABLE + 0.01, 10)["direction"] == "over"
    assert verdict_for(0.1, BIAS_NOTABLE, 10)["direction"] == "balanced"


# ── describe_overlap: where a dataset sits against the forecast window ───────

from forecasting_core.evaluation.realized import describe_overlap


@pytest.mark.parametrize("data,expected", [
    (("2026-01-01", "2026-03-31"), "covers"),
    (("2026-02-01", "2026-03-31"), "partial"),
    (("2026-01-01", "2026-02-10"), "partial"),
    (("2025-01-01", "2025-12-20"), "ends_before_forecast"),
    (("2026-04-01", "2026-05-01"), "starts_after_forecast"),
])
def test_describe_overlap_relations(data, expected):
    out = describe_overlap("2026-01-15", "2026-03-15", *data)
    assert out["relation"] == expected


def test_describe_overlap_numbers():
    out = describe_overlap("2026-01-15", "2026-03-15", "2025-01-01", "2025-12-20")
    assert out["gap_days"] == 26 and out["overlap_from"] is None
    out = describe_overlap("2026-01-15", "2026-03-15", "2026-02-01", "2026-03-31")
    assert (out["overlap_from"], out["overlap_to"]) == ("2026-02-01", "2026-03-15")
    assert describe_overlap(None, "2026-03-15", "2026-02-01", "2026-03-31")["relation"] == "unknown"

# ── degradation vs training-time accuracy ───────────────────────────────────

from forecasting_core.evaluation.realized import (  # noqa: E402
    assess_degradation, baseline_wape, training_wape_by_series,
)


def test_training_wape_uses_the_champion_row_and_drops_meaningless_scores():
    rows = [
        {"sku": "A", "model": "lgbm", "wape": 0.2, "mae": 3.0},
        {"sku": "A", "model": "naive", "wape": 0.1, "mae": 1.0, "type": "baseline"},
        {"sku": "A", "model": "prophet", "wape": 0.05, "mae": 1.0},   # not the champion
        {"sku": "B", "model": "lgbm", "wape": 0.0, "mae": 0.0},        # 0/0: no demand
        {"sku": "C", "model": "lgbm", "wape": 9e8, "mae": 5.0},        # epsilon artefact
        {"sku": "D", "model": "lgbm", "wape": float("nan"), "mae": 1.0},
    ]
    champs = {s: "lgbm" for s in "ABCD"}
    assert training_wape_by_series(rows, champs) == {"A": 0.2}


def test_baseline_is_weighted_by_realised_volume_and_ignores_unsold_series():
    base = baseline_wape({"A": 0.1, "B": 0.5, "C": 0.9},
                         {"A": 90.0, "B": 10.0, "C": 0.0, "Z": 5.0})
    assert base == pytest.approx((0.1 * 90 + 0.5 * 10) / 100)
    assert baseline_wape({"A": 0.1}, {"B": 3.0}) is None
    assert baseline_wape({"A": 0.1}, {"A": 0.0}) is None


def test_degradation_flags_only_a_material_and_well_supported_worsening():
    d = assess_degradation(0.20, 0.30, 50)
    assert d["status"] == "degraded"
    assert d["degradation_pct"] == pytest.approx(50.0)
    # +50% relative but only 2 pp absolute: an excellent forecast stays stable.
    assert assess_degradation(0.04, 0.06, 50)["status"] == "stable"
    # Below the relative threshold.
    assert assess_degradation(0.20, 0.24, 50)["status"] == "stable"
    # Too few points to judge, even though the numbers look bad.
    assert assess_degradation(0.20, 0.60, 3)["status"] == "too_little"
    # Doing better than at training time is stable, with a negative figure.
    better = assess_degradation(0.30, 0.20, 50)
    assert better["status"] == "stable" and better["degradation_pct"] < 0


def test_degradation_without_a_usable_baseline_says_so():
    assert assess_degradation(None, 0.3, 50)["status"] == "no_baseline"
    assert assess_degradation(0.0, 0.3, 50)["status"] == "no_baseline"
    assert assess_degradation(0.2, None, 50)["status"] == "no_baseline"


# ── Forecast value added ─────────────────────────────────────────────────────

def _fva_points(n, base, adjusted, actual):
    return [{"base": base, "adjusted": adjusted, "actual": actual} for _ in range(n)]


def test_value_added_by_hand_when_the_adjustment_helped():
    from forecasting_core.evaluation.realized import forecast_value_added
    # model said 100, planner said 120, reality 118: error 18 -> 2 per point.
    out = forecast_value_added(_fva_points(6, 100.0, 120.0, 118.0))
    assert out["base_error"] == pytest.approx(108.0)
    assert out["adjusted_error"] == pytest.approx(12.0)
    assert out["improvement_pct"] == pytest.approx((108 - 12) / 108 * 100)   # ~88.9
    assert out["base_wape"] == pytest.approx(108 / (118 * 6))
    assert (out["better_points"], out["worse_points"]) == (6, 0)
    assert out["verdict"] == "improved"


def test_value_added_is_negative_when_the_adjustment_hurt():
    from forecasting_core.evaluation.realized import forecast_value_added
    # the model alone was exact: nothing to improve on, so no ratio is invented.
    exact = forecast_value_added(_fva_points(5, 100.0, 130.0, 100.0))
    assert exact["base_error"] == 0 and exact["improvement_pct"] is None
    # ...but an adjustment that moved an exact model off the sale cost something:
    # "worsened", as the consensus and demand-plan readings already say.
    assert exact["verdict"] == "worsened" and exact["worse_points"] == 5
    # Both exact: nothing changed, nothing to grade either way.
    both = forecast_value_added(_fva_points(5, 100.0, 100.0, 100.0))
    assert both["improvement_pct"] is None and both["verdict"] == "neutral"
    # model off by 10, planner off by 20: error doubled.
    worse = forecast_value_added(_fva_points(5, 100.0, 130.0, 110.0))
    assert worse["improvement_pct"] == pytest.approx((50 - 100) / 50 * 100)   # -100
    assert worse["verdict"] == "worsened" and worse["worse_points"] == 5


def test_value_added_neutral_band_and_too_little_floor():
    from forecasting_core.evaluation.realized import forecast_value_added
    small = forecast_value_added(_fva_points(5, 100.0, 99.0, 90.0))     # 10 -> 9 per point
    assert small["improvement_pct"] == pytest.approx(10.0) and small["verdict"] == "improved"
    flat = forecast_value_added(_fva_points(5, 100.0, 100.0, 90.0))
    assert flat["improvement_pct"] == 0.0 and flat["verdict"] == "neutral"
    assert forecast_value_added(_fva_points(4, 100.0, 120.0, 118.0))["verdict"] == "too_little"
    assert forecast_value_added([])["verdict"] == "no_data"


def test_value_added_by_group_ranks_best_first_and_keeps_the_key():
    from forecasting_core.evaluation.realized import forecast_value_added_by
    pts = ([{"who": "ana", **p} for p in _fva_points(5, 100.0, 120.0, 118.0)]
           + [{"who": "bob", **p} for p in _fva_points(5, 100.0, 130.0, 110.0)])
    rows = forecast_value_added_by(pts, "who")
    assert [r["who"] for r in rows] == ["ana", "bob"]
    assert rows[0]["verdict"] == "improved" and rows[1]["verdict"] == "worsened"
