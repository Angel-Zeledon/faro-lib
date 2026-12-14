"""One parser for every LatAm number/date/pct/bool/weekday format and one key normaliser
(data contract v2, sections 2.2 and 2.3). Pure: no I/O, no clock."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, Optional, Sequence

from forecasting_core.contract.issues import FormatError

CURRENCY_SYMBOLS = ("RD$", "US$", "U$S", "S/.", "S/", "Bs.", "Bs", "$", "₡", "€", "£", "¥", "Q", "L")
LEGAL_SUFFIXES = ("s.a. de c.v.", "s.a.", "sa", "sas", "ltda", "s.r.l.", "srl", "cia", "inc")

_INVISIBLE = {"\u200b", "\u200c", "\u200d", "\ufeff", "\u2060", "\u00ad"}


# ---------------------------------------------------------------- keys

def _clean(s: Any) -> str:
    if s is None:
        return ""
    text = unicodedata.normalize("NFC", str(s))
    text = "".join(" " if ch in ("\u00a0", "\u202f", "\u2007") else ch
                   for ch in text if ch not in _INVISIBLE and unicodedata.category(ch) != "Cf")
    return " ".join(text.split())


def _strip_accents(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def _name_punctuation_free(text: str) -> str:
    # Only "other" punctuation (. , ; : ' & ...) is dropped, and dropped rather than spaced, so
    # "S.A." == "SA". Dashes and brackets stay: "Andina-Norte" is a name.
    return "".join(ch for ch in text if unicodedata.category(ch) != "Po")


_SUFFIX_FORMS = tuple(sorted({" ".join(_name_punctuation_free(s).split()) for s in LEGAL_SUFFIXES},
                             key=lambda f: -len(f)))


def normalise_key(s: Optional[str], kind: Literal["code", "name"] = "code", *,
                  strip_legal_suffix: bool = True) -> str:
    """The single join key. Codes: invisible characters removed, NFC, trimmed, spaces collapsed,
    casefolded, accents stripped. Names also drop punctuation and a trailing legal suffix
    ("Granos del Valle S.A." == "granos del valle sa" == "granos del valle").
    `strip_legal_suffix=False` keeps the suffix, for joins that were already keyed that way."""
    text = _strip_accents(_clean(s).casefold())
    if kind == "name":
        text = " ".join(_name_punctuation_free(text).split())
        if strip_legal_suffix:
            for form in _SUFFIX_FORMS:
                if text.endswith(" " + form):
                    text = text[: -len(form) - 1].rstrip()
                    break
    return " ".join(text.split())


# ---------------------------------------------------------------- numbers

_CUR = "|".join(re.escape(c) for c in sorted(CURRENCY_SYMBOLS, key=len, reverse=True))
_CUR_LEAD = re.compile(rf"^(?:{_CUR})(?=[\s\d\-(.,])\s*", re.IGNORECASE)
_CUR_TRAIL = re.compile(rf"(?<=[\d)])\s*(?:{_CUR})$", re.IGNORECASE)
_NUM_BODY = re.compile(r"^[\d.,\s'’]+$")
_SHORT_HEAD = re.compile(r"^[1-9]\d{0,2}$")  # same head rule as gate._DOT_THEN_THREE
_SPACED = re.compile(r"^(\d{1,3}(?:[\s'’]\d{3})+)(?:([.,])(\d+))?$")


@dataclass(frozen=True)
class NumberFormat:
    decimal: Optional[str]
    ask: Optional[str]


def _fail_number(raw: Any) -> FormatError:
    return FormatError("contract.row.invalid_number", {"value": str(raw)})


def _unsigned(raw: Any) -> tuple[bool, str]:
    """(negative, digits-and-separators text) with sign, parentheses and currency removed.
    A sign or parenthesis is read once: "--5" and "(-5)" are left as text and fail later."""
    text = _clean(raw)
    neg = False
    for _ in range(2):
        if not neg:
            if text.startswith("(") and text.endswith(")"):
                neg, text = True, text[1:-1].strip()
            elif text[:1] in ("-", "−"):
                neg, text = True, text[1:].strip()
            elif text[-1:] in ("-", "−"):
                neg, text = True, text[:-1].strip()
        text = _CUR_LEAD.sub("", text)
        text = _CUR_TRAIL.sub("", text).strip()
    return neg, text


def _read(text: str, decimal: str) -> Optional[tuple[str, str, str]]:
    """Split a number body into (integer digits, fraction digits, kind), or None when the
    grouping is malformed. kind is the evidence the text gives about the decimal mark:
    'comma' / 'dot' (proved), 'ambig_dot' / 'ambig_comma' (one separator, three digits after a
    1-3 digit non-zero head: thousands or decimal), 'none'. `decimal` is "auto", "comma" or "dot"."""
    dec_ch = {"comma": ",", "dot": "."}.get(decimal)
    m = _SPACED.match(text)
    if m:  # space/apostrophe thousands prove the one dot/comma after them is the decimal mark
        if m[2] and dec_ch and m[2] != dec_ch:
            return None
        return re.sub(r"\D", "", m[1]), m[3] or "", ("comma" if m[2] == "," else "dot" if m[2] else "none")
    if re.search(r"[\s'’]", text):
        return None
    dots, commas = text.count("."), text.count(",")
    if not dots and not commas:
        return text, "", "none"
    if dots and commas:
        d = "," if text.rfind(",") > text.rfind(".") else "."
        t = "." if d == "," else ","
        head, frac = text.rsplit(d, 1)
        if (dec_ch and d != dec_ch) or not frac.isdigit() or not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(t)}\d{{3}})+", head):
            return None
        return head.replace(t, ""), frac, "comma" if d == "," else "dot"
    c = "," if commas else "."
    n = max(dots, commas)
    if n > 1:  # repeated mark: it can only be the thousands separator
        if dec_ch == c or not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(c)}\d{{3}})+", text):
            return None
        return text.replace(c, ""), "", "dot" if c == "," else "comma"
    head, tail = text.split(c)
    if not tail.isdigit() or (head and not head.isdigit()):
        return None
    shaped = len(tail) == 3 and bool(_SHORT_HEAD.match(head))
    if dec_ch:
        if dec_ch == c:
            return head or "0", tail, "comma" if c == "," else "dot"
        return (head + tail, "", "none") if shaped else None
    if shaped:
        return (head, tail, "ambig_dot") if c == "." else (head, tail, "ambig_comma")
    return head or "0", tail, "comma" if c == "," else "dot"


def parse_number(raw: Any, *, decimal: Literal["auto", "comma", "dot"] = "auto") -> Optional[float]:
    """`1234.56`, `1234,56`, `1.234,56`, `1,234.56`, `1 234,56`; currency symbols stripped;
    `-5`, `(5)`, `5-` negative. Empty -> None. Anything else (words, "1,2,3", "50 0") raises
    FormatError. A thousands group must be 1-3 digits then groups of exactly 3.
    Auto: a lone separator followed by exactly three digits, after a 1-3 digit non-zero head, is
    ambiguous: `1,250` reads as 1250 and `1.250` as 1.25 (the question is asked by
    `detect_number_format`; answer it with decimal="comma"/"dot"). Any other head (`1234,567`,
    `0.125`) is a plain decimal."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise _fail_number(raw)
    if isinstance(raw, (int, float)):
        return None if raw != raw else float(raw)
    neg, text = _unsigned(raw)
    if not text:
        return None
    if not _NUM_BODY.match(text) or not any(ch.isdigit() for ch in text):
        raise _fail_number(raw)
    got = _read(text, decimal)
    if got is None:
        raise _fail_number(raw)
    whole, frac, kind = got
    if decimal == "auto" and kind == "ambig_comma":
        whole, frac = whole + frac, ""
    value = float(f"{whole or '0'}.{frac}" if frac else (whole or "0"))
    return -value if neg else value


