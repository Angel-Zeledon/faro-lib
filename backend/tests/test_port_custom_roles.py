"""Custom roles: the management routes, ported from the Rust API.

Every claim is read back from the database: the role row, `users.custom_role_id`,
the audit row (with before/after) and the activity event.
"""
from __future__ import annotations

import json
from uuid import uuid4

import pytest

from backend.auth import permissions as perms
from backend.db.connection import execute, query, query_one
from backend.users import service as user_svc

API = "/api/v1"


# -- Helpers -------------------------------------------------------------------

def _user(client, tenant_id: str, role: str, label: str) -> dict:
    email = f"{label}-{uuid4().hex[:8]}@example.com"
    u = user_svc.create_user(tenant_id=tenant_id, email=email, password="TestPass123!",
                             role=role, full_name=label)
    user_svc.mark_verified(tenant_id, u["id"])
    r = client.post(f"{API}/auth/login", json={"email": email, "password": "TestPass123!"})
    assert r.status_code == 200, r.text
    return {"id": u["id"], "headers": {"Authorization": f"Bearer {r.json()['data']['access_token']}"}}


@pytest.fixture
def world(client, test_tenant, registered_user, auth_headers):
    tid = test_tenant["id"]
    w = {
        "tid": tid,
        "admin_id": registered_user["user"]["id"],
        "admin": auth_headers,
        "analyst": _user(client, tid, "analyst", "analyst"),
        "viewer": _user(client, tid, "viewer", "viewer"),
        "editor": _user(client, tid, "admin", "editor"),
        "plain": _user(client, tid, "admin", "plain"),
        "target": _user(client, tid, "analyst", "target"),
    }
    return w


def role_row(tid: str, name: str):
    return query_one("SELECT * FROM custom_roles WHERE tenant_id = %s AND lower(name) = lower(%s)", (tid, name))


def roles_count(tid: str) -> int:
    return query_one("SELECT COUNT(*) AS n FROM custom_roles WHERE tenant_id = %s", (tid,))["n"]


def user_role(uid: str):
    return query_one("SELECT custom_role_id FROM users WHERE id = %s", (uid,))["custom_role_id"]


def audit_rows(tid: str, action: str, resource: str | None = None) -> list[dict]:
    sql = "SELECT context FROM activity_logs WHERE tenant_id = %s AND action = %s"
    params = [tid, f"audit.{action}"]
    if resource:
        sql += " AND resource = %s"
        params.append(resource)
    out = []
    for r in query(sql + " ORDER BY created_at", tuple(params)):
        c = r["context"]
        out.append(json.loads(c) if isinstance(c, str) else c)
    return out


def events(tid: str, action: str, resource: str | None = None) -> list[dict]:
    sql = "SELECT context FROM activity_logs WHERE tenant_id = %s AND action = %s"
    params = [tid, action]
    if resource:
        sql += " AND resource = %s"
        params.append(resource)
    return query(sql, tuple(params))


def post_role(client, w, who, name, permissions, description=None):
    body = {"name": name, "permissions": permissions}
    if description is not None:
        body["description"] = description
    headers = w[who] if who == "admin" else w[who]["headers"]
    return client.post(f"{API}/roles", json=body, headers=headers)


def hdr(w, who):
    return w[who] if who == "admin" else w[who]["headers"]


def assign(client, w, who, uid, role_id):
    return client.put(f"{API}/users/{uid}/custom-role", json={"custom_role_id": role_id},
                      headers=hdr(w, who))


def code(r):
    return r.json().get("error_code")


# -- Catalogue and guards ------------------------------------------------------

