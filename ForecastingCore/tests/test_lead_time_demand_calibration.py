"""
The service level the product prints must be the one the cushion delivers.

docs/stability.md 17 measured "nivel de servicio 95%" delivering 69-84% on dense
and drifting catalogues and ~50% on intermittent ones, and 2026-11-09 fixed the
two causes this file pins:

  * a pooled residual bank's quantile was INTERPOLATED inside the sample, which
    covers the next draw with probability ~q*n/(n+1), not q — fixed by the
    split-conformal order statistic (`conformal_quantile`);
  * an intermittent series was read from a pooled, scaled bank that cannot
    describe it, and a statistical champion (croston, ETS) got no measured band
    at all — fixed by reading the series' own realised lead-time sums
    (`intermittent_lead_time_offsets`, wired in `Pipeline._demand_risk`).

Every coverage assertion here is a measurement over many simulated lead times,
with seeds fixed so it is deterministic, and with a band narrow enough that the
uncalibrated version falls outside it.
"""
import math

import numpy as np
import pandas as pd
import pytest

from forecasting_core.config.config import SessionConfig
from forecasting_core.evaluation.compound import MIN_POSITIVE_OBSERVATIONS
from forecasting_core.evaluation.lead_time_demand import (
    MIN_LEAD_TIME_WINDOWS, conformal_quantile, intermittent_lead_time_offsets,
    lead_time_sums,
)
from forecasting_core.pipelines.pipeline import Pipeline


def _slow_mover(rng, days, p=None, size_mean=None):
    p = rng.uniform(0.10, 0.40) if p is None else p
    size_mean = rng.uniform(1.5, 12.0) if size_mean is None else size_mean
    occurs = rng.random(days) < p
    sizes = 1 + rng.negative_binomial(2, 2.0 / (2.0 + size_mean - 1.0), days)
    return np.where(occurs, sizes, 0).astype(float)


# ── conformal_quantile ─────────────────────────────────────────────────────

class TestConformalQuantile:

    def test_takes_the_conformal_rank_not_an_interpolation(self):
        values = np.arange(1, 21, dtype=float)       # n = 20
        # ceil(21 * 0.95) = 20 -> the 20th smallest; np.quantile gives 19.05.
        assert conformal_quantile(values, 0.95) == 20.0
        # ceil(21 * 0.90) = 19.
        assert conformal_quantile(values, 0.90) == 19.0
        # ceil(21 * 0.5) = 11.
        assert conformal_quantile(values, 0.5) == 11.0
        # Below the median the floor rank: floor(21 * 0.1) = 2.
        assert conformal_quantile(values, 0.1) == 2.0

    def test_covers_the_next_draw_at_the_level_asked_for(self):
        """The property the cushion is sold on: with n exchangeable residuals
        the NEXT one lands at or below the quantile with probability >= q.
        Interpolating (np.quantile) on a bank of 19 delivers ~90% against 95%
        — the shortfall this function exists to remove."""
        rng = np.random.default_rng(7)
        n, trials = 19, 20000
        samples = rng.standard_normal((trials, n + 1))
        bank, nxt = samples[:, :n], samples[:, n]
        conformal = np.mean([nxt[i] <= conformal_quantile(bank[i], 0.95)
                             for i in range(trials)])
        interpolated = np.mean(nxt <= np.quantile(bank, 0.95, axis=1))
        assert conformal >= 0.94, f"conformal rank covered {conformal:.3f}"
        assert interpolated < 0.93, (
            f"the interpolated quantile covered {interpolated:.3f}; the fixture "
            "no longer exposes the shortfall it is meant to")

    def test_never_reaches_past_the_sample(self):
        assert conformal_quantile([1.0, 2.0, 3.0], 0.99) == 3.0
        assert conformal_quantile([], 0.95) == 0.0
        assert conformal_quantile([np.nan, 4.0], 0.95) == 4.0


# ── lead_time_sums ─────────────────────────────────────────────────────────

