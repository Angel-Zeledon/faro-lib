"""
GET /inventory/decision-quality — every purchase decision in a window scored
against what happened: did the stock last until the order arrived (achieved vs
promised service level), how many weeks of cover it landed on, and whether the
supplier delivered within the lead time the plan assumed. See
`backend/inventory/decision_outcomes.py` for every rule.

Read-only (`get_current_user`, viewer included), like every other inventory
report. Company totals, so a warehouse-scoped user is refused, as on the
recommendation-log reports it is built on.
"""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user
from backend.inventory import decision_outcomes
from backend.schemas.common import ok

router = APIRouter(prefix="/inventory/decision-quality", tags=["inventory-decision-quality"])

# Default and longest window, in days of ORDER dates. A year bounds the
# per-SKU stock-history reads the report makes.
_DEFAULT_WINDOW_DAYS = 180
_MAX_WINDOW_DAYS = 366


@router.get("")
def decision_quality(
    from_date: Optional[date] = Query(
        default=None, description="First order date in the window (default: 180 days before to_date)"),
    to_date: Optional[date] = Query(
        default=None, description="Last order date in the window (default: today)"),
    user: CurrentUser = Depends(get_current_user),
):
    """
    Decisions (one SKU on one standing purchase order) placed in the window,
    summarised and broken down by ABC class, supplier, SKU and order month.
    Open orders are counted but never scored; a completed order with no stock
    reading during its lead time is `unmeasured`, never a success.
    `measuring_since` names the first day each input was recorded.
    """
    wscope.require_company_wide(user)
    end = to_date or date.today()
    start = from_date or (end - timedelta(days=_DEFAULT_WINDOW_DAYS))
    if start > end:
        start, end = end, start
    if (end - start).days > _MAX_WINDOW_DAYS:
        start = end - timedelta(days=_MAX_WINDOW_DAYS)
    return ok(decision_outcomes.get_decision_quality(user.tenant_id, start, end))
