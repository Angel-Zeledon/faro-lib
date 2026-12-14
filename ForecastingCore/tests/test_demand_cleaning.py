"""
Demand cleaning that does not bias the forecast (supply-chain audit, task 3).

Three ways the history the models learn from used to differ from what the
market actually did, each measured by the audit before it was fixed:

* A sparse export — only the days a product sold — reached the engine with no
  zero rows. A slow mover then had a zero ratio of 0, was routed as a regular
  series, never met Croston, and its "lag 7" meant seven ROWS, not seven days.
* The IQR clip ran on every series even when the user had chosen, at the gate,
  to leave extreme values in — and it flattened promotion days the file itself
  flagged as promotions.
* Without a stock column a run of stockout zeros was learned as a demand
  collapse: ten zeros before the origin took the forecast 28-52 % low.

The S1 / S5 scenarios are the auditor's, driven the way the auditor drove them:
the config `build_engine_config` assembles for a canonical session, through
`ForecastEngine` -> `Pipeline.run`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from forecasting_core.config.config import SessionConfig
from forecasting_core.data.calendar_fill import complete_calendar
from forecasting_core.data import gate
from forecasting_core.data.canonical import apply_canonical_defaults
from forecasting_core.data.censoring import (
    SUSPECTED_MAX_RUN_DAYS as SUSPECTED_MAX_RUN,
    SUSPECTED_MAX_TRAILING_RUN_DAYS as SUSPECTED_MAX_TRAILING_RUN,
    recover_suspected_stockouts,
)
from forecasting_core.engine import ForecastEngine
from forecasting_core.evaluation.champion import select_champions
from forecasting_core.evaluation.metrics import CHAMPION_METRIC_ORDER
from forecasting_core.pipelines.pipeline import clean_history
from forecasting_core.reforecast.prepare import prepare_history


# ---------------------------------------------------------------------------
# The auditor's setup (scratchpad audit/p1/run_scenarios.py), made
# deterministic per seed.
# ---------------------------------------------------------------------------

N_DAYS = 84
HORIZON = 14
DATES = pd.date_range("2026-08-03", periods=N_DAYS, freq="D")
# "Near the origin": ten stockout days ending four normal days before the last
# observation — the auditor's `s1_frame("end")`.
STOCKOUT = slice(N_DAYS - 14, N_DAYS - 4)


def _fillers(rng) -> list:
    return [
        pd.DataFrame({"fecha": DATES, "producto": sku,
                      "ventas": rng.poisson(level, N_DAYS).astype(int),
                      "stock": 500, "promocion": 0})
        for sku, level in (("F1", 30), ("F2", 80), ("F3", 12), ("F4", 45))
    ]


def _s1(seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    v = rng.poisson(50, N_DAYS).astype(int)
    inv = np.full(N_DAYS, 300)
    v[STOCKOUT] = 0
    inv[STOCKOUT] = 0
    s1 = pd.DataFrame({"fecha": DATES, "producto": "S1", "ventas": v,
                       "stock": inv, "promocion": 0})
    return pd.concat([s1, *_fillers(rng)], ignore_index=True)


def _engine_config(models, *, map_inventory=False, map_promo=False,
                   clip_outliers=True, complete=True,
                   stockout_cost_multiplier=3.0) -> tuple:
    """(canonical mapping, engine config) — the shape build_engine_config makes."""
    cmap = {"sku": "producto", "date": "fecha", "demand": "ventas"}
    if map_inventory:
        cmap["inventory"] = "stock"
    if map_promo:
        cmap["promo"] = "promocion"
    return cmap, {
        "name": "audit_p1",
        "data": {"path": "", "date_freq": None},
        "columns": {"target": "ventas", "date": "fecha", "group_keys": ["producto"],
                    "exogenous": [], "inventory": cmap.get("inventory") or "",
                    "promo": cmap.get("promo") or ""},
        "cleaning": {"complete_calendar": complete, "clip_outliers": clip_outliers},
        "features": {"lags": [1, 7, 14], "rolling": [7, 14, 28], "diffs": [1],
                     "calendar": True, "ewm_spans": [], "fourier_periods": [],
                     "fourier_K": 2, "holiday_country": "CR"},
        "models": {m: {} for m in models},
        "training": {"train_ratio": 0.8, "walk_forward": True, "wfv_splits": 8,
                     "min_history": 20, "seasonal_period": 7, "max_workers": 1},
        "forecast": {"horizon": HORIZON},
        "granularity": {"strategy": "native", "target_freq": None},
        "hierarchy": {"levels": [], "reconciliation": "bottom_up"},
        "business": {"service_level": 0.95, "lead_time_days": 7,
                     "holding_cost_pct": 0.2,
                     "stockout_cost_multiplier": stockout_cost_multiplier},
    }


def _train(raw: pd.DataFrame, cmap: dict, cfg: dict) -> ForecastEngine:
    eng = ForecastEngine.from_dict(cfg)
    eng._df = apply_canonical_defaults(raw, cmap)
    eng.train()
    return eng


def _champion_mean(eng: ForecastEngine, sku: str) -> tuple:
    rows = eng.get_metrics()["rows"]
    scores: dict = {}
    for r in rows:
        if r.get("type") == "baseline":
            continue
        for metric in CHAMPION_METRIC_ORDER:
            v = r.get(metric)
            if v is not None and np.isfinite(v):
                scores.setdefault(str(r["sku"]), {})[r["model"]] = float(v)
                break
    champion = select_champions(scores)[sku]
    fc = pd.DataFrame(eng.get_forecast()["rows"])
    sub = fc[(fc["sku"] == sku) & (fc["model"] == champion)]
    assert len(sub) == HORIZON
    return champion, float(sub["forecast"].mean())


# The preset "fast" minus the global model, which costs ~35 s per run on this
# catalogue against ~8 s for the rest. The cleaning path under test is the same
# for any model set; the full preset's numbers are in the task report.
S1_MODELS = ["lightgbm", "croston"]


# ---------------------------------------------------------------------------
# S1 — stockout zeros near the origin
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed", [1, 2, 3])
def test_s1_without_a_stock_column_the_forecast_is_not_dragged_down(seed):
    cmap, cfg = _engine_config(S1_MODELS, map_inventory=False)
    eng = _train(_s1(seed), cmap, cfg)
    champion, mean = _champion_mean(eng, "S1")
    assert abs(mean - 50.0) <= 0.12 * 50.0, (champion, mean)
    actions = [c["action"] for c in eng.get_run_warnings()["corrections"]]
    assert "suspected_stockouts_recovered" in actions


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_s1_with_a_stock_column_is_still_recovered_from_the_stock(seed):
    cmap, cfg = _engine_config(S1_MODELS, map_inventory=True)
    eng = _train(_s1(seed), cmap, cfg)
    champion, mean = _champion_mean(eng, "S1")
    assert abs(mean - 50.0) <= 0.08 * 50.0, (champion, mean)
    corrections = eng.get_run_warnings()["corrections"]
    actions = [c["action"] for c in corrections]
    # The stock column is the evidence; the zero-run heuristic stays out of it.
    assert "censored_demand_recovered" in actions
    assert "suspected_stockouts_recovered" not in actions


# ---------------------------------------------------------------------------
# Sparse exports — only the days with a sale
# ---------------------------------------------------------------------------

def _sparse_catalogue() -> tuple:
    rng = np.random.default_rng(3)
    dates = pd.date_range("2026-06-01", periods=120, freq="D")
    occ = rng.random(120) < 0.3
    qty = np.where(occ, rng.integers(1, 6, 120), 0)
    slow = pd.DataFrame({"fecha": dates, "producto": "SLOW", "ventas": qty})
    slow = slow[slow["ventas"] > 0]                     # the ERP export
    fast = pd.DataFrame({"fecha": dates, "producto": "FAST",
                         "ventas": rng.poisson(50, 120)})
    return pd.concat([slow, fast], ignore_index=True), int(occ.sum())


def test_a_sparse_export_of_a_slow_mover_is_routed_as_intermittent():
    raw, n_sale_days = _sparse_catalogue()
    cmap, cfg = _engine_config(["lightgbm", "croston"])
    eng = ForecastEngine.from_dict(cfg)
    eng._df = apply_canonical_defaults(raw, cmap)

    quality = eng.get_data_quality_report()
    assert quality["SLOW"]["series_type"] == "intermittent", quality["SLOW"]
    plan = eng.get_routing_plan()
    assert "croston" in plan["SLOW"]["models"], plan["SLOW"]

    eng.train()
    rows = [r for r in eng.get_metrics()["rows"] if str(r["sku"]) == "SLOW"]
    assert "croston" in {r["model"] for r in rows}
    completed = [c for c in eng.get_run_warnings()["corrections"]
                 if c["action"] == "calendar_completed"]
    assert completed, "the user must be told zero rows were added"
    first_sale = raw.loc[raw["producto"] == "SLOW", "fecha"].min()
    expected = len(pd.date_range(first_sale, raw["fecha"].max())) - n_sale_days
    assert completed[0]["n_rows"] == expected
    assert completed[0]["n_skus_affected"] == 1


def test_a_sparse_export_with_calendar_completion_off_is_left_as_it_was():
    raw, _ = _sparse_catalogue()
    cmap, cfg = _engine_config(["lightgbm", "croston"], complete=False)
    eng = ForecastEngine.from_dict(cfg)
    eng._df = apply_canonical_defaults(raw, cmap)
    assert eng.get_data_quality_report()["SLOW"]["series_type"] != "intermittent"


def test_the_gate_offers_to_leave_a_sparse_calendar_alone():
    """Completion is the default, and the user can still say no: the gate
    names how many zero rows it would add and offers to leave the file as is."""
    raw, n_sale_days = _sparse_catalogue()
    dq = gate.evaluate(raw, "fecha", "ventas", "producto",
                       canonical_mapping={"sku": "producto", "date": "fecha",
                                          "demand": "ventas"})
    issue = next(i for i in dq["issues"] if i["type"] == "sparse_calendar")
    assert issue["classification"] == gate.ADVISORY and not issue["blocking"]
    codes = [o["code"] for o in issue["remediations"]]
    assert codes == ["calendar_complete", "calendar_leave"]
    assert [o["code"] for o in issue["remediations"] if o["recommended"]] == ["calendar_complete"]
    first_sale = raw.loc[raw["producto"] == "SLOW", "fecha"].min()
    expected = len(pd.date_range(first_sale, raw["fecha"].max())) - n_sale_days
    assert issue["params"]["n_rows"] == expected
    assert issue["params"]["n_skus"] == 1


def test_a_dense_file_raises_no_calendar_issue():
    dq = gate.evaluate(_s1(1), "fecha", "ventas", "producto",
                       canonical_mapping={"sku": "producto", "date": "fecha",
                                          "demand": "ventas"})
    assert "sparse_calendar" not in {i["type"] for i in dq["issues"]}


# ---------------------------------------------------------------------------
# An empty quantity is unknown, not a zero — completion must not put back the
# rows the gate (or the engine's own NaN drop) removed.
# ---------------------------------------------------------------------------

EMPTY_DAYS = DATES[[20, 21, 50]]


def _with_empty_quantities():
    raw = _s1(1)
    mask = (raw["producto"] == "F1") & raw["fecha"].isin(EMPTY_DAYS)
    raw.loc[mask, "ventas"] = np.nan
    return raw


def _f1_days(df):
    return df.loc[df["producto"].astype(str) == "F1", "fecha"]


def test_empty_quantities_stay_out_of_the_routing_preview():
    cmap, cfg = _engine_config(["croston"])
    eng = ForecastEngine.from_dict(cfg)
    eng._df = apply_canonical_defaults(_with_empty_quantities(), cmap)
    assert not _f1_days(eng._df_for_routing()).isin(EMPTY_DAYS).any()


def test_empty_quantities_stay_out_of_a_reforecast_history():
    cmap, cfg = _engine_config(["croston"])
    out = prepare_history(SessionConfig.from_dict(cfg),
                          apply_canonical_defaults(_with_empty_quantities(), cmap))
    assert not _f1_days(out).isin(EMPTY_DAYS).any()


def test_empty_quantities_are_not_trained_as_zeros():
    cmap, cfg = _engine_config(["croston"])
    eng = _train(_with_empty_quantities(), cmap, cfg)
    actions = [c["action"] for c in eng.get_run_warnings()["corrections"]]
    assert "calendar_completed" not in actions


def test_unknown_dates_without_the_series_keys_are_skipped_under_resample():
    """Estrategia B, no product column mapped, gate drop chosen: the reviewer's
    KeyError: 'sku'. The unknown frame is skipped with a log line instead."""
    from forecasting_core.pipelines.pipeline import Pipeline
    cfg = SessionConfig.from_dict({
        "columns": {"target": "ventas", "date": "fecha", "group_keys": ["sku"]},
        "granularity": {"strategy": "aggregate", "target_freq": "W"},
    })
    unknown = pd.DataFrame({"fecha": pd.to_datetime(["2026-01-05", "2026-01-06"])})
    assert Pipeline(cfg)._unknown_after_resample(unknown) is None


def test_the_gate_preview_reads_day_first_dates():
    """`13/06/2026` is day-first and nothing else; the gate must count the
    completion on the dates the loader will read, not on pandas' month-first."""
    raw, n_sale_days = _sparse_catalogue()
    dq = gate.evaluate(raw, "fecha", "ventas", "producto",
                       canonical_mapping={"sku": "producto", "date": "fecha",
                                          "demand": "ventas"})
    expected = next(i for i in dq["issues"] if i["type"] == "sparse_calendar")["params"]["n_rows"]
    text = raw.assign(fecha=raw["fecha"].dt.strftime("%d/%m/%Y"))
    dq = gate.evaluate(text, "fecha", "ventas", "producto",
                       canonical_mapping={"sku": "producto", "date": "fecha",
                                          "demand": "ventas"})
    issue = next(i for i in dq["issues"] if i["type"] == "sparse_calendar")
    assert issue["params"]["n_rows"] == expected


