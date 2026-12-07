"""Purchasing autopilot by exception (backend/inventory/po_autopilot_service.py).

A rule per supplier lets StockAI write the order the plan already recommends
(PEDIR_YA) when every condition holds; every other line stays for a person,
with a reason code. Every assertion reads the database.
"""
from datetime import date
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one

BASE = "/api/v1/inventory/autopilot"


def _forecast(value: float, n: int = 14):
    return {"lightgbm": {"forecast": [{"value": value}] * n}}


def _po_count(tid: str) -> int:
    return int(query_one(
        "SELECT COUNT(*)::int AS n FROM inventory_po_log WHERE tenant_id = %s "
        "AND source = 'autopilot'", (tid,))["n"])


def _rule_row(tid: str, supplier_id: str):
    return query_one("SELECT * FROM po_autopilot_rules WHERE tenant_id = %s AND supplier_id = %s",
                     (tid, supplier_id))


class Plan:
    """A tenant whose active plan asks to order now from one or more suppliers."""

    def __init__(self, tid: str, user_id: str):
        from backend.db import session_store
        from backend.sessions.service import create_session, force_status
        self.tid = tid
        self.user_id = user_id
        self.sid = create_session(tid, user_id, "autopilot")["id"]
        force_status(tid, self.sid, "COMPLETED")
        self.forecasts: dict = {}
        self.quality: dict = {}
        self.session_store = session_store

    def supplier(self, name=None) -> dict:
        from backend.inventory import supplier_service as sup_svc
        return sup_svc.create_supplier(self.tid, {"name": name or f"Prov-{uuid4().hex[:6]}"})

    def sku(self, supplier: dict, *, unit_cost=5.0, lead_time=7, receptions=3,
            demand=10.0, stock=5, quality=None) -> str:
        """A SKU that needs ordering now: 5 on hand against 10/day, 7-day lead."""
        from backend.inventory import service as inv_svc
        sku = f"AP_{uuid4().hex[:8]}"
        data = {"current_stock": stock, "moq": 1, "supplier": supplier["name"],
                "warehouse": "principal"}
        if unit_cost is not None:
            data["unit_cost"] = unit_cost
        if lead_time is not None:
            data["lead_time_days"] = lead_time
        inv_svc.upsert_stock(self.tid, sku, data)
        self.forecasts[sku] = _forecast(demand)
        self.session_store.set_forecasts(self.tid, self.sid, self.forecasts)
        if quality is not None:
            self.quality[sku] = quality
            self.session_store.set_training_result(self.tid, self.sid,
                                                   {"data_quality": self.quality})
        for _ in range(receptions):
            self._received_order(supplier, sku)
        return sku

    def _received_order(self, supplier: dict, sku: str) -> None:
        po = query_one(
            """INSERT INTO inventory_po_log (tenant_id, reception_status, received_at, source)
               VALUES (%s, 'received', NOW(), 'manual') RETURNING id""", (self.tid,))
        execute(
            """INSERT INTO inventory_po_items
                   (po_log_id, tenant_id, sku, supplier, supplier_id, final_qty,
                    received_qty, status, warehouse)
               VALUES (%s, %s, %s, %s, %s, 10, 10, 'approved', 'principal')""",
            (po["id"], self.tid, sku, supplier["name"], supplier["id"]))

    def row(self, sku: str) -> dict:
        from backend.inventory import service as inv_svc
        return next(i for i in inv_svc.get_inventory_status(self.tid, self.sid) if i["sku"] == sku)


@pytest.fixture
def plan(test_tenant, registered_user):
    return Plan(test_tenant["id"], registered_user["user"]["id"])


def _save(client, headers, supplier_id, **body):
    return client.put(f"{BASE}/rules/{supplier_id}", json=body, headers=headers)


def _enable(client, headers, supplier_id, **extra):
    body = {"enabled": True, "max_order_total": 100000, **extra}
    resp = _save(client, headers, supplier_id, **body)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


