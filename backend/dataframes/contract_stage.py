"""Reading contract files: the synchronous sniff (the only parsing the API process does) and the
staged parquet parts the worker writes (contract spec 4.7).

`sniff` looks at the start of a file and stops: encoding, separator, sheet, header row, headers and at
most `PREVIEW_ROWS` rows, never the whole file, so a million-row CSV and a 200,000-row workbook cost
the same few milliseconds. Workbooks are read with openpyxl's read-only streaming reader.
"""
from __future__ import annotations

import codecs
import csv
import itertools
import math
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator, Optional

from forecasting_core.contract.formats import parse_date, parse_number
from forecasting_core.contract.issues import FormatError

PREVIEW_ROWS = 2_000
_ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
_SEPARATORS = (",", ";", "\t", "|")
_SAMPLE_BYTES = 1 << 20
_SEPARATOR_LINES = 40
_HEADER_SCAN_ROWS = 50
_TEXT_SUFFIXES = {".csv", ".tsv", ".txt"}
_NO_SEPARATOR = "\x1f"          # a one-column file: a delimiter that never occurs
SUPPORTED_SUFFIXES = _TEXT_SUFFIXES | {".xlsx", ".xls"}


class UnreadableFile(Exception):
    """The file cannot be read as a table (unknown format, corrupt workbook, no sheets)."""


@dataclass
class SniffResult:
    encoding: str
    separator: Optional[str]
    sheet: Optional[str]
    header_row: int
    headers: list[str]
    preview: list[dict]
    rows_previewed: int
    sheets: list[str] = field(default_factory=list)        # the `datos*` sheets read as one stream
    contract_version: Optional[str] = None                  # the workbook's `_contract` property

    def as_dict(self) -> dict:
        return asdict(self)


# ── Cells ────────────────────────────────────────────────────────────────────

