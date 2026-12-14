"""
Two ways a score in the metrics table said something it did not mean
(supply-chain audit, task 3):

* A validation window with no demand divided by `1e-8`: WAPE ~1e9, shown raw
  on the metrics table and read as a score by anything that ranked on it.
* Every model was scored with the product's 3:1 shortfall-to-surplus cost,
  whatever stockout multiplier the tenant had configured.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from forecasting_core.evaluation.champion import select_champions
from forecasting_core.evaluation.metrics import (
    DEFAULT_STOCKOUT_MULTIPLIER, evaluate_all, mape, stockout_multiplier_scope, wape,
)
from forecasting_core.pipelines.pipeline import Pipeline
from forecasting_core.training.trainer import _fold_average
from forecasting_core.training.tuner import HyperparamTuner
from forecasting_core.config.config import SessionConfig


def _run(raw: pd.DataFrame, models, multiplier: float = 3.0, max_workers: int = 1):
    cfg = SessionConfig.from_dict({
        "columns": {"target": "ventas", "date": "fecha", "group_keys": ["producto"]},
        "cleaning": {"complete_calendar": False, "clip_outliers": True},
        "models": {m: {} for m in models},
        "training": {"train_ratio": 0.8, "walk_forward": True, "wfv_splits": 8,
                     "min_history": 20, "seasonal_period": 7, "max_workers": max_workers},
        "forecast": {"horizon": 14},
        "business": {"stockout_cost_multiplier": multiplier},
    })
    return Pipeline(cfg, df=raw).run()



class TestUndefinedRatios:
    def test_wape_of_a_window_with_no_demand_is_undefined(self):
        assert math.isnan(wape([0, 0, 0], [1, 2, 3]))

    def test_mape_of_a_window_with_no_demand_is_undefined(self):
        assert math.isnan(mape([0, 0, 0], [1, 2, 3]))

    def test_mape_skips_the_zero_actuals_instead_of_exploding(self):
        assert mape([0, 10, 20], [5, 11, 18]) == pytest.approx((0.1 + 0.1) / 2)

    def test_wape_is_unchanged_when_there_is_demand(self):
        assert wape([10, 20], [12, 18]) == pytest.approx(4 / 30)

    def test_a_zero_fold_reaches_the_metrics_table_as_missing(self):
        """Through the real pipeline: Croston on a SKU whose held-out tail is
        all zeros scores no WAPE at all, not 1e9."""
        dates = pd.date_range("2026-01-01", periods=60, freq="D")
        qty = np.r_[np.tile([0, 0, 3, 0, 5, 0, 2], 7)[:48], np.zeros(12)]
        raw = pd.DataFrame({"fecha": dates, "producto": "Z", "ventas": qty})
        metrics = _run(raw, ["croston"]).metrics_df
        row = metrics[(metrics["model"] == "croston") & (metrics["sku"].astype(str) == "Z")].iloc[0]
        assert row["wape"] is None or math.isnan(row["wape"]), row["wape"]

    def test_champion_selection_treats_an_undefined_score_as_missing(self):
        assert select_champions({"s": {"a": float("nan"), "b": 0.5}}) == {"s": "b"}
        assert select_champions({"s": {"a": float("nan")}}) == {}


class TestStockoutMultiplier:
    def test_evaluate_all_takes_the_multiplier(self):
        y, yhat = [10, 10], [8, 13]          # 2 short, 3 over
        assert evaluate_all(y, yhat, 5.0)["cost"] == pytest.approx((5 * 2 + 3) / 2)

    def test_the_scope_reaches_callers_that_pass_nothing(self):
        with stockout_multiplier_scope(5.0):
            assert evaluate_all([10, 10], [8, 13])["cost"] == pytest.approx(6.5)
        assert evaluate_all([10, 10], [8, 13])["cost"] == pytest.approx((3 * 2 + 3) / 2)

    def test_the_pipeline_scores_with_the_configured_multiplier(self):
        """cost = mean(over) + m * mean(under), and mae/bias pin both means:
        over = (mae + bias) / 2, under = (mae - bias) / 2."""
        rng = np.random.default_rng(2)
        raw = pd.DataFrame({"fecha": pd.date_range("2026-08-03", periods=84),
                            "producto": "P", "ventas": rng.poisson(20, 84)})
        metrics = _run(raw, ["croston"], multiplier=5.0).metrics_df
        rows = metrics[metrics["sku"].astype(str) == "P"].to_dict(orient="records")
        assert rows
        for r in rows:
            over = (r["mae"] + r["bias"]) / 2
            under = (r["mae"] - r["bias"]) / 2
            assert r["cost"] == pytest.approx(over + 5.0 * under, rel=1e-6), r["model"]

    def test_parallel_trainer_workers_score_with_the_configured_multiplier(self):
        """Context variables do not follow work into a thread pool by
        themselves: with more than one worker the per-SKU Trainer used to
        score every model at the product default of 3."""
        rng = np.random.default_rng(5)
        dates = pd.date_range("2026-08-03", periods=84)
        raw = pd.concat([
            pd.DataFrame({"fecha": dates, "producto": sku, "ventas": rng.poisson(lvl, 84)})
            for sku, lvl in (("P", 20), ("Q", 35), ("R", 12))
        ], ignore_index=True)
        metrics = _run(raw, ["lightgbm"], multiplier=5.0, max_workers=3).metrics_df
        rows = metrics[metrics["model"] == "lightgbm"].to_dict(orient="records")
        assert len(rows) == 3
        for r in rows:
            over = (r["mae"] + r["bias"]) / 2
            under = (r["mae"] - r["bias"]) / 2
            assert r["cost"] == pytest.approx(over + 5.0 * under, rel=1e-6), r["sku"]

    def test_the_tuner_reads_the_run_multiplier(self):
        with stockout_multiplier_scope(5.0):
            assert HyperparamTuner("lightgbm").stockout_multiplier == 5.0
        assert HyperparamTuner("lightgbm").stockout_multiplier == DEFAULT_STOCKOUT_MULTIPLIER
        assert HyperparamTuner("lightgbm", stockout_multiplier=2.0).stockout_multiplier == 2.0


class TestFoldAverage:
    def test_one_fold_without_demand_does_not_blank_the_model(self):
        folds = [{"wape": float("nan"), "mae": 1.0}, {"wape": 0.2, "mae": 3.0}]
        assert _fold_average(folds) == {"wape": pytest.approx(0.2), "mae": pytest.approx(2.0)}

    def test_every_fold_without_demand_stays_undefined(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            avg = _fold_average([{"wape": float("nan")}, {"wape": float("nan")}])
        assert math.isnan(avg["wape"])
