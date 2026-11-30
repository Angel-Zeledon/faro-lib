"""Online-store connections end to end: API, database state, sync, brake, stock.

The vendors are scripted `httpx.MockTransport`s serving the documented example
payloads (see test_commerce_connectors.py); everything else is real: the router,
the encrypted credentials, the dataset file, `replace_window`, the inventory sync
push path and its safety brake.
"""
import csv
import json

import httpx
import pytest

from backend.commerce import http as chttp
from backend.commerce import service
from backend.commerce.base import SALES_COLUMNS
from backend.config import settings
from backend.datasources import secrets
from backend.db.connection import execute, query, query_one
from backend.tests.test_commerce_connectors import (FakeVendor, R, fx, gql, path_is)

SHOP = {"shop_domain": "demo-shop.myshopify.com", "access_token": "shpat_supersecret_token"}


@pytest.fixture
def vendor(monkeypatch):
    fake = FakeVendor()
    monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(fake))
    monkeypatch.setattr(chttp, "sleep", lambda s: None)
    fake.when(gql("myshopifyDomain"), R(body=fx("shopify_shop.json")))
    fake.when(gql("accessScopes"), R(body=fx("shopify_scopes.json")))
    fake.when(gql("query MoreLines"), R(body=fx("shopify_more_lines.json")))
    fake.when(gql("query Stock"), R(body=fx("shopify_stock_page1.json")))
    fake.orders(fx("shopify_orders_page1.json"), fx("shopify_orders_page2.json"))
    return fake


def _orders(self, *pages):
    """Orders by cursor, the way the API pages: no cursor -> first page, then each
    page's own `endCursor`. (A fixed queue would be advanced by the probe's sample read.)"""
    cursors = [None] + [p["data"]["orders"]["pageInfo"]["endCursor"] for p in pages[:-1]]

    def serve(request):
        after = json.loads(request.content)["variables"].get("after")
        idx = cursors.index(after) if after in cursors else len(pages) - 1
        return httpx.Response(200, json=pages[idx])
    self.rules.insert(0, {"match": gql("query Orders"), "fn": serve})


FakeVendor.orders = _orders


