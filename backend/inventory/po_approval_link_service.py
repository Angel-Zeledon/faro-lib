"""Decision links for purchase-order approvals: the database side the PYTHON
paths need (schema in `po_approval_link_migrations.py`).

An approver who is not looking at the app gets a message (email, and WhatsApp
where a verified number and a working channel exist) carrying a link. The link
opens a small confirmation page; approving or rejecting there is an explicit
POST, never a GET, so a mail scanner that prefetches the URL decides nothing.

Where the pieces live (docs/rust-migration.md, "Approve or reject from a
message"):

* Issuing at REQUEST time and revoking at DECISION time are here, as are the
  public page and its decision endpoint (`backend/api/v1/approval_links.py`)
  and the resend / revoke routes (`backend/api/v1/po_approvals.py`); all of
  them were Rust-only until the port back to Python. A message decision goes
  through the same rules as the app: `po_approval_service.decide` with a
  `link_id`, which also spends the link inside the decision's transaction.

What a link is (the whole security model, in one place):

* 256 random bits (`po_confirmation_core.new_token`), only the SHA-256 hash is
  stored, compared in constant time; a malformed string never reaches the table;
* bound to ONE approver, ONE approval request (and so one order) and the scope
  `decide`; it cannot be replayed on another order, tenant or person;
* single use: deciding consumes it, and a decision (by anybody, in the app or
  by message) revokes every other open link of that request;
* expires after `LINK_TTL_HOURS`; re-sending rotates the token (the earlier one
  stops working) and never reopens a link that was already used;
* a used, expired, revoked, unknown or malformed link all answer the same
  neutral 404, so nobody can tell those cases apart or probe for orders.

With `APPROVAL_LINKS_ENABLED` off (the default) nothing here ever runs and an
approval request is exactly what it was before.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from backend.config import settings
from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.inventory import po_confirmation_core as core

log = logging.getLogger(__name__)

# How long an approver has to act on a message. Long enough for a weekend, short
# enough that a forwarded or leaked message stops being a credential.
LINK_TTL_HOURS = 72

CHANNELS = ("email", "whatsapp")


def enabled() -> bool:
    return bool(settings.approval_links_enabled)


def decision_url(token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}/aprobar/{token}"


def _whatsapp_numbers(tenant_id: str, approver_ids: list[str]) -> dict[str, str]:
    """approver id -> number, only when a message can actually go out: the
    tenant's channel is configured, its plan includes the WhatsApp bot (the
    existing gate; this adds none) and the number is the person's VERIFIED one.
    An unverified number may belong to somebody else; a link is a credential."""
    if not approver_ids:
        return {}
    from backend.entitlements.service import tenant_has_feature
    from backend.notifications import whatsapp as wa
    if not wa.is_configured(tenant_id) or not tenant_has_feature(tenant_id, "whatsapp_bot"):
        return {}
    rows = query(
        """SELECT id, whatsapp_number FROM users
            WHERE tenant_id = %s AND id = ANY(%s)
              AND COALESCE(TRIM(whatsapp_number), '') <> ''
              AND whatsapp_verified_at IS NOT NULL""",
        (tenant_id, approver_ids))
    return {r["id"]: r["whatsapp_number"].strip() for r in rows}


def issue_links(tenant_id: str, po_log_id: str, approval_id: str, approvers: list[dict],
                *, created_by: str) -> list[dict]:
    """Create (or rotate) the links of one approval request.

    One per approver per channel. Returns one dict per link that now carries a
    usable token: `{link_id, approver_id, channel, token, recipient}`. The raw
    token exists only in this return value. A link already USED is left alone
    (no row comes back for it): a decision was taken with it.
    """
    numbers = _whatsapp_numbers(tenant_id, [a["id"] for a in approvers])
    out: list[dict] = []
    for a in approvers:
        wanted = [("email", a.get("email") or "")]
        if a["id"] in numbers:
            wanted.append(("whatsapp", numbers[a["id"]]))
        for channel, recipient in wanted:
            token = core.new_token()
            rows = query(
                """INSERT INTO po_approval_links
                       (tenant_id, po_log_id, approval_id, approver_id, token_hash, channel,
                        expires_at, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, NOW() + make_interval(hours => %s), %s)
                   ON CONFLICT (approval_id, approver_id, channel) DO UPDATE
                      SET token_hash = EXCLUDED.token_hash, issued_at = NOW(),
                          expires_at = EXCLUDED.expires_at, revoked_at = NULL,
                          revoked_by = NULL, revoked_reason = NULL
                    WHERE po_approval_links.used_at IS NULL
                RETURNING id""",
                (tenant_id, po_log_id, approval_id, a["id"], core.hash_token(token), channel,
                 LINK_TTL_HOURS, created_by))
            if rows:
                out.append({"link_id": rows[0]["id"], "approver_id": a["id"], "channel": channel,
                            "token": token, "recipient": recipient})
    return out


def queue_whatsapp_links(tenant_id: str, po_log_id: str, amount: Optional[float], issued: list[dict],
                         *, created_by: str) -> int:
    """Hand the WhatsApp links to the outbox: ONLY the link message, no
    free-text commands. Returns how many were queued."""
    from backend.notifications import outbox
    queued = 0
    for i in issued:
        if i["channel"] != "whatsapp":
            continue
        key = f"po_approval_link:{i['link_id']}:{core.hash_token(i['token'])[:12]}"
        mid = outbox.enqueue(
            tenant_id, "whatsapp", "po_approval_link", i["recipient"],
            {"po_log_id": po_log_id, "amount": amount, "decision_token": i["token"],
             "approver_id": i["approver_id"]},
            created_by=created_by, dedupe_key=key,
            ttl_seconds=LINK_TTL_HOURS * 3600)
        if mid:
            queued += 1
    return queued


def revoke_open(tenant_id: str, approval_id: str, *, reason: str,
                by: Optional[str] = None, conn: Optional[Any] = None) -> int:
    """Kill every link of this request that was not used yet. Returns how many.
    `reason` is a code (`decided`, `revoked`), stored for the trail."""
    rows = query(
        """UPDATE po_approval_links
              SET revoked_at = NOW(), revoked_by = %s, revoked_reason = %s
            WHERE tenant_id = %s AND approval_id = %s
              AND used_at IS NULL AND revoked_at IS NULL
        RETURNING id""",
        (by, reason, tenant_id, approval_id), conn=conn)
    return len(rows)


# ── The public door: a token to the one request it may act on ────────────────

MAX_COMMENT_LENGTH = 500
MAX_BODY_BYTES = 8 * 1024
# Lines shown on the page. A longer order says how many it has.
MAX_LINES_SHOWN = 50

# (max requests, window seconds). Generous for a person on a phone, hopeless
# for a script: reading the page a few times, deciding once or twice.
READ_PER_ADDRESS = (120, 600)
READ_PER_LINK = (60, 600)
WRITE_PER_ADDRESS = (20, 600)
WRITE_PER_LINK = (10, 600)
# Re-sending the links of one order: not a way to mail somebody over and over.
ISSUE_PER_ORDER = (5, 3600)


def not_found() -> AppError:
    """The one answer for every bad link. Same status, code and text whether the
    token is malformed, unknown, used, revoked, expired, or its order, request
    or approver is no longer in a state to decide."""
    return AppError("approval_link_not_found", "This link is not valid or is no longer available",
                    status_code=404)


def _invalid_request(field: str) -> AppError:
    return AppError("approval_link_invalid_request", "The request could not be accepted",
                    status_code=422, params={"field": field})


def _too_many() -> AppError:
    return AppError("too_many_attempts", "Too many attempts. Please try again later.", status_code=429)


def rate_allows(key: str, max_events: int, window_secs: int) -> bool:
    """At most `max_events` with this key in the window, counted and recorded
    under a per-key advisory lock. FAILS CLOSED: a public credential door that
    cannot count is refused (the exception propagates as a 500), not left open
    the way the in-memory fallback of the login limiter would."""
    with transaction() as conn:
        query("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"ratelimit:{key}",), conn=conn)
        query("DELETE FROM auth_rate_events WHERE key = %s AND created_at < NOW() - make_interval(secs => %s)",
              (key, float(window_secs)), conn=conn)
        n = query("SELECT COUNT(*) AS n FROM auth_rate_events WHERE key = %s", (key,), conn=conn)[0]["n"]
        allowed = int(n) < max_events
        if allowed:
            query("INSERT INTO auth_rate_events (key) VALUES (%s)", (key,), conn=conn)
    return allowed


def limit(address: str, token: str, *, write: bool) -> None:
    """Per address AND per link, counted for every request whether or not the
    link is valid, so the 429 reveals nothing either. The link key is a digest,
    never the token: rate rows must not become a second copy of the credential."""
    if settings.testing_mode:
        return
    kind = "write" if write else "read"
    per_address, per_link = ((WRITE_PER_ADDRESS, WRITE_PER_LINK) if write
                             else (READ_PER_ADDRESS, READ_PER_LINK))
    if not rate_allows(f"approval_link:{kind}:ip:{address}", *per_address):
        raise _too_many()
    if core.token_is_wellformed(token):
        if not rate_allows(f"approval_link:{kind}:link:{core.hash_token(token)[:24]}", *per_link):
            raise _too_many()


def _eligible_approver(tenant_id: str, user_id: str, po_log_id: str):
    """(CurrentUser, display name) when THIS user may decide approvals right now,
    else None. The one place a link's authority is bounded: a link cannot be
    wider than the person's own standing."""
    from fastapi import HTTPException
    from backend.auth import warehouse_scope as wscope
    from backend.auth.guards import CurrentUser
    from backend.entitlements.guards import require_active_analyst
    from backend.inventory import po_approver
    row = query_one(
        f"""SELECT u.id, u.email, u.full_name, u.role, u.email_verified FROM users u
            WHERE u.id = %s AND u.tenant_id = %s AND {po_approver.APPROVER_SQL}""",
        (user_id, tenant_id))
    if row is None:
        return None
    user = CurrentUser(row["id"], tenant_id, row["role"], bool(row["email_verified"]), None)
    # The same two checks the in-app route runs before it decides: the trial
    # read-only rule and the warehouse scope of the order. A refusal is the
    # neutral not-found: nothing about the order is shown to somebody who could
    # not act on it.
    try:
        require_active_analyst(user)
        wscope.require_po_in_scope(user, po_log_id)
    except (AppError, HTTPException):
        # An expired trial (HTTPException) or a warehouse outside the scope.
        return None
    from backend.inventory import po_approval_service as approvals
    return user, approvals._name_of(row)