class TestLeadTimeSums:

    def test_every_window_is_one_realised_lead_time(self):
        sums = lead_time_sums([1, 0, 2, 0, 3], 2, window=0)
        assert sums.tolist() == [1.0, 2.0, 2.0, 3.0]

    def test_reads_only_the_recent_window(self):
        history = [100.0] * 50 + [1.0] * 10
        sums = lead_time_sums(history, 2, window=10)
        assert sums.tolist() == [2.0] * 9

    def test_too_short_is_empty(self):
        assert lead_time_sums([1.0], 3).size == 0


# ── intermittent_lead_time_offsets ─────────────────────────────────────────

class TestIntermittentOffsets:

    @pytest.mark.parametrize("lead_time,level", [(7, 0.90), (7, 0.95), (15, 0.90), (15, 0.95)])
    def test_delivers_the_service_level_on_slow_movers(self, lead_time, level):
        """1200 slow movers (60-90% zero days, lumpy sizes), one year of
        history each, the next lead time held out. The stock is the
        champion's forecast plus the published offset — exactly what the
        backend orders up to. Must land within 2 points of nominal."""
        rng = np.random.default_rng(11)
        covered = []
        for _ in range(1200):
            y = _slow_mover(rng, 400)
            hist, fut = y[:380], y[380:]
            forecast = np.full(30, hist.mean())   # a croston-like flat rate
            off = intermittent_lead_time_offsets(hist, forecast, [lead_time], [level])
            stock = forecast[:lead_time].sum() + off[lead_time][level]
            covered.append(fut[:lead_time].sum() <= stock + 1e-9)
        coverage = float(np.mean(covered))
        assert abs(coverage - level) <= 0.02, (
            f"L={lead_time} nominal {level:.0%}: delivered {coverage:.1%}")

    def test_the_reorder_point_does_not_depend_on_the_point_forecast(self):
        """On a slow mover the forecast says nothing about WHEN the next order
        lands (17b: WAPE 1.36). Forecast + offset is the quantile of the
        series' own lead-time sums, whatever the champion forecast."""
        y = _slow_mover(np.random.default_rng(3), 300)
        low = intermittent_lead_time_offsets(y, np.full(30, 0.1), [15], [0.95])
        high = intermittent_lead_time_offsets(y, np.full(30, 4.0), [15], [0.95])
        assert 1.5 + low[15][0.95] == pytest.approx(60.0 + high[15][0.95])
        assert 1.5 + low[15][0.95] == pytest.approx(
            conformal_quantile(lead_time_sums(y, 15), 0.95))

    def test_short_history_falls_back_to_the_compound_simulation(self):
        rng = np.random.default_rng(5)
        y = _slow_mover(rng, 40, p=0.4, size_mean=4.0)
        assert lead_time_sums(y, 15).size < MIN_LEAD_TIME_WINDOWS
        assert int((y > 0).sum()) >= MIN_POSITIVE_OBSERVATIONS
        off = intermittent_lead_time_offsets(y, np.zeros(30), [15], [0.95])
        assert off[15][0.95] > 0

    def test_nothing_to_describe_publishes_nothing(self):
        """No windows and too few demand occasions for a size distribution:
        no offset at all (the consumer keeps its formula), never a zero."""
        y = np.zeros(40)
        y[[3, 20]] = 2.0
        assert intermittent_lead_time_offsets(y, np.ones(30), [15], [0.95]) == {}

    def test_a_horizon_the_forecast_does_not_reach_is_not_invented(self):
        y = _slow_mover(np.random.default_rng(1), 300)
        off = intermittent_lead_time_offsets(y, np.ones(10), [7, 15], [0.95])
        assert set(off) == {7}


# ── Pipeline._demand_risk ──────────────────────────────────────────────────

