"""A back-test (or an archived session) never drives planning.

A back-test is trained on deliberately truncated history so it can be graded
against what really sold. It must never become the session the app plans on,
never be armed as a scheduled retrain (each run would train the truncated file
into an ordinary session that then BECOMES the plan), and never be the forecast
a what-if scenario is built on. The schedule form and the scenario picker both
offered it (E2E planning suite, 2026-11-10); the backend accepted both.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute, query_one
from backend.errors import AppError
from backend.sessions.service import create_session


def _session(tid, *, backtest=False, archived=False, family=True, age_minutes=0):
    """A COMPLETED daily session with a forecast. `age_minutes` pushes its
    timestamps into the past so the NEWEST session is the one under test."""
    sid = create_session(tid, "usr_test", f"bt-{uuid4().hex[:6]}")["id"]
    session_store.set_forecasts(tid, sid, {"SKU-A": {"lightgbm": {"forecast": [
        {"date": (date.today() + timedelta(days=i)).isoformat(), "value": 5.0}
        for i in range(14)]}}})
    execute(
        "UPDATE sessions SET status = 'COMPLETED', granularity = 'daily', "
        "family_id = CASE WHEN %s THEN id END, is_backtest = %s, "
        "archived_at = CASE WHEN %s THEN NOW() END, "
        "created_at = NOW() - make_interval(mins => %s), "
        "updated_at = NOW() - make_interval(mins => %s) WHERE id = %s",
        (family, backtest, archived, age_minutes, age_minutes, sid))
    return sid


def _schedule_count(tid):
    return query_one("SELECT COUNT(*) AS n FROM scheduled_jobs WHERE tenant_id = %s",
                     (tid,))["n"]


def _scenario_count(tid):
    return query_one("SELECT COUNT(*) AS n FROM scenarios WHERE tenant_id = %s",
                     (tid,))["n"]


# ── The planning session ─────────────────────────────────────────────────────

class TestPlanningSession:
    def test_a_newer_backtest_never_becomes_the_planning_session(
            self, client, auth_headers, test_tenant):
        from backend.inventory.service import (
            get_latest_completed_session, get_tenants_with_active_sessions)
        from backend.sessions.planning_service import resolve_active_session
        tid = test_tenant["id"]
        normal = _session(tid, age_minutes=60)
        backtest = _session(tid, backtest=True)          # newest of all

        assert resolve_active_session(tid) == normal
        assert get_latest_completed_session(tid)["session_id"] == normal
        resp = client.get("/api/v1/planning", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["active_session_id"] == normal
        # The flag really is on the newer row: the resolver skipped it, it did
        # not miss it.
        row = query_one("SELECT is_backtest, status FROM sessions WHERE id = %s", (backtest,))
        assert row["is_backtest"] is True and row["status"] == "COMPLETED"
        assert tid in {t["tenant_id"] for t in get_tenants_with_active_sessions()}

    def test_family_less_backtest_is_not_the_legacy_fallback_either(self, test_tenant):
        from backend.sessions.planning_service import resolve_active_session
        tid = test_tenant["id"]
        normal = _session(tid, family=False, age_minutes=60)
        _session(tid, backtest=True, family=False)
        assert resolve_active_session(tid) == normal

    def test_a_newer_archived_session_never_becomes_the_planning_session(self, test_tenant):
        from backend.sessions.planning_service import resolve_active_session
        tid = test_tenant["id"]
        normal = _session(tid, age_minutes=60)
        _session(tid, archived=True)
        assert resolve_active_session(tid) == normal

    def test_only_backtests_means_no_planning_session(self, test_tenant):
        from backend.inventory.service import get_tenants_with_active_sessions
        from backend.sessions.planning_service import resolve_active_session
        tid = test_tenant["id"]
        _session(tid, backtest=True)
        assert resolve_active_session(tid) is None
        assert tid not in {t["tenant_id"] for t in get_tenants_with_active_sessions()}


# ── Scheduled retrain ────────────────────────────────────────────────────────

class TestScheduleOnBacktest:
    def test_viewer_cannot_arm_a_schedule_and_nothing_is_stored(
            self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        normal = _session(tid)
        resp = client.post(f"/api/v1/sessions/{normal}/schedule",
                           json={"cron_expr": "0 6 * * 1"}, headers=viewer_headers)
        assert resp.status_code == 403, resp.text
        assert _schedule_count(tid) == 0

    def test_analyst_arms_a_schedule_on_a_normal_session(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        normal = _session(tid)
        resp = client.post(f"/api/v1/sessions/{normal}/schedule",
                           json={"cron_expr": "0 6 * * 1"}, headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        row = query_one("SELECT session_id, cron_expr, enabled FROM scheduled_jobs "
                        "WHERE tenant_id = %s", (tid,))
        assert row == {"session_id": normal, "cron_expr": "0 6 * * 1", "enabled": True}

    def test_arming_a_schedule_on_a_backtest_is_refused_and_nothing_is_stored(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        backtest = _session(tid, backtest=True)
        resp = client.post(f"/api/v1/sessions/{backtest}/schedule",
                           json={"cron_expr": "0 6 * * 1"}, headers=analyst_headers)
        assert resp.status_code == 409, resp.text
        body = resp.json()
        assert body["error_code"] == "schedule_session_is_backtest"
        assert body["error_params"] == {"reason": "backtest"}
        assert _schedule_count(tid) == 0

    def test_a_schedule_already_on_a_backtest_fails_out_loud_and_trains_nothing(
            self, test_tenant):
        """One armed before the refusal existed: the worker must not keep
        training the truncated file into the active plan."""
        from backend.sessions import retrain_service
        tid = test_tenant["id"]
        backtest = _session(tid, backtest=True)
        sched = query_one(
            """INSERT INTO scheduled_jobs (id, tenant_id, session_id, cron_expr, next_run,
                                          enabled, retrain_mode)
               VALUES (gen_random_uuid()::text, %s, %s, '0 6 * * 1', NOW(), TRUE, 'refit')
               RETURNING id""", (tid, backtest))["id"]
        sessions_before = query_one(
            "SELECT COUNT(*) AS n FROM sessions WHERE tenant_id = %s", (tid,))["n"]

        with pytest.raises(AppError) as exc:
            retrain_service.launch_scheduled_retrain(tid, sched, backtest)
        assert exc.value.code == "scheduled_retrain_template_is_backtest"

        assert query_one("SELECT COUNT(*) AS n FROM sessions WHERE tenant_id = %s",
                         (tid,))["n"] == sessions_before
        run = query_one("SELECT outcome, reason FROM schedule_runs WHERE schedule_id = %s",
                        (sched,))
        assert run == {"outcome": "failed", "reason": "template_is_backtest"}

    def test_a_schedule_on_a_backtest_can_still_be_deleted(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        backtest = _session(tid, backtest=True)
        execute(
            """INSERT INTO scheduled_jobs (id, tenant_id, session_id, cron_expr, next_run,
                                          enabled, retrain_mode)
               VALUES (gen_random_uuid()::text, %s, %s, '0 6 * * 1', NOW(), TRUE, 'refit')""",
            (tid, backtest))
        resp = client.delete(f"/api/v1/sessions/{backtest}/schedule", headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        assert _schedule_count(tid) == 0


# ── Scenarios ────────────────────────────────────────────────────────────────

class TestScenarioOnBacktest:
    def test_viewer_cannot_save_a_scenario_and_nothing_is_stored(
            self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        normal = _session(tid)
        resp = client.post(f"/api/v1/sessions/{normal}/scenarios",
                           json={"name": "x", "rules": []}, headers=viewer_headers)
        assert resp.status_code == 403, resp.text
        assert _scenario_count(tid) == 0

    def test_analyst_saves_a_scenario_on_a_normal_session(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        normal = _session(tid)
        resp = client.post(f"/api/v1/sessions/{normal}/scenarios",
                           json={"name": "promo", "rules": [
                               {"type": "demand_multiplier", "multiplier": 1.2}]},
                           headers=analyst_headers)
        assert resp.status_code == 201, resp.text
        row = query_one("SELECT session_id, name FROM scenarios WHERE tenant_id = %s", (tid,))
        assert row == {"session_id": normal, "name": "promo"}

    @pytest.mark.parametrize("kind", ["backtest", "archived"])
    def test_saving_a_scenario_on_a_non_planning_session_is_refused(
            self, client, analyst_headers, test_tenant, kind):
        tid = test_tenant["id"]
        sid = _session(tid, backtest=kind == "backtest", archived=kind == "archived")
        resp = client.post(f"/api/v1/sessions/{sid}/scenarios",
                           json={"name": "promo", "rules": []}, headers=analyst_headers)
        assert resp.status_code == 409, resp.text
        body = resp.json()
        assert body["error_code"] == "scenario_session_not_usable"
        assert body["error_params"] == {"reason": kind}
        assert _scenario_count(tid) == 0

    def test_previewing_on_a_backtest_is_refused(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        backtest = _session(tid, backtest=True)
        resp = client.post(f"/api/v1/sessions/{backtest}/scenarios/preview",
                           json={"rules": []}, headers=auth_headers)
        assert resp.status_code == 409, resp.text
        assert resp.json()["error_code"] == "scenario_session_not_usable"

    def test_previewing_on_a_normal_session_still_works(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        normal = _session(tid)
        resp = client.post(f"/api/v1/sessions/{normal}/scenarios/preview",
                           json={"rules": []}, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["session_id"] == normal
