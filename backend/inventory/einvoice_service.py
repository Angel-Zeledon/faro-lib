"""Supplier electronic invoices as the reception of a purchase order.

A person uploads the XML a supplier sent (Mexico CFDI, Brazil NF-e, Chile DTE).
StockAI reads it (`einvoice_parse.py`), works out WHICH supplier, WHICH open
order and WHICH SKUs it is about, and shows a DRAFT reception: what arrived,
at what invoiced price, and how that differs from what was ordered. Nothing
moves until a person confirms. Confirming books the reception through the one
existing path (`reception_service.receive_po`: the same over-reception refusal,
the same stock / snapshot / lead-time effects, all or nothing) and then records
the invoiced unit price on the order line, which is the history
`cost_alerts.py` reads for supplier price inflation.

Nothing is guessed silently:

* a supplier matched by NAME (no tax id on file) is marked `needs_confirmation`
  and learns its tax id only when a person confirms;
* a SKU matched by description carries its confidence and `needs_review`;
* an order picked as "best fit" says so; the alternatives are listed and the
  person may choose another one at confirmation;
* lines that match nothing stay in the draft as unmatched and are NOT received.

The draft is recomputed from the stored parsed document against the CURRENT
state of the orders every time it is read, so it never shows stale pending
quantities. The same invoice cannot be taken in twice (file hash and the
document's own identity are both unique per tenant).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Optional

from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.inventory import einvoice_parse as parse
from backend.inventory import reception_service as rec_svc
from backend.inventory.reception_service import RECEIVABLE_STATES, _ORDERED
from backend.inventory.roi_service import format_po_number

log = logging.getLogger(__name__)

MAX_FILES = 20
SUPPLIER_NAME_THRESHOLD = 0.88
SKU_DESCRIPTION_THRESHOLD = 0.82
SKU_REVIEW_BELOW = 0.93
PRICE_TOLERANCE = 0.005          # 0.5 %: rounding in the invoice, not a price change
QTY_EPS = 1e-9


# ── Normalisation (pure) ─────────────────────────────────────────────────────

def _fold(text: Optional[str]) -> str:
    s = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_LEGAL = re.compile(
    r"\b(s a de c v|sa de cv|s de rl de cv|sapi de cv|s a p i|sa|s a|srl|s r l|ltda|"
    r"limitada|spa|s p a|eirl|eireli|me|epp|inc|llc|ltd|corp|cia|sas|s a s)\b")


def _name_key(name: Optional[str]) -> str:
    return re.sub(r"\s+", " ", _LEGAL.sub(" ", _fold(name))).strip()


def tax_key(tax_id: Optional[str]) -> str:
    """RFC / CNPJ / RUT compared without dots, dashes or spaces."""
    return re.sub(r"[^0-9A-Za-z]", "", tax_id or "").upper()


def code_key(code: Optional[str]) -> str:
    return re.sub(r"[^0-9a-z]", "", (code or "").lower())


def similarity(a: Optional[str], b: Optional[str]) -> float:
    fa, fb = _fold(a), _fold(b)
    if not fa or not fb:
        return 0.0
    ratio = SequenceMatcher(None, fa, fb).ratio()
    ta, tb = set(fa.split()), set(fb.split())
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(small) >= 2 and small <= big:
        ratio = max(ratio, 0.9)       # one description contains the other
    return ratio


# ── Matching (pure) ──────────────────────────────────────────────────────────

def match_supplier(issuer: dict, suppliers: list[dict]) -> Optional[dict]:
    """The supplier an invoice's issuer is. Tax id first (exact, certain); else
    the closest name, which always needs a person's confirmation."""
    key = tax_key(issuer.get("tax_id"))
    if key:
        for s in suppliers:
            if tax_key(s.get("tax_id")) == key:
                return {"supplier_id": s["id"], "name": s["name"], "method": "tax_id",
                        "confidence": 1.0, "needs_confirmation": False}
    nk = _name_key(issuer.get("name"))
    if not nk:
        return None
    best, best_score = None, 0.0
    for s in suppliers:
        score = SequenceMatcher(None, nk, _name_key(s["name"])).ratio()
        if score > best_score:
            best, best_score = s, score
    if best is not None and best_score >= SUPPLIER_NAME_THRESHOLD:
        return {"supplier_id": best["id"], "name": best["name"], "method": "name",
                "confidence": round(best_score, 3), "needs_confirmation": True}
    return None


