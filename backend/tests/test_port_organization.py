"""Organization hierarchy routes (`/api/v1/org/*`), ported from Rust.

Links need an administrator on BOTH sides, a grant is one person at a time, and
the consolidated views read only what the live grants open. Every assertion that
matters reads the database directly.
"""
import hashlib
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one


# -- helpers --------------------------------------------------------------------

def _tenant(prefix: str, tier: str | None = None) -> str:
    from backend.tenants.service import create_tenant
    t = create_tenant(f"{prefix}-{uuid4().hex[:8]}")
    if tier:
        execute("UPDATE tenants SET tier = %s WHERE id = %s", (tier, t["id"]))
    return t["id"]


def _user(tenant_id: str, role: str = "admin") -> dict:
    from backend.users import service as user_svc
    email = f"{role}-{uuid4().hex[:8]}@pytest.example.com"
    u = user_svc.create_user(tenant_id=tenant_id, email=email, password="TestPass123!", role=role,
                             full_name=f"Org {role}")
    user_svc.mark_verified(tenant_id, u["id"])
    u["email"] = email
    return u


def _headers(client, user: dict) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": user["email"], "password": "TestPass123!"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


@pytest.fixture
def world(client):
    """A holding (admin, analyst, viewer) and a subsidiary (admin), no link yet."""
    parent, child = _tenant("hold"), _tenant("sub")
    w = {
        "parent": parent, "child": child,
        "p_admin": _user(parent, "admin"), "p_analyst": _user(parent, "analyst"),
        "p_viewer": _user(parent, "viewer"), "c_admin": _user(child, "admin"),
    }
    for k in ("p_admin", "p_analyst", "p_viewer", "c_admin"):
        w[k + "_h"] = _headers(client, w[k])
    yield w
    for t in (parent, child):
        execute("DELETE FROM tenants WHERE id = %s", (t,))


def _link(client, w, label="Norte") -> dict:
    r = client.post("/api/v1/org/links", json={"label": label}, headers=w["p_admin_h"])
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _linked(client, w) -> str:
    """An active link between the two tenants; returns its id."""
    link = _link(client, w)
    r = client.post("/api/v1/org/links/accept", json={"code": link["code"]}, headers=w["c_admin_h"])
    assert r.status_code == 200, r.text
    return link["id"]


def _events(tenant_id: str, action: str) -> list[dict]:
    return query("SELECT user_id, resource, context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                 "ORDER BY created_at", (tenant_id, action))


def _error(resp) -> str:
    return resp.json().get("error_code")


# -- POST /org/links ------------------------------------------------------------

class TestCreateLink:

    def test_admin_mints_a_pending_link_and_only_the_hash_is_stored(self, client, world):
        r = client.post("/api/v1/org/links", json={"label": "  Norte  "}, headers=world["p_admin_h"])
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["label"] == "Norte" and d["status"] == "pending"
        assert d["code"].startswith("orgl_") and len(d["code"]) == 5 + 48
        row = query_one("SELECT * FROM org_links WHERE id = %s", (d["id"],))
        assert row["status"] == "pending" and row["parent_tenant_id"] == world["parent"]
        assert row["child_tenant_id"] is None and row["label"] == "Norte"
        assert row["code_hash"] == hashlib.sha256(d["code"].encode()).hexdigest()
        assert d["code"] not in str(dict(row))
        ev = _events(world["parent"], "org.link_created")
        assert len(ev) == 1 and ev[0]["resource"] == d["id"] and ev[0]["context"]["label"] == "Norte"
        assert "code" not in ev[0]["context"]

    @pytest.mark.parametrize("who", ["p_analyst_h", "p_viewer_h"])
    def test_only_an_admin_may_mint_a_link(self, client, world, who):
        r = client.post("/api/v1/org/links", json={"label": "X"}, headers=world[who])
        assert r.status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM org_links WHERE parent_tenant_id = %s",
                         (world["parent"],))["n"] == 0

    @pytest.mark.parametrize("body", [{}, {"label": ""}, {"label": "   "}, {"label": "x" * 81}, {"label": 5}])
    def test_the_label_must_have_content(self, client, world, body):
        r = client.post("/api/v1/org/links", json=body, headers=world["p_admin_h"])
        assert r.status_code == 422
        assert query_one("SELECT COUNT(*) AS n FROM org_links WHERE parent_tenant_id = %s",
                         (world["parent"],))["n"] == 0

    def test_a_subsidiary_cannot_also_be_a_holding(self, client, world):
        _linked(client, world)
        r = client.post("/api/v1/org/links", json={"label": "Nieta"}, headers=world["c_admin_h"])
        assert r.status_code == 409 and _error(r) == "org_nesting_not_allowed"

    def test_a_trial_tenant_cannot_take_part(self, client):
        t = _tenant("demo", tier="demo")
        try:
            h = _headers(client, _user(t))
            r = client.post("/api/v1/org/links", json={"label": "X"}, headers=h)
            assert r.status_code == 409 and _error(r) == "org_link_not_allowed"
            assert query_one("SELECT COUNT(*) AS n FROM org_links WHERE parent_tenant_id = %s", (t,))["n"] == 0
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (t,))

    def test_too_many_waiting_codes_are_refused(self, client, world):
        for i in range(20):
            execute("""INSERT INTO org_links (id, parent_tenant_id, label, status, code_hash, code_expires_at,
                                              created_by)
                       VALUES (%s, %s, %s, 'pending', %s, NOW() + INTERVAL '1 day', 'u')""",
                    (f"olnk_{uuid4().hex[:12]}", world["parent"], f"l{i}", uuid4().hex + uuid4().hex))
        r = client.post("/api/v1/org/links", json={"label": "one too many"}, headers=world["p_admin_h"])
        assert r.status_code == 409 and _error(r) == "org_too_many_pending_links"
        assert r.json()["error_params"] == {"max": 20}
        assert query_one("SELECT COUNT(*) AS n FROM org_links WHERE parent_tenant_id = %s",
                         (world["parent"],))["n"] == 20

    def test_an_expired_code_does_not_count_as_waiting(self, client, world):
        for i in range(20):
            execute("""INSERT INTO org_links (id, parent_tenant_id, label, status, code_hash, code_expires_at,
                                              created_by)
                       VALUES (%s, %s, %s, 'pending', %s, NOW() - INTERVAL '1 day', 'u')""",
                    (f"olnk_{uuid4().hex[:12]}", world["parent"], f"l{i}", uuid4().hex + uuid4().hex))
        assert client.post("/api/v1/org/links", json={"label": "fresh"}, headers=world["p_admin_h"]).status_code == 200


