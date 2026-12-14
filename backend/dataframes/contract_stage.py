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
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator, Optional

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import iterparse as safe_iterparse
from forecasting_core.contract.formats import parse_date, parse_number
from forecasting_core.contract.issues import FormatError

from backend.config import settings

PREVIEW_ROWS = 2_000
_ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
_SEPARATORS = (",", ";", "\t", "|")
_SAMPLE_BYTES = 1 << 20
_SEPARATOR_LINES = 40
_SEPARATOR_SAMPLE_BYTES = 256 * 1024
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
        text = value.strip()[:_MAX_CELL_CHARS]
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
    headers = [str(_plain(c) or "") for c in header_cells[:min(_last_filled(header_cells), _MAX_COLUMNS)]]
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


_MAX_LINE_CHARS = 1 << 20


def _bounded_lines(fh: Any) -> Iterator[str]:
    """The lines of a text file, none longer than `_MAX_LINE_CHARS`: a longer one is not a table."""
    while True:
        line = fh.readline(_MAX_LINE_CHARS + 1)
        if not line:
            return
        if len(line) > _MAX_LINE_CHARS:
            raise UnreadableFile("a line is longer than 1 MiB")
        yield line


def detect_separator(path: Path, encoding: str) -> Optional[str]:
    """The candidate that splits most of the first lines into the same number of fields (more than
    one). None for a one-column file. Title rows above the header do not decide it. Only the first
    bytes of the file are looked at, so a file without line breaks costs nothing here."""
    with open(path, "rb") as fh:
        sample = fh.read(_SEPARATOR_SAMPLE_BYTES)
    text = sample.decode(encoding, errors="replace")
    lines = [line for line in text.splitlines()[:-1 if len(sample) == _SEPARATOR_SAMPLE_BYTES else None] if line.strip()]
    lines = lines[:_SEPARATOR_LINES]
    best: Optional[tuple[int, int, str]] = None
    for sep in _SEPARATORS:
        counts: dict[int, int] = {}
        try:
            parsed = list(csv.reader(lines, delimiter=sep))
        except csv.Error:
            continue
        for fields in parsed:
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
        try:
            yield from csv.reader(_bounded_lines(fh), delimiter=separator or _NO_SEPARATOR)
        except csv.Error as exc:
            raise UnreadableFile(str(exc)) from exc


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


MB = 1024 * 1024
_MAX_CELL_CHARS = 256
_SMALL_PART_BYTES = 4 * MB                  # workbook.xml, its rels, styles, custom properties
_MAX_SCANNED_ROWS = 10_000                  # `<row>` elements read per sheet, blank or not
_PREVIEW_SCAN_ROWS = _HEADER_SCAN_ROWS + PREVIEW_ROWS + 10      # rows kept for the header search and the preview
_MAX_COLUMNS = 200
_BUILTIN_DATE_FORMATS = frozenset(range(14, 23)) | {27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 45, 46, 47, 50, 51, 52, 53, 54, 55, 56, 57, 58}


class FileOverLimit(UnreadableFile):
    """The file (or a part of it) declares more than the installation allows. `params` feed the
    `contract.file.too_large` block issue."""

    def __init__(self, size_bytes: int, limit_bytes: int):
        self.params = {"size_mb": round(size_bytes / MB, 1), "limit_mb": round(limit_bytes / MB)}
        super().__init__(f"{size_bytes} bytes exceeds {limit_bytes}")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _attr(element: Any, name: str) -> Optional[str]:
    """An attribute by local name, whatever its namespace prefix."""
    for key, value in element.attrib.items():
        if key.rsplit("}", 1)[-1] == name:
            return value
    return None


def _entry_size(zf: Any, name: str, limit_bytes: int) -> int:
    info = zf.getinfo(name)
    if info.file_size > limit_bytes:
        raise FileOverLimit(info.file_size, limit_bytes)
    return info.file_size


def _column_index(ref: Optional[str], fallback: int) -> int:
    if not ref:
        return fallback
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + (ord(ch.upper()) - 64)
    return n - 1 if n else fallback


class _Ref:
    """A cell that points at a shared string; resolved once the whole preview is known."""
    __slots__ = ("index",)

    def __init__(self, index: int):
        self.index = index


