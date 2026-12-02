"""
Cost centers, approval chains and an order's cost-center attribution.

* GET   /cost-centers                      the tree (flat, with path and depth)
* POST  /cost-centers                      admin
* PATCH /cost-centers/{id}                 admin: code, name, parent, active
* GET   /cost-centers/spend                ordered value per center and period
* GET   /approval-chains                   chains, bands, levels with names
* POST  /approval-chains                   admin
* PATCH /approval-chains/{id}              admin: name, active, bands
* POST  /approval-chains/evaluate          what the chain says about a value
* PUT   /inventory/po/{id}/cost-center     attribute an order to a center

Centers and chains are NEVER deleted (an order, a budget and an approval keep
pointing at them): they are deactivated. Writes to either are company-wide
settings, so a user limited to some warehouses is refused. The tag is the
approvals' own (INTERNAL in `api/public_surface.py`): who may approve what is a
person's decision.

The decision path (request, approve, reject, the send gate) is
`inventory/po_chain_service.py`; the rules both share are
`inventory/cost_center_chain_core.py`.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above, require_role
from backend.inventory import cost_center_chain_core as core
from backend.inventory import cost_center_service as service
from backend.inventory.roi_service import format_po_number
from backend.schemas.common import ok

router = APIRouter(tags=["inventory-approvals"])


def admin_company_wide(user: CurrentUser = Depends(require_role("admin"))) -> CurrentUser:
    """An admin, and one who sees every warehouse: centers and chains govern all."""
    wscope.require_company_setting(user)
    return user


class CenterCreate(BaseModel):
    code: str = Field(min_length=1, max_length=service.MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=service.MAX_NAME_LENGTH)
    parent_id: Optional[str] = Field(default=None, max_length=64)
    active: bool = None  # type: ignore[assignment]  # absent means true; null is refused


class CenterUpdate(BaseModel):
    # Everything optional, but none of code / name / active may be null.
    code: str = Field(default=None, min_length=1, max_length=service.MAX_CODE_LENGTH)  # type: ignore[assignment]
    name: str = Field(default=None, min_length=1, max_length=service.MAX_NAME_LENGTH)  # type: ignore[assignment]
    parent_id: Optional[str] = Field(default=None, max_length=64)
    active: bool = None  # type: ignore[assignment]


class ChainCreate(BaseModel):
    name: str = Field(min_length=1, max_length=service.MAX_NAME_LENGTH)
    cost_center_id: Optional[str] = Field(default=None, max_length=64)
    active: bool = None  # type: ignore[assignment]
    bands: list[Any] = Field(min_length=1, max_length=core.MAX_BANDS)


class ChainUpdate(BaseModel):
    name: str = Field(default=None, min_length=1, max_length=service.MAX_NAME_LENGTH)  # type: ignore[assignment]
    cost_center_id: Optional[str] = Field(default=None, max_length=64)   # accepted, never changes
    active: bool = None  # type: ignore[assignment]
    bands: list[Any] = Field(default=None, min_length=1, max_length=core.MAX_BANDS)  # type: ignore[assignment]


class EvaluateBody(BaseModel):
    cost_center_id: Optional[str] = Field(default=None, max_length=64)
    amount: Optional[float] = Field(default=None, le=service.MAX_AMOUNT)
    escalate: bool = None  # type: ignore[assignment]


class PoCostCenterBody(BaseModel):
    cost_center_id: Optional[str] = Field(max_length=64)   # required; null clears it


# ── Cost centers ─────────────────────────────────────────────────────────────

@router.get("/cost-centers")
def list_cost_centers(user: CurrentUser = Depends(get_current_user)):
    return ok(service.list_centers(user.tenant_id))


@router.post("/cost-centers", status_code=201)
def create_cost_center(body: CenterCreate, user: CurrentUser = Depends(admin_company_wide)):
    row = service.create_center(user.tenant_id, user.user_id, body.code, body.name, body.parent_id,
                                body.active if "active" in body.model_fields_set else None)
    record_event(user.tenant_id, user.user_id, "cost_center.created", resource=row["id"],
                 details={"code": row["code"], "cost_center_name": row["name"]})
    return ok({"id": row["id"], "code": row["code"], "name": row["name"],
               "parent_id": row["parent_id"], "active": row["active"],
               "created_at": row["created_at"], "updated_at": row["updated_at"]})


# Declared before `/cost-centers/{center_id}` so "spend" is never read as an id.
@router.get("/cost-centers/spend")
def cost_center_spend(
    from_: Optional[str] = Query(default=None, alias="from"),
    to: Optional[str] = Query(default=None),
    user: CurrentUser = Depends(get_current_user),
):
    # The figures span every warehouse's orders: not for a user limited to some.
    wscope.require_company_wide(user)
    return ok(service.spend(user.tenant_id, from_, to))


@router.patch("/cost-centers/{center_id}")
def update_cost_center(center_id: str, body: CenterUpdate,
                       user: CurrentUser = Depends(admin_company_wide)):
    fields = {k: getattr(body, k) for k in body.model_fields_set
              if k in ("code", "name", "parent_id", "active")}
    out = service.update_center(user.tenant_id, user.user_id, center_id, fields)
    if out["changed"]:
        record_event(user.tenant_id, user.user_id, "cost_center.updated", resource=center_id,
                     details={"code": out["code"], "cost_center_name": out["name"],
                              "active": out["active"]})
    return ok(out)


# ── Approval chains ──────────────────────────────────────────────────────────

@router.get("/approval-chains")
def list_approval_chains(user: CurrentUser = Depends(get_current_user)):
    return ok(service.list_chains(user.tenant_id))


@router.post("/approval-chains", status_code=201)
def create_approval_chain(body: ChainCreate, user: CurrentUser = Depends(admin_company_wide)):
    chain_id, name, levels = service.create_chain(
        user.tenant_id, user.user_id, body.name, body.cost_center_id,
        body.active if "active" in body.model_fields_set else None, body.bands)
    record_event(user.tenant_id, user.user_id, "approval_chain.created", resource=chain_id,
                 details={"chain_name": name, "levels": levels})
    return ok(service.chain_view(user.tenant_id, chain_id))


@router.post("/approval-chains/evaluate")
def evaluate_approval_chain(body: EvaluateBody, user: CurrentUser = Depends(get_current_user)):
    """What the chain says about a value. A POST because of the body, read-only:
    any signed-in person may ask (the order screen previews it before anybody
    commits)."""
    return ok(service.evaluate(user.tenant_id, body.cost_center_id, body.amount,
                               bool(body.escalate) if "escalate" in body.model_fields_set else False))


@router.patch("/approval-chains/{chain_id}")
def update_approval_chain(chain_id: str, body: ChainUpdate,
                          user: CurrentUser = Depends(admin_company_wide)):
    fields = {k: getattr(body, k) for k in body.model_fields_set if k in ("name", "active", "bands")}
    changed = service.update_chain(user.tenant_id, user.user_id, chain_id, fields)
    view = service.chain_view(user.tenant_id, chain_id)
    if changed is None:
        view["changed"] = False
        return ok(view)
    name, levels, active = changed
    record_event(user.tenant_id, user.user_id, "approval_chain.updated", resource=chain_id,
                 details={"chain_name": name, "levels": levels, "active": active})
    view["changed"] = True
    return ok(view)


# ── Attribution of an order ──────────────────────────────────────────────────

@router.put("/inventory/po/{po_log_id}/cost-center")
def set_po_cost_center(
    po_log_id: str,
    body: PoCostCenterBody,
    user: CurrentUser = Depends(require_analyst_or_above),
    _scope: None = Depends(wscope.po_guard),
):
    r = service.set_po_cost_center(user.tenant_id, po_log_id, body.cost_center_id)
    if not r["changed"]:
        return ok({"po_log_id": po_log_id, "cost_center_id": r["current"], "changed": False})
    record_event(user.tenant_id, user.user_id, "purchase.order_cost_center_set", resource=po_log_id,
                 details={"reference": format_po_number(r["po_number"], po_log_id),
                          "cost_center": r["target_code"]})
    return ok({"po_log_id": po_log_id, "cost_center_id": r["target"], "changed": True})
