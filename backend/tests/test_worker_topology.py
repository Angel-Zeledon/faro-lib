"""Split-deployment topology: which loops an instance runs, and whose
orphaned jobs it may recover.

Two invariants protect a deployment with a separate worker container:
  1. WORKER_ENABLED / SCHEDULER_ENABLED decide which components start() launches,
     so the API can run with none and a scaled-out extra worker can run the
     claim loop without duplicating the daily-email cron loops.
  2. Orphan recovery is scoped to the recovering instance's worker_id (plus
     legacy NULL rows): a restart of worker A must never fail a job worker B
     is actively training — and an API redeploy must not fail either's.
"""

from uuid import uuid4

from backend.config import settings
from backend.db.connection import execute, query_one
from backend.sessions import service as session_svc
from backend.training.job_service import create_job
from backend.workers import worker


def _running_job(tid: str, uid: str, worker_id, name: str) -> tuple[str, str]:
    """A job in RUNNING state claimed by `worker_id` (None = legacy row)."""
    s = session_svc.create_session(tid, uid, name)
    job_id = create_job(tid, s["id"], uid)["id"]
    execute(
        "UPDATE jobs SET status = 'RUNNING', started_at = NOW(), worker_id = %s WHERE id = %s",
        (worker_id, job_id),
    )
    return job_id, s["id"]


class TestEnabledComponents:

    def test_both_enabled_runs_everything(self, monkeypatch):
        monkeypatch.setattr(settings, "worker_enabled", True)
        monkeypatch.setattr(settings, "scheduler_enabled", True)
        assert worker.enabled_components() == [
            "job-worker", "inventory-sync", "file-drop", "sales-sync", "commerce-sync", "accounting-sync",
            "contract-load",
            "job-scheduler", "inventory-alerts",
            "overstock-snapshot", "operator-digest", "trial-reaper", "billing-sweep",
            "webhook-deliveries", "outbox-drain", "audit-stream", "report-scheduler",
        ]

    def test_api_only_instance_runs_nothing(self, monkeypatch):
        monkeypatch.setattr(settings, "worker_enabled", False)
        monkeypatch.setattr(settings, "scheduler_enabled", False)
        assert worker.enabled_components() == []

    def test_scaled_out_extra_worker_claims_but_never_schedules(self, monkeypatch):
        # The config that prevents duplicate daily emails on a second worker.
        monkeypatch.setattr(settings, "worker_enabled", True)
        monkeypatch.setattr(settings, "scheduler_enabled", False)
        components = worker.enabled_components()
        # The inventory sync is a lease-based claim loop too: safe on N workers.
        assert components == ["job-worker", "inventory-sync", "file-drop", "sales-sync", "commerce-sync",
                              "accounting-sync", "contract-load"]

    def test_scheduler_only_instance_has_no_claim_loop(self, monkeypatch):
        monkeypatch.setattr(settings, "worker_enabled", False)
        monkeypatch.setattr(settings, "scheduler_enabled", True)
        components = worker.enabled_components()
        assert "job-worker" not in components
        assert "inventory-sync" not in components
        assert "inventory-alerts" in components


class TestWorkerId:

    def test_env_override_wins(self, monkeypatch):
        monkeypatch.setattr(settings, "worker_id", "worker-7")
        assert worker.worker_id() == "worker-7"

    def test_blank_falls_back_to_hostname(self, monkeypatch):
        import socket
        monkeypatch.setattr(settings, "worker_id", "   ")
        assert worker.worker_id() == socket.gethostname()


class TestOrphanRecoveryScope:

    def test_recovers_own_and_legacy_jobs_but_never_a_siblings(
        self, monkeypatch, client, test_tenant, registered_user,
    ):
        tid, uid = test_tenant["id"], registered_user["user"]["id"]
        mine_wid = f"w-mine-{uuid4().hex[:8]}"
        sibling_wid = f"w-sibling-{uuid4().hex[:8]}"

        mine_job, mine_session = _running_job(tid, uid, mine_wid, "orphan-mine")
        sibling_job, sibling_session = _running_job(tid, uid, sibling_wid, "orphan-sibling")
        legacy_job, _ = _running_job(tid, uid, None, "orphan-legacy")

        monkeypatch.setattr(settings, "worker_id", mine_wid)
        recovered = worker.recover_orphaned_jobs()
        assert recovered >= 2  # mine + legacy (parallel tests may add NULL rows)

        mine = query_one("SELECT status, error, completed_at FROM jobs WHERE id = %s", (mine_job,))
        assert mine["status"] == "FAILED"
        # A code, not a sentence: the screens render `errors.training.worker_restarted`.
        assert mine["error"] == "worker_restarted"
        assert mine["completed_at"] is not None

        legacy = query_one("SELECT status FROM jobs WHERE id = %s", (legacy_job,))
        assert legacy["status"] == "FAILED"

        # The invariant that makes multi-worker safe: the sibling's live job
        # is untouched — still RUNNING, no error, still owned by the sibling.
        sibling = query_one(
            "SELECT status, error, worker_id FROM jobs WHERE id = %s", (sibling_job,))
        assert sibling["status"] == "RUNNING"
        assert sibling["error"] is None
        assert sibling["worker_id"] == sibling_wid

        # Session state follows its job's fate.
        mine_sess = query_one("SELECT status FROM sessions WHERE id = %s", (mine_session,))
        assert mine_sess["status"] == "FAILED"
        sibling_sess = query_one("SELECT status FROM sessions WHERE id = %s", (sibling_session,))
        assert sibling_sess["status"] != "FAILED"


