"""Organization hierarchy: links, grants and the consolidated read-only views.

Ported from `backend-rs/src/routes/org.rs` and `org_consolidated.rs`. Its own
router and tag, INTERNAL in `api/public_surface.py`: subsidiary links and
consolidated views belong to a signed-in person, an API key or MCP client never
reaches beyond its own tenant.

The rules this module enforces are the grant model in
`backend/organizations/__init__.py`:

* a link needs an administrator on BOTH sides: the holding's admin mints a
  one-time code (only its SHA-256 is stored, the code is shown once), the
  subsidiary's admin redeems it from the subsidiary's own session, so the child
  tenant is always the redeeming caller's tenant, never a field;
* one level only, and a subsidiary has one live parent;
* either side can end the link at any moment, which deletes every grant;
* every state change runs under one advisory lock, re-reads what it depends on
  inside the transaction, and writes an activity row on each side that is told
  (the other side's row names nobody).

Every management handler needs a signed-in administrator, checked in the
database as well as in the token.
"""
from __future__ import annotations

import logging
from datetime import timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth.guards import CurrentUser, get_current_user, require_admin
from backend.db.connection import execute, query, query_one, transaction
from backend.entitlements.plans import DEMO
from backend.errors import AppError
from backend.organizations import scope as org_scope
from backend.organizations import views
from backend.schemas.common import ok
from backend.utils.ids import generate_id

log = logging.getLogger(__name__)

router = APIRouter(tags=["organization"])

# One lock for every link and grant change: low volume, and it makes "check the
# state, then change it" one step. Held until the transaction ends.
LOCK_SQL = "SELECT pg_advisory_xact_lock(hashtext('org_links'))"


class LinkBody(BaseModel):
    label: str = Field(min_length=1, max_length=org_scope.MAX_LABEL_CHARS)


class AcceptBody(BaseModel):
    code: str = Field(min_length=1, max_length=200)


def _ts(value: Any) -> Optional[str]:
    return value.astimezone(timezone.utc).isoformat() if value is not None else None


# -- Errors -------------------------------------------------------------------

def _link_not_found() -> AppError:
    return AppError("org_link_not_found", "Link not found", status_code=404)


def _code_invalid() -> AppError:
    return AppError("org_link_code_invalid", "The link code is not valid or has expired", status_code=404)


def _link_not_active() -> AppError:
    return AppError("org_link_not_active", "The link is not active", status_code=409)


def _member_not_found() -> AppError:
    return AppError("org_member_not_found", "User not found", status_code=404)


def _nesting() -> AppError:
    return AppError("org_nesting_not_allowed",
                    "An organization has one level: a subsidiary cannot also be a holding", status_code=409)


def _not_allowed() -> AppError:
    return AppError("org_link_not_allowed", "This account cannot take part in an organization",
                    status_code=409)


# -- Shared checks ------------------------------------------------------------

def org_admin(user: CurrentUser = Depends(require_admin)) -> CurrentUser:
    """A signed-in administrator in the token AND in the database right now,
    still active. A demotion made after the token was issued takes effect here."""
    person = org_scope.live_person(user)
    if person is None or person["status"] != "active":
        raise org_scope.not_entitled()
    if person["role"] != "admin":
        raise AppError("role_not_permitted", f"Role '{person['role']}' not permitted. Required: ['admin']",
                       status_code=403, params={"role": person["role"], "required": ["admin"]})
    return user


def _ensure_eligible(conn: Any, tenant_id: str) -> None:
    """The tenant may take part: active, and not a trial tenant (a throwaway
    account that a reaper erases in 24 hours must not be bridged to a real holding)."""
    row = query_one("SELECT status, tier FROM tenants WHERE id = %s", (tenant_id,), conn=conn)
    if row is None or row["status"] != "active" or row["tier"] == DEMO:
        raise _not_allowed()


def _is_active_child(conn: Any, tenant_id: str) -> bool:
    return query_one("SELECT 1 AS x FROM org_links WHERE child_tenant_id = %s AND status = 'active' LIMIT 1",
                     (tenant_id,), conn=conn) is not None


def _is_active_parent(conn: Any, tenant_id: str) -> bool:
    return query_one("SELECT 1 AS x FROM org_links WHERE parent_tenant_id = %s AND status = 'active' LIMIT 1",
                     (tenant_id,), conn=conn) is not None


def _event(tenant_id: str, actor: str, action: str, link_id: str, *, label: Optional[str] = None,
           member: Optional[str] = None, reason: Optional[str] = None) -> None:
    details: dict[str, Any] = {}
    if label:
        details["label"] = label
    if member:
        details["member"] = member
    record_event(tenant_id, actor, action, resource=link_id, details=details, reason=reason)