def _plain(value: Any) -> Any:
    """A cell as JSON can hold it."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, int):
        return value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _is_empty(row: list) -> bool:
    return all(_plain(c) is None for c in row)


def _looks_like_data(value: Any) -> bool:
    """True for a cell that is a number or a date: a header never is."""
    if isinstance(value, (int, float, bool, datetime, date, time)):
        return True
    text = str(value).strip()
    for parse in (parse_number, parse_date):
        try:
            if parse(text) is not None:
                return True
        except FormatError:
            continue
        except Exception:  # noqa: BLE001 - a parser must never decide a sniff
            continue
    return False


def _last_filled(row: list) -> int:
    for i in range(len(row) - 1, -1, -1):
        if _plain(row[i]) is not None:
            return i + 1
    return 0


def _find_header(buffered: list[list]) -> int:
    """0-based index of the header among the first rows: the first with at least half of the row's
    width filled in, none of which is a number or a date. 0 when no row qualifies."""
    width = max((_last_filled(r) for r in buffered), default=0)
    if not width:
        return 0
    for i, row in enumerate(buffered):
        cells = [c for c in (_plain(c) for c in row) if c is not None]
        if cells and len(cells) / width >= 0.5 and not any(_looks_like_data(c) for c in cells):
            return i
    return 0


def _unique_keys(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    keys = []
    for i, name in enumerate(headers):
        base = name or f"col_{i + 1}"
        n = seen.get(base, 0) + 1
        seen[base] = n
        keys.append(base if n == 1 else f"{base}_{n}")
    return keys


def _scan(rows: Iterator[tuple[int, list]], *, encoding: str, separator: Optional[str],
          sheet: Optional[str], sheets: list[str], contract_version: Optional[str]) -> SniffResult:
    """Headers and the first `PREVIEW_ROWS` data rows of a stream of (sheet index, row).
    Later sheets repeat the header row; it is skipped there."""
    head = list(itertools.islice(rows, _HEADER_SCAN_ROWS))
    idx = _find_header([r for _, r in head])
    if not head:
        return SniffResult(encoding, separator, sheet, 1, [], [], 0, sheets, contract_version)
    header_cells = head[idx][1]
    headers = [str(_plain(c) or "") for c in header_cells[:_last_filled(header_cells)]]
    keys = _unique_keys(headers)
    norm = [h.casefold() for h in headers]
    preview: list[dict] = []
    for sheet_idx, row in itertools.chain(head[idx + 1:], rows):
        if len(preview) >= PREVIEW_ROWS:
            break
        if _is_empty(row):
            continue
        if sheet_idx != head[idx][0] and [str(_plain(c) or "").casefold() for c in row[:len(norm)]] == norm:
            continue
        preview.append({keys[i]: _plain(row[i]) if i < len(row) else None for i in range(len(keys))})
    return SniffResult(encoding, separator, sheet, idx + 1, headers, preview, len(preview), sheets, contract_version)


# ── Text files ───────────────────────────────────────────────────────────────

def detect_encoding(path: Path) -> str:
    """The first of utf-8-sig, cp1252, latin-1 that decodes the start of the file."""
    with open(path, "rb") as fh:
        sample = fh.read(_SAMPLE_BYTES)
    for name in _ENCODINGS[:-1]:
        try:
            codecs.getincrementaldecoder(name)().decode(sample, final=False)
            return name
        except UnicodeDecodeError:
            continue
    return _ENCODINGS[-1]


def detect_separator(path: Path, encoding: str) -> Optional[str]:
    """The candidate that splits most of the first lines into the same number of fields (more than
    one). None for a one-column file. Title rows above the header do not decide it."""
    with open(path, encoding=encoding, errors="replace", newline="") as fh:
        lines = [line for line in itertools.islice(fh, _SEPARATOR_LINES * 3) if line.strip()][:_SEPARATOR_LINES]
    best: Optional[tuple[int, int, str]] = None
    for sep in _SEPARATORS:
        counts: dict[int, int] = {}
        for fields in csv.reader(lines, delimiter=sep):
            if len(fields) > 1:
                counts[len(fields)] = counts.get(len(fields), 0) + 1
        if not counts:
            continue
        width, hits = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
        key = (hits, width, sep)
        if best is None or key[:2] > best[:2]:
            best = key
    return best[2] if best else None


def iter_text_rows(path: Path, encoding: str, separator: Optional[str]) -> Iterator[list[str]]:
    with open(path, encoding=encoding, errors="replace", newline="") as fh:
        yield from csv.reader(fh, delimiter=separator or _NO_SEPARATOR)


def _sniff_text(path: Path) -> SniffResult:
    encoding = detect_encoding(path)
    separator = detect_separator(path, encoding)
    rows = ((0, r) for r in iter_text_rows(path, encoding, separator))
    return _scan(rows, encoding=encoding, separator=separator, sheet=None, sheets=[], contract_version=None)


# ── Workbooks ────────────────────────────────────────────────────────────────

def _data_sheets(names: list[str]) -> list[str]:
    """Every sheet named `datos*` in workbook order, else the first sheet."""
    datos = [n for n in names if n.strip().casefold().startswith("datos")]
    return datos or names[:1]


def _contract_property(wb: Any) -> Optional[str]:
    try:
        for prop in wb.custom_doc_props.props:
            if prop.name == "_contract":
                return str(prop.value)
    except Exception:  # noqa: BLE001 - a workbook without custom properties is the normal case
        return None
    return None


def _skip_missing_dimension_scan() -> None:
    """openpyxl's read-only sheet looks for the sheet's `<dimension>` when it is opened and, when the
    file has none (streaming writers such as openpyxl's own write-only mode and many ERP exports omit
    it), reads the WHOLE sheet to find out: a 200,000-row workbook then takes 20 s just to open. The
    element is always at the top of the sheet XML, so when it is not in the first 8 KB there is none."""
    from openpyxl.worksheet import _read_only as ro
    if getattr(ro.ReadOnlyWorksheet, "_dimension_scan_bounded", False):
        return
    scan = ro.ReadOnlyWorksheet._get_size

    def _get_size(self):
        src = self._get_source()
        try:
            head = src.read(8192)
        finally:
            src.close()
        if b"<dimension" in head:
            scan(self)

    ro.ReadOnlyWorksheet._get_size = _get_size
    ro.ReadOnlyWorksheet._dimension_scan_bounded = True


def _sniff_xlsx(path: Path) -> SniffResult:
    from openpyxl import load_workbook
    _skip_missing_dimension_scan()
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise UnreadableFile(str(exc)) from exc
    try:
        sheets = _data_sheets(list(wb.sheetnames))
        if not sheets:
            raise UnreadableFile("the workbook has no sheets")

        def stream() -> Iterator[tuple[int, list]]:
            for n, name in enumerate(sheets):
                for row in wb[name].iter_rows(values_only=True):
                    yield n, list(row)

        return _scan(stream(), encoding="utf-8", separator=None, sheet=sheets[0], sheets=sheets,
                     contract_version=_contract_property(wb))
    finally:
        wb.close()


def _sniff_xls(path: Path) -> SniffResult:
    import xlrd
    try:
        wb = xlrd.open_workbook(str(path), on_demand=True)
    except Exception as exc:  # noqa: BLE001
        raise UnreadableFile(str(exc)) from exc
    try:
        sheets = _data_sheets(wb.sheet_names())
        if not sheets:
            raise UnreadableFile("the workbook has no sheets")

        def cell(c: Any) -> Any:
            if c.ctype == xlrd.XL_CELL_DATE:
                try:
                    return xlrd.xldate_as_datetime(c.value, wb.datemode)
                except Exception:  # noqa: BLE001
                    return c.value
            return None if c.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK) else c.value

        def stream() -> Iterator[tuple[int, list]]:
            for n, name in enumerate(sheets):
                sheet = wb.sheet_by_name(name)
                for i in range(sheet.nrows):
                    yield n, [cell(c) for c in sheet.row(i)]

        return _scan(stream(), encoding="utf-8", separator=None, sheet=sheets[0], sheets=sheets,
                     contract_version=None)
    finally:
        wb.release_resources()


def sniff(path: Path) -> SniffResult:
    """Encoding, separator, sheet, header row, headers and the first 2,000 rows of a file.
    Raises `UnreadableFile` for a format that is not a table we read."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in _TEXT_SUFFIXES:
        return _sniff_text(path)
    if suffix == ".xlsx":
        return _sniff_xlsx(path)
    if suffix == ".xls":
        return _sniff_xls(path)
    raise UnreadableFile(f"unsupported format '{suffix}'")


# ── Staged parts ─────────────────────────────────────────────────────────────

LINE_COLUMN = "_line"


def staged_parts(staging_dir: Path) -> list[Path]:
    return sorted(Path(staging_dir).glob("part-*.parquet"))


def iter_staged_rows(staging_dir: Path) -> Iterator[tuple[int, dict]]:
    """(original file line, values) of every staged row, in part order. A part is a typed parquet
    file with one `_line` column; nothing is held in memory but one record batch."""
    import pyarrow.parquet as pq
    for part in staged_parts(staging_dir):
        for batch in pq.ParquetFile(part).iter_batches(batch_size=10_000):
            for record in batch.to_pylist():
                line = record.pop(LINE_COLUMN)
                yield int(line), record
