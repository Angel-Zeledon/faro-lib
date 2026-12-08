"""
A purchase order long overdue stops counting as "already on its way".

Business audit 2026-12-07: the inventory position subtracted every open PO line
for as long as it stayed open, so an order weeks past its expected arrival
still reduced the next order in full. A supplier who will never deliver hid a
real need indefinitely.

The rule these tests pin (`service.incoming_split`): a line keeps counting
until it is overdue by more than its own lead time again — expected arrival
(an accepted supplier promise when there is one, else `order_clock` + the
supplier's effective lead time) plus that lead time. Past that it is left out
of `incoming_qty` everywhere (status rows, the optimizer's opening position,
/compras), and the status row names it in `incoming_excluded` so "Ver por qué"
can say why the quantity went back up.
"""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one

LEAD_DAYS = 10   # the supplier card's declared lead time


def _sku():
    return f"OVC_{uuid4().hex[:8]}"


@pytest.fixture
def scenario(test_tenant):
    """A SKU that needs ordering (40 on hand, 10/day, 7-day lead) bought from a
    supplier whose card declares a 10-day lead time."""
    from backend.db import session_store
    from backend.inventory import service as inv_svc
    from backend.sessions.service import create_session

    tid = test_tenant["id"]
    sku = _sku()
    supplier = f"Slow-{uuid4().hex[:6]}"
    execute(
        "INSERT INTO suppliers (tenant_id, name, lead_time_days, lead_time_set_by) "
        "VALUES (%s, %s, %s, 'user')", (tid, supplier, LEAD_DAYS))
    sid = create_session(tid, "usr_test", "overdue-cutoff")["id"]
    inv_svc.upsert_stock(tid, sku, {
        "current_stock": 40, "lead_time_days": 7, "moq": 1,
        "unit_cost": 5.0, "supplier": supplier, "warehouse": "principal"})
    session_store.set_forecasts(
        tid, sid, {sku: {"lightgbm": {"forecast": [{"value": 10.0}] * 14}}})
    return {"tid": tid, "sid": sid, "sku": sku, "supplier": supplier}


def _po(s, qty, *, generated_days_ago, po_number=None):
    po = query_one(
        """INSERT INTO inventory_po_log (tenant_id, reception_status, generated_at, po_number)
           VALUES (%s, 'pending', %s, %s) RETURNING id""",
        (s["tid"], datetime.now(timezone.utc) - timedelta(days=generated_days_ago),
         po_number))
    item = query_one(
        """INSERT INTO inventory_po_items
               (po_log_id, tenant_id, sku, supplier, final_qty, unit_cost, status, warehouse)
           VALUES (%s, %s, %s, %s, %s, 5.0, 'approved', 'principal') RETURNING id""",
        (po["id"], s["tid"], s["sku"], s["supplier"], qty))
    return po["id"], item["id"]


def _accept_promise(s, po_id, item_id, promised: date):
    """A supplier proposed `promised` for the line and a person accepted it —
    the rows po_confirmation_service.accept leaves behind."""
    req = query_one(
        """INSERT INTO po_confirmation_requests
               (tenant_id, po_log_id, supplier, token_hash, expires_at, created_by)
           VALUES (%s, %s, %s, %s, NOW() + INTERVAL '30 days', 'usr_test') RETURNING id""",
        (s["tid"], po_id, s["supplier"], uuid4().hex))
    conf = query_one(
        """INSERT INTO po_line_confirmations
               (tenant_id, request_id, po_log_id, po_item_id, revision, confirmed_qty,
                promised_date, status, submission_id)
           VALUES (%s, %s, %s, %s, 1, 500, %s, 'changed', %s) RETURNING id""",
        (s["tid"], req["id"], po_id, item_id, promised, uuid4().hex))
    execute(
        """INSERT INTO po_confirmation_acceptances (confirmation_id, tenant_id, po_log_id, accepted_by)
           VALUES (%s, %s, %s, 'usr_test')""",
        (conf["id"], s["tid"], po_id))


def _row(s):
    from backend.inventory import service as inv_svc
    return next(i for i in inv_svc.get_inventory_status(s["tid"], s["sid"])
                if i["sku"] == s["sku"])


def _wh_row(s):
    from backend.inventory import service as inv_svc
    rows = inv_svc.get_inventory_status_by_warehouse(s["tid"], s["sid"])
    rows = rows["items"] if isinstance(rows, dict) else rows
    return next(i for i in rows if i["sku"] == s["sku"] and i["warehouse"] == "principal")


def _incoming(s):
    from backend.inventory import service as inv_svc
    return inv_svc.get_incoming_qty(s["tid"]).get((s["sku"], "principal"), 0.0)


