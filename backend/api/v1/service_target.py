"""
What the company's service level means — read it, choose it.

GET /inventory/service-target   any signed-in user (viewer included)
PUT /inventory/service-target   analyst or admin; company-wide; audited

`cycle` (default): probability of no stock-out per replenishment cycle.
`fill_rate`: share of the units demanded that are served from stock.
The logic lives in `backend/inventory/service_target.py`; the math in
`backend/inventory/service.py` (`_fill_rate_z`).
"""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend import audit
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.inventory import service_target as svc
from backend.schemas.common import ok

router = APIRouter(prefix="/inventory/service-target", tags=["inventory-service-target"])


class ServiceTargetBody(BaseModel):
    # Typed loosely on purpose: the service validates and answers with a
    # stable AppError code the frontend can translate.
    service_target: str


@router.get("")
def get_service_target(user: CurrentUser = Depends(get_current_user)):
    return ok(svc.get_service_target(user.tenant_id))


@router.put("")
def put_service_target(
    body: ServiceTargetBody,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    wscope.require_company_setting(user)  # governs every warehouse
    previous = svc.get_service_target(user.tenant_id)
    saved = svc.set_service_target(user.tenant_id, body.service_target)
    audit.note(request, target_id="service_target", label="service level definition",
               before={"service_target": previous["service_target"],
                       "source": previous["source"]},
               after={"service_target": saved["service_target"]})
    return ok(saved)
