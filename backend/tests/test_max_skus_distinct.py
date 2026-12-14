"""
`max_skus` counts SKUs, not SKU x warehouse rows (supply-chain program,
task 8, item 5).

`count_stock` was `COUNT(*) FROM inventory_stock`, one row per (sku,
warehouse): a chain with 5,000 products in 40 stores used 200,000 "SKUs" of
its ceiling, and a product already stocked could not be put in a new store at
the limit. The ceiling is meant in products. Every place it is enforced now
counts distinct SKUs and only a SKU the tenant stocks nowhere yet adds to it.
"""
from uuid import uuid4

import pytest

from backend.db.connection import _json, execute, query_one
from backend.inventory import service as inv_svc

WAREHOUSES = ("principal", "Norte", "Sur")


@pytest.fixture
def capped(monkeypatch, make_tenant_user_headers):
    """5 SKUs x 3 warehouses on a ceiling of 5 SKUs."""
    monkeypatch.setattr("backend.config.settings.testing_mode", False)
    headers, tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
    execute("UPDATE tenants SET quota = %s WHERE id = %s",
            (_json({"max_skus": 5, "max_locations": 10}), tid))
    skus = [f"D{i}-{uuid4().hex[:6]}" for i in range(5)]
    for wh in WAREHOUSES:
        for sku in skus:
            inv_svc.upsert_stock(tid, sku, {"current_stock": 1, "warehouse": wh})
    return {"tid": tid, "headers": headers, "skus": skus}


def _rows(tid):
    return query_one("SELECT COUNT(*) AS n FROM inventory_stock WHERE tenant_id = %s", (tid,))["n"]


def test_5_skus_in_3_warehouses_count_as_5(capped, client):
    assert _rows(capped["tid"]) == 15
    assert inv_svc.count_stock(capped["tid"]) == 5
    r = client.get("/api/v1/entitlements", headers=capped["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["data"]["usage"]["max_skus"] == 5


def test_a_known_sku_fits_a_new_warehouse_at_the_ceiling(capped, client):
    r = client.put(f"/api/v1/inventory/stock/{capped['skus'][0]}",
                   json={"current_stock": 4, "warehouse": "Oeste"}, headers=capped["headers"])
    assert r.status_code == 200, r.text
    assert _rows(capped["tid"]) == 16
    assert inv_svc.count_stock(capped["tid"]) == 5


def test_a_sixth_sku_is_still_refused_and_nothing_is_written(capped, client):
    r = client.put("/api/v1/inventory/stock/NEW-SKU",
                   json={"current_stock": 4, "warehouse": "principal"}, headers=capped["headers"])
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["limit"] == "max_skus"
    assert _rows(capped["tid"]) == 15


def test_the_service_chokepoint_lets_a_known_sku_into_a_new_warehouse(capped):
    inv_svc.upsert_stock(capped["tid"], capped["skus"][1], {"current_stock": 2, "warehouse": "Este"})
    assert _rows(capped["tid"]) == 16
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        inv_svc.upsert_stock(capped["tid"], "BRAND-NEW", {"current_stock": 2, "warehouse": "Este"})
    assert exc.value.detail["limit"] == "max_skus"


def test_a_reception_of_a_known_sku_into_a_new_warehouse_is_not_refused(capped):
    from backend.inventory import reception_service as rec_svc
    from backend.inventory import roi_service
    po = roi_service.log_po_generation(capped["tid"], "sess-test", [{
        "sku": capped["skus"][2], "final_qty": 10, "status": "approved", "warehouse": "Oeste"}])
    rec_svc.receive_po(capped["tid"], po["id"], user_id="u1")
    row = query_one("SELECT current_stock FROM inventory_stock WHERE tenant_id = %s AND sku = %s "
                    "AND warehouse = 'Oeste'", (capped["tid"], capped["skus"][2]))
    assert float(row["current_stock"]) == 10.0
    assert inv_svc.count_stock(capped["tid"]) == 5


def test_the_dataset_sync_counts_new_skus_not_new_rows(capped):
    assert inv_svc.new_skus({(s, w) for s in capped["skus"] for w in WAREHOUSES},
                            {(capped["skus"][0], "Oeste"), ("X", "principal"), ("X", "Norte")}) == {"X"}


# ── Fix round 1: every other enforcement point, at the ceiling ──────────────

def _csv(rows):
    return "sku,current_stock\n" + "".join(f"{s},{q}\n" for s, q in rows)


def test_a_bulk_import_of_known_skus_into_a_new_warehouse_fits(capped, client):
    body = _csv([(capped["skus"][0], 3), (capped["skus"][1], 4)])
    r = client.post("/api/v1/inventory/bulk", headers=capped["headers"],
                    files={"file": ("s.csv", body.encode(), "text/csv")}, data={"warehouse": "Oeste"})
    assert r.status_code == 200, r.text
    assert _rows(capped["tid"]) == 17
    assert inv_svc.count_stock(capped["tid"]) == 5


def test_a_bulk_import_with_a_new_sku_at_the_ceiling_is_refused(capped, client):
    body = _csv([(capped["skus"][0], 3), ("BRAND-NEW", 4)])
    r = client.post("/api/v1/inventory/bulk", headers=capped["headers"],
                    files={"file": ("s.csv", body.encode(), "text/csv")}, data={"warehouse": "Oeste"})
    assert r.status_code == 403, r.text
    assert _rows(capped["tid"]) == 15


def test_the_accounting_ceiling_lets_known_skus_into_a_new_warehouse(capped):
    from fastapi import HTTPException
    from backend.accounting import service as acc
    acc._enforce_ceiling(capped["tid"], [{"sku": s} for s in capped["skus"]], "Oeste")   # no raise
    with pytest.raises(HTTPException) as exc:
        acc._enforce_ceiling(capped["tid"], [{"sku": capped["skus"][0]}, {"sku": "BRAND-NEW"}], "Oeste")
    assert exc.value.detail["limit"] == "max_skus"
