"""Purchasing autopilot by exception.

A company sets, per supplier, the conditions under which StockAI may write the
recommended purchase order on its own. Everything that does not meet them stays
for a person, listed with the reason. Nothing is ever SENT to a supplier by the
autopilot: sending stays a human click.

The rules this module keeps:

* **Only what the plan already recommends.** A candidate is a PEDIR_YA line of
  the active planning session with a quantity above zero — the same rows the
  "record recommended order" flow reads. The autopilot never invents a quantity.
* **One writer.** Orders are written by `roi_service.log_po_generation`, the
  function every recommended order goes through, with `source='autopilot'`.
  Cancelling one is the ordinary cancel.
* **Exceptions are codes.** Every held line carries `{code, params}`; the
  screen renders the sentence. A run that wrote nothing says why
  (`outcome_reason`), and that verdict is stored on the run row.
* **One failure is one failure.** Each order is written on its own; an order
  that cannot be written is held with `creation_failed` and the others go on.
* **`approve` mode borrows a person's authority.** The approval is recorded
  under the administrator who put the rule in that mode, and only where that
  person could approve the order themselves: never over an approval chain,
  never past a rule's self-approval limit, never once they stopped being an
  active admin. Otherwise the order stays as a draft and the run says why.

Line codes: `unit_cost_missing`, `unit_cost_assumed`, `lead_time_assumed`,
`data_quality_alert`, `too_few_receptions`, `transfer_suggested`.
Order codes (applied to every line of the order): `order_over_max_total`,
`over_budget`, `over_hard_budget`, `creation_failed`.
"""

from __future__ import annotations

import hashlib
import logging
import json
from datetime import date
from types import SimpleNamespace
from typing import Any, Callable, Optional

from psycopg2.extras import Json

from backend.db.connection import execute, query, query_one
from backend.errors import AppError

log = logging.getLogger(__name__)

MODES = ("draft", "approve")
DEFAULT_MIN_RECEPTIONS = 3
MAX_RECEPTIONS = 100
MAX_ORDER_TOTAL = 1e12
# Below this the forecast screens call a SKU's data reliability "low"
# (Frontend/src/components/forecast/shared.ts reliabilityInfo).
LOW_QUALITY_SCORE = 0.45
# A run still 'running' after this long died with its worker; it is closed as
# failed so it cannot block every later run of the tenant.
STALE_RUN_MINUTES = 30
# What a run row keeps of the held lines (the screen shows the newest run).
MAX_STORED_EXCEPTIONS = 300

_SOURCE = "autopilot"
_UNIQUE_VIOLATION = "23505"
_EPS = 0.005


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _fold(value: Optional[str]) -> str:
    return (value or "").strip().casefold()


def _reason(code: str, **params: Any) -> dict:
    return {"code": code, "params": {k: v for k, v in params.items() if v is not None}}


# ── Rules ────────────────────────────────────────────────────────────────────

def _rule_out(row: dict) -> dict:
    out = dict(row)
    for k in ("created_at", "updated_at"):
        out[k] = _iso(out.get(k))
    out["max_order_total"] = float(out["max_order_total"])
    return out


def list_rules(tenant_id: str) -> list[dict]:
    rows = query(
        """SELECT r.id, r.supplier_id, s.name AS supplier_name, r.enabled, r.mode,
                  r.max_order_total, r.min_receptions, r.require_within_budget,
                  r.approve_authority_id, au.email AS approve_authority_email,
                  au.full_name AS approve_authority_name,
                  r.created_by, r.updated_by, r.created_at, r.updated_at
             FROM po_autopilot_rules r
             JOIN suppliers s ON s.id = r.supplier_id AND s.tenant_id = r.tenant_id
             LEFT JOIN users au ON au.id = r.approve_authority_id AND au.tenant_id = r.tenant_id
            WHERE r.tenant_id = %s
            ORDER BY s.name""",
        (tenant_id,),
    )
    out = []
    for r in rows:
        d = _rule_out(r)
        d["approve_authority_name"] = (d.pop("approve_authority_name", None)
                                       or (d.pop("approve_authority_email", None) or "").split("@")[0]
                                       or None)
        d.pop("approve_authority_email", None)
        out.append(d)
    return out


def get_rule(tenant_id: str, supplier_id: str) -> Optional[dict]:
    return next((r for r in list_rules(tenant_id) if r["supplier_id"] == supplier_id), None)