def detect_number_format(values: Sequence[Any]) -> NumberFormat:
    """The decimal mark a column uses, or the question to ask when the cells cannot tell:
    `contract.ask.dot_thousands` for `1.250`-style cells (the T7 rule) and
    `contract.ask.decimal_separator` for `1,250`-style cells or contradictory ones.
    Comma-and-three-digits is a question too: `1,250` is 1250 in English-style files and 1.25
    where the comma is the decimal mark (most of LatAm), so the contract asks instead of guessing."""
    proofs: set[str] = set()
    ambig_dot = ambig_comma = False
    for v in values:
        if v is None or isinstance(v, (int, float)):
            continue
        _, text = _unsigned(v)
        if not text or not _NUM_BODY.match(text):
            continue
        got = _read(text, "auto")
        if got is None:
            continue
        kind = got[2]
        if kind in ("comma", "dot"):
            proofs.add(kind)
        elif kind == "ambig_dot":
            ambig_dot = True
        elif kind == "ambig_comma":
            ambig_comma = True
    if len(proofs) > 1:
        return NumberFormat(None, "contract.ask.decimal_separator")
    if proofs:
        return NumberFormat(next(iter(proofs)), None)
    if ambig_dot and not ambig_comma:
        return NumberFormat(None, "contract.ask.dot_thousands")
    if ambig_comma:
        return NumberFormat(None, "contract.ask.decimal_separator")
    return NumberFormat(None, None)


