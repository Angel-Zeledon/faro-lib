"""Add new sales to a stored sales file without reloading the history.

Every other way into a dataset replaces the whole file. That made a daily file
with only yesterday's sales, or the history of one new product, a destructive
upload: it wiped the history it was meant to extend. This merges instead.

The rule is the one a person would apply by hand: a row is identified by its
date and its product (and its store when the file has one). A row whose key is
new is ADDED; a row whose key already exists REPLACES the stored one (a
corrected figure for a day already loaded). Nothing in the stored history is
ever removed, so sending the same file twice changes nothing and sending the
full history again is harmless.

Dates are compared, not their spelling: "2026-01-31" and "31/01/2026" are the
same day. The stored rows keep their original cells; only the comparison
parses. A new row whose date cannot be read is not added, and is counted.
"""
from __future__ import annotations

import io as _io
from typing import Optional

import pandas as pd

from backend.dataframes.io import _read_df


class SalesMergeError(ValueError):
    """A merge that cannot be done safely. `code` is the AppError code."""

    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = params


def _fmt_of_suffix(suffix: str) -> str:
    return {".xlsx": "excel", ".xls": "excel", ".json": "json",
            ".parquet": "parquet"}.get((suffix or "").lower(), "csv")


def _parse_dates(values: pd.Series) -> pd.Series:
    """ISO first (unambiguous), then day-first for the rest, as the training
    loader reads them. Returns normalised day timestamps (NaT when unreadable)."""
    as_text = values.astype(str).str.strip()
    iso = pd.to_datetime(as_text, format="ISO8601", errors="coerce")
    rest = iso.isna()
    if rest.any():
        iso.loc[rest] = pd.to_datetime(as_text[rest], dayfirst=True, errors="coerce")
    return iso.dt.normalize()


def _key_frame(df: pd.DataFrame, date_col: str, key_cols: list[str]) -> pd.DataFrame:
    keys = pd.DataFrame({"__date": _parse_dates(df[date_col])}, index=df.index)
    for c in key_cols:
        keys[f"__k_{c}"] = df[c].astype(str).str.strip()
    return keys


def merge_sales(existing_path: str, incoming: bytes, incoming_suffix: str, *,
                date_col: str, key_cols: list[str]) -> tuple[bytes, dict]:
    """Return (merged CSV bytes, stats) for `incoming` added onto the file at
    `existing_path`. Raises SalesMergeError when the two files cannot be merged
    without guessing (different columns, a key column missing, nothing readable).
    """
    old = _read_df(existing_path, None, None)
    new = _read_df(incoming, _fmt_of_suffix(incoming_suffix), None)
    old.columns = [str(c) for c in old.columns]
    new.columns = [str(c) for c in new.columns]

    needed = [date_col, *key_cols]
    missing_in_old = [c for c in needed if c not in old.columns]
    if missing_in_old:
        raise SalesMergeError("sales_append_key_unknown",
                              "The stored file has no column for the date or the product",
                              columns=", ".join(missing_in_old))
    missing = [c for c in old.columns if c not in new.columns]
    extra = [c for c in new.columns if c not in old.columns]
    if missing or extra:
        raise SalesMergeError(
            "sales_append_columns_differ",
            "The new file does not have the same columns as the stored one",
            missing=", ".join(missing[:10]), extra=", ".join(extra[:10]),
        )
    new = new[list(old.columns)]
    if new.empty:
        raise SalesMergeError("sales_append_empty", "The new file has no rows")

    new_keys = _key_frame(new, date_col, key_cols)
    unreadable = int(new_keys["__date"].isna().sum())
    if unreadable == len(new):
        raise SalesMergeError("sales_append_no_dates",
                              "No date in the new file could be read", column=date_col)
    keep_new = new_keys["__date"].notna()
    new, new_keys = new[keep_new], new_keys[keep_new]
    # Within the new file itself the last row of a key wins, like over the old one.
    dup_inside = new_keys.duplicated(keep="last")
    new, new_keys = new[~dup_inside], new_keys[~dup_inside]

    old_keys = _key_frame(old, date_col, key_cols)
    key_names = list(new_keys.columns)
    old_index = pd.MultiIndex.from_frame(old_keys[key_names].astype(str))
    new_index = pd.MultiIndex.from_frame(new_keys[key_names].astype(str))
    replaced_mask = old_index.isin(new_index)
    # An old row with an unreadable date never matches anything: it stays.
    replaced_mask &= old_keys["__date"].notna().to_numpy()
    replaced = int(replaced_mask.sum())

    merged = pd.concat([old[~replaced_mask], new], ignore_index=True)
    merged_keys = pd.concat([old_keys[~replaced_mask], new_keys], ignore_index=True)
    order = merged_keys.sort_values(
        [k for k in key_names if k != "__date"] + ["__date"], kind="stable",
        na_position="first").index
    merged = merged.loc[order]

    buf = _io.StringIO()
    merged.to_csv(buf, index=False)
    stats = {
        "previous_rows": int(len(old)),
        "incoming_rows": int(len(new) + unreadable + int(dup_inside.sum())),
        "added": int(len(new) - replaced),
        "replaced": replaced,
        "skipped_unreadable_date": unreadable,
        "total_rows": int(len(merged)),
        "products_new": int(len(set(new_keys[key_names[1]]) - set(old_keys[key_names[1]])))
        if len(key_names) > 1 else 0,
    }
    return buf.getvalue().encode("utf-8"), stats


def sales_key_from_columns(columns: list[str]) -> Optional[tuple[str, list[str]]]:
    """Last resort when no confirmed mapping names the columns: the common
    Spanish/English header names. None when it cannot be told for sure."""
    low = {c.strip().lower(): c for c in columns}
    date = next((low[n] for n in ("fecha", "date", "dia", "día", "semana", "week", "mes", "month") if n in low), None)
    sku = next((low[n] for n in ("sku", "codigo", "código", "producto", "product", "item", "articulo", "artículo") if n in low), None)
    if not date or not sku:
        return None
    store = next((low[n] for n in ("tienda", "store", "sucursal", "bodega", "warehouse") if n in low), None)
    return date, [sku] + ([store] if store else [])
