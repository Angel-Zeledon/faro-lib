"""Production-run tables for the optional quality module, as plain Python.

Reads a file into run records according to a column mapping, and hands records
to `forecasting_core.quality` (the analysis itself lives there). Nothing but
plain dicts and lists leaves this module.

A plant's export is read the way the plant wrote it (2026-12-06). pandas' own
inference used to decide instead, and every one of its guesses was wrong for a
Latin American file with no error to show for it:

* the product code ``00123`` became ``123`` — no longer the inventory's product,
  so its unit cost and bill of materials were never found;
* a code column with one blank cell turned ``1001`` into ``"1001.0"`` and the
  blank into a lot literally called ``"NaN"``, which then took part in the lot
  comparison;
* ``05/01/2026`` was the 1st of May, and every row past the 12th of a month was
  rejected as an unreadable date;
* a decimal-comma parameter (``185,5``) was stored empty and never even offered
  as a parameter, so the analysis said "no numeric parameter".

So a CSV is read as text; numbers are parsed with the product's one number
reader (`backend.utils.stock_import.parse_number`) and a decimal comma decided
once per file; dates are ISO first, then day-first unless the file itself shows
it is month-first.
"""
from __future__ import annotations

import io as _io
import numbers
import re
import warnings
from typing import Any, Optional

import pandas as pd

from backend.dataframes.io import (
    _csv_sep, _fmt_from_path, _refuse_nul_bytes, read_csv_any_encoding, read_dataframe,
)
from backend.utils.stock_import import has_decimal_comma, parse_number
from forecasting_core.quality import analyze_quality
from forecasting_core.quality.errors import QualityRefused  # noqa: F401  (re-exported)

MAX_RUNS = 50_000
MAX_PARAMETERS = 40

# Normalised header -> the field it most likely means. English and the Spanish
# headers real plants export: these are user-data vocabulary, not copy.
_ALIASES: dict[str, tuple[str, ...]] = {
    "timestamp": ("timestamp", "datetime", "date", "time", "fecha", "fechahora", "hora", "start", "starttime", "inicio", "rundate"),
    "line": ("line", "linea", "productionline", "machine", "maquina", "equipo"),
    "product": ("sku", "product", "producto", "item", "articulo", "codigo"),
    "lot": ("lot", "lote", "rawlot", "materiallot", "lotemateriaprima", "supplierlot"),
    "qty_in": ("qtyin", "qtyinput", "inputquantity", "quantityinput", "cantidadinsumo", "insumo", "input", "inputqty", "entrada", "cantidadentrada", "rawinput", "quantityin", "unitsin", "inputunits"),
    "qty_scrap": ("scrap", "qtyscrap", "scrapquantity", "quantityscrap", "qtywaste", "wastequantity", "cantidadmerma", "mermacantidad", "cantidadscrap", "cantidaddesperdicio", "desperdicio", "scrapqty", "merma", "mermaunidades", "waste", "wasteqty", "rechazo", "defects", "scrapunits", "unitsscrap"),
    "qty_out": ("qtyout", "quantityout", "cantidadsalida", "cantidadproducida", "output", "outputqty", "salida", "produced", "goodunits", "unitsout", "outputunits"),
    "waste_pct": ("scrappct", "wastepct", "scrappercent", "wastepercent", "mermapct", "mermaporcentaje", "porcentajemerma", "scraprate", "wasterate"),
}
_FIELDS = tuple(_ALIASES)

# A dot before exactly three digits, in a file that writes decimals with a comma:
# a thousands separator ("1.250,5").
_THOUSANDS_DOT = r"\.(?=\d{3}(?!\d))"
# The day/month/year shape whose order is the question ("05/01/2026 08:00").
_DMY = r"^\s*(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})(?!\d)"