# ---------------------------------------------------------------- dates

_EXCEL_EPOCH = date(1899, 12, 30)
_TIME = r"(?:[T\s]\d{1,2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?\s?(?:[ap]\.?\s?m\.?)?\s?(?:Z|[+-]\d{2}:?\d{2})?)?"
_ISO = re.compile(rf"^(\d{{4}})[-/.](\d{{1,2}})[-/.](\d{{1,2}}){_TIME}$", re.IGNORECASE)
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_SEP3 = re.compile(rf"^(\d{{1,2}})[/\-.](\d{{1,2}})[/\-.](\d{{4}}|\d{{2}}){_TIME}$", re.IGNORECASE)
_SERIAL_TEXT = re.compile(r"^\d{5}(?:\.\d+)?$")


@dataclass(frozen=True)
class DateFormat:
    order: Optional[str]
    ask: Optional[str]


def _fail_date(raw: Any) -> FormatError:
    return FormatError("contract.row.invalid_date", {"value": str(raw)})


def _year(token: str) -> int:
    """Two-digit years pivot at 70: 00-69 -> 2000-2069, 70-99 -> 1970-1999."""
    y = int(token)
    return y if len(token) == 4 else (2000 + y if y < 70 else 1900 + y)


def _make(y: int, m: int, d: int, raw: Any) -> date:
    try:
        return date(y, m, d)
    except ValueError:
        raise _fail_date(raw) from None


def _from_serial(n: float, raw: Any) -> date:
    if not 1 <= n < 2_958_466:
        raise _fail_date(raw)
    return _EXCEL_EPOCH + timedelta(days=int(n))


def _datetime_local(text: str, tz: Optional[str], raw: Any) -> Optional[date]:
    """ISO datetime with a zone offset/Z: the date in `tz` (UTC when none given)."""
    if not re.search(r"(?:Z|[+-]\d{2}:?\d{2})$", text) or "T" not in text.upper():
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        raise _fail_date(raw) from None
    if tz:
        from zoneinfo import ZoneInfo
        try:
            dt = dt.astimezone(ZoneInfo(tz))
        except Exception:
            raise _fail_date(raw) from None
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.date()


