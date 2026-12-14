"""
Pipeline — orchestrates the full forecasting workflow.

Steps:
  validate → load → profile → clean → feature_eng
  → route → train → evaluate → forecast → inventory → register

Each step can be run individually or as a full pipeline.run().

Example:
    pipeline = Pipeline(config)
    results = pipeline.run()
    # results.metrics_df, results.forecast_df, results.inventory_df
"""

from __future__ import annotations

import logging
import zlib
from enum import Enum

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from forecasting_core.aggregation.rollup import aggregate_by_sku, aggregate_by_store
from forecasting_core.evaluation.metrics import CHAMPION_METRIC_ORDER
from forecasting_core.evaluation.champion import select_champions

log = logging.getLogger(__name__)

# norm.ppf(0.9). The engine writes q90 = value + 1.2816 * residual_std (see
# inference/predictor.py), so dividing the q90 spread by this recovers the
# residual sigma exactly — the same constant backend/inventory/service.py
# ::_point_sigma uses, so both layers agree on what "sigma" means.
_Q90_Z = 1.2816


def _primary_group(c) -> "Optional[str]":
    """Return the first group key, or None if group_keys is empty."""
    return c.group_keys[0] if c.group_keys else None


class PipelineStatus(Enum):
    """
    Lifecycle states of a Pipeline.run() execution.

    Broadcast via the on_progress callback as {"pct": int, "message": str, "status": str}.
    """
    IDLE        = "idle"
    LOADING     = "loading"
    VALIDATING  = "validating"
    QUALITY     = "quality"
    ROUTING     = "routing"
    TRAINING    = "training"
    FORECASTING = "forecasting"
    INVENTORY   = "inventory"
    DONE        = "done"
    FAILED      = "failed"


@dataclass
class PipelineResults:
    """All outputs from a full pipeline run."""
    metrics_df:           Optional[pd.DataFrame] = None
    forecast_df:          Optional[pd.DataFrame] = None
    forecast_by_sku_df:   Optional[pd.DataFrame] = None   # rollup: sum by SKU across stores
    forecast_by_store_df: Optional[pd.DataFrame] = None   # rollup: sum by store across SKUs
    inventory_df:         Optional[pd.DataFrame] = None
    quality_df:           Optional[pd.DataFrame] = None
    # {sku: cumulative demand-uncertainty bands} — see Pipeline._demand_risk.
    demand_risk:          dict = field(default_factory=dict)
    # Purchasing outcome the forecast would have produced — see _policy_backtest.
    policy_backtest:      dict = field(default_factory=dict)
    run_id:               str = ""
    config_hash:          str = ""
    metadata:             dict = field(default_factory=dict)
    fitted_models:        dict = field(default_factory=dict)   # {key: ML trainer result}
    stat_forecasts:       dict = field(default_factory=dict)   # {model: {sku: {forecast, residuals}}}


# ---------------------------------------------------------------------------
# Config → flat dict for validators
# ---------------------------------------------------------------------------

def _config_as_validation_dict(cfg) -> dict:
    """Flatten SessionConfig into the dict format expected by validation modules."""
    return {
        "dt":                 cfg.columns.date,
        "target":             cfg.columns.target,
        "group_id":           cfg.columns.group_keys[0] if cfg.columns.group_keys else None,
        "data":               cfg.data.path,
        "models":             cfg.models,
        "train_ratio":        cfg.training.train_ratio,
        "prediction_horizon": cfg.forecast.horizon,
        "min_history":        cfg.training.min_history,
        "seasonal_period":    cfg.training.seasonal_period,
        "wfv_splits":         cfg.training.wfv_splits,
        "features": {
            "lags":    cfg.features.lags,
            "rolling": cfg.features.rolling,
            "diffs":   cfg.features.diffs,
        },
    }


def unknown_demand_rows(df: pd.DataFrame, cfg) -> Optional[pd.DataFrame]:
    """(series keys, date) of the rows whose quantity is empty or unreadable.

    Taken BEFORE those rows are dropped, so calendar completion can tell "the
    file has this day, with no usable quantity" (unknown — never filled) from
    "the file has no row for this day" (a zero). None when there are none.
    """
    c = cfg.columns
    if df is None or c.target not in df.columns or c.date not in df.columns:
        return None
    missing = pd.to_numeric(df[c.target], errors="coerce").isna()
    if not missing.any():
        return None
    cols = [k for k in (c.group_keys or []) if k in df.columns] + [c.date]
    out = df.loc[missing, cols].copy()
    out[c.date] = pd.to_datetime(out[c.date], errors="coerce")
    return out.dropna(subset=[c.date])


def complete_history_calendar(df: pd.DataFrame, cfg,
                              unknown: Optional[pd.DataFrame] = None):
    """Give every series a demand-0 row for each trading day it is missing.

    Returns ``(frame, report)``; a no-op report when the session turned it off.
    Shared by ``Pipeline.run``, ``reforecast.prepare_history`` and the engine's
    routing preview, so the series the user is shown routed is the series that
    trains. See data/calendar_fill.py. `unknown`: see `unknown_demand_rows`.
    """
    from forecasting_core.data.calendar_fill import CalendarFillReport, complete_calendar

    cleaning = getattr(cfg, "cleaning", None)
    if cleaning is not None and not cleaning.complete_calendar:
        return df, CalendarFillReport(skipped_reason="turned_off")
    c = cfg.columns
    # A rescaled target (engine API transforms, never set by the backend) has
    # no "0 units" value to write: 0 after standard scaling is average demand.
    target_spec = (getattr(getattr(cfg, "transforms", None), "columns", {}) or {}).get(c.target) or {}
    if (target_spec.get("scale") or "none") != "none":
        return df, CalendarFillReport(skipped_reason="target_rescaled")
    inventory_col = getattr(c, "inventory", "") or ""
    from forecasting_core.data.censoring import SNAPSHOT_STOCK_COLUMN
    # Snapshot stock is a reading per DAY: a day without one is unknown, not
    # the previous day's stock, so only a stock column from the file is
    # carried onto the added rows.
    carry = inventory_col if inventory_col != SNAPSHOT_STOCK_COLUMN else ""
    group_cols = [k for k in (c.group_keys or []) if k in df.columns]
    return complete_calendar(df, c.date, c.target, group_cols, carry, unknown=unknown)


def carry_promo_price(df: pd.DataFrame, promo_col: str = "", price_col: str = ""):
    """(frame, {column: agg}) to pass to `resample_to_frequency` so the promotion
    flag (any day of the bucket) and the price (mean) survive an aggregation."""
    from forecasting_core.validation.auto_correct import promotion_mask

    carried = {}
    if promo_col and promo_col in df.columns:
        df = df.copy()
        df[promo_col] = promotion_mask(df[promo_col]).astype(int)
        carried[promo_col] = "max"
    if price_col and price_col in df.columns:
        df = df.copy()
        df[price_col] = pd.to_numeric(df[price_col], errors="coerce")
        carried[price_col] = "mean"
    return df, carried


def burst_corrections(censoring_report) -> list:
    """The run notices for forward-buy bursts: what was lowered, what was only
    flagged. Empty when the pass found nothing or the user kept the originals."""
    bursts = getattr(censoring_report, "bursts", None)
    if bursts is None:
        return []
    notes = []
    if bursts.changed_anything:
        notes.append(bursts.to_dict())
    if bursts.n_pending_runs:
        notes.append(bursts.pending_dict())
    return notes


def clean_history(df: pd.DataFrame, cfg):
    """Fill NaN demand, recover stockout-censored demand, THEN clip outliers.

    Returns ``(frame, correction_log, censoring_report)``; the censoring report
    carries the suspected-stockout pass as ``.suspected`` and the forward-buy
    burst pass as ``.bursts``. Shared by
    ``Pipeline.run`` and ``reforecast.prepare_history`` so the two can never
    prepare the history in different orders.

    The order is the point. Clipping used to run first, and on a series selling
    ~10/day a run of stockout zeros sits below ``q1 - 3*IQR``: the clip lifted
    each zero to ~4.5 as an "outlier", and recovery — which never lowers and
    only adds the gap to its estimate — then restored only the remaining ~5.5
    per day. Ten stockout days came back as +55 units instead of +100, and the
    forecast kept half the bias the recovery exists to remove. Recovered first,
    a stockout day is no longer an outlier, and the clip judges what is left on
    the series as it really was. NaN demand is filled before recovery so the
    estimate reads the same numbers the clip would have.

    SKUs with no stock data at all go through the suspected-stockout pass
    instead (see censoring.recover_suspected_stockouts), in the same slot and
    for the same reason: a stockout run lifted after the clip is lifted only
    from wherever the clip left it.

    The clip itself is the engine's default treatment, not a mandate: it is
    skipped when the session says the user chose their own (`cleaning.
    clip_outliers`), and it never touches a row the promotion column flags.
    """
    from forecasting_core.data.censoring import (
        recover_censored_demand, recover_suspected_stockouts,
    )
    from forecasting_core.validation.auto_correct import auto_correct_data

    c = cfg.columns
    val_cfg = _config_as_validation_dict(cfg)
    inventory_col = getattr(c, "inventory", "") or ""
    df, fill_log = auto_correct_data(df, val_cfg, clip_outliers=False)
    df, censoring_report = recover_censored_demand(
        df, date_col=c.date, target_col=c.target,
        group_col=_primary_group(c),
        inventory_col=inventory_col,
    )
    cleaning = getattr(cfg, "cleaning", None)
    # Forward buying / order batching: after the stock-confirmed recovery but
    # BEFORE the suspected-stockout pass. A forward buy's valley can be zeros,
    # and that pass would lift them as an empty shelf (+130-165 units on the
    # reviewer's case) and leave the peak unvouched; here the burst pass takes
    # the valley (it lifts it by what the peak gave, no more). Stock-confirmed
    # stockout days are already lifted and flagged, and are not touched again.
    # Before the clip, so the clip judges what is left.
    if cleaning is None or cleaning.winsorise_bursts:
        from forecasting_core.data.bursts import winsorise_bursts
        df, censoring_report.bursts = winsorise_bursts(
            df, date_col=c.date, target_col=c.target,
            group_col=_primary_group(c),
            promo_col=getattr(c, "promo", "") or "",
            price_col=getattr(c, "price", "") or "",
            apply_pending=bool(cleaning and cleaning.winsorise_trailing_bursts),
        )
    df, suspected_report = recover_suspected_stockouts(
        df, date_col=c.date, target_col=c.target,
        group_col=_primary_group(c),
        inventory_col=inventory_col,
    )
    censoring_report.suspected = suspected_report
    if cleaning is None or cleaning.clip_outliers:
        # No NaN is left, so this pass only clips; its log holds the clip alone.
        df, clip_log = auto_correct_data(
            df, val_cfg, clip_outliers=True,
            protected_col=getattr(c, "promo", "") or "",
        )
        for correction in clip_log.corrections:
            fill_log.add(correction)
    return df, fill_log, censoring_report


