"""Which routes an `sk_live_*` API key may call — decided by rule, not by a list.

The owner's instruction (2026-10-01): every action a person can take inside the
app must also be reachable from a customer's own system. So the public API is
no longer eight hand-picked endpoints; it is every tenant-scoped action, minus
the ones a machine credential must never touch.

How a route's exposure is decided — `exposure(route)`, in this order:

1. **Its tag must be classified.** Every router tag is in exactly one of
   `EXPOSED_TAGS` or `INTERNAL_TAGS`. A tag in neither is refused (fail
   closed) and `test_public_api_surface.py` goes red until somebody decides.
   That is what makes a NEW router's API exposure a deliberate choice.
2. **It must not be on `INTERNAL_ROUTES`**, the per-route exceptions inside an
   otherwise exposed tag (an action that only makes sense for a person).
3. **It must authenticate through `get_current_user`.** An unauthenticated
   route (a signed PDF link, Twilio's inbound webhook) is not something a key
   is presented to.
4. **A key must be able to hold the role it needs.** A key is `read` (acts as
   a viewer) or `write` (acts as an analyst). A route whose guards admit only
   `admin` is not exposed: no key can ever be an admin, so publishing it would
   advertise something that answers 403 to everybody.

The scope a route needs is read off the same guards: if every role guard on it
admits `viewer`, a read key may call it; otherwise it needs a write key.

A new route inside an exposed tag IS exposed by default — the area was already
decided. It still does not slip through unseen: the committed reference
snapshot (`Frontend/src/data/public-api.json`, written by
`backend/scripts/export_public_api.py`) changes, and its staleness test fails
until the snapshot is regenerated and the diff is reviewed.

Enforcement is at runtime in `backend.auth.guards._authenticate_api_key`, which
reads the matched route from the request scope: a key presented to a route that
is not exposed gets `403 api_key_route_not_exposed` before any work and before
the call is metered. `PUBLIC_API_ONLY=true` prunes the app to the same set.
"""
from __future__ import annotations

from dataclasses import dataclass

# ── Tags whose routes a key may call (subject to rules 2–4) ──────────────────
EXPOSED_TAGS: frozenset[str] = frozenset({
    "sessions", "datasets", "bi-datasets", "data-sources", "configuration", "training",
    "planning", "forecasts", "artifacts", "reports", "analyst",
    "documents", "webhooks", "schedule",
    "inventory", "inventory-promotions", "inventory-recommendation-log", "inventory-reversals",
    # Data contract v2: every ingestion as a load with a report, apply and undo (backend/contract/).
    "data-contract",
    # Optional module: procurement intelligence (backend/modules/procurement/).
    "procurement",
    # Purchase decisions scored against what happened (read-only report).
    "inventory-decision-quality",
    "scenarios", "ai-insights", "entitlements", "currency", "timezone",
    "freshness", "alerts",
    # Optional module `quality`: production runs, scrap model, process control.
    "quality",
    # Inventory sync STATUS: profiles, their freshness and run history (reads).
    "inventory-sync-status",
    # Inventory sync CONFIGURATION too (owner, 2026-10-12): the customer's
    # developers wire it up from CI with a write key — the same dry-run gate,
    # brake and audit as the screen; a read key only reads.
    "inventory-sync",
    # Approved purchase orders out to the company's ERP: a cursor feed, import
    # files, and the ERP's own document number written back (a write key).
    "purchase-orders-erp",
    # One endpoint speaking MCP (backend/mcp/): its tools reach this same surface,
    # each operation as a real request carrying the caller's key (2026-11-11).
    "mcp",
    # Optional pricing module (backend/modules/pricing/): reads for viewers, the
    # price log, competitor prices and approvals for analysts. Off for a company
    # that never switched it on (409 module_not_enabled).
    "pricing",
})