def save_rule(tenant_id: str, user: Any, supplier_id: str, data: dict) -> dict:
    """Create or change the rule of one supplier.

    Analysts may keep a rule in `draft` mode. `approve` stands in for a person's
    approval, so only an administrator (a person, never an API key) may put a
    rule in that mode, or change one that is in it.
    """
    from backend.inventory import supplier_service as sup_svc
    if not sup_svc.get_supplier(tenant_id, supplier_id):
        raise AppError("supplier_not_found", "Supplier not found", status_code=404)
    current = query_one(
        "SELECT * FROM po_autopilot_rules WHERE tenant_id = %s AND supplier_id = %s",
        (tenant_id, supplier_id))
    merged = {
        "enabled": bool(current["enabled"]) if current else False,
        "mode": current["mode"] if current else "draft",
        "max_order_total": float(current["max_order_total"]) if current else None,
        "min_receptions": int(current["min_receptions"]) if current else DEFAULT_MIN_RECEPTIONS,
        "require_within_budget": bool(current["require_within_budget"]) if current else True,
    }
    for k, v in data.items():
        if k in merged and v is not None:
            merged[k] = v
    if merged["mode"] not in MODES:
        raise AppError("po_autopilot_rule_invalid", "Unknown mode", status_code=422,
                       params={"field": "mode"})
    total = merged["max_order_total"]
    if total is None or not (0 < float(total) <= MAX_ORDER_TOTAL):
        raise AppError("po_autopilot_rule_invalid",
                       "Set the largest order the autopilot may write for this supplier",
                       status_code=422, params={"field": "max_order_total"})
    receptions = int(merged["min_receptions"])
    if not (0 <= receptions <= MAX_RECEPTIONS):
        raise AppError("po_autopilot_rule_invalid", "Invalid number of receptions",
                       status_code=422, params={"field": "min_receptions"})

    touches_approve = merged["mode"] == "approve" or (current and current["mode"] == "approve")
    is_person_admin = user.role == "admin" and not getattr(user, "is_machine", False)
    if touches_approve and not is_person_admin:
        raise AppError(
            "po_autopilot_approve_requires_admin",
            "Only an administrator can let the autopilot approve orders, or change a rule that does",
            status_code=403)
    authority = user.user_id if merged["mode"] == "approve" else None

    if current:
        execute(
            """UPDATE po_autopilot_rules
                  SET enabled = %s, mode = %s, max_order_total = %s, min_receptions = %s,
                      require_within_budget = %s, approve_authority_id = %s,
                      updated_by = %s, updated_at = NOW()
                WHERE id = %s AND tenant_id = %s""",
            (bool(merged["enabled"]), merged["mode"], float(total), receptions,
             bool(merged["require_within_budget"]), authority, user.user_id,
             current["id"], tenant_id))
    else:
        execute(
            """INSERT INTO po_autopilot_rules
                   (tenant_id, supplier_id, enabled, mode, max_order_total, min_receptions,
                    require_within_budget, approve_authority_id, created_by, updated_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, supplier_id) DO NOTHING""",
            (tenant_id, supplier_id, bool(merged["enabled"]), merged["mode"], float(total),
             receptions, bool(merged["require_within_budget"]), authority,
             user.user_id, user.user_id))
    return get_rule(tenant_id, supplier_id)


def has_enabled_rules(tenant_id: str) -> bool:
    return query_one(
        "SELECT 1 AS x FROM po_autopilot_rules WHERE tenant_id = %s AND enabled LIMIT 1",
        (tenant_id,)) is not None


# ── What the plan recommends ─────────────────────────────────────────────────

