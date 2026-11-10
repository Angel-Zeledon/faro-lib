"""_generate_forecast_series must keep the store dimension when present, and
must store the band the engine emits today (lower/upper + the q-keys)."""

import pandas as pd
import pytest

from backend.workers.runner import _generate_forecast_series
from backend.inventory.series import SERIES_SEPARATOR
from forecasting_core.config.config import ForecastConfig
from forecasting_core.inference.predictor import _compute_quantile_bounds


class _StubEngine:
    def __init__(self, rows, df):
        self._rows = rows
        self._df = df

    def get_forecast(self):
        return {"rows": self._rows, "n_skus": 2, "horizon": 1}


# The engine's own default quantiles and its own band builder, so this fixture
# is the shape `Pipeline` writes into `forecast_df` (sku, store, model, date,
# forecast, lower, upper, p10/p50/p90, step, q*) — not a hand-written guess at
# it. It used to be `p90_lo`/`p90_hi`, which the engine stopped emitting, so
# these tests only ever walked runner.py's legacy fallback.
_QUANTILES = ForecastConfig().quantiles


def _row(sku_key, model="lightgbm", value=5.0, residual_std=2.0, store=None):
    row = {"sku": sku_key, "store": store, "model": model, "date": "2026-08-01",
           "forecast": value, "step": 1}
    row.update(_compute_quantile_bounds(value, residual_std, _QUANTILES))
    return row


def _legacy_row(sku_key, model="lightgbm", value=5.0):
    """What the engine emitted before the quantile band: a 90% band named
    p90_lo/p90_hi and nothing else. `engine.predict()` still builds frames in
    this shape, which is why runner.py keeps the fallback."""
    return {"sku": sku_key, "model": model, "date": "2026-08-01",
            "forecast": value, "p90_lo": 1.0, "p90_hi": 9.0, "step": 1}


def test_two_group_keys_produce_store_keys():
    key_a = f"A{SERIES_SEPARATOR}Norte"
    key_b = f"A{SERIES_SEPARATOR}Sur"
    df = pd.DataFrame({
        "sku":   ["A", "A"],
        "store": ["Norte", "Sur"],
        "date":  ["2026-07-01", "2026-07-01"],
        "sales": [3.0, 4.0],
    })
    config = {"columns": {"target": "sales", "date": "date",
                          "group_keys": ["sku", "store"]}}
    rows = [_row(key_a, store="Norte"), _row(key_b, store="Sur")]
    out = _generate_forecast_series(_StubEngine(rows, df), config)
    assert set(out) == {key_a, key_b}
    # Historical series split per store, not shared
    assert [p["value"] for p in out[key_a]["lightgbm"]["historical"]] == [3.0]
    assert [p["value"] for p in out[key_b]["lightgbm"]["historical"]] == [4.0]


def test_single_group_key_unchanged():
    df = pd.DataFrame({
        "sku": ["A"], "date": ["2026-07-01"], "sales": [3.0],
    })
    config = {"columns": {"target": "sales", "date": "date", "group_keys": ["sku"]}}
    out = _generate_forecast_series(_StubEngine([_row("A")], df), config)
    assert set(out) == {"A"}
    assert [p["value"] for p in out["A"]["lightgbm"]["historical"]] == [3.0]


def test_the_engine_band_is_stored_as_emitted():
    """The path every real session takes: lower/upper come from the engine's
    own keys and every q-key survives, so `_point_sigma` can read q90."""
    df = pd.DataFrame({"sku": ["A"], "date": ["2026-07-01"], "sales": [3.0]})
    config = {"columns": {"target": "sales", "date": "date", "group_keys": ["sku"]}}
    row = _row("A", value=5.0, residual_std=2.0)
    out = _generate_forecast_series(_StubEngine([row], df), config)
    pt = out["A"]["lightgbm"]["forecast"][0]

    assert pt["value"] == 5.0
    assert pt["lower"] == row["lower"] and pt["upper"] == row["upper"]
    expected_q = sorted(f"q{int(round(q * 100))}" for q in _QUANTILES)
    stored_q = sorted(k for k in pt if k.startswith("q") and k[1:].isdigit())
    assert stored_q == expected_q
    for k in expected_q:
        assert pt[k] == pytest.approx(row[k], abs=1e-4)
    # With the default quantiles the top of the band is q95, not q90 — the two
    # must stay distinct in storage or the honest-sigma branch has nothing to read.
    assert pt["upper"] == pt["q95"] != pt["q90"]


def test_the_stored_band_drives_the_q90_sigma_branch():
    """`_point_sigma` must take its q90 branch on a stored real-path point,
    and that sigma must be the engine's residual std (q90 = value + z90 * std)."""
    from backend.inventory.service import _point_sigma
    df = pd.DataFrame({"sku": ["A"], "date": ["2026-07-01"], "sales": [3.0]})
    config = {"columns": {"target": "sales", "date": "date", "group_keys": ["sku"]}}
    out = _generate_forecast_series(
        _StubEngine([_row("A", value=50.0, residual_std=4.0)], df), config)
    pt = out["A"]["lightgbm"]["forecast"][0]
    assert _point_sigma(pt) == pytest.approx(4.0, rel=1e-3)
    # Read off `upper` (q95) instead, sigma would come out ~28% larger.
    assert _point_sigma({k: v for k, v in pt.items() if k != "q90"}) > 4.0 * 1.2


def test_legacy_p90_rows_still_get_a_band():
    """The fallback, kept on purpose and tested on its own: a frame carrying
    only p90_lo/p90_hi stores them as lower/upper, with no q-keys."""
    df = pd.DataFrame({"sku": ["A"], "date": ["2026-07-01"], "sales": [3.0]})
    config = {"columns": {"target": "sales", "date": "date", "group_keys": ["sku"]}}
    out = _generate_forecast_series(_StubEngine([_legacy_row("A")], df), config)
    pt = out["A"]["lightgbm"]["forecast"][0]
    assert (pt["lower"], pt["upper"]) == (1.0, 9.0)
    assert not [k for k in pt if k.startswith("q") and k[1:].isdigit()]
