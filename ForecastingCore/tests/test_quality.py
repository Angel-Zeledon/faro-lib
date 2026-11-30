"""Quality analysis on synthetic production runs with a KNOWN answer.

Scrap depends on temperature through a step at 190 (+3 points), one raw-material
lot (L07) adds 2.5 points, humidity and line speed are noise. The analysis has
to find the temperature, the threshold and the lot, and must not accuse the
noise parameters or the good lots.
"""
import numpy as np
import pandas as pd
import pytest

from forecasting_core.quality import MIN_RUNS, QualityRefused, analyze_quality
from forecasting_core.quality import spc

PARAMS = ["temperature", "line_speed", "humidity"]


def make_runs(n=600, seed=1, bad_lot="L07", step=3.0, lot_effect=2.5):
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2026-01-01", periods=n, freq="2h", tz="UTC")
    temp = rng.normal(185, 5, n)
    speed = rng.normal(100, 8, n)
    hum = rng.normal(50, 10, n)
    lot = np.array([f"L{(i * 10 // n) + 1:02d}" for i in range(n)])
    scrap = 2.0 + step * (temp > 190) + lot_effect * (lot == bad_lot) + rng.normal(0, 0.4, n)
    scrap = np.clip(scrap, 0, 100)
    qty_in = np.full(n, 1000.0)
    return pd.DataFrame({
        "run_id": np.arange(n), "run_ts": ts, "line": np.where(np.arange(n) % 2, "A", "B"),
        "sku": "WIDGET", "lot": lot, "qty_in": qty_in, "qty_scrap": qty_in * scrap / 100,
        "scrap_pct": scrap, "temperature": temp, "line_speed": speed, "humidity": hum,
    })


@pytest.fixture(scope="module")
def result():
    return analyze_quality(make_runs(), PARAMS, target_pct=4.0, unit_costs={"WIDGET": 2.5})


def test_model_is_reliable_and_error_is_cross_validated(result):
    m = result["model"]
    assert m["kind"] == "gradient_boosting"
    assert m["reliable"] and m["cv_r2"] > 0.4  # the lot effect is not a model input, so R2 tops out near 0.55
    assert m["cv_mae"] < 0.75 * m["baseline_mae"]


def test_temperature_is_the_dominant_parameter_and_noise_is_not(result):
    infl = result["influence"]
    assert infl[0]["parameter"] == "temperature"
    assert infl[0]["share"] > 0.7
    assert infl[0]["direction"] == "up"
    noise = {d["parameter"]: d for d in infl}
    assert noise["humidity"]["share"] < 0.1 and noise["line_speed"]["share"] < 0.1
    assert noise["humidity"]["effect"] is None or not noise["humidity"]["effect"]["significant"]


def test_threshold_near_190_with_the_known_gap(result):
    e = result["influence"][0]["effect"]
    assert e["significant"] and e["higher_side_is_worse"]
    assert abs(e["threshold"] - 190) < 1.5
    assert 2.0 < e["mean_high"] - e["mean_low"] < 4.5


def test_best_runs_sit_below_the_threshold(result):
    r = next(r for r in result["best_ranges"] if r["parameter"] == "temperature")
    assert r["best_high"] <= 192 and r["best_median"] < r["overall_median"]


def test_bad_lot_found_and_good_lots_not_accused(result):
    lots = result["lots"]
    assert lots["available"] and lots["significant"]
    flagged = {r["lot"] for r in lots["lots"] if r["significant"] and r["worse"]}
    assert flagged == {"L07"}
    assert lots["kruskal_p"] < 0.001


def test_recommendations_mention_temperature_and_lot(result):
    codes = [r["code"] for r in result["recommendations"]]
    assert "threshold_effect" in codes and "lot_effect" in codes
    t = next(r for r in result["recommendations"] if r["code"] == "threshold_effect")
    assert t["params"]["parameter"] == "temperature" and t["params"]["worse_side"] == "above"
    assert "temperature above" in t["text"]


def test_waste_numbers_are_the_data_not_the_model(result):
    df = make_runs()
    w = result["waste"]["total"]
    assert w["waste_pct"] == pytest.approx(100 * df.qty_scrap.sum() / df.qty_in.sum())
    assert w["cost_of_waste"] == pytest.approx(df.qty_scrap.sum() * 2.5)
    assert w["uncosted_scrap_units"] == 0


