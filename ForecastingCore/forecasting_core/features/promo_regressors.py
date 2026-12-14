"""Known-future promotion and price regressors (pure numpy, wired later by C26).

All five features are computable for future dates from planned promotions and
price lists, so training and serving mean the same thing.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Sequence

import math

import numpy as np


@dataclass(frozen=True)
class PromoWindow:
    start: date
    end: date
    depth: float = 0.0   # discount fraction (0.20 = 20 %)


FEATURE_NAMES = ("promo_flag", "promo_depth", "days_to_promo", "post_promo_flag", "price_ratio")


def promo_features(
    dates: Sequence[date],
    promos: Sequence[PromoWindow],
    prices: Sequence[float | None] | None = None,
    *,
    dip_days: int = 7,
    cap_days: int = 28,
    price_window: int = 90,
    price_min_obs: int = 2,
) -> dict[str, np.ndarray]:
    """Build the five regressors for sorted, unique, daily `dates`.

    price_ratio[t]: price[t] / median(previous non-promo prices in the last `price_window`
    positions) when the price is known and at least `price_min_obs` such prices exist;
    else 1 - depth inside a window with depth > 0; else 1.0.
    """
    n = len(dates)
    for i in range(1, n):
        if dates[i] - dates[i - 1] != timedelta(days=1):
            raise ValueError("dates must be sorted, unique and daily")
    if prices is not None and len(prices) != n:
        raise ValueError("prices must have the same length as dates")

    flag = np.zeros(n)
    depth = np.zeros(n)
    to_promo = np.full(n, float(cap_days))
    post = np.zeros(n)
    for i, d in enumerate(dates):
        for w in promos:
            if w.start <= d <= w.end:
                flag[i] = 1.0
                depth[i] = max(depth[i], w.depth)
                to_promo[i] = 0.0
            elif w.start > d:
                to_promo[i] = min(to_promo[i], float(min((w.start - d).days, cap_days)))
    for i, d in enumerate(dates):
        if flag[i]:
            continue
        for w in promos:
            if 0 < (d - w.end).days <= dip_days:
                post[i] = 1.0
                break

    ratio = np.ones(n)
    if prices is not None:
        known = [None if (p is None or not math.isfinite(p)) else float(p) for p in prices]  # nan/inf = unknown
        for t in range(n):
            ref = [
                known[j]
                for j in range(max(0, t - price_window), t)
                if known[j] is not None and not flag[j]
            ]
            p = known[t]
            med = float(np.median(ref)) if len(ref) >= price_min_obs else 0.0
            if p is not None and med > 0:  # a reference median <= 0 falls through
                ratio[t] = p / med
            elif flag[t] and depth[t] > 0:
                ratio[t] = 1.0 - depth[t]
    else:
        inside = (flag > 0) & (depth > 0)
        ratio[inside] = 1.0 - depth[inside]
    return {
        "promo_flag": flag,
        "promo_depth": depth,
        "days_to_promo": to_promo,
        "post_promo_flag": post,
        "price_ratio": ratio,
    }
