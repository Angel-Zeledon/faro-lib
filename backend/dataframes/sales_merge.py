"""Add new sales to a stored sales file without reloading the history.

Every other way into a dataset replaces the whole file. That made a daily file
with only yesterday's sales, or the history of one new product, a destructive
upload: it wiped the history it was meant to extend. This merges instead.

A row is identified by its date and its product (and its store when the file
has one). Inside the incoming file, rows with the same key are SUMMED (invoice
lines, credit notes as negatives). Then, for each product (and store) in the
incoming file, the range of days it covers replaces what was stored for that
product in that range, as a block; every other day of the history stays, so
sending the same file twice changes nothing and sending the full history again
is harmless.

Dates are compared, not their spelling: "2026-01-31" and "31/01/2026" are the
same day. The stored rows keep their original cells; only the comparison
parses. A new row whose date cannot be read is not added, and is counted.
"""
from __future__ import annotations

import io as _io
import re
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


_THOUSANDS_GROUP = re.compile(r"^-?[1-9]\d{0,2}(?:\.\d{3})+$")


def _to_number(text: str, dot_is_thousands: bool = False) -> float:
    """A quantity cell as a number: "1,5" and "1.5" are one and a half; "1.250,5"
    and "1,250.5" are read by whichever separator comes last. A lone "1.250" is
    read as written (1.25) here: the guided read / the gate already asked the
    person about it when the file was loaded."""
    t = str(text).strip().replace(" ", "")
    if dot_is_thousands and _THOUSANDS_GROUP.match(t):
        return float(t.replace(".", ""))      # the dataset's stored answer
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    return float(t)


def _number_text(x: float) -> str:
    if x == int(x):
        return str(int(x))
    return f"{x:.10f}".rstrip("0").rstrip(".")


