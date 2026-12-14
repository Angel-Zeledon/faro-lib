"""One-click role templates per business profile (B4-05, CORE-27).

State is read back from the database; the viewer/analyst/admin trio covers the
admin-only install route.
"""
from __future__ import annotations

from uuid import uuid4

from backend.auth import permissions as perms
from backend.db.connection import execute, query, query_one
from backend.profiles import role_templates as rt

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
    assert data["approval_template"]["warehouse"] == wh
    assert data["approval_template"]["threshold_multiplier"] == 2
    rows = _roles(tid)
    assert len(rows) == 1 and wh in rows[0]["name"]
