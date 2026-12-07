"""Contract tests for the accounting connectors (QuickBooks Online, Xero).

No network, no live company: every request goes through an `httpx.MockTransport`
answering with the documented example payloads in
`backend/tests/fixtures/accounting/` (each names its documentation and says what
is the documentation's own and what we derived). They prove the connectors read
the DOCUMENTED contract: paging, token refresh, faults, partial data. Nothing here
claims the vendor behaves as documented; the first real connection does that.
"""
import base64
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from backend.accounting import quickbooks, xero
from backend.commerce import http as chttp
from backend.errors import AppError
from backend.tests.test_commerce_connectors import FakeVendor, R

FIXTURES = Path(__file__).parent / "fixtures" / "accounting"


def fx(name: str):
    doc = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert doc["_source"].startswith("https://"), f"{name} must cite its documentation"
    assert doc["_provenance"], f"{name} must say what in it is the documentation's own"
    return doc["body"]


@pytest.fixture
def vendor(monkeypatch):
    fake = FakeVendor()
    monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(fake))
    monkeypatch.setattr(chttp, "sleep", lambda s: None)
    return fake


def qbo_query(fragment):
    return lambda r: r.url.path.endswith("/query") and fragment in r.url.params.get("query", "")


def fresh(**extra):
    return {"access_token": "AT", "refresh_token": "RT", "expires_at": int(time.time()) + 3000, **extra}


def qbo(creds=None, **kw):
    return quickbooks.QuickBooks(creds or fresh(realm_id="9130"), client_id="CID", client_secret="SEC", **kw)


def xer(creds=None, **kw):
    return xero.Xero(creds or fresh(tenant_id="fe79f7dd-b6d4-4a92-ba7b-538af6289c58"),
                     client_id="CID", client_secret="SEC", **kw)


# ── QuickBooks Online ────────────────────────────────────────────────────────

class TestQuickBooksAuthorise:
    def test_authorize_url_asks_only_for_the_accounting_scope(self):
        url = quickbooks.authorize_url("CID", "https://app.example/cb", "STATE")
        parts = urlparse(url)
        q = parse_qs(parts.query)
        assert parts.hostname == "appcenter.intuit.com" and parts.path == "/connect/oauth2"
        assert q == {"client_id": ["CID"], "response_type": ["code"], "redirect_uri": ["https://app.example/cb"],
                     "scope": ["com.intuit.quickbooks.accounting"], "state": ["STATE"]}

    def test_code_exchange_uses_basic_auth_and_keeps_the_realm(self, vendor):
        vendor.when(lambda r: r.url.host == "oauth.platform.intuit.com", R(body=fx("qbo_token.json")))
        creds = quickbooks.exchange_code("CID", "SEC", "CODE", "https://app.example/cb", "9130")
        sent = vendor.requests[0]
        assert sent.url.path == "/oauth2/v1/tokens/bearer" and sent.method == "POST"
        assert sent.headers["Authorization"] == "Basic " + base64.b64encode(b"CID:SEC").decode()
        assert parse_qs(sent.content.decode()) == {"grant_type": ["authorization_code"], "code": ["CODE"],
                                                   "redirect_uri": ["https://app.example/cb"]}
        assert creds["access_token"] == "eyJ-qbo-access-new" and creds["refresh_token"] == "AB11-qbo-refresh-new"
        assert creds["realm_id"] == "9130" and creds["expires_at"] > time.time() + 3000

    def test_a_refused_code_is_coded(self, vendor):
        vendor.when(lambda r: True, R(400, {"error": "invalid_grant"}))
        with pytest.raises(AppError) as exc:
            quickbooks.exchange_code("CID", "SEC", "CODE", "https://app.example/cb", "9130")
        assert exc.value.code == "accounting_oauth_code_rejected"

    def test_a_callback_without_realm_is_refused_before_any_request(self, vendor):
        with pytest.raises(AppError) as exc:
            quickbooks.exchange_code("CID", "SEC", "CODE", "https://app.example/cb", "")
        assert exc.value.code == "accounting_oauth_state_invalid" and vendor.requests == []


