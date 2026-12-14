"""
Forward-buy / order-batching bursts — demand the customers pulled forward.

A distributor's sell-out file records what its customers ORDERED. When a
customer buys ahead (a price announcement, a promotion, an end-of-quarter
push) or batches several weeks into one order, the file shows a peak followed
by a valley: the units were not new demand, they were demand moved a few weeks
earlier, and the valley is the customer living off what it bought. A model
that learns the peak as a level shift forecasts the next month high while the
shelves of its customers are full (supply-chain audit, task 10: after two
weeks at 2x the 28-day ETS forecast sat +77 % to +204 % over the real level,
and no damping of the trend fixes that, because to a smoothing filter 14 days
at 2x IS a level shift).

What is flagged
---------------
A run of buckets (>= 2 days) whose level sits above the robust baseline —
the median of the preceding 28 days, plus k = 3 scaled MADs — AND that is
confirmed as a pull-forward by one of two independent pieces of evidence:

* a VALLEY: the buckets right after the run fall below that baseline by an
  amount that roughly compensates the excess (peak, then trough); or
* a PRICE DROP: when the file carries a price, the run coincides with a price
  at least 10 % under its usual level, and the price came back afterwards.

A run is a burst only if the excess itself is statistically visible (the
whole run, not one bucket, is >= 3 sigma over baseline) so Poisson noise that
happens to be followed by a quiet day is not read as one.

What it deliberately does not do
--------------------------------
* A SUSTAINED step is not a burst. The baseline is a median, so once more than
  half of the window is high the baseline moves up with it and the run ends;
  and a step has no valley after it. Task 4's "+60 % for eight weeks" stays a
  real change of level.
* A peak that reaches the end of the history has no valley YET. It is
  reported as PENDING and is not touched unless the caller says so
  (`apply_pending`: the user confirmed it). Winsorising a real new level on a
  guess would be the opposite error; once the valley appears, the same peak is
  confirmed on its own.
* A promotion day is never touched and never counts towards a baseline or a
  peak: a promotion is demand the business caused on purpose, and it is
  modelled, not removed (task 3's `promotion_mask`).
* Rows are never added or removed. A peak is only ever lowered, to the
  baseline; the valley that vouched for it is raised toward the baseline by
  at most the units taken out of the peak. Bursts are applied in date order,
  and a bucket an earlier valley lift raised is not lowered again by a later
  run that overlaps it.

Ordering in the cleaning stage, and the trade it makes
------------------------------------------------------
`clean_history` runs the stock-confirmed stockout recovery first, then this
pass, then the SUSPECTED-stockout pass (no stock file, zeros inferred from the
demand alone). Bursts go before the suspected pass on purpose: a run of zeros
right after a forward buy is the customer living off what it bought, and read
as a suspected stockout it would be "recovered" upward, doubling the units the
peak already pulled forward. The cost is the opposite case: a real stockout
(with no stock file to confirm it) right after a real peak can vouch for that
peak as its valley, so the peak is lowered and the empty-shelf days are raised
toward the baseline by the same units; total mass is kept, but the peak is
not modelled as demand. With a stock file the stockout days are recovered
before this pass (so they no longer look like a valley) and are never lifted
again here (supply-chain audit task 10, fix round 1).
"""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

log = logging.getLogger(__name__)

