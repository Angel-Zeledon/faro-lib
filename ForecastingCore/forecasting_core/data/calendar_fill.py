"""
Calendar completion — a day with no row is a day with no sale.

Most ERP and POS exports list a product only on the days it sold. Trained as it
arrives, such a file lies about every slow mover at once:

* its zero ratio reads 0, so the router calls it regular (or seasonal) and it
  never meets Croston, the model the intermittent-demand route exists for;
* every lag and rolling window is counted in ROWS — "lag 7" is seven sales
  ago, which may be a month;
* the level is the mean of the sale days only, i.e. the forecast assumes it
  sells every day what it sells on the days it sells.

So each series is given a row for every TRADING DAY of the file, from its own
first observation to the file's last date, with demand 0 where it had none.

What counts as a trading day
----------------------------
A date on which at least one series in the file has a row with a quantity. A
date that no product has — a Sunday the shop is closed, a holiday, a lost
export — is not a zero: nobody knows what happened that day, and "nothing
sold" is a claim about the whole catalogue the file does not make. Filling it
would also be the one gap the pre-training gate already asks the user about
(`dataset_wide_gap`).

Deliberately no minimum share of products per date. In a long-tail catalogue
(hundreds of products each selling on a few percent of days) every real
trading day carries only a handful of rows, and a share rule threw most of
them away — and with them most of the completion the slow movers need. The
schema has no marker for adjustment-only or non-sale documents today; if one
is added, those rows should not make a date a trading day.

What is never filled
--------------------
A date the file HAS for that series, with an empty or unreadable quantity.
That demand is unknown, not zero, and whatever the user chose for it at the
gate (drop the rows, or the engine's own default of dropping them) must not be
undone here by writing the 0 they declined. Callers pass those dates as
`unknown`.

Only daily and weekly files are completed. A monthly file's dates do not pin
down a shared calendar the same way (month-start vs month-end exports mix), and
a monthly slow mover rarely skips a whole month in the export.

The other columns on an added row
---------------------------------
* the series keys: the series' own values;
* any column that is an exact copy of the target (the canonical `demand`
  alias): 0, like the target — anything else would be a feature that equals
  the target everywhere but on the added rows;
* any column that is a copy of a series key (the canonical `sku` alias): the
  key value;
* the stock column, when the source had one: carried forward from the series'
  last reading. A product that did not sell kept the stock it had;
* everything else (price, promotion, ...): left empty. Nothing in the file says
  what they were that day.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

CADENCE_DAILY = "daily"
CADENCE_WEEKLY = "weekly"

_DAY = pd.Timedelta(days=1)
_WEEK = pd.Timedelta(days=7)


@dataclass
class CalendarFillReport:
    """How many zero rows were added, so the user can reconcile with the file."""
    cadence: Optional[str] = None
    n_rows_added: int = 0
    skus_affected: List[str] = field(default_factory=list)
    skipped_reason: Optional[str] = None
    n_rows_in: int = 0

    @property
    def growth_factor(self) -> float:
        """Rows out / rows in: how much of what trains is our zeros."""
        if not self.n_rows_in:
            return 1.0
        return (self.n_rows_in + self.n_rows_added) / self.n_rows_in

    def to_dict(self) -> dict:
        return {
            "action": "calendar_completed",
            # English fallback for a consumer with no localized copy; see
            # censoring.CensoringReport.to_dict for why it is never empty.
            "description": (
                f"Added {self.n_rows_added} zero-demand row(s) across "
                f"{len(self.skus_affected)} SKU(s) for trading days on which the "
                f"file had no row for them."
                if self.n_rows_added else
                "No zero-demand rows were added."
            ),
            "cadence": self.cadence,
            "n_rows": int(self.n_rows_added),
            "skus_affected": self.skus_affected[:20],
            "n_skus_affected": len(self.skus_affected),
            "growth_factor": round(self.growth_factor, 4),
            "skipped_reason": self.skipped_reason,
        }

    @property
    def changed_anything(self) -> bool:
        return self.n_rows_added > 0


def _cadence(calendar: pd.DatetimeIndex) -> Optional[str]:
    """`daily`, `weekly` or None, from the file's own trading-day calendar."""
    if len(calendar) < 2:
        return None
    steps = pd.Series(calendar).diff().dropna()
    cadence = steps.median()
    if cadence == _DAY and (steps % _DAY == pd.Timedelta(0)).all():
        return CADENCE_DAILY
    # Every step a whole number of weeks: one shared weekly anchor. Two series
    # exported on different weekdays would otherwise interleave, and filling
    # each one's "missing" weeks with zeros would halve both.
    if cadence == _WEEK and (steps % _WEEK == pd.Timedelta(0)).all():
        return CADENCE_WEEKLY
    return None