class TestCompleteCalendar:
    def _frame(self):
        d = pd.to_datetime
        return pd.DataFrame({
            "date": d(["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-05",
                       "2026-01-02", "2026-01-05"]),
            "sku": ["A", "A", "A", "A", "B", "B"],
            "qty": [5.0, 3.0, 4.0, 6.0, 2.0, 1.0],
            "demand": [5.0, 3.0, 4.0, 6.0, 2.0, 1.0],   # canonical alias
            "stock": [10.0, 9.0, 8.0, 7.0, 4.0, 3.0],
            "price": [1.5, 1.5, 1.5, 1.5, 2.0, 2.0],
            "promo": [0, 0, 1, 0, 0, 0],
        })

    def test_fills_zero_from_first_observation_to_the_dataset_end(self):
        out, report = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock")
        b = out[out["sku"] == "B"].sort_values("date")
        # B starts on the 2nd; the 3rd exists for A so it is a trading day.
        assert list(b["date"].dt.day) == [2, 3, 5]
        assert b.loc[b["date"].dt.day == 3, "qty"].item() == 0.0
        assert report.n_rows_added == 1
        assert report.skus_affected == ["B"]

    def test_a_date_no_product_has_is_not_a_zero(self):
        """The 4th is absent for every SKU: closed, or unknown — not a zero."""
        out, _ = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock")
        assert not (out["date"] == pd.Timestamp("2026-01-04")).any()

    def test_a_product_is_never_backfilled_before_its_first_observation(self):
        out, _ = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock")
        assert out.loc[out["sku"] == "B", "date"].min() == pd.Timestamp("2026-01-02")

    def test_other_columns_on_added_rows(self):
        out, _ = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock")
        added = out[(out["sku"] == "B") & (out["date"] == pd.Timestamp("2026-01-03"))].iloc[0]
        assert added["stock"] == 4.0, "stock carried forward from the last reading"
        assert added["demand"] == 0.0, "an alias of the target is the target"
        assert pd.isna(added["price"]) and pd.isna(added["promo"])

    def test_stock_is_not_invented_when_the_source_had_none(self):
        out, _ = complete_calendar(self._frame(), "date", "qty", ["sku"], "")
        added = out[(out["sku"] == "B") & (out["date"] == pd.Timestamp("2026-01-03"))].iloc[0]
        assert pd.isna(added["stock"])

    def test_existing_rows_are_untouched(self):
        df = self._frame()
        out, _ = complete_calendar(df, "date", "qty", ["sku"], "stock")
        merged = df.merge(out, on=["date", "sku"], suffixes=("", "_out"))
        assert len(merged) == len(df)
        for col in ("qty", "stock", "price", "promo"):
            assert (merged[col] == merged[f"{col}_out"]).all(), col

    def test_weekly_data_is_completed(self):
        weeks = pd.date_range("2026-01-05", periods=10, freq="W-MON")
        df = pd.DataFrame({
            "date": list(weeks) + list(weeks[[0, 4, 9]]),
            "sku": ["A"] * 10 + ["B"] * 3,
            "qty": [10.0] * 10 + [1.0] * 3,
        })
        out, report = complete_calendar(df, "date", "qty", ["sku"], "")
        assert report.cadence == "weekly"
        assert (out["sku"] == "B").sum() == 10
        assert report.n_rows_added == 7

    def test_monthly_data_is_left_alone(self):
        months = pd.date_range("2024-01-01", periods=12, freq="MS")
        df = pd.DataFrame({"date": list(months) + [months[0], months[6]],
                           "sku": ["A"] * 12 + ["B", "B"],
                           "qty": [10.0] * 14})
        out, report = complete_calendar(df, "date", "qty", ["sku"], "")
        assert report.n_rows_added == 0
        assert report.skipped_reason == "not_daily_or_weekly"
        assert len(out) == len(df)

    def test_a_dense_file_adds_nothing(self):
        df = _s1(1)
        out, report = complete_calendar(df, "fecha", "ventas", ["producto"], "stock")
        assert report.n_rows_added == 0
        assert len(out) == len(df)

    def test_a_date_whose_demand_is_unknown_is_not_completed(self):
        """An empty quantity the user chose to drop is unknown, not a zero:
        completion must not put back as 0 the row the gate just removed."""
        unknown = pd.DataFrame({"sku": ["B"], "date": [pd.Timestamp("2026-01-03")]})
        out, report = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock",
                                        unknown=unknown)
        assert not ((out["sku"] == "B") & (out["date"] == pd.Timestamp("2026-01-03"))).any()
        assert report.n_rows_added == 0

    @pytest.mark.parametrize("p", [0.03, 0.05])
    def test_a_long_tail_catalogue_is_completed_on_every_trading_day(self, p):
        """500 slow movers, each selling on 3-5 % of 180 days: no single date
        has many products on it, and every date still is a trading day (some
        product sold). A share-of-active-series rule dropped ~90 % of the
        completion here; the brief's rule — some series has a row — keeps it."""
        rng = np.random.default_rng(int(p * 1000))
        days = pd.date_range("2025-01-01", periods=180, freq="D")
        rows = [{"date": d, "sku": f"S{i}", "qty": float(rng.integers(1, 4))}
                for i in range(500) for d in days[rng.random(len(days)) < p]]
        df = pd.DataFrame(rows)
        calendar = np.sort(df["date"].unique())
        expected = 0
        for _, g in df.groupby("sku"):
            own = g["date"].unique()
            expected += int((calendar >= own.min()).sum()) - len(own)
        out, report = complete_calendar(df, "date", "qty", ["sku"], "")
        assert report.n_rows_added == expected
        assert set(out["date"].unique()) == set(calendar)

    def test_unknown_dates_without_the_series_keys_never_crash(self):
        """No product column mapped: the runner's unknown frame carries the date
        only. Skipped (and logged), never a KeyError."""
        unknown = pd.DataFrame({"date": pd.to_datetime(["2026-01-03"])})
        out, report = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock",
                                        unknown=unknown)
        assert report.n_rows_added == 1

    def test_the_report_carries_the_growth_factor(self):
        df = self._frame()
        out, report = complete_calendar(df, "date", "qty", ["sku"], "stock")
        assert report.to_dict()["growth_factor"] == pytest.approx(len(out) / len(df), abs=1e-3)

    def test_the_report_names_the_count(self):
        _, report = complete_calendar(self._frame(), "date", "qty", ["sku"], "stock")
        payload = report.to_dict()
        assert payload["action"] == "calendar_completed"
        assert payload["n_rows"] == 1
        assert payload["n_skus_affected"] == 1
        assert payload["description"].strip()


