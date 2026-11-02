"""Buying the Pro or Max plan online: status, checkout, manage — and the webhooks.

`POST /billing/checkout` answers a Stripe / PayPal URL the browser is sent to,
or — for ONVO, which has no hosted page that starts a subscription (owner's
decision, 2026-11-02) — the ids ONVO's own payment iframe needs. Either way no
card number, CVC or PayPal password ever reaches this server or the app's
JavaScript: ONVO's card fields live in ONVO's frame, on sdk.onvopay.com. The tier changes ONLY in `backend/billing/service.py`,
reached from a webhook whose signature was verified (or from the hourly sweep
applying what such a webhook already stored).

With no provider configured, `GET /billing/status` says payments are off and
names the variables to set; checkout refuses with `billing_not_configured`; the
app keeps showing the "write to us" dialog. Nothing 500s.

Tags: `billing` (signed-in people) and `billing-webhook` (the providers, and
the public offer the pricing page reads) are both INTERNAL in
`api/public_surface.py`: an API key can never start a payment.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from backend import audit
from backend.auth.guards import (
    CurrentUser, get_current_user, require_admin, require_verified_admin,
)
from backend.billing import (
    onvo_api, paypal_api, providers, service, stripe_api, webhooks,
)
from backend.billing.entitlement import (
    ENTITLED_STATUSES, GRACE_STATUSES, grants_access, purchase_block,
)
from backend.billing.providers import ONVO, PAYPAL, STRIPE, ProviderError
from backend.db.connection import query_one
from backend.entitlements.plans import FREE, LEGACY_TIERS, PRO
from backend.errors import AppError
from backend.schemas.common import ok

log = logging.getLogger(__name__)

router = APIRouter(prefix="/billing", tags=["billing"])
webhook_router = APIRouter(prefix="/billing", tags=["billing-webhook"])

# A provider event is a few kilobytes. Anything past this is not one.
WEBHOOK_MAX_BYTES = 1024 * 1024


def _frontend_base() -> str:
    from backend.service_config.resolver import effective
    return str(effective().frontend_url or "").rstrip("/")


def _tenant(tenant_id: str) -> dict:
    row = query_one(
        "SELECT id, name, tier, tier_source FROM tenants WHERE id = %s", (tenant_id,),
    ) or {"tier": FREE, "tier_source": "manual"}
    # A row the rename migration has not reached yet still says 'paid'.
    row["tier"] = LEGACY_TIERS.get(row.get("tier"), row.get("tier"))
    return row


def _payments(cfg: providers.BillingConfig, *, show_missing: bool) -> dict:
    enabled = cfg.enabled_providers()
    return {
        "enabled": bool(enabled),
        "providers": enabled,
        # Variable NAMES only, never a value — and only to a tenant admin, the
        # person who can ask the operator for them. Same line the capabilities
        # endpoint draws: a viewer learns "off", not which credential is absent.
        "missing": ({p: cfg.missing(p) for p in providers.PROVIDERS}
                    if show_missing else None),
        # Pro's price, under the name it had when Pro was the only plan sold.
        "price_usd_monthly": cfg.price_usd_full if cfg.price_ok else None,
        # Per plan: {"pro": {available, providers, price_usd_monthly}, "max": ...}
        "plans": cfg.plans_offered(),
        "currency": providers.CURRENCY,
    }


def _status(tenant_id: str, *, show_missing: bool = False) -> dict:
    cfg = providers.load()
    now = service.utcnow()
    tenant = _tenant(tenant_id)
    rows = service.subscriptions_for(tenant_id)
    governing = service.governing_subscription(rows, now)
    has_access = any(grants_access(service.state_of(r), now) for r in rows)
    payments = _payments(cfg, show_missing=show_missing)
    block = purchase_block(tenant.get("tier") or FREE, tenant.get("tier_source"),
                           has_access, payments["enabled"])
    manageable = bool(governing) and (
        (governing["provider"] == STRIPE and service.customer_id_for(tenant_id, STRIPE))
        or (governing["provider"] == PAYPAL and governing.get("status") != "approval_pending")
        # ONVO has no portal: managing it is the cancel / resume switch here.
        or (governing["provider"] == ONVO
            and governing.get("status") in ENTITLED_STATUSES | GRACE_STATUSES)
    )
    return {
        "tier": tenant.get("tier") or FREE,
        "tier_source": tenant.get("tier_source") or "manual",
        "payments": payments,
        "can_purchase": block is None,
        "purchase_block": block,
        "subscription": service.describe(governing, now, cfg),
        "can_manage": bool(manageable),
    }


@router.get("/status")
def billing_status(user: CurrentUser = Depends(get_current_user)):
    """Plan, subscription state and whether online payment is available.
    Any signed-in person: a viewer is told when the account is past due too."""
    return ok(_status(user.tenant_id, show_missing=user.role == "admin"))


class CheckoutRequest(BaseModel):
    provider: Literal["stripe", "paypal", "onvo"]
    # Pro unless said otherwise: a client older than Max sends no plan and
    # meant the one plan there was.
    plan: Literal["pro", "max"] = PRO


def _idempotency_key(*parts: str) -> str:
    # Same person, same tenant, same provider, same minute -> same key, so a
    # double click opens one checkout, not two.
    bucket = str(int(time.time() // 60))
    return hashlib.sha256("|".join((*parts, bucket)).encode()).hexdigest()[:48]


def _provider_unavailable(provider: str) -> AppError:
    return AppError(
        "billing_provider_unavailable",
        "The payment provider could not be reached. Nothing was charged; try again.",
        status_code=502, params={"provider": provider},
    )


@router.post("/checkout")
def create_checkout(
    body: CheckoutRequest, request: Request,
    # An admin with a verified address: the receipt and every later notice go
    # to the account, and paying is the account owner's decision. Not the
    # read-only guard: a suspended tenant paying is the way out of suspension.
    user: CurrentUser = Depends(require_verified_admin),
):
    cfg = providers.load()
    if not cfg.is_configured(body.provider):
        raise AppError(
            "billing_provider_not_configured",
            "This payment provider is not configured on this installation.",
            status_code=409,
            params={"provider": body.provider, "missing": cfg.missing(body.provider)},
        )
    if not cfg.plan_available(body.provider, body.plan):
        raise AppError(
            "billing_plan_not_available",
            "This plan cannot be bought online through this provider on this installation.",
            status_code=409, params={"provider": body.provider, "plan": body.plan},
        )
    status_now = _status(user.tenant_id)
    if status_now["purchase_block"]:
        raise AppError(
            status_now["purchase_block"],
            "This account cannot start a checkout right now.",
            status_code=409, params={"tier": status_now["tier"]},
        )
    base = _frontend_base()
    success_url = f"{base}/facturacion?checkout=success&provider={body.provider}&plan={body.plan}"
    cancel_url = f"{base}/facturacion?checkout=cancelled&provider={body.provider}&plan={body.plan}"
    key = _idempotency_key(user.tenant_id, user.user_id, body.provider, body.plan)

    if body.provider == ONVO:
        return ok(_onvo_checkout(cfg, request, user, body.plan))

    try:
        if body.provider == STRIPE:
            who = query_one("SELECT email FROM users WHERE id = %s", (user.user_id,)) or {}
            session = stripe_api.create_checkout_session(
                cfg, tenant_id=user.tenant_id,
                success_url=success_url, cancel_url=cancel_url,
                customer_id=service.customer_id_for(user.tenant_id, STRIPE),
                customer_email=who.get("email"), idempotency_key=key, plan=body.plan,
            )
            url = session["url"]
        else:
            created = paypal_api.create_subscription(
                cfg, tenant_id=user.tenant_id,
                return_url=success_url, cancel_url=cancel_url, request_id=key,
                plan=body.plan,
            )
            # Pending until PayPal's webhook says otherwise; it lets that
            # webhook find this tenant even before the buyer approves.
            service.record_pending_subscription(
                user.tenant_id, PAYPAL, created["id"], cfg.plan_id_for(PAYPAL, body.plan))
            url = created["url"]
    except ProviderError as exc:
        raise _provider_unavailable(exc.provider) from None

    audit.note(request, label=body.provider, after={"provider": body.provider, "plan": body.plan})
    return ok({"provider": body.provider, "plan": body.plan, "url": url})


def _onvo_checkout(cfg: providers.BillingConfig, request: Request, user: CurrentUser,
                   plan: str) -> dict:
    """An `incomplete` ONVO subscription for the payment frame to pay.

    A second click within half an hour pays the SAME subscription — unless
    ONVO says it is no longer waiting for a payment, in which case what ONVO
    says is applied first (it may already be paid: then there is nothing to
    buy and the answer is the usual `billing_subscription_active`).
    """
    tenant_id = user.tenant_id
    price_id = cfg.plan_id_for(ONVO, plan)
    try:
        sub_id = service.recent_pending_subscription(tenant_id, ONVO, price_id)
        if sub_id:
            current = onvo_api.normalize_subscription(onvo_api.get_subscription(cfg, sub_id))
            if current["status"] != "incomplete":
                webhooks.sync_onvo(cfg, sub_id, "checkout", expected_tenant=tenant_id)
                block = _status(tenant_id)["purchase_block"]
                if block:
                    raise AppError(block, "This account cannot start a checkout right now.",
                                   status_code=409)
                sub_id = None
        customer = service.customer_id_for(tenant_id, ONVO)
        if not customer:
            who = query_one("SELECT email FROM users WHERE id = %s", (user.user_id,)) or {}
            customer = onvo_api.create_customer(
                cfg, name=_tenant(tenant_id).get("name") or "", email=who.get("email"))
            if not service.link_customer(tenant_id, ONVO, customer):
                raise ProviderError(ONVO, "customer", kind="malformed")
        if not sub_id:
            created = onvo_api.create_subscription(cfg, tenant_id=tenant_id,
                                                   customer_id=customer, price_id=price_id)
            sub_id = created["id"]
            service.record_pending_subscription(tenant_id, ONVO, sub_id, price_id,
                                                status="incomplete")
    except (ProviderError, webhooks.RetryLater):
        raise _provider_unavailable(ONVO) from None

    audit.note(request, label=ONVO, after={"provider": ONVO, "plan": plan})
    return {
        "provider": ONVO,
        "plan": plan,
        "url": None,
        # Everything ONVO's widget needs, nothing more. The publishable key is
        # public by design: it can only pay a subscription we created.
        "onvo": {
            "public_key": cfg.value("onvo_publishable_key"),
            "subscription_id": sub_id,
            "customer_id": customer,
            "sdk_url": providers.ONVO_SDK_URL,
            "mode": cfg.onvo_mode,
        },
    }


class OnvoSubscriptionRequest(BaseModel):
    subscription_id: str


def _onvo_sync_for(user: CurrentUser, subscription_id: str, trigger: str) -> str:
    cfg = providers.load()
    if not cfg.is_configured(ONVO):
        raise AppError(
            "billing_provider_not_configured",
            "This payment provider is not configured on this installation.",
            status_code=409, params={"provider": ONVO, "missing": cfg.missing(ONVO)},
        )
    try:
        outcome = webhooks.sync_onvo(cfg, subscription_id, trigger,
                                     expected_tenant=user.tenant_id)
    except webhooks.RetryLater:
        raise _provider_unavailable(ONVO) from None
    if outcome in ("ignored_tenant_mismatch", "ignored_no_subscription"):
        raise AppError("billing_no_subscription",
                       "This account has no such subscription.", status_code=404)
    return outcome


@router.post("/onvo/confirm")
def confirm_onvo(
    body: OnvoSubscriptionRequest, request: Request,
    user: CurrentUser = Depends(require_admin),
):
    """The payer is back from ONVO's payment frame: read the subscription from
    ONVO and apply what ONVO says. The browser's word that it paid is never
    the evidence — the status ONVO answers is. Only a subscription this tenant
    opened can be confirmed."""
    outcome = _onvo_sync_for(user, body.subscription_id, "confirm")
    audit.note(request, label=ONVO, after={"outcome": outcome})
    return ok({"outcome": outcome, **_status(user.tenant_id)})


class OnvoCancelRequest(BaseModel):
    # True: end at the end of the paid period. False: keep renewing (undo).
    cancel_at_period_end: bool


@router.post("/onvo/cancel")
def cancel_onvo(
    body: OnvoCancelRequest, request: Request,
    user: CurrentUser = Depends(require_admin),
):
    """ONVO has no customer portal, so this is it: schedule the end of the
    ONVO subscription at the end of the paid period, or undo that. Never an
    immediate cancellation. The tier follows what ONVO then says."""
    cfg = providers.load()
    if not cfg.is_configured(ONVO):
        raise AppError(
            "billing_provider_not_configured",
            "This payment provider is not configured on this installation.",
            status_code=409, params={"provider": ONVO, "missing": cfg.missing(ONVO)},
        )
    now = service.utcnow()
    rows = [r for r in service.subscriptions_for(user.tenant_id)
            if r["provider"] == ONVO
            and r.get("status") in ENTITLED_STATUSES | GRACE_STATUSES]
    governing = service.governing_subscription(rows, now)
    if not governing:
        raise AppError("billing_no_subscription",
                       "This account has no subscription to manage.", status_code=404)
    sub_id = governing["provider_subscription_id"]
    try:
        onvo_api.set_cancel_at_period_end(cfg, sub_id, body.cancel_at_period_end)
    except ProviderError:
        raise _provider_unavailable(ONVO) from None
    outcome = _onvo_sync_for(user, sub_id, "cancel" if body.cancel_at_period_end else "resume")
    audit.note(request, label=ONVO,
               after={"cancel_at_period_end": body.cancel_at_period_end})
    return ok({"outcome": outcome, **_status(user.tenant_id)})


class PortalRequest(BaseModel):
    provider: Optional[Literal["stripe", "paypal", "onvo"]] = None


@router.post("/portal")
def open_portal(
    request: Request, body: Optional[PortalRequest] = None,
    user: CurrentUser = Depends(require_admin),
):
    """Where the subscription is managed or cancelled: Stripe's hosted
    Customer Portal, or the subscriber's own PayPal account page."""
    cfg = providers.load()
    now = service.utcnow()
    rows = service.subscriptions_for(user.tenant_id)
    wanted = body.provider if body else None
    if wanted:
        rows = [r for r in rows if r["provider"] == wanted]
    rows = [r for r in rows if r.get("status") != "approval_pending"]
    governing = service.governing_subscription(rows, now)
    if not governing:
        raise AppError("billing_no_subscription",
                       "This account has no subscription to manage.", status_code=404)
    provider = governing["provider"]
    if not cfg.is_configured(provider):
        raise AppError(
            "billing_provider_not_configured",
            "This payment provider is not configured on this installation.",
            status_code=409, params={"provider": provider, "missing": cfg.missing(provider)},
        )
    if provider == ONVO:
        # No portal at ONVO: the app's own cancel / resume switch manages it.
        raise AppError("billing_manage_in_app",
                       "This subscription is managed from the billing page.",
                       status_code=409, params={"provider": ONVO})
    if provider == STRIPE:
        customer = service.customer_id_for(user.tenant_id, STRIPE)
        if not customer:
            raise AppError("billing_no_subscription",
                           "This account has no subscription to manage.", status_code=404)
        try:
            url = stripe_api.create_portal_session(
                cfg, customer_id=customer, return_url=f"{_frontend_base()}/facturacion")
        except ProviderError as exc:
            raise _provider_unavailable(exc.provider) from None
    else:
        url = cfg.paypal_manage_url
    audit.note(request, label=provider)
    return ok({"provider": provider, "url": url})


