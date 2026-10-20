"""Transfers between legal entities wait for an administrator, and a received
transfer can be reversed. With no legal entity set nothing changes."""

import pytest

from backend.db.connection import query_one
from backend.errors import AppError
from backend.inventory import service as inv_svc
from backend.inventory import transfer_service as tr_svc
from backend.inventory import warehouse_service as wh_svc


def _stock(tid, sku, wh):
    row = query_one(
        "SELECT current_stock FROM inventory_stock WHERE tenant_id=%s AND sku=%s AND warehouse=%s",
        (tid, sku, wh))
    return float(row["current_stock"]) if row else None


def _header(transfer_id):
    return query_one("SELECT * FROM inventory_transfer_log WHERE id=%s", (transfer_id,))


@pytest.fixture()
def tid(client, test_tenant):
    tenant_id = test_tenant["id"]
    wh_svc.create_warehouse(tenant_id, "principal", is_default=True)
    wh_svc.create_warehouse(tenant_id, "Norte")
    inv_svc.upsert_stock(tenant_id, "A", {"current_stock": 100, "warehouse": "principal"})
    inv_svc.upsert_stock(tenant_id, "A", {"current_stock": 10, "warehouse": "Norte"})
    return tenant_id


@pytest.fixture()
def cross_entity(tid):
    """The same two warehouses, now belonging to two different companies."""
    wh_svc.set_legal_entity(tid, "principal", "Acme Costa Rica S.A.")
    wh_svc.set_legal_entity(tid, "Norte", "Acme Panama S.A.")
    return tid


@pytest.fixture()
def user_id(registered_user):
    return registered_user["user"]["id"]


def _send(tid, user_id, qty=30):
    return tr_svc.create_transfer(tid, user_id, "principal", "Norte", [{"sku": "A", "qty": qty}])


class TestNothingChangesWithoutEntities:
    def test_no_entity_sends_at_once_as_before(self, tid, user_id):
        t = _send(tid, user_id)
        assert t["status"] == "in_transit"
        assert _stock(tid, "A", "principal") == 70.0

    def test_one_side_named_is_not_a_crossing(self, tid, user_id):
        wh_svc.set_legal_entity(tid, "principal", "Acme Costa Rica S.A.")
        t = _send(tid, user_id)
        assert t["status"] == "in_transit"
        assert _stock(tid, "A", "principal") == 70.0

    def test_same_entity_in_any_case_is_not_a_crossing(self, tid, user_id):
        wh_svc.set_legal_entity(tid, "principal", "Acme  S.A.")
        wh_svc.set_legal_entity(tid, "Norte", "acme s.a.")
        t = _send(tid, user_id)
        assert t["status"] == "in_transit"

    def test_blank_entity_clears_it(self, tid):
        wh_svc.set_legal_entity(tid, "Norte", "Acme")
        row = wh_svc.set_legal_entity(tid, "Norte", "   ")
        assert row["legal_entity"] is None
        assert query_one("SELECT legal_entity FROM warehouses WHERE tenant_id=%s AND name='Norte'",
                         (tid,))["legal_entity"] is None


class TestPendingApproval:
    def test_a_crossing_waits_and_moves_no_stock(self, cross_entity, user_id):
        t = _send(cross_entity, user_id)
        assert t["status"] == "pending_approval"
        h = _header(t["id"])
        assert h["status"] == "pending_approval"
        assert h["lead_time_days"] is None and h["expected_arrival"] is None
        assert _stock(cross_entity, "A", "principal") == 100.0
        assert _stock(cross_entity, "A", "Norte") == 10.0

    def test_a_pending_transfer_is_not_supply_for_the_destination(self, cross_entity, user_id):
        _send(cross_entity, user_id)
        assert [r for r in inv_svc.get_incoming_detail(cross_entity)
                if r["kind"] == "transfer"] == []

    def test_approve_sends_and_freezes_the_lead_time(self, cross_entity, user_id):
        t = _send(cross_entity, user_id)
        out = tr_svc.approve_transfer(cross_entity, t["id"], user_id, "ok")
        assert out["status"] == "in_transit"
        h = _header(t["id"])
        assert h["status"] == "in_transit"
        assert h["decided_by"] == user_id and h["decided_at"] is not None
        assert h["decision_note"] == "ok"
        assert h["lead_time_days"] is not None and h["expected_arrival"] is not None
        assert _stock(cross_entity, "A", "principal") == 70.0
        # Now it is supply for the destination, and it can be received as any other.
        assert [r["qty"] for r in inv_svc.get_incoming_detail(cross_entity)
                if r["kind"] == "transfer"] == [30.0]
        tr_svc.receive_transfer(cross_entity, t["id"], None)
        assert _stock(cross_entity, "A", "Norte") == 40.0

    def test_approve_refuses_when_the_stock_moved_meanwhile(self, cross_entity, user_id):
        t = _send(cross_entity, user_id)
        inv_svc.upsert_stock(cross_entity, "A", {"current_stock": 5, "warehouse": "principal"})
        with pytest.raises(ValueError):
            tr_svc.approve_transfer(cross_entity, t["id"], user_id)
        # Rolled back as a whole: still waiting, nothing taken, nobody recorded.
        h = _header(t["id"])
        assert h["status"] == "pending_approval" and h["decided_by"] is None
        assert _stock(cross_entity, "A", "principal") == 5.0

    def test_approving_twice_moves_stock_once(self, cross_entity, user_id):
        t = _send(cross_entity, user_id)
        tr_svc.approve_transfer(cross_entity, t["id"], user_id)
        with pytest.raises(AppError) as e:
            tr_svc.approve_transfer(cross_entity, t["id"], user_id)
        assert e.value.code == "transfer_not_pending"
        assert _stock(cross_entity, "A", "principal") == 70.0

    def test_reject_moves_nothing_and_cannot_be_approved_later(self, cross_entity, user_id):
        t = _send(cross_entity, user_id)
        out = tr_svc.reject_transfer(cross_entity, t["id"], user_id, "wrong entity")
        assert out["status"] == "rejected"
        h = _header(t["id"])
        assert h["status"] == "rejected" and h["decision_note"] == "wrong entity"
        assert _stock(cross_entity, "A", "principal") == 100.0
        with pytest.raises(AppError):
            tr_svc.approve_transfer(cross_entity, t["id"], user_id)
        assert _stock(cross_entity, "A", "principal") == 100.0

    def test_cancelling_a_pending_transfer_credits_nothing_back(self, cross_entity, user_id):
        t = _send(cross_entity, user_id)
        out = tr_svc.cancel_transfer(cross_entity, t["id"])
        assert out["status"] == "cancelled"
        # The units never left: crediting them would have made 130.
        assert _stock(cross_entity, "A", "principal") == 100.0

    def test_approve_a_transfer_that_does_not_exist(self, cross_entity, user_id):
        with pytest.raises(ValueError):
            tr_svc.approve_transfer(cross_entity, "no-such-id", user_id)


