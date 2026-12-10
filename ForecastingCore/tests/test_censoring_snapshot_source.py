"""
Censored-demand recovery fed by recorded stock snapshots instead of a file column.

The backend fills `SNAPSHOT_STOCK_COLUMN` with one company-wide level per
(SKU, day) — and NaN on every day without a snapshot. These tests pin what the
engine does with that column: it judges only the days that carry a level, says
the evidence came from snapshots, and never lets the helper column survive into
feature engineering (where it would become a feature the forecast cannot
supply).
"""

import numpy as np
import pandas as pd

from forecasting_core.data.censoring import (
    CENSORED_FLAG, SNAPSHOT_STOCK_COLUMN, SOURCE_FILE, SOURCE_SNAPSHOTS,
    recover_censored_demand,
)


def _frame(n=30, level=10.0):
    dates = pd.date_range("2026-03-01", periods=n, freq="D")
    demand = np.full(n, level)
    return pd.DataFrame({"date": dates, "sku": "SKU_A", "demand": demand})


def test_zero_snapshot_days_are_lifted_and_the_source_is_snapshots():
    df = _frame()
    stockout_days = list(range(20, 30))           # the last 10 of 30 days
    df.loc[stockout_days, "demand"] = 0.0          # nothing left to sell
    stock = np.full(len(df), 50.0)
    stock[stockout_days] = 0.0
    df[SNAPSHOT_STOCK_COLUMN] = stock

    out, report = recover_censored_demand(
        df, "date", "demand", "sku", SNAPSHOT_STOCK_COLUMN)

    assert report.inventory_source == SOURCE_SNAPSHOTS
    assert report.to_dict()["inventory_source"] == "snapshots"
    assert report.inventory_column is None, "the internal column name must not leak"
    assert report.n_flagged == 10 and report.n_recovered == 10
    # Lifted back to what the SKU sold every other day.
    assert np.allclose(out.loc[stockout_days, "demand"].to_numpy(), 10.0)
    assert np.allclose(out.loc[:19, "demand"].to_numpy(), 10.0)
    assert report.units_recovered == 100.0
    # The helper column is gone; the estimate flag stays.
    assert SNAPSHOT_STOCK_COLUMN not in out.columns
    assert out[CENSORED_FLAG].sum() == 10


def test_a_day_without_a_snapshot_is_never_judged():
    df = _frame()
    df.loc[20:29, "demand"] = 0.0
    stock = np.full(len(df), 50.0)
    stock[20:29] = np.nan                          # no snapshot on these days
    stock[29] = 0.0                                # one day WITH evidence
    df[SNAPSHOT_STOCK_COLUMN] = stock

    out, report = recover_censored_demand(
        df, "date", "demand", "sku", SNAPSHOT_STOCK_COLUMN)

    assert report.n_flagged == 1
    assert out.loc[29, "demand"] == 10.0
    # The zero-sales days with no snapshot stay the zeros the file says.
    assert (out.loc[20:28, "demand"] == 0.0).all()
    assert out.loc[20:28, CENSORED_FLAG].sum() == 0


def test_positive_snapshot_stock_leaves_the_series_untouched():
    df = _frame()
    df.loc[25, "demand"] = 0.0                     # a genuine no-sale day
    df[SNAPSHOT_STOCK_COLUMN] = 40.0

    out, report = recover_censored_demand(
        df, "date", "demand", "sku", SNAPSHOT_STOCK_COLUMN)

    assert report.n_flagged == 0 and report.n_recovered == 0
    pd.testing.assert_series_equal(out["demand"], df["demand"].astype(float),
                                   check_dtype=False)
    assert SNAPSHOT_STOCK_COLUMN not in out.columns


def test_the_helper_column_is_dropped_even_when_the_pass_skips():
    df = _frame()
    df[SNAPSHOT_STOCK_COLUMN] = np.nan             # snapshots, none in window

    out, report = recover_censored_demand(
        df, "date", "demand", "sku", SNAPSHOT_STOCK_COLUMN)

    assert report.skipped_reason == "inventory_all_missing"
    assert SNAPSHOT_STOCK_COLUMN not in out.columns
    pd.testing.assert_frame_equal(out, df.drop(columns=[SNAPSHOT_STOCK_COLUMN]))


def test_a_mapped_file_column_reports_file_and_keeps_its_column():
    df = _frame()
    df["existencias"] = 30.0
    out, report = recover_censored_demand(df, "date", "demand", "sku", "existencias")
    assert report.inventory_source == SOURCE_FILE
    assert report.inventory_column == "existencias"
    assert "existencias" in out.columns


def test_no_stock_at_all_has_no_source():
    df = _frame()
    out, report = recover_censored_demand(df, "date", "demand", "sku", None)
    assert report.inventory_source is None
    assert report.to_dict()["inventory_source"] is None
    pd.testing.assert_frame_equal(out, df)