# ---------------------------------------------------------------------------
# Suspected stockouts without stock data
# ---------------------------------------------------------------------------

def _steady(n=60, level=20.0, zeros=(), start="2026-03-02"):
    rng = np.random.default_rng(0)
    qty = rng.poisson(level, n).astype(float)
    qty[list(zeros)] = 0.0
    return pd.DataFrame({"date": pd.date_range(start, periods=n, freq="D"),
                         "sku": "A", "qty": qty})


class TestSuspectedStockouts:
    def test_a_long_zero_run_in_a_steady_seller_is_lifted(self):
        df = _steady(zeros=range(40, 46))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        assert report.n_flagged == 6
        assert report.n_recovered == 6
        assert report.skus_affected == ["A"]
        assert (out.loc[40:45, "qty"] >= 10.0).all(), out.loc[40:45, "qty"].tolist()
        # the cap: never above MAX_LIFT_FACTOR x the level
        assert (out.loc[40:45, "qty"] <= 3 * 25.0).all()

    def test_two_zeros_are_not_a_run(self):
        df = _steady(zeros=(40, 41))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        assert report.n_flagged == 0
        pd.testing.assert_frame_equal(out, df)

    def test_zeros_before_the_first_sale_are_not_a_stockout(self):
        df = _steady(zeros=range(0, 10))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        assert report.n_flagged == 0
        pd.testing.assert_frame_equal(out, df)

    def test_a_series_that_often_sells_nothing_is_left_alone(self):
        """p0 ~ 0.5: three zeros in a row is 1-in-8, nowhere near 1-in-100."""
        rng = np.random.default_rng(4)
        qty = np.where(rng.random(90) < 0.5, rng.integers(1, 5, 90), 0).astype(float)
        qty[[30, 31, 32, 33]] = 0.0
        df = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=90),
                           "sku": "A", "qty": qty})
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        assert report.n_recovered == 0
        pd.testing.assert_frame_equal(out, df)

    def test_the_threshold_is_a_family_wise_bound_on_chance_runs(self):
        """Six zeros outside the run in 66 days: p0 ~ 0.1. A run of k zeros is
        suspected only when the number of such runs expected by chance over
        the whole history, (n-k+1)(1-p0)p0^k, is below 1 %. k=3 expects ~0.05
        chance runs (not suspected); k=4 expects ~0.005 (suspected)."""
        base = list(range(5, 60, 10))[:6]          # six isolated zeros
        three = _steady(n=66, zeros=base + [61, 62, 63])
        four = _steady(n=66, zeros=base + [60, 61, 62, 63])
        _, r3 = recover_suspected_stockouts(three, "date", "qty", "sku", "")
        _, r4 = recover_suspected_stockouts(four, "date", "qty", "sku", "")
        assert r3.n_flagged == 0
        assert r4.n_flagged == 4

    @pytest.mark.parametrize("lam", [0.7, 1.0, 1.5, 2.0])
    def test_stockout_free_slow_movers_are_left_alone(self, lam):
        """The reviewer's simulation: a year of Poisson demand with no stockout
        at all. A per-run 1 % test lifted 54-80 % of these SKUs; a bound on
        the chance runs of the whole history must leave (almost) all alone."""
        rng = np.random.default_rng(int(lam * 100))
        n_skus, n_days = 150, 365
        dates = pd.date_range("2025-01-01", periods=n_days, freq="D")
        df = pd.DataFrame({
            "date": np.tile(dates, n_skus),
            "sku": np.repeat([f"P{i}" for i in range(n_skus)], n_days),
            "qty": rng.poisson(lam, n_skus * n_days).astype(float),
        })
        _, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        assert len(report.skus_affected) <= 0.02 * n_skus, (
            lam, len(report.skus_affected))

    def test_a_trailing_absence_is_reported_not_lifted(self):
        """~20 a day for 60 days, then 40 days of nothing: discontinued, or out
        of stock for longer than any recovery can vouch for. Said, not
        invented: the reviewer saw +725 units appear on a dead product."""
        df = _steady(n=100, zeros=range(60, 100))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        pd.testing.assert_frame_equal(out, df)
        assert report.n_recovered == 0
        assert report.long_run_days == 40
        assert report.long_run_skus == ["A"]
        payload = report.long_runs_dict()
        assert payload["action"] == "suspected_discontinued"
        assert payload["n_flagged"] == 40
        assert payload["n_skus_affected"] == 1
        assert payload["description"].strip()

    def test_an_interior_run_longer_than_the_cap_is_reported_not_lifted(self):
        df = _steady(n=120, zeros=range(40, 40 + SUSPECTED_MAX_RUN + 1))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        pd.testing.assert_frame_equal(out, df)
        assert report.long_run_days == SUSPECTED_MAX_RUN + 1

    def test_a_short_trailing_run_is_still_lifted(self):
        """Out of stock right now — the stockout that matters most for the
        next order — is short, and still read as one."""
        df = _steady(n=60, zeros=range(55, 60))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        assert report.n_recovered == 5
        assert report.long_run_days == 0
        assert (out.loc[55:59, "qty"] > 0).all()

    def test_a_trailing_run_past_its_own_cap_is_not_lifted(self):
        df = _steady(n=80, zeros=range(80 - SUSPECTED_MAX_TRAILING_RUN - 1, 80))
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        pd.testing.assert_frame_equal(out, df)
        assert report.long_run_days == SUSPECTED_MAX_TRAILING_RUN + 1

    def test_run_caps_are_in_days_not_buckets(self):
        """On weekly data a 5-week run is 35 days: past the 28-day cap, so it is
        reported, not lifted. A 4-week run (28 days) is still lifted."""
        weeks = pd.date_range("2025-01-06", periods=60, freq="W-MON")
        rng = np.random.default_rng(1)
        def weekly(zeros):
            qty = rng.poisson(140, 60).astype(float)
            qty[list(zeros)] = 0.0
            return pd.DataFrame({"date": weeks, "sku": "W", "qty": qty})
        out5, r5 = recover_suspected_stockouts(weekly(range(30, 35)), "date", "qty", "sku", "")
        assert r5.n_recovered == 0 and r5.long_run_days == 5
        _, r4 = recover_suspected_stockouts(weekly(range(30, 34)), "date", "qty", "sku", "")
        assert r4.n_recovered == 4

    @pytest.mark.parametrize("freq,caps", [
        ("D", (28, 14)),
        # 14 // 7 = 2 is under the 3-bucket minimum run: no trailing run can
        # be lifted (fix round 1 ruling), so the trailing cap is 0.
        ("W-MON", (4, 0)),
        # 28 // 30 = 0: the interior cap is the floor, 3 months; the trailing
        # cap 14 // 30 = 0 lifts nothing.
        ("MS", (3, 0)),
    ])
    def test_run_caps_per_cadence_are_the_documented_ones(self, freq, caps):
        """Wave A polish: the per-cadence table in `_run_caps`' docstring."""
        from forecasting_core.data.censoring import _run_caps
        assert _run_caps(pd.Series(pd.date_range("2024-01-01", periods=24, freq=freq))) == caps

    @pytest.mark.parametrize("freq,n", [("MS", 36), ("W-MON", 60)])
    def test_a_coarse_trailing_run_is_reported_not_lifted(self, freq, n):
        """Fix round 1 ruling: the 14-day trailing cap is under the 3-bucket
        minimum run at weekly and monthly grain, so with no stock data a run of
        zeros reaching the end of the history is reported (maybe discontinued),
        never lifted: 3 months (or 3 weeks) of invented sales for a product
        that may be gone is the error the cap exists to avoid."""
        dates = pd.date_range("2023-01-01", periods=n, freq=freq)
        qty = np.random.default_rng(2).poisson(140, n).astype(float)
        qty[-3:] = 0.0
        df = pd.DataFrame({"date": dates, "sku": "M", "qty": qty})
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        pd.testing.assert_frame_equal(out, df)
        assert report.n_recovered == 0 and report.long_run_days == 3

    def test_a_coarse_interior_run_is_still_lifted(self):
        dates = pd.date_range("2023-01-01", periods=36, freq="MS")
        qty = np.random.default_rng(2).poisson(140, 36).astype(float)
        qty[20:23] = 0.0
        out, report = recover_suspected_stockouts(
            pd.DataFrame({"date": dates, "sku": "M", "qty": qty}), "date", "qty", "sku", "")
        assert report.n_recovered == 3

    def test_a_sku_with_usable_stock_is_judged_by_its_stock_only(self):
        df = _steady(zeros=range(40, 46))
        df["stock"] = 100.0
        out, report = recover_suspected_stockouts(df, "date", "qty", "sku", "stock")
        assert report.n_flagged == 0
        pd.testing.assert_frame_equal(out, df)

    def test_the_canonical_zero_stock_default_is_not_stock_data(self):
        df = _steady(zeros=range(40, 46))
        df["inventory"] = 0
        _, report = recover_suspected_stockouts(df, "date", "qty", "sku", "inventory")
        assert report.n_recovered == 6

    def test_report_payload(self):
        df = _steady(zeros=range(40, 46))
        _, report = recover_suspected_stockouts(df, "date", "qty", "sku", "")
        payload = report.to_dict()
        assert payload["action"] == "suspected_stockouts_recovered"
        assert payload["n_recovered"] == 6
        assert payload["n_skus_affected"] == 1
        assert payload["units_recovered"] > 0
        assert payload["description"].strip()


