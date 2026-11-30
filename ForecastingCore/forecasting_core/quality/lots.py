"""Raw-material lot effect: does scrap differ by lot, and which lots stand out."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from forecasting_core.quality import settings as S


def lot_effect(df: pd.DataFrame, scrap_col: str = "scrap_pct") -> dict:
    d = df[df["lot"].notna()]
    if d.empty:
        return {"available": False, "reason": "no_lot_column", "lots": []}
    counts = d.groupby("lot")[scrap_col].agg(["count", "mean", "median"])
    eligible = counts[counts["count"] >= S.MIN_LOT_RUNS]
    untested = int((counts["count"] < S.MIN_LOT_RUNS).sum())
    if len(eligible) < 2:
        return {"available": False, "reason": "too_few_lots", "lots": [],
                "untested_lots": untested, "min_lot_runs": S.MIN_LOT_RUNS}
    groups = [d.loc[d["lot"] == lot, scrap_col].to_numpy(dtype=float) for lot in eligible.index]
    kw = None
    if len(groups) >= 3 and np.ptp(np.concatenate(groups)) > 0:
        kw = float(stats.kruskal(*groups).pvalue)
    rows = []
    for lot, grp in zip(eligible.index, groups):
        rest = d.loc[d["lot"].isin(eligible.index) & (d["lot"] != lot), scrap_col].to_numpy(dtype=float)
        p = 1.0
        if np.ptp(np.concatenate([grp, rest])) > 0:
            p = float(stats.mannwhitneyu(grp, rest, alternative="two-sided").pvalue)
        p_adj = min(1.0, p * len(eligible))
        rows.append({
            "lot": str(lot), "runs": int(len(grp)), "mean_scrap_pct": float(grp.mean()),
            "median_scrap_pct": float(np.median(grp)), "rest_mean_scrap_pct": float(rest.mean()),
            "p_adjusted": p_adj,
            "significant": bool(p_adj < S.ALPHA),
            "worse": bool(grp.mean() > rest.mean()),
        })
    rows.sort(key=lambda r: r["mean_scrap_pct"], reverse=True)
    return {
        "available": True, "tested_lots": int(len(eligible)), "untested_lots": untested,
        "min_lot_runs": S.MIN_LOT_RUNS, "kruskal_p": kw,
        "significant": bool(any(r["significant"] for r in rows)),
        "lots": rows[:50],
    }