def _load_plan(tenant_id: str, scope_names: Optional[frozenset],
               row_filter: Optional[Callable[[list[dict]], list[dict]]]) -> Optional[dict]:
    """The active session's status rows, or None when there is no plan.

    One warehouse and an unrestricted caller: the company rows, and the order
    goes to the default warehouse (exactly what "record recommended order"
    does). Several warehouses, or a caller limited to some: per-warehouse rows,
    and one order per supplier and warehouse.
    """
    from backend.inventory import service as inv
    from backend.inventory import warehouse_service as wh_svc
    from backend.sessions import planning_service
    sid = planning_service.resolve_active_session(tenant_id)
    if not sid:
        return None
    period = planning_service.get_planning(tenant_id).get("period", "daily")
    per_warehouse = scope_names is not None or wh_svc.count_warehouses(tenant_id) > 1
    if per_warehouse:
        rows = inv.get_inventory_status_by_warehouse(tenant_id, sid, period=period)
        rows = rows["items"] if isinstance(rows, dict) else rows
        if scope_names is not None:
            allowed = {_fold(n) for n in scope_names}
            rows = [r for r in rows if _fold(r.get("warehouse") or "principal") in allowed]
    else:
        rows = inv.get_inventory_status(tenant_id, sid, period=period)
    if row_filter is not None:
        rows = row_filter(rows)
    return {"session_id": sid, "rows": rows, "per_warehouse": per_warehouse}


def _quality_flags(tenant_id: str, session_id: str) -> dict[str, float | None]:
    """SKUs whose data the forecast screens would call unreliable: too little
    history, or a quality score in the "low" band. {sku: score or None}."""
    from backend.db import session_store
    try:
        result = session_store.get_training_result(tenant_id, session_id) or {}
    except Exception:                                   # pragma: no cover
        log.exception("autopilot: could not read the quality report of %s", session_id)
        return {}
    flagged: dict[str, float | None] = {}
    for sku, q in (result.get("data_quality") or {}).items():
        if not isinstance(q, dict):
            continue
        score = q.get("quality_score")
        if isinstance(score, (int, float)) and score > 1.0:
            score = score / 100.0
        short = q.get("has_min_history") is False or q.get("is_valid") is False
        low = isinstance(score, (int, float)) and score < LOW_QUALITY_SCORE
        if short or low:
            flagged[str(sku)] = round(float(score), 2) if isinstance(score, (int, float)) else None
    return flagged


def _reception_counts(tenant_id: str, supplier: dict, skus: list[str]) -> dict[str, int]:
    """Orders from this supplier, per SKU, that recorded goods arriving."""
    if not skus:
        return {}
    rows = query(
        """SELECT i.sku, COUNT(DISTINCT i.po_log_id)::int AS n
             FROM inventory_po_items i
             JOIN inventory_po_log l ON l.id = i.po_log_id AND l.tenant_id = i.tenant_id
            WHERE i.tenant_id = %s AND l.cancelled_at IS NULL
              AND COALESCE(i.received_qty, 0) > 0
              AND (i.supplier_id = %s OR LOWER(TRIM(i.supplier)) = %s)
              AND i.sku = ANY(%s)
            GROUP BY i.sku""",
        (tenant_id, supplier["id"], _fold(supplier["name"]), skus),
    )
    return {r["sku"]: int(r["n"]) for r in rows}


def _line_reasons(row: dict, rule: dict, quality: dict, receptions: dict,
                  per_warehouse: bool) -> list[dict]:
    from backend.inventory.defaults import SOURCE_DEFAULT
    reasons = []
    if row.get("unit_cost") is None:
        reasons.append(_reason("unit_cost_missing"))
    elif row.get("unit_cost_source") == SOURCE_DEFAULT:
        reasons.append(_reason("unit_cost_assumed"))
    if row.get("lead_time_source") == SOURCE_DEFAULT:
        reasons.append(_reason("lead_time_assumed"))
    if row["sku"] in quality:
        reasons.append(_reason("data_quality_alert", score=quality[row["sku"]]))
    have = receptions.get(row["sku"], 0)
    if have < int(rule["min_receptions"]):
        reasons.append(_reason("too_few_receptions", have=have, need=int(rule["min_receptions"])))
    if per_warehouse and row.get("recommended_action") == "transfer":
        reasons.append(_reason("transfer_suggested",
                               from_warehouse=(row.get("transfer_suggestion") or {}).get("from_warehouse")))
    return reasons


def _line_view(row: dict, per_warehouse: bool) -> dict:
    qty = float(row.get("recommended_qty") or 0)
    cost = row.get("unit_cost")
    return {
        "sku": row["sku"], "display_name": row.get("display_name"),
        "warehouse": row.get("warehouse") if per_warehouse else None,
        "qty": qty, "unit_cost": float(cost) if cost is not None else None,
        "value": round(qty * float(cost), 2) if cost is not None else None,
    }


