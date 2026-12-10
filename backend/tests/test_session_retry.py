"""POST /sessions/{id}/retry: a FAILED run goes back in the queue as it was.

What has to be true:

1. A viewer is refused and nothing moves.
2. An analyst's retry moves the session FAILED -> QUEUED, inserts exactly one
   QUEUED job for it, points `last_job_id` at that job, and is audited.
3. It touches nothing else: the session's own configuration is unchanged and no
   sibling session is minted (that is what `/train` would do — it re-plans the
   family).
4. Any status other than FAILED (and an archived FAILED run) answers 409
   `session_not_retryable` with no job created; another tenant's session is a
   404 and stays as it was.
5. The same guards as a launch: the daily training ceiling and the data gate
   refuse it with the session still FAILED and no job created. A failed
   sibling, whose job the ceiling never counts, is not refused by it.

State is read straight from the database. `testing_mode` is on in the local
.env and bypasses every ceiling, so the ceiling tests turn it off themselves.
"""
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute, query, query_one
from backend.sessions import service as session_svc

pytestmark = pytest.mark.integration


def _failed_session(tenant_id: str, *, status: str = "FAILED", head: bool = True) -> str:
    sid = session_svc.create_session(tenant_id, "u", f"retry-{uuid4().hex[:6]}")["id"]
    session_store.set_field(tenant_id, sid, "models_cfg", {"models": ["ets"]})
    session_store.set_field(tenant_id, sid, "granularity_cfg",
                            {"strategy": "aggregate", "target_freq": "W-MON"})
    family = "id" if head else "%s"
    params = (sid, tenant_id) if head else (f"fam-{uuid4().hex[:8]}", sid, tenant_id)
    execute(f"UPDATE sessions SET family_id = {family}, granularity = 'weekly' "
            "WHERE id = %s AND tenant_id = %s", params)
    # The run that failed: started, then died with a reason.
    jid = f"job_{uuid4().hex[:12]}"
    execute(
        """INSERT INTO jobs (id, tenant_id, session_id, created_by, status, created_at,
                             started_at, error, progress)
           VALUES (%s, %s, %s, 'u', 'FAILED', NOW() - INTERVAL '2 days',
                   NOW() - INTERVAL '2 days', 'worker crashed', '{}')""",
        (jid, tenant_id, sid),
    )
    execute("UPDATE sessions SET last_job_id = %s WHERE id = %s", (jid, sid))
    session_svc.force_status(tenant_id, sid, status)
    return sid


def _state(tenant_id: str, sid: str) -> dict:
    row = query_one("SELECT status, last_job_id FROM sessions WHERE id = %s AND tenant_id = %s",
                    (sid, tenant_id))
    jobs = query("SELECT id, status FROM jobs WHERE tenant_id = %s AND session_id = %s "
                 "ORDER BY created_at", (tenant_id, sid))
    return {"status": row["status"], "last_job_id": row["last_job_id"],
            "jobs": [(j["id"], j["status"]) for j in jobs]}


def _session_count(tenant_id: str) -> int:
    return query_one("SELECT COUNT(*) AS c FROM sessions WHERE tenant_id = %s",
                     (tenant_id,))["c"]


def _spend_todays_training(tenant_id: str) -> None:
    """Today's one training (free tier) is already used by another run."""
    other = session_svc.create_session(tenant_id, "u", "today")["id"]
    execute("UPDATE sessions SET family_id = id WHERE id = %s", (other,))
    now = datetime.now(timezone.utc)
    execute(
        """INSERT INTO jobs (id, tenant_id, session_id, created_by, status, created_at,
                             started_at, progress)
           VALUES (%s, %s, %s, 'u', 'COMPLETED', %s, %s, '{}')""",
        (f"job_{uuid4().hex[:12]}", tenant_id, other, now, now),
    )


def test_a_viewer_is_refused_and_nothing_moves(client, test_tenant, viewer_headers):
    t = test_tenant["id"]
    sid = _failed_session(t)
    before = _state(t, sid)
    assert before["status"] == "FAILED" and len(before["jobs"]) == 1

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=viewer_headers)

    assert r.status_code == 403
    assert _state(t, sid) == before


def test_an_analyst_requeues_the_same_session_with_its_configuration(
    client, test_tenant, analyst_headers, analyst_user,
):
    t = test_tenant["id"]
    sid = _failed_session(t)
    old_job = _state(t, sid)["last_job_id"]
    cfg_before = query_one("SELECT * FROM session_configs WHERE session_id = %s", (sid,))
    sessions_before = _session_count(t)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 202, r.text
    body = r.json()["data"]
    assert body["status"] == "QUEUED" and body["session_id"] == sid
    new_job = body["job_id"]
    after = _state(t, sid)
    assert after["status"] == "QUEUED"
    assert after["last_job_id"] == new_job != old_job
    assert after["jobs"] == [(old_job, "FAILED"), (new_job, "QUEUED")]
    created_by = query_one("SELECT created_by FROM jobs WHERE id = %s", (new_job,))["created_by"]
    assert created_by == analyst_user["user"]["id"]
    # Its own configuration, untouched: not re-planned into the daily base.
    assert query_one("SELECT * FROM session_configs WHERE session_id = %s", (sid,)) == cfg_before
    assert query_one("SELECT granularity FROM sessions WHERE id = %s", (sid,))["granularity"] == "weekly"
    # No sibling minted.
    assert _session_count(t) == sessions_before
    # Audited, naming who and which session.
    audit = query("SELECT user_id, resource FROM activity_logs WHERE tenant_id = %s "
                  "AND action = 'audit.session.training_retried'", (t,))
    assert [(a["user_id"], a["resource"]) for a in audit] == [(analyst_user["user"]["id"], sid)]


