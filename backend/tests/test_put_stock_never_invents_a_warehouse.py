"""PUT /inventory/stock/{sku} must write to the row the SKU already has.

The editor on /inventario calls the PUT with no warehouse. With none named the
write fell to 'principal' and CREATED a row there for a SKU that lives only in
other warehouses: phantom units that inflate coverage (docs/stability.md,
§1.decies, the sibling of the PATCH defect in §1.nonies). A brand-new SKU is
still a legitimate upsert and still lands in the default warehouse.

Every assertion reads the table directly.
"""
from uuid import uuid4

from backend.db.connection import query


def _sku():
    return f"PU_{uuid4().hex[:8]}"


def _rows(tid, sku):
    return {
        r["warehouse"]: float(r["current_stock"])
        for r in query(
            "SELECT warehouse, current_stock FROM inventory_stock "
            "WHERE tenant_id = %s AND sku = %s", (tid, sku))
    }


def _seed(tid, sku, warehouse, stock):
    from backend.inventory import service as inv_svc
    inv_svc.upsert_stock(tid, sku, {
        "current_stock": stock, "lead_time_days": 10, "warehouse": warehouse})


def _put(client, headers, sku, body):
    return client.put(f"/api/v1/inventory/stock/{sku}", json=body, headers=headers)


class TestPutLandsOnTheRowTheSkuHas:
    def test_a_sku_only_in_norte_is_updated_in_norte(self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "Norte", 100)
        r = _put(client, analyst_headers, sku, {"current_stock": 55})
        assert r.status_code == 200, r.text
        assert _rows(tid, sku) == {"Norte": 55.0}       # no phantom 'principal'
        assert r.json()["data"]["warehouse"] == "Norte"

    def test_a_sku_in_two_warehouses_with_principal_is_a_422_that_changes_nothing(
            self, client, analyst_headers, test_tenant):
        # A PUT always carries the count, and with no warehouse named the
        # figure is as likely the network total the all-warehouses view shows
        # (30 here) as principal's own 10. Writing it into principal used to
        # leave the network at 99 + 20.
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "principal", 10)
        _seed(tid, sku, "Norte", 20)
        r = _put(client, analyst_headers, sku, {"current_stock": 99})
        assert r.status_code == 422, r.text
        body = r.json()
        assert body["error_code"] == "stock_warehouse_required"
        assert set(body["error_params"]["warehouses"].split(", ")) == {"principal", "Norte"}
        assert _rows(tid, sku) == {"principal": 10.0, "Norte": 20.0}

    def test_a_sku_in_two_warehouses_updates_the_one_named(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "principal", 10)
        _seed(tid, sku, "Norte", 20)
        r = _put(client, analyst_headers, sku, {"current_stock": 17, "warehouse": "Norte"})
        assert r.status_code == 200, r.text
        assert _rows(tid, sku) == {"principal": 10.0, "Norte": 17.0}

    def test_a_sku_in_several_warehouses_and_no_principal_is_a_422_that_changes_nothing(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "Norte", 20)
        _seed(tid, sku, "Sur", 30)
        r = _put(client, analyst_headers, sku, {"current_stock": 1})
        assert r.status_code == 422
        assert r.json()["error_code"] == "stock_warehouse_required"
        assert _rows(tid, sku) == {"Norte": 20.0, "Sur": 30.0}

    def test_a_new_sku_still_lands_in_the_default_warehouse(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        assert _put(client, analyst_headers, sku, {"current_stock": 7}).status_code == 200
        assert _rows(tid, sku) == {"principal": 7.0}

    def test_the_named_warehouse_is_used_as_sent_even_to_create_a_row_there(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "Norte", 20)
        r = _put(client, analyst_headers, sku, {"current_stock": 5, "warehouse": "Sur"})
        assert r.status_code == 200, r.text
        assert _rows(tid, sku) == {"Norte": 20.0, "Sur": 5.0}

    def test_a_blank_warehouse_is_the_same_as_none(self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "Norte", 20)
        assert _put(client, analyst_headers, sku,
                    {"current_stock": 3, "warehouse": "   "}).status_code == 200
        assert _rows(tid, sku) == {"Norte": 3.0}

    def test_a_case_variant_of_the_warehouse_updates_the_existing_row(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "Norte", 20)
        assert _put(client, analyst_headers, sku,
                    {"current_stock": 4, "warehouse": "norte"}).status_code == 200
        assert _rows(tid, sku) == {"Norte": 4.0}

    def test_viewer_is_denied_and_nothing_changes(self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        sku = _sku()
        _seed(tid, sku, "Norte", 20)
        assert _put(client, viewer_headers, sku, {"current_stock": 1}).status_code == 403
        assert _rows(tid, sku) == {"Norte": 20.0}