def _budget_check(tenant_id: str, lines: list[dict], destination: Optional[str],
                  budget_scope: Optional[frozenset]) -> list[dict]:
    from backend.inventory import purchase_budget_service as budgets
    shaped = [{"sku": l["sku"], "qty": l["qty"], "unit_cost": l["unit_cost"],
               "supplier": l["supplier"], "supplier_id": l["supplier_id"],
               "warehouse": l["warehouse"]} for l in lines]
    return budgets.check_order(SimpleNamespace(tenant_id=tenant_id), budget_scope,
                               shaped, destination, date.today())


def _budget_reasons(rule: dict, exceeded: list[dict]) -> list[dict]:
    if not exceeded:
        return []
    hard = [e for e in exceeded if e.get("hard_cap")]
    if rule["require_within_budget"]:
        first = (hard or exceeded)[0]
        return [_reason("over_budget", hard_cap=bool(first.get("hard_cap")),
                        over_by=first.get("over_by"), remaining=first.get("remaining"))]
    if hard:
        # An override of a hard cap is an administrator's decision with a
        # written reason; a rule cannot take it.
        first = hard[0]
        return [_reason("over_hard_budget", over_by=first.get("over_by"),
                        remaining=first.get("remaining"))]
    return []


def evaluate(tenant_id: str, *, scope_names: Optional[frozenset] = None,
             row_filter: Optional[Callable[[list[dict]], list[dict]]] = None,
             budget_scope: Optional[frozenset] = None,
             enabled_only: bool = False) -> dict:
    """What each rule would write now, and every held line with its reasons.
    Writes nothing."""
    rules = [r for r in list_rules(tenant_id) if r["enabled"] or not enabled_only]
    base = {"session_id": None, "suppliers": [], "orders_ready": 0, "lines_held": 0}
    if not rules:
        return {**base, "outcome_reason": "no_rules" if not enabled_only else "no_enabled_rules"}
    if scope_names is not None and not scope_names:
        return {**base, "outcome_reason": "no_warehouse_in_scope"}
    plan = _load_plan(tenant_id, scope_names, row_filter)
    if plan is None:
        return {**base, "outcome_reason": "no_active_session"}
    per_wh = plan["per_warehouse"]
    quality = _quality_flags(tenant_id, plan["session_id"])
    candidates = [r for r in plan["rows"]
                  if r.get("signal") == "PEDIR_YA" and float(r.get("recommended_qty") or 0) > 0]

    suppliers_out = []
    for rule in rules:
        supplier = {"id": rule["supplier_id"], "name": rule["supplier_name"]}
        mine = [r for r in candidates
                if r.get("supplier_id") == supplier["id"]
                or (_fold(r.get("supplier")) and _fold(r.get("supplier")) == _fold(supplier["name"]))]
        receptions = _reception_counts(tenant_id, supplier, sorted({r["sku"] for r in mine}))
        exceptions: list[dict] = []
        groups: dict[Optional[str], list[dict]] = {}
        for row in mine:
            reasons = _line_reasons(row, rule, quality, receptions, per_wh)
            line = {**_line_view(row, per_wh), "signal": row.get("signal"),
                    "supplier": row.get("supplier") or supplier["name"],
                    "supplier_id": supplier["id"]}
            if reasons:
                exceptions.append({**line, "reasons": reasons})
            else:
                groups.setdefault(line["warehouse"], []).append(line)
        orders = []
        for warehouse, lines in groups.items():
            total = round(sum(l["value"] or 0 for l in lines), 2)
            order_reasons = []
            if total > float(rule["max_order_total"]) + _EPS:
                order_reasons.append(_reason("order_over_max_total", total=total,
                                             max=float(rule["max_order_total"])))
            exceeded = _budget_check(tenant_id, lines, warehouse, budget_scope)
            order_reasons += _budget_reasons(rule, exceeded)
            if order_reasons:
                exceptions += [{**l, "reasons": order_reasons} for l in lines]
                continue
            orders.append({"warehouse": warehouse, "total": total, "line_count": len(lines),
                           "lines": lines,
                           "budget_warnings": [e for e in exceeded if not e.get("hard_cap")]})
        suppliers_out.append({
            "rule": rule, "supplier_id": supplier["id"], "supplier_name": supplier["name"],
            "candidates": len(mine), "orders": orders, "exceptions": exceptions,
        })
    ready = sum(len(s["orders"]) for s in suppliers_out)
    held = sum(len(s["exceptions"]) for s in suppliers_out)
    if ready:
        reason = None
    elif held:
        reason = "all_lines_held"
    else:
        reason = "no_lines_to_order"
    return {"session_id": plan["session_id"], "suppliers": suppliers_out,
            "orders_ready": ready, "lines_held": held, "outcome_reason": reason}


