"""Price elasticity of demand from a company's own sales history.

Model (constant elasticity, the standard in retail pricing): for one SKU

    ln(units_t) = a + e * ln(price_t) + trend_t + dow_t + month_t + promo_t + noise

`e` is the price elasticity: a +1% price change moves units by about `e`%. The
controls keep seasonality, a slow trend and promotions from being mistaken for
a price effect (a December price rise that coincides with December demand
would otherwise read as "demand rises with price").

Honesty rules, in code:

* Nothing is estimated from a price that never moved. `no_price_variation`
  and `price_collinear_with_controls` are refusals with a code, never a number.
* Every estimate carries its standard error and a confidence interval and the
  price range it was observed on; a caller must not extrapolate far past it.
* Rows with no units sold are dropped (their log is undefined) and counted, so
  the selection is visible rather than silent.

When one SKU has too little price variation, `estimate_elasticity_pooled`
pools the SKUs of a category with a per-SKU intercept (within estimator): the
category's average response, honest about the number of SKUs behind it.

Pure numpy/scipy, no I/O.
"""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np

MIN_OBSERVATIONS = 20
MIN_OBSERVATIONS_POOLED_SKU = 10
# The log price must move by at least this much (standard deviation) ...
MIN_LOG_PRICE_STD = 0.02
# ... and at least this share of the rows must sit away from the usual price.
MIN_SHARE_AWAY = 0.10
AWAY_FROM_MEDIAN = 0.02
# After the controls take their part, this much price movement must remain.
MIN_RESIDUAL_LOG_PRICE_STD = 0.01
MIN_DEGREES_OF_FREEDOM = 8
DOW_MIN_ROWS = 42
MONTH_MIN_ROWS = 60
MONTH_MIN_SPAN_DAYS = 300
PROMO_MIN_EACH = 3


def _refusal(code: str, **extra) -> dict:
    out = {"status": "refused", "code": code, "elasticity": None,
           "ci_low": None, "ci_high": None}
    out.update(extra)
    return out


def _clean(dates, units, prices, promo) -> Optional[dict]:
    d = np.asarray(list(dates), dtype="datetime64[D]")
    u = np.asarray(list(units), dtype=float)
    p = np.asarray(list(prices), dtype=float)
    pr = (np.asarray(list(promo), dtype=float) > 0) if promo is not None else np.zeros(len(d), bool)
    if not (len(d) == len(u) == len(p) == len(pr)):
        raise ValueError("dates, units, prices and promo must have the same length")
    ok = np.isfinite(u) & np.isfinite(p) & (p > 0) & ~np.isnat(d)
    n_valid_price = int(ok.sum())
    pos = ok & (u > 0)
    order = np.argsort(d[pos], kind="stable")
    return {
        "d": d[pos][order], "u": u[pos][order], "p": p[pos][order], "promo": pr[pos][order],
        "n_input": int(len(d)), "n_valid": n_valid_price,
        "n_zero_units": int((ok & (u <= 0)).sum()),
    }


def _period_days(d: np.ndarray) -> float:
    if len(d) < 2:
        return 1.0
    gaps = np.diff(d).astype("timedelta64[D]").astype(float)
    gaps = gaps[gaps > 0]
    return float(np.median(gaps)) if len(gaps) else 1.0


def _controls(d: np.ndarray, promo: np.ndarray, period_days: float) -> tuple[np.ndarray, list[str]]:
    """Control columns (without intercept) and their names."""
    n = len(d)
    cols: list[np.ndarray] = []
    names: list[str] = []
    t0 = d.min()
    span = float((d.max() - d.min()).astype(float))
    cols.append(((d - t0).astype(float)) / 365.0)
    names.append("trend")
    if period_days <= 1.5 and n >= DOW_MIN_ROWS:
        dow = ((d.astype("datetime64[D]").astype(int) + 3) % 7)  # 1970-01-01 was a Thursday
        for k in range(1, 7):
            cols.append((dow == k).astype(float))
        names.append("day_of_week")
    if n >= MONTH_MIN_ROWS and span >= MONTH_MIN_SPAN_DAYS:
        month = d.astype("datetime64[M]").astype(int) % 12
        for k in range(1, 12):
            cols.append((month == k).astype(float))
        names.append("month")
    n_promo = int(promo.sum())
    if n_promo >= PROMO_MIN_EACH and (n - n_promo) >= PROMO_MIN_EACH:
        cols.append(promo.astype(float))
        names.append("promo")
    return np.column_stack(cols), names


