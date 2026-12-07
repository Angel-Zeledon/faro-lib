"""Accounting connections end to end: API, database state, preview, import, brake.

The vendors are scripted `httpx.MockTransport`s serving the documented example
payloads (see test_accounting_connectors.py); everything else is real: the router,
the encrypted credentials, the supplier service, the inventory sync push path and
its safety brake, the plan's SKU ceiling.
"""
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from backend.accounting import service
from backend.commerce import http as chttp
from backend.config import settings
from backend.datasources import secrets
from backend.db.connection import execute, query, query_one
from backend.tests.test_accounting_connectors import FakeVendor, R, fx, qbo_query

REALM = "9130"


@pytest.fixture
def configured(monkeypatch):
    for key, value in (("quickbooks_client_id", "QB-CID"), ("quickbooks_client_secret", "QB-SEC"),
                       ("xero_client_id", "XE-CID"), ("xero_client_secret", "XE-SEC"),
                       ("frontend_url", "https://app.example")):
        monkeypatch.setattr(settings, key, value)


@pytest.fixture
def vendor(monkeypatch, configured):
    fake = FakeVendor()
    monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(fake))
    monkeypatch.setattr(chttp, "sleep", lambda s: None)
    fake.when(lambda r: r.url.host == "oauth.platform.intuit.com", R(body=fx("qbo_token.json")))
    fake.when(lambda r: r.url.path.endswith(f"/companyinfo/{REALM}"), R(body=fx("qbo_companyinfo.json")))
    fake.when(qbo_query("count(*)"), R(body=fx("qbo_count.json")))
    fake.when(qbo_query("from Item"), R(body=fx("qbo_items_page1.json")))
    fake.when(qbo_query("from Vendor"), R(body=fx("qbo_vendors.json")))
    fake.when(lambda r: r.url.host == "identity.xero.com", R(body=fx("xero_token.json")))
    fake.when(lambda r: r.url.path == "/connections", R(body=fx("xero_connections_two.json")))
    return fake


def creds(**extra):
    return {"access_token": "AT", "refresh_token": "RT", "expires_at": int(time.time()) + 3000,
            "realm_id": REALM, **extra}


def insert(tid, *, tested=True, previewed=False, credentials=None, vendor_name="quickbooks", ref=REALM):
    return query_one(
        """INSERT INTO accounting_connections (tenant_id, vendor, name, company_ref, credentials_enc, status,
               tested_at, previewed_at, created_by)
           VALUES (%s,%s,'Contabilidad',%s,%s,%s,CASE WHEN %s THEN NOW() END,CASE WHEN %s THEN NOW() END,'u')
           RETURNING id""",
        (tid, vendor_name, ref, secrets.encrypt(json.dumps(credentials or creds())),
         "tested" if tested else "untested", tested, previewed))["id"]


def row(cid):
    return query_one("SELECT * FROM accounting_connections WHERE id = %s", (cid,))


def stock(tid):
    return {r["sku"]: (float(r["current_stock"]), r["unit_cost"]) for r in
            query("SELECT sku, current_stock, unit_cost FROM inventory_stock WHERE tenant_id=%s", (tid,))}


def suppliers(tid):
    return sorted(r["name"] for r in query("SELECT name FROM suppliers WHERE tenant_id=%s", (tid,)))


def url(cid, action=""):
    return f"/api/v1/accounting/connections/{cid}" + (f"/{action}" if action else "")


