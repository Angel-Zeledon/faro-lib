"""MercadoLibre (beta, read-only): orders and the seller's own listings.

Authorised through an application registered by the installation operator
(MERCADOLIBRE_CLIENT_ID / _SECRET). The seller approves it once; the access token
lasts 6 hours and the refresh token is single-use, so every refresh is handed to
`on_tokens` to be stored before the next call.

Documentation (developers.mercadolibre.com): Authentication and Authorization
(OAuth, refresh_token), Manage sales (orders/search), Items and searches
(users/{id}/items/search, items multiget). The developer site refuses automated
fetches, so the example payloads in the fixtures follow the documented shapes and
say so; the first real connection is the verification.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional

from backend.commerce import http
from backend.commerce.base import (MAX_ORDER_ROWS, MAX_STOCK_ROWS, Connector, Report, clean_sku,
                                   run_probe, to_number)
from backend.errors import AppError

API = "https://api.mercadolibre.com"
TOKEN_URL = f"{API}/oauth/token"
ORDERS_PAGE = 50
CHUNK_DAYS = 7
MAX_OFFSET = 10_000          # orders/search stops paging here: the chunk is cut narrower
ITEMS_PAGE = 100
OFFSET_CEILING = 1_000       # past this the listing is walked with search_type=scan
MULTIGET = 20
REFRESH_MARGIN_S = 300
SKIPPED_STATUSES = frozenset({"cancelled", "invalid", "payment_required"})

# Authorisation hosts differ by country; the API host does not.
AUTH_HOSTS = {
    "AR": "auth.mercadolibre.com.ar", "BR": "auth.mercadolivre.com.br", "CL": "auth.mercadolibre.cl",
    "CO": "auth.mercadolibre.com.co", "MX": "auth.mercadolibre.com.mx", "PE": "auth.mercadolibre.com.pe",
    "UY": "auth.mercadolibre.com.uy",
}


def authorize_url(country: str, client_id: str, redirect_uri: str, state: str) -> str:
    from urllib.parse import urlencode
    host = AUTH_HOSTS.get(country.upper())
    if not host:
        raise AppError("commerce_country_unsupported", "That country is not supported for MercadoLibre.",
                       status_code=422, params={"countries": ", ".join(sorted(AUTH_HOSTS))})
    return f"https://{host}/authorization?" + urlencode(
        {"response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri, "state": state})


def _token_call(data: dict) -> dict:
    resp = http.request("POST", TOKEN_URL, data=data,
                        headers={"Accept": "application/json",
                                 "Content-Type": "application/x-www-form-urlencoded"})
    if resp.status_code in (400, 401, 403):
        raise AppError("commerce_token_refresh_failed",
                       "MercadoLibre refused the authorisation. Connect the account again.",
                       status_code=409)
    if resp.status_code != 200:
        raise AppError("commerce_bad_response", "MercadoLibre answered unexpectedly.",
                       status_code=502, params={"status": resp.status_code})
    body = http.json_body(resp)
    if not body.get("access_token"):
        raise AppError("commerce_bad_response", "MercadoLibre sent no access token.", status_code=502)
    return body


def tokens_from(body: dict) -> dict:
    """The credential fields a token response yields; `expires_at` is absolute."""
    return {"access_token": body["access_token"], "refresh_token": body.get("refresh_token"),
            "expires_at": int(time.time()) + int(to_number(body.get("expires_in")) or 21600),
            "user_id": str(body.get("user_id") or ""), "scope": body.get("scope")}


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> dict:
    return tokens_from(_token_call({"grant_type": "authorization_code", "client_id": client_id,
                                    "client_secret": client_secret, "code": code,
                                    "redirect_uri": redirect_uri}))


class MercadoLibre(Connector):
    vendor = "mercadolibre"

    def __init__(self, creds: dict, *, client_id: str, client_secret: str,
                 on_tokens: Optional[Callable[[dict], None]] = None,
                 guard: Optional[Callable[[dict, Callable[[dict], dict]], dict]] = None):
        self.creds = dict(creds)
        self.client_id, self.client_secret = client_id, client_secret
        self.on_tokens = on_tokens
        # `guard(current, do_refresh)` runs the refresh while holding the stored
        # credentials' lock and returns the credentials to use from then on. The
        # refresh token is single-use: two processes spending the same one makes
        # the second fail and the connection look revoked.
        self.guard = guard

    @property
    def seller(self) -> str:
        return str(self.creds.get("user_id") or "")

    # ── tokens ───────────────────────────────────────────────────────────────
    def _spend(self, creds: dict) -> dict:
        """Exchange `creds`' refresh token for a new pair; returns the new credentials."""
        if not creds.get("refresh_token"):
            raise AppError("commerce_token_refresh_failed",
                           "MercadoLibre sent no refresh token. Connect the account again.", status_code=409)
        fresh = tokens_from(_token_call({"grant_type": "refresh_token", "client_id": self.client_id,
                                         "client_secret": self.client_secret,
                                         "refresh_token": creds["refresh_token"]}))
        fresh["user_id"] = fresh["user_id"] or str(creds.get("user_id") or "")
        return {**creds, **{k: v for k, v in fresh.items() if v}}

    def refresh(self) -> None:
        if self.guard:
            self.creds = dict(self.guard(dict(self.creds), self._spend))
            return
        self.creds = self._spend(self.creds)
        if self.on_tokens:
            self.on_tokens(dict(self.creds))   # the old refresh token is spent: store the new one NOW

    def _get(self, path: str, params: Optional[dict] = None, expect: type = dict) -> Any:
        if int(self.creds.get("expires_at") or 0) - time.time() < REFRESH_MARGIN_S:
            self.refresh()
        for attempt in (0, 1):
            resp = http.request("GET", f"{API}{path}", params=params,
                                headers={"Authorization": f"Bearer {self.creds.get('access_token')}",
                                         "Accept": "application/json"})
            if resp.status_code == 401 and attempt == 0:
                self.refresh()
                continue
            if resp.status_code in (401, 403):
                raise AppError("commerce_auth_failed", "MercadoLibre rejected the authorisation.",
                               status_code=401)
            if resp.status_code == 404:
                raise AppError("commerce_not_found", "MercadoLibre has no such resource.",
                               status_code=404, params={"path": path.split("?")[0][:60]})
            if resp.status_code != 200:
                raise AppError("commerce_bad_response", "MercadoLibre answered unexpectedly.",
                               status_code=502, params={"status": resp.status_code})
            return http.json_body(resp, expect)
        raise AppError("commerce_auth_failed", "MercadoLibre rejected the authorisation.", status_code=401)

    # ── sales ────────────────────────────────────────────────────────────────
    def _orders_chunk(self, start: datetime, end: datetime, report: Report) -> list[dict]:
        out: list[dict] = []
        offset = 0
        while True:
            body = self._get("/orders/search", {
                "seller": self.seller, "sort": "date_asc", "limit": ORDERS_PAGE, "offset": offset,
                "order.date_created.from": start.strftime("%Y-%m-%dT%H:%M:%S.000-00:00"),
                "order.date_created.to": end.strftime("%Y-%m-%dT%H:%M:%S.000-00:00")})
            results = body.get("results") or []
            out += results
            paging = body.get("paging") or {}
            total = to_number(paging.get("total")) or 0
            offset += len(results)
            if not results or offset >= total:
                return out
            if offset >= MAX_OFFSET:
                report.warn("orders_window_truncated")
                return out

    def read_sales(self, since: str, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        rows: list[dict] = []
        report = Report()
        cap = min(limit, MAX_ORDER_ROWS) if limit else MAX_ORDER_ROWS
        day = date.fromisoformat(since)
        today = datetime.now(timezone.utc).date()
        while day <= today:
            nxt = min(day + timedelta(days=CHUNK_DAYS), today + timedelta(days=1))
            start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
            end = datetime(nxt.year, nxt.month, nxt.day, tzinfo=timezone.utc) - timedelta(seconds=1)
            for order in self._orders_chunk(start, end, report):
                if not isinstance(order, dict):
                    report.skip("bad_record")
                    continue
                if str(order.get("status") or "") in SKIPPED_STATUSES:
                    report.skip("cancelled_order")
                    continue
                created = str(order.get("date_created") or "")[:10]
                if len(created) != 10:
                    report.skip("order_without_date", str(order.get("id") or ""))
                    continue
                for line in order.get("order_items") or []:
                    if not isinstance(line, dict):
                        report.skip("bad_record")
                        continue
                    item = line.get("item") or {}
                    sku = clean_sku(item.get("seller_sku")) or clean_sku(item.get("seller_custom_field"))
                    if not sku:
                        report.skip("missing_sku", str(item.get("title") or item.get("id") or ""))
                        continue
                    qty = to_number(line.get("quantity"))
                    if qty is None:
                        report.skip("bad_quantity", sku)
                        continue
                    price = to_number(line.get("unit_price"))
                    rows.append({"date": created, "sku": sku, "quantity": qty,
                                 "unit_price": "" if price is None else price,
                                 "order_id": str(order.get("id") or ""), "channel": "mercadolibre"})
                    if len(rows) >= cap:
                        report.warn("truncated")
                        return rows, report
            day = nxt
        return rows, report

    # ── stock ────────────────────────────────────────────────────────────────
    def _listing_ids(self, report: Report, cap: int) -> list[str]:
        base = {"status": "active", "limit": ITEMS_PAGE}
        path = f"/users/{self.seller}/items/search"
        first = self._get(path, {**base, "offset": 0})
        ids = [str(i) for i in (first.get("results") or [])]
        total = int(to_number((first.get("paging") or {}).get("total")) or 0)
        if total <= OFFSET_CEILING:
            while ids and len(ids) < min(total, cap):
                got = [str(i) for i in (self._get(path, {**base, "offset": len(ids)}).get("results") or [])]
                if not got:
                    break
                ids += got
            return ids[:cap]
        # More listings than offset paging can reach: walk them as a scan.
        body = self._get(path, {**base, "search_type": "scan"})
        scroll = body.get("scroll_id")
        if not scroll:
            report.warn("listing_truncated")
            return ids[:cap]
        ids = []
        while True:
            got = [str(i) for i in (body.get("results") or [])]
            if not got:
                break
            ids += got
            if len(ids) >= cap:
                break
            body = self._get(path, {**base, "search_type": "scan", "scroll_id": scroll})
            scroll = body.get("scroll_id") or scroll
        return ids[:cap]

    @staticmethod
    def _sku_of(node: dict) -> Optional[str]:
        sku = clean_sku(node.get("seller_custom_field"))
        if sku:
            return sku
        for attr in node.get("attributes") or []:
            if isinstance(attr, dict) and attr.get("id") == "SELLER_SKU":
                return clean_sku(attr.get("value_name"))
        return None

    def read_stock(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        report = Report()
        cap = min(limit, MAX_STOCK_ROWS) if limit else MAX_STOCK_ROWS
        ids = self._listing_ids(report, cap)
        stock: dict[str, dict] = {}
        for i in range(0, len(ids), MULTIGET):
            batch = ids[i:i + MULTIGET]
            body = self._get("/items", {"ids": ",".join(batch),
                                        "attributes": "id,title,status,seller_custom_field,"
                                                      "available_quantity,attributes,variations"}, list)
            for entry in body if isinstance(body, list) else []:
                if not isinstance(entry, dict) or entry.get("code") != 200 or not isinstance(entry.get("body"), dict):
                    report.skip("listing_unreadable", str((entry or {}).get("code") or ""))
                    continue
                item = entry["body"]
                title = str(item.get("title") or item.get("id") or "")
                nodes = [(v, v.get("available_quantity")) for v in (item.get("variations") or [])
                         if isinstance(v, dict)] or [(item, item.get("available_quantity"))]
                for node, qty_raw in nodes:
                    sku = self._sku_of(node) or (self._sku_of(item) if node is not item and len(nodes) == 1 else None)
                    if not sku:
                        report.skip("missing_sku", title)
                        continue
                    qty = to_number(qty_raw)
                    if qty is None:
                        report.skip("no_available_quantity", sku)
                        continue
                    if sku in stock:
                        # The same SKU on two listings is usually ONE pile of goods
                        # published twice: summing would double it, so the larger wins.
                        report.skip("duplicate_sku", sku)
                        stock[sku]["current_stock"] = max(stock[sku]["current_stock"], qty)
                    else:
                        stock[sku] = {"sku": sku, "current_stock": qty, "display_name": title[:120]}
        return list(stock.values()), report

    # ── probe ────────────────────────────────────────────────────────────────
    def probe(self) -> dict:
        def domain() -> None:
            resp = http.request("GET", f"{API}/sites", headers={"Accept": "application/json"})
            if resp.status_code >= 400:
                raise AppError("commerce_unreachable", "MercadoLibre's API is not answering.",
                               status_code=502, params={"status": resp.status_code})

        def auth() -> dict:
            me = self._get("/users/me")
            if me.get("id") is not None:
                self.creds["user_id"] = str(me["id"])
            return {"shop_name": me.get("nickname"), "site": me.get("site_id")}

        def scopes() -> None:
            self._get("/orders/search", {"seller": self.seller, "limit": 1})

        def sample() -> dict:
            orders, _ = self.read_sales((datetime.now(timezone.utc).date() - timedelta(days=CHUNK_DAYS)).isoformat(),
                                        limit=1)
            listings = self._get(f"/users/{self.seller}/items/search", {"status": "active", "limit": 1})
            return {"sample_orders": len(orders),
                    "listings": int(to_number((listings.get("paging") or {}).get("total")) or 0)}

        return run_probe([("domain", domain), ("auth", auth), ("scopes", scopes), ("sample", sample)])
