"""Who counts as a purchase-order approver: ONE definition, used everywhere a
purchase order's approval is decided.

A person is an approver when they are active, an admin or an analyst, and EITHER
an admin flagged them (`users.can_approve_po`) OR their custom role grants the
`approve_purchases` permission. The second arm follows the role, so taking the
permission out of the role (or the role away) removes the standing; nothing here
looks at where a role came from (a template or hand made).

Demand-plan and consensus approval (`demand_plan_service.approvers`,
`consensus/service.approvers`) decide a different kind of approval (every admin
plus flagged analysts) and are deliberately not part of this.
"""
from __future__ import annotations

from backend.db.connection import query, query_one

PERMISSION = "approve_purchases"

# For a query over `users u`.
APPROVER_SQL = f"""(u.status = 'active' AND u.role IN ('admin', 'analyst')
       AND (u.can_approve_po OR EXISTS (
              SELECT 1 FROM custom_roles cr
               WHERE cr.id = u.custom_role_id AND cr.tenant_id = u.tenant_id
                 AND '{PERMISSION}' = ANY(cr.permissions))))"""


def list_approvers(tenant_id: str) -> list[dict]:
    rows = query(
        f"""SELECT u.id, u.email, u.full_name, u.role FROM users u
             WHERE u.tenant_id = %s AND {APPROVER_SQL}
             ORDER BY u.full_name NULLS LAST, u.email""", (tenant_id,))
    return [dict(r) for r in rows]


def is_approver(tenant_id: str, user_id: str) -> bool:
    return query_one(
        f"SELECT 1 AS x FROM users u WHERE u.id = %s AND u.tenant_id = %s AND {APPROVER_SQL}",
        (user_id, tenant_id)) is not None
