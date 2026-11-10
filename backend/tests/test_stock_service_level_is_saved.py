"""The service level the product editor sends is saved, not silently dropped.

`StockUpsert` / `StockPatch` did not declare `service_level`, so Pydantic
discarded it: a buyer who picked 99% on /inventario kept being planned at 95%,
with a 200 and no error. Every assertion reads the table directly.
"""
from uuid import uuid4

from backend.db.connection import query_one

URL = "/api/v1/inventory/stock/{sku}"


def _sku():
    return f"SL_{uuid4().hex[:8]}"


def _row(tid, sku):
    return query_one(
        "SELECT service_level, service_level_set_by FROM inventory_stock "
        "WHERE tenant_id = %s AND sku = %s", (tid, sku))


def _seed(tid, sku):
    from backend.inventory import service as inv_svc
    inv_svc.upsert_stock(tid, sku, {"current_stock": 40, "warehouse": "principal"},
                         source="file")


class TestPutSavesTheServiceLevel:
    def test_analyst_put_saves_it_as_the_buyers_choice(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _seed(tid, sku)
        r = client.put(URL.format(sku=sku), json={"current_stock": 40, "service_level": 0.99},
                       headers=analyst_headers)
        assert r.status_code == 200, r.text
        row = _row(tid, sku)
        assert float(row["service_level"]) == 0.99
        assert row["service_level_set_by"] == "user"

    def test_a_put_that_omits_it_does_not_claim_it(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _seed(tid, sku)
        before = _row(tid, sku)
        r = client.put(URL.format(sku=sku), json={"current_stock": 41}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        after = _row(tid, sku)
        assert after["service_level"] == before["service_level"]
        assert after["service_level_set_by"] is None

    def test_viewer_is_refused_and_nothing_changes(self, client, viewer_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _seed(tid, sku)
        before = _row(tid, sku)
        r = client.put(URL.format(sku=sku), json={"current_stock": 40, "service_level": 0.99},
                       headers=viewer_headers)
        assert r.status_code == 403
        assert _row(tid, sku) == before

    def test_a_level_of_one_is_refused(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _seed(tid, sku)
        before = _row(tid, sku)
        r = client.put(URL.format(sku=sku), json={"current_stock": 40, "service_level": 1.0},
                       headers=analyst_headers)
        assert r.status_code == 422
        assert _row(tid, sku) == before


class TestPatchSavesTheServiceLevel:
    def test_analyst_patch_saves_it(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _seed(tid, sku)
        r = client.patch(URL.format(sku=sku), json={"service_level": 0.97}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        row = _row(tid, sku)
        assert float(row["service_level"]) == 0.97
        assert row["service_level_set_by"] == "user"

    def test_viewer_patch_is_refused_and_nothing_changes(self, client, viewer_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _seed(tid, sku)
        before = _row(tid, sku)
        r = client.patch(URL.format(sku=sku), json={"service_level": 0.97}, headers=viewer_headers)
        assert r.status_code == 403
        assert _row(tid, sku) == before