# -- POST /org/links/accept -----------------------------------------------------

class TestAccept:

    def test_the_subsidiary_admin_redeems_the_code_from_its_own_session(self, client, world):
        link = _link(client, world)
        r = client.post("/api/v1/org/links/accept", json={"code": f"  {link['code']} "},
                        headers=world["c_admin_h"])
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["status"] == "active" and d["link_id"] == link["id"]
        assert d["parent_name"] == query_one("SELECT name FROM tenants WHERE id = %s", (world["parent"],))["name"]
        row = query_one("SELECT * FROM org_links WHERE id = %s", (link["id"],))
        assert row["status"] == "active" and row["child_tenant_id"] == world["child"]
        assert row["code_hash"] is None and row["code_expires_at"] is None
        assert row["accepted_by"] == world["c_admin"]["id"] and row["accepted_at"] is not None
        # The holding's feed names nobody of the subsidiary; the subsidiary's names its own admin.
        p_ev, c_ev = _events(world["parent"], "org.link_accepted"), _events(world["child"], "org.link_accepted")
        assert len(p_ev) == 1 and p_ev[0]["user_id"] == "system" and p_ev[0]["context"]["label"] == "Norte"
        assert len(c_ev) == 1 and c_ev[0]["user_id"] == world["c_admin"]["id"]
        assert "label" not in c_ev[0]["context"]

    def test_a_code_works_once(self, client, world):
        link = _link(client, world)
        assert client.post("/api/v1/org/links/accept", json={"code": link["code"]},
                           headers=world["c_admin_h"]).status_code == 200
        other = _tenant("other")
        try:
            h = _headers(client, _user(other))
            r = client.post("/api/v1/org/links/accept", json={"code": link["code"]}, headers=h)
            assert r.status_code == 404 and _error(r) == "org_link_code_invalid"
            assert query_one("SELECT child_tenant_id FROM org_links WHERE id = %s",
                             (link["id"],))["child_tenant_id"] == world["child"]
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other,))

    @pytest.mark.parametrize("code", ["x", "orgl_", "orgl_zz", "orgl_" + "g" * 48, "sk_live_abc",
                                      "orgl_" + "a" * 47, "orgl_" + "a" * 48])
    def test_a_malformed_or_unknown_code_is_the_same_404(self, client, world, code):
        r = client.post("/api/v1/org/links/accept", json={"code": code}, headers=world["c_admin_h"])
        assert r.status_code == 404 and _error(r) == "org_link_code_invalid"

    def test_an_expired_code_is_refused(self, client, world):
        link = _link(client, world)
        execute("UPDATE org_links SET code_expires_at = NOW() - INTERVAL '1 minute' WHERE id = %s", (link["id"],))
        r = client.post("/api/v1/org/links/accept", json={"code": link["code"]}, headers=world["c_admin_h"])
        assert r.status_code == 404 and _error(r) == "org_link_code_invalid"
        assert query_one("SELECT status FROM org_links WHERE id = %s", (link["id"],))["status"] == "pending"

    def test_a_tenant_cannot_redeem_its_own_code(self, client, world):
        link = _link(client, world)
        r = client.post("/api/v1/org/links/accept", json={"code": link["code"]}, headers=world["p_admin_h"])
        assert r.status_code == 409 and _error(r) == "org_link_self"
        assert query_one("SELECT status FROM org_links WHERE id = %s", (link["id"],))["status"] == "pending"

    @pytest.mark.parametrize("who", ["p_analyst_h", "p_viewer_h"])
    def test_only_an_admin_may_redeem(self, client, world, who):
        link = _link(client, world)
        other = _tenant("rdm")
        try:
            u = _user(other, "analyst" if who == "p_analyst_h" else "viewer")
            r = client.post("/api/v1/org/links/accept", json={"code": link["code"]}, headers=_headers(client, u))
            assert r.status_code == 403
            assert query_one("SELECT status FROM org_links WHERE id = %s", (link["id"],))["status"] == "pending"
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other,))

    def test_a_subsidiary_has_one_live_parent(self, client, world):
        _linked(client, world)
        second_parent = _tenant("hold2")
        try:
            h = _headers(client, _user(second_parent))
            code = client.post("/api/v1/org/links", json={"label": "B"}, headers=h).json()["data"]["code"]
            r = client.post("/api/v1/org/links/accept", json={"code": code}, headers=world["c_admin_h"])
            assert r.status_code == 409 and _error(r) == "org_already_linked"
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (second_parent,))

    def test_a_holding_cannot_become_a_subsidiary(self, client, world):
        _linked(client, world)   # parent is now a live holding
        top = _tenant("top")
        try:
            h = _headers(client, _user(top))
            code = client.post("/api/v1/org/links", json={"label": "T"}, headers=h).json()["data"]["code"]
            r = client.post("/api/v1/org/links/accept", json={"code": code}, headers=world["p_admin_h"])
            assert r.status_code == 409 and _error(r) == "org_nesting_not_allowed"
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (top,))