def resolve_sku(line: dict, pool: list[dict]) -> Optional[dict]:
    """The pool entry (`{sku, display_name, barcode, ...}`) an invoice line is.
    Supplier code against our SKU or barcode first (certain), then description."""
    ck = code_key(line.get("code"))
    if ck:
        for p in pool:
            if ck == code_key(p["sku"]) or (p.get("barcode") and ck == code_key(p["barcode"])):
                return {"entry": p, "method": "code", "confidence": 1.0}
    desc = line.get("description")
    scored = sorted(
        ((similarity(desc, p.get("display_name")), p) for p in pool
         if p.get("display_name")),
        key=lambda t: t[0], reverse=True,
    )
    if scored and scored[0][0] >= SKU_DESCRIPTION_THRESHOLD:
        # An ambiguous description (two SKUs about equally close) is not a match.
        if len(scored) > 1 and scored[1][1]["sku"] != scored[0][1]["sku"] \
                and scored[0][0] - scored[1][0] < 0.04:
            return None
        return {"entry": scored[0][1], "method": "description",
                "confidence": round(scored[0][0], 3)}
    return None


def price_status(invoiced: Optional[float], ordered: Optional[float]) -> tuple[str, Optional[float]]:
    """('same'|'above'|'below'|'unknown', relative difference).

    A zero or negative invoiced price is a bonus unit or a discount line, not a
    price: it is never compared (it would be booked as the line's new cost)."""
    if invoiced is None or ordered is None or ordered <= 0 or invoiced <= 0:
        return "unknown", None
    pct = (invoiced - ordered) / ordered
    if abs(pct) <= PRICE_TOLERANCE:
        return "same", pct
    return ("above" if pct > 0 else "below"), pct


def qty_status(invoiced: float, pending: float) -> str:
    if abs(invoiced - pending) <= QTY_EPS:
        return "exact"
    return "short" if invoiced < pending else "over"


# ── Loading ──────────────────────────────────────────────────────────────────

def _open_orders(tenant_id: str, allowed: Optional[set[str]]) -> list[dict]:
    pos = query(
        """SELECT id, po_number, generated_at, destination_warehouse, reception_status
           FROM inventory_po_log
           WHERE tenant_id = %s AND cancelled_at IS NULL
             AND reception_status = ANY(%s)
           ORDER BY generated_at DESC""",
        (tenant_id, list(RECEIVABLE_STATES)),
    )
    if allowed is not None:
        pos = [p for p in pos if p["id"] in allowed]
    if not pos:
        return []
    items = query(
        """SELECT i.id, i.po_log_id, i.sku, i.display_name, i.supplier, i.supplier_id,
                  i.final_qty, i.received_qty, i.unit_cost, i.currency, i.fx_rate,
                  s.barcode
           FROM inventory_po_items i
           LEFT JOIN (SELECT sku, MAX(barcode) AS barcode FROM inventory_stock
                      WHERE tenant_id = %s GROUP BY sku) s ON s.sku = i.sku
           WHERE i.tenant_id = %s AND i.po_log_id = ANY(%s) AND i.status = ANY(%s)""",
        (tenant_id, tenant_id, [p["id"] for p in pos], list(_ORDERED)),
    )
    by_po: dict[str, list[dict]] = {}
    for it in items:
        by_po.setdefault(it["po_log_id"], []).append(it)
    for p in pos:
        p["items"] = by_po.get(p["id"], [])
        p["reference"] = format_po_number(p.get("po_number"), p["id"])
    return [p for p in pos if p["items"]]


def _item_of_supplier(item: dict, sup: Optional[dict]) -> bool:
    if sup is None:
        return True
    if item.get("supplier_id") and item["supplier_id"] == sup["supplier_id"]:
        return True
    return (item.get("supplier") or "").strip().lower() == (sup["name"] or "").strip().lower()


def _fit(invoice: dict, items: list[dict]) -> int:
    pool = [{"sku": i["sku"], "display_name": i["display_name"], "barcode": i.get("barcode")}
            for i in items]
    return sum(1 for ln in invoice["lines"] if resolve_sku(ln, pool))