# The "preceding window" the baseline is taken over, in days.
BASELINE_DAYS = 28
# The baseline stops this many days short of the bucket it judges, so the burst
# being judged never reaches its own baseline: a rolling median drifts up while
# a burst is inside its window (ten high days out of 28 lift it by a fifth and
# widen the MAD with it), and the first days of a 2x burst would hide behind it.
BASELINE_LAG_DAYS = 14
# A peak must also clear the longer-run level (median of this many days, lagged
# the same way) by LONG_RATIO: the return to normal after a valley or a
# stockout is "high" against the dip's own baseline, and is not a peak.
LONG_BASELINE_DAYS = 84
LONG_RATIO = 1.25
# A run longer than this is a change of level (or a season), not a burst.
MAX_RUN_DAYS = 21
# Fewest weekly buckets a baseline may rest on.
MIN_BASELINE_BUCKETS_WEEKLY = 8
# Standard deviations (scaled MADs) above the baseline a bucket's level must be.
K_MAD = 3.0
# ...and by at least this multiple of the baseline: a quiet, steady series has
# a MAD near zero and any wobble would otherwise count.
MIN_RATIO = 1.5
# A seeded run keeps growing while the level stays over the frozen baseline by
# this many scaled MADs (of the mean) and this multiple of it.
K_GROW = 1.5
GROW_RATIO = 1.25
# How far over the baseline the WHOLE run must sit, in standard errors of its
# sum, to be a peak at all; and how far when nothing after it vouches for it.
PEAK_MIN_Z = 4.0
PENDING_MIN_Z = 6.0
# Shortest run, in days, that is a burst rather than a single large order.
MIN_RUN_DAYS = 2
# The valley must take the level at least this far under the baseline...
VALLEY_MIN_DEPTH = 0.15
# ...be statistically visible (z of the window mean)...
VALLEY_MIN_Z = 2.0
# ...and give back between this share and this multiple of the excess.
COMPENSATION_MIN = 0.2
COMPENSATION_MAX = 3.0
# A valley window shorter than this is "not here yet".
MIN_VALLEY_BUCKETS = 3
# A run's price must sit this far under its usual level to count as a drop,
# and the price afterwards must be back within this share of it.
PRICE_DROP = 0.10
PRICE_RECOVERED = 0.95
# Adjustments kept on a report (the notice shows the first few).
MAX_ADJUSTMENTS = 200

STATE_CONFIRMED = "confirmed"
STATE_PENDING = "pending"
KIND_PEAK_VALLEY = "peak_valley"
KIND_PRICE_DROP = "price_drop"


@dataclass
class Burst:
    """One detected burst, in positions of the (date-ordered) series."""
    start: int
    end: int                   # inclusive
    kind: str                  # KIND_*
    state: str                 # STATE_CONFIRMED | STATE_PENDING
    baseline: float
    original_units: float
    excess_units: float
    # What the run holds once every bucket is capped at the baseline.
    capped_units: float = 0.0
    # The valley window (positions, inclusive) when a valley vouched for it.
    valley_start: Optional[int] = None
    valley_end: Optional[int] = None


