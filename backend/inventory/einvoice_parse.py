"""Read a supplier's electronic invoice (XML) into one neutral shape.

Three national formats, one output:

* Mexico   CFDI 4.0 / 3.3   `Comprobante` (Emisor RFC, Conceptos/Concepto)
* Brazil   NF-e             `nfeProc/NFe/infNFe` (emit CNPJ, det/prod)
* Chile    DTE              `DTE/Documento` (Emisor RUTEmisor, Detalle)

The XML comes from strangers (a supplier, an e-mail attachment), so this module
is deliberately dumb and hostile-input-first:

* No DTD, no entity, ever. The text is scanned for `<!DOCTYPE` / `<!ENTITY`
  BEFORE parsing and refused: a legitimate fiscal document never carries one,
  and without a DTD the stdlib parser cannot expand an entity (XXE, billion
  laughs and quadratic blow-up all need one). Same rule as `auth/saml`.
* Nothing is executed or fetched. Namespaces are ignored (matched by local
  name), because the three schemas version their namespaces freely.
* Sizes are bounded by the caller (`MAX_XML_BYTES`) before this runs.

Pure: no database, no pandas. Everything wrong raises `AppError` with a code.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from typing import Any, Iterable, Optional

from backend.errors import AppError

MAX_XML_BYTES = 5 * 1024 * 1024

_XML_DECL = re.compile(r"^\s*<\?xml[^>]*\?>", re.IGNORECASE)

# DTE document types we take: 33 invoice, 34 exempt invoice, 52 dispatch guide
# (a goods-received document). Credit/debit notes and the rest are refused.
_DTE_ACCEPTED = {"33", "34", "52"}


def _fail(code: str, message: str, **params: Any) -> AppError:
    return AppError(code, message, status_code=422, params=params)


# ── Safe XML load ────────────────────────────────────────────────────────────

def _decode(content: bytes) -> str:
    if not content or not content.strip():
        raise _fail("einvoice_empty_file", "The file is empty")
    if b"\x00" in content:
        # UTF-16/32 would hide a DOCTYPE from the scan below; fiscal XML is
        # UTF-8 or ISO-8859-1 in all three countries.
        raise _fail("einvoice_unsafe_xml", "The file is not UTF-8 / ISO-8859-1 XML")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    return text


def _load(content: bytes) -> ET.Element:
    text = _decode(content)
    low = text.lower()
    if "<!doctype" in low or "<!entity" in low:
        raise _fail("einvoice_unsafe_xml",
                    "The file declares a DTD or entities, which fiscal documents never do")
    # A str with an encoding declaration is refused by ElementTree; the text is
    # already decoded, so the declaration is dropped.
    text = _XML_DECL.sub("", text, count=1)
    try:
        return ET.fromstring(text)
    except ET.ParseError:
        raise _fail("einvoice_malformed_xml", "The file is not well-formed XML") from None


def _local(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _children(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el if _local(c.tag) == name]


def _child(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if el is None:
        return None
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _descendants(el: ET.Element, name: str) -> list[ET.Element]:
    return [d for d in el.iter() if _local(d.tag) == name]


def _first_desc(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if el is None:
        return None
    found = _descendants(el, name)
    return found[0] if found else None


def _text(el: Optional[ET.Element], name: str) -> Optional[str]:
    c = _child(el, name)
    if c is None or c.text is None:
        return None
    t = c.text.strip()
    return t or None


def _attr(el: Optional[ET.Element], name: str) -> Optional[str]:
    if el is None:
        return None
    for k, v in el.attrib.items():
        if _local(k) == name:
            v = (v or "").strip()
            return v or None
    return None


def _num(raw: Optional[str], what: str, *, required: bool = True) -> Optional[float]:
    if raw is None or raw == "":
        if required:
            raise _fail("einvoice_unrecognized_format",
                        f"The invoice has no {what}", field=what)
        return None
    try:
        value = float(raw.replace(",", "."))
    except ValueError:
        raise _fail("einvoice_unrecognized_format",
                    f"The invoice has an invalid number in {what}", field=what) from None
    if value != value or value in (float("inf"), float("-inf")):
        raise _fail("einvoice_unrecognized_format",
                    f"The invoice has an invalid number in {what}", field=what)
    return value


def _line(line_no: int, code: Optional[str], description: Optional[str],
          qty: Optional[float], unit_price: Optional[float], unit: Optional[str],
          total: Optional[float], order_ref: Optional[str] = None) -> dict:
    if unit_price is None and qty and total is not None:
        unit_price = total / qty
    return {
        "line_no": line_no,
        "code": code,
        "description": description,
        "qty": qty,
        "unit_price": unit_price,
        "unit": unit,
        "line_total": total,
        "order_ref": order_ref,
    }


# ── The three formats ────────────────────────────────────────────────────────

_REF_NAME = re.compile(r"(orden|pedido|compra|order|purchase|ped|oc)", re.IGNORECASE)


MAX_REFERENCES = 200


def _addenda_refs(root: ET.Element) -> list[str]:
    """Purchase-order references buried in a CFDI Addenda (free-form per buyer):
    the text and attributes of any element whose name mentions an order.

    One pass over the tree, in document order, tracking whether the walk is
    inside an Addenda. (Walking each Addenda's subtree separately is quadratic
    when Addenda nest, which a 5 MB file can make take hours.)"""
    out: list[str] = []
    stack: list[tuple[ET.Element, bool]] = [(root, False)]
    while stack and len(out) < MAX_REFERENCES:
        el, inside = stack.pop()
        inside = inside or _local(el.tag) == "Addenda"
        if inside:
            name = _local(el.tag)
            if _REF_NAME.search(name) and el.text and el.text.strip():
                out.append(el.text.strip())
            for k, v in el.attrib.items():
                if _REF_NAME.search(_local(k)) and v and v.strip():
                    out.append(v.strip())
        stack.extend((c, inside) for c in reversed(list(el)))
    return out[:MAX_REFERENCES]


def _parse_cfdi(root: ET.Element) -> list[dict]:
    kind = (_attr(root, "TipoDeComprobante") or "").upper()
    if kind and kind != "I":
        raise _fail("einvoice_unsupported_document_type",
                    "Only invoices (ingreso) can be imported", document_type=kind)
    emisor = _child(root, "Emisor")
    tax_id = _attr(emisor, "Rfc")
    if not tax_id:
        raise _fail("einvoice_unrecognized_format", "The invoice has no issuer", field="Emisor")
    conceptos = _child(root, "Conceptos")
    lines: list[dict] = []
    for i, c in enumerate(_children(conceptos, "Concepto") if conceptos is not None else [], 1):
        code = _attr(c, "NoIdentificacion") or _attr(c, "ClaveProdServ")
        lines.append(_line(
            i, code, _attr(c, "Descripcion"),
            _num(_attr(c, "Cantidad"), "Cantidad"),
            _num(_attr(c, "ValorUnitario"), "ValorUnitario"),
            _attr(c, "Unidad") or _attr(c, "ClaveUnidad"),
            _num(_attr(c, "Importe"), "Importe", required=False),
        ))
    if not lines:
        raise _fail("einvoice_unrecognized_format", "The invoice has no lines", field="Conceptos")
    uuid = None
    stamp = _first_desc(root, "TimbreFiscalDigital")
    if stamp is not None:
        uuid = _attr(stamp, "UUID")
    serie, folio = _attr(root, "Serie") or "", _attr(root, "Folio") or ""
    number = f"{serie}{folio}".strip() or None
    key = f"cfdi:{uuid.upper()}" if uuid else f"cfdi:{tax_id.upper()}:{number or ''}:{_attr(root, 'Fecha') or ''}"
    refs = _addenda_refs(root)
    return [{
        "format": "cfdi", "document_key": key, "invoice_number": number,
        "issue_date": (_attr(root, "Fecha") or "")[:10] or None,
        "currency": (_attr(root, "Moneda") or "MXN").upper(),
        "total": _num(_attr(root, "Total"), "Total", required=False),
        "supplier": {"tax_id": tax_id, "name": _attr(emisor, "Nombre")},
        "references": refs, "lines": lines,
    }]


def _parse_nfe_one(inf: ET.Element) -> dict:
    ide = _child(inf, "ide")
    fin = _text(ide, "finNFe")
    if fin and fin != "1":
        raise _fail("einvoice_unsupported_document_type",
                    "Only normal invoices (finNFe 1) can be imported", document_type=fin)
    emit = _child(inf, "emit")
    tax_id = _text(emit, "CNPJ") or _text(emit, "CPF")
    if not tax_id:
        raise _fail("einvoice_unrecognized_format", "The invoice has no issuer", field="emit")
    lines: list[dict] = []
    refs: list[str] = []
    for det in _children(inf, "det"):
        prod = _child(det, "prod")
        if prod is None:
            continue
        no = int(_attr(det, "nItem") or len(lines) + 1) if (_attr(det, "nItem") or "").isdigit() \
            else len(lines) + 1
        ped = _text(prod, "xPed")
        if ped:
            refs.append(ped)
        lines.append(_line(
            no, _text(prod, "cProd"), _text(prod, "xProd"),
            _num(_text(prod, "qCom"), "qCom"),
            _num(_text(prod, "vUnCom"), "vUnCom"),
            _text(prod, "uCom"), _num(_text(prod, "vProd"), "vProd", required=False),
            order_ref=ped,
        ))
    if not lines:
        raise _fail("einvoice_unrecognized_format", "The invoice has no lines", field="det")
    compra = _child(inf, "compra")
    for tag in ("xPed",):
        v = _text(compra, tag)
        if v:
            refs.append(v)
    chave = re.sub(r"\D", "", _attr(inf, "Id") or "")
    number = _text(ide, "nNF")
    serie = _text(ide, "serie")
    if len(chave) == 44:
        key = f"nfe:{chave}"
    else:
        key = f"nfe:{tax_id}:{serie or ''}:{number or ''}"
    total = _text(_child(_child(inf, "total"), "ICMSTot"), "vNF")
    issued = _text(ide, "dhEmi") or _text(ide, "dEmi") or ""
    return {
        "format": "nfe", "document_key": key, "invoice_number": number,
        "issue_date": issued[:10] or None, "currency": "BRL",
        "total": _num(total, "vNF", required=False),
        "supplier": {"tax_id": tax_id, "name": _text(emit, "xNome")},
        "references": refs, "lines": lines,
    }


def _parse_nfe(root: ET.Element) -> list[dict]:
    infs = _descendants(root, "infNFe")
    if not infs:
        raise _fail("einvoice_unrecognized_format", "No infNFe in the document")
    return [_parse_nfe_one(i) for i in infs]


def _parse_dte_one(doc: ET.Element) -> dict:
    enc = _child(doc, "Encabezado")
    idd = _child(enc, "IdDoc")
    tipo = _text(idd, "TipoDTE") or ""
    if tipo not in _DTE_ACCEPTED:
        raise _fail("einvoice_unsupported_document_type",
                    "Only invoices and dispatch guides can be imported", document_type=tipo)
    emisor = _child(enc, "Emisor")
    tax_id = _text(emisor, "RUTEmisor")
    if not tax_id:
        raise _fail("einvoice_unrecognized_format", "The invoice has no issuer", field="Emisor")
    folio = _text(idd, "Folio")
    lines: list[dict] = []
    for d in _children(doc, "Detalle"):
        code = None
        for cdg in _children(d, "CdgItem"):
            code = _text(cdg, "VlrCodigo")
            if code:
                break
        no = _text(d, "NroLinDet")
        lines.append(_line(
            int(no) if no and no.isdigit() else len(lines) + 1,
            code, _text(d, "NmbItem"),
            _num(_text(d, "QtyItem"), "QtyItem"),
            _num(_text(d, "PrcItem"), "PrcItem", required=False),
            _text(d, "UnmdItem"), _num(_text(d, "MontoItem"), "MontoItem", required=False),
        ))
    if not lines:
        raise _fail("einvoice_unrecognized_format", "The invoice has no lines", field="Detalle")
    refs: list[str] = []
    for r in _children(doc, "Referencia"):
        folio_ref = _text(r, "FolioRef")
        if folio_ref and _text(r, "TpoDocRef") in ("801", "802", None):
            refs.append(folio_ref)
        raz = _text(r, "RazonRef")
        if raz:
            refs.append(raz)
    totales = _child(enc, "Totales")
    key = f"dte:{re.sub(r'[^0-9Kk]', '', tax_id).upper()}:{tipo}:{folio or ''}"
    return {
        "format": "dte", "document_key": key, "invoice_number": folio,
        "issue_date": _text(idd, "FchEmis"),
        "currency": (_text(totales, "TpoMoneda") or "CLP").upper(),
        "total": _num(_text(totales, "MntTotal"), "MntTotal", required=False),
        "supplier": {"tax_id": tax_id, "name": _text(emisor, "RznSoc")},
        "references": refs, "lines": lines,
    }


def _parse_dte(root: ET.Element) -> list[dict]:
    docs = _descendants(root, "Documento")
    if not docs:
        raise _fail("einvoice_unrecognized_format", "No Documento in the document")
    return [_parse_dte_one(d) for d in docs]


def parse_einvoice(content: bytes) -> list[dict]:
    """The invoices inside one XML file (almost always one; a Chilean EnvioDTE
    or a Brazilian enviNFe can batch several). Raises AppError on anything that
    is not a supported, well-formed invoice."""
    if len(content) > MAX_XML_BYTES:
        raise AppError("einvoice_too_large", "The XML file is too large",
                       status_code=413, params={"max_mb": MAX_XML_BYTES // (1024 * 1024)})
    root = _load(content)
    name = _local(root.tag)
    if name == "Comprobante":
        return _parse_cfdi(root)
    if name in ("nfeProc", "NFe", "enviNFe", "infNFe"):
        return _parse_nfe(root)
    if name in ("DTE", "EnvioDTE", "SetDTE", "Documento"):
        return _parse_dte(root)
    raise _fail("einvoice_unrecognized_format",
                "Not a CFDI, NF-e or DTE electronic invoice", root=name[:40])


def file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def reference_numbers(refs: Iterable[str]) -> set[int]:
    """Every whole number written in the invoice's order references ("OC-000123",
    "PO 123", "Orden 45")."""
    out: set[int] = set()
    for r in refs:
        for n in re.findall(r"\d+", r or ""):
            if len(n) <= 9:
                out.add(int(n))
    return out