@pytest.mark.parametrize("status", ["COMPLETED", "QUEUED", "RUNNING", "CANCELLED", "MODELS_CONFIGURED"])
def test_any_other_status_is_a_409_and_nothing_moves(client, test_tenant, analyst_headers, status):
    t = test_tenant["id"]
    sid = _failed_session(t, status=status)
    before = _state(t, sid)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 409
    assert r.json()["error_code"] == "session_not_retryable"
    assert r.json()["error_params"]["status"] == status
    assert _state(t, sid) == before


def test_an_archived_failed_run_is_a_409_and_nothing_moves(client, test_tenant, analyst_headers):
    t = test_tenant["id"]
    sid = _failed_session(t)
    session_svc.archive_session(t, sid, "u")
    before = _state(t, sid)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 409 and r.json()["error_code"] == "session_not_retryable"
    assert _state(t, sid) == before
    assert query_one("SELECT archived_at FROM sessions WHERE id = %s", (sid,))["archived_at"]


def test_another_tenants_session_is_a_404_and_nothing_moves(
    client, analyst_headers, make_tenant_user_headers,
):
    _, other = make_tenant_user_headers(role="analyst", return_tenant_id=True)
    sid = _failed_session(other)
    before = _state(other, sid)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 404
    assert r.json()["error_code"] == "session_not_found"
    assert _state(other, sid) == before


def test_the_daily_training_ceiling_refuses_it_and_nothing_moves(
    client, test_tenant, analyst_headers, monkeypatch,
):
    monkeypatch.setattr("backend.config.settings.testing_mode", False)
    t = test_tenant["id"]
    execute("UPDATE tenants SET tier = 'free' WHERE id = %s", (t,))   # 1 a day
    _spend_todays_training(t)
    sid = _failed_session(t)
    before = _state(t, sid)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "PLAN_LIMIT_REACHED"
    assert r.json()["detail"]["limit"] == "max_trainings_per_day"
    assert _state(t, sid) == before

    # The same retry goes through once the plan allows more.
    execute("UPDATE tenants SET tier = 'paid' WHERE id = %s", (t,))
    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)
    assert r.status_code == 202, r.text
    assert _state(t, sid)["status"] == "QUEUED"


def test_a_failed_sibling_is_not_refused_by_a_ceiling_it_does_not_consume(
    client, test_tenant, analyst_headers, monkeypatch,
):
    """`daily_cap` counts only the head of a family; a sibling's job is never a
    training of the day, so a spent ceiling does not block re-running it."""
    from backend.training import daily_cap
    monkeypatch.setattr("backend.config.settings.testing_mode", False)
    t = test_tenant["id"]
    execute("UPDATE tenants SET tier = 'free' WHERE id = %s", (t,))
    _spend_todays_training(t)
    sid = _failed_session(t, head=False)
    used_before = daily_cap.count_trainings_today(t)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 202, r.text
    assert _state(t, sid)["status"] == "QUEUED"
    assert daily_cap.count_trainings_today(t) == used_before


def test_the_data_gate_refuses_it_and_nothing_moves(
    client, test_tenant, analyst_headers, monkeypatch,
):
    from backend.errors import AppError

    def blocked(tenant_id, session_id):
        raise AppError("training_blocked_unresolved", "blocked", status_code=422,
                       params={"issues": "duplicates", "count": 1})

    monkeypatch.setattr("backend.sessions.data_gate.enforce", blocked)
    t = test_tenant["id"]
    sid = _failed_session(t)
    before = _state(t, sid)

    r = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert r.status_code == 422 and r.json()["error_code"] == "training_blocked_unresolved"
    assert _state(t, sid) == before
    blocked_events = query("SELECT resource FROM activity_logs WHERE tenant_id = %s "
                           "AND action = 'training.blocked'", (t,))
    assert [e["resource"] for e in blocked_events] == [sid]


def test_two_retries_of_one_run_queue_one_job(client, test_tenant, analyst_headers):
    t = test_tenant["id"]
    sid = _failed_session(t)

    first = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)
    second = client.post(f"/api/v1/sessions/{sid}/retry", headers=analyst_headers)

    assert first.status_code == 202
    assert second.status_code == 409 and second.json()["error_params"]["status"] == "QUEUED"
    assert [s for _, s in _state(t, sid)["jobs"]] == ["FAILED", "QUEUED"]


def test_a_lost_race_rolls_back_the_claim_and_creates_no_job(test_tenant):
    """The read said FAILED, but by the time the claim runs somebody archived
    it: the conditional UPDATE refuses, and the job insert never happens."""
    from backend.errors import AppError
    from backend.sessions import family_service as fam

    t = test_tenant["id"]
    sid = _failed_session(t)
    before = _state(t, sid)
    session_svc.archive_session(t, sid, "u")

    with pytest.raises(AppError) as exc:
        fam._enqueue(t, sid, "u", retry_failed=True)

    assert exc.value.code == "session_not_retryable"
    assert _state(t, sid) == before