class TestReversal:
    def test_reversing_a_received_transfer_restores_both_sides(self, tid, user_id):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], None)
        assert (_stock(tid, "A", "principal"), _stock(tid, "A", "Norte")) == (70.0, 40.0)
        out = tr_svc.reverse_transfer(tid, t["id"], user_id, "sent by mistake")
        assert out["status"] == "reversed"
        assert (_stock(tid, "A", "principal"), _stock(tid, "A", "Norte")) == (100.0, 10.0)
        h = _header(t["id"])
        assert h["status"] == "reversed" and h["reversed_by"] == user_id
        assert h["reversed_at"] is not None and h["reversal_reason"] == "sent by mistake"
        # The line is kept as history, not erased.
        assert query_one("SELECT qty_received FROM inventory_transfer_items WHERE transfer_id=%s",
                         (t["id"],))["qty_received"] == 30

    def test_reversing_a_partial_returns_what_arrived_and_what_was_on_the_road(self, tid, user_id):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], [{"sku": "A", "received_qty": 20}])
        tr_svc.reverse_transfer(tid, t["id"], user_id, "cancelled order")
        assert _stock(tid, "A", "principal") == 100.0   # 70 + 30 back
        assert _stock(tid, "A", "Norte") == 10.0         # the 20 that arrived left again

    def test_reversal_refuses_when_the_destination_already_sold_the_units(self, tid, user_id):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], None)
        inv_svc.upsert_stock(tid, "A", {"current_stock": 5, "warehouse": "Norte"})
        with pytest.raises(AppError) as e:
            tr_svc.reverse_transfer(tid, t["id"], user_id, "mistake")
        assert e.value.code == "transfer_reversal_stock_gone"
        # Nothing half-done: still received, origin not credited, destination untouched.
        assert _header(t["id"])["status"] == "received"
        assert _stock(tid, "A", "principal") == 70.0
        assert _stock(tid, "A", "Norte") == 5.0

    @pytest.mark.parametrize("reason", ["", "   "])
    def test_a_reason_is_required(self, tid, user_id, reason):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], None)
        with pytest.raises(AppError) as e:
            tr_svc.reverse_transfer(tid, t["id"], user_id, reason)
        assert e.value.code == "transfer_reversal_reason_required"
        assert _header(t["id"])["status"] == "received"

    def test_only_received_or_partial_can_be_reversed(self, tid, user_id):
        in_transit = _send(tid, user_id, 10)
        with pytest.raises(AppError) as e:
            tr_svc.reverse_transfer(tid, in_transit["id"], user_id, "x")
        assert e.value.code == "transfer_not_reversible"
        assert _stock(tid, "A", "principal") == 90.0

    def test_reversing_twice_credits_the_origin_once(self, tid, user_id):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], None)
        tr_svc.reverse_transfer(tid, t["id"], user_id, "once")
        with pytest.raises(AppError):
            tr_svc.reverse_transfer(tid, t["id"], user_id, "twice")
        assert _stock(tid, "A", "principal") == 100.0
        assert _stock(tid, "A", "Norte") == 10.0

    def test_a_reversed_transfer_is_not_supply(self, tid, user_id):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], [{"sku": "A", "received_qty": 10}])
        tr_svc.reverse_transfer(tid, t["id"], user_id, "mistake")
        assert [r for r in inv_svc.get_incoming_detail(tid) if r["kind"] == "transfer"] == []