class TestQuickBooksItems:
    def _script(self, vendor, monkeypatch):
        monkeypatch.setattr(quickbooks, "PAGE", 3)
        vendor.when(qbo_query("STARTPOSITION 1 "), R(body=fx("qbo_items_page1.json")))
        vendor.when(qbo_query("STARTPOSITION 4 "), R(body=fx("qbo_items_page2.json")))
        vendor.when(qbo_query("STARTPOSITION 7 "), R(body=fx("qbo_items_empty.json")))

    def test_pages_are_walked_and_every_documented_field_is_read(self, vendor, monkeypatch):
        self._script(vendor, monkeypatch)
        rows, report = qbo().read_items()
        by = {r["sku"]: r for r in rows}
        assert set(by) == {"GS-100", "PMP-1", "Rock Fountain", "SH-1"}
        assert by["GS-100"] == {"sku": "GS-100", "display_name": "Garden Supplies", "current_stock": 10.0,
                                "unit_cost": 4.5, "supplier_ref": "56", "supplier_name": "Bob's Burger Joint"}
        # No Sku: the item's Name is its identity in QuickBooks, and the report says so.
        assert by["Rock Fountain"]["current_stock"] == 2.0 and report.skipped.get("sku_from_name") == 1
        # A purchase cost of 0 is "not set", never written as a free product.
        assert "unit_cost" not in by["SH-1"] and report.skipped.get("no_cost") == 1
        # QuickBooks allows negative stock; it is reported, not loaded as zero.
        assert "SP-3" not in by and report.samples["negative_quantity"] == ["SP-3"]
        queries = [r.url.params["query"] for r in vendor.requests]
        assert all("from Item where Type = 'Inventory'" in q for q in queries)
        assert queries[0].endswith("STARTPOSITION 1 MAXRESULTS 3")
        assert all(r.url.path == "/v3/company/9130/query" for r in vendor.requests)
        assert all(r.url.params["minorversion"] == quickbooks.MINOR_VERSION for r in vendor.requests)
        assert all(r.url.host == "quickbooks.api.intuit.com" for r in vendor.requests)
        assert all(r.headers["Authorization"] == "Bearer AT" and r.method == "GET" for r in vendor.requests)

    def test_a_short_page_ends_the_walk(self, vendor, monkeypatch):
        self._script(vendor, monkeypatch)
        qbo().read_items()
        assert not vendor.calls(qbo_query("STARTPOSITION 7 "))
        assert len(vendor.requests) == 2

    def test_the_sandbox_host_is_used_only_when_asked(self, vendor, monkeypatch):
        self._script(vendor, monkeypatch)
        qbo(sandbox=True).read_items()
        assert {r.url.host for r in vendor.requests} == {"sandbox-quickbooks.api.intuit.com"}

    def test_a_page_that_repeats_itself_ends_with_a_coded_error(self, vendor, monkeypatch):
        monkeypatch.setattr(quickbooks, "PAGE", 3)
        vendor.when(qbo_query("from Item"), R(body=fx("qbo_items_page1.json")))
        with pytest.raises(AppError) as exc:
            qbo().read_items()
        assert exc.value.code == "accounting_bad_response"
        assert len(vendor.requests) == 2

    def test_a_query_fault_is_coded_with_its_vendor_code(self, vendor):
        vendor.when(lambda r: True, R(400, fx("qbo_fault_query.json")))
        with pytest.raises(AppError) as exc:
            qbo().read_items()
        assert exc.value.code == "accounting_bad_response" and exc.value.params["vendor_code"] == "4000"

    def test_a_wrong_json_shape_is_coded(self, vendor):
        vendor.when(lambda r: True, R(body={"QueryResponse": {"Item": {"not": "a list"}}}))
        with pytest.raises(AppError) as exc:
            qbo().read_items()
        assert exc.value.code == "accounting_bad_response"

    def test_limit_caps_the_preview_read(self, vendor, monkeypatch):
        self._script(vendor, monkeypatch)
        rows, report = qbo().read_items(limit=1)
        assert len(rows) == 1 and "truncated" in report.warnings


