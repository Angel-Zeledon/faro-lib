"""Bulk clear of stock / suppliers after a bad upload, and its undo
(backend/inventory/bulk_clear.py, /data-cleanup). Every assertion reads the
database: a 200 that cleared nothing, or an undo that brought back half, must
fail here."""
from uuid import uuid4

from backend.db.connection import execute, query, query_one

INV = "/api/v1/data-cleanup/inventory"
SUP = "/api/v1/data-cleanup/suppliers"


def _stock(tenant_id, sku, qty, warehouse="principal", supplier="Granos del Valle S.A."):
    execute(
        """INSERT INTO inventory_stock (tenant_id, sku, display_name, current_stock, lead_time_days,
                                        unit_cost, supplier, warehouse, category)
           VALUES (%s, %s, %s, %s, 7, 780, %s, %s, 'Granos')""",
        (tenant_id, sku, f"Producto {sku}", qty, supplier, warehouse),
    )


def _stock_rows(tenant_id):
    return {(r["sku"], r["warehouse"]): r for r in query(
        "SELECT * FROM inventory_stock WHERE tenant_id = %s", (tenant_id,))}


def _supplier(tenant_id, name, active=True):
    row = query_one(
        "INSERT INTO suppliers (tenant_id, name, lead_time_days, active) VALUES (%s, %s, 7, %s) RETURNING id",
        (tenant_id, name, active),
    )
    return row["id"]


def _active(tenant_id):
    return {r["name"] for r in query("SELECT name FROM suppliers WHERE tenant_id = %s AND active", (tenant_id,))}


def _seed(tenant_id):
    for i, qty in enumerate((120, 0, 33.5), 1):
        _stock(tenant_id, f"CR-{i:03d}", qty)
    _stock(tenant_id, "CR-001", 40, warehouse="norte")


class TestPermissions:
    def test_viewer_and_analyst_are_refused_and_nothing_changes(
        self, client, test_tenant, viewer_headers, analyst_headers,
    ):
        tid = test_tenant["id"]
        _seed(tid)
        _supplier(tid, "Lacteos La Pradera")
        before_stock, before_sup = _stock_rows(tid), _active(tid)
        for headers in (viewer_headers, analyst_headers):
            for url in (INV, SUP):
                r = client.post(url, json={"confirm": test_tenant["name"]}, headers=headers)
                assert r.status_code == 403, (url, r.text)
        assert _stock_rows(tid).keys() == before_stock.keys()
        assert _active(tid) == before_sup
        assert query("SELECT 1 FROM data_cleanups WHERE tenant_id = %s", (tid,)) == []

    def test_the_wrong_company_name_clears_nothing(self, client, test_tenant, auth_headers):
        tid = test_tenant["id"]
        _seed(tid)
        for typed in (None, "", "otra empresa", test_tenant["name"] + "x"):
            r = client.post(INV, json={"confirm": typed}, headers=auth_headers)
            assert r.status_code == 400, r.text
            assert r.json()["error_code"] == "cleanup_confirm_mismatch"
        assert len(_stock_rows(tid)) == 4