# ── Running ──────────────────────────────────────────────────────────────────

def _close_stale_runs(tenant_id: str) -> None:
    execute(
        """UPDATE po_autopilot_runs
              SET status = 'failed', outcome = 'abandoned', finished_at = NOW()
            WHERE tenant_id = %s AND status = 'running'
              AND started_at < NOW() - (%s || ' minutes')::interval""",
        (tenant_id, str(STALE_RUN_MINUTES)))


def _claim_run(tenant_id: str, trigger: str, actor: str) -> Optional[str]:
    """A run row, or None when the scheduled run of today already exists.
    Raises 409 when another run of the tenant is in progress."""
    _close_stale_runs(tenant_id)
    try:
        row = query_one(
            """INSERT INTO po_autopilot_runs (tenant_id, run_date, trigger, actor)
               VALUES (%s, CURRENT_DATE, %s, %s)
               ON CONFLICT (tenant_id, run_date) WHERE trigger = 'schedule' DO NOTHING
               RETURNING id""",
            (tenant_id, trigger, actor))
    except Exception as exc:
        if getattr(exc, "pgcode", "") != _UNIQUE_VIOLATION:
            raise
        raise AppError("po_autopilot_run_in_progress",
                       "The autopilot is already running for this company",
                       status_code=409) from None
    return row["id"] if row else None


def _finish_run(run_id: str, status: str, outcome: str, summary: dict) -> None:
    execute(
        """UPDATE po_autopilot_runs
              SET status = %s, outcome = %s, summary = %s, finished_at = NOW()
            WHERE id = %s""",
        (status, outcome, Json(summary, dumps=lambda v: json.dumps(v, default=str)), run_id))


def _idempotency_key(run_id: str, rule_id: str, warehouse: Optional[str]) -> str:
    digest = hashlib.sha256(f"{run_id}|{rule_id}|{warehouse or ''}".encode("utf-8")).hexdigest()
    return f"autopilot-{digest[:48]}"


def _apply_approval(tenant_id: str, rule: dict, po_log_id: str) -> dict:
    """`approve` mode: record the approval under the rule's administrator when
    that person could approve this order themselves; otherwise leave it."""
    from backend.inventory import po_approval_service as approvals
    from backend.inventory import po_chain_service as chains
    authority = rule.get("approve_authority_id")
    person = query_one(
        "SELECT id, role, status FROM users WHERE id = %s AND tenant_id = %s",
        (authority, tenant_id)) if authority else None
    if not person or person["role"] != "admin" or person["status"] != "active":
        return {"status": "draft", "reason": "approval_authority_missing"}
    if chains.chains_active(tenant_id):
        return {"status": "draft", "reason": "approval_chain_requires_people"}
    po = query_one("SELECT * FROM inventory_po_log WHERE id = %s AND tenant_id = %s",
                   (po_log_id, tenant_id))
    req = approvals.requirement(tenant_id, po)
    if req["required"]:
        below = req.get("self_approve_below")
        amount = req.get("amount")
        if not approvals.is_approver(tenant_id, authority) or below is None \
                or amount is None or float(amount) >= float(below):
            return {"status": "draft", "reason": "approval_needs_another_person"}
    amount = req.get("amount")
    if amount is None:
        amount = float(po.get("total_value") or 0)
    from backend.db.connection import transaction
    with transaction() as conn:
        execute(
            """INSERT INTO po_approvals
                   (tenant_id, po_log_id, status, amount, rule_id, requested_by,
                    decided_by, decided_at, decided_channel)
               VALUES (%s, %s, 'approved', %s, %s, %s, %s, NOW(), 'autopilot')""",
            (tenant_id, po_log_id, float(amount), req.get("rule_id"), authority, authority),
            conn=conn)
        execute(
            """UPDATE inventory_po_log SET approval_status = 'approved', approved_amount = %s
                WHERE id = %s AND tenant_id = %s""",
            (float(amount), po_log_id, tenant_id), conn=conn)
    try:
        from backend.webhooks.service import emit_po_event
        emit_po_event(tenant_id, "purchase_order.approved", po_log_id, decided_by=authority)
    except Exception:                                   # pragma: no cover
        log.exception("autopilot: approval webhook failed for po=%s", po_log_id)
    return {"status": "approved", "reason": None}