def _fit(y: np.ndarray, lp: np.ndarray, controls: np.ndarray, *, intercept: bool,
         extra_df: int, confidence: float) -> dict:
    """OLS of y on [lp, controls (, 1)]; returns the lp coefficient with its CI."""
    from scipy import stats

    keep = [j for j in range(controls.shape[1]) if np.ptp(controls[:, j]) > 1e-12]
    C = controls[:, keep] if keep else np.zeros((len(y), 0))
    # What price movement is left once the controls have taken their share?
    if C.shape[1] or intercept:
        Z = np.column_stack([C, np.ones(len(y))]) if intercept else C
        beta_z, *_ = np.linalg.lstsq(Z, lp, rcond=None)
        resid_lp = lp - Z @ beta_z
    else:
        resid_lp = lp
    if float(np.std(resid_lp)) < MIN_RESIDUAL_LOG_PRICE_STD:
        return {"refused": "price_collinear_with_controls"}
    X = np.column_stack([lp, C] + ([np.ones(len(y))] if intercept else []))
    rank = int(np.linalg.matrix_rank(X))
    df = len(y) - rank - extra_df
    if df < MIN_DEGREES_OF_FREEDOM:
        return {"refused": "insufficient_observations"}
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    sigma2 = float(resid @ resid) / df
    cov = sigma2 * np.linalg.pinv(X.T @ X)
    se = float(np.sqrt(max(cov[0, 0], 0.0)))
    tcrit = float(stats.t.ppf(0.5 + confidence / 2.0, df))
    e = float(beta[0])
    ss_tot = float(((y - y.mean()) ** 2).sum()) if intercept else float((y ** 2).sum())
    r2 = 1.0 - float(resid @ resid) / ss_tot if ss_tot > 0 else 0.0
    promo_coef = None
    return {"elasticity": e, "se": se, "ci_low": e - tcrit * se, "ci_high": e + tcrit * se,
            "df": int(df), "r2": r2, "promo_coef": promo_coef, "beta": beta, "kept": keep}


def _price_summary(c: dict) -> dict:
    p = c["p"]
    return {
        "price_min": float(p.min()), "price_max": float(p.max()),
        "price_median": float(np.median(p)), "price_last": float(p[-1]),
        "first_date": str(c["d"].min()), "last_date": str(c["d"].max()),
        "n_distinct_prices": int(len(np.unique(np.round(p, 2)))),
    }


def _variation_ok(p: np.ndarray) -> bool:
    lp = np.log(p)
    if float(np.std(lp)) < MIN_LOG_PRICE_STD:
        return False
    away = np.abs(p / np.median(p) - 1.0) >= AWAY_FROM_MEDIAN
    return float(away.mean()) >= MIN_SHARE_AWAY


def estimate_elasticity(dates: Sequence, units: Sequence[float], prices: Sequence[float],
                        promo: Optional[Sequence] = None, *, confidence: float = 0.95) -> dict:
    """Elasticity of one SKU. One row per period (aggregate stores first).

    Returns `{"status": "ok", "elasticity", "se", "ci_low", "ci_high", ...}` or
    `{"status": "refused", "code": ...}` with one of `no_price`,
    `insufficient_observations`, `no_price_variation`,
    `price_collinear_with_controls`.
    """
    c = _clean(dates, units, prices, promo)
    base = {"n_input": c["n_input"], "n_zero_units": c["n_zero_units"], "scope": "sku"}
    if c["n_valid"] == 0:
        return _refusal("no_price", **base)
    n = len(c["d"])
    if n < MIN_OBSERVATIONS:
        return _refusal("insufficient_observations", n_obs=n, **base)
    summary = _price_summary(c)
    if not _variation_ok(c["p"]):
        return _refusal("no_price_variation", n_obs=n, **summary, **base)
    period = _period_days(c["d"])
    controls, names = _controls(c["d"], c["promo"], period)
    fit = _fit(np.log(c["u"]), np.log(c["p"]), controls, intercept=True,
               extra_df=0, confidence=confidence)
    if "refused" in fit:
        return _refusal(fit["refused"], n_obs=n, **summary, **base)
    return {
        "status": "ok", "code": None, "n_obs": n, "period_days": period,
        "elasticity": fit["elasticity"], "se": fit["se"],
        "ci_low": fit["ci_low"], "ci_high": fit["ci_high"],
        "confidence": confidence, "df": fit["df"], "r2": fit["r2"],
        "controls": names, "n_promo": int(c["promo"].sum()),
        "recent_units_per_day": _recent_rate(c), **summary, **base,
    }


