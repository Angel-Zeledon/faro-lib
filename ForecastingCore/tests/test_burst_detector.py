"""
Forward-buy / order-batching burst detector (supply-chain audit, task 10).

Task 4 measured that damping the ETS trend does not stop a two-week 2x burst
from inflating the next 28 days (+77 / +158 / +204 % on three seeds): to a
smoothing filter, 14 days at 2x is a level shift. The cleaning stage now
recognises the pattern that makes it a burst rather than a shift — a peak
followed by a compensating valley, or a peak on a price drop — and lowers it
to the baseline for training, unless it is a flagged promotion.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from forecasting_core.config.config import SessionConfig
from forecasting_core.data import gate
from forecasting_core.data.bursts import (
    STATE_CONFIRMED, STATE_PENDING, find_series_bursts, winsorise_bursts,
)
from forecasting_core.models.ets import run_ets_core
from forecasting_core.pipelines.pipeline import Pipeline, clean_history

SEEDS = (7, 11, 42)
N = 364


def _dates(n=N):
    return pd.date_range("2025-01-06", periods=n, freq="D")


def _frame(values, sku="A", **extra):
    df = pd.DataFrame({"date": _dates(len(values)), "sku": sku, "demand": np.asarray(values, float)})
    for k, v in extra.items():
        df[k] = v
    return df


def _flat(seed, n=N, level=10):
    return np.random.default_rng(seed).poisson(level, n).astype(float)


def _forward_buy(seed, *, at=250, peak=14, valley=14, tail=0):
    """Poisson(10), `peak` days at 2x from `at`, then `valley` days at 0.4x,
    then `tail` ordinary days."""
    rng = np.random.default_rng(seed)
    s = rng.poisson(10, at + peak + valley + tail).astype(float)
    s[at:at + peak] = rng.poisson(20, peak)
    s[at + peak:at + peak + valley] = rng.poisson(4, valley)
    return s


def _cfg(**cleaning):
    return SessionConfig.from_dict({
        "columns": {"target": "demand", "date": "date", "group_keys": ["sku"],
                    **cleaning.pop("columns", {})},
        "cleaning": cleaning,
    })


# ── Detection ────────────────────────────────────────────────────────────────

class TestPeakThenValley:

    @pytest.mark.parametrize("seed", SEEDS)
    def test_a_peak_followed_by_a_valley_is_detected_and_lowered_to_baseline(self, seed):
        y = _forward_buy(seed, tail=20)
        before = _frame(y)
        out, report = winsorise_bursts(before, "date", "demand", "sku")
        assert report.n_runs == 1 and report.n_pending_runs == 0
        (adj,) = report.adjustments
        assert adj["state"] == STATE_CONFIRMED and adj["applied"]
        start, end = pd.Timestamp(adj["start"]), pd.Timestamp(adj["end"])
        # the flagged window sits on the true burst (250..263), give or take
        # the one bucket the smoothing blurs
        assert abs((start - _dates()[250]).days) <= 3
        assert abs((end - _dates()[263]).days) <= 3
        peak_days = out.loc[(out.date >= start) & (out.date <= end), "demand"]
        assert peak_days.max() <= adj["baseline"] + 1e-9
        assert 8 <= adj["baseline"] <= 12
        # nothing outside the burst moved, and no row was added or dropped
        valley = ((before.date > end)
                  & (before.date <= pd.Timestamp(adj["valley_end"])))
        outside = ~((before.date >= start) & (before.date <= end)) & ~valley
        assert (out.loc[outside, "demand"] == before.loc[outside, "demand"]).all()
        assert len(out) == len(before)
        # the report can reconcile against the file
        assert adj["original_units"] > adj["applied_units"]
        assert report.units_removed == pytest.approx(adj["original_units"] - adj["applied_units"], abs=0.01)

    @pytest.mark.parametrize("seed", SEEDS)
    def test_a_steady_series_is_left_alone(self, seed):
        out, report = winsorise_bursts(_frame(_flat(seed)), "date", "demand", "sku")
        assert not report.found_anything
        assert (out["demand"] == _frame(_flat(seed))["demand"]).all()

    def test_a_weekly_cycle_is_not_a_burst(self):
        rng = np.random.default_rng(3)
        week = np.array([14, 12, 11, 10, 12, 4, 2], float)
        y = rng.poisson(np.tile(week, 52))
        _, report = winsorise_bursts(_frame(y.astype(float), ), "date", "demand", "sku")
        assert not report.found_anything

    @pytest.mark.parametrize("seed", SEEDS)
    def test_a_sustained_60pct_step_is_not_winsorised(self, seed):
        """Task 4's real step: +60 % for eight weeks stays a change of level."""
        rng = np.random.default_rng(seed)
        y = rng.poisson(10, N).astype(float)
        y[-56:] = rng.poisson(16, 56)
        before = _frame(y)
        out, report = winsorise_bursts(before, "date", "demand", "sku")
        assert report.n_winsorised == 0
        assert (out["demand"] == before["demand"]).all()

    def test_a_step_that_is_still_young_is_flagged_pending_never_lowered(self):
        rng = np.random.default_rng(5)
        y = rng.poisson(10, N).astype(float)
        y[-20:] = rng.poisson(16, 20)
        before = _frame(y)
        out, report = winsorise_bursts(before, "date", "demand", "sku")
        assert (out["demand"] == before["demand"]).all()
        assert report.n_winsorised == 0