def resolve(token: str) -> dict:
    """The link, the request and the approver behind a token, or the neutral
    not-found. Reads only."""
    from backend.inventory import po_approval_service as approvals
    if not enabled() or not core.token_is_wellformed(token):
        raise not_found()
    row = query_one(
        """SELECT id, tenant_id, po_log_id, approval_id, approver_id, scope, token_hash, expires_at,
                  (expires_at > NOW()) AS live, used_at IS NOT NULL AS used,
                  revoked_at IS NOT NULL AS revoked
             FROM po_approval_links WHERE token_hash = %s""", (core.hash_token(token),))
    if (row is None or not core.verify_token(token, row["token_hash"]) or row["scope"] != "decide"
            or not row["live"] or row["used"] or row["revoked"]):
        raise not_found()
    tenant, po_log_id = row["tenant_id"], row["po_log_id"]
    # The request must still be open, and be the one this link was made for.
    # A chained request (cost-center approval chain) is decided level by level
    # in the app; deciding one here would flip the WHOLE chain to approved in
    # one click, so such a request is not decidable from a link.
    approval = query_one(
        """SELECT amount, requested_by, requested_at, request_note FROM po_approvals
            WHERE id = %s AND tenant_id = %s AND po_log_id = %s AND status = 'requested'
              AND chain_levels IS NULL""", (row["approval_id"], tenant, po_log_id))
    if approval is None:
        raise not_found()
    # An order cancelled after the request is not decided from a message.
    order = query_one("SELECT cancelled_at IS NOT NULL AS cancelled FROM inventory_po_log "
                      "WHERE id = %s AND tenant_id = %s", (po_log_id, tenant))
    if order is None or order["cancelled"]:
        raise not_found()
    eligible = _eligible_approver(tenant, row["approver_id"], po_log_id)
    if eligible is None:
        raise not_found()
    user, approver_name = eligible
    return {"link_id": row["id"], "user": user, "approver_name": approver_name,
            "po": approvals._get_po(tenant, po_log_id), "approval": approval,
            "expires_at": row["expires_at"]}


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def view_data(r: dict) -> dict:
    """What the approver may read. A WHITELIST: each field below is chosen,
    nothing is copied from the order wholesale, so a column added to the order
    tables tomorrow cannot leak through here. The money is the order's TOTAL
    (the thing being decided) and nothing finer: no unit cost, no line value, no
    stock, no margin."""
    from backend.api.v1.currency import currency_of
    from backend.inventory import po_approval_service as approvals
    from backend.inventory.roi_service import format_po_number
    tenant, po, approval = r["user"].tenant_id, r["po"], r["approval"]
    lines = query(
        """SELECT sku, display_name, supplier, final_qty FROM inventory_po_items
            WHERE po_log_id = %s AND tenant_id = %s AND status IN ('approved', 'modified')
            ORDER BY supplier NULLS LAST, sku""", (po["id"], tenant))
    suppliers: list[str] = []
    shown: list[dict] = []
    for line in lines:
        name = (line["supplier"] or "").strip()
        if name and name not in suppliers:
            suppliers.append(name)
        if len(shown) < MAX_LINES_SHOWN:
            shown.append({"sku": line["sku"], "name": line["display_name"] or line["sku"],
                          "quantity": float(line["final_qty"] or 0), "supplier": line["supplier"]})
    requester = query_one("SELECT full_name, email FROM users WHERE id = %s AND tenant_id = %s",
                          (approval["requested_by"], tenant))
    buyer = query_one("SELECT name FROM tenants WHERE id = %s", (tenant,))
    # The request's own amount is what the in-app panel shows the approver; the
    # self-approval rule is the same function the decision applies.
    req = approvals.requirement(tenant, po)
    can_approve = (approval["requested_by"] != r["user"].user_id
                   or approvals.may_self_approve(approval["amount"], req))
    return {
        "reference": format_po_number(po.get("po_number"), po["id"]),
        "buyer": buyer["name"] if buyer else None,
        "amount": approvals.shown_amount(approval["amount"], req),
        "currency": currency_of(tenant),
        "requested_by_name": approvals._name_of(requester),
        "requested_at": _iso(approval["requested_at"]),
        "note": approval["request_note"],
        "warehouse": po.get("destination_warehouse"),
        "suppliers": suppliers,
        "line_count": len(lines),
        "lines": shown,
        "can_approve": can_approve,
        "can_reject": True,
        "approver_name": r["approver_name"],
        "expires_at": _iso(r["expires_at"]),
        "comment_max": MAX_COMMENT_LENGTH,
    }


