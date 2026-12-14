"""
"Cerrar saldo": a part-received order can stop waiting for the rest
(supply-chain program, task 8, item 3).

80 of 100 arrived and the other 20 never will. Cancelling refuses once goods
were received, so the 20 kept counting as on its way — holding the next order
down — until expected arrival + one lead time, and the supplier's lead time was
never learned (it is learned only when an order completes). Closing the
balance takes the remainder out of incoming, marks each line short-closed,
and learns the lead time from the receptions (dated by the last one).
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.inventory import reception_service as rec_svc
from backend.inventory import roi_service
from backend.inventory import service as inv_svc


@pytest.fixture
def partial(test_tenant):
    """PO of 100 sent 12 days ago; 80 arrived 2 days ago."""
    tid, sku = test_tenant["id"], f"CB-{uuid4().hex[:6]}"
    supplier = f"Prov CB {uuid4().hex[:4]}"
    inv_svc.upsert_stock(tid, sku, {"current_stock": 0, "warehouse": "principal"})
    po = roi_service.log_po_generation(tid, "sess-test", [{
        "sku": sku, "final_qty": 100, "status": "approved", "supplier": supplier,
        "warehouse": "principal"}])
    execute("UPDATE inventory_po_log SET generated_at = %s, sent_at = %s WHERE id = %s",
            (datetime.now(timezone.utc) - timedelta(days=12),
             datetime.now(timezone.utc) - timedelta(days=12), po["id"]))
    rec_svc.receive_po(tid, po["id"], "u1", lines=[{"sku": sku, "received_qty": 80}],
                       received_at=datetime.now(timezone.utc) - timedelta(days=2))
    return {"tid": tid, "sku": sku, "po": po["id"], "supplier": supplier}


def _incoming(p):
    return sum(d["qty"] for d in inv_svc.get_incoming_detail(p["tid"]) if d["sku"] == p["sku"])


def _obs(p):
    return query("SELECT supplier, lead_time_days FROM supplier_lead_time_obs "
                 "WHERE tenant_id = %s AND po_log_id = %s", (p["tid"], p["po"]))


def _events(p, action):
    return query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                 "AND resource = %s", (p["tid"], action, p["po"]))


class TestCloseBalance:
    def test_close_removes_the_remainder_and_learns_the_lead_time(self, partial, client, analyst_headers):
        assert _incoming(partial) == 20
        assert _obs(partial) == []      # a part-received order teaches nothing yet

        r = client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=analyst_headers)
        assert r.status_code == 200, r.text
        body = r.json()["data"]
        assert body["changed"] is True and body["short_closed_units"] == 20.0

        assert _incoming(partial) == 0
        line = query_one("SELECT final_qty, received_qty, short_closed_qty FROM inventory_po_items "
                         "WHERE po_log_id = %s", (partial["po"],))
        assert (line["final_qty"], line["received_qty"], line["short_closed_qty"]) == (100, 80, 20)
        header = query_one("SELECT reception_status, balance_closed_at, balance_closed_by "
                           "FROM inventory_po_log WHERE id = %s", (partial["po"],))
        assert header["reception_status"] == "received" and header["balance_closed_at"] is not None
        # Dated by the last reception (sent 12 days ago, received 2 days ago),
        # not by the day the balance was closed.
        obs = _obs(partial)
        assert len(obs) == 1 and obs[0]["supplier"] == partial["supplier"]
        assert float(obs[0]["lead_time_days"]) == pytest.approx(10.0, abs=0.01)
        ev = _events(partial, "purchase.order_balance_closed")
        assert len(ev) == 1

    def test_closing_twice_changes_nothing_the_second_time(self, partial, client, analyst_headers):
        client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=analyst_headers)
        r = client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=analyst_headers)
        assert r.status_code == 200 and r.json()["data"]["changed"] is False
        assert len(_obs(partial)) == 1
        assert len(_events(partial, "purchase.order_balance_closed")) == 1

    def test_reopen_restores_incoming_and_unlearns(self, partial, client, analyst_headers):
        client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=analyst_headers)
        r = client.post(f"/api/v1/inventory/po/{partial['po']}/reopen-balance", headers=analyst_headers)
        assert r.status_code == 200 and r.json()["data"]["changed"] is True
        assert _incoming(partial) == 20 and _obs(partial) == []
        line = query_one("SELECT short_closed_qty FROM inventory_po_items WHERE po_log_id = %s",
                         (partial["po"],))
        assert line["short_closed_qty"] is None
        header = query_one("SELECT reception_status, balance_closed_at FROM inventory_po_log WHERE id = %s",
                           (partial["po"],))
        assert header == {"reception_status": "partial", "balance_closed_at": None}
        assert len(_events(partial, "purchase.order_balance_reopened")) == 1

    def test_undoing_the_reception_clears_the_close(self, partial, client, analyst_headers):
        client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=analyst_headers)
        rec_svc.unreceive_po(partial["tid"], partial["po"], "u1")
        header = query_one("SELECT reception_status, balance_closed_at FROM inventory_po_log WHERE id = %s",
                           (partial["po"],))
        assert header == {"reception_status": "pending", "balance_closed_at": None}
        assert _incoming(partial) == 100 and _obs(partial) == []


class TestRefusals:
    def test_viewer_cannot_close_and_nothing_changes(self, partial, client, viewer_headers):
        r = client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=viewer_headers)
        assert r.status_code == 403
        assert _incoming(partial) == 20
        assert query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s",
                         (partial["po"],))["reception_status"] == "partial"

    def test_an_order_with_nothing_received_is_refused(self, test_tenant, client, analyst_headers):
        tid, sku = test_tenant["id"], f"CB-{uuid4().hex[:6]}"
        po = roi_service.log_po_generation(tid, "sess-test", [{
            "sku": sku, "final_qty": 10, "status": "approved", "warehouse": "principal"}])
        r = client.post(f"/api/v1/inventory/po/{po['id']}/close-balance", headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "po_close_balance_not_partial"
        assert query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s",
                         (po["id"],))["reception_status"] == "pending"

    def test_another_tenants_order_is_not_found(self, partial, client, make_tenant_user_headers):
        other = make_tenant_user_headers(role="analyst")
        r = client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=other)
        assert r.status_code in (403, 404)
        assert _incoming(partial) == 20


class TestConcurrentReopen:
    def test_two_simultaneous_reopens_record_one_change(self, partial, client, analyst_headers,
                                                         monkeypatch):
        """Both requests read "closed" before either writes; only one may
        report the change (and so only one audit row)."""
        import threading
        from backend.inventory import po_close_balance_service as svc
        client.post(f"/api/v1/inventory/po/{partial['po']}/close-balance", headers=analyst_headers)

        real, barrier, passed = svc._po, threading.Barrier(2, timeout=10), set()

        def both_read_first(*a, **k):
            row = real(*a, **k)
            me = threading.get_ident()
            if me not in passed:
                passed.add(me)
                barrier.wait()
            return row
        monkeypatch.setattr(svc, "_po", both_read_first)
        results, errors = [], []

        def reopen():
            try:
                results.append(svc.reopen_balance(partial["tid"], partial["po"], "u1"))
            except Exception as exc:  # pragma: no cover - surfaced below
                errors.append(exc)
        threads = [threading.Thread(target=reopen) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert errors == []
        assert sorted(r["changed"] for r in results) == [False, True]
        assert _incoming(partial) == 20
