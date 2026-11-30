"""Contract tests for the online-store connectors (Shopify, MercadoLibre, Tiendanube).

No network, no live account: every request goes through an `httpx.MockTransport`
that answers with the documented example payloads saved in
`backend/tests/fixtures/commerce/` (each file names the documentation page it
follows and says what is the documentation's own and what we derived). These tests
prove the connectors' behaviour against the DOCUMENTED contract, not against a real
store: pagination, rate limits, token refresh, partial data. Nothing here claims
the vendor behaves as documented; the first real connection does that.
"""
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from backend.commerce import http as chttp
from backend.commerce import mercadolibre, shopify, tiendanube
from backend.errors import AppError

FIXTURES = Path(__file__).parent / "fixtures" / "commerce"


def fx(name: str):
    doc = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert doc["_source"].startswith("https://"), f"{name} must cite its documentation page"
    assert doc["_provenance"], f"{name} must say what in it is the documentation's own"
    return doc["body"]


def R(status=200, body=None, headers=None):
    """A response FACTORY: a Response can be read once, a factory serves many calls."""
    return lambda: httpx.Response(status, json=body, headers=headers or {})


class FakeVendor:
    """Scripted vendor: the first matching rule answers; its queue advances until
    the last response, which then repeats."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.rules: list[dict] = []

    def when(self, match, *responses):
        self.rules.append({"match": match, "queue": list(responses)})
        return self

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        for rule in self.rules:
            if rule["match"](request):
                if "fn" in rule:
                    return rule["fn"](request)
                q = rule["queue"]
                resp = q.pop(0) if len(q) > 1 else q[0]
                return resp()
        return httpx.Response(599, json={"unscripted": str(request.url)})

    def calls(self, match):
        return [r for r in self.requests if match(r)]


def body_of(request):
    return json.loads(request.content.decode() or "{}")


def gql(fragment):
    return lambda r: r.url.host.endswith("myshopify.com") and fragment in r.content.decode()


def path_is(path):
    return lambda r: r.url.path == path


def path_has(fragment):
    return lambda r: fragment in r.url.path


@pytest.fixture
def vendor(monkeypatch):
    fake = FakeVendor()
    sleeps: list[float] = []
    monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(fake))
    monkeypatch.setattr(chttp, "sleep", sleeps.append)
    fake.sleeps = sleeps
    return fake


SHOPIFY_CREDS = {"shop_domain": "demo-shop.myshopify.com", "access_token": "shpat_secret"}


def shop():
    return shopify.Shopify(SHOPIFY_CREDS)


# ── Shopify ──────────────────────────────────────────────────────────────────

class TestShopifyDomain:
    @pytest.mark.parametrize("given,expected", [
        ("demo-shop", "demo-shop.myshopify.com"),
        ("Demo-Shop.myshopify.com", "demo-shop.myshopify.com"),
        ("https://demo-shop.myshopify.com/admin/orders", "demo-shop.myshopify.com"),
        ("https://admin.shopify.com/store/demo-shop/orders", "demo-shop.myshopify.com"),
    ])
    def test_accepted_forms(self, given, expected):
        assert shopify.normalize_domain(given) == expected

    @pytest.mark.parametrize("bad", [
        "", "evil.com", "demo-shop.myshopify.com.evil.com", "demo shop", "169.254.169.254",
        "demo-shop.myshopify.com@evil.com", "http://localhost:8011",
    ])
    def test_a_domain_the_token_must_never_be_sent_to_is_refused(self, bad):
        with pytest.raises(AppError) as exc:
            shopify.normalize_domain(bad)
        assert exc.value.code == "commerce_shopify_domain_invalid"


class TestShopifySales:
    def _script(self, vendor):
        vendor.when(gql("query Orders"),
                    R(body=fx("shopify_orders_page1.json")), R(body=fx("shopify_orders_page2.json")))
        vendor.when(gql("query MoreLines"), R(body=fx("shopify_more_lines.json")))

    def test_cursor_pagination_and_line_continuation_read_every_line(self, vendor):
        self._script(vendor)
        rows, report = shop().read_sales("2024-01-01")
        got = [(r["date"], r["sku"], r["quantity"]) for r in rows]
        assert got == [("2024-01-01", "draft-151", 10), ("2024-01-03", "element-151", 2),
                       ("2024-01-03", "element-152", 4), ("2024-01-04", "draft-151", 3)]
        orders_calls = vendor.calls(gql("query Orders"))
        assert [body_of(c)["variables"]["after"] for c in orders_calls] == [None, "CURSOR-1"]
        assert body_of(orders_calls[0])["variables"]["q"] == "created_at:>=2024-01-01"
        more = vendor.calls(gql("query MoreLines"))
        assert body_of(more[0])["variables"]["after"] == "LINES-1"
        assert all(c.headers["X-Shopify-Access-Token"] == "shpat_secret" for c in vendor.requests)
        assert all(r["channel"] == "shopify" for r in rows)
        assert rows[0]["unit_price"] == 12.5

    def test_a_line_without_sku_is_reported_not_invented_and_cancelled_orders_are_left_out(self, vendor):
        self._script(vendor)
        rows, report = shop().read_sales("2024-01-01")
        assert report.skipped == {"missing_sku": 1, "cancelled_order": 1}
        assert report.samples["missing_sku"] == ["Custom engraving"]
        assert 99 not in [r["quantity"] for r in rows]          # the cancelled order's 99 units
        assert all(r["sku"] for r in rows)

    def test_the_row_cap_stops_the_read_and_says_so(self, vendor):
        self._script(vendor)
        rows, report = shop().read_sales("2024-01-01", limit=2)
        assert len(rows) == 2 and "truncated" in report.warnings

    def test_a_throttled_answer_waits_for_the_bucket_then_retries(self, vendor):
        vendor.when(gql("query Orders"), R(body=fx("shopify_throttled.json")),
                    R(body=fx("shopify_orders_page2.json")))
        rows, _ = shop().read_sales("2024-01-01")
        assert [r["sku"] for r in rows] == ["draft-151"]
        # (requestedQueryCost 101 - currentlyAvailable 12) / restoreRate 50 = 1.78 s
        assert vendor.sleeps and 1.7 <= vendor.sleeps[0] <= 1.9
        assert len(vendor.calls(gql("query Orders"))) == 2

    def test_a_bucket_that_cannot_pay_for_the_next_query_is_waited_for_in_advance(self, vendor):
        low = json.loads(json.dumps(fx("shopify_orders_page1.json")))
        low["extensions"]["cost"]["throttleStatus"]["currentlyAvailable"] = 21
        vendor.when(gql("query Orders"), R(body=low), R(body=fx("shopify_orders_page2.json")))
        vendor.when(gql("query MoreLines"), R(body=fx("shopify_more_lines.json")))
        shop().read_sales("2024-01-01")
        assert any(1.5 <= s <= 1.7 for s in vendor.sleeps)      # (101 - 21) / 50

    def test_http_429_honours_retry_after(self, vendor):
        vendor.when(gql("query Orders"), R(429, {"errors": "slow"}, {"Retry-After": "3"}),
                    R(body=fx("shopify_orders_page2.json")))
        rows, _ = shop().read_sales("2024-01-01")
        assert len(rows) == 1 and vendor.sleeps == [3.0]

    def test_http_429_that_never_clears_is_a_coded_failure(self, vendor):
        vendor.when(gql("query Orders"), R(429, {}, {"Retry-After": "1"}))
        with pytest.raises(AppError) as exc:
            shop().read_sales("2024-01-01")
        assert exc.value.code == "commerce_rate_limited"
        assert len(vendor.calls(gql("query Orders"))) == chttp.MAX_ATTEMPTS

    def test_a_rejected_token_is_auth_failed(self, vendor):
        vendor.when(gql("query Orders"), R(401, {"errors": "[API] Invalid API key or access token"}))
        with pytest.raises(AppError) as exc:
            shop().read_sales("2024-01-01")
        assert exc.value.code == "commerce_auth_failed"

    def test_an_unreachable_shop_is_coded(self, monkeypatch):
        def boom(request):
            raise httpx.ConnectError("no route")
        monkeypatch.setattr(chttp, "_transport", httpx.MockTransport(boom))
        with pytest.raises(AppError) as exc:
            shop().read_sales("2024-01-01")
        assert exc.value.code == "commerce_unreachable"


class TestShopifyStock:
    def test_available_is_summed_over_active_locations_and_gaps_are_reported(self, vendor):
        vendor.when(gql("query Stock"), R(body=fx("shopify_stock_page1.json")))
        rows, report = shop().read_stock()
        by_sku = {r["sku"]: r["current_stock"] for r in rows}
        assert by_sku == {"element-151": 10.0, "draft-151": 20.0}     # 7 + 3; the closed location's 500 is not stock
        assert report.skipped == {"missing_sku": 1, "untracked": 1}
        assert report.samples["missing_sku"] == ["Mystery variant"]


class TestShopifyProbe:
    def _ok(self, vendor):
        vendor.when(gql("myshopifyDomain"), R(body=fx("shopify_shop.json")))
        vendor.when(gql("accessScopes"), R(body=fx("shopify_scopes.json")))
        vendor.when(gql("query Orders"), R(body=fx("shopify_orders_page2.json")))
        vendor.when(gql("query Stock"), R(body=fx("shopify_stock_page1.json")))

    def test_every_stage_passes_on_a_good_shop(self, vendor):
        self._ok(vendor)
        out = shop().probe()
        assert out["ok"] and [s["status"] for s in out["steps"]] == ["ok"] * 4
        assert [s["id"] for s in out["steps"]] == ["domain", "auth", "scopes", "sample"]
        assert out["facts"]["shop_name"] == "Distribuidora Demo"
        assert out["facts"]["history_limited_to_60_days"] is True     # no read_all_orders

    def test_a_missing_scope_names_it_and_skips_the_rest(self, vendor):
        self._ok(vendor)
        vendor.rules = [r for r in vendor.rules if not r["match"] == r["match"]] or vendor.rules
        scopes = fx("shopify_scopes.json")
        scopes["data"]["currentAppInstallation"]["accessScopes"] = [{"handle": "read_orders"}]
        vendor.rules.insert(0, {"match": gql("accessScopes"), "queue": [R(body=scopes)]})
        out = shop().probe()
        assert not out["ok"] and out["failed_step"] == "scopes"
        failed = out["steps"][2]
        assert failed["code"] == "commerce_scope_missing"
        assert set(failed["params"]["missing"].split(", ")) == {"read_products", "read_inventory", "read_locations"}
        assert out["steps"][3]["status"] == "skipped"

    def test_a_bad_token_fails_at_auth_not_at_domain(self, vendor):
        vendor.when(gql("myshopifyDomain"), R(401, {"errors": "bad"}))
        out = shop().probe()
        assert out["failed_step"] == "auth" and out["steps"][0]["status"] == "ok"
        assert out["steps"][1]["code"] == "commerce_auth_failed"

    def test_an_unknown_shop_fails_at_domain(self, vendor):
        vendor.when(gql("myshopifyDomain"), R(404, {}))
        out = shop().probe()
        assert out["failed_step"] == "domain" and out["steps"][0]["code"] == "commerce_shop_not_found"


# ── MercadoLibre ─────────────────────────────────────────────────────────────

def ml(expires_in=3600, on_tokens=None):
    creds = {"access_token": "OLD-ACCESS", "refresh_token": "OLD-REFRESH", "user_id": "8812345",
             "expires_at": int(time.time()) + expires_in}
    return mercadolibre.MercadoLibre(creds, client_id="APP-1", client_secret="SECRET-1", on_tokens=on_tokens)


def recent_since(days=3):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc).date() - timedelta(days=days)).isoformat()


def orders_once(vendor):
    """The documented orders payload on the first chunk, nothing on later chunks."""
    vendor.when(path_is("/orders/search"), R(body=fx("ml_orders_search.json")),
                R(body={"results": [], "paging": {"total": 0, "offset": 0, "limit": 50}}))


class TestMercadoLibreSales:
    def test_order_lines_read_with_sku_fallback_and_cancelled_left_out(self, vendor):
        orders_once(vendor)
        rows, report = ml().read_sales(recent_since())
        got = {(r["sku"], r["quantity"], r["unit_price"], r["date"]) for r in rows}
        assert got == {("CAB-USB", 2, 1500.5, "2026-11-02"), ("CARG-01", 3, 2500, "2026-11-04")}
        assert report.skipped == {"missing_sku": 1, "cancelled_order": 1}
        assert report.samples["missing_sku"] == ["Funda sin SKU"]
        call = vendor.calls(path_is("/orders/search"))[0]
        q = parse_qs(urlparse(str(call.url)).query)
        assert q["seller"] == ["8812345"] and q["sort"] == ["date_asc"] and q["limit"] == ["50"]
        assert call.headers["Authorization"] == "Bearer OLD-ACCESS"

    def test_offset_pagination_walks_every_page_of_a_chunk(self, vendor):
        def pages(request):
            q = parse_qs(urlparse(str(request.url)).query)
            offset = int(q["offset"][0])
            seen = len([r for r in vendor.requests if r.url.path == "/orders/search"])
            n = min(50, 120 - offset) if seen <= 3 else 0
            results = [{"id": offset + i, "status": "paid", "date_created": "2026-11-02T10:00:00.000-03:00",
                        "order_items": [{"item": {"id": "X", "seller_sku": "S"}, "quantity": 1, "unit_price": 1}]}
                       for i in range(n)]
            total = 120 if seen <= 3 else 0
            return httpx.Response(200, json={"results": results, "paging": {"total": total, "offset": offset, "limit": 50}})
        vendor.when(path_is("/orders/search"), lambda: None)
        vendor.rules.clear()
        vendor.__class__ = type("PagedVendor", (FakeVendor,), {"__call__": lambda self, req: (self.requests.append(req), pages(req))[1]})
        rows, _ = ml().read_sales(recent_since())
        assert len(rows) == 120
        offsets = [int(parse_qs(urlparse(str(r.url)).query)["offset"][0]) for r in vendor.requests][:3]
        assert offsets == [0, 50, 100]

    def test_http_429_waits_retry_after_then_continues(self, vendor):
        vendor.when(path_is("/orders/search"), R(429, {"message": "too many"}, {"Retry-After": "7"}),
                    R(body=fx("ml_orders_search.json")))
        rows, _ = ml().read_sales(recent_since(0))
        assert rows and 7.0 in vendor.sleeps


class TestMercadoLibreTokens:
    def test_an_expired_token_is_refreshed_before_the_call_and_the_new_pair_is_handed_over(self, vendor):
        stored = []
        vendor.when(path_is("/oauth/token"), R(body=fx("ml_token.json")))
        orders_once(vendor)
        client = ml(expires_in=-10, on_tokens=stored.append)
        client.read_sales(recent_since(0))
        token_call = vendor.calls(path_is("/oauth/token"))[0]
        form = parse_qs(token_call.content.decode())
        assert form["grant_type"] == ["refresh_token"] and form["refresh_token"] == ["OLD-REFRESH"]
        assert form["client_id"] == ["APP-1"] and form["client_secret"] == ["SECRET-1"]
        assert stored and stored[0]["refresh_token"] == "TG-new-refresh"       # single-use: stored at once
        assert stored[0]["expires_at"] > time.time() + 21000                    # the documented 6 h
        orders = vendor.calls(path_is("/orders/search"))[0]
        assert orders.headers["Authorization"] == "Bearer APP_USR-123-new"
        assert len(vendor.calls(path_is("/oauth/token"))) == 1                  # one refresh serves the run

    def test_a_fresh_token_is_not_refreshed(self, vendor):
        orders_once(vendor)
        ml(expires_in=3600).read_sales(recent_since(0))
        assert not vendor.calls(path_is("/oauth/token"))

    def test_a_401_mid_run_refreshes_once_and_retries(self, vendor):
        vendor.when(path_is("/oauth/token"), R(body=fx("ml_token.json")))
        vendor.when(path_is("/orders/search"), R(401, {"message": "invalid_token"}),
                    R(body=fx("ml_orders_search.json")))
        rows, _ = ml().read_sales(recent_since(0))
        assert rows and len(vendor.calls(path_is("/oauth/token"))) == 1

    def test_a_refused_refresh_stops_with_a_reconnect_code(self, vendor):
        vendor.when(path_is("/oauth/token"), R(400, {"error": "invalid_grant"}))
        with pytest.raises(AppError) as exc:
            ml(expires_in=-10).read_sales(recent_since(0))
        assert exc.value.code == "commerce_token_refresh_failed"

    def test_the_code_exchange_and_the_authorise_url(self, vendor):
        vendor.when(path_is("/oauth/token"), R(body=fx("ml_token.json")))
        creds = mercadolibre.exchange_code("APP-1", "SECRET-1", "CODE-9", "https://app.example/api/v1/commerce/oauth/callback")
        form = parse_qs(vendor.requests[0].content.decode())
        assert form["grant_type"] == ["authorization_code"] and form["code"] == ["CODE-9"]
        assert creds["user_id"] == "8812345" and creds["refresh_token"] == "TG-new-refresh"
        url = mercadolibre.authorize_url("MX", "APP-1", "https://app.example/cb", "STATE-1")
        assert urlparse(url).hostname == "auth.mercadolibre.com.mx"
        assert parse_qs(urlparse(url).query)["state"] == ["STATE-1"]
        with pytest.raises(AppError):
            mercadolibre.authorize_url("ZZ", "APP-1", "https://app.example/cb", "S")


class TestMercadoLibreStock:
    def test_listings_and_variations_become_stock_by_sku(self, vendor):
        vendor.when(path_is("/users/8812345/items/search"), R(body=fx("ml_items_search.json")))
        vendor.when(path_is("/items"), R(body=fx("ml_items_multiget.json")))
        rows, report = ml().read_stock()
        by_sku = {r["sku"]: r["current_stock"] for r in rows}
        assert by_sku == {"CAB-USB": 40, "CARG-01": 12, "REM-S": 10, "REM-M": 20}
        assert report.skipped == {"missing_sku": 1, "listing_unreadable": 1}
        multiget = parse_qs(urlparse(str(vendor.calls(path_is("/items"))[0].url)).query)
        assert multiget["ids"] == ["MLA111,MLA333,MLA444,MLA999"]

    def test_the_same_sku_on_two_listings_is_not_doubled(self, vendor):
        two = [{"code": 200, "body": {"id": f"MLA{i}", "title": "Cable", "seller_custom_field": "CAB",
                                      "available_quantity": q, "variations": []}} for i, q in ((1, 40), (2, 25))]
        vendor.when(path_is("/users/8812345/items/search"),
                    R(body={"results": ["MLA1", "MLA2"], "paging": {"total": 2, "offset": 0, "limit": 100}}))
        vendor.when(path_is("/items"), R(body=two))
        rows, report = ml().read_stock()
        assert [(r["sku"], r["current_stock"]) for r in rows] == [("CAB", 40)]
        assert report.skipped == {"duplicate_sku": 1}

    def test_listings_beyond_the_offset_ceiling_are_walked_as_a_scan(self, vendor):
        vendor.when(lambda r: path_is("/users/8812345/items/search")(r) and "scroll_id" not in str(r.url)
                    and "search_type" not in str(r.url),
                    R(body={"results": ["A"], "paging": {"total": 5000, "offset": 0, "limit": 100}}))
        vendor.when(lambda r: path_is("/users/8812345/items/search")(r) and "scroll_id" not in str(r.url),
                    R(body={"results": ["A", "B"], "scroll_id": "SC-1", "paging": {"total": 5000}}))
        vendor.when(lambda r: path_is("/users/8812345/items/search")(r) and "scroll_id=SC-1" in str(r.url),
                    R(body={"results": ["C"], "scroll_id": "SC-2"}))
        vendor.when(lambda r: path_is("/users/8812345/items/search")(r) and "scroll_id=SC-2" in str(r.url),
                    R(body={"results": [], "scroll_id": "SC-2"}))
        vendor.when(path_is("/items"), R(body=[]))
        ml().read_stock()
        scrolls = [parse_qs(urlparse(str(r.url)).query).get("scroll_id") for r in
                   vendor.calls(path_is("/users/8812345/items/search"))]
        assert ["SC-1"] in scrolls and ["SC-2"] in scrolls


class TestMercadoLibreProbe:
    def test_stages(self, vendor):
        vendor.when(path_is("/sites"), R(body=[{"id": "MLA"}]))
        vendor.when(path_is("/users/me"), R(body=fx("ml_users_me.json")))
        vendor.when(path_is("/orders/search"), R(body=fx("ml_orders_search.json")))
        vendor.when(path_is("/users/8812345/items/search"), R(body=fx("ml_items_search.json")))
        out = ml().probe()
        assert out["ok"] and out["facts"]["shop_name"] == "DISTRIBUIDORA.DEMO" and out["facts"]["listings"] == 4

    def test_a_forbidden_orders_read_fails_at_scopes(self, vendor):
        vendor.when(path_is("/sites"), R(body=[]))
        vendor.when(path_is("/users/me"), R(body=fx("ml_users_me.json")))
        vendor.when(path_is("/orders/search"), R(403, {"message": "forbidden"}))
        out = ml().probe()
        assert out["failed_step"] == "scopes" and out["steps"][2]["code"] == "commerce_auth_failed"


# ── Tiendanube ───────────────────────────────────────────────────────────────

TN_CREDS = {"access_token": "tn-token-abc", "store_id": "1234567", "scope": "read_orders,read_products"}
NEXT = '<https://api.tiendanube.com/2025-03/1234567/orders?page=2&per_page=200>; rel="next", ' \
       '<https://api.tiendanube.com/2025-03/1234567/orders?page=2&per_page=200>; rel="last"'


def tn():
    return tiendanube.Tiendanube(TN_CREDS)


def page_of(r):
    return parse_qs(urlparse(str(r.url)).query).get("page", ["1"])[0]


def is_orders(r):
    return r.url.path.endswith("/orders")


class TestTiendanubeSales:
    def test_link_header_pagination_and_the_documented_headers(self, vendor):
        vendor.when(lambda r: is_orders(r) and page_of(r) == "1",
                    R(body=fx("tn_orders_page1.json"), headers={"Link": NEXT}))
        vendor.when(lambda r: is_orders(r) and page_of(r) == "2", R(body=fx("tn_orders_page2.json")))
        rows, report = tn().read_sales("2022-11-01")
        assert [(r["date"], r["sku"], r["quantity"], r["unit_price"]) for r in rows] == [
            ("2022-11-15", "12389012348124801234890", 1, 6000.0), ("2022-11-17", "12389012348124801234890", 3, 6000.0)]
        first = vendor.requests[0]
        assert first.headers["Authorization"] == "Bearer tn-token-abc"
        assert first.headers["User-Agent"].startswith("StockAI (")
        assert first.url.path == "/2025-03/1234567/orders"
        q = parse_qs(urlparse(str(first.url)).query)
        assert q["created_at_min"] == ["2022-11-01T00:00:00+00:00"] and q["per_page"] == ["200"]

    def test_cancelled_orders_and_skuless_lines_are_reported(self, vendor):
        vendor.when(is_orders, R(body=fx("tn_orders_page1.json")))
        rows, report = tn().read_sales("2022-11-01")
        assert report.skipped == {"missing_sku": 1, "cancelled_order": 1}
        assert report.samples["missing_sku"] == ["Gorra sin SKU"]
        assert 40 not in [r["quantity"] for r in rows]

    def test_a_next_link_to_another_host_is_never_followed_with_the_token(self, vendor):
        evil = '<https://evil.example/steal?page=2>; rel="next"'
        vendor.when(is_orders, R(body=fx("tn_orders_page1.json"), headers={"Link": evil}))
        tn().read_sales("2022-11-01")
        assert {r.url.host for r in vendor.requests} == {"api.tiendanube.com"}

    def test_a_404_past_the_last_page_ends_the_list(self, vendor):
        vendor.when(lambda r: is_orders(r) and page_of(r) == "1",
                    R(body=fx("tn_orders_page1.json"), headers={"Link": NEXT}))
        vendor.when(lambda r: is_orders(r) and page_of(r) == "2", R(404, {"description": "Last page is 1"}))
        rows, _ = tn().read_sales("2022-11-01")
        assert len(rows) == 1

    def test_429_waits_and_retries(self, vendor):
        vendor.when(is_orders, R(429, {}, {"x-rate-limit-reset": "5", "Retry-After": "5"}),
                    R(body=fx("tn_orders_page2.json")))
        rows, _ = tn().read_sales("2022-11-01")
        assert len(rows) == 1 and vendor.sleeps == [5.0]

    def test_a_missing_scope_is_named(self, vendor):
        vendor.when(is_orders, R(403, {}))
        with pytest.raises(AppError) as exc:
            tn().read_sales("2022-11-01")
        assert exc.value.code == "commerce_scope_missing"


class TestTiendanubeStockAndProbe:
    def test_variant_stock_with_missing_sku_and_unlimited_reported(self, vendor):
        vendor.when(path_has("/products"), R(body=fx("tn_products.json")))
        rows, report = tn().read_stock()
        assert {r["sku"]: r["current_stock"] for r in rows} == {"BSG1234A": 5, "MOCH-1": 11}
        assert report.skipped == {"missing_sku": 1, "unlimited_stock": 1}
        assert report.samples["missing_sku"] == ["Bolso"]

    def test_probe_passes_and_names_the_store(self, vendor):
        vendor.when(lambda r: r.url.path.endswith("/store"), R(body=fx("tn_store.json")))
        vendor.when(is_orders, R(body=fx("tn_orders_page2.json")))
        vendor.when(path_has("/products"), R(body=fx("tn_products.json")))
        out = tn().probe()
        assert out["ok"] and out["facts"]["shop_name"] == "Tienda Demo"

    def test_probe_names_scopes_the_token_lacks(self, vendor):
        vendor.when(lambda r: r.url.path.endswith("/store"), R(body=fx("tn_store.json")))
        client = tiendanube.Tiendanube({**TN_CREDS, "scope": "read_orders"})
        out = client.probe()
        assert out["failed_step"] == "scopes" and out["steps"][2]["params"]["missing"] == "read_products"

    def test_the_code_exchange(self, vendor):
        vendor.when(lambda r: r.url.path == "/apps/authorize/token", R(body=fx("tn_token.json")))
        creds = tiendanube.exchange_code("42", "SECRET", "CODE")
        sent = body_of(vendor.requests[0])
        assert sent == {"client_id": "42", "client_secret": "SECRET", "grant_type": "authorization_code", "code": "CODE"}
        assert creds == {"access_token": "tn-token-abc", "store_id": "1234567", "scope": "read_orders,read_products"}
        assert urlparse(tiendanube.authorize_url("42", "ST")).path == "/apps/42/authorize"


# ── A store answering garbage must end the read, never spin or crash it ─────

def _runaway(vendor, matcher, page):
    """Answers every matching request with `page`; a read that never ends fails
    the test instead of hanging it."""
    def serve(request):
        if len(vendor.requests) > 60:
            raise AssertionError("the connector kept paging a store that never advances")
        return httpx.Response(200, json=page)
    vendor.rules.insert(0, {"match": matcher, "fn": serve})


class TestGarbageFromTheStore:
    def test_shopify_orders_that_never_advance_fail_the_read(self, vendor):
        stuck = {"data": {"orders": {"pageInfo": {"hasNextPage": True, "endCursor": "same"}, "nodes": []}}}
        _runaway(vendor, gql("query Orders"), stuck)
        with pytest.raises(AppError) as exc:
            shop().read_sales("2024-01-01")
        assert exc.value.code == "commerce_bad_response"

    def test_shopify_line_pages_that_never_end_fail_the_read(self, vendor):
        order = {"id": "gid://shopify/Order/1", "name": "#1", "createdAt": "2024-05-01T10:00:00Z",
                 "cancelledAt": None,
                 "lineItems": {"pageInfo": {"hasNextPage": True, "endCursor": "l1"}, "nodes": []}}
        vendor.when(gql("query Orders"), R(body={"data": {"orders": {
            "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [order]}}}))
        _runaway(vendor, gql("query MoreLines"), {"data": {"node": {"lineItems": {
            "pageInfo": {"hasNextPage": True, "endCursor": "l1"}, "nodes": []}}}})
        with pytest.raises(AppError) as exc:
            shop().read_sales("2024-01-01")
        assert exc.value.code == "commerce_bad_response"

    def test_shopify_stock_that_never_advances_fails_the_read(self, vendor):
        stuck = {"data": {"inventoryItems": {"pageInfo": {"hasNextPage": True, "endCursor": "same"},
                                             "nodes": []}}}
        _runaway(vendor, gql("query Stock"), stuck)
        with pytest.raises(AppError) as exc:
            shop().read_stock()
        assert exc.value.code == "commerce_bad_response"

    def test_a_json_list_where_an_object_is_expected_is_a_coded_error(self, vendor):
        vendor.when(gql("query Orders"), R(body=[1, 2, 3]))
        with pytest.raises(AppError) as exc:
            shop().read_sales("2024-01-01")
        assert exc.value.code == "commerce_bad_response"

    def test_tiendanube_never_follows_a_plain_http_next_link(self, vendor):
        plain = '<http://api.tiendanube.com/2025-03/1234567/orders?page=2>; rel="next"'
        vendor.when(is_orders, R(body=fx("tn_orders_page1.json"), headers={"Link": plain}))
        tn().read_sales("2022-11-01")
        assert [r for r in vendor.requests if r.url.scheme != "https"] == []
        assert len(vendor.requests) == 1

    def test_tiendanube_says_when_a_next_link_was_left_unfollowed(self, vendor):
        foreign = '<https://evil.example/2025-03/1234567/orders?page=2>; rel="next"'
        vendor.when(is_orders, R(body=fx("tn_orders_page1.json"), headers={"Link": foreign}))
        _, report = tn().read_sales("2022-11-01")
        assert "pagination_unfollowed" in report.warnings

    def test_tiendanube_orders_that_are_not_objects_are_skipped_not_fatal(self, vendor):
        vendor.when(is_orders, R(body=[None, "x", 7]))
        rows, report = tn().read_sales("2022-11-01")
        assert rows == [] and report.skipped.get("bad_record") == 3
