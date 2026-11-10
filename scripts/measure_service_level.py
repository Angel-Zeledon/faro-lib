"""
Does "nivel de servicio 95%" hold? Measured through the real product path.

The question asked at every (SKU, rolling origin) is the one the buyer is
exposed to (docs/stability.md 17b):

    did the stock last the lead time?
    sum(actual over the lead time)  <=  sum(forecast over L) + safety_stock

Everything between the sales file and that safety stock is shipped code:

  * the ForecastEngine / Pipeline with the quick-start defaults
    (`backend/sessions/defaults.py`: five models, routing on, 8 walk-forward
    windows, horizon 30), trained on the history BEFORE the origin only;
  * the runner's own `_generate_forecast_series` to shape the forecast the way
    it is stored, `best_model_by_sku` to pick the champion the purchase is
    computed from, `_avg_daily_forecast` for demand and sigma, and
    `_safety_stock` (with `_measured_safety_stock` inside it) for the cushion.

Before / after from ONE training run. Training is identical on both sides of
the 2026-11-09 change; only `Pipeline._demand_risk` (what the engine publishes
from the trained state) differs. So every run publishes the current band
(`engine.get_demand_risk()`) AND the band the base commit's own
`Pipeline._demand_risk` derives from the same trained state — that method is
loaded from the base commit's `pipeline.py` (`--base-pipeline`, a file from
`git archive <base> ForecastingCore/forecasting_core/pipelines/pipeline.py`).
Without `--base-pipeline` only the current band is measured.

Three catalogues, as in 17b: `dense` (the demo file on disk, 10 SKUs x 450
daily buckets, or a synthetic stand-in of the same shape when it is absent),
`drift` (multi-scale levels, weekly shape, random-walk drift) and
`intermittent` (60-90% zero buckets). Lead times 7 and 15, nominal 90% and
95%, with the supplier's lead time fixed (std 0) and random (std 2 / 3 days:
the coverage is the exact expectation over a discretised-normal lead time, the
stock positioned for the MEAN lead time, as the product positions it).

Usage (backend venv; nothing touches a database):

    python scripts/measure_service_level.py --cache <dir> \
        [--base-pipeline <base pipeline.py>] [--catalogues dense drift ...]

Training runs are cached per (catalogue, origin) in --cache as pickles, so a
second report over the same runs costs nothing; --fresh retrains.
"""
from __future__ import annotations

import argparse
import importlib.util
import logging
import math
import os
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "ForecastingCore"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# The backend settings object is imported transitively; it must not need a
# real database or a .env to build. Nothing below touches the database.
os.environ.setdefault("DATABASE_URL", "postgresql://unused:unused@127.0.0.1:1/unused")
os.environ.setdefault("SECRET_KEY", "measure-service-level-not-a-secret-0123456789")
os.environ.setdefault("FRONTEND_URL", "http://127.0.0.1:5000")

DEMO_FILE = ROOT / "storage" / "datasets" / "ten_acme_demo_001" / "ds_acme_sales_q1" / "data.csv"
LEAD_TIMES = (7, 15)
LEVELS = (0.90, 0.95)
# Supplier lead-time spread per lead time, in days (the random-LT scenario).
LT_STD = {7: 2.0, 15: 3.0}
HORIZON = 30
ORIGIN_STEP = 15   # buckets between rolling origins


# ── Catalogues ──────────────────────────────────────────────────────────────

def _dates(days: int) -> pd.DatetimeIndex:
    return pd.date_range("2024-01-01", periods=days, freq="D")


def dense_catalogue(days: int = 450, seed: int = 11) -> pd.DataFrame:
    """The demo file when present (what 17b measured), else a synthetic stand-in
    with the same character: 10 smooth daily sellers with a weekly shape."""
    # storage/ is gitignored, so a git worktree under .claude/worktrees/ has
    # none: look in the parent checkouts too, and honour an explicit path.
    candidates = [Path(os.environ["STOCKAI_DEMO_FILE"])] if os.environ.get("STOCKAI_DEMO_FILE") else []
    candidates += [DEMO_FILE] + [parent / "storage" / "datasets" / "ten_acme_demo_001"
                                 / "ds_acme_sales_q1" / "data.csv" for parent in ROOT.parents]
    for candidate in candidates:
        if candidate.exists():
            df = pd.read_csv(candidate)
            return df.rename(columns={"sales": "demand"})[["date", "sku", "demand"]]
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(10):
        level = rng.uniform(40, 300)
        weekly = 1.0 + 0.25 * np.sin(2 * np.pi * np.arange(days) / 7.0 + i)
        trend = 1.0 + rng.uniform(-0.0004, 0.0008) * np.arange(days)
        y = level * weekly * trend * rng.normal(1.0, 0.12, days)
        frames.append(pd.DataFrame({"date": _dates(days), "sku": f"D{i:02d}",
                                    "demand": np.clip(y, 0, None).round(2)}))
    return pd.concat(frames, ignore_index=True)