class TestVendorsAndDegradation:
    def test_unconfigured_connectors_name_what_is_missing(self, client, auth_headers, monkeypatch):
        for key in ("quickbooks_client_id", "quickbooks_client_secret", "xero_client_id", "xero_client_secret"):
            monkeypatch.setattr(settings, key, "")
        out = {v["vendor"]: v for v in client.get("/api/v1/accounting/vendors", headers=auth_headers).json()["data"]}
        assert out["quickbooks"] == {"vendor": "quickbooks", "available": False, "beta": True,
                                     "missing": ["QUICKBOOKS_CLIENT_ID", "QUICKBOOKS_CLIENT_SECRET"]}
        assert out["xero"]["missing"] == ["XERO_CLIENT_ID", "XERO_CLIENT_SECRET"]

    def test_configured_connectors_are_available(self, client, auth_headers, configured):
        out = client.get("/api/v1/accounting/vendors", headers=auth_headers).json()["data"]
        assert all(v["available"] and v["missing"] == [] for v in out)

    def test_start_without_configuration_is_a_coded_409_and_creates_nothing(
            self, client, analyst_headers, registered_user, configured, monkeypatch):
        monkeypatch.setattr(settings, "xero_client_id", "")
        resp = client.post("/api/v1/accounting/oauth/start", json={"vendor": "xero"}, headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "accounting_not_configured"
        assert resp.json()["error_params"]["missing"] == "XERO_CLIENT_ID"
        assert query("SELECT 1 FROM accounting_connections WHERE tenant_id=%s", (registered_user["tenant"]["id"],)) == []

    def test_a_company_that_never_uses_it_sees_nothing(self, client, auth_headers, registered_user):
        assert client.get("/api/v1/accounting/connections", headers=auth_headers).json()["data"] == []
        assert query("SELECT 1 FROM inventory_sync_profiles WHERE tenant_id=%s", (registered_user["tenant"]["id"],)) == []


class TestQuickBooksOauth:
    def _start(self, client, headers):
        resp = client.post("/api/v1/accounting/oauth/start", json={"vendor": "quickbooks", "name": "Mis libros"},
                           headers=headers)
        assert resp.status_code == 200, resp.text
        return resp

    def test_viewer_cannot_start_and_nothing_is_stored(self, client, viewer_headers, registered_user, configured):
        resp = client.post("/api/v1/accounting/oauth/start", json={"vendor": "quickbooks"}, headers=viewer_headers)
        assert resp.status_code == 403
        assert query("SELECT 1 FROM accounting_connections WHERE tenant_id=%s", (registered_user["tenant"]["id"],)) == []

    def test_start_returns_intuits_url_and_binds_the_browser(self, client, analyst_headers, configured):
        resp = self._start(client, analyst_headers)
        data = resp.json()["data"]
        q = parse_qs(urlparse(data["authorize_url"]).query)
        assert urlparse(data["authorize_url"]).hostname == "appcenter.intuit.com"
        assert q["redirect_uri"] == ["https://app.example/api/v1/accounting/oauth/callback"]
        assert "stockai_accounting_binding" in resp.headers.get("set-cookie", "")
        pending = row(data["connection_id"])
        assert pending["status"] == "pending_oauth" and pending["oauth_state_hash"] and not pending["credentials_enc"]
        assert pending["name"] == "Mis libros"

    def test_callback_stores_encrypted_tokens_with_the_realm_once(self, client, analyst_headers, vendor):
        resp = self._start(client, analyst_headers)
        cid = resp.json()["data"]["connection_id"]
        state = parse_qs(urlparse(resp.json()["data"]["authorize_url"]).query)["state"][0]
        client.cookies.set("stockai_accounting_binding", resp.cookies.get("stockai_accounting_binding"))
        back = client.get(f"/api/v1/accounting/oauth/callback?code=C&state={state}&realmId={REALM}",
                          follow_redirects=False)
        assert back.status_code == 302 and back.headers["location"].endswith(f"/archivos?accounting={cid}")
        stored = row(cid)
        assert stored["status"] == "untested" and stored["company_ref"] == REALM and stored["oauth_state_hash"] is None
        assert "AB11-qbo-refresh-new" not in stored["credentials_enc"]
        saved = json.loads(secrets.decrypt(stored["credentials_enc"]))
        assert saved["refresh_token"] == "AB11-qbo-refresh-new" and saved["realm_id"] == REALM
        again = client.get(f"/api/v1/accounting/oauth/callback?code=C&state={state}&realmId={REALM}",
                           follow_redirects=False)
        assert "accounting_error=accounting_oauth_state_invalid" in again.headers["location"]

    def test_a_callback_from_another_browser_connects_nothing(self, client, analyst_headers, vendor):
        resp = self._start(client, analyst_headers)
        cid = resp.json()["data"]["connection_id"]
        state = parse_qs(urlparse(resp.json()["data"]["authorize_url"]).query)["state"][0]
        client.cookies.clear()
        back = client.get(f"/api/v1/accounting/oauth/callback?code=C&state={state}&realmId={REALM}",
                          follow_redirects=False)
        assert "accounting_error=accounting_oauth_state_invalid" in back.headers["location"]
        assert not row(cid)["credentials_enc"] and not vendor.calls(lambda r: r.url.host == "oauth.platform.intuit.com")

    def test_a_declined_authorisation_lands_on_a_readable_error(self, client, configured):
        back = client.get("/api/v1/accounting/oauth/callback?error=access_denied&state=x", follow_redirects=False)
        assert back.status_code == 302 and "accounting_error=accounting_oauth_denied" in back.headers["location"]


class TestXeroOrganisationChoice:
    def test_several_organisations_wait_for_a_choice_then_the_pick_sticks(
            self, client, analyst_headers, viewer_headers, vendor):
        resp = client.post("/api/v1/accounting/oauth/start", json={"vendor": "xero"}, headers=analyst_headers)
        cid = resp.json()["data"]["connection_id"]
        state = parse_qs(urlparse(resp.json()["data"]["authorize_url"]).query)["state"][0]
        client.cookies.set("stockai_accounting_binding", resp.cookies.get("stockai_accounting_binding"))
        client.get(f"/api/v1/accounting/oauth/callback?code=C&state={state}", follow_redirects=False)
        waiting = row(cid)
        assert waiting["status"] == "choose_company" and waiting["company_ref"] is None
        assert [c["name"] for c in waiting["company_choices"]] == ["Demo Company (NZ)", "Second Org Ltd"]
        # Testing before choosing is refused in words.
        test = client.post(url(cid, "test"), headers=analyst_headers)
        assert test.status_code == 409 and test.json()["error_code"] == "accounting_company_choice_required"
        pick = {"company_id": "22222222-b6d4-4a92-ba7b-538af6289c58"}
        assert client.post(url(cid, "company"), json=pick, headers=viewer_headers).status_code == 403
        assert row(cid)["status"] == "choose_company"
        bad = client.post(url(cid, "company"), json={"company_id": "not-offered"}, headers=analyst_headers)
        assert bad.status_code == 422 and bad.json()["error_code"] == "accounting_company_unknown"
        ok = client.post(url(cid, "company"), json=pick, headers=analyst_headers)
        assert ok.status_code == 200, ok.text
        chosen = row(cid)
        assert chosen["status"] == "untested" and chosen["company_ref"] == pick["company_id"]
        assert chosen["company_name"] == "Second Org Ltd" and chosen["company_choices"] is None
        assert json.loads(secrets.decrypt(chosen["credentials_enc"]))["tenant_id"] == pick["company_id"]


class TestGatesPermissionsAndTenancy:
    def test_preview_and_import_need_a_passed_test(self, client, analyst_headers, registered_user, vendor):
        cid = insert(registered_user["tenant"]["id"], tested=False)
        for action in ("preview", "import"):
            resp = client.post(url(cid, action), headers=analyst_headers)
            assert resp.status_code == 409 and resp.json()["error_code"] == "accounting_test_required"

    def test_a_passing_test_opens_the_gate_and_names_the_company(self, client, analyst_headers, registered_user, vendor):
        cid = insert(registered_user["tenant"]["id"], tested=False)
        out = client.post(url(cid, "test"), headers=analyst_headers).json()["data"]
        assert out["ok"] is True, out
        stored = row(cid)
        assert stored["status"] == "tested" and stored["tested_at"] is not None
        assert stored["company_name"] == "Sandbox Company_US_1"

    def test_a_failed_test_explains_the_stage_and_keeps_the_gate_closed(
            self, client, analyst_headers, registered_user, vendor):
        cid = insert(registered_user["tenant"]["id"], tested=False)
        vendor.rules.insert(0, {"match": lambda r: "companyinfo" in r.url.path,
                                "queue": [R(401, fx("qbo_fault_401.json"))]})
        out = client.post(url(cid, "test"), headers=analyst_headers).json()["data"]
        assert out["ok"] is False and out["steps"][0]["code"] == "accounting_auth_failed"
        assert row(cid)["tested_at"] is None and row(cid)["last_test"]["failed_step"] == "auth"

    def test_the_first_import_needs_a_preview_and_writes_nothing_without_it(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = insert(tid)
        resp = client.post(url(cid, "import"), headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "accounting_preview_required"
        assert stock(tid) == {} and suppliers(tid) == [] and row(cid)["last_run_at"] is None

    def test_a_viewer_changes_nothing_on_any_route(self, client, viewer_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = insert(tid, previewed=True)
        before = row(cid)
        for method, action, body in (("post", "test", None), ("post", "preview", None), ("post", "import", None),
                                     ("patch", "", {"interval_minutes": 60}), ("delete", "", None)):
            kw = {"json": body} if body is not None else {}
            assert getattr(client, method)(url(cid, action), headers=viewer_headers, **kw).status_code == 403
        after = row(cid)
        assert after["interval_minutes"] == before["interval_minutes"] and after["last_run_at"] is None
        assert after["previewed_at"] == before["previewed_at"] and stock(tid) == {} and suppliers(tid) == []
        assert vendor.requests == []

    def test_another_company_gets_404_and_changes_nothing(
            self, client, registered_user, make_tenant_user_headers, vendor):
        cid = insert(registered_user["tenant"]["id"], previewed=True)
        other = make_tenant_user_headers(role="admin")
        for method, action, body in (("post", "test", None), ("post", "preview", None), ("post", "import", None),
                                     ("patch", "", {"interval_minutes": 60}), ("delete", "", None)):
            kw = {"json": body} if body is not None else {}
            assert getattr(client, method)(url(cid, action), headers=other, **kw).status_code == 404
        assert client.get("/api/v1/accounting/connections", headers=other).json()["data"] == []
        assert row(cid) is not None and row(cid)["last_run_at"] is None

    def test_credentials_never_leave_the_api(self, client, analyst_headers, registered_user, configured):
        insert(registered_user["tenant"]["id"])
        listing = client.get("/api/v1/accounting/connections", headers=analyst_headers)
        assert "credentials_enc" not in listing.text and "RT" not in json.dumps(listing.json()["data"][0]
                                                                                .get("last_test") or {})
        assert listing.json()["data"][0]["has_credentials"] is True


class TestPreviewThenImport:
    def test_preview_says_what_would_change_and_writes_nothing(self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        execute("INSERT INTO suppliers (tenant_id, name) VALUES (%s, 'books by bessie')", (tid,))
        execute("INSERT INTO inventory_stock (tenant_id, sku, warehouse, current_stock, unit_cost) "
                "VALUES (%s, 'GS-100', 'principal', 7, 4.5)", (tid,))
        cid = insert(tid)
        before_stock, before_sup = stock(tid), suppliers(tid)
        out = client.post(url(cid, "preview"), headers=analyst_headers).json()["data"]
        assert out["items"]["read"] == 3 and out["items"]["new"] == 2
        assert sorted(out["items"]["new_sample"]) == ["PMP-1", "SH-1"]
        assert out["items"]["stock_sample"] == [{"sku": "GS-100", "before": 7.0, "after": 10.0}]
        assert out["items"]["cost_changes"] == 0
        assert out["items"]["report"]["skipped"]["no_cost"] == 1
        assert out["suppliers"]["matched"] == 1 and out["suppliers"]["create"] == 2
        assert out["suppliers"]["create_sample"] == ["Bob's Burger Joint", "Hall Properties"]
        assert stock(tid) == before_stock and suppliers(tid) == before_sup
        assert query("SELECT 1 FROM inventory_sync_profiles WHERE tenant_id=%s", (tid,)) == []
        assert row(cid)["previewed_at"] is not None

    def test_import_writes_stock_cost_and_suppliers_without_duplicates(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        execute("INSERT INTO suppliers (tenant_id, name) VALUES (%s, 'books by bessie')", (tid,))
        cid = insert(tid, previewed=True)
        resp = client.post(url(cid, "import"), headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        run = resp.json()["data"]["run"]
        assert run["error"] is None and run["stock"]["state"] == "ok", run
        assert stock(tid) == {"GS-100": (10.0, 4.5), "PMP-1": (25.0, 10.0), "SH-1": (40.0, None)}
        assert suppliers(tid) == ["Bob's Burger Joint", "Hall Properties", "books by bessie"]
        assert run["suppliers"] == {"created": 2, "matched": 1, "matched_inactive": 0}
        links = {r["sku"]: r["name"] for r in query(
            "SELECT ss.sku, s.name FROM sku_suppliers ss JOIN suppliers s ON s.id = ss.supplier_id "
            "WHERE ss.tenant_id=%s AND ss.is_primary", (tid,))}
        assert links == {"GS-100": "Bob's Burger Joint", "PMP-1": "books by bessie"}
        stored = row(cid)
        profile = query_one("SELECT * FROM inventory_sync_profiles WHERE id=%s AND tenant_id=%s",
                            (stored["stock_profile_id"], tid))
        assert profile["source_kind"] == "push" and profile["enabled"] is True
        assert profile["dry_run_hash"] == profile["config_hash"] and profile["missing_policy"] == "ignore"
        assert stored["status"] == "ok" and stored["enabled"] is True and stored["last_ok_at"] is not None
        # A second import neither duplicates a supplier nor relinks a product.
        again = client.post(url(cid, "import"), headers=analyst_headers).json()["data"]["run"]
        assert again["suppliers"] == {"created": 0, "matched": 3, "matched_inactive": 0}
        assert len(suppliers(tid)) == 3
        assert query_one("SELECT COUNT(*) AS n FROM sku_suppliers WHERE tenant_id=%s", (tid,))["n"] == 2

    def test_a_deactivated_supplier_is_matched_not_recreated(self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        execute("INSERT INTO suppliers (tenant_id, name, active) VALUES (%s, 'Hall Properties', FALSE)", (tid,))
        cid = insert(tid, previewed=True)
        run = client.post(url(cid, "import"), headers=analyst_headers).json()["data"]["run"]
        assert run["suppliers"]["matched_inactive"] == 1
        assert query_one("SELECT COUNT(*) AS n FROM suppliers WHERE tenant_id=%s AND LOWER(name)='hall properties'",
                         (tid,))["n"] == 1

    def test_an_empty_item_list_is_held_and_the_stock_stays(self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        execute("INSERT INTO inventory_stock (tenant_id, sku, warehouse, current_stock) "
                "VALUES (%s, 'KEEP', 'principal', 5)", (tid,))
        vendor.rules.insert(0, {"match": qbo_query("from Item"), "queue": [R(body=fx("qbo_items_empty.json"))]})
        cid = insert(tid, previewed=True)
        run = client.post(url(cid, "import"), headers=analyst_headers).json()["data"]["run"]
        assert run["stock"] == {"state": "held", "code": "accounting_items_empty"}
        assert stock(tid) == {"KEEP": (5.0, None)}
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id=%s AND action='accounting.stock_held'",
                         (tid,))) == 1

    def test_a_revoked_authorisation_stops_the_connection(self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        vendor.rules.insert(0, {"match": lambda r: r.url.host == "oauth.platform.intuit.com",
                                "queue": [R(400, {"error": "invalid_grant"})]})
        cid = insert(tid, previewed=True, credentials=creds(expires_at=1))
        run = client.post(url(cid, "import"), headers=analyst_headers).json()["data"]["run"]
        assert run["error"] == "accounting_token_refresh_failed"
        stored = row(cid)
        assert stored["status"] == "blocked" and stored["last_error_code"] == "accounting_token_refresh_failed"
        assert stock(tid) == {} and suppliers(tid) == []

    def test_a_refreshed_pair_is_stored_encrypted_before_the_run_goes_on(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = insert(tid, previewed=True, credentials=creds(expires_at=1))
        run = client.post(url(cid, "import"), headers=analyst_headers).json()["data"]["run"]
        assert run["error"] is None, run
        saved = json.loads(secrets.decrypt(row(cid)["credentials_enc"]))
        assert saved["refresh_token"] == "AB11-qbo-refresh-new" and saved["realm_id"] == REALM
        assert len(vendor.calls(lambda r: r.url.host == "oauth.platform.intuit.com")) == 1


class TestSkuCeiling:
    @pytest.fixture
    def free_and_nearly_full(self, registered_user, monkeypatch):
        monkeypatch.setattr(settings, "testing_mode", False)
        tid = registered_user["tenant"]["id"]
        execute("UPDATE tenants SET tier = 'free' WHERE id = %s", (tid,))
        for n in range(98):
            execute("INSERT INTO inventory_stock (tenant_id, sku, warehouse, current_stock) "
                    "VALUES (%s, %s, 'principal', 1)", (tid, f"OLD-{n:03d}"))
        return tid

    def test_preview_warns_before_anything_is_tried(self, client, analyst_headers, free_and_nearly_full, vendor):
        cid = insert(free_and_nearly_full)
        out = client.post(url(cid, "preview"), headers=analyst_headers).json()["data"]
        assert out["ceiling"] == {"max": 100, "current": 98, "adding": 3, "exceeds": True}

    def test_an_import_past_the_ceiling_is_refused_whole_with_the_limit_error(
            self, client, analyst_headers, free_and_nearly_full, vendor):
        tid = free_and_nearly_full
        cid = insert(tid, previewed=True)
        resp = client.post(url(cid, "import"), headers=analyst_headers)
        assert resp.status_code == 403 and resp.json()["error_code"] == "PLAN_LIMIT_REACHED"
        assert resp.json()["error_params"]["limit"] == "max_skus"
        assert query_one("SELECT COUNT(*) AS n FROM inventory_stock WHERE tenant_id=%s", (tid,))["n"] == 98
        assert suppliers(tid) == []                       # nothing at all was written
        stored = row(cid)
        assert stored["last_error_code"] == "accounting_sku_ceiling" and stored["status"] == "error"
        assert stored["lease_until"] is None

    def test_a_scheduled_run_past_the_ceiling_records_it_without_raising(self, free_and_nearly_full, vendor):
        cid = insert(free_and_nearly_full)
        stats = service.run(dict(row(cid)))
        assert stats["error"] == "accounting_sku_ceiling"
        assert row(cid)["last_error_params"] == {"current": 98, "max": 100}


class TestSettingsAndRemoval:
    def test_enabling_needs_a_first_import(self, client, analyst_headers, registered_user, configured):
        cid = insert(registered_user["tenant"]["id"])
        resp = client.patch(url(cid), json={"enabled": True}, headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "accounting_first_import_required"
        assert row(cid)["enabled"] is False

    def test_analyst_changes_the_interval(self, client, analyst_headers, registered_user, configured):
        cid = insert(registered_user["tenant"]["id"])
        assert client.patch(url(cid), json={"interval_minutes": 720}, headers=analyst_headers).status_code == 200
        assert row(cid)["interval_minutes"] == 720

    def test_only_enabled_unblocked_due_connections_are_claimed(self, registered_user, configured):
        tid = registered_user["tenant"]["id"]
        on = insert(tid, ref="1")
        off = insert(tid, ref="2")
        blocked = insert(tid, ref="3")
        execute("UPDATE accounting_connections SET enabled = TRUE WHERE id IN (%s, %s)", (on, blocked))
        execute("UPDATE accounting_connections SET status = 'blocked' WHERE id = %s", (blocked,))
        claimed = {r["id"] for r in service.claim_due(50)}
        assert on in claimed and off not in claimed and blocked not in claimed
        assert row(on)["lease_until"] is not None

    def test_removing_forgets_credentials_and_keeps_the_imported_data(
            self, client, analyst_headers, registered_user, vendor):
        tid = registered_user["tenant"]["id"]
        cid = insert(tid, previewed=True)
        client.post(url(cid, "import"), headers=analyst_headers)
        profile_id = row(cid)["stock_profile_id"]
        resp = client.delete(url(cid), headers=analyst_headers)
        assert resp.status_code == 200 and row(cid) is None
        assert len(stock(tid)) == 3 and len(suppliers(tid)) == 3
        assert query_one("SELECT enabled FROM inventory_sync_profiles WHERE id=%s", (profile_id,))["enabled"] is False