# -- grants -----------------------------------------------------------------------

class TestGrants:

    def test_admin_grants_and_removes_one_person(self, client, world):
        lid = _linked(client, world)
        url = f"/api/v1/org/links/{lid}/members/{world['p_analyst']['id']}"
        r = client.put(url, headers=world["p_admin_h"])
        assert r.status_code == 200 and r.json()["data"] == {
            "link_id": lid, "user_id": world["p_analyst"]["id"], "changed": True}
        assert query_one("SELECT granted_by FROM org_link_grants WHERE link_id = %s AND user_id = %s",
                         (lid, world["p_analyst"]["id"]))["granted_by"] == world["p_admin"]["id"]
        added = _events(world["parent"], "org.grant_added")
        assert len(added) == 1 and added[0]["context"]["member"] == world["p_analyst"]["email"]
        # Granting twice changes nothing and records nothing.
        again = client.put(url, headers=world["p_admin_h"])
        assert again.json()["data"]["changed"] is False
        assert len(_events(world["parent"], "org.grant_added")) == 1
        # The grant list shows the person.
        members = client.get(f"/api/v1/org/links/{lid}/members", headers=world["p_admin_h"]).json()["data"]
        assert [m["user_id"] for m in members] == [world["p_analyst"]["id"]]
        # Removing it.
        d = client.delete(url, headers=world["p_admin_h"])
        assert d.status_code == 200 and d.json()["data"]["changed"] is True
        assert query_one("SELECT COUNT(*) AS n FROM org_link_grants WHERE link_id = %s", (lid,))["n"] == 0
        assert len(_events(world["parent"], "org.grant_removed")) == 1
        assert client.delete(url, headers=world["p_admin_h"]).json()["data"]["changed"] is False
        assert len(_events(world["parent"], "org.grant_removed")) == 1

    @pytest.mark.parametrize("who", ["p_analyst_h", "p_viewer_h"])
    def test_only_an_admin_manages_grants(self, client, world, who):
        lid = _linked(client, world)
        url = f"/api/v1/org/links/{lid}/members/{world['p_analyst']['id']}"
        assert client.put(url, headers=world[who]).status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM org_link_grants WHERE link_id = %s", (lid,))["n"] == 0
        execute("INSERT INTO org_link_grants (link_id, user_id, granted_by) VALUES (%s, %s, 'x')",
                (lid, world["p_analyst"]["id"]))
        assert client.delete(url, headers=world[who]).status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM org_link_grants WHERE link_id = %s", (lid,))["n"] == 1

    def test_the_grantee_must_be_an_active_person_of_the_holding(self, client, world):
        lid = _linked(client, world)
        for uid in (world["c_admin"]["id"], "usr_missing"):   # a subsidiary person, a stranger
            r = client.put(f"/api/v1/org/links/{lid}/members/{uid}", headers=world["p_admin_h"])
            assert r.status_code == 404 and _error(r) == "org_member_not_found"
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (world["p_viewer"]["id"],))
        r = client.put(f"/api/v1/org/links/{lid}/members/{world['p_viewer']['id']}", headers=world["p_admin_h"])
        assert r.status_code == 404
        assert query_one("SELECT COUNT(*) AS n FROM org_link_grants WHERE link_id = %s", (lid,))["n"] == 0

    def test_a_deactivated_person_can_still_lose_their_grant(self, client, world):
        lid = _linked(client, world)
        uid = world["p_analyst"]["id"]
        execute("INSERT INTO org_link_grants (link_id, user_id, granted_by) VALUES (%s, %s, 'x')", (lid, uid))
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (uid,))
        r = client.delete(f"/api/v1/org/links/{lid}/members/{uid}", headers=world["p_admin_h"])
        assert r.status_code == 200 and r.json()["data"]["changed"] is True

    def test_a_pending_link_takes_no_grants(self, client, world):
        link = _link(client, world)
        r = client.put(f"/api/v1/org/links/{link['id']}/members/{world['p_analyst']['id']}",
                       headers=world["p_admin_h"])
        assert r.status_code == 409 and _error(r) == "org_link_not_active"

    def test_the_subsidiary_cannot_manage_the_holdings_grants(self, client, world):
        lid = _linked(client, world)
        url = f"/api/v1/org/links/{lid}/members/{world['p_analyst']['id']}"
        assert client.put(url, headers=world["c_admin_h"]).status_code == 404
        assert client.get(f"/api/v1/org/links/{lid}/members", headers=world["c_admin_h"]).status_code == 404
        assert query_one("SELECT COUNT(*) AS n FROM org_link_grants WHERE link_id = %s", (lid,))["n"] == 0