def _recent_rate(c: dict, window_days: int = 28) -> float:
    """Units per day over the last `window_days` observed (zero-sale days dropped
    by the cleaning are NOT counted here either: a rate of sales days only is
    reported and labelled as such by callers that need the caveat)."""
    d, u = c["d"], c["u"]
    period = _period_days(d)
    cutoff = d.max() - np.timedelta64(int(max(window_days, period * 4)), "D")
    sel = d > cutoff
    span = max(float((d[sel].max() - d[sel].min()).astype(float)) + period, period)
    return float(u[sel].sum() / span)


def estimate_elasticity_pooled(groups: Sequence[dict], *, confidence: float = 0.95) -> dict:
    """Category-level elasticity: SKUs pooled with a per-SKU intercept.

    `groups`: [{"dates", "units", "prices", "promo"(optional)}, ...]. SKUs with
    fewer than `MIN_OBSERVATIONS_POOLED_SKU` usable rows are left out (counted).
    """
    parts, used, skipped = [], 0, 0
    for g in groups:
        c = _clean(g["dates"], g["units"], g["prices"], g.get("promo"))
        if len(c["d"]) < MIN_OBSERVATIONS_POOLED_SKU:
            skipped += 1
            continue
        parts.append(c)
    base = {"scope": "pooled", "n_skus": len(parts), "n_skus_skipped": skipped}
    if not parts:
        return _refusal("insufficient_observations", n_obs=0, **base)
    ys, lps, ctl, gid = [], [], [], []
    names: list[str] = []
    for i, c in enumerate(parts):
        period = _period_days(c["d"])
        controls, names_i = _controls(c["d"], c["promo"], period)
        # Pooled controls must share one layout: rebuild a fixed-width block.
        ctl.append(_fixed_width(controls, names_i))
        ys.append(np.log(c["u"]))
        lps.append(np.log(c["p"]))
        gid.append(np.full(len(c["d"]), i))
        for nm in names_i:
            if nm not in names:
                names.append(nm)
    y, lp, G = np.concatenate(ys), np.concatenate(lps), np.concatenate(gid)
    C = np.vstack(ctl)

    def demean(v):
        out = v.astype(float).copy()
        for i in range(len(parts)):
            m = G == i
            out[m] = v[m] - v[m].mean(axis=0)
        return out

    n = len(y)
    all_p = np.concatenate([c["p"] for c in parts])
    # Variation is judged WITHIN each SKU (the within estimator only uses it).
    lp_w = demean(lp)
    if float(np.std(lp_w)) < MIN_LOG_PRICE_STD / 2:
        return _refusal("no_price_variation", n_obs=n, **base)
    fit = _fit(demean(y), lp_w, demean(C), intercept=False, extra_df=len(parts),
               confidence=confidence)
    if "refused" in fit:
        return _refusal(fit["refused"], n_obs=n, **base)
    return {
        "status": "ok", "code": None, "n_obs": n,
        "elasticity": fit["elasticity"], "se": fit["se"],
        "ci_low": fit["ci_low"], "ci_high": fit["ci_high"],
        "confidence": confidence, "df": fit["df"], "r2": fit["r2"],
        "controls": names, "price_min": float(all_p.min()), "price_max": float(all_p.max()),
        **base,
    }


_BLOCK_WIDTHS = {"trend": 1, "day_of_week": 6, "month": 11, "promo": 1}
_BLOCK_ORDER = ("trend", "day_of_week", "month", "promo")


def _fixed_width(controls: np.ndarray, names: list[str]) -> np.ndarray:
    """Place each control block of a SKU in its fixed slot (zeros when absent)."""
    out = np.zeros((controls.shape[0], sum(_BLOCK_WIDTHS.values())))
    src = 0
    for nm in names:
        w = _BLOCK_WIDTHS[nm]
        dst = sum(_BLOCK_WIDTHS[b] for b in _BLOCK_ORDER[:_BLOCK_ORDER.index(nm)])
        out[:, dst:dst + w] = controls[:, src:src + w]
        src += w
    return out
