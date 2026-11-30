"""Reading a supplier quotation into lines, and matching them to the catalogue.

Pure Python on plain values: the caller (the backend) reads the file and hands
over a table (a list of rows) or the text of a PDF. Nothing here guesses
silently: every line carries where it came from (`source`), how its SKU was
matched (`match_method`) and with what confidence, so a person confirms or edits
the result before anything is saved.

Vocabulary note: the header aliases include Spanish words (`precio`, `cantidad`,
`plazo`...) because they are values read from real suppliers' files.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from typing import Any, Iterable, Optional

# Canonical fields a quotation line can carry.
FIELDS = ("code", "description", "quantity", "unit_price", "currency",
          "delivery_days", "moq", "valid_until")

_ALIASES: dict[str, tuple[str, ...]] = {
    "code": ("code", "sku", "item", "item code", "item no", "part", "part number", "part no",
             "product code", "reference", "ref", "codigo", "cod", "referencia", "articulo"),
    "description": ("description", "desc", "product", "item description", "name", "descripcion",
                    "producto", "detalle", "concepto"),
    "quantity": ("quantity", "qty", "units", "cantidad", "cant", "unidades"),
    "unit_price": ("unit price", "price", "unit cost", "cost", "price per unit", "precio",
                   "precio unitario", "p unitario", "costo", "costo unitario", "valor unitario"),
    "currency": ("currency", "curr", "moneda", "divisa"),
    "delivery_days": ("delivery days", "lead time", "leadtime", "delivery", "lead time days",
                      "plazo", "plazo de entrega", "dias de entrega", "entrega", "tiempo de entrega"),
    "moq": ("moq", "min order", "minimum order", "min qty", "minimum quantity", "minimo",
            "pedido minimo", "cantidad minima"),
    "valid_until": ("valid until", "validity", "valid", "expires", "expiry", "validez",
                    "vigencia", "valido hasta", "vence"),
}


def _fold(text: Any) -> str:
    """Lower-case, accents stripped, punctuation to single spaces."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def parse_number(raw: Any) -> Optional[float]:
    """A number as written on a quote: `1,234.50`, `1.234,50`, `$ 2.5`, `12 %` -> float.

    The LAST separator that is followed by 1-2 digits (or by exactly 3 digits
    when it is the only kind) decides which one is the decimal mark. Returns None
    for anything that is not a number — never 0.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = re.sub(r"[^\d,.\-]", "", str(raw).strip())
    if not s or s in {"-", ".", ","} or not re.search(r"\d", s):
        return None
    neg = s.startswith("-")
    s = s.replace("-", "")
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        thou = "." if dec == "," else ","
        s = s.replace(thou, "").replace(dec, ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if len(parts) > 2:                       # 1.234.567 -> thousands
            s = "".join(parts)
        elif len(parts[1]) == 3 and len(parts[0]) in (1, 2, 3) and sep == ",":
            s = "".join(parts)                   # 1,234 -> thousands
        else:
            s = parts[0] + "." + parts[1]
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def parse_date(raw: Any) -> Optional[str]:
    """ISO date from a cell/text (`2026-12-31`, `31/12/2026`, a date object)."""
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw.isoformat() if not hasattr(raw, "date") else raw.date().isoformat()
    s = str(raw).strip()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        m = re.search(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})", s)
        if m:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    except ValueError:
        return None
    return None


# ── Tables (Excel / CSV) ─────────────────────────────────────────────────────

def detect_mapping(headers: Iterable[Any]) -> dict[str, int]:
    """{canonical field: column index} from the header names (first match wins)."""
    folded = [_fold(h) for h in headers]
    out: dict[str, int] = {}
    for field, aliases in _ALIASES.items():
        for want in aliases:
            hit = next((i for i, h in enumerate(folded) if h == want and i not in out.values()), None)
            if hit is not None:
                out[field] = hit
                break
    return out


def find_header_row(rows: list[list[Any]], scan: int = 15) -> int:
    """Index of the header row: the first of the top rows naming >= 2 known
    fields (quotations often start with a letterhead). 0 when none does."""
    for i, row in enumerate(rows[:scan]):
        if len(detect_mapping(row)) >= 2 and ("unit_price" in detect_mapping(row)):
            return i
    return 0


def extract_from_table(rows: list[list[Any]], mapping: Optional[dict[str, int]] = None,
                       header_row: Optional[int] = None) -> dict:
    """Lines from a table. `mapping` (field -> column index) overrides detection.

    Returns {"header_row", "headers", "mapping", "lines", "skipped"}; a row with
    neither a code nor a description, or without a readable unit price, is
    skipped and counted rather than guessed.
    """
    if not rows:
        return {"header_row": 0, "headers": [], "mapping": {}, "lines": [], "skipped": 0}
    h = find_header_row(rows) if header_row is None else header_row
    headers = [("" if c is None else str(c)) for c in rows[h]]
    m = dict(mapping) if mapping else detect_mapping(headers)
    lines, skipped = [], 0
    for offset, row in enumerate(rows[h + 1:], start=h + 1):
        def cell(field: str) -> Any:
            i = m.get(field)
            return row[i] if i is not None and i < len(row) else None
        code = str(cell("code")).strip() if cell("code") not in (None, "") else None
        desc = str(cell("description")).strip() if cell("description") not in (None, "") else None
        price = parse_number(cell("unit_price"))
        if (not code and not desc) or price is None or price <= 0:
            if any(c not in (None, "") for c in row):
                skipped += 1
            continue
        dd = parse_number(cell("delivery_days"))
        cur = str(cell("currency")).strip().upper() if cell("currency") not in (None, "") else None
        lines.append({
            "code": code, "description": desc,
            "quantity": parse_number(cell("quantity")),
            "unit_price": price,
            "currency": cur[:3] if cur else None,
            "delivery_days": int(dd) if dd is not None and dd >= 0 else None,
            "moq": parse_number(cell("moq")),
            "valid_until": parse_date(cell("valid_until")),
            "source": f"row {offset + 1}",
        })
    return {"header_row": h, "headers": headers, "mapping": m, "lines": lines, "skipped": skipped}


# ── Text (PDF) ───────────────────────────────────────────────────────────────

_NUM = r"-?\d[\d.,]*\d|\d"
_TRAILING = re.compile(rf"^(?P<head>.*?)(?P<nums>(?:\s+[A-Za-z$€£]{{0,3}}\s?(?:{_NUM}))+)\s*$")
_TOKEN_NUM = re.compile(rf"(?:{_NUM})")
_CODE_LIKE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{1,24}$")
_CURRENCY_WORDS = {"USD", "EUR", "GBP", "MXN", "COP", "PEN", "CLP", "ARS", "BRL", "CRC", "UYU",
                   "BOB", "PYG", "GTQ", "HNL", "NIO", "DOP", "PAB", "CAD", "CNY", "JPY"}
_DAYS = re.compile(r"(\d{1,3})\s*(?:calendar\s+|business\s+|working\s+)?(?:days?|dias?|d)\b", re.I)
_VALID = re.compile(r"(?:valid(?:\s+until|\s+through)?|validity|expires?|validez|vigencia|"
                    r"valido\s+hasta|vence)\D{0,12}(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.]\d{1,2}[/.]\d{4})", re.I)
_LEAD_HEADER = re.compile(r"(?:lead\s*time|delivery(?:\s+time)?|plazo(?:\s+de\s+entrega)?|"
                          r"tiempo\s+de\s+entrega)\D{0,12}(\d{1,3})\s*(?:days?|dias?|d)?\b", re.I)


def detect_currency(text: str) -> Optional[str]:
    """An ISO code written on the document (`USD`, `EUR`...); None when it names
    none — a bare `$` is ambiguous across LatAm and is never guessed."""
    for word in re.findall(r"\b[A-Z]{3}\b", text or ""):
        if word in _CURRENCY_WORDS:
            return word
    return None


def _consistent(qty: float, price: float, total: float) -> bool:
    return total > 0 and abs(qty * price - total) <= max(0.02 * total, 0.02)


def parse_text_lines(text: str) -> dict:
    """Heuristic lines from the text of a PDF quotation.

    A line is `[code] description  qty  unit_price  [total]`: the trailing
    numbers are classified by arithmetic (qty x price = total) when three are
    present; with two they are read as qty then price and the line says so
    (`confidence` lower). Header facts (currency, validity, delivery days) found
    elsewhere in the text apply to every line that lacks its own. Nothing is
    saved from here: the person reviews it.
    """
    text = text or ""
    header_currency = detect_currency(text)
    vm = _VALID.search(text)
    header_valid = parse_date(vm.group(1)) if vm else None
    lm = _LEAD_HEADER.search(text)
    header_days = int(lm.group(1)) if lm else None

    lines: list[dict] = []
    skipped = 0
    for n, raw in enumerate(text.splitlines(), start=1):
        s = re.sub(r"\s+", " ", raw).strip()
        if len(s) < 4:
            continue
        m = _TRAILING.match(s)
        if not m:
            continue
        head = m.group("head").strip()
        nums = [parse_number(t) for t in _TOKEN_NUM.findall(m.group("nums"))]
        nums = [x for x in nums if x is not None]
        if not head or not re.search(r"[A-Za-z]", head) or len(nums) < 2:
            skipped += 1 if len(nums) >= 2 and head else 0
            continue
        qty = price = None
        confidence = 0.6
        last3 = nums[-3:]
        if len(last3) == 3 and _consistent(last3[0], last3[1], last3[2]):
            qty, price, confidence = last3[0], last3[1], 0.9
        else:
            qty, price = nums[-2], nums[-1]
        if price is None or price <= 0:
            skipped += 1
            continue
        tokens = head.split(" ")
        code, desc = None, head
        if len(tokens) >= 2 and _CODE_LIKE.match(tokens[0]) and (
                re.search(r"\d", tokens[0]) or tokens[0].isupper()):
            code, desc = tokens[0], " ".join(tokens[1:])
        dm = _DAYS.search(head)
        lines.append({
            "code": code, "description": desc,
            "quantity": qty, "unit_price": price,
            "currency": header_currency,
            "delivery_days": int(dm.group(1)) if dm else header_days,
            "moq": None, "valid_until": header_valid,
            "source": f"line {n}", "confidence": confidence,
        })
    return {"lines": lines, "skipped": skipped, "header": {
        "currency": header_currency, "valid_until": header_valid, "delivery_days": header_days}}


# ── Matching to the company's SKUs ───────────────────────────────────────────

_STOP = {"de", "del", "la", "el", "para", "con", "the", "of", "and", "for", "x", "und", "pack", "pcs", "unit"}


def _tokens(text: str) -> set[str]:
    return {t for t in _fold(text).split() if t and t not in _STOP}


def _code_key(text: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _fold(text))


def similarity(a: str, b: str) -> float:
    """0..1 text similarity: the better of character-sequence ratio and token overlap."""
    fa, fb = _fold(a), _fold(b)
    if not fa or not fb:
        return 0.0
    seq = SequenceMatcher(None, fa, fb).ratio()
    ta, tb = _tokens(a), _tokens(b)
    jac = len(ta & tb) / len(ta | tb) if ta and tb else 0.0
    cover = len(ta & tb) / min(len(ta), len(tb)) if ta and tb else 0.0
    return round(min(0.99, max(seq, 0.7 * jac + 0.3 * cover)), 3)


FUZZY_MIN = 0.6
"""Below this a description is not offered as a match at all."""


def match_lines(lines: list[dict], catalogue: list[dict]) -> list[dict]:
    """Annotate each line with `sku`, `match_method` and `match_confidence`.

    1. exact code == SKU (ignoring case, spaces and punctuation) -> confidence 1.0
    2. fuzzy description vs the catalogue's display names (>= FUZZY_MIN), the
       confidence being the similarity; `ambiguous` is True when the runner-up is
       within 0.05 of the winner.
    No match -> sku None, method "none". Lines are annotated in a copy.
    """
    by_key = {}
    for c in catalogue:
        by_key.setdefault(_code_key(c["sku"]), c)
    out = []
    for ln in lines:
        ln = dict(ln)
        ln.update(sku=None, match_method="none", match_confidence=0.0, ambiguous=False,
                  sku_name=None)
        key = _code_key(ln.get("code"))
        hit = by_key.get(key) if key else None
        if hit:
            ln.update(sku=hit["sku"], sku_name=hit.get("display_name"),
                      match_method="exact_code", match_confidence=1.0)
            out.append(ln)
            continue
        text = " ".join(x for x in (ln.get("description"), ln.get("code")) if x)
        scored = sorted(((similarity(text, c.get("display_name") or ""), c) for c in catalogue),
                        key=lambda t: -t[0])
        if scored and scored[0][0] >= FUZZY_MIN:
            best, runner = scored[0], (scored[1][0] if len(scored) > 1 else 0.0)
            ln.update(sku=best[1]["sku"], sku_name=best[1].get("display_name"),
                      match_method="fuzzy_description", match_confidence=best[0],
                      ambiguous=(best[0] - runner) < 0.05)
        out.append(ln)
    return out
