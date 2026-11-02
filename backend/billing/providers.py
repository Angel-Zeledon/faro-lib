"""Which payment providers this installation can take money through.

Read from `service_config.resolver.effective()` — never from `settings` — so a
key pasted into /instalacion takes effect without a restart. A provider is ON
only when every one of its fields is present; a half-configured provider is
OFF and says which variables are missing. That is the difference between "the
operator has not set this up" and a checkout button that 500s.

Instance scope only: the money goes to the deployment's owner, never to a
tenant, so there is no tenant override of any of these.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from backend.entitlements.plans import MAX, PAID_TIERS, PRO

STRIPE = "stripe"
PAYPAL = "paypal"
ONVO = "onvo"
PROVIDERS: tuple[str, ...] = (STRIPE, PAYPAL, ONVO)

# Every field a provider needs before it may be offered. The webhook secret /
# id is in the list on purpose: a checkout we could sell but never confirm
# would take the customer's money and leave them on the free plan.
REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    STRIPE: ("stripe_secret_key", "stripe_webhook_secret", "stripe_price_id_full"),
    PAYPAL: ("paypal_client_id", "paypal_client_secret", "paypal_webhook_id",
             "paypal_plan_id_full", "paypal_mode"),
    # ONVO's webhook secret is NOT in this list, unlike the other two. ONVO
    # subscriptions are read back from ONVO's API by the payer's own return
    # (`POST /billing/onvo/confirm`) and by the hourly sweep, so a sale is
    # always confirmed even with no webhook at all; the webhook only makes a
    # renewal or a failure show up sooner. Without its secret the webhook
    # endpoint refuses every delivery.
    ONVO: ("onvo_secret_key", "onvo_publishable_key", "onvo_price_id_full"),
}

# Which configured ID sells which plan, per provider, and the price the app
# shows for it. Pro's fields keep the `_full` names they had when Pro was the
# Full plan, so an installation that already sells it changes nothing. A
# provider is ON when Pro is complete (REQUIRED_FIELDS above); Max is offered
# on top only once its own ID and price are set too.
PLAN_ID_FIELDS: dict[str, dict[str, str]] = {
    PRO: {STRIPE: "stripe_price_id_full", PAYPAL: "paypal_plan_id_full",
          ONVO: "onvo_price_id_full"},
    MAX: {STRIPE: "stripe_price_id_max", PAYPAL: "paypal_plan_id_max",
          ONVO: "onvo_price_id_max"},
}
PLAN_PRICE_FIELDS: dict[str, str] = {
    PRO: "billing_price_usd_full",
    MAX: "billing_price_usd_max",
}

PAYPAL_MODES = ("sandbox", "live")
PAYPAL_API_BASE = {
    "sandbox": "https://api-m.sandbox.paypal.com",
    "live": "https://api-m.paypal.com",
}
# Where a PayPal subscriber manages (or cancels) an automatic payment. PayPal
# has no per-merchant hosted portal like Stripe's, so "manage subscription"
# opens the subscriber's own PayPal account page.
PAYPAL_MANAGE_URL = {
    "sandbox": "https://www.sandbox.paypal.com/myaccount/autopay/",
    "live": "https://www.paypal.com/myaccount/autopay/",
}

STRIPE_API_BASE = "https://api.stripe.com"
ONVO_API_BASE = "https://api.onvopay.com"
# The embedded payment widget (an iframe served from sdk.onvopay.com: the card
# number is typed into ONVO's own frame, never into this app's page). The CSP
# in Frontend/next.config.mjs allows exactly this origin.
ONVO_SDK_URL = "https://sdk.onvopay.com/sdk.js"
# ONVO keys say their mode in their prefix; a key of either kind with any
# other prefix is not an ONVO key.
ONVO_SECRET_PREFIXES = ("onvo_test_secret_key_", "onvo_live_secret_key_")
ONVO_PUBLISHABLE_PREFIXES = ("onvo_test_publishable_key_", "onvo_live_publishable_key_")
CURRENCY = "USD"
HTTP_TIMEOUT_SECONDS = 15.0


class ProviderError(Exception):
    """A provider call that did not give us what we needed.

    Carries the provider, the operation and the HTTP status — never the
    request, the response body or a credential, because this message ends up
    in logs and the request carried a secret key.
    """

    def __init__(self, provider: str, operation: str, status: Optional[int] = None,
                 kind: str = "rejected"):
        self.provider = provider
        self.operation = operation
        self.status = status
        # 'rejected' (an HTTP error), 'unreachable' (network), 'malformed'
        self.kind = kind
        super().__init__(f"{provider} {operation} failed ({kind}, status={status})")


@dataclass(frozen=True)
class BillingConfig:
    stripe_secret_key: str
    stripe_webhook_secret: str
    stripe_price_id_full: str
    paypal_client_id: str
    paypal_client_secret: str
    paypal_webhook_id: str
    paypal_plan_id_full: str
    paypal_mode: str
    price_usd_full: float
    stripe_price_id_max: str = ""
    paypal_plan_id_max: str = ""
    price_usd_max: float = 0.0
    onvo_secret_key: str = ""
    onvo_publishable_key: str = ""
    onvo_webhook_secret: str = ""
    onvo_price_id_full: str = ""
    onvo_price_id_max: str = ""

    def value(self, field: str) -> str:
        return str(getattr(self, field) or "").strip()

    def missing(self, provider: str) -> list[str]:
        """The ENVIRONMENT variable names this provider still lacks.

        Names, never values: they are shown to the tenant's admin so they can
        tell the operator what to configure, and a name discloses nothing.
        """
        from backend.service_config.registry import all_fields
        registry = all_fields()
        out = []
        for field in REQUIRED_FIELDS[provider]:
            raw = self.value(field)
            if not raw or (field == "paypal_mode" and raw.lower() not in PAYPAL_MODES):
                out.append(registry[field].env)
            elif field == "onvo_secret_key" and not raw.startswith(ONVO_SECRET_PREFIXES):
                out.append(registry[field].env)
            elif (field == "onvo_publishable_key"
                  and not raw.startswith(ONVO_PUBLISHABLE_PREFIXES)):
                out.append(registry[field].env)
        if provider == ONVO and not out and self.onvo_mode_mismatch:
            # A test secret with a live publishable key (or the reverse) makes
            # a subscription the widget cannot pay: both keys are named.
            out.extend([registry["onvo_secret_key"].env,
                        registry["onvo_publishable_key"].env])
        if not self.price_ok:
            out.append(registry["billing_price_usd_full"].env)
        return out

    @property
    def price_ok(self) -> bool:
        try:
            return float(self.price_usd_full) > 0
        except (TypeError, ValueError):
            return False

    def is_configured(self, provider: str) -> bool:
        return provider in REQUIRED_FIELDS and not self.missing(provider)

    def enabled_providers(self) -> list[str]:
        return [p for p in PROVIDERS if self.is_configured(p)]

    def price_for(self, plan: str) -> Optional[float]:
        """The monthly price the app shows for `plan`, or None when unset."""
        raw = self.price_usd_full if plan == PRO else self.price_usd_max if plan == MAX else 0
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    def plan_id_for(self, provider: str, plan: str) -> str:
        """The provider's price / plan ID that sells `plan` ('' when unset)."""
        return self.value(PLAN_ID_FIELDS.get(plan, {}).get(provider, ""))

    def plan_available(self, provider: str, plan: str) -> bool:
        """Whether `plan` can be bought through `provider` right now."""
        return (plan in PAID_TIERS and self.is_configured(provider)
                and bool(self.plan_id_for(provider, plan))
                and self.price_for(plan) is not None)

    def plans_offered(self) -> dict[str, dict]:
        """{plan: {available, providers, price_usd_monthly}} for Pro and Max."""
        out = {}
        for plan in PAID_TIERS:
            via = [p for p in PROVIDERS if self.plan_available(p, plan)]
            out[plan] = {
                "available": bool(via),
                "providers": via,
                "price_usd_monthly": self.price_for(plan) if via else None,
            }
        return out

    def tier_for_plan_id(self, provider: str, plan_id: Optional[str]) -> str:
        """The tier a subscription on `plan_id` buys.

        Max only on an exact match with the configured Max ID; anything else —
        Pro's ID, the placeholder 'full' a pending row is stored with, an ID
        that was rotated since — is Pro. A wrong ID can cost a customer the
        bigger plan until somebody looks; it can never hand the bigger plan
        to somebody who paid for the smaller one.
        """
        max_id = self.plan_id_for(provider, MAX)
        if max_id and (plan_id or "").strip() == max_id:
            return MAX
        return PRO

    @property
    def onvo_mode(self) -> str:
        """'test' or 'live', from the secret key's prefix ('' when unknown)."""
        key = self.value("onvo_secret_key")
        if key.startswith("onvo_test_"):
            return "test"
        if key.startswith("onvo_live_"):
            return "live"
        return ""

    @property
    def onvo_mode_mismatch(self) -> bool:
        secret, public = self.value("onvo_secret_key"), self.value("onvo_publishable_key")
        if not secret or not public:
            return False
        return secret.startswith("onvo_test_") != public.startswith("onvo_test_")

    @property
    def paypal_api_base(self) -> str:
        return PAYPAL_API_BASE.get(self.value("paypal_mode").lower(), PAYPAL_API_BASE["sandbox"])

    @property
    def paypal_manage_url(self) -> str:
        return PAYPAL_MANAGE_URL.get(self.value("paypal_mode").lower(), PAYPAL_MANAGE_URL["sandbox"])


