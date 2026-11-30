"""The single entry point of the quality analysis."""
from __future__ import annotations

import numpy as np
import pandas as pd

from forecasting_core.quality import lots as lots_mod
from forecasting_core.quality import model as model_mod
from forecasting_core.quality import recommend, spc
from forecasting_core.quality import settings as S
from forecasting_core.quality.errors import QualityRefused
from forecasting_core.quality.waste import waste_summary

REQUIRED = ("run_id", "run_ts", "line", "sku", "lot", "qty_in", "qty_scrap", "scrap_pct")


def analyze_quality(
    df: pd.DataFrame,
    params: list[str],
    *,
    target_pct: float | None = None,
    baseline_runs: int | None = None,
    unit_costs: dict[str, float] | None = None,
    recent_runs: int = S.RECENT_RUNS,
    seed: int = 0,
) -> dict:
    """Analyse production runs. Raises `QualityRefused` when the data cannot
    support an answer; otherwise returns a JSON-safe dict."""
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    n = len(df)
    if n < S.MIN_RUNS:
        raise QualityRefused("quality_too_few_runs",
                             f"At least {S.MIN_RUNS} runs are needed; got {n}.",
                             {"runs": n, "minimum": S.MIN_RUNS})
    if not params:
        raise QualityRefused("quality_no_parameters", "No numeric process parameter was mapped.")

    df = df.sort_values("run_ts", kind="stable").reset_index(drop=True)
    for p in params:
        df[p] = pd.to_numeric(df[p], errors="coerce")
    used, dropped = model_mod.usable_parameters(df, params)
    if not used:
        raise QualityRefused("quality_no_usable_parameters",
                             "Every parameter is constant or mostly empty.",
                             {"dropped": dropped})

    y = df["scrap_pct"].to_numpy(dtype=float)
    # LightGBM refuses some characters in column names; the real names come back below.
    safe = {p: f"p{i}" for i, p in enumerate(used)}
    X = df[used].rename(columns=safe).astype(float)
    fit = model_mod.fit_and_validate(X, y, seed=seed)
    back = {v: k for k, v in safe.items()}
    importance = [{**d, "parameter": back[d["parameter"]]} for d in fit["importance"]]

    effects = {}
    for p in used:
        e = model_mod.threshold_effect(df[p].to_numpy(dtype=float), y, len(used))
        if e:
            effects[p] = e
    ranges = model_mod.best_ranges(df, used)
    ranges.sort(key=lambda r: next((d["importance"] for d in importance if d["parameter"] == r["parameter"]), 0),
                reverse=True)
    for imp in importance:
        imp["effect"] = effects.get(imp["parameter"])
    lots = lots_mod.lot_effect(df)
    charts = spc.control_charts(df, used, baseline_runs)

    cutoff = df["run_ts"].iloc[max(0, n - recent_runs)]
    df["predicted_scrap_pct"] = np.clip(fit["oof"], 0, 100)
    deviations = list(charts["deviations"])
    if target_pct is not None:
        recent = df[df["run_ts"] >= cutoff]
        for _, r in recent[recent["predicted_scrap_pct"] > target_pct].iterrows():
            deviations.append({
                "kind": "predicted_above_target", "run_id": r["run_id"], "run_ts": r["run_ts"].isoformat(),
                "line": spc._none(r["line"]), "sku": spc._none(r["sku"]), "series": "scrap_pct",
                "rule": "predicted_above_target", "side": "high",
                "value": float(r["predicted_scrap_pct"]), "center": None, "limit": float(target_pct),
            })
    deviations.sort(key=lambda d: d["run_ts"], reverse=True)
    deviation_total = len(deviations)
    deviations = deviations[:S.MAX_DEVIATIONS]

    recent_dev = [d for d in deviations if d["run_ts"] >= cutoff.isoformat()]
    recs = recommend.build(fit["model"], importance, effects, ranges, lots, recent_dev)

    recent = df[df["run_ts"] >= cutoff]
    sku_expected = []
    for sku, g in recent.groupby(recent["sku"].fillna("").astype(str)):
        if not sku:
            continue
        hist = df[df["sku"].fillna("").astype(str) == sku]
        avg_in = g["qty_in"].mean()
        sku_expected.append({
            "sku": sku, "recent_runs": int(len(g)),
            "predicted_scrap_pct": float(g["predicted_scrap_pct"].mean()),
            "observed_scrap_pct": float(g["scrap_pct"].mean()),
            "baseline_scrap_pct": float(hist["scrap_pct"].mean()),
            "avg_qty_in": None if pd.isna(avg_in) else float(avg_in),
        })

    result = {
        "data": {
            "runs": n, "recent_cutoff": cutoff.isoformat(), "first_run": df["run_ts"].iloc[0].isoformat(), "last_run": df["run_ts"].iloc[-1].isoformat(),
            "parameters": used, "dropped_parameters": dropped,
            "lines": sorted(df["line"].dropna().astype(str).unique().tolist())[:50],
            "skus": int(df["sku"].nunique()), "lots": int(df["lot"].nunique()),
        },
        "waste": waste_summary(df, unit_costs),
        "model": fit["model"],
        "influence": importance,
        "best_ranges": ranges,
        "lots": lots,
        "control": {"charts": charts["charts"], "skipped_lines": charts["skipped_lines"]},
        "deviations": deviations, "deviation_total": deviation_total,
        "target_pct": target_pct,
        "sku_expected_scrap": sku_expected,
        "recommendations": recs,
    }
    return _json_safe(result)


def _json_safe(o):
    if isinstance(o, dict):
        return {str(k): _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if np.isnan(f) or np.isinf(f) else f
    if isinstance(o, np.bool_):
        return bool(o)
    if o is pd.NaT or o is pd.NA:
        return None
    return o
