"""
Admin-only tenant data export (ZIP) and cascade delete — Costa Rica Ley 8968
/ GDPR-style right to export & erasure. Router stays thin; all logic lives in
backend/tenants/data_export.py.
"""
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, require_admin
from backend.errors import AppError, internal_error
from backend.schemas.common import ok
from backend.tenants import data_export
from backend.tenants.service import get_tenant

router = APIRouter(prefix="/tenant", tags=["tenant"])
log = logging.getLogger(__name__)


class DeleteTenantRequest(BaseModel):
    # The caller must type either the tenant's own slug or the literal word
    # "DELETE" so the endpoint can never fire by accident (e.g. a stray
    # request with an empty body).
    confirm: str


@router.get("/export")
def export_tenant_data(user: CurrentUser = Depends(require_admin)):
    """Streams a ZIP with every table this tenant owns, scoped to tenant_id."""
    wscope.require_company_wide(user)  # company totals: not for a warehouse-scoped user
    try:
        zip_bytes = data_export.build_export_zip(user.tenant_id)
    except AppError:
        raise  # a missing company already carries its 404 and its code
    except ValueError as exc:
        raise internal_error(exc, "tenant export")

    filename = f"stockai_export_{user.tenant_id}_{date.today().isoformat()}.zip"
    return StreamingResponse(
        iter([zip_bytes]),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("")
def delete_tenant_data(body: DeleteTenantRequest, user: CurrentUser = Depends(require_admin)):
    """Cascade-deletes the caller's tenant and ALL of its data. Irreversible."""
    wscope.require_company_wide(user)  # company totals: not for a warehouse-scoped user
    tenant = get_tenant(user.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")

    confirm = body.confirm.strip()
    if confirm != tenant["slug"] and confirm.upper() != "DELETE":
        raise HTTPException(
            status_code=400,
            detail="Confirmation required: pass the tenant's slug or the literal 'DELETE'.",
        )

    # A subscription that still renews would keep charging a card for an
    # account that no longer exists — and nothing here could ever stop it,
    # because the erasure takes the record of it too. Cancel first.
    from backend.billing.entitlement import grants_access
    from backend.billing import service as billing_svc
    now = billing_svc.utcnow()
    live = [r for r in billing_svc.subscriptions_for(user.tenant_id)
            if grants_access(billing_svc.state_of(r), now)
            and not (r.get("status") == "canceled" or r.get("cancel_at_period_end"))]
    if live:
        from backend.errors import AppError
        raise AppError(
            "tenant_has_active_subscription",
            "Cancel the plan's subscription before erasing the account.",
            status_code=409, params={"provider": live[0]["provider"]},
        )

    result = data_export.delete_tenant(user.tenant_id)
    log.warning("[tenant] tenant=%s ERASED by user=%s", user.tenant_id, user.user_id)
    return ok(result)
