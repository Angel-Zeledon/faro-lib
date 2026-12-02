"""The customer portal: a private, read-only link where a corporate customer
sees ONLY their own commitments (schema: `customer_portal_migrations.py`).

It is the mirror of the supplier confirmation link (`api/v1/supplier_portal.py`,
`po_confirmation_core.py`) and keeps its security model:

* the token is 256 random bits and only its SHA-256 is stored;
* every bad link (malformed, unknown, revoked, expired) answers the one
  identical 404, so links cannot be probed;
* the body is capped before it is parsed and every field is bounded;
* what the customer can see is a whitelist built in `public_commitment`: SKU,
  its display name, quantity, requested date, status and, only when the link has
  `share_dates` and the tenant set one, a promised date. Never stock, cost,
  probability, notes, warehouses, other customers, verdicts or suppliers.

A customer's answer is an append-only event; it never edits a commitment.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.activity.events import record_event
from backend.config import settings
from backend.db.connection import query, query_one
from backend.errors import AppError
from backend.inventory import po_confirmation_core as core

log = logging.getLogger(__name__)

# ── Public page: the whitelists ──────────────────────────────────────────────

# The only keys a commitment has on the public page. A test pins this list:
# adding a field to the page means editing it on purpose.
PUBLIC_COMMITMENT_KEYS = ("id", "sku", "description", "quantity", "requested_date", "status",
                          "promised_date", "my_response")
# The only top-level keys of the public page.
PUBLIC_PAGE_KEYS = ("company", "customer", "language", "share_dates", "expires_at", "commitments")

MAX_COMMITMENTS = 500
MAX_BODY_BYTES = 16 * 1024
MAX_COMMENT_CHARS = 500
# Answers one link may file about one commitment before it is refused.
MAX_EVENTS_PER_COMMITMENT = 20

MAX_CUSTOMER_LENGTH = 200
DEFAULT_EXPIRES_DAYS = 90
MAX_EXPIRES_DAYS = 365
REOPEN_DAYS = 30
# A tenant-wide safety cap on stored links, not a plan gate.
MAX_LINKS_PER_TENANT = 500


def unavailable() -> AppError:
    """The one answer for every bad link."""
    return AppError("customer_portal_unavailable", "This link is not valid", status_code=404)


def link_not_found() -> AppError:
    return AppError("customer_portal_link_not_found", "Customer portal link not found",
                    status_code=404)


def commitment_not_found() -> AppError:
    return AppError("customer_portal_commitment_not_found", "That commitment is not on this page",
                    status_code=404)


def public_commitment(c: dict, share_dates: bool, my_response: Optional[str]) -> dict:
    """One commitment row as the customer sees it. `promised_date` appears only
    when the link shares dates AND the tenant set one."""
    out: dict[str, Any] = {
        "id": c["id"], "sku": c["sku"], "description": c["description"],
        "quantity": float(c["quantity"]), "requested_date": c["delivery_date"].isoformat(),
        "status": c["status"],
    }
    if share_dates and c["promised_date"] is not None:
        out["promised_date"] = c["promised_date"].isoformat()
    out["my_response"] = my_response
    return out


def commitments_of(tenant_id: str, customer_key: str) -> list[dict]:
    """A customer's commitments: matched on the lower-cased, trimmed name (the
    database folds both sides), withdrawn contract rows left out. The display
    name comes from the stock table (one row per warehouse, so ONE name is
    picked, never a join that would repeat the commitment); no other column of
    it is read."""
    return query(
        """SELECT c.id, c.sku, COALESCE(s.name, c.sku) AS description,
                  c.quantity, c.delivery_date, c.status, p.promised_date
             FROM committed_demand c
             LEFT JOIN LATERAL (
                  SELECT btrim(s.display_name) AS name FROM inventory_stock s
                   WHERE s.tenant_id = c.tenant_id AND s.sku = c.sku AND btrim(s.display_name) <> ''
                   ORDER BY s.warehouse LIMIT 1) s ON TRUE
             LEFT JOIN customer_portal_promised_dates p ON p.commitment_id = c.id
            WHERE c.tenant_id = %s AND lower(btrim(c.customer)) = %s AND c.contract_withdrawn_at IS NULL
            ORDER BY c.delivery_date, c.sku, c.id
            LIMIT %s""", (tenant_id, customer_key, MAX_COMMITMENTS))


def latest_responses(link_id: str) -> dict[str, dict]:
    """The latest response of one link per commitment."""
    rows = query(
        """SELECT DISTINCT ON (commitment_id) commitment_id, response, comment, created_at
             FROM customer_portal_events WHERE link_id = %s
            ORDER BY commitment_id, created_at DESC, id DESC""", (link_id,))
    return {r["commitment_id"]: r for r in rows}


# ── Public routes ────────────────────────────────────────────────────────────

def resolve(presented: str) -> Optional[dict]:
    """Look a presented token up by the hash of it, then compare in constant
    time. Malformed, unknown, revoked and expired are all `None`. A malformed
    token takes the same path (it is hashed and looked up, and simply matches
    nothing); an over-long one is replaced by a fixed string so nobody can make
    the server hash megabytes."""
    wellformed = core.token_is_wellformed(presented)
    hashed = core.hash_token(presented if len(presented) <= 128 else "overlong")
    row = query_one(
        """SELECT id, tenant_id, customer, customer_key, token_hash, language, share_dates,
                  expires_at, created_by, (revoked_at IS NULL AND expires_at > NOW()) AS usable
             FROM customer_portal_links WHERE token_hash = %s""", (hashed,))
    if row is None:
        return None
    if not wellformed or not row["usable"] or not hmac.compare_digest(
            row["token_hash"].encode(), hashed.encode()):
        return None
    return row


def public_view(token: str) -> dict:
    link = resolve(token)
    if link is None:
        raise unavailable()
    # Best effort and at most once a minute: "when did they last look".
    try:
        query("""UPDATE customer_portal_links SET last_viewed_at = NOW()
                  WHERE id = %s AND (last_viewed_at IS NULL
                                     OR last_viewed_at < NOW() - interval '1 minute')""",
              (link["id"],))
    except Exception:  # noqa: BLE001 - never fails the page
        log.warning("customer portal: last_viewed_at not updated", exc_info=True)
    company = query_one("SELECT name FROM tenants WHERE id = %s", (link["tenant_id"],))
    commitments = commitments_of(link["tenant_id"], link["customer_key"])
    responses = latest_responses(link["id"])
    return {
        "company": company["name"] if company else "",
        "customer": link["customer"],
        "language": link["language"],
        "share_dates": link["share_dates"],
        "expires_at": link["expires_at"],
        "commitments": [
            public_commitment(c, link["share_dates"],
                              (responses.get(c["id"]) or {}).get("response"))
            for c in commitments],
    }


def _invalid_answer(reason: str) -> AppError:
    return AppError("customer_portal_invalid_response", "The answer could not be accepted",
                    status_code=422, params={"reason": reason})


def too_large() -> AppError:
    return AppError("customer_portal_body_too_large", "The answer is too large",
                    status_code=413, params={"max_kb": MAX_BODY_BYTES // 1024})


_ID_SHAPE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def parse_ack(raw: bytes) -> dict:
    """Strict validation of the customer's answer: a JSON object with exactly
    `commitment_id`, `response` and an optional `comment`."""
    if len(raw) > MAX_BODY_BYTES:
        raise too_large()
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        obj = None
    if not isinstance(obj, dict):
        raise _invalid_answer("body_invalid")
    if any(k not in ("commitment_id", "response", "comment") for k in obj):
        raise _invalid_answer("unknown_field")
    commitment_id = obj.get("commitment_id")
    if not (isinstance(commitment_id, str) and _ID_SHAPE.fullmatch(commitment_id)):
        raise _invalid_answer("commitment_invalid")
    response = obj.get("response")
    if response not in ("received", "date_objection") or not isinstance(response, str):
        raise _invalid_answer("response_invalid")
    comment_raw = obj.get("comment")
    comment: Optional[str] = None
    if comment_raw is None:
        pass
    elif isinstance(comment_raw, str):
        t = comment_raw.strip()
        # Rust's `char::is_control`: Unicode category Cc (C0, DEL and C1 controls).
        if any(ord(c) < 0x20 and c not in ("\n", "\t") or 0x7F <= ord(c) < 0xA0 for c in t):
            raise _invalid_answer("comment_invalid")
        if len(t) > MAX_COMMENT_CHARS:
            raise _invalid_answer("comment_too_long")
        comment = t or None
    else:
        raise _invalid_answer("comment_invalid")
    if response == "date_objection" and comment is None:
        raise _invalid_answer("comment_required")
    return {"commitment_id": commitment_id, "response": response, "comment": comment}


def record_answer(link: dict, ack: dict, address: str) -> tuple[int, dict]:
    """Record the customer's answer for an already-resolved link; returns (HTTP status, data)."""
    # The commitment must be one of THIS customer's, and open for the answer.
    row = query_one(
        """SELECT c.sku, c.status, c.delivery_date FROM committed_demand c
            WHERE c.id = %s AND c.tenant_id = %s AND lower(btrim(c.customer)) = %s
              AND c.contract_withdrawn_at IS NULL""",
        (ack["commitment_id"], link["tenant_id"], link["customer_key"]))
    if row is None:
        raise commitment_not_found()
    status = row["status"]
    if status == "cancelled" or (ack["response"] == "date_objection" and status != "open"):
        raise AppError("customer_portal_commitment_closed", "That commitment is closed",
                       status_code=409, params={"status": status})
    counts = query_one(
        """SELECT COUNT(*) AS seen, COUNT(*) FILTER (WHERE response = 'received') AS received_before
             FROM customer_portal_events WHERE link_id = %s AND commitment_id = %s""",
        (link["id"], ack["commitment_id"]))
    if ack["response"] == "received" and counts["received_before"] > 0:
        return 200, {"recorded": True, "duplicate": True, "response": ack["response"]}
    if counts["seen"] >= MAX_EVENTS_PER_COMMITMENT:
        raise AppError("too_many_attempts", "Too many attempts. Please try again later.",
                       status_code=429)
    ip_hash = core.hash_client_value(address, settings.secret_key)
    query("""INSERT INTO customer_portal_events
                 (tenant_id, link_id, commitment_id, response, comment, ip_hash)
             VALUES (%s, %s, %s, %s, %s, %s)""",
          (link["tenant_id"], link["id"], ack["commitment_id"], ack["response"],
           ack["comment"], ip_hash))
    # The bell: recorded under the person who made the link. The row above is
    # already stored; a lost activity row is logged, never reported as a failure.
    if ack["response"] == "date_objection":
        record_event(link["tenant_id"], link["created_by"], "customer_portal.date_objected",
                     resource=link["id"],
                     details={"customer": link["customer"], "sku": row["sku"],
                              "delivery_date": row["delivery_date"].isoformat()},
                     reason="customer_date_objection")
    else:
        record_event(link["tenant_id"], link["created_by"], "customer_portal.received",
                     resource=link["id"],
                     details={"customer": link["customer"], "sku": row["sku"]})
    return 201, {"recorded": True, "duplicate": False, "response": ack["response"]}