def _resolve_strings(zf: Any, name: Optional[str], needed: set[int]) -> dict[int, str]:
    """The shared strings at the `needed` indexes, in one streaming pass that keeps only those and
    stops at the highest. Parsed items are detached from the tree as they go, so memory does not
    grow with the length of the part."""
    if not name or not needed:
        return {}
    _entry_size(zf, name, settings.contract_max_shared_strings_mb * MB)
    wanted_max = max(needed)
    found: dict[int, str] = {}
    parts: list[str] = []
    in_phonetic = 0
    in_item = False
    n = 0
    root = None
    with zf.open(name) as fh:
        for event, el in safe_iterparse(fh, events=("start", "end")):
            tag = _local(el.tag)
            if event == "start":
                if root is None:
                    root = el
                elif tag == "si":
                    in_item, parts = True, []
                elif tag == "rPh":
                    in_phonetic += 1
                continue
            if tag == "t" and in_item and not in_phonetic:
                parts.append(el.text or "")
            elif tag == "rPh":
                in_phonetic -= 1
            elif tag == "si":
                in_item = False
                if n in needed:
                    found[n] = "".join(parts)[:_MAX_CELL_CHARS]
                n += 1
                el.clear()
                root.clear()                       # detach what has been read: the tree never grows
                if n > wanted_max:
                    break
    return found


def _date_styles(zf: Any) -> set[int]:
    """Indexes (`s=` of a cell) of the cell formats that are dates or times."""
    if "xl/styles.xml" not in zf.namelist():
        return set()
    _entry_size(zf, "xl/styles.xml", _SMALL_PART_BYTES)
    custom: dict[int, str] = {}
    xfs: list[int] = []
    in_xfs = False
    with zf.open("xl/styles.xml") as fh:
        for event, el in safe_iterparse(fh, events=("start", "end")):
            tag = _local(el.tag)
            if event == "start" and tag == "cellXfs":
                in_xfs = True
            elif event == "end":
                if tag == "numFmt":
                    custom[int(_attr(el, "numFmtId") or -1)] = _attr(el, "formatCode") or ""
                elif tag == "xf" and in_xfs:
                    xfs.append(int(_attr(el, "numFmtId") or 0))
                elif tag == "cellXfs":
                    in_xfs = False
    def is_date(fmt: int) -> bool:
        if fmt in custom:
            code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", custom[fmt]).lower()
            return any(token in code for token in ("d", "m", "y", "h", "s")) and "0.0" not in code and "#" not in code
        return fmt in _BUILTIN_DATE_FORMATS
    return {i for i, fmt in enumerate(xfs) if is_date(fmt)}


def _sheet_paths(zf: Any) -> dict[str, str]:
    """Sheet name -> path inside the archive, in workbook order."""
    _entry_size(zf, "xl/workbook.xml", _SMALL_PART_BYTES)
    _entry_size(zf, "xl/_rels/workbook.xml.rels", _SMALL_PART_BYTES)
    with zf.open("xl/workbook.xml") as fh:
        sheets = [(_attr(el, "name") or "", _attr(el, "id")) for _e, el in safe_iterparse(fh, events=("end",))
                  if _local(el.tag) == "sheet"]
    targets: dict[str, str] = {}
    with zf.open("xl/_rels/workbook.xml.rels") as fh:
        for _e, el in safe_iterparse(fh, events=("end",)):
            if _local(el.tag) == "Relationship":
                target = el.get("Target") or ""
                targets[el.get("Id") or ""] = target.lstrip("/") if target.startswith("/") else "xl/" + target
    return {name: targets[rid] for name, rid in sheets if rid in targets}


