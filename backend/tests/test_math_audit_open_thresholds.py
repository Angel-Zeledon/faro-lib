"""
Math audit 2026-10-01, finding O2(a) — an empty shelf is not overstock.

0 units on hand and a forecast of 0 make `coverage_days = 0 / 0`, which the
status code turns into the 9999-day sentinel, and `_calc_signal` maps the
sentinel to SOBRESTOCK: "overstock" painted on an empty shelf. The sentinel is
meant for a dead SKU that still HOLDS units (capital tied up in something
nobody buys); without stock there is nothing tied up and nothing to order, so
the row is OK with a recommendation of 0 — the same thing the row's own
explanation says ("the forecast projects no sales, so there is nothing to
replenish right now", `inventory_explain_no_demand`).

Every path that turns coverage into a signal is pinned here: the aggregated
status, the snapshot the /inventario screen actually reads (asserted in the
table, not the response), and the per-warehouse rows. The counter-case — a dead
SKU WITH units stays SOBRESTOCK — keeps the guard from widening into "no
demand is always OK".
"""

from backend.db import session_store
from backend.db.connection import query_one
from backend.inventory import service as inv_svc
from backend.sessions.service import create_session
from tests.fixtures.planning_sessions import mark_completed


def _zero_forecast(tid: str, sid: str, sku: str) -> None:
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": f"2026-01-{i + 1:02d}", "value": 0.0, "lower": 0.0, "upper": 0.0}
        for i in range(14)]}}})


def _arrange(client, auth_headers, tid: str, sku: str, stock: float) -> str:
    sid = mark_completed(create_session(tid, "usr_test", f"ma-{sku.lower()}")["id"])
    r = client.put(f"/api/v1/inventory/stock/{sku}",
                   json={"current_stock": stock, "lead_time_days": 10, "moq": 1},
                   headers=auth_headers)
    assert r.status_code == 200, r.text
    _zero_forecast(tid, sid, sku)
    return sid


class TestAnEmptyShelfIsNotOverstock:

    def test_aggregated_row_is_ok_with_nothing_to_order(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _arrange(client, auth_headers, tid, "MA-EMPTY", 0)
        item = next(i for i in inv_svc.get_inventory_status(tid, sid) if i["sku"] == "MA-EMPTY")
        assert item["signal"] == "OK", item
        assert item["recommended_qty"] == 0, item
        # The sentinel never crosses the API as a number of days.
        assert item["coverage_days"] is None, item

    def test_the_stored_snapshot_the_screen_reads_says_ok(self, client, auth_headers, test_tenant):
        """/inventario reads `inventory_status_snapshot`, not the live
        computation: the persisted row must carry the same signal."""
        tid = test_tenant["id"]
        sid = _arrange(client, auth_headers, tid, "MA-EMPTY-SNAP", 0)
        r = client.get(f"/api/v1/inventory/status?session_id={sid}", headers=auth_headers)
        assert r.status_code == 200, r.text
        row = query_one(
            "SELECT signal, item->>'recommended_qty' AS qty FROM inventory_status_snapshot "
            "WHERE tenant_id = %s AND session_id = %s AND sku = 'MA-EMPTY-SNAP' "
            "ORDER BY generation DESC LIMIT 1", (tid, sid))
        assert row is not None, "the status call stored no snapshot row for the SKU"
        assert row["signal"] == "OK", row
        assert float(row["qty"]) == 0, row

    def test_per_warehouse_row_is_ok_with_nothing_to_order(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _arrange(client, auth_headers, tid, "MA-EMPTY-WH", 0)
        rows = [r for r in inv_svc.get_inventory_status_by_warehouse(tid, sid)
                if r["sku"] == "MA-EMPTY-WH"]
        assert rows, "no per-warehouse row for a SKU with a stock record and a forecast"
        for row in rows:
            assert row["signal"] == "OK", row
            assert row["recommended_qty"] == 0, row
            assert row["coverage_days"] is None, row


class TestADeadSkuWithUnitsIsStillOverstock:
    """The guard is about the EMPTY shelf only: units nobody is forecast to buy
    are capital tied up, which is exactly what SOBRESTOCK reports."""

    def test_aggregated_row(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _arrange(client, auth_headers, tid, "MA-DEAD", 5)
        item = next(i for i in inv_svc.get_inventory_status(tid, sid) if i["sku"] == "MA-DEAD")
        assert item["signal"] == "SOBRESTOCK", item
        assert item["recommended_qty"] == 0, item

    def test_per_warehouse_row(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _arrange(client, auth_headers, tid, "MA-DEAD-WH", 5)
        rows = [r for r in inv_svc.get_inventory_status_by_warehouse(tid, sid)
                if r["sku"] == "MA-DEAD-WH"]
        assert rows
        assert all(r["signal"] == "SOBRESTOCK" for r in rows), rows
