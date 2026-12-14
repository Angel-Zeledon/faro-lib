"""
Purchase-order approval endpoints (opt-in; see `inventory/po_approval_service.py`).

* Admin configures the rules and who may approve.
* An analyst asks for approval on an order that needs it.
* An approver (a user an admin flagged) approves, or rejects with a reason.

Nothing here changes how orders behave for a tenant with no active rule.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import (
    CurrentUser, get_current_user, require_admin, require_analyst_or_above,
)
from backend.errors import AppError
from backend.inventory import po_approval_link_service as link_svc
from backend.inventory import po_approval_service as svc
from backend.inventory import po_delegation_service as delegation_svc
from backend.inventory.roi_service import format_po_number
from backend.schemas.common import ok

router = APIRouter(prefix="/inventory", tags=["inventory-approvals"])

_MAX_MONEY = 1e12


class RuleBody(BaseModel):
    threshold: float = Field(gt=0, le=_MAX_MONEY)
    warehouse: Optional[str] = Field(default=None, max_length=120)
    supplier_id: Optional[str] = Field(default=None, max_length=64)
    self_approve_below: Optional[float] = Field(default=None, gt=0, le=_MAX_MONEY)


class RulePatch(BaseModel):
    threshold: Optional[float] = Field(default=None, gt=0, le=_MAX_MONEY)
    # Edits a relative rule (a multiple of the suggested value); replaces any absolute threshold.
    threshold_multiplier: Optional[float] = Field(default=None, gt=0, le=1000)
    warehouse: Optional[str] = Field(default=None, max_length=120)
    supplier_id: Optional[str] = Field(default=None, max_length=64)
    self_approve_below: Optional[float] = Field(default=None, gt=0, le=_MAX_MONEY)
    active: Optional[bool] = None


class ApproverBody(BaseModel):
    can_approve: bool


class RequestBody(BaseModel):
    note: Optional[str] = Field(default=None, max_length=svc.MAX_COMMENT_LENGTH)


class DecisionBody(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=svc.MAX_COMMENT_LENGTH)


class DelegationBody(BaseModel):
    delegate_id: str = Field(min_length=1, max_length=64)
    starts_on: str
    ends_on: str
    note: Optional[str] = Field(default=None, max_length=delegation_svc.MAX_NOTE_LENGTH)


# ── Configuration (admin) ────────────────────────────────────────────────────

@router.get("/po-approval/settings")
def get_settings(user: CurrentUser = Depends(get_current_user)):
    """Rules and approvers, for the configuration card. Any signed-in person may
    read it (the PO screen needs to know whether the workflow is on); only an
    admin can change it."""
    rules = svc.list_rules(user.tenant_id)
    has_approver = bool(svc.list_approvers(user.tenant_id))
    # A paused rule nobody can decide for says why (`needs_approver`), so the
    # settings screen can tell its admin what to do instead of showing a bare switch.
    rules = [{**r, "needs_approver": (not r["active"]) and not has_approver} for r in rules]
    shown = rules
    if wscope.is_scoped(user):
        # A rule narrowed to a warehouse outside the scope would name it; rules
        # for every warehouse (no warehouse set) apply to theirs too and stay.
        shown = [r for r in rules
                 if not (r.get("warehouse") or "").strip()
                 or wscope.in_scope(user, r["warehouse"])]
    return ok({
        "rules": shown,
        # Whether the workflow is on is a yes/no about the company, not a
        # warehouse figure: the PO screen needs it to show the approval panel.
        "enabled": any(r["active"] for r in rules),
        "approvers": svc.list_approvers(user.tenant_id),
        "is_approver": svc.is_approver(user.tenant_id, user.user_id),
    })


# The rules and the approver list govern every warehouse's orders (a rule with
# no warehouse applies to all of them; an approver decides orders anywhere), so
# changing them is a company-wide act: an administrator limited to some
# warehouses is refused (`warehouse_scope_company_setting`), the same way a
# scoped administrator cannot widen anybody's warehouse scope.

@router.post("/po-approval/rules", status_code=201)
def create_rule(body: RuleBody, user: CurrentUser = Depends(require_admin)):
    wscope.require_company_setting(user)
    return ok(svc.create_rule(user.tenant_id, user.user_id, body.model_dump()))


@router.patch("/po-approval/rules/{rule_id}")
def update_rule(rule_id: str, body: RulePatch, user: CurrentUser = Depends(require_admin)):
    wscope.require_company_setting(user)
    # exclude_unset: an omitted field keeps its value; an explicit null on
    # warehouse / supplier / self-approval clears it.
    return ok(svc.update_rule(user.tenant_id, rule_id, body.model_dump(exclude_unset=True)))


@router.delete("/po-approval/rules/{rule_id}")
def delete_rule(rule_id: str, user: CurrentUser = Depends(require_admin)):
    wscope.require_company_setting(user)
    svc.delete_rule(user.tenant_id, rule_id)
    return ok({"deleted": True})


@router.put("/po-approval/approvers/{user_id}")
def set_approver(user_id: str, body: ApproverBody,
                 user: CurrentUser = Depends(require_admin)):
    wscope.require_company_setting(user)
    return ok(svc.set_approver(user.tenant_id, user_id, body.can_approve))


# ── Delegation: a substitute approver for a date range ───────────────────────
# Whether one is in force is decided from the dates at decision time (see
# `po_delegation_service`); nothing ever flips a flag. An approver's own act,
# recorded under their name: this tag is internal, so no API key reaches it.

@router.get("/po-approval/delegations")
def list_delegations(all: bool = Query(default=False),   # noqa: A002 - the query name
                     user: CurrentUser = Depends(get_current_user)):
    if all and user.role != "admin":
        # The whole company's delegations: an admin's view.
        raise AppError("role_not_permitted",
                       f"Role '{user.role}' not permitted. Required: ['admin']",
                       status_code=403, params={"role": user.role, "required": ["admin"]})
    return ok(delegation_svc.list_for(user.tenant_id, user.user_id, everyone=all))


@router.post("/po-approval/delegations", status_code=201)
def create_delegation(body: DelegationBody, user: CurrentUser = Depends(require_analyst_or_above)):
    row = delegation_svc.create(user.tenant_id, user.user_id, delegate_id=body.delegate_id,
                                starts_on=body.starts_on, ends_on=body.ends_on, note=body.note)
    record_event(user.tenant_id, user.user_id, "approval_delegation.created", resource=row["id"],
                 details={"delegate": row["delegate_name"], "starts_on": row["starts_on"],
                          "ends_on": row["ends_on"]})
    return ok(row)


@router.post("/po-approval/delegations/{delegation_id}/revoke")
def revoke_delegation(delegation_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    row, changed = delegation_svc.revoke(user.tenant_id, user.user_id, user.role, delegation_id)
    if changed:
        record_event(user.tenant_id, user.user_id, "approval_delegation.revoked",
                     resource=delegation_id, details={"delegate": row["delegate_name"]})
    return ok({**row, "changed": changed})


# ── The approver's inbox ─────────────────────────────────────────────────────

@router.get("/po-approval/pending")
def pending(user: CurrentUser = Depends(get_current_user)):
    inbox = svc.list_pending(user.tenant_id, user.user_id)
    # Chained requests are decided level by level: this person's inbox holds the
    # ones whose OPEN level they fit (a no-op for a tenant with no chain).
    from backend.inventory import po_chain_service as chains
    inbox = chains.merge_inbox(user.tenant_id, user.user_id, inbox)
    # An order belongs to its destination warehouse (see wscope.po_guard): a
    # scoped approver's inbox holds only the orders they may open.
    return ok({**inbox, "items": wscope.filter_po_rows(user, inbox["items"], key="po_log_id")})


# ── Per order ────────────────────────────────────────────────────────────────
# Every route here takes `{po_log_id}` and carries `wscope.po_guard`: the
# approval panel shows the order's value, suppliers and history, and approving
# or rejecting it decides a purchase for that order's warehouse.

@router.get("/po/{po_log_id}/approval")
def get_approval(po_log_id: str, user: CurrentUser = Depends(get_current_user),
                 _scope: None = Depends(wscope.po_guard)):
    return ok(svc.describe(user.tenant_id, po_log_id, user.user_id))


@router.post("/po/{po_log_id}/approval/request")
def request_approval(po_log_id: str, body: Optional[RequestBody] = None,
                     user: CurrentUser = Depends(require_analyst_or_above),
                     _scope: None = Depends(wscope.po_guard)):
    result = svc.request_approval(user.tenant_id, po_log_id, user.user_id,
                                  note=body.note if body else None)
    if result["changed"]:
        po_row = result.get("history", [{}])[0]
        record_event(
            user.tenant_id, user.user_id, "purchase.approval_requested",
            resource=po_log_id,
            details={"reference": _reference(user.tenant_id, po_log_id),
                     "value": svc.shown_amount(po_row.get("amount") or 0, result)},
        )
    return ok(result)


@router.post("/po/{po_log_id}/approval/approve")
def approve(po_log_id: str, body: Optional[DecisionBody] = None,
            user: CurrentUser = Depends(require_analyst_or_above),
            _scope: None = Depends(wscope.po_guard)):
    return ok(_decide(user, po_log_id, "approved", body.comment if body else None))


@router.post("/po/{po_log_id}/approval/reject")
def reject(po_log_id: str, body: DecisionBody,
           user: CurrentUser = Depends(require_analyst_or_above),
           _scope: None = Depends(wscope.po_guard)):
    return ok(_decide(user, po_log_id, "rejected", body.comment))


# Decision links (see `po_approval_link_service`): re-issue and queue the
# messages, or kill every open link of the order. The public page they open is
# `api/v1/approval_links.py`.

@router.post("/po/{po_log_id}/approval/links")
def send_links(po_log_id: str, user: CurrentUser = Depends(require_analyst_or_above),
               _scope: None = Depends(wscope.po_guard)):
    return ok(link_svc.issue_for_order(user.tenant_id, user.user_id, po_log_id))


@router.post("/po/{po_log_id}/approval/links/revoke")
def revoke_links(po_log_id: str, user: CurrentUser = Depends(require_analyst_or_above),
                 _scope: None = Depends(wscope.po_guard)):
    return ok(link_svc.revoke_for_order(user.tenant_id, user.user_id, po_log_id))


def _reference(tenant_id: str, po_log_id: str) -> str:
    from backend.db.connection import query_one
    row = query_one("SELECT po_number FROM inventory_po_log WHERE id = %s AND tenant_id = %s",
                    (po_log_id, tenant_id)) or {}
    return format_po_number(row.get("po_number"), po_log_id)


def _decide(user: CurrentUser, po_log_id: str, decision: str, comment: Optional[str]) -> dict:
    result = svc.decide(user.tenant_id, po_log_id, user.user_id, decision, comment)
    if result["changed"] and result.get("level_progress"):
        # One level of a chain approved; the order is NOT approved yet.
        record_event(
            user.tenant_id, user.user_id, "purchase.approval_level_approved",
            resource=po_log_id,
            details={"reference": format_po_number(result.get("po_number"), po_log_id),
                     "value": result.get("amount"), "level": result.get("level"),
                     "decision_comment": result.get("comment")},
        )
        return result
    if result["changed"]:
        record_event(
            user.tenant_id, user.user_id,
            "purchase.approval_approved" if decision == "approved"
            else "purchase.approval_rejected",
            resource=po_log_id,
            details={"reference": format_po_number(result.get("po_number"), po_log_id),
                     "value": result.get("amount"),
                     "decision_comment": result.get("comment"),
                     "on_behalf_of": result.get("on_behalf_of_name")},
        )
    return result