# ── Public: what the pricing page may honestly offer ─────────────────────────

@webhook_router.get("/offer")
def billing_offer():
    """Which plans can be bought online on this installation, and at what
    monthly price. Unauthenticated: the landing reads it to decide whether a
    'start Pro' / 'start Max' button would be telling the truth."""
    cfg = providers.load()
    enabled = cfg.enabled_providers()
    return ok({
        "online_checkout": bool(enabled),
        "providers": enabled,
        # Pro's, kept under its old name for clients that read only this.
        "price_usd_monthly": cfg.price_usd_full if (enabled and cfg.price_ok) else None,
        "plans": cfg.plans_offered(),
        "currency": providers.CURRENCY,
    })


# ── Webhooks ──────────────────────────────────────────────────────────────────

async def _read_capped(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > WEBHOOK_MAX_BYTES:
        raise AppError("billing_webhook_too_large", "Payload too large.", status_code=413)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > WEBHOOK_MAX_BYTES:
            raise AppError("billing_webhook_too_large", "Payload too large.", status_code=413)
        chunks.append(chunk)
    return b"".join(chunks)


def _run_webhook(provider: str, fn) -> dict:
    try:
        outcome = fn()
    except webhooks.NotConfigured:
        raise AppError(
            "billing_provider_not_configured",
            "This payment provider is not configured on this installation.",
            status_code=503, params={"provider": provider},
        ) from None
    except webhooks.InvalidWebhook as exc:
        # Forged, stale or tampered: refused before anything was read or
        # written. 400 so the sender knows it was not accepted.
        log.warning("[billing] %s webhook refused: %s", provider, exc.code)
        raise AppError(exc.code, "Webhook refused.", status_code=400,
                       params={"provider": provider}) from None
    except webhooks.RetryLater:
        raise AppError(
            "billing_provider_unavailable",
            "Could not confirm the event with the provider; deliver it again.",
            status_code=503, params={"provider": provider},
        ) from None
    return {"received": True, "outcome": outcome}


@webhook_router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    body = await _read_capped(request)
    signature = request.headers.get("stripe-signature")
    cfg = providers.load()
    # The handler talks to the database and to Stripe synchronously: off the
    # event loop, so one slow provider call never stalls every other request.
    return await run_in_threadpool(
        _run_webhook, STRIPE, lambda: webhooks.handle_stripe(cfg, body, signature))


@webhook_router.post("/paypal/webhook")
async def paypal_webhook(request: Request):
    body = await _read_capped(request)
    cfg = providers.load()
    headers = dict(request.headers)
    return await run_in_threadpool(
        _run_webhook, PAYPAL, lambda: webhooks.handle_paypal(cfg, body, headers))


@webhook_router.post("/onvo/webhook")
async def onvo_webhook(request: Request):
    body = await _read_capped(request)
    secret = request.headers.get("x-webhook-secret")
    cfg = providers.load()
    return await run_in_threadpool(
        _run_webhook, ONVO, lambda: webhooks.handle_onvo(cfg, body, secret))
