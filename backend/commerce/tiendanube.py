"""Tiendanube / Nuvemshop (beta, read-only): orders and product stock.

Authorised through an application registered by the installation operator
(TIENDANUBE_CLIENT_ID / _SECRET). The store owner approves it once; the access
token does not expire (it dies only when a new one is issued or the app is
uninstalled), so there is no refresh here.

Documentation: https://tiendanube.github.io/api-documentation/ (intro: base URL,
User-Agent, leaky bucket 40 / 2 per second, Link-header pagination; authentication:
authorise + token endpoint; resources: order, product-variant).
"""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urlencode, urlparse

from backend.commerce import http
from backend.commerce.base import (MAX_ORDER_ROWS, MAX_STOCK_ROWS, Connector, Report, clean_sku,
                                   run_probe, to_number)
from backend.errors import AppError

API_VERSION = "2025-03"
API_HOST = "api.tiendanube.com"
TOKEN_URL = "https://www.tiendanube.com/apps/authorize/token"
PER_PAGE = 200
MAX_PAGES = 500
_LINK_NEXT = re.compile(r'<([^>]+)>\s*;\s*rel="?next"?', re.I)


def authorize_url(client_id: str, state: str) -> str:
    return f"https://www.tiendanube.com/apps/{client_id}/authorize?" + urlencode({"state": state})


def exchange_code(client_id: str, client_secret: str, code: str) -> dict:
    resp = http.request("POST", TOKEN_URL, json={"client_id": client_id, "client_secret": client_secret,
                                                 "grant_type": "authorization_code", "code": code},
                        headers={"Accept": "application/json", "User-Agent": user_agent()})
    if resp.status_code in (400, 401, 403):
        raise AppError("commerce_oauth_code_rejected",
                       "Tiendanube rejected the authorisation code. Start the connection again.",
                       status_code=409)
    if resp.status_code != 200:
        raise AppError("commerce_bad_response", "Tiendanube answered unexpectedly.",
                       status_code=502, params={"status": resp.status_code})
    body = http.json_body(resp)
    store = body.get("user_id") or body.get("store_id")
    if not body.get("access_token") or not store:
        raise AppError("commerce_bad_response", "Tiendanube sent no token or store.", status_code=502)
    return {"access_token": body["access_token"], "store_id": str(store), "scope": body.get("scope")}


def user_agent() -> str:
    from backend.config import settings
    contact = (getattr(settings, "contact_email", "") or "").strip() or "support@stockai.es"
    return f"StockAI ({contact})"


def _text(value: Any) -> str:
    """A name that may be a {"es": "..."} object."""
    if isinstance(value, dict):
        for v in value.values():
            if v:
                return str(v)
        return ""
    return str(value or "")


