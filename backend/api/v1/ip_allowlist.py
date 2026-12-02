"""Admin routes of the per-tenant IP allowlist.

    GET    /ip-allowlist                 the screen's whole state
    POST   /ip-allowlist/entries         add an address or range (201)
    DELETE /ip-allowlist/entries/{id}    remove one
    PUT    /ip-allowlist/policy          enable or disable the allowlist

Enforcement is `backend/ip_allowlist/service.py` (called by the auth guard, login
and refresh). Admin only, on every tier, never callable with an API key (an
integration must not edit who may reach the account: internal tag
`ip-allowlist`).

The lockout guard, in the spirit of SSO "require": a change that would leave the
caller's own current address outside an ENABLED allowlist is refused
(`ip_allowlist_lockout`), so an admin cannot cut themselves off. It covers
enabling, and deleting the entry that covers the caller. A caller whose address
cannot be read cannot enable (`ip_allowlist_address_unknown`).
"""

from __future__ import annotations

from datetime import timezone
from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth.guards import CurrentUser, require_admin_even_if_suspended
from backend.db.connection import execute, query, query_one, transaction
from backend.entitlements.service import take_tenant_lock
from backend.errors import AppError
from backend.ip_allowlist import service as ipa
from backend.schemas.common import ok
from backend.utils.ids import generate_id

router = APIRouter(prefix="/ip-allowlist", tags=["ip-allowlist"])

LABEL_MAX = 100


class EntryBody(BaseModel):
    cidr: str
    label: str = Field("", max_length=LABEL_MAX)


class PolicyBody(BaseModel):
    enabled: bool


def _iso(dt) -> Optional[str]:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def _view(tenant_id: str, caller) -> dict:
    entries = query(
        "SELECT id, cidr, label, created_by, created_at FROM ip_allowlist_entries "
        "WHERE tenant_id = %s ORDER BY created_at, id",
        (tenant_id,),
    )
    policy = query_one("SELECT enabled FROM ip_allowlist_policies WHERE tenant_id = %s", (tenant_id,))
    cidrs = [e["cidr"] for e in entries]
    return {
        "enabled": bool(policy and policy["enabled"]),
        "entries": [
            {"id": e["id"], "cidr": e["cidr"], "label": e["label"],
             "created_by": e["created_by"], "created_at": _iso(e["created_at"])}
            for e in entries
        ],
        "your_ip": str(caller) if caller is not None else None,
        "your_ip_covered": caller is not None and ipa.any_covers(cidrs, caller),
        "max_entries": ipa.MAX_ENTRIES,
    }


def _record_change(user: CurrentUser, reason: str, cidr: Optional[str] = None,
                   label: Optional[str] = None) -> None:
    details = {}
    if cidr:
        details["cidr"] = cidr
    if label:
        details["label"] = label
    record_event(user.tenant_id, user.user_id, "account.ip_allowlist_changed",
                 details=details, reason=reason)


def _lockout(ip) -> AppError:
    return AppError(
        "ip_allowlist_lockout",
        "This change would lock you out: your current IP address would not be allowed.",
        status_code=409, params={"ip": str(ip)},
    )


def _address_unknown() -> AppError:
    return AppError(
        "ip_allowlist_address_unknown",
        "Your IP address could not be determined, so the allowlist cannot be enabled safely.",
        status_code=409,
    )


def _must_cover_caller(cidrs: list[str], caller) -> None:
    if caller is None:
        raise _address_unknown()
    if not ipa.any_covers(cidrs, caller):
        raise _lockout(caller)


@router.get("")
def get_allowlist(request: Request, user: CurrentUser = Depends(require_admin_even_if_suspended)):
    return ok(_view(user.tenant_id, ipa.client_ip_of(request)))


