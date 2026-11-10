"""
Math audit O4 and O10 (docs/stability.md, "Mathematical audit", Open table).

O4 — an order's `total_value` sums only the ordered lines that carry a unit
cost. /impacto's hero ("compras gestionadas"), its monthly table and every
/pedidos row printed that partial sum as THE total. §2.6 had already fixed the
same thing on the monthly recap with `managed_purchase_value_complete`; these
tests pin the same flag on the other responses that print such a sum.

O10 — the export-po CSV labelled coverage in PERIODS as "Días cobertura",
called the demand over lead time + review period "Demanda (lead time)", and
labelled the assumed default lead time "Configurado". The headers are asserted
exactly: the file is opened in Excel, where the header is the only explanation
the buyer gets.
"""

from __future__ import annotations

import csv
import io

from backend.db.connection import execute, query, query_one
from tests.fixtures.planning_sessions import completed_session, tenant_of


def _po(tid: str, lines: list[tuple[str, float, float | None, str]]) -> dict:
    """Write one order through the real path. lines: (sku, qty, unit_cost, status)."""
    from backend.inventory.roi_service import log_po_generation
    items = [{"sku": sku, "final_qty": qty, "recommended_qty": qty, "unit_cost": cost,
              "status": status, "signal": "PEDIR_YA", "supplier": "Acme"}
             for sku, qty, cost, status in lines]
    return log_po_generation(tid, "sess-value-floor", items)


def _tid(registered_user) -> str:
    return registered_user["tenant"]["id"]


class TestPurchaseOrderRowsSayWhenTheirTotalIsAFloor:
    def test_a_partly_costed_order_is_flagged_on_both_history_endpoints(
        self, client, auth_headers, registered_user,
    ):
        tid = _tid(registered_user)
        partial = _po(tid, [("COSTED", 10, 25.0, "approved"), ("BARE", 4, None, "approved")])
        full = _po(tid, [("A", 2, 5.0, "approved"), ("B", 3, 5.0, "modified")])

        # The premise, read from the database: the header sums the costed line only.
        stored = query_one("SELECT total_value FROM inventory_po_log WHERE id = %s",
                           (partial["id"],))
        assert float(stored["total_value"]) == 250.0
        bare = query("SELECT sku FROM inventory_po_items WHERE po_log_id = %s "
                     "AND unit_cost IS NULL", (partial["id"],))
        assert [r["sku"] for r in bare] == ["BARE"]

        page = client.get("/api/v1/inventory/po-history/page", headers=auth_headers)
        assert page.status_code == 200, page.text
        by_id = {r["id"]: r for r in page.json()["data"]["items"]}
        assert by_id[partial["id"]]["total_value"] == 250.0
        assert by_id[partial["id"]]["total_value_complete"] is False
        assert by_id[partial["id"]]["lines_without_cost"] == 1
        assert by_id[full["id"]]["total_value"] == 25.0
        assert by_id[full["id"]]["total_value_complete"] is True
        assert by_id[full["id"]]["lines_without_cost"] == 0

        listed = client.get("/api/v1/inventory/po-history", headers=auth_headers)
        assert listed.status_code == 200, listed.text
        by_id = {r["id"]: r for r in listed.json()["data"]}
        assert by_id[partial["id"]]["total_value_complete"] is False
        assert by_id[partial["id"]]["lines_without_cost"] == 1
        assert by_id[full["id"]]["total_value_complete"] is True

    def test_a_rejected_line_without_cost_does_not_make_the_order_a_floor(
        self, client, auth_headers, registered_user,
    ):
        """A rejected recommendation is not part of the order, so its missing
        cost leaves nothing out of `total_value`."""
        tid = _tid(registered_user)
        po = _po(tid, [("KEPT", 10, 2.0, "approved"), ("DROPPED", 7, None, "rejected")])

        page = client.get("/api/v1/inventory/po-history/page", headers=auth_headers)
        row = next(r for r in page.json()["data"]["items"] if r["id"] == po["id"])
        assert row["total_value"] == 20.0
        assert row["total_value_complete"] is True
        assert row["lines_without_cost"] == 0

    def test_an_unconverted_foreign_line_also_makes_the_total_a_floor(
        self, client, auth_headers, registered_user,
    ):
        """A costed line in a currency with no rate is left out of `total_value`
        as well (`fx_unconverted_lines`)."""
        tid = _tid(registered_user)
        po = _po(tid, [("LOCAL", 10, 3.0, "approved")])
        execute("UPDATE inventory_po_log SET fx_unconverted_lines = 1 WHERE id = %s",
                (po["id"],))

        page = client.get("/api/v1/inventory/po-history/page", headers=auth_headers)
        row = next(r for r in page.json()["data"]["items"] if r["id"] == po["id"])
        assert row["lines_without_cost"] == 0
        assert row["total_value_complete"] is False


