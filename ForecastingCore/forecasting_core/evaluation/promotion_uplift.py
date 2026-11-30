"""
What a promotion does to demand, learned from the company's own history.

A promotion period is a run of consecutive observations flagged as promoted.
For each run the uplift is the ratio of the units sold per observation inside it
to the units sold per observation in comparable NON-promoted periods around it
(before it, and after the post-promotion dip). The dip itself is measured on the
observations right after the run, against the same baseline: pulling demand
forward leaves a hole, and a baseline that included that hole would make the
next promotion look better than it is.

Per SKU the ratios are combined on the log scale (a x3 and a x1/3 average to
x1, not to x1.67), robustly (median from three promotions on), with an interval
from the spread between its promotions. A SKU with few promotions is shrunk
toward its group (category) mean, with weight n / (n + K): one promotion is a
hint, six are a measurement. A SKU with none takes the group figure and says so.

Pure Python on plain values; the caller (backend) reads the sales file and
hands the observations in. No estimate is invented: when nothing can be
measured the SKU simply has no entry.
"""

from __future__ import annotations

import math
import statistics
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# Shrinkage strength: a SKU with K promotions of its own weighs half, its group half.
SHRINK_K = 2.0
# Fewest comparable non-promo observations a baseline may rest on.
MIN_BASELINE_OBS = 5
# Longest post-promotion dip looked at, in observations.
MAX_DIP_OBS = 14
# Baseline look-around, in observations, either side of a promotion.
_LOOK_MIN_DAILY = 14
_LOOK_MIN_COARSE = 8
_LOOK_MAX = 90
# Ratios outside this band are measurement accidents (a baseline of ~0 units).
_RATIO_MIN, _RATIO_MAX = 0.05, 50.0

# Two-sided 80% Student-t critical values by degrees of freedom.
_T80 = {1: 3.078, 2: 1.886, 3: 1.638, 4: 1.533, 5: 1.476, 6: 1.440, 7: 1.415,
        8: 1.397, 9: 1.383}
_Z80 = 1.2816

Observation = Tuple[str, float, bool]   # (ISO date, units, promoted?)


def _t80(df: int) -> float:
    if df <= 0:
        return float("inf")
    return _T80.get(df, 1.33 if df < 30 else _Z80)


def _trimmed_mean(values: Sequence[float]) -> float:
    vals = sorted(values)
    n = len(vals)
    cut = int(n * 0.1) if n >= 10 else 0
    kept = vals[cut:n - cut] if cut else vals
    return sum(kept) / len(kept)


def _regularize(obs: Iterable[Observation]) -> Tuple[List[date], List[float], List[bool], int]:
    """Sort, merge duplicate dates, and fill the holes of a daily or weekly series
    with zero (a day with no row is a day with no sales). Returns the step in days."""
    merged: Dict[date, List] = {}
    for iso, units, flag in obs:
        try:
            d = date.fromisoformat(str(iso)[:10])
            u = float(units)
        except (TypeError, ValueError):
            continue
        if math.isnan(u):
            continue
        cur = merged.setdefault(d, [0.0, False])
        cur[0] += u
        cur[1] = cur[1] or bool(flag)
    if not merged:
        return [], [], [], 1
    days = sorted(merged)
    diffs = [(b - a).days for a, b in zip(days, days[1:]) if (b - a).days > 0]
    step = int(statistics.median(diffs)) if diffs else 1
    on_grid = all((x - days[0]).days % step == 0 for x in days)
    days_out = days
    if step in (1, 7) and on_grid:
        days_out, d = [], days[0]
        while d <= days[-1]:
            days_out.append(d)
            d += timedelta(days=step)
    units = [merged.get(d, [0.0, False])[0] for d in days_out]
    flags = [merged.get(d, [0.0, False])[1] for d in days_out]
    return days_out, units, flags, step


def _runs(flags: List[bool]) -> List[Tuple[int, int]]:
    out, i, n = [], 0, len(flags)
    while i < n:
        if flags[i]:
            j = i
            while j + 1 < n and flags[j + 1]:
                j += 1
            out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


