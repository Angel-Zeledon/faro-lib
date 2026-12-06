"""Reading the bytes of a supplier quotation: a table (xlsx/csv) or text (pdf).

Only turns a file into rows or text; what the lines mean is decided in
`forecasting_core.procurement.quote_lines`. A PDF that is a scan (no text layer)
is refused with a code instead of returning an empty quote: reading images
would need OCR, which this module does not have.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from backend.errors import AppError

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 5000
MAX_PDF_PAGES = 40

TABLE_EXT = {".xlsx", ".xlsm", ".csv", ".tsv", ".txt"}
PDF_EXT = {".pdf"}


def kind_of(filename: str) -> str:
    name = (filename or "").lower()
    ext = name[name.rfind("."):] if "." in name else ""
    if ext in PDF_EXT:
        return "pdf"
    if ext in {".xlsx", ".xlsm"}:
        return "excel"
    if ext in {".csv", ".tsv", ".txt"}:
        return "csv"
    raise AppError("procurement_file_type_unsupported",
                   "Quotations are read from PDF, Excel (.xlsx) or CSV files.",
                   status_code=415, params={"extension": ext or None})


def check_size(data: bytes) -> None:
    if not data:
        raise AppError("procurement_file_empty", "The file is empty.", status_code=400)
    if len(data) > MAX_BYTES:
        raise AppError("procurement_file_too_large", "The file is too large to read as a quotation.",
                       status_code=413, params={"max_mb": MAX_BYTES // (1024 * 1024)})


def read_sheets(data: bytes) -> list[tuple[str, list[list[Any]]]]:
    """Every non-empty sheet of a workbook, in order, as (sheet name, rows).
    Which one holds the quotation lines is the caller's decision: a cover sheet
    of conditions often comes first."""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        out: list[tuple[str, list[list[Any]]]] = []
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True, max_row=MAX_ROWS + 1)]
            rows = [r for r in rows if any(c not in (None, "") for c in r)]
            if rows:
                out.append((str(ws.title), rows))
        return out
    except Exception as exc:  # noqa: BLE001 — a corrupt file must answer with a code, not a 500
        raise AppError("procurement_file_unreadable", "The file could not be read.",
                       status_code=422, params={"kind": "excel"}) from exc


def read_table(data: bytes, kind: str) -> list[list[Any]]:
    try:
        if kind == "excel":
            sheets = read_sheets(data)
            return sheets[0][1] if sheets else []
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
        return rows[:MAX_ROWS + 1]
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001 — a corrupt file must answer with a code, not a 500
        raise AppError("procurement_file_unreadable", "The file could not be read.",
                       status_code=422, params={"kind": kind}) from exc


def read_pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        pages = reader.pages[:MAX_PDF_PAGES]
        text = "\n".join((p.extract_text() or "") for p in pages)
    except Exception as exc:  # noqa: BLE001
        raise AppError("procurement_file_unreadable", "The file could not be read.",
                       status_code=422, params={"kind": "pdf"}) from exc
    if not text.strip():
        raise AppError("procurement_pdf_no_text",
                       "This PDF has no text layer (it looks like a scan), so its lines cannot be read.",
                       status_code=422)
    return text