# ── The draft ────────────────────────────────────────────────────────────────

def build_draft(tenant_id: str, invoice: dict, *, allowed: Optional[set[str]] = None,
                po_log_id: Optional[str] = None) -> dict:
    """The draft reception for a parsed invoice, against the orders as they are
    NOW. `po_log_id` is the person's choice and beats the automatic one."""
    suppliers = query(
        "SELECT id, name, tax_id FROM suppliers WHERE tenant_id = %s AND active = TRUE",
        (tenant_id,),
    )
    sup = match_supplier(invoice["supplier"], suppliers)
    orders = _open_orders(tenant_id, allowed)
    mine = [p for p in orders if any(_item_of_supplier(i, sup) for i in p["items"])] \
        if sup else []

    chosen: Optional[dict] = None
    method: Optional[str] = None
    if po_log_id:
        chosen = next((p for p in orders if p["id"] == po_log_id), None)
        if chosen is None:
            raise AppError("einvoice_po_not_open",
                           "That order is not open for reception",
                           status_code=409, params={"po_log_id": po_log_id})
        method = "chosen"
    else:
        wanted = parse.reference_numbers(invoice.get("references") or [])
        if wanted:
            pool_pos = mine if sup else orders
            for p in pool_pos:
                if p.get("po_number") in wanted:
                    chosen, method = p, "reference"
                    break
        if chosen is None and mine:
            scored = sorted(
                ((_fit(invoice, [i for i in p["items"] if _item_of_supplier(i, sup)]), p)
                 for p in mine),
                key=lambda t: (t[0], t[1]["generated_at"]), reverse=True,
            )
            if scored and scored[0][0] > 0:
                chosen, method = scored[0][1], "best_fit"

    if chosen is not None and sup is None:
        # Supplier unknown by tax id / name but the order was named: its
        # supplier is the order's own.
        names = [i["supplier"] for i in chosen["items"] if i.get("supplier")]
        if names:
            row = next((s for s in suppliers
                        if s["name"].strip().lower() == names[0].strip().lower()), None)
            if row:
                sup = {"supplier_id": row["id"], "name": row["name"], "method": "order",
                       "confidence": 1.0, "needs_confirmation": True}

    candidates = []
    for p in mine:
        candidates.append({
            "po_log_id": p["id"], "reference": p["reference"],
            "generated_at": p["generated_at"].isoformat() if p.get("generated_at") else None,
            "matched_lines": _fit(invoice, [i for i in p["items"] if _item_of_supplier(i, sup)]),
            "selected": chosen is not None and p["id"] == chosen["id"],
        })
    candidates.sort(key=lambda c: c["matched_lines"], reverse=True)

    po_items = [i for i in chosen["items"] if _item_of_supplier(i, sup)] if chosen else []
    pool = [{"sku": i["sku"], "display_name": i["display_name"], "barcode": i.get("barcode"),
             "item": i} for i in po_items]
    by_sku: dict[str, list[dict]] = {}
    for i in po_items:
        by_sku.setdefault(i["sku"], []).append(i)

    lines: list[dict] = []
    for ln in invoice["lines"]:
        out = {
            "line_no": ln["line_no"], "code": ln.get("code"),
            "description": ln.get("description"), "unit": ln.get("unit"),
            "invoiced_qty": ln.get("qty"), "invoiced_unit_price": ln.get("unit_price"),
            "line_total": ln.get("line_total"),
            "sku": None, "po_item_id": None, "match_method": None, "match_confidence": None,
            "needs_review": False, "po_ordered": None, "po_pending": None,
            "po_unit_cost": None, "qty_status": None, "qty_diff": None,
            "price_status": None, "price_diff_pct": None, "receivable": False,
            "unmatched_reason": None,
        }
        if not chosen:
            out["unmatched_reason"] = "no_order"
        else:
            hit = resolve_sku(ln, [{k: v for k, v in p.items() if k != "item"} for p in pool]) \
                if pool else None
            if not hit:
                out["unmatched_reason"] = "not_in_order"
            else:
                sku = hit["entry"]["sku"]
                out.update(sku=sku, match_method=hit["method"],
                           match_confidence=hit["confidence"],
                           needs_review=hit["method"] == "description"
                           and hit["confidence"] < SKU_REVIEW_BELOW)
                rows = by_sku[sku]
                if len(rows) > 1:
                    out["unmatched_reason"] = "several_warehouses"
                else:
                    it = rows[0]
                    ordered_qty = float(it["final_qty"] or 0)
                    pending = max(0.0, ordered_qty - float(it["received_qty"] or 0))
                    out.update(po_item_id=it["id"], po_ordered=ordered_qty, po_pending=pending,
                               po_unit_cost=it["unit_cost"])
                    qty = float(ln.get("qty") or 0)
                    out["qty_status"] = qty_status(qty, pending)
                    out["qty_diff"] = qty - pending
                    comparable = (it.get("currency") is None
                                  or it["currency"].upper() == (invoice.get("currency") or "").upper())
                    if comparable:
                        st, pct = price_status(ln.get("unit_price"), it.get("unit_cost"))
                    else:
                        st, pct = "not_comparable", None
                    out["price_status"], out["price_diff_pct"] = st, pct
                    out["receivable"] = True
        lines.append(out)

    matched = [l for l in lines if l["receivable"]]
    summary = {
        "lines": len(lines),
        "matched": len(matched),
        "unmatched": len(lines) - len(matched),
        "qty_short": sum(1 for l in matched if l["qty_status"] == "short"),
        "qty_over": sum(1 for l in matched if l["qty_status"] == "over"),
        "price_above": sum(1 for l in matched if l["price_status"] == "above"),
        "price_below": sum(1 for l in matched if l["price_status"] == "below"),
        "needs_review": sum(1 for l in lines if l["needs_review"]),
    }
    return {
        "invoice": {k: invoice.get(k) for k in
                    ("format", "invoice_number", "issue_date", "currency", "total")}
                   | {"supplier_tax_id": invoice["supplier"].get("tax_id"),
                      "supplier_name": invoice["supplier"].get("name"),
                      "references": invoice.get("references") or []},
        "supplier": sup,
        "po": ({"po_log_id": chosen["id"], "reference": chosen["reference"],
                "method": method,
                "needs_confirmation": method != "reference" or sup is None
                or bool(sup and sup["needs_confirmation"])}
               if chosen else None),
        "candidates": candidates[:5],
        "lines": lines,
        "summary": summary,
        "can_confirm": bool(chosen and matched),
    }