# ---------------------------------------------------------------------------
# The outlier clip respects the user and the promotion flag (S5)
# ---------------------------------------------------------------------------

def _s5(seed=7):
    rng = np.random.default_rng(seed)
    v = rng.poisson(50, N_DAYS).astype(int)
    promo = np.zeros(N_DAYS, dtype=int)
    weekend = [i for i, d in enumerate(DATES) if d.dayofweek >= 5 and 50 <= i <= 60][:2]
    v[weekend] = 200
    promo[weekend] = 1
    s5 = pd.DataFrame({"fecha": DATES, "producto": "S5", "ventas": v,
                       "stock": 500, "promocion": promo})
    return pd.concat([s5, *_fillers(rng)], ignore_index=True), weekend


def _cleaned(raw, cmap, cfg):
    df = apply_canonical_defaults(raw, cmap)
    out, log, _ = clean_history(df.copy(), SessionConfig.from_dict(cfg))
    return df, out, log


def test_s5_flagged_promotion_days_are_untouched_by_the_clip():
    raw, weekend = _s5()
    cmap, cfg = _engine_config(S1_MODELS, map_promo=True)
    before, after, _ = _cleaned(raw, cmap, cfg)
    s5_before = before[before["producto"] == "S5"]["ventas"].to_numpy()
    s5_after = after[after["producto"] == "S5"]["ventas"].to_numpy()
    assert (s5_after[weekend] == 200).all(), s5_after[weekend]
    assert np.allclose(s5_after, s5_before)


def test_s5_unflagged_spikes_are_still_clipped():
    """The control: the same weekend with no promotion column mapped."""
    raw, weekend = _s5()
    cmap, cfg = _engine_config(S1_MODELS, map_promo=False)
    _, after, log = _cleaned(raw, cmap, cfg)
    s5_after = after[after["producto"] == "S5"]["ventas"].to_numpy()
    assert (s5_after[weekend] < 200).all()
    assert "clip_outliers" in [c["action"] for c in log.to_list()]


def test_outliers_leave_means_no_clip():
    raw, weekend = _s5()
    cmap, cfg = _engine_config(S1_MODELS, map_promo=False, clip_outliers=False)
    before, after, log = _cleaned(raw, cmap, cfg)
    assert np.allclose(after["ventas"].to_numpy(), before["ventas"].to_numpy())
    assert "clip_outliers" not in [c["action"] for c in log.to_list()]