def parse_date(raw: Any, *, order: Literal["auto", "dmy", "mdy", "ymd"] = "auto",
               tz: Optional[str] = None, serial_text: bool = False) -> Optional[date]:
    """`2026-11-30`, `30/11/2026`, `30-11-2026`, `30.11.2026`, `11/30/2026`, `20261130`, an Excel
    serial (typed numbers; numeric text only with serial_text=True), or a datetime (truncated to
    the local date in `tz`). In auto an ambiguous `01/02/2026` reads day first (LatAm); ask with
    `detect_date_format`. Empty -> None; anything else raises FormatError."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise _fail_date(raw)
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, (int, float)):
        if raw != raw:
            return None
        if isinstance(raw, int) and 19000101 <= raw <= 29991231:
            m = _COMPACT.match(str(raw))
            return _make(int(m[1]), int(m[2]), int(m[3]), raw)
        if raw < 20000:  # before 1954: not a plausible Excel serial for this product
            raise _fail_date(raw)
        return _from_serial(float(raw), raw)
    text = _clean(raw)
    if not text:
        return None
    local = _datetime_local(text, tz, raw)
    if local is not None:
        return local
    if _SERIAL_TEXT.match(text):
        if serial_text:
            return _from_serial(float(text), raw)
        raise _fail_date(raw)
    m = _COMPACT.match(text)
    if m:
        return _make(int(m[1]), int(m[2]), int(m[3]), raw)
    m = _ISO.match(text)
    if m:
        return _make(int(m[1]), int(m[2]), int(m[3]), raw)
    m = _SEP3.match(text)
    if m:
        a, b, y = int(m[1]), int(m[2]), _year(m[3])
        if order == "mdy":
            return _make(y, a, b, raw)
        if order == "dmy":
            return _make(y, b, a, raw)
        if order == "ymd":
            raise _fail_date(raw)
        if a > 12 >= b or (a <= 12 and b <= 12):
            return _make(y, b, a, raw)
        if b > 12 >= a:
            return _make(y, a, b, raw)
        raise _fail_date(raw)
    raise _fail_date(raw)


def detect_date_format(values: Sequence[Any]) -> DateFormat:
    """The day/month order a source uses, or the question to ask: `contract.ask.date_order` when
    every day/month cell has both parts <= 12 (or the cells contradict each other),
    `contract.ask.excel_serial` for numeric text that could be an Excel serial."""
    first_gt, second_gt, ambiguous, ymd, serial = False, False, False, False, False
    for v in values:
        if v is None or isinstance(v, (int, float, date)):
            continue
        text = _clean(v)
        if _SERIAL_TEXT.match(text):
            serial = True
        elif _COMPACT.match(text) or _ISO.match(text):
            ymd = True
        else:
            m = _SEP3.match(text)
            if not m:
                continue
            a, b = int(m[1]), int(m[2])
            if a > 12:
                first_gt = True
            elif b > 12:
                second_gt = True
            else:
                ambiguous = True
    if serial:
        return DateFormat(None, "contract.ask.excel_serial")
    if first_gt and second_gt:
        return DateFormat(None, "contract.ask.date_order")
    if first_gt:
        return DateFormat("dmy", None)
    if second_gt:
        return DateFormat("mdy", None)
    if ambiguous:
        return DateFormat(None, "contract.ask.date_order")
    if ymd:
        return DateFormat("ymd", None)
    return DateFormat(None, None)


# ---------------------------------------------------------------- pct, bool, weekdays

def parse_pct(raw: Any, *, column_has_values_above_one: Optional[bool] = None) -> Optional[float]:
    """`15%` -> 0.15; `15` -> 0.15 (values in (1, 100] without `%` are percent); `0.15` -> 0.15.
    A value <= 1 without `%` in a column whose other values exceed 1 is a percent (0.5 -> 0.005):
    the column is read as percent, and `detect` callers may ask first. Above 100 raises."""
    if raw is None:
        return None
    pct_sign = isinstance(raw, str) and "%" in raw
    value = parse_number(raw.replace("%", "") if isinstance(raw, str) else raw)
    if value is None:
        return None
    if value < 0 or value > 100:
        raise _fail_number(raw)
    if pct_sign or value > 1:
        return value / 100.0
    if column_has_values_above_one:
        return value / 100.0
    return value


_TRUE = {"si", "s", "x", "1", "true", "verdadero", "yes", "y", "v", "t"}
_FALSE = {"no", "n", "0", "false", "falso", "f"}


def parse_bool(raw: Any) -> Optional[bool]:
    """`sí si s x 1 true verdadero yes y` / `no n 0 false falso`; empty is absent (None)."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)) and raw in (0, 1):
        return bool(raw)
    key = _strip_accents(_clean(raw).casefold())
    if not key:
        return None
    if key in _TRUE:
        return True
    if key in _FALSE:
        return False
    raise FormatError("contract.row.invalid_bool", {"value": str(raw)})


