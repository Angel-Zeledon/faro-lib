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
    # Cell for cell: a merge re-writes the WHOLE history, so reading it with
    # type inference turned the code "00123" into 123 (another product as far
    # as every later join is concerned) and every quantity into "5.0".
    old = _read_as_text(existing_path, None)
    new = _read_as_text(incoming, _fmt_of_suffix(incoming_suffix))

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


# -- Keeping a dataset in step with a database ----------------------------------

def _read_cells(source) -> pd.DataFrame:
    """A CSV read cell for cell: every value stays the text it was written as,
    so a code like "00123" is not turned into 123 and an empty cell stays empty.
    (`merge_sales` infers types, which a re-written history must not.)"""
    from backend.dataframes.io import _csv_sep, read_csv_any_encoding

    sep = _csv_sep(source)
    buf = _io.BytesIO(source) if isinstance(source, bytes) else source
    df = read_csv_any_encoding(buf, sep=sep, dtype=str, keep_default_na=False)
    df.columns = [str(c) for c in df.columns]
    return df


def _read_as_text(source, fmt: Optional[str]) -> pd.DataFrame:
    """Any table as text cells. A CSV is read as text from the start (nothing
    is inferred, so nothing is lost); a binary format (Excel, Parquet, JSON)
    has real types already, which are written back as their plain text."""
    from backend.dataframes.io import _fmt_from_path

    resolved = fmt or (_fmt_from_path(source) if isinstance(source, str) else "csv")
    if resolved == "csv":
        return _read_cells(source)
    df = _read_df(source, fmt, None)
    df.columns = [str(c) for c in df.columns]
    return df.astype(object).where(pd.notna(df), "").astype(str)


def _canonical(df: pd.DataFrame) -> pd.DataFrame:
    """Rows in an order that does not depend on the order the database returned
    them in: a query without ORDER BY must not read as "the sales changed"."""
    if df.empty:
        return df.reset_index(drop=True)
    return df.sort_values(list(df.columns), kind="stable").reset_index(drop=True)


def latest_date(path: str, date_col: str) -> Optional[str]:
    """The newest readable date in a stored sales file, ISO, or None."""
    df = _read_cells(path)
    if date_col not in df.columns or df.empty:
        return None
    dates = _parse_dates(df[date_col])
    newest = dates.max()
    return None if pd.isna(newest) else newest.date().isoformat()


def replace_window(existing_path: str, incoming_path: str, *, date_col: str,
                   since: str) -> tuple[Optional[bytes], dict]:
    """Replace every stored row dated `since` or later with the incoming rows
    dated `since` or later; rows before `since` are kept as they are.

    Why a window and not `merge_sales`: a database query returns what is true
    NOW for the days it covers. A sale cancelled in the ERP has to disappear
    from those days, and an invoice with two lines of the same product on one
    day is two rows, not one row that replaces the other. Re-reading the last
    days and swapping them in gets both right; a key-by-key merge gets neither.

    Incoming rows before `since` are ignored, so a full read (a query the
    database could not filter) gives the same result as a filtered one. Stored
    rows whose date cannot be read are kept; incoming ones are skipped and
    counted.

    Returns (CSV bytes, stats), or (None, stats) when the window holds exactly
    the rows it held already (in any order): nothing is written, so an
    unchanged database never produces a new version of the file.
    """
    old = _read_cells(existing_path)
    new = _read_cells(incoming_path)
    if date_col not in old.columns:
        raise SalesMergeError("sales_sync_date_column_missing",
                              "The stored file has no column with that name", column=date_col)
    missing = [c for c in old.columns if c not in new.columns]
    extra = [c for c in new.columns if c not in old.columns]
    if missing or extra:
        raise SalesMergeError(
            "sales_append_columns_differ",
            "The query no longer returns the same columns as the stored data",
            missing=", ".join(missing[:10]), extra=", ".join(extra[:10]),
        )
    new = new[list(old.columns)]
    start = pd.Timestamp(since).normalize()

    old_dates = _parse_dates(old[date_col])
    new_dates = _parse_dates(new[date_col])
    unreadable = int(new_dates.isna().sum())
    in_old_window = (old_dates >= start).fillna(False).to_numpy(dtype=bool)
    in_new_window = (new_dates >= start).fillna(False).to_numpy(dtype=bool)

    kept = old[~in_old_window]
    old_window = _canonical(old[in_old_window])
    new_window = _canonical(new[in_new_window])
    newest = new_dates[in_new_window].max() if in_new_window.any() else pd.NaT
    if pd.isna(newest):
        newest = old_dates.max()

    stats = {
        "since": start.date().isoformat(),
        "previous_rows": int(len(old)),
        "window_rows_before": int(len(old_window)),
        "window_rows_after": int(len(new_window)),
        "read_rows": int(len(new)),
        "skipped_unreadable_date": unreadable,
        "total_rows": int(len(kept) + len(new_window)),
        "latest_date": None if pd.isna(newest) else newest.date().isoformat(),
        "changed": True,
    }
    if old_window.equals(new_window):
        stats["changed"] = False
        stats["total_rows"] = int(len(old))
        return None, stats

    merged = pd.concat([kept, new_window], ignore_index=True)
    buf = _io.StringIO()
    merged.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8"), stats