def _write_order(tenant_id: str, session_id: str, run_id: str, rule: dict,
                 order: dict, actor: str, budget_scope: Optional[frozenset]) -> dict:
    """Write one order through the recommended-order path. Re-checks the budget
    first: an order written earlier in the same run already uses some of it."""
    from backend.activity.events import record_event
    from backend.inventory.roi_service import format_po_number, log_po_generation

    exceeded = _budget_check(tenant_id, order["lines"], order["warehouse"], budget_scope)
    held = _budget_reasons(rule, exceeded)
    if held:
        return {"held": held}
    items = [{"sku": l["sku"], "display_name": l["display_name"], "supplier": l["supplier"],
              "supplier_id": l["supplier_id"], "signal": l["signal"],
              "recommended_qty": l["qty"], "final_qty": l["qty"],
              "unit_cost": l["unit_cost"], "status": "approved",
              "warehouse": l["warehouse"]} for l in order["lines"]]
    record = log_po_generation(
        tenant_id, session_id, items,
        destination_warehouse=order["warehouse"],
        # Nobody decided line by line: the adoption counters stay at zero.
        decisions_recorded=False,
        idempotency_key=_idempotency_key(run_id, rule["id"], order["warehouse"]),
        chain_escalate=bool(exceeded),
        source=_SOURCE,
    )
    approval = {"status": "draft", "reason": None}
    if rule["mode"] == "approve" and not record.get("replayed"):
        try:
            approval = _apply_approval(tenant_id, rule, record["id"])
        except Exception:
            log.exception("autopilot: approval failed for po=%s", record["id"])
            approval = {"status": "draft", "reason": "approval_failed"}
    reference = format_po_number(record.get("po_number"), str(record.get("id") or ""))
    checks = ["order_now_line", "within_max_total",
              f"receptions_at_least_{int(rule['min_receptions'])}",
              "no_data_quality_alert", "no_assumed_cost_or_lead_time"]
    if rule["require_within_budget"]:
        checks.append("within_budget")
    if not record.get("replayed"):
        record_event(
            tenant_id, actor, "purchase.order_autopilot",
            resource=str(record.get("id") or ""),
            details={"reference": reference, "lines": record.get("sku_count"),
                     "value": record.get("total_value"), "supplier": rule["supplier_name"],
                     "autopilot_mode": rule["mode"], "autopilot_rule": rule["id"],
                     "autopilot_checks": checks, "autopilot_approval": approval["status"]},
        )
    return {"created": {
        "po_log_id": record["id"], "reference": reference,
        "supplier_id": rule["supplier_id"], "supplier_name": rule["supplier_name"],
        "warehouse": order["warehouse"], "lines": record.get("sku_count"),
        "total": record.get("total_value"), "mode": rule["mode"],
        "approval": approval, "budget_warnings": order.get("budget_warnings") or [],
    }}


