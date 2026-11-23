"""Leaving the price off an order, and racing two orders, as ways past approval
rules and hard purchasing budgets.

An analyst writes the price of each line. Omitted (or sent as 0) it used to make
the order worth nothing to every control: no rule matched it and no hard cap
counted it. And two orders sent at once were both checked before either was
written, so both fitted.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.inventory import po_approval_service as approvals
from backend.inventory import purchase_budget_service as budgets
from backend.inventory import roi_service
from backend.inventory import service as inv_svc
from backend.inventory import supplier_service as sup_svc
from backend.users import service as user_svc
from tests.fixtures.planning_sessions import completed_session

PO = "/api/v1/inventory/po"
LOG_PO = "/api/v1/inventory/log-po"
IMPORT = "/api/v1/inventory/po/import"
BUDGETS = "/api/v1/inventory/budgets"


def _person(client, tid, *, approver=False, role="analyst"):
    email = f"r3-{uuid4().hex[:8]}@example.com"
    user = user_svc.create_user(tenant_id=tid, email=email, password="TestPass123!",
                                role=role, full_name="Round Three")
    user_svc.mark_verified(tid, user["id"])
    if approver:
        execute("UPDATE users SET can_approve_po = TRUE WHERE id = %s", (user["id"],))
    token = client.post("/api/v1/auth/login", json={
        "email": email, "password": "TestPass123!"}).json()["data"]["access_token"]
    return user["id"], {"Authorization": f"Bearer {token}"}


def _rule(tid, threshold=5000, **kw):
    return query_one(
        """INSERT INTO po_approval_rules
               (tenant_id, threshold, warehouse, supplier_id, self_approve_below, created_by)
           VALUES (%s, %s, %s, %s, %s, 'test') RETURNING id""",
        (tid, threshold, kw.get("warehouse"), kw.get("supplier_id"),
         kw.get("self_approve_below")))["id"]


def _catalogue(tid, sku, cost, **extra):
    inv_svc.upsert_stock(tid, sku, {"display_name": sku, "unit_cost": cost, **extra})


def _budget(client, headers, amount, *, hard=True):
    r = client.post(BUDGETS, headers=headers, json={
        "period_type": "month", "period_start": date.today().isoformat(),
        "amount": amount, "hard_cap": hard})
    assert r.status_code == 201, r.text


def _count(tid):
    return query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s",
                     (tid,))["n"]


def _manual(client, headers, sup, lines, **extra):
    return client.post(PO, headers=headers,
                       json={"supplier_id": sup["id"], "lines": lines, **extra})


def _log(client, headers, tid, lines, **extra):
    items = [{"supplier": "Acme", "signal": "PEDIR_YA", "recommended_qty": l["final_qty"],
              "status": "approved", **l} for l in lines]
    return client.post(LOG_PO, params={"session_id": completed_session(tid)},
                       json={"items": items, **extra}, headers=headers)


def _direct(tid, lines, **kw):
    return roi_service.log_po_generation(
        tid, "s", [{"status": "approved", "supplier": "Acme", **l} for l in lines], **kw)["id"]


@pytest.fixture
def supplier(test_tenant):
    return sup_svc.create_supplier(test_tenant["id"], {"name": f"Acme {uuid4().hex[:4]}"})


# ── Approval rules ───────────────────────────────────────────────────────────

class TestApprovalRules:

    @pytest.mark.parametrize("cost", [None, 0])
    def test_an_unpriced_order_is_valued_at_the_cost_on_file(
            self, client, test_tenant, analyst_headers, supplier, cost):
        tid = test_tenant["id"]
        _person(client, tid, approver=True)
        _rule(tid)
        _catalogue(tid, "BIG", 60.0)
        r = _manual(client, analyst_headers, supplier,
                    [{"sku": "BIG", "qty": 100, "unit_cost": cost}])
        assert r.status_code == 201, r.text
        po = r.json()["data"]["id"]
        with pytest.raises(AppError) as exc:
            approvals.assert_sendable(tid, po_log_id=po)
        assert exc.value.code == "po_approval_required"
        req = approvals.requirement(tid, approvals._get_po(tid, po))
        assert req["amount"] == 6000.0 and req["amount_known"] is True
        # The price on the order is what the buyer wrote.
        line = query_one("SELECT unit_cost FROM inventory_po_items WHERE po_log_id = %s", (po,))
        assert line["unit_cost"] == cost
        # The listing says the same as the gate.
        row = next(x for x in client.get("/api/v1/inventory/po-history", headers=analyst_headers)
                   .json()["data"] if x["id"] == po)
        assert row["approval"] == {"required": True, "status": "approval_needed"}

    def test_a_small_unpriced_order_still_goes_out(self, test_tenant):
        tid = test_tenant["id"]
        _rule(tid)
        _catalogue(tid, "SMALL", 10.0)
        approvals.assert_sendable(tid, po_log_id=_direct(tid, [{"sku": "SMALL", "final_qty": 5}]))

    @pytest.mark.parametrize("lines", [
        [{"sku": "NOWHERE", "final_qty": 5}],
        [{"sku": "NOWHERE", "final_qty": 5, "unit_cost": 0}],
        # A priced line in front of an unknown one does not set the total.
        [{"sku": "OK", "final_qty": 1, "unit_cost": 10.0}, {"sku": "NOWHERE", "final_qty": 5}],
        # A currency with no exchange rate hides a value as well as no price does.
        [{"sku": "USD", "final_qty": 9, "unit_cost": 900.0, "currency": "USD"}],
    ])
    def test_an_order_of_unknown_value_needs_approval_and_can_get_it(
            self, client, test_tenant, analyst_headers, lines):
        tid = test_tenant["id"]
        _, approver = _person(client, tid, approver=True)
        _rule(tid)
        po = _direct(tid, lines)
        with pytest.raises(AppError):
            approvals.assert_sendable(tid, po_log_id=po)
        asked = client.post(f"{PO}/{po}/approval/request", headers=analyst_headers)
        assert asked.status_code in (200, 201), asked.text
        assert asked.json()["data"]["amount_known"] is False
        # Nobody is told a made-up figure.
        item = client.get("/api/v1/inventory/po-approval/pending", headers=approver
                          ).json()["data"]["items"][0]
        assert item["po_log_id"] == po and item["amount"] is None
        done = client.post(f"{PO}/{po}/approval/approve", headers=approver)
        assert done.status_code == 200, done.text
        approvals.assert_sendable(tid, po_log_id=po)
        row = query_one("SELECT approval_status FROM inventory_po_log WHERE id = %s", (po,))
        assert row["approval_status"] == "approved"

    def test_an_unknown_value_travels_to_the_approver_as_unknown(self, test_tenant):
        """A message that says 0 would be a lie, and one refused for a missing
        amount would never arrive."""
        from backend.notifications import outbox
        tid = test_tenant["id"]
        assert outbox.check_params("whatsapp", "po_approval_link", {
            "po_log_id": "p", "amount": None, "decision_token": "t"}) is None
        assert outbox.check_params("email", "po_approval_decision", {
            "po_log_id": "p", "amount": None, "approved": True}) is None
        for text in (outbox._amount_text(tid, None), approvals._amount_text(tid, None)):
            assert "0" not in text and text != ""

    def test_an_unknown_value_is_never_self_approved(self, client, test_tenant):
        tid = test_tenant["id"]
        me, mine = _person(client, tid, approver=True)
        _rule(tid, self_approve_below=9000)
        po = _direct(tid, [{"sku": "NOWHERE", "final_qty": 5}])
        assert client.post(f"{PO}/{po}/approval/request", headers=mine).json()["error_code"] \
            == "po_approval_no_approver"
        _person(client, tid, approver=True)
        assert client.post(f"{PO}/{po}/approval/request", headers=mine).status_code in (200, 201)
        refused = client.post(f"{PO}/{po}/approval/approve", headers=mine)
        assert refused.status_code == 403
        # The cost turns up on file after the request: the request still says 0.
        _catalogue(tid, "NOWHERE", 5000.0)
        assert client.post(f"{PO}/{po}/approval/approve", headers=mine).status_code == 403
        assert query_one("SELECT approval_status FROM inventory_po_log WHERE id = %s", (po,)
                         )["approval_status"] == "pending_approval"

    def test_approved_while_unknown_is_asked_again_when_the_value_appears(
            self, client, test_tenant, analyst_headers):
        tid = test_tenant["id"]
        _, approver = _person(client, tid, approver=True)
        _rule(tid)
        po = _direct(tid, [{"sku": "LATE", "final_qty": 100}])
        client.post(f"{PO}/{po}/approval/request", headers=analyst_headers)
        assert client.post(f"{PO}/{po}/approval/approve", headers=approver).status_code == 200
        approvals.assert_sendable(tid, po_log_id=po)
        _catalogue(tid, "LATE", 100.0)
        with pytest.raises(AppError):
            approvals.assert_sendable(tid, po_log_id=po)

    def test_a_rule_whose_scope_does_not_match_leaves_it_alone(self, test_tenant, supplier):
        tid = test_tenant["id"]
        _rule(tid, supplier_id=supplier["id"])
        approvals.assert_sendable(tid, po_log_id=_direct(tid, [{"sku": "NOWHERE", "final_qty": 5}]))

    def test_without_a_rule_nothing_changes(self, client, test_tenant, analyst_headers, supplier):
        tid = test_tenant["id"]
        r = _manual(client, analyst_headers, supplier, [{"sku": "NOWHERE", "qty": 5}])
        assert r.status_code == 201, r.text
        assert "budget_warnings" not in r.json()["data"]
        approvals.assert_sendable(tid, po_log_id=r.json()["data"]["id"])
        row = client.get("/api/v1/inventory/po-history", headers=analyst_headers).json()["data"][0]
        assert "approval" not in row

    def test_a_chain_does_not_let_an_unpriced_line_pick_a_lower_band(self, test_tenant):
        tid = test_tenant["id"]
        chain = query_one("INSERT INTO approval_chains (tenant_id, name, created_by) "
                          "VALUES (%s, 'c', 't') RETURNING id", (tid,))["id"]
        for amount, role in ((1000, "analyst"), (9000, "admin")):
            execute("INSERT INTO approval_chain_bands (tenant_id, chain_id, min_amount, levels) "
                    "VALUES (%s, %s, %s, %s::jsonb)",
                    (tid, chain, amount, json.dumps([{"kind": "role", "role": role}])))
        _catalogue(tid, "CHEAP", 10.0)
        _catalogue(tid, "DEAR", 100.0)
        req = lambda lines: approvals.requirement(  # noqa: E731
            tid, approvals._get_po(tid, _direct(tid, lines)))
        assert req([{"sku": "CHEAP", "final_qty": 5}])["status"] == "not_required"
        zero = req([{"sku": "DEAR", "final_qty": 20, "unit_cost": 0}])      # 2,000
        assert zero["required"] is True and zero["chain"]["min_amount"] == 1000.0
        mixed = req([{"sku": "CHEAP", "final_qty": 5}, {"sku": "NOWHERE", "final_qty": 5}])
        assert mixed["required"] is True and mixed["amount_known"] is False
        assert mixed["chain"]["min_amount"] == 9000.0
        # Nothing known at all: unresolved, as before.
        assert req([{"sku": "NOWHERE", "final_qty": 5, "unit_cost": 0}])["chain"]["reason"] \
            == "amount_unknown"


# ── Hard budgets ─────────────────────────────────────────────────────────────

class TestHardBudgets:

    @pytest.mark.parametrize("cost", [None, 0])
    def test_an_unpriced_order_counts_at_the_cost_on_file(
            self, client, test_tenant, analyst_headers, supplier, cost):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100.0)
        _catalogue(tid, "BIG", 10.0)
        r = _manual(client, analyst_headers, supplier,
                    [{"sku": "BIG", "qty": 50, "unit_cost": cost}])
        assert r.status_code == 409 and r.json()["error_code"] == "purchase_budget_hard_cap", r.text
        assert r.json()["error_params"]["order_value"] == 500.0
        r = _log(client, analyst_headers, tid, [{"sku": "BIG", "final_qty": 50, "unit_cost": cost}])
        assert r.status_code == 409 and r.json()["error_code"] == "purchase_budget_hard_cap", r.text
        assert _count(tid) == 0

    def test_an_imported_order_priced_at_zero_counts_too(
            self, client, test_tenant, analyst_headers, supplier):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100.0)
        _catalogue(tid, "BIG", 10.0)
        text = f"order_ref,supplier,sku,qty,unit_cost\nA,{supplier['name']},BIG,50,0\n"
        d = client.post(IMPORT, headers=analyst_headers,
                        files={"file": ("o.csv", text.encode(), "text/csv")}).json()["data"]
        assert d["created_orders"] == 0
        assert d["errors"][0]["params"]["reason"] == "purchase_budget_hard_cap", d
        assert _count(tid) == 0

    def test_unpriced_orders_use_up_the_budget(
            self, client, test_tenant, analyst_headers, supplier):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100.0)
        _catalogue(tid, "MID", 10.0)
        first = _manual(client, analyst_headers, supplier, [{"sku": "MID", "qty": 6}])
        assert first.status_code == 201, first.text
        again = _manual(client, analyst_headers, supplier, [{"sku": "MID", "qty": 6}])
        assert again.status_code == 409, again.text
        assert again.json()["error_params"]["remaining"] == 40.0
        assert _count(tid) == 1

    def test_a_line_status_the_server_does_not_know_is_still_checked(
            self, client, test_tenant, analyst_headers):
        """`status: "Approved"` was read as "not ordered" by the budget and as
        ordered by the writer."""
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100.0)
        for status in ("Approved", "MODIFIED", "whatever"):
            r = _log(client, analyst_headers, tid,
                     [{"sku": "X", "final_qty": 50, "unit_cost": 10.0, "status": status}])
            assert r.status_code == 409, (status, r.text)
        assert _count(tid) == 0

    def test_an_unknown_cost_is_refused_by_a_hard_cap_unless_an_admin_overrides(
            self, client, test_tenant, analyst_headers, auth_headers, supplier):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100000.0)
        lines = [{"sku": "NOWHERE", "qty": 5}]
        r = _manual(client, analyst_headers, supplier, lines)
        assert r.status_code == 409
        assert r.json()["error_code"] == "purchase_budget_cost_unknown"
        assert r.json()["error_params"] == {"unknown_cost_lines": 1, "override_possible": False}
        r = _manual(client, analyst_headers, supplier, lines, budget_override_reason="urgent")
        assert r.status_code == 403
        r = _manual(client, auth_headers, supplier, lines)
        assert r.status_code == 409 and r.json()["error_params"]["override_possible"] is True
        assert _count(tid) == 0
        ok = _manual(client, auth_headers, supplier, lines, budget_override_reason="new product")
        assert ok.status_code == 201, ok.text
        assert _count(tid) == 1
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                         "AND action = 'purchase_budget.override'", (tid,))) == 1

    def test_a_soft_budget_does_not_mind_an_unknown_cost(
            self, client, test_tenant, analyst_headers, supplier):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 1000.0, hard=False)
        r = _manual(client, analyst_headers, supplier, [{"sku": "NOWHERE", "qty": 5}])
        assert r.status_code == 201 and "budget_warnings" not in r.json()["data"]
        assert _count(tid) == 1


# ── Two orders at once ───────────────────────────────────────────────────────

class TestRace:

    @staticmethod
    def _widen_the_window(monkeypatch):
        real = budgets.check_order

        def slow(*a, **kw):
            out = real(*a, **kw)
            time.sleep(0.4)
            return out
        monkeypatch.setattr(budgets, "check_order", slow)

    def test_two_orders_at_once_cannot_both_fit(
            self, client, test_tenant, analyst_headers, supplier, monkeypatch):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100.0)
        self._widen_the_window(monkeypatch)
        session = completed_session(tid)

        def manual():
            return _manual(client, analyst_headers, supplier,
                           [{"sku": "R", "qty": 9, "unit_cost": 10.0}])

        def cart():
            return client.post(LOG_PO, params={"session_id": session}, headers=analyst_headers,
                               json={"items": [{"sku": "R", "supplier": "Acme", "final_qty": 9,
                                                "unit_cost": 10.0, "status": "approved"}]})

        def imported():
            text = f"order_ref,supplier,sku,qty,unit_cost\nZ,{supplier['name']},R,9,10\n"
            return client.post(IMPORT, headers=analyst_headers,
                               files={"file": ("o.csv", text.encode(), "text/csv")})
        _catalogue(tid, "R", 10.0)
        with ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(f) for f in (manual, cart, imported)]
            answers = [j.result(timeout=60) for j in jobs]
        # Whoever came first; the other two were measured against that order.
        assert _count(tid) == 1, [a.text for a in answers]
        created = [a.status_code == 201 for a in answers[:2]] + [
            answers[2].json()["data"]["created_orders"] == 1]
        assert created.count(True) == 1
        spent = query_one("SELECT SUM(final_qty * unit_cost) AS v FROM inventory_po_items "
                          "WHERE tenant_id = %s", (tid,))["v"]
        assert spent == 90.0

    def test_a_burst_on_a_small_pool_neither_hangs_nor_runs_out(
            self, client, test_tenant, analyst_headers, supplier, monkeypatch):
        """The lock holds a connection while the order inside needs another."""
        import psycopg2.extras
        import psycopg2.pool
        from backend.config import settings
        from backend.db import connection as db
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 35.0)
        small = psycopg2.pool.ThreadedConnectionPool(
            1, 6, settings.database_url, cursor_factory=psycopg2.extras.RealDictCursor)
        with monkeypatch.context() as m:
            m.setattr(db, "_pool", small)
            with ThreadPoolExecutor(10) as pool:
                answers = list(pool.map(lambda _: _manual(
                    client, analyst_headers, supplier,
                    [{"sku": "R", "qty": 1, "unit_cost": 10.0}]), range(10)))
        small.closeall()
        assert sorted(a.status_code for a in answers) == [201] * 3 + [409] * 7
        assert _count(tid) == 3

    def test_no_hard_cap_takes_no_lock(
            self, client, test_tenant, analyst_headers, supplier, monkeypatch):
        tid = test_tenant["id"]
        _budget(client, analyst_headers, 100.0, hard=False)
        monkeypatch.setattr(budgets, "_lock_tenant",
                            lambda *_a: pytest.fail("no hard cap: nothing to serialize"))
        r = _manual(client, analyst_headers, supplier, [{"sku": "R", "qty": 1, "unit_cost": 1.0}])
        assert r.status_code == 201 and _count(tid) == 1