# ── Tags a key never reaches, and why ────────────────────────────────────────
INTERNAL_TAGS: dict[str, str] = {
    "accounting": "an accounting connection holds the company's own QuickBooks or Xero authorisation and decides what replaces its stock, costs and suppliers; a person authorises it in the vendor's own screen and previews it on the data screen",
    "commerce": "a store connection holds the company's own store credentials and decides what replaces a sales dataset; a person sets it up on the data screen",
    "modules": "switching an optional module on or off is a company administrator's decision on the settings screen; a key must not change what a company runs",
    "data-cleanup": "a bulk clear of stock or suppliers is a person's decision after a bad upload, confirmed by typing the company's name; a key with write scope must never be able to empty a company",
    "file-drop": "a file-drop source holds the credentials of the company's own SFTP or storage server and decides what replaces a dataset; an administrator sets it up on the screen",
    "sandbox": "a sandbox is minted by an administrator on the screen and hands out a key; a key must never create tenants or credentials",
    "inventory-signal-thresholds": "the traffic-light cut-offs move every recommendation the tenant sees; a person changes them on the rules panel, with its preview",
    "inventory-service-level-classes": "applying a suggested service level rewrites planning values on many SKUs at once; a person reads the suggestion and accepts it class by class",
    "inventory-service-target": "what the service level means (per cycle or fill rate) resizes every safety stock the company plans on; a person chooses it on the inventory settings screen",
    "auth": "login, signup and session tokens: a machine holds a key, it never logs in",
    "mfa": "sign-in security: a key must never read or manage a person's second factor",
    "ip-allowlist": "who may reach the account is an administrator's decision on the screen; a key must never edit it",
    "session-policy": "it sets the sign-in rules of every person of the tenant; a key must never loosen them",
    "scim": "SCIM provisioning, authenticated by the tenant's own SCIM token (backend/scim/); creating and deactivating people is never something an API key does",
    "users": "user and password management belongs to people, not to a credential",
    "preferences": "per-person UI preferences; a key is not a person",
    "learning": "employee training: a person takes a test with their own account and an administrator reads the team's progress; a key is not a person and never takes a test",
    "activity": "a person's own activity feed (/me/activity)",
    "audit": "the tenant's audit trail names its people; an administrator reads it on the screen",
    "audit-stream": "the audit trail names the tenant's people; an administrator manages its export to their SIEM on the screen",
    "roles": "custom roles define who may do what; a key must never edit its own limits",
    "api-keys": "key management: a key must never mint, list or revoke keys",
    "oauth": "the OAuth server for MCP connectors: approving and revoking a connection is a signed-in person's act on /autorizar and the API keys screen, and the register/token/revoke endpoints authenticate the client itself, never with a key or an access token",
    "oauth-metadata": "the OAuth discovery documents at /.well-known/, public and outside /api/v1",
    "service-config": "instance and channel configuration (operators and tenant admins only)",
    "ai-provider": "which AI provider a company pays for, and its key, are an administrator's decision on the settings card; a key must never read or swap them",
    "tenant": "tenant export and deletion",
    "messages": "person-to-person inbox",
    "chats": "a person's own assistant conversations",
    "voice": "voice mode plans steps for the signed-in person's own screen (elements they see, a session they hold) and speaks answers to their questions; a key has no screen to drive and no one to speak to",
    "demo": "onboarding demo seeding for a person exploring the app",
    # Not decided for keys: exposing it would widen the public API, which is
    # the owner's call. Kept internal until somebody asks for it.
    "inventory-payments": "marking a PO's invoice paid/unpaid from the /pedidos screen",
    # Cancelling moves every recommendation for the order's SKUs (its units
    # stop counting as on the way). Internal until the owner decides a machine
    # should be able to do that unattended.
    "inventory-cancellation": "cancelling / reopening a PO from the /pedidos screen",
    # An approval is a person with the authority deciding; a machine key is not
    # that person, and "who approved this" must name one.
    "inventory-approvals": "purchase-order approval rules and decisions belong to the people who hold that authority",
    "approval-links": "public by design: an approver decides a purchase order with the link in the message, no account; the link's 256-bit token is the credential, and a key must never read or decide with it",
    "scheduled-reports": "a recurring report names company recipients and mails company figures; a person defines it under their name, and the unsubscribe link is public by design (its signed token is the credential)",
    # The purchasing autopilot writes (and, in approve mode, approves) orders with
    # nobody looking; who switched that on must be a person on the supplier screen.
    "inventory-autopilot": "an autopilot rule decides which purchase orders are written, and possibly approved, without a person; a person sets it next to its preview",
    "committed-demand": "a commitment is a customer order a person entered; it moves purchase decisions, so it is recorded under a person's name",
    "purchase-budgets": "a budget cap and its overrides are a person's decision about company money, recorded under their name; a key must not set or lift one",
    "supply-contracts": "a blanket contract is a customer agreement a person entered; its releases become commitments that move purchase decisions, so it is recorded under a person's name",
    "recurring-deliveries": "a standing delivery instruction moves purchase decisions, so it is recorded under a person's name",
    "customer-portal": "a private link shows a customer their own commitments; creating or changing one is a person's decision, recorded under their name, and the two token routes are public by design (the link's 256-bit token is the credential)",
    "demand-plans": "a demand plan version is approved by a person with the authority; who approved it must name a person, not a key",
    "spike-edits": "excluding a past spike is a person's judgement about their history, recorded under their name",
    "sku-analogies": "an analogy is a person's judgement that a new product sells like others, recorded under their name",
    "forecast-adjustments": "a forecast adjustment is a person's judgement, recorded under their name and graded per person",
    "consensus": "a consensus adjustment is one function's judgement and its publication a sign-off by a person with the authority; both are recorded under a person's name and graded per function",
    "allocation": "sharing scarce stock among customers is a decision recorded under a person's name; it reserves units for named customers",
    "organization": "subsidiary links and consolidated views belong to a signed-in person; an API key or MCP client never reaches beyond its own tenant",
    "feedback": "a report names the person who read the confirmation step and pressed Send; a key has no such person",
    "trial": "unauthenticated trial signup",
    "supplier-portal": "public by design: a supplier answers a purchase order with the link in the message, no account; the link's 256-bit token is the credential, and a key must never read or write it",
    "inventory-einvoices": "booking a supplier invoice as a reception moves stock and the price history; a person reads the draft and confirms it, under their name",
    "inventory-po-confirmations": "accepting a supplier's proposed date moves an order's expected arrival, so it is a person's decision, recorded under their name",
    "billing": "paying for the plan is a person's decision on the provider's own page; a machine key must never start, open or change a payment",
    "billing-webhook": "Stripe's and PayPal's webhooks (authenticated by the provider's signature, not by key) and the public offer the pricing page reads",
    "inbound-email": "the tenant's private sales-by-e-mail address is a credential, and its allow-list is edited by an administrator on the Datos screen",
    "inbound-webhook": "the mail provider's webhook, authenticated by a shared-secret signature, not by key",
    "internal-render": "service-to-service report rendering for the Rust API, authenticated by an HMAC of the installation secret and mounted outside /api/v1; never a key",
    "whatsapp": "Twilio's inbound webhook, authenticated by signature, not by key",
    "models": "unauthenticated catalogue of model names",
    "health": "load-balancer probe",
}

