"""Online payments for the Full plan: Stripe, PayPal and ONVO.

No card data ever reaches this server or the app's JavaScript. Stripe and
PayPal are a redirect to the provider's own page; ONVO (owner's decision,
2026-11-02: ONVO has no hosted page that starts a subscription) is ONVO's own
payment iframe, served from sdk.onvopay.com and embedded in /facturacion, so
the card is typed into ONVO's frame, not ours.

The only thing that ever changes a tenant's tier is provider state this module
verified: a webhook whose signature it checked (Stripe, PayPal), or — for ONVO,
whose webhooks carry only a static shared secret — the subscription read back
from ONVO's API with our own secret key.

    entitlement.py  the ONE pure function: subscription state -> tier
    signatures.py   Stripe-Signature verification (stdlib hmac)
    providers.py    which providers are configured, from the registry
    stripe_api.py   the few Stripe calls, over httpx
    paypal_api.py   the few PayPal calls, over httpx
    onvo_api.py     the few ONVO calls, over httpx
    service.py      persistence: customers, subscriptions, events, the tier
    webhooks.py     event -> provider subscription -> service
"""