class TestQuickBooksTokens:
    def test_an_expired_token_is_refreshed_before_the_call_and_the_pair_rotates(self, vendor):
        vendor.when(lambda r: r.url.host == "oauth.platform.intuit.com", R(body=fx("qbo_token.json")))
        vendor.when(qbo_query("from Vendor"), R(body=fx("qbo_vendors.json")))
        client = qbo({"access_token": "OLD", "refresh_token": "R1", "expires_at": 1, "realm_id": "9130"})
        client.read_vendors()
        token_call = vendor.requests[0]
        assert parse_qs(token_call.content.decode()) == {"grant_type": ["refresh_token"], "refresh_token": ["R1"]}
        assert vendor.requests[1].headers["Authorization"] == "Bearer eyJ-qbo-access-new"
        assert client.creds["refresh_token"] == "AB11-qbo-refresh-new" and client.creds["realm_id"] == "9130"

    def test_a_401_refreshes_once_then_stops(self, vendor):
        vendor.when(lambda r: r.url.host == "oauth.platform.intuit.com", R(body=fx("qbo_token.json")))
        vendor.when(qbo_query("from Vendor"), R(401, fx("qbo_fault_401.json")))
        with pytest.raises(AppError) as exc:
            qbo().read_vendors()
        assert exc.value.code == "accounting_auth_failed"
        assert len(vendor.calls(lambda r: r.url.host == "oauth.platform.intuit.com")) == 1

    def test_a_revoked_refresh_token_is_coded(self, vendor):
        vendor.when(lambda r: r.url.host == "oauth.platform.intuit.com", R(400, {"error": "invalid_grant"}))
        with pytest.raises(AppError) as exc:
            qbo({"access_token": "OLD", "refresh_token": "R1", "expires_at": 1, "realm_id": "9130"}).read_vendors()
        assert exc.value.code == "accounting_token_refresh_failed"

    def test_the_guard_decides_which_pair_is_used(self, vendor):
        vendor.when(qbo_query("from Vendor"), R(body=fx("qbo_vendors.json")))
        adopted = {"access_token": "NEW", "refresh_token": "R2", "expires_at": int(time.time()) + 3000,
                   "realm_id": "9130"}
        client = qbo({"access_token": "OLD", "refresh_token": "R1", "expires_at": 1, "realm_id": "9130"},
                     guard=lambda current, spend: adopted)
        client.read_vendors()
        assert vendor.requests[0].headers["Authorization"] == "Bearer NEW"


class TestQuickBooksVendorsAndProbe:
    def test_vendors_by_display_name_then_company_name(self, vendor):
        vendor.when(qbo_query("from Vendor"), R(body=fx("qbo_vendors.json")))
        rows, _ = qbo().read_vendors()
        assert rows == [
            {"ref": "30", "name": "Books by Bessie", "email": "Books@Intuit.com", "phone": "(650) 555-7745"},
            {"ref": "56", "name": "Bob's Burger Joint", "email": None, "phone": None},
            {"ref": "57", "name": "Hall Properties", "email": None, "phone": None},
        ]

    def test_probe_names_the_company_and_counts(self, vendor):
        vendor.when(lambda r: r.url.path == "/v3/company/9130/companyinfo/9130", R(body=fx("qbo_companyinfo.json")))
        vendor.when(qbo_query("count(*)"), R(body=fx("qbo_count.json")))
        out = qbo().probe()
        assert out["ok"] is True and [s["id"] for s in out["steps"]] == ["auth", "items", "vendors"]
        assert out["facts"] == {"company_name": "Sandbox Company_US_1", "items": 5, "vendors": 5}

    def test_probe_says_which_stage_failed(self, vendor):
        vendor.when(lambda r: r.url.host == "oauth.platform.intuit.com", R(body=fx("qbo_token.json")))
        vendor.when(lambda r: True, R(401, fx("qbo_fault_401.json")))
        out = qbo().probe()
        assert out["ok"] is False and out["failed_step"] == "auth"
        assert out["steps"][0]["code"] == "accounting_auth_failed"
        assert [s["status"] for s in out["steps"][1:]] == ["skipped", "skipped"]