class TestPeakWithoutValleyAtTheEnd:

    @pytest.mark.parametrize("seed", SEEDS)
    def test_flagged_but_not_lowered_by_default(self, seed):
        y = _forward_buy(seed, valley=0)
        y = y[: 250 + 14]                       # history ends on the last peak day
        before = _frame(y)
        out, report = winsorise_bursts(before, "date", "demand", "sku")
        assert report.n_pending_runs == 1 and report.n_runs == 0
        assert report.n_winsorised == 0
        assert (out["demand"] == before["demand"]).all()
        (adj,) = report.adjustments
        assert adj["state"] == STATE_PENDING and not adj["applied"]
        assert report.pending_dict()["action"] == "forward_buy_pending"
        assert report.pending_dict()["n_skus_affected"] == 1

    @pytest.mark.parametrize("seed", SEEDS)
    def test_lowered_once_the_user_confirms_it(self, seed):
        y = _forward_buy(seed, valley=0)[: 250 + 14]
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku", apply_pending=True)
        assert report.n_pending_runs == 0 and report.pending_applied
        assert report.n_winsorised >= 13
        assert out["demand"].iloc[-14:].max() <= 12 + 1e-9

    def test_lowered_by_default_once_the_valley_appears(self):
        """The same peak, with the valley now in the history, needs no confirmation."""
        y = _forward_buy(7, valley=14)
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        assert report.n_runs == 1 and report.n_pending_runs == 0 and report.n_winsorised >= 13

    def test_a_valley_that_has_barely_started_keeps_it_pending(self):
        y = _forward_buy(7, valley=4)           # only 4 low days after the peak
        before = _frame(y)
        out, report = winsorise_bursts(before, "date", "demand", "sku")
        assert report.n_winsorised == 0 and report.n_pending_runs == 1
        assert (out["demand"] == before["demand"]).all()

    def test_a_valley_that_has_mostly_arrived_confirms_it(self):
        y = _forward_buy(7, valley=10)
        _, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        assert report.n_runs == 1 and report.n_winsorised >= 13


