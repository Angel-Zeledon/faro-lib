"""Sales files -> price/units series -> ForecastingCore elasticity (pricing module).

The pandas boundary of the optional pricing module: it reads a company's own
sales file, normalises it to one row per (SKU, day) with the units sold and the
units-weighted price, hands the arrays to `forecasting_core.pricing`, and
returns plain Python. Nothing here invents a price: a file with no price column
answers `no_price_column`.
"""
from __future__ import annotations

from typing import Optional

import pandas as pd

from backend.dataframes.io import read_dataframe

MAX_SKUS = 3000
RECENT_WINDOW_DAYS = 28
MAX_HISTORY_RUNS = 120
MIN_SKUS_FOR_CATEGORY = 3
POOLABLE_CODES = ("no_price_variation", "price_collinear_with_controls",
                  "insufficient_observations")

# Header spellings tried when the session's mapping does not name the column.
# Exact (case/space-insensitive) matches only: a wrong guess would be a number
# built from the wrong column.
_ALIASES = {
    "price": ("price", "precio", "precio_venta", "pvp", "selling_price", "unit_price",
              "precio_unitario"),
    "regular_price": ("regular_price", "precio_regular", "precio_base", "precio_lista", "list_price"),
    "promo_price": ("promo_price", "precio_promo", "precio_promocional", "promotional_price"),
    "promo": ("promo", "promocion", "oferta", "promotion", "is_promo", "en_promo"),
}
_TRUE = {"1", "true", "t", "yes", "y", "si", "sí", "promo", "x"}


def _norm(name) -> str:
    return str(name).strip().lower().replace(" ", "_")


def resolve_price_columns(header: list[str], mapped: dict) -> dict:
    """`{price, regular_price, promo_price, promo}` -> actual column or None.

    `mapped` is the session's canonical mapping (may be empty for a legacy
    session); a mapped column that is not in the file is ignored, an unmapped
    one is looked for by exact alias."""
    by_norm = {_norm(c): c for c in header}
    out = {}
    for field, aliases in _ALIASES.items():
        col = mapped.get(field)
        if col in header:
            out[field] = col
            continue
        out[field] = next((by_norm[a] for a in aliases if a in by_norm), None)
    return out


class _Ambiguous(Exception):
    """A number column whose dot may be a thousands separator or a decimal point."""