def load(cfg: Optional[object] = None) -> BillingConfig:
    """The billing configuration in effect for the instance."""
    if cfg is None:
        from backend.service_config.resolver import effective
        cfg = effective()
    def _price(field: str) -> float:
        try:
            return float(getattr(cfg, field, 0) or 0)
        except (TypeError, ValueError):
            return 0.0
    return BillingConfig(
        stripe_secret_key=getattr(cfg, "stripe_secret_key") or "",
        stripe_webhook_secret=getattr(cfg, "stripe_webhook_secret") or "",
        stripe_price_id_full=getattr(cfg, "stripe_price_id_full") or "",
        paypal_client_id=getattr(cfg, "paypal_client_id") or "",
        paypal_client_secret=getattr(cfg, "paypal_client_secret") or "",
        paypal_webhook_id=getattr(cfg, "paypal_webhook_id") or "",
        paypal_plan_id_full=getattr(cfg, "paypal_plan_id_full") or "",
        paypal_mode=getattr(cfg, "paypal_mode") or "",
        price_usd_full=_price("billing_price_usd_full"),
        stripe_price_id_max=getattr(cfg, "stripe_price_id_max", "") or "",
        paypal_plan_id_max=getattr(cfg, "paypal_plan_id_max", "") or "",
        price_usd_max=_price("billing_price_usd_max"),
        onvo_secret_key=getattr(cfg, "onvo_secret_key", "") or "",
        onvo_publishable_key=getattr(cfg, "onvo_publishable_key", "") or "",
        onvo_webhook_secret=getattr(cfg, "onvo_webhook_secret", "") or "",
        onvo_price_id_full=getattr(cfg, "onvo_price_id_full", "") or "",
        onvo_price_id_max=getattr(cfg, "onvo_price_id_max", "") or "",
    )