def drift_catalogue(n_skus: int = 20, days: int = 450, seed: int = 23) -> pd.DataFrame:
    """Multi-scale levels, a weekly shape and a random-walk drift in the level —
    the shape a real distributor's catalogue has."""
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(n_skus):
        level = float(np.exp(rng.uniform(np.log(5), np.log(600))))
        weekly_amp = rng.uniform(0.1, 0.4)
        weekly = 1.0 + weekly_amp * np.sin(2 * np.pi * np.arange(days) / 7.0 + rng.uniform(0, 7))
        drift = np.exp(np.cumsum(rng.normal(0.0, 0.02, days)))
        mean = level * weekly * drift
        y = rng.normal(mean, 0.18 * mean)
        frames.append(pd.DataFrame({"date": _dates(days), "sku": f"R{i:02d}",
                                    "demand": np.clip(y, 0, None).round(2)}))
    return pd.concat(frames, ignore_index=True)


def intermittent_catalogue(n_skus: int = 24, days: int = 450, seed: int = 37) -> pd.DataFrame:
    """Slow movers: a demand occasion on 10-40% of days, a lumpy size when one
    happens (60-90% zero buckets, the class 17b measured at ~50%)."""
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(n_skus):
        p = rng.uniform(0.10, 0.40)
        size_mean = rng.uniform(1.5, 12.0)
        occurs = rng.random(days) < p
        sizes = 1 + rng.negative_binomial(2, 2.0 / (2.0 + size_mean - 1.0), days)
        y = np.where(occurs, sizes, 0).astype(float)
        frames.append(pd.DataFrame({"date": _dates(days), "sku": f"I{i:02d}", "demand": y}))
    return pd.concat(frames, ignore_index=True)


CATALOGUES = {
    "dense": (dense_catalogue, 6),
    "drift": (drift_catalogue, 5),
    "intermittent": (intermittent_catalogue, 6),
}


# ── One training run, through the product path ─────────────────────────────

def _engine_config(max_workers: int) -> dict:
    from backend.sessions.defaults import default_quickstart_configs
    d = default_quickstart_configs()
    f, v, m = d["features_cfg"], d["validation_cfg"], d["models_cfg"]
    return {
        "name": "service-level-measure",
        "data": {"path": "", "date_freq": None},
        "columns": {"target": "demand", "date": "date", "group_keys": ["sku"],
                    "exogenous": [], "inventory": ""},
        "features": {"lags": f["lags"], "rolling": f["rolling"], "diffs": f["diffs"],
                     "calendar": f["calendar"], "ewm_spans": f["ewm_spans"],
                     "fourier_periods": [], "fourier_K": 2, "holiday_country": "CR"},
        "models": {name: {} for name in m["selected_models"]},
        "training": {"train_ratio": v["train_ratio"], "walk_forward": v["walk_forward"],
                     "wfv_splits": v["wfv_splits"], "min_history": v["min_history"],
                     "seasonal_period": v["seasonal_period"], "max_workers": max_workers},
        "forecast": {"horizon": HORIZON},
        "granularity": {"strategy": "native", "target_freq": None},
        "hierarchy": {"levels": [], "reconciliation": "bottom_up"},
        "business": {"service_level": 0.95, "lead_time_days": 15,
                     "holding_cost_pct": 0.20, "stockout_cost_multiplier": 3.0},
    }


def _base_demand_risk(engine, base_pipeline: Path) -> dict:
    """The band the BASE commit's `Pipeline._demand_risk` publishes from this
    run's trained state (same champions, same banks)."""
    mod = sys.modules.get("base_pipeline")
    if mod is None:
        spec = importlib.util.spec_from_file_location("base_pipeline", base_pipeline)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["base_pipeline"] = mod      # its dataclasses look it up
        spec.loader.exec_module(mod)
    base = mod.Pipeline(engine._config)
    base._select_champions(engine._metrics_df,
                           lambda x: None if pd.isna(x) else str(x).strip())
    return base._demand_risk(engine._fitted_models, engine._config.forecast.quantiles)


def train_at_origin(df: pd.DataFrame, origin_date: pd.Timestamp, max_workers: int,
                    base_pipeline: Path | None) -> dict:
    from forecasting_core.engine import ForecastEngine
    from backend.workers.runner import _generate_forecast_series

    config = _engine_config(max_workers)
    hist = df[pd.to_datetime(df["date"]) < origin_date].copy()
    engine = ForecastEngine.from_dict(config)
    engine.load_data(hist)
    routing = engine.get_routing_plan()
    engine.train()
    forecasts = _generate_forecast_series(engine, config)
    slim = {sku: {model: {"forecast": data.get("forecast", [])}
                  for model, data in per_model.items()}
            for sku, per_model in forecasts.items()}
    return {
        "metrics_rows": engine.get_metrics().get("rows") or [],
        "risk": {"after": engine.get_demand_risk(),
                 **({"before": _base_demand_risk(engine, base_pipeline)}
                    if base_pipeline else {})},
        "routing": routing,
        "forecasts": slim,
    }


# ── The decision, through the shipped functions ────────────────────────────