def _norm(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


# Units plants write into a quantity's header ("kg_entrada", "merma_kg").
_UNITS = ("unidades", "piezas", "litros", "units", "unds", "pzas", "kgs", "lbs", "tons", "lts",
          "und", "uds", "pcs", "kg", "gr", "lb", "ton", "tn", "lt", "g", "l")


def _alias_of(field: str, name: Any) -> bool:
    """Whether a header means `field`: its normalised form is an alias, or is one
    once a unit is taken off its start or end ("kgentrada" -> "entrada"). The
    second chance only ever lands on a listed alias, so a unit-like letter can
    never turn an unrelated header into a field."""
    n = _norm(name)
    aliases = _ALIASES[field]
    if n in aliases:
        return True
    for u in _UNITS:
        if n.startswith(u) and n[len(u):] in aliases:
            return True
        if n.endswith(u) and n[:-len(u)] in aliases:
            return True
    return False


# ── Reading ──────────────────────────────────────────────────────────────────

def _read(source: Any, fmt: Optional[str], nrows: Optional[int] = None) -> pd.DataFrame:
    """The table with every cell as written (see the module docstring).

    A CSV is read as text. An Excel sheet is read cell by cell as its own type
    (`dtype=object`): a date cell stays a date and a number a number, but a
    text cell "00123" stays "00123" — pandas' default re-parses text cells as
    numbers. JSON and Parquet carry their own types and are read as they are."""
    if fmt is None:
        fmt = "csv" if isinstance(source, bytes) else _fmt_from_path(str(source))
    if fmt in ("csv", "excel"):
        _refuse_nul_bytes(source, fmt)
        buf = _io.BytesIO(source) if isinstance(source, bytes) else source
        if fmt == "csv":
            df = read_csv_any_encoding(buf, nrows=nrows, sep=_csv_sep(source), dtype=str)
        else:
            df = pd.read_excel(buf, sheet_name=0, nrows=nrows, dtype=object)
    else:
        df = read_dataframe(source, fmt, nrows=nrows)
    df.columns = [str(c) for c in df.columns]
    return df


def _missing(v: Any) -> bool:
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _code(v: Any) -> Optional[str]:
    """A line, product or lot as text: blank is None, and a whole number an
    Excel column stored as float (1001.0, because one cell was blank) is 1001."""
    if _missing(v):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()[:200]
    return s or None


def _decimal_comma(df: pd.DataFrame) -> bool:
    """Does this file write decimals with a comma? Decided once per FILE from
    the columns that hold numbers, as every other import does: "1,250" then
    reads the way its unambiguous neighbours ("12,5") say it should."""
    samples: list[str] = []
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_numeric_dtype(s):
            continue
        cells = [v.strip() for v in s.dropna().head(500) if isinstance(v, str) and v.strip()]
        if cells and sum(parse_number(v) is not None for v in cells) >= 0.5 * len(cells):
            samples.extend(cells)
    return has_decimal_comma(samples)


def _numbers(series: Optional[pd.Series], decimal_comma: bool) -> Optional[pd.Series]:
    """Cells -> floats (NaN where a cell is not a number). Typed cells pass as
    they are; text goes through the vectorised fast path and, for what that
    cannot read ("$1,234.50", "(50)", "12,5 %"), through `parse_number`."""
    if series is None:
        return None
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce").astype(float)
    out = pd.Series(float("nan"), index=series.index, dtype=float)
    if pd.api.types.is_datetime64_any_dtype(series):
        return out                      # a date column is not a measurement
    present = series[series.map(lambda v: not _missing(v))]
    if present.empty:
        return out
    is_text = present.map(lambda v: isinstance(v, str)).astype(bool)
    # A typed cell counts only when it is a number: a date cell of an Excel
    # column is not a measurement, and neither is a true/false.
    typed = present[present.map(lambda v: isinstance(v, numbers.Number) and not isinstance(v, bool)
                                and type(v).__name__ != "bool_").astype(bool)]
    if not typed.empty:
        out[typed.index] = pd.to_numeric(typed, errors="coerce").astype(float)
    text = pd.Series([v.strip() for v in present[is_text]], index=present.index[is_text], dtype=object)
    text = text[text != ""]
    if text.empty:
        return out
    cleaned = text.str.rstrip("%").str.strip()
    if decimal_comma:
        cleaned = cleaned.str.replace(_THOUSANDS_DOT, "", regex=True).str.replace(",", ".", regex=False)
    fast = pd.to_numeric(cleaned, errors="coerce").astype(float)
    slow = fast.isna()
    if slow.any():
        fast[slow] = [float("nan") if (x := parse_number(v, decimal_comma=decimal_comma)) is None else x
                      for v in text[slow]]
    out[fast.index] = fast
    return out


def _numeric_share(col: pd.Series, decimal_comma: bool) -> float:
    present = col[col.map(lambda v: not _missing(v))]
    if present.empty:
        return 0.0
    return float(_numbers(present, decimal_comma).notna().mean())


def _date_text(v: Any) -> Optional[str]:
    if _missing(v):
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()
    s = str(v).strip()
    return s or None


def _day_first(parts: pd.DataFrame) -> bool:
    """Day-first unless the file itself shows it is month-first (a second part
    past 12 and no first part past 12). Day-first is what the region writes,
    and the training loader reads an undecided file the same way."""
    first = pd.to_numeric(parts[0], errors="coerce")
    second = pd.to_numeric(parts[1], errors="coerce")
    return not (bool((second > 12).any()) and not bool((first > 12).any()))


def _parse_dates(values: pd.Series, dayfirst: bool) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values, dayfirst=dayfirst, errors="coerce", utc=True)
        miss = parsed.isna()
        if miss.any():
            # One inferred format did not fit every row ("05/01/2026 08:00" next
            # to "14/01/2026"): read the rest one by one, in the same order.
            parsed[miss] = pd.to_datetime(values[miss], dayfirst=dayfirst, format="mixed",
                                          errors="coerce", utc=True)
    return parsed


