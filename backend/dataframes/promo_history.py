"""Sales history with its promotion flags, for learning what a promotion does.

Plain Python out (``{sku: [(iso_date, units, promoted), ...]}``), pandas inside.
A row counts as promoted when the file says so: a promotion flag column that is
true, a promotion type that names something other than "no promotion", or a
promotion price that is present. Past PLANNED promotions can be added as extra
windows so a company that never had those columns still learns from its own
plans once their dates have passed.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import pandas as pd

from backend.dataframes.io import read_dataframe

# Values of a promotion flag / type column that mean "this row was not promoted".
# Spanish entries are vocabulary of the customers' own files (CLAUDE.md, language).
_NOT_PROMOTED = {
    "", "0", "0.0", "false", "no", "n", "none", "null", "nan", "n/a", "na", "-",
    "regular", "normal", "ninguna", "ninguno", "sin promocion", "sin promoción",
    "sem promocao", "sem promoção",
}


def _promoted(series: pd.Series) -> pd.Series:
    text = series.astype(str).str.strip().str.lower()
    return ~text.isin(_NOT_PROMOTED)


def read_observations(
    path: str,
    *,
    date_col: str,
    target_col: str,
    sku_col: str,
    promo_col: Optional[str] = None,
    promo_type_col: Optional[str] = None,
    promo_price_col: Optional[str] = None,
    only_skus: Optional[set] = None,
    extra_windows: Optional[dict] = None,
) -> dict:
    """``{"observations": {sku: [(iso, units, promoted)]}, "has_flags": bool,
    "flagged_skus": set}`` or ``{"error": code}``.

    ``flagged_skus`` names the SKUs the FILE flags as promoted on some row (the
    planned windows below do not count), so a caller that read more SKUs than
    it learns from can tell whether its own subset had flags.

    ``extra_windows`` is ``{sku: [(start_iso, end_iso), ...]}``: the days of those
    windows that fall inside the SKU's own history count as promoted.
    """
    df = read_dataframe(path)
    needed = [date_col, target_col, sku_col]
    if any(c not in df.columns for c in needed):
        return {"error": "columns_missing"}
    flag_cols = [c for c in (promo_col, promo_type_col, promo_price_col)
                 if c and c in df.columns]

    work = df[[*needed, *flag_cols]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
    work[target_col] = pd.to_numeric(work[target_col], errors="coerce")
    work = work.dropna(subset=[date_col, target_col])
    if work.empty:
        return {"error": "no_rows"}
    work[sku_col] = work[sku_col].astype(str)
    if only_skus is not None:
        work = work[work[sku_col].isin(only_skus)]

    flag = pd.Series(False, index=work.index)
    for c, kind in ((promo_col, "flag"), (promo_type_col, "type"), (promo_price_col, "price")):
        if not c or c not in work.columns:
            continue
        if kind == "price":
            flag |= pd.to_numeric(work[c], errors="coerce").fillna(0) > 0
        else:
            flag |= _promoted(work[c])
    work["__promo"] = flag
    work["__day"] = work[date_col].dt.normalize()

    grouped = work.groupby([sku_col, "__day"], as_index=False).agg(
        units=(target_col, "sum"), promo=("__promo", "max"))
    flagged_skus = (
        {str(s) for s in grouped.loc[grouped["promo"].astype(bool), sku_col]}
        if flag_cols else set())
    out: dict[str, list] = {}
    for sku, day, units, promo in zip(grouped[sku_col], grouped["__day"],
                                      grouped["units"], grouped["promo"]):
        out.setdefault(str(sku), []).append((day.strftime("%Y-%m-%d"), float(units), bool(promo)))

    for sku, windows in (extra_windows or {}).items():
        rows = out.get(sku)
        if not rows:
            continue
        days = sorted(date.fromisoformat(r[0]) for r in rows)
        gaps = sorted((b - a).days for a, b in zip(days, days[1:]))
        coarse = bool(gaps) and gaps[len(gaps) // 2] > 1
        if coarse:
            # Weekly (or coarser) rows: the rows inside a window are the promoted ones.
            spans = [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in windows]
            out[sku] = [(iso, u, f or any(a <= date.fromisoformat(iso) <= b for a, b in spans))
                        for iso, u, f in rows]
            continue
        for start, end in windows:
            d, e = max(date.fromisoformat(start), days[0]), min(date.fromisoformat(end), days[-1])
            while d <= e:
                rows.append((d.isoformat(), 0.0, True))
                d += timedelta(days=1)
    return {"observations": out, "has_flags": bool(flag_cols) and bool(flag.any()),
            "flagged_skus": flagged_skus}
