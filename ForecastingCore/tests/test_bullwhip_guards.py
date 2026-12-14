"""
Bullwhip guards in the engine (supply-chain audit 2026-12-13, task 4).

Two ways the engine used to amplify a burst of orders into the purchase plan:

* ETS fitted an UNDAMPED additive trend. Two weeks of forward-buying at 2x at the
  end of history became a slope the model extended for the whole horizon, so the
  next 28 days were projected 85-178% above the real level and the buyer was
  told to order for demand that was already sitting in the customers' pantries.
* The walk-forward folds were anchored at the START of history, so the last
  ~fold of observations — the most recent weeks, where a regime change shows up
  first — was never part of any validation window.
"""

import numpy as np
import pandas as pd
import pytest

from forecasting_core.models.ets import run_ets_core
from forecasting_core.training.trainer import WalkForwardSplitter


# ── Walk-forward: the last fold ends at the last observation ─────────────────

class TestWalkForwardAnchoredAtTheEnd:

    @pytest.mark.parametrize("n", [60, 100, 183, 200, 364, 365])
    @pytest.mark.parametrize("n_splits", [1, 3, 4, 8])
    @pytest.mark.parametrize("gap", [0, 7, 14])
    def test_last_fold_ends_at_the_last_observation(self, n, n_splits, gap):
        splits = WalkForwardSplitter(n_splits, 0.4, gap).split(n)
        assert splits, "this geometry must produce folds"
        _, te_last = splits[-1]
        assert te_last[-1] == n - 1, (
            f"last validated index {te_last[-1]}, history ends at {n - 1}: "
            f"the most recent {n - 1 - te_last[-1]} observations were never validated"
        )

    @pytest.mark.parametrize("n,n_splits", [(100, 3), (364, 4), (365, 8), (60, 1)])
    def test_number_of_folds_and_window_size_are_kept(self, n, n_splits):
        """Only WHERE the folds sit changes: as many folds as before, each the
        same width as before, so a score keeps meaning the same thing."""
        min_train = max(2, int(n * 0.5))
        fold_size = (n - min_train) // (n_splits + 1)
        splits = WalkForwardSplitter(n_splits, 0.5, 0).split(n)
        assert len(splits) == n_splits
        assert all(len(te) == fold_size for _, te in splits)

    def test_folds_are_contiguous_and_tile_the_end(self):
        splits = WalkForwardSplitter(4, 0.5, 0).split(364)
        for (_, te_a), (_, te_b) in zip(splits, splits[1:]):
            assert te_a[-1] + 1 == te_b[0]

    def test_first_training_window_is_never_shorter_than_before(self):
        """Anchoring at the end moves every fold later, so each training
        window is at least the old minimum."""
        n = 200
        min_train = max(2, int(n * 0.4))
        tr_first, _ = WalkForwardSplitter(3, 0.4, 0).split(n)[0]
        assert len(tr_first) >= min_train

    def test_gap_still_withheld_after_reanchoring(self):
        for tr, te in WalkForwardSplitter(3, 0.4, 14).split(364):
            assert te[0] - tr[-1] - 1 == 14

    def test_trainer_validates_the_last_dates(self, monkeypatch):
        """The folds the Trainer actually scores end at the series' last row.

        y is its own index, so the actuals handed to the fold metric say which
        rows each fold validated. The fold loop runs before anything else that
        scores, so its calls are the first `wfv_splits` ones."""
        from forecasting_core.training import trainer as tr_mod
        scored: list[np.ndarray] = []
        real = tr_mod.evaluate_all

        def spy(actual, pred, *a, **k):
            scored.append(np.asarray(actual, dtype=float))
            return real(actual, pred, *a, **k)

        monkeypatch.setattr(tr_mod, "evaluate_all", spy)

        class _Zero:
            def fit(self, X, y):
                return self

            def predict(self, X):
                return np.zeros(len(X))

        n = 120
        X = pd.DataFrame({"f": np.arange(n, dtype=float)})
        y = pd.Series(np.arange(n, dtype=float))
        tr_mod.Trainer(wfv_splits=3)._wfv(X, y, {"zero": _Zero()}, "SKU")
        folds = scored[:3]
        assert len(folds) == 3, "the trainer scored fewer folds than configured"
        assert int(folds[-1][-1]) == n - 1


# ── ETS: an additive trend is always damped ──────────────────────────────────

def _spike_end_frame(seed: int, factor: float) -> tuple[pd.DataFrame, float]:
    """Flat Poisson(10) for a year, the last 14 days at `factor`x: a forward-buy
    burst that has just happened (the auditor's fwd_end.py case)."""
    rng = np.random.default_rng(seed)
    base = rng.poisson(10, size=364).astype(float)
    s = base.copy()
    s[-14:] = rng.poisson(10 * factor, size=14)
    dates = pd.date_range("2025-01-06", periods=364, freq="D")
    return pd.DataFrame({"date": dates, "sku": "SPIKE", "demand": s}), float(base[:-14].mean())


class TestEtsDampedTrend:
    # The brief's "28-day mean <= +40% after a 2x two-week spike" is NOT
    # asserted here: measured on these seeds, the damped model still projects
    # +77..+201% (and +77..+102% with no trend at all), because 14 days at 2x is
    # a level shift to any smoothing filter. Reaching it needs a decision beyond
    # damping (see the task-4 report).

    def test_both_fits_are_damped(self):
        """The held-out fit (scored) and the full fit (served) are one model:
        both carry a damping parameter below 1, and the state says so."""
        df, _ = _spike_end_frame(7, 2.0)
        res = run_ets_core(df, "date", "demand", "sku", 0.8, 20, 7, horizon=28)["SPIKE"]
        state = res["state"]
        assert state["damped"] is True
        phi = state["params"]["damping_trend"]
        # Strictly below 1: phi = 1 is an undamped trend wearing the flag.
        assert phi is not None and 0.0 < float(phi) < 1.0

    def test_test_window_forecast_is_damped_too(self, monkeypatch):
        """The scored fit, not only the served one, is built with damped_trend."""
        import statsmodels.tsa.holtwinters as hw
        calls: list[dict] = []
        real = hw.ExponentialSmoothing

        def spy(*args, **kwargs):
            calls.append(kwargs)
            return real(*args, **kwargs)

        monkeypatch.setattr(hw, "ExponentialSmoothing", spy)
        df, _ = _spike_end_frame(11, 2.0)
        run_ets_core(df, "date", "demand", "sku", 0.8, 20, 7, horizon=28)
        assert len(calls) == 2
        assert all(c.get("trend") == "add" and c.get("damped_trend") is True for c in calls)