# ── Import ───────────────────────────────────────────────────────────────────

def _insert(tenant_id: str, user_id: str, inv: dict, sha: str) -> str:
    row = query_one(
        """INSERT INTO supplier_invoices
               (tenant_id, format, file_sha256, document_key, invoice_number,
                supplier_tax_id, supplier_name, issue_date, currency, total,
                parsed, created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
           ON CONFLICT DO NOTHING
           RETURNING id""",
        (tenant_id, inv["format"], sha, inv["document_key"], inv["invoice_number"],
         inv["supplier"].get("tax_id"), inv["supplier"].get("name"), inv["issue_date"],
         inv["currency"], inv["total"], _json(inv), user_id),
    )
    if row:
        return row["id"]
    dup = query_one(
        """SELECT id, status FROM supplier_invoices
           WHERE tenant_id = %s AND (file_sha256 = %s OR document_key = %s)""",
        (tenant_id, sha, inv["document_key"]),
    )
    raise AppError(
        "einvoice_duplicate", "This invoice was already imported", status_code=409,
        params={"invoice_id": dup["id"] if dup else None,
                "status": dup["status"] if dup else None,
                "invoice_number": inv["invoice_number"]},
    )


def _json(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)


def import_files(tenant_id: str, user_id: str, files: list[tuple[str, bytes]]) -> list[dict]:
    """One result per invoice (or per unreadable file): `{filename, invoice_id}`
    or `{filename, error: {code, message, params}}`. One bad file never sinks
    the others."""
    if len(files) > MAX_FILES:
        raise AppError("einvoice_too_many_files", "Too many files in one upload",
                       status_code=413, params={"max": MAX_FILES})
    results: list[dict] = []
    for name, content in files:
        try:
            invoices = parse.parse_einvoice(content)
        except AppError as exc:
            results.append({"filename": name, "error": _err(exc)})
            continue
        sha_file = parse.file_sha256(content)
        for inv in invoices:
            sha = sha_file if len(invoices) == 1 else parse.file_sha256(
                (sha_file + inv["document_key"]).encode())
            try:
                results.append({"filename": name, "invoice_id": _insert(tenant_id, user_id, inv, sha),
                                "invoice_number": inv["invoice_number"]})
            except AppError as exc:
                results.append({"filename": name, "invoice_number": inv["invoice_number"],
                                "error": _err(exc)})
    return results