def _analyse(days: List[date], units: List[float], flags: List[bool], step: int) -> List[dict]:
    """One entry per promotion run: its uplift and the dip after it."""
    n = len(units)
    runs = _runs(flags)
    # Observations that belong to a promotion or to the dip after one never
    # enter any baseline.
    excluded = [False] * n
    dips: List[Tuple[int, int]] = []
    for (i, j) in runs:
        length = j - i + 1
        for k in range(i, j + 1):
            excluded[k] = True
        d_len = min(length, MAX_DIP_OBS)
        lo, hi = j + 1, min(n - 1, j + d_len)
        dips.append((lo, hi))
        for k in range(lo, hi + 1):
            excluded[k] = True

    out: List[dict] = []
    look_min = _LOOK_MIN_DAILY if step == 1 else _LOOK_MIN_COARSE
    for idx, (i, j) in enumerate(runs):
        length = j - i + 1
        look = min(_LOOK_MAX, max(look_min, 4 * length))
        base_vals = [units[k] for k in range(max(0, i - look), i) if not excluded[k]]
        dlo, dhi = dips[idx]
        base_vals += [units[k] for k in range(dhi + 1, min(n, dhi + 1 + look)) if not excluded[k]]
        entry = {
            "start_date": days[i].isoformat(), "end_date": days[j].isoformat(),
            "n_obs": length, "n_baseline": len(base_vals),
            "promo_units": sum(units[i:j + 1]), "baseline_rate": None,
            "baseline_units": None, "uplift": None, "dip_ratio": None,
        }
        if len(base_vals) >= MIN_BASELINE_OBS:
            base = _trimmed_mean(base_vals)
            entry["baseline_rate"] = base
            entry["baseline_units"] = base * length
            if base > 0:
                ratio = (sum(units[i:j + 1]) / length) / base
                if _RATIO_MIN <= ratio <= _RATIO_MAX:
                    entry["uplift"] = ratio
                dip_obs = [units[k] for k in range(dlo, dhi + 1)]
                if dip_obs and (dhi - dlo + 1) >= min(length, MAX_DIP_OBS) \
                        and not any(flags[dlo:dhi + 1]):
                    entry["dip_ratio"] = (sum(dip_obs) / len(dip_obs)) / base
        out.append(entry)
    return out


def _summarise(ratios: List[float], pooled_sd: Optional[float]) -> Optional[dict]:
    """Centre and 80% interval of a list of uplift ratios (log scale)."""
    if not ratios:
        return None
    logs = [math.log(r) for r in ratios]
    n = len(logs)
    centre = statistics.median(logs) if n >= 3 else sum(logs) / n
    if n >= 2:
        sd = statistics.stdev(logs)
        basis = "own"
    elif pooled_sd is not None:
        sd, basis = pooled_sd, "group"
    else:
        return {"log": centre, "n": n, "sd": None, "se": None, "basis": None}
    se = sd / math.sqrt(n)
    return {"log": centre, "n": n, "sd": sd, "se": se, "basis": basis}


def _band(log_centre: float, se: Optional[float], df: int) -> Tuple[Optional[float], Optional[float]]:
    if se is None:
        return None, None
    half = _t80(df) * se
    return math.exp(log_centre - half), math.exp(log_centre + half)


