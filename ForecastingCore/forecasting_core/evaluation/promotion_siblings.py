"""
What a promotion on one SKU did to the OTHER SKUs around it: cannibalisation
(siblings sell less while it is on promotion) and halo (siblings sell more).

Read-only evidence for the person planning a promotion. Nothing here feeds a
forecast or a purchase quantity.

The rule (``detect_sibling_effects``)
-------------------------------------
* **Focal windows.** For each SKU of the promotion (the *focal* SKU), its past
  promotion windows are the runs of consecutive observations flagged as
  promoted in its own series — exactly the runs the uplift learner measures
  (``promotion_uplift._runs``).
* **Siblings.** Every SKU that shares the focal SKU's category, or its
  supplier, and is not itself part of the promotion being planned. Matching
  ignores case and surrounding spaces; an empty category/supplier matches
  nothing.
* **One window, one ratio.** For a sibling S and a focal window W that S's
  history covers and during which S was NOT promoted itself (a joint promotion
  explains S's numbers by its own discount, not by the focal's):
  ``ratio_W = mean units of S inside W / baseline_S(W)``. The baseline is the
  uplift's: a 10%-trimmed mean of S's observations up to ``look`` either side of
  W (``look = clamp(4 x window length, 14 daily / 8 coarser, 90)``), leaving
  out S's own promotions and the dip after each, and the focal's promotions and
  the same-length period right after each (where S may rebound). A window needs
  ``MIN_BASELINE_OBS`` baseline observations and a baseline above zero.
* **Reported only when all of these hold:**

  1. at least ``MIN_WINDOWS`` (2) comparable windows;
  2. the centre ``m`` of the log ratios (mean below three windows, median from
     three on — as the uplift) is beyond noise on BOTH counts:

     a. against the noise S shows in ordinary periods:
        ``|m| >= z x sqrt(sum cv_W^2 (1/L_W + 1/B_W)) / n`` (``cv_W`` =
        coefficient of variation of the baseline observations, ``L_W`` window
        and ``B_W`` baseline observation counts) — this keeps two windows that
        agree by luck from looking certain;
     b. against the spread between the windows:
        ``|m| >= t(n-1) x z / 1.96 x stdev(log ratios) / sqrt(n)``
        (``t`` the two-sided 95% Student-t value);

     both standard errors grow by sqrt(pi/2) when ``m`` is a median. ``z`` is
     ``Z_NOISE`` (2) for one sibling and rises Bonferroni-style with the number
     ``k`` of siblings checked, ``z = max(2, Phi^-1(1 - FAMILY_ALPHA / 2k))``,
     so a category of 50 products does not turn up a false alarm just by
     being large;
  3. the windows agree on the direction: at least
     ``max(MIN_WINDOWS, ceil(CONSISTENCY x n))`` of them moved the same way as
     ``m``;
  4. the change is material: ``|exp(m) - 1| >= MIN_EFFECT``.

  ``m < 0`` is reported as ``"cannibalized"``, ``m > 0`` as ``"halo"`` — the same
  rule, opposite sign.

* **Saying why not.** A focal SKU with nothing reported carries a reason:
  ``no_history`` (no rows), ``fewer_than_two_promotions``, ``no_siblings``,
  ``no_comparable_windows`` (no sibling had two windows to compare) or
  ``no_consistent_effect`` (compared, nothing passed the rule), or
  ``not_analysed`` (beyond the ``MAX_FOCAL`` most-promoted SKUs of a large
  promotion). Silence is never an answer.

Limits: the comparison is local in time, so a sibling with a strong seasonal
swing exactly at the focal's promotions can still look affected; the windows
listed with each result let the person judge. Pure Python on plain values; the
backend hands the observations in.
"""

from __future__ import annotations

import math
import statistics
from bisect import bisect_left, bisect_right
from statistics import NormalDist
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from forecasting_core.evaluation.promotion_uplift import (
    MAX_DIP_OBS, MIN_BASELINE_OBS, _LOOK_MAX, _LOOK_MIN_COARSE, _LOOK_MIN_DAILY,
    _RATIO_MAX, _RATIO_MIN, Observation, _regularize, _runs, _trimmed_mean,
)

# Fewest comparable past windows a reported effect may rest on.
MIN_WINDOWS = 2
# How many noise standard errors the centre must clear for ONE sibling; with
# more siblings checked against the same focal SKU the bar rises so that the
# chance of any false alarm among them stays near FAMILY_ALPHA.
Z_NOISE = 2.0
FAMILY_ALPHA = 0.05
_MEDIAN_SE = math.sqrt(math.pi / 2)
# Two-sided 95% Student-t critical values by degrees of freedom.
_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
         8: 2.306, 9: 2.262}