def _config():
    return SessionConfig.from_dict({
        "columns": {"target": "sales", "date": "date", "group": "sku"},
        "features": {"lags": [1, 7], "rolling": [7], "diffs": [1],
                     "calendar": False, "ewm_spans": []},
        "models": {"croston": {}},
        "training": {"train_ratio": 0.8, "walk_forward": True, "wfv_splits": 8,
                     "min_history": 20, "seasonal_period": 7},
        "forecast": {"horizon": 30},
        "business": {"service_level": 0.95, "lead_time_days": 15},
    })


def _frame(series: dict) -> pd.DataFrame:
    rows = []
    for sku, y in series.items():
        dates = pd.date_range("2025-01-01", periods=len(y), freq="D")
        rows.append(pd.DataFrame({"date": dates, "sku": sku, "sales": y}))
    return pd.concat(rows, ignore_index=True)


def _forecast(sku, model, values):
    return pd.DataFrame({"sku": sku, "model": model, "step": range(1, len(values) + 1),
                         "forecast": values})


class TestDemandRiskCalibration:

    def test_an_intermittent_statistical_champion_gets_a_measured_cushion(self):
        """A croston champion is not in `results_ml`, so before 2026-11-09 it
        got no band and the backend fell back to z*sigma*sqrt(L) — measured
        ~50% against 95% on this class of series."""
        y = _slow_mover(np.random.default_rng(2), 300)
        fc = np.full(30, y.mean())
        pipeline = Pipeline(_config())
        pipeline._champion_by_sku = {"SLOW": "croston"}
        risk = pipeline._demand_risk({}, [0.5, 0.9, 0.95], df=_frame({"SLOW": y}),
                                     forecast_df=_forecast("SLOW", "croston", fc))
        entry = risk["SLOW"]
        assert entry["model"] == "croston"
        assert entry["method"] == "lead_time_sums"
        expected = conformal_quantile(lead_time_sums(y, 15), 0.95) - fc[:15].sum()
        assert entry["cumulative_offsets"]["15"]["0.95"] == pytest.approx(expected, abs=1e-3)

    def test_it_replaces_the_pooled_bank_for_an_intermittent_ml_champion(self):
        y = _slow_mover(np.random.default_rng(4), 300)
        fc = np.full(30, y.mean())
        bank_entry = {"sku": "SLOW", "model": "lightgbm", "series_scale": 1.0,
                      "cumulative_residuals_by_horizon": {
                          15: np.linspace(-5, 5, 200).tolist()}}
        pipeline = Pipeline(_config())
        pipeline._champion_by_sku = {"SLOW": "lightgbm"}
        risk = pipeline._demand_risk({"lightgbm_SLOW": bank_entry}, [0.95],
                                     df=_frame({"SLOW": y}),
                                     forecast_df=_forecast("SLOW", "lightgbm", fc))
        assert risk["SLOW"]["method"] == "lead_time_sums"
        assert risk["SLOW"]["model"] == "lightgbm"

    def test_a_dense_series_keeps_its_bank_read_at_the_conformal_rank(self):
        rng = np.random.default_rng(6)
        y = np.clip(rng.normal(100, 10, 300), 0, None)
        bank = np.arange(40, dtype=float)              # n = 40
        entry = {"sku": "DENSE", "model": "lightgbm", "series_scale": 2.0,
                 "cumulative_residuals_by_horizon": {15: bank.tolist()}}
        pipeline = Pipeline(_config())
        pipeline._champion_by_sku = {"DENSE": "lightgbm"}
        risk = pipeline._demand_risk({"lightgbm_DENSE": entry}, [0.95],
                                     df=_frame({"DENSE": y}),
                                     forecast_df=_forecast("DENSE", "lightgbm", np.full(30, 100.0)))
        assert risk["DENSE"]["method"] == "residual_bank"
        # ceil(41 * 0.95) = 39 -> 39th smallest = 38.0; interpolation gave 37.05.
        rank = math.ceil(41 * 0.95)
        assert risk["DENSE"]["cumulative_offsets"]["15"]["0.95"] == pytest.approx(
            bank[rank - 1] * 2.0)