# -- DELETE /org/links/{id} ---------------------------------------------------------

class TestRevoke:

    def test_the_holding_ends_the_link_and_every_grant_goes(self, client, world):
        lid = _linked(client, world)
        execute("INSERT INTO org_link_grants (link_id, user_id, granted_by) VALUES (%s, %s, 'x')",
                (lid, world["p_analyst"]["id"]))
        r = client.delete(f"/api/v1/org/links/{lid}", headers=world["p_admin_h"])
        assert r.status_code == 200
        assert r.json()["data"] == {"id": lid, "status": "revoked", "changed": True}
        row = query_one("SELECT * FROM org_links WHERE id = %s", (lid,))
        assert row["status"] == "revoked" and row["revoked_side"] == "parent"
        assert row["revoked_by"] == world["p_admin"]["id"] and row["revoked_at"] is not None
        assert query_one("SELECT COUNT(*) AS n FROM org_link_grants WHERE link_id = %s", (lid,))["n"] == 0
        p_ev, c_ev = _events(world["parent"], "org.link_revoked"), _events(world["child"], "org.link_revoked")
        assert p_ev[0]["context"]["reason"] == "org_revoked_by_parent" and p_ev[0]["context"]["label"] == "Norte"
        assert p_ev[0]["context"]["severity"] == "warning"
        assert c_ev[0]["user_id"] == "system" and c_ev[0]["context"]["reason"] == "org_revoked_by_parent"
        assert "label" not in c_ev[0]["context"]

    def test_the_subsidiary_can_end_it_too(self, client, world):
        lid = _linked(client, world)
        r = client.delete(f"/api/v1/org/links/{lid}", headers=world["c_admin_h"])
        assert r.status_code == 200 and r.json()["data"]["changed"] is True
        row = query_one("SELECT status, revoked_side, revoked_by FROM org_links WHERE id = %s", (lid,))
        assert (row["status"], row["revoked_side"], row["revoked_by"]) == (
            "revoked", "child", world["c_admin"]["id"])
        assert _events(world["child"], "org.link_revoked")[0]["context"]["reason"] == "org_revoked_by_child"
        p_ev = _events(world["parent"], "org.link_revoked")
        assert p_ev[0]["user_id"] == "system" and p_ev[0]["context"]["label"] == "Norte"

    def test_revoking_twice_changes_nothing_and_records_nothing(self, client, world):
        lid = _linked(client, world)
        client.delete(f"/api/v1/org/links/{lid}", headers=world["p_admin_h"])
        r = client.delete(f"/api/v1/org/links/{lid}", headers=world["p_admin_h"])
        assert r.status_code == 200 and r.json()["data"]["changed"] is False
        assert len(_events(world["parent"], "org.link_revoked")) == 1

    def test_an_unused_code_can_be_revoked_and_then_cannot_be_redeemed(self, client, world):
        link = _link(client, world)
        assert client.delete(f"/api/v1/org/links/{link['id']}", headers=world["p_admin_h"]).status_code == 200
        row = query_one("SELECT status, code_hash FROM org_links WHERE id = %s", (link["id"],))
        assert row["status"] == "revoked" and row["code_hash"] is None
        r = client.post("/api/v1/org/links/accept", json={"code": link["code"]}, headers=world["c_admin_h"])
        assert r.status_code == 404
        # A pending link has no subsidiary to tell.
        assert _events(world["child"], "org.link_revoked") == []

    @pytest.mark.parametrize("who", ["p_analyst_h", "p_viewer_h"])
    def test_only_an_admin_revokes(self, client, world, who):
        lid = _linked(client, world)
        assert client.delete(f"/api/v1/org/links/{lid}", headers=world[who]).status_code == 403
        assert query_one("SELECT status FROM org_links WHERE id = %s", (lid,))["status"] == "active"

    def test_a_stranger_cannot_see_or_end_the_link(self, client, world):
        lid = _linked(client, world)
        other = _tenant("stranger")
        try:
            h = _headers(client, _user(other))
            r = client.delete(f"/api/v1/org/links/{lid}", headers=h)
            assert r.status_code == 404 and _error(r) == "org_link_not_found"
            assert query_one("SELECT status FROM org_links WHERE id = %s", (lid,))["status"] == "active"
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other,))


