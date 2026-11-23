"""Plan ceilings that could be stepped over (security round 3, findings 7-12b).

Every test turns `testing_mode` off itself: it bypasses the ceilings.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.auth import api_key_auth
from backend.auth.guards import CurrentUser
from backend.config import settings
from backend.db.connection import _json, execute, query, query_one
from backend.errors import AppError
from backend.sandbox import service as sandbox
from backend.sessions import family_service as fam
from backend.sessions import service as session_svc
from backend.tenants.data_export import delete_tenant
from backend.tests.test_session_family import _daily_dates, _make_ready_session
from backend.training import daily_cap
from backend.trial import service as trial_svc


def _set(tenant_id: str, tier: str, **quota) -> None:
    execute("UPDATE tenants SET tier = %s, quota = %s WHERE id = %s",
            (tier, _json(quota), tenant_id))


def _count(table: str, tenant_id: str) -> int:
    return query_one(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = %s", (tenant_id,))["n"]


@pytest.fixture()
def limits_on(monkeypatch):
    monkeypatch.setattr(settings, "testing_mode", False)


# ── #7 The day's API calls belong to the tenant, not to the credential ───────

class TestDailyApiCalls:

    @pytest.fixture()
    def pro(self, limits_on, test_tenant):
        # Two keys of two calls each: what the plan sells is four calls a day.
        _set(test_tenant["id"], "pro", max_api_calls_per_day=2, max_api_keys=2)
        return test_tenant["id"]

    def _mint(self, tenant_id):
        raw, kid = api_key_auth.KEY_PREFIX + uuid4().hex, str(uuid4())
        execute("""INSERT INTO api_keys (id, tenant_id, name, key_hash, role, created_by, last4)
                   VALUES (%s, %s, 'k', %s, 'viewer', 't', %s)""",
                (kid, tenant_id, api_key_auth.hash_key(raw), raw[-4:]))
        return raw, kid

    def _call(self, client, raw):
        return client.get("/api/v1/inventory/stock",
                          headers={"Authorization": f"Bearer {raw}"}).status_code

    def test_rotating_keys_does_not_mint_a_new_day_of_calls(self, client, pro):
        raw_a, a = self._mint(pro)
        raw_b, _ = self._mint(pro)
        assert [self._call(client, raw_a) for _ in range(3)] == [200, 200, 429]
        # Per key, as sold: the other key still has its own two calls.
        assert [self._call(client, raw_b) for _ in range(3)] == [200, 200, 429]
        execute("DELETE FROM api_keys WHERE id = %s", (a,))
        raw_c, _ = self._mint(pro)
        assert self._call(client, raw_c) == 429
        assert query_one("SELECT SUM(calls) AS n FROM api_usage_daily WHERE tenant_id = %s",
                         (pro,))["n"] == 4

    def test_a_new_oauth_grant_does_not_add_calls_either(self, client, pro):
        for _ in range(2):
            raw, _kid = self._mint(pro)
            assert [self._call(client, raw) for _ in range(2)] == [200, 200]
        assert api_key_auth.check_rate(f"oauth:{uuid4()}", pro) is False

    def test_another_tenant_is_not_affected(self, client, pro, make_tenant_user_headers):
        for _ in range(2):
            raw, _kid = self._mint(pro)
            for _ in range(2):
                self._call(client, raw)
        _, other = make_tenant_user_headers(role="admin", return_tenant_id=True)
        _set(other, "pro", max_api_calls_per_day=2, max_api_keys=2)
        assert api_key_auth.check_rate(f"k-{uuid4().hex}", other) is True

    def test_yesterdays_calls_do_not_count(self, client, pro):
        execute("""INSERT INTO api_usage_daily (tenant_id, api_key_id, key_name, day, calls)
                   VALUES (%s, 'old', 'old', (NOW() AT TIME ZONE 'UTC')::date - 1, 500)""", (pro,))
        raw, _ = self._mint(pro)
        assert self._call(client, raw) == 200


# ── #8 A saved forecast is a run: its grains share one slot ──────────────────

class TestFamilyCountsOnce:

    @pytest.fixture()
    def free(self, limits_on, test_tenant, registered_user):
        _set(test_tenant["id"], "free", max_trainings_per_day=20)
        return test_tenant["id"], registered_user["user"]["id"]

    @pytest.fixture()
    def run(self, free):
        """One launched run: daily head + weekly and monthly siblings."""
        tid, uid = free
        sid = _make_ready_session(tid, uid, _daily_dates(900))
        fam.launch_training_family(tid, sid, uid)
        assert _count("sessions", tid) == 3
        return tid, uid, sid

    def _post(self, client, headers):
        return client.post("/api/v1/sessions", headers=headers, json={"name": "x"}).status_code

    def test_the_grains_of_one_run_hold_one_slot(self, client, auth_headers, run):
        tid, _uid, _sid = run
        usage = client.get("/api/v1/entitlements", headers=auth_headers).json()["data"]["usage"]
        assert usage["max_sessions"] == 1
        assert [self._post(client, auth_headers) for _ in range(3)] == [201, 201, 403]
        assert _count("sessions", tid) == 5
        # The list still shows (and pages over) every row.
        listed = client.get("/api/v1/sessions", headers=auth_headers).json()["data"]
        assert listed["total"] == 5

    def test_archiving_only_the_head_does_not_free_the_slot(self, run):
        tid, uid, sid = run
        session_svc.archive_session(tid, sid, uid)
        assert session_svc.count_saved_forecasts(tid) == 1
        for r in query("SELECT id FROM sessions WHERE tenant_id = %s", (tid,)):
            session_svc.archive_session(tid, r["id"], uid)
        assert session_svc.count_saved_forecasts(tid) == 0

    def test_restoring_a_grain_of_an_active_run_takes_no_slot(self, client, auth_headers, run):
        tid, uid, sid = run
        session_svc.archive_session(tid, sid, uid)
        for _ in range(2):
            assert self._post(client, auth_headers) == 201                 # 3 of 3
        resp = client.post(f"/api/v1/sessions/{sid}/restore", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert query_one("SELECT archived_at FROM sessions WHERE id = %s",
                         (sid,))["archived_at"] is None
        assert session_svc.count_saved_forecasts(tid) == 3

    def test_restoring_a_whole_archived_run_at_the_ceiling_is_refused(
            self, client, auth_headers, run):
        tid, uid, sid = run
        for r in query("SELECT id FROM sessions WHERE tenant_id = %s", (tid,)):
            session_svc.archive_session(tid, r["id"], uid)
        for _ in range(3):
            assert self._post(client, auth_headers) == 201
        resp = client.post(f"/api/v1/sessions/{sid}/restore", headers=auth_headers)
        assert resp.status_code == 403
        assert query_one("SELECT archived_at FROM sessions WHERE id = %s",
                         (sid,))["archived_at"] is not None

    def test_splitting_a_grain_off_at_the_ceiling_is_refused_before_anything_is_written(
            self, client, auth_headers, run):
        """Launching a sibling on its own makes it the head of a new run."""
        tid, _uid, sid = run
        sib = query_one("SELECT id FROM sessions WHERE tenant_id = %s AND granularity = 'weekly'",
                        (tid,))["id"]
        execute("UPDATE jobs SET status = 'COMPLETED' WHERE tenant_id = %s", (tid,))
        session_svc.force_status(tid, sib, "COMPLETED")
        for _ in range(2):
            assert self._post(client, auth_headers) == 201                 # 3 of 3
        jobs = _count("jobs", tid)
        resp = client.post(f"/api/v1/sessions/{sib}/train", headers=auth_headers)
        assert resp.status_code == 403, resp.text
        assert resp.json()["detail"]["limit"] == "max_sessions"
        assert query_one("SELECT family_id FROM sessions WHERE id = %s", (sib,))["family_id"] == sid
        assert _count("jobs", tid) == jobs

    def test_an_archived_session_is_not_trained_until_it_is_restored(
            self, client, analyst_headers, viewer_headers, free):
        tid, uid = free
        sid = _make_ready_session(tid, uid, _daily_dates(900))
        session_svc.archive_session(tid, sid, uid)
        url = f"/api/v1/sessions/{sid}/train"
        assert client.post(url, headers=viewer_headers).status_code == 403
        resp = client.post(url, headers=analyst_headers)
        assert resp.status_code == 409, resp.text
        assert resp.json()["error_code"] == "session_archived"
        assert _count("jobs", tid) == 0
        assert _count("sessions", tid) == 1
        session_svc.restore_session(tid, sid)
        assert client.post(url, headers=analyst_headers).status_code == 202


# ── #9 Demo quickstart under the lock ────────────────────────────────────────

def test_parallel_quickstarts_cannot_pass_one_free_slot(
        limits_on, monkeypatch, test_tenant, registered_user):
    from backend.api.v1.demo import demo_quickstart
    tid, uid = test_tenant["id"], registered_user["user"]["id"]
    _set(tid, "free", max_sessions=1, max_trainings_per_day=None)
    n = 4
    barrier, seen = threading.Barrier(n), threading.local()

    def wait_once(*_a, **_k):
        # Reached after the first session check: everybody has passed it.
        if not getattr(seen, "done", False):
            seen.done = True
            barrier.wait(timeout=20)

    monkeypatch.setattr(daily_cap, "ensure_can_train", wait_once)
    monkeypatch.setattr(fam, "launch_training_family", lambda *a, **k: {"base_job_id": "job_x"})

    def run(_):
        try:
            demo_quickstart(None, CurrentUser(uid, tid, "admin", True))
            return 202
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(n) as pool:
        codes = sorted(pool.map(run, range(n)))
    assert _count("sessions", tid) == 1
    assert codes == [202, 403, 403, 403]
    # A refused quickstart leaves no dataset behind either.
    assert _count("datasets", tid) == 1


# ── #10 Sandboxes ────────────────────────────────────────────────────────────

class TestSandboxCaps:

    @pytest.fixture()
    def company(self, test_tenant, monkeypatch):
        monkeypatch.setattr(sandbox, "_seed", lambda *_: True)
        _set(test_tenant["id"], "pro")
        yield test_tenant["id"]
        for r in query("SELECT id FROM tenants WHERE sandbox_of = %s", (test_tenant["id"],)):
            delete_tenant(r["id"])
        execute("DELETE FROM auth_rate_events WHERE key = %s", (f"sandbox:{test_tenant['id']}",))

    def _live(self, tid):
        return query_one("SELECT COUNT(*) AS n FROM tenants WHERE sandbox_of = %s", (tid,))["n"]

    def test_simultaneous_requests_cannot_pass_the_live_cap(self, company, monkeypatch):
        real = sandbox.list_sandboxes

        def slow(tenant_id):
            rows = real(tenant_id)
            time.sleep(0.4)
            return rows

        monkeypatch.setattr(sandbox, "list_sandboxes", slow)

        def run(_):
            try:
                sandbox.create_sandbox(company)
                return "made"
            except AppError as exc:
                return exc.code

        with ThreadPoolExecutor(4) as pool:
            out = sorted(pool.map(run, range(4)))
        assert self._live(company) == 2
        assert out == ["made"] * 2 + ["sandbox_limit_reached"] * 2

    def test_a_create_and_delete_loop_stops(self, client, auth_headers, company, limits_on):
        allowed = getattr(sandbox, "MAX_CREATED_PER_DAY", 6)
        for _ in range(allowed):
            resp = client.post("/api/v1/sandbox", headers=auth_headers)
            assert resp.status_code == 201, resp.text
            sid = resp.json()["data"]["id"]
            assert client.delete(f"/api/v1/sandbox/{sid}", headers=auth_headers).status_code == 200
        resp = client.post("/api/v1/sandbox", headers=auth_headers)
        assert resp.status_code == 429, resp.text
        assert resp.json()["error_code"] == "sandbox_daily_limit_reached"
        assert self._live(company) == 0

    def test_a_free_company_cannot_mint_one(self, client, auth_headers, company, limits_on):
        """Already enforced by the route before this round; kept as the wall."""
        _set(company, "free")
        resp = client.post("/api/v1/sandbox", headers=auth_headers)
        assert resp.status_code == 403
        assert resp.json()["error_code"] == "plan_feature_locked"
        assert self._live(company) == 0

    def test_a_sandbox_does_not_use_up_a_landing_visitors_place(
            self, company, limits_on, monkeypatch):
        recent = query_one("""SELECT COUNT(*) AS n FROM tenants WHERE tier = 'demo'
                               AND created_at > NOW() - INTERVAL '1 hour'""")["n"]
        live = query_one("SELECT COUNT(*) AS n FROM tenants WHERE tier = 'demo'")["n"]
        monkeypatch.setattr(trial_svc, "MAX_TRIALS_PER_HOUR", recent + 1)
        monkeypatch.setattr(trial_svc, "MAX_LIVE_TRIALS", live + 1)
        sandbox.create_sandbox(company)
        visitor = trial_svc.create_trial_account(include_ids=True)   # 503 before the fix
        try:
            # And the ceiling still holds for visitors.
            with pytest.raises(AppError) as exc:
                trial_svc.create_trial_account()
            assert exc.value.code == "trial_capacity_reached"
        finally:
            delete_tenant(visitor["tenant_id"])


# ── #11 Moving the clock does not stretch the training day ───────────────────

class TestTimezoneAndTheTrainingDay:

    CR, MAD, BOG = "America/Costa_Rica", "Europe/Madrid", "America/Bogota"
    JOB_AT = datetime(2026, 10, 6, 21, 0, tzinfo=timezone.utc)   # 15:00 CR, 23:00 Madrid
    NOW = datetime(2026, 10, 7, 3, 0, tzinfo=timezone.utc)       # 21:00 CR, 05:00 next day Madrid
    CR_MIDNIGHT = datetime(2026, 10, 7, 6, 0, tzinfo=timezone.utc)

    @pytest.fixture()
    def trained(self, test_tenant, monkeypatch):
        tid = test_tenant["id"]
        monkeypatch.setattr(daily_cap, "_utcnow", lambda: self.NOW, raising=False)
        sid = session_svc.create_session(tid, "u", "s")["id"]
        execute("UPDATE sessions SET family_id = id WHERE id = %s", (sid,))
        execute("""INSERT INTO jobs (id, tenant_id, session_id, created_by, status, created_at,
                                     started_at, progress)
                   VALUES (%s, %s, %s, 'u', 'COMPLETED', %s, %s, '{}')""",
                (f"job_{uuid4().hex[:12]}", tid, sid, self.JOB_AT, self.JOB_AT))
        return tid

    def _settings(self, tid):
        return query_one("SELECT settings FROM tenants WHERE id = %s", (tid,))["settings"] or {}

    def _move(self, client, headers, tz):
        resp = client.patch("/api/v1/tenant/timezone", headers=headers, json={"timezone": tz})
        assert resp.status_code == 200, resp.text

    def test_switching_zone_does_not_hand_back_todays_training(
            self, client, auth_headers, trained):
        assert daily_cap.count_trainings_today(trained, now=self.NOW) == 1
        self._move(client, auth_headers, self.MAD)
        assert self._settings(trained)["timezone"] == self.MAD      # the setting itself moved
        assert daily_cap.count_trainings_today(trained, now=self.NOW) == 1
        # More hops while the first day is still open do not escape it.
        self._move(client, auth_headers, self.BOG)
        self._move(client, auth_headers, self.MAD)
        assert daily_cap.day_bounds_utc(trained, self.NOW)[1] == self.CR_MIDNIGHT

    def test_the_new_zone_takes_over_when_the_old_day_ends(self, client, auth_headers, trained):
        self._move(client, auth_headers, self.MAD)
        start, end = daily_cap.day_bounds_utc(trained, self.CR_MIDNIGHT)
        assert start == datetime(2026, 10, 6, 22, 0, tzinfo=timezone.utc)   # Madrid midnight
        assert end == datetime(2026, 10, 7, 22, 0, tzinfo=timezone.utc)
        assert daily_cap.count_trainings_today(trained, now=self.CR_MIDNIGHT) == 0

    def test_saving_the_same_zone_changes_nothing(self, client, auth_headers, trained):
        before = daily_cap.day_bounds_utc(trained, self.NOW)
        self._move(client, auth_headers, self.CR)
        assert daily_cap.day_bounds_utc(trained, self.NOW) == before
        assert "training_day_hold" not in self._settings(trained)


# ── #12b A suspended company is read-only for its administrators too ─────────

class TestSuspendedAdmin:

    @pytest.fixture()
    def suspended(self, make_tenant_user_headers, limits_on):
        return make_tenant_user_headers(role="admin", expired_trial=True, return_tenant_id=True)

    def test_settings_and_invitations_are_closed_and_nothing_is_written(self, client, suspended):
        headers, tid = suspended
        wrote = []
        for method, path, body in (
            ("PATCH", "/tenant/timezone", {"timezone": "Europe/Madrid"}),
            ("PATCH", "/tenant/currency", {"currency": "USD"}),
            ("POST", "/users/invite", {"email": f"x{uuid4().hex[:6]}@example.com",
                                       "role": "viewer", "full_name": "X"}),
            ("POST", "/data-cleanup/inventory", {"confirm": "x"}),
            ("POST", "/sandbox", {}),
        ):
            resp = client.request(method, f"/api/v1{path}", headers=headers, json=body)
            if resp.status_code != 403 or resp.json()["error_code"] != "TRIAL_EXPIRED":
                wrote.append((path, resp.status_code, resp.text[:120]))
        assert wrote == []
        row = query_one("SELECT settings FROM tenants WHERE id = %s", (tid,))
        assert not (row["settings"] or {}).get("timezone")
        assert _count("users", tid) == 1

    def test_an_active_admin_still_writes_and_a_viewer_gets_the_role_refusal(
            self, client, make_tenant_user_headers, limits_on):
        headers, tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
        resp = client.patch("/api/v1/tenant/timezone", headers=headers,
                            json={"timezone": "Europe/Madrid"})
        assert resp.status_code == 200
        assert query_one("SELECT settings FROM tenants WHERE id = %s",
                         (tid,))["settings"]["timezone"] == "Europe/Madrid"
        viewer, vtid = make_tenant_user_headers(
            role="viewer", expired_trial=True, return_tenant_id=True)
        refused = client.patch("/api/v1/tenant/timezone", headers=viewer,
                               json={"timezone": "Europe/Madrid"})
        assert refused.status_code == 403
        assert refused.json()["error_code"] == "role_not_permitted"
        assert not (query_one("SELECT settings FROM tenants WHERE id = %s",
                              (vtid,))["settings"] or {}).get("timezone")

    def test_what_a_suspended_company_may_still_do(self, client, suspended):
        headers, tid = suspended
        refused = []
        for method, path, body in (
            ("POST", "/billing/portal", {}),
            ("POST", "/billing/onvo/cancel", {}),
            ("POST", "/entitlements/upgrade-request", {"limit": "max_skus", "message": "hi"}),
            ("DELETE", "/tenant", {}),
            ("DELETE", "/auth/sso/scim/token", None),
        ):
            resp = client.request(method, f"/api/v1{path}", headers=headers, json=body)
            if "TRIAL_EXPIRED" in resp.text:
                refused.append(path)
        assert refused == []
        assert client.get("/api/v1/tenant/timezone", headers=headers).status_code == 200
        # Cutting somebody's access is account security.
        from backend.users import service as user_svc
        other = user_svc.create_user(tenant_id=tid, email=f"o{uuid4().hex[:8]}@example.com",
                                     password="TestPass123!", role="viewer", full_name="O")
        resp = client.patch(f"/api/v1/users/{other['id']}/status", headers=headers,
                            json={"status": "inactive"})
        assert resp.status_code == 200, resp.text
        assert query_one("SELECT status FROM users WHERE id = %s",
                         (other["id"],))["status"] == "inactive"

    def test_every_exemption_names_a_route_that_exists(self, app):
        from backend.entitlements.guards import SUSPENDED_ADMIN_MAY
        real = {(m, r.path.removeprefix("/api/v1")) for r in app.routes
                for m in (getattr(r, "methods", None) or ())}
        assert SUSPENDED_ADMIN_MAY <= real