class TestThroughTheRealPipeline:

    def test_every_intermittent_sku_reaches_the_payload_with_its_champion(self):
        rng = np.random.default_rng(9)
        series = {f"I{i}": _slow_mover(rng, 200) for i in range(4)}
        results = Pipeline(_config(), df=_frame(series)).run()
        champions = (results.metrics_df[results.metrics_df["type"] != "baseline"]
                     .groupby("sku")["model"].first().to_dict())
        assert set(results.demand_risk) == set(series), (
            f"SKUs without a measured cushion: {set(series) - set(results.demand_risk)}")
        for sku, entry in results.demand_risk.items():
            assert entry["method"] == "lead_time_sums"
            assert entry["model"] == champions[sku] == "croston"
            assert "15" in entry["cumulative_offsets"]

    def test_a_statistical_champion_on_dense_series_gets_its_own_backtest_band(self):
        """Prophet won more than half of the drifting catalogue and a
        statistical champion had no rolling-origin residuals: no band, so the
        backend fell back to z*sigma*sqrt(L). Each such champion is now
        refitted at rolling origins and its summed-forecast error banked."""
        rng = np.random.default_rng(21)
        series = {}
        for i in range(10):
            level = 20.0 * (i + 1)
            drift = np.exp(np.cumsum(rng.normal(0, 0.02, 220)))
            series[f"D{i}"] = np.clip(rng.normal(level * drift, 0.15 * level * drift), 0, None)
        cfg = _config()
        cfg.models = {"ets": {}}
        results = Pipeline(cfg, df=_frame(series)).run()
        # Pooled per (model, stratum) like the Trainer's bank, and never across
        # strata: a stratum too thin to fund MIN_RESIDUALS_PER_HORIZON from its
        # rolling origins publishes nothing (the backend keeps its formula).
        from forecasting_core.data.quality import classify_series
        from forecasting_core.evaluation.conformal import MIN_RESIDUALS_PER_HORIZON
        strata = {s: classify_series(pd.Series(y)) for s, y in series.items()}
        per_stratum = pd.Series(strata).value_counts()
        funded = {s for s, st in strata.items()
                  if per_stratum[st] * Pipeline.STAT_BACKTEST_ORIGINS >= MIN_RESIDUALS_PER_HORIZON}
        assert len(funded) >= 8
        assert set(results.demand_risk) == funded
        for sku, entry in results.demand_risk.items():
            assert entry["model"] == "ets"
            assert entry["method"] == "statistical_backtest"
            band = entry["cumulative_offsets"]["15"]
            assert band["0.95"] > band["0.5"]
            # The 95% band of a 15-day sum is in the units of the series:
            # wider for the bigger sellers.
        widths = {s: e["cumulative_offsets"]["15"]["0.95"] for s, e in results.demand_risk.items()}
        assert widths["D9"] > widths["D0"]

    def test_the_cushion_covers_the_demand_as_observed_not_as_clipped(self):
        """Auto-correct clips outliers before training. The cushion must still
        cover the orders that actually arrive: forecast + offset is the
        quantile of the OBSERVED lead-time sums, big orders included."""
        rng = np.random.default_rng(12)
        y = _slow_mover(rng, 240, p=0.15, size_mean=3.0)
        positive = np.flatnonzero(y > 0)
        y[positive[::6]] = 120.0              # recurring big orders: "outliers" to IQR
        results = Pipeline(_config(), df=_frame({"BIG": y})).run()
        entry = results.demand_risk["BIG"]
        fc = (results.forecast_df[(results.forecast_df["sku"] == "BIG")
                                  & (results.forecast_df["model"] == entry["model"])]
              .sort_values("step")["forecast"].to_numpy())
        stock = float(np.clip(fc, 0, None)[:15].sum()) + entry["cumulative_offsets"]["15"]["0.95"]
        assert stock == pytest.approx(conformal_quantile(lead_time_sums(y, 15), 0.95), abs=1e-2)