class TestPromotionsAreNotTouched:

    def test_flagged_promotion_days_are_never_lowered(self):
        y = _forward_buy(7, tail=20)
        promo = np.zeros(len(y), bool)
        promo[250:264] = True
        before = _frame(y, promo=promo)
        out, report = winsorise_bursts(before, "date", "demand", "sku", promo_col="promo")
        assert (out["demand"] == before["demand"]).all()
        assert not report.found_anything

    def test_only_the_unflagged_part_of_a_burst_is_lowered(self):
        y = _forward_buy(7, tail=20)
        promo = np.zeros(len(y), bool)
        promo[250:253] = True                   # first three days are a real promo
        before = _frame(y, promo=promo)
        out, report = winsorise_bursts(before, "date", "demand", "sku", promo_col="promo")
        assert (out["demand"].iloc[250:253] == before["demand"].iloc[250:253]).all()
        assert report.n_winsorised > 0

    def test_promo_days_do_not_set_the_baseline(self):
        """A series full of promotions is not read as having a high baseline."""
        y = _flat(2)
        promo = np.zeros(N, bool)
        promo[::5] = True
        y[::5] *= 4
        out, report = winsorise_bursts(_frame(y, promo=promo), "date", "demand", "sku",
                                       promo_col="promo")
        assert (out["demand"] == _frame(y)["demand"]).all()


class TestPriceDrop:

    def _priced(self, *, recover=True, valley=False, seed=7):
        rng = np.random.default_rng(seed)
        y = rng.poisson(10, 300).astype(float)
        y[250:264] = rng.poisson(20, 14)
        if valley:
            y[264:278] = rng.poisson(4, 14)
        price = np.full(300, 5.0)
        price[250:264] = 4.0
        if not recover:
            price[264:] = 4.0
        return y, price

    def test_a_burst_on_a_price_drop_is_lowered_with_no_valley(self):
        y, price = self._priced()
        before = _frame(y, price=price)
        out, report = winsorise_bursts(before, "date", "demand", "sku", price_col="price")
        assert report.n_runs == 1
        assert report.adjustments[0]["kind"] == "price_drop"
        assert out["demand"].iloc[250:264].max() <= 12 + 1e-9

    def test_the_same_burst_without_a_price_column_is_not_lowered(self):
        y, _ = self._priced()
        # history ends 36 days after the peak: no valley, so nothing to vouch for it
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        assert report.n_winsorised == 0

    def test_a_price_that_never_came_back_is_a_new_level_not_a_burst(self):
        y, price = self._priced(recover=False)
        _, report = winsorise_bursts(_frame(y, price=price), "date", "demand", "sku",
                                     price_col="price")
        assert report.n_winsorised == 0

    def test_a_peak_with_the_price_still_down_at_the_end_is_pending(self):
        rng = np.random.default_rng(7)
        y = rng.poisson(10, 264).astype(float)
        y[250:264] = rng.poisson(20, 14)
        price = np.full(264, 5.0)
        price[250:] = 4.0
        _, report = winsorise_bursts(_frame(y, price=price), "date", "demand", "sku",
                                     price_col="price")
        assert report.n_pending_runs == 1 and report.n_winsorised == 0


class TestEdges:

    def test_series_with_zero_baseline_are_skipped(self):
        y = np.zeros(120)
        y[100:104] = 50
        _, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        assert not report.found_anything

    def test_short_history_is_skipped(self):
        assert find_series_bursts(np.arange(10.0), _dates(10).to_numpy()) == []

    def test_a_monthly_series_is_not_judged(self):
        d = pd.date_range("2022-01-01", periods=48, freq="MS").to_numpy()
        y = np.full(48, 10.0)
        y[30:33] = 40
        assert find_series_bursts(y, d) == []

    def test_every_series_is_judged_on_its_own(self):
        a = _frame(_forward_buy(7, tail=20), sku="A")
        b = _frame(_flat(3, n=len(a)), sku="B")
        out, report = winsorise_bursts(pd.concat([a, b], ignore_index=True), "date", "demand", "sku")
        assert report.skus_affected == ["A"]
        assert (out.loc[out.sku == "B", "demand"].to_numpy() == b["demand"].to_numpy()).all()

    def test_apply_false_reports_and_changes_nothing(self):
        before = _frame(_forward_buy(7, tail=20))
        out, report = winsorise_bursts(before, "date", "demand", "sku", apply=False)
        assert report.n_runs == 1 and report.n_winsorised == 0
        assert out is before
        assert report.adjustments[0]["applied"] is False


# ── The cleaning stage ───────────────────────────────────────────────────────

