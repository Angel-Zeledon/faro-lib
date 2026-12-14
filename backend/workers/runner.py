"""
Runner — bridges the backend job system to the forecasting_core ML library.

This is the ONLY place the backend imports from forecasting_core.
Everything else in the backend is pure orchestration.
"""

import logging
import os
import random
import re
import time as _time
from datetime import datetime, timezone

from fastapi import HTTPException

from backend.config import settings
from backend.db import session_store
from backend.datasets.service import get_dataset
from backend.sessions.service import get_session
from backend.training.job_service import mark_completed, mark_failed, update_progress
from backend.training.progress_broadcaster import broadcaster
from backend.sessions.service import force_status
from backend.api.v1.webhooks import fire_webhooks
from backend.inventory.calendar_catalog import DEFAULT_COUNTRY as DEFAULT_HOLIDAY_COUNTRY

log = logging.getLogger(__name__)


class TrainingDataError(RuntimeError):
    """Training failed because of the DATA, not a defect.

    `str(exc)` is a stable machine code (never a sentence): the job row stores
    it verbatim and the frontend renders the localized copy from
    `errors.training.<code>`, falling back to the raw text for anything it does
    not recognize. Keeps CLAUDE.md's "no Spanish in backend logic" intact while
    still giving the user an actionable message.
    """


def public_failure_code(exc: BaseException) -> str:
    """A failed training as it leaves this process (webhook, progress socket): a
    stable code. The engine's own text stays on the job row and in the log; a
    customer's receiver must not be sent a path, a query or a library's message."""
    from backend.errors import AppError
    code = exc.code if isinstance(exc, AppError) else str(exc) if isinstance(exc, TrainingDataError) else ""
    return code if re.fullmatch(r"[a-z][a-z0-9_]{0,79}", code) else "training_failed"


