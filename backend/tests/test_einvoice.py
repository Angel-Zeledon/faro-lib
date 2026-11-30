"""Supplier electronic invoices (CFDI / NF-e / DTE) as the reception of an order.

Parser (pure), hostile XML, the draft with its differences, confirmation through
the existing reception path, duplicates, permissions, tenant isolation, and the
promise that a company that never imports an invoice is untouched.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.inventory import einvoice_parse as parse
from backend.inventory import einvoice_service as svc
from tests.fixtures.planning_sessions import completed_session, tenant_of

FIXTURES = Path(__file__).parent / "fixtures" / "einvoice"
BASE = "/api/v1/inventory"


def _xml(name: str, po_number: int | None = None) -> bytes:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    return text.replace("__PO_REF__", f"OC-{po_number:06d}" if po_number else "").encode("utf-8")


def _supplier(tid: str, name: str, tax_id: str | None = None) -> str:
    sid = str(uuid.uuid4())
    execute("INSERT INTO suppliers (id, tenant_id, name, tax_id) VALUES (%s, %s, %s, %s)",
            (sid, tid, name, tax_id))
    return sid


def _po(client, headers, supplier: str, lines: list[tuple[str, float, float, str]]):
    """lines: (sku, qty, unit_cost, display_name). Returns (po_id, po_number)."""
    items = [{"sku": sku, "display_name": nm, "supplier": supplier, "signal": "PEDIR_YA",
              "recommended_qty": q, "final_qty": q, "unit_cost": c, "status": "approved"}
             for sku, q, c, nm in lines]
    r = client.post(f"{BASE}/log-po", params={"session_id": completed_session(tenant_of(headers))},
                    json={"items": items}, headers=headers)
    assert r.status_code == 201, r.text
    po_id = r.json()["data"]["id"]
    row = query_one("SELECT po_number FROM inventory_po_log WHERE id = %s", (po_id,))
    return po_id, row["po_number"]


def _upload(client, headers, *files: tuple[str, bytes]):
    return client.post(f"{BASE}/einvoices/import",
                       files=[("files", (n, b, "text/xml")) for n, b in files], headers=headers)


def _item(po_id: str, sku: str) -> dict:
    return query_one("SELECT * FROM inventory_po_items WHERE po_log_id = %s AND sku = %s", (po_id, sku))


def _stock(tid: str, sku: str):
    r = query_one("SELECT current_stock FROM inventory_stock WHERE tenant_id = %s AND sku = %s", (tid, sku))
    return float(r["current_stock"]) if r else None


def _cfdi_setup(client, headers, tid, *, tax_id=None, name="Distribuidora Azteca"):
    """A supplier, an open order of three lines, and the CFDI that answers it."""
    _supplier(tid, name, tax_id)
    po_id, po_no = _po(client, headers, name, [
        ("TOR-001", 100, 2.5, "Tornillo hexagonal 1/4 pulgada"),
        ("TUE-002", 50, 4.0, "Tuerca hexagonal 1/4 pulgada"),
        ("ARA-003", 30, 10.0, "Arandela plana"),
    ])
    r = _upload(client, headers, ("factura.xml", _xml("cfdi_40.xml", po_no)))
    assert r.status_code == 200, r.text
    res = r.json()["data"]["results"][0]
    assert "invoice_id" in res, res
    return po_id, po_no, res["invoice_id"]


# ── Parser (pure) ────────────────────────────────────────────────────────────

class TestParser:
    def test_cfdi_fields(self):
        (inv,) = parse.parse_einvoice(_xml("cfdi_40.xml", 12))
        assert inv["format"] == "cfdi"
        assert inv["document_key"] == "cfdi:6F1C2A9E-3B7D-4E58-9A0B-1D2C3E4F5A6B"
        assert inv["supplier"] == {"tax_id": "DAZ010203AB1", "name": "DISTRIBUIDORA AZTECA SA DE CV"}
        assert inv["invoice_number"] == "A1043" and inv["currency"] == "MXN"
        assert inv["total"] == 719.2
        assert [(l["code"], l["qty"], l["unit_price"]) for l in inv["lines"]] == [
            ("TOR-001", 100.0, 2.5), ("TUE-002", 40.0, 4.6), ("ZZZ-999", 9.0, 20.0)]
        assert parse.reference_numbers(inv["references"]) == {12}

    def test_nfe_fields(self):
        (inv,) = parse.parse_einvoice(_xml("nfe_br.xml", 7))
        assert inv["format"] == "nfe" and inv["currency"] == "BRL"
        assert inv["document_key"] == "nfe:35261112345678000190550010000012341000012349"
        assert inv["supplier"]["tax_id"] == "12345678000190"
        assert inv["invoice_number"] == "1234"
        assert [(l["code"], l["qty"], l["unit_price"]) for l in inv["lines"]] == [
            ("PAR-010", 200.0, 1.2), ("POR-020", 100.0, 0.8)]
        assert parse.reference_numbers(inv["references"]) == {7}

    def test_dte_fields_and_latin1_declaration(self):
        (inv,) = parse.parse_einvoice(_xml("dte_cl.xml", 9))
        assert inv["format"] == "dte" and inv["currency"] == "CLP"
        assert inv["document_key"] == "dte:761234567:33:2210"
        assert inv["supplier"] == {"tax_id": "76123456-7", "name": "Comercial Andes SpA"}
        assert [(l["code"], l["qty"], l["unit_price"]) for l in inv["lines"]] == [
            ("CLA-100", 50.0, 12.5), ("ALA-200", 25.0, 15.0)]
        assert parse.reference_numbers(inv["references"]) == {9}

    @pytest.mark.parametrize("payload", [
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b'<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4">&xxe;</cfdi:Comprobante>',
        b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
        b'<Comprobante>&b;</Comprobante>',
        b'<!doctype html><Comprobante/>',
    ])
    def test_dtd_and_entities_are_refused(self, payload):
        with pytest.raises(AppError) as e:
            parse.parse_einvoice(payload)
        assert e.value.code == "einvoice_unsafe_xml"

    def test_utf16_is_refused_not_scanned_around(self):
        evil = '<!DOCTYPE a [<!ENTITY x "y">]><Comprobante/>'.encode("utf-16")
        with pytest.raises(AppError) as e:
            parse.parse_einvoice(evil)
        assert e.value.code == "einvoice_unsafe_xml"

    @pytest.mark.parametrize("payload,code", [
        (b"", "einvoice_empty_file"),
        (b"<a><b></a>", "einvoice_malformed_xml"),
        (b"<html><body/></html>", "einvoice_unrecognized_format"),
    ])
    def test_garbage(self, payload, code):
        with pytest.raises(AppError) as e:
            parse.parse_einvoice(payload)
        assert e.value.code == code

    def test_credit_note_is_not_an_invoice(self):
        text = (FIXTURES / "cfdi_40.xml").read_text(encoding="utf-8").replace(
            'TipoDeComprobante="I"', 'TipoDeComprobante="E"')
        with pytest.raises(AppError) as e:
            parse.parse_einvoice(text.encode())
        assert e.value.code == "einvoice_unsupported_document_type"

    def test_oversize(self):
        with pytest.raises(AppError) as e:
            parse.parse_einvoice(b"x" * (parse.MAX_XML_BYTES + 1))
        assert e.value.code == "einvoice_too_large" and e.value.status_code == 413


class TestMatchingPure:
    def test_supplier_tax_id_ignores_punctuation(self):
        sups = [{"id": "s1", "name": "Otro", "tax_id": "76.123.456-7"}]
        m = svc.match_supplier({"tax_id": "76123456-7", "name": "Nada que ver"}, sups)
        assert m["supplier_id"] == "s1" and m["method"] == "tax_id" and not m["needs_confirmation"]

    def test_supplier_by_name_needs_confirmation_and_ignores_legal_suffix(self):
        sups = [{"id": "s1", "name": "Distribuidora Azteca", "tax_id": None}]
        m = svc.match_supplier({"tax_id": "DAZ010203AB1", "name": "DISTRIBUIDORA AZTECA SA DE CV"}, sups)
        assert m["method"] == "name" and m["needs_confirmation"]

    def test_unrelated_name_is_not_a_match(self):
        sups = [{"id": "s1", "name": "Ferreteria Norte", "tax_id": None}]
        assert svc.match_supplier({"tax_id": "X", "name": "Distribuidora Azteca"}, sups) is None

    def test_sku_by_code_beats_description(self):
        pool = [{"sku": "A-1", "display_name": "Tornillo"}, {"sku": "B-2", "display_name": "Tuerca"}]
        hit = svc.resolve_sku({"code": "b2", "description": "Tornillo"}, pool)
        assert hit["entry"]["sku"] == "B-2" and hit["method"] == "code"

    def test_ambiguous_description_is_no_match(self):
        pool = [{"sku": "A", "display_name": "Cable rojo 2mm"}, {"sku": "B", "display_name": "Cable rojo 2 mm"}]
        assert svc.resolve_sku({"code": None, "description": "Cable rojo 2mm"}, pool) is None

    def test_description_match_carries_confidence(self):
        pool = [{"sku": "A", "display_name": "Tornillo hexagonal 1/4 pulgada"}]
        hit = svc.resolve_sku({"code": "sin-codigo", "description": "TORNILLO HEXAGONAL 1/4 PULGADA"}, pool)
        assert hit["method"] == "description" and hit["confidence"] >= 0.9

    def test_price_and_qty_status(self):
        assert svc.price_status(2.5, 2.5) == ("same", 0.0)
        assert svc.price_status(2.51, 2.5)[0] == "same"          # 0.4 %: rounding
        assert svc.price_status(4.6, 4.0)[0] == "above"
        assert svc.price_status(3.0, 4.0)[0] == "below"
        assert svc.price_status(3.0, None)[0] == "unknown"
        assert svc.qty_status(40, 50) == "short" and svc.qty_status(60, 50) == "over"
        assert svc.qty_status(50, 50) == "exact"


# ── Flow ─────────────────────────────────────────────────────────────────────

class TestDraft:
    def test_draft_shows_differences_and_moves_nothing(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        po_id, po_no, inv_id = _cfdi_setup(client, auth_headers, tid)
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]

        assert d["po"]["po_log_id"] == po_id and d["po"]["method"] == "reference"
        assert d["supplier"]["method"] == "name" and d["supplier"]["needs_confirmation"]
        by = {l["line_no"]: l for l in d["lines"]}
        # exact quantity, same price
        assert by[1]["sku"] == "TOR-001" and by[1]["qty_status"] == "exact" and by[1]["price_status"] == "same"
        # 40 of 50 arrived, invoiced 15 % above the order's 4.0
        assert by[2]["qty_status"] == "short" and by[2]["qty_diff"] == -10
        assert by[2]["price_status"] == "above" and round(by[2]["price_diff_pct"], 3) == 0.15
        # not in the order: listed, never received
        assert by[3]["receivable"] is False and by[3]["unmatched_reason"] == "not_in_order"
        assert d["summary"] == {"lines": 3, "matched": 2, "unmatched": 1, "qty_short": 1,
                                "qty_over": 0, "price_above": 1, "price_below": 0, "needs_review": 0}
        assert d["can_confirm"] is True

        # DB: a draft changes no stock, no received quantity, no cost
        assert float(_item(po_id, "TOR-001")["received_qty"] or 0) == 0
        assert _stock(tid, "TOR-001") is None
        assert float(_item(po_id, "TUE-002")["unit_cost"]) == 4.0
        row = query_one("SELECT status, po_log_id FROM supplier_invoices WHERE id = %s", (inv_id,))
        assert row == {"status": "draft", "po_log_id": None}

    def test_supplier_matched_by_tax_id_is_certain(self, client, auth_headers, test_tenant):
        _, _, inv_id = _cfdi_setup(client, auth_headers, test_tenant["id"],
                                   tax_id="daz010203ab1", name="Un nombre distinto")
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]
        assert d["supplier"]["method"] == "tax_id" and d["supplier"]["needs_confirmation"] is False

    def test_no_reference_falls_back_to_best_fit_among_open_orders(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _supplier(tid, "Distribuidora Azteca")
        _po(client, auth_headers, "Distribuidora Azteca", [("OTRO-1", 5, 1.0, "Otra cosa")])
        good, _ = _po(client, auth_headers, "Distribuidora Azteca", [
            ("TOR-001", 100, 2.5, "Tornillo hexagonal 1/4 pulgada"),
            ("TUE-002", 50, 4.0, "Tuerca hexagonal 1/4 pulgada")])
        r = _upload(client, auth_headers, ("f.xml", _xml("cfdi_40.xml", None)))
        d = client.get(f"{BASE}/einvoices/{r.json()['data']['results'][0]['invoice_id']}",
                       headers=auth_headers).json()["data"]
        assert d["po"]["po_log_id"] == good and d["po"]["method"] == "best_fit"
        assert d["po"]["needs_confirmation"] is True
        assert len(d["candidates"]) == 2

    def test_unknown_supplier_has_no_order_and_cannot_confirm(self, client, auth_headers, test_tenant):
        r = _upload(client, auth_headers, ("f.xml", _xml("cfdi_40.xml", None)))
        inv_id = r.json()["data"]["results"][0]["invoice_id"]
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]
        assert d["supplier"] is None and d["po"] is None and d["can_confirm"] is False
        c = client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers)
        assert c.status_code == 422 and c.json()["error_code"] == "einvoice_no_po"
        assert query_one("SELECT status FROM supplier_invoices WHERE id = %s", (inv_id,))["status"] == "draft"


class TestConfirm:
    def test_confirm_books_reception_records_price_and_learns_tax_id(
            self, client, auth_headers, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        po_id, _, inv_id = _cfdi_setup(client, auth_headers, tid)
        r = client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["reception_status"] == "partial"

        # DB: reception through the normal path
        assert float(_item(po_id, "TOR-001")["received_qty"]) == 100
        assert float(_item(po_id, "TUE-002")["received_qty"]) == 40
        assert float(_item(po_id, "ARA-003")["received_qty"] or 0) == 0
        assert _stock(tid, "TOR-001") == 100 and _stock(tid, "TUE-002") == 40
        assert query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s",
                         (po_id,))["reception_status"] == "partial"
        # DB: invoiced price recorded where cost_alerts reads it; unchanged price untouched
        assert float(_item(po_id, "TUE-002")["unit_cost"]) == pytest.approx(4.6)
        assert float(_item(po_id, "TOR-001")["unit_cost"]) == 2.5
        assert data["prices_recorded"] == [{"sku": "TUE-002", "from": 4.0, "to": 4.6}]
        # DB: the invoice is history now, the supplier learned its tax id
        row = query_one("SELECT status, po_log_id, confirmed_by, applied FROM supplier_invoices WHERE id = %s",
                        (inv_id,))
        assert row["status"] == "confirmed" and row["po_log_id"] == po_id and row["confirmed_by"]
        assert row["applied"]["prices"][0]["sku"] == "TUE-002"
        assert query_one("SELECT tax_id FROM suppliers WHERE tenant_id = %s AND name = 'Distribuidora Azteca'",
                         (tid,))["tax_id"] == "DAZ010203AB1"
        # events: the reception and the invoice
        acts = {r["action"] for r in query(
            "SELECT action FROM activity_logs WHERE tenant_id = %s AND resource = %s", (tid, po_id))}
        assert {"purchase.reception_recorded", "purchase.einvoice_received"} <= acts

    def test_the_price_feeds_cost_alerts_history(self, client, auth_headers, test_tenant):
        from backend.inventory import cost_alerts
        tid = test_tenant["id"]
        _, _, inv_id = _cfdi_setup(client, auth_headers, tid)
        assert client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers).status_code == 200
        row = query_one(
            """SELECT poi.unit_cost FROM inventory_po_items poi
               JOIN inventory_po_log l ON l.id = poi.po_log_id
               WHERE poi.tenant_id = %s AND poi.sku = 'TUE-002'
                 AND l.reception_status IN ('received', 'partial')""", (tid,))
        assert float(row["unit_cost"]) == pytest.approx(4.6)
        assert hasattr(cost_alerts, "get_margin_erosion")

    def test_viewer_cannot_confirm_import_or_discard_but_can_read(
            self, client, auth_headers, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        po_id, po_no, inv_id = _cfdi_setup(client, auth_headers, tid)
        assert client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=viewer_headers).status_code == 403
        assert client.delete(f"{BASE}/einvoices/{inv_id}", headers=viewer_headers).status_code == 403
        before = query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"]
        assert _upload(client, viewer_headers, ("g.xml", _xml("nfe_br.xml", 1))).status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"] == before
        # state unchanged
        assert query_one("SELECT status FROM supplier_invoices WHERE id = %s", (inv_id,))["status"] == "draft"
        assert float(_item(po_id, "TOR-001")["received_qty"] or 0) == 0
        # a viewer reads the draft and the list
        assert client.get(f"{BASE}/einvoices/{inv_id}", headers=viewer_headers).status_code == 200
        assert client.get(f"{BASE}/einvoices", headers=viewer_headers).status_code == 200

    def test_confirming_twice_receives_once(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        po_id, _, inv_id = _cfdi_setup(client, auth_headers, tid)
        assert client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers).status_code == 200
        again = client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers)
        assert again.status_code == 409 and again.json()["error_code"] == "einvoice_already_confirmed"
        assert float(_item(po_id, "TOR-001")["received_qty"]) == 100
        assert _stock(tid, "TOR-001") == 100

    def test_over_reception_is_refused_like_any_reception_and_the_draft_survives(
            self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _supplier(tid, "Distribuidora Azteca")
        po_id, po_no = _po(client, auth_headers, "Distribuidora Azteca", [
            ("TOR-001", 60, 2.5, "Tornillo hexagonal 1/4 pulgada"),
            ("TUE-002", 50, 4.0, "Tuerca hexagonal 1/4 pulgada")])
        inv_id = _upload(client, auth_headers, ("f.xml", _xml("cfdi_40.xml", po_no))
                         ).json()["data"]["results"][0]["invoice_id"]
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]
        assert d["lines"][0]["qty_status"] == "over"          # 100 invoiced, 60 ordered
        r = client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "reception_over_pending"
        # nothing booked, invoice still a draft that can be confirmed
        assert float(_item(po_id, "TOR-001")["received_qty"] or 0) == 0
        assert _stock(tid, "TOR-001") is None
        assert query_one("SELECT status FROM supplier_invoices WHERE id = %s", (inv_id,))["status"] == "draft"
        # the person says what really arrived
        ok = client.post(f"{BASE}/einvoices/{inv_id}/confirm",
                         json={"received": [{"line_no": 1, "qty": 60}]}, headers=auth_headers)
        assert ok.status_code == 200, ok.text
        assert float(_item(po_id, "TOR-001")["received_qty"]) == 60

    def test_discard_removes_a_draft_and_never_a_confirmed_invoice(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _, _, inv_id = _cfdi_setup(client, auth_headers, tid)
        assert client.delete(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).status_code == 200
        assert query_one("SELECT 1 AS x FROM supplier_invoices WHERE id = %s", (inv_id,)) is None

        _, _, inv2 = _cfdi_setup(client, auth_headers, tid, name="Distribuidora Azteca 2")
        assert client.post(f"{BASE}/einvoices/{inv2}/confirm", json={}, headers=auth_headers).status_code == 200
        gone = client.delete(f"{BASE}/einvoices/{inv2}", headers=auth_headers)
        assert gone.status_code == 409
        assert query_one("SELECT status FROM supplier_invoices WHERE id = %s", (inv2,))["status"] == "confirmed"

    def test_same_result_as_receiving_by_hand(self, client, auth_headers, test_tenant):
        """The invoice path books exactly what the plain reception endpoint books."""
        tid = test_tenant["id"]
        _supplier(tid, "Distribuidora Azteca")
        lines = [("TOR-001", 100, 2.5, "Tornillo hexagonal 1/4 pulgada"),
                 ("TUE-002", 40, 4.6, "Tuerca hexagonal 1/4 pulgada")]
        by_hand, _ = _po(client, auth_headers, "Distribuidora Azteca", lines)
        by_xml, no = _po(client, auth_headers, "Distribuidora Azteca", lines)
        r = client.post(f"{BASE}/po/{by_hand}/receive", headers=auth_headers, json={
            "lines": [{"sku": "TOR-001", "received_qty": 100}, {"sku": "TUE-002", "received_qty": 40}]})
        assert r.status_code == 200, r.text
        inv_id = _upload(client, auth_headers, ("f.xml", _xml("cfdi_40.xml", no))
                         ).json()["data"]["results"][0]["invoice_id"]
        assert client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers).status_code == 200

        def shape(po):
            head = query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s", (po,))
            items = query("""SELECT sku, received_qty, unit_cost FROM inventory_po_items
                             WHERE po_log_id = %s ORDER BY sku""", (po,))
            return head, [(i["sku"], float(i["received_qty"]), float(i["unit_cost"])) for i in items]
        assert shape(by_hand) == shape(by_xml)
        assert _stock(tid, "TOR-001") == 200            # both receptions landed


class TestDuplicatesAndFiles:
    def test_same_invoice_twice_is_refused(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _, po_no, inv_id = _cfdi_setup(client, auth_headers, tid)
        again = _upload(client, auth_headers, ("otra-copia.xml", _xml("cfdi_40.xml", po_no)))
        res = again.json()["data"]["results"][0]
        assert res["error"]["code"] == "einvoice_duplicate"
        assert res["error"]["params"]["invoice_id"] == inv_id
        assert query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"] == 1

    def test_same_document_reformatted_is_still_a_duplicate(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _, po_no, _ = _cfdi_setup(client, auth_headers, tid)
        reformatted = _xml("cfdi_40.xml", po_no).replace(b"\n  ", b"\n        ")   # other bytes, same UUID
        res = _upload(client, auth_headers, ("x.xml", reformatted)).json()["data"]["results"][0]
        assert res["error"]["code"] == "einvoice_duplicate"
        assert query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"] == 1

    def test_a_confirmed_invoice_cannot_come_back(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _, po_no, inv_id = _cfdi_setup(client, auth_headers, tid)
        client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers)
        res = _upload(client, auth_headers, ("x.xml", _xml("cfdi_40.xml", po_no))).json()["data"]["results"][0]
        assert res["error"]["code"] == "einvoice_duplicate" and res["error"]["params"]["status"] == "confirmed"

    def test_xxe_upload_is_refused_and_nothing_is_stored(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        evil = (b'<?xml version="1.0"?><!DOCTYPE c [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
                b'<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" Total="1">&x;</cfdi:Comprobante>')
        r = _upload(client, auth_headers, ("evil.xml", evil))
        assert r.status_code == 200
        assert r.json()["data"]["results"][0]["error"]["code"] == "einvoice_unsafe_xml"
        assert query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"] == 0

    def test_one_bad_file_does_not_sink_the_others(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        r = _upload(client, auth_headers, ("bad.xml", b"<a><b></a>"), ("ok.xml", _xml("nfe_br.xml", 3)))
        res = r.json()["data"]["results"]
        assert res[0]["error"]["code"] == "einvoice_malformed_xml"
        assert "invoice_id" in res[1]
        assert query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"] == 1

    def test_oversize_file_is_refused(self, client, auth_headers, test_tenant):
        big = b"<a>" + b"x" * (parse.MAX_XML_BYTES + 10) + b"</a>"
        res = _upload(client, auth_headers, ("big.xml", big)).json()["data"]["results"][0]
        assert res["error"]["code"] == "einvoice_too_large"

    def test_too_many_files(self, client, auth_headers, test_tenant):
        files = [(f"f{i}.xml", b"<a/>") for i in range(svc.MAX_FILES + 1)]
        r = _upload(client, auth_headers, *files)
        assert r.status_code == 413 and r.json()["error_code"] == "einvoice_too_many_files"


class TestOtherFormats:
    def test_nfe_matched_by_cnpj_with_a_price_below_the_order(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _supplier(tid, "Fornecedora Paulista", tax_id="12.345.678/0001-90")
        po_id, po_no = _po(client, auth_headers, "Fornecedora Paulista", [
            ("PAR-010", 200, 1.5, "Parafuso sextavado 6mm"),
            ("POR-020", 100, 0.8, "Porca sextavada 6mm")])
        inv_id = _upload(client, auth_headers, ("nfe.xml", _xml("nfe_br.xml", po_no))
                         ).json()["data"]["results"][0]["invoice_id"]
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]
        assert d["supplier"]["method"] == "tax_id" and d["po"]["method"] == "reference"
        by = {l["sku"]: l for l in d["lines"]}
        assert by["PAR-010"]["price_status"] == "below" and by["PAR-010"]["qty_status"] == "exact"
        assert by["POR-020"]["price_status"] == "same"
        r = client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["reception_status"] == "received"
        assert float(_item(po_id, "PAR-010")["unit_cost"]) == pytest.approx(1.2)
        assert _stock(tid, "PAR-010") == 200

    def test_dte_matched_by_rut_and_lines_by_description(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _supplier(tid, "Comercial Andes", tax_id="76.123.456-7")
        po_id, po_no = _po(client, auth_headers, "Comercial Andes", [
            ("K-1", 50, 12.5, "Clavo de acero 2 pulgadas"),         # no code in common: by description
            ("K-2", 25, 15.0, "Alambre galvanizado")])
        inv_id = _upload(client, auth_headers, ("dte.xml", _xml("dte_cl.xml", po_no))
                         ).json()["data"]["results"][0]["invoice_id"]
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]
        assert d["supplier"]["method"] == "tax_id"
        assert [(l["sku"], l["match_method"]) for l in d["lines"]] == [("K-1", "description"), ("K-2", "description")]
        assert client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=auth_headers).status_code == 200
        assert float(_item(po_id, "K-2")["received_qty"]) == 25


class TestTenantIsolation:
    def test_other_tenant_sees_and_changes_nothing(self, client, auth_headers, make_tenant_user_headers, test_tenant):
        tid = test_tenant["id"]
        po_id, _, inv_id = _cfdi_setup(client, auth_headers, tid)
        other = make_tenant_user_headers(role="admin")
        assert client.get(f"{BASE}/einvoices/{inv_id}", headers=other).status_code == 404
        assert client.post(f"{BASE}/einvoices/{inv_id}/confirm", json={}, headers=other).status_code == 404
        assert client.delete(f"{BASE}/einvoices/{inv_id}", headers=other).status_code == 404
        assert client.get(f"{BASE}/einvoices", headers=other).json()["data"] == []
        assert query_one("SELECT status FROM supplier_invoices WHERE id = %s", (inv_id,))["status"] == "draft"
        assert float(_item(po_id, "TOR-001")["received_qty"] or 0) == 0

    def test_same_invoice_in_two_companies_is_not_a_duplicate(self, client, auth_headers, make_tenant_user_headers):
        other = make_tenant_user_headers(role="admin")
        a = _upload(client, auth_headers, ("f.xml", _xml("cfdi_40.xml", 1))).json()["data"]["results"][0]
        b = _upload(client, other, ("f.xml", _xml("cfdi_40.xml", 1))).json()["data"]["results"][0]
        assert "invoice_id" in a and "invoice_id" in b

    def test_an_order_of_another_company_is_never_a_candidate(self, client, auth_headers,
                                                               make_tenant_user_headers, test_tenant):
        other = make_tenant_user_headers(role="admin")
        _supplier(tenant_of(other), "Distribuidora Azteca")
        _, foreign_no = _po(client, other, "Distribuidora Azteca",
                            [("TOR-001", 100, 2.5, "Tornillo hexagonal 1/4 pulgada")])
        inv_id = _upload(client, auth_headers, ("f.xml", _xml("cfdi_40.xml", foreign_no))
                         ).json()["data"]["results"][0]["invoice_id"]
        d = client.get(f"{BASE}/einvoices/{inv_id}", headers=auth_headers).json()["data"]
        assert d["po"] is None
        r = client.get(f"{BASE}/einvoices/{inv_id}?po_log_id=00000000-0000-0000-0000-000000000000",
                       headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "einvoice_po_not_open"


class TestInvisibleWithoutInvoices:
    def test_a_company_that_never_imports_is_untouched(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        _supplier(tid, "Proveedor Normal")
        po_id, _ = _po(client, auth_headers, "Proveedor Normal", [("N-1", 10, 3.0, "Cosa")])
        assert client.post(f"{BASE}/po/{po_id}/receive", json={}, headers=auth_headers).status_code == 200
        assert float(_item(po_id, "N-1")["received_qty"]) == 10
        assert float(_item(po_id, "N-1")["unit_cost"]) == 3.0          # cost never rewritten
        assert query_one("SELECT COUNT(*) AS n FROM supplier_invoices WHERE tenant_id = %s", (tid,))["n"] == 0
        assert query_one("SELECT tax_id FROM suppliers WHERE tenant_id = %s", (tid,))["tax_id"] is None
        assert client.get(f"{BASE}/einvoices", headers=auth_headers).json()["data"] == []