class TestCleanHistory:

    def test_it_runs_in_the_cleaning_stage_and_the_report_travels(self):
        df = _frame(_forward_buy(7, tail=20))
        out, _, censoring = clean_history(df, _cfg(clip_outliers=False))
        assert censoring.bursts is not None and censoring.bursts.n_runs == 1
        assert out["demand"].iloc[252:264].max() <= 12 + 1e-9

    def test_keeping_the_original_values_is_honoured(self):
        df = _frame(_forward_buy(7, tail=20))
        out, _, censoring = clean_history(df, _cfg(clip_outliers=False, winsorise_bursts=False))
        assert (out["demand"].to_numpy() == df["demand"].to_numpy()).all()
        assert censoring.bursts is None or not censoring.bursts.changed_anything

    def test_a_confirmed_trailing_peak_is_lowered_through_the_config(self):
        df = _frame(_forward_buy(7, valley=0)[:264])
        kept, _, c1 = clean_history(df, _cfg(clip_outliers=False))
        assert (kept["demand"].to_numpy() == df["demand"].to_numpy()).all()
        assert c1.bursts.n_pending_runs == 1
        lowered, _, c2 = clean_history(df, _cfg(clip_outliers=False, winsorise_trailing_bursts=True))
        assert lowered["demand"].iloc[-14:].max() <= 12 + 1e-9

    def test_the_promotion_column_protects_the_peak_in_the_stage(self):
        y = _forward_buy(7, tail=20)
        promo = np.zeros(len(y), int)
        promo[250:264] = 1
        df = _frame(y, promo=promo)
        out, _, _ = clean_history(df, _cfg(clip_outliers=False, columns={"promo": "promo"}))
        assert (out["demand"].to_numpy() == df["demand"].to_numpy()).all()

    def test_the_corrections_say_what_was_lowered(self):
        from forecasting_core.pipelines.pipeline import burst_corrections
        df = _frame(_forward_buy(7, tail=20))
        _, _, censoring = clean_history(df, _cfg(clip_outliers=False))
        (note,) = burst_corrections(censoring)
        assert note["action"] == "forward_buy_winsorised"
        assert note["n_runs"] == 1 and note["units_removed"] > 0
        assert note["adjustments"][0]["original_units"] > note["adjustments"][0]["applied_units"]


# ── The brief's scenario: ETS after a 2x last-two-weeks burst ───────────────

def _ets_mean(df):
    res = run_ets_core(df, "date", "demand", "sku", 0.8, 20, 7, horizon=28)["A"]
    return float(np.mean(res["forecast"]))


def _spike_end(seed):
    rng = np.random.default_rng(seed)
    base = rng.poisson(10, N).astype(float)
    s = base.copy()
    s[-14:] = rng.poisson(20, 14)
    return s, float(base[:-14].mean())


class TestEtsAfterAForwardBuy:

    @pytest.mark.parametrize("seed", SEEDS)
    def test_a_burst_at_the_end_confirmed_by_the_user_stays_within_40pct(self, seed):
        s, base = _spike_end(seed)
        df = _frame(s)
        raw = _ets_mean(df)
        assert raw / base - 1 > 0.40, "the premise: unprotected, the forecast is inflated"
        cleaned, report = winsorise_bursts(df, "date", "demand", "sku", apply_pending=True)
        assert report.n_winsorised >= 13
        assert _ets_mean(cleaned) / base - 1 <= 0.40

    @pytest.mark.parametrize("seed", SEEDS)
    def test_the_same_burst_by_default_is_flagged_and_the_notice_offers_to_apply_it(self, seed):
        s, _ = _spike_end(seed)
        out, report = winsorise_bursts(_frame(s), "date", "demand", "sku")
        assert report.n_pending_runs == 1 and report.n_winsorised == 0
        assert report.pending_dict()["n_pending_days"] >= 13

    @pytest.mark.parametrize("seed", SEEDS)
    def test_a_burst_followed_by_its_valley_needs_no_confirmation(self, seed):
        """Peak 2x for 14 days, valley 0.4x for 14 days, history ends: the
        forecast comes back to the real level without anyone confirming."""
        y = _forward_buy(seed, at=N - 28, peak=14, valley=14)
        base = float(y[: N - 28].mean())
        cleaned, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        assert report.n_runs == 1 and report.n_winsorised >= 13
        raw = _ets_mean(_frame(y))
        assert _ets_mean(cleaned) / base - 1 <= 0.40
        assert raw / base - 1 <= 0.40       # (the valley already pulls an unprotected fit down)