@dataclass
class BurstReport:
    """What was found and what was changed — never just logged."""
    n_series: int = 0
    # Confirmed bursts (a valley or a price drop vouches for them).
    n_runs: int = 0
    n_flagged: int = 0               # buckets inside confirmed bursts
    # Of those, what was actually lowered (0 when the user kept the originals).
    n_winsorised: int = 0
    units_removed: float = 0.0
    # Units put back into the valleys of the lowered bursts (never more than
    # the units taken out of the peaks).
    units_restored: float = 0.0
    skus_affected: List[str] = field(default_factory=list)
    # Peaks with no valley yet: flagged, not touched unless confirmed.
    n_pending_runs: int = 0
    n_pending_buckets: int = 0
    pending_excess_units: float = 0.0
    pending_skus: List[str] = field(default_factory=list)
    # Pending peaks that WERE lowered because the user confirmed them.
    pending_applied: bool = False
    # One entry per burst: {sku, start, end, kind, state, baseline,
    # original_units, excess_units, would_be_units, applied_units, applied,
    # valley_start, valley_end, valley_units}. Sorted by units removed.
    adjustments: List[dict] = field(default_factory=list)
    skipped_reason: Optional[str] = None

    # -- notices ----------------------------------------------------------

    def to_dict(self) -> dict:
        """The notice for what was lowered."""
        return {
            "action": "forward_buy_winsorised",
            "description": (
                f"Lowered {self.n_winsorised} day(s) in {self.n_runs} burst(s) of "
                f"forward buying or order batching across {len(self.skus_affected)} "
                f"SKU(s) to their normal level for training, removing "
                f"{self.units_removed:.1f} unit(s), and raised the quiet days after "
                f"them back toward it ({self.units_restored:.1f} unit(s), never more "
                f"than was removed). The original values are kept."
            ),
            "n_flagged": self.n_winsorised,
            "n_runs": self.n_runs,
            "units_removed": round(float(self.units_removed), 2),
            "units_restored": round(float(self.units_restored), 2),
            "skus_affected": self.skus_affected[:20],
            "n_skus_affected": len(self.skus_affected),
            "adjustments": [a for a in self.adjustments if a["applied"]][:20],
        }

    def pending_dict(self) -> dict:
        """The notice for peaks that are flagged but left alone."""
        return {
            "action": "forward_buy_pending",
            "description": (
                f"{self.n_pending_buckets} day(s) in {self.n_pending_runs} recent "
                f"peak(s) across {len(self.pending_skus)} SKU(s) look like forward "
                f"buying but have no valley after them yet, so they were left as "
                f"they are. Confirm them at the data check to lower them to the "
                f"normal level."
            ),
            # Not the keys a rewrite carries (n_flagged, units_removed, ...):
            # nothing was changed, and the notice must not rank as if it were.
            "n_pending_days": self.n_pending_buckets,
            "n_pending_runs": self.n_pending_runs,
            "excess_units": round(float(self.pending_excess_units), 2),
            "skus_affected": self.pending_skus[:20],
            "n_skus_affected": len(self.pending_skus),
            "adjustments": [a for a in self.adjustments
                            if a["state"] == STATE_PENDING and not a["applied"]][:20],
        }

    @property
    def changed_anything(self) -> bool:
        return self.n_winsorised > 0

    @property
    def found_anything(self) -> bool:
        return self.n_runs > 0 or self.n_pending_runs > 0


# ---------------------------------------------------------------------------
# One series
# ---------------------------------------------------------------------------