class TestGuards:
    def test_catalogue_is_the_catalogue_file(self, client, world):
        r = client.get(f"{API}/roles/permissions", headers=world["admin"])
        assert r.status_code == 200, r.text
        listed = r.json()["data"]["permissions"]
        assert [p["name"] for p in listed] == list(perms.PERMISSIONS)
        assert all(p["description"] for p in listed)

    @pytest.mark.parametrize("who", ["analyst", "viewer"])
    def test_reads_are_refused_to_non_admins(self, client, world, who):
        for path in ("/roles", "/roles/permissions", "/roles/whatever"):
            r = client.get(f"{API}{path}", headers=hdr(world, who))
            assert r.status_code == 403 and code(r) == "role_not_permitted", path

    def test_no_token_is_401(self, client):
        assert client.get(f"{API}/roles").status_code == 401

    @pytest.mark.parametrize("who", ["analyst", "viewer"])
    def test_create_refused_and_nothing_written(self, client, world, who):
        before = roles_count(world["tid"])
        r = post_role(client, world, who, f"Nope {who}", ["view_users"])
        assert r.status_code == 403 and code(r) == "role_not_permitted"
        assert roles_count(world["tid"]) == before
        assert role_row(world["tid"], f"Nope {who}") is None

    def test_an_api_key_can_never_reach_roles(self, client, world):
        r = client.post(f"{API}/api-keys", json={"name": "k", "scope": "write"}, headers=world["admin"])
        if r.status_code not in (200, 201):
            pytest.skip("key minting unavailable in this environment")
        key = r.json()["data"].get("key") or r.json()["data"].get("api_key")
        r2 = client.get(f"{API}/roles", headers={"Authorization": f"Bearer {key}"})
        assert r2.status_code == 403 and code(r2) == "api_key_route_not_exposed"


# -- Create / list / get --------------------------------------------------------