class TestALongOverdueOrderStopsCounting:
    def test_three_lead_times_old_is_not_subtracted_and_is_named(self, scenario):
        s = scenario
        before = _row(s)
        assert before["recommended_qty"] > 0, "the fixture must need ordering"

        # Generated 30 days ago on a 10-day supplier: expected 20 days ago,
        # cut-off (expected + 10) 10 days ago.
        po_id, _ = _po(s, 500, generated_days_ago=3 * LEAD_DAYS, po_number=7101)

        after = _row(s)
        # The PO is still open in the database — nothing closed it.
        assert query_one("SELECT reception_status, cancelled_at FROM inventory_po_log "
                         "WHERE id = %s", (po_id,)) == {
            "reception_status": "pending", "cancelled_at": None}
        assert after["incoming_qty"] == 0
        assert after["recommended_qty"] == before["recommended_qty"], (
            "a supplier who stopped delivering still hid the need")
        assert after["incoming_sources"] == []
        calc = after["calc_explanation"]
        assert calc["incoming"] == 0
        [ex] = calc["incoming_excluded"]
        assert ex["reference"] == "OC-007101"
        assert ex["qty"] == 500.0
        assert ex["supplier"] == s["supplier"]
        assert 19 <= ex["days_late"] <= 20
        assert after["incoming_excluded"] == calc["incoming_excluded"]
        # The single definition every planner reads agrees.
        assert _incoming(s) == 0

    def test_the_per_warehouse_view_agrees(self, scenario):
        s = scenario
        _po(s, 500, generated_days_ago=3 * LEAD_DAYS, po_number=7102)
        row = _wh_row(s)
        assert row["incoming_qty"] == 0
        assert [e["reference"] for e in row["incoming_excluded"]] == ["OC-007102"]

    def test_the_optimizer_opening_position_leaves_it_out(self, scenario):
        from backend.inventory import service as inv_svc
        s = scenario
        _po(s, 500, generated_days_ago=3 * LEAD_DAYS)
        counted, excluded = inv_svc.incoming_split(s["tid"])
        assert not [d for d in counted if d["sku"] == s["sku"]]
        assert [d["qty"] for d in excluded if d["sku"] == s["sku"]] == [500.0]
        assert inv_svc.get_incoming_detail(s["tid"]) == counted


class TestALateOrderWithinOneLeadTimeStillCounts:
    def test_just_late_still_counts(self, scenario):
        s = scenario
        # Generated 15 days ago: expected 5 days ago, cut-off 5 days from now.
        _po(s, 500, generated_days_ago=15)
        row = _row(s)
        assert row["incoming_qty"] == 500
        assert row["recommended_qty"] == 0
        assert row["calc_explanation"]["incoming_excluded"] == []
        assert _incoming(s) == 500

    def test_an_accepted_promise_in_the_future_keeps_it_counting(self, scenario):
        s = scenario
        po_id, item_id = _po(s, 500, generated_days_ago=3 * LEAD_DAYS)
        assert _row(s)["incoming_qty"] == 0   # stale on the model's date
        # The supplier promised a new date three days out and the buyer took it.
        _accept_promise(s, po_id, item_id, date.today() + timedelta(days=3))
        row = _row(s)
        assert row["incoming_qty"] == 500
        assert row["calc_explanation"]["incoming_excluded"] == []

    def test_an_accepted_promise_long_past_does_not(self, scenario):
        s = scenario
        po_id, item_id = _po(s, 500, generated_days_ago=15)   # model: still counts
        _accept_promise(s, po_id, item_id, date.today() - timedelta(days=2 * LEAD_DAYS + 1))
        row = _row(s)
        assert row["incoming_qty"] == 0
        [ex] = row["calc_explanation"]["incoming_excluded"]
        assert ex["expected_arrival"] == (
            date.today() - timedelta(days=2 * LEAD_DAYS + 1)).isoformat()

    def test_a_line_without_supplier_keeps_counting(self, scenario):
        """No supplier, no lead time of its own and no overdue verdict anywhere
        (the overdue list skips it too): it is not dropped on a guess."""
        s = scenario
        po_id, _ = _po(s, 500, generated_days_ago=90)
        execute("UPDATE inventory_po_items SET supplier = NULL WHERE po_log_id = %s", (po_id,))
        assert _incoming(s) == 500


class TestReceivingAndCancellingAsBefore:
    def test_receiving_a_stale_order_adds_the_stock_and_clears_the_note(
            self, scenario, client, auth_headers):
        s = scenario
        po_id, _ = _po(s, 500, generated_days_ago=3 * LEAD_DAYS)
        assert _row(s)["calc_explanation"]["incoming_excluded"]

        resp = client.post(f"/api/v1/inventory/po/{po_id}/receive", json={},
                           headers=auth_headers)
        assert resp.status_code == 200, resp.text
        stock = query_one("SELECT SUM(current_stock) AS s FROM inventory_stock "
                          "WHERE tenant_id = %s AND sku = %s", (s["tid"], s["sku"]))
        assert float(stock["s"]) == 540.0
        row = _row(s)
        assert row["incoming_qty"] == 0
        assert row["incoming_excluded"] == []

    def test_cancelling_a_stale_order_removes_it_from_both_lists(
            self, scenario, client, analyst_headers):
        s = scenario
        po_id, _ = _po(s, 500, generated_days_ago=3 * LEAD_DAYS)
        resp = client.post(f"/api/v1/inventory/po/{po_id}/cancel",
                           json={"reason": "supplier never delivered"},
                           headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        assert query_one("SELECT cancelled_at FROM inventory_po_log WHERE id = %s",
                         (po_id,))["cancelled_at"] is not None
        row = _row(s)
        assert row["incoming_qty"] == 0
        assert row["incoming_excluded"] == []

    def test_cancelling_a_fresh_order_removes_it_from_incoming(
            self, scenario, client, analyst_headers):
        s = scenario
        po_id, _ = _po(s, 500, generated_days_ago=1)
        assert _incoming(s) == 500
        resp = client.post(f"/api/v1/inventory/po/{po_id}/cancel",
                           json={"reason": "duplicate"}, headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        assert _incoming(s) == 0