def make(client, headers, **extra):
    resp = client.post("/api/v1/commerce/connections", json={**SHOP, "name": "Tienda", **extra}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def connect_tested(client, headers, **extra):
    conn = make(client, headers, **extra)
    out = client.post(f"/api/v1/commerce/connections/{conn['id']}/test", headers=headers)
    assert out.status_code == 200 and out.json()["data"]["ok"], out.text
    return conn


def sync(client, headers, cid):
    resp = client.post(f"/api/v1/commerce/connections/{cid}/sync", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def row(cid):
    return query_one("SELECT * FROM commerce_connections WHERE id = %s", (cid,))


def dataset_rows(tid, dataset_id):
    path = query_one("SELECT file_path FROM datasets WHERE id=%s AND tenant_id=%s", (dataset_id, tid))["file_path"]
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class TestVendorsAndDegradation:
    def test_unconfigured_oauth_vendors_say_what_is_missing(self, client, auth_headers, monkeypatch):
        for key in ("mercadolibre_client_id", "mercadolibre_client_secret", "tiendanube_client_id",
                    "tiendanube_client_secret"):
            monkeypatch.setattr(settings, key, "")
        out = {v["vendor"]: v for v in client.get("/api/v1/commerce/vendors", headers=auth_headers).json()["data"]}
        assert out["shopify"]["available"] is True and out["shopify"]["auth"] == "token"
        assert out["mercadolibre"]["available"] is False
        assert out["mercadolibre"]["missing"] == ["MERCADOLIBRE_CLIENT_ID", "MERCADOLIBRE_CLIENT_SECRET"]
        assert out["tiendanube"]["missing"] == ["TIENDANUBE_CLIENT_ID", "TIENDANUBE_CLIENT_SECRET"]
        assert all(v["beta"] for v in out.values())

    def test_configured_vendors_are_available(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(settings, "mercadolibre_client_id", "APP-1")
        monkeypatch.setattr(settings, "mercadolibre_client_secret", "S")
        out = {v["vendor"]: v for v in client.get("/api/v1/commerce/vendors", headers=auth_headers).json()["data"]}
        assert out["mercadolibre"]["available"] is True and out["mercadolibre"]["missing"] == []

    def test_oauth_start_without_configuration_is_a_coded_409_and_creates_nothing(
            self, client, analyst_headers, registered_user, monkeypatch):
        monkeypatch.setattr(settings, "tiendanube_client_id", "")
        monkeypatch.setattr(settings, "tiendanube_client_secret", "")
        resp = client.post("/api/v1/commerce/oauth/start", json={"vendor": "tiendanube"}, headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "commerce_not_configured"
        assert query_one("SELECT COUNT(*) AS n FROM commerce_connections WHERE tenant_id=%s",
                         (registered_user["tenant"]["id"],))["n"] == 0

    def test_a_company_that_never_uses_it_sees_nothing_change(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        before = query("SELECT id FROM datasets WHERE tenant_id=%s ORDER BY id", (tid,))
        assert client.get("/api/v1/commerce/connections", headers=auth_headers).json()["data"] == []
        client.get("/api/v1/commerce/vendors", headers=auth_headers)
        assert query("SELECT id FROM datasets WHERE tenant_id=%s ORDER BY id", (tid,)) == before
        assert query("SELECT 1 FROM inventory_sync_profiles WHERE tenant_id=%s", (tid,)) == []


class TestConnectPermissionsAndSecrets:
    def test_viewer_denied_and_nothing_stored(self, client, viewer_headers, registered_user, vendor):
        resp = client.post("/api/v1/commerce/connections", json={**SHOP}, headers=viewer_headers)
        assert resp.status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM commerce_connections WHERE tenant_id=%s",
                         (registered_user["tenant"]["id"],))["n"] == 0

    def test_analyst_connects_credentials_are_encrypted_and_never_returned(
            self, client, analyst_headers, analyst_user, vendor):
        resp = client.post("/api/v1/commerce/connections", json={**SHOP, "name": "Mi tienda"}, headers=analyst_headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert "supersecret" not in resp.text and "credentials_enc" not in data
        assert data["has_credentials"] is True and data["status"] == "untested" and data["enabled"] is False
        stored = row(data["id"])
        assert stored["tenant_id"] == analyst_user["tenant"]["id"] and stored["shop_ref"] == "demo-shop.myshopify.com"
        assert "supersecret" not in stored["credentials_enc"]
        assert json.loads(secrets.decrypt(stored["credentials_enc"]))["access_token"] == SHOP["access_token"]
        listing = client.get("/api/v1/commerce/connections", headers=analyst_headers)
        assert "supersecret" not in listing.text and "credentials_enc" not in listing.text

    def test_the_same_shop_twice_is_refused(self, client, analyst_headers, vendor):
        make(client, analyst_headers)
        resp = client.post("/api/v1/commerce/connections", json={**SHOP}, headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "commerce_exists"

    def test_a_domain_that_is_not_shopify_is_refused_before_any_request(self, client, analyst_headers, vendor):
        resp = client.post("/api/v1/commerce/connections",
                           json={"shop_domain": "evil.example.com", "access_token": "x"}, headers=analyst_headers)
        assert resp.status_code == 422 and resp.json()["error_code"] == "commerce_shopify_domain_invalid"
        assert vendor.requests == []

    def test_mutations_by_a_viewer_leave_the_connection_unchanged(
            self, client, analyst_headers, viewer_headers, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        before = row(cid)
        for method, path, body in (("post", "test", None), ("post", "preview", None), ("post", "sync", None),
                                   ("patch", "", {"interval_minutes": 60}), ("delete", "", None)):
            url = f"/api/v1/commerce/connections/{cid}" + (f"/{path}" if path else "")
            kw = {"json": body} if body is not None else {}
            assert getattr(client, method)(url, headers=viewer_headers, **kw).status_code == 403, (method, path)
        after = row(cid)
        assert after["interval_minutes"] == before["interval_minutes"] and after["sales_dataset_id"] is None
        assert after["last_run_at"] == before["last_run_at"]

    def test_another_company_gets_404_on_every_route_and_changes_nothing(
            self, client, analyst_headers, make_tenant_user_headers, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        other = make_tenant_user_headers(role="admin")
        before = row(cid)
        for method, path, body in (("post", "test", None), ("post", "preview", None), ("post", "sync", None),
                                   ("patch", "", {"interval_minutes": 60}), ("delete", "", None)):
            url = f"/api/v1/commerce/connections/{cid}" + (f"/{path}" if path else "")
            kw = {"json": body} if body is not None else {}
            resp = getattr(client, method)(url, headers=other, **kw)
            assert resp.status_code == 404, (method, path, resp.text)
        assert client.get("/api/v1/commerce/connections", headers=other).json()["data"] == []
        assert row(cid)["interval_minutes"] == before["interval_minutes"]


class TestTestGateAndPreview:
    def test_syncing_before_testing_is_refused(self, client, analyst_headers, vendor):
        cid = make(client, analyst_headers)["id"]
        resp = client.post(f"/api/v1/commerce/connections/{cid}/sync", headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "commerce_test_required"
        assert row(cid)["sales_dataset_id"] is None

    def test_a_failed_test_explains_the_stage_and_keeps_the_gate_closed(self, client, analyst_headers, vendor):
        cid = make(client, analyst_headers)["id"]
        vendor.rules.insert(0, {"match": gql("myshopifyDomain"), "queue": [R(401, {"errors": "bad"})]})
        out = client.post(f"/api/v1/commerce/connections/{cid}/test", headers=analyst_headers).json()["data"]
        assert out["ok"] is False and out["failed_step"] == "auth"
        assert out["steps"][1]["code"] == "commerce_auth_failed"
        stored = row(cid)
        assert stored["tested_at"] is None and stored["last_test"]["failed_step"] == "auth"

    def test_the_unsaved_probe_reads_but_stores_nothing(self, client, analyst_headers, registered_user, vendor):
        resp = client.post("/api/v1/commerce/probe", json={"vendor": "shopify", **SHOP}, headers=analyst_headers)
        assert resp.status_code == 200 and resp.json()["data"]["ok"] is True
        assert query_one("SELECT COUNT(*) AS n FROM commerce_connections WHERE tenant_id=%s",
                         (registered_user["tenant"]["id"],))["n"] == 0

    def test_preview_shows_what_a_sync_would_bring_and_writes_nothing(
            self, client, analyst_headers, registered_user, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        tid = registered_user["tenant"]["id"]
        datasets_before = query("SELECT id FROM datasets WHERE tenant_id=%s", (tid,))
        out = client.post(f"/api/v1/commerce/connections/{cid}/preview", headers=analyst_headers).json()["data"]
        assert out["sales"]["rows"] == 4 and out["sales"]["skus"] == 3
        assert out["sales"]["report"]["skipped"]["missing_sku"] == 1
        assert out["stock"]["rows"] == 2 and out["stock"]["report"]["skipped"]["missing_sku"] == 1
        assert query("SELECT id FROM datasets WHERE tenant_id=%s", (tid,)) == datasets_before
        assert row(cid)["sales_dataset_id"] is None
        assert query("SELECT 1 FROM inventory_stock WHERE tenant_id=%s", (tid,)) == []


class TestSalesSync:
    def test_first_sync_loads_a_dataset_and_turns_the_connection_on(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers)["id"]
        out = sync(client, analyst_headers, cid)
        assert out["run"]["error"] is None and out["run"]["initial_load"] is True
        stored = row(cid)
        assert stored["status"] == "ok" and stored["enabled"] is True and str(stored["latest_date"]) == "2024-01-04"
        rows = dataset_rows(tid, stored["sales_dataset_id"])
        assert list(rows[0].keys()) == SALES_COLUMNS
        assert sorted((r["date"], r["sku"], r["quantity"]) for r in rows) == [
            ("2024-01-01", "draft-151", "10.0"), ("2024-01-03", "element-151", "2.0"),
            ("2024-01-03", "element-152", "4.0"), ("2024-01-04", "draft-151", "3.0")]
        ds = query_one("SELECT row_count, source_type FROM datasets WHERE id=%s AND tenant_id=%s",
                       (stored["sales_dataset_id"], tid))
        assert ds["row_count"] == 4 and ds["source_type"] == "file"
        assert stored["last_stats"]["report"]["skipped"]["missing_sku"] == 1

    def test_a_store_with_no_sales_loads_nothing(self, client, analyst_headers, registered_user, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        vendor.orders({"data": {"orders": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}})
        out = sync(client, analyst_headers, cid)
        assert out["run"]["error"] == "commerce_no_sales"
        stored = row(cid)
        assert stored["sales_dataset_id"] is None and stored["enabled"] is False and stored["status"] == "error"
        assert query("SELECT 1 FROM datasets WHERE tenant_id=%s", (registered_user["tenant"]["id"],)) == []

    def test_a_later_run_swaps_the_window_a_cancelled_order_disappears_and_unchanged_writes_nothing(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers)["id"]
        sync(client, analyst_headers, cid)
        ds_id = row(cid)["sales_dataset_id"]
        path = query_one("SELECT file_path FROM datasets WHERE id=%s", (ds_id,))["file_path"]

        same = sync(client, analyst_headers, cid)
        assert same["run"]["error"] is None and same["run"]["changed"] is False

        # #2003 (3 x draft-151 on Jan 4) is cancelled in the store.
        p2 = fx("shopify_orders_page2.json")
        p2["data"]["orders"]["nodes"][0]["cancelledAt"] = "2024-01-05T00:00:00Z"
        vendor.orders(fx("shopify_orders_page1.json"), p2)
        changed = sync(client, analyst_headers, cid)
        assert changed["run"]["changed"] is True
        rows = dataset_rows(tid, ds_id)
        assert ("2024-01-04", "draft-151") not in [(r["date"], r["sku"]) for r in rows]
        assert len(rows) == 3
        assert row(cid)["last_changed_at"] is not None

    def test_a_response_that_empties_the_window_is_not_applied_and_history_stays(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers)["id"]
        sync(client, analyst_headers, cid)
        ds_id = row(cid)["sales_dataset_id"]
        before = dataset_rows(tid, ds_id)
        vendor.orders({"data": {"orders": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}})
        out = sync(client, analyst_headers, cid)
        assert out["run"]["error"] == "sales_sync_window_shrank"
        assert dataset_rows(tid, ds_id) == before
        stored = row(cid)
        assert stored["status"] == "error" and stored["last_error_code"] == "sales_sync_window_shrank"

    def test_a_revoked_token_stops_the_connection_instead_of_retrying(
            self, client, analyst_headers, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        sync(client, analyst_headers, cid)
        vendor.rules.insert(0, {"match": gql("query Orders"), "queue": [R(401, {"errors": "revoked"})]})
        out = sync(client, analyst_headers, cid)
        assert out["run"]["error"] == "commerce_auth_failed"
        assert row(cid)["status"] == "blocked"
        execute("UPDATE commerce_connections SET next_run_at = NOW() - interval '1 minute' WHERE id=%s", (cid,))
        assert cid not in [r["id"] for r in service.claim_due(50)]

    def test_only_enabled_unblocked_due_connections_are_claimed(self, client, analyst_headers, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        execute("UPDATE commerce_connections SET next_run_at = NOW() - interval '1 minute' WHERE id=%s", (cid,))
        assert cid not in [r["id"] for r in service.claim_due(50)]          # never synced: not enabled
        sync(client, analyst_headers, cid)
        execute("UPDATE commerce_connections SET next_run_at = NOW() - interval '1 minute' WHERE id=%s", (cid,))
        assert cid in [r["id"] for r in service.claim_due(50)]
        assert row(cid)["lease_until"] is not None


class TestStockThroughTheInventorySync:
    def _stock(self, tid):
        return {r["sku"]: float(r["current_stock"]) for r in
                query("SELECT sku, current_stock FROM inventory_stock WHERE tenant_id=%s", (tid,))}

    def test_stock_is_pushed_through_a_previewed_push_profile(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers, sync_stock=True)["id"]
        out = sync(client, analyst_headers, cid)
        assert out["run"]["stock"]["state"] == "ok", out["run"]["stock"]
        stored = row(cid)
        profile = query_one("SELECT * FROM inventory_sync_profiles WHERE id=%s AND tenant_id=%s",
                            (stored["stock_profile_id"], tid))
        assert profile["source_kind"] == "push" and profile["enabled"] is True
        assert profile["dry_run_hash"] == profile["config_hash"]           # previewed before enabled
        assert profile["missing_policy"] == "ignore"
        assert self._stock(tid) == {"element-151": 10.0, "draft-151": 20.0}
        assert stored["stock_state"] == "ok"

    def test_stock_is_off_unless_asked_for(self, client, analyst_headers, registered_user, vendor):
        cid = connect_tested(client, analyst_headers)["id"]
        sync(client, analyst_headers, cid)
        assert query("SELECT 1 FROM inventory_stock WHERE tenant_id=%s", (registered_user["tenant"]["id"],)) == []
        assert row(cid)["stock_profile_id"] is None and row(cid)["stock_state"] is None

    def test_an_empty_stock_answer_is_held_and_stock_stays(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers, sync_stock=True)["id"]
        sync(client, analyst_headers, cid)
        before = self._stock(tid)
        empty = {"data": {"inventoryItems": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}
        vendor.rules.insert(0, {"match": gql("query Stock"), "queue": [R(body=empty)]})
        out = sync(client, analyst_headers, cid)
        assert out["run"]["stock"]["state"] == "held" and out["run"]["stock"]["code"] == "commerce_stock_empty"
        assert self._stock(tid) == before and row(cid)["stock_state"] == "held"
        events = query("SELECT action FROM activity_logs WHERE tenant_id=%s AND action='commerce.stock_held'", (tid,))
        assert len(events) == 1

    def test_a_stock_failure_does_not_undo_the_sales_that_arrived(
            self, client, analyst_headers, registered_user, vendor):
        cid = connect_tested(client, analyst_headers, sync_stock=True)["id"]
        vendor.rules.insert(0, {"match": gql("query Stock"), "queue": [R(401, {"errors": "no"})]})
        out = sync(client, analyst_headers, cid)
        assert out["run"]["error"] is None and out["run"]["stock"]["state"] == "error"
        assert row(cid)["sales_dataset_id"] is not None and row(cid)["status"] == "ok"


class TestMercadoLibreOauthFlow:
    @pytest.fixture
    def configured(self, monkeypatch):
        monkeypatch.setattr(settings, "mercadolibre_client_id", "APP-1")
        monkeypatch.setattr(settings, "mercadolibre_client_secret", "SECRET-1")
        monkeypatch.setattr(settings, "frontend_url", "https://app.example")

    def _start(self, client, headers):
        resp = client.post("/api/v1/commerce/oauth/start", json={"vendor": "mercadolibre", "country": "AR",
                                                                 "name": "Mi ML"}, headers=headers)
        assert resp.status_code == 200, resp.text
        return resp

    def test_start_returns_the_authorise_url_and_binds_the_browser(self, client, analyst_headers, configured):
        from urllib.parse import parse_qs, urlparse
        resp = self._start(client, analyst_headers)
        url = resp.json()["data"]["authorize_url"]
        q = parse_qs(urlparse(url).query)
        assert urlparse(url).hostname == "auth.mercadolibre.com.ar" and q["client_id"] == ["APP-1"]
        assert q["redirect_uri"] == ["https://app.example/api/v1/commerce/oauth/callback"]
        assert "stockai_commerce_binding" in resp.headers.get("set-cookie", "")
        pending = row(resp.json()["data"]["connection_id"])
        assert pending["status"] == "pending_oauth" and pending["oauth_state_hash"] and not pending["credentials_enc"]

    def test_callback_stores_encrypted_tokens_once_and_a_replay_finds_nothing(
            self, client, analyst_headers, registered_user, configured, vendor):
        from urllib.parse import parse_qs, urlparse
        resp = self._start(client, analyst_headers)
        cid = resp.json()["data"]["connection_id"]
        state = parse_qs(urlparse(resp.json()["data"]["authorize_url"]).query)["state"][0]
        vendor.when(path_is("/oauth/token"), R(body=fx("ml_token.json")))
        client.cookies.set("stockai_commerce_binding", resp.cookies.get("stockai_commerce_binding"))
        back = client.get(f"/api/v1/commerce/oauth/callback?code=CODE&state={state}", follow_redirects=False)
        assert back.status_code == 302 and back.headers["location"].endswith(f"/archivos?store={cid}")
        stored = row(cid)
        assert stored["status"] == "untested" and stored["shop_ref"] == "8812345" and stored["oauth_state_hash"] is None
        assert "TG-new-refresh" not in stored["credentials_enc"]
        assert json.loads(secrets.decrypt(stored["credentials_enc"]))["refresh_token"] == "TG-new-refresh"
        again = client.get(f"/api/v1/commerce/oauth/callback?code=CODE&state={state}", follow_redirects=False)
        assert "store_error=commerce_oauth_state_invalid" in again.headers["location"]

    def test_a_callback_from_another_browser_is_refused_and_connects_nothing(
            self, client, analyst_headers, configured, vendor):
        from urllib.parse import parse_qs, urlparse
        resp = self._start(client, analyst_headers)
        cid = resp.json()["data"]["connection_id"]
        state = parse_qs(urlparse(resp.json()["data"]["authorize_url"]).query)["state"][0]
        client.cookies.clear()
        back = client.get(f"/api/v1/commerce/oauth/callback?code=CODE&state={state}", follow_redirects=False)
        assert "store_error=commerce_oauth_state_invalid" in back.headers["location"]
        assert not row(cid)["credentials_enc"] and not vendor.calls(path_is("/oauth/token"))

    def test_a_declined_authorisation_lands_on_a_readable_error(self, client, configured):
        back = client.get("/api/v1/commerce/oauth/callback?error=access_denied&state=x", follow_redirects=False)
        assert back.status_code == 302 and "store_error=commerce_oauth_denied" in back.headers["location"]

    def test_a_refreshed_token_is_persisted_encrypted_before_the_run_goes_on(
            self, client, analyst_headers, registered_user, configured, vendor):
        tid = registered_user["tenant"]["id"]
        creds = {"access_token": "OLD", "refresh_token": "OLD-R", "user_id": "8812345", "expires_at": 1}
        cid = query_one(
            """INSERT INTO commerce_connections (tenant_id, vendor, name, shop_ref, credentials_enc, status,
                   tested_at, created_by) VALUES (%s,'mercadolibre','ML','8812345',%s,'tested',NOW(),'u') RETURNING id""",
            (tid, secrets.encrypt(json.dumps(creds))))["id"]
        vendor.when(path_is("/oauth/token"), R(body=fx("ml_token.json")))
        vendor.when(path_is("/orders/search"), R(body=fx("ml_orders_search.json")),
                    R(body={"results": [], "paging": {"total": 0, "offset": 0, "limit": 50}}))
        out = sync(client, analyst_headers, cid)
        assert out["run"]["error"] is None, out
        saved = json.loads(secrets.decrypt(row(cid)["credentials_enc"]))
        assert saved["refresh_token"] == "TG-new-refresh" and saved["access_token"] == "APP_USR-123-new"


class TestDeleteKeepsData:
    def test_removing_a_connection_forgets_credentials_but_keeps_the_sales(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers)["id"]
        sync(client, analyst_headers, cid)
        ds_id = row(cid)["sales_dataset_id"]
        resp = client.delete(f"/api/v1/commerce/connections/{cid}", headers=analyst_headers)
        assert resp.status_code == 200 and resp.json()["data"]["dataset_id"] == ds_id
        assert row(cid) is None
        assert query_one("SELECT 1 AS x FROM datasets WHERE id=%s AND tenant_id=%s", (ds_id, tid))
        assert len(dataset_rows(tid, ds_id)) == 4


class TestMercadoLibreRefreshRace:
    """The refresh token is single-use: the worker, a test and a preview can all
    find the access token expired in the same second."""

    def _connection(self, tid, creds):
        return query_one(
            """INSERT INTO commerce_connections (tenant_id, vendor, name, shop_ref, credentials_enc, status)
               VALUES (%s,'mercadolibre','ML','8812345',%s,'tested') RETURNING *""",
            (tid, secrets.encrypt(json.dumps(creds))))

    def test_a_second_process_adopts_the_pair_the_first_stored_and_spends_nothing(
            self, registered_user, monkeypatch):
        import time
        monkeypatch.setattr(service, "app_credentials", lambda vendor, tenant_id=None: ("APP", "SECRET"))
        fake = FakeVendor()
        monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(fake))
        monkeypatch.setattr(chttp, "sleep", lambda s: None)
        fake.when(lambda r: r.url.path == "/oauth/token",
                  R(body={"access_token": "NEVER", "refresh_token": "NEVER", "expires_in": 21600}))
        fake.when(lambda r: r.url.path == "/orders/search", R(body={"results": [], "paging": {"total": 0}}))
        tid = registered_user["tenant"]["id"]
        stale = {"access_token": "OLD", "refresh_token": "R1", "user_id": "8812345", "expires_at": 1}
        conn_row = self._connection(tid, stale)
        loser = service.connector_for(conn_row)             # built from the stale pair
        # Meanwhile the worker refreshed: R1 is spent, the row holds R2.
        fresh = {**stale, "access_token": "NEW", "refresh_token": "R2", "expires_at": int(time.time()) + 20000}
        execute("UPDATE commerce_connections SET credentials_enc = %s WHERE id = %s",
                (secrets.encrypt(json.dumps(fresh)), conn_row["id"]))
        loser.read_sales(__import__("datetime").date.today().isoformat())
        assert not [r for r in fake.requests if r.url.path == "/oauth/token"]
        sent = [r for r in fake.requests if r.url.path == "/orders/search"][0]
        assert sent.headers["Authorization"] == "Bearer NEW"
        stored = json.loads(secrets.decrypt(row(conn_row["id"])["credentials_enc"]))
        assert stored["refresh_token"] == "R2"

    def test_a_refresh_stores_the_new_pair_in_the_row(self, registered_user, monkeypatch):
        monkeypatch.setattr(service, "app_credentials", lambda vendor, tenant_id=None: ("APP", "SECRET"))
        fake = FakeVendor()
        monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(fake))
        monkeypatch.setattr(chttp, "sleep", lambda s: None)
        fake.when(lambda r: r.url.path == "/oauth/token",
                  R(body={"access_token": "A2", "refresh_token": "R2", "expires_in": 21600}))
        fake.when(lambda r: r.url.path == "/orders/search", R(body={"results": [], "paging": {"total": 0}}))
        tid = registered_user["tenant"]["id"]
        conn_row = self._connection(tid, {"access_token": "OLD", "refresh_token": "R1",
                                          "user_id": "8812345", "expires_at": 1})
        service.connector_for(conn_row).read_sales(__import__("datetime").date.today().isoformat())
        stored = json.loads(secrets.decrypt(row(conn_row["id"])["credentials_enc"]))
        assert stored["refresh_token"] == "R2" and stored["access_token"] == "A2"
        assert stored["user_id"] == "8812345"


class TestTwoFirstLoadsRacing:
    def test_the_run_that_loses_the_first_load_drops_its_dataset_and_keeps_the_winners(
            self, client, analyst_headers, registered_user, vendor, monkeypatch):
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers)["id"]
        real = service._create_dataset

        def create_then_lose(*args, **kwargs):
            made = real(*args, **kwargs)
            # Another run (a lapsed lease) attached its own dataset in the meantime.
            execute("UPDATE commerce_connections SET sales_dataset_id = 'ds_winner' WHERE id = %s", (cid,))
            return made
        monkeypatch.setattr(service, "_create_dataset", create_then_lose)
        before = {r["id"] for r in query("SELECT id FROM datasets WHERE tenant_id=%s", (tid,))}
        out = client.post(f"/api/v1/commerce/connections/{cid}/sync", headers=analyst_headers)
        assert out.status_code == 200 and out.json()["data"]["run"]["error"] == "commerce_running"
        assert row(cid)["sales_dataset_id"] == "ds_winner"
        assert {r["id"] for r in query("SELECT id FROM datasets WHERE tenant_id=%s", (tid,))} == before


class TestLeaseLostDuringARead:
    def test_a_run_whose_lease_was_taken_over_does_not_swap_the_window(
            self, client, analyst_headers, registered_user, vendor, monkeypatch):
        from backend.commerce.shopify import Shopify
        tid = registered_user["tenant"]["id"]
        cid = connect_tested(client, analyst_headers)["id"]
        sync(client, analyst_headers, cid)
        ds_id = row(cid)["sales_dataset_id"]
        before = dataset_rows(tid, ds_id)
        # The store now has a cancelled order, so this run WOULD change the data.
        p2 = fx("shopify_orders_page2.json")
        p2["data"]["orders"]["nodes"][0]["cancelledAt"] = "2024-01-05T00:00:00Z"
        vendor.orders(fx("shopify_orders_page1.json"), p2)
        leased = service.claim_due.__globals__["query"](
            "UPDATE commerce_connections SET lease_until = NOW() + interval '30 minutes' WHERE id = %s RETURNING *",
            (cid,))[0]
        real = Shopify.read_sales

        def read_while_another_run_claims(self, *a, **kw):
            out = real(self, *a, **kw)
            execute("UPDATE commerce_connections SET lease_until = NOW() + interval '31 minutes' WHERE id = %s",
                    (cid,))
            return out
        monkeypatch.setattr(Shopify, "read_sales", read_while_another_run_claims)
        stats = service.run(dict(leased))
        assert stats["error"] == "commerce_running"
        assert dataset_rows(tid, ds_id) == before
        assert row(cid)["lease_until"] is not None          # the new owner's lease is untouched


class TestPendingOauthRows:
    def test_starting_again_replaces_the_persons_unfinished_start(self, client, analyst_headers,
                                                                   registered_user, monkeypatch):
        monkeypatch.setattr(settings, "tiendanube_client_id", "APP")
        monkeypatch.setattr(settings, "tiendanube_client_secret", "S")
        tid = registered_user["tenant"]["id"]
        for _ in range(3):
            assert client.post("/api/v1/commerce/oauth/start", json={"vendor": "tiendanube"},
                               headers=analyst_headers).status_code == 200
        assert query_one("SELECT COUNT(*) AS n FROM commerce_connections WHERE tenant_id=%s "
                         "AND status='pending_oauth'", (tid,))["n"] == 1