# ── Tenant routes ────────────────────────────────────────────────────────────

_LINK_SELECT = """SELECT l.id, l.customer, l.language, l.share_dates, l.expires_at, l.revoked_at,
        l.created_by, l.created_at, l.last_viewed_at, l.reopened_at,
        CASE WHEN l.revoked_at IS NOT NULL THEN 'revoked'
             WHEN l.expires_at <= NOW() THEN 'expired' ELSE 'active' END AS status,
        (SELECT COUNT(*) FROM committed_demand c WHERE c.tenant_id = l.tenant_id
            AND lower(btrim(c.customer)) = l.customer_key AND c.contract_withdrawn_at IS NULL) AS commitments,
        (SELECT COUNT(*) FROM customer_portal_events e WHERE e.link_id = l.id AND e.response = 'received') AS received,
        (SELECT COUNT(*) FROM customer_portal_events e WHERE e.link_id = l.id AND e.response = 'date_objection') AS objections
   FROM customer_portal_links l"""


def present_link(row: dict) -> dict:
    """What the tenant's screens show of a link. Never the token or its hash."""
    return {
        "id": row["id"], "customer": row["customer"], "language": row["language"],
        "share_dates": row["share_dates"], "status": row["status"],
        "expires_at": row["expires_at"], "revoked_at": row["revoked_at"],
        "created_by": row["created_by"], "created_at": row["created_at"],
        "last_viewed_at": row["last_viewed_at"], "reopened_at": row["reopened_at"],
        "commitments": int(row["commitments"]), "received": int(row["received"]),
        "objections": int(row["objections"]),
    }