# -- GET /org/links ---------------------------------------------------------------

class TestListLinks:

    def test_each_side_sees_only_its_part(self, client, world):
        lid = _linked(client, world)
        execute("INSERT INTO org_link_grants (link_id, user_id, granted_by) VALUES (%s, %s, 'x')",
                (lid, world["p_analyst"]["id"]))
        pending = _link(client, world, label="Sur")
        p = client.get("/api/v1/org/links", headers=world["p_admin_h"]).json()["data"]
        by_id = {x["id"]: x for x in p["as_parent"]}
        assert by_id[lid]["status"] == "active" and by_id[lid]["grants"] == 1
        assert by_id[lid]["subsidiary_name"] == query_one("SELECT name FROM tenants WHERE id = %s",
                                                          (world["child"],))["name"]
        assert by_id[pending["id"]]["status"] == "pending" and by_id[pending["id"]]["code_expires_at"]
        assert by_id[pending["id"]]["expired"] is False and by_id[pending["id"]]["subsidiary_name"] is None
        assert p["as_child"] == []
        c = client.get("/api/v1/org/links", headers=world["c_admin_h"]).json()["data"]
        assert c["as_parent"] == [] and len(c["as_child"]) == 1
        child_view = c["as_child"][0]
        assert child_view["id"] == lid and child_view["parent_name"]
        assert "label" not in child_view and "grants" not in child_view

    def test_a_non_admin_is_refused(self, client, world):
        assert client.get("/api/v1/org/links", headers=world["p_viewer_h"]).status_code == 403

    def test_an_expired_pending_code_says_so_and_hides_the_expiry(self, client, world):
        link = _link(client, world)
        execute("UPDATE org_links SET code_expires_at = NOW() - INTERVAL '1 hour' WHERE id = %s", (link["id"],))
        row = [x for x in client.get("/api/v1/org/links", headers=world["p_admin_h"]).json()["data"]["as_parent"]
               if x["id"] == link["id"]][0]
        assert row["expired"] is True


# -- GET /org/overview and the consolidated views ------------------------------------

def _commitment(tenant_id: str, sku: str, qty: float, prob: float = 1.0, days: int = 5, status: str = "open"):
    execute("""INSERT INTO committed_demand (tenant_id, sku, delivery_date, quantity, probability, status,
                                              created_by, customer)
               VALUES (%s, %s, %s, %s, %s, %s, 'u', 'ACME')""",
            (tenant_id, sku, date.today() + timedelta(days=days), qty, prob, status))


@pytest.fixture
def org(client, world):
    lid = _linked(client, world)
    execute("INSERT INTO org_link_grants (link_id, user_id, granted_by) VALUES (%s, %s, 'x')",
            (lid, world["p_analyst"]["id"]))
    return {**world, "link": lid}


