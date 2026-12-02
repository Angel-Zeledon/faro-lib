"""Session and password policy admin routes (`/api/v1/session-policy`), ported from Rust.

`test_session_policy.py` drives what Python ENFORCES from rows it inserts; this
file drives the routes that WRITE them, and closes the loop: a row the Rust
routes stored (and the row these routes store) is what enforcement reads.
"""

from uuid import uuid4

import pytest

from backend.auth.session_policy import BOUNDS, DEFAULT_LOCKOUT_MINUTES
from backend.db.connection import execute, query, query_one

URL = "/api/v1/session-policy"
INTS = ("max_session_hours", "idle_timeout_minutes", "min_password_length", "password_max_age_days",
        "max_concurrent_sessions", "lockout_threshold", "lockout_minutes")
FLAGS = ("require_mixed_case", "require_symbol")


def _row(tid):
    return query_one("SELECT * FROM tenant_session_policies WHERE tenant_id = %s", (tid,))


def _events(tid, action="account.session_policy_changed"):
    return query("SELECT user_id, resource, context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                 "ORDER BY created_at", (tid, action))


def _put(client, headers, body):
    return client.put(URL, headers=headers, json=body)


FULL = {"max_session_hours": 8, "idle_timeout_minutes": 30, "min_password_length": 12,
        "require_mixed_case": True, "require_symbol": True, "password_max_age_days": 90,
        "max_concurrent_sessions": 2, "lockout_threshold": 5, "lockout_minutes": 30}


# ── GET ──────────────────────────────────────────────────────────────────────

class TestGet:
    def test_no_policy_is_the_default_view(self, client, auth_headers):
        r = client.get(URL, headers=auth_headers)
        assert r.status_code == 200
        d = r.json()["data"]
        assert d["is_default"] is True and d["updated_at"] is None and d["updated_by"] is None
        assert d["policy"] == {**{f: None for f in INTS}, **{f: False for f in FLAGS}}
        assert d["locked_users"] == []
        assert d["defaults"] == {"access_token_minutes": 15, "refresh_token_days": 7,
                                 "max_sessions_per_person": 5, "min_password_length": 8,
                                 "lockout_minutes": DEFAULT_LOCKOUT_MINUTES}
        assert set(d["bounds"]) == set(BOUNDS)
        assert d["bounds"]["max_session_hours"] == {"min": 1, "max": 168}

    def test_admin_only(self, client, analyst_headers, viewer_headers):
        for h in (analyst_headers, viewer_headers):
            assert client.get(URL, headers=h).status_code == 403

    def test_a_requires_auth(self, client):
        assert client.get(URL).status_code in (401, 403)

    def test_a_row_with_nothing_set_is_still_default(self, client, auth_headers, registered_user):
        execute("INSERT INTO tenant_session_policies (tenant_id) VALUES (%s)", (registered_user["tenant"]["id"],))
        d = client.get(URL, headers=auth_headers).json()["data"]
        assert d["is_default"] is True and d["updated_at"] is not None

    def test_locked_users_are_listed_only_while_a_threshold_exists(
            self, client, auth_headers, registered_user, viewer_user):
        tid = registered_user["tenant"]["id"]
        _put(client, auth_headers, {"lockout_threshold": 3})
        execute("UPDATE users SET locked_until = NOW() + INTERVAL '10 minutes', failed_login_count = 3 "
                "WHERE id = %s", (viewer_user["user"]["id"],))
        locked = client.get(URL, headers=auth_headers).json()["data"]["locked_users"]
        assert len(locked) == 1
        assert locked[0]["user_id"] == viewer_user["user"]["id"] and locked[0]["failed_attempts"] == 3
        assert locked[0]["email"] == viewer_user["email"] and locked[0]["locked_until"].endswith("+00:00")
        execute("UPDATE tenant_session_policies SET lockout_threshold = NULL, lockout_minutes = NULL "
                "WHERE tenant_id = %s", (tid,))
        assert client.get(URL, headers=auth_headers).json()["data"]["locked_users"] == []


# ── PUT ──────────────────────────────────────────────────────────────────────

class TestPut:
    def test_a_full_policy_is_stored_and_echoed(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        r = _put(client, auth_headers, FULL)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["policy"] == FULL and d["is_default"] is False
        assert d["updated_by"] == registered_user["user"]["id"] and d["updated_at"]
        row = _row(tid)
        for k, v in FULL.items():
            assert row[k] == v, k
        assert row["password_max_age_since"] is not None and row["updated_by"] == registered_user["user"]["id"]
        ev = _events(tid)
        assert len(ev) == 1 and ev[0]["resource"] == "session-policy"
        assert ev[0]["context"]["settings"] == [*INTS, *FLAGS] and ev[0]["context"]["reason"] == "changed_by_an_account_admin"
        # names of what moved, never a value
        assert set(ev[0]["context"]) == {"settings", "severity", "kind", "reason"}

    def test_put_replaces_not_merges(self, client, auth_headers, registered_user):
        _put(client, auth_headers, FULL)
        r = _put(client, auth_headers, {"max_session_hours": 4})
        assert r.json()["data"]["policy"] == {**{f: None for f in INTS}, **{f: False for f in FLAGS},
                                              "max_session_hours": 4}
        row = _row(registered_user["tenant"]["id"])
        assert row["idle_timeout_minutes"] is None and row["require_symbol"] is False
        assert row["password_max_age_since"] is None

    def test_events_name_what_moved_in_declaration_order_and_nothing_else(
            self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _put(client, auth_headers, {"max_session_hours": 8, "require_symbol": True})
        _put(client, auth_headers, {"max_session_hours": 12, "idle_timeout_minutes": 30})
        ev = _events(tid)
        assert [e["context"]["settings"] for e in ev] == [
            ["max_session_hours", "require_symbol"],
            ["max_session_hours", "idle_timeout_minutes", "require_symbol"],
        ]
        _put(client, auth_headers, {"max_session_hours": 12, "idle_timeout_minutes": 30})
        assert len(_events(tid)) == 2, "an unchanged policy records no event"

    def test_nulls_and_absent_are_unset(self, client, auth_headers):
        d = _put(client, auth_headers, {"max_session_hours": None, "require_symbol": None}).json()["data"]
        assert d["is_default"] is True

    def test_empty_body_is_the_unrestricted_policy(self, client, auth_headers, registered_user):
        r = _put(client, auth_headers, {})
        assert r.status_code == 200 and r.json()["data"]["is_default"] is True
        assert _row(registered_user["tenant"]["id"]) is not None

    @pytest.mark.parametrize("field", [f for f in INTS if f != "lockout_minutes"])
    def test_bounds_are_inclusive_and_enforced(self, client, auth_headers, registered_user, field):
        low, high = BOUNDS[field]
        for ok_value in (low, high):
            assert _put(client, auth_headers, {field: ok_value}).json()["data"]["policy"][field] == ok_value
        before = _row(registered_user["tenant"]["id"])["updated_at"]
        for bad in (low - 1, high + 1, 0, -5):
            if low <= bad <= high:
                continue
            r = _put(client, auth_headers, {field: bad})
            assert r.status_code == 422 and r.json()["error_code"] == "session_policy_out_of_range", (field, bad)
            assert r.json()["error_params"] == {"field": field, "min": low, "max": high, "value": bad}
        assert _row(registered_user["tenant"]["id"])["updated_at"] == before

    def test_lockout_minutes_bounds_with_a_threshold(self, client, auth_headers):
        low, high = BOUNDS["lockout_minutes"]
        assert _put(client, auth_headers, {"lockout_threshold": 3, "lockout_minutes": high}).status_code == 200
        r = _put(client, auth_headers, {"lockout_threshold": 3, "lockout_minutes": high + 1})
        assert r.status_code == 422 and r.json()["error_code"] == "session_policy_out_of_range"

    def test_huge_and_non_integer_numbers_are_refused(self, client, auth_headers):
        r = _put(client, auth_headers, {"max_session_hours": 4294967304})
        assert r.json()["error_code"] == "session_policy_out_of_range"
        for bad in (8.5, 8.0, "8", True, [8]):
            r = _put(client, auth_headers, {"max_session_hours": bad})
            assert r.status_code == 422 and r.json()["error_code"] == "session_policy_not_an_integer", bad
            assert r.json()["error_params"]["field"] == "max_session_hours"

    def test_booleans_must_be_booleans(self, client, auth_headers):
        for body in ({"require_symbol": "yes"}, {"require_mixed_case": 1}):
            r = _put(client, auth_headers, body)
            assert r.status_code == 422 and r.json()["error_code"] == "session_policy_not_a_boolean"

    def test_an_unknown_setting_is_refused_and_nothing_is_stored(self, client, auth_headers, registered_user):
        r = _put(client, auth_headers, {"max_session_hour": 8})
        assert r.status_code == 422 and r.json()["error_code"] == "session_policy_unknown_field"
        assert r.json()["error_params"] == {"field": "max_session_hour"}
        assert _row(registered_user["tenant"]["id"]) is None

    def test_a_lockout_period_needs_a_threshold_and_a_threshold_gets_the_default_period(
            self, client, auth_headers, registered_user):
        r = _put(client, auth_headers, {"lockout_minutes": 10})
        assert r.status_code == 422 and r.json()["error_code"] == "session_policy_lockout_needs_threshold"
        assert _put(client, auth_headers, {"lockout_threshold": 5}).json()["data"]["policy"]["lockout_minutes"] == \
            DEFAULT_LOCKOUT_MINUTES
        assert _row(registered_user["tenant"]["id"])["lockout_minutes"] == DEFAULT_LOCKOUT_MINUTES

    def test_the_password_age_clock_restarts_only_when_the_limit_changes(
            self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _put(client, auth_headers, {"password_max_age_days": 90})
        execute("UPDATE tenant_session_policies SET password_max_age_since = NOW() - INTERVAL '30 days' "
                "WHERE tenant_id = %s", (tid,))
        old = _row(tid)["password_max_age_since"]
        _put(client, auth_headers, {"password_max_age_days": 90, "max_session_hours": 8})
        assert _row(tid)["password_max_age_since"] == old
        _put(client, auth_headers, {"password_max_age_days": 60})
        assert _row(tid)["password_max_age_since"] > old
        _put(client, auth_headers, {"max_session_hours": 8})
        assert _row(tid)["password_max_age_since"] is None

    def test_removing_the_lockout_setting_clears_existing_locks(
            self, client, auth_headers, registered_user, viewer_user):
        _put(client, auth_headers, {"lockout_threshold": 3})
        execute("UPDATE users SET locked_until = NOW() + INTERVAL '10 minutes', failed_login_count = 3 "
                "WHERE id = %s", (viewer_user["user"]["id"],))
        _put(client, auth_headers, {"max_session_hours": 8})
        u = query_one("SELECT locked_until, failed_login_count FROM users WHERE id = %s", (viewer_user["user"]["id"],))
        assert u == {"locked_until": None, "failed_login_count": 0}

    def test_viewer_and_analyst_are_denied_and_nothing_is_stored(
            self, client, analyst_headers, viewer_headers, registered_user):
        for h in (analyst_headers, viewer_headers):
            assert _put(client, h, FULL).status_code == 403
        assert _row(registered_user["tenant"]["id"]) is None
        assert _events(registered_user["tenant"]["id"]) == []

    def test_a_list_body_is_a_validation_error(self, client, auth_headers):
        assert client.put(URL, headers=auth_headers, json=[1]).status_code == 422

    def test_one_tenant_does_not_see_anothers(self, client, auth_headers, make_tenant_user_headers):
        h2, t2 = make_tenant_user_headers(role="admin", return_tenant_id=True)
        _put(client, h2, {"max_session_hours": 8})
        assert client.get(URL, headers=auth_headers).json()["data"]["is_default"] is True
        assert _row(t2)["max_session_hours"] == 8


# ── DELETE ───────────────────────────────────────────────────────────────────

class TestReset:
    def test_back_to_no_policy(self, client, auth_headers, registered_user, viewer_user):
        tid = registered_user["tenant"]["id"]
        _put(client, auth_headers, FULL)
        execute("UPDATE users SET locked_until = NOW() + INTERVAL '10 minutes', failed_login_count = 3 "
                "WHERE id = %s", (viewer_user["user"]["id"],))
        r = client.delete(URL, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["is_default"] is True
        assert _row(tid) is None
        assert query_one("SELECT locked_until, failed_login_count FROM users WHERE id = %s",
                         (viewer_user["user"]["id"],)) == {"locked_until": None, "failed_login_count": 0}
        ev = _events(tid)
        assert ev[-1]["context"]["settings"] == [*INTS, *FLAGS]

    def test_deleting_when_there_is_none_records_nothing(self, client, auth_headers, registered_user):
        r = client.delete(URL, headers=auth_headers)
        assert r.status_code == 200 and _events(registered_user["tenant"]["id"]) == []

    def test_viewer_and_analyst_are_denied(self, client, auth_headers, analyst_headers, viewer_headers,
                                           registered_user):
        _put(client, auth_headers, {"max_session_hours": 8})
        for h in (analyst_headers, viewer_headers):
            assert client.delete(URL, headers=h).status_code == 403
        assert _row(registered_user["tenant"]["id"])["max_session_hours"] == 8


# ── POST /unlock/{user_id} ───────────────────────────────────────────────────

class TestUnlock:
    def _lock(self, uid):
        execute("UPDATE users SET locked_until = NOW() + INTERVAL '10 minutes', failed_login_count = 5 "
                "WHERE id = %s", (uid,))

    def test_lifts_the_lock_and_says_who_did_it(self, client, auth_headers, registered_user, viewer_user):
        vid, tid = viewer_user["user"]["id"], registered_user["tenant"]["id"]
        self._lock(vid)
        r = client.post(f"{URL}/unlock/{vid}", headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"user_id": vid, "unlocked": True}
        assert query_one("SELECT locked_until, failed_login_count FROM users WHERE id = %s", (vid,)) == {
            "locked_until": None, "failed_login_count": 0}
        ev = _events(tid, "account.user_unlocked")
        assert len(ev) == 1 and ev[0]["resource"] == vid and ev[0]["context"]["email"] == viewer_user["email"]
        assert ev[0]["user_id"] == registered_user["user"]["id"]

    def test_a_bare_failure_count_counts_as_locked(self, client, auth_headers, viewer_user):
        execute("UPDATE users SET failed_login_count = 2 WHERE id = %s", (viewer_user["user"]["id"],))
        r = client.post(f"{URL}/unlock/{viewer_user['user']['id']}", headers=auth_headers)
        assert r.json()["data"]["unlocked"] is True

    def test_an_unlocked_person_is_a_quiet_no_op(self, client, auth_headers, registered_user, viewer_user):
        r = client.post(f"{URL}/unlock/{viewer_user['user']['id']}", headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["unlocked"] is False
        assert _events(registered_user["tenant"]["id"], "account.user_unlocked") == []

    def test_unknown_user_and_another_tenants_user_are_404(self, client, auth_headers, make_tenant_user_headers):
        h2, t2 = make_tenant_user_headers(role="admin", return_tenant_id=True)
        foreign = query_one("SELECT id FROM users WHERE tenant_id = %s", (t2,))["id"]
        self._lock(foreign)
        for uid in ("usr_missing", foreign):
            r = client.post(f"{URL}/unlock/{uid}", headers=auth_headers)
            assert r.status_code == 404 and r.json()["error_code"] == "user_not_found"
        assert query_one("SELECT failed_login_count FROM users WHERE id = %s", (foreign,))["failed_login_count"] == 5

    def test_viewer_and_analyst_are_denied_and_the_lock_stays(
            self, client, analyst_headers, viewer_headers, viewer_user):
        vid = viewer_user["user"]["id"]
        self._lock(vid)
        for h in (analyst_headers, viewer_headers):
            assert client.post(f"{URL}/unlock/{vid}", headers=h).status_code == 403
        assert query_one("SELECT failed_login_count FROM users WHERE id = %s", (vid,))["failed_login_count"] == 5


# ── Enforcement reads what these routes write ────────────────────────────────

class TestEnforcementReadsTheStoredRow:
    def _login(self, client, who, password=None):
        return client.post("/api/v1/auth/login", json={"email": who["email"],
                                                       "password": password or who["password"]})

    def test_lockout_set_through_the_route_locks_after_the_threshold_and_unlock_reopens(
            self, client, auth_headers, viewer_user):
        _put(client, auth_headers, {"lockout_threshold": 3, "lockout_minutes": 30})
        for _ in range(3):
            assert self._login(client, viewer_user, "Wrong-Password-9!").status_code == 401
        locked = self._login(client, viewer_user)
        assert locked.status_code == 403 and locked.json()["error_code"] == "account_locked"
        assert query_one("SELECT failed_login_count FROM users WHERE id = %s",
                         (viewer_user["user"]["id"],))["failed_login_count"] == 3
        listed = client.get(URL, headers=auth_headers).json()["data"]["locked_users"]
        assert [u["user_id"] for u in listed] == [viewer_user["user"]["id"]]
        client.post(f"{URL}/unlock/{viewer_user['user']['id']}", headers=auth_headers)
        assert self._login(client, viewer_user).status_code == 200

    def test_a_row_stored_the_way_rust_stores_it_is_enforced(self, client, registered_user, viewer_user):
        """INSERT shape of `store()` in the retired routes: NOW() for the age
        clock, the default lockout period written out."""
        tid = registered_user["tenant"]["id"]
        execute(
            """INSERT INTO tenant_session_policies
                   (tenant_id, max_session_hours, idle_timeout_minutes, min_password_length,
                    require_mixed_case, require_symbol, password_max_age_days, password_max_age_since,
                    max_concurrent_sessions, lockout_threshold, lockout_minutes, updated_at, updated_by)
               VALUES (%s, NULL, NULL, 12, TRUE, FALSE, NULL, NULL, 1, 3, 15, NOW(), %s)""",
            (tid, registered_user["user"]["id"]),
        )
        from backend.auth import session_policy
        policy = session_policy.get_policy(tid)
        assert (policy.min_password_length, policy.require_mixed_case, policy.max_concurrent_sessions,
                policy.lockout_threshold, policy.effective_lockout_minutes) == (12, True, 1, 3, 15)
        assert session_policy.refresh_token_keep(tid) == 1
        assert session_policy.password_rule_violations("alllower1", policy) == ["min_length", "mixed_case"]

    def test_the_view_of_a_rust_stored_row(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        execute(
            """INSERT INTO tenant_session_policies
                   (tenant_id, max_session_hours, password_max_age_days, password_max_age_since,
                    lockout_threshold, lockout_minutes, updated_at, updated_by)
               VALUES (%s, 24, 180, NOW(), 4, 20, NOW(), 'usr_somebody')""",
            (tid,),
        )
        d = client.get(URL, headers=auth_headers).json()["data"]
        assert d["policy"]["max_session_hours"] == 24 and d["policy"]["lockout_minutes"] == 20
        assert d["updated_by"] == "usr_somebody" and d["is_default"] is False

    def test_an_api_key_cannot_loosen_it(self, client, registered_user):
        from backend.auth.api_key_auth import hash_key
        raw = f"sk_live_{uuid4().hex}{uuid4().hex}"
        execute("""INSERT INTO api_keys (id, tenant_id, name, key_hash, role, created_by, last4)
                   VALUES (gen_random_uuid()::text, %s, 'k', %s, 'viewer', 'usr_test', %s)""",
                (registered_user["tenant"]["id"], hash_key(raw), raw[-4:]))
        h = {"Authorization": f"Bearer {raw}"}
        assert client.get(URL, headers=h).status_code in (401, 403)
        assert client.put(URL, headers=h, json={"max_session_hours": 8}).status_code in (401, 403)
        assert _row(registered_user["tenant"]["id"]) is None


def test_an_expired_trial_admin_may_read_but_not_write_the_policy(client, make_tenant_user_headers, monkeypatch):
    """Rust: GET is admin-only; PUT/DELETE/unlock also pass `require_analyst_or_above`."""
    headers, tid = make_tenant_user_headers(role="admin", expired_trial=True, return_tenant_id=True)
    monkeypatch.setattr("backend.config.settings.testing_mode", False)
    assert client.get(URL, headers=headers).status_code == 200
    r = client.put(URL, headers=headers, json={"max_session_hours": 8})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "TRIAL_EXPIRED"
    assert _row(tid) is None