# ── The data check offers it, in the one place choices are stored ────────────

class TestGateIssue:

    def _file(self, **kw):
        return _frame(_forward_buy(7, tail=20), **kw)

    def test_the_issue_lists_the_adjustments_and_offers_to_keep_the_originals(self):
        issues = gate.detect_forward_buy_bursts(self._file(), "date", "demand", "sku")
        (issue,) = issues
        assert issue["type"] == "forward_buy_bursts"
        assert issue["classification"] == gate.ADVISORY and not issue["blocking"]
        codes = [o["code"] for o in issue["remediations"]]
        assert codes == ["bursts_winsorise", "bursts_keep"]   # no pending: no third option
        assert [o["code"] for o in issue["remediations"] if o["recommended"]] == ["bursts_winsorise"]
        assert issue["params"]["n_runs"] == 1
        assert issue["adjustments"][0]["sku"] == "A"

    def test_a_trailing_peak_adds_the_option_to_apply_it(self):
        df = _frame(_forward_buy(7, valley=0)[:264])
        (issue,) = gate.detect_forward_buy_bursts(df, "date", "demand", "sku")
        codes = [o["code"] for o in issue["remediations"]]
        assert codes == ["bursts_winsorise_pending", "bursts_keep"]
        assert issue["params"]["n_pending_runs"] == 1
        # the default for a peak with no valley is NOT to lower it
        assert not any(o["recommended"] for o in issue["remediations"])

    def test_a_confirmed_burst_and_a_trailing_one_offer_all_three(self):
        rng = np.random.default_rng(9)
        y = rng.poisson(10, 400).astype(float)
        y[120:134] = rng.poisson(20, 14)
        y[134:148] = rng.poisson(4, 14)
        y[-14:] = rng.poisson(20, 14)
        (issue,) = gate.detect_forward_buy_bursts(_frame(y), "date", "demand", "sku")
        assert [o["code"] for o in issue["remediations"]] == [
            "bursts_winsorise", "bursts_winsorise_pending", "bursts_keep"]
        assert issue["params"]["n_runs"] == 1 and issue["params"]["n_pending_runs"] == 1

    def test_a_clean_file_raises_nothing(self):
        assert gate.detect_forward_buy_bursts(_frame(_flat(1)), "date", "demand", "sku") == []

    def test_the_options_belong_to_the_catalogue(self):
        gate.validate_catalogue()
        for code in ("bursts_winsorise", "bursts_winsorise_pending", "bursts_keep"):
            assert gate.OPTION_EFFECTS[code]["issue_type"] == "forward_buy_bursts"

    def test_evaluate_includes_it(self):
        out = gate.evaluate(self._file(), "date", "demand", "sku", series_col="sku")
        assert "forward_buy_bursts" in {i["type"] for i in out["issues"]}


# ── Fix round 1 ──────────────────────────────────────────────────────────────

def _aggregate_cfg(**cleaning):
    return SessionConfig.from_dict({
        "columns": {"target": "demand", "date": "date", "group_keys": ["sku"],
                    "promo": "promo"},
        "granularity": {"strategy": "aggregate", "target_freq": "W"},
        "cleaning": {"clip_outliers": False, **cleaning},
    })