# ── Xero ─────────────────────────────────────────────────────────────────────

class TestXeroAuthorise:
    def test_authorize_url_asks_for_read_only_scopes(self):
        url = xero.authorize_url("CID", "https://app.example/cb", "STATE")
        parts = urlparse(url)
        q = parse_qs(parts.query)
        assert parts.hostname == "login.xero.com" and parts.path == "/identity/connect/authorize"
        assert q["scope"] == ["offline_access accounting.settings.read accounting.contacts.read"]
        assert q["response_type"] == ["code"] and q["client_id"] == ["CID"] and q["state"] == ["STATE"]
        assert all(not s.endswith(("settings", "contacts")) for s in q["scope"][0].split())

    def test_code_exchange_then_connections_lists_the_organisations(self, vendor):
        vendor.when(lambda r: r.url.host == "identity.xero.com", R(body=fx("xero_token.json")))
        vendor.when(lambda r: r.url.path == "/connections", R(body=fx("xero_connections_two.json")))
        creds = xero.exchange_code("CID", "SEC", "CODE", "https://app.example/cb")
        orgs = xero.organisations(creds)
        assert vendor.requests[0].headers["Authorization"] == "Basic " + base64.b64encode(b"CID:SEC").decode()
        assert creds["refresh_token"] == "xero-refresh-new"
        assert vendor.requests[1].headers["Authorization"] == "Bearer xero-access-new"
        # A PRACTICE tenant is not an organisation with items.
        assert orgs == [{"id": "fe79f7dd-b6d4-4a92-ba7b-538af6289c58", "name": "Demo Company (NZ)"},
                        {"id": "22222222-b6d4-4a92-ba7b-538af6289c58", "name": "Second Org Ltd"}]


class TestXeroItems:
    def test_the_documented_example_reads_its_one_tracked_item(self, vendor):
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Items", R(body=fx("xero_items.json")))
        rows, report = xer().read_items()
        assert rows == [{"sku": "fg78Ac", "display_name": "Fender Stratocaster", "current_stock": 0.0,
                         "unit_cost": 1500.0}]
        assert report.skipped["untracked"] == 2
        sent = vendor.requests[0]
        assert sent.headers["xero-tenant-id"] == "fe79f7dd-b6d4-4a92-ba7b-538af6289c58"
        assert sent.headers["Accept"] == "application/json" and sent.url.host == "api.xero.com"

    def test_quantities_costs_negatives_and_duplicates(self, vendor):
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Items", R(body=fx("xero_items_stocked.json")))
        rows, report = xer().read_items()
        by = {r["sku"]: r for r in rows}
        assert by["fg78Ac"]["current_stock"] == 12.0 and by["STR-09"]["unit_cost"] == 3.25
        assert "unit_cost" not in by["PICK-1"] and report.skipped["no_cost"] == 1
        assert "AMP-01" not in by and report.samples["negative_quantity"] == ["AMP-01"]
        # The same code twice (case aside) is one product: the first is kept, the second reported.
        assert "str-09" not in by and report.samples["duplicate_sku"] == ["str-09"]

    def test_a_list_where_an_object_belongs_is_coded(self, vendor):
        vendor.when(lambda r: True, R(body=[]))
        with pytest.raises(AppError) as exc:
            xer().read_items()
        assert exc.value.code == "accounting_bad_response"

    def test_rate_limit_waits_retry_after_then_gives_up_coded(self, vendor, monkeypatch):
        waits = []
        monkeypatch.setattr(chttp, "sleep", waits.append)
        vendor.when(lambda r: True, R(429, {"Title": "Rate limit"}, {"Retry-After": "7"}))
        with pytest.raises(AppError) as exc:
            xer().read_items()
        assert exc.value.code == "accounting_rate_limited" and waits[:1] == [7.0]

    def test_a_disconnected_organisation_is_an_auth_failure(self, vendor):
        vendor.when(lambda r: True, R(403, {"Type": None, "Title": "Forbidden", "Status": 403,
                                            "Detail": "AuthenticationUnsuccessful"}))
        with pytest.raises(AppError) as exc:
            xer().read_items()
        assert exc.value.code == "accounting_auth_failed"