# Share of windows that must move in the reported direction.
CONSISTENCY = 0.75
# Smallest change worth telling a buyer about (5%).
MIN_EFFECT = 0.05
# Work caps: focal SKUs analysed (most promoted first), siblings per focal SKU
# (largest sellers first), effects returned per focal SKU (largest first).
MAX_FOCAL = 50
MAX_SIBLINGS = 300
MAX_EFFECTS = 10


def _key(v: Optional[str]) -> str:
    return str(v).strip().lower() if v is not None else ""


class _Series:
    """A regularised series with its own promotion runs and dips excluded."""

    __slots__ = ("days", "units", "flags", "step", "index", "own_excluded", "total")

    def __init__(self, obs: Iterable[Observation]):
        self.days, self.units, self.flags, self.step = _regularize(obs)
        self.index = {d: i for i, d in enumerate(self.days)}
        n = len(self.units)
        self.own_excluded = [False] * n
        for i, j in _runs(self.flags):
            d_len = min(j - i + 1, MAX_DIP_OBS)
            for k in range(i, min(n, j + d_len + 1)):
                self.own_excluded[k] = True
        self.total = sum(self.units)


def _windows(s: _Series) -> List[Tuple[date, date, date]]:
    """(start, end, end of the period right after) per promotion run."""
    out = []
    for i, j in _runs(s.flags):
        d_len = min(j - i + 1, MAX_DIP_OBS)
        out.append((s.days[i], s.days[j], s.days[j] + timedelta(days=s.step * d_len)))
    return out


def _pair_rows(sib: _Series, focal_windows: List[Tuple[date, date, date]]) -> List[dict]:
    """The sibling's sales in each focal window against its own baseline; a
    window the sibling cannot be compared on is left out."""
    if not sib.days:
        return []
    n = len(sib.units)
    excluded = list(sib.own_excluded)
    for (s, _e, after) in focal_windows:
        for k in range(bisect_left(sib.days, s), bisect_right(sib.days, after)):
            excluded[k] = True
    look_min = _LOOK_MIN_DAILY if sib.step == 1 else _LOOK_MIN_COARSE
    rows = []
    for (start, end, _after) in focal_windows:
        if sib.days[0] > start or sib.days[-1] < end:
            continue
        i0, i1 = bisect_left(sib.days, start), bisect_right(sib.days, end) - 1
        if i1 < i0:
            continue
        if any(sib.flags[i0:i1 + 1]):
            continue                      # promoted itself: not comparable
        length = i1 - i0 + 1
        look = min(_LOOK_MAX, max(look_min, 4 * length))
        base_vals = [sib.units[k] for k in range(max(0, i0 - look), i0) if not excluded[k]]
        # After the window, step over its rebound period (excluded above) and
        # look as far again as before it.
        hi = min(n, i1 + 1 + look + min(length, MAX_DIP_OBS))
        base_vals += [sib.units[k] for k in range(i1 + 1, hi) if not excluded[k]]
        if len(base_vals) < MIN_BASELINE_OBS:
            continue
        base = _trimmed_mean(base_vals)
        if base <= 0:
            continue
        ratio = (sum(sib.units[i0:i1 + 1]) / length) / base
        plain_mean = sum(base_vals) / len(base_vals)
        cv = statistics.stdev(base_vals) / plain_mean if plain_mean > 0 else 0.0
        rows.append({
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "ratio": ratio, "log": math.log(min(max(ratio, _RATIO_MIN), _RATIO_MAX)),
            "noise_var": cv * cv * (1.0 / length + 1.0 / len(base_vals)),
        })
    return rows


def _t975(df: int) -> float:
    return _T975.get(df, 2.2 if df < 30 else 2.0)


def z_needed(n_siblings: int) -> float:
    """Noise threshold for one pair when ``n_siblings`` are checked for the same
    focal SKU: Bonferroni on ``FAMILY_ALPHA``, never below ``Z_NOISE``."""
    k = max(1, int(n_siblings))
    return max(Z_NOISE, NormalDist().inv_cdf(1.0 - FAMILY_ALPHA / (2.0 * k)))


def _judge(rows: List[dict], z_req: float = Z_NOISE) -> Optional[dict]:
    """Apply the reporting rule to one (focal, sibling) pair's windows."""
    n = len(rows)
    if n < MIN_WINDOWS:
        return None
    logs = [r["log"] for r in rows]
    m = statistics.median(logs) if n >= 3 else sum(logs) / n
    if m == 0:
        return None
    # A median is noisier than a mean by sqrt(pi/2) for normal-ish data.
    eff = _MEDIAN_SE if n >= 3 else 1.0
    se_noise = eff * math.sqrt(sum(r["noise_var"] for r in rows)) / n
    se_spread = eff * statistics.stdev(logs) / math.sqrt(n)
    t_req = _t975(n - 1) * z_req / 1.96
    if abs(m) < z_req * se_noise or abs(m) < t_req * se_spread:
        return None
    same_way = sum(1 for v in logs if (v < 0) == (m < 0) and v != 0)
    if same_way < max(MIN_WINDOWS, math.ceil(CONSISTENCY * n)):
        return None
    change = math.exp(m) - 1.0
    if abs(change) < MIN_EFFECT:
        return None
    se = max(se_noise, se_spread)
    z = abs(m) / se if se > 0 else None
    return {
        "direction": "cannibalized" if m < 0 else "halo",
        "change_pct": round(change * 100, 1), "ratio": round(math.exp(m), 4),
        "n_windows": n, "n_consistent": same_way,
        "z": round(z, 2) if z is not None else None,
        "windows": [{"start_date": r["start_date"], "end_date": r["end_date"],
                     "change_pct": round((r["ratio"] - 1.0) * 100, 1)} for r in rows],
    }