class TestValleyIsLiftedToo:

    def _cleaned(self, seed, tail):
        at = N - 28 - tail
        y = _forward_buy(seed, at=at, tail=tail)
        base = float(y[:at].mean())
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        return y, base, out, report

    @pytest.mark.parametrize("tail", [0, 7])
    @pytest.mark.parametrize("seed", SEEDS)
    def test_the_forecast_stays_within_15pct_under_and_40pct_over(self, seed, tail):
        y, base, out, report = self._cleaned(seed, tail)
        assert report.n_runs == 1
        mean = _ets_mean(out)
        assert -0.15 <= mean / base - 1 <= 0.40

    def test_the_valley_is_raised_to_baseline_without_creating_mass(self):
        y, base, out, report = self._cleaned(7, 0)
        (adj,) = report.adjustments
        assert adj["valley_units"] > 0
        removed = adj["original_units"] - adj["applied_units"]
        assert adj["valley_units"] <= removed + 1e-6
        v0, v1 = pd.Timestamp(adj["valley_start"]), pd.Timestamp(adj["valley_end"])
        window = (out.date >= v0) & (out.date <= v1)
        assert (out.loc[window, "demand"] >= np.minimum(_frame(y).loc[window, "demand"], adj["baseline"])).all()
        assert report.units_restored == pytest.approx(adj["valley_units"], abs=0.01)

    def test_the_valley_lift_never_exceeds_what_the_peak_gave(self):
        rng = np.random.default_rng(3)
        y = rng.poisson(10, 330).astype(float)
        y[250:256] = rng.poisson(16, 6)
        y[256:300] = 0                   # a far deeper valley than the peak
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        for a in report.adjustments:
            assert a["valley_units"] <= a["original_units"] - a["applied_units"] + 1e-6

    def test_promotion_days_in_the_valley_are_not_lifted(self):
        y = _forward_buy(7, tail=20)
        promo = np.zeros(len(y), bool)
        promo[266:270] = True
        before = _frame(y, promo=promo)
        out, report = winsorise_bursts(before, "date", "demand", "sku", promo_col="promo")
        assert (out["demand"].iloc[266:270] == before["demand"].iloc[266:270]).all()

    def test_stock_confirmed_stockout_days_are_not_lifted(self):
        y = _forward_buy(7, tail=20)
        flag = np.zeros(len(y), int)
        flag[266:270] = 1
        before = _frame(y, demand_censored=flag)
        out, _ = winsorise_bursts(before, "date", "demand", "sku")
        assert (out["demand"].iloc[266:270] == before["demand"].iloc[266:270]).all()

    def test_a_pending_peak_confirmed_by_the_user_lifts_no_valley(self):
        y = _forward_buy(7, valley=0)[:264]
        _, report = winsorise_bursts(_frame(y), "date", "demand", "sku", apply_pending=True)
        assert report.units_restored == 0


class TestZeroValley:

    @pytest.mark.parametrize("seed", SEEDS)
    def test_a_forward_buy_whose_valley_is_zeros_is_a_burst_not_a_stockout(self, seed):
        rng = np.random.default_rng(seed)
        y = rng.poisson(10, 300).astype(float)
        y[250:264] = rng.poisson(20, 14)
        y[264:274] = 0
        df = _frame(y)
        out, _, c = clean_history(df, _cfg(clip_outliers=False))
        assert c.bursts.n_runs == 1
        assert c.suspected.n_recovered == 0
        # mass preserved over the burst and its valley: the units move, none invented
        assert out["demand"].sum() <= y.sum() + 1e-6


class TestAggregatedSessions:

    def _daily(self, promo_on_peak):
        y = _forward_buy(7, tail=0)
        y = np.concatenate([np.random.default_rng(1).poisson(10, 70), y]).astype(float)
        n = len(y)
        promo = np.zeros(n, int)
        if promo_on_peak:
            promo[70 + 250:70 + 264] = 1
        return _frame(y, promo=promo), n

    def test_a_promotion_and_its_dip_are_not_winsorised_in_a_weekly_session(self):
        df, n = self._daily(True)
        out, _, c = clean_history(
            Pipeline(_aggregate_cfg())._maybe_resample(df), _aggregate_cfg())
        weekly = Pipeline(_aggregate_cfg())._maybe_resample(df)
        assert "promo" in weekly.columns and weekly["promo"].max() == 1
        assert c.bursts is None or c.bursts.n_winsorised == 0
        assert (out["demand"].to_numpy() == weekly["demand"].to_numpy()).all()

    def test_the_price_survives_the_resample_as_a_mean(self):
        df, _ = self._daily(False)
        df["price"] = 5.0
        cfg = SessionConfig.from_dict({
            "columns": {"target": "demand", "date": "date", "group_keys": ["sku"],
                        "promo": "promo", "price": "price"},
            "granularity": {"strategy": "aggregate", "target_freq": "W"}})
        weekly = Pipeline(cfg)._maybe_resample(df)
        assert weekly["price"].between(4.99, 5.01).all()