class TestApi:
    def test_approve_permission_pair(self, client, analyst_headers, viewer_headers, auth_headers,
                                     cross_entity, user_id):
        t = _send(cross_entity, user_id)
        url = f"/api/v1/inventory/transfers/{t['id']}/approve"
        for headers in (viewer_headers, analyst_headers):
            assert client.post(url, json={}, headers=headers).status_code == 403
            assert _header(t["id"])["status"] == "pending_approval"
            assert _stock(cross_entity, "A", "principal") == 100.0
        r = client.post(url, json={"comment": "go"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["status"] == "in_transit"
        assert _header(t["id"])["status"] == "in_transit"
        assert _stock(cross_entity, "A", "principal") == 70.0

    def test_reject_permission_pair(self, client, analyst_headers, auth_headers,
                                    cross_entity, user_id):
        t = _send(cross_entity, user_id)
        url = f"/api/v1/inventory/transfers/{t['id']}/reject"
        assert client.post(url, json={}, headers=analyst_headers).status_code == 403
        assert _header(t["id"])["status"] == "pending_approval"
        r = client.post(url, json={"comment": "no"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert _header(t["id"])["status"] == "rejected"
        assert _stock(cross_entity, "A", "principal") == 100.0

    def test_reverse_permission_pair_and_reason(self, client, analyst_headers, auth_headers,
                                                tid, user_id):
        t = _send(tid, user_id)
        tr_svc.receive_transfer(tid, t["id"], None)
        url = f"/api/v1/inventory/transfers/{t['id']}/reverse"
        assert client.post(url, json={"reason": "x"}, headers=analyst_headers).status_code == 403
        assert _header(t["id"])["status"] == "received"
        assert _stock(tid, "A", "principal") == 70.0
        assert client.post(url, json={}, headers=auth_headers).status_code == 422
        r = client.post(url, json={"reason": "  "}, headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "transfer_reversal_reason_required"
        assert _header(t["id"])["status"] == "received"
        r = client.post(url, json={"reason": "wrong lot"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert _header(t["id"])["status"] == "reversed"
        assert _stock(tid, "A", "principal") == 100.0

    def test_approving_a_non_pending_transfer_is_a_409_with_a_code(self, client, auth_headers,
                                                                   tid, user_id):
        t = _send(tid, user_id)   # no entities: already in transit
        r = client.post(f"/api/v1/inventory/transfers/{t['id']}/approve", json={},
                        headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "transfer_not_pending"
        assert _stock(tid, "A", "principal") == 70.0

    def test_legal_entity_permission_pair(self, client, analyst_headers, auth_headers, tid):
        url = "/api/v1/inventory/warehouses/Norte/legal-entity"
        r = client.put(url, json={"legal_entity": "Acme"}, headers=analyst_headers)
        assert r.status_code == 403
        assert query_one("SELECT legal_entity FROM warehouses WHERE tenant_id=%s AND name='Norte'",
                         (tid,))["legal_entity"] is None
        r = client.put(url, json={"legal_entity": "  Acme   Panama S.A. "}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert query_one("SELECT legal_entity FROM warehouses WHERE tenant_id=%s AND name='Norte'",
                         (tid,))["legal_entity"] == "Acme Panama S.A."
        r = client.put(url, json={"legal_entity": None}, headers=auth_headers)
        assert r.status_code == 200
        assert query_one("SELECT legal_entity FROM warehouses WHERE tenant_id=%s AND name='Norte'",
                         (tid,))["legal_entity"] is None

    def test_legal_entity_too_long_and_unknown_warehouse(self, client, auth_headers, tid):
        url = "/api/v1/inventory/warehouses/Norte/legal-entity"
        r = client.put(url, json={"legal_entity": "x" * 130}, headers=auth_headers)
        assert r.status_code == 422
        assert query_one("SELECT legal_entity FROM warehouses WHERE tenant_id=%s AND name='Norte'",
                         (tid,))["legal_entity"] is None
        r = client.put("/api/v1/inventory/warehouses/Nowhere/legal-entity",
                       json={"legal_entity": "Acme"}, headers=auth_headers)
        assert r.status_code == 404

    def test_creating_a_crossing_over_the_api_is_recorded_as_a_request(self, client,
                                                                       analyst_headers,
                                                                       cross_entity):
        r = client.post("/api/v1/inventory/transfers", json={
            "from_warehouse": "principal", "to_warehouse": "Norte",
            "items": [{"sku": "A", "qty": 10}]}, headers=analyst_headers)
        assert r.status_code == 201, r.text
        assert r.json()["data"]["status"] == "pending_approval"
        assert _stock(cross_entity, "A", "principal") == 100.0
        assert query_one(
            "SELECT COUNT(*)::int AS c FROM activity_logs WHERE tenant_id=%s "
            "AND action='data.transfer_requested'", (cross_entity,))["c"] == 1