def run(tenant_id: str, *, actor: str, trigger: str = "manual",
        scope_names: Optional[frozenset] = None,
        row_filter: Optional[Callable[[list[dict]], list[dict]]] = None,
        budget_scope: Optional[frozenset] = None) -> Optional[dict]:
    """Write every order the enabled rules allow. Returns the run summary, or
    None when the scheduled run of today already happened."""
    run_id = _claim_run(tenant_id, trigger, actor)
    if run_id is None:
        return None
    try:
        plan = evaluate(tenant_id, scope_names=scope_names, row_filter=row_filter,
                        budget_scope=budget_scope, enabled_only=True)
        created: list[dict] = []
        exceptions: list[dict] = []
        failed = 0
        for block in plan["suppliers"]:
            rule = block["rule"]
            for e in block["exceptions"]:
                exceptions.append({**e, "supplier_name": block["supplier_name"]})
            for order in block["orders"]:
                try:
                    result = _write_order(tenant_id, plan["session_id"], run_id, rule,
                                          order, actor, budget_scope)
                except Exception as exc:
                    failed += 1
                    code = exc.code if isinstance(exc, AppError) else "unexpected"
                    log.exception("autopilot: order for supplier=%s failed (tenant=%s)",
                                  rule["supplier_id"], tenant_id)
                    result = {"held": [_reason("creation_failed", error_code=code)]}
                if "created" in result:
                    created.append(result["created"])
                else:
                    exceptions += [{**l, "supplier_name": block["supplier_name"],
                                    "reasons": result["held"]} for l in order["lines"]]
        if created:
            outcome, reason = "created", None
        elif failed and failed == plan["orders_ready"] and not plan["lines_held"]:
            outcome, reason = "nothing_created", "all_orders_failed"
        else:
            outcome = "nothing_created"
            reason = plan["outcome_reason"] or ("all_lines_held" if exceptions else "no_lines_to_order")
        summary = {
            "run_id": run_id, "trigger": trigger, "outcome": outcome, "outcome_reason": reason,
            "session_id": plan["session_id"], "created": created,
            "orders_created": len(created), "orders_failed": failed,
            "lines_held": len(exceptions),
            "exceptions": exceptions[:MAX_STORED_EXCEPTIONS],
            "exceptions_truncated": len(exceptions) > MAX_STORED_EXCEPTIONS,
        }
        _finish_run(run_id, "completed", outcome, summary)
    except Exception as exc:
        log.exception("autopilot: run failed for tenant=%s", tenant_id)
        code = exc.code if isinstance(exc, AppError) else "unexpected"
        summary = {"run_id": run_id, "trigger": trigger, "outcome": "failed",
                   "outcome_reason": "run_failed", "error_code": code,
                   "created": [], "orders_created": 0, "orders_failed": 0,
                   "lines_held": 0, "exceptions": []}
        _finish_run(run_id, "failed", "failed", summary)
        _record_run_event(tenant_id, actor, summary)
        raise
    _record_run_event(tenant_id, actor, summary)
    return summary


def _record_run_event(tenant_id: str, actor: str, summary: dict) -> None:
    from backend.activity.events import record_event
    if summary["outcome"] == "failed":
        record_event(tenant_id, actor, "purchase.autopilot_run_failed",
                     details={"autopilot_held": 0, "created": 0},
                     reason="autopilot_run_failed",
                     reason_params={"error_code": summary.get("error_code")},
                     status="error")
        return
    reason = None
    if summary["outcome"] != "created":
        reason = {"all_lines_held": "autopilot_lines_held",
                  "no_active_session": "autopilot_no_active_session",
                  "all_orders_failed": "autopilot_orders_failed"}.get(
                      summary["outcome_reason"], "autopilot_nothing_to_order")
    elif summary["lines_held"]:
        reason = "autopilot_lines_held"
    record_event(tenant_id, actor, "purchase.autopilot_run",
                 details={"created": summary["orders_created"],
                          "autopilot_held": summary["lines_held"]},
                 reason=reason)


def list_runs(tenant_id: str, limit: int = 10) -> list[dict]:
    rows = query(
        """SELECT id, run_date, trigger, actor, status, outcome, summary, started_at, finished_at
             FROM po_autopilot_runs WHERE tenant_id = %s
            ORDER BY started_at DESC, id DESC LIMIT %s""",
        (tenant_id, limit))
    out = []
    for r in rows:
        d = dict(r)
        for k in ("run_date", "started_at", "finished_at"):
            d[k] = _iso(d.get(k))
        out.append(d)
    return out


# ── The daily pass ───────────────────────────────────────────────────────────

def run_daily_po_autopilot() -> int:
    """Called by the worker after the inventory alerts. One scheduled run per
    tenant per day (the unique index decides, not this loop), and only for
    tenants with an enabled rule. A tenant that fails is logged and recorded;
    the next tenant still runs. Returns the number of tenants run."""
    tenants = [r["tenant_id"] for r in query(
        "SELECT DISTINCT tenant_id FROM po_autopilot_rules WHERE enabled")]
    ran = 0
    for tid in tenants:
        try:
            if run(tid, actor="system", trigger="schedule") is not None:
                ran += 1
        except AppError as exc:
            log.warning("autopilot: tenant=%s skipped today: %s", tid, exc.code)
        except Exception:
            log.exception("autopilot: daily run failed for tenant=%s", tid)
    return ran


__all__ = [
    "MODES", "list_rules", "get_rule", "save_rule", "has_enabled_rules", "evaluate",
    "run", "list_runs", "run_daily_po_autopilot",
]
