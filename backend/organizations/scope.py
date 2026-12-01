"""The organization hierarchy's single decision point: WHICH tenants may this
caller read, derived on the server, from the database, on every request.

The model (schema and rules in `backend/organizations/__init__.py`): a parent
tenant links subsidiaries through a two-sided handshake (`org_links`), and each
parent user needs an explicit `org_link_grants` row for each subsidiary. Nothing
else opens a tenant. This module turns that into a list of tenant ids, and every
consolidated query binds exactly that list (`tenant_id = ANY(%s)`), never
anything the request sent.

Fail closed, in the order `resolve` runs it:

1. A machine caller (an `sk_live_*` key, MCP, OAuth token) never resolves, even
   if a route forgot to be internal.
2. The person is read from the database NOW: unknown, or any status but
   `active`, resolves to "not entitled".
3. A user limited to some warehouses is refused (company-wide totals).
4. The caller's own tenant must be active.
5. A subsidiary appears only through a grant of THIS user on an `active` link
   whose parent is the caller's tenant and whose grantee is an active person of
   that same tenant; a subsidiary that is itself a parent, or a parent that is
   itself a subsidiary, is excluded (one level only).
6. A granted subsidiary that is not `active` is not read, and is reported as
   `unavailable` so totals are never silently short of it.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser
from backend.db.connection import query, query_one
from backend.errors import AppError

CODE_PREFIX = "orgl_"
# 24 random bytes as hex.
CODE_HEX_LEN = 48
CODE_TTL_DAYS = 7
MAX_LABEL_CHARS = 80
# Most subsidiaries one person can read through grants (the SQL LIMIT is one
# more, so a list that hits it is detected, not truncated silently).
MAX_SUBSIDIARIES = 200
MAX_PENDING_LINKS = 20
MAX_NARROW_IDS = 200
MAX_ID_CHARS = 100

_HEX = frozenset("0123456789abcdefABCDEF")


# -- Errors -------------------------------------------------------------------

def not_entitled() -> AppError:
    return AppError("org_not_entitled", "You have not been given access to any subsidiary", status_code=403)


def tenant_not_found() -> AppError:
    return AppError("org_tenant_not_found", "Subsidiary not found", status_code=404)


# -- Link codes ---------------------------------------------------------------

def new_code() -> str:
    """`orgl_` + 48 hex characters from the OS (24 random bytes)."""
    return f"{CODE_PREFIX}{secrets.token_hex(CODE_HEX_LEN // 2)}"


def hash_code(raw: str) -> str:
    """The only form of a code the database ever holds: SHA-256 hex."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def looks_like_code(raw: str) -> bool:
    """Cheap shape check before any lookup, so a malformed string never reaches SQL."""
    if not raw.startswith(CODE_PREFIX):
        return False
    rest = raw[len(CODE_PREFIX):]
    return len(rest) == CODE_HEX_LEN and all(c in _HEX for c in rest)


# -- The scope ----------------------------------------------------------------

@dataclass
class Member:
    tenant_id: str
    name: str
    label: Optional[str]
    link_id: Optional[str]
    is_own: bool
    currency: str

    def display(self) -> str:
        """What the screens call it: the holding's label, else the tenant name."""
        return self.label if self.label else self.name

    def to_json(self) -> dict:
        return {
            "tenant_id": self.tenant_id, "name": self.name, "label": self.label,
            "link_id": self.link_id, "is_own": self.is_own, "currency": self.currency,
        }


@dataclass
class OrgScope:
    # The caller's own tenant first, then the subsidiaries in link order.
    members: list[Member]
    unavailable: list[dict] = field(default_factory=list)

    def tenant_ids(self) -> list[str]:
        """The ONLY list of tenant ids a consolidated query may bind."""
        return [m.tenant_id for m in self.members]

    def unavailable_json(self) -> list[dict]:
        return [dict(u) for u in self.unavailable]

    def narrowed_to(self, requested: list[str]) -> "OrgScope":
        """`?tenant_ids=a,b`: a request may only NARROW what it is entitled to.

        Every id is looked up in the entitled members; an id that is not
        entitled is refused with the same `org_tenant_not_found` whether or not
        such a tenant exists, so the parameter cannot probe for tenants."""
        if not requested:
            return self
        entitled = {m.tenant_id for m in self.members}
        if any(r not in entitled for r in requested):
            raise tenant_not_found()
        wanted = set(requested)
        return OrgScope([m for m in self.members if m.tenant_id in wanted], [])