class TestPendingNotices:

    def _report(self):
        y = _forward_buy(7, valley=0)[:264]
        return winsorise_bursts(_frame(y), "date", "demand", "sku")[1]

    def test_a_pending_notice_is_not_a_rewrite(self):
        note = self._report().pending_dict()
        for key in ("n_flagged", "n_recovered", "units_removed", "units_recovered", "n_runs"):
            assert key not in note
        assert note["excess_units"] > 0 and note["n_pending_days"] >= 13

    def test_a_pending_adjustment_carries_the_would_be_units(self):
        (adj,) = self._report().adjustments
        assert adj["applied"] is False
        assert adj["would_be_units"] < adj["original_units"]
        assert adj["applied_units"] == adj["original_units"]

    def test_would_be_units_match_what_the_run_applies(self):
        y = _forward_buy(7, tail=20)
        _, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        (adj,) = report.adjustments
        assert adj["would_be_units"] == pytest.approx(adj["applied_units"], abs=0.01)
        _, preview = winsorise_bursts(_frame(y), "date", "demand", "sku", apply=False)
        assert preview.adjustments[0]["would_be_units"] == pytest.approx(adj["applied_units"], abs=0.01)


class TestGateRound1:

    def test_the_issue_lists_every_pending_product_and_each_lines_state(self):
        rng = np.random.default_rng(9)
        frames = []
        for i in range(12):
            y = rng.poisson(10, 264).astype(float)
            y[250:264] = rng.poisson(20, 14)
            frames.append(_frame(y, sku=f"P{i:02d}"))
        (issue,) = gate.detect_forward_buy_bursts(pd.concat(frames), "date", "demand", "sku")
        assert len(issue["pending_skus"]) == 12
        assert issue["params"]["n_pending_skus"] == 12
        assert {a["state"] for a in issue["adjustments"]} == {"pending"}
        assert all(a["applied"] is False for a in issue["adjustments"])
        assert all("would_be_units" in a for a in issue["adjustments"])
        assert len(issue["adjustments"]) == 12

    def test_a_monthly_file_raises_nothing(self):
        d = pd.date_range("2022-01-01", periods=48, freq="MS")
        y = np.full(48, 10.0)
        y[30:33] = 40
        df = pd.DataFrame({"date": d, "sku": "A", "demand": y})
        assert gate.detect_forward_buy_bursts(df, "date", "demand", "sku") == []

    def test_the_preview_reads_the_file_at_the_sessions_granularity(self):
        """A daily file aggregated to weeks is judged as weeks, like the run."""
        daily = _frame(_forward_buy(7, tail=20))
        weekly_issue = gate.detect_forward_buy_bursts(
            daily, "date", "demand", "sku", target_freq="W")
        for issue in weekly_issue:
            assert all(pd.Timestamp(a["start"]).dayofweek == 6 for a in issue["adjustments"])

    def test_a_swallowed_scan_failure_is_logged(self, caplog, monkeypatch):
        import forecasting_core.data.bursts as bursts
        monkeypatch.setattr(bursts, "scan_bursts", lambda *a, **k: 1 / 0)
        with caplog.at_level("DEBUG"):
            assert gate.detect_forward_buy_bursts(
                _frame(_forward_buy(7, tail=20)), "date", "demand", "sku") == []
        assert any("burst" in r.message.lower() for r in caplog.records)


