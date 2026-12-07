"""
Planned promotions and the uplift StockAI learned for them
(see `inventory/promotion_service.py`).

Warehouse scope: a promotion for the whole company changes the demand every
warehouse plans against, so a user limited to some warehouses may read it but
not change it; a promotion that names a warehouse is the business of whoever
holds that warehouse.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.inventory import promotion_service as svc
from backend.schemas.common import ok

router = APIRouter(tags=["inventory-promotions"])


class PromotionBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    start_date: str
    end_date: str
    mechanic: str
    discount_pct: Optional[float] = Field(default=None, gt=0, le=100)
    promo_price: Optional[float] = Field(default=None, gt=0, le=1e12)
    scope_type: str
    scope_values: list[str] = Field(min_length=1, max_length=svc.MAX_SCOPE_VALUES)
    warehouse: Optional[str] = Field(default=None, max_length=200)
    # What the person expects, used only while there is no history to learn from.
    typed_multiplier: float = Field(default=1.0, gt=0, le=50)
    note: Optional[str] = Field(default=None, max_length=1000)


class PromotionPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    mechanic: Optional[str] = None
    discount_pct: Optional[float] = Field(default=None, gt=0, le=100)
    promo_price: Optional[float] = Field(default=None, gt=0, le=1e12)
    scope_type: Optional[str] = None
    scope_values: Optional[list[str]] = Field(default=None, min_length=1, max_length=svc.MAX_SCOPE_VALUES)
    warehouse: Optional[str] = Field(default=None, max_length=200)
    typed_multiplier: Optional[float] = Field(default=None, gt=0, le=50)
    note: Optional[str] = Field(default=None, max_length=1000)
    active: Optional[bool] = None


def _visible(user: CurrentUser, rows: list[dict]) -> list[dict]:
    """Company-wide promotions plus those of the caller's warehouses."""
    if not wscope.is_scoped(user):
        return rows
    return [r for r in rows if not r.get("warehouse") or wscope.in_scope(user, r["warehouse"])]


@router.get("/promotions")
def list_promotions(user: CurrentUser = Depends(get_current_user)):
    """List planned promotions with the uplift learned for each and, once measured, planned vs actual."""
    rows = _visible(user, svc.list_promotions(user.tenant_id))
    return ok({"items": rows, "mechanics": list(svc.MECHANICS)})


@router.post("/promotions", status_code=201)
def create_promotion(body: PromotionBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """Plan a promotion; StockAI learns its uplift from the company history and lifts purchase demand in its window."""
    _wh = (body.warehouse or "").strip() or None
    if _wh:
        wscope.require_in_scope(user, _wh)
    else:
        wscope.require_company_setting(user)
    return ok(svc.create(user.tenant_id, user.user_id, body.model_dump()))


@router.post("/promotions/evaluate-due")
def evaluate_due_promotions(user: CurrentUser = Depends(require_analyst_or_above)):
    """Measure every finished, unmeasured promotion against what really sold."""
    wscope.require_company_setting(user)
    return ok({"items": svc.evaluate_due(user.tenant_id)})


@router.get("/promotions/sibling-effects")
def promotion_sibling_effects(
    scope_type: str = Query(..., max_length=20),
    scope_values: list[str] = Query(..., max_length=svc.MAX_SCOPE_VALUES),
    user: CurrentUser = Depends(get_current_user),
):
    """What past promotions of these SKUs did to the other SKUs of their category or supplier (cannibalisation and halo), read-only; changes no forecast or purchase."""
    return ok(svc.sibling_effects(user.tenant_id, scope_type, scope_values))


@router.get("/promotions/{promotion_id}")
def get_promotion(promotion_id: str, user: CurrentUser = Depends(get_current_user)):
    """Read one promotion with its learned uplift and outcome."""
    row = svc.require(user.tenant_id, promotion_id)
    if row.get("warehouse"):
        wscope.require_in_scope(user, row["warehouse"])
    return ok(row)


@router.patch("/promotions/{promotion_id}")
def patch_promotion(promotion_id: str, body: PromotionPatch,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    """Change a promotion that has not been measured yet; the uplift is learned again."""
    row = svc.require(user.tenant_id, promotion_id)
    _wh = row.get("warehouse")
    if _wh:
        wscope.require_in_scope(user, _wh)
    else:
        wscope.require_company_setting(user)
    data = body.model_dump(exclude_none=True)
    if "warehouse" in data:
        _wh = data["warehouse"].strip() or None
        if _wh:
            wscope.require_in_scope(user, _wh)
        else:
            wscope.require_company_setting(user)
    return ok(svc.update(user.tenant_id, promotion_id, data))


@router.delete("/promotions/{promotion_id}", status_code=204)
def delete_promotion(promotion_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    """Delete a promotion that has not been measured yet."""
    row = svc.require(user.tenant_id, promotion_id)
    _wh = row.get("warehouse")
    if _wh:
        wscope.require_in_scope(user, _wh)
    else:
        wscope.require_company_setting(user)
    svc.delete(user.tenant_id, promotion_id)


@router.post("/promotions/{promotion_id}/refresh-uplift")
def refresh_promotion_uplift(promotion_id: str,
                             user: CurrentUser = Depends(require_analyst_or_above)):
    """Learn the uplift again from the history as it is now."""
    row = svc.require(user.tenant_id, promotion_id)
    _wh = row.get("warehouse")
    if _wh:
        wscope.require_in_scope(user, _wh)
    else:
        wscope.require_company_setting(user)
    return ok(svc.refresh_uplift(user.tenant_id, promotion_id))


@router.post("/promotions/{promotion_id}/evaluate")
def evaluate_promotion(promotion_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    """Measure a finished promotion and store planned vs actual; a measured promotion is history."""
    row = svc.require(user.tenant_id, promotion_id)
    _wh = row.get("warehouse")
    if _wh:
        wscope.require_in_scope(user, _wh)
    else:
        wscope.require_company_setting(user)
    return ok(svc.evaluate(user.tenant_id, promotion_id))