class TestXeroContacts:
    def test_suppliers_only_across_pages(self, vendor):
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Contacts" and r.url.params.get("page") == "1",
                    R(body=fx("xero_contacts_page1.json")))
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Contacts" and r.url.params.get("page") == "2",
                    R(body=fx("xero_contacts_page2.json")))
        rows, _ = xer().read_vendors()
        assert [r["name"] for r in rows] == ["Andina Supplies", "Pacific Imports"]
        assert rows[0]["email"] == "ventas@andina.example" and rows[0]["phone"] == "(626) 847-1294"
        assert len(vendor.requests) == 2

    def test_the_documented_example(self, vendor):
        vendor.when(lambda r: True, R(body=fx("xero_contacts.json")))
        rows, _ = xer().read_vendors()
        assert rows == [{"ref": "5cc8cf28-567e-4d43-b287-687cfcaec47c", "name": "Katherine Warren",
                         "email": "kat.warren@clampett.com", "phone": "(626) 847-1294"}]

    def test_a_page_that_repeats_itself_ends_with_a_coded_error(self, vendor):
        vendor.when(lambda r: True, R(body=fx("xero_contacts_page1.json")))
        with pytest.raises(AppError) as exc:
            xer().read_vendors()
        assert exc.value.code == "accounting_bad_response"

    def test_an_expired_token_is_refreshed_with_basic_auth(self, vendor):
        vendor.when(lambda r: r.url.host == "identity.xero.com", R(body=fx("xero_token.json")))
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Contacts", R(body=fx("xero_contacts.json")))
        client = xer({"access_token": "OLD", "refresh_token": "R1", "expires_at": 1,
                      "tenant_id": "fe79f7dd-b6d4-4a92-ba7b-538af6289c58"})
        client.read_vendors()
        assert parse_qs(vendor.requests[0].content.decode()) == {"grant_type": ["refresh_token"],
                                                                 "refresh_token": ["R1"]}
        assert client.creds["refresh_token"] == "xero-refresh-new"
        assert client.creds["tenant_id"] == "fe79f7dd-b6d4-4a92-ba7b-538af6289c58"


class TestXeroProbe:
    def test_probe_checks_the_organisation_is_still_connected(self, vendor):
        vendor.when(lambda r: r.url.path == "/connections", R(body=fx("xero_connections.json")))
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Organisation", R(body=fx("xero_organisation.json")))
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Items", R(body=fx("xero_items.json")))
        vendor.when(lambda r: r.url.path == "/api.xro/2.0/Contacts", R(body=fx("xero_contacts.json")))
        out = xer().probe()
        assert out["ok"] is True and [s["id"] for s in out["steps"]] == ["auth", "items", "vendors"]
        assert out["facts"] == {"company_name": "Dev Evangelist - Sid Test 3 (NZ-2016-02)", "items": 3,
                                "vendors": 1}

    def test_a_removed_organisation_fails_at_auth_in_words(self, vendor):
        vendor.when(lambda r: r.url.path == "/connections", R(body=[]))
        out = xer().probe()
        assert out["ok"] is False and out["steps"][0]["code"] == "accounting_organisation_disconnected"
