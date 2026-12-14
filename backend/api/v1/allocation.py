"""Stock allocation among committed customers (originally ported
from the Rust API, retired 2026-11-30; the logic is in
`backend/inventory/allocation_service.py`).

Routes (all `/api/v1/allocation/...`):
* `GET  /priorities`   tiers, fair-share tiers, customers with no tier yet
* `PUT  /priorities`   analyst: set / clear customer tiers, set fair-share tiers
* `POST /preview`      any signed-in role: one SKU's allocation, with what-if
* `POST /apply`        analyst: record reservations (needs the preview's hash)
* `POST /release`      analyst: release a SKU's active reservations
* `GET  /reservations` active reservations, flagged stale when the order moved
* `GET  /overview`     every SKU with open commitments: who is short

Its own tag, INTERNAL in `api/public_surface.py`: sharing scarce stock among
customers is a decision recorded under a person's name. Stock is a company-wide
figure, so a caller limited to some warehouses is refused on every route
(`warehouse_scope_company_totals`), like the other company-wide totals.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, StrictInt, field_validator

from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.inventory import allocation_service as svc
from backend.inventory.allocation_core import MAX_TIER, MIN_TIER, to_micro
from backend.schemas.common import ok

router = APIRouter(tags=["allocation"])

MAX_CUSTOMER_LENGTH = 200
MAX_PRIORITY_ROWS = 500
MAX_EXTRA_ARRIVALS = 20
MAX_YEARS_AHEAD = 10
MAX_QUANTITY = 1e9


def _reader(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Any signed-in role, company-wide callers only."""
    wscope.require_company_wide(user)
    return user


def _writer(user: CurrentUser = Depends(require_analyst_or_above)) -> CurrentUser:
    """Analyst or above (and the expired-trial read-only guard), company-wide only."""
    wscope.require_company_wide(user)
    return user


def _tier(v: int) -> int:
    if not (MIN_TIER <= v <= MAX_TIER):
        raise ValueError(f"Tier must be between {MIN_TIER} and {MAX_TIER}")
    return v


class PriorityRow(BaseModel):
    customer: str = Field(min_length=1, max_length=MAX_CUSTOMER_LENGTH)
    tier: Optional[StrictInt]

    @field_validator("customer")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("String should have at least 1 character")
        return v

    @field_validator("tier")
    @classmethod
    def _range(cls, v: Optional[int]) -> Optional[int]:
        return None if v is None else _tier(v)


class OverrideRow(PriorityRow):
    """A what-if override: the tier is required (an override cannot clear)."""
    tier: StrictInt


class ExtraArrival(BaseModel):
    date: dt.date
    quantity: float = Field(gt=0, le=MAX_QUANTITY, allow_inf_nan=False)

    @field_validator("date")
    @classmethod
    def _window(cls, d: dt.date) -> dt.date:
        today = dt.date.today()
        if d < today or d > today + dt.timedelta(days=365 * MAX_YEARS_AHEAD):
            raise ValueError("The date must be between today and ten years ahead")
        return d


def _fair_tiers(v: Optional[list[StrictInt]]) -> Optional[list[int]]:
    if v is None:
        return None
    return sorted({_tier(t) for t in v})


class PrioritiesBody(BaseModel):
    priorities: Optional[list[PriorityRow]] = Field(default=None, max_length=MAX_PRIORITY_ROWS)
    fair_share_tiers: Optional[list[StrictInt]] = None


class PreviewBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)
    tier_overrides: Optional[list[OverrideRow]] = Field(default=None, max_length=MAX_PRIORITY_ROWS)
    fair_share_tiers: Optional[list[StrictInt]] = None
    extra_arrivals: Optional[list[ExtraArrival]] = Field(default=None, max_length=MAX_EXTRA_ARRIVALS)


class ApplyBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)
    result_hash: str = Field(min_length=64, max_length=64)
    tier_overrides: Optional[list[OverrideRow]] = Field(default=None, max_length=MAX_PRIORITY_ROWS)
    fair_share_tiers: Optional[list[StrictInt]] = None
    extra_arrivals: Optional[Any] = None


class ReleaseBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)


def _clean_sku(sku: str) -> str:
    s = sku.strip()
    if not s:
        raise RequestValidationError([{
            "type": "string_too_short", "loc": ("body", "sku"),
            "msg": "String should have at least 1 character", "input": s, "ctx": {"min_length": 1}}])
    return s


def _fair(v: Optional[list[int]]) -> Optional[list[int]]:
    try:
        return _fair_tiers(v)
    except ValueError as e:
        raise RequestValidationError([{"type": "value_error", "loc": ("body", "fair_share_tiers"),
                                       "msg": str(e), "input": v}])


@router.get("/allocation/priorities")
def get_priorities(user: CurrentUser = Depends(_reader)):
    return ok(svc.get_priorities(user.tenant_id))


@router.put("/allocation/priorities")
def put_priorities(body: PrioritiesBody, user: CurrentUser = Depends(_writer)):
    fair = _fair(body.fair_share_tiers)
    if body.priorities is None and fair is None:
        raise RequestValidationError([{
            "type": "missing", "loc": ("body", "priorities"), "msg": "Field required", "input": {}}])
    rows = [(r.customer, r.tier) for r in (body.priorities or [])]
    return ok(svc.put_priorities(user.tenant_id, user.user_id, rows, fair))


@router.post("/allocation/preview")
def preview(body: PreviewBody, user: CurrentUser = Depends(_reader)):
    sku = _clean_sku(body.sku)
    fair = _fair(body.fair_share_tiers)
    overrides = [(r.customer, r.tier) for r in (body.tier_overrides or [])]
    extra = [(a.date, to_micro(a.quantity, 1.0)) for a in (body.extra_arrivals or [])]
    return ok(svc.preview(user.tenant_id, sku, overrides, fair, extra))


@router.post("/allocation/apply")
def apply(body: ApplyBody, user: CurrentUser = Depends(_writer)):
    from backend.errors import AppError
    sku = _clean_sku(body.sku)
    fair = _fair(body.fair_share_tiers)
    if body.extra_arrivals is not None:
        raise AppError("allocation_apply_hypothetical_supply",
                       "A reservation cannot be recorded against a hypothetical order", status_code=422)
    overrides = [(r.customer, r.tier) for r in (body.tier_overrides or [])]
    return ok(svc.apply(user.tenant_id, user.user_id, sku, body.result_hash, overrides, fair))


@router.post("/allocation/release")
def release(body: ReleaseBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.release(user.tenant_id, user.user_id, _clean_sku(body.sku)))


@router.get("/allocation/reservations")
def reservations(sku: Optional[str] = Query(default=None), user: CurrentUser = Depends(_reader)):
    s = (sku or "").strip()[:200] or None
    return ok(svc.reservations(user.tenant_id, s))


@router.get("/allocation/overview")
def overview(user: CurrentUser = Depends(_reader)):
    return ok(svc.overview(user.tenant_id))
