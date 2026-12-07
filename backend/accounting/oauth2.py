"""What QuickBooks Online and Xero share: OAuth 2.0 authorisation-code tokens,
spent through the token endpoint with HTTP Basic client authentication, and
bearer GETs that refresh an expiring access token first.

Both vendors ROTATE the refresh token: every refresh answers a new one and the
old one stops working (Xero keeps the old one for a short grace period; Intuit
asks clients to always keep the latest). So a refresh is run through a `guard`
that locks the stored credentials (`commerce.tokens.stored_refresh_guard`) and
stores the new pair before the next call uses it.
"""

from __future__ import annotations

import base64
import time
from typing import Any, Callable, Optional

import httpx

from backend.accounting import http
from backend.commerce.base import to_number
from backend.errors import AppError

REFRESH_MARGIN_S = 300

Guard = Callable[[dict, Callable[[dict], dict]], dict]


def _basic(client_id: str, client_secret: str) -> str:
    return base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()


def token_call(url: str, client_id: str, client_secret: str, data: dict, *, exchanging: bool) -> dict:
    """POST to a token endpoint. `exchanging` = an authorisation code (its refusal
    means "start again"); otherwise a refresh (its refusal means the company
    revoked StockAI's access)."""
    resp = http.request("POST", url, data=data,
                        headers={"Authorization": f"Basic {_basic(client_id, client_secret)}",
                                 "Accept": "application/json",
                                 "Content-Type": "application/x-www-form-urlencoded"})
    if resp.status_code in (400, 401, 403):
        if exchanging:
            raise AppError("accounting_oauth_code_rejected",
                           "The accounting system refused the authorisation code. Start again.",
                           status_code=409)
        raise AppError("accounting_token_refresh_failed",
                       "The accounting system no longer accepts the authorisation. Connect it again.",
                       status_code=409)
    if resp.status_code != 200:
        raise AppError("accounting_bad_response", "The accounting system answered unexpectedly.",
                       status_code=502, params={"status": resp.status_code})
    body = http.json_body(resp)
    if not body.get("access_token"):
        raise AppError("accounting_bad_response", "The accounting system sent no access token.",
                       status_code=502, params={"status": resp.status_code})
    return body


def tokens_from(body: dict, previous: Optional[dict] = None, default_ttl: int = 1800) -> dict:
    """The stored credentials after a token response: the previous ones (realm,
    organisation) with the new pair; `expires_at` is absolute."""
    prev = dict(previous or {})
    ttl = int(to_number(body.get("expires_in")) or default_ttl)
    return {**prev, "access_token": body["access_token"],
            "refresh_token": body.get("refresh_token") or prev.get("refresh_token"),
            "expires_at": int(time.time()) + ttl}


class OAuthClient:
    vendor = ""
    token_url = ""

    def __init__(self, creds: dict, *, client_id: str, client_secret: str, guard: Optional[Guard] = None):
        self.creds = dict(creds)
        self.client_id, self.client_secret = client_id, client_secret
        self.guard = guard

    def _spend(self, creds: dict) -> dict:
        """Exchange `creds`' refresh token for a new pair; returns the new credentials."""
        if not creds.get("refresh_token"):
            raise AppError("accounting_token_refresh_failed",
                           "The accounting system sent no refresh token. Connect it again.", status_code=409)
        body = token_call(self.token_url, self.client_id, self.client_secret,
                          {"grant_type": "refresh_token", "refresh_token": creds["refresh_token"]},
                          exchanging=False)
        return tokens_from(body, creds)

    def refresh(self) -> None:
        if self.guard:
            self.creds = dict(self.guard(dict(self.creds), self._spend))
        else:
            self.creds = self._spend(self.creds)

    def extra_headers(self) -> dict:
        return {}

    def authed_get(self, url: str, params: Optional[dict] = None) -> httpx.Response:
        """GET with the bearer token; refreshes first when it is about to expire,
        and once more on a 401. Every other status goes back to the caller."""
        if int(self.creds.get("expires_at") or 0) - time.time() < REFRESH_MARGIN_S:
            self.refresh()
        resp: Any = None
        for attempt in (0, 1):
            resp = http.request("GET", url, params=params,
                                headers={"Authorization": f"Bearer {self.creds.get('access_token')}",
                                         "Accept": "application/json", **self.extra_headers()})
            if resp.status_code == 401 and attempt == 0:
                self.refresh()
                continue
            return resp
        return resp
