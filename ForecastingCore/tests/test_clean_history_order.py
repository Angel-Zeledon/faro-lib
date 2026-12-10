"""
Censored-demand recovery runs BEFORE the outlier clip.

The clip used to run first. On a series selling ~10/day, a run of stockout zeros
sits below `q1 - 3*IQR`, so the clip raised each zero to ~4.5 as an "outlier";
recovery, which only adds the gap up to its estimate, then restored the other
~5.5. Ten stockout days came back as +55 units instead of +100 — half the bias
left in place, under a report that said it had been corrected.
"""

import numpy as np
import pandas as pd
import pytest

from forecasting_core.config.config import SessionConfig
from forecasting_core.data.censoring import SNAPSHOT_STOCK_COLUMN
from forecasting_core.pipelines.pipeline import clean_history
from forecasting_core.reforecast.prepare import prepare_history

STOCKOUT = list(range(40, 50))


def _config(inventory: str) -> SessionConfig:
    return SessionConfig.from_dict({
        "columns": {"target": "ventas", "date": "fecha",
                    "group_keys": ["producto"], "inventory": inventory},
    })


def _frame(stock_col: str, spike_day=None) -> pd.DataFrame:
    days = pd.date_range("2026-03-01", periods=60, freq="D")
    sales = np.array([10.0 * (1 + 0.05 * ((i % 5) - 2)) for i in range(60)])
    sales[STOCKOUT] = 0.0
    if spike_day is not None:
        sales[spike_day] = 500.0
    stock = np.full(60, 35.0)
    stock[STOCKOUT] = 0.0
    return pd.DataFrame({"fecha": days, "producto": "A", "ventas": sales,
                         stock_col: stock})


@pytest.mark.parametrize("stock_col,source", [
    ("existencias", "file"),
    (SNAPSHOT_STOCK_COLUMN, "snapshots"),
])
def test_stockout_days_come_back_to_the_series_level_in_full(stock_col, source):
    out, corrections, report = clean_history(_frame(stock_col), _config(stock_col))

    assert report.inventory_source == source
    assert report.n_recovered == 10
    # ~10/day back on each of the 10 days: the whole gap, not the half the
    # clip used to leave for recovery.
    assert report.units_recovered == pytest.approx(100.0, abs=3.0)
    lifted = out.loc[STOCKOUT, "ventas"].to_numpy()
    assert np.all(lifted >= 9.0), lifted
    # Nothing was "clipped" on this series: the zeros were stockouts.
    assert "clip_outliers" not in [c["action"] for c in corrections.to_list()]


def test_a_real_spike_is_still_clipped_after_recovery():
    out, corrections, report = clean_history(
        _frame("existencias", spike_day=10), _config("existencias"))

    assert report.n_recovered == 10
    assert out.loc[10, "ventas"] < 500.0, "the outlier clip must still act"
    assert "clip_outliers" in [c["action"] for c in corrections.to_list()]


def test_reforecast_prepares_the_history_the_same_way():
    df = _frame("existencias", spike_day=10)
    trained, _, _ = clean_history(df.copy(), _config("existencias"))
    prepared = prepare_history(_config("existencias"), df.copy())
    pd.testing.assert_series_equal(
        prepared["ventas"].reset_index(drop=True),
        trained["ventas"].reset_index(drop=True))
