"""Scheduled report management routes (ported from Rust): catalogue, schedules,
recipients, pause / resume, run history, preview, the external allow-list and
the public unsubscribe link.

The worker pass that SENDS the reports is `test_scheduled_reports.py`; here the
rows each route writes are read back directly, every refusal leaves the tables
unchanged, and the audit entries the middleware writes are checked by name.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.config import settings
from backend.db.connection import execute, query, query_one
from backend.scheduled_reports import catalog, tokens
from backend.users import service as user_svc

BASE = "/api/v1/scheduled-reports"
UNSUB = "/api/v1/public/report-unsubscribe"


def _user(tid, role="analyst", *, status="active", scope=None, name=None):
    email = f"{role}-{uuid4().hex[:8]}@example.com"
    user = user_svc.create_user(tenant_id=tid, email=email, password="TestPass123!", role=role,
                                full_name=name or f"{role.title()} {uuid4().hex[:4]}")
    user_svc.mark_verified(tid, user["id"])
    if status != "active":
        execute("UPDATE users SET status = %s WHERE id = %s", (status, user["id"]))
    if scope is not None:
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps(scope), user["id"]))
    return {**user, "email": email}


def _schedules(tid):
    return query("SELECT * FROM report_schedules WHERE tenant_id = %s ORDER BY created_at", (tid,))


def _recipients(sid):
    return query("SELECT * FROM report_schedule_recipients WHERE schedule_id = %s ORDER BY created_at, id", (sid,))


def _audit(tid, action):
    return query("SELECT * FROM activity_logs WHERE tenant_id = %s AND action = %s ORDER BY created_at",
                 (tid, f"audit.{action}"))


def _events(tid, action):
    return query("SELECT * FROM activity_logs WHERE tenant_id = %s AND action = %s ORDER BY created_at", (tid, action))


def _allow(tid, email, by="x"):
    execute("INSERT INTO report_external_allowlist (tenant_id, email, added_by) VALUES (%s, %s, %s) "
            "ON CONFLICT DO NOTHING", (tid, email, by))


@pytest.fixture
def w(client, test_tenant, auth_headers, analyst_headers, viewer_headers, registered_user, analyst_user, viewer_user):
    w = type("W", (), {})()
    w.client, w.tid = client, test_tenant["id"]
    w.admin_h, w.analyst_h, w.viewer_h = auth_headers, analyst_headers, viewer_headers
    w.admin, w.analyst, w.viewer = registered_user["user"], analyst_user["user"], viewer_user["user"]
    w.colleague = _user(w.tid, "analyst")
    return w


def _weekly(w, **extra):
    body = {"name": "Monday digest", "sections": ["purchasing_summary", "committed_demand"],
            "frequency": "weekly", "weekday": 1, "hour": 6, "user_ids": [w.colleague["id"]]}
    body.update(extra)
    return body


def _create(w, headers=None, **extra):
    return w.client.post(BASE, headers=headers or w.analyst_h, json=_weekly(w, **extra))


def _make(w, **extra):
    r = _create(w, **extra)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _err(resp, status, code=None):
    assert resp.status_code == status, resp.text
    if code:
        assert resp.json()["error_code"] == code, resp.text
    return resp.json()


# ── Catalogue ────────────────────────────────────────────────────────────────

class TestCatalogue:
    def test_what_can_be_chosen_and_the_bounds(self, w):
        d = w.client.get(f"{BASE}/catalog", headers=w.analyst_h).json()["data"]
        assert d["sections"] == list(catalog.SECTIONS) and d["frequencies"] == ["weekly", "monthly"]
        assert d["limits"] == {"schedules": 10, "recipients": 25, "allowed_external": 50, "name_length": 100}
        assert isinstance(d["timezone"], str) and d["timezone"]

    def test_a_viewer_and_an_anonymous_caller_are_refused(self, w):
        _err(w.client.get(f"{BASE}/catalog", headers=w.viewer_h), 403, "role_not_permitted")
        assert w.client.get(f"{BASE}/catalog").status_code in (401, 403)


# ── Create ───────────────────────────────────────────────────────────────────

class TestCreate:
    def test_a_weekly_report_is_stored_with_its_cron_zone_and_recipients(self, w):
        r = _create(w, name="  Monday digest  ", external_emails=[])
        assert r.status_code == 201, r.text
        d = r.json()["data"]
        [row] = _schedules(w.tid)
        assert row["id"] == d["id"] and row["name"] == "Monday digest"
        assert row["cron_expr"] == "0 6 * * 1" and row["weekday"] == 1 and row["day_of_month"] is None
        assert row["sections"] == ["purchasing_summary", "committed_demand"]
        assert row["enabled"] is True and row["created_by"] == w.analyst["id"]
        assert row["next_run_at"] > datetime.now(timezone.utc) and row["anchored_tz"]
        assert d["timezone"] == row["anchored_tz"] and d["frequency"] == "weekly" and d["hour"] == 6
        assert d["consecutive_failures"] == 0 and d["paused_reason"] is None
        [rec] = _recipients(row["id"])
        assert rec["kind"] == "user" and rec["user_id"] == w.colleague["id"] and rec["unsubscribed_at"] is None
        assert d["recipients"] == [{"id": rec["id"], "kind": "user", "user_id": w.colleague["id"],
                                    "email": w.colleague["email"], "full_name": w.colleague["full_name"],
                                    "unsubscribed": False, "would_send": True, "skip_reason": None}]
        [entry] = _audit(w.tid, "report_schedule.created")
        assert entry["resource"] == row["id"] and entry["user_id"] == w.analyst["id"]
        assert entry["context"]["target_label"] == "Monday digest" and entry["context"]["after"]["hour"] == 6

    def test_sunday_is_cron_zero_and_a_monthly_report_uses_the_day(self, w):
        _make(w, weekday=7)
        assert _schedules(w.tid)[0]["cron_expr"] == "0 6 * * 0"
        m = _make(w, name="Monthly", frequency="monthly", weekday=None, day_of_month=15, hour=23)
        row = query_one("SELECT * FROM report_schedules WHERE id = %s", (m["id"],))
        assert row["cron_expr"] == "0 23 15 * *" and row["weekday"] is None and row["day_of_month"] == 15

    def test_an_admin_may_create_an_external_recipient_on_the_allow_list(self, w):
        _allow(w.tid, "boss@partner.example")
        d = _make(w, headers=None, user_ids=[], external_emails=["Boss@Partner.example "])
        [rec] = _recipients(d["id"])
        assert rec["kind"] == "external" and rec["email"] == "boss@partner.example"
        assert d["recipients"][0]["would_send"] is True

    def test_sections_keep_request_order_and_drop_duplicates(self, w):
        d = _make(w, sections=["supplier_scorecard", "purchasing_summary", "supplier_scorecard"])
        assert d["sections"] == ["supplier_scorecard", "purchasing_summary"]

    def test_a_viewer_is_refused_and_nothing_is_written(self, w):
        _err(_create(w, headers=w.viewer_h), 403, "role_not_permitted")
        assert _schedules(w.tid) == [] and _audit(w.tid, "report_schedule.created") == []

    @pytest.mark.parametrize("extra,loc", [
        ({"weekday": None}, "weekday"),
        ({"day_of_month": 3}, "day_of_month"),
        ({"frequency": "monthly", "weekday": None}, "day_of_month"),
        ({"frequency": "monthly", "weekday": 2, "day_of_month": 3}, "weekday"),
    ])
    def test_frequency_and_its_day_must_agree(self, w, extra, loc):
        r = _create(w, **extra)
        body = _err(r, 422)
        assert body["detail"][0]["loc"] == ["body", loc] and body["detail"][0]["type"] == "value_error"
        assert _schedules(w.tid) == []

    @pytest.mark.parametrize("extra,loc", [
        ({"weekday": 0}, "weekday"), ({"weekday": 8}, "weekday"), ({"hour": 24}, "hour"), ({"hour": -1}, "hour"),
        ({"hour": "6"}, "hour"), ({"hour": 6.5}, "hour"), ({"frequency": "daily"}, "frequency"),
        ({"name": ""}, "name"), ({"name": "   "}, "name"), ({"name": 5}, "name"), ({"sections": []}, "sections"),
        ({"user_ids": "x"}, "user_ids"), ({"user_ids": [1]}, "user_ids"),
        ({"external_emails": {"a": 1}}, "external_emails"), ({"name": "x" * 101}, "name"),
    ])
    def test_bounds_and_types_are_refused(self, w, extra, loc):
        body = _err(_create(w, **extra), 422)
        assert any(d["loc"][:2] == ["body", loc] for d in body["detail"]), body
        assert _schedules(w.tid) == []

    def test_every_missing_required_field_is_reported(self, w):
        body = _err(w.client.post(BASE, headers=w.analyst_h, json={}), 422)
        assert [d["loc"][1] for d in body["detail"]] == ["name", "sections", "frequency", "hour"]

    def test_an_unknown_section_is_named(self, w):
        body = _err(_create(w, sections=["purchasing_summary", "salaries"]), 422, "scheduled_report_section_unknown")
        assert body["error_params"] == {"section": "salaries"}
        assert _schedules(w.tid) == []

    def test_a_report_needs_a_recipient_and_no_more_than_the_ceiling(self, w):
        _err(_create(w, user_ids=[]), 422, "scheduled_report_no_recipients")
        too_many = [f"p{i}@partner.example" for i in range(26)]
        body = _err(_create(w, user_ids=[], external_emails=too_many), 422)
        assert body["detail"][0]["type"] == "too_long"
        for e in too_many[:25]:
            _allow(w.tid, e)
        ids = [w.colleague["id"]]
        _err(_create(w, user_ids=ids, external_emails=too_many[:25]), 422, "scheduled_report_too_many_recipients")
        assert _schedules(w.tid) == []

    def test_recipients_are_active_company_wide_people_of_this_tenant(self, w, make_tenant_user_headers):
        _, other_tid = make_tenant_user_headers(role="analyst", return_tenant_id=True)
        foreign = query_one("SELECT id FROM users WHERE tenant_id = %s", (other_tid,))["id"]
        err = _err(_create(w, user_ids=[foreign]), 422, "scheduled_report_recipient_not_in_tenant")
        assert err["error_params"] == {"user_id": foreign}
        gone = _user(w.tid, status="inactive")
        _err(_create(w, user_ids=[gone["id"]]), 422, "scheduled_report_recipient_not_in_tenant")
        scoped = _user(w.tid, scope=[str(uuid4())])
        _err(_create(w, user_ids=[scoped["id"]]), 422, "scheduled_report_recipient_scoped")
        assert _schedules(w.tid) == []

    def test_an_external_address_must_be_valid_and_allowed(self, w):
        err = _err(_create(w, user_ids=[], external_emails=["not-an-address"]), 422, "scheduled_report_external_invalid")
        assert err["error_params"] == {"email": "not-an-address"}
        err = _err(_create(w, user_ids=[], external_emails=["Who@Else.example"]), 422,
                   "scheduled_report_external_not_allowed")
        assert err["error_params"] == {"email": "who@else.example"}
        assert _schedules(w.tid) == []

    def test_a_tenant_may_hold_ten_schedules_and_no_more(self, w):
        for i in range(10):
            _make(w, name=f"R{i}")
        err = _err(_create(w, name="one too many"), 409, "scheduled_report_limit_reached")
        assert err["error_params"] == {"max": 10}
        assert len(_schedules(w.tid)) == 10

    def test_the_ceiling_is_per_tenant(self, w, make_tenant_user_headers):
        for i in range(10):
            _make(w, name=f"R{i}")
        other = make_tenant_user_headers(role="analyst")
        me = w.client.get("/api/v1/users/me", headers=other).json()["data"]
        r = w.client.post(BASE, headers=other, json={"name": "Theirs", "sections": ["purchasing_summary"],
                                                     "frequency": "weekly", "weekday": 2, "hour": 7,
                                                     "user_ids": [me["id"]]})
        assert r.status_code == 201, r.text


# ── Read ─────────────────────────────────────────────────────────────────────

class TestRead:
    def test_list_is_newest_first_and_tells_who_would_be_skipped(self, w):
        first = _make(w, name="First")
        _allow(w.tid, "ex@partner.example")
        second = _make(w, name="Second", user_ids=[w.colleague["id"]], external_emails=["ex@partner.example"])
        items = w.client.get(BASE, headers=w.viewer_h)
        _err(items, 403, "role_not_permitted")
        items = w.client.get(BASE, headers=w.analyst_h).json()["data"]["items"]
        assert [i["name"] for i in items] == ["Second", "First"]
        execute("DELETE FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,))
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (w.colleague["id"],))
        got = w.client.get(f"{BASE}/{second['id']}", headers=w.analyst_h).json()["data"]
        reasons = {r["kind"]: r["skip_reason"] for r in got["recipients"]}
        assert reasons == {"user": "user_inactive", "external": "external_not_allowed"}
        assert all(r["would_send"] is False for r in got["recipients"])

    def test_an_unsubscribed_recipient_is_marked(self, w):
        d = _make(w)
        execute("UPDATE report_schedule_recipients SET unsubscribed_at = NOW() WHERE schedule_id = %s", (d["id"],))
        rec = w.client.get(f"{BASE}/{d['id']}", headers=w.analyst_h).json()["data"]["recipients"][0]
        assert rec["unsubscribed"] is True and rec["skip_reason"] == "unsubscribed" and rec["would_send"] is False

    def test_another_tenant_and_an_unknown_id_answer_not_found(self, w, make_tenant_user_headers):
        d = _make(w)
        other = make_tenant_user_headers(role="admin")
        _err(w.client.get(f"{BASE}/{d['id']}", headers=other), 404, "scheduled_report_not_found")
        _err(w.client.get(f"{BASE}/{uuid4()}", headers=w.analyst_h), 404, "scheduled_report_not_found")
        assert w.client.get(BASE, headers=other).json()["data"]["items"] == []


# ── Update ───────────────────────────────────────────────────────────────────

class TestUpdate:
    def test_timing_changes_move_the_next_run_and_are_audited_with_before_and_after(self, w):
        d = _make(w)
        before = query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],))
        r = w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h,
                           json={"name": "Renamed", "hour": 9, "weekday": 3, "sections": ["budget_vs_spend"]})
        assert r.status_code == 200, r.text
        row = query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],))
        assert row["name"] == "Renamed" and row["hour"] == 9 and row["weekday"] == 3
        assert row["cron_expr"] == "0 9 * * 3" and row["sections"] == ["budget_vs_spend"]
        assert row["next_run_at"] != before["next_run_at"] and row["updated_at"] >= before["updated_at"]
        [entry] = _audit(w.tid, "report_schedule.updated")
        assert entry["resource"] == d["id"]
        assert entry["context"]["before"]["hour"] == 6 and entry["context"]["after"]["hour"] == 9

    def test_a_rename_alone_keeps_the_next_run(self, w):
        d = _make(w)
        before = query_one("SELECT next_run_at FROM report_schedules WHERE id = %s", (d["id"],))["next_run_at"]
        w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h, json={"name": "Only a name"})
        assert query_one("SELECT next_run_at FROM report_schedules WHERE id = %s", (d["id"],))["next_run_at"] == before

    def test_switching_frequency_needs_the_new_day(self, w):
        d = _make(w)
        _err(w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h, json={"frequency": "monthly"}), 422)
        assert query_one("SELECT frequency FROM report_schedules WHERE id = %s", (d["id"],))["frequency"] == "weekly"
        r = w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h, json={"frequency": "monthly", "day_of_month": 10})
        assert r.status_code == 200
        row = query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],))
        assert row["weekday"] is None and row["day_of_month"] == 10 and row["cron_expr"] == "0 6 10 * *"
        _err(w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h, json={"weekday": 2}), 422)

    def test_replacing_recipients_keeps_the_rows_that_stay_so_an_unsubscribe_survives(self, w):
        extra = _user(w.tid, "analyst")
        d = _make(w, user_ids=[w.colleague["id"], extra["id"]])
        execute("UPDATE report_schedule_recipients SET unsubscribed_at = NOW() WHERE schedule_id = %s AND user_id = %s",
                (d["id"], w.colleague["id"]))
        third = _user(w.tid, "admin")
        r = w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h,
                           json={"user_ids": [w.colleague["id"], third["id"]]})
        assert r.status_code == 200, r.text
        rows = {r["user_id"]: r for r in _recipients(d["id"])}
        assert set(rows) == {w.colleague["id"], third["id"]}
        assert rows[w.colleague["id"]]["unsubscribed_at"] is not None

    def test_removing_every_recipient_is_refused_and_rolled_back(self, w):
        d = _make(w)
        before = _recipients(d["id"])
        _err(w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h, json={"user_ids": [], "name": "Changed"}),
             422, "scheduled_report_no_recipients")
        assert _recipients(d["id"]) == before
        assert query_one("SELECT name FROM report_schedules WHERE id = %s", (d["id"],))["name"] == "Monday digest"

    def test_a_viewer_is_refused_and_another_tenant_cannot_reach_it(self, w, make_tenant_user_headers):
        d = _make(w)
        _err(w.client.patch(f"{BASE}/{d['id']}", headers=w.viewer_h, json={"name": "x"}), 403, "role_not_permitted")
        other = make_tenant_user_headers(role="admin")
        _err(w.client.patch(f"{BASE}/{d['id']}", headers=other, json={"name": "x"}), 404, "scheduled_report_not_found")
        assert query_one("SELECT name FROM report_schedules WHERE id = %s", (d["id"],))["name"] == "Monday digest"
        assert _audit(w.tid, "report_schedule.updated") == []

    def test_a_null_name_is_refused(self, w):
        d = _make(w)
        assert w.client.patch(f"{BASE}/{d['id']}", headers=w.analyst_h, json={"name": None}).status_code == 422


# ── Delete, pause, resume ────────────────────────────────────────────────────

class TestLifecycle:
    def test_delete_removes_the_schedule_its_recipients_and_its_runs(self, w):
        d = _make(w)
        execute("INSERT INTO report_schedule_runs (tenant_id, schedule_id, period_key, due_at) "
                "VALUES (%s, %s, '2026-01-05T06:00', NOW())", (w.tid, d["id"]))
        r = w.client.delete(f"{BASE}/{d['id']}", headers=w.analyst_h)
        assert r.status_code == 200 and r.json()["data"] == {"deleted": True}
        assert _schedules(w.tid) == [] and _recipients(d["id"]) == []
        assert query("SELECT 1 FROM report_schedule_runs WHERE schedule_id = %s", (d["id"],)) == []
        [entry] = _audit(w.tid, "report_schedule.deleted")
        assert entry["resource"] == d["id"] and entry["context"]["before"]["name"] == "Monday digest"

    def test_delete_is_refused_to_a_viewer_and_unknown_to_another_tenant(self, w, make_tenant_user_headers):
        d = _make(w)
        _err(w.client.delete(f"{BASE}/{d['id']}", headers=w.viewer_h), 403)
        _err(w.client.delete(f"{BASE}/{d['id']}", headers=make_tenant_user_headers(role="admin")), 404)
        assert len(_schedules(w.tid)) == 1 and _audit(w.tid, "report_schedule.deleted") == []

    def test_pause_stamps_the_reason_once_and_keeps_the_original_on_a_repeat(self, w):
        d = _make(w)
        r = w.client.post(f"{BASE}/{d['id']}/pause", headers=w.analyst_h)
        assert r.status_code == 200 and r.json()["data"]["enabled"] is False
        row = query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],))
        assert row["enabled"] is False and row["paused_reason"] == "user" and row["paused_at"] is not None
        stamped = row["paused_at"]
        again = w.client.post(f"{BASE}/{d['id']}/pause", headers=w.analyst_h)
        assert again.status_code == 200
        assert query_one("SELECT paused_at FROM report_schedules WHERE id = %s", (d["id"],))["paused_at"] == stamped
        assert len(_audit(w.tid, "report_schedule.paused")) == 2

    def test_resume_re_anchors_from_now_and_clears_the_failures(self, w):
        d = _make(w)
        execute("""UPDATE report_schedules SET enabled = FALSE, paused_reason = 'failures', paused_at = NOW(),
                          consecutive_failures = 3, last_error = 'boom',
                          next_run_at = NOW() - INTERVAL '30 days' WHERE id = %s""", (d["id"],))
        r = w.client.post(f"{BASE}/{d['id']}/resume", headers=w.analyst_h)
        assert r.status_code == 200 and r.json()["data"]["enabled"] is True
        row = query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],))
        assert row["enabled"] is True and row["paused_reason"] is None and row["paused_at"] is None
        assert row["consecutive_failures"] == 0 and row["last_error"] is None
        assert row["next_run_at"] > datetime.now(timezone.utc)
        [entry] = _audit(w.tid, "report_schedule.resumed")
        assert entry["context"]["before"]["paused_reason"] == "failures"

    def test_resuming_a_running_schedule_changes_and_audits_nothing(self, w):
        d = _make(w)
        before = query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],))
        r = w.client.post(f"{BASE}/{d['id']}/resume", headers=w.analyst_h)
        assert r.status_code == 200
        assert query_one("SELECT * FROM report_schedules WHERE id = %s", (d["id"],)) == before
        assert _audit(w.tid, "report_schedule.resumed") == []

    def test_resuming_with_everyone_unsubscribed_is_refused(self, w):
        d = _make(w)
        w.client.post(f"{BASE}/{d['id']}/pause", headers=w.analyst_h)
        execute("UPDATE report_schedule_recipients SET unsubscribed_at = NOW() WHERE schedule_id = %s", (d["id"],))
        _err(w.client.post(f"{BASE}/{d['id']}/resume", headers=w.analyst_h), 409, "scheduled_report_no_recipients")
        assert query_one("SELECT enabled FROM report_schedules WHERE id = %s", (d["id"],))["enabled"] is False

    def test_a_viewer_can_neither_pause_nor_resume(self, w):
        d = _make(w)
        _err(w.client.post(f"{BASE}/{d['id']}/pause", headers=w.viewer_h), 403)
        assert query_one("SELECT enabled FROM report_schedules WHERE id = %s", (d["id"],))["enabled"] is True
        w.client.post(f"{BASE}/{d['id']}/pause", headers=w.analyst_h)
        _err(w.client.post(f"{BASE}/{d['id']}/resume", headers=w.viewer_h), 403)
        assert query_one("SELECT enabled FROM report_schedules WHERE id = %s", (d["id"],))["enabled"] is False

    def test_unknown_schedules_are_not_found(self, w, make_tenant_user_headers):
        d = _make(w)
        other = make_tenant_user_headers(role="admin")
        for action in ("pause", "resume"):
            _err(w.client.post(f"{BASE}/{d['id']}/{action}", headers=other), 404, "scheduled_report_not_found")
            _err(w.client.post(f"{BASE}/{uuid4()}/{action}", headers=w.analyst_h), 404, "scheduled_report_not_found")


# ── Run history ──────────────────────────────────────────────────────────────

class TestRuns:
    def _run(self, w, sid, period, status="queued", queued=1):
        return query_one(
            """INSERT INTO report_schedule_runs (tenant_id, schedule_id, period_key, due_at, status, recipients_queued,
                                                 recipients_skipped, finished_at)
               VALUES (%s, %s, %s, %s::timestamptz, %s, %s, '[{"recipient": "x", "kind": "user", "reason": "user_inactive"}]'::jsonb,
                       NOW()) RETURNING id""",
            (w.tid, sid, period, f"{period[:10]}T06:00:00+00:00", status, queued))["id"]

    def _mail(self, w, run_id, rid, status):
        execute("""INSERT INTO outbound_messages (tenant_id, channel, kind, recipient, params, dedupe_key,
                                                  next_attempt_at, expires_at, status)
                   VALUES (%s, 'email', 'scheduled_report', %s, '{}'::jsonb, %s, NOW(), NOW() + INTERVAL '1 hour', %s)""",
                (w.tid, f"{uuid4().hex[:6]}@example.com", f"report:{run_id}:{rid}", status))

    def test_history_is_newest_first_with_what_the_outbox_did_with_each_mail(self, w):
        d = _make(w)
        old = self._run(w, d["id"], "2026-01-05T06:00")
        new = self._run(w, d["id"], "2026-01-12T06:00", queued=3)
        for i, st in enumerate(("sent", "sent", "failed")):
            self._mail(w, new, f"r{i}", st)
        self._mail(w, old, "r9", "pending")
        items = w.client.get(f"{BASE}/{d['id']}/runs", headers=w.analyst_h).json()["data"]["items"]
        assert [i["id"] for i in items] == [new, old]
        assert items[0]["delivery"] == {"sent": 2, "pending": 0, "failed": 1, "abandoned": 0}
        assert items[1]["delivery"] == {"sent": 0, "pending": 1, "failed": 0, "abandoned": 0}
        assert items[0]["period"] == "2026-01-12T06:00" and items[0]["recipients_queued"] == 3
        assert items[0]["recipients_skipped"][0]["reason"] == "user_inactive"
        assert set(items[0]) == {"id", "period", "due_at", "status", "attempts", "recipients_queued",
                                 "recipients_skipped", "error", "started_at", "finished_at", "delivery"}

    def test_limit_is_bounded_and_the_schedule_must_be_the_callers(self, w, make_tenant_user_headers):
        d = _make(w)
        for i in range(3):
            self._run(w, d["id"], f"2026-02-0{i + 1}T06:00")
        got = w.client.get(f"{BASE}/{d['id']}/runs?limit=2", headers=w.analyst_h).json()["data"]["items"]
        assert len(got) == 2
        for bad in ("0", "101", "x"):
            assert w.client.get(f"{BASE}/{d['id']}/runs?limit={bad}", headers=w.analyst_h).status_code == 422
        _err(w.client.get(f"{BASE}/{d['id']}/runs", headers=make_tenant_user_headers(role="admin")), 404)
        _err(w.client.get(f"{BASE}/{d['id']}/runs", headers=w.viewer_h), 403)


# ── Preview ──────────────────────────────────────────────────────────────────

class TestPreview:
    def _counts(self, w):
        return (len(_schedules(w.tid)),
                query_one("SELECT COUNT(*) AS n FROM report_schedule_runs WHERE tenant_id = %s", (w.tid,))["n"],
                query_one("SELECT COUNT(*) AS n FROM outbound_messages WHERE tenant_id = %s", (w.tid,))["n"])

    def test_it_renders_for_the_caller_only_and_writes_nothing(self, w):
        before = self._counts(w)
        r = w.client.post(f"{BASE}/preview", headers=w.analyst_h,
                          json={"sections": ["purchasing_summary", "supplier_scorecard"], "name": "Draft"})
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["preview"] is True and d["sent"] is False
        assert d["report"]["frequency"] == "weekly" and d["report"]["schedule_name"] == "Draft"
        assert [s["code"] for s in d["report"]["sections"]] == ["purchasing_summary", "supplier_scorecard"]
        assert isinstance(d["html"], str) and "<" in d["html"]
        assert self._counts(w) == before

    def test_a_saved_schedule_is_previewed_as_it_is_stored(self, w):
        d = _make(w, name="Stored", frequency="monthly", weekday=None, day_of_month=5)
        r = w.client.post(f"{BASE}/preview", headers=w.admin_h, json={"schedule_id": d["id"]})
        assert r.status_code == 200
        assert r.json()["data"]["report"]["frequency"] == "monthly"
        assert r.json()["data"]["report"]["schedule_name"] == "Stored"

    def test_refusals(self, w, make_tenant_user_headers):
        d = _make(w)
        _err(w.client.post(f"{BASE}/preview", headers=w.viewer_h, json={"sections": ["purchasing_summary"]}), 403,
             "role_not_permitted")
        body = _err(w.client.post(f"{BASE}/preview", headers=w.analyst_h, json={}), 422)
        assert body["detail"][0]["loc"] == ["body", "sections"]
        body = _err(w.client.post(f"{BASE}/preview", headers=w.analyst_h,
                                  json={"sections": ["purchasing_summary"], "frequency": "daily"}), 422)
        assert body["detail"][0]["loc"] == ["body", "frequency"]
        _err(w.client.post(f"{BASE}/preview", headers=w.analyst_h, json={"sections": ["nope"]}), 422,
             "scheduled_report_section_unknown")
        _err(w.client.post(f"{BASE}/preview", headers=w.analyst_h, json={"sections": []}), 422)
        other = make_tenant_user_headers(role="admin")
        _err(w.client.post(f"{BASE}/preview", headers=other, json={"schedule_id": d["id"]}), 404,
             "scheduled_report_not_found")

    def test_a_caller_limited_to_some_warehouses_may_not_preview_company_figures(self, w):
        scoped = _user(w.tid, "analyst", scope=[str(uuid4())])
        from backend.auth.jwt_handler import create_access_token
        h = {"Authorization": "Bearer " + create_access_token(scoped["id"], w.tid, "analyst", email_verified=True)}
        _err(w.client.post(f"{BASE}/preview", headers=h, json={"sections": ["purchasing_summary"]}), 403,
             "warehouse_scope_company_totals")

    def test_a_builder_failure_is_a_503_not_a_500(self, w, monkeypatch):
        from backend.scheduled_reports import builder

        def boom(*a, **k):
            raise RuntimeError("builder down")

        monkeypatch.setattr(builder, "build_report", boom)
        err = _err(w.client.post(f"{BASE}/preview", headers=w.analyst_h,
                                 json={"sections": ["purchasing_summary"]}), 503, "scheduled_report_preview_unavailable")
        assert "reason" in err["error_params"]


# ── The external allow-list ──────────────────────────────────────────────────

class TestAllowList:
    URL = f"{BASE}/allowed-recipients"

    def test_an_admin_adds_an_address_normalised_and_audited(self, w):
        r = w.client.post(self.URL, headers=w.admin_h, json={"email": "  Boss@Partner.EXAMPLE "})
        assert r.status_code == 201 and r.json()["data"] == {"email": "boss@partner.example", "created": True}
        row = query_one("SELECT * FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,))
        assert row["email"] == "boss@partner.example" and row["added_by"] == w.admin["id"]
        [entry] = _audit(w.tid, "report_recipient.allowed")
        assert entry["resource"] == "boss@partner.example"

    def test_adding_it_again_is_a_200_with_no_second_row_and_no_second_audit_entry(self, w):
        w.client.post(self.URL, headers=w.admin_h, json={"email": "a@partner.example"})
        r = w.client.post(self.URL, headers=w.admin_h, json={"email": "A@partner.example"})
        assert r.status_code == 200 and r.json()["data"]["created"] is False
        assert query_one("SELECT COUNT(*) AS n FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,))["n"] == 1
        assert len(_audit(w.tid, "report_recipient.allowed")) == 1

    def test_only_an_admin_writes_and_staff_read(self, w):
        for headers in (w.analyst_h, w.viewer_h):
            _err(w.client.post(self.URL, headers=headers, json={"email": "z@partner.example"}), 403, "role_not_permitted")
        assert query("SELECT 1 FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,)) == []
        _allow(w.tid, "q@partner.example", by=w.admin["id"])
        d = w.client.get(self.URL, headers=w.analyst_h).json()["data"]
        assert d["max"] == 50 and [i["email"] for i in d["items"]] == ["q@partner.example"]
        assert set(d["items"][0]) == {"email", "added_by", "created_at"}
        _err(w.client.get(self.URL, headers=w.viewer_h), 403)

    def test_an_invalid_address_and_a_missing_one_are_refused(self, w):
        err = _err(w.client.post(self.URL, headers=w.admin_h, json={"email": "nope"}), 422,
                   "scheduled_report_external_invalid")
        assert err["error_params"] == {"email": "nope"}
        assert w.client.post(self.URL, headers=w.admin_h, json={}).status_code == 422
        assert query("SELECT 1 FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,)) == []

    def test_the_list_has_a_ceiling_but_a_known_address_never_trips_it(self, w):
        for i in range(50):
            _allow(w.tid, f"p{i}@partner.example")
        err = _err(w.client.post(self.URL, headers=w.admin_h, json={"email": "new@partner.example"}), 409,
                   "scheduled_report_allowlist_full")
        assert err["error_params"] == {"max": 50}
        assert w.client.post(self.URL, headers=w.admin_h, json={"email": "p3@partner.example"}).status_code == 200
        assert query_one("SELECT COUNT(*) AS n FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,))["n"] == 50

    def test_removing_it_is_audited_and_the_schedule_keeps_the_row_but_would_skip_it(self, w):
        _allow(w.tid, "ex@partner.example")
        d = _make(w, user_ids=[], external_emails=["ex@partner.example"])
        r = w.client.delete(f"{self.URL}/EX@partner.example", headers=w.admin_h)
        assert r.status_code == 200 and r.json()["data"] == {"removed": True}
        assert query("SELECT 1 FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,)) == []
        assert len(_recipients(d["id"])) == 1
        got = w.client.get(f"{BASE}/{d['id']}", headers=w.analyst_h).json()["data"]["recipients"][0]
        assert got["skip_reason"] == "external_not_allowed"
        [entry] = _audit(w.tid, "report_recipient.removed")
        assert entry["resource"] == "ex@partner.example"

    def test_removing_an_unknown_address_is_404_and_a_non_admin_is_refused(self, w):
        _err(w.client.delete(f"{self.URL}/ghost@partner.example", headers=w.admin_h), 404,
             "scheduled_report_allowed_recipient_not_found")
        _allow(w.tid, "keep@partner.example")
        _err(w.client.delete(f"{self.URL}/keep@partner.example", headers=w.analyst_h), 403)
        assert len(query("SELECT 1 FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,))) == 1
        assert _audit(w.tid, "report_recipient.removed") == []

    def test_the_list_is_per_tenant(self, w, make_tenant_user_headers):
        _allow(w.tid, "mine@partner.example")
        other = make_tenant_user_headers(role="admin")
        assert w.client.get(self.URL, headers=other).json()["data"]["items"] == []
        _err(w.client.delete(f"{self.URL}/mine@partner.example", headers=other), 404)
        assert len(query("SELECT 1 FROM report_external_allowlist WHERE tenant_id = %s", (w.tid,))) == 1


# ── Unsubscribe (public) ─────────────────────────────────────────────────────

class TestUnsubscribe:
    def _token(self, w, schedule, index=0):
        rid = _recipients(schedule["id"])[index]["id"]
        return rid, tokens.mint(settings.secret_key, rid)

    def test_a_get_says_what_the_link_is_for_and_changes_nothing(self, w):
        d = _make(w)
        rid, token = self._token(w, d)
        before = _recipients(d["id"])
        for _ in range(3):
            r = w.client.get(UNSUB, params={"token": token})
            assert r.status_code == 200
            assert r.json()["data"] == {"valid": True, "schedule_name": "Monday digest",
                                        "already_unsubscribed": False}
        assert _recipients(d["id"]) == before
        assert _events(w.tid, "scheduled_report.unsubscribed") == []

    def test_a_post_stops_the_sending_to_that_person_once(self, w):
        d = _make(w, user_ids=[w.colleague["id"], w.analyst["id"]])
        rid, token = self._token(w, d)
        r = w.client.post(UNSUB, json={"token": token})
        assert r.status_code == 200
        assert r.json()["data"] == {"unsubscribed": True, "already": False, "schedule_name": "Monday digest"}
        row = query_one("SELECT unsubscribed_at FROM report_schedule_recipients WHERE id = %s", (rid,))
        assert row["unsubscribed_at"] is not None
        [ev] = _events(w.tid, "scheduled_report.unsubscribed")
        assert ev["resource"] == d["id"] and ev["user_id"] == "system"
        assert ev["context"]["schedule_name"] == "Monday digest" and ev["context"]["email"]
        # still running: somebody is left
        assert query_one("SELECT enabled FROM report_schedules WHERE id = %s", (d["id"],))["enabled"] is True
        stamped = row["unsubscribed_at"]
        again = w.client.post(UNSUB, json={"token": token}).json()["data"]
        assert again["already"] is True and again["unsubscribed"] is True
        assert query_one("SELECT unsubscribed_at FROM report_schedule_recipients WHERE id = %s", (rid,))[
            "unsubscribed_at"] == stamped
        assert len(_events(w.tid, "scheduled_report.unsubscribed")) == 1
        info = w.client.get(UNSUB, params={"token": token}).json()["data"]
        assert info["already_unsubscribed"] is True

    def test_the_last_recipient_pauses_the_schedule_out_loud(self, w):
        d = _make(w)
        rid, token = self._token(w, d)
        w.client.post(UNSUB, json={"token": token})
        row = query_one("SELECT enabled, paused_reason, paused_at FROM report_schedules WHERE id = %s", (d["id"],))
        assert row["enabled"] is False and row["paused_reason"] == "no_recipients" and row["paused_at"]
        [ev] = _events(w.tid, "scheduled_report.auto_paused")
        assert ev["context"]["reason"] == "report_no_recipients" and ev["context"]["schedule_name"] == "Monday digest"
        assert ev["context"]["severity"] == "warning"

    def test_an_external_recipient_is_named_by_its_address(self, w):
        _allow(w.tid, "ext@partner.example")
        d = _make(w, user_ids=[], external_emails=["ext@partner.example"])
        rid, token = self._token(w, d)
        w.client.post(UNSUB, json={"token": token})
        [ev] = _events(w.tid, "scheduled_report.unsubscribed")
        assert ev["context"]["email"] == "ext@partner.example"

    def test_a_forged_or_missing_token_is_a_400_and_changes_nothing(self, w):
        d = _make(w)
        rid, token = self._token(w, d)
        forged = tokens.mint("another-installation-secret", rid)
        for bad in (forged, "", "no-dot", f"{rid}.", f".{token.split('.')[1]}", token + "x"):
            r = w.client.post(UNSUB, json={"token": bad})
            _err(r, 400, "report_unsubscribe_link_invalid")
            _err(w.client.get(UNSUB, params={"token": bad}), 400, "report_unsubscribe_link_invalid")
        _err(w.client.get(UNSUB), 400, "report_unsubscribe_link_invalid")
        assert _recipients(d["id"])[0]["unsubscribed_at"] is None
        assert _events(w.tid, "scheduled_report.unsubscribed") == []
        assert w.client.post(UNSUB, json={}).status_code == 422

    def test_a_validly_signed_link_for_a_deleted_schedule_answers_already_done(self, w):
        d = _make(w)
        rid, token = self._token(w, d)
        w.client.delete(f"{BASE}/{d['id']}", headers=w.analyst_h)
        assert w.client.get(UNSUB, params={"token": token}).json()["data"] == {
            "valid": True, "schedule_name": None, "already_unsubscribed": True}
        assert w.client.post(UNSUB, json={"token": token}).json()["data"] == {
            "unsubscribed": True, "already": True, "schedule_name": None}
