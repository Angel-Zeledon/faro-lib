"""
Over-delivery within the supplier's agreed tolerance is a delivery, not an
error (supply-chain program, task 8, item 4).

`receive_po` refused any reception above what was pending
(`reception_over_pending`): a supplier who ships 105 against 100 within an
agreed 10 % had to be re-typed as 100, and the stock no longer matched the
shelf. Tolerance % is declared per supplier; nothing declared = 0 % (the old
rule, provenance `default`).
"""
from uuid import uuid4

import pytest

from backend.db.connection import query_one
from backend.errors import AppError
from backend.inventory import reception_service as rec_svc
from backend.inventory import roi_service
from backend.inventory import service as inv_svc
from backend.inventory import supplier_service as sup_svc


def _setup(tid, tolerance):
    sku, supplier = f"OD-{uuid4().hex[:6]}", f"Prov OD {uuid4().hex[:4]}"
    data = {"name": supplier}
    if tolerance is not None:
        data["over_delivery_tolerance_pct"] = tolerance
    sup_svc.create_supplier(tid, data)
    inv_svc.upsert_stock(tid, sku, {"current_stock": 0, "warehouse": "principal"})
    po = roi_service.log_po_generation(tid, "sess-test", [{
        "sku": sku, "final_qty": 100, "status": "approved", "supplier": supplier,
        "warehouse": "principal"}])
    return sku, po["id"]


def _state(tid, sku, po_id):
    line = query_one("SELECT received_qty FROM inventory_po_items WHERE po_log_id = %s", (po_id,))
    stock = query_one("SELECT current_stock FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
                      (tid, sku))
    header = query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s", (po_id,))
    return float(line["received_qty"] or 0), float(stock["current_stock"]), header["reception_status"]


def test_105_of_100_with_10_percent_is_accepted(test_tenant):
    tid = test_tenant["id"]
    sku, po_id = _setup(tid, 10)
    result = rec_svc.receive_po(tid, po_id, "u1", lines=[{"sku": sku, "received_qty": 105}])
    assert _state(tid, sku, po_id) == (105.0, 105.0, "received")
    assert result["over_delivery"] == [{
        "sku": sku, "ordered": 100.0, "pending": 100.0, "received": 105.0, "over_units": 5.0,
        "tolerance_pct": 10.0, "tolerance_source": "supplier_rule"}]


def test_105_of_100_with_0_percent_is_refused_and_nothing_is_written(test_tenant):
    tid = test_tenant["id"]
    sku, po_id = _setup(tid, 0)
    with pytest.raises(AppError) as exc:
        rec_svc.receive_po(tid, po_id, "u1", lines=[{"sku": sku, "received_qty": 105}])
    # Declared on the card (even 0 %): the refusal names the supplier's tolerance.
    assert exc.value.code == "reception_over_tolerance"
    assert exc.value.params["tolerance_pct"] == 0.0
    assert exc.value.params["tolerance_source"] == "supplier_rule"
    assert _state(tid, sku, po_id) == (0.0, 0.0, "pending")


def test_nothing_declared_is_the_old_rule_labelled_default(test_tenant):
    tid = test_tenant["id"]
    sku, po_id = _setup(tid, None)
    with pytest.raises(AppError) as exc:
        rec_svc.receive_po(tid, po_id, "u1", lines=[{"sku": sku, "received_qty": 101}])
    assert exc.value.code == "reception_over_pending"
    assert (exc.value.params["tolerance_pct"], exc.value.params["tolerance_source"]) == (0.0, "default")
    assert _state(tid, sku, po_id) == (0.0, 0.0, "pending")


def test_above_the_tolerance_is_still_refused(test_tenant):
    tid = test_tenant["id"]
    sku, po_id = _setup(tid, 10)
    with pytest.raises(AppError) as exc:
        rec_svc.receive_po(tid, po_id, "u1", lines=[{"sku": sku, "received_qty": 111}])
    assert exc.value.code == "reception_over_tolerance"
    assert exc.value.params["allowed"] == 110.0
    assert _state(tid, sku, po_id) == (0.0, 0.0, "pending")


def test_the_tolerance_is_on_the_ordered_quantity_after_a_partial(test_tenant):
    tid = test_tenant["id"]
    sku, po_id = _setup(tid, 10)
    rec_svc.receive_po(tid, po_id, "u1", lines=[{"sku": sku, "received_qty": 60}])
    rec_svc.receive_po(tid, po_id, "u1", lines=[{"sku": sku, "received_qty": 50}])   # 40 + 10
    assert _state(tid, sku, po_id) == (110.0, 110.0, "received")


class TestSupplierField:
    def test_analyst_sets_and_clears_it_viewer_cannot(self, client, analyst_headers, viewer_headers,
                                                      test_tenant):
        r = client.post("/api/v1/inventory/suppliers", headers=analyst_headers,
                        json={"name": f"Prov T {uuid4().hex[:4]}", "over_delivery_tolerance_pct": 5})
        assert r.status_code in (200, 201), r.text
        sid = r.json()["data"]["id"]
        stored = query_one("SELECT over_delivery_tolerance_pct FROM suppliers WHERE id = %s", (sid,))
        assert stored["over_delivery_tolerance_pct"] == 5

        r = client.patch(f"/api/v1/inventory/suppliers/{sid}", headers=viewer_headers,
                         json={"over_delivery_tolerance_pct": 50})
        assert r.status_code == 403
        assert query_one("SELECT over_delivery_tolerance_pct FROM suppliers WHERE id = %s",
                         (sid,))["over_delivery_tolerance_pct"] == 5

        r = client.patch(f"/api/v1/inventory/suppliers/{sid}", headers=analyst_headers,
                         json={"over_delivery_tolerance_pct": None})
        assert r.status_code == 200, r.text
        assert query_one("SELECT over_delivery_tolerance_pct FROM suppliers WHERE id = %s",
                         (sid,))["over_delivery_tolerance_pct"] is None

    def test_out_of_range_is_refused(self, client, analyst_headers):
        r = client.post("/api/v1/inventory/suppliers", headers=analyst_headers,
                        json={"name": f"Prov T {uuid4().hex[:4]}", "over_delivery_tolerance_pct": 150})
        assert r.status_code == 422
