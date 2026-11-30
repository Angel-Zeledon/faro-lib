"""What was paid: price gaps between suppliers/branches and the price trend of a SKU.

The input is received-cost observations (one per received order line): a price
in the company currency, a quantity, a date, a supplier, a warehouse. Nothing is
invented: a number is derived from these or it is not reported.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Optional, Sequence

import numpy as np

MIN_OBSERVATIONS = 5
"""Distinct dates needed before a price trend is reported at all."""
MIN_SPAN_DAYS = 60
"""A trend over less than two months of purchases is noise, not a trend."""
MAX_POINTS = 300
Z80 = 1.2816
"""Normal quantile of the 80% interval the forecast reports."""


class InsufficientPriceHistory(Exception):
    """Too few observations (or too short a span) for a trend. Carries the counts."""

    def __init__(self, n_observations: int, span_days: float):
        super().__init__(f"{n_observations} observations over {span_days:.0f} days")
        self.n_observations = n_observations
        self.span_days = span_days


def forecast_price(points: Sequence[tuple[float, float]], horizons_days: Sequence[int] = (30, 60, 90),
                   min_observations: int = MIN_OBSERVATIONS, min_span_days: float = MIN_SPAN_DAYS) -> dict:
    """Price trend with an 80% interval: Theil-Sen (median of pairwise slopes).

    `points` = (day number, price). Same-day points are averaged. The line is
    robust to the odd bad invoice: slope = median of all pairwise slopes,
    intercept = median of the residual offsets, noise = 1.4826 x MAD of the
    residuals. The slope band is the 10th-90th percentile of the pairwise slopes;
    the interval at a horizon combines the noise and the slope band's reach:
    half = sqrt((z*sigma)^2 + (slope_band_reach * |t - t_mean|)^2), lower bound
    clamped at 0. Raises InsufficientPriceHistory below the floors.
    """
    by_day: dict[float, list[float]] = defaultdict(list)
    for t, y in points:
        if y is not None and math.isfinite(y) and y > 0:
            by_day[float(t)].append(float(y))
    days = sorted(by_day)
    span = (days[-1] - days[0]) if days else 0.0
    if len(days) < min_observations or span < min_span_days:
        raise InsufficientPriceHistory(len(days), span)
    days = days[-MAX_POINTS:]
    t = np.array(days, dtype=float)
    y = np.array([float(np.mean(by_day[d])) for d in days])
    i, j = np.triu_indices(len(t), k=1)
    slopes = (y[j] - y[i]) / (t[j] - t[i])
    slope = float(np.median(slopes))
    intercept = float(np.median(y - slope * t))
    resid = y - (intercept + slope * t)
    sigma = float(1.4826 * np.median(np.abs(resid - np.median(resid))))
    s_lo, s_hi = (float(q) for q in np.percentile(slopes, [10, 90]))
    reach = max(abs(s_hi - slope), abs(slope - s_lo))
    t_last, t_mean = float(t[-1]), float(np.mean(t))
    last_fit = intercept + slope * t_last
    forecast = []
    for h in horizons_days:
        tt = t_last + h
        center = intercept + slope * tt
        half = math.sqrt((Z80 * sigma) ** 2 + (reach * abs(tt - t_mean)) ** 2)
        forecast.append({"horizon_days": int(h), "price": round(center, 4),
                         "low": round(max(0.0, center - half), 4), "high": round(center + half, 4)})
    if s_lo > 0:
        trend = "up"
    elif s_hi < 0:
        trend = "down"
    else:
        trend = "flat"
    per_30 = slope * 30.0
    return {
        "n_observations": len(days), "span_days": round(span, 1),
        "last_price": round(float(y[-1]), 4), "fitted_price_now": round(last_fit, 4),
        "slope_per_day": slope, "slope_low": s_lo, "slope_high": s_hi,
        "change_per_30_days": round(per_30, 4),
        "change_pct_per_30_days": round(100.0 * per_30 / last_fit, 3) if last_fit > 0 else None,
        "noise_sigma": round(sigma, 4), "interval": "80%", "trend": trend, "forecast": forecast,
    }


def price_gaps(observations: Sequence[dict], min_gap_pct: float = 1.0) -> list[dict]:
    """SKUs bought at different unit prices across suppliers and warehouses.

    Each observation: {sku, name?, supplier, warehouse, price, qty, at?}. Within
    one SKU, observations are grouped by (supplier, warehouse) and averaged
    weighted by quantity; the best group is the lowest average. `savings` is what
    the other groups' quantities would have cost less at the best group's average
    price: sum(qty_g x (avg_g - best_avg)). A SKU with one group, or a gap under
    `min_gap_pct`, is not a gap. Sorted by savings, largest first.
    """
    per_sku: dict[str, dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    names: dict[str, Optional[str]] = {}
    for o in observations:
        qty, price = float(o.get("qty") or 0), o.get("price")
        if price is None or qty <= 0:
            continue
        sku = o["sku"]
        names.setdefault(sku, o.get("name"))
        key = ((o.get("supplier") or "").strip(), (o.get("warehouse") or "").strip())
        g = per_sku[sku].setdefault(key, {"qty": 0.0, "value": 0.0, "n": 0, "last_at": None})
        g["qty"] += qty
        g["value"] += qty * float(price)
        g["n"] += 1
        at = o.get("at")
        if at is not None and (g["last_at"] is None or at > g["last_at"]):
            g["last_at"] = at
    out = []
    for sku, groups in per_sku.items():
        rows = []
        for (supplier, warehouse), g in groups.items():
            rows.append({"supplier": supplier or None, "warehouse": warehouse or None,
                         "avg_price": round(g["value"] / g["qty"], 4), "qty": g["qty"],
                         "n_receptions": g["n"], "last_at": g["last_at"]})
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: r["avg_price"])
        best, worst = rows[0], rows[-1]
        gap_pct = 100.0 * (worst["avg_price"] - best["avg_price"]) / best["avg_price"]
        if gap_pct < min_gap_pct:
            continue
        savings = sum(r["qty"] * (r["avg_price"] - best["avg_price"]) for r in rows)
        out.append({"sku": sku, "name": names.get(sku), "groups": rows,
                    "best": {"supplier": best["supplier"], "warehouse": best["warehouse"],
                             "avg_price": best["avg_price"]},
                    "gap_pct": round(gap_pct, 2), "savings": round(savings, 2),
                    "qty_bought": sum(r["qty"] for r in rows)})
    out.sort(key=lambda r: -r["savings"])
    return out