def _geometry(step_days: int) -> Optional[dict]:
    """Window sizes in this series' buckets, or None when the cadence is not
    one a day-level baseline means anything for (daily and weekly only)."""
    if step_days == 1:
        window = BASELINE_DAYS
        return {"window": window, "min_periods": window // 2, "smooth": 3,
                "min_run": MIN_RUN_DAYS, "max_run": MAX_RUN_DAYS,
                "lag": BASELINE_LAG_DAYS, "long": LONG_BASELINE_DAYS}
    if step_days == 7:
        window = MIN_BASELINE_BUCKETS_WEEKLY
        return {"window": window, "min_periods": 6, "smooth": 1, "min_run": 1,
                "max_run": MAX_RUN_DAYS // 7, "lag": BASELINE_LAG_DAYS // 7,
                "long": LONG_BASELINE_DAYS // 7}
    return None


def _step_days(dates: np.ndarray) -> Optional[int]:
    """The series' cadence in days when it is regular daily or weekly."""
    if len(dates) < 3:
        return None
    steps = np.diff(dates.astype("datetime64[D]")).astype(int)
    if (steps <= 0).any():
        return None                      # repeated dates: not one series
    step = int(round(float(np.median(steps))))
    if step not in (1, 7) or (steps % step != 0).any():
        return None
    return step


def _baseline(masked: np.ndarray, window: int, min_periods: int):
    """(median, scaled MAD) of the `window` buckets BEFORE each bucket.

    NaN (promotion days, unknown days) is ignored; fewer than `min_periods`
    valid buckets gives NaN, i.e. no verdict.
    """
    n = len(masked)
    padded = np.concatenate([np.full(window, np.nan), masked])
    win = sliding_window_view(padded, window)[:n]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        med = np.nanmedian(win, axis=1)
        mad = np.nanmedian(np.abs(win - med[:, None]), axis=1)
    thin = np.sum(~np.isnan(win), axis=1) < min_periods
    med[thin] = np.nan
    mad[thin] = np.nan
    return med, 1.4826 * mad


def find_series_bursts(values: np.ndarray, dates: np.ndarray, *,
                       promo: Optional[np.ndarray] = None,
                       price: Optional[np.ndarray] = None) -> List[Burst]:
    """The bursts of one date-ordered series (see the module docstring)."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    step = _step_days(np.asarray(dates))
    geo = _geometry(step) if step else None
    if geo is None or n < geo["window"] + 2 * geo["min_run"] + MIN_VALLEY_BUCKETS:
        return []
    window, m = geo["window"], geo["smooth"]

    masked = y.copy()
    if promo is not None:
        masked[np.asarray(promo, dtype=bool)] = np.nan
    med, sigma = _baseline(masked, window, geo["min_periods"])
    lag = geo["lag"]
    if lag:
        med = np.concatenate([np.full(lag, np.nan), med[:-lag]])
        sigma = np.concatenate([np.full(lag, np.nan), sigma[:-lag]])
    long_med, long_sigma = _baseline(masked, geo["long"], geo["long"] // 3)
    if lag:
        long_med = np.concatenate([np.full(lag, np.nan), long_med[:-lag]])
        long_sigma = np.concatenate([np.full(lag, np.nan), long_sigma[:-lag]])
    # The spread is judged over the longer window too (a MAD of 28 buckets is a
    # noisy estimate) and the larger of the two is used.
    sigma = np.fmax(sigma, long_sigma)
    ok = np.isfinite(med) & (med > 0)
    if not ok.any():
        return []
    # Counts are never tighter than Poisson, and a MAD estimated from 14-28
    # buckets can come out far too small by luck: floor it.
    floor = np.maximum(0.1 * np.where(ok, med, 0.0), np.sqrt(np.where(ok, med, 0.0)))
    sigma = np.where(ok, np.maximum(sigma, floor), np.nan)
    sigma = np.maximum(sigma, 1e-9)

    smooth = (pd.Series(masked).rolling(m, center=True, min_periods=1).mean().to_numpy()
              if m > 1 else masked)
    with np.errstate(invalid="ignore"):
        threshold = np.maximum(med + K_MAD * sigma / np.sqrt(m), MIN_RATIO * med)
        candidate = ok & np.isfinite(smooth) & np.isfinite(masked) & (smooth >= threshold)
        # (no long-run level yet: the short baseline has to do on its own)
        candidate &= ~np.isfinite(long_med) | (smooth >= LONG_RATIO * long_med)
    if not candidate.any():
        return []

    # A run is SEEDED where the level is clearly over the baseline, then grown
    # both ways against the baseline as it stood before the run: a rolling
    # median drifts up while a burst is inside its window (ten high days out of
    # 28 already lift it by a fifth, and widen the MAD with it), so the run is
    # judged against a frozen one. A single quiet bucket inside it does not end
    # it.
    def _high(t: int, level: float) -> bool:
        return 0 <= t < n and np.isfinite(smooth[t]) and smooth[t] >= level

    bursts: List[Burst] = []
    previous_end = -1
    for seed in np.flatnonzero(candidate):
        seed = int(seed)
        if seed <= previous_end:
            continue
        low = max(med[seed] + K_GROW * sigma[seed] / np.sqrt(m), GROW_RATIO * med[seed])
        s = seed
        while True:
            if s - 1 > previous_end and _high(s - 1, low):
                s -= 1
            elif s - 2 > previous_end and _high(s - 2, low):
                s -= 2
            else:
                break
        e = seed
        t = seed + 1
        while t < n:
            if _high(t, low):
                e, t = t, t + 1
            elif _high(t + 1, low):
                t += 1
            else:
                break
        # The smoothing blurs a run's edges by half its window.
        s_ext = max(s - m // 2, previous_end + 1)
        e_ext = min(e + m // 2, n - 1)
        length = e_ext - s_ext + 1
        if length < geo["min_run"]:
            continue
        previous_end = e_ext
        if length > geo["max_run"]:
            continue                     # a new level, not a burst
        b = float(med[s_ext]) if np.isfinite(med[s_ext]) and med[s_ext] > 0 else float(med[seed])
        sg = float(sigma[s_ext]) if np.isfinite(sigma[s_ext]) else float(sigma[seed])
        if not np.isfinite(b) or b <= 0:
            continue
        seg = masked[s_ext:e_ext + 1]
        finite = np.isfinite(seg)
        if not finite.any():
            continue
        excess = float(np.nansum(seg - b))
        peak_z = excess / (sg * np.sqrt(finite.sum())) if excess > 0 else 0.0
        if peak_z < PEAK_MIN_Z:
            continue
        # Abrupt: the buckets just before it are still at the baseline. A slow
        # ramp (a season starting, growth) is not an order that was pulled
        # forward, and is the one thing a peak with no valley yet could be.
        lead = masked[max(0, s_ext - 3):s_ext]
        lead = lead[np.isfinite(lead)]
        abrupt = bool(len(lead)) and float(lead.mean()) <= b + sg
        original = float(np.nansum(seg))
        capped = float(np.nansum(np.minimum(seg, b)))

        state, kind = None, None
        # --- Evidence 1: a valley that roughly compensates the excess.
        # Three quarters of the run's length: the run's edges are blurred by the
        # smoothing, and a window as long as the run reaches into the return to
        # normal and dilutes the valley it is looking for.
        v_len = int(min(max(round(0.75 * length), MIN_VALLEY_BUCKETS), window))
        after = masked[e_ext + 1:e_ext + 1 + v_len]
        valid = after[np.isfinite(after)]
        if len(after) < MIN_VALLEY_BUCKETS or len(valid) < MIN_VALLEY_BUCKETS:
            valley = None                # nothing after the peak to judge yet
        else:
            mean_after = float(valid.mean())
            depth = 1.0 - mean_after / b
            z = (b - mean_after) * np.sqrt(len(valid)) / sg
            # What the valley has ALREADY given back, not what it would if it
            # went on: a few low days after a peak are not yet a valley.
            compensation = (b * len(valid) - float(valid.sum())) / excess
            valley = (depth >= VALLEY_MIN_DEPTH and z >= VALLEY_MIN_Z
                      and COMPENSATION_MIN <= compensation <= COMPENSATION_MAX)
        window_complete = len(after) >= v_len

        # --- Evidence 2: the run coincides with a price drop that recovered.
        priced = None
        if price is not None:
            p = np.asarray(price, dtype=float)
            usual = p[max(0, s_ext - window):s_ext]
            usual = usual[np.isfinite(usual)]
            during = p[s_ext:e_ext + 1]
            during = during[np.isfinite(during)]
            if len(usual) >= 3 and len(during):
                usual_price = float(np.median(usual))
                if usual_price > 0 and float(during.mean()) <= (1.0 - PRICE_DROP) * usual_price:
                    later = p[e_ext + 1:e_ext + 1 + v_len]
                    later = later[np.isfinite(later)]
                    if len(later) == 0:
                        priced = "pending"      # price still down at the end
                    elif float(later.mean()) >= PRICE_RECOVERED * usual_price:
                        priced = "recovered"

        if valley:
            state, kind = STATE_CONFIRMED, KIND_PEAK_VALLEY
        elif priced == "recovered":
            state, kind = STATE_CONFIRMED, KIND_PRICE_DROP
        elif priced == "pending" and peak_z >= PENDING_MIN_Z and abrupt:
            state, kind = STATE_PENDING, KIND_PRICE_DROP
        elif (not window_complete and valley is not True and peak_z >= PENDING_MIN_Z
              and abrupt):
            # The history ends before the valley could show: undecided. With
            # nothing after it to vouch for it the peak has to stand out by
            # itself, far more than a confirmed one needs to.
            state, kind = STATE_PENDING, KIND_PEAK_VALLEY
        if state is None:
            continue
        v_span = ((e_ext + 1, e_ext + len(after))
                  if valley and kind == KIND_PEAK_VALLEY else (None, None))
        bursts.append(Burst(s_ext, e_ext, kind, state, b, original, excess, capped,
                            v_span[0], v_span[1]))
    return bursts


# ---------------------------------------------------------------------------
# A frame
# ---------------------------------------------------------------------------

def _frame_series(df: pd.DataFrame, date_col: str, group_col: Optional[str]):
    """{key: row positions in date order} for each series."""
    dates = pd.to_datetime(df[date_col]).to_numpy()
    if group_col and group_col in df.columns:
        by_key: Dict[str, np.ndarray] = {
            str(key): pos
            for key, pos in df.groupby(df[group_col].astype(str), sort=False).indices.items()
        }
    else:
        by_key = {"__all__": np.arange(len(df))}
    return dates, {k: pos[np.argsort(dates[pos], kind="stable")] for k, pos in by_key.items()}


def scan_bursts(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_col: Optional[str],
    *,
    promo_col: str = "",
    price_col: str = "",
    apply: bool = True,
    apply_pending: bool = False,
) -> Tuple[Optional[np.ndarray], BurstReport]:
    """Find the bursts of every series; return (new target values, report).

    The values are None when nothing was lowered. `apply=False` only reports
    (the data check's preview, or a user who keeps the originals).
    """
    from forecasting_core.validation.auto_correct import promotion_mask

    report = BurstReport()
    if df is None or df.empty or target_col not in df.columns or date_col not in df.columns:
        report.skipped_reason = "columns_missing"
        return None, report

    demand = pd.to_numeric(df[target_col], errors="coerce").to_numpy(float)
    promo = (promotion_mask(df[promo_col]).to_numpy(bool)
             if promo_col and promo_col in df.columns else None)
    price = (pd.to_numeric(df[price_col], errors="coerce").to_numpy(float)
             if price_col and price_col in df.columns else None)
    dates, series = _frame_series(df, date_col, group_col)
    out = demand.copy()
    from forecasting_core.data.censoring import CENSORED_FLAG
    stock_days = (pd.to_numeric(df[CENSORED_FLAG], errors="coerce").fillna(0).to_numpy() > 0
                  if CENSORED_FLAG in df.columns else None)
    # Buckets a valley lift already raised: a later burst never lowers them
    # again (its cap would write the un-lifted value back over the lift).
    lifted = np.zeros(len(out), bool)
    touched = False
    affected: List[str] = []
    pending: List[str] = []
    adjustments: List[dict] = []

    for key, pos in series.items():
        report.n_series += 1
        bursts = find_series_bursts(
            demand[pos], dates[pos],
            promo=promo[pos] if promo is not None else None,
            price=price[pos] if price is not None else None,
        )
        if not bursts:
            continue
        for burst in bursts:
            confirmed = burst.state == STATE_CONFIRMED
            lowered = apply and (confirmed or apply_pending)
            rows = pos[burst.start:burst.end + 1]
            applied_units = burst.original_units
            # Units this burst takes out, measured on the series as it stands
            # (an earlier, overlapping burst may already have lowered part of
            # the run, or a valley lift raised it): never against the original
            # file, or overlapping runs count the same units twice and the
            # valley lift below invents demand.
            removed = 0.0
            if lowered:
                keep = (promo[rows] if promo is not None else np.zeros(len(rows), bool))
                keep = keep | lifted[rows]
                # What is there NOW (an earlier burst may already have written
                # these buckets), not the original file.
                current = out[rows]
                capped = np.where(~keep & np.isfinite(current),
                                  np.minimum(current, burst.baseline), current)
                out[rows] = capped
                applied_units = float(np.nansum(capped))
                removed = float(np.nansum(current)) - applied_units
                touched = touched or bool(np.any(capped != current))
            # A valley that vouched for a lowered peak was the other half of the
            # same pull-forward: raise it to the baseline too, never by more than
            # was taken out of the peak (the units move, they are not invented),
            # and never on a promotion day or a stock-confirmed stockout day.
            valley_units, v_first, v_last = 0.0, None, None
            if lowered and burst.valley_start is not None and removed > 0:
                vrows = pos[burst.valley_start:burst.valley_end + 1]
                cur = out[vrows]
                blocked = ~np.isfinite(cur)
                if promo is not None:
                    blocked |= promo[vrows]
                if stock_days is not None:
                    blocked |= stock_days[vrows]
                room = np.where(blocked, 0.0, np.maximum(burst.baseline - np.nan_to_num(cur), 0.0))
                total = float(room.sum())
                if total > 0:
                    lift = room * min(1.0, removed / total)
                    out[vrows] = np.where(blocked, cur, cur + lift)
                    lifted[vrows] |= ~blocked & (lift > 0)
                    valley_units = float(lift.sum())
                    touched = True
                    report.units_restored += valley_units
                v_first = str(pd.Timestamp(dates[vrows[0]]))[:10]
                v_last = str(pd.Timestamp(dates[vrows[-1]]))[:10]
            elif burst.valley_start is not None:
                vrows = pos[burst.valley_start:burst.valley_end + 1]
                v_first = str(pd.Timestamp(dates[vrows[0]]))[:10]
                v_last = str(pd.Timestamp(dates[vrows[-1]]))[:10]
            n_buckets = int(burst.end - burst.start + 1)
            if confirmed:
                report.n_runs += 1
                report.n_flagged += n_buckets
                affected.append(key)
                if lowered:
                    report.n_winsorised += n_buckets
                    report.units_removed += removed
            else:
                if lowered:
                    report.n_winsorised += n_buckets
                    report.units_removed += removed
                    report.n_runs += 1
                    report.pending_applied = True
                    affected.append(key)
                else:
                    report.n_pending_runs += 1
                    report.n_pending_buckets += n_buckets
                    report.pending_excess_units += burst.excess_units
                    pending.append(key)
            adjustments.append({
                "sku": key,
                "start": str(pd.Timestamp(dates[rows[0]]))[:10],
                "end": str(pd.Timestamp(dates[rows[-1]]))[:10],
                "kind": burst.kind,
                "state": burst.state,
                "baseline": round(burst.baseline, 2),
                "original_units": round(burst.original_units, 2),
                "excess_units": round(burst.excess_units, 2),
                # What the run holds once capped at the baseline: the same
                # number whether the burst is applied or only previewed.
                "would_be_units": round(burst.capped_units, 2),
                "applied_units": round(applied_units, 2),
                "applied": bool(lowered),
                "valley_start": v_first,
                "valley_end": v_last,
                "valley_units": round(valley_units, 2),
            })

    report.skus_affected = list(dict.fromkeys(affected))
    report.pending_skus = list(dict.fromkeys(pending))
    adjustments.sort(key=lambda a: -a["excess_units"])
    report.adjustments = adjustments[:MAX_ADJUSTMENTS]
    if report.found_anything or report.n_winsorised:
        log.info(
            "Bursts: %d confirmed run(s) / %d pending; lowered %d bucket(s), -%.1f units",
            report.n_runs, report.n_pending_runs, report.n_winsorised, report.units_removed,
        )
    return (out if touched else None), report


def winsorise_bursts(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    group_col: Optional[str],
    *,
    promo_col: str = "",
    price_col: str = "",
    apply: bool = True,
    apply_pending: bool = False,
) -> Tuple[pd.DataFrame, BurstReport]:
    """Lower forward-buy / order-batching bursts to their baseline for training.

    Args:
        promo_col: the promotion flag column; its days are never touched.
        price_col: the price column; a burst coinciding with a price drop that
            recovered is a burst even with no valley after it.
        apply: False reports what would be lowered and changes nothing.
        apply_pending: also lower peaks with no valley yet (the user said so).

    Returns (frame, report). Rows are never added or removed; the demand as
    observed stays available to the caller (`Pipeline._observed_target`) and
    each adjustment on the report carries its original and applied units.
    """
    values, report = scan_bursts(
        df, date_col, target_col, group_col, promo_col=promo_col, price_col=price_col,
        apply=apply, apply_pending=apply_pending,
    )
    if values is None:
        return df, report
    out = df.copy()
    out[target_col] = values
    return out, report
