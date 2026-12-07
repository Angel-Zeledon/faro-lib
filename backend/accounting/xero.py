"""Xero (beta, read-only): inventory items and supplier contacts.

Authorised through a Xero app registered by the installation operator
(XERO_CLIENT_ID / _SECRET) with read-only scopes: `offline_access` (a refresh
token), `accounting.settings.read` (Items, Organisation) and
`accounting.contacts.read` (Contacts). After the code exchange, GET /connections
lists the organisations the person authorised; each API call names one in the
`xero-tenant-id` header. Access tokens last 30 minutes; the refresh token rotates.

Reads (Accounting API 2.0):
  * GET /Items: Code, Name, IsTrackedAsInventory, QuantityOnHand (tracked items
    only), PurchaseDetails.UnitPrice. Not paged.
  * GET /Contacts?page=N: contacts with IsSupplier, paged 100 at a time with a
    `pagination` block (page, pageCount).

Documentation: Xero's official OpenAPI description (github.com/XeroAPI/Xero-OpenAPI,
xero_accounting.yaml and xero-identity.yaml) — the fixtures copy its examples —
and developer.xero.com's OAuth 2.0 auth-flow guide.
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import urlencode

from backend.accounting import http
from backend.accounting.oauth2 import OAuthClient, token_call, tokens_from
from backend.commerce.base import MAX_STOCK_ROWS, Report, clean_sku, run_probe, to_number
from backend.errors import AppError

AUTHORIZE_URL = "https://login.xero.com/identity/connect/authorize"
TOKEN_URL = "https://identity.xero.com/connect/token"
CONNECTIONS_URL = "https://api.xero.com/connections"
API = "https://api.xero.com/api.xro/2.0"
SCOPES = "offline_access accounting.settings.read accounting.contacts.read"
CONTACTS_PAGE = 100
MAX_CONTACT_PAGES = 500


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    return f"{AUTHORIZE_URL}?" + urlencode({"response_type": "code", "client_id": client_id,
                                            "redirect_uri": redirect_uri, "scope": SCOPES, "state": state})


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> dict:
    body = token_call(TOKEN_URL, client_id, client_secret,
                      {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
                      exchanging=True)
    return tokens_from(body, {}, default_ttl=1800)


def _bad(message: str, status: int = 200) -> AppError:
    return AppError("accounting_bad_response", message, status_code=502, params={"status": status})


def _organisations_from(body: Any) -> list[dict]:
    if not isinstance(body, list):
        raise _bad("Xero answered an unexpected JSON shape.")
    return [{"id": str(c["tenantId"]), "name": str(c.get("tenantName") or "")[:200]}
            for c in body if isinstance(c, dict) and c.get("tenantId")
            and str(c.get("tenantType") or "ORGANISATION").upper() == "ORGANISATION"]


def organisations(creds: dict) -> list[dict]:
    """The organisations a fresh token reaches: [{id, name}] (practices left out)."""
    resp = http.request("GET", CONNECTIONS_URL, headers={"Authorization": f"Bearer {creds.get('access_token')}",
                                                         "Accept": "application/json"})
    if resp.status_code in (401, 403):
        raise AppError("accounting_auth_failed", "Xero rejected the authorisation.", status_code=401)
    if resp.status_code != 200:
        raise _bad("Xero answered unexpectedly.", resp.status_code)
    return _organisations_from(http.json_body(resp, list))


def _phone(contact: dict) -> Optional[str]:
    phones = [p for p in contact.get("Phones") or [] if isinstance(p, dict) and clean_sku(p.get("PhoneNumber"))]
    if not phones:
        return None
    best = next((p for p in phones if p.get("PhoneType") == "DEFAULT"), phones[0])
    parts = [clean_sku(best.get("PhoneCountryCode")), clean_sku(best.get("PhoneAreaCode")),
             clean_sku(best.get("PhoneNumber"))]
    return " ".join(p for p in parts if p)[:60]


class Xero(OAuthClient):
    vendor = "xero"
    token_url = TOKEN_URL

    @property
    def organisation(self) -> str:
        return str(self.creds.get("tenant_id") or "")

    def extra_headers(self) -> dict:
        return {"xero-tenant-id": self.organisation}

    def _get(self, path: str, params: Optional[dict] = None) -> dict:
        resp = self.authed_get(f"{API}{path}", params)
        if resp.status_code in (401, 403):
            # 403 is what Xero answers for an organisation that disconnected the app.
            raise AppError("accounting_auth_failed", "Xero rejected the authorisation.", status_code=401)
        if resp.status_code != 200:
            raise _bad("Xero answered unexpectedly.", resp.status_code)
        return http.json_body(resp)

    # ── reads ────────────────────────────────────────────────────────────────
    def read_items(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        """One row per tracked item: {sku, display_name, current_stock, unit_cost?}."""
        report = Report()
        cap = min(limit, MAX_STOCK_ROWS) if limit else MAX_STOCK_ROWS
        items = self._get("/Items").get("Items")
        if items is None:
            items = []
        if not isinstance(items, list):
            raise _bad("Xero answered an unexpected JSON shape.")
        rows: list[dict] = []
        seen: set[str] = set()
        for item in items:
            if not isinstance(item, dict):
                report.skip("bad_record")
                continue
            sku = clean_sku(item.get("Code"))
            if not sku:
                report.skip("missing_sku", str(item.get("Name") or item.get("ItemID") or ""))
                continue
            if not item.get("IsTrackedAsInventory"):
                report.skip("untracked", sku)
                continue
            if sku.casefold() in seen:
                report.skip("duplicate_sku", sku)
                continue
            qty = to_number(item.get("QuantityOnHand"))
            if qty is None:
                report.skip("no_quantity", sku)
                continue
            if qty < 0:
                report.skip("negative_quantity", sku)
                continue
            seen.add(sku.casefold())
            row: dict[str, Any] = {"sku": sku, "display_name": str(item.get("Name") or sku)[:120],
                                   "current_stock": qty}
            purchase = item.get("PurchaseDetails") if isinstance(item.get("PurchaseDetails"), dict) else {}
            cost = to_number(purchase.get("UnitPrice"))
            if cost is not None and cost > 0:
                row["unit_cost"] = cost
            else:
                report.skip("no_cost", sku)
            rows.append(row)
            if len(rows) >= cap:
                if len(rows) < len(items):
                    report.warn("truncated")
                break
        return rows, report

    def _contact_pages(self, report: Report):
        previous_first = None
        for page in range(1, MAX_CONTACT_PAGES + 1):
            body = self._get("/Contacts", {"page": page})
            contacts = body.get("Contacts") or []
            if not isinstance(contacts, list):
                raise _bad("Xero answered an unexpected JSON shape.")
            first = contacts[0].get("ContactID") if contacts and isinstance(contacts[0], dict) else None
            if contacts and first is not None and first == previous_first:
                raise _bad("Xero kept answering the same page.")
            previous_first = first
            yield contacts
            info = body.get("pagination") if isinstance(body.get("pagination"), dict) else None
            if not contacts:
                return
            if info is not None:
                if page >= int(to_number(info.get("pageCount")) or 0):
                    return
            elif len(contacts) < CONTACTS_PAGE:
                return
        report.warn("pagination_page_limit")

    def read_vendors(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        """Active supplier contacts: {ref, name, email, phone}."""
        report = Report()
        rows: list[dict] = []
        for contacts in self._contact_pages(report):
            for c in contacts:
                if not isinstance(c, dict):
                    report.skip("bad_record")
                    continue
                if not c.get("IsSupplier") or str(c.get("ContactStatus") or "ACTIVE").upper() != "ACTIVE":
                    continue
                name = clean_sku(c.get("Name"))
                if not name:
                    report.skip("vendor_without_name", str(c.get("ContactID") or ""))
                    continue
                rows.append({"ref": str(c.get("ContactID") or ""), "name": name[:200],
                             "email": clean_sku(c.get("EmailAddress")), "phone": _phone(c)})
                if limit and len(rows) >= limit:
                    report.warn("truncated")
                    return rows, report
        return rows, report

    # ── probe ────────────────────────────────────────────────────────────────
    def probe(self) -> dict:
        def auth() -> dict:
            resp = self.authed_get(CONNECTIONS_URL)
            if resp.status_code in (401, 403):
                raise AppError("accounting_auth_failed", "Xero rejected the authorisation.", status_code=401)
            if resp.status_code != 200:
                raise _bad("Xero answered unexpectedly.", resp.status_code)
            if self.organisation not in {o["id"] for o in _organisations_from(http.json_body(resp, list))}:
                raise AppError("accounting_organisation_disconnected",
                               "This Xero organisation is no longer connected to StockAI.", status_code=409)
            orgs = self._get("/Organisation").get("Organisations") or []
            name = orgs[0].get("Name") if orgs and isinstance(orgs[0], dict) else None
            return {"company_name": name}

        def items() -> dict:
            got = self._get("/Items").get("Items") or []
            return {"items": len(got) if isinstance(got, list) else 0}

        return run_probe([
            ("auth", auth),
            ("items", items),
            ("vendors", lambda: {"vendors": len(self.read_vendors()[0])}),
        ])