def _err(exc: AppError) -> dict:
    return {"code": exc.code, "message": exc.message, "params": exc.params}


# ── Read / confirm / discard ─────────────────────────────────────────────────

def _row(tenant_id: str, invoice_id: str) -> dict:
    row = query_one(
        "SELECT * FROM supplier_invoices WHERE id = %s AND tenant_id = %s",
        (invoice_id, tenant_id),
    )
    if not row:
        raise AppError("einvoice_not_found", "Invoice not found", status_code=404)
    return row


def list_invoices(tenant_id: str, status: Optional[str] = None) -> list[dict]:
    where, params = "tenant_id = %s", [tenant_id]
    if status:
        where += " AND status = %s"
        params.append(status)
    return query(
        f"""SELECT id, format, invoice_number, supplier_name, supplier_tax_id, issue_date,
                   currency, total, status, po_log_id, created_at, confirmed_at
            FROM supplier_invoices WHERE {where}
            ORDER BY created_at DESC LIMIT 200""",
        tuple(params),
    )


def get_invoice(tenant_id: str, invoice_id: str, *, allowed: Optional[set[str]] = None,
                po_log_id: Optional[str] = None) -> dict:
    row = _row(tenant_id, invoice_id)
    base = {"id": row["id"], "status": row["status"], "created_at": row["created_at"],
            "confirmed_at": row["confirmed_at"], "po_log_id": row["po_log_id"],
            "applied": row["applied"]}
    if row["status"] == "confirmed":
        # History: the document and what was applied. No live matching.
        parsed = row["parsed"]
        return base | {"invoice": {
            "format": row["format"], "invoice_number": row["invoice_number"],
            "issue_date": row["issue_date"], "currency": row["currency"],
            "total": row["total"], "supplier_tax_id": row["supplier_tax_id"],
            "supplier_name": row["supplier_name"],
            "references": parsed.get("references") or []},
            "lines": parsed["lines"], "can_confirm": False}
    return base | build_draft(tenant_id, row["parsed"], allowed=allowed, po_log_id=po_log_id)


def discard(tenant_id: str, invoice_id: str) -> None:
    row = _row(tenant_id, invoice_id)
    if row["status"] != "draft":
        raise AppError("einvoice_already_confirmed",
                       "A confirmed invoice is part of the reception history",
                       status_code=409)
    execute("DELETE FROM supplier_invoices WHERE id = %s AND tenant_id = %s AND status = 'draft'",
            (invoice_id, tenant_id))


