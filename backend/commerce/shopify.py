"""Shopify, over the Admin GraphQL API (beta, read-only).

The merchant creates a custom app in THEIR admin, grants read scopes and pastes
the shop domain and the Admin API access token: no StockAI-side app exists.
Contract: https://shopify.dev/docs/api/admin-graphql (orders, inventoryItems);
cost-based limits: https://shopify.dev/docs/apps/build/apis/graphql-admin/rate-limits.

Scopes the token needs: read_orders, read_products, read_inventory,
read_locations. Without `read_all_orders` Shopify only returns the last 60 days
of orders; the probe says so rather than letting the history look short.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from backend.commerce import http
from backend.commerce.base import (MAX_ORDER_ROWS, MAX_STOCK_ROWS, Connector, Report, clean_sku,
                                   run_probe, to_number)
from backend.errors import AppError

API_VERSION = "2025-10"
REQUIRED_SCOPES = ("read_orders", "read_products", "read_inventory", "read_locations")
ORDERS_PAGE = 25
LINES_PAGE = 20
STOCK_PAGE = 25
LEVELS_PAGE = 10
MAX_THROTTLE_RETRIES = 6
MAX_PACE_WAIT_S = 30.0

_HANDLE = r"[a-z0-9][a-z0-9-]{0,60}"
_DOMAIN = re.compile(rf"^{_HANDLE}\.myshopify\.com$")
_ADMIN_URL = re.compile(rf"^admin\.shopify\.com/store/({_HANDLE})(?:/.*)?$")


def normalize_domain(text: Any) -> str:
    """`my-shop`, `my-shop.myshopify.com`, a pasted https URL or the new
    admin.shopify.com/store/my-shop address, as `my-shop.myshopify.com`.
    Anything else is refused: the domain is where the token is sent."""
    raw = str(text or "").strip().lower()
    raw = re.sub(r"^https?://", "", raw).split("?")[0].split("#")[0].rstrip("/")
    m = _ADMIN_URL.match(raw)
    if m:
        raw = f"{m.group(1)}.myshopify.com"
    raw = raw.split("/")[0]
    if raw and "." not in raw:
        raw = f"{raw}.myshopify.com"
    if not _DOMAIN.match(raw):
        raise AppError("commerce_shopify_domain_invalid",
                       "Enter the shop's myshopify.com address, for example my-shop.myshopify.com.",
                       status_code=422)
    return raw


def _stuck(sent: Optional[str], page_info: dict) -> bool:
    """True when a page claims there is more but its cursor did not move: asking
    again would return the same page for ever."""
    return bool(page_info.get("hasNextPage")) and page_info.get("endCursor") == sent


def _stuck_error() -> AppError:
    return AppError("commerce_bad_response", "Shopify kept answering the same page.", status_code=502)


ORDERS_QUERY = """
query Orders($first: Int!, $after: String, $q: String!, $lines: Int!) {
  orders(first: $first, after: $after, query: $q, sortKey: CREATED_AT) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id name createdAt cancelledAt
      lineItems(first: $lines) {
        pageInfo { hasNextPage endCursor }
        nodes { id name quantity sku originalUnitPriceSet { shopMoney { amount } } }
      }
    }
  }
}"""

MORE_LINES_QUERY = """
query MoreLines($id: ID!, $after: String, $lines: Int!) {
  node(id: $id) {
    ... on Order {
      lineItems(first: $lines, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { id name quantity sku originalUnitPriceSet { shopMoney { amount } } }
      }
    }
  }
}"""

STOCK_QUERY = """
query Stock($first: Int!, $after: String, $levels: Int!) {
  inventoryItems(first: $first, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id sku tracked
      variant { displayName }
      inventoryLevels(first: $levels) {
        pageInfo { hasNextPage }
        nodes {
          location { id name isActive }
          quantities(names: ["available"]) { name quantity }
        }
      }
    }
  }
}"""

SHOP_QUERY = "{ shop { name myshopifyDomain currencyCode } }"
SCOPES_QUERY = "{ currentAppInstallation { accessScopes { handle } } }"


class Shopify(Connector):
    vendor = "shopify"

    def __init__(self, creds: dict):
        self.domain = normalize_domain(creds.get("shop_domain"))
        self.token = str(creds.get("access_token") or "").strip()
        if not self.token:
            raise AppError("commerce_auth_failed", "The access token is missing.", status_code=401)
        self._last_cost = 0.0

    # ── transport ────────────────────────────────────────────────────────────
    @property
    def _url(self) -> str:
        return f"https://{self.domain}/admin/api/{API_VERSION}/graphql.json"

    def _headers(self) -> dict:
        return {"X-Shopify-Access-Token": self.token, "Content-Type": "application/json",
                "Accept": "application/json"}

    def _pace(self, cost: Optional[dict]) -> None:
        """Wait until the bucket can pay for a query as big as the last one."""
        status = (cost or {}).get("throttleStatus") or {}
        available, rate = to_number(status.get("currentlyAvailable")), to_number(status.get("restoreRate"))
        asked = to_number((cost or {}).get("requestedQueryCost")) or self._last_cost
        self._last_cost = asked
        if available is not None and rate and available < asked:
            http.sleep(min((asked - available) / rate, MAX_PACE_WAIT_S))

    def _gql(self, query: str, variables: Optional[dict] = None) -> dict:
        for _ in range(MAX_THROTTLE_RETRIES):
            resp = http.request("POST", self._url, headers=self._headers(),
                                json={"query": query, "variables": variables or {}})
            if resp.status_code in (401, 403):
                raise AppError("commerce_auth_failed",
                               "Shopify rejected the access token.", status_code=401)
            if resp.status_code == 404:
                raise AppError("commerce_shop_not_found",
                               "No Shopify shop answers at that address.", status_code=404,
                               params={"domain": self.domain})
            if resp.status_code != 200:
                raise AppError("commerce_bad_response", "Shopify answered unexpectedly.",
                               status_code=502, params={"status": resp.status_code})
            body = http.json_body(resp)
            errors = body.get("errors")
            cost = (body.get("extensions") or {}).get("cost")
            if errors:
                if isinstance(errors, str):
                    errors = [{"message": errors}]
                codes = {((e or {}).get("extensions") or {}).get("code") for e in errors
                         if isinstance(e, dict)}
                if "THROTTLED" in codes:
                    status = (cost or {}).get("throttleStatus") or {}
                    rate = to_number(status.get("restoreRate")) or 50.0
                    need = (to_number((cost or {}).get("requestedQueryCost")) or self._last_cost or 100.0)
                    have = to_number(status.get("currentlyAvailable")) or 0.0
                    http.sleep(min(max(1.0, (need - have) / rate), MAX_PACE_WAIT_S))
                    continue
                if "ACCESS_DENIED" in codes:
                    raise AppError("commerce_scope_missing",
                                   "The token lacks a permission this read needs.", status_code=403,
                                   params={"missing": ", ".join(REQUIRED_SCOPES)})
                first = errors[0]
                message = str(first.get("message") if isinstance(first, dict) else first)
                raise AppError("commerce_graphql_error", "Shopify rejected the query.",
                               status_code=502, params={"detail": message[:160]})
            self._pace(cost)
            data = body.get("data")
            if not isinstance(data, dict):
                raise AppError("commerce_bad_response", "Shopify answered without data.", status_code=502)
            return data
        raise AppError("commerce_rate_limited", "Shopify kept throttling the requests.",
                       status_code=429, params={"retry_after": 30})

    # ── sales ────────────────────────────────────────────────────────────────
    def read_sales(self, since: str, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        rows: list[dict] = []
        report = Report()
        cap = min(limit, MAX_ORDER_ROWS) if limit else MAX_ORDER_ROWS
        after: Optional[str] = None
        while True:
            data = self._gql(ORDERS_QUERY, {"first": ORDERS_PAGE, "after": after,
                                            "q": f"created_at:>={since}", "lines": LINES_PAGE})
            conn = data.get("orders") or {}
            for order in conn.get("nodes") or []:
                if order.get("cancelledAt"):
                    report.skip("cancelled_order")
                    continue
                created = str(order.get("createdAt") or "")[:10]
                if len(created) != 10:
                    report.skip("order_without_date", str(order.get("name") or ""))
                    continue
                lines = order.get("lineItems") or {}
                nodes = list(lines.get("nodes") or [])
                page = lines.get("pageInfo") or {}
                while page.get("hasNextPage"):
                    sent = page.get("endCursor")
                    more = self._gql(MORE_LINES_QUERY, {"id": order.get("id"), "after": sent, "lines": 50})
                    extra = ((more.get("node") or {}).get("lineItems")) or {}
                    nodes += extra.get("nodes") or []
                    page = extra.get("pageInfo") or {}
                    if _stuck(sent, page):
                        raise _stuck_error()
                for line in nodes:
                    sku = clean_sku(line.get("sku"))
                    if not sku:
                        report.skip("missing_sku", str(line.get("name") or line.get("id") or ""))
                        continue
                    qty = to_number(line.get("quantity"))
                    if qty is None:
                        report.skip("bad_quantity", sku)
                        continue
                    price = to_number((((line.get("originalUnitPriceSet") or {}).get("shopMoney")) or {})
                                      .get("amount"))
                    rows.append({"date": created, "sku": sku, "quantity": qty,
                                 "unit_price": "" if price is None else price,
                                 "order_id": str(order.get("name") or order.get("id") or ""),
                                 "channel": "shopify"})
                    if len(rows) >= cap:
                        report.warn("truncated")
                        return rows, report
            info = conn.get("pageInfo") or {}
            if not info.get("hasNextPage"):
                return rows, report
            if _stuck(after, info):
                raise _stuck_error()
            after = info.get("endCursor")
            if not after:
                report.warn("pagination_cursor_missing")
                return rows, report

    # ── stock ────────────────────────────────────────────────────────────────
    def read_stock(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        totals: dict[str, dict] = {}
        report = Report()
        cap = min(limit, MAX_STOCK_ROWS) if limit else MAX_STOCK_ROWS
        after: Optional[str] = None
        while True:
            data = self._gql(STOCK_QUERY, {"first": STOCK_PAGE, "after": after, "levels": LEVELS_PAGE})
            conn = data.get("inventoryItems") or {}
            for item in conn.get("nodes") or []:
                name = str(((item.get("variant") or {}).get("displayName")) or item.get("id") or "")
                sku = clean_sku(item.get("sku"))
                if not sku:
                    report.skip("missing_sku", name)
                    continue
                if item.get("tracked") is False:
                    report.skip("untracked", sku)
                    continue
                levels = item.get("inventoryLevels") or {}
                if (levels.get("pageInfo") or {}).get("hasNextPage"):
                    report.warn("locations_truncated")
                available, seen = 0.0, False
                for level in levels.get("nodes") or []:
                    if (level.get("location") or {}).get("isActive") is False:
                        continue
                    for q in level.get("quantities") or []:
                        if q.get("name") == "available" and to_number(q.get("quantity")) is not None:
                            available += to_number(q.get("quantity")) or 0.0
                            seen = True
                if not seen:
                    report.skip("no_available_quantity", sku)
                    continue
                if sku in totals:
                    report.skip("duplicate_sku", sku)
                    totals[sku]["current_stock"] += available
                else:
                    totals[sku] = {"sku": sku, "current_stock": available, "display_name": name[:120]}
                if len(totals) >= cap:
                    report.warn("truncated")
                    return list(totals.values()), report
            info = conn.get("pageInfo") or {}
            if _stuck(after, info):
                raise _stuck_error()
            after = info.get("endCursor")
            if not info.get("hasNextPage") or not after:
                return list(totals.values()), report

    # ── probe ────────────────────────────────────────────────────────────────
    def probe(self) -> dict:
        def domain() -> None:
            resp = http.request("POST", self._url, headers=self._headers(), json={"query": SHOP_QUERY})
            if resp.status_code == 404:
                raise AppError("commerce_shop_not_found", "No Shopify shop answers at that address.",
                               status_code=404, params={"domain": self.domain})

        def auth() -> dict:
            shop = (self._gql(SHOP_QUERY).get("shop")) or {}
            return {"shop_name": shop.get("name"), "currency": shop.get("currencyCode")}

        def scopes() -> dict:
            install = self._gql(SCOPES_QUERY).get("currentAppInstallation") or {}
            have = {s.get("handle") for s in (install.get("accessScopes") or []) if isinstance(s, dict)}
            missing = [s for s in REQUIRED_SCOPES if s not in have]
            if missing:
                raise AppError("commerce_scope_missing",
                               "The token lacks permissions the connector reads with.",
                               status_code=403, params={"missing": ", ".join(missing)})
            return {"history_limited_to_60_days": "read_all_orders" not in have}

        def sample() -> dict:
            orders, _ = self.read_sales("1970-01-01", limit=1)
            stock, _ = self.read_stock(limit=1)
            return {"sample_orders": len(orders), "sample_stock_rows": len(stock)}

        return run_probe([("domain", domain), ("auth", auth), ("scopes", scopes), ("sample", sample)])
