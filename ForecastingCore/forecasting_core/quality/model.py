"""Scrap % as a function of the process parameters, with an honest error.

Gradient boosting when there are enough runs, a ridge regression when there are
few. Both are scored by k-fold cross-validation: every reported error is on runs
the model did not see. A model that does no better than predicting the mean is
declared unreliable (`reliable = False`), and the recommendations built on it
are withheld by the caller.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from forecasting_core.quality import settings as S


def usable_parameters(df: pd.DataFrame, params: list[str]) -> tuple[list[str], list[dict]]:
    """Keep parameters that vary and are mostly present; say why the rest went."""
    kept, dropped = [], []
    for p in params:
        col = pd.to_numeric(df[p], errors="coerce")
        if col.notna().mean() < S.MIN_PARAM_COVERAGE:
            dropped.append({"parameter": p, "reason": "mostly_missing"})
        elif col.nunique(dropna=True) <= 1:
            dropped.append({"parameter": p, "reason": "constant"})
        else:
            kept.append(p)
    return kept, dropped


def _make_model(n: int, seed: int):
    if n >= S.GBM_MIN_RUNS:
        import lightgbm as lgb
        return "gradient_boosting", lgb.LGBMRegressor(
            n_estimators=150, learning_rate=0.05, num_leaves=8,
            min_child_samples=max(5, n // 50), subsample=0.8, subsample_freq=1,
            colsample_bytree=0.9, random_state=seed, n_jobs=1, verbose=-1)
    return "linear", make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                   Ridge(alpha=1.0))


def _folds(n: int) -> int:
    return S.CV_FOLDS if n >= 50 else 3


def fit_and_validate(X: pd.DataFrame, y: np.ndarray, seed: int = 0) -> dict:
    """Cross-validate, then fit on everything. Returns the metrics, the
    out-of-fold prediction of every run, the permutation importance measured on
    held-out folds, and the final model."""
    n = len(y)
    kind, _ = _make_model(n, seed)
    rng = np.random.default_rng(seed)
    oof = np.full(n, np.nan)
    base_oof = np.full(n, np.nan)
    drops = np.zeros(X.shape[1])
    counts = 0
    for tr, te in KFold(_folds(n), shuffle=True, random_state=seed).split(X):
        _, m = _make_model(n, seed)
        m.fit(X.iloc[tr], y[tr])
        pred = m.predict(X.iloc[te])
        oof[te] = pred
        base_oof[te] = y[tr].mean()
        err0 = np.abs(y[te] - pred).mean()
        for j, col in enumerate(X.columns):
            worse = []
            for _r in range(3):
                Xs = X.iloc[te].copy()
                Xs[col] = rng.permutation(Xs[col].to_numpy())
                worse.append(np.abs(y[te] - m.predict(Xs)).mean() - err0)
            drops[j] += float(np.mean(worse))
        counts += 1
    drops /= max(counts, 1)

    resid = y - oof
    sst = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float((resid ** 2).sum()) / sst if sst > 0 else 0.0
    mae = float(np.abs(resid).mean())
    base_mae = float(np.abs(y - base_oof).mean())
    reliable = bool(r2 >= S.RELIABLE_R2 and mae < 0.95 * base_mae)

    _, final = _make_model(n, seed)
    final.fit(X, y)

    pos = np.clip(drops, 0, None)
    total = pos.sum()
    importance = []
    for j, col in enumerate(X.columns):
        rho = _spearman(X[col].to_numpy(dtype=float), y)
        importance.append({
            "parameter": col,
            "importance": float(pos[j]),
            "share": float(pos[j] / total) if total > 0 else 0.0,
            "direction": "none" if rho is None or abs(rho) < 0.05 else ("up" if rho > 0 else "down"),
            "spearman": rho,
        })
    importance.sort(key=lambda d: d["importance"], reverse=True)

    return {
        "model": {
            "kind": kind, "runs": n, "folds": _folds(n),
            "cv_mae": mae, "cv_rmse": float(np.sqrt((resid ** 2).mean())),
            "cv_r2": r2, "baseline_mae": base_mae, "reliable": reliable,
            "target_mean": float(y.mean()), "target_std": float(y.std()),
        },
        "oof": oof, "final": final, "importance": importance,
    }


def _spearman(x: np.ndarray, y: np.ndarray):
    ok = ~np.isnan(x)
    if ok.sum() < 5 or np.nanstd(x) == 0:
        return None
    rho = stats.spearmanr(x[ok], y[ok]).statistic
    return None if rho is None or np.isnan(rho) else float(rho)


def threshold_effect(x: np.ndarray, y: np.ndarray, n_params: int) -> dict | None:
    """Best single split of one parameter on the scrap rate.

    Candidates are the 10th..90th percentiles (17 of them) with at least 10% of
    the runs on each side; the split with the largest Welch t is kept. The
    p-value (Mann-Whitney) is multiplied by the candidates tried and by the
    parameters scanned (Bonferroni), so a split found by searching is not
    reported as if it had been hypothesised."""
    ok = ~np.isnan(x)
    x, y = x[ok], y[ok]
    n = len(x)
    if n < 20 or np.unique(x).size < 2:
        return None
    min_side = max(5, int(0.1 * n))
    cands = np.unique(np.quantile(x, np.linspace(0.1, 0.9, 17)))
    best = None
    for c in cands:
        lo, hi = y[x <= c], y[x > c]
        if len(lo) < min_side or len(hi) < min_side:
            continue
        se = np.sqrt(lo.var(ddof=1) / len(lo) + hi.var(ddof=1) / len(hi))
        t = abs(hi.mean() - lo.mean()) / se if se > 0 else 0.0
        if best is None or t > best[0]:
            best = (t, float(c), lo, hi)
    if best is None:
        return None
    _, c, lo, hi = best
    # The split point is reported midway to the next observed value above it.
    above = x[x > c]
    thr = float((c + above.min()) / 2) if above.size else c
    p = float(stats.mannwhitneyu(lo, hi, alternative="two-sided").pvalue)
    p_adj = min(1.0, p * len(cands) * max(n_params, 1))
    return {
        "threshold": thr, "n_low": int(len(lo)), "n_high": int(len(hi)),
        "mean_low": float(lo.mean()), "mean_high": float(hi.mean()),
        "p_value": p, "p_adjusted": p_adj, "significant": bool(p_adj < S.ALPHA),
        "higher_side_is_worse": bool(hi.mean() > lo.mean()),
    }


def best_ranges(df: pd.DataFrame, params: list[str], scrap_col: str = "scrap_pct") -> list[dict]:
    """Where the parameters sat in the lowest-scrap quarter of the runs."""
    cut = df[scrap_col].quantile(S.TARGET_QUANTILE)
    best = df[df[scrap_col] <= cut]
    out = []
    for p in params:
        col = pd.to_numeric(df[p], errors="coerce")
        b = pd.to_numeric(best[p], errors="coerce").dropna()
        if b.size < 5 or col.dropna().empty:
            continue
        out.append({
            "parameter": p, "best_low": float(b.quantile(0.1)), "best_high": float(b.quantile(0.9)),
            "best_median": float(b.median()), "overall_median": float(col.median()),
            "overall_low": float(col.quantile(0.1)), "overall_high": float(col.quantile(0.9)),
        })
    return out