class TestWorkerOpensItsOwnPool:
    """The dedicated worker container is a SECOND process: it reaches the
    database only if it opens a pool itself.

    This is not theory. Running the production image with
    `python -m backend.workers` against a healthy database logged
    "Waiting for database (n/60): DB pool not initialized" sixty times and
    exited 1 — a restart loop in which training never runs and the 08:00
    alerts never fire, next to an API that answers /health perfectly.
    """

    def test_wait_for_db_opens_a_pool_when_the_process_has_none(self, monkeypatch):
        from backend.db import connection
        from backend.workers.__main__ import _wait_for_db

        original = connection._pool
        # Exactly the state a freshly-exec'd worker process starts in.
        monkeypatch.setattr(connection, "_pool", None)
        assert not connection.pool_is_initialized()

        try:
            _wait_for_db()

            assert connection.pool_is_initialized(), (
                "_wait_for_db returned without opening a pool; the worker "
                "process would burn its 60 attempts and exit(1)"
            )
            # And the pool it opened actually reaches the database.
            assert connection.query_one("SELECT 1 AS ok")["ok"] == 1
        finally:
            opened = connection._pool
            if opened is not None and opened is not original:
                opened.closeall()
            connection._pool = original


class TestJobsOfSilentWorkers:
    """A worker that is gone for good leaves its RUNNING job to nobody.

    Seen in production on 2026-12-07: `worker-extra` has no fixed WORKER_ID, so
    its id is the container's hostname and changes on every recreate. A deploy
    recreated it mid-training and its job stayed RUNNING with an owner that
    would never come back: the session read "training" forever and the trial's
    one-job ceiling refused every new run. Each worker now beats under its own
    id; a RUNNING job whose owner has been silent past the limit is failed,
    and a young job (its owner may not have beaten yet) is left alone.
    """

    def _beat_row(self, wid: str, minutes_ago: int) -> None:
        execute(
            "INSERT INTO system_loop_runs (loop, last_boundary, last_run_at, last_status) "
            "VALUES (%s, NOW() - %s * INTERVAL '1 minute', NOW() - %s * INTERVAL '1 minute', %s) "
            "ON CONFLICT (loop) DO UPDATE SET last_run_at = EXCLUDED.last_run_at, "
            "last_boundary = EXCLUDED.last_boundary",
            (f"{worker.loop_state.WORKER_HEARTBEAT}:{wid}", minutes_ago, minutes_ago, wid),
        )

    def _age(self, job_id: str, minutes: int) -> None:
        execute("UPDATE jobs SET started_at = NOW() - %s * INTERVAL '1 minute' WHERE id = %s",
                (minutes, job_id))

    def test_a_vanished_or_silent_owner_loses_its_job_a_live_one_keeps_it(
        self, monkeypatch, client, test_tenant, registered_user,
    ):
        tid, uid = test_tenant["id"], registered_user["user"]["id"]
        me, gone, silent, alive, young = (f"w-{k}-{uuid4().hex[:8]}"
                                          for k in ("me", "gone", "silent", "alive", "young"))
        gone_job, gone_sess = _running_job(tid, uid, gone, "silent-gone")
        silent_job, _ = _running_job(tid, uid, silent, "silent-stale")
        alive_job, alive_sess = _running_job(tid, uid, alive, "silent-alive")
        young_job, _ = _running_job(tid, uid, young, "silent-young")
        for j in (gone_job, silent_job, alive_job):
            self._age(j, 60)
        self._beat_row(silent, 30)      # beat once, long ago
        self._beat_row(alive, 0)        # beating right now, an hour into a long run

        monkeypatch.setattr(settings, "worker_id", me)
        assert worker.recover_jobs_of_silent_workers() >= 2

        for j in (gone_job, silent_job):
            row = query_one("SELECT status, error, completed_at FROM jobs WHERE id = %s", (j,))
            assert (row["status"], row["error"]) == ("FAILED", "worker_restarted")
            assert row["completed_at"] is not None
        assert query_one("SELECT status FROM sessions WHERE id = %s", (gone_sess,))["status"] == "FAILED"

        alive_row = query_one("SELECT status, error FROM jobs WHERE id = %s", (alive_job,))
        assert (alive_row["status"], alive_row["error"]) == ("RUNNING", None)
        assert query_one("SELECT status FROM sessions WHERE id = %s", (alive_sess,))["status"] != "FAILED"
        assert query_one("SELECT status FROM jobs WHERE id = %s", (young_job,))["status"] == "RUNNING"

    def test_the_claim_loop_beat_is_recorded_under_the_workers_own_id(self, monkeypatch):
        wid = f"w-beat-{uuid4().hex[:8]}"
        monkeypatch.setattr(worker.loop_state, "_last_beat_monotonic", -1e9)
        worker.loop_state.beat(wid)
        row = query_one("SELECT last_run_at FROM system_loop_runs WHERE loop = %s",
                        (f"{worker.loop_state.WORKER_HEARTBEAT}:{wid}",))
        assert row is not None and row["last_run_at"] is not None