class TestImpactHeroSaysWhenItsTotalIsAFloor:
    def test_partial_cost_coverage_is_flagged(self, client, auth_headers, registered_user):
        tid = _tid(registered_user)
        _po(tid, [("COSTED", 10, 25.0, "approved"), ("BARE", 4, None, "approved")])
        _po(tid, [("A", 2, 5.0, "approved")])

        r = client.get("/api/v1/inventory/roi", headers=auth_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["ordered_value"] == 260.0
        assert data["ordered_value_complete"] is False
        assert data["ordered_lines_without_cost"] == 1
        assert data["ordered_lines_unconverted"] == 0

        monthly = client.get("/api/v1/inventory/roi/monthly?months=1", headers=auth_headers)
        assert monthly.status_code == 200, monthly.text
        (row,) = monthly.json()["data"]
        assert row["total_value"] == 260.0
        assert row["total_value_complete"] is False
        assert row["lines_without_cost"] == 1

    def test_full_cost_coverage_is_complete(self, client, auth_headers, registered_user):
        tid = _tid(registered_user)
        _po(tid, [("A", 2, 5.0, "approved"), ("B", 1, 1.0, "approved")])

        data = client.get("/api/v1/inventory/roi", headers=auth_headers).json()["data"]
        assert data["ordered_value"] == 11.0
        assert data["ordered_value_complete"] is True
        assert data["ordered_lines_without_cost"] == 0

        (row,) = client.get("/api/v1/inventory/roi/monthly?months=1",
                            headers=auth_headers).json()["data"]
        assert row["total_value_complete"] is True
        assert row["lines_without_cost"] == 0

    def test_a_cancelled_order_does_not_count_against_the_total(
        self, client, auth_headers, registered_user,
    ):
        """Cancelled orders are already out of `ordered_value`; their uncosted
        lines must be out of the completeness count too."""
        tid = _tid(registered_user)
        _po(tid, [("A", 2, 5.0, "approved")])
        gone = _po(tid, [("BARE", 4, None, "approved")])
        execute("UPDATE inventory_po_log SET cancelled_at = NOW() WHERE id = %s", (gone["id"],))

        data = client.get("/api/v1/inventory/roi", headers=auth_headers).json()["data"]
        assert data["ordered_value"] == 10.0
        assert data["ordered_value_complete"] is True
        assert data["ordered_lines_without_cost"] == 0

    def test_no_orders_is_not_complete(self, client, auth_headers):
        data = client.get("/api/v1/inventory/roi", headers=auth_headers).json()["data"]
        assert data["ordered_value"] is None
        assert data["ordered_value_complete"] is False


# ── O10: export-po CSV headers ──────────────────────────────────────────────

_ROWS = [
    {"sku": "LEARNED", "signal": "PEDIR_YA", "recommended_qty": 5, "unit_cost": 2.0,
     "current_stock": 1, "coverage_days": 0.4, "lead_time_demand": 12.5,
     "lead_time_days": 9, "lead_time_source": "learned", "moq": 1},
    {"sku": "ASSUMED", "signal": "PEDIR_YA", "recommended_qty": 3, "unit_cost": None,
     "current_stock": 0, "coverage_days": 0.0, "lead_time_demand": 6.0,
     "lead_time_days": 15, "lead_time_source": "default", "moq": 1},
    {"sku": "TYPED", "signal": "PEDIR_PRONTO", "recommended_qty": 2, "unit_cost": 1.0,
     "current_stock": 4, "coverage_days": 1.5, "lead_time_demand": 4.0,
     "lead_time_days": 7, "lead_time_source": "user", "moq": 1},
    {"sku": "RULE", "signal": "PEDIR_PRONTO", "recommended_qty": 2, "unit_cost": 1.0,
     "current_stock": 4, "coverage_days": 1.5, "lead_time_demand": 4.0,
     "lead_time_days": 10, "lead_time_source": "supplier_rule", "moq": 1},
]


def _export(client, headers, monkeypatch, period: str) -> list[list[str]]:
    from backend.inventory import service as inv
    from backend.sessions import planning_service
    monkeypatch.setattr(inv, "get_inventory_status", lambda *a, **k: [dict(r) for r in _ROWS])
    monkeypatch.setattr(planning_service, "get_planning",
                        lambda t: {"period": period, "horizon": 4})
    # A finished run of the caller's tenant (the export refuses an unknown id).
    sid = completed_session(tenant_of(headers))
    r = client.get(f"/api/v1/inventory/status/export-po?session_id={sid}", headers=headers)
    assert r.status_code == 200, r.text
    return list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))


def _expected_header(coverage: str) -> list[str]:
    return [
        "SKU", "Nombre", "Proveedor", "Señal", "Stock actual",
        coverage,
        "Demanda (lead time + frecuencia de pedido, unidades)",
        "Lead time (días)", "Origen lead time", "Cantidad recomendada", "MOQ",
        "Costo unitario", "Valor orden",
    ]


class TestPurchaseOrderCsvSaysWhatEachColumnHolds:
    def test_a_weekly_tenant_reads_coverage_in_weeks(self, client, auth_headers, monkeypatch):
        rows = _export(client, auth_headers, monkeypatch, "weekly")
        assert rows[0] == _expected_header("Cobertura (semanas)")
        # The value is the per-period figure the header now names.
        learned = next(r for r in rows[1:] if r[0] == "LEARNED")
        assert learned[5] == "0.4"

    def test_a_monthly_tenant_reads_coverage_in_months(self, client, auth_headers, monkeypatch):
        rows = _export(client, auth_headers, monkeypatch, "monthly")
        assert rows[0] == _expected_header("Cobertura (meses)")

    def test_a_daily_tenant_reads_coverage_in_days(self, client, auth_headers, monkeypatch):
        rows = _export(client, auth_headers, monkeypatch, "daily")
        assert rows[0] == _expected_header("Cobertura (días)")

    def test_the_assumed_default_lead_time_is_not_labelled_configured(
        self, client, auth_headers, monkeypatch,
    ):
        rows = _export(client, auth_headers, monkeypatch, "daily")
        origin = {r[0]: r[8] for r in rows[1:]}
        assert origin == {
            "LEARNED": "Aprendido",
            "ASSUMED": "Supuesto (sin configurar)",
            "TYPED": "Configurado",
            "RULE": "Configurado",
        }
