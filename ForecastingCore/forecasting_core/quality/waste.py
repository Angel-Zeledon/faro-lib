"""Waste dashboard numbers: how much, where, over time, and what it cost."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _block(g: pd.DataFrame, costs: dict[str, float]) -> dict:
    known = g[g["qty_in"].notna() & g["qty_scrap"].notna()]
    qin, qs = float(known["qty_in"].sum()), float(known["qty_scrap"].sum())
    out = {
        "runs": int(len(g)),
        "qty_in": qin if len(known) else None,
        "qty_scrap": qs if len(known) else None,
        # Weighted by input when units are known; mean of the per-run rate otherwise.
        "waste_pct": float(100 * qs / qin) if qin > 0 else float(g["scrap_pct"].mean()),
    }
    cost, costed, uncosted = 0.0, 0.0, 0.0
    for sku, h in known.groupby(known["sku"].fillna("")):
        units = float(h["qty_scrap"].sum())
        c = costs.get(str(sku))
        if c is None:
            uncosted += units
        else:
            cost += units * c
            costed += units
    out["cost_of_waste"] = cost if costed > 0 else None
    out["costed_scrap_units"] = costed
    out["uncosted_scrap_units"] = uncosted
    return out


def _period(ts: pd.Series, span_days: float) -> pd.Series:
    t = ts.dt.tz_localize(None) if ts.dt.tz is not None else ts
    if span_days <= 45:
        return t.dt.floor("D").dt.strftime("%Y-%m-%d")
    if span_days <= 400:
        return (t.dt.floor("D") - pd.to_timedelta(t.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")
    return t.dt.strftime("%Y-%m-01")


def waste_summary(df: pd.DataFrame, unit_costs: dict[str, float] | None) -> dict:
    costs = {str(k): float(v) for k, v in (unit_costs or {}).items() if v is not None}
    total = _block(df, costs)
    span = (df["run_ts"].max() - df["run_ts"].min()).total_seconds() / 86400
    per = _period(df["run_ts"], span)
    trend = []
    for key, g in df.groupby(per, sort=True):
        b = _block(g, costs)
        trend.append({"period": key, "runs": b["runs"], "waste_pct": b["waste_pct"],
                      "qty_scrap": b["qty_scrap"], "cost_of_waste": b["cost_of_waste"]})
    by_line = [{"line": (k or None), **_block(g, costs)}
               for k, g in df.groupby(df["line"].fillna("").astype(str), sort=True)]
    by_sku = [{"sku": (k or None), "costed": (k in costs), "unit_cost": costs.get(k), **_block(g, costs)}
              for k, g in df.groupby(df["sku"].fillna("").astype(str), sort=True)]
    by_sku.sort(key=lambda r: (r["qty_scrap"] or 0, r["waste_pct"]), reverse=True)
    by_line.sort(key=lambda r: r["waste_pct"], reverse=True)
    return {
        "total": total, "trend": trend, "by_line": by_line[:50], "by_sku": by_sku[:50],
        "units_known": bool(total["qty_scrap"] is not None),
        "cost_known": bool(total["cost_of_waste"] is not None),
        "granularity": "day" if span <= 45 else ("week" if span <= 400 else "month"),
    }
