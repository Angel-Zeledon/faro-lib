"""Stock outside the active forecast is counted, not silently dropped.

Inventario lists only the SKUs the active session forecast (plus open
commitments and analogies), by design: inventory_stock is tenant-wide and
would leak stale SKUs from old sessions. The cost, seen walking a live Google
Sheet on 2026-12-06: a product that arrives by sync AFTER training was invisible
there with nothing saying so (24 stock rows, "5 total products"). The rule
stays; the summary now says how many stocked SKUs the list leaves out, on the
snapshot path and on the live path alike, so the screen can say it.
"""
from __future__ import annotations

from backend.db.connection import execute, query_one
from backend.inventory import service as inv_svc

STATUS = "/api/v1/inventory/status"


def _stock(tid, sku, wh, qty):
    inv_svc._ensure_warehouse(tid, wh)
    execute("INSERT INTO inventory_stock (tenant_id, sku, warehouse, current_stock, updated_at) "
            "VALUES (%s, %s, %s, %s, NOW())", (tid, sku, wh, qty))


def _seed(tid):
    execute("DELETE FROM inventory_stock WHERE tenant_id = %s", (tid,))
    _stock(tid, "SKU_001", "principal", 40)          # forecast by the session
    _stock(tid, "SKU_002", "principal", 0)           # forecast by the session
    _stock(tid, "NEW_SYNCED", "principal", 12)       # arrived after training
    _stock(tid, "NEW_SYNCED", "Sur", 3)              # same SKU, second warehouse
    _stock(tid, "OLD_ROW", "principal", 0)           # stale, no stock: still a stocked SKU row
    outside = query_one(
        "SELECT COUNT(DISTINCT sku) AS n FROM inventory_stock WHERE tenant_id = %s "
        "AND sku NOT IN ('SKU_001', 'SKU_002', 'SKU_003')", (tid,))["n"]
    assert outside == 2


class TestStockOutsideForecast:

    def test_the_snapshot_summary_counts_stocked_skus_the_list_leaves_out(
            self, client, viewer_headers, completed_session, registered_user):
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        r = client.get(STATUS, params={"session_id": completed_session["id"]}, headers=viewer_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        listed = {i["sku"] for i in data["items"]}
        assert "NEW_SYNCED" not in listed and "OLD_ROW" not in listed     # the rule stays
        assert data["summary"]["stocked_outside_forecast"] == 2
        # The snapshot answered itself (a failing query would fall back to the
        # live path silently and still pass the line above).
        from backend.inventory import status_snapshot
        snap = status_snapshot.read_status(tid, completed_session["id"], 0.95, "daily")
        assert snap is not None and snap["stocked_outside"] == 2

    def test_the_live_summary_says_the_same(
            self, client, viewer_headers, completed_session, registered_user, monkeypatch):
        from backend.inventory import status_snapshot
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        monkeypatch.setattr(status_snapshot, "read_status", lambda *a, **k: None)
        r = client.get(STATUS, params={"session_id": completed_session["id"], "signal": "OK"},
                       headers=viewer_headers)
        assert r.status_code == 200, r.text
        # A filter narrows the rows, never this count: it is about the whole list.
        assert r.json()["data"]["summary"]["stocked_outside_forecast"] == 2

    def test_nothing_outside_is_zero(self, client, viewer_headers, completed_session, registered_user):
        tid = registered_user["tenant"]["id"]
        execute("DELETE FROM inventory_stock WHERE tenant_id = %s", (tid,))
        _stock(tid, "SKU_001", "principal", 5)
        r = client.get(STATUS, params={"session_id": completed_session["id"]}, headers=viewer_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["summary"]["stocked_outside_forecast"] == 0