def _timestamps(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series) or pd.api.types.is_numeric_dtype(series):
        return pd.to_datetime(series, errors="coerce", utc=True)
    text = series.map(_date_text)
    out = pd.to_datetime(text, format="ISO8601", errors="coerce", utc=True)
    rest = out.isna() & text.notna()
    if rest.any():
        left = text[rest].astype(str)
        parts = left.str.extract(_DMY)
        dmy = parts[0].notna()
        if dmy.any():
            vals = left[dmy]
            out.loc[vals.index] = _parse_dates(vals, _day_first(parts[dmy]))
        if (~dmy).any():
            vals = left[~dmy]
            out.loc[vals.index] = _parse_dates(vals, False)
    return out


# ── Preview and import ───────────────────────────────────────────────────────

def preview(source: Any, fmt: Optional[str], sample_rows: int = 5) -> dict:
    """Columns, a few rows, and a mapping guessed from the headers.

    Only a guess: the screen shows it for the person to confirm or change."""
    df = _read(source, fmt, nrows=2000)
    columns = list(df.columns)
    dc = _decimal_comma(df)
    share = {c: _numeric_share(df[c], dc) for c in columns}
    guess: dict[str, Optional[str]] = {f: None for f in _FIELDS}
    taken: set[str] = set()
    for field in ("waste_pct", "qty_scrap", "qty_in", "qty_out", "lot", "line", "product", "timestamp"):
        for c in columns:
            if c in taken or not _alias_of(field, c):
                continue
            if field in ("qty_in", "qty_scrap", "qty_out", "waste_pct") and share[c] < 0.8:
                continue
            guess[field] = c
            taken.add(c)
            break
    if guess["timestamp"] is None:
        for c in columns:
            if c not in taken and not share[c] > 0.8:
                parsed = _timestamps(df[c].dropna().head(50))
                if len(parsed) and parsed.notna().mean() > 0.9:
                    guess["timestamp"] = c
                    taken.add(c)
                    break
    params = [c for c in columns if c not in taken and share[c] >= 0.5][:MAX_PARAMETERS]
    sample = df.head(sample_rows).to_dict("records")
    numeric = [c for c in columns if share[c] >= 0.5]
    return {"columns": columns, "numeric_columns": numeric, "sample": [{k: _cell(v) for k, v in r.items()} for r in sample],
            "suggested_mapping": {**guess, "parameters": params}}


def _cell(v: Any) -> Any:
    if _missing(v):
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if hasattr(v, "item"):          # numpy scalar
        v = v.item()
    return v if isinstance(v, (int, float, str, bool)) else str(v)