def _numeric(series: pd.Series) -> pd.Series:
    """A column as numbers, read the way the person wrote them.

    pandas reads "12,50" as text and `to_numeric` then makes it missing: a LatAm
    file lost every price (each product refused with `no_price`) and every
    fractional quantity. A text column is read with the stock importer's rule
    (`backend/utils/stock_import.py`), decided once per column: a decimal comma
    anywhere makes the dot a thousands separator, a dot before one or two digits
    makes it a decimal point. When neither settles it, "1.250" is 1250 or 1.25
    and `_Ambiguous` is raised rather than a guess."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    from backend.utils import stock_import

    texts = series.dropna().astype(str).str.strip()
    uniq = [u for u in texts.unique().tolist() if u]
    decimal_comma = stock_import.has_decimal_comma(uniq)
    if not decimal_comma and stock_import.dot_is_ambiguous(uniq):
        raise _Ambiguous()
    parsed = {u: stock_import.parse_number(u, decimal_comma=decimal_comma) for u in uniq}
    return texts.map(parsed).reindex(series.index).astype(float)


def _load(path: str, cols: dict) -> tuple[Optional[pd.DataFrame], Optional[str]]:
    """One row per (sku, date): units, units-weighted price, promo flag."""
    df = read_dataframe(path)
    header = list(df.columns)
    need = [cols.get("sku"), cols.get("date"), cols.get("units")]
    if any(c not in header for c in need):
        return None, "columns_missing"
    px = resolve_price_columns(header, cols.get("mapped") or {})
    if not px["price"] and not (px["promo_price"] and px["regular_price"]):
        return None, "no_price_column"

    try:
        units = _numeric(df[cols["units"]])
        regular = _numeric(df[px["regular_price"]]) if px["regular_price"] else None
        promo_price = _numeric(df[px["promo_price"]]) if px["promo_price"] else None
        price = _numeric(df[px["price"]]) if px["price"] else None
    except _Ambiguous:
        return None, "ambiguous_number_format"
    work = pd.DataFrame({
        "sku": df[cols["sku"]].astype(str),
        "date": pd.to_datetime(df[cols["date"]], errors="coerce").dt.normalize(),
        "units": units,
    })
    if price is None:
        price = promo_price.where(promo_price > 0, regular)
    work["price"] = price
    promo = pd.Series(False, index=df.index)
    if px["promo"]:
        raw = df[px["promo"]]
        num = pd.to_numeric(raw, errors="coerce")
        promo = (num > 0) | raw.astype(str).str.strip().str.lower().isin(_TRUE)
    elif regular is not None and promo_price is not None:
        promo = (promo_price > 0) & (regular > promo_price)
    elif regular is not None:
        promo = price < regular * 0.999
    work["promo"] = promo.fillna(False).astype(float)
    work = work.dropna(subset=["date", "units"])
    if work.empty:
        return None, "no_rows"
    priced = work["price"].notna() & (work["price"] > 0)
    work["pu"] = (work["price"] * work["units"]).where(priced, 0.0)
    work["priced_units"] = work["units"].where(priced, 0.0)
    work["price_sum"] = work["price"].where(priced, 0.0)
    work["price_n"] = priced.astype(float)
    g = work.groupby(["sku", "date"], sort=False, as_index=False).agg(
        units=("units", "sum"), pu=("pu", "sum"), pq=("priced_units", "sum"),
        ps=("price_sum", "sum"), pn=("price_n", "sum"), promo=("promo", "max"))
    g["price"] = (g["pu"] / g["pq"]).where(g["pq"] > 0, (g["ps"] / g["pn"]).where(g["pn"] > 0))
    return g[["sku", "date", "units", "price", "promo"]].sort_values(["sku", "date"]), None


def _json_safe(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if hasattr(v, "item"):
            v = v.item()
        out[k] = v
    return out


def analyze(path: str, cols: dict, categories: Optional[dict] = None) -> dict:
    """Elasticity for every SKU of the file.

    `cols`: `{sku, date, units, mapped}` (actual column names; `mapped` is the
    session's canonical mapping for the price/promo columns). `categories`:
    `{sku: category}` from the company's stock rows, used to pool a SKU whose own
    price barely moved. Returns `{"status": "ok", "skus": {...}, "meta": {...}}`
    or `{"status": <code>}` when the file cannot be analysed.
    """
    from forecasting_core.pricing import estimate_elasticity, estimate_elasticity_pooled

    frame, err = _load(path, cols)
    if err:
        return {"status": err}
    categories = categories or {}
    last_day = frame["date"].max()
    first_day = frame["date"].min()
    window = min(RECENT_WINDOW_DAYS, max(1, int((last_day - first_day).days) + 1))
    recent_cut = last_day - pd.Timedelta(days=window)
    recent_rows = frame[frame["date"] > recent_cut]
    recent = recent_rows.groupby("sku")["units"].sum() / window
    priced_recent = recent_rows.dropna(subset=["price"])
    priced_recent = priced_recent.assign(pu=priced_recent["price"] * priced_recent["units"])
    agg = priced_recent.groupby("sku").agg(pu=("pu", "sum"), u=("units", "sum"), p=("price", "mean"))
    recent_price = (agg["pu"] / agg["u"]).where(agg["u"] > 0, agg["p"])

    skus: dict[str, dict] = {}
    parts: dict[str, dict] = {}
    skipped = 0
    for sku, g in frame.groupby("sku", sort=False):
        if len(skus) >= MAX_SKUS:
            skipped += 1
            continue
        g = g.dropna(subset=["price"])
        est = estimate_elasticity(g["date"].values, g["units"].values, g["price"].values,
                                  g["promo"].values)
        own = _json_safe(est)
        entry = {"own": own, "category": None, "category_name": categories.get(sku),
                 "recent_units_per_day": float(recent.get(sku, 0.0)),
                 "recent_price": (float(recent_price[sku]) if sku in recent_price.index
                                  else (float(g["price"].iloc[-1]) if len(g) else None)),
                 "last_sale_date": str(g["date"].max().date()) if len(g) else None}
        skus[sku] = entry
        parts[sku] = {"dates": g["date"].values, "units": g["units"].values,
                      "prices": g["price"].values, "promo": g["promo"].values}

    # Pool by category for the SKUs that could not be estimated on their own.
    pooled_by_cat: dict[str, dict] = {}
    for sku, entry in skus.items():
        cat = entry["category_name"]
        if entry["own"]["status"] == "ok" or entry["own"].get("code") not in POOLABLE_CODES:
            continue
        if not cat:
            entry["category"] = {"status": "refused", "code": "category_unknown"}
            continue
        if cat not in pooled_by_cat:
            members = [parts[s] for s, e in skus.items() if e["category_name"] == cat]
            res = _json_safe(estimate_elasticity_pooled(members))
            if res.get("status") == "ok" and res.get("n_skus", 0) < MIN_SKUS_FOR_CATEGORY:
                res = {"status": "refused", "code": "category_too_small", "n_skus": res["n_skus"]}
            pooled_by_cat[cat] = res
        entry["category"] = pooled_by_cat[cat]

    return {"status": "ok", "skus": skus, "meta": {
        "first_date": str(first_day.date()), "last_date": str(last_day.date()),
        "n_skus_in_file": int(frame["sku"].nunique()), "n_skus_skipped": skipped,
        "recent_window_days": window,
    }}


def sku_history(path: str, cols: dict, sku: str) -> dict:
    """The price a SKU actually sold at, as runs of constant price (change points),
    plus how many units each run sold. `{"status": ..., "runs": [...]}`."""
    frame, err = _load(path, cols)
    if err:
        return {"status": err, "runs": []}
    g = frame[frame["sku"] == str(sku)].dropna(subset=["price"])
    if g.empty:
        return {"status": "sku_not_in_file", "runs": []}
    g = g.assign(price=g["price"].round(2))
    run_id = (g["price"] != g["price"].shift()).cumsum()
    runs = []
    for _, r in g.groupby(run_id, sort=True):
        runs.append({
            "from": str(r["date"].min().date()), "to": str(r["date"].max().date()),
            "price": float(r["price"].iloc[0]), "units": float(r["units"].sum()),
            "days_with_sales": int(len(r)), "promo": bool(r["promo"].max() > 0),
        })
    return {"status": "ok", "runs": runs[-MAX_HISTORY_RUNS:], "n_runs": len(runs)}