def _equal_everywhere(a: pd.Series, b: pd.Series, numeric: bool) -> bool:
    if numeric:
        if not (pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b)):
            return False
        return bool(np.array_equal(a.to_numpy(float), b.to_numpy(float), equal_nan=True))
    return bool((a.astype(str).to_numpy() == b.astype(str).to_numpy()).all())


def _series_dates(df: pd.DataFrame, date_col: str, group_cols: List[str]) -> dict:
    """{series key: sorted datetime64 dates}, keys as `groupby(group_cols)` gives."""
    out = {}
    for key, part in df.groupby(group_cols, sort=False, dropna=False):
        dates = pd.to_datetime(part[date_col], errors="coerce").dropna()
        out[key] = np.unique(dates.to_numpy(dtype="datetime64[ns]"))
    return out


def _trading_calendar(own: dict) -> pd.DatetimeIndex:
    """Dates on which some series has a row."""
    if not own:
        return pd.DatetimeIndex([])
    all_dates = np.concatenate(list(own.values()))
    return pd.DatetimeIndex(np.unique(all_dates))


def _plan(df: pd.DataFrame, date_col: str, group_cols: List[str],
          unknown: Optional[pd.DataFrame], report: CalendarFillReport) -> list:
    """[(series key, missing dates)], and the report's cadence / skip reason."""
    own = _series_dates(df, date_col, group_cols)
    calendar = _trading_calendar(own)
    report.cadence = _cadence(calendar)
    if report.cadence is None:
        report.skipped_reason = "not_daily_or_weekly"
        return []
    excluded: dict = {}
    if unknown is not None and len(unknown):
        absent = [c for c in [*group_cols, date_col] if c not in unknown.columns]
        if absent:
            # The caller could not say WHICH series those days belong to (e.g.
            # the product key is an alias added after the rows were dropped).
            log.warning(
                "Calendar completion: %d unknown-quantity row(s) carry no %s; "
                "they cannot be matched to a series and are not excluded.",
                len(unknown), absent)
        else:
            excluded = _series_dates(unknown, date_col, group_cols)

    calendar_values = calendar.to_numpy(dtype="datetime64[ns]")
    plan = []
    for key, dates in own.items():
        if dates.size == 0:
            continue
        window = calendar_values[calendar_values >= dates[0]]
        missing = np.setdiff1d(window, dates)
        if key in excluded:
            missing = np.setdiff1d(missing, excluded[key])
        if missing.size:
            plan.append((key, missing))
    return plan


def _key_label(key) -> str:
    values = key if isinstance(key, tuple) else (key,)
    return "/".join(str(v) for v in values)


def preview_calendar_completion(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_cols: Sequence[str],
) -> CalendarFillReport:
    """What `complete_calendar` would add, without building a frame.

    Rows with an empty or unreadable quantity are treated as `unknown`, as the
    training path treats them.
    """
    report = CalendarFillReport(n_rows_in=int(len(df)))
    group_cols = [g for g in (group_cols or []) if g and g in df.columns]
    if df.empty or date_col not in df.columns or target_col not in df.columns:
        report.skipped_reason = "columns_missing"
        return report
    if not group_cols:
        return report       # one series: nothing can be missing
    unknown = df.loc[pd.to_numeric(df[target_col], errors="coerce").isna(),
                     [*group_cols, date_col]]
    known = df.drop(index=unknown.index)
    plan = _plan(known, date_col, group_cols, unknown, report)
    report.n_rows_added = int(sum(len(m) for _, m in plan))
    report.skus_affected = [_key_label(k) for k, _ in plan]
    return report


