"""
"On its way" means what will really arrive (supply-chain program, task 8,
item 2).

Three things kept counting as incoming — and so kept holding the next order
down — after they had stopped being true:

* a PO whose approval was REJECTED (`po_approval_service` records the verdict
  but never cancels the order, and `incoming_split` had no approval filter);
* a line the supplier DECLINED on the confirmation link;
* a line the supplier confirmed for FEWER units, after the buyer accepted that
  answer (`confirmed_qty` never reached the pending quantity; only the
  promised date did).
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.inventory import service as inv_svc


@pytest.fixture
def s(test_tenant):
    return {"tid": test_tenant["id"], "sku": f"INC_{uuid4().hex[:8]}"}


def _po(s, qty, *, received=0.0, approval_status=None, supplier="Proveedor A"):
    po = query_one(
        """INSERT INTO inventory_po_log (tenant_id, reception_status, generated_at, approval_status)
           VALUES (%s, %s, %s, %s) RETURNING id""",
        (s["tid"], "partial" if received else "pending",
         datetime.now(timezone.utc) - timedelta(days=1), approval_status))
    item = query_one(
        """INSERT INTO inventory_po_items
               (po_log_id, tenant_id, sku, supplier, final_qty, received_qty, unit_cost,
                status, warehouse)
           VALUES (%s, %s, %s, %s, %s, %s, 5.0, 'approved', 'principal') RETURNING id""",
        (po["id"], s["tid"], s["sku"], supplier, qty, received))
    return po["id"], item["id"]


def _answer(s, po_id, item_id, *, status, qty=None, supplier="Proveedor A", accept=False,
            revision=1, request_id=None):
    if request_id is None:
        request_id = query_one(
            """INSERT INTO po_confirmation_requests
                   (tenant_id, po_log_id, supplier, token_hash, expires_at, created_by)
               VALUES (%s, %s, %s, %s, NOW() + INTERVAL '30 days', 'usr_test') RETURNING id""",
            (s["tid"], po_id, supplier, uuid4().hex))["id"]
    conf = query_one(
        """INSERT INTO po_line_confirmations
               (tenant_id, request_id, po_log_id, po_item_id, revision, confirmed_qty,
                promised_date, status, submission_id)
           VALUES (%s, %s, %s, %s, %s, %s, NULL, %s, %s) RETURNING id""",
        (s["tid"], request_id, po_id, item_id, revision, qty, status, uuid4().hex))
    if accept:
        execute(
            """INSERT INTO po_confirmation_acceptances (confirmation_id, tenant_id, po_log_id, accepted_by)
               VALUES (%s, %s, %s, 'usr_test')""",
            (conf["id"], s["tid"], po_id))
    return request_id, conf["id"]


def _incoming(s):
    return sum(d["qty"] for d in inv_svc.get_incoming_detail(s["tid"]) if d["sku"] == s["sku"])


class TestRejectedApproval:
    def test_a_rejected_po_is_not_on_its_way(self, s):
        _po(s, 300, approval_status="rejected")
        assert _incoming(s) == 0

    def test_pending_or_approved_approval_still_counts(self, s):
        _po(s, 100, approval_status="pending_approval")
        _po(s, 50, approval_status="approved")
        assert _incoming(s) == 150

    def test_rejecting_through_the_service_takes_it_out(self, s, monkeypatch):
        """The real path: an approval rule, a request, an approver rejecting it
        through `po_approval_service.decide`. Nothing cancels the PO."""
        from backend.inventory import po_approval_service as approval
        from backend.users import service as user_svc
        from backend.notifications import email as email_mod
        monkeypatch.setattr(email_mod, "send_po_approval_request_email", lambda **kw: True)
        monkeypatch.setattr(email_mod, "send_po_approval_decision_email", lambda **kw: True)
        query_one("""INSERT INTO po_approval_rules (tenant_id, threshold, created_by)
                     VALUES (%s, 1, 'test') RETURNING id""", (s["tid"],))
        approver = user_svc.create_user(
            tenant_id=s["tid"], email=f"appr-{uuid4().hex[:8]}@example.com",
            password="TestPass123!", role="admin", full_name="Approver")
        execute("UPDATE users SET can_approve_po = TRUE WHERE id = %s", (approver["id"],))
        po_id, _ = _po(s, 300)
        approval.request_approval(s["tid"], po_id, "usr_requester")
        assert _incoming(s) == 300           # pending approval still counts
        approval.decide(s["tid"], po_id, approver["id"], "rejected",
                        "Over budget this month, buy next week")
        assert _incoming(s) == 0
        stored = query_one("SELECT cancelled_at, approval_status FROM inventory_po_log WHERE id = %s",
                           (po_id,))
        assert stored == {"cancelled_at": None, "approval_status": "rejected"}


class TestSupplierConfirmation:
    def test_an_accepted_lower_confirmation_lowers_incoming(self, s):
        po_id, item_id = _po(s, 300)
        _answer(s, po_id, item_id, status="changed", qty=200, accept=True)
        assert _incoming(s) == 200

    def test_a_lower_confirmation_nobody_accepted_changes_nothing(self, s):
        po_id, item_id = _po(s, 300)
        _answer(s, po_id, item_id, status="changed", qty=200, accept=False)
        assert _incoming(s) == 300

    def test_the_accepted_quantity_minus_what_arrived_is_what_is_pending(self, s):
        po_id, item_id = _po(s, 300, received=50)
        _answer(s, po_id, item_id, status="changed", qty=200, accept=True)
        assert _incoming(s) == 150

    def test_a_higher_confirmation_never_raises_incoming_above_the_order(self, s):
        po_id, item_id = _po(s, 300)
        _answer(s, po_id, item_id, status="changed", qty=400, accept=True)
        assert _incoming(s) == 300

    def test_a_declined_line_is_not_on_its_way(self, s):
        po_id, item_id = _po(s, 300)
        _answer(s, po_id, item_id, status="declined")
        assert _incoming(s) == 0

    def test_only_the_latest_answer_counts(self, s):
        po_id, item_id = _po(s, 300)
        req, _ = _answer(s, po_id, item_id, status="declined")
        _answer(s, po_id, item_id, status="confirmed", qty=300, revision=2, request_id=req)
        assert _incoming(s) == 300

    def test_the_signal_reads_the_lowered_incoming(self, s):
        """End to end: the position the semáforo judges uses the same number."""
        from backend.db import session_store
        from backend.sessions.service import create_session
        from tests.test_inventory_position_signal import _forecast
        sid = create_session(s["tid"], "usr_test", "incoming-lifecycle")["id"]
        inv_svc.upsert_stock(s["tid"], s["sku"], {"current_stock": 50, "lead_time_days": 5,
                                                  "moq": 1, "warehouse": "principal"})
        session_store.set_forecasts(s["tid"], sid, {s["sku"]: _forecast()})
        po_id, item_id = _po(s, 300, supplier=None)
        before = next(i for i in inv_svc.get_inventory_status(s["tid"], sid) if i["sku"] == s["sku"])
        assert before["position_qty"] == 350.0
        execute("UPDATE inventory_po_log SET approval_status = 'rejected' WHERE id = %s", (po_id,))
        after = next(i for i in inv_svc.get_inventory_status(s["tid"], sid) if i["sku"] == s["sku"])
        assert after["position_qty"] == 50.0 and after["incoming_qty"] == 0.0
        assert after["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")
