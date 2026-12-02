"""
Contract renewal and expiry tracking for blanket supply contracts.

* GET  /supply-contracts/renewals               active contracts with their end
  date, notice deadline, bucket, auto-renew flag and a committed-vs-delivered
  summary.
* GET  /supply-contracts/{root_id}/comparison   committed units against delivered
  units over the term.
* POST /supply-contracts/{root_id}/renew        the next term as a NEW DRAFT
  contract (a new lineage, not a new revision).

The tag is the contracts' own (INTERNAL in `api/public_surface.py`). This router
must be included BEFORE `supply_contracts`, whose `GET /supply-contracts/{root_id}`
would otherwise read the literal "renewals" as a contract id.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.inventory import contract_renewal as renewal
from backend.inventory import contract_renewal_service as service
from backend.schemas.common import ok

router = APIRouter(tags=["supply-contracts"])


class RenewBody(BaseModel):
    # The revision the person was looking at: a stale screen is refused (409).
    expected_revision: int = Field(ge=1)


@router.get("/supply-contracts/renewals")
def list_renewals(
    within_days: int = Query(default=renewal.DEFAULT_WITHIN_DAYS, ge=1, le=renewal.MAX_WITHIN_DAYS),
    bucket: Optional[str] = Query(default=None, pattern="^(expired|notice_passed|due_soon|upcoming)$"),
    user: CurrentUser = Depends(get_current_user),
):
    return ok(service.renewals_list(user.tenant_id, wscope.scope_names(user), within_days, bucket))


@router.get("/supply-contracts/{root_id}/comparison")
def contract_comparison(root_id: str, user: CurrentUser = Depends(get_current_user)):
    return ok(service.comparison(user.tenant_id, wscope.scope_names(user), root_id))


@router.post("/supply-contracts/{root_id}/renew", status_code=201)
def renew_contract(root_id: str, body: RenewBody,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    r = service.renew(user.tenant_id, user.user_id, wscope.scope_names(user), root_id,
                      body.expected_revision)
    new_id = r["new_id"]
    record_event(user.tenant_id, user.user_id, "supply_contract.renewed", resource=new_id,
                 details={"customer": r["customer"], "lines": r["lines"], "revision": 1,
                          "status": "draft", "renewed_from": root_id})
    return ok({
        "root_id": new_id,
        "id": new_id,
        "revision": 1,
        "status": "draft",
        "customer": r["customer"],
        "renewed_from_root_id": root_id,
        "period_start": r["period_start"].isoformat(),
        "period_end": r["period_end"].isoformat(),
        "schedule_kind": r["schedule_kind"],
        "releases": r["releases"],
        "prices_carried": r["prices_carried"],
        "materialised": 0,
    })
