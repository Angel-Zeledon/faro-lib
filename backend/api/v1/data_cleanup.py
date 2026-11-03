"""Bulk clear of stock or suppliers after a bad upload, and its undo.

Admin only, company-wide, the company's name typed to confirm, and never
callable with an API key (`data-cleanup` is in INTERNAL_TAGS): an integration
with a write key must not be able to empty a company's inventory. The work and
its safety rules live in backend/inventory/bulk_clear.py.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from backend import audit
from backend.auth.guards import CurrentUser, get_current_user, require_verified_admin
from backend.db.connection import query_one
from backend.errors import AppError
from backend.inventory import bulk_clear
from backend.auth import warehouse_scope as wscope
from backend.schemas.common import ok

router = APIRouter(prefix="/data-cleanup", tags=["data-cleanup"])


class ClearRequest(BaseModel):
    # The company's name, typed by the person: a misclick cannot empty a company.
    confirm: Optional[str] = Field(default=None, max_length=300)


def _check_confirm(user: CurrentUser, typed: Optional[str]) -> None:
    row = query_one("SELECT name FROM tenants WHERE id = %s", (user.tenant_id,)) or {}
    if not bulk_clear.confirm_matches(row.get("name"), typed):
        raise AppError("cleanup_confirm_mismatch",
                       "Type the company's name exactly to confirm.", status_code=400)


@router.get("")
def list_cleanups(user: CurrentUser = Depends(get_current_user)):
    """The recent clears (to offer their undo) and the exact name the
    confirmation asks for, so the screen can show what to type."""
    row = query_one("SELECT name FROM tenants WHERE id = %s", (user.tenant_id,)) or {}
    return ok({"company_name": row.get("name"), "items": bulk_clear.recent(user.tenant_id)})


@router.post("/inventory")
def clear_inventory(body: ClearRequest, request: Request,
                    user: CurrentUser = Depends(require_verified_admin)):
    wscope.require_company_wide(user)
    _check_confirm(user, body.confirm)
    result = bulk_clear.clear_inventory(user.tenant_id, user.user_id)
    audit.note(request, target_id=result["id"], label="inventory",
               after={"rows_cleared": result["row_count"]})
    return ok(result)


@router.post("/suppliers")
def clear_suppliers(body: ClearRequest, request: Request,
                    user: CurrentUser = Depends(require_verified_admin)):
    wscope.require_company_wide(user)
    _check_confirm(user, body.confirm)
    result = bulk_clear.clear_suppliers(user.tenant_id, user.user_id)
    audit.note(request, target_id=result["id"], label="suppliers",
               after={"suppliers_deactivated": result["row_count"]})
    return ok(result)


@router.post("/{cleanup_id}/restore")
def restore_cleanup(cleanup_id: str, request: Request,
                    user: CurrentUser = Depends(require_verified_admin)):
    wscope.require_company_wide(user)
    result = bulk_clear.restore(user.tenant_id, cleanup_id, user.user_id)
    audit.note(request, target_id=cleanup_id, label=result["kind"],
               after={"restored": result["restored_count"], "skipped": result["skipped_count"]})
    return ok(result)
