"""Read ANY file a company might drop as a stock list into one table.

A scheduled stock file is the lowest-friction way into StockAI: the ERP already
has an export job, nobody opens a firewall. The price is that the file is
whatever that job produces — a title above the header, a "Total" line at the
bottom, a header repeated on every printed page, `;` separators and `1.234,56`,
Windows-1252, UTF-16 from a PowerShell job, an `.xls` that is really HTML, an
Excel sheet with the data on its third tab, a JSON wrapped in `{"value": [...]}`,
a zip with one CSV in it. This module turns all of that into one
``Table(columns, rows)`` or refuses with a code and a remedy. It never guesses
silently: everything it dropped is counted in ``meta['skipped']``.

Pure: bytes in, a table out. No DB, no network, no pandas. Stdlib plus
``openpyxl`` (already a dependency). Every limit below exists because a file
from outside is hostile until proven otherwise (zip bombs, XML entities, a
single 2 GB cell, a million blank Excel rows).

What it does NOT do: interpret the numbers. `1.250` stays the text "1.250"; the
file-level decimal verdict belongs to `filesync`, where a person can be asked.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any, Iterable, Optional

from backend.errors import AppError

MAX_ROWS = 250_000
MAX_COLUMNS = 300
MAX_CELL_CHARS = 10_000
# csv.field_size_limit is process-wide: set it once, high, never per call. A cell
# longer than MAX_CELL_CHARS is truncated afterwards, not refused.
csv.field_size_limit(4 * 1024 * 1024)
MAX_UNCOMPRESSED = 200 * 1024 * 1024          # a bomb is stopped here
MAX_ZIP_RATIO = 200                            # uncompressed / compressed
HEADER_SCAN_LINES = 60
SKIPPED_SAMPLE = 5

# What the file turned out to be. Stored on the run and shown on the screen.
FORMATS = ("csv", "xlsx", "json", "ndjson", "xml", "html", "fixed_width")


@dataclass
class Table:
    columns: list[str]
    rows: list[dict[str, Any]]
    meta: dict[str, Any] = field(default_factory=dict)


def _err(code: str, message: str, status: int = 422, **params: Any) -> AppError:
    return AppError(code, message, status_code=status, params=params)


# ── Cell cleaning ────────────────────────────────────────────────────────────

_INVISIBLE = dict.fromkeys(
    [0x00A0, 0x1680, 0x180E, 0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007,
     0x2008, 0x2009, 0x200A, 0x202F, 0x205F, 0x3000], " ")
_INVISIBLE.update(dict.fromkeys(
    [0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF, 0x202A, 0x202B, 0x202C, 0x202D,
     0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0x00AD], None))
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORMULA_TEXT = re.compile(r'^="(.*)"$')


def clean_cell(value: Any) -> Any:
    """One cell as the file wrote it, minus the invisible junk. Text stays text;
    a native Excel number stays a number. Empty becomes None."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return value
    if isinstance(value, (float, Decimal)):
        f = float(value)
        if f != f or f in (float("inf"), float("-inf")):
            return None
        return int(f) if f == int(f) and abs(f) < 1e15 else float(format(f, ".15g"))
    if isinstance(value, datetime):
        return value.isoformat(sep=" ") if (value.hour or value.minute or value.second) else value.date().isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    text = str(value)
    text = text.translate(_INVISIBLE)
    text = _CTRL.sub("", text)
    text = text.strip()
    if len(text) > MAX_CELL_CHARS:
        text = text[:MAX_CELL_CHARS]
    # Excel's CSV trick to keep leading zeros: ="00123"  /  '00123
    m = _FORMULA_TEXT.match(text)
    if m:
        text = m.group(1).strip()
    elif len(text) > 1 and text[0] == "'" and text[1:].strip().isdigit():
        text = text[1:].strip()
    if not text:
        return None
    return unicodedata.normalize("NFC", text)