def view(token: str) -> dict:
    """The page's data. Reads only: it writes no row (not even "viewed")."""
    return view_data(resolve(token))


def parse_decision(raw: bytes) -> tuple[str, Optional[str]]:
    """`{decision: 'approved'|'rejected', comment?: string|null}`, nothing else."""
    import json
    if len(raw) > MAX_BODY_BYTES:
        raise AppError("approval_link_body_too_large", "The answer is too large", status_code=413,
                       params={"max_kb": MAX_BODY_BYTES // 1024})
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise _invalid_request("body") from None
    if not isinstance(body, dict):
        raise _invalid_request("body")
    decision = body.get("decision")
    if decision not in ("approved", "rejected"):
        raise _invalid_request("decision")
    comment = body.get("comment")
    if comment is not None and (not isinstance(comment, str) or len(comment) > MAX_COMMENT_LENGTH):
        raise _invalid_request("comment")
    return decision, comment


def decide_with_token(token: str, raw: bytes) -> dict:
    """Resolve the link, validate the body, decide through the in-app path with
    the link spent in the same transaction. Returns what the page shows plus
    `decider`/`outcome`, which the route needs for the audit event."""
    from backend.inventory import po_approval_service as approvals
    from backend.inventory.roi_service import format_po_number
    r = resolve(token)
    decision, comment = parse_decision(raw)
    user, po = r["user"], r["po"]
    try:
        result = approvals.decide(user.tenant_id, po["id"], user.user_id, decision, comment,
                                  link_id=r["link_id"])
    except AppError as exc:
        # A request that is no longer open is, for this link, a used link.
        if exc.code in ("po_approval_already_decided", "po_approval_not_requested", "po_not_found"):
            raise not_found() from None
        raise
    return {"decided": True, "decision": decision,
            "reference": format_po_number(po.get("po_number"), po["id"]),
            "decider": user, "outcome": result}


# ── Internal: issue and revoke ───────────────────────────────────────────────

def _open_request(tenant_id: str, po_log_id: str) -> dict:
    row = query_one(
        """SELECT id, amount, requested_by, chain_levels IS NOT NULL AS chained
             FROM po_approvals WHERE po_log_id = %s AND tenant_id = %s AND status = 'requested'""",
        (po_log_id, tenant_id))
    if row is None:
        raise AppError("po_approval_not_requested", "Nobody has asked for approval on this order",
                       status_code=409)
    if row["chained"]:
        # No links for a chained request: see `resolve`.
        raise AppError("approval_links_chain_unsupported",
                       "An order on an approval chain is decided level by level in the app",
                       status_code=409)
    return row


def issue_for_order(tenant_id: str, user_id: str, po_log_id: str) -> dict:
    """Rotate and queue the links of the open request of one order. "Queued",
    not "sent": the worker's outbox drain delivers."""
    from backend.activity.events import record_event
    from backend.inventory import po_approval_service as approvals
    from backend.inventory.roi_service import format_po_number
    from backend.notifications import outbox
    if not enabled():
        raise AppError("approval_links_disabled",
                       "Decision links are not enabled on this installation", status_code=409)
    po = approvals._get_po(tenant_id, po_log_id)
    open_request = _open_request(tenant_id, po_log_id)
    amount = approvals.shown_amount(open_request["amount"], approvals.requirement(tenant_id, po))
    if not settings.testing_mode and not rate_allows(
            f"approval_link:issue:{po_log_id}", *ISSUE_PER_ORDER):
        raise _too_many()
    # The people who may decide this request, never the person who asked (they
    # know it is theirs, and have the app): the same set the request mail goes to.
    recipients = [a for a in approvals.list_approvers(tenant_id)
                  if a["id"] != open_request["requested_by"]]
    issued = issue_links(tenant_id, po_log_id, open_request["id"], recipients, created_by=user_id)
    queued = {"email": 0, "whatsapp": 0}
    for i in issued:
        key = f"po_approval_link:{i['link_id']}:{core.hash_token(i['token'])[:12]}"
        if i["channel"] == "email":
            kind, params = "po_approval_request", {
                "po_log_id": po_log_id, "amount": amount, "approver_id": i["approver_id"],
                "requester_id": open_request["requested_by"], "decision_token": i["token"]}
        else:
            kind, params = "po_approval_link", {
                "po_log_id": po_log_id, "amount": amount, "decision_token": i["token"],
                "approver_id": i["approver_id"]}
        if outbox.enqueue(tenant_id, i["channel"], kind, i["recipient"], params, created_by=user_id,
                          dedupe_key=key, ttl_seconds=LINK_TTL_HOURS * 3600):
            queued[i["channel"]] += 1
    if issued:
        record_event(tenant_id, user_id, "purchase.approval_links_sent", resource=po_log_id,
                     details={"reference": format_po_number(po.get("po_number"), po_log_id),
                              "count": len(issued)})
    return {"po_log_id": po_log_id, "approvers": len(recipients), "links": len(issued),
            "queued": queued}


def revoke_for_order(tenant_id: str, user_id: str, po_log_id: str) -> dict:
    """Kill every open link of one order. Idempotent: no open request, or no
    open link, is "0 revoked", not an error."""
    from backend.activity.events import record_event
    from backend.inventory import po_approval_service as approvals
    from backend.inventory.roi_service import format_po_number
    po = approvals._get_po(tenant_id, po_log_id)
    rows = query(
        """UPDATE po_approval_links SET revoked_at = NOW(), revoked_by = %s, revoked_reason = 'revoked'
            WHERE tenant_id = %s AND po_log_id = %s AND used_at IS NULL AND revoked_at IS NULL
        RETURNING id""", (user_id, tenant_id, po_log_id))
    if rows:
        record_event(tenant_id, user_id, "purchase.approval_links_revoked", resource=po_log_id,
                     details={"reference": format_po_number(po.get("po_number"), po_log_id),
                              "count": len(rows)})
    return {"po_log_id": po_log_id, "revoked": len(rows)}