class TestALiftedValleyIsNotUndone:
    """Wave A polish: bursts are applied in order, and a later burst whose run
    overlaps an earlier burst's valley used to cap the ORIGINAL values of its
    run, writing the un-lifted valley back over the lift. Two bursts are forced
    here (the detector rarely produces the overlap on its own) so the order
    of the writes is what is tested."""

    def test_a_later_overlapping_burst_keeps_the_earlier_lift(self, monkeypatch):
        from forecasting_core.data import bursts as b
        y = np.full(40, 10.0)
        y[10:14] = 20.0          # peak A: 4 x 10 over the baseline -> 40 removed
        y[14:20] = 2.0           # its valley: room 6 x 8 = 48 -> lifted by 40/48 each
        first = b.Burst(start=10, end=13, kind=b.KIND_PEAK_VALLEY, state=STATE_CONFIRMED,
                        baseline=10.0, original_units=80.0, excess_units=40.0,
                        capped_units=40.0, valley_start=14, valley_end=19)
        # A second run inside that valley (baseline 5): capping its ORIGINAL
        # values, min(2, 5) = 2, would put the valley back where it was.
        second = b.Burst(start=16, end=18, kind=b.KIND_PRICE_DROP, state=STATE_CONFIRMED,
                         baseline=5.0, original_units=6.0, excess_units=0.0,
                         capped_units=6.0)
        monkeypatch.setattr(b, "find_series_bursts", lambda *a, **k: [first, second])
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        lifted = 2.0 + 8.0 * 40.0 / 48.0
        assert out["demand"].iloc[14:20].tolist() == pytest.approx([lifted] * 6)
        assert out["demand"].iloc[10:14].tolist() == [10.0] * 4
        # Mass: 40 removed from the peak, 40 put back into the valley.
        assert out["demand"].sum() == pytest.approx(y.sum())
        # Fix round 1: what the second run removed is measured on the series
        # as it stood (the lifted valley, which it leaves alone): 0, not
        # 6 - 26 = -20 against the original file.
        assert report.units_removed == pytest.approx(40.0)
        assert report.units_restored == pytest.approx(40.0)
        by_start = {a["start"]: a for a in report.adjustments}
        first_adj = by_start[str(_dates(40)[10].date())]
        second_adj = by_start[str(_dates(40)[16].date())]
        assert first_adj["applied_units"] == pytest.approx(40.0)
        assert second_adj["applied_units"] == pytest.approx(round(3 * lifted, 2))

    def test_two_overlapping_peaks_remove_each_unit_once(self, monkeypatch):
        """Two runs over one 8-day peak (overlap on 2 days): the units above the
        baseline are 8 x 10 = 80, removed once. Against the original file the
        second run would claim its overlap again (100 removed) and lift its
        valley by units nobody took out of a peak."""
        from forecasting_core.data import bursts as b
        y = np.full(40, 10.0)
        y[10:18] = 20.0          # one peak, 80 units over the baseline
        y[18:33] = 2.0           # valleys: A 18-22 (room 40), B 23-32 (room 80)
        a_ = b.Burst(start=10, end=13, kind=b.KIND_PEAK_VALLEY, state=STATE_CONFIRMED,
                     baseline=10.0, original_units=80.0, excess_units=40.0,
                     capped_units=40.0, valley_start=18, valley_end=22)
        b_ = b.Burst(start=12, end=17, kind=b.KIND_PEAK_VALLEY, state=STATE_CONFIRMED,
                     baseline=10.0, original_units=120.0, excess_units=60.0,
                     capped_units=60.0, valley_start=23, valley_end=32)
        monkeypatch.setattr(b, "find_series_bursts", lambda *a, **k: [a_, b_])
        out, report = winsorise_bursts(_frame(y), "date", "demand", "sku")
        assert out["demand"].iloc[10:18].tolist() == [10.0] * 8
        assert report.units_removed == pytest.approx(80.0)
        assert report.units_restored == pytest.approx(80.0)
        # Nothing invented: the series keeps its mass.
        assert out["demand"].sum() == pytest.approx(y.sum())