class Tiendanube(Connector):
    vendor = "tiendanube"

    def __init__(self, creds: dict):
        self.token = str(creds.get("access_token") or "").strip()
        self.store_id = str(creds.get("store_id") or "").strip()
        self.scope = str(creds.get("scope") or "")
        if not self.token or not re.fullmatch(r"\d{1,20}", self.store_id):
            raise AppError("commerce_auth_failed", "The store credentials are incomplete.", status_code=401)

    @property
    def _base(self) -> str:
        return f"https://{API_HOST}/{API_VERSION}/{self.store_id}"

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", "User-Agent": user_agent(),
                "Accept": "application/json"}

    def _get(self, url: str, params: Optional[dict] = None, *, allow_missing: bool = False):
        resp = http.request("GET", url, headers=self._headers(), params=params)
        if resp.status_code == 401:
            raise AppError("commerce_auth_failed", "Tiendanube rejected the access token.", status_code=401)
        if resp.status_code == 403:
            raise AppError("commerce_scope_missing", "The app lacks a permission this read needs.",
                           status_code=403, params={"missing": "read_orders, read_products"})
        if resp.status_code == 404:
            if allow_missing:
                return None
            raise AppError("commerce_shop_not_found", "Tiendanube has no store with that id.",
                           status_code=404)
        if resp.status_code != 200:
            raise AppError("commerce_bad_response", "Tiendanube answered unexpectedly.",
                           status_code=502, params={"status": resp.status_code})
        return resp

    def _pages(self, path: str, params: dict, report: Report):
        """Every page of a list, following the `Link: rel=next` URLs the docs say
        to use. A next URL on another host or over plain http is never followed
        (the token is sent with it) and the report says the list stopped short.
        A 404 past the last page ends the list."""
        url: Optional[str] = f"{self._base}{path}"
        query: Optional[dict] = {**params, "per_page": PER_PAGE}
        for page in range(MAX_PAGES):
            resp = self._get(url, query, allow_missing=page > 0)
            if resp is None:
                return
            yield http.json_body(resp, list)
            nxt = _LINK_NEXT.search(resp.headers.get("Link", ""))
            if not nxt:
                return
            url, query = nxt.group(1), None
            parts = urlparse(url)
            if parts.scheme != "https" or (parts.hostname or "") != API_HOST:
                report.warn("pagination_unfollowed")
                return
        report.warn("pagination_page_limit")

    # ── sales ────────────────────────────────────────────────────────────────
    def read_sales(self, since: str, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        rows: list[dict] = []
        report = Report()
        cap = min(limit, MAX_ORDER_ROWS) if limit else MAX_ORDER_ROWS
        for orders in self._pages("/orders", {"created_at_min": f"{since}T00:00:00+00:00", "status": "any"}, report):
            for order in orders:
                if not isinstance(order, dict):
                    report.skip("bad_record")
                    continue
                if str(order.get("status") or "") == "cancelled" or order.get("cancelled_at"):
                    report.skip("cancelled_order")
                    continue
                created = str(order.get("created_at") or "")[:10]
                if len(created) != 10:
                    report.skip("order_without_date", str(order.get("id") or ""))
                    continue
                for line in order.get("products") or []:
                    sku = clean_sku(line.get("sku"))
                    if not sku:
                        report.skip("missing_sku", _text(line.get("name")) or str(line.get("variant_id") or ""))
                        continue
                    qty = to_number(line.get("quantity"))
                    if qty is None:
                        report.skip("bad_quantity", sku)
                        continue
                    price = to_number(line.get("price"))
                    rows.append({"date": created, "sku": sku, "quantity": qty,
                                 "unit_price": "" if price is None else price,
                                 "order_id": str(order.get("number") or order.get("id") or ""),
                                 "channel": "tiendanube"})
                    if len(rows) >= cap:
                        report.warn("truncated")
                        return rows, report
        return rows, report

    # ── stock ────────────────────────────────────────────────────────────────
    def read_stock(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        stock: dict[str, dict] = {}
        report = Report()
        cap = min(limit, MAX_STOCK_ROWS) if limit else MAX_STOCK_ROWS
        for products in self._pages("/products", {}, report):
            for product in products:
                if not isinstance(product, dict):
                    report.skip("bad_record")
                    continue
                name = _text(product.get("name")) or str(product.get("id") or "")
                for variant in product.get("variants") or []:
                    sku = clean_sku(variant.get("sku"))
                    if not sku:
                        report.skip("missing_sku", name)
                        continue
                    qty = to_number(variant.get("stock"))
                    if qty is None:
                        # stock_management off: the variant's stock is infinite, a number we do not have.
                        report.skip("unlimited_stock", sku)
                        continue
                    if sku in stock:
                        report.skip("duplicate_sku", sku)
                        stock[sku]["current_stock"] += qty
                    else:
                        stock[sku] = {"sku": sku, "current_stock": qty, "display_name": name[:120]}
                    if len(stock) >= cap:
                        report.warn("truncated")
                        return list(stock.values()), report
        return list(stock.values()), report

    # ── probe ────────────────────────────────────────────────────────────────
    def probe(self) -> dict:
        def domain() -> None:
            resp = http.request("GET", f"{self._base}/store", headers=self._headers())
            if resp.status_code == 404:
                raise AppError("commerce_shop_not_found", "Tiendanube has no store with that id.",
                               status_code=404)

        def auth() -> dict:
            body = http.json_body(self._get(f"{self._base}/store"))
            return {"shop_name": _text(body.get("name")), "currency": body.get("main_currency")}

        def scopes() -> None:
            if self.scope:
                have = {s.strip() for s in self.scope.split(",")}
                missing = [s for s in ("read_orders", "read_products") if s not in have]
                if missing:
                    raise AppError("commerce_scope_missing", "The app lacks permissions the connector reads with.",
                                   status_code=403, params={"missing": ", ".join(missing)})

        def sample() -> dict:
            orders, _ = self.read_sales("1970-01-01", limit=1)
            stock, _ = self.read_stock(limit=1)
            return {"sample_orders": len(orders), "sample_stock_rows": len(stock)}

        return run_probe([("domain", domain), ("auth", auth), ("scopes", scopes), ("sample", sample)])
