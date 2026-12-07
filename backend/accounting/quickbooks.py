"""QuickBooks Online (beta, read-only): inventory items and vendors.

Authorised through an Intuit app registered by the installation operator
(QUICKBOOKS_CLIENT_ID / _SECRET) with the single scope
`com.intuit.quickbooks.accounting`. The company is the `realmId` Intuit appends
to the callback. Access tokens last an hour; the refresh token rotates.

Reads (Accounting API v3, `minorversion` 75):
  * `select * from Item where Type = 'Inventory'`: Sku (Name when the company
    does not use SKUs), QtyOnHand, PurchaseCost, PrefVendorRef.
  * `select * from Vendor`: DisplayName (CompanyName when empty), email, phone.
Both paged with STARTPOSITION / MAXRESULTS (at most 1000 a page).

Documentation: developer.intuit.com: OAuth 2.0, Data queries, Item, Vendor,
CompanyInfo, Error codes. The reference renders in the browser and refused
automated reads when this was written, so the fixtures follow the documented
field names and say so; the first real connection is the verification.
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import urlencode

from backend.accounting import http
from backend.accounting.oauth2 import OAuthClient, token_call, tokens_from
from backend.commerce.base import MAX_STOCK_ROWS, Report, clean_sku, run_probe, to_number
from backend.errors import AppError

AUTHORIZE_URL = "https://appcenter.intuit.com/connect/oauth2"
TOKEN_URL = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
SCOPE = "com.intuit.quickbooks.accounting"
API_PRODUCTION = "https://quickbooks.api.intuit.com"
API_SANDBOX = "https://sandbox-quickbooks.api.intuit.com"
MINOR_VERSION = "75"
PAGE = 1000
MAX_VENDORS = 50_000


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    return f"{AUTHORIZE_URL}?" + urlencode({"client_id": client_id, "response_type": "code",
                                            "redirect_uri": redirect_uri, "scope": SCOPE, "state": state})


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str, realm_id: str) -> dict:
    """The credentials for a company: the token pair and its realm id."""
    realm = str(realm_id or "").strip()
    if not realm or not realm.isdigit():
        raise AppError("accounting_oauth_state_invalid",
                       "The authorisation did not say which company it is for. Start again.", status_code=409)
    body = token_call(TOKEN_URL, client_id, client_secret,
                      {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
                      exchanging=True)
    return tokens_from(body, {"realm_id": realm}, default_ttl=3600)


def _fault_code(resp: Any) -> Optional[str]:
    try:
        errors = ((resp.json() or {}).get("Fault") or {}).get("Error") or []
        return str(errors[0].get("code"))[:20] if errors else None
    except (ValueError, AttributeError, TypeError, IndexError):
        return None


class QuickBooks(OAuthClient):
    vendor = "quickbooks"
    token_url = TOKEN_URL

    def __init__(self, creds: dict, *, client_id: str, client_secret: str, sandbox: bool = False, guard=None):
        super().__init__(creds, client_id=client_id, client_secret=client_secret, guard=guard)
        self.api = API_SANDBOX if sandbox else API_PRODUCTION

    @property
    def realm(self) -> str:
        return str(self.creds.get("realm_id") or "")

    def _get(self, path: str, params: Optional[dict] = None) -> dict:
        resp = self.authed_get(f"{self.api}/v3/company/{self.realm}{path}",
                               {**(params or {}), "minorversion": MINOR_VERSION})
        if resp.status_code == 401:
            raise AppError("accounting_auth_failed", "QuickBooks rejected the authorisation.", status_code=401)
        if resp.status_code == 403:
            raise AppError("accounting_scope_missing",
                           "QuickBooks refused access to this company's data.", status_code=403,
                           params={"vendor_code": _fault_code(resp) or ""})
        if resp.status_code != 200:
            raise AppError("accounting_bad_response", "QuickBooks answered unexpectedly.", status_code=502,
                           params={"status": resp.status_code, "vendor_code": _fault_code(resp) or ""})
        return http.json_body(resp)

    def _query(self, statement: str) -> dict:
        qr = self._get("/query", {"query": statement}).get("QueryResponse")
        if qr is None:
            return {}
        if not isinstance(qr, dict):
            raise AppError("accounting_bad_response", "QuickBooks answered an unexpected JSON shape.",
                           status_code=502, params={"status": 200})
        return qr

    def _paged(self, entity: str, where: str, cap: int, report: Report) -> list[dict]:
        out: list[dict] = []
        start, previous_first = 1, None
        while True:
            qr = self._query(f"select * from {entity}{where} STARTPOSITION {start} MAXRESULTS {PAGE}")
            got = qr.get(entity) or []
            if not isinstance(got, list):
                raise AppError("accounting_bad_response", "QuickBooks answered an unexpected JSON shape.",
                               status_code=502, params={"status": 200})
            first = got[0].get("Id") if got and isinstance(got[0], dict) else None
            if got and first is not None and first == previous_first:
                raise AppError("accounting_bad_response", "QuickBooks kept answering the same page.",
                               status_code=502, params={"status": 200})
            previous_first = first
            out += got
            if len(out) >= cap:
                if len(out) > cap or len(got) == PAGE:
                    report.warn("truncated")
                return out[:cap]
            if len(got) < PAGE:
                return out
            start += PAGE

    # ── reads ────────────────────────────────────────────────────────────────
    def read_items(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        """One row per inventory item: {sku, display_name, current_stock,
        unit_cost?, supplier_ref?, supplier_name?}."""
        report = Report()
        cap = min(limit, MAX_STOCK_ROWS) if limit else MAX_STOCK_ROWS
        items = self._paged("Item", " where Type = 'Inventory'", cap, report)
        rows: list[dict] = []
        seen: set[str] = set()
        for item in items:
            if not isinstance(item, dict):
                report.skip("bad_record")
                continue
            name = clean_sku(item.get("Name"))
            sku = clean_sku(item.get("Sku"))
            if not sku:
                if not name:
                    report.skip("missing_sku", str(item.get("Id") or ""))
                    continue
                sku = name
                report.skip("sku_from_name", name)
            if sku.casefold() in seen:
                report.skip("duplicate_sku", sku)
                continue
            if item.get("TrackQtyOnHand") is False:
                report.skip("untracked", sku)
                continue
            qty = to_number(item.get("QtyOnHand"))
            if qty is None:
                report.skip("no_quantity", sku)
                continue
            if qty < 0:
                report.skip("negative_quantity", sku)
                continue
            seen.add(sku.casefold())
            row: dict[str, Any] = {"sku": sku, "display_name": (name or sku)[:120], "current_stock": qty}
            cost = to_number(item.get("PurchaseCost"))
            if cost is not None and cost > 0:
                row["unit_cost"] = cost
            else:
                report.skip("no_cost", sku)
            ref = item.get("PrefVendorRef")
            if isinstance(ref, dict) and ref.get("value") not in (None, ""):
                row["supplier_ref"] = str(ref["value"])
                row["supplier_name"] = clean_sku(ref.get("name"))
            rows.append(row)
        return rows, report

    def read_vendors(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        """Active vendors: {ref, name, email, phone}. QuickBooks lists inactive
        ones only when asked, and this connector does not ask."""
        report = Report()
        cap = min(limit, MAX_VENDORS) if limit else MAX_VENDORS
        rows: list[dict] = []
        for v in self._paged("Vendor", "", cap, report):
            if not isinstance(v, dict):
                report.skip("bad_record")
                continue
            name = clean_sku(v.get("DisplayName")) or clean_sku(v.get("CompanyName"))
            if not name:
                report.skip("vendor_without_name", str(v.get("Id") or ""))
                continue
            email = (v.get("PrimaryEmailAddr") or {}).get("Address") if isinstance(v.get("PrimaryEmailAddr"), dict) else None
            phone = (v.get("PrimaryPhone") or {}).get("FreeFormNumber") if isinstance(v.get("PrimaryPhone"), dict) else None
            rows.append({"ref": str(v.get("Id") or ""), "name": name[:200],
                         "email": clean_sku(email), "phone": clean_sku(phone)})
        return rows, report

    # ── probe ────────────────────────────────────────────────────────────────
    def probe(self) -> dict:
        def auth() -> dict:
            info = self._get(f"/companyinfo/{self.realm}").get("CompanyInfo") or {}
            return {"company_name": info.get("CompanyName") if isinstance(info, dict) else None}

        def count(entity: str, where: str = "") -> int:
            return int(to_number(self._query(f"select count(*) from {entity}{where}").get("totalCount")) or 0)

        return run_probe([
            ("auth", auth),
            ("items", lambda: {"items": count("Item", " where Type = 'Inventory'")}),
            ("vendors", lambda: {"vendors": count("Vendor")}),
        ])