def _xlsx_rows(zf: Any, path: str, date_styles: set[int]) -> Iterator[list]:
    """Rows of one sheet, streamed from its XML; columns past `_MAX_COLUMNS` are dropped and shared
    strings come back as `_Ref`s. At most `_MAX_SCANNED_ROWS` `<row>` elements are read, blank or not,
    so a sheet padded with empty rows cannot keep the sniff busy."""
    from openpyxl.utils.datetime import from_excel
    with zf.open(path) as fh:
        row: list = []
        cell_type = cell_ref = style = value = None
        inline: list[str] = []
        in_inline = False
        position = 0
        scanned = 0
        for event, el in safe_iterparse(fh, events=("start", "end")):
            tag = _local(el.tag)
            if event == "start":
                if tag == "c":
                    cell_type, cell_ref, style = el.get("t"), el.get("r"), el.get("s")
                    value, inline = None, []
                elif tag == "is":
                    in_inline = True
                elif tag == "row":
                    row, position = [], 0
                continue
            if tag == "v":
                value = el.text
            elif tag == "t" and in_inline:
                inline.append(el.text or "")
            elif tag == "is":
                in_inline = False
            elif tag == "c":
                col = _column_index(cell_ref, position)
                position = col + 1
                if col < _MAX_COLUMNS:
                    cell: Any = None
                    if cell_type == "inlineStr":
                        cell = "".join(inline)[:_MAX_CELL_CHARS]
                    elif value is not None:
                        if cell_type == "s":
                            cell = _Ref(int(value))
                        elif cell_type in ("str", "d"):
                            cell = value[:_MAX_CELL_CHARS]
                        elif cell_type == "b":
                            cell = value == "1"
                        elif cell_type == "e":
                            cell = None
                        else:
                            try:
                                number = float(value)
                                cell = int(number) if number.is_integer() and "." not in value and "e" not in value.lower() else number
                                if style is not None and style.isdigit() and int(style) in date_styles:
                                    cell = from_excel(number)
                            except (ValueError, OverflowError):
                                cell = value[:_MAX_CELL_CHARS]
                    row.extend([None] * (col - len(row)))
                    row.append(cell)
                el.clear()
            elif tag == "row":
                yield row
                el.clear()
                scanned += 1
                if scanned >= _MAX_SCANNED_ROWS:
                    return


def _sniff_xlsx(path: Path) -> SniffResult:
    import zipfile
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise UnreadableFile(str(exc)) from exc
    with zf:
        try:
            sheet_paths = _sheet_paths(zf)
            names = _data_sheets(list(sheet_paths))
            if not names:
                raise UnreadableFile("the workbook has no sheets")
            sheet_limit = settings.contract_max_uncompressed_mb * MB
            for name in names:
                _entry_size(zf, sheet_paths[name], sheet_limit)
            styles = _date_styles(zf)
            version = _contract_property(zf)
            kept: list[tuple[int, list]] = []                 # pass 1: the rows the preview needs
            needed: set[int] = set()
            for n, name in enumerate(names):
                for row in _xlsx_rows(zf, sheet_paths[name], styles):
                    kept.append((n, row))
                    needed.update(c.index for c in row if isinstance(c, _Ref))
                    if len(kept) >= _PREVIEW_SCAN_ROWS:
                        break
                if len(kept) >= _PREVIEW_SCAN_ROWS:
                    break
            shared = "xl/sharedStrings.xml" if "xl/sharedStrings.xml" in zf.namelist() else None
            strings = _resolve_strings(zf, shared, needed)    # pass 2: only those strings
            resolved = ((n, [strings.get(c.index) if isinstance(c, _Ref) else c for c in row]) for n, row in kept)
            return _scan(resolved, encoding="utf-8", separator=None, sheet=names[0], sheets=names,
                         contract_version=version)
        except UnreadableFile:
            raise
        except (KeyError, ValueError, ET.ParseError, DefusedXmlException, zipfile.BadZipFile) as exc:
            raise UnreadableFile(str(exc)) from exc


def _contract_property(zf: Any) -> Optional[str]:
    """The `_contract` custom document property (the v2 template's mark), if the workbook has one."""
    name = "docProps/custom.xml"
    if name not in zf.namelist():
        return None
    _entry_size(zf, name, _SMALL_PART_BYTES)
    with zf.open(name) as fh:
        props = [el for _e, el in safe_iterparse(fh, events=("end",)) if _local(el.tag) == "property"]
    for prop in props:
        if prop.get("name") == "_contract":
            return "".join(child.text or "" for child in prop).strip() or None
    return None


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
