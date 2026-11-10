"""
One completeness rule for every purchase total (docs/stability.md, row O4).

A purchase total sums the ordered lines it can value in the tenant's currency.
Two kinds of line fall out of it: a line with no unit cost, and a costed line in
another currency with no exchange rate (`value_base` NULL). Either makes the
total a floor. /impacto's hero, its monthly table and /pedidos already counted
both; the monthly recap (the e-mail the boss reads) counted only the missing
costs, so a month whose only gap was an unconverted foreign line was mailed as a
complete total. So did the scheduled report, which counted only orders with no
value at all, and the supplier scorecard. All of them now ask
`backend/inventory/value_completeness.py`.

The fixture is the case from the row: ONE costed local line plus ONE foreign
line with no rate, written through the real order path, and checked in the
database before anything is asserted about what a reader prints.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend.db.connection import execute, query, query_one
from backend.notifications.locale import render_es


def _tid(registered_user) -> str:
    return registered_user["tenant"]["id"]


def _po(tid: str, lines: list[dict], supplier: str = "Acme") -> dict:
    """One order through the real path (prices and converts the lines)."""
    from backend.inventory.roi_service import log_po_generation
    items = [{"sku": ln["sku"], "final_qty": ln["qty"], "recommended_qty": ln["qty"],
              "unit_cost": ln.get("cost"), "status": "approved", "signal": "PEDIR_YA",
              "supplier": supplier, **({"currency": ln["currency"]} if ln.get("currency") else {})}
             for ln in lines]
    return log_po_generation(tid, "sess-fx-floor", items)


def _local_plus_unconverted(tid: str) -> dict:
    """10 x 25 in the tenant's own currency + 5 x 3 USD with no USD rate."""
    po = _po(tid, [{"sku": "LOCAL", "qty": 10, "cost": 25.0},
                   {"sku": "IMPORT", "qty": 5, "cost": 3.0, "currency": "USD"}])
    # The premise, from the database: the USD line is costed, NOT converted,
    # and left out of the header's total; the header counts it.
    header = query_one("SELECT total_value, fx_unconverted_lines FROM inventory_po_log "
                       "WHERE id = %s", (po["id"],))
    assert float(header["total_value"]) == 250.0
    assert header["fx_unconverted_lines"] == 1
    items = {r["sku"]: r for r in query(
        "SELECT sku, unit_cost, currency, value_base FROM inventory_po_items "
        "WHERE po_log_id = %s", (po["id"],))}
    assert items["IMPORT"]["currency"] == "USD"
    assert items["IMPORT"]["unit_cost"] == 3.0 and items["IMPORT"]["value_base"] is None
    assert items["LOCAL"]["unit_cost"] == 25.0 and items["LOCAL"]["currency"] is None
    return po


def _this_local_month(tid: str) -> tuple[int, int]:
    from backend.inventory.roi_service import _tenant_tz
    now = datetime.now(timezone.utc).astimezone(_tenant_tz(tid))
    return now.year, now.month


class TestTheRuleItself:
    def test_either_kind_of_left_out_line_makes_a_floor(self):
        from backend.inventory.value_completeness import completeness, count_left_out
        assert completeness(lines_without_cost=0, lines_unconverted=0)["complete"] is True
        assert completeness(lines_without_cost=1, lines_unconverted=0)["complete"] is False
        assert completeness(lines_without_cost=0, lines_unconverted=1)["complete"] is False
        # A period with no ordered line has no total, not a complete one.
        assert completeness(lines_without_cost=0, lines_unconverted=0,
                            ordered_lines=0)["complete"] is False
        lines = [{"unit_cost": 1.0}, {"unit_cost": None, "currency": "USD"},
                 {"unit_cost": 2.0, "currency": "USD", "value_base": None},
                 {"unit_cost": 2.0, "currency": "USD", "value_base": 900}]
        # An uncosted foreign line is "without cost", counted once.
        assert count_left_out(lines) == (1, 1)


