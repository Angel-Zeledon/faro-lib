"""
Recurring delivery schedules: `/recurring-deliveries`.

A schedule is a standing instruction on a corporate contract: "`quantity` units
of `sku` for `customer` every week / fortnight / half month / month from
`start_date` to `end_date`". The materialiser turns it into ordinary,
contract-locked `committed_demand` rows for a rolling horizon
(`inventory/recurring_delivery_service.py`).

* GET   /recurring-deliveries              list (any signed-in user)
* GET   /recurring-deliveries/{id}         one, with the rows it made
* POST  /recurring-deliveries/preview      the dates a set of terms produces; writes nothing
* POST  /recurring-deliveries              create (analyst)
* PATCH /recurring-deliveries/{id}         change the terms (analyst); revises future open rows only
* POST  /recurring-deliveries/{id}/status  active / paused / cancelled

No DELETE: a schedule that ended is history. Cancel it instead; its future open
rows are withdrawn and the past stays.

Warehouse scope is the committed-demand rule: a schedule names a warehouse by id
or none (company-wide); a caller limited to some warehouses sees and writes only
schedules naming one of THEIR warehouses, and any other one is the same 404 a
missing one gets.

The tag is INTERNAL: a standing delivery instruction moves purchase decisions
and is recorded under a person's name, so no API key reaches it.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.inventory import recurring_delivery_service as svc
from backend.schemas.common import ok

router = APIRouter(tags=["recurring-deliveries"])


class TermsBody(BaseModel):
    customer: str = Field(min_length=1, max_length=svc.MAX_CUSTOMER_LENGTH)
    reference: Optional[str] = Field(default=None, max_length=svc.MAX_REFERENCE_LENGTH)
    sku: str = Field(min_length=1, max_length=svc.MAX_SKU_LENGTH)
    warehouse_id: Optional[str] = Field(default=None, max_length=64)
    quantity: float = Field(gt=0, le=svc.MAX_QUANTITY)
    # `frequency` and the two dates are checked by the service with its own
    # codes; the bounds here only stop absurd payloads.
    frequency: str = Field(max_length=20)
    # Read exactly as sent (a float, a string or a bool is refused by the service
    # with a code the screen renders, not by a type error).
    weekday: Any = None
    day_of_month: Any = None
    start_date: str = Field(max_length=40)
    end_date: str = Field(max_length=40)
    holiday_dates: Any = None
    avoid_weekends: bool = False
    shift_rule: str = Field(default="after", max_length=20)
    horizon_days: Any = None
    on_top_of_base: bool = True
    note: Optional[str] = Field(default=None, max_length=svc.MAX_NOTE_LENGTH)


class ReviseBody(TermsBody):
    # The revision the person was looking at: a stale form is refused (409).
    expected_revision: int = Field(ge=1)


class StatusBody(BaseModel):
    status: str = Field(max_length=20)
    expected_revision: int = Field(ge=1)


def _terms(body: TermsBody) -> dict:
    return svc.parse_terms(body.model_dump(exclude={"expected_revision"}), svc.today())


def _answer(user: CurrentUser, schedule_id: str, outcome: dict) -> dict:
    s = svc.get_schedule(user.tenant_id, None, schedule_id)
    out = svc.present_many(user.tenant_id, [s], True)[0]
    out.update(svc.outcome_json(outcome))
    return out


@router.get("/recurring-deliveries")
def list_recurring_deliveries(
    status: Optional[str] = Query(default=None),
    user: CurrentUser = Depends(get_current_user),
):
    return ok(svc.list_schedules(user.tenant_id, wscope.scope_warehouse_ids(user), status or None))


@router.post("/recurring-deliveries/preview")
def preview_recurring_delivery(body: TermsBody, user: CurrentUser = Depends(get_current_user)):
    """The dates a set of terms produces. Writes nothing and reads no stored row."""
    return ok(svc.preview(_terms(body)))


@router.post("/recurring-deliveries", status_code=201)
def create_recurring_delivery(body: TermsBody,
                              user: CurrentUser = Depends(require_analyst_or_above)):
    t = _terms(body)
    s, outcome = svc.create(user.tenant_id, user.user_id, wscope.scope_warehouse_ids(user), t)
    record_event(user.tenant_id, user.user_id, "recurring_delivery.created", resource=s["id"],
                 details=svc.event_details(s))
    return ok(_answer(user, s["id"], outcome))


@router.get("/recurring-deliveries/{schedule_id}")
def get_recurring_delivery(schedule_id: str, user: CurrentUser = Depends(get_current_user)):
    return ok(svc.get_one(user.tenant_id, wscope.scope_warehouse_ids(user), schedule_id))


@router.patch("/recurring-deliveries/{schedule_id}")
def update_recurring_delivery(schedule_id: str, body: ReviseBody,
                              user: CurrentUser = Depends(require_analyst_or_above)):
    t = _terms(body)
    s, outcome = svc.update(user.tenant_id, wscope.scope_warehouse_ids(user), schedule_id,
                            body.expected_revision, t)
    record_event(user.tenant_id, user.user_id, "recurring_delivery.revised", resource=schedule_id,
                 details=svc.event_details(s))
    return ok(_answer(user, schedule_id, outcome))


@router.post("/recurring-deliveries/{schedule_id}/status")
def set_recurring_delivery_status(schedule_id: str, body: StatusBody,
                                  user: CurrentUser = Depends(require_analyst_or_above)):
    s, outcome = svc.set_status(user.tenant_id, wscope.scope_warehouse_ids(user), schedule_id,
                                body.expected_revision, body.status)
    record_event(user.tenant_id, user.user_id, "recurring_delivery.status_changed",
                 resource=schedule_id, details=svc.event_details(s))
    return ok(_answer(user, schedule_id, outcome))