def learn_promotion_uplift(
    observations: Dict[str, Sequence[Observation]],
    category_of: Optional[Dict[str, str]] = None,
) -> dict:
    """Uplift (and post-promotion dip) per SKU and per category.

    ``observations`` maps a SKU to ``(iso_date, units, promoted)`` rows at the
    series' own grain (daily or weekly; rows are summed per date).

    Returns ``{"skus": {sku: {...}}, "categories": {category: {...}}}`` where an
    entry holds ``uplift``, ``low``, ``high`` (80% interval, None when it cannot
    be told), ``n_promotions``, ``source`` (``"sku"`` | ``"shrunk"`` |
    ``"category"``), ``raw_uplift`` (the SKU's own figure before shrinkage),
    ``dip_factor`` and ``n_dip``. A SKU or category with nothing measurable has
    no entry.
    """
    category_of = category_of or {}
    per_sku: Dict[str, List[dict]] = {}
    for sku, obs in observations.items():
        days, units, flags, step = _regularize(obs)
        if not days or not any(flags):
            continue
        per_sku[sku] = _analyse(days, units, flags, step)

    sku_ratios = {s: [e["uplift"] for e in runs if e["uplift"] is not None]
                  for s, runs in per_sku.items()}
    sku_dips = {s: [e["dip_ratio"] for e in runs if e["dip_ratio"] is not None]
                for s, runs in per_sku.items()}

    by_cat: Dict[str, List[str]] = {}
    for s in per_sku:
        by_cat.setdefault(category_of.get(s) or "", []).append(s)

    # Pooled within-SKU spread of the log ratios, used for a SKU whose interval
    # has no spread of its own (a single promotion).
    all_logs = [math.log(r) for rs in sku_ratios.values() for r in rs]
    global_sd = statistics.stdev(all_logs) if len(all_logs) >= 3 else None

    categories: Dict[str, dict] = {}
    for cat, skus in by_cat.items():
        ratios = [r for s in skus for r in sku_ratios[s]]
        if not ratios or not cat:
            continue
        logs = [math.log(r) for r in ratios]
        # Weighted by promotions, so a SKU with six outweighs one with one.
        mean_log = sum(logs) / len(logs)
        sd = statistics.stdev(logs) if len(logs) >= 2 else global_sd
        se = sd / math.sqrt(len(logs)) if sd is not None else None
        low, high = _band(mean_log, se, len(logs) - 1)
        dips = [d for s in skus for d in sku_dips[s]]
        categories[cat] = {
            "uplift": math.exp(mean_log), "low": low, "high": high,
            "n_promotions": len(ratios), "n_skus": sum(1 for s in skus if sku_ratios[s]),
            "dip_factor": statistics.median(dips) if len(dips) >= 3 else None,
            "n_dip": len(dips), "_log": mean_log, "_sd": sd,
        }

    skus_out: Dict[str, dict] = {}
    for s in per_sku:
        cat = category_of.get(s) or ""
        group = categories.get(cat)
        own = _summarise(sku_ratios[s], global_sd)
        n = own["n"] if own else 0
        dips = sku_dips[s]
        if n == 0:
            if group is None:
                continue
            skus_out[s] = {
                "uplift": group["uplift"], "low": group["low"], "high": group["high"],
                "n_promotions": 0, "source": "category", "raw_uplift": None,
                "dip_factor": group["dip_factor"], "n_dip": 0,
            }
            continue
        raw = math.exp(own["log"])
        # Five promotions of its own: the SKU speaks for itself. Fewer: pulled
        # toward its category by n / (n + K).
        if group is not None and n < 5:
            w = n / (n + SHRINK_K)
            log_est = w * own["log"] + (1 - w) * group["_log"]
            source = "shrunk"
        else:
            log_est, source = own["log"], "sku"
        low, high = _band(log_est, own["se"], max(1, n - 1) if own["basis"] == "own" else 3)
        if dips and len(dips) >= 2:
            dip = statistics.median(dips) if len(dips) >= 3 else sum(dips) / len(dips)
        elif group is not None:
            dip = group["dip_factor"]
        else:
            dip = None
        skus_out[s] = {
            "uplift": math.exp(log_est), "low": low, "high": high,
            "n_promotions": n, "source": source, "raw_uplift": raw,
            "dip_factor": dip, "n_dip": len(dips),
        }

    for c in categories.values():
        c.pop("_log", None)
        c.pop("_sd", None)
    return {"skus": skus_out, "categories": categories}


def measure_promotion(
    observations: Sequence[Observation],
    start_date: str,
    end_date: str,
) -> Optional[dict]:
    """What one promotion window actually did for one SKU.

    ``observations`` carry the promoted flag of OTHER promotions (so they stay
    out of the baseline); the window itself is flagged here. Returns ``None``
    when the window is not covered by the data or the baseline is too thin.
    """
    s, e = date.fromisoformat(start_date), date.fromisoformat(end_date)
    days, units, flags, step = _regularize(observations)
    if not days or days[0] > s or days[-1] < e:
        return None
    flags = [(s <= d <= e) or f for d, f in zip(days, flags)]
    for entry in _analyse(days, units, flags, step):
        if date.fromisoformat(entry["start_date"]) <= e and date.fromisoformat(entry["end_date"]) >= s:
            return entry if entry["baseline_rate"] is not None else None
    return None