def complete_calendar(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_cols: Sequence[str],
    inventory_col: Optional[str] = "",
    unknown: Optional[pd.DataFrame] = None,
) -> tuple[pd.DataFrame, CalendarFillReport]:
    """Add a demand-0 row for every trading day a series is missing.

    Args:
        group_cols: EVERY key that identifies a series (sku, or sku + store).
        inventory_col: the stock column the user mapped, or "" — only a real
            source of stock is carried forward onto the added rows.
        unknown: (series keys, date) rows the source had with no usable
            quantity. Never filled: unknown is not zero.

    Returns:
        (frame, report). Existing rows are returned unchanged; the frame is
        sorted by series and date.
    """
    report = CalendarFillReport(n_rows_in=int(len(df)))
    group_cols = [g for g in (group_cols or []) if g and g in df.columns]
    if df.empty or date_col not in df.columns or target_col not in df.columns:
        report.skipped_reason = "columns_missing"
        return df, report

    out = df.copy()
    out[date_col] = pd.to_datetime(out[date_col])
    if not group_cols:
        # One series: its own dates ARE the calendar, nothing can be missing.
        report.cadence = _cadence(pd.DatetimeIndex(out[date_col].dropna().unique()).sort_values())
        if report.cadence is None:
            report.skipped_reason = "not_daily_or_weekly"
        return df, report

    added_parts: List[pd.DataFrame] = []
    affected: List[str] = []
    for key, missing in _plan(out, date_col, group_cols, unknown, report):
        values = key if isinstance(key, tuple) else (key,)
        added = pd.DataFrame({date_col: missing})
        for col, value in zip(group_cols, values):
            added[col] = value
        added_parts.append(added)
        affected.append(_key_label(key))

    if not added_parts:
        return df, report

    added = pd.concat(added_parts, ignore_index=True)
    added[target_col] = 0.0

    # Columns that are copies of the target or of a series key on every
    # existing row get the same value on the added rows.
    for col in out.columns:
        if col in added.columns or col == date_col:
            continue
        if _equal_everywhere(out[col], out[target_col], numeric=True):
            added[col] = 0.0
            continue
        for g in group_cols:
            if _equal_everywhere(out[col], out[g], numeric=False):
                added[col] = added[g]
                break

    added["__calendar_added"] = True
    out["__calendar_added"] = False
    if pd.api.types.is_integer_dtype(out[target_col]):
        # The added zeros are whole, but concat with an int column and a float
        # one would leave an object column on some pandas versions.
        out[target_col] = out[target_col].astype(float)
    full = pd.concat([out, added], ignore_index=True, sort=False)
    full = full.sort_values(group_cols + [date_col], kind="mergesort").reset_index(drop=True)

    stock_cols = []
    if inventory_col and inventory_col in full.columns:
        stock_cols = [inventory_col] + [
            c for c in out.columns
            if c not in (inventory_col, target_col, date_col, *group_cols)
            and c != "__calendar_added"
            and _equal_everywhere(out[c], out[inventory_col], numeric=True)
        ]
    if stock_cols:
        is_added = full["__calendar_added"].to_numpy(bool)
        carried = full.groupby(group_cols, sort=False, dropna=False)[stock_cols].ffill()
        for col in stock_cols:
            full.loc[is_added, col] = carried.loc[is_added, col]

    full = full.drop(columns="__calendar_added")
    report.n_rows_added = int(len(added))
    report.skus_affected = affected
    log.info("Calendar completion (%s): +%d zero row(s) across %d series "
             "(rows x%.2f)", report.cadence, report.n_rows_added, len(affected),
             report.growth_factor)
    return full, report