# ── Rules ────────────────────────────────────────────────────────────────────

class TestRules:
    def test_viewer_cannot_save_a_rule_and_nothing_is_written(self, client, viewer_headers, plan):
        sup = plan.supplier()
        resp = _save(client, viewer_headers, sup["id"], enabled=True, max_order_total=500)
        assert resp.status_code == 403
        assert _rule_row(plan.tid, sup["id"]) is None

    def test_analyst_saves_a_draft_rule_with_the_agreed_defaults(self, client, analyst_headers, plan):
        sup = plan.supplier()
        resp = _save(client, analyst_headers, sup["id"], enabled=True, max_order_total=500)
        assert resp.status_code == 200, resp.text
        row = _rule_row(plan.tid, sup["id"])
        assert row["enabled"] is True and row["mode"] == "draft"
        assert float(row["max_order_total"]) == 500.0
        assert row["min_receptions"] == 3 and row["require_within_budget"] is True
        assert row["approve_authority_id"] is None

    def test_a_rule_needs_a_ceiling(self, client, analyst_headers, plan):
        sup = plan.supplier()
        resp = _save(client, analyst_headers, sup["id"], enabled=True)
        assert resp.status_code == 422
        assert resp.json()["error_code"] == "po_autopilot_rule_invalid"
        assert _rule_row(plan.tid, sup["id"]) is None

    def test_an_analyst_cannot_let_the_rule_approve(self, client, analyst_headers, plan):
        sup = plan.supplier()
        _enable(client, analyst_headers, sup["id"])
        resp = _save(client, analyst_headers, sup["id"], mode="approve")
        assert resp.status_code == 403
        assert resp.json()["error_code"] == "po_autopilot_approve_requires_admin"
        assert _rule_row(plan.tid, sup["id"])["mode"] == "draft"

    def test_an_admin_can_and_signs_the_authority(self, client, auth_headers, analyst_headers,
                                                  plan, registered_user):
        sup = plan.supplier()
        _enable(client, auth_headers, sup["id"], mode="approve")
        row = _rule_row(plan.tid, sup["id"])
        assert row["mode"] == "approve"
        assert row["approve_authority_id"] == registered_user["user"]["id"]
        # And an analyst may not then raise the ceiling under that authority.
        resp = _save(client, analyst_headers, sup["id"], max_order_total=9_999_999)
        assert resp.status_code == 403
        assert float(_rule_row(plan.tid, sup["id"])["max_order_total"]) == 100000.0

    def test_another_tenants_supplier_is_not_found(self, client, analyst_headers,
                                                   make_tenant_user_headers):
        from backend.inventory import supplier_service as sup_svc
        _, other_tid = make_tenant_user_headers("analyst", return_tenant_id=True)
        foreign = sup_svc.create_supplier(other_tid, {"name": "Foreign"})
        resp = _save(client, analyst_headers, foreign["id"], enabled=True, max_order_total=10)
        assert resp.status_code == 404
        assert query_one("SELECT 1 AS x FROM po_autopilot_rules WHERE supplier_id = %s",
                         (foreign["id"],)) is None

    def test_saving_a_rule_is_audited(self, client, analyst_headers, plan):
        sup = plan.supplier()
        _enable(client, analyst_headers, sup["id"])
        row = query_one(
            "SELECT context FROM activity_logs WHERE tenant_id = %s "
            "AND action = 'audit.autopilot_rule.saved'", (plan.tid,))
        assert row is not None
        assert row["context"]["after"]["enabled"] is True


# ── Preview ──────────────────────────────────────────────────────────────────