def _relation(a: dict, b: dict) -> Optional[str]:
    cat = _key(a.get("category")) and _key(a.get("category")) == _key(b.get("category"))
    sup = _key(a.get("supplier")) and _key(a.get("supplier")) == _key(b.get("supplier"))
    if cat and sup:
        return "category+supplier"
    if cat:
        return "category"
    if sup:
        return "supplier"
    return None


def detect_sibling_effects(
    observations: Dict[str, Sequence[Observation]],
    focal_skus: Sequence[str],
    attributes: Dict[str, Dict[str, Optional[str]]],
) -> dict:
    """Cannibalised and halo siblings of each focal SKU, by the rule in the
    module docstring.

    ``observations`` maps every SKU (focal and candidate siblings) to
    ``(iso_date, units, promoted)`` rows at the series' grain. ``attributes``
    maps a SKU to ``{"category": ..., "supplier": ...}``.

    Returns ``{"focal": {sku: {...}}, "n_focal": int, "n_analysed": int}``. Each
    focal entry holds ``status`` (``"effects"`` | ``"insufficient_evidence"``),
    ``reason`` (None with effects), ``n_windows`` and ``windows`` (its past
    promotions), ``n_siblings`` (siblings checked), ``n_siblings_total`` and
    ``effects`` (largest change first: ``sku``, ``relation``, ``direction``,
    ``change_pct``, ``ratio``, ``n_windows``, ``n_consistent``, ``z``,
    ``windows`` with each window's own ``change_pct``).
    """
    focal_set = {str(s) for s in focal_skus}
    series: Dict[str, _Series] = {}

    def get(sku: str) -> Optional[_Series]:
        if sku not in series:
            obs = observations.get(sku)
            series[sku] = _Series(obs) if obs else None  # type: ignore[assignment]
        s = series[sku]
        return s if s is not None and s.days else None

    # Most-promoted focal SKUs first, so the cap keeps the best-evidenced.
    ordered = sorted(focal_set, key=lambda s: (-len(_runs(get(s).flags)) if get(s) else 1, s))
    out: Dict[str, dict] = {}
    analysed = 0
    for sku in ordered:
        entry = {"status": "insufficient_evidence", "reason": None, "n_windows": 0,
                 "windows": [], "n_siblings": 0, "n_siblings_total": 0, "effects": []}
        out[sku] = entry
        f = get(sku)
        if f is None:
            entry["reason"] = "no_history"
            continue
        wins = _windows(f)
        entry["n_windows"] = len(wins)
        entry["windows"] = [{"start_date": a.isoformat(), "end_date": b.isoformat()}
                            for a, b, _ in wins]
        if len(wins) < MIN_WINDOWS:
            entry["reason"] = "fewer_than_two_promotions"
            continue
        if analysed >= MAX_FOCAL:
            entry["reason"] = "not_analysed"
            continue
        analysed += 1
        mine = attributes.get(sku) or {}
        sibs = []
        for other, attrs in attributes.items():
            if other in focal_set:
                continue
            rel = _relation(mine, attrs or {})
            if rel and get(other) is not None:
                sibs.append((other, rel))
        entry["n_siblings_total"] = len(sibs)
        if not sibs:
            entry["reason"] = "no_siblings"
            continue
        sibs.sort(key=lambda t: (-get(t[0]).total, t[0]))
        sibs = sibs[:MAX_SIBLINGS]
        entry["n_siblings"] = len(sibs)
        comparable = False
        effects = []
        z_req = z_needed(len(sibs))
        for other, rel in sibs:
            s = get(other)
            rows = _pair_rows(s, wins)
            if len(rows) >= MIN_WINDOWS:
                comparable = True
            verdict = _judge(rows, z_req)
            if verdict:
                effects.append({"sku": other, "relation": rel, **verdict})
        effects.sort(key=lambda e: (-abs(e["change_pct"]), e["sku"]))
        entry["effects"] = effects[:MAX_EFFECTS]
        if effects:
            entry["status"] = "effects"
        else:
            entry["reason"] = "no_consistent_effect" if comparable else "no_comparable_windows"
    return {"focal": out, "n_focal": len(focal_set), "n_analysed": analysed}