def _norm_key(text: Any) -> str:
    t = unicodedata.normalize("NFKD", str(text or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "", t)


def _is_number_like(value: Any) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True
    if value is None:
        return False
    return bool(re.fullmatch(r"[\(\-+]?\s*[$€£₡¢]?\s*[\d.,' ]*\d[\d.,' ]*\s*[%]?\)?-?", str(value)))


# ── Decoding ─────────────────────────────────────────────────────────────────

_MOJIBAKE = re.compile("[ÃÂ][\u0080-¿ -ÿ]")


def decode_text(content: bytes) -> tuple[str, str]:
    """(text, encoding). BOMs first, then UTF-16 written without one, then
    UTF-8, then Windows-1252. A UTF-8 file that was decoded as Latin-1 and
    saved again ("Ã¡" for "á") is repaired. Raises when the bytes are not text."""
    if content.startswith(b"\xef\xbb\xbf"):
        return content[3:].decode("utf-8", "replace"), "utf-8-sig"
    if content.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return content.decode("utf-32", "replace"), "utf-32"
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16", "replace"), "utf-16"
    head = content[:4096]
    if head and b"\x00" in head:
        evens = head[0::2].count(b"\x00")
        odds = head[1::2].count(b"\x00")
        half = max(1, len(head) // 2)
        if odds / half > 0.3 and evens / half < 0.05:
            return content.decode("utf-16-le", "replace"), "utf-16-le"
        if evens / half > 0.3 and odds / half < 0.05:
            return content.decode("utf-16-be", "replace"), "utf-16-be"
        raise _err("stock_file_binary", "The file is not text.", reason="nul_bytes")
    try:
        text = content.decode("utf-8")
        if len(_MOJIBAKE.findall(text)) >= 2:
            try:
                repaired = text.encode("cp1252").decode("utf-8")
                return repaired, "utf-8 (repaired double encoding)"
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
        return text, "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return content.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return content.decode("latin-1"), "latin-1"


# ── Container formats: gzip, zip ─────────────────────────────────────────────

def _gunzip(content: bytes) -> bytes:
    d = zlib.decompressobj(wbits=31)
    try:
        out = d.decompress(content, MAX_UNCOMPRESSED + 1)
    except (zlib.error, EOFError, OSError) as exc:
        raise _err("stock_file_unreadable", "The compressed file is damaged.", reason="gzip") from exc
    if len(out) > MAX_UNCOMPRESSED or d.unconsumed_tail:
        raise _err("stock_file_too_large", "The file is too large once decompressed.", reason="gzip")
    return out


def _unzip(content: bytes, name: str) -> tuple[str, bytes]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise _err("stock_file_unreadable", "The archive is damaged.", reason="bad_zip") from exc
    infos = [i for i in zf.infolist()
             if not i.is_dir() and not i.filename.startswith("__MACOSX/")
             and not i.filename.split("/")[-1].startswith((".", "~$"))]
    if any(i.flag_bits & 0x1 for i in infos):
        raise _err("stock_file_encrypted", "The archive is password protected.")
    if not infos:
        raise _err("stock_file_empty", "The archive has no files.", reason="empty_zip")
    total = sum(i.file_size for i in infos)
    packed = max(1, sum(i.compress_size for i in infos))
    if total > MAX_UNCOMPRESSED or total / packed > MAX_ZIP_RATIO:
        raise _err("stock_file_too_large", "The archive expands too much.", reason="zip_bomb")
    data = [i for i in infos if i.filename.lower().endswith(
        (".csv", ".txt", ".tsv", ".xlsx", ".xlsm", ".json", ".ndjson", ".jsonl", ".xml", ".html", ".htm", ".xls"))]
    pool = data or infos
    if len(pool) > 1:
        raise _err("stock_file_ambiguous_archive",
                   "The archive holds several files; put the stock list alone in it.",
                   files=", ".join(sorted(i.filename for i in pool)[:5]))
    info = pool[0]
    try:
        return info.filename, zf.read(info)[:MAX_UNCOMPRESSED + 1]
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError) as exc:
        raise _err("stock_file_unreadable", "The archive is damaged.", reason="zip_entry") from exc


# ── Delimited text ───────────────────────────────────────────────────────────

_DELIMS = (",", ";", "\t", "|")


def _split_lines(text: str) -> list[str]:
    return re.split(r"\r\n|\r|\n| | ", text)


def sniff_delimiter(lines: list[str]) -> Optional[str]:
    """The separator whose field count is the most consistent across the first
    lines. A preamble ("Inventory report", a date) does not fool it: the verdict
    is the most common width, not the first line's."""
    sample = [ln for ln in lines if ln.strip()][:200]
    if not sample:
        return None
    best, best_key = None, (0, 0.0, 0)
    for d in _DELIMS:
        counts: dict[int, int] = {}
        try:
            for row in csv.reader(sample, delimiter=d):
                counts[len(row)] = counts.get(len(row), 0) + 1
        except csv.Error:
            continue
        # Only lines that split into 2+ fields vote, and a separator needs at
        # least two lines of the SAME width (a header and one row). In a short
        # file the title and the totals lines are most of the sample and must
        # not decide: the verdict is the biggest group of equal-width lines.
        wide = {w: n for w, n in counts.items() if w >= 2}
        if not wide:
            continue
        width, freq = max(wide.items(), key=lambda kv: (kv[1], kv[0]))
        if freq < min(2, len(sample)):
            continue
        # The biggest block of equal-width lines wins, by cells (lines x width):
        # a title repeated twice is a 2x2 block, a header and a row of four
        # columns is 2x4. Decimal commas cannot win this against the real
        # separator: they split lines into UNEQUAL widths, which never reach
        # two lines of the same width.
        key = (freq * width, width, freq)
        if key > best_key:
            best, best_key = d, key
    return best


def _parse_delimited(lines: list[str], delimiter: str) -> list[list[str]]:
    text ="\n".join(lines)
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error:
        rows = None
    nonempty = sum(1 for ln in lines if ln.strip())
    # An odd quote swallows the rest of the file into one cell; reading without
    # quoting is the only way to get the other rows back.
    if rows is None or (nonempty > 20 and len(rows) < nonempty * 0.5 and text.count('"') % 2 == 1):
        rows = [ln.split(delimiter) for ln in lines]
    return rows


def _split_fixed(lines: list[str]) -> list[list[str]]:
    return [re.split(r"\s{2,}", ln.strip()) for ln in lines]


# ── Header detection ─────────────────────────────────────────────────────────

def _header_score(cells: list[Any]) -> float:
    """How much a row looks like the header of a stock table. Uses the same
    vocabulary as the mapping assistant, so "Existencia", "Cod. Articulo" and
    "LABST" count; numbers and long sentences do not."""
    from backend.inventory_sync import suggest

    texts = [str(c) for c in cells if c is not None and str(c).strip()]
    if len(texts) < 2:
        return -1.0
    hits = 0
    for t in texts:
        if any(suggest.score_column(f, {"name": t})[0] >= 0.5 for f in ("sku", "current_stock", "warehouse",
               "display_name", "unit_cost", "min_stock", "supplier", "category")):
            hits += 1
    numeric = sum(1 for t in texts if _is_number_like(t))
    long_text = sum(1 for t in texts if len(t) > 60)
    unique = len({_norm_key(t) for t in texts}) / len(texts)
    return hits * 2.0 + (len(texts) - numeric) * 0.2 - numeric * 1.0 - long_text * 1.5 + unique * 0.5


def find_header(rows: list[list[Any]]) -> tuple[Optional[int], float]:
    """Index of the header row among the first rows, or None when the file has
    no header at all (the first row is already data)."""
    scan = rows[:HEADER_SCAN_LINES]
    best, best_score = None, 0.0
    for i, cells in enumerate(scan):
        s = _header_score(cells)
        if s > best_score:
            best, best_score = i, s
    return best, best_score


def _unique_headers(raw: list[Any]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for i, h in enumerate(raw, start=1):
        name = re.sub(r"\s+", " ", str(h)).strip() if h is not None and str(h).strip() else f"col_{i}"
        name = name[:200]
        key = name.casefold()
        seen[key] = seen.get(key, 0) + 1
        out.append(name if seen[key] == 1 else f"{name}_{seen[key]}")
    return out


_TOTAL = re.compile(r"^\s*(?:grand\s+total|gran\s+total|total\s+general|sub[\s\-]?total(?:es)?|total(?:es)?|suma|sum)"
                    r"(?![A-Za-z0-9_\-])", re.I)
_FOOTER_TEXT = re.compile(r"^\s*(?:page|pagina|página|pág\.?|generated|generado|impreso|printed|fin\s+del|end\s+of|"
                          r"\*{3,}|-{3,}|={3,}|_{3,})", re.I)


def _is_footer(cells: list[Any], width: int) -> bool:
    filled = [c for c in cells if c is not None]
    if not filled:
        return True
    first = str(filled[0])
    if _TOTAL.match(first) or _FOOTER_TEXT.match(first):
        return True
    return False


def _build(raw_rows: list[list[Any]], header_idx: Optional[int], meta: dict[str, Any]) -> Table:
    skipped = {"blank": 0, "footer": 0, "repeated_header": 0, "ragged": 0, "samples": []}

    def note(kind: str, line: int, cells: list[Any]) -> None:
        skipped[kind] += 1
        if len(skipped["samples"]) < SKIPPED_SAMPLE:
            skipped["samples"].append({"line": line, "reason": kind,
                                       "text": " | ".join(str(c) for c in cells if c is not None)[:80]})

    if header_idx is None:
        width = max((len(r) for r in raw_rows), default=0)
        header = [f"col_{i}" for i in range(1, width + 1)]
        data_start = 0
        meta["headerless"] = True
    else:
        header = _unique_headers(raw_rows[header_idx])
        data_start = header_idx + 1
        meta["headerless"] = False
    # Trailing empty header cells are padding, not columns.
    while header and re.fullmatch(r"col_\d+", header[-1]) and all(
            len(r) < len(header) or r[len(header) - 1] is None
            for r in raw_rows[data_start:data_start + 500]):
        header.pop()
    if not header:
        raise _err("stock_file_no_header", "No header row was found.")
    if len(header) > MAX_COLUMNS:
        raise _err("stock_file_too_many_columns", f"The file has more than {MAX_COLUMNS} columns.",
                   columns=len(header), max=MAX_COLUMNS)
    meta["header_line"] = (header_idx or 0) + 1 if header_idx is not None else None
    header_keys = [_norm_key(h) for h in header]
    width = len(header)
    rows: list[dict[str, Any]] = []
    for offset, cells in enumerate(raw_rows[data_start:], start=data_start + 1):
        if all(c is None for c in cells):
            skipped["blank"] += 1
            continue
        if header_idx is not None:
            keys = [_norm_key(c) for c in cells[:width] if c is not None]
            if keys and len(keys) >= max(2, int(width * 0.6)) and sum(
                    1 for k, hk in zip((_norm_key(c) for c in cells[:width]), header_keys) if k and k == hk
            ) >= max(2, int(width * 0.6)):
                note("repeated_header", offset, cells)
                continue
        if _is_footer(cells, width):
            note("footer", offset, cells)
            continue
        extra = cells[width:]
        if any(c is not None for c in extra):
            note("ragged", offset, cells)
            continue
        padded = list(cells[:width]) + [None] * (width - len(cells))
        rows.append(dict(zip(header, padded)))
        if len(rows) > MAX_ROWS:
            raise _err("stock_file_too_many_rows", f"The file has more than {MAX_ROWS} rows.",
                       max=MAX_ROWS)
    meta["skipped"] = skipped
    return Table(header, rows, meta)


# ── Per-format readers ───────────────────────────────────────────────────────

def _read_text_table(text: str, meta: dict[str, Any]) -> Table:
    lines = _split_lines(text)
    if not any(ln.strip() for ln in lines):
        raise _err("stock_file_empty", "The file is empty.", reason="blank")
    delim = sniff_delimiter(lines)
    if delim is None:
        fixed = _split_fixed(lines)
        widths: dict[int, int] = {}
        for r in fixed:
            if len(r) >= 2:
                widths[len(r)] = widths.get(len(r), 0) + 1
        if widths and max(widths.values()) >= max(3, 0.5 * sum(1 for ln in lines if ln.strip())):
            meta.update(format="fixed_width", delimiter="  ")
            raw = fixed
        else:
            # One column of values, or prose: still a table when it has a header.
            meta.update(format="csv", delimiter="")
            raw = [[ln.strip()] for ln in lines]
    else:
        meta.update(format="csv", delimiter=delim)
        raw = _parse_delimited(lines, delim)
    cleaned = [[clean_cell(c) for c in r] for r in raw]
    # Leading and trailing blank lines are not data and not "skipped rows".
    while cleaned and all(c is None for c in cleaned[0]):
        cleaned.pop(0)
        meta["preamble_blank"] = meta.get("preamble_blank", 0) + 1
    idx, score = find_header(cleaned)
    if idx is None:
        idx = None if _looks_like_data_row(cleaned[0]) else 0
    meta["preamble_lines"] = _count_filled(cleaned[:idx or 0])
    if len(cleaned) == (idx + 1 if idx is not None else 0):
        raise _err("stock_file_no_rows", "The file has a header and no data.", reason="header_only")
    return _build(cleaned, idx, meta)


def _count_filled(rows: list[list[Any]]) -> int:
    return sum(1 for r in rows if any(c is not None for c in r))


def _looks_like_data_row(cells: list[Any]) -> bool:
    texts = [c for c in cells if c is not None]
    if len(texts) < 2:
        return False
    return sum(1 for t in texts if _is_number_like(t)) >= max(1, len(texts) // 3)


def _flatten(obj: Any, prefix: str = "", depth: int = 0) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict) and depth < 4:
                out.update(_flatten(v, key, depth + 1))
            elif isinstance(v, list):
                out[key] = json.dumps(v, ensure_ascii=False, default=str)[:MAX_CELL_CHARS]
            else:
                out[key] = v
    else:
        out[prefix or "value"] = obj
    return out


def _explode(record: dict) -> list[dict[str, Any]]:
    """One record with ONE list of objects inside (an item and its locations)
    becomes one row per element, the parent's fields repeated."""
    lists = [k for k, v in record.items() if isinstance(v, list) and v and all(isinstance(e, dict) for e in v)]
    if len(lists) != 1:
        return [_flatten(record)]
    key = lists[0]
    parent = {k: v for k, v in record.items() if k != key}
    base = _flatten(parent)
    rows = []
    for child in record[key]:
        row = dict(base)
        for ck, cv in _flatten(child, key).items():
            row[ck] = cv
        rows.append(row)
    return rows


def _find_records(data: Any, depth: int = 0) -> Optional[list]:
    """The biggest list of objects within the first levels: `[...]`,
    `{"value": [...]}` (OData v4), `{"d": {"results": [...]}}` (OData v2),
    `{"data": {"items": [...]}}`."""
    if isinstance(data, list):
        if data and all(isinstance(e, dict) for e in data):
            return data
        if data and all(isinstance(e, list) for e in data):
            return data
        return data if not data else None
    if isinstance(data, dict) and depth < 4:
        best = None
        for v in data.values():
            found = _find_records(v, depth + 1)
            if found and (best is None or len(found) > len(best)):
                best = found
        return best
    return None


def _read_json(text: str, meta: dict[str, Any]) -> Table:
    text = text.strip()
    try:
        data = json.loads(text)
        meta["format"] = "json"
    except json.JSONDecodeError:
        # NDJSON: one object per line.
        objs = []
        for n, ln in enumerate(_split_lines(text), start=1):
            if not ln.strip():
                continue
            try:
                objs.append(json.loads(ln))
            except json.JSONDecodeError as exc:
                raise _err("stock_file_unreadable", "The JSON could not be read.", reason="json", line=n) from exc
        data = objs
        meta["format"] = "ndjson"
    records = _find_records(data)
    if records is None or len(records) == 0:
        raise _err("stock_file_no_rows", "The JSON holds no list of records.", reason="no_records")
    if all(isinstance(e, list) for e in records):
        cleaned = [[clean_cell(c) for c in r] for r in records]
        idx, _ = find_header(cleaned)
        return _build(cleaned, 0 if idx is None else idx, meta)
    flat: list[dict[str, Any]] = []
    for rec in records:
        if len(flat) > MAX_ROWS:
            raise _err("stock_file_too_many_rows", f"The file has more than {MAX_ROWS} rows.", max=MAX_ROWS)
        flat.extend(_explode(rec) if isinstance(rec, dict) else [{"value": rec}])
    columns: list[str] = []
    seen = set()
    for r in flat:
        for k in r:
            if k not in seen:
                seen.add(k)
                columns.append(k)
    if len(columns) > MAX_COLUMNS:
        raise _err("stock_file_too_many_columns", f"The file has more than {MAX_COLUMNS} columns.",
                   columns=len(columns), max=MAX_COLUMNS)
    rows = [{c: clean_cell(r.get(c)) for c in columns} for r in flat]
    rows = [r for r in rows if any(v is not None for v in r.values())]
    meta["skipped"] = {"blank": len(flat) - len(rows), "footer": 0, "repeated_header": 0, "ragged": 0, "samples": []}
    meta["headerless"] = False
    return Table(columns, rows, meta)


def _read_xml(text: str, meta: dict[str, Any]) -> Table:
    import xml.etree.ElementTree as ET

    if re.search(r"<!(?:DOCTYPE|ENTITY)", text, re.I):
        raise _err("stock_file_unsafe", "The XML declares entities, which are not accepted.", reason="xml_entities")
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as exc:
        raise _err("stock_file_unreadable", "The XML could not be read.", reason="xml") from exc

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    # The record element is the most repeated tag that has content of its own.
    counts: dict[str, int] = {}
    for el in root.iter():
        if el is not root and (len(el) or el.attrib):
            counts[local(el.tag)] = counts.get(local(el.tag), 0) + 1
    if not counts:
        raise _err("stock_file_no_rows", "The XML has no records.", reason="no_records")
    tag = max(counts.items(), key=lambda kv: kv[1])[0]
    records = [el for el in root.iter() if el is not root and local(el.tag) == tag]

    def to_dict(el: Any, prefix: str = "") -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in el.attrib.items():
            out[f"{prefix}{local(k)}"] = v
        for child in el:
            key = f"{prefix}{local(child.tag)}"
            if len(child):
                out.update(to_dict(child, key + "."))
            else:
                out[key] = (child.text or "").strip() or None
                for ak, av in child.attrib.items():
                    out[f"{key}.{local(ak)}"] = av
        if not len(el) and (el.text or "").strip() and not prefix:
            out["value"] = el.text.strip()
        return out

    flat = [to_dict(r) for r in records]
    columns: list[str] = []
    for r in flat:
        for k in r:
            if k not in columns:
                columns.append(k)
    if len(flat) > MAX_ROWS:
        raise _err("stock_file_too_many_rows", f"The file has more than {MAX_ROWS} rows.", max=MAX_ROWS)
    meta.update(format="xml", headerless=False,
                skipped={"blank": 0, "footer": 0, "repeated_header": 0, "ragged": 0, "samples": []})
    return Table(columns, [{c: clean_cell(r.get(c)) for c in columns} for r in flat], meta)


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._stack: list[list[list[str]]] = []
        self._row: Optional[list[str]] = None
        self._cell: Optional[list[str]] = None

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "table":
            self._stack.append([])
        elif tag == "tr" and self._stack:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._stack:
            self._stack[-1].append(self._row)
            self._row = None
        elif tag == "table" and self._stack:
            self.tables.append(self._stack.pop())

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _read_html(text: str, meta: dict[str, Any]) -> Table:
    parser = _TableParser()
    try:
        parser.feed(text)
    except Exception as exc:  # the stdlib parser is lenient; anything else is garbage
        raise _err("stock_file_unreadable", "The HTML could not be read.", reason="html") from exc
    tables = [t for t in parser.tables if len(t) >= 2]
    if not tables:
        raise _err("stock_file_no_rows", "The HTML holds no table.", reason="no_table")
    biggest = max(tables, key=lambda t: sum(len(r) for r in t))
    cleaned = [[clean_cell(c) for c in r] for r in biggest]
    idx, _ = find_header(cleaned)
    meta["format"] = "html"
    return _build(cleaned, 0 if idx is None else idx, meta)


def _read_xlsx(content: bytes, meta: dict[str, Any]) -> Table:
    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise _err("stock_file_unreadable", "The spreadsheet could not be read.", reason="xlsx") from exc
    try:
        best: Optional[tuple[float, str, list[list[Any]]]] = None
        for ws in wb.worksheets:
            if getattr(ws, "sheet_state", "visible") != "visible":
                continue
            rows: list[list[Any]] = []
            blank_run = 0
            for r in ws.iter_rows(values_only=True):
                cells = [clean_cell(c) for c in r]
                while cells and cells[-1] is None:
                    cells.pop()
                if not cells:
                    blank_run += 1
                    if blank_run > 5000:
                        break
                    rows.append([])
                    continue
                blank_run = 0
                rows.append(cells)
                if len(rows) > MAX_ROWS + 50:
                    raise _err("stock_file_too_many_rows", f"The file has more than {MAX_ROWS} rows.", max=MAX_ROWS)
            while rows and not rows[-1]:
                rows.pop()
            if not rows:
                continue
            idx, score = find_header(rows)
            weight = (score if idx is not None else 0.0) + min(len(rows), 1000) / 1000.0
            if best is None or weight > best[0]:
                best = (weight, ws.title, rows)
        if best is None:
            raise _err("stock_file_empty", "The workbook has no data.", reason="no_data")
        _, title, rows = best
        meta.update(format="xlsx", sheet=title)
        rows = [r or [None] for r in rows]
        idx, _ = find_header(rows)
        # A sheet whose "header" never scored is headerless only if row 1 is data.
        if idx is None and not _looks_like_data_row(rows[0]):
            idx = 0
        meta["preamble_lines"] = _count_filled(rows[:idx or 0])
        if idx is not None and len(rows) == idx + 1:
            raise _err("stock_file_no_rows", "The sheet has a header and no data.", reason="header_only")
        return _build(rows, idx, meta)
    finally:
        wb.close()


# ── Entry point ──────────────────────────────────────────────────────────────

def _kind(name: str, content: bytes) -> str:
    low = (name or "").lower()
    head = content[:8]
    if head.startswith(b"\x1f\x8b"):
        return "gzip"
    if head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06"):
        # xlsx and xlsm are zips too; a plain archive has no workbook part.
        try:
            names = zipfile.ZipFile(io.BytesIO(content)).namelist()
        except zipfile.BadZipFile:
            return "zip"
        return "xlsx" if any(n.startswith("xl/") for n in names) else "zip"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "ole"          # legacy .xls — or an encrypted .xlsx
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"MZ", b"SQLite", b"Rar!", b"7z\xbc\xaf", b"PAR1")):
        return "binary"
    if low.endswith((".xlsx", ".xlsm")):
        return "xlsx"
    return "text"