class TestMonthlyRecap:
    def test_an_unconverted_foreign_line_makes_the_month_a_floor(self, registered_user):
        from backend.inventory.roi_service import get_month_report
        tid = _tid(registered_user)
        _local_plus_unconverted(tid)

        r = get_month_report(tid, *_this_local_month(tid))

        assert r["has_sufficient_history"] is True
        assert r["managed_purchase_value"] == 250.0
        assert r["managed_purchase_value_complete"] is False
        assert r["managed_purchase_lines_without_cost"] == 0
        assert r["managed_purchase_lines_unconverted"] == 1

    def test_the_recap_endpoint_carries_the_same_flag_and_counts(
        self, client, auth_headers, registered_user,
    ):
        tid = _tid(registered_user)
        _local_plus_unconverted(tid)
        _po(tid, [{"sku": "BARE", "qty": 4, "cost": None}])
        year, month = _this_local_month(tid)

        res = client.get(f"/api/v1/inventory/roi/month-report?year={year}&month={month}",
                         headers=auth_headers)
        assert res.status_code == 200, res.text
        data = res.json()["data"]
        assert data["managed_purchase_value_complete"] is False
        assert data["managed_purchase_lines_without_cost"] == 1
        assert data["managed_purchase_lines_unconverted"] == 1

    def test_a_fully_valued_month_is_still_complete(self, registered_user):
        from backend.inventory.roi_service import get_month_report
        tid = _tid(registered_user)
        _po(tid, [{"sku": "A", "qty": 2, "cost": 5.0}])

        r = get_month_report(tid, *_this_local_month(tid))

        assert r["managed_purchase_value_complete"] is True
        assert (r["managed_purchase_lines_without_cost"],
                r["managed_purchase_lines_unconverted"]) == (0, 0)

    def test_the_email_prints_the_floor_and_names_the_unconverted_lines(
        self, monkeypatch, registered_user,
    ):
        from backend.inventory.roi_service import get_month_report
        from backend.notifications import email as email_mod
        tid = _tid(registered_user)
        _local_plus_unconverted(tid)
        report = get_month_report(tid, *_this_local_month(tid))

        captured = {}
        monkeypatch.setattr(email_mod, "_send",
                            lambda to, subject, html, attachment=None, **_kw:
                            captured.update(html=html))
        assert email_mod.send_monthly_roi_email("b@x.io", report, "https://s/roi") is True
        html = captured["html"]

        assert "≥ " in html
        assert render_es("roi_email_metric_purchases_unconverted", n=1) in html
        # Nothing is missing a cost, so that sentence is not invented.
        assert render_es("roi_email_metric_purchases_without_cost", n=1) not in html

    def test_a_complete_month_mails_no_floor(self, monkeypatch, registered_user):
        from backend.inventory.roi_service import get_month_report
        from backend.notifications import email as email_mod
        tid = _tid(registered_user)
        _po(tid, [{"sku": "A", "qty": 2, "cost": 5.0}])
        report = get_month_report(tid, *_this_local_month(tid))

        captured = {}
        monkeypatch.setattr(email_mod, "_send",
                            lambda to, subject, html, attachment=None, **_kw:
                            captured.update(html=html))
        email_mod.send_monthly_roi_email("b@x.io", report, "https://s/roi")
        assert "≥" not in captured["html"]
        assert render_es("roi_email_metric_purchases_floor") not in captured["html"]


class TestImpactMonthlyTable:
    def test_the_month_row_counts_the_unconverted_line(
        self, client, auth_headers, registered_user,
    ):
        tid = _tid(registered_user)
        _local_plus_unconverted(tid)

        (row,) = client.get("/api/v1/inventory/roi/monthly?months=1",
                            headers=auth_headers).json()["data"]
        assert row["total_value"] == 250.0
        assert row["total_value_complete"] is False
        assert row["lines_without_cost"] == 0
        assert row["lines_unconverted"] == 1

        hero = client.get("/api/v1/inventory/roi", headers=auth_headers).json()["data"]
        assert hero["ordered_value_complete"] is False
        assert hero["ordered_lines_unconverted"] == 1


class TestScheduledReport:
    def _summary(self, tid):
        from backend.scheduled_reports import builder
        today = datetime.now(timezone.utc).date()
        return builder.purchasing_summary(tid, today - timedelta(days=1),
                                          today + timedelta(days=1), "UTC")

    def test_a_valued_order_with_an_unconverted_line_is_a_floor(self, registered_user):
        from backend.scheduled_reports.render import _purchasing
        tid = _tid(registered_user)
        _local_plus_unconverted(tid)

        p = self._summary(tid)

        # The order HAS a value, so the old order-level count saw nothing missing.
        assert p["generated_value"] == 250.0 and p["orders_without_value"] == 0
        assert p["generated_value_complete"] is False
        assert (p["lines_without_cost"], p["lines_unconverted"]) == (0, 1)
        html = _purchasing(p, {"code": "CRC", "symbol": "₡", "decimals": 0})
        assert "≥ " in html
        assert render_es("report_value_missing_unconverted", n=1) in html

    def test_a_valued_order_with_an_uncosted_line_is_a_floor_too(self, registered_user):
        tid = _tid(registered_user)
        _po(tid, [{"sku": "A", "qty": 2, "cost": 5.0}, {"sku": "BARE", "qty": 1, "cost": None}])

        p = self._summary(tid)

        assert p["generated_value"] == 10.0 and p["orders_without_value"] == 0
        assert p["generated_value_complete"] is False
        assert (p["lines_without_cost"], p["lines_unconverted"]) == (1, 0)

    def test_a_complete_window_prints_the_plain_total(self, registered_user):
        from backend.scheduled_reports.render import _purchasing
        tid = _tid(registered_user)
        _po(tid, [{"sku": "A", "qty": 2, "cost": 5.0}])

        p = self._summary(tid)

        assert p["generated_value_complete"] is True
        assert "≥" not in _purchasing(p, {"code": "CRC", "symbol": "₡", "decimals": 0})

    def test_a_snapshot_stored_before_the_line_counts_still_renders(self):
        """Stored snapshots are re-rendered; one without the new keys falls back
        to the count of valueless orders."""
        from backend.scheduled_reports.render import _purchasing
        old = {"period": {"start": "2026-10-05", "end": "2026-10-11"}, "generated": 2,
               "sent": 0, "received": 0, "received_partially": 0,
               "generated_then_cancelled": 0, "generated_value": 100.0,
               "orders_without_value": 1}
        html = _purchasing(old, {"code": "CRC", "symbol": "₡", "decimals": 0})
        assert render_es("report_value_missing_orders", n=1) in html and "≥ " in html

    def test_the_budget_note_names_unconverted_lines(self):
        from backend.scheduled_reports.render import _budgets
        b = {"scope_type": "company", "scope_label": None, "currency": "CRC",
             "amount": 1000.0, "spent": 10.0, "committed": 0.0, "remaining": 990.0,
             "pace": None, "projected_overrun": None, "unknown_cost_lines": 0,
             "unconverted_lines": 2, "limited_by_parent": False}
        html = _budgets({"budgets": [b]}, {"code": "CRC", "symbol": "₡", "decimals": 0})
        assert render_es("report_budget_unconverted", n=2) in html