class TestPreview:
    def test_preview_shows_the_order_and_each_held_line_and_writes_nothing(
            self, client, viewer_headers, analyst_headers, plan):
        sup = plan.supplier()
        ok_sku = plan.sku(sup)
        new_sku = plan.sku(sup, receptions=1)
        assert plan.row(ok_sku)["signal"] == "PEDIR_YA"
        _enable(client, analyst_headers, sup["id"])

        resp = client.get(f"{BASE}/preview", headers=viewer_headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        block = next(b for b in data["suppliers"] if b["supplier_id"] == sup["id"])
        assert [l["sku"] for o in block["orders"] for l in o["lines"]] == [ok_sku]
        held = {e["sku"]: e["reasons"] for e in block["exceptions"]}
        assert held[new_sku] == [{"code": "too_few_receptions",
                                  "params": {"have": 1, "need": 3}}]
        assert _po_count(plan.tid) == 0

    def test_every_exception_has_a_code(self, client, analyst_headers, plan):
        sup = plan.supplier()
        no_cost = plan.sku(sup, unit_cost=None)
        shaky = plan.sku(sup, quality={"has_min_history": False, "quality_score": 0.9})
        low = plan.sku(sup, quality={"has_min_history": True, "quality_score": 0.3})
        fine = plan.sku(sup, quality={"has_min_history": True, "quality_score": 0.95})
        _enable(client, analyst_headers, sup["id"])
        data = client.get(f"{BASE}/preview", headers=analyst_headers).json()["data"]
        block = next(b for b in data["suppliers"] if b["supplier_id"] == sup["id"])
        codes = {e["sku"]: [r["code"] for r in e["reasons"]] for e in block["exceptions"]}
        assert codes[no_cost] == ["unit_cost_missing"]
        assert codes[shaky] == ["data_quality_alert"]
        assert codes[low] == ["data_quality_alert"]
        assert fine not in codes
        assert [l["sku"] for o in block["orders"] for l in o["lines"]] == [fine]

    def test_assumed_cost_or_lead_time_are_exceptions(self):
        """`default` is StockAI's own assumption, not the customer's figure: the
        autopilot never orders on it."""
        from backend.inventory.po_autopilot_service import _line_reasons
        rule = {"min_receptions": 0}
        row = {"sku": "X", "unit_cost": 5.0, "unit_cost_source": "default",
               "lead_time_source": "default"}
        codes = [r["code"] for r in _line_reasons(row, rule, {}, {}, False)]
        assert codes == ["unit_cost_assumed", "lead_time_assumed"]
        row = {**row, "unit_cost_source": "user", "lead_time_source": "user"}
        assert _line_reasons(row, rule, {}, {}, False) == []

    def test_an_order_over_the_ceiling_is_held_whole(self, client, analyst_headers, plan):
        sup = plan.supplier()
        a = plan.sku(sup, unit_cost=100.0)
        _enable(client, analyst_headers, sup["id"], max_order_total=1)
        data = client.get(f"{BASE}/preview", headers=analyst_headers).json()["data"]
        block = next(b for b in data["suppliers"] if b["supplier_id"] == sup["id"])
        assert block["orders"] == []
        reason = block["exceptions"][0]["reasons"][0]
        assert block["exceptions"][0]["sku"] == a
        assert reason["code"] == "order_over_max_total" and reason["params"]["max"] == 1.0

    def test_no_rule_says_so(self, client, analyst_headers, plan):
        data = client.get(f"{BASE}/preview", headers=analyst_headers).json()["data"]
        assert data["suppliers"] == [] and data["outcome_reason"] == "no_rules"

    def test_another_tenant_sees_none_of_it(self, client, analyst_headers, plan,
                                            make_tenant_user_headers):
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, analyst_headers, sup["id"])
        other = make_tenant_user_headers("analyst")
        assert client.get(f"{BASE}/rules", headers=other).json()["data"]["items"] == []
        assert client.get(f"{BASE}/preview", headers=other).json()["data"]["suppliers"] == []


# ── Run now ──────────────────────────────────────────────────────────────────

