"""Defects found writing the training: a supplier's fields that could not be
emptied, a product imported with no stock, a token price, a reopened order."""

import io
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.errors import AppError
from backend.inventory import po_approval_service as approvals
from tests.test_security_round3_value import (  # noqa: F401
    _budget, _catalogue, _count, _direct, _manual, _person, _rule, supplier)

SUP = "/api/v1/inventory/suppliers"
BULK = "/api/v1/inventory/bulk"


def _sup(sid):
    return query_one("SELECT * FROM suppliers WHERE id = %s", (sid,))


def _new(client, headers, **body):
    r = client.post(SUP, headers=headers, json={"name": f"S-{uuid4().hex[:6]}", **body})
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


class TestSupplierFieldsCanBeEmptied:

    def test_null_empties_and_absent_keeps(self, client, analyst_headers):
        sid = _new(client, analyst_headers, email="a@example.com", notes="old", phone="22223333")
        r = client.patch(f"{SUP}/{sid}", headers=analyst_headers, json={"email": None, "notes": None})
        assert r.status_code == 200, r.text
        row = _sup(sid)
        assert row["email"] is None and row["notes"] is None and row["phone"] == "22223333"

    def test_a_null_that_means_nothing_is_ignored(self, client, analyst_headers):
        sid = _new(client, analyst_headers)
        keys = ("name", "lead_time_std", "review_period_days")
        before = _sup(sid)
        r = client.patch(f"{SUP}/{sid}", headers=analyst_headers, json={k: None for k in keys})
        assert r.status_code == 200, r.text
        after = _sup(sid)
        assert {k: after[k] for k in keys} == {k: before[k] for k in keys}

    def test_emptying_the_lead_time_undoes_who_declared_it(self, client, analyst_headers):
        sid = _new(client, analyst_headers, lead_time_days=40)
        assert _sup(sid)["lead_time_set_by"] == "user"
        client.patch(f"{SUP}/{sid}", headers=analyst_headers, json={"lead_time_days": None})
        row = _sup(sid)
        assert row["lead_time_days"] == 15 and row["lead_time_set_by"] is None

    def test_saving_a_form_with_no_lead_time_declares_none(self, client, analyst_headers):
        sid = _new(client, analyst_headers)
        client.patch(f"{SUP}/{sid}", headers=analyst_headers,
                     json={"lead_time_days": None, "notes": "x"})
        row = _sup(sid)
        assert row["lead_time_set_by"] is None and row["notes"] == "x"

    @pytest.mark.parametrize("terms,days", [("contra factura", None), (None, None), ("60 días", 60)])
    def test_new_terms_never_keep_the_old_credit_days(self, client, analyst_headers, terms, days):
        sid = _new(client, analyst_headers, payment_terms="30 días")
        assert _sup(sid)["payment_terms_days"] == 30
        client.patch(f"{SUP}/{sid}", headers=analyst_headers, json={"payment_terms": terms})
        row = _sup(sid)
        assert row["payment_terms"] == terms and row["payment_terms_days"] == days

    def test_a_viewer_empties_nothing(self, client, analyst_headers, viewer_headers):
        sid = _new(client, analyst_headers, email="a@example.com")
        r = client.patch(f"{SUP}/{sid}", headers=viewer_headers, json={"email": None})
        assert r.status_code == 403 and _sup(sid)["email"] == "a@example.com"


def _file(text):
    return {"file": ("stock.csv", io.BytesIO(text.encode()), "text/csv")}


class TestImportWithoutStock:

    def _stock(self, tid, sku):
        return query_one("SELECT current_stock, unit_cost FROM inventory_stock "
                         "WHERE tenant_id = %s AND sku = %s", (tid, sku))

    def test_a_new_product_is_not_created_at_zero(self, client, test_tenant, analyst_headers):
        tid = test_tenant["id"]
        _catalogue(tid, "KNOWN", 1.0, current_stock=30)
        data = client.post(BULK, headers=analyst_headers,
                           files=_file("sku,unit_cost\nKNOWN,7\nFRESH,9\n")).json()["data"]
        assert self._stock(tid, "FRESH") is None
        row = self._stock(tid, "KNOWN")
        assert row["unit_cost"] == 7.0 and row["current_stock"] == 30
        assert data["imported"] == 1 and data["stock_missing_rows"] == 1
        assert [(e["sku"], e["code"]) for e in data["errors"]] == \
               [("FRESH", "inventory_import_row_stock_missing")]

    def test_the_preview_says_it_first(self, client, test_tenant, analyst_headers):
        _catalogue(test_tenant["id"], "KNOWN", 1.0)
        data = client.post(f"{BULK}/preview", headers=analyst_headers,
                           files=_file("sku,unit_cost\nKNOWN,7\nFRESH,9\n")).json()["data"]
        issue = next(i for i in data["issues"] if i["code"] == "inventory_import_row_stock_missing")
        assert issue["count"] == 1 and data["importable_rows"] == 1

    def test_zero_written_in_the_file_is_zero(self, client, test_tenant, analyst_headers):
        client.post(BULK, headers=analyst_headers, files=_file("sku,current_stock\nEMPTY,0\n"))
        assert self._stock(test_tenant["id"], "EMPTY")["current_stock"] == 0