# -- POST /org/links ----------------------------------------------------------

@router.post("/org/links")
def create_link(body: LinkBody, user: CurrentUser = Depends(org_admin)):
    label = body.label.strip()
    if not label:
        raise RequestValidationError([{
            "type": "string_too_short", "loc": ("body", "label"),
            "msg": "String should have at least 1 character", "input": body.label, "ctx": {"min_length": 1},
        }])
    code = org_scope.new_code()
    link_id = generate_id("olnk")
    with transaction() as conn:
        execute(LOCK_SQL, conn=conn)
        _ensure_eligible(conn, user.tenant_id)
        if _is_active_child(conn, user.tenant_id):
            raise _nesting()
        pending = query_one(
            "SELECT COUNT(*) AS n FROM org_links WHERE parent_tenant_id = %s AND status = 'pending' "
            "AND code_expires_at > NOW()", (user.tenant_id,), conn=conn)["n"]
        if pending >= org_scope.MAX_PENDING_LINKS:
            raise AppError("org_too_many_pending_links",
                           "Too many link codes are waiting to be used; revoke one first",
                           status_code=409, params={"max": org_scope.MAX_PENDING_LINKS})
        row = query_one(
            """INSERT INTO org_links (id, parent_tenant_id, label, status, code_hash, code_expires_at, created_by)
               VALUES (%s, %s, %s, 'pending', %s, NOW() + (%s::bigint * INTERVAL '1 day'), %s)
               RETURNING code_expires_at""",
            (link_id, user.tenant_id, label, org_scope.hash_code(code), org_scope.CODE_TTL_DAYS, user.user_id),
            conn=conn)
    # The label is safe to log; the code never is.
    log.info("[org] link created id=%s tenant=%s", link_id, user.tenant_id)
    _event(user.tenant_id, user.user_id, "org.link_created", link_id, label=label)
    return ok({"id": link_id, "label": label, "status": "pending", "code": code,
               "expires_at": _ts(row["code_expires_at"])})


# -- POST /org/links/accept ---------------------------------------------------

@router.post("/org/links/accept")
def accept(body: AcceptBody, user: CurrentUser = Depends(org_admin)):
    code = body.code.strip()
    # A string that cannot be one of our codes never reaches the database.
    if not org_scope.looks_like_code(code):
        raise _code_invalid()
    with transaction() as conn:
        execute(LOCK_SQL, conn=conn)
        link = query_one(
            """SELECT id, parent_tenant_id, label FROM org_links
                WHERE code_hash = %s AND status = 'pending' AND code_expires_at > NOW()
                  FOR UPDATE""", (org_scope.hash_code(code),), conn=conn)
        if link is None:
            raise _code_invalid()
        link_id, parent_id, label = link["id"], link["parent_tenant_id"], link["label"]
        if parent_id == user.tenant_id:
            raise AppError("org_link_self", "A tenant cannot be linked to itself", status_code=409)
        _ensure_eligible(conn, user.tenant_id)
        # The holding must still be eligible and still a top-level tenant.
        try:
            _ensure_eligible(conn, parent_id)
        except AppError:
            raise _code_invalid()
        if _is_active_child(conn, user.tenant_id):
            raise AppError("org_already_linked", "This account already belongs to an organization",
                           status_code=409)
        if _is_active_parent(conn, user.tenant_id) or _is_active_child(conn, parent_id):
            raise _nesting()
        parent = query_one("SELECT name FROM tenants WHERE id = %s", (parent_id,), conn=conn)
        if parent is None:
            raise _code_invalid()
        execute(
            """UPDATE org_links
                  SET child_tenant_id = %s, status = 'active', code_hash = NULL, code_expires_at = NULL,
                      accepted_by = %s, accepted_at = NOW()
                WHERE id = %s""", (user.tenant_id, user.user_id, link_id), conn=conn)
    log.info("[org] link accepted id=%s child=%s", link_id, user.tenant_id)
    # The holding's feed names no person of the subsidiary; the subsidiary's own
    # feed names its own admin and nothing of the holding's label.
    _event(parent_id, "system", "org.link_accepted", link_id, label=label)
    _event(user.tenant_id, user.user_id, "org.link_accepted", link_id)
    return ok({"link_id": link_id, "parent_name": parent["name"], "status": "active"})


# -- DELETE /org/links/{id} ---------------------------------------------------