class Pipeline:
    """
    Full forecasting pipeline driven by a SessionConfig.

    Args:
        config: A SessionConfig instance with all parameters.

    Usage:
        pipeline = Pipeline(config)
        results = pipeline.run()
    """

    def __init__(self, config, df: Optional[pd.DataFrame] = None,
                 unknown_demand: Optional[pd.DataFrame] = None):
        from forecasting_core.config.config import SessionConfig
        self.config = config if isinstance(config, object) else SessionConfig.from_dict(config)
        self._df = df  # Optional pre-loaded DataFrame; if None, loads from cfg.data.path
        # Rows the caller already dropped for an empty quantity (see
        # unknown_demand_rows): calendar completion must not refill them.
        self._unknown_demand = unknown_demand
        # SKUs where a naive baseline scored better than every real model. Set
        # by _select_champions; carried out in the run metadata rather than left
        # in a log line nobody reads.
        self._outperformed_by_baseline: List[dict] = []
        # SKUs that finished the run with no inventory recommendation. See
        # _inventory: on screen this is indistinguishable from "well stocked".
        self._skipped_no_forecast: List[dict] = []
        # {sku: champion model}, set by _select_champions. _demand_risk needs it
        # so the ONE band it publishes per SKU belongs to the model the purchase
        # is actually computed from.
        self._champion_by_sku: Dict[str, str] = {}
        # The target as it arrived, before auto-correct clipped it; set by
        # run(). None for a caller that never ran the pipeline.
        self._observed_target: Optional[pd.Series] = None
        # {runners: {model: (fn, extra kwargs)}, args, horizon}; set by run().
        self._stat_backtest: Optional[dict] = None

    def _maybe_resample(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Aggregate to a common frequency when the session chose Estrategia B.
        No-op (returns df unchanged) for the default "native" strategy.
        """
        g = self.config.granularity
        if g.strategy != "aggregate" or not g.target_freq:
            return df
        from forecasting_core.data.resampler import resample_to_frequency
        c = self.config.columns
        # NOTE: only the PRIMARY group key is used here. For a multi-key config
        # (e.g. group_keys=["sku", "store"] or, once multi-warehouse lands,
        # ["sku", "bodega"]), this sums demand ACROSS the secondary keys —
        # correct only while every group_keys config in this codebase is
        # single-key. Extend resample_to_frequency to group by all of
        # group_keys before wiring multi-warehouse data through Estrategia B.
        group_col = _primary_group(c)
        # Inventory has to survive the resample or censored-demand recovery
        # silently switches off for every Estrategia B session. `min` is the
        # right aggregation: a week in which stock touched zero on any day is a
        # week in which demand was truncated, and `last` would miss it whenever
        # the shelf was restocked before the week closed.
        inventory_col = getattr(c, "inventory", "") or ""
        extra = {inventory_col: "min"} if inventory_col else {}
        # The promotion flag and the price have to survive too, or the burst
        # pass (and the clip) would read a promotion and the dip after it as
        # an ordinary peak and valley. A bucket is a promotion when any of its
        # days was; its price is the mean of its days.
        df, carried = carry_promo_price(df, getattr(c, "promo", ""), getattr(c, "price", ""))
        extra.update(carried)
        return resample_to_frequency(
            df, c.date, group_col, c.target, g.target_freq,
            extra_cols=extra or None,
        )

    def _unknown_after_resample(self, unknown: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
        """`unknown` dates mapped onto the buckets `_maybe_resample` produces.

        A bucket counts as unknown when at least one of its days was; buckets
        that also hold a known day exist anyway, so this only ever stops a
        bucket made of nothing but empty quantities from being written as 0.
        """
        g = self.config.granularity
        if unknown is None or unknown.empty or g.strategy != "aggregate" or not g.target_freq:
            return unknown
        c = self.config.columns
        keys = [k for k in [_primary_group(c), c.date] if k]
        absent = [k for k in keys if k not in unknown.columns]
        if absent:
            # Nothing to resample them by — and nothing completion could match
            # them to either. Skipped, said, never a KeyError mid-training.
            log.warning(
                "Unknown-quantity days carry no %s; they cannot be mapped onto "
                "the resampled buckets and are not excluded from completion.",
                absent)
            return None
        marked = unknown.copy()
        marked[c.target] = 1.0
        inventory_col = getattr(c, "inventory", "") or ""
        if inventory_col:
            marked[inventory_col] = np.nan
        bucketed = self._maybe_resample(marked)
        keep = [col for col in unknown.columns if col in bucketed.columns]
        return bucketed.loc[bucketed[c.target] > 0, keep]

    def run(self, on_progress: Optional[Callable[[dict], None]] = None) -> PipelineResults:
        """Execute the full pipeline end-to-end — see `_run`.

        Every score in the run is computed with the tenant's own stockout
        multiplier: the scope is opened here, around everything, so no runner
        has to be handed it (see evaluation/metrics.py).
        """
        from forecasting_core.evaluation.metrics import stockout_multiplier_scope
        with stockout_multiplier_scope(self.config.business.stockout_cost_multiplier):
            return self._run(on_progress)

    def _run(self, on_progress: Optional[Callable[[dict], None]] = None) -> PipelineResults:
        """
        Execute the full pipeline end-to-end.

        Parameters
        ----------
        on_progress : callable, optional
            Called at each major step with a dict:
            {"pct": int 0-100, "message": str, "status": PipelineStatus.value}

            Example usage (backend worker):
                def update(evt):
                    redis.publish("session:progress", json.dumps(evt))
                Pipeline(config).run(on_progress=update)
        """

        from forecasting_core.pipelines.progress import (
            ENGINE_STAGES, ProgressTracker, stat_unit_cost,
        )
        tracker = ProgressTracker(ENGINE_STAGES)

        def _stage(stage: str, message: str = "",
                   status: PipelineStatus = PipelineStatus.TRAINING, *,
                   done=None, total=None, finished: bool = False, skipped: bool = False):
            """Report a stage boundary or a unit of work finished inside one.
            ``pct`` is cost-weighted and monotonic (see progress.py); the
            ``stage``/``done``/``total`` keys let a caller with a larger plan
            (the worker) fold the events into its own."""
            evt = {"stage": stage, "message": message, "status": status.value,
                   "done": done, "total": total,
                   "finished": finished, "skipped": skipped}
            tracker.apply(evt)
            evt["pct"] = int(tracker.percent)
            if on_progress:
                try:
                    on_progress(evt)
                except Exception:
                    pass

        """Execute the full pipeline end-to-end."""
        from forecasting_core.data.loader import DataLoader
        from forecasting_core.data.quality import DataQualityChecker
        from forecasting_core.features.engineer import FeatureEngineer
        from forecasting_core.models.factory import ModelFactory
        from forecasting_core.training.trainer import Trainer
        from forecasting_core.training.router import ModelRouter
        from forecasting_core.models.arima import run_arima_core
        from forecasting_core.models.prophet import run_prophet_core
        from forecasting_core.models.ets import run_ets_core
        from forecasting_core.models.croston import run_croston_core
        from forecasting_core.models.intermittent import (
            run_adida_core, run_imapa_core, run_tsb_core,
        )
        from forecasting_core.models.sarimax import run_sarimax_core
        from forecasting_core.models.lstm import run_lstm_core
        from forecasting_core.ensemble.ensemble import WeightedEnsemble
        from forecasting_core.registry.registry import ModelRegistry
        from forecasting_core.validation.pipeline_resilience import PartialResultCollector

        cfg = self.config
        c   = cfg.columns
        t   = cfg.training
        b   = cfg.business
        h   = cfg.forecast.horizon
        val_cfg = _config_as_validation_dict(cfg)

        _stage("pipeline_load", "Loading data", PipelineStatus.LOADING)

        # 1. Load — use injected DataFrame if available, otherwise read from disk
        if self._df is not None:
            log.info("Pipeline: using pre-loaded DataFrame...")
            df = self._df.copy()
        else:
            log.info("Pipeline: loading data from disk...")
            df = DataLoader().load(cfg.data.path, cfg.data.sql_engine,
                                   text_columns=list(c.group_keys or []))

        df[c.date] = pd.to_datetime(df[c.date])
        unknown = [u for u in (self._unknown_demand, unknown_demand_rows(df, cfg))
                   if u is not None and len(u)]
        unknown = pd.concat(unknown, ignore_index=True) if unknown else None
        df = df.dropna(subset=[c.target]).sort_values(
            [_primary_group(c), c.date] if _primary_group(c) else [c.date]
        ).reset_index(drop=True)

        df = self._maybe_resample(df)

        # 1c. Trading days a series has no row for are days it sold nothing.
        # After the resample, so an aggregated session completes the calendar
        # it actually trains on. Days whose quantity was empty are unknown and
        # stay out, whatever dropped them.
        df, calendar_report = complete_history_calendar(
            df, cfg, unknown=self._unknown_after_resample(unknown))

        # Resolve group_cols: use configured group_keys filtered to columns
        # actually present in the DataFrame so that multi-key configs (e.g.
        # ["sku", "store"]) degrade gracefully on single-key datasets.
        group_cols: List[str] = [k for k in c.group_keys if k in df.columns]

        _stage("validate", "Validating data", PipelineStatus.VALIDATING)

        # 2. Validation layers (WARNING mode — never abort, but the findings
        # travel with the results so the UI can show them.)
        log.info("Pipeline: running validation layers...")
        validation_findings = self._run_validation(df, val_cfg)

        # 2b/2c. Auto-correct and censored-demand recovery, in the one order
        # that is coherent — see `clean_history`. The demand as OBSERVED is kept
        # aside first (same index — both steps rewrite values, never rows):
        # clipping is a choice about what the models learn from, but the
        # lead-time cushion has to cover the demand that actually arrives,
        # spikes included. See `_intermittent_demand_risk`.
        self._observed_target = df[c.target].astype(float).copy()
        df, correction_log, censoring_report = clean_history(df, cfg)
        for entry in correction_log.to_list():
            log.info(f"[auto_correct] {entry['action']}: {entry['description']}")
        if censoring_report.changed_anything:
            log.info(
                f"[censoring] recovered {censoring_report.n_recovered} stockout "
                f"buckets (+{censoring_report.units_recovered:.0f} units)"
            )

        _stage("quality", "Checking data quality", PipelineStatus.QUALITY)

        # 3. Data Quality
        log.info("Pipeline: data quality check...")
        rt = cfg.routing.thresholds
        checker = DataQualityChecker(
            dt_col=c.date, target_col=c.target, group_col=c.group_keys[0] if c.group_keys else None,
            min_history=t.min_history, seasonal_period=t.seasonal_period,
            freq=cfg.data.date_freq,
            intermittency_threshold=rt.intermittency,
            cv_volatile=rt.cv_volatile,
            seasonal_strength_threshold=rt.seasonal_strength,
        )
        dq_reports = checker.check(df)
        quality_df = checker.summary(dq_reports)
        df = checker.filter_valid_skus(df, dq_reports)
        n_valid = df[_primary_group(c)].nunique() if _primary_group(c) else 1
        log.info(f"  Valid SKUs: {n_valid}")

        _stage("assign_models", f"Routing models for {n_valid} SKUs", PipelineStatus.ROUTING)

        # 4. Model Routing
        log.info("Pipeline: routing models...")
        router = ModelRouter(cfg.models, enabled=cfg.routing.enabled)
        routing = router.route(dq_reports)
        log.info(router.summary(routing))

        _stage("features", "Engineering features", PipelineStatus.TRAINING)

        # 5. Feature Engineering
        log.info("Pipeline: feature engineering...")
        engineer = FeatureEngineer(
            cfg.features, dt_col=c.date, target=c.target,
            group_cols=group_cols,
        )
        df_ml = engineer.transform(df)
        df_ml, unservable = self._drop_unservable_features(df_ml, df, c)
        if unservable:
            validation_findings.append({
                "error_id": "FEATURE_NOT_AVAILABLE_AT_FORECAST_TIME",
                "severity": "warning",
                "layer": "features",
                "message": (
                    "Dropped column(s) that exist in the history but cannot be "
                    f"known for a future date: {', '.join(unservable)}."
                ),
                "context": {"columns": unservable},
                "suggestions": [],
            })

        # 6. Baselines
        baselines = self._compute_baselines(df, c, t)

        _stage("ml_training", "Training ML models", PipelineStatus.TRAINING)
        
        def sanitize_ml_dataframe(df):
            df = df.copy()

            for col in df.columns:
                if df[col].dtype == "object":
                    # try converting to numeric
                    converted = pd.to_numeric(df[col], errors="coerce")

                    # almost everything converted cleanly -> treat as numeric
                    if converted.notna().mean() > 0.8:
                        df[col] = converted
                    else:
                        # genuinely categorical -> category dtype (only correct with LightGBM)
                        df[col] = df[col].astype("category")

            return df

        # 7. Train ML — derive ML model names from factory (not hardcoded)
        log.info("Pipeline: training ML models...")
        factory = ModelFactory(cfg.models)
        ml_models = factory.build_ml()
        ml_skus: set = set()
        for mn in factory.ml_names():
            ml_skus.update(router.skus_for_model(routing, mn))
        df_ml_f = df_ml[df_ml[_primary_group(c)].astype(str).isin(ml_skus)] if _primary_group(c) and ml_skus else df_ml

        # CRITICAL FIX: sanitize features before ML
        df_ml_f = sanitize_ml_dataframe(df_ml_f)
        trainer = Trainer(
            t.train_ratio, t.walk_forward, t.wfv_splits,
            tuning=t.tuning, tuning_trials=t.tuning_trials,
            max_workers=t.max_workers,
            # Score the model on the problem the product actually solves: a
            # forecast for h buckets out cannot have seen the h buckets before
            # it. See WalkForwardSplitter.
            gap=h,
            # …and grade the final model over the whole h-step forecast, on the
            # same protocol the statistical and global models are graded on, so
            # champion selection compares like with like. See
            # Trainer._horizon_metrics.
            horizon=h,
            features_cfg=cfg.features,
            # Opt-in per model (`"intermittent_objective": "tweedie"`); empty
            # unless the config asks, and then applied only to intermittent /
            # lumpy series. Each result says whether it was applied.
            intermittent_objectives=factory.intermittent_objectives(),
        )
        results_ml = trainer.train(
            df_ml_f, ml_models,
            group_cols=group_cols,
            target=c.target, dt=c.date,
            on_unit=lambda d, n: _stage(
                "ml_training", "Training ML models", done=d, total=n),
        ) if ml_models else {}
        if ml_models:
            _stage("ml_training", "Training ML models", finished=True)
        else:
            _stage("ml_training", skipped=True)

        # 7b. There is no separate p10/p50/p90 pass, and that is deliberate.
        #
        # This step used to fit three extra quantile regressors per ML model per
        # SKU. Measured on the demo catalogue: the point models took 15.7s and
        # the three quantile passes 21.5s — 58% of all ML training time, the
        # single most expensive thing the trainer did.
        #
        # Nothing that decides anything used them. Their metrics were discarded
        # by design, and the layer that turns a band into a purchase quantity
        # refused their band: `backend/inventory/service.py::_point_sigma`
        # prefers `q90` and records why — "xgboost's upper spread is 43%
        # narrower than its own honest q90", because a quantile model fitted on
        # the training set and then run recursively is graded on nothing and
        # tightens on its own residuals. So the product was paying the majority
        # of its training budget for a band drawn on a chart while the money was
        # computed from a different one.
        #
        # One band now, the one the decision already used: the empirical
        # quantiles of the out-of-fold residual bank (`_compute_quantile_bounds`
        # in the predictor), with p10/p50/p90 as aliases of q10/q50/q90 so the
        # chart and the reorder point cannot disagree again.

        # 7c. Global cross-learning model — ONE fit over every series at once.
        # Trained on the full feature frame (not `df_ml_f`, which is narrowed to
        # the SKUs routed to the per-SKU ML models): a global model's whole
        # value is the series the routing table would have excluded.
        if not factory.global_names():
            _stage("global_model", skipped=True)
        if factory.global_names():
            _stage("global_model", "Training the global cross-learning model",
                   PipelineStatus.TRAINING)
            log.info("Pipeline: training global model over all series...")
            try:
                from forecasting_core.training.global_trainer import GlobalTrainer

                # Built with the warm-up rows KEPT. A series shorter than the
                # widest configured lag loses every row to the standard warm-up
                # drop — a 24-bucket SKU against a lag_28 config produces an
                # empty frame — so it never reaches the model that exists to
                # serve it. Measured on a real run: the one newly-launched SKU
                # in a 13-series catalogue was excluded as "no_forecast" while
                # the global model trained happily on the other twelve, which is
                # the exact opposite of the point. LightGBM splits on missing
                # values natively, so the warm-up NaNs cost nothing.
                df_ml_global = engineer.transform(df, drop_warmup=False)
                global_skus = set(router.skus_for_model(routing, "global_lgbm"))
                df_global = (
                    df_ml_global[df_ml_global[_primary_group(c)].astype(str).isin(global_skus)]
                    if _primary_group(c) and global_skus else df_ml_global
                )
                global_results = GlobalTrainer(
                    horizon=h,
                    train_ratio=t.train_ratio,
                    walk_forward=t.walk_forward,
                    wfv_splits=t.wfv_splits,
                    max_workers=t.max_workers,
                    params=cfg.models.get("global_lgbm") or {},
                ).train(
                    sanitize_ml_dataframe(df_global),
                    group_cols=group_cols, target=c.target, dt=c.date,
                )
                log.info(f"Pipeline: global model produced {len(global_results)} series")
                results_ml.update(global_results)
            except Exception as e:
                # A global-model failure must not take the whole run down: every
                # per-SKU model has already trained and is still usable.
                log.warning(f"Pipeline: global model failed: {e}", exc_info=True)

        _stage("global_model", finished=True)
        _stage("stat_training", "Training statistical models", PipelineStatus.TRAINING)

        # 8. Statistical models — tracked via PartialResultCollector
        results_stat: dict = {}
        collector = PartialResultCollector(fail_fast_threshold=1.0)

        stat_runners = [
            ("arima",   run_arima_core),
            ("prophet", run_prophet_core),
            ("ets",     run_ets_core),
            ("croston", run_croston_core),
            # Run only when declared: skus_for_model() is empty for a model the
            # user did not select, and the router never adds one.
            ("tsb",     run_tsb_core),
            ("adida",   run_adida_core),
            ("imapa",   run_imapa_core),
            ("lstm",    run_lstm_core),
        ]
        # One SKU fitted by Prophet or an LSTM costs far more than one fitted by
        # Croston, so the stage's units are cost-weighted rather than counted.
        sarimax_planned = ("sarimax" in cfg.models
                           and router.skus_for_model(routing, "sarimax"))
        stat_total = sum(
            stat_unit_cost(n) * len(router.skus_for_model(routing, n))
            for n, _ in stat_runners
        ) + (stat_unit_cost("sarimax") * len(router.skus_for_model(routing, "sarimax"))
             if sarimax_planned else 0.0)
        stat_done = [0.0]

        def _stat_unit_cb(model_name: str):
            cost = stat_unit_cost(model_name)

            def _tick():
                stat_done[0] += cost
                _stage("stat_training", f"Training {model_name} models",
                       done=stat_done[0], total=stat_total)
            return _tick

        if stat_total <= 0:
            _stage("stat_training", skipped=True)

        # Kept for `_statistical_demand_risk`, which refits a statistical
        # CHAMPION at a few rolling origins with the same runner and the same
        # arguments it was trained with here.
        self._stat_backtest = {
            "runners": {
                name: (fn, ({"holiday_country": getattr(cfg.features, "holiday_country", "") or ""}
                            if name == "prophet" else {}))
                for name, fn in stat_runners
            },
            "args": (c.date, c.target, _primary_group(c), t.train_ratio,
                     t.min_history, t.seasonal_period),
            "horizon": h,
        }

        for model_name, run_fn in stat_runners:
            skus = router.skus_for_model(routing, model_name)
            if not skus:
                continue
            sub = df[df[_primary_group(c)].astype(str).isin(skus)] if _primary_group(c) else df
            log.info(f"Pipeline: running {model_name} on {len(skus)} SKUs...")
            # Prophet is the one runner that takes the holiday calendar. The ML
            # path has had it all along; giving it to Prophet too means both
            # families see the same holidays for the same tenant.
            extra = ({"holiday_country": getattr(cfg.features, "holiday_country", "") or ""}
                     if model_name == "prophet" else {})
            try:
                result = run_fn(
                    sub, c.date, c.target, _primary_group(c),
                    t.train_ratio, t.min_history, t.seasonal_period,
                    horizon=h, on_unit=_stat_unit_cb(model_name), **extra,
                )
                results_stat[model_name] = result
                for sku in skus:
                    if str(sku) in result:
                        r = result[str(sku)]
                        collector.record_success(str(sku), model_name,
                                                 r if isinstance(r, dict) else {"mae": r})
                    else:
                        collector.record_failure(str(sku), model_name,
                                                 RuntimeError("skipped by model"))
            except Exception as e:
                log.warning(f"Pipeline: {model_name} failed entirely: {e}")
                for sku in skus:
                    collector.record_failure(str(sku), model_name, e)

        # SARIMAX — only when exogenous columns are configured
        sarimax_skus = router.skus_for_model(routing, "sarimax")
        if sarimax_skus and "sarimax" in cfg.models:
            sub = df[df[_primary_group(c)].astype(str).isin(sarimax_skus)] if _primary_group(c) else df
            exog_cols = [col for col in c.exogenous if col in df.columns]
            sarimax_hp = cfg.models.get("sarimax", {})
            log.info(f"Pipeline: running sarimax on {len(sarimax_skus)} SKUs "
                     f"(exog={exog_cols})...")
            try:
                results_stat["sarimax"] = run_sarimax_core(
                    sub, c.date, c.target, _primary_group(c),
                    t.train_ratio, t.min_history, t.seasonal_period,
                    exog_cols=exog_cols,
                    order=sarimax_hp.get("order", (1, 1, 1)),
                    seasonal_order=sarimax_hp.get("seasonal_order", None),
                    horizon=h, on_unit=_stat_unit_cb("sarimax"),
                )
            except Exception as e:
                log.warning(f"Pipeline: sarimax failed entirely: {e}")

        stat_summary = collector.summary()
        log.info(
            f"Pipeline: stat models — {stat_summary['succeeded']} SKU-model pairs succeeded, "
            f"{stat_summary['failed']} failed"
        )
        if stat_summary["failed_skus"]:
            log.warning(f"  Failed SKUs: {stat_summary['failed_skus'][:10]}")

        _stage("stat_training", finished=True)
        _stage("ensemble", "Building ensemble", PipelineStatus.TRAINING)

        # 9. Flatten evaluation metrics
        metrics_df = self._flatten(results_ml, results_stat, baselines)

        # 10. Ensemble — fitted AFTER the metrics table, from the metrics table.
        # It used to be fitted before it, from `results_ml` alone and on the
        # 1-step `mae`: the statistical models were handed a weight of zero
        # while still being fed into the average, and the weighting metric was
        # one no other layer in the product uses.
        ensemble = WeightedEnsemble()
        ensemble_scores = self._ensemble_scores(metrics_df)
        if ensemble_scores:
            ensemble.fit(ensemble_scores)

        _stage("ensemble", finished=True)
        _stage("future_forecast", "Generating forecasts", PipelineStatus.FORECASTING)

        # 11. Generate future forecasts via inference module (+ ensemble row per SKU)
        forecast_df = self._generate_forecast_df(results_ml, results_stat, df, ensemble=ensemble)

        _stage("future_forecast", finished=True)
        _stage("inventory", "Computing inventory recommendations", PipelineStatus.INVENTORY)

        # 12. Inventory recommendations — use real forecast arrays, not historical mean
        inventory_df = self._inventory(df, c, b, h, forecast_df=forecast_df, metrics_df=metrics_df)

        _stage("inventory", finished=True)
        _stage("registry", "Logging the run", PipelineStatus.INVENTORY)
        # 12b. Two outcomes of step 12 that the user has to be told about. They
        # are emitted as ordinary validation findings so they travel the channel
        # that already exists and already has a panel — inventing a second
        # reporting path for them would just be a second thing to forget.
        validation_findings.extend(self._inventory_findings())

        # 13. Registry
        registry = ModelRegistry(path=cfg.data.registry_path)
        run_id = registry.log_run(
            session_name=cfg.name,
            config_hash=cfg.hash,
            results={k: {m: v for m, v in r.items() if isinstance(v, (int, float))}
                     for k, r in results_ml.items()},
            metadata={"n_skus": df[_primary_group(c)].nunique() if _primary_group(c) else 1, "n_rows": len(df)},
        )
        log.info(f"Pipeline: run logged → {run_id}")
        _stage("registry", finished=True)
        if on_progress:
            try:
                on_progress({"stage": "done", "message": f"Done — run {run_id}",
                             "status": PipelineStatus.DONE.value, "pct": 100,
                             "done": None, "total": None,
                             "finished": True, "skipped": False})
            except Exception:
                pass

        results = PipelineResults(
            metrics_df=metrics_df,
            forecast_df=forecast_df,
            inventory_df=inventory_df,
            quality_df=quality_df,
            demand_risk=self._demand_risk(
                results_ml, cfg.forecast.quantiles, df=df, forecast_df=forecast_df,
            ),
            policy_backtest=self._policy_backtest(results_ml, b),
            run_id=run_id,
            config_hash=cfg.hash,
            metadata={
                "n_skus": df[_primary_group(c)].nunique() if _primary_group(c) else 1,
                # Carried out of the pipeline so the caller can surface them;
                # see _run_validation for why logging alone was not enough.
                "validation_findings": validation_findings,
                # The censoring report travels with the corrections so the user
                # is told which observations are estimates rather than
                # measurements. Silently rewriting someone's sales figures and
                # only logging it would be the worst version of this feature.
                "corrections": correction_log.to_list() + (
                    [calendar_report.to_dict()]
                    if calendar_report.changed_anything else []
                ) + (
                    [censoring_report.to_dict()]
                    if censoring_report.changed_anything else []
                ) + (
                    [censoring_report.suspected.to_dict()]
                    if censoring_report.suspected is not None
                    and censoring_report.suspected.changed_anything else []
                ) + (
                    # Zero runs too long to lift: said, never altered.
                    [censoring_report.suspected.long_runs_dict()]
                    if censoring_report.suspected is not None
                    and censoring_report.suspected.long_run_days else []
                ) + burst_corrections(censoring_report),
                "censoring": censoring_report.to_dict(),
                # SKUs no trained model could beat a naive forecast on. Worth
                # telling a distributor about: it is the honest signal that the
                # history for that product carries no pattern worth modelling.
                "outperformed_by_baseline": list(self._outperformed_by_baseline),
                "skipped_no_forecast": list(self._skipped_no_forecast),
            },
            fitted_models=results_ml,
            stat_forecasts=results_stat,
        )

        if forecast_df is not None and "store" in forecast_df.columns:
            results.forecast_by_sku_df   = aggregate_by_sku(forecast_df)
            results.forecast_by_store_df = aggregate_by_store(forecast_df)

        return results

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _run_validation(self, df: pd.DataFrame, val_cfg: dict) -> list[dict]:
        """Run validation layers 2-4 in WARNING mode; never abort.

        Returns the findings as plain dicts so the caller can SHOW them. They
        used to be written to the server log only, which meant the user never
        learned that their upload had duplicate rows, an unsorted date column,
        or — worst of all — target leakage, the very thing that produces a
        model with impossibly good accuracy and a nonsense forecast.
        """
        from forecasting_core.validation import (
            validate_semantic, validate_data, detect_leakage,
            check_model_compatibility, ValidationMode,
        )
        mode = ValidationMode.WARNING
        findings: list[dict] = []

        def collect(layer: str, result) -> None:
            for severity, items in (("error", result.errors), ("warning", result.warnings)):
                for item in items:
                    log.warning(f"[{layer}] {item}")
                    # Validation objects expose to_dict(); anything else is
                    # stringified rather than dropped.
                    payload = item.to_dict() if hasattr(item, "to_dict") else {"message": str(item)}
                    findings.append({**payload, "layer": layer, "severity": severity})

        collect("semantic", validate_semantic(val_cfg, df, mode))
        collect("data", validate_data(df, val_cfg, mode))
        collect("leakage", detect_leakage(df, val_cfg, mode=mode))
        collect("compatibility", check_model_compatibility(df, val_cfg, mode))
        return findings

    # ------------------------------------------------------------------
    # Forecast generation
    # ------------------------------------------------------------------

    def _generate_forecast_df(
        self,
        results_ml: dict,
        results_stat: dict,
        df: pd.DataFrame,
        ensemble=None,
    ) -> Optional[pd.DataFrame]:
        """
        Delegate forecast generation to the inference module.

        Produces one row per (sku, model, step) plus an "ensemble" row per SKU
        when a fitted WeightedEnsemble is provided and multiple models competed.
        Each row carries quantile columns (q10, q50, q90, …) derived from
        config.forecast.quantiles, plus backward-compat lower/upper columns.
        """
        from forecasting_core.inference.predictor import predict_all_skus

        fc_dict = predict_all_skus(
            fitted_models=results_ml,
            stat_forecasts=results_stat,
            raw_df=df,
            config=self.config,
        )

        if not fc_dict:
            return None

        # Build sku→store lookup from ML training results.
        # Trainer already stores "store" in each result dict (set to "Tienda única"
        # for single-group datasets, or the actual store value for multi-key datasets).
        sku_to_store: Dict[str, Optional[str]] = {}
        for res in results_ml.values():
            sku_key = str(res.get("sku", ""))
            store_val = res.get("store")
            if sku_key and store_val is not None:
                sku_to_store[sku_key] = str(store_val)

        # Detect quantile column names from the first available point
        q_keys: List[str] = []
        for model_dict in fc_dict.values():
            for pts in model_dict.values():
                if pts:
                    q_keys = sorted(
                        [k for k in pts[0] if k.startswith("q") and k[1:].isdigit()],
                        key=lambda k: int(k[1:]),
                    )
                    break
            if q_keys:
                break

        rows = []
        for sku, model_dict in fc_dict.items():
            store = sku_to_store.get(sku)
            for model_name, pts in model_dict.items():
                for i, pt in enumerate(pts):
                    row = {
                        "sku":      sku,
                        "store":    store,
                        "model":    model_name,
                        "date":     pd.Timestamp(pt["date"]),
                        "forecast": pt["value"],
                        "lower":    pt.get("lower"),
                        "upper":    pt.get("upper"),
                        "p10":      pt.get("p10"),
                        "p50":      pt.get("p50"),
                        "p90":      pt.get("p90"),
                        "step":     i + 1,
                    }
                    for q_key in q_keys:
                        row[q_key] = pt.get(q_key)
                    rows.append(row)

        # Ensemble rows — weighted combination of per-model forecasts
        if ensemble is not None and getattr(ensemble, "_weights", {}):
            for sku, model_dict in fc_dict.items():
                if len(model_dict) < 2:
                    continue  # ensemble only meaningful with multiple models
                store = sku_to_store.get(sku)
                ref_pts = next(iter(model_dict.values()))
                n_steps = min(len(pts) for pts in model_dict.values())

                # Value arrays per model (shape: n_steps each)
                val_arrays = {
                    mn: np.array([pts[i]["value"] for i in range(n_steps)])
                    for mn, pts in model_dict.items()
                }
                try:
                    ens_values = ensemble.predict(sku, val_arrays)
                except Exception as e:
                    log.warning(f"Ensemble predict failed for {sku}: {e}")
                    continue

                # Quantile arrays per model per q_key
                ens_q: Dict[str, np.ndarray] = {}
                for q_key in q_keys:
                    q_arrays = {
                        mn: np.array([pts[i].get(q_key, pts[i]["value"]) for i in range(n_steps)])
                        for mn, pts in model_dict.items()
                    }
                    try:
                        ens_q[q_key] = ensemble.predict(sku, q_arrays)
                    except Exception:
                        pass

                for i in range(n_steps):
                    val = round(max(0.0, float(ens_values[i])), 4)
                    row = {
                        "sku":      sku,
                        "store":    store,
                        "model":    "ensemble",
                        "date":     pd.Timestamp(ref_pts[i]["date"]),
                        "forecast": val,
                        "step":     i + 1,
                    }
                    for q_key in q_keys:
                        if q_key in ens_q:
                            row[q_key] = round(max(0.0, float(ens_q[q_key][i])), 4)
                        else:
                            row[q_key] = None
                    row["lower"] = row.get(q_keys[0]) if q_keys else None
                    row["upper"] = row.get(q_keys[-1]) if q_keys else None
                    rows.append(row)

        return pd.DataFrame(rows) if rows else None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    # Defined in evaluation/metrics.py because the backend's inventory layer
    # walks the SAME list to answer the same question, and the two drifting
    # apart means the engine plans from one model while the purchase order
    # comes from another. See CHAMPION_METRIC_ORDER for the measurement.
    CHAMPION_METRICS = CHAMPION_METRIC_ORDER

    @staticmethod
    def _ensemble_scores(metrics_df) -> Dict[str, Dict[str, float]]:
        """
        {sku: {model: error}} for the ensemble weights, on the champion metric.

        Same column and same exclusion as `_select_champions`: baselines are a
        floor to beat, not members of an average, and a naive forecast dragging
        on the ensemble would be the same defect as crowning one.
        """
        if metrics_df is None or metrics_df.empty or "sku" not in metrics_df.columns:
            return {}
        metric = next((m for m in Pipeline.CHAMPION_METRICS if m in metrics_df.columns), None)
        if metric is None:
            return {}
        rows = metrics_df[metrics_df["type"] != "baseline"] if "type" in metrics_df.columns else metrics_df
        rows = rows.dropna(subset=[metric, "model"])
        scores: Dict[str, Dict[str, float]] = {}
        for sku_val, model, value in zip(rows["sku"], rows["model"], rows[metric]):
            scores.setdefault(str(sku_val), {})[str(model)] = float(value)
        return scores

    def _select_champions(self, metrics_df, norm_sku) -> Dict[str, str]:
        """
        Pick the model that will drive each SKU's purchase recommendation.

        This used to be `mae.idxmin()`. MAE is symmetric: it scores a forecast
        that is 10 units low exactly as well as one that is 10 units high, so it
        crowned models that split the difference on a business where the two
        mistakes cost different amounts. Ordering by the asymmetric cost picks
        the model that is wrong in the cheaper direction.

        Ranking is by `cost_horizon`: the same asymmetric cost, but measured
        over the whole h-step forecast for EVERY family. The per-SKU ML models
        used to be ranked on a 1-step score — their validation rows carry their
        own true lag features, so each one was a fresh one-step problem — while
        the statistical models forecast their entire test window from the end of
        train and the global model runs a rolling-origin backtest. Mixing those
        in one column was comparing an easy question with a hard one, and it
        handed the ML models a systematic advantage on every SKU. They are now
        all asked the same question (see Trainer._horizon_metrics).

        A second, quieter version of the same bug was in the LENGTH of the
        statistical models' window, not just its origin, and it survived the
        fix above (docs/stability.md #17(d)). `models/ets.py`, `arima.py`,
        `prophet.py`, `croston.py`, `sarimax.py` and `lstm.py` each forecast
        their WHOLE held-out tail — `len(test)` steps — and this method used to
        take that whole-tail `cost` and put it straight into `cost_horizon`
        unchanged. On a 450-row daily series at `train_ratio=0.8` that tail is
        ~90 buckets against the ML models' 30: a strictly harder question, so
        the statistical families were handicapped by construction and lost the
        champion race for a reason that had nothing to do with being worse.
        Each statistical runner now computes its OWN `cost_horizon`, windowed
        to `min(horizon, len(test))`, before its result ever reaches this
        table — the length gap is closed at the source, not patched here. Their
        other metrics (`mae`, `rmse`, `wape`, `bias`, `mape`, `smape`, `cost`)
        deliberately still cover the WHOLE held-out tail: "how wrong is this
        model over everything it was asked to forecast" is a real question and
        nothing else in the product reads those columns as if they were
        windowed — only `cost_horizon` is the comparable one.

        What is still not identical, and is worth stating plainly rather than
        burying:

        * The h-step forecasts are produced at different origins. The ML and
          statistical models are scored from the single final train cutoff; the
          global model averages several rolling origins, so its number rests on
          more evidence and is less at the mercy of one unusual window.
        * A series with less held-out data than the horizon is scored over
          fewer steps than a longer one. The shortfall is visible — in
          `horizon_metrics["by_horizon"]` (and the flattened `horizon_steps`
          column) for the ML/global rows, in each statistical runner's own
          `horizon_steps` for the rest — not hidden, but two SKUs' figures can
          still cover different numbers of steps.
        * `cost` and `cost_horizon` are scored with the tenant's configured
          stockout multiplier: `run` opens `stockout_multiplier_scope` for the
          whole run and every runner's `evaluate_all` reads it — including
          the per-SKU Trainer's worker threads, which run in a copy of the
          caller's context, and the hyperparameter tuner.
        """
        champions: Dict[str, str] = {}
        self._outperformed_by_baseline = []
        self._champion_by_sku = {}
        if metrics_df is None or metrics_df.empty or "sku" not in metrics_df.columns:
            return champions

        metric = next((m for m in self.CHAMPION_METRICS if m in metrics_df.columns), None)
        if metric is None:
            return champions

        has_type = "type" in metrics_df.columns

        # Candidate scores per SKU, baselines already out of the race (see the
        # note below). The choice itself is the noise-aware rule shared with the
        # benchmark runner: among models within a tolerance of a SKU's best
        # cost, prefer the one with the best record across all SKUs, because a
        # tiny lead on one validation window is mostly luck. It only ever picks
        # among models that have a score for that SKU.
        scores: Dict = {}
        for sku_val, grp in metrics_df.groupby("sku"):
            valid = grp.dropna(subset=[metric])
            cands = valid[valid["type"] != "baseline"] if has_type else valid
            if cands.empty:
                continue
            per_model: Dict[str, float] = {}
            for model, value in zip(cands["model"], cands[metric]):
                value = float(value)
                if model not in per_model or value < per_model[model]:
                    per_model[model] = value
            scores[sku_val] = per_model
        chosen = select_champions(scores)

        for sku_val, grp in metrics_df.groupby("sku"):
            valid = grp.dropna(subset=[metric])
            if valid.empty:
                continue

            # Baselines are scored so the real models have something to beat;
            # they are not candidates. Buying from a naive forecast because it
            # happened to win a fold is a defect, not a fallback — the same rule
            # `backend/inventory/service.py::best_model_by_sku` already applies,
            # and the two layers disagreeing was itself the bug: a baseline
            # crowned here produced no forecast rows downstream, so `_inventory`
            # dropped the SKU with no recommendation and no trace.
            #
            # The information is not discarded, only kept out of the race: a SKU
            # no real model can beat a naive forecast on is something the
            # business should hear about, and it is recorded for the caller.
            candidates = valid[valid["type"] != "baseline"] if has_type else valid
            if candidates.empty:
                continue

            champion = chosen.get(sku_val)
            if champion is None:
                champion = candidates.loc[candidates[metric].idxmin(), "model"]
            champions[norm_sku(sku_val)] = champion
            # Kept for `_demand_risk`: only the champion's band may survive
            # into the payload, because the champion is the model the purchase
            # is computed from. See that method.
            self._champion_by_sku[str(sku_val)] = str(champion)

            if has_type:
                baselines = valid[valid["type"] == "baseline"]
                if not baselines.empty:
                    best_baseline = baselines[metric].min()
                    if best_baseline < candidates[metric].min():
                        self._outperformed_by_baseline.append({
                            "sku": norm_sku(sku_val),
                            "model": champion,
                            "baseline": baselines.loc[baselines[metric].idxmin(), "model"],
                        })

        if self._outperformed_by_baseline:
            log.warning(
                "%d SKU(s) had no model beat a naive baseline on %s — e.g. %s",
                len(self._outperformed_by_baseline), metric,
                [e["sku"] for e in self._outperformed_by_baseline[:5]],
            )
        return champions

    @staticmethod
    def _drop_unservable_features(df_ml, raw_df, c) -> tuple:
        """
        Remove features the inference path cannot reproduce for a future date.

        A model may only use inputs that exist on both sides of the forecast
        boundary. The engineered features qualify — calendar, Fourier, lags and
        rolling statistics are all computed for future dates by the predictor.
        Columns that merely came along with the upload do not: `inventory`,
        `price`, `cost`, the censoring flag. `recursive_ml_predict` builds each
        future row from the feature NAMES and fills anything it cannot compute
        with `row.get(f, 0.0)`, so every one of them is a real number during
        fitting and a hard zero at serve time.

        Measured before removing them: on a series whose demand is genuinely
        truncated by stock, `inventory` came back with the highest feature
        importance of all — above the lag — while shifting the served forecast
        by only ~2%, because a tree cannot extrapolate below its lowest split
        and the zero simply lands in an average leaf. So the forecast damage is
        mild. The reporting damage is not: that column tops the SHAP list the
        product shows the user as the explanation for a number it never
        influenced.

        Returns (frame, dropped_column_names).
        """
        reserved = {c.date, c.target, *(c.group_keys or [])}
        generated = [col for col in df_ml.columns if col not in raw_df.columns]
        passthrough = [
            col for col in df_ml.columns
            if col in raw_df.columns
            and col not in reserved
            and col not in generated
            and pd.api.types.is_numeric_dtype(df_ml[col])
        ]
        if not passthrough:
            return df_ml, []

        log.warning(
            "Dropping %d feature column(s) the forecast cannot supply for a "
            "future date: %s. They are constant-filled at inference, so keeping "
            "them only adds a feature the model leans on and the forecast never "
            "receives.",
            len(passthrough), passthrough,
        )

        # Everything above is dropped. Only some of it is worth TELLING the user
        # about, and getting that wrong is its own defect: the first version of
        # this warning fired on every single session and named `inventory`,
        # `lead_time`, `promo` and `discount` — columns the canonical schema
        # broadcasts as constants into files that never contained them. "We
        # dropped your inventory column" is a confusing thing to read when you
        # never uploaded one.
        #
        # A column is worth naming only if it actually varies (a broadcast
        # default does not) and is not the target under another name (the
        # canonical alias, which the Trainer's leakage guard would have removed
        # anyway).
        #
        # The alias is skipped by NAME as well as by value, because the two stop
        # matching. `apply_canonical_defaults` copies the mapped column into
        # `demand` before the backend collapses same-day rows, and the collapse
        # aggregates the target only — so a file with two rows for one day left
        # `demand` holding one of them and the target holding their sum. On
        # measured data that produced the user-visible warning "Dropped
        # column(s) ... : demand", naming a column nobody uploaded, about a
        # divergence the pipeline created itself.
        target_alias = "demand" if c.target != "demand" else None
        target_values = df_ml[c.target] if c.target in df_ml.columns else None
        reportable = []
        for col in passthrough:
            series = df_ml[col]
            if col == target_alias:
                continue
            if series.nunique(dropna=True) <= 1:
                continue
            if target_values is not None and series.astype(float).equals(
                    target_values.astype(float)):
                continue
            reportable.append(col)

        return df_ml.drop(columns=passthrough), reportable

    def _inventory_findings(self) -> List[dict]:
        """
        Turn the two silent outcomes of inventory generation into findings.

        `NO_MODEL_BEAT_BASELINE` — every model trained for this SKU scored worse
        than simply repeating the last value. That is not a crash and the SKU
        still gets a recommendation, but it says the history carries no pattern
        worth modelling, and a distributor deciding how much to trust a number
        deserves to know which numbers those are.

        `SKU_WITHOUT_RECOMMENDATION` — the SKU finished the run with nothing.
        This is the one that must never be quiet: on the semáforo, a product
        with no recommendation looks exactly like a product that is well
        stocked, so the failure mode is the user not buying something they
        needed to buy.
        """
        findings: List[dict] = []
        for entry in self._outperformed_by_baseline:
            findings.append({
                "error_id": "NO_MODEL_BEAT_BASELINE",
                "severity": "warning",
                "layer": "inventory",
                "message": (
                    f"No trained model beat the {entry['baseline']} baseline for "
                    f"SKU {entry['sku']}; planning uses {entry['model']}."
                ),
                "context": entry,
                "suggestions": [],
            })
        for entry in self._skipped_no_forecast:
            findings.append({
                "error_id": "SKU_WITHOUT_RECOMMENDATION",
                "severity": "error",
                "layer": "inventory",
                "message": (
                    f"SKU {entry['sku']} got no purchase recommendation: its "
                    f"selected model ({entry['model']}) produced no forecast."
                ),
                "context": entry,
                "suggestions": [],
            })
        return findings

    def _policy_backtest(self, results_ml: dict, business) -> dict:
        """
        Replay the purchasing decision the forecast would have driven.

        This is the number a distributor can actually check against their own
        experience: how much of demand was served, how many stockouts, how much
        stock sat in the warehouse. Accuracy metrics cannot express it — a
        forecast biased 25% high and one biased 25% low post the same WAPE and
        produce opposite businesses.

        Scoped to the series whose model ran a rolling-origin backtest, because
        those are the only ones for which a past forecast and the actuals that
        followed it both exist. Series without one are absent from the result
        rather than guessed at, and `n_series` in the payload says how many were
        covered so the headline can never be read as catalogue-wide when it is
        not.
        """
        from forecasting_core.business.policy_backtest import (
            PolicyComparison, aggregate, backtest_policy,
        )

        lead_time = max(1, int(getattr(business, "lead_time_days", 7) or 7))
        service_level = float(getattr(business, "service_level", 0.95) or 0.95)

        comparisons: List[PolicyComparison] = []
        per_sku: Dict[str, dict] = {}

        for entry in results_ml.values():
            records = entry.get("backtest_records") or []
            if not records:
                continue
            # Origins are appended fold by fold; the last is the most recent and
            # the most representative of what the model would do now.
            record = records[-1]
            actual = np.asarray(record.get("actual", []), dtype=float)
            predicted = np.asarray(record.get("pred", []), dtype=float)
            if actual.size < 2 or predicted.size < 2:
                continue

            history = np.concatenate([r["actual"] for r in records[:-1]]) \
                if len(records) > 1 else actual[:1]
            # The cushion the policy would really have used, from the same
            # measured bands the reorder point uses in production.
            forecaster = entry.get("direct_forecaster")
            safety = 0.0
            if forecaster is not None:
                from forecasting_core.evaluation.conformal import horizon_bands
                bands = horizon_bands(
                    forecaster.cumulative_residuals_by_horizon, [service_level],
                )
                key = min(len(actual), max(bands) if bands else 1)
                band = bands.get(key, {})
                if band:
                    safety = max(0.0, float(list(band.values())[0])
                                 * float(forecaster.profile.scale))

            try:
                comparison = backtest_policy(
                    demand=actual, forecast=predicted, history=history,
                    lead_time=min(lead_time, max(1, len(actual) - 1)),
                    safety_stock=safety, model_name=str(entry.get("model", "")),
                )
            except Exception as exc:
                log.warning(f"Policy backtest failed for {entry.get('sku')}: {exc}")
                continue

            comparisons.append(comparison)
            per_sku[str(entry.get("sku"))] = comparison.to_dict()

        if not comparisons:
            return {}
        return {"summary": aggregate(comparisons), "by_sku": per_sku}

    def _demand_risk(self, results_ml: dict, quantiles, df=None, forecast_df=None) -> dict:
        """
        Per-SKU uncertainty of CUMULATIVE demand, which is what a reorder point
        is actually exposed to.

        A safety stock covers the demand that accumulates while the order is in
        transit, so the quantity to bound is the SUM over the lead time, not any
        single bucket. The textbook `z * sigma_daily * sqrt(L)` is one way to
        approximate that sum's quantile, and it assumes the per-bucket errors
        are normal and independent. They are neither — a forecast that is high
        today is usually high tomorrow — so `sqrt(L)` understates the risk on
        exactly the SKUs with the most persistent bias.

        The rolling-origin backtest measured the cumulative error directly, so
        the honest number is available and gets published here as an offset in
        UNITS, per lead time L and per quantile:

            demand over L buckets at quantile q
                = sum(point forecast over L) + offsets[L][q]

        Two sources can supply this, and both produce the same shape so the
        consumer (`backend/inventory/service.py::_measured_safety_stock`)
        needs no new vocabulary to read either:

          * the global model's own rolling-origin backtest
            (`GlobalDirectForecaster.cumulative_residuals_by_horizon`);
          * the per-SKU `Trainer`'s pooled bank — built from the SAME
            walk-forward folds every per-SKU champion is already scored on
            (see `Trainer._bank_fold_cumulative_residuals`), pooled across the
            whole catalogue in scaled units, the same way GlobalTrainer pools
            across every series it fits.

        A SKU whose champion has neither — no folds ran, or the run's pooled
        bank could not fund `MIN_RESIDUALS_PER_HORIZON` at any horizon — is
        absent from the result and the consumer keeps its classical formula
        rather than being handed a quantile estimated from a handful of
        points.

        Calibrated (stability.md 17, 2026-11-09). Two changes made the printed
        service level the one delivered:

          * the bank's quantile is the split-conformal order statistic, not an
            interpolation inside the sample (`horizon_bands(finite_sample=
            True)`) — the rank whose coverage of the NEXT lead time is at least
            the level asked for;
          * an INTERMITTENT series is not read from the pooled bank at all.
            Its cushion is the empirical quantile of its own realised
            lead-time sums minus the champion's summed forecast
            (`_intermittent_demand_risk`), whatever family the champion is —
            a croston or ETS champion used to get no measured band and fell
            back to `z*sigma*sqrt(L)`, measured at ~50% against 95%.
        """
        from forecasting_core.evaluation.conformal import (
            MIN_RESIDUALS_PER_HORIZON, enforce_horizon_monotonic,
            enforce_monotonic, horizon_bands,
        )

        levels = [float(q) for q in (quantiles or [0.5, 0.9, 0.95])]
        risk: dict = {}
        for entry in results_ml.values():
            forecaster = entry.get("direct_forecaster")
            if forecaster is not None:
                cumulative = getattr(forecaster, "cumulative_residuals_by_horizon", None)
                scale = float(getattr(forecaster.profile, "scale", 1.0))
            else:
                # The per-SKU Trainer's pooled bank. Unlike the global model's
                # own backtest it has no per-series fallback to borrow from
                # when a horizon is thin (cumulative residuals must not pool
                # across HORIZONS — see conformal.py), so a horizon under the
                # floor is dropped here instead of being quantile-d from a
                # handful of points into a confident-looking number.
                cumulative = entry.get("cumulative_residuals_by_horizon")
                scale = entry.get("series_scale")
                if cumulative:
                    cumulative = {
                        h: v for h, v in cumulative.items()
                        if len(v) >= MIN_RESIDUALS_PER_HORIZON
                    }
            if not cumulative or scale is None:
                continue
            scale = float(scale)
            # Cumulative residuals must NOT be pooled across horizons — their
            # scale grows with the horizon by construction. The structure is
            # restored afterwards instead, which is where it belongs.
            bands = enforce_horizon_monotonic(
                horizon_bands(cumulative, levels, pool_across_horizons=False,
                              finite_sample=True)
            )
            offsets = {
                str(h): {
                    str(q): round(float(offset) * scale, 4)
                    for q, offset in enforce_monotonic(band).items()
                }
                for h, band in sorted(bands.items())
            }
            if not offsets:
                continue

            # ONE band per SKU, and it must be the CHAMPION's.
            #
            # This dict is keyed by SKU while `results_ml` holds one entry per
            # (model, SKU), so several entries compete to write the same key
            # and, before this, the last writer won. The global model is added
            # with `results_ml.update(global_results)` AFTER the per-SKU ones,
            # so it always won — measured on the demo catalogue, all ten SKUs
            # came out labelled `global_lgbm` even where the champion was
            # xgboost.
            #
            # That is not a cosmetic mislabel. `backend/inventory/service.py`
            # drops a band whose model is not the SKU's champion, so every
            # per-SKU champion silently fell back to `z*sigma*sqrt(L)` — the
            # classical cushion this whole exercise exists to replace (see
            # stability.md 17b: it delivers 69-84% against a promised 95%).
            sku_key = str(entry.get("sku"))
            champion = self._champion_by_sku.get(sku_key)
            if champion is not None and str(entry.get("model")) != champion:
                continue
            # No champion known yet (a caller that reaches here before
            # `_select_champions` has run) keeps the old last-writer-wins
            # behaviour rather than emitting nothing.
            risk[sku_key] = {
                "model": entry.get("model"),
                "quantiles": levels,
                "cumulative_offsets": offsets,
                "method": "residual_bank",
            }
        # A statistical champion (prophet, ETS, ARIMA...) has no walk-forward
        # bank of its own; it gets one from a few rolling refits.
        risk.update(self._statistical_demand_risk(df, levels, skip=set(risk)))
        # Intermittent series REPLACE whatever the bank said — see the
        # docstring and `_intermittent_demand_risk`.
        risk.update(self._intermittent_demand_risk(df, forecast_df, levels))
        return risk

    # Rolling origins refitted per statistical champion. Pooled across every
    # SKU that shares the champion model and series stratum (as the Trainer
    # pools its walk-forward bank), so a horizon needs MIN_RESIDUALS_PER_HORIZON
    # residuals from roughly eight such SKUs; a thinner pool publishes nothing.
    STAT_BACKTEST_ORIGINS = 4

    def _statistical_demand_risk(self, df, levels, skip=()) -> dict:
        """
        {sku: risk entry} for every SKU whose CHAMPION is a statistical model.

        Measured 2026-11-09 (stability.md 17): on the drifting catalogue more
        than half the SKUs were won by Prophet, and a statistical champion had
        no rolling-origin residuals at all — `_demand_risk` published nothing
        for it and the backend fell back to `z*sigma*sqrt(L)`, the formula 17b
        measured delivering 69-84% against 95%.

        The cure is the one the ML champions already have: the cumulative error
        of the champion's OWN forecast, measured from rolling origins. Each
        origin refits the champion's runner on the history BEFORE it (the exact
        call `run()` made, truncated) and scores the summed forecast against
        what followed. Residuals are divided by the series' scale, pooled per
        (model, stratum), read at the split-conformal rank, and scaled back —
        the Trainer's bank, built for a family that has no folds of its own.

        Cost: `STAT_BACKTEST_ORIGINS` runner calls per statistical-champion
        SKU, nothing for any other SKU. A runner failure at one origin loses
        that origin only.
        """
        from forecasting_core.data.quality import SERIES_INTERMITTENT, classify_series
        from forecasting_core.evaluation.conformal import (
            MIN_RESIDUALS_PER_HORIZON, enforce_horizon_monotonic, enforce_monotonic,
            horizon_bands,
        )
        from forecasting_core.training.trainer import _series_scale

        spec = getattr(self, "_stat_backtest", None)
        if df is None or not spec:
            return {}
        runners, args, h = spec["runners"], spec["args"], int(spec["horizon"])
        date_col, target, group, _ratio, min_history, _period = args
        if h < 1 or not group or group not in df.columns:
            return {}
        todo = {sku: model for sku, model in self._champion_by_sku.items()
                if model in runners and sku not in skip}
        if not todo:
            return {}

        step = max(1, h // 2)
        bank: Dict[tuple, Dict[int, list]] = {}
        meta: Dict[str, tuple] = {}
        groups = {str(k): g for k, g in df.groupby(group)}
        for sku, model in todo.items():
            g = groups.get(sku)
            if g is None:
                continue
            g = g.sort_values(date_col)
            y = g[target].astype(float).fillna(0.0).to_numpy()
            stratum = classify_series(pd.Series(y))
            if stratum == SERIES_INTERMITTENT:
                continue    # read from its own lead-time sums instead
            meta[sku] = (model, stratum, _series_scale(pd.Series(y)))
            fn, extra = runners[model]
            for k in range(self.STAT_BACKTEST_ORIGINS):
                cut = len(y) - h - k * step
                if cut < max(int(min_history), 2 * h):
                    break
                try:
                    out = fn(g.iloc[:cut], *args, horizon=h, **extra)
                    fc = np.asarray((out.get(sku) or {}).get("forecast"), dtype=float)
                except Exception as e:
                    log.warning(f"Statistical backtest {model} {sku} @ {cut} failed: {e}")
                    continue
                if fc.size < h:
                    continue
                err = np.cumsum(y[cut:cut + h]) - np.cumsum(np.clip(fc[:h], 0.0, None))
                per_h = bank.setdefault((model, stratum), {})
                for i in range(h):
                    per_h.setdefault(i + 1, []).append(float(err[i]) / meta[sku][2])

        out_risk: dict = {}
        for sku, (model, stratum, scale) in meta.items():
            cumulative = {hh: np.asarray(v) for hh, v in bank.get((model, stratum), {}).items()
                          if len(v) >= MIN_RESIDUALS_PER_HORIZON}
            if not cumulative:
                continue
            bands = enforce_horizon_monotonic(horizon_bands(
                cumulative, levels, pool_across_horizons=False, finite_sample=True))
            out_risk[sku] = {
                "model": model,
                "quantiles": levels,
                "cumulative_offsets": {
                    str(hh): {str(q): round(float(v) * scale, 4)
                              for q, v in enforce_monotonic(band).items()}
                    for hh, band in sorted(bands.items())
                },
                "method": "statistical_backtest",
            }
        return out_risk

    def _intermittent_demand_risk(self, df, forecast_df, levels) -> dict:
        """
        {sku: risk entry} for every INTERMITTENT series with a champion.

        The pooled residual bank fails on zero-inflated series for a structural
        reason (stability.md 17b: four refutations — per-horizon bands twice,
        stratification, a compound model folded INTO the bank). The quantity
        the buyer is exposed to is observable directly instead: every window of
        L consecutive buckets in the series' own history is one realised
        lead-time demand. `intermittent_lead_time_offsets` reads its quantile
        and subtracts the champion's summed forecast, so the reorder point
        (forecast + offset) lands on that quantile whichever family won the SKU
        — croston and ETS champions included, which had no measured band at all.

        Classified with the same `classify_series` (and the run's own
        intermittency threshold) the trainer banks by, so a SKU is never read
        from the bank in one place and from its own sums in another.

        The sums are read from the demand as OBSERVED (`_observed_target`),
        not from the frame auto-correct clipped for training: the cushion has
        to cover the orders that actually arrive, and on a lumpy series the
        big ones are the point.
        """
        from forecasting_core.data.quality import SERIES_INTERMITTENT, classify_series
        from forecasting_core.evaluation.conformal import enforce_monotonic
        from forecasting_core.evaluation.lead_time_demand import (
            intermittent_lead_time_offsets,
        )

        if df is None or forecast_df is None or getattr(forecast_df, "empty", True):
            return {}
        c = self.config.columns
        group = _primary_group(c)
        if not group or group not in df.columns or c.target not in df.columns:
            return {}
        try:
            threshold = float(self.config.routing.thresholds.intermittency)
        except Exception:
            threshold = 0.4
        min_history = int(getattr(self.config.training, "min_history", 30) or 30)

        fc_by_key = {
            (str(sku), str(model)): grp.sort_values("step")["forecast"].to_numpy(dtype=float)
            for (sku, model), grp in forecast_df.groupby(["sku", "model"])
        }
        out: dict = {}
        for sku_val, g in df.groupby(group):
            sku = str(sku_val)
            champion = self._champion_by_sku.get(sku)
            if champion is None:
                continue
            g = g.sort_values(c.date)
            y = g[c.target].astype(float)
            observed_all = getattr(self, "_observed_target", None)
            if observed_all is not None:
                # Undo the outlier clip, keep any censoring recovery: clipping
                # only lowers a value and recovery only raises it, so the
                # larger of observed and corrected is the demand that arrived.
                observed = observed_all.reindex(g.index)
                y = pd.Series(np.fmax(y.to_numpy(), observed.to_numpy()), index=g.index)
            y = y.fillna(0.0)
            if classify_series(
                y.reset_index(drop=True), min_history=min_history,
                intermittency_threshold=threshold,
            ) != SERIES_INTERMITTENT:
                continue
            fc = fc_by_key.get((sku, champion))
            if fc is None or fc.size == 0:
                continue
            seed = zlib.crc32(f"lead_time_sums|{sku}".encode()) & 0xFFFFFFFF
            bands = intermittent_lead_time_offsets(
                y.to_numpy(), fc, range(1, fc.size + 1), levels, seed=seed,
            )
            if not bands:
                continue
            out[sku] = {
                "model": champion,
                "quantiles": levels,
                "cumulative_offsets": {
                    str(h): {str(q): round(float(v), 4)
                             for q, v in enforce_monotonic(band).items()}
                    for h, band in sorted(bands.items())
                },
                "method": "lead_time_sums",
            }
        return out

    def _compute_baselines(self, df, c, t):
        from forecasting_core.evaluation.baselines import BaselineEvaluator
        results = {}
        src = df.groupby(_primary_group(c)) if _primary_group(c) else [(None, df)]
        for sku, g in src:
            g = g.sort_values(c.date)
            series = g[c.target].astype(float).values
            cut = int(len(series) * t.train_ratio)
            if cut < 2 or cut >= len(series):
                continue
            results[str(sku) if sku else "__all__"] = BaselineEvaluator.evaluate_baselines(
                series[:cut], series[cut:], period=t.seasonal_period
            )
        return results

    @staticmethod
    def _horizon_cost(res: dict):
        """
        The `cost` measured over the whole h-step forecast, or None.

        `mae`/`rmse`/`wape`/`cost` on an ML or global row are 1-step numbers, by
        construction (see Trainer._horizon_metrics). The h-step figure lives
        under `horizon_metrics` and is the only one that answers the same
        question the statistical models were asked.
        """
        hm = res.get("horizon_metrics") or {}
        return (hm.get("all_horizons") or {}).get("cost")

    @staticmethod
    def _horizon_steps(res: dict):
        """
        How many steps `_horizon_cost` was actually computed over, or None.

        `by_horizon` already carries exactly one entry per step the trainer
        could fund (see `Trainer._horizon_metrics`'s docstring on short
        series), so this is its length, not a re-derivation — the visible
        counterpart to `cost_horizon` for ML/global rows, mirroring the
        `horizon_steps` each statistical runner now reports for itself.
        """
        hm = res.get("horizon_metrics") or {}
        by_h = hm.get("by_horizon")
        return len(by_h) if isinstance(by_h, dict) else None

    def _flatten(self, results_ml, results_stat, baselines) -> pd.DataFrame:
        rows = []
        for key, res in results_ml.items():
            model_name = res.get("model", key)
            # Only when the opt-in count objective was configured for this model:
            # which objective this SKU's row was actually trained with
            # ("tweedie", "poisson", or "default" with the reason it was not
            # applied). Absent otherwise, so a run without the option produces
            # exactly the rows it always did.
            objective_cols = {}
            decision = res.get("intermittent_objective")
            if isinstance(decision, dict):
                objective_cols = {"objective": decision.get("objective"),
                                  "objective_reason": decision.get("reason")}
            rows.append({
                **objective_cols,
                "model": model_name,
                "type": "global" if model_name == "global_lgbm" else "ml",
                "sku": res.get("sku", key), "mae": res.get("mae"),
                "rmse": res.get("rmse"), "wape": res.get("wape"),
                "bias": res.get("bias"), "mape": res.get("mape"),
                "smape": res.get("smape"), "cost": res.get("cost"),
                "cost_horizon": self._horizon_cost(res),
                "horizon_steps": self._horizon_steps(res),
                "n_folds": res.get("n_folds"),
                "validation": res.get("validation"),
            })
        for model_name, res_dict in results_stat.items():
            model_type = "dl" if model_name == "lstm" else "stat"
            for sku, res in res_dict.items():
                if isinstance(res, dict):
                    rows.append({
                        "model": model_name, "type": model_type, "sku": sku,
                        "mae": res.get("mae"), "rmse": res.get("rmse"),
                        "wape": res.get("wape"), "bias": res.get("bias"),
                        "mape": res.get("mape"), "smape": res.get("smape"),
                        "cost": res.get("cost"),
                        # Each statistical runner (models/ets.py, arima.py,
                        # prophet.py, croston.py, sarimax.py, lstm.py) now
                        # computes its OWN `cost_horizon`, windowed to
                        # `min(horizon, len(test))` so it answers the same
                        # h-step question as the ML/global rows above rather
                        # than the whole held-out tail `cost` does
                        # (docs/stability.md #17(d)). A result produced before
                        # that existed — a legacy persisted session, or a raw
                        # dict handed to this method by a test — carries no
                        # `cost_horizon` key, and falling back to `cost` there
                        # reproduces the OLD (whole-tail, and on a long series
                        # too easy for the h-step race) behaviour for that
                        # data rather than inventing a number that was never
                        # computed under the new protocol.
                        "cost_horizon": res.get("cost_horizon", res.get("cost")),
                        "horizon_steps": res.get("horizon_steps"),
                    })
                else:
                    rows.append({"model": model_name, "type": model_type, "sku": sku, "mae": float(res)})
        for sku, blines in baselines.items():
            for bname, bm in blines.items():
                # Baselines are still evaluated over the entire test window in
                # one shot (BaselineEvaluator.evaluate_baselines is not
                # windowed) and are not part of this fix's scope: a baseline
                # is never a champion candidate (`_select_champions` excludes
                # `type == "baseline"`), it is only compared against the
                # candidates' minimum cost to flag when none of them beat it.
                # That comparison is still a length mismatch after this
                # change — noted here rather than silently left implied.
                rows.append({"model": bname, "type": "baseline", "sku": sku,
                             **bm, "cost_horizon": bm.get("cost")})
        return pd.DataFrame(rows)

    def _inventory(
        self,
        df: pd.DataFrame,
        c,
        b,
        horizon: int,
        forecast_df: Optional[pd.DataFrame] = None,
        metrics_df: Optional[pd.DataFrame] = None,
    ) -> Optional[pd.DataFrame]:
        from forecasting_core.business.inventory import InventoryAdvisor

        advisor = InventoryAdvisor(
            b.service_level,
            b.lead_time_days,
            b.holding_cost_pct,
            b.stockout_cost_multiplier,
        )

        fc_arrays: Dict[str, np.ndarray] = {}
        # {sku: sigma}, sigma = one standard deviation of the forecast ERROR,
        # recovered from the q90 band the same way backend/inventory/service.py
        # ::_point_sigma does, so the engine and the backend agree on what
        # "sigma" means. A SKU with no band is left out of this dict, which
        # sends InventoryAdvisor.recommend down its own (poorer) fallback —
        # see the comment there.
        std_by_sku: Dict[str, float] = {}
        # SKUs whose champion produced no forecast rows, so they end the run with
        # no recommendation. Carried out of here because on screen "no
        # recommendation" and "well stocked" look identical.
        skipped_no_forecast: List[dict] = []

        def norm_sku(x):
            if pd.isna(x):
                return None
            return str(x).strip()

        # -----------------------------
        # USE MODEL FORECASTS
        # -----------------------------
        if forecast_df is not None and not forecast_df.empty and "forecast" in forecast_df.columns:

            best_model_per_sku = self._select_champions(metrics_df, norm_sku)

            for sku_val, sku_fc in forecast_df.groupby("sku"):
                sku = norm_sku(sku_val)
                if sku is None:
                    continue

                best = best_model_per_sku.get(sku)

                if best:
                    rows = sku_fc[sku_fc["model"] == best]
                    # Deliberately NO silent global fallback: pooling every
                    # model's forecast here would answer with a number that
                    # belongs to no model. But dropping the SKU must not be
                    # silent either — it leaves the product with no
                    # recommendation, which on screen is indistinguishable from
                    # "well stocked". Say so.
                    if rows.empty:
                        log.warning(
                            "SKU %s: champion %r produced no forecast rows — "
                            "no inventory recommendation will be generated",
                            sku, best,
                        )
                        skipped_no_forecast.append({"sku": sku, "model": best})
                        continue
                else:
                    rows = sku_fc

                rows_sorted = rows.sort_values("step")
                arr = rows_sorted["forecast"].astype(float).to_numpy()

                if len(arr) == 0:
                    continue

                if len(arr) < horizon:
                    arr = np.pad(arr, (0, horizon - len(arr)), constant_values=arr[-1])

                fc_arrays[sku] = np.clip(arr, 0.0, None)

                # sigma per step, averaged over the horizon — NOT np.std(arr),
                # which is the spread of the forecast path (near-zero for a
                # flat, stable-SKU forecast, exactly what a good model
                # produces). Only computed where q90 is present: legacy
                # sessions and non-quantile models leave this SKU out of
                # std_by_sku entirely.
                if "q90" in rows_sorted.columns:
                    q90_vals = rows_sorted["q90"].astype(float).to_numpy()
                    fc_vals  = rows_sorted["forecast"].astype(float).to_numpy()
                    valid = ~np.isnan(q90_vals)
                    if valid.any():
                        sigmas = np.clip((q90_vals[valid] - fc_vals[valid]) / _Q90_Z, 0.0, None)
                        std_by_sku[sku] = float(np.mean(sigmas))

        # -----------------------------
        # FALLBACK SAFE (PER SKU ONLY)
        # -----------------------------
        if not fc_arrays:
            if _primary_group(c) and _primary_group(c) in df.columns:

                for sku_val, g in df.groupby(_primary_group(c)):
                    sku = norm_sku(sku_val)

                    g_clean = pd.to_numeric(g[c.target], errors="coerce")
                    if g_clean.dropna().empty:
                        continue

                    mean_demand = float(g_clean.mean())

                    fc_arrays[sku] = np.full(
                        horizon,
                        max(mean_demand, 0.0)
                    )

            else:
                g_clean = pd.to_numeric(df[c.target], errors="coerce")
                if g_clean.dropna().empty:
                    return None

                mean_demand = float(g_clean.mean())
                fc_arrays["__global__"] = np.full(horizon, max(mean_demand, 0.0))

        # -----------------------------
        # FINAL VALIDATION
        # -----------------------------
        if not fc_arrays:
            return None

        self._skipped_no_forecast = skipped_no_forecast
        recs = advisor.batch_recommend(fc_arrays, std_by_sku=std_by_sku)
        return advisor.summary_df(recs)
