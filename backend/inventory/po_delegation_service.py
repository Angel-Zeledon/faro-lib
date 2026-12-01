"""Purchase-order approval delegation: a substitute approver for a date range.

An approver (a user an admin flagged, see `po_approval_service`) can name a
substitute while they are away. Creating, listing and revoking a delegation is
served by `backend/api/v1/po_approvals.py` through the functions below (they
were Rust-only until the port back to Python). The decision path
(`po_approval_service.decide`) honours the rows with the same rules:

* never to yourself, never to a viewer, never to somebody inactive or outside
  the tenant; only a current approver may delegate (nothing to hand over
  otherwise);
* the dates are inclusive UTC days. Whether a delegation is in force is decided
  from them AT DECISION TIME (`ACTIVE_SQL`); there is no job that expires
  anything, so an expired or revoked delegation stops working immediately;
* a delegate can never exceed the delegator. At decision time the delegator
  must still be an approver, the order's destination warehouse must be inside
  the delegator's warehouse scope (fail closed: an unreadable scope is an empty
  one), and when the delegator asked for the order themselves the same
  self-approval limit applies to the delegate as would to the delegator. A
  delegation is never transitive: it lends the delegator's authority, not the
  authority the delegator was lent.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Optional

from backend.db.connection import query, query_one
from backend.errors import AppError

# "Today" is the UTC date: one clock for listing, creating and deciding, so they
# never disagree about whether a delegation is in force.
_TODAY = "(NOW() AT TIME ZONE 'UTC')::date"
ACTIVE_SQL = f"d.revoked_at IS NULL AND d.starts_on <= {_TODAY} AND d.ends_on >= {_TODAY}"
_STATUS_SQL = f"""CASE WHEN d.revoked_at IS NOT NULL THEN 'revoked'
                       WHEN d.ends_on < {_TODAY} THEN 'expired'
                       WHEN d.starts_on > {_TODAY} THEN 'scheduled'
                       ELSE 'active' END"""


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _name_of(full_name: Optional[str], email: Optional[str]) -> Optional[str]:
    return full_name or (email or "").split("@")[0] or None


def _shape(row: dict) -> dict:
    return {
        "id": row["id"],
        "delegator_id": row["delegator_id"],
        "delegator_name": _name_of(row["delegator_full_name"], row["delegator_email"]),
        "delegate_id": row["delegate_id"],
        "delegate_name": _name_of(row["delegate_full_name"], row["delegate_email"]),
        "starts_on": _iso(row["starts_on"]),
        "ends_on": _iso(row["ends_on"]),
        "note": row["note"],
        "status": row["status"],
        "created_by": row["created_by"],
        "created_at": _iso(row["created_at"]),
        "revoked_at": _iso(row["revoked_at"]),
        "revoked_by": row["revoked_by"],
    }


_SELECT = f"""SELECT d.id, d.delegator_id, d.delegate_id, d.starts_on, d.ends_on, d.note,
                     d.created_by, d.created_at, d.revoked_at, d.revoked_by,
                     {_STATUS_SQL} AS status,
                     dr.full_name AS delegator_full_name, dr.email AS delegator_email,
                     de.full_name AS delegate_full_name, de.email AS delegate_email
                FROM po_approval_delegations d
                LEFT JOIN users dr ON dr.id = d.delegator_id AND dr.tenant_id = d.tenant_id
                LEFT JOIN users de ON de.id = d.delegate_id AND de.tenant_id = d.tenant_id"""


# ── Authority at decision time ───────────────────────────────────────────────

def _scope_allows(tenant_id: str, user_id: str, destination: Optional[str]) -> bool:
    """Whether the delegator's warehouse scope covers the order's destination.
    Mirrors `warehouse_scope.in_scope` for a user known only by id, and fails
    closed: no row, an unreadable value or a stale id all mean "not covered"."""
    row = query_one("SELECT warehouse_scope FROM users WHERE id = %s AND tenant_id = %s",
                    (user_id, tenant_id))
    if row is None:
        return False
    raw = row["warehouse_scope"]
    if raw is None:
        return True
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return False
    ids = [str(i) for i in raw] if isinstance(raw, list) else []
    if not ids:
        return False
    names = {str(r["name"]).strip().casefold() for r in query(
        "SELECT name FROM warehouses WHERE tenant_id = %s AND id = ANY(%s)",
        (tenant_id, ids))}
    target = (destination or "").strip()
    if not target:
        from backend.auth import warehouse_scope as wscope
        target = wscope._tenant_default(tenant_id)
    return target.strip().casefold() in names


def active_for_delegate(tenant_id: str, delegate_id: str) -> list[dict]:
    """Delegations in force today for this person, oldest first."""
    rows = query(
        f"{_SELECT} WHERE d.tenant_id = %s AND d.delegate_id = %s AND {ACTIVE_SQL} "
        "ORDER BY d.created_at, d.id", (tenant_id, delegate_id))
    return [_shape(dict(r)) for r in rows]


def authority_for(tenant_id: str, delegate_id: str, po: dict, request_row: dict,
                  req: dict, decision: str = "approved") -> tuple[Optional[dict], bool]:
    """(delegation that lets `delegate_id` decide this request, had_candidates).

    Walks the delegations in force; the first whose delegator is still an
    approver, whose warehouse scope covers the order, and who could themselves
    decide this request, wins. `had_candidates` tells the caller a refusal is
    "your delegation does not reach this order" rather than "you may not".
    """
    from backend.inventory import po_approval_service as approvals
    candidates = active_for_delegate(tenant_id, delegate_id)
    for d in candidates:
        delegator = d["delegator_id"]
        if not approvals.is_approver(tenant_id, delegator):
            continue
        if not _scope_allows(tenant_id, delegator, po.get("destination_warehouse")):
            continue
        if decision == "approved" and request_row["requested_by"] == delegator:
            if not approvals.may_self_approve(request_row["amount"], req):
                continue
        return d, True
    return None, bool(candidates)



# ── Management: list, create, revoke ─────────────────────────────────────────

MAX_DAYS = 366
MAX_NOTE_LENGTH = 500


def not_found() -> AppError:
    return AppError("po_delegation_not_found", "Delegation not found", status_code=404)


def get(tenant_id: str, delegation_id: str) -> dict:
    row = query_one(f"{_SELECT} WHERE d.tenant_id = %s AND d.id = %s", (tenant_id, delegation_id))
    if row is None:
        raise not_found()
    return _shape(dict(row))


def candidates_for(tenant_id: str, user_id: str) -> list[dict]:
    """The people an approver may pick as a substitute; empty for anybody who is
    not a current approver (the same test as `po_approval_service.list_approvers`)."""
    if not _is_current_approver(tenant_id, user_id):
        return []
    rows = query(
        """SELECT id, COALESCE(NULLIF(full_name, ''), split_part(email, '@', 1)) AS name, role
             FROM users
            WHERE tenant_id = %s AND status = 'active' AND role IN ('admin', 'analyst') AND id <> %s
            ORDER BY full_name NULLS LAST, email""", (tenant_id, user_id))
    return [{"id": r["id"], "name": r["name"], "role": r["role"]} for r in rows]


def _is_current_approver(tenant_id: str, user_id: str) -> bool:
    return query_one(
        """SELECT id FROM users
            WHERE id = %s AND tenant_id = %s AND can_approve_po AND status = 'active'
              AND role IN ('admin', 'analyst')""", (user_id, tenant_id)) is not None


def list_for(tenant_id: str, user_id: str, *, everyone: bool) -> dict:
    sql = f"{_SELECT} WHERE d.tenant_id = %s"
    params: tuple = (tenant_id,)
    if not everyone:
        sql += " AND (d.delegator_id = %s OR d.delegate_id = %s)"
        params = (tenant_id, user_id, user_id)
    sql += " ORDER BY d.created_at DESC, d.id DESC"
    return {"items": [_shape(dict(r)) for r in query(sql, params)],
            "candidates": candidates_for(tenant_id, user_id)}


def _dates_invalid(message: str, **extra: Any) -> AppError:
    return AppError("po_delegation_dates_invalid", message, status_code=422,
                    params={"field": "ends_on", **extra})


def check_window(starts_on: date, ends_on: date, today: date) -> None:
    """Not backwards, not longer than MAX_DAYS, not already over."""
    if ends_on < starts_on:
        raise _dates_invalid("The end date cannot be before the start date")
    if (ends_on - starts_on).days + 1 > MAX_DAYS:
        raise _dates_invalid(f"A delegation cannot cover more than {MAX_DAYS} days", max_days=MAX_DAYS)
    if ends_on < today:
        raise _dates_invalid("The delegation would already be over")


def _as_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        raise AppError("date_invalid_iso", f"{field} must be an ISO date (YYYY-MM-DD)",
                       status_code=422, params={"field": field}) from None


def create(tenant_id: str, user_id: str, *, delegate_id: str, starts_on: str, ends_on: str,
           note: Optional[str]) -> dict:
    delegate_id = delegate_id.strip()
    start = _as_date(starts_on, "starts_on")
    end = _as_date(ends_on, "ends_on")
    if delegate_id == user_id:
        raise AppError("po_delegation_self", "You cannot delegate to yourself", status_code=422)
    today = query_one(f"SELECT {_TODAY} AS today")["today"]
    check_window(start, end, today)
    if not _is_current_approver(tenant_id, user_id):
        raise AppError("po_delegation_not_approver", "Only an approver can delegate approvals",
                       status_code=403)
    target = query_one("SELECT role, status FROM users WHERE id = %s AND tenant_id = %s",
                       (delegate_id, tenant_id))
    if target is None:
        raise AppError("user_not_found", "User not found", status_code=404)
    if target["role"] not in ("admin", "analyst"):
        raise AppError("po_delegation_delegate_role",
                       "Only an admin or an analyst can stand in as an approver", status_code=409)
    if target["status"] != "active":
        raise AppError("po_delegation_delegate_inactive", "That user is not active", status_code=409)
    clean_note = (note or "").strip()[:MAX_NOTE_LENGTH] or None
    overlap = query_one(
        """SELECT 1 AS one FROM po_approval_delegations
            WHERE tenant_id = %s AND delegator_id = %s AND delegate_id = %s
              AND revoked_at IS NULL AND starts_on <= %s AND ends_on >= %s LIMIT 1""",
        (tenant_id, user_id, delegate_id, end, start))
    if overlap is not None:
        raise AppError("po_delegation_overlap",
                       "You already delegate to that person in those dates", status_code=409)
    created = query_one(
        """INSERT INTO po_approval_delegations
               (tenant_id, delegator_id, delegate_id, starts_on, ends_on, note, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (tenant_id, user_id, delegate_id, start, end, clean_note, user_id))
    return get(tenant_id, created["id"])


def revoke(tenant_id: str, user_id: str, role: str, delegation_id: str) -> tuple[dict, bool]:
    """(delegation, changed). Its giver or an admin may end it; for anybody else
    it does not exist. Two simultaneous revocations stamp it once."""
    current = get(tenant_id, delegation_id)
    if current["delegator_id"] != user_id and role != "admin":
        raise not_found()
    if current["revoked_at"] is not None:
        return current, False
    won = query_one(
        """UPDATE po_approval_delegations SET revoked_at = NOW(), revoked_by = %s
            WHERE id = %s AND tenant_id = %s AND revoked_at IS NULL RETURNING id""",
        (user_id, delegation_id, tenant_id))
    return get(tenant_id, delegation_id), won is not None