@router.delete("/org/links/{link_id}")
def revoke(link_id: str, user: CurrentUser = Depends(org_admin)):
    with transaction() as conn:
        execute(LOCK_SQL, conn=conn)
        # A link the caller's tenant is not part of is a link that does not exist.
        row = query_one(
            """SELECT parent_tenant_id, child_tenant_id, label, status FROM org_links
                WHERE id = %s AND (parent_tenant_id = %s OR child_tenant_id = %s)
                  FOR UPDATE""", (link_id, user.tenant_id, user.tenant_id), conn=conn)
        if row is None:
            raise _link_not_found()
        if row["status"] == "revoked":
            return ok({"id": link_id, "status": "revoked", "changed": False})
        parent, child, label, status = (row["parent_tenant_id"], row["child_tenant_id"],
                                        row["label"], row["status"])
        by_parent = parent == user.tenant_id
        side = "parent" if by_parent else "child"
        execute("DELETE FROM org_link_grants WHERE link_id = %s", (link_id,), conn=conn)
        execute(
            """UPDATE org_links
                  SET status = 'revoked', code_hash = NULL, code_expires_at = NULL,
                      revoked_by = %s, revoked_at = NOW(), revoked_side = %s
                WHERE id = %s""", (user.user_id, side, link_id), conn=conn)
    log.info("[org] link revoked id=%s by=%s", link_id, side)
    reason = "org_revoked_by_parent" if by_parent else "org_revoked_by_child"
    if by_parent:
        _event(parent, user.user_id, "org.link_revoked", link_id, label=label, reason=reason)
        if child and status == "active":
            _event(child, "system", "org.link_revoked", link_id, reason=reason)
    else:
        _event(user.tenant_id, user.user_id, "org.link_revoked", link_id, reason=reason)
        _event(parent, "system", "org.link_revoked", link_id, label=label, reason=reason)
    return ok({"id": link_id, "status": "revoked", "changed": True})


# -- PUT / DELETE /org/links/{id}/members/{user_id} ---------------------------

def _own_link_for_update(conn: Any, link_id: str, tenant_id: str) -> dict:
    """The link, if it is the caller's own as a holding, locked for this change."""
    row = query_one("SELECT status, label FROM org_links WHERE id = %s AND parent_tenant_id = %s FOR UPDATE",
                    (link_id, tenant_id), conn=conn)
    if row is None:
        raise _link_not_found()
    return row


@router.put("/org/links/{link_id}/members/{member_id}")
def grant(link_id: str, member_id: str, user: CurrentUser = Depends(org_admin)):
    with transaction() as conn:
        execute(LOCK_SQL, conn=conn)
        link = _own_link_for_update(conn, link_id, user.tenant_id)
        if link["status"] != "active":
            raise _link_not_active()
        person = query_one("SELECT email FROM users WHERE id = %s AND tenant_id = %s AND status = 'active'",
                           (member_id, user.tenant_id), conn=conn)
        if person is None:
            raise _member_not_found()
        inserted = query(
            """INSERT INTO org_link_grants (link_id, user_id, granted_by) VALUES (%s, %s, %s)
               ON CONFLICT (link_id, user_id) DO NOTHING RETURNING link_id""",
            (link_id, member_id, user.user_id), conn=conn)
    if inserted:
        _event(user.tenant_id, user.user_id, "org.grant_added", link_id,
               label=link["label"], member=person["email"])
    return ok({"link_id": link_id, "user_id": member_id, "changed": bool(inserted)})


@router.delete("/org/links/{link_id}/members/{member_id}")
def ungrant(link_id: str, member_id: str, user: CurrentUser = Depends(org_admin)):
    with transaction() as conn:
        execute(LOCK_SQL, conn=conn)
        link = _own_link_for_update(conn, link_id, user.tenant_id)
        # The person may have been deactivated since: removing their grant must
        # still work, so the email is read without the active filter.
        person = query_one("SELECT email FROM users WHERE id = %s AND tenant_id = %s",
                           (member_id, user.tenant_id), conn=conn)
        if person is None:
            raise _member_not_found()
        removed = query("DELETE FROM org_link_grants WHERE link_id = %s AND user_id = %s RETURNING link_id",
                        (link_id, member_id), conn=conn)
    if removed:
        _event(user.tenant_id, user.user_id, "org.grant_removed", link_id,
               label=link["label"], member=person["email"])
    return ok({"link_id": link_id, "user_id": member_id, "changed": bool(removed)})


# -- GET /org/links, GET /org/links/{id}/members, GET /org/overview -----------

