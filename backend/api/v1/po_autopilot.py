"""
Purchasing autopilot endpoints (see `inventory/po_autopilot_service.py`).

* Everyone signed in reads the rules, the preview and the recent runs.
* An analyst keeps a rule in `draft` mode and asks for a run now.
* Only an administrator lets a rule approve orders (or changes one that does).

Internal (not on the public API): a rule decides which orders are written, and
possibly approved, with no person looking; it is set on the supplier screen
next to its preview.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from backend.audit import note as audit_note
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.inventory import po_autopilot_service as svc
from backend.schemas.common import ok

router = APIRouter(prefix="/inventory/autopilot", tags=["inventory-autopilot"])


class RuleBody(BaseModel):
    enabled: Optional[bool] = None
    mode: Optional[Literal["draft", "approve"]] = None
    max_order_total: Optional[float] = Field(default=None, gt=0, le=svc.MAX_ORDER_TOTAL)
    min_receptions: Optional[int] = Field(default=None, ge=0, le=svc.MAX_RECEPTIONS)
    require_within_budget: Optional[bool] = None


def _row_filter(user: CurrentUser):
    """A caller limited to some warehouses gets per-warehouse rows with every
    pointer at a warehouse outside the scope removed."""
    if not wscope.is_scoped(user):
        return None
    return lambda rows: wscope.scoped_status_rows(user, rows)


@router.get("/rules")
def list_rules(user: CurrentUser = Depends(get_current_user)):
    """Every supplier's rule. A read: a viewer sees what runs on its own."""
    return ok({"items": svc.list_rules(user.tenant_id)})


@router.put("/rules/{supplier_id}")
def save_rule(supplier_id: str, body: RuleBody, request: Request,
              user: CurrentUser = Depends(require_analyst_or_above)):
    """Create or change one supplier's rule. It governs every warehouse, so a
    caller limited to some is refused (`warehouse_scope_company_setting`)."""
    wscope.require_company_setting(user)
    before = svc.get_rule(user.tenant_id, supplier_id)
    rule = svc.save_rule(user.tenant_id, user, supplier_id,
                         body.model_dump(exclude_unset=True))
    fields = ("enabled", "mode", "max_order_total", "min_receptions", "require_within_budget")
    audit_note(request, target_id=rule["id"], label=rule["supplier_name"],
               before={k: before[k] for k in fields} if before else None,
               after={k: rule[k] for k in fields})
    return ok(rule)


@router.get("/preview")
def preview(user: CurrentUser = Depends(get_current_user)):
    """What each rule would write now, per supplier, and every held line with
    its reason codes. Writes nothing. A caller limited to some warehouses sees
    only theirs."""
    return ok(svc.evaluate(
        user.tenant_id, scope_names=wscope.scope_names(user), row_filter=_row_filter(user),
        budget_scope=wscope.scope_warehouse_ids(user)))


@router.post("/run")
def run_now(user: CurrentUser = Depends(require_analyst_or_above)):
    """Run the enabled rules now. Writes orders (never sends them). A caller
    limited to some warehouses runs only for theirs. 409
    `po_autopilot_run_in_progress` while another run of the company is going."""
    actor = f"api_key:{user.api_key_id}" if user.is_machine else user.user_id
    result = svc.run(
        user.tenant_id, actor=actor, trigger="manual",
        scope_names=wscope.scope_names(user), row_filter=_row_filter(user),
        budget_scope=wscope.scope_warehouse_ids(user))
    return ok(result)


@router.get("/runs")
def list_runs(limit: int = Query(5, ge=1, le=50),
              user: CurrentUser = Depends(get_current_user)):
    """The most recent runs and what each did — or why it wrote nothing. Runs
    cover the whole company, so a caller limited to some warehouses gets them
    without the per-line detail."""
    runs = svc.list_runs(user.tenant_id, limit)
    if wscope.is_scoped(user):
        for r in runs:
            s = r.get("summary") or {}
            r["summary"] = {k: v for k, v in s.items() if k not in ("created", "exceptions")}
    return ok({"items": runs})