def read_table(name: str, content: bytes) -> Table:
    """The table inside a stock file, or an AppError that says what to do.

    Anything the readers below did not foresee is still a coded refusal: this
    runs inside somebody's nightly job, where an unhandled exception is a 500
    nobody reads.
    """
    try:
        return _read_table(name, content)
    except AppError:
        raise
    except MemoryError as exc:
        raise _err("stock_file_too_large", "The file is too large to read.", reason="memory") from exc
    except Exception as exc:  # noqa: BLE001 - see the docstring
        raise _err("stock_file_unreadable", "The file could not be read.",
                   reason=type(exc).__name__) from exc


def _read_table(name: str, content: bytes, *, _depth: int = 0) -> Table:
    if not content or not content.strip(b"\x00 \t\r\n\xef\xbb\xbf\xff\xfe"):
        raise _err("stock_file_empty", "The file is empty.", reason="no_bytes")
    kind = _kind(name, content)
    meta: dict[str, Any] = {"name": name, "bytes": len(content)}
    if kind == "gzip":
        if _depth:
            raise _err("stock_file_unsafe", "Nested archives are not accepted.", reason="nested")
        inner = re.sub(r"\.gz$", "", name or "", flags=re.I)
        table = _read_table(inner, _gunzip(content), _depth=1)
        table.meta["container"] = "gzip"
        return table
    if kind == "zip":
        if _depth:
            raise _err("stock_file_unsafe", "Nested archives are not accepted.", reason="nested")
        inner_name, data = _unzip(content, name)
        table = _read_table(inner_name, data, _depth=1)
        table.meta["container"] = "zip"
        table.meta["inner_name"] = inner_name
        return table
    if kind == "ole":
        raise _err("stock_file_legacy_xls",
                   "This is an old .xls (or an encrypted workbook). Save it as .xlsx or .csv, or remove the password.")
    if kind == "pdf":
        raise _err("stock_file_not_a_table", "A PDF is not a table. Export the stock list as CSV or Excel.", reason="pdf")
    if kind == "binary":
        raise _err("stock_file_binary", "The file is not a table.", reason="binary")
    if kind == "xlsx":
        return _read_xlsx(content, meta)

    text, encoding = decode_text(content)
    meta["encoding"] = encoding
    stripped = text.lstrip()
    if not stripped:
        raise _err("stock_file_empty", "The file is empty.", reason="blank")
    first = stripped[0]
    if first in "{[" and not (name or "").lower().endswith((".csv", ".tsv")):
        try:
            return _read_json(text, meta)
        except AppError:
            if first == "{":
                raise
    if first == "<":
        low = stripped[:2000].lower()
        if "<html" in low or "<!doctype html" in low or "<table" in stripped.lower()[:200000]:
            return _read_html(text, meta)
        return _read_xml(text, meta)
    if (name or "").lower().endswith((".json", ".ndjson", ".jsonl")):
        return _read_json(text, meta)
    return _read_text_table(text, meta)
