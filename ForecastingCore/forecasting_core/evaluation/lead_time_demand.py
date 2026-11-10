"""
The quantile of lead-time demand that a service level promises.

When the product prints "nivel de servicio 95%" it promises that the stock it
recommends — the forecast summed over the lead time, plus a safety cushion —
covers the demand that actually arrives during that lead time 95% of the time.
docs/stability.md 17b measured that promise and found it broken: 69-84%
delivered on dense and drifting catalogues, ~50% on intermittent demand.

Two instruments live here, one per kind of series, and both answer the same
question in the same units — an OFFSET in units over the summed point
forecast, `demand over L buckets at quantile q = sum(forecast[:L]) + offset`,
which is what `backend/inventory/service.py::_measured_safety_stock` reads.

1. `conformal_quantile` — the finite-sample quantile of a pooled residual
   bank. `np.quantile(bank, q)` interpolates INSIDE the sample, so with n
   residuals it promises q but delivers about q * n / (n + 1) on the next
   draw — a systematic shortfall that is largest exactly where banks are
   thinnest. Split-conformal prediction takes the ceil((n + 1) q)-th order
   statistic instead, which is the smallest value whose coverage of a new
   exchangeable draw is at least q. Same bank, same pooling; only the rank
   changes.

2. `intermittent_lead_time_offsets` — the empirical distribution of the
   series' OWN lead-time sums. A zero-inflated series breaks the pooled bank
   for a structural reason (17b, four refutations): scaling a residual by a
   level that is mostly "how often" rather than "how much" pools quantities
   that are not comparable, and the forecast on such a series carries no
   information about WHEN the next order lands (WAPE 1.36). The quantity the
   buyer is exposed to, though, is directly observable: every window of L
   consecutive buckets in the history is one realised lead-time demand. Its
   empirical quantile needs no model, no scale and no pooling, and it is
   exactly what a stationary slow mover will do next. The offset is that
   quantile minus the champion's own summed forecast, so the reorder point
   lands on the quantile whatever the champion's point forecast says.

   A history too short to describe the tail falls back to the compound
   (count x size) simulation of `evaluation/compound.py`, which needs far
   fewer observations; below that, nothing is published and the consumer
   keeps its classical formula — never a quantile invented from a handful of
   points.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, Optional, Sequence

import numpy as np

from forecasting_core.evaluation.compound import (
    MIN_POSITIVE_OBSERVATIONS, simulate_cumulative_demand,
)

# How far back the series' own lead-time sums are read. A year holds every
# season once and keeps a level from two years ago out of today's tail.
LEAD_TIME_SUM_WINDOW = 365

# Below this many (overlapping) lead-time windows the empirical tail is not
# read; the compound simulation is used instead. 60 windows of a 15-bucket sum
# are ~75 buckets of history, four independent lead times' worth.
MIN_LEAD_TIME_WINDOWS = 60


def conformal_quantile(values: Sequence[float], q: float) -> float:
    """The ceil((n + 1) q)-th smallest of `values` (1-based), capped at the max.

    The split-conformal rank: for n exchangeable draws plus one more, the new
    draw falls at or below this order statistic with probability >= q. Plain
    `np.quantile` interpolates between the n observed points and covers a new
    draw with probability ~ q * n / (n + 1) — 95% becomes 94.3% on a bank of
    30, before any other error is counted. For q <= 0.5 the median side is
    mirrored (floor rank), so a lower quantile is not pushed upward either.
    """
    arr = np.sort(np.asarray(values, dtype=float))
    arr = arr[np.isfinite(arr)]
    n = arr.size
    if n == 0:
        return 0.0
    q = float(q)
    if q >= 0.5:
        rank = int(math.ceil((n + 1) * q))
    else:
        rank = int(math.floor((n + 1) * q))
    idx = min(max(rank, 1), n) - 1
    return float(arr[idx])


def lead_time_sums(history: Sequence[float], lead_time: int,
                   window: int = LEAD_TIME_SUM_WINDOW) -> np.ndarray:
    """Every realised `lead_time`-bucket demand in the last `window` buckets."""
    h = np.asarray(history, dtype=float)
    h = h[np.isfinite(h)]
    if window and h.size > window:
        h = h[-window:]
    lead_time = int(lead_time)
    if lead_time < 1 or h.size < lead_time:
        return np.array([], dtype=float)
    csum = np.concatenate([[0.0], np.cumsum(np.clip(h, 0.0, None))])
    return csum[lead_time:] - csum[:-lead_time]


def intermittent_lead_time_offsets(
    history: Sequence[float],
    point_forecast: Sequence[float],
    horizons: Iterable[int],
    levels: Sequence[float],
    seed: int = 0,
) -> Dict[int, Dict[float, float]]:
    """{h: {q: offset}} for a zero-inflated series — see the module docstring.

    `history` is the series up to the forecast origin; `point_forecast` is the
    champion's forecast (index 0 = first bucket). A horizon is emitted only
    when the forecast reaches it and the history can describe it: from the
    series' own windows when there are `MIN_LEAD_TIME_WINDOWS` of them, else
    from the compound simulation when there are `MIN_POSITIVE_OBSERVATIONS`
    demand occasions, else not at all.
    """
    hist = np.asarray(history, dtype=float)
    hist = hist[np.isfinite(hist)]
    fc = np.clip(np.asarray(point_forecast, dtype=float), 0.0, None)
    out: Dict[int, Dict[float, float]] = {}
    simulated: Optional[np.ndarray] = None
    for h in sorted({int(x) for x in horizons}):
        if h < 1 or h > fc.size:
            continue
        expected = float(fc[:h].sum())
        sums = lead_time_sums(hist, h)
        if sums.size >= MIN_LEAD_TIME_WINDOWS:
            sample = sums
        else:
            if simulated is None:
                simulated = _compound_draws(hist, int(fc.size), seed)
            if simulated is None:
                continue
            sample = simulated[:, h - 1]
        out[h] = {float(q): conformal_quantile(sample, q) - expected for q in levels}
    return out


def _compound_draws(history: np.ndarray, horizon: int, seed: int) -> Optional[np.ndarray]:
    from forecasting_core.models.croston import estimate_intermittent_components

    rate, sizes = estimate_intermittent_components(history)
    if sizes.size < MIN_POSITIVE_OBSERVATIONS or rate <= 0:
        return None
    return simulate_cumulative_demand(
        rate, sizes, horizon, rng=np.random.default_rng(seed),
    )
