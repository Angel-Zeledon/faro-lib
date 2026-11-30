"""Statistical process control: limits from a baseline, Western Electric rules.

Limits are mean +/- 3 sigma of a baseline window (the first runs of a line),
after one pass that sets aside baseline points already beyond 3 sigma, so one
bad early run does not widen the limits for everybody. Runs after the baseline
are the monitored ones. The scrap rate is monitored on its upper side only: a
low scrap rate is not a defect.

Western Electric rules, on z = (x - mean) / sigma:
  1. one point beyond 3 sigma
  2. two of three consecutive points beyond 2 sigma, same side
  3. four of five consecutive points beyond 1 sigma, same side
  4. eight consecutive points on the same side of the centre line
A rule is reported where an episode starts, not on every point it stays true.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from forecasting_core.quality import settings as S

RULE_BEYOND_3 = "beyond_3_sigma"
RULE_2_OF_3 = "two_of_three_beyond_2_sigma"
RULE_4_OF_5 = "four_of_five_beyond_1_sigma"
RULE_8_SIDE = "eight_same_side"


def baseline_size(n: int, requested: int | None) -> int:
    if requested:
        return int(min(max(requested, 5), n - 1))
    return int(min(max(int(0.3 * n), S.SPC_MIN_BASELINE), S.SPC_MAX_BASELINE, n - 1))


def limits(values: np.ndarray) -> dict:
    v = values[~np.isnan(values)]
    mean, sd = float(v.mean()), float(v.std(ddof=1)) if v.size > 1 else 0.0
    if sd > 0:
        kept = v[np.abs(v - mean) <= 3 * sd]
        if 5 <= kept.size < v.size:
            mean, sd = float(kept.mean()), float(kept.std(ddof=1))
    return {"mean": mean, "sd": sd, "ucl": mean + 3 * sd, "lcl": mean - 3 * sd, "baseline_n": int(v.size)}


def _z(values: np.ndarray, mean: float, sd: float) -> np.ndarray:
    if sd > 0:
        return (values - mean) / sd
    # A parameter that never moved in the baseline: any change is a deviation.
    return np.where(np.isnan(values), np.nan, np.where(values == mean, 0.0, np.sign(values - mean) * 99.0))


def rule_hits(z: np.ndarray) -> list[tuple[int, str, str]]:
    """(index, rule, side) at the start of each episode of each rule."""
    hits: list[tuple[int, str, str]] = []
    prev: dict[str, bool] = {}
    for i in range(len(z)):
        fired: dict[str, str] = {}
        if not np.isnan(z[i]) and abs(z[i]) > 3:
            fired[RULE_BEYOND_3] = "high" if z[i] > 0 else "low"
        for rule, window, need, lim in ((RULE_2_OF_3, 3, 2, 2.0), (RULE_4_OF_5, 5, 4, 1.0)):
            if i + 1 >= window:
                w = z[i - window + 1:i + 1]
                for side, sgn in (("high", 1), ("low", -1)):
                    if np.sum(sgn * w > lim) >= need and sgn * w[-1] > lim:
                        fired[rule] = side
        if i + 1 >= 8:
            w = z[i - 7:i + 1]
            if np.all(w > 0):
                fired[RULE_8_SIDE] = "high"
            elif np.all(w < 0):
                fired[RULE_8_SIDE] = "low"
        for rule in (RULE_BEYOND_3, RULE_2_OF_3, RULE_4_OF_5, RULE_8_SIDE):
            on = rule in fired
            if on and not prev.get(rule, False):
                hits.append((i, rule, fired[rule]))
            prev[rule] = on
    return hits


def control_charts(df: pd.DataFrame, params: list[str], requested_baseline: int | None) -> dict:
    """Limits and deviations for every series of every line.

    `df` must carry run_id, run_ts, line (may be null), scrap_pct and params.
    """
    charts, deviations, skipped = [], [], []
    line_key = df["line"].fillna("").astype(str)
    for line, g in df.assign(_line=line_key).sort_values("run_ts").groupby("_line", sort=True):
        n = len(g)
        label = line or None
        if n < S.SPC_MIN_RUNS:
            skipped.append({"line": label, "runs": n})
            continue
        b = baseline_size(n, requested_baseline)
        for series in ["scrap_pct"] + params:
            vals = pd.to_numeric(g[series], errors="coerce").to_numpy(dtype=float)
            if np.isnan(vals[:b]).all():
                continue
            lim = limits(vals[:b])
            if series == "scrap_pct":
                lim["lcl"] = max(lim["lcl"], 0.0)
            z = _z(vals, lim["mean"], lim["sd"])
            charts.append({"line": label, "series": series, "baseline_runs": b, "runs": n, **lim})
            for i, rule, side in rule_hits(z):
                if i < b or (series == "scrap_pct" and side == "low"):
                    continue
                limit = lim["ucl"] if side == "high" else lim["lcl"]
                deviations.append({
                    "kind": "control_limit", "run_id": g["run_id"].iloc[i],
                    "run_ts": g["run_ts"].iloc[i].isoformat(), "line": label,
                    "sku": _none(g["sku"].iloc[i]), "series": series, "rule": rule, "side": side,
                    "value": float(vals[i]), "center": lim["mean"], "limit": float(limit),
                })
    return {"charts": charts, "deviations": deviations, "skipped_lines": skipped}


def _none(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA else str(v)