def fetch_link(tenant_id: str, link_id: str) -> dict:
    row = query_one(f"{_LINK_SELECT} WHERE l.tenant_id = %s AND l.id = %s", (tenant_id, link_id))
    if row is None:
        raise link_not_found()
    return row


def customers(tenant_id: str) -> list[dict]:
    # The names as typed (the most recent spelling), with how many commitments
    # each has; supply-contract customers with no commitment yet are listed too.
    rows = query(
        """SELECT key, (array_agg(name ORDER BY last_seen DESC))[1] AS customer,
                  SUM(open_n)::bigint AS open_commitments, SUM(total_n)::bigint AS commitments
             FROM (
               SELECT lower(btrim(customer)) AS key, btrim(customer) AS name, created_at AS last_seen,
                      (status = 'open')::int AS open_n, 1 AS total_n
                 FROM committed_demand
                WHERE tenant_id = %s AND customer IS NOT NULL AND btrim(customer) <> ''
                  AND contract_withdrawn_at IS NULL
               UNION ALL
               SELECT lower(btrim(customer)), btrim(customer), created_at, 0, 0
                 FROM supply_contracts
                WHERE tenant_id = %s AND superseded_by IS NULL AND btrim(customer) <> ''
             ) t GROUP BY key ORDER BY lower((array_agg(name ORDER BY last_seen DESC))[1])
            LIMIT 1000""", (tenant_id, tenant_id))
    return [{"customer": r["customer"], "open_commitments": int(r["open_commitments"]),
             "commitments": int(r["commitments"])} for r in rows]