class TestOverview:

    def test_a_granted_person_sees_their_tenants(self, client, org):
        d = client.get("/api/v1/org/overview", headers=org["p_analyst_h"]).json()["data"]
        assert d["entitled"] is True and d["can_manage"] is False and d["reason"] is None
        assert [t["tenant_id"] for t in d["tenants"]] == [org["parent"], org["child"]]
        assert d["tenants"][0]["is_own"] is True and d["tenants"][1]["label"] == "Norte"
        assert d["tenants"][1]["link_id"] == org["link"] and d["unavailable"] == []

    def test_an_ungranted_person_is_not_entitled_but_the_admin_can_manage(self, client, org):
        d = client.get("/api/v1/org/overview", headers=org["p_viewer_h"]).json()["data"]
        assert d["entitled"] is False and d["reason"] == "org_not_entitled" and d["tenants"] == []
        a = client.get("/api/v1/org/overview", headers=org["p_admin_h"]).json()["data"]
        assert a["entitled"] is False and a["can_manage"] is True   # admin is not a grant

    def test_the_subsidiary_never_sees_the_holding(self, client, org):
        d = client.get("/api/v1/org/overview", headers=org["c_admin_h"]).json()["data"]
        assert d["entitled"] is False and d["tenants"] == []

    def test_a_suspended_subsidiary_is_reported_not_read(self, client, org):
        execute("UPDATE tenants SET status = 'suspended' WHERE id = %s", (org["child"],))
        d = client.get("/api/v1/org/overview", headers=org["p_analyst_h"]).json()["data"]
        assert [t["tenant_id"] for t in d["tenants"]] == [org["parent"]]
        assert d["unavailable"] == [{"link_id": org["link"], "label": "Norte", "reason": "tenant_inactive"}]

    def test_a_deactivated_person_loses_the_view_at_once(self, client, org):
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (org["p_analyst"]["id"],))
        r = client.get("/api/v1/org/consolidated/committed-demand", headers=org["p_analyst_h"])
        assert r.status_code in (401, 403)

    def test_a_person_limited_to_warehouses_gets_no_company_totals(self, client, org):
        execute("UPDATE users SET warehouse_scope = '[]'::jsonb WHERE id = %s", (org["p_analyst"]["id"],))
        d = client.get("/api/v1/org/overview", headers=org["p_analyst_h"]).json()["data"]
        assert d["entitled"] is False and d["reason"] == "warehouse_scope_company_totals"
        # Every consolidated read goes through organizations.scope.resolve, which
        # refuses a scoped person (why these routes are allowed in
        # test_warehouse_scope_coverage); committed demand is the one listed there.
        for path in ("budgets", "committed-demand"):
            r = client.get(f"/api/v1/org/consolidated/{path}", headers=org["p_analyst_h"])
            assert r.status_code == 403 and _error(r) == "warehouse_scope_company_totals", path

    def test_the_unauthenticated_get_nothing(self, client):
        for path in ("overview", "links", "consolidated/committed-demand"):
            assert client.get(f"/api/v1/org/{path}").status_code in (401, 403)