def _lt_distribution(mean: int, std: float) -> list[tuple[int, float]]:
    """Discretised normal lead time, >= 1 bucket; [(L, weight)]."""
    if std <= 0:
        return [(mean, 1.0)]
    lo, hi = max(1, int(math.floor(mean - 4 * std))), int(math.ceil(mean + 4 * std))
    ks = np.arange(lo, hi + 1)
    w = np.exp(-0.5 * ((ks - mean) / std) ** 2)
    w = w / w.sum()
    return [(int(k), float(x)) for k, x in zip(ks, w) if x > 1e-6]


def evaluate(run: dict, which: str, actual: dict[str, np.ndarray], lead_time: int,
             level: float, lt_std: float) -> list[dict]:
    from backend.inventory.service import (
        _avg_daily_forecast, _safety_stock, best_model_by_sku,
    )
    best = best_model_by_sku(run["metrics_rows"])
    risk_all = run["risk"][which]
    out = []
    for sku, model_forecasts in run["forecasts"].items():
        fut = actual.get(sku)
        if fut is None:
            continue
        avg_daily, avg_std = _avg_daily_forecast(model_forecasts, lead_time, best.get(sku))
        sku_risk = risk_all.get(sku)
        if sku_risk and sku_risk.get("model") != best.get(sku):
            sku_risk = None      # the backend drops a band that is not the champion's
        ss = _safety_stock(avg_std, float(lead_time), level, sku_risk,
                           avg_daily=avg_daily, lead_time_std=lt_std)
        stock = avg_daily * lead_time + ss
        covered = sum(w * float(fut[:k].sum() <= stock + 1e-9)
                      for k, w in _lt_distribution(lead_time, lt_std) if k <= fut.size)
        out.append({"covered": covered, "safety": ss,
                    "demand_l": float(fut[:lead_time].sum()),
                    "measured": sku_risk is not None})
    return out


# ── Driver ─────────────────────────────────────────────────────────────────

def _origins(df: pd.DataFrame, n: int) -> list[pd.Timestamp]:
    last = pd.to_datetime(df["date"]).max()
    first_test = last - pd.Timedelta(days=HORIZON - 1)
    return [first_test - pd.Timedelta(days=ORIGIN_STEP * k) for k in range(n)]


def run_catalogue(name: str, cache: Path, fresh: bool, max_workers: int,
                  base_pipeline: Path | None) -> list[tuple[dict, dict]]:
    make, n_origins = CATALOGUES[name]
    df = make()
    df["date"] = pd.to_datetime(df["date"])
    runs = []
    for k, origin in enumerate(_origins(df, n_origins)):
        path = cache / f"{name}_{k}.pkl"
        if path.exists() and not fresh:
            run = pickle.loads(path.read_bytes())
        else:
            t0 = time.time()
            run = train_at_origin(df, origin, max_workers, base_pipeline)
            path.write_bytes(pickle.dumps(run))
            print(f"  trained {name} origin {k} ({origin.date()}) in {time.time() - t0:.0f}s",
                  flush=True)
        fut = df[df["date"] >= origin].sort_values("date")
        actual = {str(s): g["demand"].to_numpy(dtype=float)[:HORIZON]
                  for s, g in fut.groupby("sku")}
        runs.append((run, actual))
    return runs


def report(results: dict[str, list[tuple[dict, dict]]]) -> str:
    sides = [s for s in ("before", "after")
             if all(s in run["risk"] for runs in results.values() for run, _ in runs)]
    head = " | ".join(f"{s} coverage | {s} cushion/L-demand" for s in sides)
    lines = [f"| catalogue | L | LT std | nominal | pairs | {head} |",
             "|---|---|---|---|---|" + "---|" * (2 * len(sides))]
    for name, runs in results.items():
        for L in LEAD_TIMES:
            for lt_std in (0.0, LT_STD[L]):
                for level in LEVELS:
                    cells, n = [], 0
                    for side in sides:
                        rows = [r for run, actual in runs
                                for r in evaluate(run, side, actual, L, level, lt_std)]
                        n = len(rows)
                        cov = 100.0 * np.mean([r["covered"] for r in rows])
                        ratio = (100.0 * np.sum([r["safety"] for r in rows])
                                 / max(1e-9, np.sum([r["demand_l"] for r in rows])))
                        cells += [f"{cov:.1f}%", f"{ratio:.0f}%"]
                    lines.append(f"| {name} | {L} | {lt_std:g} | {level:.0%} | {n} | "
                                 + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--catalogues", nargs="*", default=list(CATALOGUES))
    ap.add_argument("--base-pipeline", type=Path, default=None)
    ap.add_argument("--max-workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--fresh", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.ERROR)
    for noisy in ("cmdstanpy", "prophet", "forecasting_core", "lightgbm"):
        logging.getLogger(noisy).setLevel(logging.ERROR)
    args.cache.mkdir(parents=True, exist_ok=True)
    results = {name: run_catalogue(name, args.cache, args.fresh, args.max_workers,
                                   args.base_pipeline)
               for name in args.catalogues}
    print(report(results))


if __name__ == "__main__":
    main()