def confirm(tenant_id: str, user_id: str, invoice_id: str, *,
            allowed: Optional[set[str]] = None, po_log_id: Optional[str] = None,
            received: Optional[dict[int, float]] = None) -> dict:
    """Book the reception the draft describes. `received` overrides the invoiced
    quantity of a line (by line number) when what arrived differs from the paper."""
    row = _row(tenant_id, invoice_id)
    if row["status"] != "draft":
        raise AppError("einvoice_already_confirmed", "This invoice was already confirmed",
                       status_code=409)
    draft = build_draft(tenant_id, row["parsed"], allowed=allowed, po_log_id=po_log_id)
    if not draft["po"]:
        raise AppError("einvoice_no_po", "No open order matches this invoice; choose one",
                       status_code=422)
    receivable = [l for l in draft["lines"] if l["receivable"]]
    if not receivable:
        raise AppError("einvoice_no_matched_lines",
                       "No invoice line matches a line of the order", status_code=422)

    qty_by_sku: dict[str, float] = {}
    for l in receivable:
        qty = float(l["invoiced_qty"] or 0)
        if received is not None and l["line_no"] in received:
            qty = float(received[l["line_no"]])
        if qty < 0:
            raise AppError("reception_negative_qty",
                           f"Negative received quantity for '{l['sku']}'",
                           params={"sku": l["sku"]})
        qty_by_sku[l["sku"]] = qty_by_sku.get(l["sku"], 0.0) + qty
    reception_lines = [{"sku": s, "received_qty": q} for s, q in qty_by_sku.items() if q > 0]
    if not reception_lines:
        raise AppError("einvoice_no_matched_lines",
                       "Nothing to receive: every quantity is zero", status_code=422)

    po = draft["po"]["po_log_id"]
    # Claim the invoice first: two people confirming at once must book one
    # reception, not two.
    claimed = query_one(
        """UPDATE supplier_invoices
           SET status = 'confirmed', confirmed_by = %s, confirmed_at = NOW(), po_log_id = %s
           WHERE id = %s AND tenant_id = %s AND status = 'draft' RETURNING id""",
        (user_id, po, invoice_id, tenant_id),
    )
    if not claimed:
        raise AppError("einvoice_already_confirmed", "This invoice was already confirmed",
                       status_code=409)
    try:
        result = rec_svc.receive_po(tenant_id, po, user_id, lines=reception_lines)
    except BaseException:
        execute(
            """UPDATE supplier_invoices
               SET status = 'draft', confirmed_by = NULL, confirmed_at = NULL, po_log_id = NULL
               WHERE id = %s AND tenant_id = %s""",
            (invoice_id, tenant_id),
        )
        raise

    prices, learned = _record_prices_and_supplier(
        tenant_id, invoice_id, po, draft, receivable, qty_by_sku)
    return {
        "invoice_id": invoice_id,
        "po_log_id": po,
        "reference": draft["po"]["reference"],
        "reception_status": result["reception_status"],
        "received": reception_lines,
        "prices_recorded": prices,
        "supplier_tax_id_learned": learned,
        "invoice_number": draft["invoice"]["invoice_number"],
        "supplier": (draft["supplier"] or {}).get("name"),
        "warehouse": (rec_svc.get_po(tenant_id, po) or {}).get("destination_warehouse"),
    }


def _record_prices_and_supplier(tenant_id: str, invoice_id: str, po: str, draft: dict,
                                receivable: list[dict], qty_by_sku: dict[str, float]):
    """The invoiced unit price becomes the order line's cost (the history
    `cost_alerts` reads), only for a line that really received units, whose
    price differs beyond rounding and is in the line's own currency."""
    weighted: dict[str, list[float]] = {}
    for l in receivable:
        if qty_by_sku.get(l["sku"], 0) <= 0 or l["invoiced_unit_price"] is None:
            continue
        if l["price_status"] not in ("above", "below"):
            continue
        q = float(l["invoiced_qty"] or 0) or 1.0
        weighted.setdefault(l["po_item_id"], []).append((q, float(l["invoiced_unit_price"])))
    prices: list[dict] = []
    learned = False
    with transaction() as conn:
        for l in receivable:
            pairs = weighted.get(l["po_item_id"])
            if not pairs:
                continue
            total_q = sum(q for q, _ in pairs)
            new_cost = round(sum(q * p for q, p in pairs) / total_q, 6)
            execute(
                """UPDATE inventory_po_items SET unit_cost = %s
                   WHERE id = %s AND tenant_id = %s AND fx_rate IS NULL""",
                (new_cost, l["po_item_id"], tenant_id), conn=conn,
            )
            prices.append({"sku": l["sku"], "from": l["po_unit_cost"], "to": new_cost})
            weighted.pop(l["po_item_id"], None)
        sup = draft["supplier"]
        tax = draft["invoice"].get("supplier_tax_id")
        if sup and tax:
            before = query_one(
                "SELECT tax_id FROM suppliers WHERE id = %s AND tenant_id = %s",
                (sup["supplier_id"], tenant_id), conn=conn)
            if before and not (before["tax_id"] or "").strip():
                execute("UPDATE suppliers SET tax_id = %s WHERE id = %s AND tenant_id = %s",
                        (tax, sup["supplier_id"], tenant_id), conn=conn)
                learned = True
        execute(
            """UPDATE supplier_invoices SET supplier_id = %s, applied = %s::jsonb
               WHERE id = %s AND tenant_id = %s""",
            (sup["supplier_id"] if sup else None,
             _json({"prices": prices, "supplier_tax_id_learned": learned}),
             invoice_id, tenant_id), conn=conn,
        )
    return prices, learned
