"""One-click role templates per business profile (B4-05, CORE-27).

State is read back from the database; the viewer/analyst/admin trio covers the
admin-only install route.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from backend.auth import permissions as perms
from backend.db.connection import execute, query, query_one
from backend.inventory import po_approval_service as approvals
from backend.inventory import roi_service
from backend.profiles import role_templates as rt
from backend.users import service as user_svc

API = "/api/v1"


def _roles(tid: str) -> list[dict]:
    return query("SELECT * FROM custom_roles WHERE tenant_id = %s", (tid,))


def _install(client, key: str, headers: dict, body: dict | None = None):
    return client.post(f"{API}/roles/templates/{key}/install", json=body or {}, headers=headers)


def test_templates_only_use_existing_permission_keys():
    assert set(rt.ROLE_TEMPLATES) == {
        "comprador", "jefe_de_tienda", "planificador_planta", "jefe_de_bodega", "gerente"}
    for key, tpl in rt.ROLE_TEMPLATES.items():
        assert tpl["permissions"] and set(tpl["permissions"]) <= perms.PERMISSION_SET, key
    assert rt.ROLE_TEMPLATES["jefe_de_tienda"]["requires_warehouse"] is True
    approval = rt.APPROVAL_TEMPLATES["store_order_over_twice_suggested"]
    assert {"threshold_multiplier", "threshold_basis", "warehouse", "supplier_id",
            "self_approve_below"} <= set(approval)
    assert approval["threshold_multiplier"] == 2


def test_install_creates_custom_role(client, test_tenant, auth_headers):
    r = _install(client, "comprador", auth_headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["created"] is True
    rows = _roles(test_tenant["id"])
    assert len(rows) == 1
    assert rows[0]["id"] == data["role"]["id"]
    assert sorted(rows[0]["permissions"]) == sorted(rt.ROLE_TEMPLATES["comprador"]["permissions"])


def test_install_idempotent(client, test_tenant, auth_headers):
    first = _install(client, "gerente", auth_headers).json()["data"]
    second = _install(client, "gerente", auth_headers)
    assert second.status_code == 200, second.text
    assert second.json()["data"]["created"] is False
    assert second.json()["data"]["role"]["id"] == first["role"]["id"]
    assert len(_roles(test_tenant["id"])) == 1


def test_install_admin_only(client, test_tenant, auth_headers, analyst_headers, viewer_headers):
    assert _install(client, "jefe_de_bodega", viewer_headers).status_code == 403
    assert _roles(test_tenant["id"]) == []
    assert _install(client, "jefe_de_bodega", analyst_headers).status_code == 403
    assert _roles(test_tenant["id"]) == []
    assert _install(client, "jefe_de_bodega", auth_headers).status_code == 200
    assert len(_roles(test_tenant["id"])) == 1


def test_unknown_template_is_404(client, test_tenant, auth_headers):
    r = _install(client, "nope", auth_headers)
    assert r.status_code == 404
    assert _roles(test_tenant["id"]) == []


def test_store_manager_requires_warehouse_scope(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    r = _install(client, "jefe_de_tienda", auth_headers)
    assert r.status_code == 422
    assert r.json()["error_code"] == "role_template_requires_warehouse"
    assert _roles(tid) == []

    ghost = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": "Nowhere"})
    assert ghost.status_code == 404
    assert _roles(tid) == []

    wh = f"Tienda-{uuid4().hex[:6]}"
    execute("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s)", (tid, wh))
    wh_id = query_one("SELECT id FROM warehouses WHERE tenant_id = %s AND name = %s", (tid, wh))["id"]
    ok = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh})
    assert ok.status_code == 200, ok.text
    data = ok.json()["data"]
    assert data["warehouse_scope"] == [wh_id]
    rows = [r for r in _roles(tid) if r["template_key"] == "jefe_de_tienda"]
    assert len(rows) == 1 and wh in rows[0]["name"]
    assert rows[0]["template_scope"] == [wh_id]


def _warehouse(tid: str) -> tuple[str, str]:
    name = f"Tienda-{uuid4().hex[:6]}"
    execute("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s)", (tid, name))
    return name, query_one("SELECT id FROM warehouses WHERE tenant_id = %s AND name = %s",
                           (tid, name))["id"]


def _user(tid: str, role: str = "analyst") -> str:
    u = user_svc.create_user(tenant_id=tid, email=f"u-{uuid4().hex[:8]}@example.com",
                             password="TestPass123!", role=role, full_name="Person")
    user_svc.mark_verified(tid, u["id"])
    return u["id"]


def _order(tid: str, warehouse: str, qty: float, suggested: float) -> dict:
    po_id = roi_service.log_po_generation(
        tid, "sess-test",
        [{"sku": f"S-{uuid4().hex[:6]}", "recommended_qty": suggested, "final_qty": qty,
          "unit_cost": 10.0, "status": "approved", "supplier": "Acme", "warehouse": warehouse}],
        destination_warehouse=warehouse)["id"]
    return query_one("SELECT * FROM inventory_po_log WHERE id = %s", (po_id,))


def test_no_body_post_installs(client, test_tenant, auth_headers):
    r = client.post(f"{API}/roles/templates/comprador/install", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert len(_roles(test_tenant["id"])) == 1


def test_store_manager_per_warehouse_roles_and_reuse(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    (w1, _), (w2, _) = _warehouse(tid), _warehouse(tid)
    first = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": w1}).json()["data"]
    again = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": w1.lower()}).json()["data"]
    other = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": w2}).json()["data"]
    assert again["created"] is False and again["role"]["id"] == first["role"]["id"]
    assert other["created"] is True and other["role"]["id"] != first["role"]["id"]
    stores = query("SELECT id FROM custom_roles WHERE tenant_id = %s AND template_key = 'jefe_de_tienda'", (tid,))
    assert len(stores) == 2
    rules = query("SELECT warehouse FROM po_approval_rules WHERE tenant_id = %s AND threshold_multiplier IS NOT NULL", (tid,))
    assert sorted(r["warehouse"] for r in rules) == sorted([w1, w2])


def test_installed_rule_row_and_inactive_without_approver(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    wh, _ = _warehouse(tid)
    data = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh}).json()["data"]
    assert data["approval_rule"]["needs_approver"] is True
    row = query_one("SELECT * FROM po_approval_rules WHERE tenant_id = %s AND warehouse = %s", (tid, wh))
    assert row["threshold"] is None and float(row["threshold_multiplier"]) == 2
    assert row["threshold_basis"] == "suggested_value" and row["active"] is False
    assert data["approver_role"]["template_key"] == "gerente"
    # An approver appears (a holder of the area-manager role): installing again activates the rule.
    uid = _user(tid)
    execute("UPDATE users SET custom_role_id = %s WHERE id = %s", (data["approver_role"]["id"], uid))
    assert uid in [a["id"] for a in approvals.list_approvers(tid)]
    _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh})
    assert query_one("SELECT active FROM po_approval_rules WHERE id = %s", (row["id"],))["active"] is True
    assert query_one("SELECT COUNT(*) AS n FROM po_approval_rules WHERE tenant_id = %s", (tid,))["n"] == 1


def test_relative_rule_enforces_2_5x_not_1_5x(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    wh, _ = _warehouse(tid)
    data = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh}).json()["data"]
    uid = _user(tid)
    execute("UPDATE users SET custom_role_id = %s WHERE id = %s", (data["approver_role"]["id"], uid))
    _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh})
    over = approvals.requirement(tid, _order(tid, wh, qty=250, suggested=100))
    under = approvals.requirement(tid, _order(tid, wh, qty=150, suggested=100))
    exact = approvals.requirement(tid, _order(tid, wh, qty=200, suggested=100))
    unsuggested = approvals.requirement(tid, _order(tid, wh, qty=10, suggested=0))
    other_store = approvals.requirement(tid, _order(tid, "principal", qty=250, suggested=100))
    assert over["required"] is True and over["status"] == "approval_needed"
    assert under["required"] is False and under["status"] == "not_required"
    assert exact["required"] is False
    assert unsuggested["required"] is True      # nothing suggested: any order exceeds 2x of it
    assert other_store["required"] is False     # the rule is scoped to the store's warehouse


def test_absolute_rules_unchanged(test_tenant):
    tid = test_tenant["id"]
    rule = query_one(
        "INSERT INTO po_approval_rules (tenant_id, threshold, created_by) VALUES (%s, 1000, 'test') RETURNING id",
        (tid,))["id"]
    big = approvals.requirement(tid, _order(tid, "principal", qty=100, suggested=100))     # 1000
    small = approvals.requirement(tid, _order(tid, "principal", qty=99, suggested=99))     # 990
    assert big["required"] is True and big["rule_id"] == rule
    assert small["required"] is False
    with pytest.raises(Exception):      # a rule is absolute or relative, never neither
        execute("INSERT INTO po_approval_rules (tenant_id, created_by) VALUES (%s, 'test')", (tid,))


def test_assigning_a_store_role_applies_its_warehouse_scope(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    (w1, id1), (w2, id2) = _warehouse(tid), _warehouse(tid)
    role = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": w1}).json()["data"]["role"]
    free, narrow, pre = _user(tid), _user(tid), _user(tid)
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (f'["{id2}"]', narrow))
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (f'["{id1}", "{id2}"]', pre))
    for uid in (free, narrow, pre):
        r = client.put(f"{API}/users/{uid}/custom-role", json={"custom_role_id": role["id"]}, headers=auth_headers)
        assert r.status_code == 200, r.text
    scope = lambda u: query_one("SELECT warehouse_scope FROM users WHERE id = %s", (u,))["warehouse_scope"]
    assert scope(free) == [id1]
    assert scope(narrow) == []              # never widened beyond what they had
    assert scope(pre) == [id1]
    assert query_one("SELECT custom_role_id FROM users WHERE id = %s", (free,))["custom_role_id"] == role["id"]
    # An unscoped template leaves the person's scope alone.
    other = _user(tid)
    buyer = _install(client, "comprador", auth_headers).json()["data"]["role"]
    client.put(f"{API}/users/{other}/custom-role", json={"custom_role_id": buyer["id"]}, headers=auth_headers)
    assert scope(other) is None


def test_settings_show_needs_approver_and_multiplier_is_editable(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    wh, _ = _warehouse(tid)
    data = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh}).json()["data"]
    rule_id = data["approval_rule"]["id"]
    rules = client.get(f"{API}/inventory/po-approval/settings", headers=auth_headers).json()["data"]["rules"]
    shown = next(r for r in rules if r["id"] == rule_id)
    assert shown["threshold"] is None and shown["threshold_multiplier"] == 2
    assert shown["active"] is False and shown["needs_approver"] is True

    r = client.patch(f"{API}/inventory/po-approval/rules/{rule_id}",
                     json={"threshold_multiplier": 3}, headers=auth_headers)
    assert r.status_code == 200, r.text
    row = query_one("SELECT threshold, threshold_multiplier, threshold_basis FROM po_approval_rules WHERE id = %s", (rule_id,))
    assert row["threshold"] is None and float(row["threshold_multiplier"]) == 3
    assert row["threshold_basis"] == "suggested_value"

    # An absolute value replaces the relative one.
    r = client.patch(f"{API}/inventory/po-approval/rules/{rule_id}", json={"threshold": 500}, headers=auth_headers)
    assert r.status_code == 200, r.text
    row = query_one("SELECT threshold, threshold_multiplier, threshold_basis FROM po_approval_rules WHERE id = %s", (rule_id,))
    assert float(row["threshold"]) == 500 and row["threshold_multiplier"] is None and row["threshold_basis"] is None


def test_approver_follows_the_roles_permission(client, test_tenant, auth_headers, monkeypatch):
    """One definition of approver: the flag OR a role granting approve_purchases.
    A gerente-template holder gets a working email link and can delegate; once the
    permission leaves the role they are neither."""
    from datetime import date, timedelta
    from backend.auth.jwt_handler import create_access_token
    from backend.config import settings
    from backend.inventory import po_approval_link_service as links
    from backend.inventory import po_delegation_service as delegation
    from backend.notifications import email as email_mod

    monkeypatch.setattr(settings, "approval_links_enabled", True)
    sent: dict[str, str] = {}
    monkeypatch.setattr(email_mod, "send_po_approval_request_email",
                        lambda **kw: sent.__setitem__(kw["to"], kw.get("decision_url")) or True)
    tid = test_tenant["id"]
    role = _install(client, "gerente", auth_headers).json()["data"]["role"]
    email = f"boss-{uuid4().hex[:6]}@example.com"
    boss = user_svc.create_user(tenant_id=tid, email=email, password="TestPass123!",
                                role="analyst", full_name="Boss")
    user_svc.mark_verified(tid, boss["id"])
    execute("UPDATE users SET custom_role_id = %s WHERE id = %s", (role["id"], boss["id"]))
    requester = user_svc.create_user(tenant_id=tid, email=f"r-{uuid4().hex[:6]}@example.com",
                                     password="TestPass123!", role="analyst", full_name="Req")
    user_svc.mark_verified(tid, requester["id"])
    other = _user(tid)

    assert approvals.is_approver(tid, boss["id"]) is True
    assert boss["id"] in [a["id"] for a in approvals.list_approvers(tid)]

    execute("INSERT INTO po_approval_rules (tenant_id, threshold, created_by) VALUES (%s, 100, 'test')", (tid,))
    po_id = roi_service.log_po_generation(
        tid, "sess-test", [{"sku": f"S-{uuid4().hex[:6]}", "final_qty": 100, "unit_cost": 60.0,
                            "status": "approved", "supplier": "Acme", "display_name": "W"}])["id"]
    req_headers = {"Authorization": "Bearer " + create_access_token(
        requester["id"], tid, "analyst", email_verified=True)}
    assert client.post(f"{API}/inventory/po/{po_id}/approval/request", headers=req_headers).status_code == 200
    assert sent.get(email), "the gerente holder was mailed a decision link"
    token = sent[email].rstrip("/").rsplit("/", 1)[-1]
    assert client.get(f"{API}/approval-links/{token}").status_code == 200
    assert links._eligible_approver(tid, boss["id"], po_id) is not None
    today = date.today()
    made = delegation.create(tid, boss["id"], delegate_id=other, starts_on=today.isoformat(),
                             ends_on=(today + timedelta(days=2)).isoformat(), note=None)
    assert query_one("SELECT delegator_id FROM po_approval_delegations WHERE id = %s", (made["id"],))["delegator_id"] == boss["id"]

    # The permission leaves the role: no longer an approver anywhere.
    execute("UPDATE custom_roles SET permissions = array_remove(permissions, 'approve_purchases') WHERE id = %s",
            (role["id"],))
    assert approvals.is_approver(tid, boss["id"]) is False
    assert boss["id"] not in [a["id"] for a in approvals.list_approvers(tid)]
    assert links._eligible_approver(tid, boss["id"], po_id) is None
    assert client.get(f"{API}/approval-links/{token}").status_code == 404
    with pytest.raises(Exception) as err:
        delegation.create(tid, boss["id"], delegate_id=other, starts_on=today.isoformat(),
                          ends_on=(today + timedelta(days=2)).isoformat(), note=None)
    assert getattr(err.value, "code", None) == "po_delegation_not_approver"


def test_rule_is_found_by_template_not_by_its_current_value(client, test_tenant, auth_headers):
    tid = test_tenant["id"]
    wh, _ = _warehouse(tid)
    first = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh}).json()["data"]["approval_rule"]
    assert query_one("SELECT template_key FROM po_approval_rules WHERE id = %s", (first["id"],))["template_key"] \
        == "store_order_over_twice_suggested"
    client.patch(f"{API}/inventory/po-approval/rules/{first['id']}", json={"threshold": 750}, headers=auth_headers)
    again = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh}).json()["data"]["approval_rule"]
    assert again["id"] == first["id"]
    rows = query("SELECT threshold FROM po_approval_rules WHERE tenant_id = %s AND warehouse = %s", (tid, wh))
    assert len(rows) == 1 and float(rows[0]["threshold"]) == 750      # the admin's edit survives


def test_scoped_admin_cannot_install_the_store_template(client, test_tenant, auth_headers, registered_user):
    tid = test_tenant["id"]
    wh, wh_id = _warehouse(tid)
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s",
            (f'["{wh_id}"]', registered_user["user"]["id"]))
    r = _install(client, "jefe_de_tienda", auth_headers, {"warehouse": wh})
    assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_setting"
    assert _roles(tid) == []
    assert query_one("SELECT COUNT(*) AS n FROM po_approval_rules WHERE tenant_id = %s", (tid,))["n"] == 0