class TestRunNow:
    def test_viewer_cannot_run_and_nothing_is_written(self, client, viewer_headers,
                                                      analyst_headers, plan):
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, analyst_headers, sup["id"])
        assert client.post(f"{BASE}/run", headers=viewer_headers).status_code == 403
        assert _po_count(plan.tid) == 0
        assert query_one("SELECT 1 AS x FROM po_autopilot_runs WHERE tenant_id = %s",
                         (plan.tid,)) is None

    def test_analyst_run_writes_the_recommended_order_tagged_and_audited(
            self, client, analyst_headers, analyst_user, plan):
        sup = plan.supplier()
        sku = plan.sku(sup)
        held = plan.sku(sup, receptions=0)
        expected_qty = plan.row(sku)["recommended_qty"]
        rule = _enable(client, analyst_headers, sup["id"])

        resp = client.post(f"{BASE}/run", headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        summary = resp.json()["data"]
        assert summary["outcome"] == "created" and summary["orders_created"] == 1

        po = query_one("SELECT * FROM inventory_po_log WHERE tenant_id = %s AND source = 'autopilot'",
                       (plan.tid,))
        assert po["sent_at"] is None, "the autopilot never sends"
        assert po["approval_status"] is None, "draft mode approves nothing"
        assert po["session_id"] == plan.sid
        lines = query("SELECT sku, final_qty, supplier_id, signal FROM inventory_po_items "
                      "WHERE po_log_id = %s", (po["id"],))
        assert [(l["sku"], float(l["final_qty"]), l["supplier_id"], l["signal"]) for l in lines] \
            == [(sku, float(expected_qty), sup["id"], "PEDIR_YA")]

        event = query_one("SELECT user_id, resource, context FROM activity_logs "
                          "WHERE tenant_id = %s AND action = 'purchase.order_autopilot'", (plan.tid,))
        assert event["resource"] == po["id"]
        assert event["user_id"] == analyst_user["user"]["id"]
        assert event["context"]["autopilot_rule"] == rule["id"]
        assert "within_max_total" in event["context"]["autopilot_checks"]

        run = query_one("SELECT * FROM po_autopilot_runs WHERE tenant_id = %s", (plan.tid,))
        assert run["status"] == "completed" and run["trigger"] == "manual"
        assert run["summary"]["lines_held"] == 1
        assert run["summary"]["exceptions"][0]["sku"] == held

    def test_the_order_is_reversible_with_the_existing_cancel(self, client, analyst_headers, plan):
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, analyst_headers, sup["id"])
        po_id = client.post(f"{BASE}/run", headers=analyst_headers).json()["data"]["created"][0]["po_log_id"]
        resp = client.post(f"/api/v1/inventory/po/{po_id}/cancel", json={"reason": "not now"},
                           headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        assert query_one("SELECT cancelled_at FROM inventory_po_log WHERE id = %s",
                         (po_id,))["cancelled_at"] is not None

    def test_a_second_run_does_not_order_the_same_goods_again(self, client, analyst_headers, plan):
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, analyst_headers, sup["id"])
        client.post(f"{BASE}/run", headers=analyst_headers)
        second = client.post(f"{BASE}/run", headers=analyst_headers).json()["data"]
        assert second["orders_created"] == 0
        assert second["outcome_reason"] == "no_lines_to_order"
        assert _po_count(plan.tid) == 1

    def test_a_run_that_writes_nothing_says_why(self, client, analyst_headers, plan):
        sup = plan.supplier()
        plan.sku(sup, receptions=0)
        _enable(client, analyst_headers, sup["id"])
        summary = client.post(f"{BASE}/run", headers=analyst_headers).json()["data"]
        assert summary["outcome"] == "nothing_created"
        assert summary["outcome_reason"] == "all_lines_held"
        stored = query_one("SELECT outcome, summary FROM po_autopilot_runs WHERE tenant_id = %s",
                           (plan.tid,))
        assert stored["outcome"] == "nothing_created"
        assert stored["summary"]["outcome_reason"] == "all_lines_held"
        event = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s "
                          "AND action = 'purchase.autopilot_run'", (plan.tid,))
        assert event["context"]["reason"] == "autopilot_lines_held"

    def test_a_run_with_no_enabled_rule_says_why(self, client, analyst_headers, plan):
        summary = client.post(f"{BASE}/run", headers=analyst_headers).json()["data"]
        assert summary["outcome_reason"] == "no_enabled_rules"
        assert _po_count(plan.tid) == 0

    def test_one_failing_order_does_not_stop_the_others(self, client, analyst_headers, plan,
                                                        monkeypatch):
        from backend.inventory import roi_service
        good, bad = plan.supplier("Good supplier"), plan.supplier("Bad supplier")
        good_sku = plan.sku(good)
        bad_sku = plan.sku(bad)
        _enable(client, analyst_headers, good["id"])
        _enable(client, analyst_headers, bad["id"])
        real = roi_service.log_po_generation

        def flaky(tenant_id, session_id, items, **kw):
            if items[0]["supplier_id"] == bad["id"]:
                raise RuntimeError("disk on fire")
            return real(tenant_id, session_id, items, **kw)

        monkeypatch.setattr(roi_service, "log_po_generation", flaky)
        summary = client.post(f"{BASE}/run", headers=analyst_headers).json()["data"]
        assert summary["orders_created"] == 1 and summary["orders_failed"] == 1
        failed = next(e for e in summary["exceptions"] if e["sku"] == bad_sku)
        assert failed["reasons"] == [{"code": "creation_failed",
                                      "params": {"error_code": "unexpected"}}]
        skus = [r["sku"] for r in query(
            "SELECT i.sku FROM inventory_po_items i JOIN inventory_po_log l ON l.id = i.po_log_id "
            "WHERE l.tenant_id = %s AND l.source = 'autopilot'", (plan.tid,))]
        assert skus == [good_sku]

    def test_over_a_budget_the_order_is_held(self, client, analyst_headers, plan,
                                             registered_user):
        from backend.inventory import purchase_budget_service as budgets
        sup = plan.supplier()
        plan.sku(sup)
        budgets.create(plan.tid, registered_user["user"]["id"], None, {
            "period_type": "month", "period_start": date.today().replace(day=1).isoformat(),
            "amount": 1, "currency": budgets._tenant_currency(plan.tid),
            "scope_type": "company", "hard_cap": False})
        _enable(client, analyst_headers, sup["id"])
        summary = client.post(f"{BASE}/run", headers=analyst_headers).json()["data"]
        assert summary["orders_created"] == 0
        assert summary["exceptions"][0]["reasons"][0]["code"] == "over_budget"
        assert _po_count(plan.tid) == 0