def _training_max_workers() -> int:
    """
    Cap forecasting_core's per-SKU training parallelism to this machine's
    core count divided across the job worker's own concurrent-session pool
    (settings.max_concurrent_jobs), so N sessions training at once can never
    oversubscribe the CPU between them.
    """
    return max(1, (os.cpu_count() or 1) // max(1, settings.max_concurrent_jobs))


# ── Config assembly ────────────────────────────────────────────────────────

def build_engine_config(tenant_id: str, session_id: str) -> dict:
    """
    Assembles a SessionConfig-compatible dict from the session's DB config blobs.
    Maps backend schema → forecasting_core schema.

    Supports two column-mapping schemas stored in columns_cfg:
      - "legacy"       (default): expects sku_column / date_column / target_column keys.
      - "canonical_v1": expects a nested canonical_mapping dict
                        {canonical_field: actual_column_name}.
    """
    s = get_session(tenant_id, session_id)
    columns_cfg = session_store.get_field(tenant_id, session_id, "columns_cfg") or {}
    features_cfg = session_store.get_field(tenant_id, session_id, "features_cfg") or {}
    models_cfg = session_store.get_field(tenant_id, session_id, "models_cfg") or {}
    validation_cfg = session_store.get_field(tenant_id, session_id, "validation_cfg") or {}
    business_cfg = session_store.get_field(tenant_id, session_id, "business_cfg") or {}
    forecast_cfg = session_store.get_field(tenant_id, session_id, "forecast_cfg") or {}
    granularity_cfg = session_store.get_field(tenant_id, session_id, "granularity_cfg") or {}

    # Resolve dataset file path from DB
    dataset_path = ""
    dataset_id = s.get("dataset_id") if s else None
    if dataset_id:
        ds_meta = get_dataset(tenant_id, dataset_id)
        if ds_meta:
            dataset_path = ds_meta.get("file_path", "")

    # Build models dict: {model_name: {hyperparams}}
    selected = models_cfg.get("selected_models", [])
    hyperparams = models_cfg.get("hyperparameters", {})
    if models_cfg.get("mode") == "all":
        from forecasting_core.models.factory import ModelFactory
        selected = ModelFactory.available_models()
    models_dict = {m: hyperparams.get(m, {}) for m in selected}

    # ── Column mapping: branch on schema_version ──────────────────────────
    schema_version = columns_cfg.get("schema_version", "legacy")

    # One resolver, shared with the pre-training gate: the gate must judge the
    # same date/demand/product columns this function is about to train on, or
    # the standard the API enforces is not the standard the run obeys.
    from backend.sessions.data_gate import resolve_columns
    _resolved = resolve_columns(columns_cfg)

    if schema_version == "canonical_v1":
        # New canonical path: columns_cfg has a nested canonical_mapping dict
        # {canonical_field ("sku","date","demand","store",...): actual_column_name}
        cmap = columns_cfg.get("canonical_mapping", {})
        target_col = _resolved["target"]   # canonical "demand" → user's actual column
        date_col   = _resolved["date"]
        sku_col    = _resolved["group"]
        group_keys = list(_resolved["group_keys"])
        if not group_keys:
            group_keys = ["sku"]   # safe fallback: canonical column name added by apply_canonical_defaults
        cols_dict = {
            "target":     target_col or "demand",
            "date":       date_col   or "date",
            "group_keys": group_keys,
            "exogenous":  [],
            # Only a column the user ACTUALLY mapped. apply_canonical_defaults
            # broadcasts inventory=0 into every session that did not map one, and
            # the censoring pass reads a non-positive stock as a stockout — so
            # passing the canonical default here would flag every row in the
            # dataset as censored and inflate the whole tenant's forecast.
            "inventory":  cmap.get("inventory") or "",
            # Same rule for the promotion flag: only a column the user mapped.
            # The engine's outlier clip never flattens a row it flags.
            "promo":      cmap.get("promo") or "",
            # And the price: a burst on a price drop is read as a forward buy.
            "price":      cmap.get("price") or "",
        }
    else:
        # Legacy path: columns_cfg has flat sku_column / date_column / target_column
        cmap = {}
        sku_col = columns_cfg.get("sku_column")
        cols_dict = {
            "target":     columns_cfg.get("target_column", ""),
            "date":       columns_cfg.get("date_column", ""),
            "group_keys": [sku_col] if sku_col else ["sku"],
            "exogenous":  columns_cfg.get("exogenous", []) or [],
            # Legacy sessions have no canonical mapping and therefore no
            # inventory column to point at; censoring stays off for them.
            "inventory":  columns_cfg.get("inventory_column", "") or "",
            "promo":      "",
            "price":      "",
        }

    return {
        "name": f"session_{session_id[:8]}",
        "data": {
            "path": dataset_path,
            "date_freq": None,
        },
        "columns": cols_dict,
        # The runner's own reindex strategies (zero/forward/interpolate),
        # applied before the engine. Unset means none of them; the engine's
        # calendar completion below is a separate, default step.
        "_gap_fill": columns_cfg.get("gap_fill") or "leave",
        "cleaning": _engine_cleaning(columns_cfg),
        "_outlier_config": columns_cfg.get("outlier_config", {}),
        # The answers the user gave at the pre-training gate,
        # {issue_type: option_code} — see forecasting_core.data.gate.
        "_remediations": _effective_remediations(columns_cfg, dataset_id, tenant_id),
        # Stash schema_version + canonical_mapping so run_training_job can apply defaults
        "_schema_version": schema_version,
        "_canonical_mapping": cmap,
        "features": {
            "lags": features_cfg.get("lags", [1, 7, 14]),
            "rolling": features_cfg.get("rolling", [7, 14, 28]),
            "diffs": features_cfg.get("diffs", [1]),
            "calendar": features_cfg.get("calendar", True),
            "ewm_spans": features_cfg.get("ewm_spans", []),
            "fourier_periods": features_cfg.get("fourier_periods", []),
            "fourier_K": features_cfg.get("fourier_K", 2),
            # A stored country (an explicit choice) always wins; only a config
            # that never named one falls to the default — Costa Rica since
            # 2026-09-30 (owner's decision), Colombia before.
            "holiday_country": features_cfg.get("holiday_country") or DEFAULT_HOLIDAY_COUNTRY,
        },
        "models": models_dict,
        "training": {
            "train_ratio": validation_cfg.get("train_ratio", 0.8),
            "walk_forward": validation_cfg.get("walk_forward", True),
            "wfv_splits": validation_cfg.get("wfv_splits", 3),
            "min_history": validation_cfg.get("min_history", 20),
            "seasonal_period": validation_cfg.get("seasonal_period", 7),
            "max_workers": _training_max_workers(),
        },
        "forecast": {
            "horizon": forecast_cfg.get("horizon", validation_cfg.get("horizon", 14)),
        },
        "granularity": {
            "strategy": granularity_cfg.get("strategy", "native"),
            "target_freq": granularity_cfg.get("target_freq"),
        },
        # Reconciliation across aggregation levels. Off unless the session names
        # levels: with `levels` empty the engine skips the reconciler entirely,
        # which is the behaviour every existing session already has.
        "hierarchy": {
            "levels": columns_cfg.get("hierarchy_levels") or [],
            "reconciliation": columns_cfg.get("reconciliation", "bottom_up"),
        },
        "business": {
            "service_level": business_cfg.get("service_level", 0.95),
            "lead_time_days": business_cfg.get("lead_time_days", 7),
            "holding_cost_pct": business_cfg.get("holding_cost_pct", 0.20),
            "stockout_cost_multiplier": business_cfg.get("stockout_cost_multiplier", 3.0),
        },
    }


def _engine_cleaning(columns_cfg: dict) -> dict:
    """What the engine may do to the history before training.

    `complete_calendar` (default on): every series gets a demand-0 row for each
    trading day of the file it has no row for — a sparse ERP export otherwise
    reads a slow mover as one that never sells zero. The gate asks about it
    (`sparse_calendar`): `calendar_leave` turns it off, `calendar_complete`
    keeps it on, and that answer wins over the session's own setting, as the
    gate's answers do for the dataset-wide gap. Unanswered, it is off only when
    the session explicitly stores `gap_fill: "leave"`. The gate's `gaps_leave`
    answer does NOT turn it off: it answers the dataset-wide gap, a stretch
    where no product has a row, and completion never fills a date no product
    has.

    `winsorise_bursts` (default on) / `winsorise_trailing_bursts` (default off):
    forward-buy and order-batching bursts lowered to their baseline for
    training (data/bursts.py). The gate lists them (`forward_buy_bursts`) and
    the answer is stored with the session: `bursts_keep` keeps the original
    values, `bursts_winsorise` is the default (confirmed bursts only), and
    `bursts_winsorise_pending` also lowers the peaks that reach the end of the
    history and have no valley yet. Flagged promotion days are never touched.

    `clip_outliers` (default on): the engine's IQR x3 safety clip. It is the
    default treatment, so it steps aside once the user has chosen one — at the
    gate (`outliers_leave` included: "leave them in" means leave them in) or as
    a configured strategy.
    """
    remediations = _remediation_choices(columns_cfg)
    outlier_cfg = columns_cfg.get("outlier_config")
    outlier_cfg = outlier_cfg if isinstance(outlier_cfg, dict) else {}
    chose_outliers = (
        remediations.get("outliers") in _OUTLIER_STRATEGY_BY_OPTION
        or (outlier_cfg.get("strategy") or "leave") != "leave"
        or bool(outlier_cfg.get("per_sku_overrides"))
    )
    calendar_choice = remediations.get("sparse_calendar")
    if calendar_choice == "calendar_leave":
        complete = False
    elif calendar_choice == "calendar_complete":
        complete = True
    else:
        complete = columns_cfg.get("gap_fill") != "leave"
    burst_choice = remediations.get("forward_buy_bursts")
    return {
        "complete_calendar": complete,
        "clip_outliers": not chose_outliers,
        "winsorise_bursts": burst_choice != "bursts_keep",
        "winsorise_trailing_bursts": burst_choice == "bursts_winsorise_pending",
    }


# ── Saving the forecasts ──────────────────────────────────────────────────

FORECAST_SAVE_ATTEMPTS = 3


def _save_forecasts(tenant_id: str, session_id: str, forecasts: dict,
                    *, wait_s: tuple = (3.0, 10.0)) -> None:
    """Store the forecast series, retrying a refused write (the database
    restarting after an out-of-memory kill takes seconds). Raises after the
    last attempt, so the job ends FAILED instead of COMPLETED-without-data."""
    import time as _time
    last: Exception | None = None
    for attempt in range(FORECAST_SAVE_ATTEMPTS):
        try:
            session_store.set_forecasts(tenant_id, session_id, forecasts)
            return
        except Exception as exc:  # noqa: BLE001 - every failure is retried, then raised
            last = exc
            log.warning("Saving forecasts failed (attempt %s/%s) for session=%s: %s",
                        attempt + 1, FORECAST_SAVE_ATTEMPTS, session_id, exc)
            if attempt < FORECAST_SAVE_ATTEMPTS - 1:
                _time.sleep(wait_s[min(attempt, len(wait_s) - 1)])
    raise RuntimeError(
        f"The forecasts could not be saved after {FORECAST_SAVE_ATTEMPTS} attempts: {last}")


# ── Column config helper ──────────────────────────────────────────────────

def _primary_group_col(col_cfg: dict):
    """
    Return the primary (first) group column from the columns config dict.

    After the canonical_v1 / legacy fix, the dict always has 'group_keys' (a list).
    Falls back to the old 'group' key for any lingering legacy callers.
    """
    gk = col_cfg.get("group_keys")
    if gk and isinstance(gk, list):
        return gk[0] if gk else None
    return col_cfg.get("group")   # legacy fallback (should no longer be needed)


def _group_label(key) -> str:
    """The name of one series, written for the person who reads the warning.

    `df.groupby(["producto"])` hands back 1-TUPLES in pandas 2, so the moment
    grouping moved from a single column to the full key list (the multi-warehouse
    fix), every prep note that names a product started saying `('A',)` instead of
    `A` — in a sentence the user reads on the results screen. A two-key series is
    two facts about one row, so it reads as "A · Norte", not as a Python repr.
    """
    if key is None:
        return ""
    if isinstance(key, tuple):
        return " · ".join(str(k) for k in key)
    return str(key)


def _group_cols(col_cfg: dict) -> list:
    """
    ALL the columns that identify a series, not just the first one.

    A series is a (SKU, warehouse) pair whenever the session maps a store
    column. Prep steps that group by the SKU alone silently merge every
    warehouse into one:

        in                                   out
        2026-01-05, SKU-A, 10.0, Norte       2026-01-05, SKU-A, 15.0, Norte
        2026-01-05, SKU-A,  5.0, Sur

    Sur is gone. It never gets a forecast, never gets a reorder point, and its
    stock sits without a signal forever; Norte is left carrying the whole
    network's demand and is over-ordered by exactly what the deleted branches
    sold. Neither number is flagged, because from the pipeline's point of view
    nothing failed.
    """
    gk = col_cfg.get("group_keys")
    if gk and isinstance(gk, list):
        return [c for c in gk if c]
    legacy = col_cfg.get("group")
    return [legacy] if legacy else []


# ── Corrupted-value guard ─────────────────────────────────────────────────

# ── Data-prep notes ────────────────────────────────────────────────────────
#
# The prep helpers below silently rewrite the user's data: transactions get
# summed into daily totals, infinities become NaN, gap fill is abandoned for a
# SKU with an implausible date range, a configured outlier strategy fails.
# Every one of those is something only the USER can fix upstream, and every one
# of them used to exist solely as a line in the server log.
#
# They append here instead. `code` is a stable English identifier; the Spanish
# comes from the frontend's i18n, same contract as the engine's error_id.
# Each helper takes `notes` optionally so it stays a pure function under test.

def _note(notes: "list | None", code: str, severity: str = "warning", **context) -> None:
    if notes is None:
        return
    notes.append({"error_id": code, "severity": severity, "layer": "data_prep",
                  "message": "", "context": context, "suggestions": []})


def _note_granularity_fallback(
    requested: "str | None", trained: "str | None", notes: "list | None" = None,
) -> None:
    """The Quick Start granularity pick is advisory, and its rejection was mute.

    `family_service.plan_family` drops a pick the data cannot support — fewer
    than MIN_BUCKETS_FOR_GRANULARITY buckets of that grain, or a grain finer
    than the data's native one — and fans out automatically instead so the run
    never fails. Nothing told the user: they chose "Mensual", got a daily plan,
    and the only trace was `forecast_cfg.user_granularity` disagreeing with
    `sessions.granularity`. Monthly needs ~20 months of history, so this is the
    common case for a young catalogue, not a corner.
    """
    if not requested or requested == "auto" or not trained or requested == trained:
        return
    _note(notes, "GRANULARITY_PICK_NOT_SUPPORTED", "warning",
          requested=requested, trained=trained)


def _coerce_decimal_comma(df: "pd.DataFrame", target_col: str,
                          notes: "list | None" = None,
                          convention: "str | None" = None) -> "pd.DataFrame":
    """Read a quantity written the way most of Latin America writes it.

    `10,5` means ten and a half here. Left as text it survives every check the
    upload screen makes — the column is not empty, it is not the word "diez",
    the separator was detected correctly — and the run dies deep inside training
    with `could not convert string to float: '10,5'`, which the UI then shows
    verbatim in the middle of a Spanish sentence. Reproduced end to end: the
    file was accepted, the screen said "Esto se ve bien, continuar", and two
    minutes later the user got a Python exception.

    Only two shapes are converted, and only when the WHOLE column agrees:

        1.234,56  ->  1234.56     dot thousands, comma decimal
        10,5      ->  10.5        comma decimal

    A column mixing both conventions is left alone.

    `1,234` is the case this function used to refuse outright — 1234 in English,
    1.234 in Spanish — and refusing was right while there was nobody to ask. Now
    the gate asks (`ambiguous_number_format`) and the answer arrives here as
    `convention`: "thousands" or "decimal". Without an answer the old behaviour
    stands, because a silent 1000x is the worst outcome on this whole list.
    """
    import re
    import pandas as pd

    if target_col not in df.columns:
        return df
    col = df[target_col]
    if pd.api.types.is_numeric_dtype(col):
        return df

    text = col.dropna().astype(str).str.strip()
    if text.empty:
        return df

    european = re.compile(r"^-?\d{1,3}(?:\.\d{3})+,\d+$")   # 1.234,56
    simple = re.compile(r"^-?\d+,\d+$")                      # 10,5
    ambiguous = re.compile(r"^-?\d{1,3}(?:,\d{3})+$")        # 1,234 — could be either

    if text.str.match(ambiguous).any():
        if convention == "thousands":
            numeric = pd.to_numeric(
                col.astype(str).str.strip().str.replace(",", "", regex=False),
                errors="coerce",
            )
            n = int(numeric.notna().sum())
            _note(notes, "PREP_NUMBER_FORMAT_THOUSANDS", "warning",
                  n_rows=n, column=target_col)
            out = df.copy()
            out[target_col] = numeric
            return out
        if convention == "decimal":
            numeric = pd.to_numeric(
                col.astype(str).str.strip().str.replace(",", ".", regex=False),
                errors="coerce",
            )
            n = int(numeric.notna().sum())
            _note(notes, "PREP_NUMBER_FORMAT_DECIMAL", "warning",
                  n_rows=n, column=target_col)
            out = df.copy()
            out[target_col] = numeric
            return out
        log.warning(
            "Column %r contains values like '1,234' where the comma could be a "
            "thousands separator or a decimal point. Leaving it untouched: "
            "guessing wrong changes the quantity by 1000x.", target_col,
        )
        return df

    matches = text.str.match(european) | text.str.match(simple)
    if not matches.all():
        return df

    converted = (col.astype(str).str.strip()
                    .str.replace(".", "", regex=False)
                    .str.replace(",", ".", regex=False))
    numeric = pd.to_numeric(converted, errors="coerce")
    if numeric.isna().all():
        return df

    n = int(numeric.notna().sum())
    log.info("Read %d value(s) in column %r as decimal-comma numbers.", n, target_col)
    _note(notes, "PREP_DECIMAL_COMMA_PARSED", "warning",
          n_rows=n, column=target_col)
    out = df.copy()
    out[target_col] = numeric
    return out


def _neutralize_infinities(df: "pd.DataFrame", target_col: str,
                           notes: "list | None" = None) -> "pd.DataFrame":
    """Replace ±inf in the target with NaN, so the missing-data path handles it.

    An overflowing quantity is not a large sale — it is a broken cell. Left
    alone it is neither NaN nor an outlier, so it reaches training intact and
    every error metric for that SKU comes back inf/NaN. Returns the frame
    unchanged (same object) when there is nothing to fix, which is the case for
    every healthy dataset.
    """
    import numpy as np
    import pandas as pd

    if target_col not in df.columns:
        return df
    try:
        col = pd.to_numeric(df[target_col], errors="coerce")
    except Exception:
        return df
    mask = np.isinf(col)
    n = int(mask.sum())
    if not n:
        return df
    log.warning(
        "Neutralized %d infinite value(s) in target column '%s' — treated as missing.",
        n, target_col,
    )
    _note(notes, "PREP_INFINITE_NEUTRALIZED", n_rows=n, column=target_col)
    out = df.copy()
    out.loc[mask.fillna(False), target_col] = np.nan
    return out


def _collapse_duplicate_periods(df: "pd.DataFrame", date_col: str, target_col: str,
                                group_cols: "list | str | None",
                                notes: "list | None" = None) -> "pd.DataFrame":
    """Sum rows that share the same (date, series) into a single observation.

    ERPs commonly export one row per SALE, not per day. Left as-is those rows
    become separate points of the series: 3 transactions of 4+3+3 on one day
    train a model that predicts ~3 per step instead of 10 per day, and the
    resulting purchase suggestion is a third of what the business needs — a
    silent stockout. The profiler already reports the duplicates ("180
    duplicate date+SKU rows"); nothing acted on them.

    Summing is the only defensible reading for demand: the day's sales ARE the
    sum of that day's transactions. Non-target columns (price, cost, stock)
    would be nonsense summed, so they keep their first value in the group.
    Returns the frame untouched when there is nothing to collapse.

    `group_cols` is EVERY column that identifies a series, not just the SKU.
    Grouping by the SKU alone on a multi-warehouse dataset does not collapse
    duplicates — it deletes warehouses: two branches selling the same SKU on the
    same day become one row carrying the sum, tagged with whichever branch came
    first. The others vanish from the forecast entirely. See `_group_cols`.
    """
    import pandas as pd

    if not date_col or date_col not in df.columns or target_col not in df.columns:
        return df
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    keys = [date_col] + [c for c in (group_cols or []) if c and c in df.columns]
    try:
        n_dupes = int(df.duplicated(subset=keys, keep=False).sum())
    except Exception:
        return df
    if not n_dupes:
        return df

    others = [c for c in df.columns if c not in keys and c != target_col]
    agg = {target_col: "sum"}
    agg.update({c: "first" for c in others})
    out = df.groupby(keys, as_index=False, sort=False).agg(agg)
    log.warning(
        "Collapsed %d duplicate (date, SKU) row(s) into %d period totals — "
        "quantities summed so demand is per period, not per transaction.",
        n_dupes, len(out),
    )
    _note(notes, "PREP_DUPLICATES_COLLAPSED", n_rows=n_dupes, n_periods=len(out))
    return out[df.columns.tolist()]


# ── Gap fill helper ───────────────────────────────────────────────────────

# Most buckets one series may be reindexed to. ~55 years of daily history —
# far beyond any real forecasting need, and low enough that a bad date cannot
# turn one SKU into millions of rows.
MAX_GAP_FILL_BUCKETS = 20_000


def _apply_gap_fill(df: "pd.DataFrame", date_col: str, target_col: str,
                    group_cols: "list | str | None", strategy: str,
                    notes: "list | None" = None) -> "pd.DataFrame":
    """
    Reindex a time series to fill missing dates using the chosen strategy.
    strategy: "zero" | "mean" | "forward" | "interpolate" | "leave"

    Grouped by EVERY series key. Grouping by the SKU alone on a multi-warehouse
    dataset is worse here than merely wrong: the per-group
    `drop_duplicates(subset=[date_col])` then throws away one branch's row for
    every date two branches both sold on — silently, before any model sees it.
    See `_group_cols`.
    """
    import pandas as pd

    if strategy == "leave" or not strategy:
        return df

    if isinstance(group_cols, str):
        group_cols = [group_cols]
    group_cols = [c for c in (group_cols or []) if c and c in df.columns]

    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")

    # Detect native frequency (median gap in days)
    try:
        sample_dates = df[date_col].dropna().sort_values().drop_duplicates()
        freq_days = int(sample_dates.diff().dropna().dt.days.median())
        if freq_days < 1:
            freq_days = 1
    except Exception:
        return df

    freq_str = f"{freq_days}D"
    if group_cols:
        groups = [(key, part.copy()) for key, part in df.groupby(group_cols, sort=False)]
    else:
        groups = [(None, df)]
    parts = []

    for g, sub in groups:
        sub = sub.drop_duplicates(subset=[date_col]).sort_values(date_col)
        if len(sub) < 2:
            parts.append(sub)
            continue

        # A single absurd date (a 1900 typo, a 2099 future-dated row) stretches
        # the span to tens of thousands of buckets PER SKU — filling them would
        # materialize millions of rows and take the worker down. The series is
        # left unfilled instead: forecasting on real-but-gappy history beats
        # not finishing at all, and the profiler already flags both the gaps
        # and the out-of-range dates.
        span = pd.date_range(sub[date_col].min(), sub[date_col].max(), freq=freq_str)
        if len(span) > MAX_GAP_FILL_BUCKETS:
            log.warning(
                "Skipped gap fill for group %r: %d buckets exceeds the %d cap — "
                "the date range is implausible (check for typo'd or future dates).",
                g, len(span), MAX_GAP_FILL_BUCKETS,
            )
            _note(notes, "PREP_GAP_FILL_SKIPPED", sku=_group_label(g),
                  date_min=str(sub[date_col].min().date()),
                  date_max=str(sub[date_col].max().date()))
            parts.append(sub)
            continue

        full_idx = span
        sub = sub.set_index(date_col).reindex(full_idx)
        sub.index.name = date_col

        if group_cols:
            # `g` is a scalar for one key and a tuple for several; either way
            # every key has to be written back onto the reindexed rows, or the
            # new dates come back with no series identity at all.
            values = g if isinstance(g, tuple) else (g,)
            for col, value in zip(group_cols, values):
                sub[col] = value

        if strategy == "zero":
            sub[target_col] = sub[target_col].fillna(0)
        elif strategy == "mean":
            sub[target_col] = sub[target_col].fillna(sub[target_col].mean())
        elif strategy == "forward":
            sub[target_col] = sub[target_col].ffill().bfill()
        elif strategy == "interpolate":
            sub[target_col] = sub[target_col].interpolate(method="linear").bfill().ffill()

        parts.append(sub.reset_index())

    if not parts:
        return df

    result = pd.concat(parts, ignore_index=True)
    # Restore other columns (non-numeric cols in original)
    other_cols = [c for c in df.columns
                  if c not in ([date_col, target_col] + group_cols)]
    if other_cols and group_cols:
        fill_map = df.groupby(group_cols)[other_cols].first()
        result = result.merge(fill_map, on=group_cols, how="left", suffixes=("", "_orig"))
    elif other_cols and not group_cols:
        for c in other_cols:
            if c not in result.columns:
                result[c] = df[c].iloc[0]

    return result[[c for c in df.columns if c in result.columns]]


# ── Outlier treatment ─────────────────────────────────────────────────────

def _apply_outlier_treatment(
    df: "pd.DataFrame",
    date_col: str,
    target_col: str,
    group_col: str | None,
    outlier_cfg: dict,
    notes: "list | None" = None,
) -> "pd.DataFrame":
    """
    Apply outlier treatment per SKU before training.

    Strategies:
      leave           — no change
      winsorize_sigma — clip to mean ± n_sigma × std
      winsorize_pct   — clip to [percentile%, (100-percentile)%]
      iqr_fence       — clip to Q1 - iqr_k×IQR .. Q3 + iqr_k×IQR
      remove          — replace outliers with NaN then ffill/bfill
      log1p           — log1p transform of the entire series (stabilises variance)

    Per-SKU overrides in outlier_cfg["per_sku_overrides"] take precedence.
    """
    import pandas as pd
    import numpy as np

    global_strategy = outlier_cfg.get("strategy", "leave") if isinstance(outlier_cfg, dict) else "leave"
    per_sku_overrides = outlier_cfg.get("per_sku_overrides", {}) if isinstance(outlier_cfg, dict) else {}
    if global_strategy == "leave" and not per_sku_overrides:
        return df

    df = df.copy()
    groups = [None] if not group_col else df[group_col].unique().tolist()

    def _get(key, default, sku_key=None):
        per_sku_map = outlier_cfg.get(f"per_sku_{key}", {}) if isinstance(outlier_cfg, dict) else {}
        if sku_key and str(sku_key) in per_sku_map:
            return per_sku_map[str(sku_key)]
        return outlier_cfg.get(key, default) if isinstance(outlier_cfg, dict) else default

    for g in groups:
        mask = pd.Series(True, index=df.index) if g is None else (df[group_col] == g)
        sku_key = g

        overrides = outlier_cfg.get("per_sku_overrides", {}) if isinstance(outlier_cfg, dict) else {}
        strategy = overrides.get(str(sku_key), global_strategy) if sku_key is not None else global_strategy

        if strategy == "leave":
            continue

        vals = pd.to_numeric(df.loc[mask, target_col], errors="coerce")
        clean = vals.dropna()
        if len(clean) < 4:
            continue

        try:
            if strategy == "winsorize_sigma":
                n_sigma = _get("n_sigma", 3.0, sku_key)
                mu, sigma = clean.mean(), clean.std()
                if sigma > 0:
                    df.loc[mask, target_col] = vals.clip(mu - n_sigma * sigma, mu + n_sigma * sigma)

            elif strategy == "winsorize_pct":
                pct = _get("percentile", 1.0, sku_key)
                lo = clean.quantile(pct / 100)
                hi = clean.quantile(1 - pct / 100)
                df.loc[mask, target_col] = vals.clip(lo, hi)

            elif strategy == "iqr_fence":
                iqr_k = _get("iqr_k", 1.5, sku_key)
                Q1, Q3 = clean.quantile(0.25), clean.quantile(0.75)
                IQR = Q3 - Q1
                if IQR > 0:
                    df.loc[mask, target_col] = vals.clip(Q1 - iqr_k * IQR, Q3 + iqr_k * IQR)

            elif strategy == "remove":
                # Use 3×IQR to identify, then interpolate
                Q1, Q3 = clean.quantile(0.25), clean.quantile(0.75)
                IQR = Q3 - Q1
                if IQR > 0:
                    lo, hi = Q1 - 3 * IQR, Q3 + 3 * IQR
                    outlier_mask = mask & ((pd.to_numeric(df[target_col], errors="coerce") < lo) |
                                          (pd.to_numeric(df[target_col], errors="coerce") > hi))
                    df.loc[outlier_mask, target_col] = np.nan
                    df.loc[mask, target_col] = (
                        df.loc[mask, target_col]
                          .interpolate(method="linear")
                          .ffill()
                          .bfill()
                    )

            elif strategy == "log1p":
                clipped = vals.clip(lower=0)
                df.loc[mask, target_col] = np.log1p(clipped)

        except Exception as e:
            # The user picked this strategy in the wizard and the config screen
            # still says it is active — silence here means raw outliers reach
            # the model while the UI claims they were handled.
            log.warning(f"Outlier treatment failed for SKU={g}: {e}")
            _note(notes, "PREP_OUTLIER_TREATMENT_FAILED", sku=_group_label(g), strategy=strategy)

    return df


# ── Manual spike exclusions ───────────────────────────────────────────────

def _apply_spike_edits(
    df: "pd.DataFrame",
    date_col: str,
    target_col: str,
    group_cols: list,
    tenant_id: str,
    session_id: str,
    dataset_id: "str | None",
    notes: "list | None" = None,
) -> "pd.DataFrame":
    """Apply the periods a person marked as one-offs (the `spike_edits` ledger).

    The uploaded file is never touched: this edits the in-memory copy the engine
    trains on, replacing each excluded observation by the median of its
    neighbours (`forecasting_core.data.spike_edits`). With no marks on the
    dataset nothing happens at all, so a tenant that never used the feature gets
    exactly the data it always did.

    What it did is recorded twice: per mark in `spike_edit_applications` (the
    lineage the SKU view reads) and per product as a run finding, so the results
    screen says that people's edits sit behind this forecast. A mark that matched
    no data is reported too, never swallowed.
    """
    if not dataset_id:
        return df
    try:
        from backend.inventory import spike_edit_service
        marks = spike_edit_service.active_for_dataset(tenant_id, dataset_id)
        if not marks:
            return df
        from forecasting_core.data.spike_edits import (
            STATUS_APPLIED, apply_spike_exclusions, summarize_by_sku,
        )
        df, report = apply_spike_exclusions(df, date_col, target_col, group_cols, marks)
        spike_edit_service.record_applications(tenant_id, session_id, report)
    except Exception as e:
        # The ledger holds what a person decided about their own history; a run
        # that quietly ignored it would train on the very spike they removed.
        log.warning(f"Spike exclusions failed for session={session_id}: {e}")
        _note(notes, "PREP_SPIKE_EDITS_FAILED", "warning")
        return df
    for entry in summarize_by_sku(report):
        if entry["points_treated"] > 0:
            _note(notes, "PREP_SPIKE_EDITS_APPLIED", "info",
                  sku=entry["sku"], n_points=entry["points_treated"],
                  n_marks=entry["exclusions"],
                  original_total=round(entry["original_total"], 2),
                  replacement_total=round(entry["replacement_total"], 2))
        if entry["unmatched"] > 0:
            _note(notes, "PREP_SPIKE_EDITS_UNMATCHED", "warning",
                  sku=entry["sku"], n_marks=entry["unmatched"])
    return df


# ── Remediations the user picked at the gate ───────────────────────────────
#
# Every option `forecasting_core.data.gate` offers is applied by exactly one of
# the helpers below, and `REMEDIATION_STEPS` is the map the gate's `applied_by`
# key points at. A test walks the catalogue and asserts each option lands here:
# an option that changes nothing is worse than no option, because the user
# believes they made a decision.

def _apply_date_format(df: "pd.DataFrame", date_col: str, dayfirst: bool,
                       notes: "list | None" = None) -> "pd.DataFrame":
    """Parse `03/04/2026` the way the user says their ERP writes it.

    Left to pandas this is a coin flip that never lands loudly: read day-first
    data month-first and every observation moves to another week, weekly
    seasonality — the strongest signal in distributor demand — is gone, and the
    run finishes with ordinary-looking metrics on a forecast built from a
    shuffled calendar.
    """
    import pandas as pd

    if not date_col or date_col not in df.columns:
        return df
    parsed = pd.to_datetime(df[date_col], dayfirst=dayfirst, errors="coerce")
    n_ok = int(parsed.notna().sum())
    if not n_ok:
        return df
    out = df.copy()
    out[date_col] = parsed
    _note(notes, "PREP_DATE_FORMAT_APPLIED", n_rows=n_ok,
          column=date_col, dayfirst=dayfirst)
    return out


def _apply_determined_date_order(df: "pd.DataFrame", date_col: str,
                                 notes: "list | None" = None) -> "pd.DataFrame":
    """Apply the only reading a `dd/mm/yyyy` column can have, when there is one.

    No user decision is involved: the file itself rules one order out. Silent by
    design for month-first, which is already pandas' default — writing a prep
    note there would tell the buyer we changed something we did not.
    """
    from forecasting_core.data.gate import (
        DATE_ORDER_DAY_FIRST, detect_determined_date_order,
    )

    if not date_col or date_col not in df.columns:
        return df
    if detect_determined_date_order(df, date_col) != DATE_ORDER_DAY_FIRST:
        return df
    return _apply_date_format(df, date_col, dayfirst=True, notes=notes)


def _apply_excel_serial_dates(df: "pd.DataFrame", col: str,
                              notes: "list | None" = None) -> "pd.DataFrame":
    """Turn Excel's day-count (45000) back into a date (2023-03-15)."""
    import pandas as pd

    from forecasting_core.data.gate import EXCEL_EPOCH

    if not col or col not in df.columns:
        return df
    try:
        parsed = pd.to_datetime(pd.to_numeric(df[col], errors="coerce"),
                                unit="D", origin=EXCEL_EPOCH, errors="coerce")
    except Exception:
        return df
    n_ok = int(parsed.notna().sum())
    if not n_ok:
        return df
    out = df.copy()
    out[col] = parsed
    _note(notes, "PREP_EXCEL_SERIAL_CONVERTED", n_rows=n_ok, column=col)
    return out


def _drop_out_of_range_dates(df: "pd.DataFrame", date_col: str,
                             notes: "list | None" = None) -> "pd.DataFrame":
    """Remove the 1900 and 2099 rows the user chose to drop.

    Their real cost is not the lost row: one of them stretches the series span
    past the gap-fill cap, so gap filling is abandoned for that whole product —
    which used to happen on its own, in a log line.
    """
    import pandas as pd

    from forecasting_core.data.gate import MAX_PLAUSIBLE_FUTURE_DAYS, MIN_PLAUSIBLE_YEAR

    if not date_col or date_col not in df.columns:
        return df
    dates = pd.to_datetime(df[date_col], errors="coerce")
    lo = pd.Timestamp(year=MIN_PLAUSIBLE_YEAR, month=1, day=1)
    hi = pd.Timestamp.now().normalize() + pd.Timedelta(days=MAX_PLAUSIBLE_FUTURE_DAYS)
    bad = dates.notna() & ((dates < lo) | (dates > hi))
    n = int(bad.sum())
    if not n:
        return df
    _note(notes, "PREP_OUT_OF_RANGE_DATES_DROPPED", n_rows=n, column=date_col)
    return df.loc[~bad].copy()


def _apply_non_numeric_policy(df: "pd.DataFrame", target_col: str, mode: str,
                              notes: "list | None" = None,
                              unknown: "list | None" = None) -> "pd.DataFrame":
    """`$10`, `10 kg`, `N/D`, `-` in the quantity column.

    Coerced to NaN and dropped further downstream without a word — the user's
    file said something and the product silently decided it said nothing.

    `unknown`: dropped rows are appended to it — see `_apply_null_target_policy`.
    """
    import pandas as pd

    if not target_col or target_col not in df.columns:
        return df
    if mode not in ("strip", "zero", "drop"):
        return df
    col = df[target_col]
    if pd.api.types.is_numeric_dtype(col):
        return df

    text = col.astype(str).str.strip()
    direct = pd.to_numeric(text.str.replace(",", ".", regex=False), errors="coerce")
    bad = direct.isna() & col.notna() & (text != "")
    n = int(bad.sum())
    if not n:
        return df

    out = df.copy()
    if mode == "strip":
        cleaned = pd.to_numeric(
            text.str.replace(r"[^0-9,.\-]", "", regex=True)
                .str.replace(",", ".", regex=False),
            errors="coerce",
        )
        recovered = int((bad & cleaned.notna()).sum())
        out[target_col] = direct.where(~bad, cleaned)
        _note(notes, "PREP_NON_NUMERIC_STRIPPED", n_rows=n, n_recovered=recovered,
              column=target_col)
    elif mode == "zero":
        out[target_col] = direct.where(~bad, 0.0)
        _note(notes, "PREP_NON_NUMERIC_AS_ZERO", n_rows=n, column=target_col)
    else:  # drop
        if unknown is not None:
            unknown.append(df.loc[bad].copy())
        out = df.loc[~bad].copy()
        out[target_col] = pd.to_numeric(
            out[target_col].astype(str).str.strip().str.replace(",", ".", regex=False),
            errors="coerce",
        )
        _note(notes, "PREP_NON_NUMERIC_ROWS_DROPPED", n_rows=n, column=target_col)
    return out


def _apply_null_target_policy(df: "pd.DataFrame", target_col: str, mode: str,
                              notes: "list | None" = None,
                              unknown: "list | None" = None) -> "pd.DataFrame":
    """Empty quantity cells — a different question from unreadable text.

    `unknown`: the rows dropped here are appended to it. The engine completes
    each product's calendar with demand 0 on the days it has no row; a day the
    user dropped for an empty quantity must reach it as UNKNOWN, or completion
    writes back the very 0 the user declined (see `_unknown_demand_frame`).
    """
    import pandas as pd

    if not target_col or target_col not in df.columns or mode not in ("zero", "drop"):
        return df
    values = pd.to_numeric(df[target_col], errors="coerce")
    missing = values.isna()
    n = int(missing.sum())
    if not n:
        return df
    if mode == "zero":
        out = df.copy()
        out[target_col] = values.fillna(0.0)
        _note(notes, "PREP_NULL_TARGET_AS_ZERO", n_rows=n, column=target_col)
        return out
    if unknown is not None:
        unknown.append(df.loc[missing].copy())
    out = df.loc[~missing].copy()
    _note(notes, "PREP_NULL_TARGET_ROWS_DROPPED", n_rows=n, column=target_col)
    return out


def _identity_norm(values: "pd.Series") -> "pd.Series":
    """The spelling-insensitive form `_unify_group_values` groups codes by."""
    return values.astype(str).str.strip().str.casefold().str.replace(r"\s+", " ", regex=True)


def _follow_unified_keys(unknown: "pd.DataFrame", before: "pd.DataFrame",
                         after: "pd.DataFrame", group_cols: "list | str | None"
                         ) -> "pd.DataFrame":
    """Re-key rows set aside before `_unify_group_values` ran the way it re-keyed
    the frame: `sku-1` dropped earlier must still name the product `SKU-1`."""
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    out = unknown.copy()
    for col in (group_cols or []):
        if col not in out.columns or col not in before.columns or col not in after.columns:
            continue
        lookup = dict(zip(_identity_norm(before[col]), after[col].loc[before.index]))
        out[col] = _identity_norm(out[col]).map(lookup).fillna(out[col])
    return out


def _unknown_demand_frame(parts: list, date_col: str,
                          group_cols: "list | str | None") -> "pd.DataFrame | None":
    """(series keys, date) of the rows dropped for an empty or unreadable
    quantity, in the shape the engine's calendar completion reads."""
    import pandas as pd

    if not parts:
        return None
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    rows = pd.concat(parts, ignore_index=True)
    cols = [c for c in (group_cols or []) if c in rows.columns]
    if date_col not in rows.columns:
        return None
    out = rows[cols + [date_col]].copy()
    out[date_col] = pd.to_datetime(out[date_col], errors="coerce")
    out = out.dropna(subset=[date_col])
    return out if len(out) else None


def _unify_group_values(df: "pd.DataFrame", group_cols: "list | str | None",
                        notes: "list | None" = None) -> "pd.DataFrame":
    """Fold `SKU-1`, `sku-1` and `SKU-1 ` back into one product.

    Split, each fragment carries a slice of the history, several fall under the
    trainable minimum and disappear, and the stock the buyer typed against the
    real code matches whichever fragment happened to survive.
    """
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    group_cols = [c for c in (group_cols or []) if c and c in df.columns]
    if not group_cols:
        return df

    out = df.copy()
    total_merged = 0
    for col in group_cols:
        raw = out[col].astype(str)
        norm = _identity_norm(raw)
        # Keep a human-readable label: the most frequent raw spelling wins, so
        # the SKU shown on the semáforo is one the user recognises.
        canonical = (
            raw.groupby(norm).agg(lambda s: s.value_counts().idxmax()).to_dict()
        )
        merged = int((raw != norm.map(canonical)).sum())
        if merged:
            out[col] = norm.map(canonical)
            total_merged += merged
    if total_merged:
        _note(notes, "PREP_SKU_IDENTITY_UNIFIED", n_rows=total_merged,
              columns=",".join(group_cols))
    return out


def _apply_negative_policy(df: "pd.DataFrame", date_col: str, target_col: str,
                           group_cols: "list | str | None", mode: str,
                           notes: "list | None" = None) -> "pd.DataFrame":
    """Returns booked as negative sales — three readings, three different totals.

    Runs BEFORE the duplicates policy on purpose: `net` means "subtract the
    return from the sales of the same day", which only exists while the day's
    rows are still separate. It touches only the (day, product) groups that
    actually contain a negative, so a `keep_last` choice still governs every
    other duplicated day.
    """
    import pandas as pd

    if not target_col or target_col not in df.columns:
        return df
    if mode not in ("net", "zero", "drop"):
        return df
    values = pd.to_numeric(df[target_col], errors="coerce")
    negative = values < 0
    n = int(negative.sum())
    if not n:
        return df

    if mode == "zero":
        out = df.copy()
        out[target_col] = values.where(~negative, 0.0)
        _note(notes, "PREP_NEGATIVES_AS_ZERO", n_rows=n, column=target_col)
        return out

    if mode == "drop":
        out = df.loc[~negative].copy()
        _note(notes, "PREP_NEGATIVES_ROWS_DROPPED", n_rows=n, column=target_col)
        return out

    # net — collapse only the affected (date, series) groups to their sum,
    # floored at zero, and leave every other group untouched.
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    keys = [date_col] + [c for c in (group_cols or []) if c and c in df.columns]
    keys = [k for k in keys if k in df.columns]
    if not keys:
        out = df.copy()
        out[target_col] = values.clip(lower=0)
        _note(notes, "PREP_NEGATIVES_NETTED", n_rows=n, n_periods=0, column=target_col)
        return out

    work = df.copy()
    work[target_col] = values
    marker = work.groupby(keys, sort=False)[target_col].transform(lambda s: (s < 0).any())
    affected = work.loc[marker.fillna(False)]
    untouched = work.loc[~marker.fillna(False)]
    if affected.empty:
        return df

    others = [c for c in work.columns if c not in keys and c != target_col]
    agg = {target_col: "sum"}
    agg.update({c: "first" for c in others})
    collapsed = affected.groupby(keys, as_index=False, sort=False).agg(agg)
    collapsed[target_col] = collapsed[target_col].clip(lower=0)

    out = pd.concat([untouched, collapsed[work.columns.tolist()]], ignore_index=True)
    _note(notes, "PREP_NEGATIVES_NETTED", n_rows=n, n_periods=len(collapsed),
          column=target_col)
    return out[df.columns.tolist()]


def _dedupe_keep_last(df: "pd.DataFrame", date_col: str,
                      group_cols: "list | str | None",
                      notes: "list | None" = None) -> "pd.DataFrame":
    """Keep the last row of each (day, product) — the "these are corrections" reading.

    The opposite of `_collapse_duplicate_periods`, and the reason both exist as
    a CHOICE: summing corrections doubles demand, keeping the last of real
    transactions divides it. Only the user knows which their ERP exports.
    """
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    keys = [date_col] + [c for c in (group_cols or []) if c and c in df.columns]
    keys = [k for k in keys if k in df.columns]
    if not keys:
        return df
    try:
        n_dupes = int(df.duplicated(subset=keys, keep=False).sum())
    except Exception:
        return df
    if not n_dupes:
        return df
    out = df.drop_duplicates(subset=keys, keep="last")
    _note(notes, "PREP_DUPLICATES_KEPT_LAST", n_rows=n_dupes, n_periods=len(out))
    return out.reset_index(drop=True)


def _decumulate(df: "pd.DataFrame", date_col: str, target_col: str,
                group_cols: "list | str | None",
                notes: "list | None" = None) -> "pd.DataFrame":
    """Turn a running month-to-date total back into per-period demand.

    Trained as-is, a cumulative column has a perfect upward trend, fits
    beautifully and predicts that next period beats every period in the
    company's history — forever, and with good-looking accuracy numbers.
    """
    import pandas as pd

    if not target_col or target_col not in df.columns or date_col not in df.columns:
        return df
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    group_cols = [c for c in (group_cols or []) if c and c in df.columns]

    out = df.copy()
    out[date_col] = pd.to_datetime(out[date_col], errors="coerce")
    out[target_col] = pd.to_numeric(out[target_col], errors="coerce")
    out = out.sort_values(([*group_cols] if group_cols else []) + [date_col])

    if group_cols:
        diffed = out.groupby(group_cols, sort=False)[target_col].diff()
    else:
        diffed = out[target_col].diff()

    # The first period of every series has nothing to subtract from. Dropping it
    # is the honest reading — inventing a value would put a fabricated
    # observation at the very start of every product's history.
    keep = diffed.notna()
    n_dropped = int((~keep).sum())
    out = out.loc[keep].copy()
    # A running total that goes DOWN is a return or a counter reset, not
    # negative demand.
    out[target_col] = diffed.loc[keep].clip(lower=0)
    _note(notes, "PREP_CUMULATIVE_DIFFED", n_rows=len(out), n_dropped=n_dropped,
          column=target_col)
    return out.reset_index(drop=True)


# Gate option code → the concrete argument each helper needs. Single source of
# truth for "what does picking this actually do".
_GAP_FILL_BY_OPTION = {
    "gaps_fill_zero": "zero",
    "gaps_forward_fill": "forward",
    "gaps_interpolate": "interpolate",
    "gaps_leave": "leave",
}
_OUTLIER_STRATEGY_BY_OPTION = {
    "outliers_leave": "leave",
    "outliers_clip_iqr": "iqr_fence",
    "outliers_winsorize": "winsorize_sigma",
}


def _effective_remediations(columns_cfg: dict, dataset_id: "str | None", tenant_id: str) -> dict:
    """The gate answers the run obeys: what is remembered on the dataset about
    how its file is written, then the session's own choices (which win)."""
    from backend.datasets.service import stored_format_answers
    own = columns_cfg.get("remediations") or {}
    ds = get_dataset(tenant_id, dataset_id) if dataset_id else None
    return {**stored_format_answers(ds), **(own if isinstance(own, dict) else {})}


def _apply_dot_thousands(df, target_col: str, path: str, choice: "str | None",
                         notes: "list | None" = None):
    """Apply the answer to "is the dot in `1.250` thousands or decimal?".

    A CSV reaches the engine with "1.250" already read as 1.25 (the decimal
    reading is the loader's), so only "thousands" needs work: the column is read
    again as written and ONLY the cells shaped like a thousands group
    (`1.250`, `12.500.000`) lose their dots. The answer is remembered on the
    dataset and meets every later file, so a column that also holds a cell that
    can only be a decimal ("3.50", "0.125") is left alone and said so: those
    cells must not be scaled by an answer given about another file."""
    if choice == "separator_dot_is_decimal":
        return df          # the loader's own reading
    if choice != "separator_dot_is_thousands" or target_col not in df.columns:
        return df
    import pandas as pd
    from backend.dataframes.io import read_column_as_text
    from forecasting_core.data.gate import _ANY_COMMA_DECIMAL, _DOT_DECIMAL, _DOT_THEN_THREE
    raw = read_column_as_text(path, target_col)
    if raw is None or not df.index.isin(raw.index).all():
        log.warning("dot-thousands answer not applied to %r: the file could not be re-read", target_col)
        return df
    text = raw.reindex(df.index).dropna().astype(str).str.strip()
    if text.str.contains(_DOT_DECIMAL).any() or text.str.contains(_ANY_COMMA_DECIMAL).any():
        log.warning("dot-thousands answer not applied to %r: the column also holds decimals", target_col)
        _note(notes, "PREP_NUMBER_FORMAT_DOT_THOUSANDS_REFUSED", "warning", column=target_col)
        return df
    hit = text.str.match(_DOT_THEN_THREE)
    if not hit.any():
        return df
    numeric = pd.to_numeric(text[hit].str.replace(".", "", regex=False), errors="coerce")
    if numeric.isna().any():
        return df
    out = df.copy()
    col = out[target_col].astype(float)
    col.loc[numeric.index] = numeric
    out[target_col] = col
    _note(notes, "PREP_NUMBER_FORMAT_DOT_THOUSANDS", "warning",
          n_rows=int(hit.sum()), column=target_col)
    return out


def _remediation_choices(columns_cfg: dict) -> dict:
    """The user's answers at the gate: {issue_type: option_code}."""
    chosen = columns_cfg.get("remediations") or {}
    return chosen if isinstance(chosen, dict) else {}


# ── Forecast series generation ─────────────────────────────────────────────

def _generate_forecast_series(engine, config: dict) -> dict:
    """
    Build {sku: {model: {"historical": [...], "forecast": [...]}}} from engine results.
    Uses the ML/stat forecasts produced by train(); returns {} if no forecast data.
    """
    import pandas as pd
    from collections import defaultdict

    fc_raw = engine.get_forecast()   # {"rows": [...], "n_skus": N, "horizon": H}
    rows = fc_raw.get("rows", [])
    if not rows:
        return {}

    col_cfg    = config["columns"]
    dt_col     = col_cfg["date"]
    target_col = col_cfg["target"]
    group_keys = [c for c in (col_cfg.get("group_keys") or []) if c]

    df = engine._df.copy() if engine._df is not None else pd.DataFrame()

    # Historical series per forecast key. With two group keys the engine keys
    # its forecast rows via series_key(sku, store) = "sku│store" — build the
    # history keys with the ENGINE'S OWN helper (this module is the one place
    # allowed to import forecasting_core), so history and forecast can never
    # drift onto different key formats.
    from forecasting_core.data.canonical import series_key

    historical_by_sku: dict = {}
    if not df.empty and dt_col in df.columns and target_col in df.columns:
        df[dt_col] = pd.to_datetime(df[dt_col])
        present_keys = [c for c in group_keys if c in df.columns]
        if len(present_keys) >= 2:
            src = (
                (series_key(g[0], g[1]), frame)
                for g, frame in df.groupby(present_keys[:2])
            )
        elif len(present_keys) == 1:
            src = df.groupby(present_keys[0])
        else:
            src = [("__all__", df)]
        for sku, g in src:
            historical_by_sku[str(sku)] = [
                {"date": str(row[dt_col])[:10], "value": round(float(row[target_col]), 4)}
                for _, row in g.sort_values(dt_col).iterrows()
            ]

    # Group forecast rows by (sku, model)
    by_sku_model: dict = defaultdict(list)
    for r in rows:
        by_sku_model[(str(r["sku"]), str(r["model"]))].append(r)

    # Detect quantile column names from any point in the data
    q_keys: list = []
    for pts_list in by_sku_model.values():
        if pts_list:
            q_keys = sorted(
                [k for k in pts_list[0] if k.startswith("q") and k[1:].isdigit()],
                key=lambda k: int(k[1:]),
            )
            break

    result: dict = {}
    for (sku_key, model_name), pts in by_sku_model.items():
        pts_sorted = sorted(pts, key=lambda x: x.get("step", 0))
        forecast_pts = []
        for p in pts_sorted:
            # Resolve lower/upper: prefer explicit lower/upper, fall back to p90 bands
            lo = p.get("lower") if p.get("lower") is not None else p.get("p90_lo")
            hi = p.get("upper") if p.get("upper") is not None else p.get("p90_hi")
            raw_val = float(p["forecast"])
            raw_lo  = float(lo) if lo is not None else None
            raw_hi  = float(hi) if hi is not None else None
            pt: dict = {
                "date":  str(p["date"])[:10],
                "value": round(max(0.0, raw_val), 4),
                "lower": round(max(0.0, raw_lo), 4) if raw_lo is not None else None,
                "upper": round(max(0.0, raw_hi), 4) if raw_hi is not None else None,
            }
            for q_key in q_keys:
                v = p.get(q_key)
                pt[q_key] = round(float(v), 4) if v is not None else None
            forecast_pts.append(pt)
        if sku_key not in result:
            result[sku_key] = {}
        result[sku_key][model_name] = {
            "historical": historical_by_sku.get(sku_key, []),
            "forecast":   forecast_pts,
        }

    return result


# ── Several stores per SKU ─────────────────────────────────────────────────

STOCK_SUMMED_CODE = "PREP_STOCK_SUMMED_ACROSS_STORES"


def _attach_snapshot_stock(tenant_id: str, df, col_cfg: dict, engine_columns) -> "object":
    """Give censored-demand recovery the tenant's recorded stock when the file
    has none.

    The censoring pass (`forecasting_core/data/censoring.py`) can only tell "sold
    nothing" from "had nothing to sell" with a stock series, and it used to run
    only when the user MAPPED a stock column. Most sales files have none, yet
    the tenant often holds the history anyway in `inventory_snapshots`. Here
    that history becomes one company-wide level per (SKU, day) in the column
    `SNAPSHOT_STOCK_COLUMN`, and the engine is pointed at it.

    Rules, each one a refusal to invent evidence:
      * a mapped stock column always wins — this never runs over the file's own;
      * only a day WITH a snapshot carries a level; every other day is NaN, and
        the censoring pass never judges a NaN day a stockout;
      * a SKU is out of stock only when the company-wide sum is <= 0 (see
        `inventory.service.company_stock_by_day`);
      * daily files only. A weekly or monthly row's date is a bucket label, and
        which days it spans is a convention the file does not state; reading
        the label day's snapshot as the whole bucket's stock would lift a week
        because one morning was empty.

    The decision itself is `inventory.snapshot_stock.stock_from_snapshots`,
    shared with the pre-training gate so the wizard announces what the run does.

    Called AFTER the stores are summed: the level is already company-wide, and
    summing it across store rows would multiply it. Returns the frame (the same
    object when nothing was attached). Never fails a run: the recovery is a
    correction, and without it the run trains exactly as it did before.
    """
    if df is None or len(df) == 0:
        return df
    if (col_cfg.get("inventory") or "").strip():
        return df
    group_col = _primary_group_col(col_cfg)
    date_col = col_cfg.get("date")
    if not group_col or group_col not in df.columns or date_col not in df.columns:
        return df
    try:
        from forecasting_core.data.censoring import SNAPSHOT_STOCK_COLUMN
        # The same decision the pre-training gate announces to the user.
        from backend.inventory.snapshot_stock import stock_from_snapshots

        out = stock_from_snapshots(tenant_id, df, group_col, date_col)
        if out is None:
            return df
        engine_columns.inventory = SNAPSHOT_STOCK_COLUMN
        log.info(
            "Censored-demand recovery reads stock from %d inventory snapshot "
            "row(s) (no stock column mapped)",
            int(out[SNAPSHOT_STOCK_COLUMN].notna().sum()),
        )
        return out
    except Exception as e:  # noqa: BLE001 - a correction, never a failed run
        log.warning(f"Reading stock snapshots for censoring failed (non-fatal): {e}")
        return df


def _store_col(col_cfg: dict):
    """The mapped store column (the second series key), or None."""
    keys = _group_cols(col_cfg)
    return keys[1] if len(keys) >= 2 else None


def _note_stock_summed(report: "dict | None", notes: "list | None" = None) -> None:
    """Say that the stock of multi-store SKUs is the sum of the stores.

    The stock sync used to take the latest ROW per SKU — one store's shelf —
    and the purchase then covered every store's demand against it. It now sums
    each store's latest reading; a store with no reading adds nothing, and the
    reader is told how many (SKU, store) pairs that was, because their stock is
    understated by exactly what those shelves hold.
    """
    if not report or not report.get("n_skus"):
        return
    has_gaps = bool(report.get("missing_pairs"))
    _note(notes, STOCK_SUMMED_CODE, "warning" if has_gaps else "info",
          n_skus=int(report["n_skus"]), n_stores=int(report.get("n_stores") or 0),
          missing_pairs=int(report.get("missing_pairs") or 0),
          n_skus_with_missing=int(report.get("n_skus_with_missing") or 0))

def _sum_stores_before_training(df, col_cfg: dict, canonical_mapping: dict,
                                notes: "list | None" = None):
    """Forecast each SKU on its total when the file has several stores per SKU.

    The engine keys every forecast by the bare SKU. Trained on
    `group_keys=[sku, store]` it did not produce per-store forecasts — it
    produced ONE store's number (the last one written) as the SKU forecast,
    statistical models fitted on the stores' rows interleaved, and the history
    came back empty. Nothing errored. The SKU total is what single-store tenants
    already get, and the backend's share mode splits it across warehouses.

    Mutates `col_cfg["group_keys"]` to the SKU alone, so the config stored with
    the run (and its lineage) says what was trained. Returns `(df, record)`;
    `record` is None when nothing was summed — one store per SKU, no store
    column — and the frame is then the same object it was.
    """
    keys = _group_cols(col_cfg)
    if df is None or len(keys) < 2:
        return df, None
    from forecasting_core.data.store_rollup import (
        STORE_ROLLUP_CODE, rollup_stores_canonical,
    )
    out, info = rollup_stores_canonical(
        df, date_col=col_cfg["date"], target_col=col_cfg["target"],
        sku_col=keys[0], store_col=keys[1],
        canonical_mapping=canonical_mapping,
    )
    if not info.applied:
        return df, None
    col_cfg["group_keys"] = [keys[0]]
    record = info.as_dict()
    log.warning(
        "Summed demand across %d stores into one series per SKU for %d SKU(s) "
        "(%d sold in several stores) — forecasts are per SKU, not per store.",
        info.n_stores, info.n_skus, info.n_skus_multi_store,
    )
    if notes is not None:
        notes.append({
            "error_id": STORE_ROLLUP_CODE, "severity": "warning", "layer": "data_prep",
            "message": (f"Stores summed before training: {info.n_stores} stores, "
                        f"{info.n_skus} SKUs. Forecasts are per SKU; each "
                        f"warehouse gets its configured share of the total."),
            "context": {"n_stores": info.n_stores, "n_skus": info.n_skus,
                        "n_skus_multi_store": info.n_skus_multi_store,
                        "n_missing_target_cells": info.n_missing_target_cells},
            "suggestions": [],
        })
    return out, record


# ── Excluded-SKU transparency ──────────────────────────────────────────────

def _store_data_through(df, col_cfg: dict) -> dict:
    """{store: ISO date of its newest sales row}, empty when no store is mapped.

    Stored on the training result so per-warehouse freshness ("this warehouse
    has not reported sales in N days") is one small JSON read, not a re-read of
    the sales file on every page view. Diagnostics only: never fails a run.
    """
    try:
        import pandas as pd
        keys = _group_cols(col_cfg)
        date_col = col_cfg.get("date")
        if df is None or len(keys) < 2 or keys[1] not in df.columns or date_col not in df.columns:
            return {}
        newest = pd.to_datetime(df[date_col], errors="coerce").groupby(df[keys[1]]).max()
        return {str(store): ts.date().isoformat()
                for store, ts in newest.items() if pd.notna(ts)}
    except Exception as e:  # noqa: BLE001 - freshness detail, not worth a failed run
        log.warning(f"Per-store data-through computation failed (non-fatal): {e}")
        return {}


def _correct_data_through(tenant_id: str, session_id: str, df, col_cfg: dict) -> None:
    """Write the newest sale date of `df` into this session's inspection
    (`profile.stats.date_max`). Diagnostics only: never fails a run."""
    try:
        import pandas as pd
        date_col = col_cfg.get("date")
        if df is None or not date_col or date_col not in df.columns:
            return
        newest = pd.to_datetime(df[date_col], errors="coerce").max()
        if pd.isna(newest):
            return
        inspection = session_store.get_field(tenant_id, session_id, "inspection") or {}
        stats = ((inspection.setdefault("profile", {}) or {}).setdefault("stats", {}))
        stats["date_max"] = newest.date().isoformat()
        session_store.set_field(tenant_id, session_id, "inspection", inspection)
    except Exception as e:  # noqa: BLE001 - freshness detail, not worth a failed run
        log.warning(f"Correcting the re-forecast's data-through date failed (non-fatal): {e}")


def _compute_excluded_skus(df, group_col, forecasts: dict, min_history: int) -> list[dict]:
    """
    SKUs that were uploaded but did NOT make it into the forecast — so the UI can
    tell the user *which* products were left out and *why*, instead of silently
    dropping them (the #1 source of "I uploaded 5 SKUs and only 3 showed up").

    Reason is derived from row count: the engine drops series shorter than
    min_history (can't be forecast reliably); anything else that's missing is
    flagged generically as "no_forecast".
    """
    if df is None or not group_col or group_col not in getattr(df, "columns", []):
        return []
    forecast_keys = set(forecasts.keys())
    excluded: list[dict] = []
    for sku, g in df.groupby(group_col):
        sku = str(sku)
        if sku in forecast_keys:
            continue
        n = int(len(g))
        if n < min_history:
            # `reason` is the stable code the frontend renders from; `detail` is
            # its English fallback, kept for a client that does not know the
            # code. It used to be the only field and it was Spanish, so /inventario
            # listed excluded products in Spanish under an English heading.
            excluded.append({
                "sku": sku, "n_rows": n, "reason": "insufficient_history",
                "min_history": int(min_history),
                "detail": f"Only {n} rows of history (at least {min_history} are needed)",
            })
        else:
            excluded.append({
                "sku": sku, "n_rows": n, "reason": "no_forecast",
                "detail": "No reliable forecast could be produced for this product",
            })
    return excluded


# ── Run warnings ───────────────────────────────────────────────────────────

# One finding per SKU would put thousands of near-identical rows in the
# payload. They are grouped by code, so the cap is on distinct codes.
MAX_WARNING_CODES = 20
MAX_WARNING_SAMPLES = 5
# Adjustments a burst notice carries (one line each on screen).
MAX_NOTICE_ADJUSTMENTS = 20


def _collect_run_warnings(engine, prep_notes: "list | None" = None) -> dict:
    """Group the validation layers' findings so the UI can show them.

    The layers run in WARNING mode and never abort a run, so before this the
    only trace was the server log. TARGET_FEATURE_LEAKAGE is the one that
    matters most: it yields a near-perfect score on a forecast that is
    worthless, which the user has no way to diagnose alone.

    Codes stay English (`error_id`); the frontend renders the Spanish.
    """
    try:
        raw = engine.get_run_warnings()
    except Exception as exc:  # never let a reporting detail fail a good run
        log.warning(f"Could not collect run warnings: {exc}")
        raw = {"validation": [], "corrections": []}

    # The prep helpers in this module rewrite the user's data before the engine
    # ever sees it (transactions summed, infinities voided, gap fill abandoned),
    # so their notes belong in the same list as the engine's own findings.
    findings = list(raw.get("validation") or []) + list(prep_notes or [])

    grouped: dict[str, dict] = {}
    for f in findings:
        code = f.get("error_id") or "UNKNOWN"
        entry = grouped.get(code)
        if entry is None:
            if len(grouped) >= MAX_WARNING_CODES:
                continue
            entry = grouped[code] = {
                "code": code,
                "severity": f.get("severity") or "warning",
                "layer": f.get("layer") or "",
                "count": 0,
                "samples": [],
            }
        entry["count"] += 1
        # An error anywhere in the group outranks a warning.
        if f.get("severity") == "error":
            entry["severity"] = "error"
        if len(entry["samples"]) < MAX_WARNING_SAMPLES:
            entry["samples"].append({
                "message": f.get("message") or "",
                "context": f.get("context") or {},
                "suggestions": (f.get("suggestions") or [])[:3],
            })

    # `action` is the stable code the UI renders Spanish from; `description` is
    # the engine's English and survives only as the fallback for an action with
    # no copy yet. `n_skus` is what the sentence needs to name a number, and the
    # SKU list itself is dropped — it can run to thousands.
    #
    # `n_skus` prefers the producer's OWN count over the length of the sample
    # list. Reports that carry both (censored demand, for one) truncate
    # `skus_affected` to the first 20 for payload size while still stating the
    # real total, so measuring the truncated list would tell a tenant whose
    # whole catalogue was touched that 20 SKUs were.
    #
    # The counts a correction chose to publish travel too. A sentence that can
    # say "47 buckets, +312 units" is a different thing to a buyer than one that
    # can only say "we adjusted some numbers" — and for a correction that
    # REWRITES the user's own sales figures, the difference is whether they can
    # reconcile our output against their file at all.
    _COUNT_KEYS = ("n_recovered", "n_flagged", "units_recovered", "n_rows", "n_periods",
                   "n_runs", "units_removed")
    # Numbers a notice names that are NOT a sign it rewrote anything (a flagged
    # forward-buy peak that was left alone, units put back into a valley): they
    # travel, but do not rank the notice with the corrections that changed values.
    _INFO_KEYS = ("n_pending_days", "n_pending_runs", "excess_units", "units_restored")
    mapped = [
        {
            "action": c.get("action") or "",
            "description": c.get("description") or "",
            "n_skus": (
                c.get("n_skus_affected")
                if c.get("n_skus_affected") is not None
                else len(c.get("skus_affected") or [])
            ),
            **{k: c[k] for k in _COUNT_KEYS if c.get(k) is not None},
            **{k: c[k] for k in _INFO_KEYS if c.get(k) is not None},
            # Where the stock that judged a stockout came from: the user's own
            # mapped column ("file") or the recorded snapshots ("snapshots").
            # A buyer reconciling against the file needs to know the evidence
            # was not in it.
            **({"inventory_source": c["inventory_source"]}
               if c.get("inventory_source") else {}),
            # Forward-buy bursts: which product and days were lowered (or only
            # flagged), the first few, so the user can check them in the file.
            **({"adjustments": list(c["adjustments"])[:MAX_NOTICE_ADJUSTMENTS]}
               if c.get("adjustments") else {}),
        }
        for c in (raw.get("corrections") or [])
    ]
    # Corrections that CHANGED THE USER'S NUMBERS come first, so the cap can
    # only ever drop the cosmetic ones. A correction reporting how many values
    # it rewrote is by definition one that rewrote values; censored-demand
    # recovery is appended last by the pipeline, and on a run with twenty other
    # corrections the truncation would have silently discarded the single most
    # consequential thing the engine did to the data.
    mapped.sort(key=lambda c: 0 if any(k in c for k in _COUNT_KEYS) else 1)
    if len(mapped) > MAX_WARNING_CODES:
        log.warning(
            "Truncating %d run corrections to %d for the payload; dropped: %s",
            len(mapped), MAX_WARNING_CODES,
            [c["action"] for c in mapped[MAX_WARNING_CODES:]],
        )
    corrections = mapped[:MAX_WARNING_CODES]

    ordered = sorted(
        grouped.values(),
        key=lambda e: (0 if e["severity"] == "error" else 1, -e["count"]),
    )
    return {"validation": ordered, "corrections": corrections}


# ── Progress helpers ───────────────────────────────────────────────────────

# Fine-grained unit updates inside one stage (one SKU trained, ...) can arrive
# many times a second; each stage/message change is always written, but pure
# percentage creep inside a stage is written at most this often.
_PROGRESS_MIN_INTERVAL_S = 0.5


class JobProgress:
    """Reports a training job's real progress: cost-weighted stages, monotonic.

    The weights and the arithmetic live in ForecastingCore
    (``forecasting_core.pipelines.progress``); this class only persists what the
    tracker computes and fans it out to the websocket and the job log.
    """

    def __init__(self, tenant_id: str, session_id: str, job_id: str):
        from forecasting_core.pipelines.progress import JOB_STAGES, ProgressTracker
        self._tenant_id = tenant_id
        self._session_id = session_id
        self._job_id = job_id
        self._last_write = 0.0
        self._last_stage = None
        self._last_message = None
        # Wall-clock seconds per stage for the lineage manifest: the time from
        # a stage's first event to the first event of the next one.
        self._stage_marks: list[tuple[str, float]] = []
        self._tracker = ProgressTracker(JOB_STAGES, self._publish)

    @property
    def percent(self) -> int:
        return int(self._tracker.percent)

    def begin(self, stage: str, message: str) -> None:
        self._tracker.begin(stage, message)

    def finish(self, stage: str, message: str = "") -> None:
        self._tracker.finish(stage, message)

    def drop(self, stage: str) -> None:
        self._tracker.drop(stage)

    def on_engine_event(self, event: dict) -> None:
        """Callback handed to ``ForecastEngine.train(on_progress=...)``."""
        self._tracker.apply(event)

    def stage_timings(self) -> dict:
        """Seconds spent in each stage so far; the last one runs until now."""
        marks = self._stage_marks
        end = _time.monotonic()
        out: dict[str, float] = {}
        for i, (stage, started) in enumerate(marks):
            stopped = marks[i + 1][1] if i + 1 < len(marks) else end
            out[stage] = round(out.get(stage, 0.0) + (stopped - started), 2)
        return out

    def _publish(self, evt: dict) -> None:
        stage, message = evt["stage"], evt.get("message") or ""
        now = _time.monotonic()
        if not self._stage_marks or self._stage_marks[-1][0] != stage:
            self._stage_marks.append((stage, now))
        changed = stage != self._last_stage or message != self._last_message
        if not changed and now - self._last_write < _PROGRESS_MIN_INTERVAL_S:
            return
        self._last_write = now
        self._last_stage, self._last_message = stage, message
        progress = {
            "percent": evt["pct"], "step": stage, "message": message,
            "done": evt.get("done"), "total": evt.get("total"),
        }
        update_progress(self._tenant_id, self._job_id, progress)
        broadcaster.broadcast_sync(self._job_id, {"type": "progress", "job_id": self._job_id, **progress})
        if changed:
            session_store.append_log(
                self._tenant_id, self._session_id, self._job_id,
                f"[{datetime.now(timezone.utc).isoformat()}] [{stage}] {message}",
            )


def _record_training_outcome(
    tenant_id: str, session_id: str, job_id: str, *, failed: bool,
    error: str = "",
) -> None:
    """One activity row per finished training, success or failure.

    Attributed to whoever started the run (`jobs.created_by`), falling back to
    the system user for a scheduled one — so the feed can say "your 03:00
    retrain failed" rather than attributing it to nobody.

    Never raises: this runs in the job worker's own except-block, and losing
    the failure record is bad, but failing the failure handler is worse.
    """
    try:
        from backend.activity.events import record_event
        from backend.training.job_service import get_job
        from backend.sessions.service import get_session

        job = get_job(tenant_id, job_id) or {}
        session = get_session(tenant_id, session_id) or {}
        details = {
            "session_id":   session_id,
            "session_name": session.get("name") or session_id,
        }
        if failed:
            details["started_by"] = job.get("created_by") or "system"
            record_event(
                tenant_id, job.get("created_by") or "system", "training.failed",
                resource=session_id, details=details,
                # The engine's message is English and can be long; it goes in
                # params so the frontend renders its own sentence around it.
                reason="engine_error", reason_params={"detail": (error or "")[:300]},
                status="error",
            )
        else:
            record_event(
                tenant_id, job.get("created_by") or "system", "training.completed",
                resource=session_id, details=details,
            )
    except Exception:  # noqa: BLE001 - see docstring
        log.exception("could not record the training outcome for session=%s", session_id)


# ── Persisted models and re-forecasts ──────────────────────────────────────

def _load_reforecast_artifacts(tenant_id: str, session_id: str):
    """`(parent_session_id, LoadedArtifacts)` for a re-forecast session, else
    `(None, None)`. Every refusal becomes a `TrainingDataError` carrying a
    stable code (`reforecast_<code>`) that the frontend renders."""
    session = get_session(tenant_id, session_id) or {}
    if not session.get("is_reforecast"):
        return None, None
    parent_id = session.get("parent_session_id")
    from forecasting_core.reforecast import ArtifactIntegrityError, load_artifact_set

    from backend.errors import AppError
    from backend.model_registry import service as registry
    try:
        files = registry.load_verified(tenant_id, parent_id)
        return parent_id, load_artifact_set(files)
    except AppError as exc:
        raise TrainingDataError(f"reforecast_{exc.code}") from exc
    except (ArtifactIntegrityError, ValueError) as exc:
        log.error("re-forecast of %s: artifacts of %s unreadable: %s",
                  session_id, parent_id, exc)
        raise TrainingDataError("reforecast_artifact_integrity_failed") from exc


def _run_reforecast(engine, artifacts, prog, tenant_id, session_id, job_id):
    """Forecast from the stored models over the loaded history. The training
    stages do not exist for this run, so the bar drops them and moves on the one
    that does."""
    from forecasting_core.reforecast import ReforecastRefused

    for stage in ("validate", "quality", "assign_models", "features", "ml_training",
                  "global_model", "stat_training", "ensemble", "registry"):
        prog.drop(stage)
    prog.begin("future_forecast",
               "Updating the forecast with the new sales (no retraining)...")
    try:
        result = engine.reforecast(artifacts)
    except ReforecastRefused as exc:
        # The code is the stable part; the parameters say what to change.
        detail = ", ".join(f"{k}={v}" for k, v in sorted(exc.params.items()))
        session_store.append_log(
            tenant_id, session_id, job_id,
            f"[{datetime.now(timezone.utc).isoformat()}] [reforecast] refused: "
            f"{exc.code} {detail}".strip())
        raise TrainingDataError(f"reforecast_{exc.code}") from exc
    prog.finish("future_forecast")
    return result


_MAX_REFORECAST_STATUSES = 200


def _reforecast_payload(result, parent_session_id: str) -> dict:
    """What a re-forecast did, for the results screen: counts for everything,
    detail only for what was NOT a plain state update."""
    unusual = [s.to_dict() for s in result.statuses if s.mode != "updated"]
    return {
        "parent_session_id": parent_session_id,
        "parent_run_id": result.parent_run_id,
        "horizon": result.horizon,
        "summary": result.summary,
        "exceptions": unusual[:_MAX_REFORECAST_STATUSES],
        "exceptions_truncated": max(0, len(unusual) - _MAX_REFORECAST_STATUSES),
        "new_series": result.new_series,
    }


def _reforecast_lineage(tenant_id: str, parent_session_id: str, result) -> dict:
    from backend.model_registry import reforecast_service as rf
    from backend.model_registry import service as registry
    return {
        "parent_dataset_hash": rf._trained_dataset_hash(tenant_id, parent_session_id),
        "artifacts_used": registry.manifest_summary(tenant_id, parent_session_id),
        "summary": result.summary,
        "parent_run_id": result.parent_run_id,
    }


def _persist_models(tenant_id: str, session_id: str, engine, parent_session_id):
    """Store this run's models (a full training) or register the parent's
    (a re-forecast); returns the summaries for the manifest, `[]` on failure.

    Never fails the run: the forecast is already saved. It is not silent either:
    a session without stored models reports `no_artifacts` from the status
    endpoint, so the re-forecast action simply is not offered, and this logs at
    ERROR."""
    from backend.db.connection import execute
    from backend.model_registry import service as registry
    try:
        if parent_session_id:
            registry.inherit_artifacts(tenant_id, session_id, parent_session_id)
        else:
            artifact_set = engine.export_artifacts()
            registry.save_artifact_set(tenant_id, session_id, artifact_set.files)
            # The age re-forecasts inherit: when these models were FITTED.
            execute(
                "UPDATE sessions SET last_full_refit_at = NOW() "
                "WHERE id = %s AND tenant_id = %s", (session_id, tenant_id))
        return registry.manifest_summary(tenant_id, session_id)
    except Exception:  # noqa: BLE001
        log.exception("could not persist the models of session=%s", session_id)
        return []


# ── Main training entry point ──────────────────────────────────────────────

def run_training_job(tenant_id: str, session_id: str, job_id: str) -> None:
    log.info(f"Runner starting job={job_id} session={session_id} tenant={tenant_id}")
    # The session follows the job into RUNNING. Without this the only statuses
    # a session ever reached were QUEUED and then COMPLETED/FAILED: the whole
    # training — minutes of it — was reported as "En cola" on /historial, the
    # public `/train` status endpoint never emitted the RUNNING its own docs
    # promise, and every guard written against session=RUNNING was dead code.
    # Best-effort on purpose: a failure to label the run must not stop it.
    try:
        force_status(tenant_id, session_id, "RUNNING", "train")
    except Exception:
        log.exception("could not mark session %s RUNNING", session_id)
    # Stress-test shim: when MOCK_TRAINING=1 (only honored under testing_mode), skip the
    # heavy ML and simulate a fast job so the queue/worker/concurrency machinery can be
    # saturated without waiting on real LightGBM/XGBoost/Prophet fits. Default off.
    from backend.config import settings as _settings
    if _settings.testing_mode and os.getenv("MOCK_TRAINING") == "1":
        _time.sleep(random.uniform(0.05, 0.25))
        mark_completed(tenant_id, job_id)
        try:
            force_status(tenant_id, session_id, "COMPLETED", "results")
        except Exception:
            pass
        log.info(f"[MOCK_TRAINING] job {job_id} completed (no ML)")
        return
    prog = None
    try:
        prog = JobProgress(tenant_id, session_id, job_id)
        prog.begin("init", "Building engine config...")
        config = build_engine_config(tenant_id, session_id)

        # A re-forecast session loads its parent's verified models instead of
        # fitting new ones. Done first so a missing or tampered artifact fails
        # the job before any data is read, with a code the frontend can render.
        reforecast_parent_id, reforecast_artifacts = _load_reforecast_artifacts(
            tenant_id, session_id)

        prog.begin("load", "Loading dataset...")
        from forecasting_core.engine import ForecastEngine
        engine = ForecastEngine.from_dict(config)
        engine.load_data(config["data"]["path"])

        gap_fill = config.pop("_gap_fill", "leave")
        outlier_cfg = config.pop("_outlier_config", {})
        schema_version = config.pop("_schema_version", "legacy")
        canonical_mapping = config.pop("_canonical_mapping", {})

        remediations = config.pop("_remediations", {}) or {}

        col_cfg = config["columns"]

        # Neutralize infinities BEFORE gap fill and outlier treatment. A
        # corrupted quantity ("1e309", an overflowing formula) parses as a
        # valid float(inf) that is neither NaN nor an outlier, so it survives
        # every later step and turns that SKU's metrics into inf/NaN. Turning
        # it into NaN hands it to the missing-data machinery that already
        # exists instead of inventing a second policy for it. The validator
        # reports the count; the pipeline runs in WARNING mode and only logs,
        # so the data has to be made safe here.
        prep_notes: list = []
        # Rows dropped for an empty or unreadable quantity, handed to the
        # engine as unknown days (see _apply_null_target_policy).
        unknown_parts: list = []
        # Checked here, not in family_service: the fan-out decides the grain
        # before any job exists, and this is the first point that both owns a
        # findings channel and knows what this session actually trained at.
        _note_granularity_fallback(
            (session_store.get_field(tenant_id, session_id, "forecast_cfg") or {})
            .get("user_granularity"),
            (get_session(tenant_id, session_id) or {}).get("granularity"),
            prep_notes,
        )
        if engine._df is not None:
            date_col, target_col = col_cfg["date"], col_cfg["target"]
            group_cols = _group_cols(col_cfg)   # EVERY series key — see _group_cols.

            # ── The gate's answers, applied in the only order that is coherent.
            # Dates are settled before anything reads them; the quantity column
            # is made numeric before anything measures it; identity is unified
            # before anything groups by it; and `net` runs before the duplicates
            # policy because netting a return against a day's sales only exists
            # while that day's rows are still separate.

            # 1 — how to read an ambiguous date
            if remediations.get("ambiguous_date_format") in (
                    "date_format_day_first", "date_format_month_first"):
                engine._df = _apply_date_format(
                    engine._df, date_col,
                    dayfirst=remediations["ambiguous_date_format"] == "date_format_day_first",
                    notes=prep_notes,
                )
            else:
                # 1b — a date order that is NOT in doubt still has to be applied.
                # The gate only asks when both readings are possible; a column
                # with a day past the 12th can only be day-first, and pandas'
                # default (month-first) would drop precisely those rows.
                engine._df = _apply_determined_date_order(
                    engine._df, date_col, prep_notes,
                )
            # 2 — an Excel serial column the user confirmed is a date
            if remediations.get("excel_serial_dates") == "excel_serial_as_date":
                engine._df = _apply_excel_serial_dates(engine._df, date_col, prep_notes)
            # 3 — impossible dates
            if remediations.get("out_of_range_dates") == "out_of_range_dates_drop":
                engine._df = _drop_out_of_range_dates(engine._df, date_col, prep_notes)

            # 4 — how to read `1,234`. BEFORE the infinity guard: that one calls
            # pd.to_numeric and would turn every "10,5" into NaN, so the
            # quantities would be silently emptied rather than read.
            engine._df = _apply_dot_thousands(
                engine._df, target_col, config["data"]["path"],
                remediations.get("ambiguous_dot_thousands"), notes=prep_notes)
            engine._df = _coerce_decimal_comma(
                engine._df, target_col=target_col, notes=prep_notes,
                convention={
                    "separator_comma_is_thousands": "thousands",
                    "separator_comma_is_decimal": "decimal",
                }.get(remediations.get("ambiguous_number_format")),
            )
            # 5 — text where a quantity belongs
            engine._df = _apply_non_numeric_policy(
                engine._df, target_col,
                mode={
                    "non_numeric_strip_symbols": "strip",
                    "non_numeric_as_zero": "zero",
                    "non_numeric_drop_rows": "drop",
                }.get(remediations.get("non_numeric_target"), ""),
                notes=prep_notes, unknown=unknown_parts,
            )
            engine._df = _neutralize_infinities(
                engine._df, target_col=target_col, notes=prep_notes,
            )
            # 6 — empty quantity cells
            engine._df = _apply_null_target_policy(
                engine._df, target_col,
                mode={
                    "null_target_as_zero": "zero",
                    "null_target_drop_rows": "drop",
                }.get(remediations.get("null_target"), ""),
                notes=prep_notes, unknown=unknown_parts,
            )
            # 7 — `SKU-1` vs `sku-1 `
            if remediations.get("inconsistent_sku_identity") == "sku_identity_unify":
                before_unify = engine._df
                engine._df = _unify_group_values(engine._df, group_cols, prep_notes)
                unknown_parts = [
                    _follow_unified_keys(part, before_unify, engine._df, group_cols)
                    for part in unknown_parts
                ]
            engine.unknown_demand = _unknown_demand_frame(
                unknown_parts, date_col, group_cols)
            # 8 — returns booked as negative sales
            engine._df = _apply_negative_policy(
                engine._df, date_col, target_col, group_cols,
                mode={
                    "negatives_net_into_period": "net",
                    "negatives_as_zero": "zero",
                    "negatives_drop_rows": "drop",
                }.get(remediations.get("negative_target"), ""),
                notes=prep_notes,
            )
            # 9 — one row per sale, or one row per day. Summing stays the
            # default for sessions configured before the gate existed: it is
            # what they already ran with, and changing it silently would be the
            # exact defect this whole change is against.
            duplicates_choice = remediations.get("duplicates") or "duplicates_sum"
            if duplicates_choice == "duplicates_keep_last":
                engine._df = _dedupe_keep_last(
                    engine._df, date_col, group_cols, prep_notes)
            else:
                engine._df = _collapse_duplicate_periods(
                    engine._df, date_col=date_col, target_col=target_col,
                    group_cols=group_cols, notes=prep_notes,
                )
            # 10 — a running month-to-date total
            if remediations.get("cumulative_demand") == "cumulative_to_periodic":
                engine._df = _decumulate(
                    engine._df, date_col, target_col, group_cols, prep_notes)
            # 10b — periods a person marked as one-offs. After the numbers are
            # clean and one row per period, and BEFORE the canonical aliases are
            # copied below, so the inventory sync reads the same history the
            # model trains on.
            engine._df = _apply_spike_edits(
                engine._df, date_col, target_col, group_cols,
                tenant_id, session_id,
                (get_session(tenant_id, session_id) or {}).get("dataset_id"),
                prep_notes,
            )

        # For canonical_v1 sessions: enrich the DataFrame with canonical column
        # aliases + defaults (adds 'sku', 'date', 'demand', 'store', etc.).
        # AFTER the remediations, not before: an alias is a COPY of the mapped
        # column, so building it first would hand the inventory sync and every
        # canonical consumer the quantities the user just chose to correct.
        if schema_version == "canonical_v1" and canonical_mapping and engine._df is not None:
            try:
                from forecasting_core.data.canonical import apply_canonical_defaults
                engine._df = apply_canonical_defaults(engine._df, canonical_mapping)
                log.info("Applied canonical defaults to dataset (canonical_v1 session)")
            except Exception as e:
                log.warning(f"Canonical defaults application failed (non-fatal): {e}")

        # 11 — calendar gaps. The gate's answer wins over the wizard's dropdown
        # when the user was actually asked; otherwise the session's own setting
        # stands.
        gap_fill = _GAP_FILL_BY_OPTION.get(
            remediations.get("dataset_wide_gap"), gap_fill)
        if not (gap_fill and gap_fill != "leave" and engine._df is not None):
            prog.drop("gap_fill")
        if gap_fill and gap_fill != "leave" and engine._df is not None:
            prog.begin("gap_fill", f"Filling missing dates (strategy: {gap_fill})...")
            engine._df = _apply_gap_fill(
                engine._df,
                date_col=col_cfg["date"],
                target_col=col_cfg["target"],
                group_cols=_group_cols(col_cfg),
                strategy=gap_fill,
                notes=prep_notes,
            )

        # 12 — extreme values. Advisory at the gate, so this only fires when the
        # user actively picked something.
        if remediations.get("outliers") in _OUTLIER_STRATEGY_BY_OPTION:
            outlier_cfg = {
                **(outlier_cfg if isinstance(outlier_cfg, dict) else {}),
                "strategy": _OUTLIER_STRATEGY_BY_OPTION[remediations["outliers"]],
            }
        strategy = outlier_cfg.get("strategy", "leave") if isinstance(outlier_cfg, dict) else "leave"
        if not (strategy and strategy != "leave" and engine._df is not None):
            prog.drop("outliers")
        if strategy and strategy != "leave" and engine._df is not None:
            prog.begin("outliers", f"Applying outlier treatment (strategy: {strategy})...")
            engine._df = _apply_outlier_treatment(
                engine._df,
                date_col=col_cfg["date"],
                target_col=col_cfg["target"],
                group_col=_primary_group_col(col_cfg),
                outlier_cfg=outlier_cfg,
                notes=prep_notes,
            )

        prog.begin("sync", "Syncing inventory from the dataset...")
        stock_report: dict = {}
        if engine._df is not None:
            try:
                from backend.inventory.service import sync_stock_from_dataset
                n_synced = sync_stock_from_dataset(
                    tenant_id, engine._df,
                    group_col=_primary_group_col(col_cfg),
                    date_col=col_cfg["date"],
                    # Without the mapping the sync cannot tell an inventory
                    # column the user mapped from the 0 that
                    # apply_canonical_defaults broadcasts into every session.
                    canonical_mapping=canonical_mapping,
                    # Several stores per SKU: the SKU's stock is the sum of
                    # each store's latest reading, not one store's last row.
                    store_col=_store_col(col_cfg),
                    report=stock_report,
                )
                if n_synced:
                    log.info(f"Synced inventory stock for {n_synced} SKU(s) from uploaded dataset")
                _note_stock_summed(stock_report, prep_notes)
            except HTTPException:
                # A plan-limit breach (e.g. max_skus) must fail the job with a
                # clear reason — swallowing it here as "non-fatal" like a real
                # sync bug would report the job as a silent success while
                # quietly capping how many SKUs got synced. Falls through to
                # the outer except below, which calls mark_failed with this
                # exception's message and marks the session FAILED.
                raise
            except Exception as e:
                log.warning(f"Inventory stock sync failed (non-fatal): {e}")

        # 13 — several stores per SKU. Per-store freshness is read FIRST, while
        # the store column still exists; then each SKU is summed to one series,
        # because the engine forecasts one series per SKU (see the helper).
        # Before the quality check and routing, so both judge the series the
        # models will actually train on. Not wrapped as non-fatal: a rollup
        # that fails its own units-in == units-out check must fail the run.
        store_data_through = _store_data_through(engine._df, col_cfg)
        if reforecast_artifacts is not None:
            # A re-forecast copies its parent's inspection, whose date_max is the
            # PARENT's last sale. The point of a re-forecast is newer sales, so
            # that date is corrected to the data this run actually reads — the
            # freshness badge and "Datos: ventas al ..." read it.
            _correct_data_through(tenant_id, session_id, engine._df, col_cfg)
        engine._df, store_rollup = _sum_stores_before_training(
            engine._df, col_cfg, canonical_mapping, prep_notes)
        if store_rollup is not None:
            engine._config.columns.group_keys = list(col_cfg["group_keys"])

        prog.begin("inspect", "Running data quality check...")
        dq_report = engine.get_data_quality_report()

        prog.begin("routing", "Computing model routing...")
        routing = engine.get_routing_plan()

        # No stock column in the file: the tenant's recorded stock snapshots
        # stand in for it, so stockout days stop reading as demand collapses.
        # After the store rollup (the level is company-wide) and after the
        # quality check and routing (they judge the file, not this helper).
        engine._df = _attach_snapshot_stock(
            tenant_id, engine._df, col_cfg, engine._config.columns)

        # The engine reports its own stages and per-SKU units; they fold into
        # this job's plan, so the bar moves with real work done.
        reforecast_result = None
        if reforecast_artifacts is not None:
            reforecast_result = _run_reforecast(
                engine, reforecast_artifacts, prog, tenant_id, session_id, job_id)
        else:
            engine.train(on_progress=prog.on_engine_event)

        prog.begin("results", "Collecting metrics...")
        metrics = engine.get_metrics()

        # Not one SKU-model pair survived. That is a DATA problem (series too
        # short, all-zero demand, one row per SKU), not an engine crash, so it
        # must fail with something the user can act on — this used to escape as
        # a raw KeyError('model') rendered verbatim as "El entrenamiento falló:
        # 'model'".
        if not metrics.get("rows"):
            raise TrainingDataError("no_models_trained")

        # Diagnostics only: keeps this run's per-model accuracy comparable
        # against the tenant's other sessions (docs/stability.md, "no
        # registro de métricas de entrenamiento"). Must never fail training.
        try:
            from backend.training.metrics_history import record_training_metrics
            # A re-forecast measured nothing new: its metrics are the parent's.
            # Recording them again would show a fit that never happened.
            if reforecast_result is None:
                record_training_metrics(tenant_id, session_id, metrics.get("by_model") or {})
        except Exception as e:
            log.warning(f"Recording training metrics history failed (non-fatal): {e}")

        inventory = engine.get_inventory_report()

        prog.begin("saving", "Saving results...")
        result_payload = {
            "job_id": job_id,
            "run_id": engine._run_id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "metrics": metrics,
            "inventory": inventory,
            # Cumulative demand-uncertainty bands per SKU. The reorder point
            # reads these instead of rebuilding a sigma and re-applying z; empty
            # for runs whose champion models cannot supply them, and the
            # consumer falls back on its own.
            "demand_risk": engine.get_demand_risk(),
            # Fill rate, stockouts and inventory the forecast would have
            # produced, simulated over real past demand against a naive-forecast
            # policy. The metric a distributor can check against experience,
            # unlike WAPE.
            "policy_backtest": engine.get_policy_backtest(),
            "routing": routing,
            "data_quality": dq_report,
            "warnings": _collect_run_warnings(engine, prep_notes),
            "config": config,
            # Newest sales date per store/warehouse (empty without a store
            # column): the read side of per-warehouse freshness.
            "store_data_through": store_data_through,
        }
        if store_rollup is not None:
            # A multi-store file was summed to one series per SKU before
            # training: the forecasts are per SKU, NOT per store.
            result_payload["store_rollup"] = store_rollup
        if reforecast_result is not None:
            result_payload["reforecast"] = _reforecast_payload(
                reforecast_result, reforecast_parent_id)
        session_store.set_training_result(tenant_id, session_id, result_payload)

        prog.begin("forecast", "Generating forecast series...")
        forecasts: dict = {}
        try:
            forecasts = _generate_forecast_series(engine, config)
        except Exception as e:
            log.warning(f"Forecast series generation failed (non-fatal): {e}")
        if forecasts:
            # SAVING them is not optional. It used to share the try above, so a
            # save the database refused (killed for memory, 2026-11-03) was
            # logged as a warning and the job still ended COMPLETED with no
            # forecasts stored: a run that looked fine and fed the semáforo
            # nothing. Retried; when it still cannot be saved the job fails
            # and says why.
            _save_forecasts(tenant_id, session_id, forecasts)
            log.info(f"Saved forecast series for {len(forecasts)} SKUs")
        else:
            log.info("No forecast data available to save")

        # Transparency: record uploaded SKUs that did NOT make it into the forecast
        # (e.g. dropped for insufficient history) so the UI can surface them instead
        # of letting them silently vanish from the inventory view.
        try:
            excluded = _compute_excluded_skus(
                engine._df, _primary_group_col(col_cfg), forecasts,
                min_history=int(config.get("training", {}).get("min_history", 20)),
            )
            if excluded:
                result_payload["excluded_skus"] = excluded
                session_store.set_training_result(tenant_id, session_id, result_payload)
                log.info(f"Recorded {len(excluded)} excluded SKU(s) for session {session_id}")
        except Exception as e:
            log.warning(f"Excluded-SKU computation failed (non-fatal): {e}")

        prog.begin("indexing", "Indexing session for AI analyst...")
        try:
            from backend.ai import rag as _rag
            from backend.training.job_service import get_job as _get_job
            _job       = _get_job(tenant_id, job_id) or {}
            _user_id   = _job.get("created_by") or "system"
            _sess      = get_session(tenant_id, session_id) or {}
            _sess_name = _sess.get("name") or session_id
            inspection = session_store.get_field(tenant_id, session_id, "inspection") or {}
            n = _rag.index_session(
                tenant_id=tenant_id,
                session_id=session_id,
                result=result_payload,
                inspection=inspection,
                forecasts=forecasts,
                user_id=_user_id,
                session_name=_sess_name,
            )
            log.info(f"RAG: indexed {n} vectors for session {session_id} user {_user_id}")
        except Exception as e:
            log.warning(f"RAG indexing failed (non-fatal): {e}")

        # Save binary artifacts to disk
        prog.begin("artifacts", "Saving model artifacts...")
        from backend.storage import paths
        artifact_path = paths.artifacts_dir(tenant_id, session_id)
        artifact_path.mkdir(parents=True, exist_ok=True)
        try:
            engine.export_config(str(artifact_path / "session_config.json"))
        except Exception as e:
            log.warning(f"Config export failed: {e}")

        model_artifacts = _persist_models(
            tenant_id, session_id, engine, reforecast_parent_id)

        mark_completed(tenant_id, job_id)
        force_status(tenant_id, session_id, "COMPLETED", "results")
        from backend.lineage.manifest import save_manifest
        save_manifest(
            tenant_id, session_id, job_id, outcome="COMPLETED",
            result=result_payload, forecasts=forecasts,
            stage_timings=prog.stage_timings(),
            artifacts=model_artifacts,
            reforecast=(_reforecast_lineage(
                tenant_id, reforecast_parent_id, reforecast_result)
                if reforecast_result is not None else None),
        )
        fire_webhooks(tenant_id, "job.completed", {"job_id": job_id, "session_id": session_id})
        broadcaster.broadcast_sync(job_id, {"type": "completed", "job_id": job_id})
        log.info(f"Job {job_id} completed successfully")
        _record_training_outcome(tenant_id, session_id, job_id, failed=False)

    except Exception as exc:
        error_msg = str(exc)
        log.error(f"Job {job_id} failed: {error_msg}", exc_info=True)
        mark_failed(tenant_id, job_id, error_msg)
        # Same shape as `recover_orphaned_jobs` and the cancel path: the job row
        # is FAILED either way, and a second failure while writing the session's
        # status must not swallow the notification, the webhook and the
        # broadcast below — that would leave whoever is watching the progress
        # bar waiting on a run that already died.
        try:
            force_status(tenant_id, session_id, "FAILED")
        except Exception:
            log.exception(
                "job %s failed and session %s could NOT be moved off RUNNING",
                job_id, session_id,
            )
        # The user has to be told. `force_status(FAILED)` above takes this
        # session out of `resolve_active_session`, so every screen that reads
        # the active session goes quiet — and for a SCHEDULED run there is
        # nobody watching a progress bar to see it happen. Until this line the
        # only trace was a log file the tenant cannot read.
        _record_training_outcome(tenant_id, session_id, job_id, failed=True,
                                 error=error_msg)
        from backend.lineage.manifest import save_manifest
        save_manifest(
            tenant_id, session_id, job_id, outcome="FAILED", error=error_msg,
            stage_timings=prog.stage_timings() if prog is not None else {},
        )
        code = public_failure_code(exc)
        fire_webhooks(tenant_id, "job.failed", {"job_id": job_id, "session_id": session_id, "error": code})
        broadcaster.broadcast_sync(job_id, {
            "type": "failed",
            "job_id": job_id,
            "error": code,
        })