class TestConsolidated:

    def test_committed_demand_covers_each_tenant_and_rolls_up(self, client, org):
        _commitment(org["parent"], "A", 10, 0.5)
        _commitment(org["parent"], "B", 4, 1.0, status="cancelled")      # not open: left out
        _commitment(org["child"], "A", 20, 1.0)
        _commitment(org["child"], "C", 3, 1.0, days=-2)                   # overdue
        d = client.get("/api/v1/org/consolidated/committed-demand", headers=org["p_analyst_h"]).json()["data"]
        by = {t["tenant_id"]: t for t in d["tenants"]}
        assert by[org["parent"]]["commitments"] == 1 and by[org["parent"]]["quantity"] == 10.0
        assert by[org["parent"]]["weighted_quantity"] == 5.0
        assert by[org["child"]]["commitments"] == 2 and by[org["child"]]["overdue"] == 1
        assert by[org["child"]]["name"] == "Norte"          # the holding's own label
        assert d["totals"]["commitments"] == 3 and d["totals"]["quantity"] == 33.0
        assert d["totals"]["weighted_quantity"] == 28.0 and d["totals"]["overdue"] == 1
        assert sum(m["commitments"] for m in d["months"]) == 3

    def test_narrowing_selects_from_the_entitled_list_only(self, client, org):
        _commitment(org["child"], "A", 20)
        _commitment(org["parent"], "A", 1)
        url = "/api/v1/org/consolidated/committed-demand"
        d = client.get(url, params={"tenant_ids": org["child"]}, headers=org["p_analyst_h"]).json()["data"]
        assert [t["tenant_id"] for t in d["tenants"]] == [org["child"]]
        assert d["totals"]["quantity"] == 20.0
        # A tenant that is not entitled looks the same whether or not it exists.
        stranger = _tenant("stranger")
        try:
            for bad in (stranger, "nope", f"{org['child']},{stranger}"):
                r = client.get(url, params={"tenant_ids": bad}, headers=org["p_analyst_h"])
                assert r.status_code == 404 and _error(r) == "org_tenant_not_found"
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (stranger,))

    def test_a_stranger_tenant_never_leaks_into_the_totals(self, client, org):
        stranger = _tenant("stranger")
        try:
            _commitment(stranger, "A", 999)
            d = client.get("/api/v1/org/consolidated/committed-demand", headers=org["p_analyst_h"]).json()["data"]
            assert d["totals"]["quantity"] == 0.0
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (stranger,))

    def test_ungranted_and_subsidiary_callers_are_refused(self, client, org):
        for who in ("p_viewer_h", "p_admin_h", "c_admin_h"):
            for view in ("committed-demand", "stock-signals", "purchase-orders", "budgets"):
                r = client.get(f"/api/v1/org/consolidated/{view}", headers=org[who])
                assert r.status_code == 403 and _error(r) == "org_not_entitled", (who, view)

    def test_stock_signals_counts_only_a_fresh_consistent_snapshot(self, client, org):
        # Parent: fresh, one row. Child: no snapshot at all.
        from backend.inventory import service as inv_svc, status_snapshot
        # Fresh by the ONE rule (`status_snapshot.is_fresh`): this code's hash, the tenant's day.
        execute("""INSERT INTO inventory_status_snapshot_meta
                       (tenant_id, session_id, period, service_level, generation, inputs_version, code_hash,
                        computed_on, computed_at, n_rows)
                   VALUES (%s, 's1', 'weekly', 0.95, 1, 0, %s, %s, NOW(), 2)""",
                (org["parent"], status_snapshot.code_hash(), inv_svc.tenant_today(org["parent"])))
        for sku, signal, value in (("A", "PEDIR_YA", 100.0), ("B", "OK", None)):
            execute("""INSERT INTO inventory_status_snapshot
                           (tenant_id, session_id, period, service_level, generation, sku, urgency_pos, signal,
                            supplier_lc, search_text, has_stock, has_forecast, inventory_value, sort_keys, item,
                            computed_at)
                       VALUES (%s, 's1', 'weekly', 0.95, 1, %s, 1, %s, '', '', TRUE, TRUE, %s, '{}', '{}', NOW())""",
                    (org["parent"], sku, signal, value))
        d = client.get("/api/v1/org/consolidated/stock-signals", headers=org["p_analyst_h"]).json()["data"]
        by = {t["tenant_id"]: t for t in d["tenants"]}
        assert by[org["parent"]]["state"] == "counted" and by[org["parent"]]["skus"] == 2
        assert by[org["parent"]]["signals"]["PEDIR_YA"] == 1 and by[org["parent"]]["skus_without_value"] == 1
        assert by[org["child"]]["state"] == "missing" and by[org["child"]]["counted"] is False
        assert d["totals"]["skus"] == 2 and d["totals"]["tenants_counted"] == 1
        assert d["excluded"] == [{"tenant_id": org["child"], "name": "Norte", "reason": "missing"}]
        assert d["totals"]["inventory_value"][0]["amount"] == 100.0
        # A snapshot whose rows do not add up to its meta is not trusted; a stale one is listed, not folded in.
        execute("UPDATE inventory_status_snapshot_meta SET n_rows = 3 WHERE tenant_id = %s", (org["parent"],))
        d = client.get("/api/v1/org/consolidated/stock-signals", headers=org["p_analyst_h"]).json()["data"]
        assert {e["reason"] for e in d["excluded"]} == {"inconsistent", "missing"}
        execute("UPDATE inventory_status_snapshot_meta SET n_rows = 2, computed_on = computed_on - 1 "
                "WHERE tenant_id = %s", (org["parent"],))
        d = client.get("/api/v1/org/consolidated/stock-signals", headers=org["p_analyst_h"]).json()["data"]
        assert {e["tenant_id"]: e["reason"] for e in d["excluded"]}[org["parent"]] == "stale"
        assert d["totals"]["skus"] == 0

    def test_stock_signals_freshness_is_the_tenants_day_not_the_databases(self, client, org, monkeypatch):
        """A UTC-6 tenant at 19:00 local: UTC is already tomorrow, the tenant's day is not.
        Its fresh snapshot (computed on the tenant's day, this instant) is counted."""
        from datetime import datetime, time, timezone
        from zoneinfo import ZoneInfo
        from backend.inventory import service as inv_svc, status_snapshot
        from backend.planning import clock
        tenant_day = date.today() + timedelta(days=3)
        instant = datetime.combine(tenant_day + timedelta(days=1), time(1, 0), tzinfo=timezone.utc)
        monkeypatch.setattr(clock, "now", lambda: instant)
        monkeypatch.setattr(inv_svc, "_tenant_zone", lambda _t: ZoneInfo("America/Costa_Rica"))
        assert inv_svc.tenant_today(org["parent"]) == tenant_day
        execute("""INSERT INTO inventory_status_snapshot_meta
                       (tenant_id, session_id, period, service_level, generation, inputs_version, code_hash,
                        computed_on, computed_at, n_rows)
                   VALUES (%s, 's1', 'weekly', 0.95, 1, 0, %s, %s, %s, 1)""",
                (org["parent"], status_snapshot.code_hash(), tenant_day, instant))
        execute("""INSERT INTO inventory_status_snapshot
                       (tenant_id, session_id, period, service_level, generation, sku, urgency_pos, signal,
                        supplier_lc, search_text, has_stock, has_forecast, inventory_value, sort_keys, item,
                        computed_at)
                   VALUES (%s, 's1', 'weekly', 0.95, 1, 'A', 1, 'OK', '', '', TRUE, TRUE, 10, '{}', '{}', %s)""",
                (org["parent"], instant))
        d = client.get("/api/v1/org/consolidated/stock-signals", headers=org["p_analyst_h"]).json()["data"]
        assert {t["tenant_id"]: t["state"] for t in d["tenants"]}[org["parent"]] == "counted"
        assert d["totals"]["tenants_counted"] == 1

    def test_purchase_orders_window_and_validation(self, client, org):
        for tid, qty, cancelled in ((org["parent"], 100.0, False), (org["parent"], 50.0, True),
                                    (org["child"], 30.0, False)):
            execute("""INSERT INTO inventory_po_log (id, tenant_id, session_id, generated_at, total_value, cancelled_at)
                       VALUES (%s, %s, 's1', NOW(), %s, CASE WHEN %s THEN NOW() END)""",
                    (f"po_{uuid4().hex[:10]}", tid, qty, cancelled))
        execute("""INSERT INTO inventory_po_log (id, tenant_id, session_id, generated_at, total_value)
                   VALUES (%s, %s, 's1', NOW() - INTERVAL '200 days', 7)""", (f"po_{uuid4().hex[:10]}", org["parent"]))
        url = "/api/v1/org/consolidated/purchase-orders"
        d = client.get(url, headers=org["p_analyst_h"]).json()["data"]
        assert d["window_days"] == 90
        p = {t["tenant_id"]: t for t in d["tenants"]}[org["parent"]]
        assert (p["orders"], p["cancelled"], p["active"]) == (2, 1, 1)
        assert p["value"] == [{"currency": "CRC", "amount": 100.0}]
        assert d["totals"]["orders"] == 3 and d["totals"]["value"] == [{"currency": "CRC", "amount": 130.0}]
        wide = client.get(url, params={"days": 365}, headers=org["p_analyst_h"]).json()["data"]
        assert wide["totals"]["orders"] == 4
        for bad in (0, 731, "x"):
            assert client.get(url, params={"days": bad}, headers=org["p_analyst_h"]).status_code == 422

    def test_budgets_are_listed_per_currency_and_never_added_across_them(self, client, org):
        today = date.today()
        for tid, amount, currency in ((org["parent"], 1000.0, "CRC"), (org["child"], 500.0, "USD")):
            execute("""INSERT INTO purchase_budgets (id, tenant_id, root_id, revision, period_type, period_start,
                                                      period_end, amount, currency, scope_type, created_by)
                       VALUES (%s, %s, %s, 1, 'month', %s, %s, %s, %s, 'company', 'u')""",
                    (f"pb_{uuid4().hex[:10]}", tid, f"root_{uuid4().hex[:6]}", today - timedelta(days=1),
                     today + timedelta(days=10), amount, currency))
        d = client.get("/api/v1/org/consolidated/budgets", headers=org["p_analyst_h"]).json()["data"]
        by = {t["tenant_id"]: t for t in d["tenants"]}
        assert by[org["parent"]]["budgets"][0]["currency_mismatch"] is False
        assert by[org["child"]]["budgets"][0]["currency_mismatch"] is True    # tenant counts CRC, budget is USD
        assert d["totals"]["budgets_not_totalled"] == 1
        assert d["totals"]["by_currency"] == [
            {"currency": "CRC", "amount": 1000.0, "spent": 0.0, "committed": 0.0, "remaining": 1000.0}]


# -- an API key never gets in -----------------------------------------------------------

def test_the_whole_group_is_internal_to_a_signed_in_person(client, org):
    from backend.api.public_surface import INTERNAL_TAGS
    assert "organization" in INTERNAL_TAGS
    routes = [r for r in client.app.routes if getattr(r, "path", "").startswith("/api/v1/org/")]
    assert len(routes) == 12
    assert all("organization" in (getattr(r, "tags", None) or []) for r in routes)