# ── Approve mode ─────────────────────────────────────────────────────────────

class TestApproveMode:
    def test_approve_mode_records_the_approval_under_the_admin(self, client, auth_headers,
                                                                 plan, registered_user):
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, auth_headers, sup["id"], mode="approve")
        summary = client.post(f"{BASE}/run", headers=auth_headers).json()["data"]
        created = summary["created"][0]
        assert created["approval"]["status"] == "approved"
        po = query_one("SELECT approval_status, approved_amount, sent_at FROM inventory_po_log "
                       "WHERE id = %s", (created["po_log_id"],))
        assert po["approval_status"] == "approved" and po["sent_at"] is None
        appr = query_one("SELECT * FROM po_approvals WHERE po_log_id = %s", (created["po_log_id"],))
        assert appr["status"] == "approved" and appr["decided_channel"] == "autopilot"
        assert appr["decided_by"] == registered_user["user"]["id"]

    def test_an_order_an_approval_rule_reserves_for_another_person_stays_a_draft(
            self, client, auth_headers, plan, registered_user):
        from backend.inventory import po_approval_service as approvals
        sup = plan.supplier()
        plan.sku(sup)
        approvals.set_approver(plan.tid, registered_user["user"]["id"], True)
        approvals.create_rule(plan.tid, registered_user["user"]["id"], {"threshold": 1})
        _enable(client, auth_headers, sup["id"], mode="approve")
        created = client.post(f"{BASE}/run", headers=auth_headers).json()["data"]["created"][0]
        assert created["approval"] == {"status": "draft", "reason": "approval_needs_another_person"}
        assert query_one("SELECT approval_status FROM inventory_po_log WHERE id = %s",
                         (created["po_log_id"],))["approval_status"] is None
        assert query_one("SELECT 1 AS x FROM po_approvals WHERE po_log_id = %s",
                         (created["po_log_id"],)) is None

    def test_an_authority_who_is_no_longer_admin_approves_nothing(
            self, client, auth_headers, plan, registered_user):
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, auth_headers, sup["id"], mode="approve")
        execute("UPDATE users SET role = 'analyst' WHERE id = %s", (registered_user["user"]["id"],))
        from backend.inventory import po_autopilot_service as svc
        summary = svc.run(plan.tid, actor="system", trigger="manual")
        assert summary["created"][0]["approval"]["reason"] == "approval_authority_missing"