# ── Per-route exceptions inside an exposed tag ───────────────────────────────
# (method, path without the /api/v1 prefix) → reason.
INTERNAL_ROUTES: dict[tuple[str, str], str] = {
    ("POST", "/inventory/po/{po_log_id}/send-to-me"):
        "mails the signed-in person; a key has no inbox",
    ("POST", "/alerts/read"):
        "marks alerts read for the signed-in person",
    ("GET", "/planning/horizon-need"):
        "a wizard-only preview of what the next launch would train; the launch "
        "response and the session's forecast_cfg carry the same facts",
    ("POST", "/entitlements/upgrade-request"):
        "a person asking to talk to us about limits; it names who to answer",
    ("GET", "/ai/advice"):
        "the purchasing screen's advice panel (2026-11-09); not published to the "
        "API until the owner decides to widen the public surface",
}

API_PREFIX = "/api/v1"

# The role each key scope acts as. The key's `scope` column is generated from
# its `role` with exactly this mapping (backend/db/migrations.py).
SCOPE_ROLE: dict[str, str] = {"read": "viewer", "write": "analyst"}
ROLE_SCOPE: dict[str, str] = {v: k for k, v in SCOPE_ROLE.items()}


@dataclass(frozen=True)
class Exposure:
    exposed: bool
    # 'read' | 'write' when exposed; None otherwise.
    scope: str | None
    # Why not, when not exposed. Empty when exposed.
    reason: str = ""