@router.get("/org/links")
def list_links(user: CurrentUser = Depends(org_admin)):
    parent = query(
        """SELECT l.id, l.label, l.status, (l.status = 'pending' AND l.code_expires_at <= NOW()) AS expired,
                  l.code_expires_at, l.created_at, l.accepted_at, l.revoked_at, l.revoked_side,
                  CASE WHEN l.status = 'active' THEN t.name END AS subsidiary_name,
                  (SELECT COUNT(*) FROM org_link_grants g WHERE g.link_id = l.id)::bigint AS grants
             FROM org_links l LEFT JOIN tenants t ON t.id = l.child_tenant_id
            WHERE l.parent_tenant_id = %s
            ORDER BY l.created_at DESC, l.id LIMIT 200""", (user.tenant_id,))
    # The subsidiary's view of the link: that it exists, who the holding is by
    # name (it must know whom it gave access to), since when. Never the label,
    # who in the holding holds a grant, or any sibling.
    child = query(
        """SELECT l.id, l.status, l.accepted_at, l.revoked_at, l.revoked_side,
                  CASE WHEN l.status = 'active' THEN p.name END AS parent_name
             FROM org_links l JOIN tenants p ON p.id = l.parent_tenant_id
            WHERE l.child_tenant_id = %s
            ORDER BY l.created_at DESC, l.id LIMIT 20""", (user.tenant_id,))
    as_parent = [{
        "id": r["id"], "label": r["label"], "status": r["status"], "expired": r["expired"],
        "code_expires_at": _ts(r["code_expires_at"]) if r["status"] == "pending" else None,
        "created_at": _ts(r["created_at"]), "accepted_at": _ts(r["accepted_at"]),
        "revoked_at": _ts(r["revoked_at"]), "revoked_side": r["revoked_side"],
        "subsidiary_name": r["subsidiary_name"], "grants": r["grants"],
    } for r in parent]
    as_child = [{
        "id": r["id"], "status": r["status"], "accepted_at": _ts(r["accepted_at"]),
        "revoked_at": _ts(r["revoked_at"]), "revoked_side": r["revoked_side"],
        "parent_name": r["parent_name"],
    } for r in child]
    return ok({"as_parent": as_parent, "as_child": as_child})


@router.get("/org/links/{link_id}/members")
def list_members(link_id: str, user: CurrentUser = Depends(org_admin)):
    own = query_one("SELECT status FROM org_links WHERE id = %s AND parent_tenant_id = %s",
                    (link_id, user.tenant_id))
    if own is None:
        raise _link_not_found()
    rows = query(
        """SELECT u.id, u.email, u.full_name, u.status, g.granted_at
             FROM org_link_grants g JOIN users u ON u.id = g.user_id AND u.tenant_id = %s
            WHERE g.link_id = %s ORDER BY g.granted_at, u.id""", (user.tenant_id, link_id))
    return ok([{"user_id": r["id"], "email": r["email"], "full_name": r["full_name"],
                "status": r["status"], "granted_at": _ts(r["granted_at"])} for r in rows])


@router.get("/org/overview")
def overview(user: CurrentUser = Depends(get_current_user)):
    """What the screen needs to decide what to show: whether the caller may read
    consolidated views (and which tenants), and whether they administer links."""
    if user.is_machine:
        raise AppError("api_key_route_not_exposed", "This endpoint cannot be called with an API key.",
                       status_code=403, params={"reason": "internal tag 'organization'"})
    person = org_scope.live_person(user)
    can_manage = user.role == "admin" and person is not None \
        and person["status"] == "active" and person["role"] == "admin"
    try:
        scope = org_scope.resolve(user)
    except AppError as e:
        if e.code in ("org_not_entitled", "warehouse_scope_company_totals"):
            return ok({"entitled": False, "reason": e.code, "can_manage": can_manage,
                       "tenants": [], "unavailable": []})
        raise
    return ok({"entitled": True, "reason": None, "can_manage": can_manage,
               "tenants": [m.to_json() for m in scope.members], "unavailable": scope.unavailable_json()})


# -- GET /org/consolidated/* --------------------------------------------------

@router.get("/org/consolidated/committed-demand")
def consolidated_committed_demand(tenant_ids: Optional[str] = Query(default=None),
                                  user: CurrentUser = Depends(get_current_user)):
    return ok(views.committed_demand(org_scope.entitled(user, tenant_ids)))


@router.get("/org/consolidated/stock-signals")
def consolidated_stock_signals(tenant_ids: Optional[str] = Query(default=None),
                               user: CurrentUser = Depends(get_current_user)):
    return ok(views.stock_signals(org_scope.entitled(user, tenant_ids)))


@router.get("/org/consolidated/purchase-orders")
def consolidated_purchase_orders(
    tenant_ids: Optional[str] = Query(default=None),
    days: int = Query(default=views.DEFAULT_WINDOW_DAYS, ge=1, le=views.MAX_WINDOW_DAYS),
    user: CurrentUser = Depends(get_current_user),
):
    return ok(views.purchase_orders(org_scope.entitled(user, tenant_ids), days))


@router.get("/org/consolidated/budgets")
def consolidated_budgets(tenant_ids: Optional[str] = Query(default=None),
                         user: CurrentUser = Depends(get_current_user)):
    return ok(views.budgets(org_scope.entitled(user, tenant_ids)))