@router.post("/entries", status_code=201)
def add_entry(body: EntryBody, request: Request, user: CurrentUser = Depends(require_admin_even_if_suspended)):
    cidr = ipa.parse_cidr(body.cidr)
    if cidr is None:
        raise AppError(
            "ip_allowlist_invalid_cidr",
            "Enter an IPv4 or IPv6 address, or a range such as 203.0.113.0/24.",
            status_code=422,
        )
    label = body.label.strip()

    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        existing = query_one(
            "SELECT COUNT(*) AS n FROM ip_allowlist_entries WHERE tenant_id = %s",
            (user.tenant_id,), conn=conn,
        )["n"]
        if existing >= ipa.MAX_ENTRIES:
            raise AppError(
                "ip_allowlist_limit_reached",
                "The allowlist is full. Remove an entry or use a wider range.",
                status_code=409, params={"limit": ipa.MAX_ENTRIES},
            )
        inserted = query(
            """INSERT INTO ip_allowlist_entries (id, tenant_id, cidr, label, created_by)
               VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, cidr) DO NOTHING
            RETURNING id""",
            (generate_id("ipa"), user.tenant_id, cidr, label, user.user_id), conn=conn,
        )
        if not inserted:
            raise AppError(
                "ip_allowlist_duplicate_entry",
                "That address or range is already in the allowlist.",
                status_code=409, params={"cidr": cidr},
            )
    _record_change(user, "ip_allowlist_entry_added", cidr, label)
    return ok(_view(user.tenant_id, ipa.client_ip_of(request)))


@router.delete("/entries/{entry_id}")
def delete_entry(entry_id: str, request: Request, user: CurrentUser = Depends(require_admin_even_if_suspended)):
    caller = ipa.client_ip_of(request)
    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        found = query_one(
            "SELECT cidr, label FROM ip_allowlist_entries WHERE id = %s AND tenant_id = %s",
            (entry_id, user.tenant_id), conn=conn,
        )
        if not found:
            raise AppError("ip_allowlist_entry_not_found", "Allowlist entry not found.", status_code=404)
        policy = query_one(
            "SELECT enabled FROM ip_allowlist_policies WHERE tenant_id = %s",
            (user.tenant_id,), conn=conn,
        )
        if policy and policy["enabled"]:
            remaining = [r["cidr"] for r in query(
                "SELECT cidr FROM ip_allowlist_entries WHERE tenant_id = %s AND id <> %s",
                (user.tenant_id, entry_id), conn=conn,
            )]
            _must_cover_caller(remaining, caller)
        execute("DELETE FROM ip_allowlist_entries WHERE id = %s AND tenant_id = %s",
                (entry_id, user.tenant_id), conn=conn)
    _record_change(user, "ip_allowlist_entry_removed", found["cidr"], found["label"])
    return ok({"deleted": entry_id})


@router.put("/policy")
def set_policy(body: PolicyBody, request: Request, user: CurrentUser = Depends(require_admin_even_if_suspended)):
    enable = body.enabled
    caller = ipa.client_ip_of(request)
    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        current = query_one(
            "SELECT enabled FROM ip_allowlist_policies WHERE tenant_id = %s",
            (user.tenant_id,), conn=conn,
        )
        was_enabled = bool(current and current["enabled"])
        if enable:
            entries = [r["cidr"] for r in query(
                "SELECT cidr FROM ip_allowlist_entries WHERE tenant_id = %s",
                (user.tenant_id,), conn=conn,
            )]
            _must_cover_caller(entries, caller)
        execute(
            """INSERT INTO ip_allowlist_policies (tenant_id, enabled, updated_at, updated_by)
               VALUES (%s, %s, NOW(), %s)
               ON CONFLICT (tenant_id) DO UPDATE SET enabled = EXCLUDED.enabled,
                   updated_at = NOW(), updated_by = EXCLUDED.updated_by""",
            (user.tenant_id, enable, user.user_id), conn=conn,
        )
    if enable != was_enabled:
        _record_change(user, "ip_allowlist_enabled" if enable else "ip_allowlist_disabled")
    return ok(_view(user.tenant_id, caller))