# ── The daily pass ───────────────────────────────────────────────────────────

class TestDailyRun:
    def test_runs_once_per_tenant_per_day(self, client, analyst_headers, plan):
        from backend.inventory import po_autopilot_service as svc
        sup = plan.supplier()
        plan.sku(sup)
        _enable(client, analyst_headers, sup["id"])
        assert svc.run(plan.tid, actor="system", trigger="schedule")["orders_created"] == 1
        assert svc.run(plan.tid, actor="system", trigger="schedule") is None
        runs = query("SELECT trigger FROM po_autopilot_runs WHERE tenant_id = %s", (plan.tid,))
        assert [r["trigger"] for r in runs] == ["schedule"]
        assert _po_count(plan.tid) == 1
        event = query_one("SELECT user_id FROM activity_logs WHERE tenant_id = %s "
                          "AND action = 'purchase.order_autopilot'", (plan.tid,))
        assert event["user_id"] == "system"

    def test_the_daily_pass_skips_tenants_with_no_enabled_rule(self, client, analyst_headers, plan):
        from backend.inventory import po_autopilot_service as svc
        sup = plan.supplier()
        plan.sku(sup)
        _save(client, analyst_headers, sup["id"], enabled=False, max_order_total=1000)
        svc.run_daily_po_autopilot()
        assert query_one("SELECT 1 AS x FROM po_autopilot_runs WHERE tenant_id = %s",
                         (plan.tid,)) is None
        assert _po_count(plan.tid) == 0

    def test_a_run_in_progress_blocks_a_second_one(self, client, analyst_headers, plan):
        execute("INSERT INTO po_autopilot_runs (tenant_id, run_date, trigger, actor) "
                "VALUES (%s, CURRENT_DATE, 'manual', 'x')", (plan.tid,))
        resp = client.post(f"{BASE}/run", headers=analyst_headers)
        assert resp.status_code == 409
        assert resp.json()["error_code"] == "po_autopilot_run_in_progress"

    def test_a_stale_run_does_not_block_forever(self, client, analyst_headers, plan):
        execute("INSERT INTO po_autopilot_runs (tenant_id, run_date, trigger, actor, started_at) "
                "VALUES (%s, CURRENT_DATE, 'manual', 'x', NOW() - INTERVAL '2 hours')", (plan.tid,))
        assert client.post(f"{BASE}/run", headers=analyst_headers).status_code == 200
        stale = query_one("SELECT status, outcome FROM po_autopilot_runs WHERE tenant_id = %s "
                          "AND actor = 'x'", (plan.tid,))
        assert stale["status"] == "failed" and stale["outcome"] == "abandoned"


class TestTenantData:
    def test_both_tables_are_exported_and_erased_with_the_tenant(self):
        from backend.tenants import data_export
        exported = {spec[0] for spec in data_export._EXPORT_SPECS}
        for table in ("po_autopilot_rules", "po_autopilot_runs"):
            assert table in exported, table
            assert table in data_export._DELETE_ORDER, table
