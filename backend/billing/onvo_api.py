"""The ONVO calls billing needs, over plain httpx.

ONVO (onvopay.com, Costa Rica) is JSON REST with a bearer key; the secret key
(`onvo_test_secret_key_...` / `onvo_live_secret_key_...`) never leaves this
module. Its prefix is the mode, so there is no separate mode setting.

How a sale works — ONVO has no hosted page that starts a subscription, so the
owner chose (2026-11-02) ONVO's own payment frame embedded in /facturacion:

1. `create_customer` once per tenant, `create_subscription` with
   `paymentBehavior: allow_incomplete` and the tenant id in `metadata`. ONVO
   answers `status: incomplete`, which grants nothing (entitlement.py).
2. The browser renders ONVO's widget (an iframe from sdk.onvopay.com) with the
   publishable key and that subscription id; the card goes into ONVO's frame.
3. ONVO charges and the subscription turns `active`. We learn it by READING
   the subscription back (`get_subscription`), never from the browser's word.

Verified against the live test API on 2026-11-02, which is where the facts
below come from (the docs leave them open):

* `POST /v1/subscriptions/{id}` with `{"cancelAtPeriodEnd": true}` keeps it
  `active` with the flag set; `false` undoes it.
* `DELETE /v1/subscriptions/{id}` cancels AT ONCE: `status: canceled`,
  `canceledAt` now, `endedAt` null, `currentPeriodEnd` unchanged. The product
  never sends DELETE; an operator could, from ONVO's dashboard.
* `cancelAtPeriodEnd` is `null` (not false) on a new subscription.

Nothing here logs a request or a response body: both can carry the secret key
or a customer's email. Failures raise `ProviderError` (operation + status only).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from backend.billing.providers import (
    HTTP_TIMEOUT_SECONDS, ONVO, ONVO_API_BASE, BillingConfig, ProviderError,
)

log = logging.getLogger(__name__)

# ONVO ids are cuid-like (`cmvzebck814xfk401w9msc7ea`). Anything else is not
# put into a URL path.
_ID = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_ID.match(value))


def _request(cfg: BillingConfig, method: str, path: str, operation: str, *,
             json_body: Optional[dict] = None) -> dict:
    headers = {
        "Authorization": f"Bearer {cfg.value('onvo_secret_key')}",
        "Accept": "application/json",
    }
    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
            resp = client.request(method, f"{ONVO_API_BASE}{path}",
                                  json=json_body, headers=headers)
    except httpx.HTTPError as exc:
        log.warning("onvo %s unreachable: %s", operation, type(exc).__name__)
        raise ProviderError(ONVO, operation, kind="unreachable") from None
    if resp.status_code >= 400:
        # The stable error CODE only (e.g. cards.invalid_card_info), never the
        # message: ONVO echoes request fields back in it.
        code = ""
        try:
            body = resp.json()
            if isinstance(body, dict):
                code = str(body.get("code") or body.get("error") or "")[:80]
        except ValueError:
            pass
        log.warning("onvo %s rejected: status=%s code=%s",
                    operation, resp.status_code, code)
        raise ProviderError(ONVO, operation, resp.status_code)
    try:
        body = resp.json()
    except ValueError:
        raise ProviderError(ONVO, operation, resp.status_code, kind="malformed") from None
    if not isinstance(body, dict):
        raise ProviderError(ONVO, operation, resp.status_code, kind="malformed")
    return body


def create_customer(cfg: BillingConfig, *, name: str, email: Optional[str]) -> str:
    """A customer at ONVO for this tenant. Returns its id."""
    payload: dict[str, Any] = {"name": (name or "StockAI customer")[:120]}
    if email:
        payload["email"] = email
    body = _request(cfg, "POST", "/v1/customers", "customer", json_body=payload)
    if not valid_id(body.get("id")):
        raise ProviderError(ONVO, "customer", kind="malformed")
    return body["id"]


def create_subscription(cfg: BillingConfig, *, tenant_id: str, customer_id: str,
                        price_id: str) -> dict:
    """An `incomplete` subscription to `price_id` (the Pro or Max monthly
    price), for the payment frame to pay. Returns the raw subscription.

    `metadata.tenant_id` travels with it (ONVO copies it onto every renewal),
    which is one of the ways an event finds its tenant.
    """
    if not valid_id(customer_id) or not valid_id(price_id):
        raise ProviderError(ONVO, "checkout", kind="malformed")
    payload = {
        "customerId": customer_id,
        "paymentBehavior": "allow_incomplete",
        "items": [{"priceId": price_id, "quantity": 1}],
        "description": "StockAI",
        "metadata": {"tenant_id": tenant_id},
    }
    body = _request(cfg, "POST", "/v1/subscriptions", "checkout", json_body=payload)
    if not valid_id(body.get("id")):
        raise ProviderError(ONVO, "checkout", kind="malformed")
    return body


def get_subscription(cfg: BillingConfig, subscription_id: str) -> dict:
    """The subscription as ONVO holds it NOW — the authoritative state."""
    if not valid_id(subscription_id):
        raise ProviderError(ONVO, "subscription", kind="malformed")
    return _request(cfg, "GET", f"/v1/subscriptions/{subscription_id}", "subscription")


def set_cancel_at_period_end(cfg: BillingConfig, subscription_id: str, value: bool) -> dict:
    """Schedule (True) or undo (False) the end of the subscription at the end
    of the paid period. Never an immediate cancellation: the period the
    customer paid for is theirs."""
    if not valid_id(subscription_id):
        raise ProviderError(ONVO, "cancel", kind="malformed")
    return _request(cfg, "POST", f"/v1/subscriptions/{subscription_id}", "cancel",
                    json_body={"cancelAtPeriodEnd": bool(value)})


def parse_ts(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


# ONVO's statuses (active, trialing, past_due, canceled, unpaid, incomplete,
# incomplete_expired) are Stripe's vocabulary; entitlement.py already knows
# every one of them.


def normalize_subscription(obj: dict) -> dict:
    """ONVO's subscription object -> the fields billing stores.

    `ended_at` is ONVO's `endedAt`, NOT `canceledAt`: a subscription cancelled
    outright from ONVO's dashboard keeps `currentPeriodEnd`, and the period
    the customer already paid for stays theirs (entitlement.py: canceled grants
    until ended_at, else current_period_end).
    """
    # Unmapped statuses are stored verbatim; entitlement.py fails closed on them.
    status = str(obj.get("status") or "").lower()
    items = obj.get("items") or []
    first = items[0] if items and isinstance(items[0], dict) else {}
    customer = obj.get("customerId") or ((obj.get("customer") or {}).get("id") or "")
    return {
        "provider_subscription_id": obj.get("id") or "",
        "provider_customer_id": customer or "",
        "status": status or "unknown",
        "plan": first.get("priceId") or "",
        "current_period_end": parse_ts(obj.get("currentPeriodEnd")),
        "cancel_at_period_end": bool(obj.get("cancelAtPeriodEnd")),
        "ended_at": parse_ts(obj.get("endedAt")),
        "tenant_id": ((obj.get("metadata") or {}).get("tenant_id") or ""),
        # When ONVO last changed it: the order key for applying states.
        "updated_at": parse_ts(obj.get("updatedAt")),
    }