_DAY_WORDS = {"lun": 1, "mar": 2, "mie": 3, "jue": 4, "vie": 5, "sab": 6, "dom": 7,
              "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7}
_DAY_LETTERS = {"l": 1, "m": 2, "x": 3, "j": 4, "v": 5, "s": 6, "d": 7}
_FILLER = {"y", "e", "and"}
_RANGE_WORDS = {"a", "al", "to", "hasta", "thru"}


def _token_days(tok: str, raw: Any) -> list[int]:
    if tok.isdigit() and all(c in "1234567" for c in tok):
        return [int(c) for c in tok]  # "4" or a run such as "14"
    if len(tok) == 1 and tok in _DAY_LETTERS:
        return [_DAY_LETTERS[tok]]
    if len(tok) >= 3 and tok[:3] in _DAY_WORDS:
        return [_DAY_WORDS[tok[:3]]]
    raise FormatError("contract.row.invalid_weekdays", {"value": str(raw), "token": tok})


def parse_weekdays(raw: Any) -> int:
    """`lun,jue`, `L J`, `lunes y jueves`, `1,4` (ISO Mon=1), `mon,thu`, digit runs (`14`) and
    ranges (`lun-vie`, `lunes a viernes`, `L-V`, `1-5`; `vie-lun` wraps across Sunday) -> a 7-bit
    mask, bit `iso_weekday - 1`. Empty -> 0; an unknown token or a dangling range raises FormatError."""
    if raw is None:
        return 0
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        raw = str(int(raw))
    text = _strip_accents(_clean(raw).casefold())
    items: list[Any] = []  # day lists and "-" range markers
    for tok in re.findall(r"[a-z0-9]+|[-–]", text):
        if tok in _FILLER:
            continue
        items.append("-" if tok in _RANGE_WORDS or tok in ("-", "–") else _token_days(tok, raw))
    mask, i = 0, 0
    while i < len(items):
        item = items[i]
        if item == "-":
            raise FormatError("contract.row.invalid_weekdays", {"value": str(raw), "token": "-"})
        if i + 1 < len(items) and items[i + 1] == "-":
            if i + 2 >= len(items) or items[i + 2] == "-":
                raise FormatError("contract.row.invalid_weekdays", {"value": str(raw), "token": "-"})
            start, end = item[-1], items[i + 2][0]
            day = start
            while True:
                mask |= 1 << (day - 1)
                if day == end:
                    break
                day = day % 7 + 1
            for d in items[i + 2][1:]:
                mask |= 1 << (d - 1)
            i += 3
            continue
        for d in item:
            mask |= 1 << (d - 1)
        i += 1
    return mask


def weekdays_from_mask(mask: int) -> list[int]:
    """ISO weekdays (Mon=1 ... Sun=7) present in the mask, ascending."""
    return [d for d in range(1, 8) if mask & (1 << (d - 1))]


# ---------------------------------------------------------------- lists

def parse_list(raw: Any) -> list[str]:
    """A cell holding one value or several separated by comma, semicolon, pipe or slash
    ("20; 40HC", "truck") -> the trimmed, de-duplicated values in order. Empty -> []."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        parts = [str(x) for x in raw]
    else:
        parts = re.split(r"[,;|/]", _clean(raw))
    out: list[str] = []
    for part in parts:
        value = _clean(part)
        if value and value not in out:
            out.append(value)
    return out
