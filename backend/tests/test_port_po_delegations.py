"""Purchase-order approval delegation routes (ported from Rust).

`GET/POST /inventory/po-approval/delegations` and
`POST /inventory/po-approval/delegations/{id}/revoke`. Every refusal is asserted
with its code AND with the table unchanged; every success is read back from
`po_approval_delegations` and the activity log. The decision path that honours
these rows is covered by `test_po_approval_delegation.py`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import create_access_token
from backend.db.connection import execute, query, query_one
from backend.users import service as user_svc

BASE = "/api/v1/inventory/po-approval/delegations"


def _person(tid, role, *, approver=False, name=None, status="active"):
    email = f"{role}-{uuid4().hex[:8]}@example.com"
    user = user_svc.create_user(tenant_id=tid, email=email, password="TestPass123!",
                                role=role, full_name=name or f"{role.title()} {uuid4().hex[:4]}")
    user_svc.mark_verified(tid, user["id"])
    if approver:
        execute("UPDATE users SET can_approve_po = TRUE WHERE id = %s", (user["id"],))
    if status != "active":
        execute("UPDATE users SET status = %s WHERE id = %s", (status, user["id"]))
    token = create_access_token(user["id"], tid, role, email_verified=True)
    return user, {"Authorization": f"Bearer {token}"}


def _today():
    # The service reads the UTC date; so does the test.
    return datetime.now(timezone.utc).date()


def _day(offset):
    return (_today() + timedelta(days=offset)).isoformat()


def _rows(tid):
    return query("SELECT * FROM po_approval_delegations WHERE tenant_id = %s ORDER BY created_at", (tid,))


def _events(tid, action):
    return query("SELECT * FROM activity_logs WHERE tenant_id = %s AND action = %s", (tid, action))


def _body(delegate, start=0, end=7, **extra):
    return {"delegate_id": delegate["id"], "starts_on": _day(start), "ends_on": _day(end), **extra}


@pytest.fixture
def world(client, test_tenant):
    tid = test_tenant["id"]
    w = type("W", (), {})()
    w.client, w.tid = client, tid
    w.approver, w.approver_h = _person(tid, "analyst", approver=True, name="Ana Approver")
    w.delegate, w.delegate_h = _person(tid, "analyst", name="Dani Delegate")
    w.admin, w.admin_h = _person(tid, "admin", name="Ada Admin")
    w.viewer, w.viewer_h = _person(tid, "viewer", name="Vera Viewer")
    return w


def _create(w, headers=None, **kw):
    return w.client.post(BASE, headers=headers or w.approver_h, json=_body(w.delegate, **kw))


def _error(resp, status, code):
    assert resp.status_code == status, resp.text
    assert resp.json()["error_code"] == code, resp.text
    return resp.json()


class TestCreate:
    def test_an_approver_names_a_substitute_and_it_is_stored_and_recorded(self, world):
        r = _create(world, note="  away on holiday  ")
        assert r.status_code == 201, r.text
        data = r.json()["data"]
        assert data["status"] == "active"
        assert data["delegator_id"] == world.approver["id"] and data["delegate_id"] == world.delegate["id"]
        assert data["delegator_name"] == "Ana Approver" and data["delegate_name"] == "Dani Delegate"
        assert data["note"] == "away on holiday"
        assert data["starts_on"] == _day(0) and data["ends_on"] == _day(7)
        assert data["revoked_at"] is None and "changed" not in data
        [row] = _rows(world.tid)
        assert row["id"] == data["id"] and row["created_by"] == world.approver["id"]
        assert row["note"] == "away on holiday" and row["revoked_at"] is None
        [ev] = _events(world.tid, "approval_delegation.created")
        assert ev["user_id"] == world.approver["id"] and ev["resource"] == data["id"]
        assert ev["context"]["delegate"] == "Dani Delegate" and ev["context"]["ends_on"] == _day(7)

    def test_an_empty_note_is_stored_as_null_and_a_future_window_is_scheduled(self, world):
        data = _create(world, start=3, end=6, note="   ").json()["data"]
        assert data["note"] is None and data["status"] == "scheduled"
        assert _rows(world.tid)[0]["note"] is None

    def test_an_admin_who_is_an_approver_may_delegate_too(self, world):
        execute("UPDATE users SET can_approve_po = TRUE WHERE id = %s", (world.admin["id"],))
        assert _create(world, headers=world.admin_h).status_code == 201

    def test_a_viewer_is_refused_and_nothing_is_written(self, world):
        _error(_create(world, headers=world.viewer_h), 403, "role_not_permitted")
        assert _rows(world.tid) == []

    def test_somebody_who_is_not_an_approver_has_nothing_to_hand_over(self, world):
        r = world.client.post(BASE, headers=world.delegate_h, json=_body(world.admin))
        _error(r, 403, "po_delegation_not_approver")
        assert _rows(world.tid) == []

    def test_an_approver_who_lost_the_flag_cannot_delegate(self, world):
        execute("UPDATE users SET can_approve_po = FALSE WHERE id = %s", (world.approver["id"],))
        _error(_create(world), 403, "po_delegation_not_approver")
        assert _rows(world.tid) == []

    def test_never_to_yourself(self, world):
        r = world.client.post(BASE, headers=world.approver_h, json=_body(world.approver))
        _error(r, 422, "po_delegation_self")
        assert _rows(world.tid) == []

    @pytest.mark.parametrize("start,end,code,extra", [
        (5, 2, "po_delegation_dates_invalid", {"field": "ends_on"}),
        (-10, -1, "po_delegation_dates_invalid", {"field": "ends_on"}),
        (0, 366, "po_delegation_dates_invalid", {"field": "ends_on", "max_days": 366}),
    ])
    def test_the_window_rules(self, world, start, end, code, extra):
        err = _error(_create(world, start=start, end=end), 422, code)
        assert err["error_params"] == extra
        assert _rows(world.tid) == []

    def test_a_window_may_be_exactly_366_days_and_may_already_be_running(self, world):
        assert _create(world, start=0, end=365).status_code == 201
        other, _ = _person(world.tid, "analyst")
        r = world.client.post(BASE, headers=world.approver_h,
                              json={"delegate_id": other["id"], "starts_on": _day(-3), "ends_on": _day(0)})
        assert r.status_code == 201 and r.json()["data"]["status"] == "active"

    def test_dates_must_be_iso(self, world):
        r = world.client.post(BASE, headers=world.approver_h,
                              json={"delegate_id": world.delegate["id"], "starts_on": "06/10/2026",
                                    "ends_on": _day(3)})
        err = _error(r, 422, "date_invalid_iso")
        assert err["error_params"] == {"field": "starts_on"}
        assert _rows(world.tid) == []

    def test_a_timestamp_is_cut_to_its_date(self, world):
        r = world.client.post(BASE, headers=world.approver_h,
                              json={"delegate_id": world.delegate["id"], "starts_on": _day(0) + "T10:00:00Z",
                                    "ends_on": _day(2)})
        assert r.status_code == 201 and r.json()["data"]["starts_on"] == _day(0)

    def test_only_an_active_admin_or_analyst_can_stand_in(self, world):
        r = world.client.post(BASE, headers=world.approver_h, json=_body(world.viewer))
        _error(r, 409, "po_delegation_delegate_role")
        gone, _ = _person(world.tid, "analyst", status="inactive")
        r = world.client.post(BASE, headers=world.approver_h, json=_body(gone))
        _error(r, 409, "po_delegation_delegate_inactive")
        assert _rows(world.tid) == []

    def test_a_person_of_another_tenant_does_not_exist(self, world, make_tenant_user_headers):
        _, other_tid = make_tenant_user_headers(role="analyst", return_tenant_id=True)
        foreign = query_one("SELECT id FROM users WHERE tenant_id = %s", (other_tid,))
        r = world.client.post(BASE, headers=world.approver_h, json=_body(foreign))
        _error(r, 404, "user_not_found")
        assert _rows(world.tid) == []

    def test_an_overlapping_delegation_to_the_same_person_is_refused(self, world):
        assert _create(world, start=0, end=5).status_code == 201
        _error(_create(world, start=5, end=9), 409, "po_delegation_overlap")
        assert len(_rows(world.tid)) == 1
        # Touching but not overlapping is fine, and so is another person.
        assert _create(world, start=6, end=9).status_code == 201

    def test_a_revoked_delegation_no_longer_blocks_a_new_one(self, world):
        did = _create(world).json()["data"]["id"]
        world.client.post(f"{BASE}/{did}/revoke", headers=world.approver_h)
        assert _create(world).status_code == 201

    def test_the_body_is_validated(self, world):
        r = world.client.post(BASE, headers=world.approver_h, json={})
        assert r.status_code == 422
        assert [d["loc"][-1] for d in r.json()["detail"]] == ["delegate_id", "starts_on", "ends_on"]
        r = world.client.post(BASE, headers=world.approver_h, json=_body(world.delegate, note="x" * 501))
        assert r.status_code == 422 and r.json()["detail"][0]["type"] == "string_too_long"
        assert _rows(world.tid) == []


class TestList:
    def test_a_person_sees_what_they_gave_and_received_and_nothing_else(self, world):
        mine = _create(world).json()["data"]
        third, third_h = _person(world.tid, "analyst", approver=True)
        elsewhere, _ = _person(world.tid, "analyst")
        world.client.post(BASE, headers=third_h, json=_body(elsewhere))
        for headers in (world.approver_h, world.delegate_h):
            data = world.client.get(BASE, headers=headers).json()["data"]
            assert [i["id"] for i in data["items"]] == [mine["id"]]
        outsider = world.client.get(BASE, headers=world.admin_h).json()["data"]
        assert outsider["items"] == []

    def test_only_a_current_approver_is_shown_who_could_stand_in(self, world):
        data = world.client.get(BASE, headers=world.approver_h).json()["data"]
        ids = {c["id"] for c in data["candidates"]}
        assert ids == {world.delegate["id"], world.admin["id"]}
        assert world.approver["id"] not in ids and world.viewer["id"] not in ids
        assert all(set(c) == {"id", "name", "role"} for c in data["candidates"])
        assert world.client.get(BASE, headers=world.delegate_h).json()["data"]["candidates"] == []

    def test_newest_first_and_status_is_read_from_the_dates(self, world):
        c1 = _create(world, start=-9, end=0)  # its last day is today
        assert c1.status_code == 201
        other, _ = _person(world.tid, "analyst")
        execute("""INSERT INTO po_approval_delegations
                       (tenant_id, delegator_id, delegate_id, starts_on, ends_on, created_by, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s, NOW() - INTERVAL '1 hour')""",
                (world.tid, world.approver["id"], other["id"], _today() - timedelta(days=20),
                 _today() - timedelta(days=10), world.approver["id"]))
        items = world.client.get(BASE, headers=world.approver_h).json()["data"]["items"]
        assert [i["status"] for i in items] == ["active", "expired"]

    def test_everything_is_the_admin_view_and_other_roles_are_refused(self, world):
        _create(world)
        third, third_h = _person(world.tid, "analyst", approver=True)
        world.client.post(BASE, headers=third_h, json=_body(world.delegate))
        data = world.client.get(BASE + "?all=true", headers=world.admin_h).json()["data"]
        assert len(data["items"]) == 2
        r = world.client.get(BASE + "?all=true", headers=world.approver_h)
        _error(r, 403, "role_not_permitted")
        assert world.client.get(BASE + "?all=true", headers=world.viewer_h).status_code == 403
        assert world.client.get(BASE + "?all=maybe", headers=world.admin_h).status_code == 422

    def test_a_viewer_may_read_their_own_empty_list(self, world):
        data = world.client.get(BASE, headers=world.viewer_h).json()["data"]
        assert data == {"items": [], "candidates": []}

    def test_another_tenant_never_sees_the_rows(self, world, make_tenant_user_headers):
        _create(world)
        other_h = make_tenant_user_headers(role="admin")
        assert world.client.get(BASE + "?all=true", headers=other_h).json()["data"]["items"] == []

    def test_unauthenticated_is_refused(self, world):
        assert world.client.get(BASE).status_code in (401, 403)


class TestRevoke:
    def test_the_giver_ends_it_and_it_is_stamped_and_recorded_once(self, world):
        did = _create(world).json()["data"]["id"]
        r = world.client.post(f"{BASE}/{did}/revoke", headers=world.approver_h)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["changed"] is True and data["status"] == "revoked"
        assert data["revoked_by"] == world.approver["id"] and data["revoked_at"] is not None
        row = query_one("SELECT revoked_at, revoked_by FROM po_approval_delegations WHERE id = %s", (did,))
        assert row["revoked_at"] is not None and row["revoked_by"] == world.approver["id"]
        stamped = row["revoked_at"]
        [ev] = _events(world.tid, "approval_delegation.revoked")
        assert ev["resource"] == did and ev["context"]["delegate"] == "Dani Delegate"
        # Repeating changes nothing: same stamp, no second event.
        again = world.client.post(f"{BASE}/{did}/revoke", headers=world.approver_h).json()["data"]
        assert again["changed"] is False and again["status"] == "revoked"
        assert query_one("SELECT revoked_at FROM po_approval_delegations WHERE id = %s", (did,))["revoked_at"] == stamped
        assert len(_events(world.tid, "approval_delegation.revoked")) == 1

    def test_an_admin_may_end_somebody_elses(self, world):
        did = _create(world).json()["data"]["id"]
        r = world.client.post(f"{BASE}/{did}/revoke", headers=world.admin_h)
        assert r.status_code == 200 and r.json()["data"]["revoked_by"] == world.admin["id"]

    def test_for_anybody_else_it_does_not_exist_and_stays_in_force(self, world):
        did = _create(world).json()["data"]["id"]
        _error(world.client.post(f"{BASE}/{did}/revoke", headers=world.delegate_h), 404, "po_delegation_not_found")
        assert query_one("SELECT revoked_at FROM po_approval_delegations WHERE id = %s", (did,))["revoked_at"] is None
        assert _events(world.tid, "approval_delegation.revoked") == []

    def test_a_viewer_is_refused_and_it_stays_in_force(self, world):
        did = _create(world).json()["data"]["id"]
        _error(world.client.post(f"{BASE}/{did}/revoke", headers=world.viewer_h), 403, "role_not_permitted")
        assert query_one("SELECT revoked_at FROM po_approval_delegations WHERE id = %s", (did,))["revoked_at"] is None

    def test_unknown_and_other_tenants_answer_not_found(self, world, make_tenant_user_headers):
        did = _create(world).json()["data"]["id"]
        _error(world.client.post(f"{BASE}/{uuid4()}/revoke", headers=world.approver_h), 404, "po_delegation_not_found")
        other_admin = make_tenant_user_headers(role="admin")
        _error(world.client.post(f"{BASE}/{did}/revoke", headers=other_admin), 404, "po_delegation_not_found")
        assert query_one("SELECT revoked_at FROM po_approval_delegations WHERE id = %s", (did,))["revoked_at"] is None