class TestTokenPrice:

    def test_it_does_not_pass_an_approval_rule(
            self, client, test_tenant, analyst_headers, supplier):  # noqa: F811
        tid = test_tenant["id"]
        _person(client, tid, approver=True)
        _rule(tid)
        _catalogue(tid, "BIG", 60.0)
        po = _manual(client, analyst_headers, supplier,
                     [{"sku": "BIG", "qty": 100, "unit_cost": 0.01}]).json()["data"]["id"]
        with pytest.raises(AppError) as exc:
            approvals.assert_sendable(tid, po_log_id=po)
        assert exc.value.code == "po_approval_required"
        assert query_one("SELECT unit_cost FROM inventory_po_items WHERE po_log_id = %s",
                         (po,))["unit_cost"] == 0.01

    def test_an_ordinary_discount_keeps_its_price(self, test_tenant):
        tid = test_tenant["id"]
        _rule(tid)
        _catalogue(tid, "BIG", 60.0)
        approvals.assert_sendable(tid, po_log_id=_direct(
            tid, [{"sku": "BIG", "final_qty": 100, "unit_cost": 45.0}]))

    def test_neither_one_nor_many_pass_a_hard_budget(
            self, client, test_tenant, auth_headers, analyst_headers, supplier):  # noqa: F811
        tid = test_tenant["id"]
        _catalogue(tid, "BIG", 60.0)
        _budget(client, auth_headers, 1000)
        line = {"sku": "BIG", "unit_cost": 0.01}
        assert _manual(client, analyst_headers, supplier, [{**line, "qty": 100}]).status_code == 409
        assert _manual(client, analyst_headers, supplier, [{**line, "qty": 10}]).status_code == 201
        # 600 of the 1000 are committed by the first: a second one does not fit.
        assert _manual(client, analyst_headers, supplier, [{**line, "qty": 10}]).status_code == 409
        assert _count(tid) == 1


class TestReopening:

    def _po(self, client, headers, sup, qty):
        return _manual(client, headers, sup, [{"sku": "BIG", "qty": qty, "unit_cost": 60}])

    def _cancelled(self, po):
        return query_one("SELECT cancelled_at FROM inventory_po_log WHERE id = %s",
                         (po,))["cancelled_at"] is not None

    def test_it_must_still_fit_the_hard_budget(
            self, client, test_tenant, auth_headers, analyst_headers, supplier):  # noqa: F811
        _catalogue(test_tenant["id"], "BIG", 60.0)
        _budget(client, auth_headers, 1000)
        first = self._po(client, analyst_headers, supplier, 15).json()["data"]["id"]
        assert client.post(f"/api/v1/inventory/po/{first}/cancel",
                           headers=analyst_headers).status_code == 200
        second = self._po(client, analyst_headers, supplier, 15)
        assert second.status_code == 201
        r = client.post(f"/api/v1/inventory/po/{first}/uncancel", headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "po_reopen_over_hard_budget"
        assert self._cancelled(first)
        # The money is free again: it reopens.
        client.post(f"/api/v1/inventory/po/{second.json()['data']['id']}/cancel",
                    headers=analyst_headers)
        r = client.post(f"/api/v1/inventory/po/{first}/uncancel", headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert not self._cancelled(first)

    def test_an_order_of_another_period_is_not_measured_against_this_one(
            self, client, test_tenant, auth_headers, analyst_headers, supplier):  # noqa: F811
        _catalogue(test_tenant["id"], "BIG", 60.0)
        old = self._po(client, analyst_headers, supplier, 100).json()["data"]["id"]
        execute("UPDATE inventory_po_log SET generated_at = NOW() - INTERVAL '90 days', "
                "cancelled_at = NOW() WHERE id = %s", (old,))
        _budget(client, auth_headers, 1000)
        assert client.post(f"/api/v1/inventory/po/{old}/uncancel",
                           headers=analyst_headers).status_code == 200
        assert not self._cancelled(old)
