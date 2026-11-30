"""Suggested reference products: the endpoint, its permissions and its isolation.

The ranking itself is pinned on a known catalogue in
ForecastingCore/tests/test_analogy_suggest.py; here the question is that the
company's stock rows reach it, that only the company's own rows do, that asking
changes nothing, and that a company which never asks sees nothing different.
"""
from backend.db.connection import query
from backend.inventory import analogy_service as svc
from backend.inventory import service as inv_svc

URL = "/api/v1/sku-analogies/suggestions"


def _stock(tid, sku, **kw):
    data = {"current_stock": 10.0, "lead_time_days": 10, "moq": 1.0}
    data.update(kw)
    inv_svc.upsert_stock(tid, sku, data)


def _catalog(tid):
    _stock(tid, "NEW", display_name="Cafe Molido Premium 500g", category="Cafe",
           brand="Altura", unit_of_measure="bag", sale_price=10.0)
    _stock(tid, "SIB", display_name="Cafe Molido Premium 250g", category="cafe",
           brand="ALTURA", unit_of_measure="bag", sale_price=8.5)
    _stock(tid, "OTHER", display_name="Tornillo hexagonal", category="Ferreteria",
           brand="Acme", unit_of_measure="box", sale_price=400.0)


def test_the_true_sibling_is_first_with_reasons(client, viewer_headers, registered_user):
    _catalog(registered_user["tenant"]["id"])
    r = client.get(URL, params={"sku": "NEW"}, headers=viewer_headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert [s["sku"] for s in data["suggestions"]] == ["SIB"]
    top = data["suggestions"][0]
    assert top["name"] == "Cafe Molido Premium 250g"
    assert {"same_category", "same_brand", "similar_price"} <= {x["code"] for x in top["reasons"]}
    assert data["basis"] == "attributes" and data["reason"] is None


def test_asking_changes_nothing(client, analyst_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    _catalog(tid)
    before = query("SELECT sku, current_stock, category FROM inventory_stock WHERE tenant_id = %s ORDER BY sku", (tid,))
    assert client.get(URL, params={"sku": "NEW"}, headers=analyst_headers).status_code == 200
    assert query("SELECT 1 FROM sku_analogies WHERE tenant_id = %s", (tid,)) == []
    assert query("SELECT sku, current_stock, category FROM inventory_stock WHERE tenant_id = %s ORDER BY sku", (tid,)) == before


def test_a_sku_with_nothing_recorded_says_not_enough_data(client, viewer_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    _stock(tid, "BARE")
    _stock(tid, "SIB", category="Cafe")
    data = client.get(URL, params={"sku": "BARE"}, headers=viewer_headers).json()["data"]
    assert data["suggestions"] == [] and data["reason"] == "not_enough_data"


def test_unknown_sku_is_404_with_a_code(client, viewer_headers, registered_user):
    r = client.get(URL, params={"sku": "NOPE"}, headers=viewer_headers)
    assert r.status_code == 404
    assert "analogy_sku_unknown" in r.text


def test_another_tenants_catalogue_is_never_ranked(client, viewer_headers, registered_user,
                                                   make_tenant_user_headers):
    tid = registered_user["tenant"]["id"]
    _, other_tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
    _stock(tid, "NEW", category="Cafe")
    _stock(other_tid, "LEAK", category="Cafe")
    data = client.get(URL, params={"sku": "NEW"}, headers=viewer_headers).json()["data"]
    assert data["suggestions"] == []
    # ...and the other tenant cannot ask about this tenant's SKU.
    other = make_tenant_user_headers(role="admin")
    assert client.get(URL, params={"sku": "NEW"}, headers=other).status_code == 404


def test_a_product_that_borrows_its_forecast_is_not_offered(client, viewer_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    _stock(tid, "NEW", category="Cafe")
    _stock(tid, "BORROWER", category="Cafe")
    _stock(tid, "REAL", category="Cafe")
    svc.create(tid, "usr_test", new_sku="BORROWER", reference_skus=["REAL"])
    data = client.get(URL, params={"sku": "NEW"}, headers=viewer_headers).json()["data"]
    assert [s["sku"] for s in data["suggestions"]] == ["REAL"]


def test_a_sku_stocked_in_two_warehouses_is_suggested_once(client, viewer_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    _catalog(tid)
    # The same sibling also lives in a second warehouse: one product, two stock rows.
    _stock(tid, "SIB", display_name="Cafe Molido Premium 250g", category="cafe", brand="ALTURA",
           unit_of_measure="bag", sale_price=8.5, warehouse="norte")
    assert len(query("SELECT 1 FROM inventory_stock WHERE tenant_id = %s AND sku = 'SIB'", (tid,))) == 2
    data = client.get(URL, params={"sku": "NEW"}, headers=viewer_headers).json()["data"]
    assert [s["sku"] for s in data["suggestions"]] == ["SIB"]