def parse_runs(source: Any, fmt: Optional[str], mapping: dict) -> dict:
    """File -> run records. Rows that cannot be used are counted by reason, never
    dropped silently."""
    df = _read(source, fmt)
    rows_read = len(df)
    if rows_read > MAX_RUNS:
        raise ValueError(f"too_many_runs:{rows_read}")
    dc = _decimal_comma(df)

    def col(field: str) -> Optional[pd.Series]:
        name = mapping.get(field)
        return df[name] if name else None

    ts = _timestamps(col("timestamp"))
    qin, qscrap, qout, wpct = (_numbers(col(f), dc) for f in ("qty_in", "qty_scrap", "qty_out", "waste_pct"))

    if wpct is not None:
        pct = wpct
        scrap = (qin * pct / 100) if qin is not None else pd.Series([float("nan")] * len(df), index=df.index)
    else:
        scrap = qscrap if qscrap is not None else (qin - qout)
        pct = 100 * scrap / qin.where(qin > 0)

    reason = pd.Series("", index=df.index)
    reason = reason.mask(ts.isna(), "bad_timestamp")
    if qin is not None:
        reason = reason.mask((reason == "") & (qin.isna() | (qin <= 0)) & (wpct is None), "bad_input_quantity")
    reason = reason.mask((reason == "") & pct.isna(), "no_scrap_value")
    reason = reason.mask((reason == "") & (pct < 0), "negative_scrap")
    reason = reason.mask((reason == "") & (pct > 100), "scrap_exceeds_input")

    parameters = mapping.get("parameters")
    if parameters is None:
        mapped = {v for k, v in mapping.items() if k != "parameters" and v}
        parameters = [c for c in df.columns if c not in mapped and _numeric_share(df[c], dc) >= 0.5]
    parameters = [p for p in dict.fromkeys(parameters)][:MAX_PARAMETERS]
    pvals = {p: _numbers(df[p], dc) for p in parameters}

    def text(field: str) -> Optional[pd.Series]:
        s = col(field)
        # Built as object on purpose: `Series.map` on a text column hands a None
        # back as NaN, and NaN reached a TEXT column as the lot "NaN".
        return None if s is None else pd.Series([_code(v) for v in s], index=s.index, dtype=object)

    line, sku, lot = text("line"), text("product"), text("lot")
    ok = reason == ""
    runs = []
    for i in df.index[ok]:
        runs.append({
            "run_ts": ts[i].to_pydatetime(),
            "line": line[i] if line is not None else None,
            "sku": sku[i] if sku is not None else None,
            "lot": lot[i] if lot is not None else None,
            "qty_in": _f(qin[i]) if qin is not None else None,
            "qty_scrap": _f(scrap[i]),
            "scrap_pct": float(pct[i]),
            "params": {p: _f(pvals[p][i]) for p in parameters},
        })
    rejected = {k: int(v) for k, v in reason[~ok].value_counts().items()}
    return {"runs": runs, "parameters": parameters, "rejected": rejected, "rows_read": int(rows_read)}


def _f(v: Any) -> Optional[float]:
    """A finite float, or None: infinity is not a measurement and JSON cannot carry it."""
    if v is None or pd.isna(v):
        return None
    f = float(v)
    return f if f not in (float("inf"), float("-inf")) else None


def analyze(records: list[dict], parameters: list[str], *, target_pct: Optional[float] = None,
            baseline_runs: Optional[int] = None, unit_costs: Optional[dict] = None) -> dict:
    """Run records (as stored) -> the analysis dict. Raises QualityRefused."""
    df = pd.DataFrame({
        "run_id": [r["id"] for r in records],
        "run_ts": pd.to_datetime([r["run_ts"] for r in records], utc=True),
        "line": [r["line"] for r in records], "sku": [r["sku"] for r in records],
        "lot": [r["lot"] for r in records], "qty_in": [r["qty_in"] for r in records],
        "qty_scrap": [r["qty_scrap"] for r in records], "scrap_pct": [r["scrap_pct"] for r in records],
    })
    for c in ("qty_in", "qty_scrap", "scrap_pct"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for p in parameters:
        df[p] = pd.to_numeric([(r["params"] or {}).get(p) for r in records], errors="coerce")
    return analyze_quality(df, parameters, target_pct=target_pct, baseline_runs=baseline_runs,
                           unit_costs=unit_costs)