class TestInventory:
    def test_clear_then_undo_brings_back_every_row_as_it_was(self, client, test_tenant, auth_headers):
        tid = test_tenant["id"]
        _seed(tid)
        before = _stock_rows(tid)

        r = client.post(INV, json={"confirm": f"  {test_tenant['name'].upper()} "}, headers=auth_headers)
        assert r.status_code == 200, r.text
        cleanup = r.json()["data"]
        assert cleanup["row_count"] == 4
        assert _stock_rows(tid) == {}

        r = client.post(f"/api/v1/data-cleanup/{cleanup['id']}/restore", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["restored_count"] == 4
        assert r.json()["data"]["skipped_count"] == 0
        after = _stock_rows(tid)
        assert after.keys() == before.keys()
        for key, row in before.items():
            for col in ("id", "display_name", "current_stock", "lead_time_days", "unit_cost",
                        "supplier", "category", "warehouse"):
                assert after[key][col] == row[col], (key, col)

    def test_undo_never_overwrites_stock_uploaded_after_the_clear(self, client, test_tenant, auth_headers):
        tid = test_tenant["id"]
        _seed(tid)
        cid = client.post(INV, json={"confirm": test_tenant["name"]}, headers=auth_headers).json()["data"]["id"]
        _stock(tid, "CR-002", 999)                       # the corrected upload
        r = client.post(f"/api/v1/data-cleanup/{cid}/restore", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert (r.json()["data"]["restored_count"], r.json()["data"]["skipped_count"]) == (3, 1)
        rows = _stock_rows(tid)
        assert float(rows[("CR-002", "principal")]["current_stock"]) == 999
        assert len(rows) == 4

    def test_an_undo_happens_once(self, client, test_tenant, auth_headers):
        tid = test_tenant["id"]
        _seed(tid)
        cid = client.post(INV, json={"confirm": test_tenant["name"]}, headers=auth_headers).json()["data"]["id"]
        assert client.post(f"/api/v1/data-cleanup/{cid}/restore", headers=auth_headers).status_code == 200
        again = client.post(f"/api/v1/data-cleanup/{cid}/restore", headers=auth_headers)
        assert again.status_code == 409
        assert again.json()["error_code"] == "cleanup_already_restored"
        assert len(_stock_rows(tid)) == 4

    def test_nothing_to_clear_says_so(self, client, test_tenant, auth_headers):
        r = client.post(INV, json={"confirm": test_tenant["name"]}, headers=auth_headers)
        assert r.status_code == 409
        assert r.json()["error_code"] == "cleanup_nothing_to_clear"
        assert query("SELECT 1 FROM data_cleanups WHERE tenant_id = %s", (test_tenant["id"],)) == []

    def test_another_companys_cleanup_cannot_be_restored(self, client, test_tenant, auth_headers):
        from backend.tenants.service import create_tenant
        foreign = create_tenant(f"pytest-other-{uuid4().hex[:8]}")
        try:
            _stock(foreign["id"], "AJENO-1", 10)
            other = query_one(
                """INSERT INTO data_cleanups (tenant_id, kind, row_count, payload)
                   SELECT %s, 'inventory', 1, jsonb_agg(to_jsonb(s)) FROM inventory_stock s
                    WHERE s.tenant_id = %s RETURNING id""", (foreign["id"], foreign["id"]))
            execute("DELETE FROM inventory_stock WHERE tenant_id = %s", (foreign["id"],))
            r = client.post(f"/api/v1/data-cleanup/{other['id']}/restore", headers=auth_headers)
            assert r.status_code == 404
            # Nothing came back, in either company.
            assert query("SELECT 1 FROM inventory_stock WHERE tenant_id IN (%s, %s)",
                         (foreign["id"], test_tenant["id"])) == []
        finally:
            execute("DELETE FROM data_cleanups WHERE tenant_id = %s", (foreign["id"],))
            execute("DELETE FROM tenants WHERE id = %s", (foreign["id"],))


class TestSuppliers:
    def test_clear_deactivates_and_undo_reactivates_only_those(self, client, test_tenant, auth_headers):
        tid = test_tenant["id"]
        _supplier(tid, "Granos del Valle S.A.")
        _supplier(tid, "Lacteos La Pradera")
        _supplier(tid, "Proveedor viejo", active=False)   # already inactive before the clear

        r = client.post(SUP, json={"confirm": test_tenant["name"]}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["row_count"] == 2
        assert _active(tid) == set()
        # Deactivated, not deleted: purchase orders keep pointing at them.
        assert query_one("SELECT COUNT(*)::int AS n FROM suppliers WHERE tenant_id = %s", (tid,))["n"] == 3

        cid = r.json()["data"]["id"]
        r = client.post(f"/api/v1/data-cleanup/{cid}/restore", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert _active(tid) == {"Granos del Valle S.A.", "Lacteos La Pradera"}

    def test_the_list_shows_what_was_cleared(self, client, test_tenant, auth_headers, viewer_headers):
        tid = test_tenant["id"]
        _supplier(tid, "Granos del Valle S.A.")
        client.post(SUP, json={"confirm": test_tenant["name"]}, headers=auth_headers)
        r = client.get("/api/v1/data-cleanup", headers=viewer_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["company_name"] == test_tenant["name"]
        assert [(i["kind"], i["row_count"], i["restored_at"]) for i in data["items"]] == [("suppliers", 1, None)]
