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
_NUM_BODY = re.compile(r"^[\d.,\s']+$")
_DOT_DECIMAL_ONLY_LEADING_ZERO = re.compile(r"^0\.\d+$")


@dataclass(frozen=True)
class NumberFormat:
    decimal: Optional[str]
    ask: Optional[str]


def _fail_number(raw: Any) -> FormatError:
    return FormatError("contract.row.invalid_number", {"value": str(raw)})


def _unsigned(raw: Any) -> tuple[bool, str]:
    """(negative, digits-and-separators text) with sign, parentheses and currency removed."""
    text = _clean(raw)
    neg = False
    for _ in range(2):
        if text.startswith("(") and text.endswith(")"):
            neg, text = True, text[1:-1].strip()
        if text[:1] in ("-", "\u2212"):
            neg, text = True, text[1:].strip()
        if text[-1:] in ("-", "\u2212"):
            neg, text = True, text[:-1].strip()
        text = _CUR_LEAD.sub("", text)
        text = _CUR_TRAIL.sub("", text).strip()
    return neg, text


def _separators(text: str) -> tuple[str, str]:
    """(digits with thousands spaces/apostrophes removed, separator-only view)."""
    compact = re.sub(r"[\s']", "", text)
    return compact, compact


def _classify(compact: str) -> str:
    """'comma' / 'dot' (the decimal mark this token proves), 'ambig_dot', 'ambig_comma', or 'none'."""
    has_dot, has_comma = "." in compact, "," in compact
    if has_dot and has_comma:
        return "comma" if compact.rfind(",") > compact.rfind(".") else "dot"
    if has_comma:
        if compact.count(",") > 1:
            return "dot"
        tail = compact.rsplit(",", 1)[1]
        return "ambig_comma" if len(tail) == 3 and not compact.startswith(("0", "-0")) else "comma"
    if has_dot:
        if compact.count(".") > 1:
            return "comma"
        tail = compact.rsplit(".", 1)[1]
        if len(tail) == 3 and not _DOT_DECIMAL_ONLY_LEADING_ZERO.match(compact.lstrip("-")):
            return "ambig_dot"
        return "dot"
    return "none"


def parse_number(raw: Any, *, decimal: Literal["auto", "comma", "dot"] = "auto") -> Optional[float]:
    """`1234.56`, `1234,56`, `1.234,56`, `1,234.56`, `1 234,56`; currency symbols stripped;
    `-5`, `(5)`, `5-` negative. Empty -> None. Anything else raises FormatError.
    Auto: a lone `1,250` is thousands, a lone `1.250` is a decimal (the dot-thousands question is
    asked by `detect_number_format`; answer it with decimal="comma")."""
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
    compact, _ = _separators(text)
    if decimal == "auto":
        kind = _classify(compact)
        decimal = {"comma": "comma", "dot": "dot", "none": "dot", "ambig_dot": "dot",
                   "ambig_comma": "dot"}[kind]
    dec_ch, thou_ch = ("," , ".") if decimal == "comma" else (".", ",")
    if compact.count(dec_ch) > 1:
        raise _fail_number(raw)
    whole, _, frac = compact.partition(dec_ch)
    if thou_ch in frac:
        raise _fail_number(raw)
    whole = whole.replace(thou_ch, "")
    if not whole and not frac:
        raise _fail_number(raw)
    try:
        value = float(f"{whole or '0'}.{frac}" if frac else (whole or "0"))
    except ValueError:
        raise _fail_number(raw) from None
    return -value if neg else value


def detect_number_format(values: Sequence[Any]) -> NumberFormat:
    """The decimal mark a column uses, or the question to ask when the cells cannot tell
    (`contract.ask.dot_thousands` for `1.250`-style cells, `contract.ask.decimal_separator`
    for `1,250`-style or contradictory ones)."""
    proofs: set[str] = set()
    ambig_dot = ambig_comma = False
    for v in values:
        if v is None or isinstance(v, (int, float)):
            continue
        _, text = _unsigned(v)
        if not text or not _NUM_BODY.match(text):
            continue
        kind = _classify(re.sub(r"[\s']", "", text))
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
_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T\s].*)?$")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_SEP3 = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})(?:[T\s].*)?$")
_SERIAL_TEXT = re.compile(r"^\d{5}(?:\.\d+)?$")


@dataclass(frozen=True)
class DateFormat:
    order: Optional[str]
    ask: Optional[str]


def _fail_date(raw: Any) -> FormatError:
    return FormatError("contract.row.invalid_date", {"value": str(raw)})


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
        a, b, y = int(m[1]), int(m[2]), int(m[3])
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
    if value < 0 or (value > 100 if not pct_sign else value > 100):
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
_FILLER = {"y", "e", "and", "&", "y/o"}


def parse_weekdays(raw: Any) -> int:
    """`lun,jue`, `L J`, `lunes y jueves`, `1,4` (ISO Mon=1), `mon,thu` -> a 7-bit mask,
    bit `iso_weekday - 1`. Empty -> 0; an unknown token raises FormatError."""
    if raw is None:
        return 0
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        raw = str(int(raw))
    text = _strip_accents(_clean(raw).casefold())
    mask = 0
    for tok in re.split(r"[^a-z0-9]+", text):
        if not tok or tok in _FILLER:
            continue
        if tok.isdigit() and all(c in "1234567" for c in tok) and (len(tok) == 1 or "," not in text and " " not in text):
            days = [int(c) for c in tok]
        elif len(tok) == 1 and tok in _DAY_LETTERS:
            days = [_DAY_LETTERS[tok]]
        elif len(tok) >= 3 and tok[:3] in _DAY_WORDS:
            days = [_DAY_WORDS[tok[:3]]]
        else:
            raise FormatError("contract.row.invalid_weekdays", {"value": str(raw), "token": tok})
        for d in days:
            mask |= 1 << (d - 1)
    return mask


def weekdays_from_mask(mask: int) -> list[int]:
    """ISO weekdays (Mon=1 ... Sun=7) present in the mask, ascending."""
    return [d for d in range(1, 8) if mask & (1 << (d - 1))]