def list_links(tenant_id: str) -> list[dict]:
    rows = query(f"{_LINK_SELECT} WHERE l.tenant_id = %s ORDER BY l.created_at DESC LIMIT 500",
                 (tenant_id,))
    return [present_link(r) for r in rows]


def create_link(tenant_id: str, user_id: str, customer: str, language: str, share_dates: bool,
                days: int) -> tuple[dict, str, str]:
    """Returns (link, token, url). The token is shown ONCE, here: only its hash is kept."""
    customer = customer.strip()
    if not customer:
        raise AppError("customer_portal_customer_required", "Choose a customer", status_code=422)
    known = query_one(
        """SELECT EXISTS (SELECT 1 FROM committed_demand WHERE tenant_id = %s
                            AND lower(btrim(customer)) = lower(btrim(%s::text))
                            AND contract_withdrawn_at IS NULL)
               OR EXISTS (SELECT 1 FROM supply_contracts WHERE tenant_id = %s AND superseded_by IS NULL
                            AND lower(btrim(customer)) = lower(btrim(%s::text))) AS known""",
        (tenant_id, customer, tenant_id, customer))
    if not known["known"]:
        raise AppError("customer_portal_customer_unknown",
                       "No commitment or contract names that customer", status_code=422,
                       params={"customer": customer})
    existing = query_one("SELECT COUNT(*) AS n FROM customer_portal_links WHERE tenant_id = %s",
                         (tenant_id,))
    if existing["n"] >= MAX_LINKS_PER_TENANT:
        raise AppError("customer_portal_link_limit", "Too many portal links; revoke some first",
                       status_code=422, params={"max": MAX_LINKS_PER_TENANT})
    token = core.new_token()
    row = query_one(
        """INSERT INTO customer_portal_links
               (tenant_id, customer, customer_key, token_hash, language, share_dates, expires_at,
                created_by)
           VALUES (%s, %s::text, lower(btrim(%s::text)), %s, %s, %s,
                   NOW() + make_interval(days => %s::int), %s)
        RETURNING id""",
        (tenant_id, customer, customer, core.hash_token(token), language, share_dates, days,
         user_id))
    record_event(tenant_id, user_id, "customer_portal.link_created", resource=row["id"],
                 details={"customer": customer})
    link = present_link(fetch_link(tenant_id, row["id"]))
    url = f"{settings.frontend_url.rstrip('/')}/cliente/{token}"
    return link, token, url


def get_link(tenant_id: str, link_id: str) -> dict:
    row = fetch_link(tenant_id, link_id)
    key = query_one("SELECT customer_key FROM customer_portal_links WHERE id = %s AND tenant_id = %s",
                    (link_id, tenant_id))["customer_key"]
    commitments = commitments_of(tenant_id, key)
    latest = latest_responses(link_id)
    items = []
    for c in commitments:
        last = latest.get(c["id"])
        items.append({
            "id": c["id"], "sku": c["sku"], "description": c["description"],
            "quantity": float(c["quantity"]), "requested_date": c["delivery_date"].isoformat(),
            "status": c["status"],
            "promised_date": None if c["promised_date"] is None else c["promised_date"].isoformat(),
            "response": last["response"] if last else None,
            "response_comment": last["comment"] if last else None,
            "responded_at": last["created_at"] if last else None,
        })
    events = query(
        """SELECT id, commitment_id, response, comment, created_at FROM customer_portal_events
            WHERE link_id = %s AND tenant_id = %s ORDER BY created_at DESC, id DESC LIMIT 100""",
        (link_id, tenant_id))
    return {"link": present_link(row), "commitments": items,
            "events": [{"id": e["id"], "commitment_id": e["commitment_id"],
                        "response": e["response"], "comment": e["comment"],
                        "created_at": e["created_at"]} for e in events]}