def parse_requested(raw: Optional[str]) -> list[str]:
    """`tenant_ids=a,b` parsed: trimmed, blanks dropped, bounded."""
    if raw is None:
        return []
    ids = [s.strip() for s in raw.split(",") if s.strip()]
    if len(ids) > MAX_NARROW_IDS or any(len(s) > MAX_ID_CHARS for s in ids):
        # Same refusal as an unknown id: an oversized list cannot match anything.
        raise tenant_not_found()
    return ids


def effective_code(stored: Optional[str]) -> str:
    from backend.api.v1.currency import DEFAULT_CODE, SUPPORTED
    return stored if stored in SUPPORTED else DEFAULT_CODE


def live_person(user: CurrentUser) -> Optional[dict]:
    """The person as the database says NOW; the JWT only names them."""
    return query_one("SELECT role, status FROM users WHERE id = %s AND tenant_id = %s",
                     (user.user_id, user.tenant_id))


# The grant query. The two parameters are the caller's user id and tenant id,
# both from the verified identity; there is no request value in it.
GRANTS_SQL = """
SELECT l.id, l.child_tenant_id, l.label, t.name, t.status, t.settings->>'currency' AS currency
  FROM org_link_grants g
  JOIN org_links l ON l.id = g.link_id
  JOIN users u ON u.id = g.user_id AND u.tenant_id = l.parent_tenant_id AND u.status = 'active'
  JOIN tenants t ON t.id = l.child_tenant_id
 WHERE g.user_id = %s
   AND l.parent_tenant_id = %s
   AND l.status = 'active'
   AND l.child_tenant_id IS NOT NULL
   AND l.child_tenant_id <> l.parent_tenant_id
   AND NOT EXISTS (SELECT 1 FROM org_links up
                    WHERE up.child_tenant_id = l.parent_tenant_id AND up.status = 'active')
   AND NOT EXISTS (SELECT 1 FROM org_links dn
                    WHERE dn.parent_tenant_id = l.child_tenant_id AND dn.status = 'active')
 ORDER BY l.created_at, l.id
 LIMIT 201"""


def resolve(user: CurrentUser) -> OrgScope:
    if user.is_machine:
        raise AppError("api_key_route_not_exposed", "This endpoint cannot be called with an API key.",
                       status_code=403, params={"reason": "internal tag 'organization'"})
    person = live_person(user)
    if person is None or person["status"] != "active":
        raise not_entitled()
    wscope.require_company_wide(user)

    own = query_one("SELECT name, status, settings->>'currency' AS currency FROM tenants WHERE id = %s",
                    (user.tenant_id,))
    if own is None or own["status"] != "active":
        raise not_entitled()
    rows = query(GRANTS_SQL, (user.user_id, user.tenant_id))
    if not rows:
        raise not_entitled()
    if len(rows) > MAX_SUBSIDIARIES:
        # Fail closed rather than answer with a silently truncated holding.
        raise AppError("org_too_many_subsidiaries", "Too many subsidiaries to consolidate in one view",
                       status_code=409, params={"max": MAX_SUBSIDIARIES})
    return build_scope(
        Member(user.tenant_id, own["name"], None, None, True, effective_code(own["currency"])), rows)


def build_scope(own: Member, rows: list[dict]) -> OrgScope:
    """The caller's own tenant first, each granted subsidiary that is active as
    a member, the rest as `unavailable`. A tenant id that repeats is taken once."""
    members = [own]
    unavailable: list[dict] = []
    for r in rows:
        child_id = r["child_tenant_id"]
        if any(m.tenant_id == child_id for m in members):
            continue
        if r["status"] == "active":
            members.append(Member(child_id, r["name"], r["label"], r["id"], False,
                                  effective_code(r["currency"])))
        else:
            unavailable.append({"link_id": r["id"], "label": r["label"], "reason": "tenant_inactive"})
    return OrgScope(members, unavailable)


def entitled(user: CurrentUser, tenant_ids: Optional[str]) -> OrgScope:
    """Steps 1 and 2 of every consolidated read, then the optional narrowing."""
    requested = parse_requested(tenant_ids)
    return resolve(user).narrowed_to(requested)