class TestSupplierScorecard:
    def test_an_unconverted_line_makes_the_purchased_value_a_floor(
        self, registered_user,
    ):
        from backend.inventory.reception_service import get_supplier_scorecard
        tid = _tid(registered_user)
        po = _local_plus_unconverted(tid)
        execute("UPDATE inventory_po_log SET reception_status = 'received', "
                "received_at = NOW() WHERE id = %s", (po["id"],))

        (row,) = [r for r in get_supplier_scorecard(tid) if r["supplier"] == "Acme"]
        assert row["purchased_value"] == 250.0
        assert row["purchased_value_complete"] is False

    def test_a_fully_valued_supplier_is_complete(self, registered_user):
        from backend.inventory.reception_service import get_supplier_scorecard
        tid = _tid(registered_user)
        po = _po(tid, [{"sku": "A", "qty": 2, "cost": 5.0}])
        execute("UPDATE inventory_po_log SET reception_status = 'received', "
                "received_at = NOW() WHERE id = %s", (po["id"],))

        (row,) = [r for r in get_supplier_scorecard(tid) if r["supplier"] == "Acme"]
        assert row["purchased_value_complete"] is True


class TestChatChannels:
    def test_whatsapp_pending_orders_print_the_floor(self, registered_user):
        from backend.whatsapp.tools import ToolContext, list_pending_pos
        tid = _tid(registered_user)
        _local_plus_unconverted(tid)
        ctx = ToolContext(tenant_id=tid, user_id=registered_user["user"]["id"], role="analyst")

        text = list_pending_pos(ctx, {})
        assert "≥ " in text

    def test_whatsapp_send_confirmation_prints_the_floor(self, registered_user):
        from backend.whatsapp.tools import ToolContext, propose_approve_po
        tid = _tid(registered_user)
        po = _local_plus_unconverted(tid)
        ctx = ToolContext(tenant_id=tid, user_id=registered_user["user"]["id"], role="analyst")

        assert "≥ " in propose_approve_po(ctx, {"po_log_id": po["id"]})["summary"]

    def test_whatsapp_send_confirmation_of_a_complete_order_has_no_floor(self, registered_user):
        from backend.whatsapp.tools import ToolContext, propose_approve_po
        tid = _tid(registered_user)
        po = _po(tid, [{"sku": "A", "qty": 2, "cost": 5.0}])
        ctx = ToolContext(tenant_id=tid, user_id=registered_user["user"]["id"], role="analyst")

        assert "≥" not in propose_approve_po(ctx, {"po_log_id": po["id"]})["summary"]

    def test_the_assistant_is_told_the_value_is_a_floor_or_unknown(self):
        from backend.assistant.context import _po_value_text
        from backend.assistant.tools import _value_fields

        class _Data:
            @staticmethod
            def money(v):
                return f"CRC {v:.0f}"

        floor = {"total_value": 250.0, "total_value_complete": False,
                 "lines_without_cost": 0, "fx_unconverted_lines": 1}
        text = _po_value_text(_Data, floor)
        assert "AT LEAST CRC 250" in text and "1 lines in another currency" in text
        assert _value_fields(floor)["total_value_is_floor"] is True
        assert _value_fields(floor)["lines_unconverted"] == 1
        # Unknown is not zero: the old context printed `total_value or 0`.
        assert "unknown" in _po_value_text(_Data, {"total_value": None})
        whole = {"total_value": 10.0, "total_value_complete": True}
        assert _po_value_text(_Data, whole) == "value CRC 10"
        assert _value_fields(whole)["total_value_is_floor"] is False
