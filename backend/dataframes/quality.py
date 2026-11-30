"""Production-run tables for the optional quality module, as plain Python.

Reads a file into run records according to a column mapping, and hands records
to `forecasting_core.quality` (the analysis itself lives there). Nothing but
plain dicts and lists leaves this module.
"""
from __future__ import annotations

import re
from typing import Any, Optional

import pandas as pd

from backend.dataframes.io import read_dataframe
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


def _norm(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _numeric_share(col: pd.Series) -> float:
    raw = col.dropna()
    if raw.empty:
        return 0.0
    return float(pd.to_numeric(raw, errors="coerce").notna().mean())


def preview(source: Any, fmt: Optional[str], sample_rows: int = 5) -> dict:
    """Columns, a few rows, and a mapping guessed from the headers.

    Only a guess: the screen shows it for the person to confirm or change."""
    df = read_dataframe(source, fmt, nrows=2000)
    columns = [str(c) for c in df.columns]
    df.columns = columns
    guess: dict[str, Optional[str]] = {f: None for f in _FIELDS}
    taken: set[str] = set()
    for field in ("waste_pct", "qty_scrap", "qty_in", "qty_out", "lot", "line", "product", "timestamp"):
        for c in columns:
            if c in taken or _norm(c) not in _ALIASES[field]:
                continue
            if field in ("qty_in", "qty_scrap", "qty_out", "waste_pct") and _numeric_share(df[c]) < 0.8:
                continue
            guess[field] = c
            taken.add(c)
            break
    if guess["timestamp"] is None:
        for c in columns:
            if c not in taken and not _numeric_share(df[c]) > 0.8:
                parsed = pd.to_datetime(df[c].dropna().head(50), errors="coerce", utc=True)
                if len(parsed) and parsed.notna().mean() > 0.9:
                    guess["timestamp"] = c
                    taken.add(c)
                    break
    params = [c for c in columns if c not in taken and _numeric_share(df[c]) >= 0.5][:MAX_PARAMETERS]
    sample = df.head(sample_rows).astype(object).where(df.head(sample_rows).notna(), None).to_dict("records")
    numeric = [c for c in columns if _numeric_share(df[c]) >= 0.5]
    return {"columns": columns, "numeric_columns": numeric, "sample": [{k: _cell(v) for k, v in r.items()} for r in sample],
            "suggested_mapping": {**guess, "parameters": params}}


def _cell(v: Any) -> Any:
    if v is None or (isinstance(v, float) and v != v):
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v if isinstance(v, (int, float, str, bool)) else str(v)


def parse_runs(source: Any, fmt: Optional[str], mapping: dict) -> dict:
    """File -> run records. Rows that cannot be used are counted by reason, never
    dropped silently."""
    df = read_dataframe(source, fmt)
    df.columns = [str(c) for c in df.columns]
    rows_read = len(df)
    if rows_read > MAX_RUNS:
        raise ValueError(f"too_many_runs:{rows_read}")

    def col(field: str) -> Optional[pd.Series]:
        name = mapping.get(field)
        return df[name] if name else None

    def num(series: Optional[pd.Series]) -> Optional[pd.Series]:
        if series is None:
            return None
        if not pd.api.types.is_numeric_dtype(series):
            series = series.astype(str).str.strip().str.rstrip("%").str.replace(",", ".", regex=False)
        return pd.to_numeric(series, errors="coerce")

    ts = pd.to_datetime(col("timestamp"), errors="coerce", utc=True)
    qin, qscrap, qout, wpct = num(col("qty_in")), num(col("qty_scrap")), num(col("qty_out")), num(col("waste_pct"))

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
        parameters = [c for c in df.columns if c not in mapped and _numeric_share(df[c]) >= 0.5]
    parameters = [p for p in dict.fromkeys(parameters)][:MAX_PARAMETERS]
    pvals = {p: pd.to_numeric(df[p], errors="coerce") for p in parameters}

    def text(field: str) -> Optional[pd.Series]:
        s = col(field)
        if s is None:
            return None
        return s.astype(object).where(s.notna(), None).map(
            lambda v: (str(v).strip()[:200] or None) if v is not None else None)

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