def test_cost_is_absent_not_zero_when_unit_cost_is_unknown():
    out = analyze_quality(make_runs(), PARAMS)
    assert out["waste"]["total"]["cost_of_waste"] is None
    assert out["waste"]["total"]["uncosted_scrap_units"] > 0
    assert out["waste"]["cost_known"] is False


def test_refuses_below_minimum_runs_with_a_code():
    with pytest.raises(QualityRefused) as e:
        analyze_quality(make_runs(MIN_RUNS - 1), PARAMS)
    assert e.value.code == "quality_too_few_runs" and e.value.params["runs"] == MIN_RUNS - 1


def test_refuses_without_parameters_and_with_constant_ones():
    with pytest.raises(QualityRefused) as e:
        analyze_quality(make_runs(), [])
    assert e.value.code == "quality_no_parameters"
    df = make_runs()
    df["flat"] = 5.0
    with pytest.raises(QualityRefused) as e:
        analyze_quality(df, ["flat"])
    assert e.value.code == "quality_no_usable_parameters"


def test_few_rows_fall_back_to_a_linear_model_and_still_validate():
    df = make_runs(80, seed=3)
    df["scrap_pct"] = 2.0 + 0.15 * (df["temperature"] - 185) + np.random.default_rng(3).normal(0, 0.2, 80)
    df["qty_scrap"] = df["qty_in"] * df["scrap_pct"] / 100
    out = analyze_quality(df, PARAMS)
    assert out["model"]["kind"] == "linear" and out["model"]["reliable"]
    assert out["influence"][0]["parameter"] == "temperature"


def test_pure_noise_is_declared_unreliable_and_gives_no_parameter_advice():
    df = make_runs(400, seed=5, step=0.0, lot_effect=0.0)
    out = analyze_quality(df, PARAMS)
    assert out["model"]["reliable"] is False
    codes = [r["code"] for r in out["recommendations"]]
    assert codes[0] == "model_unreliable" and "threshold_effect" not in codes
    assert out["lots"]["significant"] is False


def test_predicted_scrap_above_target_flags_only_recent_hot_runs():
    df = make_runs()
    df.loc[df.index[-3:], "temperature"] = 200.0  # hot runs at the very end
    out = analyze_quality(df, PARAMS, target_pct=4.0)
    pred = [d for d in out["deviations"] if d["kind"] == "predicted_above_target"]
    assert pred and {d["run_id"] for d in pred} >= set(df.run_id.iloc[-3:].tolist()) - {0}
    cutoff = df.run_ts.iloc[-50].isoformat()
    assert all(d["run_ts"] >= cutoff for d in pred)


def test_spc_flags_a_shift_after_the_baseline_and_stays_quiet_when_stable():
    rng = np.random.default_rng(9)
    stable = rng.normal(100, 2, 120)
    assert [h for h in spc.rule_hits((stable - 100) / 2) if h[0] > 30 and h[1] == spc.RULE_BEYOND_3] == []
    shifted = stable.copy()
    shifted[90:] += 8  # +4 sigma
    hits = spc.rule_hits((shifted - 100) / 2)
    assert any(i == 90 and r == spc.RULE_BEYOND_3 for i, r, _ in hits)


def test_control_charts_use_baseline_limits_and_report_the_drifting_parameter():
    df = make_runs(300, seed=11, step=0.0, lot_effect=0.0)
    df["line"] = "A"
    df.loc[df.index[240:], "humidity"] += 40  # drift in the monitored window only
    out = analyze_quality(df, PARAMS)
    hum = [c for c in out["control"]["charts"] if c["series"] == "humidity"][0]
    assert hum["mean"] == pytest.approx(50, abs=3) and hum["baseline_runs"] == 90
    dev = [d for d in out["deviations"] if d["series"] == "humidity" and d["kind"] == "control_limit"]
    assert dev and all(d["side"] == "high" for d in dev)
    assert any(d["run_id"] == 240 and d["rule"] == spc.RULE_BEYOND_3 for d in dev)
    assert sum(d["run_id"] < 240 for d in dev) <= 2  # false alarms stay rare in the stable stretch


def test_scrap_rate_is_monitored_on_the_upper_side_only():
    df = make_runs(200, seed=13, step=0.0, lot_effect=0.0)
    df["line"] = "A"
    df.loc[df.index[150:], "scrap_pct"] = 0.0
    df["qty_scrap"] = 0.0 * df["qty_in"] + df["qty_in"] * df["scrap_pct"] / 100
    out = analyze_quality(df, PARAMS)
    assert not [d for d in out["deviations"] if d["series"] == "scrap_pct" and d["side"] == "low"]