def merge_sales(existing_path: str, incoming: bytes, incoming_suffix: str, *,
                date_col: str, key_cols: list[str],
                qty_col: Optional[str] = None, dot_is_thousands: bool = False,
                price_cols: Optional[list[str]] = None,
                flag_cols: Optional[list[str]] = None) -> tuple[bytes, dict]:
    """Return (merged CSV bytes, stats) for `incoming` added onto the file at
    `existing_path`. Raises SalesMergeError when the two files cannot be merged
    without guessing (different columns, a key column missing, nothing readable).

    Rules (data-ingestion audit 2026-12-13):
    * Inside the incoming file, rows with the same (date, product[, store]) are
      SUMMED in `qty_col` (invoice lines 5, 2 and -1 are 6 that day, a credit
      note is a negative line). `price_cols` become the quantity-weighted mean,
      `flag_cols` (promotion) any-of; every other cell is the first line's.
      `dot_is_thousands` is the dataset's stored answer about "1.250".
    * For each product (and store) in the incoming file, its date range
      [first, last day] REPLACES the stored rows of that product in that range
      as one block. Days of that product outside the range are untouched.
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
    received = int(len(new))
    unreadable = int(new_keys["__date"].isna().sum())
    if unreadable == len(new):
        raise SalesMergeError("sales_append_no_dates",
                              "No date in the new file could be read", column=date_col)
    keep_new = new_keys["__date"].notna()
    new, new_keys = new[keep_new].copy(), new_keys[keep_new]

    key_names = list(new_keys.columns)
    series_names = [k for k in key_names if k != "__date"]
    # Same (date, product[, store]) inside the incoming file: sum, do not pick one.
    new = new.reset_index(drop=True)
    new_keys = new_keys.reset_index(drop=True)
    gid = new_keys.groupby(key_names, sort=False).ngroup()
    sizes = gid.map(gid.value_counts())
    repeated_groups = gid[sizes > 1].unique()
    folded = int((sizes > 1).sum() - len(repeated_groups))
    if folded:
        if not qty_col or qty_col not in new.columns:
            raise SalesMergeError(
                "sales_append_quantity_unknown",
                "The new file repeats a date and product, but the quantity column is not known",
                column=qty_col or "")
        cols = list(new.columns)
        qty_pos = cols.index(qty_col)
        price_pos = [cols.index(c) for c in (price_cols or []) if c in cols]
        flag_pos = [cols.index(c) for c in (flag_cols or []) if c in cols]
        drop_rows: list = []
        # One pass over the repeated rows only (never a scan of the whole file
        # per group).
        rep_mask = gid.isin(repeated_groups).to_numpy()
        rep = new[rep_mask]
        rep_gid = gid.to_numpy()[rep_mask]
        for g, rows in rep.groupby(rep_gid, sort=False):
            first = rows.index[0]
            pos_first = new.index.get_loc(first)
            try:
                qtys = [_to_number(v, dot_is_thousands) for v in rows[qty_col]]
            except ValueError:
                raise SalesMergeError(
                    "sales_append_quantity_unreadable",
                    "A quantity in the new file is not a number", column=qty_col)
            total = sum(qtys)
            for pos in price_pos:
                try:
                    prices = [_to_number(v) for v in rows.iloc[:, pos]]
                except ValueError:
                    continue            # an unreadable price keeps the first line's
                weight = sum(abs(q) for q in qtys)
                if weight:
                    new.iat[pos_first, pos] = _number_text(
                        sum(p * abs(q) for p, q in zip(prices, qtys)) / weight)
            for pos in flag_pos:
                flags = [str(v).strip().lower() for v in rows.iloc[:, pos]]
                on = [f for f in flags if f in ("1", "true", "si", "sí", "yes", "x")]
                if on:
                    new.iat[pos_first, pos] = on[0]
            new.iat[pos_first, qty_pos] = _number_text(total)
            drop_rows.extend(rows.index[1:])
        keep = ~new.index.isin(drop_rows)
        new, new_keys = new[keep], new_keys[keep]

    old_keys = _key_frame(old, date_col, key_cols)
    # Each incoming series replaces what is stored for it between its first and
    # last incoming day, as a block.
    ranges = (new_keys.groupby(series_names)["__date"].agg(["min", "max"])
              .rename(columns={"min": "__from", "max": "__to"}).reset_index())
    probe = old_keys.reset_index(drop=True).merge(ranges, on=series_names, how="left")
    replaced_mask = ((probe["__date"] >= probe["__from"])
                     & (probe["__date"] <= probe["__to"])).to_numpy(dtype=bool)
    in_range = int(replaced_mask.sum())

    old_index = pd.MultiIndex.from_frame(old_keys[key_names].astype(str))
    new_index = pd.MultiIndex.from_frame(new_keys[key_names].astype(str))
    already_there = new_index.isin(old_index)
    added = int((~already_there).sum())
    # Stored rows swept out by a block: those whose day the file also carries
    # were REPLACED by the new figure; the rest sat inside the range with no
    # row in the file and are REMOVED.
    replaced = int(already_there.sum())
    removed = max(0, in_range - replaced)

    old = old.reset_index(drop=True)
    old_keys = old_keys.reset_index(drop=True)
    merged = pd.concat([old[~replaced_mask], new], ignore_index=True)
    merged_keys = pd.concat([old_keys[~replaced_mask], new_keys], ignore_index=True)
    order = merged_keys.sort_values(
        series_names + ["__date"], kind="stable", na_position="first").index
    merged = merged.loc[order]

    buf = _io.StringIO()
    merged.to_csv(buf, index=False)
    stats = {
        "previous_rows": int(len(old)),
        "incoming_rows": received,
        "aggregated": folded,
        "added": added,
        "replaced": replaced,
        "removed": removed,
        "skipped_unreadable_date": unreadable,
        "total_rows": int(len(merged)),
        "products_new": int(len(set(new_keys[key_names[1]]) - set(old_keys[key_names[1]])))
        if len(key_names) > 1 else 0,
    }
    return buf.getvalue().encode("utf-8"), stats


_QTY_NAMES = ("cantidad", "qty", "quantity", "unidades", "units", "demanda", "demand",
              "ventas", "venta", "sales", "cant")


def quantity_column_guess(columns: list[str]) -> Optional[str]:
    """The quantity column when no confirmed mapping names it: an unmistakable
    header name, else None."""
    low = {c.strip().lower(): c for c in columns}
    return next((low[n] for n in _QTY_NAMES if n in low), None)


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