def update_link(tenant_id: str, user_id: str, link_id: str, share: bool) -> dict:
    row = fetch_link(tenant_id, link_id)
    changed = query_one(
        """UPDATE customer_portal_links SET share_dates = %s
            WHERE id = %s AND tenant_id = %s AND share_dates <> %s RETURNING id""",
        (share, link_id, tenant_id, share))
    if changed:
        record_event(tenant_id, user_id, "customer_portal.link_updated", resource=link_id,
                     details={"customer": row["customer"]})
    return {"link": present_link(fetch_link(tenant_id, link_id)), "changed": changed is not None}


def revoke_link(tenant_id: str, user_id: str, link_id: str) -> dict:
    row = fetch_link(tenant_id, link_id)
    changed = query_one(
        """UPDATE customer_portal_links SET revoked_at = NOW(), revoked_by = %s
            WHERE id = %s AND tenant_id = %s AND revoked_at IS NULL RETURNING id""",
        (user_id, link_id, tenant_id))
    if changed:
        record_event(tenant_id, user_id, "customer_portal.link_revoked", resource=link_id,
                     details={"customer": row["customer"]})
    return {"link": present_link(fetch_link(tenant_id, link_id)), "changed": changed is not None}


def reopen_link(tenant_id: str, user_id: str, link_id: str) -> dict:
    """Bring a revoked or expired link back: same token, expiry pushed to at
    least 30 days from now. Answers already given stay as history."""
    row = fetch_link(tenant_id, link_id)
    changed = query_one(
        """UPDATE customer_portal_links
              SET revoked_at = NULL, revoked_by = NULL, reopened_at = NOW(), reopened_by = %s,
                  expires_at = GREATEST(expires_at, NOW() + make_interval(days => %s::int))
            WHERE id = %s AND tenant_id = %s AND (revoked_at IS NOT NULL OR expires_at <= NOW())
        RETURNING id""", (user_id, REOPEN_DAYS, link_id, tenant_id))
    if changed:
        record_event(tenant_id, user_id, "customer_portal.link_reopened", resource=link_id,
                     details={"customer": row["customer"]})
    return {"link": present_link(fetch_link(tenant_id, link_id)), "changed": changed is not None}


def check_promised_date(d: date, today: date) -> None:
    """The window a promised date may sit in (a typo guard like the commitment's own)."""
    earliest = date(2000, 1, 1)
    try:
        latest = today.replace(year=today.year + 10)
    except ValueError:                       # Feb 29
        latest = today + timedelta(days=3650)
    if d < earliest or d > latest:
        raise AppError("customer_portal_date_invalid", "That promised date is out of range",
                       status_code=422, params={"promised_date": d.isoformat()})


def set_promised_date(tenant_id: str, user_id: str, link_id: str, commitment_id: str,
                      promised: Optional[str]) -> dict:
    """Set (or clear, with null) the promised date the tenant chooses to show for
    one commitment of the link's customer. The customer sees it only when the
    link has `share_dates`. It does not touch the commitment's own date."""
    promised_date: Optional[date] = None
    if promised is not None:
        try:
            promised_date = date.fromisoformat(promised.strip())
        except ValueError:
            raise AppError("date_invalid_iso", "promised_date must be an ISO date (YYYY-MM-DD)",
                           status_code=422, params={"field": "promised_date"}) from None
        check_promised_date(promised_date, datetime.now(timezone.utc).date())
    row = fetch_link(tenant_id, link_id)
    found = query_one(
        """SELECT c.sku FROM committed_demand c
             JOIN customer_portal_links l ON l.id = %s AND l.tenant_id = c.tenant_id
                                         AND l.customer_key = lower(btrim(c.customer))
            WHERE c.id = %s AND c.tenant_id = %s AND c.contract_withdrawn_at IS NULL""",
        (link_id, commitment_id, tenant_id))
    if found is None:
        raise commitment_not_found()
    if promised_date is not None:
        query("""INSERT INTO customer_portal_promised_dates (commitment_id, tenant_id, promised_date, set_by)
                 VALUES (%s, %s, %s, %s)
                 ON CONFLICT (commitment_id) DO UPDATE
                   SET promised_date = EXCLUDED.promised_date, set_by = EXCLUDED.set_by,
                       set_at = NOW()""",
              (commitment_id, tenant_id, promised_date, user_id))
    else:
        query("DELETE FROM customer_portal_promised_dates WHERE commitment_id = %s AND tenant_id = %s",
              (commitment_id, tenant_id))
    record_event(tenant_id, user_id, "customer_portal.promise_set", resource=link_id,
                 details={"customer": row["customer"], "sku": found["sku"],
                          "promised_date": None if promised_date is None else promised_date.isoformat()})
    return {"commitment_id": commitment_id,
            "promised_date": None if promised_date is None else promised_date.isoformat()}
