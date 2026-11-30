"""Plain-language findings, always rule-based.

Every item is `{code, params, text}`: the code and params are what the frontend
renders in the user's language; `text` is the English sentence, used by the
public API and as the fallback of the optional LLM narrative.
"""
from __future__ import annotations


def _n(x: float) -> str:
    return f"{x:.3g}" if abs(x) < 1000 else f"{x:,.0f}"


def build(model: dict, importance: list[dict], effects: dict[str, dict], ranges: list[dict],
          lots: dict, deviations: list[dict], max_items: int = 8) -> list[dict]:
    items: list[dict] = []
    if not model["reliable"]:
        items.append({
            "code": "model_unreliable",
            "params": {"cv_r2": round(model["cv_r2"], 3), "runs": model["runs"]},
            "text": (f"The parameters do not predict scrap better than its average "
                     f"(cross-validated R2 {model['cv_r2']:.2f} over {model['runs']} runs): "
                     f"no parameter advice is given."),
        })
    else:
        shown = 0
        for imp in importance:
            e = effects.get(imp["parameter"])
            if not e or not e["significant"] or imp["share"] <= 0:
                continue
            worse_above = e["higher_side_is_worse"]
            p = imp["parameter"]
            items.append({
                "code": "threshold_effect",
                "params": {"parameter": p, "threshold": e["threshold"], "worse_side": "above" if worse_above else "below",
                           "mean_high": e["mean_high"], "mean_low": e["mean_low"],
                           "n_high": e["n_high"], "n_low": e["n_low"], "share": round(imp["share"], 3)},
                "text": (f"Runs with {p} {'above' if worse_above else 'at or below'} {_n(e['threshold'])} had "
                         f"{_n(e['mean_high'] if worse_above else e['mean_low'])}% scrap vs "
                         f"{_n(e['mean_low'] if worse_above else e['mean_high'])}% on the other side "
                         f"({e['n_high'] if worse_above else e['n_low']} vs {e['n_low'] if worse_above else e['n_high']} runs)."),
            })
            shown += 1
            if shown == 3:
                break
        by_name = {r["parameter"]: r for r in ranges}
        for imp in importance[:2]:
            r = by_name.get(imp["parameter"])
            if r and imp["share"] >= 0.2 and (r["best_high"] - r["best_low"]) < 0.8 * (r["overall_high"] - r["overall_low"]):
                items.append({
                    "code": "best_range",
                    "params": {"parameter": r["parameter"], "low": r["best_low"], "high": r["best_high"],
                               "overall_median": r["overall_median"]},
                    "text": (f"The lowest-scrap runs kept {r['parameter']} between {_n(r['best_low'])} and "
                             f"{_n(r['best_high'])} (typical across all runs: {_n(r['overall_median'])})."),
                })
        if not any(i["code"] == "threshold_effect" for i in items):
            items.append({"code": "no_clear_threshold", "params": {},
                          "text": "No single parameter value separates good runs from bad ones with statistical confidence."})
    if lots.get("available"):
        for r in lots["lots"]:
            if r["significant"] and r["worse"]:
                items.append({
                    "code": "lot_effect",
                    "params": {"lot": r["lot"], "mean": r["mean_scrap_pct"], "rest_mean": r["rest_mean_scrap_pct"], "runs": r["runs"]},
                    "text": (f"Raw-material lot {r['lot']} ran at {_n(r['mean_scrap_pct'])}% scrap vs "
                             f"{_n(r['rest_mean_scrap_pct'])}% for the other lots ({r['runs']} runs)."),
                })
                break
    ctl = [d for d in deviations if d["kind"] == "control_limit"]
    if ctl:
        items.append({"code": "control_deviations", "params": {"count": len(ctl)},
                      "text": f"{len(ctl)} recent run(s) fall outside the process control limits or show a drift pattern."})
    return items[:max_items]
