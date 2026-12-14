"""
Tolerant header/value reading for the stock importer (onboarding-friction
plan #1, phase 4).

No LatAm ERP exports the exact headers `POST /inventory/bulk` used to demand
(`sku,current_stock,lead_time_days,...`). Real files say `Codigo`,
`Existencia`, `Costo Unitario`, are separated by `;`, and write money as
`1.234,56`. This module turns those files into canonical rows, mirroring what
the sales importer already does for the sales file.

Pure functions: no DB, no pandas, no I/O. The API layer owns the reading of
the upload and the DB writes.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

from forecasting_core.contract import formats
from forecasting_core.contract.issues import FormatError

# Canonical stock fields an imported file can fill. Mirrors the columns of
# StockPatch in backend/api/v1/inventory.py — the import can never write a
# field the direct PATCH endpoint would not accept.
TEXT_FIELDS = (
    "display_name", "supplier", "notes", "category", "brand",
    "unit_of_measure", "barcode", "warehouse",
)
FLOAT_FIELDS = ("current_stock", "min_stock", "unit_cost", "moq", "sale_price",
                "case_pack", "unit_volume_m3", "unit_weight_kg")
INT_FIELDS = ("lead_time_days", "shelf_life_days")
NUMERIC_FIELDS = FLOAT_FIELDS + INT_FIELDS
# Order matters: this is the order the mapping wizard lists the fields in, so
# it runs from what every file has (a code, a name, a quantity) down to the
# rarely-filled ones, instead of the arbitrary text-then-numbers grouping.
CANONICAL_FIELDS = (
    "sku", "display_name", "current_stock", "unit_cost", "sale_price",
    "lead_time_days", "supplier", "min_stock", "moq", "category", "brand",
    "unit_of_measure", "barcode", "warehouse", "notes",
    "case_pack", "unit_volume_m3", "unit_weight_kg", "shelf_life_days",
)

# Ordered alias table. Written WITHOUT accents and in lowercase: normalize()
# strips accents and punctuation from the file's headers before matching, so
# "Código", "CODIGO" and "codigo" all land on the same key.
#
# Order matters twice over: the fields are tried in this order, and within a
# field the aliases are tried in order — so a file carrying both "codigo" and
# "producto" maps codigo -> sku and leaves producto for display_name, which is
# what a LatAm ERP export means by those two columns.
_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("sku", (
        "sku", "codigo", "codigo producto", "codigo articulo", "codigo item",
        "cod", "cod producto", "clave", "clave producto", "referencia", "ref",
        "item", "id producto", "id", "part number", "no parte", "articulo",
        "code", "product code", "item code",
    )),
    ("barcode", (
        "barcode", "codigo de barras", "codigo barras", "barras", "ean",
        "ean13", "upc",
    )),
    ("display_name", (
        "display name", "nombre", "nombre producto", "descripcion",
        "descripcion producto", "detalle", "producto", "product", "name",
        "description", "articulo descripcion",
    )),
    ("current_stock", (
        "current stock", "existencia", "existencias", "stock", "stock actual",
        "inventario", "inventario actual", "cantidad", "cantidad actual",
        "saldo", "disponible", "on hand", "qty on hand", "quantity",
        "unidades", "exist",
    )),
    ("min_stock", (
        "min stock", "stock minimo", "minimo", "existencia minima",
        "cantidad minima", "min", "minimum stock",
    )),
    ("lead_time_days", (
        "lead time days", "lead time", "leadtime", "dias entrega",
        "dias de entrega", "tiempo entrega", "tiempo de entrega", "plazo",
        "plazo entrega", "dias reposicion",
    )),
    ("unit_cost", (
        "unit cost", "costo", "costo unitario", "costo unit", "ultimo costo",
        "costo promedio", "precio compra", "precio de compra", "precio costo",
        "cost", "purchase price",
    )),
    ("sale_price", (
        "sale price", "precio", "precio venta", "precio de venta",
        "precio publico", "pvp", "price", "selling price",
    )),
    ("moq", (
        "moq", "pedido minimo", "compra minima", "cantidad minima compra",
        "lote minimo", "minimum order quantity",
    )),
    ("case_pack", (
        "case pack", "units per case", "pack size", "unidades por caja",
        "unidades por empaque", "unidades por bulto",
        "caja master", "caja maestra", "empaque master", "multiplo",
        "multiplo de compra", "unidades por fardo", "inner pack",
        # "empaque" alone is deliberately NOT here: it already means the
        # presentation text ("bolsa", "caja") under `unit_of_measure`, and
        # claiming it would turn every such cell into a row error.
    )),
    ("shelf_life_days", (
        "shelf life days", "shelf life", "shelf-life", "vida util", "vida util dias",
        "dias de vida util", "dias vida util", "vida de anaquel", "dias de caducidad",
        "caducidad dias", "dias vencimiento", "dias de vencimiento",
    )),
    ("unit_volume_m3", (
        "unit volume m3", "volume m3", "volumen m3", "volumen unitario m3",
        "volumen unitario",
    )),
    ("unit_weight_kg", (
        "unit weight kg", "weight kg", "peso kg", "peso unitario kg",
        "peso unitario",
    )),
    ("supplier", (
        "supplier", "proveedor", "suplidor", "distribuidor", "vendor",
        "fabricante", "nombre proveedor",
    )),
    ("category", (
        "category", "categoria", "rubro", "linea", "departamento", "grupo",
    )),
    ("brand", ("brand", "marca")),
    ("unit_of_measure", (
        "unit of measure", "unidad", "unidad de medida", "um", "uom",
        "presentacion", "medida", "empaque",
    )),
    ("warehouse", (
        "warehouse", "bodega", "almacen", "deposito", "sucursal", "tienda",
        "ubicacion", "local", "centro",
        # "sede" is what a Colombian ERP calls a branch, and it was missing
        # while "sucursal" and "tienda" were here: a file exporting one row per
        # branch under a `Sede` header left the column unmapped, so every
        # branch's rows collapsed onto `principal` and the last one won —
        # 300 + 200 + 40 landed in the DB as 40.
        "sede", "punto de venta", "pdv",
    )),
    ("notes", ("notes", "notas", "observaciones", "comentarios", "nota")),
)

# Columns that become the SKU only when the file carries no code column at
# all — the product name is then the only identifier the rows have.
_SKU_LAST_RESORT = (
    "producto", "product", "descripcion", "description", "nombre", "name",
    "detalle", "material",
)

# Symbols glued to a figure ("₡1.234", "1.234$", "12%"). Letters are NOT in
# this class on purpose: stripping them would turn the garbage cell "12abc"
# into a silent 12, and reporting garbage as garbage is the point of the
# per-row errors.
_GLUED_SYMBOLS = re.compile(r"^[^\w.,-]+|[^\w.,-]+$", re.UNICODE)
_SPACES = re.compile(r"[\s  ]+")


def normalize(header: str) -> str:
    """
    'Costo Unitario ($)' -> 'costo unitario'. Accent- and punctuation-blind so
    the alias table can be written once, unaccented.
    """
    if header is None:
        return ""
    text = unicodedata.normalize("NFKD", str(header))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    # Drop anything that is not a letter, digit or space (parentheses, units,
    # underscores, dots), then collapse the whitespace it leaves behind.
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return _SPACES.sub(" ", text).strip()


def sniff_separator(sample: str) -> str:
    """
    Guess a CSV's column separator from its header line. Spanish-locale Excel
    exports with ';' and pasted exports with tabs; assuming ',' collapses them
    into one unusable column named "codigo;existencia;costo".

    Same rule as backend/dataframes/io.sniff_separator — repeated here so a
    plain CSV import never has to import pandas.
    """
    header = (sample or "").lstrip("﻿").splitlines()[0] if (sample or "").strip() else ""
    best, best_count = ",", 1
    for candidate in (",", ";", "\t", "|"):
        count = len(header.split(candidate))
        if count > best_count:
            best, best_count = candidate, count
    return best


# A position INSIDE a warehouse, not a warehouse. ERP exports carry it as
# "Ubicación estante", "Ubicación (pasillo)", "Bodega rack"…: the containment
# pass below read those as the warehouse column, so every shelf code (E-01-1,
# E-02-3, …) became a warehouse of its own (2026-11-03). An exact "Ubicación"
# or "Bodega" header is untouched: only containment is refused.
_SHELF_WORDS = frozenset({
    "estante", "estanteria", "pasillo", "rack", "anaquel", "gondola", "repisa",
    "nivel", "casillero", "posicion", "bin", "shelf", "aisle", "slot",
})


def _names_a_shelf(normalized_header: str) -> bool:
    return any(word in _SHELF_WORDS for word in normalized_header.split())


def detect_mapping(columns: list[str]) -> dict[str, str]:
    """
    Best-effort {canonical_field: source_column} for a file's header row.

    Two passes: exact alias matches first (so "codigo" wins `sku` over a
    column merely containing the word), then a containment pass for the fields
    still unmapped ("costo unitario final" -> unit_cost). A source column is
    never assigned to two fields.
    """
    normalized = [(col, normalize(col)) for col in columns if str(col or "").strip()]
    mapping: dict[str, str] = {}
    taken: set[str] = set()

    for field, aliases in _ALIASES:
        for alias in aliases:
            hit = next(
                (col for col, norm in normalized if norm == alias and col not in taken),
                None,
            )
            if hit is not None:
                mapping[field] = hit
                taken.add(hit)
                break

    # A file with no code column at all: the product NAME is then the only
    # identifier there is, so it becomes the SKU (the same thing the sales
    # importer does with its "producto" hint). The column is taken away from
    # display_name — one column cannot be both.
    if "sku" not in mapping:
        for alias in _SKU_LAST_RESORT:
            hit = next((col for col, norm in normalized if norm == alias), None)
            if hit is None:
                continue
            for other, owner_col in list(mapping.items()):
                if owner_col == hit:
                    mapping.pop(other)
            mapping["sku"] = hit
            taken.add(hit)
            break

    for field, aliases in _ALIASES:
        if field in mapping:
            continue
        for alias in aliases:
            # Word-boundary containment: "costo unitario final" matches the
            # alias "costo unitario"; "descuento" must not match "cuento".
            hit = next(
                (col for col, norm in normalized
                 if col not in taken and re.search(rf"(^|\s){re.escape(alias)}(\s|$)", norm)
                 and not (field == "warehouse" and _names_a_shelf(norm))),
                None,
            )
            if hit is not None:
                mapping[field] = hit
                taken.add(hit)
                break

    return mapping


def _figure(raw) -> Optional[tuple[bool, str]]:
    """(negative, digits-and-separators) of a spreadsheet cell, or None when it is not a figure.
    Cleans what v1 always tolerated around a number: parentheses, a trailing "-", a currency
    code or symbol next to the figure ("12,50 USD", "S/ 45", "₡1.234"), spaced thousands."""
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip()
    if not text:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1].strip()
    if text.endswith("-"):
        negative, text = True, text[:-1].strip()

    # Drop whitespace-separated non-numeric tokens (a currency code: "12,50
    # USD", "S/ 45"), keeping the token that actually carries digits. Several
    # digit tokens are only accepted as space-separated thousands ("1 234 567").
    tokens = [t for t in text.split() if any(ch.isdigit() for ch in t)]
    if not tokens:
        return None
    if len(tokens) == 1:
        text = tokens[0]
    elif re.fullmatch(r"\d{1,3}", tokens[0]) and all(re.fullmatch(r"\d{3}", t) for t in tokens[1:]):
        text = "".join(tokens)
    else:
        return None

    text = _GLUED_SYMBOLS.sub("", text)
    if text.startswith("-"):
        negative, text = True, text[1:]
    # A letter still glued to the figure means this was never a number.
    if not text or re.search(r"[^\d.,]", text):
        return None
    return negative, text


_V1_COMMA_DECIMAL = re.compile(r",\d{1,2}(?!\d)|,\d{4,}")


def _decimal_mark(raw) -> Optional[str]:
    """The decimal mark one cell proves ("comma" / "dot"), by the contract's reading of the figure.
    A cell the contract cannot read as a number (malformed grouping, "1 234,5") keeps v1's rule:
    a comma followed by one, two or four-plus digits is a decimal comma."""
    figure = _figure(raw)
    if figure is not None:
        try:
            formats.parse_number(figure[1])
        except FormatError:
            figure = None
    if figure is None:
        return "comma" if _V1_COMMA_DECIMAL.search(str(raw)) else None
    return formats.detect_number_format([figure[1]]).decimal


def has_decimal_comma(samples: list[str]) -> bool:
    """
    Does this file write decimals with a comma? True as soon as one cell has a
    comma followed by anything other than a 3-digit group ("12,5", "1.234,56"),
    which no thousands separator ever produces.

    Deciding this once per FILE instead of per cell is what keeps "1,250" from
    being read as 1.25 in a file that means 1250 — the ambiguous cell inherits
    the answer its unambiguous neighbours already gave.

    The per-cell verdict is the contract's (`formats.detect_number_format`); a
    cell only counts when it actually carries a comma.
    """
    for raw in samples:
        if not raw or "," not in str(raw):
            continue
        if _decimal_mark(raw) == "comma":
            return True
    return False


def dot_is_ambiguous(samples: list[str]) -> list[str]:
    """Cells whose dot could be a thousands separator or a decimal point, when
    the file itself does not settle it. Empty list means there is no question.

    `has_decimal_comma` only ever detected a decimal COMMA; there was no mirror
    rule for dot-as-thousands, so `["1.250", "980", "12.500"]` imported as 1.25
    and 12.5 — no row errors, the wizard said "1,200 products imported", and
    the whole catalogue dropped to PEDIR_YA with the stock divided by a
    thousand (stability 11.2). Measured against the real module, not
    inferred.

    Two things settle the question and leave nothing to ask:
      * a decimal COMMA anywhere ("3,50") — then the dot is thousands;
      * a dot followed by one or two digits ("3.50") — then the dot is a
        decimal point, and "1.250" really is 1.25.

    Otherwise the answer is the user's to give. Returning the offending cells
    rather than a boolean is deliberate: the question the wizard asks has to
    quote the file ("does 1.250 mean 1,250 or 1.25?"), because that is the only
    form a person can answer without knowing what a thousands separator is.
    A cell is ambiguous when the contract's detector asks `contract.ask.dot_thousands`
    for it (`formats.detect_number_format`).
    """
    text_samples = [str(x) for x in samples if x not in (None, "")]
    if has_decimal_comma(text_samples):
        return []
    figures = [(t, _figure(t)) for t in text_samples]
    if any(f and _decimal_mark(t) == "dot" for t, f in figures):
        return []
    seen: list[str] = []
    for t, figure in figures:
        asks = figure and formats.detect_number_format([figure[1]]).ask == "contract.ask.dot_thousands"
        if asks and t not in seen:
            seen.append(t)
        if len(seen) >= 5:
            break
    return seen


def parse_number(raw, decimal_comma: Optional[bool] = None,
                 thousands_dot: Optional[bool] = None) -> Optional[float]:
    """
    Read a spreadsheet cell as a number, or None when it is not one.

    Handles: plain "120", money "₡ 1.234,56" / "$1,234.56", spaced thousands
    "1 234", accounting negatives "(50)", and the trailing "-" some ERPs
    append. `decimal_comma` overrides the per-cell guess with the file-level
    verdict from has_decimal_comma().

    `thousands_dot` is the answer to the question `dot_is_ambiguous` asks: True
    means "1.250" is 1250 in this file. It is only ever set from a person's
    reply in the import wizard — the parser does not guess it, because guessing
    it wrong divides a whole catalogue by a thousand and reports success.

    The cell is cleaned here (sign, parentheses, a currency code or symbol next
    to the figure); the figure itself is read by the contract's parser
    (`formats.parse_number`), so one rule decides what "1.250" and "1,250" mean.
    """
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    figure = _figure(raw)
    if figure is None:
        return None
    negative, text = figure

    # An explicit answer picks the preferred reading and never makes a cell v1 could read
    # unreadable: comma mode (decimal_comma=True / thousands_dot=True) tries the comma as the
    # decimal mark first and falls back to the contract's per-cell reading; decimal_comma=False
    # drops commas as thousands when the cell has no dot ("1,5" is 15) and reads a cell with both
    # separators by position ("1.234,56").
    if decimal_comma is False and not thousands_dot:
        marks = ("auto",)
        if "." not in text:
            text = text.replace(",", "")
    elif decimal_comma or thousands_dot:
        marks = ("comma", "auto")
    else:
        marks = ("auto",)
    value = None
    for mark in marks:
        try:
            value = formats.parse_number(text, decimal=mark)
        except FormatError:
            continue
        break
    if value is None:
        return None
    return -value if negative else value


def apply_mapping(row: dict, mapping: dict[str, str]) -> dict:
    """
    Rewrite one source row into canonical field names, dropping blank cells.
    Values are returned as read — parsing/validation stays with the caller.
    """
    out: dict = {}
    for field, source_col in mapping.items():
        if field not in CANONICAL_FIELDS:
            continue
        value = row.get(source_col)
        if value is None:
            continue
        # Excel hands us numbers, and a code column with one blank cell comes
        # back as float — str() would then turn the product code 12345 into
        # "12345.0" and create a second, wrong SKU.
        if isinstance(value, float) and not isinstance(value, bool) and value.is_integer():
            text = str(int(value))
        else:
            text = str(value).strip()
        if not text:
            continue
        out[field] = text
    return out


# -- Per-load choices (shown with their default in the preview) -----------------

ABSENT_KEEP = "keep"          # a SKU the file does not list keeps its stock (default)
ABSENT_ZERO = "zero"          # ... or goes to 0 in the warehouses the file covers
DUPLICATES_LAST = "last"      # repeated (SKU, warehouse) rows: the later values win (default)
DUPLICATES_SUM = "sum"        # ... or the stock of the repeated rows (lots) is added up
ABSENT_MODES = (ABSENT_KEEP, ABSENT_ZERO)
DUPLICATE_MODES = (DUPLICATES_LAST, DUPLICATES_SUM)


def collapse_duplicates(rows: list[dict], mode: str = DUPLICATES_LAST) -> tuple[list[dict], int]:
    """Collapse rows that repeat a (sku, warehouse); returns (rows, repeated).

    Field by field the later row wins (one row often carries the cost, another
    the count). With `sum`, `current_stock` is ALSO added up across the repeats:
    a file with one row per lot is one stock figure per product, not the last
    lot's. `repeated` counts the rows folded away, the number the preview shows
    for either choice."""
    out: dict[tuple, dict] = {}
    repeated = 0
    for r in rows:
        key = (r["sku"], r.get("warehouse"))
        kept = out.get(key)
        if kept is None:
            out[key] = dict(r)
            continue
        repeated += 1
        total = None
        if (mode == DUPLICATES_SUM and kept.get("current_stock") is not None
                and r.get("current_stock") is not None):
            total = kept["current_stock"] + r["current_stock"]
        kept.update(r)
        if total is not None:
            kept["current_stock"] = total
    return list(out.values()), repeated


def absent_pairs(existing: set, file_rows: list[dict], default_warehouse: str,
                 in_scope=None, named_skus=()) -> list[tuple]:
    """(sku, warehouse) pairs on file that the file does not list, restricted to
    the warehouses the file covers (a sheet for "Norte" never touches "Sur").

    `named_skus` are SKUs the file names but whose row could not be used (bad
    number, missing stock): they are NOT absent, whatever warehouse they are in.
    `in_scope(warehouse) -> bool` narrows it for a warehouse-scoped caller."""
    named = set(named_skus)
    listed = {(r["sku"], r.get("warehouse") or default_warehouse) for r in file_rows}
    covered = {wh for _sku, wh in listed}
    return sorted(
        (sku, wh) for sku, wh in existing
        if wh in covered and (sku, wh) not in listed and sku not in named
        and (in_scope is None or in_scope(wh)))