class TestCreate:
    def test_create_writes_row_audit_and_event(self, client, world):
        tid = world["tid"]
        r = post_role(client, world, "admin", "  Buyers  ",
                      ["view_inventory", "manage_inventory", "view_inventory"], "  Buys things ")
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        row = role_row(tid, "Buyers")
        assert row is not None and row["name"] == "Buyers"
        assert row["description"] == "Buys things"
        assert sorted(row["permissions"]) == ["manage_inventory", "view_inventory"]
        assert row["created_by"] == world["admin_id"] and row["tenant_id"] == tid
        assert data["id"] == row["id"] and data["user_count"] == 0
        assert data["permissions"] == ["manage_inventory", "view_inventory"]
        assert data["created_by"] == world["admin_id"]
        aud = audit_rows(tid, "role.created", row["id"])
        assert len(aud) == 1
        assert aud[0]["after"]["permissions"] == ["manage_inventory", "view_inventory"]
        assert aud[0]["before"] is None and aud[0]["target_type"] == "role"
        assert aud[0]["target_label"] == "Buyers"
        assert len(events(tid, "account.custom_role_created", row["id"])) == 1

    def test_duplicate_name_any_case_is_409(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_users"])
        n = roles_count(world["tid"])
        r = post_role(client, world, "admin", "buyers", ["view_users"])
        assert r.status_code == 409 and code(r) == "custom_role_name_taken"
        assert roles_count(world["tid"]) == n

    def test_unknown_permission_refused_not_dropped(self, client, world):
        r = post_role(client, world, "admin", "Typo", ["view_users", "root"])
        assert r.status_code == 422 and code(r) == "custom_role_unknown_permission"
        assert r.json()["error_params"] == {"permission": "root"}
        assert role_row(world["tid"], "Typo") is None

    @pytest.mark.parametrize("body", [
        {"name": "NoPerms"},
        {"name": "   ", "permissions": []},
        {"name": "a\u0000b", "permissions": []},
        {"name": "x" * 61, "permissions": []},
        {"name": 5, "permissions": []},
        {"name": "X1", "permissions": "view_users"},
        {"name": "X2", "permissions": [1]},
        {"name": "X3", "permissions": [], "description": None},
        {"name": "X4", "permissions": [], "description": "d" * 301},
        {},
    ])
    def test_invalid_bodies_are_422_and_write_nothing(self, client, world, body):
        before = roles_count(world["tid"])
        r = client.post(f"{API}/roles", json=body, headers=world["admin"])
        assert r.status_code == 422 and code(r) == "validation_error", r.text
        assert roles_count(world["tid"]) == before

    def test_name_of_exactly_60_and_empty_role_are_allowed(self, client, world):
        assert post_role(client, world, "admin", "x" * 60, []).status_code == 200
        assert role_row(world["tid"], "x" * 60)["permissions"] == []

    def test_the_account_ceiling(self, client, world, monkeypatch):
        tid = world["tid"]
        for i in range(50):
            execute("INSERT INTO custom_roles (id, tenant_id, name, permissions) VALUES (%s, %s, %s, %s)",
                    (f"r{i}-{uuid4().hex[:6]}", tid, f"Bulk {i}", ["view_users"]))
        r = post_role(client, world, "admin", "One too many", [])
        assert r.status_code == 409 and code(r) == "custom_role_limit"
        assert r.json()["error_params"] == {"max": 50}
        assert roles_count(tid) == 50


class TestReads:
    def test_list_shows_roles_with_user_counts_sorted(self, client, world):
        post_role(client, world, "admin", "beta", ["view_users"])
        post_role(client, world, "admin", "Alpha", ["view_users"])
        alpha = role_row(world["tid"], "Alpha")["id"]
        assign(client, world, "admin", world["target"]["id"], alpha)
        r = client.get(f"{API}/roles", headers=world["admin"])
        assert r.status_code == 200
        roles = r.json()["data"]["roles"]
        assert [x["name"] for x in roles] == ["Alpha", "beta"]
        assert roles[0]["user_count"] == 1 and roles[1]["user_count"] == 0

    def test_get_one_and_missing(self, client, world):
        post_role(client, world, "admin", "One", ["view_users"])
        rid = role_row(world["tid"], "One")["id"]
        r = client.get(f"{API}/roles/{rid}", headers=world["admin"])
        assert r.status_code == 200 and r.json()["data"]["name"] == "One"
        r = client.get(f"{API}/roles/role-nope", headers=world["admin"])
        assert r.status_code == 404 and code(r) == "custom_role_not_found"

    def test_dangling_permission_names_never_show_as_granted(self, client, world):
        rid = f"r-{uuid4().hex[:8]}"
        execute("INSERT INTO custom_roles (id, tenant_id, name, permissions) VALUES (%s, %s, %s, %s)",
                (rid, world["tid"], "Old", ["view_users", "removed_long_ago", "view_users"]))
        r = client.get(f"{API}/roles/{rid}", headers=world["admin"])
        assert r.json()["data"]["permissions"] == ["view_users"]

    def test_roles_me_unrestricted_and_restricted(self, client, world):
        me = client.get(f"{API}/roles/me", headers=world["admin"]).json()["data"]
        assert me["restricted"] is False and me["custom_role"] is None
        assert me["role"] == "admin" and me["permissions"] == sorted(perms.PERMISSIONS)
        post_role(client, world, "admin", "Buyers", ["view_inventory", "export_data"])
        rid = role_row(world["tid"], "Buyers")["id"]
        assign(client, world, "admin", world["target"]["id"], rid)
        me = client.get(f"{API}/roles/me", headers=world["target"]["headers"]).json()["data"]
        assert me["restricted"] is True and me["role"] == "analyst"
        assert me["custom_role"] == {"id": rid, "name": "Buyers"}
        assert me["permissions"] == ["export_data", "view_inventory"]

    def test_roles_me_with_a_dangling_role_id(self, client, world):
        execute("UPDATE users SET custom_role_id = 'gone' WHERE id = %s", (world["target"]["id"],))
        me = client.get(f"{API}/roles/me", headers=world["target"]["headers"]).json()["data"]
        assert me["restricted"] is True and me["permissions"] == []
        assert me["custom_role"] == {"id": "gone", "name": None}

    def test_roles_me_needs_a_login(self, client):
        assert client.get(f"{API}/roles/me").status_code == 401


# -- Another tenant --------------------------------------------------------------

class TestOtherTenant:
    @pytest.fixture
    def other(self, client):
        from backend.tenants.service import create_tenant
        t = create_tenant(f"pytest-{uuid4().hex[:10]}")
        o = {"tid": t["id"], "admin": _user(client, t["id"], "admin", "otheradmin"),
             "analyst": _user(client, t["id"], "analyst", "otheranalyst")}
        yield o
        execute("DELETE FROM tenants WHERE id = %s", (t["id"],))

    def test_every_route_is_404_across_tenants_and_changes_nothing(self, client, world, other):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        h = other["admin"]["headers"]
        assert client.get(f"{API}/roles/{rid}", headers=h).status_code == 404
        r = client.patch(f"{API}/roles/{rid}", json={"name": "Hijacked"}, headers=h)
        assert r.status_code == 404 and code(r) == "custom_role_not_found"
        assert role_row(world["tid"], "Buyers") is not None
        r = client.delete(f"{API}/roles/{rid}", headers=h)
        assert r.status_code == 404 and role_row(world["tid"], "Buyers") is not None
        r = client.put(f"{API}/users/{other['analyst']['id']}/custom-role",
                       json={"custom_role_id": rid}, headers=h)
        assert r.status_code == 404 and code(r) == "custom_role_not_found"
        assert user_role(other["analyst"]["id"]) is None
        r = client.put(f"{API}/users/{world['target']['id']}/custom-role",
                       json={"custom_role_id": None}, headers=h)
        assert r.status_code == 404 and code(r) == "user_not_found"
        assert client.get(f"{API}/roles", headers=h).json()["data"]["roles"] == []


# -- Update ----------------------------------------------------------------------

class TestUpdate:
    def test_update_audits_before_and_after(self, client, world):
        tid = world["tid"]
        post_role(client, world, "admin", "Buyers", ["view_inventory", "manage_inventory"])
        rid = role_row(tid, "Buyers")["id"]
        r = client.patch(f"{API}/roles/{rid}", headers=world["admin"], json={
            "permissions": ["view_inventory", "export_data"], "description": " Buys and exports "})
        assert r.status_code == 200, r.text
        row = role_row(tid, "Buyers")
        assert sorted(row["permissions"]) == ["export_data", "view_inventory"]
        assert row["description"] == "Buys and exports"
        assert row["updated_at"] >= row["created_at"]
        aud = audit_rows(tid, "role.updated", rid)
        assert len(aud) == 1
        assert aud[0]["before"]["permissions"] == ["manage_inventory", "view_inventory"]
        assert aud[0]["after"]["permissions"] == ["export_data", "view_inventory"]
        assert len(events(tid, "account.custom_role_updated", rid)) == 1

    def test_rename_only_keeps_the_rest(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory"], "keep me")
        rid = role_row(world["tid"], "Buyers")["id"]
        r = client.patch(f"{API}/roles/{rid}", json={"name": "Purchasers"}, headers=world["admin"])
        assert r.status_code == 200
        row = role_row(world["tid"], "Purchasers")
        assert row["description"] == "keep me" and row["permissions"] == ["view_inventory"]

    def test_empty_patch_and_null_fields(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = client.patch(f"{API}/roles/{rid}", json={}, headers=world["admin"])
        assert r.status_code == 422 and code(r) == "custom_role_nothing_to_change"
        for bad in ({"name": None}, {"permissions": None}, {"description": None}):
            r = client.patch(f"{API}/roles/{rid}", json=bad, headers=world["admin"])
            assert r.status_code == 422 and code(r) == "validation_error", bad

    def test_rename_onto_existing_name_is_409(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        post_role(client, world, "admin", "Empty role", [])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = client.patch(f"{API}/roles/{rid}", json={"name": "empty ROLE"}, headers=world["admin"])
        assert r.status_code == 409 and code(r) == "custom_role_name_taken"
        assert role_row(world["tid"], "Buyers") is not None

    def test_missing_role_and_unknown_permission(self, client, world):
        r = client.patch(f"{API}/roles/role-nope", json={"name": "Z"}, headers=world["admin"])
        assert r.status_code == 404 and code(r) == "custom_role_not_found"
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = client.patch(f"{API}/roles/{rid}", json={"permissions": ["root"]}, headers=world["admin"])
        assert r.status_code == 422 and code(r) == "custom_role_unknown_permission"
        assert role_row(world["tid"], "Buyers")["permissions"] == ["view_inventory"]

    @pytest.mark.parametrize("who", ["analyst", "viewer"])
    def test_refused_for_non_admins_row_unchanged(self, client, world, who):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = client.patch(f"{API}/roles/{rid}", json={"name": "X"}, headers=hdr(world, who))
        assert r.status_code == 403 and code(r) == "role_not_permitted"
        assert role_row(world["tid"], "Buyers") is not None


# -- Delete ----------------------------------------------------------------------

class TestDelete:
    def test_delete_removes_row_audits_and_records_event(self, client, world):
        tid = world["tid"]
        post_role(client, world, "admin", "Temp", ["view_users"])
        rid = role_row(tid, "Temp")["id"]
        r = client.delete(f"{API}/roles/{rid}", headers=world["admin"])
        assert r.status_code == 200 and r.json()["data"] == {"deleted": rid}
        assert role_row(tid, "Temp") is None
        aud = audit_rows(tid, "role.deleted", rid)
        assert len(aud) == 1 and aud[0]["before"]["name"] == "Temp" and aud[0]["after"] is None
        assert len(events(tid, "account.custom_role_deleted", rid)) == 1

    def test_a_role_in_use_cannot_be_deleted(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        assign(client, world, "admin", world["target"]["id"], rid)
        r = client.delete(f"{API}/roles/{rid}", headers=world["admin"])
        assert r.status_code == 409 and code(r) == "custom_role_in_use"
        assert r.json()["error_params"] == {"users": 1}
        assert role_row(world["tid"], "Buyers") is not None

    def test_missing_and_non_admin(self, client, world):
        assert client.delete(f"{API}/roles/role-nope", headers=world["admin"]).status_code == 404
        post_role(client, world, "admin", "Temp", [])
        rid = role_row(world["tid"], "Temp")["id"]
        for who in ("analyst", "viewer"):
            r = client.delete(f"{API}/roles/{rid}", headers=hdr(world, who))
            assert r.status_code == 403
        assert role_row(world["tid"], "Temp") is not None


# -- Assignment and enforcement ----------------------------------------------------

class TestAssign:
    def test_assign_sets_column_and_audits(self, client, world):
        tid = world["tid"]
        post_role(client, world, "admin", "Buyers", ["view_inventory", "export_data"])
        rid = role_row(tid, "Buyers")["id"]
        tgt = world["target"]["id"]
        r = assign(client, world, "admin", tgt, rid)
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"user_id": tgt, "custom_role": {"id": rid, "name": "Buyers"}}
        assert user_role(tgt) == rid
        aud = audit_rows(tid, "user.role_assigned", tgt)
        assert len(aud) == 1 and aud[0]["before"] == {"custom_role": None}
        assert aud[0]["after"]["custom_role"]["id"] == rid
        assert aud[0]["target_type"] == "user"
        ev = events(tid, "account.custom_role_assigned", tgt)
        assert len(ev) == 1

    def test_clear_with_null_and_idempotent_noop(self, client, world):
        tid = world["tid"]
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(tid, "Buyers")["id"]
        tgt = world["target"]["id"]
        assign(client, world, "admin", tgt, rid)
        n_aud = len(audit_rows(tid, "user.role_assigned", tgt))
        again = assign(client, world, "admin", tgt, rid)
        assert again.status_code == 200 and again.json()["data"]["custom_role"]["id"] == rid
        # a no-op writes no new event
        assert len(events(tid, "account.custom_role_assigned", tgt)) == 1
        r = assign(client, world, "admin", tgt, None)
        assert r.status_code == 200 and r.json()["data"] == {"user_id": tgt, "custom_role": None}
        assert user_role(tgt) is None
        aud = audit_rows(tid, "user.role_assigned", tgt)
        assert aud[-1]["before"]["custom_role"]["id"] == rid and aud[-1]["after"] == {"custom_role": None}
        assert len(aud) >= n_aud + 1

    def test_unrestricted_noop_clear_is_200(self, client, world):
        r = assign(client, world, "admin", world["target"]["id"], None)
        assert r.status_code == 200 and r.json()["data"]["custom_role"] is None

    def test_self_assignment_refused(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = assign(client, world, "admin", world["admin_id"], rid)
        assert r.status_code == 403 and code(r) == "custom_role_self_assign"
        assert user_role(world["admin_id"]) is None

    @pytest.mark.parametrize("who", ["analyst", "viewer"])
    def test_refused_for_non_admins(self, client, world, who):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = assign(client, world, who, world["target"]["id"], rid)
        assert r.status_code == 403 and code(r) == "role_not_permitted"
        assert user_role(world["target"]["id"]) is None

    def test_unknown_role_unknown_user(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory"])
        rid = role_row(world["tid"], "Buyers")["id"]
        r = assign(client, world, "admin", world["target"]["id"], "role-nope")
        assert r.status_code == 404 and code(r) == "custom_role_not_found"
        r = assign(client, world, "admin", "usr-nope", rid)
        assert r.status_code == 404 and code(r) == "user_not_found"

    @pytest.mark.parametrize("body", [{}, {"custom_role_id": 5}, {"custom_role_id": ""}, {"custom_role_id": "  "}])
    def test_the_body_must_name_custom_role_id(self, client, world, body):
        r = client.put(f"{API}/users/{world['target']['id']}/custom-role", json=body, headers=world["admin"])
        assert r.status_code == 422 and code(r) == "validation_error", body
        assert user_role(world["target"]["id"]) is None


class TestLastAdmin:
    def test_refused_when_no_other_unrestricted_active_admin_remains(self, client, world):
        tid = world["tid"]
        post_role(client, world, "admin", "Small", ["view_users"])
        post_role(client, world, "admin", "Everything", list(perms.PERMISSIONS))
        small = role_row(tid, "Small")["id"]
        everything = role_row(tid, "Everything")["id"]
        # The caller holds a role with the WHOLE catalogue (so nothing is above
        # them), which also means they no longer count as "not limited by a role".
        assert assign(client, world, "editor", world["admin_id"], everything).status_code == 200
        target = _user(client, tid, "admin", "lone")
        for k in ("editor", "plain"):
            execute("UPDATE users SET status = 'inactive' WHERE id = %s", (world[k]["id"],))
        r = assign(client, world, "admin", target["id"], small)
        assert r.status_code == 409 and code(r) == "custom_role_last_admin", r.text
        assert user_role(target["id"]) is None
        # ... but an inactive target is not the company's last administrator.
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (target["id"],))
        assert assign(client, world, "admin", target["id"], small).status_code == 200
        assert user_role(target["id"]) == small

    def test_allowed_when_another_unrestricted_admin_exists(self, client, world):
        post_role(client, world, "admin", "Small", ["view_users"])
        small = role_row(world["tid"], "Small")["id"]
        r = assign(client, world, "admin", world["editor"]["id"], small)
        assert r.status_code == 200
        assert user_role(world["editor"]["id"]) == small


class TestEnforcementStillBinds:
    """The permission check lives in `get_current_user`; these routes only manage it."""

    def test_a_removed_permission_is_felt_on_the_next_request(self, client, world):
        post_role(client, world, "admin", "Buyers", ["view_inventory", "manage_inventory", "manage_settings"])
        rid = role_row(world["tid"], "Buyers")["id"]
        assign(client, world, "admin", world["target"]["id"], rid)
        h = world["target"]["headers"]
        r = client.post(f"{API}/inventory/warehouses", json={"name": f"W-{uuid4().hex[:6]}"}, headers=h)
        assert r.status_code in (200, 201), r.text
        client.patch(f"{API}/roles/{rid}", json={"permissions": ["view_inventory"]}, headers=world["admin"])
        r = client.post(f"{API}/inventory/warehouses", json={"name": f"W-{uuid4().hex[:6]}"}, headers=h)
        assert r.status_code == 403 and code(r) == "permission_denied"
        assert r.json()["error_params"] == {"permission": "manage_settings"}


# -- Privilege escalation ------------------------------------------------------------

class TestEscalation:
    @pytest.fixture
    def managers(self, client, world):
        tid = world["tid"]
        post_role(client, world, "admin", "Role manager", ["manage_roles", "view_users", "view_inventory"])
        post_role(client, world, "admin", "Small", ["view_inventory"])
        post_role(client, world, "admin", "Big", ["manage_settings", "view_inventory"])
        post_role(client, world, "admin", "Users only", ["view_users"])
        ids = {n: role_row(tid, n)["id"] for n in ("Role manager", "Small", "Big", "Users only")}
        assert assign(client, world, "admin", world["editor"]["id"], ids["Role manager"]).status_code == 200
        assert assign(client, world, "admin", world["plain"]["id"], ids["Users only"]).status_code == 200
        return ids

    def test_cannot_create_a_role_above_own_set(self, client, world, managers):
        n = roles_count(world["tid"])
        r = post_role(client, world, "editor", "Mine", ["manage_roles", "manage_settings"])
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert r.json()["error_params"] == {"permissions": ["manage_settings"]}
        assert roles_count(world["tid"]) == n
        assert post_role(client, world, "editor", "Within", ["view_users"]).status_code == 200

    def test_cannot_edit_or_delete_own_role(self, client, world, managers):
        rid = managers["Role manager"]
        r = client.patch(f"{API}/roles/{rid}", json={"permissions": list(perms.PERMISSIONS)},
                         headers=hdr(world, "editor"))
        assert r.status_code == 403 and code(r) == "custom_role_self_edit"
        assert sorted(role_row(world["tid"], "Role manager")["permissions"]) == \
            sorted(["manage_roles", "view_users", "view_inventory"])
        r = client.delete(f"{API}/roles/{rid}", headers=hdr(world, "editor"))
        assert r.status_code == 403 and code(r) == "custom_role_self_edit"
        assert role_row(world["tid"], "Role manager") is not None

    def test_cannot_touch_a_role_above_own_set(self, client, world, managers):
        big = managers["Big"]
        r = client.patch(f"{API}/roles/{big}", json={"permissions": []}, headers=hdr(world, "editor"))
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert sorted(role_row(world["tid"], "Big")["permissions"]) == ["manage_settings", "view_inventory"]
        r = client.delete(f"{API}/roles/{big}", headers=hdr(world, "editor"))
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert role_row(world["tid"], "Big") is not None

    def test_cannot_assign_a_bigger_role_or_touch_unrestricted_people(self, client, world, managers):
        r = assign(client, world, "editor", world["analyst"]["id"], managers["Big"])
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert user_role(world["analyst"]["id"]) is None
        # The viewer has NO role, so holds the whole catalogue: out of reach.
        r = assign(client, world, "editor", world["viewer"]["id"], managers["Small"])
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert user_role(world["viewer"]["id"]) is None
        r = assign(client, world, "editor", world["admin_id"], managers["Small"])
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert user_role(world["admin_id"]) is None
        r = assign(client, world, "editor", world["editor"]["id"], managers["Small"])
        assert r.status_code == 403 and code(r) == "custom_role_self_assign"

    def test_moving_a_holder_between_roles_inside_own_set(self, client, world, managers):
        post_role(client, world, "editor", "Within", ["view_users"])
        within = role_row(world["tid"], "Within")["id"]
        assign(client, world, "admin", world["analyst"]["id"], managers["Small"])
        r = assign(client, world, "editor", world["analyst"]["id"], within)
        assert r.status_code == 200 and user_role(world["analyst"]["id"]) == within
        # Removing a role is widening: needs the whole catalogue.
        r = assign(client, world, "editor", world["analyst"]["id"], None)
        assert r.status_code == 403 and code(r) == "custom_role_escalation"
        assert user_role(world["analyst"]["id"]) == within

    def test_a_restricted_admin_without_manage_roles_is_stopped_by_the_guard(self, client, world, managers):
        r = post_role(client, world, "plain", "Sneaky", ["view_users"])
        assert r.status_code == 403 and code(r) == "permission_denied"
        assert r.json()["error_params"] == {"permission": "manage_roles"}
        assert role_row(world["tid"], "Sneaky") is None
        # view_users may read the roles
        assert client.get(f"{API}/roles", headers=hdr(world, "plain")).status_code == 200
        r = assign(client, world, "plain", world["target"]["id"], managers["Small"])
        assert r.status_code == 403 and code(r) == "permission_denied"
        assert user_role(world["target"]["id"]) is None