def _walk(dependant, out: list) -> None:
    for sub in dependant.dependencies:
        out.append(sub.call)
        _walk(sub, out)


def _compute(route) -> Exposure:
    from fastapi.routing import APIRoute
    from backend.auth.guards import get_current_user

    if not isinstance(route, APIRoute):
        return Exposure(False, None, "not an HTTP API route")

    tags = set(route.tags or [])
    internal = sorted(t for t in tags if t in INTERNAL_TAGS)
    if internal:
        return Exposure(False, None, f"internal tag '{internal[0]}': {INTERNAL_TAGS[internal[0]]}")
    if not tags & EXPOSED_TAGS:
        return Exposure(False, None, f"unclassified tag(s) {sorted(tags)}; refused until decided")

    path = route.path[len(API_PREFIX):] if route.path.startswith(API_PREFIX) else route.path
    for method in route.methods or ():
        reason = INTERNAL_ROUTES.get((method.upper(), path))
        if reason:
            return Exposure(False, None, reason)

    calls: list = []
    _walk(route.dependant, calls)
    if get_current_user not in calls:
        return Exposure(False, None, "unauthenticated route")

    # Every role guard on the route must admit the role the key acts as.
    allowed = {"admin", "analyst", "viewer"}
    for call in calls:
        roles = getattr(call, "allowed_roles", None)
        if roles is not None:
            allowed &= set(roles)
    if "viewer" in allowed:
        return Exposure(True, "read")
    if "analyst" in allowed:
        return Exposure(True, "write")
    return Exposure(False, None, "admin only: no API key can hold the admin role")


def exposure(route) -> Exposure:
    """The decision for one route, computed once per route object."""
    if route is None:
        return Exposure(False, None, "no matched route")
    # Memoised ON the route object, not in a dict keyed by id(): the test suite
    # rebuilds the app, and a recycled id() would hand a new route the old
    # route's decision.
    hit = getattr(route, "_stockai_exposure", None)
    if hit is None:
        hit = _compute(route)
        try:
            route._stockai_exposure = hit
        except AttributeError:
            pass
    return hit


def exposed_routes(app) -> list[tuple[str, str, str]]:
    """Every (method, path-without-prefix, scope) a key may call, sorted."""
    out: list[tuple[str, str, str]] = []
    for route in app.routes:
        exp = exposure(route)
        if not exp.exposed:
            continue
        path = route.path[len(API_PREFIX):]
        for method in sorted(route.methods or ()):
            out.append((method.upper(), path, exp.scope or "read"))
    return sorted(out, key=lambda r: (r[1], r[0]))


def public_endpoints(app) -> tuple[tuple[str, str], ...]:
    """(method, path) pairs of the public surface — the shape the old hand list had."""
    return tuple((m, p) for m, p, _s in exposed_routes(app))


def excluded_routes(app) -> list[tuple[str, str, str]]:
    """Every authenticated /api/v1 route a key may NOT call, with the reason."""
    out: list[tuple[str, str, str]] = []
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith(API_PREFIX):
            continue
        exp = exposure(route)
        if exp.exposed:
            continue
        for method in sorted(getattr(route, "methods", None) or ()):
            out.append((method.upper(), path[len(API_PREFIX):], exp.reason))
    return sorted(out, key=lambda r: (r[1], r[0]))
