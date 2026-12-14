"""
Censored demand recovery — what the shelf recorded is not what the market wanted.

A sales file records what was SOLD. On a day the SKU was out of stock, what was
sold is a lower bound on what was demanded, and on a day it was out of stock
from open to close, the recorded zero means "we could not sell", not "nobody
wanted it". Trained on that, a model learns the stockout as a demand collapse
and forecasts the SKU down — so it gets reordered less, stocks out again, and
the次 forecast is lower still. The error feeds itself, and every symptom of it
(a fast-mover that keeps sliding down the semáforo) looks like normal decline.

This module marks the affected buckets and lifts them back to what demand
plausibly was.

What it needs, and what it refuses to do without
------------------------------------------------
Historical inventory. Nothing else in the file can distinguish "sold zero" from
"had none to sell". The canonical schema broadcasts `inventory = 0` into every
session where the user did NOT map an inventory column, so a naive `inventory
== 0` test would flag the entire dataset as censored and inflate every forecast.
The recovery therefore runs only when the caller passes a column the user
actually mapped, and `recover_censored_demand` is a no-op otherwise. A silent
no-op is the right failure here: inventing demand from evidence we do not have
would be worse than the bias we are correcting.

Method
------
For each flagged bucket, demand is estimated from the series' own uncensored
behaviour — a trailing level (median of recent uncensored buckets) times the
series' day-of-week shape — and the observation is raised to that estimate. It
is never lowered: the units that DID sell are a fact, and the estimate is only
evidence about the units that could not.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from forecasting_core.data.bursts import BurstReport

log = logging.getLogger(__name__)

# Trailing window (in buckets) used to estimate the level a censored bucket
# would have had. Long enough to be stable, short enough to track a real trend.
LEVEL_WINDOW = 28

# A series needs at least this many uncensored buckets before its own history
# can say anything about what a censored bucket should have been. Below it, the
# bucket is flagged for transparency but left untouched.
#
# Two weeks, because that is where the method's own parts become estimable: the
# day-of-week shape needs two observations per weekday to exist at all, so on a
# shorter series the estimate silently degenerates to a bare median — a number
# that would still be produced, and still be published as recovered demand.
MIN_UNCENSORED = 14

# Cap on how far a single observation may be lifted, as a multiple of the
# estimated level. Without it, one mis-flagged bucket in a spiky series can be
# raised to an outlier that then drives the whole forecast.
MAX_LIFT_FACTOR = 3.0

CENSORED_FLAG = "demand_censored"

# The column the backend fills from `inventory_snapshots` when the session mapped
# no stock column of its own. Passing it as `inventory_col` marks the source as
# "snapshots" and makes the pass drop the column afterwards.
SNAPSHOT_STOCK_COLUMN = "__stock_from_snapshots"

# Where the stock that judged each bucket came from.
SOURCE_FILE = "file"
SOURCE_SNAPSHOTS = "snapshots"


@dataclass
class CensoringReport:
    """What was found and what was changed — never just logged."""
    inventory_column: Optional[str] = None
    # SOURCE_FILE (a column the user mapped), SOURCE_SNAPSHOTS (the tenant's
    # recorded stock history) or None (no stock evidence at all).
    inventory_source: Optional[str] = None
    n_rows: int = 0
    n_flagged: int = 0
    n_recovered: int = 0
    units_recovered: float = 0.0
    skus_affected: List[str] = field(default_factory=list)
    skipped_reason: Optional[str] = None
    # The no-stock-data pass over the SKUs this report could not judge; set by
    # pipeline.clean_history. Reported as its own notice, never merged in here.
    suspected: Optional["SuspectedStockoutReport"] = None
    # The forward-buy burst pass (data/bursts.py), set by the same caller.
    bursts: Optional["BurstReport"] = None

    def to_dict(self) -> dict:
        return {
            "action": "censored_demand_recovered",
            # A plain-English sentence, not decoration. Consumers fall back to
            # `description` when they have no localized copy for the action, and
            # an empty string there renders as a blank bullet — a UI claiming
            # something was changed and then refusing to say what. That is the
            # worst possible outcome for a correction that REWRITES the user's
            # own sales figures.
            "description": (
                f"Recovered {self.n_recovered} stockout-censored observation(s) "
                f"across {len(self.skus_affected)} SKU(s), raising demand by "
                f"{self.units_recovered:.1f} unit(s) in total."
                if self.n_recovered else
                f"Flagged {self.n_flagged} stockout observation(s); none were "
                f"altered."
            ) + (
                " Stock levels were read from the recorded inventory snapshots."
                if self.inventory_source == SOURCE_SNAPSHOTS else ""
            ),
            "inventory_column": self.inventory_column,
            "inventory_source": self.inventory_source,
            "n_rows": self.n_rows,
            "n_flagged": self.n_flagged,
            "n_recovered": self.n_recovered,
            "units_recovered": round(float(self.units_recovered), 2),
            "skus_affected": self.skus_affected[:20],
            "n_skus_affected": len(self.skus_affected),
            "skipped_reason": self.skipped_reason,
        }

    @property
    def changed_anything(self) -> bool:
        return self.n_recovered > 0


def _dow_shape(dates: pd.Series, values: pd.Series) -> Dict[int, float]:
    """
    Day-of-week multipliers from uncensored buckets only.

    Uses the seasonal SHAPE of the whole series rather than a trailing window:
    a weekly profile is stable and needs the whole history to be estimated at
    all, while the LEVEL — the part that actually drifts — is estimated from the
    trailing window instead.
    """
    if values.empty:
        return {}
    overall = float(np.median(values))
    if overall <= 0:
        return {}
    shape: Dict[int, float] = {}
    for dow, group in values.groupby(dates.dt.dayofweek):
        if len(group) >= 2:
            shape[int(dow)] = float(np.median(group)) / overall
    return shape


def _lift_series(
    recovered: pd.Series,
    series_demand: pd.Series,
    series_dates: pd.Series,
    series_censored: pd.Series,
    *,
    level_window: int,
    min_uncensored: int,
) -> tuple[int, float]:
    """Raise one series' censored buckets to its trailing level x weekday shape.

    `series_*` share one index, in date order; `recovered` is the whole frame's
    float demand and is written in place. Returns (buckets lifted, units added).
    Shared by the stock-based recovery and the suspected-stockout pass so the
    two can never estimate a missing day differently.
    """
    clean = series_demand[~series_censored].dropna()
    if len(clean) < min_uncensored:
        # Not enough honest history to say what the missing days held. The
        # rows stay flagged so the user can see them; nothing is invented.
        return 0, 0.0

    shape = _dow_shape(series_dates[~series_censored].loc[clean.index], clean)
    fallback_level = float(np.median(clean))

    # Trailing level: censored buckets are excluded from the window and the
    # window is shifted, so an estimate never uses the bucket it is
    # estimating nor any bucket after it.
    masked = series_demand.where(~series_censored)
    level = (masked.shift(1)
                   .rolling(level_window, min_periods=max(2, min_uncensored // 2))
                   .median())

    changed = 0
    units = 0.0
    order = series_demand.index
    for position in order[series_censored.to_numpy()]:
        base = level.get(position, np.nan)
        if not np.isfinite(base) or base <= 0:
            base = fallback_level
        factor = shape.get(int(series_dates.loc[position].dayofweek), 1.0)
        estimate = float(base) * float(factor)
        observed = float(series_demand.loc[position] or 0.0)
        # Never below what actually sold, never a runaway above the level.
        lifted = min(max(observed, estimate), float(base) * MAX_LIFT_FACTOR)
        if lifted > observed:
            recovered.loc[position] = lifted
            units += lifted - observed
            changed += 1
    return changed, units


def recover_censored_demand(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_col: Optional[str],
    inventory_col: Optional[str],
    *,
    level_window: int = LEVEL_WINDOW,
    min_uncensored: int = MIN_UNCENSORED,
) -> tuple[pd.DataFrame, CensoringReport]:
    """
    Lift stockout-truncated observations back to plausible demand.

    Args:
        inventory_col: Column holding end-of-bucket stock. MUST be a column the
                       user actually mapped, or `SNAPSHOT_STOCK_COLUMN` filled
                       from the recorded snapshots (NaN where none exists) —
                       see the module docstring for why passing the canonical
                       default is a bug, not a shortcut.

    Returns:
        (frame, report). The frame gains a `demand_censored` flag column so the
        rest of the pipeline (and the UI) can see which observations are
        estimates rather than measurements. `SNAPSHOT_STOCK_COLUMN` never
        survives the call, whatever the outcome.
    """
    from_snapshots = inventory_col == SNAPSHOT_STOCK_COLUMN
    out, report = _recover(
        df, date_col, target_col, group_col, inventory_col,
        level_window=level_window, min_uncensored=min_uncensored,
    )
    if inventory_col:
        report.inventory_source = SOURCE_SNAPSHOTS if from_snapshots else SOURCE_FILE
    if from_snapshots:
        # The column name is internal; the report names the source instead.
        report.inventory_column = None
        if SNAPSHOT_STOCK_COLUMN in out.columns:
            out = out.drop(columns=[SNAPSHOT_STOCK_COLUMN])
    return out, report


def _recover(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_col: Optional[str],
    inventory_col: Optional[str],
    *,
    level_window: int,
    min_uncensored: int,
) -> tuple[pd.DataFrame, CensoringReport]:
    report = CensoringReport(inventory_column=inventory_col, n_rows=len(df))

    if not inventory_col:
        report.skipped_reason = "no_inventory_column_mapped"
        return df, report
    if inventory_col not in df.columns:
        report.skipped_reason = "inventory_column_missing"
        return df, report
    if target_col not in df.columns or date_col not in df.columns:
        report.skipped_reason = "columns_missing"
        return df, report

    out = df.copy()
    inventory = pd.to_numeric(out[inventory_col], errors="coerce")
    demand = pd.to_numeric(out[target_col], errors="coerce")

    if inventory.notna().sum() == 0:
        report.skipped_reason = "inventory_all_missing"
        return df, report
    # An inventory column that never moves off zero is the canonical default
    # broadcast into an unmapped session, not a warehouse that is permanently
    # empty. Treating it as evidence would flag every row in the dataset.
    if float(np.nanmax(inventory.to_numpy())) <= 0:
        report.skipped_reason = "inventory_never_positive"
        return df, report

    censored = (inventory <= 0) & inventory.notna()
    out[CENSORED_FLAG] = censored.astype(int)
    report.n_flagged = int(censored.sum())
    if report.n_flagged == 0:
        return out, report

    dates = pd.to_datetime(out[date_col])
    groups = (out[group_col].astype(str) if group_col and group_col in out.columns
              else pd.Series(["__all__"] * len(out), index=out.index))

    # Float on purpose: an estimate is fractional, and a file of whole units
    # parses as int64. pandas 3 refuses to put 30.14 into an int64 column
    # (it used to upcast with a warning), and that refusal failed every
    # daily and monthly training of a real account on 2026-12-02.
    recovered = demand.astype(float)
    affected: List[str] = []

    for key, idx in groups.groupby(groups).groups.items():
        idx = pd.Index(idx)
        order = dates.loc[idx].sort_values().index
        series_demand = demand.loc[order]
        series_dates = dates.loc[order]
        series_censored = censored.loc[order]

        changed_here, units = _lift_series(
            recovered, series_demand, series_dates, series_censored,
            level_window=level_window, min_uncensored=min_uncensored,
        )
        if changed_here:
            affected.append(str(key))
            report.n_recovered += changed_here
            report.units_recovered += units

    out[target_col] = recovered
    report.skus_affected = affected
    if report.n_recovered:
        log.info(
            "Censored demand: lifted %d of %d stockout buckets across %d SKU(s), "
            "+%.1f units",
            report.n_recovered, report.n_flagged, len(affected), report.units_recovered,
        )
    return out, report


# ---------------------------------------------------------------------------
# Suspected stockouts — when there is no stock data at all
# ---------------------------------------------------------------------------
#
# Without a stock column the recovery above has no evidence and stands down,
# and that silence used to be the whole story: ten stockout days just before
# the forecast origin were learned as a demand collapse and took a steady
# 50-a-day seller's forecast 28-52 % low (supply-chain audit, scenario S1).
#
# One pattern is evidence on its own: a run of consecutive zeros in a series
# that almost never sells zero. If a SKU sells nothing on a fraction p0 of its
# days, a given day starts a run of k zeros with probability about
# (1 - p0) p0^k, so a history of n days holds about
#
#     (n - k + 1) (1 - p0) p0^k
#
# such runs by chance alone. Only when that EXPECTED NUMBER over the whole
# history is below 1 % is "the shelf was empty" a far better explanation than
# "nobody wanted it", and the run is treated as a stockout: lifted with the
# same level x weekday estimate and the same cap the stock-based recovery uses.
# Testing each run on its own (p0^k < 1 %) is not the same question: a year of
# a slow mover holds hundreds of chances for a short run, and that per-run test
# lifted most stockout-free Poisson SKUs selling 0.7-2 a day.
#
# A run is lifted only while it is short enough to still be a stockout the
# recovery can vouch for. Past SUSPECTED_MAX_RUN_DAYS days
# (SUSPECTED_MAX_TRAILING_RUN_DAYS for a run that reaches the end of the
# history, where no later sale shows the product came back) it is as likely a
# discontinued product or a supply failure as a shelf briefly empty, and
# inventing weeks of sales for a dead product is worse than leaving it: such
# runs are REPORTED, never lifted. The caps are in DAYS and converted to each
# series' own buckets (a weekly series: 4 weeks interior; a trailing cap that
# converts to fewer buckets than SUSPECTED_MIN_RUN — weekly and monthly — lifts
# no trailing run at all; per-cadence table in `_run_caps`).
#
# What it deliberately does not touch:
# * a SKU with usable stock data — the stock is the evidence there;
# * zeros before the first sale — the product was not on sale yet;
# * a series that often sells nothing — p0 is high, so no run is unlikely
#   enough (and its median level is 0, so there is nothing to lift it to).

# Shortest run of zeros that can be a suspected stockout.
SUSPECTED_MIN_RUN = 3
# A run is suspected when the number of runs that long expected by chance over
# the SKU's whole history is below this.
SUSPECTED_CHANCE_RUNS = 0.01
# Longest run that is lifted, in days: four weeks. A longer stockout would be
# estimated from a level the run itself has emptied.
SUSPECTED_MAX_RUN_DAYS = 28
# Longest run reaching the end of the history that is lifted, in days — about
# one replenishment cycle. Nothing after it shows the product is still sold.
SUSPECTED_MAX_TRAILING_RUN_DAYS = 14


@dataclass
class SuspectedStockoutReport:
    """Zero runs read as stockouts without stock data — said, never just logged."""
    n_flagged: int = 0
    n_recovered: int = 0
    n_runs: int = 0
    units_recovered: float = 0.0
    skus_affected: List[str] = field(default_factory=list)
    skipped_reason: Optional[str] = None
    # Suspected runs too long to lift: possibly discontinued, or a stockout
    # longer than the estimate can vouch for. Reported, never altered.
    n_long_runs: int = 0
    long_run_days: int = 0
    long_run_skus: List[str] = field(default_factory=list)

    def long_runs_dict(self) -> dict:
        """The notice for the runs left alone because they were too long."""
        return {
            "action": "suspected_discontinued",
            "description": (
                f"{self.long_run_days} day(s) in {self.n_long_runs} run(s) of "
                f"consecutive zero sales across {len(self.long_run_skus)} SKU(s) "
                f"are too long to read as an ordinary stockout: possibly "
                f"discontinued, or out of stock for a long time. Left as zero."
            ),
            "n_flagged": self.long_run_days,
            "skus_affected": self.long_run_skus[:20],
            "n_skus_affected": len(self.long_run_skus),
        }

    def to_dict(self) -> dict:
        return {
            "action": "suspected_stockouts_recovered",
            "description": (
                f"Read {self.n_recovered} day(s) in {self.n_runs} run(s) of "
                f"consecutive zero sales across {len(self.skus_affected)} SKU(s) "
                f"as suspected stockouts (no stock data), raising demand by "
                f"{self.units_recovered:.1f} unit(s) in total."
                if self.n_recovered else
                f"Flagged {self.n_flagged} day(s) as suspected stockouts; none "
                f"were altered."
            ),
            "n_flagged": self.n_flagged,
            "n_recovered": self.n_recovered,
            "units_recovered": round(float(self.units_recovered), 2),
            "skus_affected": self.skus_affected[:20],
            "n_skus_affected": len(self.skus_affected),
            "skipped_reason": self.skipped_reason,
        }

    @property
    def changed_anything(self) -> bool:
        return self.n_recovered > 0


def _run_caps(dates: pd.Series) -> tuple[int, int]:
    """(interior cap, trailing cap) in this series' buckets, from the day caps.

    Floor division by the median step. The INTERIOR cap never goes below
    SUSPECTED_MIN_RUN (a cap under the minimum run would make every interior
    run unliftable, and a later sale shows the product came back). The
    TRAILING cap does: when the 14 days convert to fewer buckets than the
    minimum run, the shortest run that can be suspected is already longer than
    the cap, so a trailing run is reported, never lifted (fix round 1 ruling;
    with nothing after it to show the product is still sold, three weeks or
    three months of invented sales are the error the cap exists to avoid).
    Per cadence:

        cadence   step   interior                  trailing
        daily      1     28 days                   14 days
        weekly     7     4 weeks (28 days)         0 (14 // 7 = 2 < 3): reported
        monthly   30     3 months (~90 days;       0 (14 // 30 = 0): reported
                         28 // 30 = 0, the floor)

    A trailing cap of 0 reports every suspected trailing run.
    """
    steps = dates.diff().dropna().dt.days
    step = max(1, int(round(float(steps.median())))) if len(steps) else 1
    trailing = SUSPECTED_MAX_TRAILING_RUN_DAYS // step
    return (max(SUSPECTED_MIN_RUN, SUSPECTED_MAX_RUN_DAYS // step),
            trailing if trailing >= SUSPECTED_MIN_RUN else 0)


def _suspected_runs(values: np.ndarray,
                    max_run: int = SUSPECTED_MAX_RUN_DAYS,
                    max_trailing_run: int = SUSPECTED_MAX_TRAILING_RUN_DAYS,
                    ) -> tuple[np.ndarray, np.ndarray]:
    """The zero runs in one series that are suspected stockouts.

    `max_run` / `max_trailing_run`: the length caps in this series' buckets
    (see `_run_caps`); the defaults are the day caps, i.e. a daily series.
    Returns (liftable, too_long): boolean masks over `values`. O(n): one pass
    to find the runs, constant work per run.
    """
    liftable = np.zeros(len(values), dtype=bool)
    too_long = np.zeros(len(values), dtype=bool)
    sold = np.flatnonzero(values > 0)
    if sold.size == 0:
        return liftable, too_long
    first = int(sold[0])
    history = values[first:]
    zero = history <= 0              # NaN compares False: not a zero
    n = int(history.size)
    n_zero = int(zero.sum())
    if n_zero < SUSPECTED_MIN_RUN:
        return liftable, too_long

    # Run boundaries from the edges of the zero mask.
    edges = np.diff(np.r_[0, zero.astype(np.int8), 0])
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)          # exclusive
    for start, end in zip(starts, ends):
        k = int(end - start)
        if k < SUSPECTED_MIN_RUN:
            continue
        n_out = n - k
        if n_out <= 0:
            continue
        # The SKU's own zero rate outside this run, floored at 1/n so a series
        # that never sold zero is not treated as certain to never do so.
        p0 = max((n_zero - k) / n_out, 1.0 / n)
        chance_runs = (n - k + 1) * (1.0 - p0) * p0 ** k
        if chance_runs >= SUSPECTED_CHANCE_RUNS:
            continue
        trailing = end == n
        cap = max_trailing_run if trailing else max_run
        target = too_long if k > cap else liftable
        target[first + start:first + end] = True
    return liftable, too_long


def recover_suspected_stockouts(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_col: Optional[str],
    inventory_col: Optional[str] = "",
    *,
    level_window: int = LEVEL_WINDOW,
    min_uncensored: int = MIN_UNCENSORED,
) -> tuple[pd.DataFrame, SuspectedStockoutReport]:
    """Lift improbable runs of zero sales in SKUs that have no stock data.

    Args:
        inventory_col: the stock column judged by `recover_censored_demand`, or
            "". A SKU with at least one reading in it (and a column that is not
            the canonical all-zero default) is left to that pass.

    Returns:
        (frame, report). Rows are never added or removed.
    """
    report = SuspectedStockoutReport()
    if target_col not in df.columns or date_col not in df.columns or df.empty:
        report.skipped_reason = "columns_missing"
        return df, report

    demand = pd.to_numeric(df[target_col], errors="coerce")
    dates = pd.to_datetime(df[date_col])
    groups = (df[group_col].astype(str) if group_col and group_col in df.columns
              else pd.Series(["__all__"] * len(df), index=df.index))

    # Which SKUs the stock already speaks for.
    with_stock: set = set()
    if inventory_col and inventory_col in df.columns:
        inventory = pd.to_numeric(df[inventory_col], errors="coerce")
        finite = inventory.notna()
        if finite.any() and float(np.nanmax(inventory.to_numpy())) > 0:
            with_stock = set(groups[finite].unique())

    recovered = demand.astype(float)
    affected: List[str] = []
    long_skus: List[str] = []
    for key, idx in groups.groupby(groups).groups.items():
        if key in with_stock:
            continue
        order = dates.loc[pd.Index(idx)].sort_values(kind="mergesort").index
        series_demand = demand.loc[order]
        flags, too_long = _suspected_runs(series_demand.to_numpy(float),
                                          *_run_caps(dates.loc[order]))
        if too_long.any():
            long_skus.append(str(key))
            report.long_run_days += int(too_long.sum())
            report.n_long_runs += int(np.sum(np.diff(np.r_[0, too_long.astype(np.int8)]) == 1))
        if not flags.any():
            continue
        report.n_flagged += int(flags.sum())
        report.n_runs += int(np.sum(np.diff(np.r_[0, flags.astype(np.int8)]) == 1))
        changed, units = _lift_series(
            recovered, series_demand, dates.loc[order],
            pd.Series(flags, index=order),
            level_window=level_window, min_uncensored=min_uncensored,
        )
        if changed:
            affected.append(str(key))
            report.n_recovered += changed
            report.units_recovered += units

    report.skus_affected = affected
    report.long_run_skus = long_skus
    if long_skus:
        log.info(
            "Suspected stockouts (no stock data): %d run(s), %d day(s) across %d "
            "SKU(s) too long to lift — left as zero and reported",
            report.n_long_runs, report.long_run_days, len(long_skus),
        )
    if not report.n_recovered:
        return df, report
    out = df.copy()
    out[target_col] = recovered
    log.info(
        "Suspected stockouts (no stock data): lifted %d of %d day(s) across "
        "%d SKU(s), +%.1f units",
        report.n_recovered, report.n_flagged, len(affected), report.units_recovered,
    )
    return out, report
