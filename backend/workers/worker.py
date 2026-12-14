"""
Background worker loop — polls the job queue and executes training jobs
in a thread pool so they don't block the FastAPI event loop.
"""

import asyncio
import logging
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from croniter import croniter

from backend.config import settings
from backend.db.connection import execute, query, query_one
from backend.training import queue as job_queue
from backend.workers import loop_state
from backend.workers.runner import run_training_job

log = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(
    max_workers=settings.max_concurrent_jobs,
    thread_name_prefix="forecast-worker",
)
_running_jobs: set[str] = set()


def worker_id() -> str:
    """This instance's identity for job claiming and orphan recovery.

    WORKER_ID env when set (give long-lived workers a fixed one, so recovery
    still recognizes their orphans after the container is recreated);
    otherwise the host/container name.
    """
    return settings.worker_id.strip() or socket.gethostname()


def recover_orphaned_jobs() -> int:
    """Fail RUNNING jobs that THIS worker abandoned in a crash/restart.

    Runs at worker startup, not API startup: in a split deployment an API
    redeploy must not kill jobs a healthy worker is actively training. Scoped
    to this instance's worker_id — plus legacy NULL rows claimed before ids
    were recorded — so one worker's restart never fails a sibling's live job.

    Returns the number of jobs recovered.
    """
    from backend.sessions.service import force_status

    stuck = query(
        "SELECT id, tenant_id, session_id FROM jobs "
        "WHERE status = 'RUNNING' AND (worker_id = %s OR worker_id IS NULL)",
        (worker_id(),),
    )
    for job in stuck:
        execute(
            "UPDATE jobs SET status = 'FAILED', completed_at = NOW(), error = %s WHERE id = %s",
            ("worker_restarted", job["id"]),
        )
        # The job row is FAILED at this point either way. If the SESSION cannot
        # follow, the user is left with a session that says it is still training
        # and a worker that will never touch it again — and the line below used
        # to claim "Recovered" regardless, so the log agreed with the screen and
        # both were wrong. Same shape as the cancel path in api/v1/training.py.
        try:
            force_status(job["tenant_id"], job["session_id"], "FAILED")
            log.warning("Recovered stuck job %s for session %s → FAILED",
                        job["id"], job["session_id"])
        except Exception as exc:
            log.error(
                "Stuck job %s marked FAILED but session %s could NOT be moved off "
                "RUNNING — it will look like it is still training: %s",
                job["id"], job["session_id"], exc,
            )

    if stuck:
        log.info(f"Recovered {len(stuck)} stuck RUNNING job(s) on worker startup")
    return len(stuck)


# A worker beats every 30 s from its claim loop, which keeps polling while a
# job trains in the pool. Ten minutes of silence is a worker that is gone, not
# a busy one; the same span is the grace a freshly claimed job gets.
SILENT_WORKER_SECONDS = 600
_SILENT_SWEEP_EVERY_SECONDS = 300.0
_last_silent_sweep = -_SILENT_SWEEP_EVERY_SECONDS


def recover_jobs_of_silent_workers() -> int:
    """Fail RUNNING jobs whose owner has stopped beating.

    `recover_orphaned_jobs` only sees jobs under THIS instance's id. A worker
    without a fixed WORKER_ID is named after its container, which changes on
    every recreate (`worker-extra` on 2026-12-07), and a worker that dies and
    is never restarted recovers nothing at all: either way its job stays
    RUNNING for good, the session reads "training" and the tenant's job
    ceiling refuses the next run. A job is failed here only when it is older
    than the silence limit AND its owner's own heartbeat is missing or older
    than that limit, so a live sibling's long run is never touched.
    """
    from backend.sessions.service import force_status

    stuck = query(
        """SELECT j.id, j.tenant_id, j.session_id, j.worker_id FROM jobs j
           WHERE j.status = 'RUNNING' AND j.worker_id IS NOT NULL AND j.worker_id <> %s
             AND j.started_at < NOW() - %s * INTERVAL '1 second'
             AND NOT EXISTS (
                 SELECT 1 FROM system_loop_runs h
                  WHERE h.loop = %s || ':' || j.worker_id
                    AND h.last_run_at > NOW() - %s * INTERVAL '1 second')""",
        (worker_id(), SILENT_WORKER_SECONDS, loop_state.WORKER_HEARTBEAT, SILENT_WORKER_SECONDS),
    )
    recovered = 0
    for job in stuck:
        # Conditional: the owner may have finished it a moment ago.
        changed = query_one(
            "UPDATE jobs SET status = 'FAILED', completed_at = NOW(), error = %s "
            "WHERE id = %s AND status = 'RUNNING' RETURNING id",
            ("worker_restarted", job["id"]),
        )
        if not changed:
            continue
        recovered += 1
        try:
            force_status(job["tenant_id"], job["session_id"], "FAILED")
            log.warning("Recovered job %s of silent worker %s (session %s) → FAILED",
                        job["id"], job["worker_id"], job["session_id"])
        except Exception as exc:
            log.error(
                "Job %s of silent worker %s marked FAILED but session %s could NOT be "
                "moved off RUNNING: %s", job["id"], job["worker_id"], job["session_id"], exc,
            )
    return recovered


def _sweep_silent_workers() -> None:
    """Throttled call from the claim loop. Never raises."""
    global _last_silent_sweep
    now = time.monotonic()
    if now - _last_silent_sweep < _SILENT_SWEEP_EVERY_SECONDS:
        return
    _last_silent_sweep = now
    try:
        recover_jobs_of_silent_workers()
    except Exception as e:  # noqa: BLE001 - recovery must not stop the claim loop
        log.error(f"Silent-worker recovery failed (continuing): {e}", exc_info=True)


def _tenant_at_concurrent_job_limit(tenant_id: str) -> bool:
    """True when the tenant already has as many RUNNING jobs as its plan (or
    per-tenant quota override) allows — its next QUEUED job must wait, while
    other tenants' jobs keep flowing. None means unlimited. Testing mode
    disables the check, mirroring entitlements.service.enforce_limit. The
    process-wide settings.max_concurrent_jobs cap still applies on top (the
    dequeue loop only runs below it)."""
    if settings.testing_mode:
        return False
    from backend.entitlements.service import tenant_limits
    from backend.tenants.service import get_tenant
    tenant = get_tenant(tenant_id)
    if not tenant:
        return False
    max_jobs = tenant_limits(tenant)["max_concurrent_jobs"]
    if max_jobs is None:
        return False
    row = query_one(
        "SELECT COUNT(*) AS cnt FROM jobs WHERE tenant_id = %s AND status = 'RUNNING'",
        (tenant_id,),
    )
    running = row["cnt"] if row else 0
    return running >= max_jobs


def _execute(tenant_id: str, session_id: str, job_id: str) -> None:
    _running_jobs.add(job_id)
    try:
        run_training_job(tenant_id, session_id, job_id)
    except Exception as e:
        log.error(f"Unhandled exception in job {job_id}: {e}", exc_info=True)
    finally:
        _running_jobs.discard(job_id)


async def _loop() -> None:
    log.info(f"Worker {worker_id()} started (max_concurrent={settings.max_concurrent_jobs})")
    consecutive_errors = 0
    while True:
        try:
            loop_state.beat(worker_id())
            _sweep_silent_workers()
            if len(_running_jobs) < settings.max_concurrent_jobs:
                # One statement takes the job and marks it RUNNING. The old
                # dequeue -> get_job -> mark_running sequence let two workers
                # both see the same QUEUED row and both dispatch it.
                item = job_queue.claim(
                    worker_id(), is_tenant_blocked=_tenant_at_concurrent_job_limit)
                if item:
                    job_id = item["job_id"]
                    session_id = item["session_id"]
                    log.info(f"Dispatching job={job_id} session={session_id}")
                    _executor.submit(_execute, item["tenant_id"], session_id, job_id)
            consecutive_errors = 0
        except Exception as e:
            consecutive_errors += 1
            backoff = min(consecutive_errors * settings.worker_poll_interval_seconds, 30)
            log.error(f"Worker loop error (attempt {consecutive_errors}): {e}", exc_info=True)
            await asyncio.sleep(backoff)
            continue
        await asyncio.sleep(settings.worker_poll_interval_seconds)


_SCHEDULER_POLL_SECONDS = 60
_SCHEDULER_ERROR_MAX_CHARS = 500
_SCHEDULER_RETRY_AFTER_SECONDS = 3600


def _next_cron_run(cron_expr: str, now: datetime,
                   tenant_id: str | None = None) -> datetime:
    """Next occurrence of `cron_expr` strictly after `now`, in the tenant's clock.

    The RESULT is a UTC instant either way — `next_run` is compared against
    `now()` and must stay comparable. What the timezone decides is which wall
    clock "0 6 * * 1" refers to: the frequency picker calls it "cada lunes a las
    6am", so it has to mean 6am where the company is. Rescheduling here in UTC
    while the API computed the first run in local time would have quietly undone
    the fix on the very first firing.

    Falls back to a fixed retry delay when the expression itself is
    unparseable — an invalid cron must not leave `next_run` in the past, which
    would turn the scheduler poll into a hot loop retrying every 60 s forever.
    """
    try:
        base = now
        if tenant_id:
            from backend.api.v1.timezone import zoneinfo_of
            base = now.astimezone(zoneinfo_of(tenant_id))
        nxt = croniter(cron_expr, base).get_next(datetime)
        if nxt.tzinfo is None:
            nxt = nxt.replace(tzinfo=base.tzinfo)
        return nxt.astimezone(timezone.utc)
    except Exception:
        return now + timedelta(seconds=_SCHEDULER_RETRY_AFTER_SECONDS)


def _record_schedule_failure(sched_id: str, cron_expr: str, now: datetime, error: str,
                             tenant_id: str | None = None) -> None:
    """Persist why a scheduled trigger failed and move `next_run` forward.

    Without a stored error a schedule that has been failing for weeks is
    indistinguishable from a healthy one, because the only trace was a log line. Advancing `next_run`
    is part of the same fix — a failed trigger used to leave `next_run` in the
    past, so the scheduler re-attempted (and re-failed) every poll.
    """
    try:
        execute(
            "UPDATE scheduled_jobs SET last_error = %s, last_error_at = NOW(), next_run = %s "
            "WHERE id = %s",
            (error[:_SCHEDULER_ERROR_MAX_CHARS],
             _next_cron_run(cron_expr, now, tenant_id), sched_id),
        )
    except Exception as e:
        log.error("Could not record failure for scheduled job %s: %s", sched_id, e, exc_info=True)


def _run_due_scheduled_jobs(now: datetime) -> int:
    """Trigger every enabled schedule whose `next_run` has passed.

    Returns the number of schedules successfully triggered. Extracted from the
    loop so it can be exercised directly by tests without sleeping.
    """
    due = query(
        "SELECT id, tenant_id, session_id, cron_expr FROM scheduled_jobs "
        "WHERE enabled = true AND next_run <= %s",
        (now,),
    )
    triggered = 0
    for job in due:
        sched_id   = job["id"]
        tenant_id  = job["tenant_id"]
        session_id = job["session_id"]
        cron_expr  = job["cron_expr"]
        try:
            # NOT `create_job(tenant_id, session_id)`. That trained the session
            # the whole app was reading, validated nothing, and had no dedupe —
            # an engine error at 3 a.m. marked the serving session FAILED and
            # /hoy, the semáforo and the digest went quiet (stability 11.6).
            # Each run now trains a NEW session built from this one, and only
            # replaces what the buyer reads once it succeeds.
            from backend.sessions import retrain_service
            retrain_service.launch_scheduled_retrain(tenant_id, sched_id, session_id)
            nxt = _next_cron_run(cron_expr, now, tenant_id)
            execute(
                "UPDATE scheduled_jobs SET next_run = %s, last_run = %s, "
                "last_error = NULL, last_error_at = NULL WHERE id = %s",
                (nxt, now, sched_id),
            )
            triggered += 1
            log.info(f"Scheduled job triggered: session={session_id} next={nxt.isoformat()}")
        except Exception as e:
            log.error(f"Failed to trigger scheduled job {sched_id}: {e}", exc_info=True)
            _record_schedule_failure(sched_id, cron_expr, now, str(e), tenant_id)
    return triggered


def _scheduler_loop() -> None:
    log.info("Scheduler loop started")
    while True:
        try:
            _run_due_scheduled_jobs(datetime.now(timezone.utc))
        except Exception as e:
            log.error(f"Scheduler loop error: {e}", exc_info=True)
        time.sleep(_SCHEDULER_POLL_SECONDS)


_DAILY_LOOP_RETRY_SECONDS = 3600


def _previous_daily_run(now: datetime, hour: int) -> datetime:
    """The most recent `hour`:00:00 UTC boundary at or before `now`.

    The mirror of `_next_daily_run`, and the half that was missing: without a
    way to name the boundary that has already passed, a loop could not tell
    "we ran the 08:00 pass" from "we were not alive at 08:00".
    """
    candidate = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate > now:
        candidate -= timedelta(days=1)
    return candidate


def _next_daily_run(now: datetime, hour: int) -> datetime:
    """Next `hour`:00:00 UTC boundary strictly after `now`.

    Must be date arithmetic, not `replace(day=day + 1)`: that raised
    "day is out of range for month" on the 31st, on Feb 28/29 and on the last
    day of every 30-day month, killing the daily scheduler for the whole day.
    """
    candidate = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def _inventory_alert_loop() -> None:
    """Materialises the blanket-contract releases entering the horizon, then
    fires inventory stockout alerts, then supplier lead-time deviation
    alerts (feature 3.3), then data-freshness reminders, daily at 8:00 AM UTC.
    The three run independently: a supplier drifting late matters most while
    stock still looks healthy, which is exactly when the stockout digest sends
    nothing — and a tenant whose file is two months old produces no stockout
    digest at all, because the semáforo it would be built from is blind."""
    log.info("Inventory alert scheduler started")
    while True:
        try:
            now = datetime.now(timezone.utc)
            # Did we miss today's pass? A restart at 08:02 used to ask for the
            # next boundary after now and sleep until tomorrow (11.28).
            caught_up = loop_state.missed_boundary(
                loop_state.INVENTORY_ALERTS, _previous_daily_run(now, 8), now,
                loop_state.DAILY_CATCHUP,
            )
            if caught_up is not None:
                log.warning("Inventory alert: catching up the %s pass",
                            caught_up.isoformat())
                boundary = caught_up
            else:
                next_run = _next_daily_run(now, 8)
                sleep_secs = (next_run - now).total_seconds()
                log.info("Inventory alert: next run at %s UTC (%.0f s)",
                         next_run.isoformat(), sleep_secs)
                time.sleep(max(sleep_secs, 1))
                woke_at = datetime.now(timezone.utc)
                boundary = (next_run if woke_at >= next_run
                            else _previous_daily_run(woke_at, 8))
        except Exception as e:
            # Never swallow silently: this branch used to hide the month-end
            # crash above, so a whole day without alerts left no trace at all.
            log.error(
                "Inventory alert scheduler error — retrying in %d s: %s",
                _DAILY_LOOP_RETRY_SECONDS, e, exc_info=True,
            )
            time.sleep(_DAILY_LOOP_RETRY_SECONDS)
            continue
        # Idempotency guard for the path that does NOT restart. `missed_boundary`
        # above only protects the top of the loop (a crash/restart); the sleep
        # branch computes `boundary` again after waking and used to run the
        # three jobs unconditionally. If the system clock is corrected
        # BACKWARDS during the sleep (NTP), `woke_at` can come back before
        # `next_run`, `boundary` resolves via `_previous_daily_run` to a pass
        # this loop already completed, and every tenant would get a second
        # copy of all three daily digests — the exact duplicate
        # `loop_state.mark_run` exists to prevent. `continue` here is safe: the
        # only way to reach the jobs without sleeping is the catch-up branch
        # above, which already checked `recorded < boundary` itself, so the
        # next iteration always falls through to a real `time.sleep` rather
        # than looping hot.
        already_done = loop_state.last_boundary(loop_state.INVENTORY_ALERTS)
        if already_done is not None and already_done >= boundary:
            log.warning(
                "Inventory alert: boundary %s already recorded (last=%s) — "
                "the clock did not advance past it, skipping this pass",
                boundary.isoformat(), already_done.isoformat(),
            )
            continue
        try:
            # First, so the stockout digest below already plans against the
            # contract releases that entered the horizon today. Idempotent
            # (one live commitment per release), so a catch-up re-run is safe.
            from backend.inventory.supply_contract_service import (
                run_daily_contract_materialisation,
            )
            run_daily_contract_materialisation()
        except Exception as e:
            log.error("Contract materialisation error: %s", e, exc_info=True)
        try:
            # Recurring delivery schedules: top up each active schedule's
            # commitments to its rolling horizon. Schedules created or edited
            # through the API materialise at once; this pass covers the days
            # that go by. Idempotent (unique index, ON CONFLICT DO NOTHING).
            from backend.inventory.recurring_delivery_service import (
                run_daily_recurring_materialisation,
            )
            run_daily_recurring_materialisation()
        except Exception as e:
            log.error("Recurring delivery materialisation error: %s", e, exc_info=True)
        try:
            # Renewal and expiry alerts for active contracts (60/30/7 days by
            # default). Independent of the passes around it; idempotent (the
            # event row records what was already raised).
            from backend.inventory.contract_renewal_alerts import (
                run_daily_contract_renewal_alerts,
            )
            run_daily_contract_renewal_alerts()
        except Exception as e:
            log.error("Contract renewal alert error: %s", e, exc_info=True)
        try:
            # Lots within 30 / 7 days of expiry (or past it) with stock left.
            # Idempotent: the event row records which threshold was raised.
            from backend.inventory.lot_service import run_daily_lot_expiry_alerts
            run_daily_lot_expiry_alerts()
        except Exception as e:
            log.error("Lot expiry alert error: %s", e, exc_info=True)
        try:
            from backend.inventory.service import run_daily_inventory_alerts
            run_daily_inventory_alerts()
        except Exception as e:
            log.error("Inventory alert error: %s", e, exc_info=True)
        try:
            from backend.inventory.supplier_health_service import (
                run_daily_supplier_lead_time_alerts,
            )
            run_daily_supplier_lead_time_alerts()
        except Exception as e:
            log.error("Supplier lead-time alert error: %s", e, exc_info=True)
        try:
            # `commitment.at_risk` webhooks: once per commitment that newly
            # became at risk. After the contract materialisation above, so a
            # release that entered the horizon today is already a commitment.
            from backend.webhooks.service import run_daily_commitment_transitions
            run_daily_commitment_transitions()
        except Exception as e:
            log.error("Commitment webhook pass error: %s", e, exc_info=True)
        try:
            # Last of the three on purpose: a tenant with real stockouts gets
            # the actionable digest first, and this only adds why their numbers
            # may not be trustworthy. It is also the only one of the three that
            # still fires when the tenant has stopped opening the app.
            from backend.notifications.freshness_service import (
                run_daily_freshness_reminders,
            )
            run_daily_freshness_reminders()
        except Exception as e:
            log.error("Data-freshness reminder error: %s", e, exc_info=True)
        try:
            # After the alerts, so the digest describes the plan before the
            # autopilot wrote anything. Once per tenant per day (a unique index
            # in po_autopilot_runs, not this loop), only for tenants with an
            # enabled rule; one tenant failing never stops the next.
            from backend.inventory.po_autopilot_service import run_daily_po_autopilot
            run_daily_po_autopilot()
        except Exception as e:
            log.error("Purchasing autopilot pass error: %s", e, exc_info=True)
        # The boundary is recorded once the three passes have been attempted.
        # Attempted, not succeeded: each one already reports its own failure,
        # and re-running the whole pass on the next restart would mail a second
        # digest to everybody the first one reached.
        loop_state.mark_run(loop_state.INVENTORY_ALERTS, boundary)


# 12:00 UTC: after the 08:00 tenant digests (so a failure in THAT pass is
# already in `system_loop_runs`), and the morning in LatAm (06:00–09:00), so the
# night's failures reach the operator at the start of their working day.
_OPERATOR_DIGEST_HOUR_UTC = 12


def _operator_digest_loop() -> None:
    """Mails the instance operators what failed in the last 24h, daily at
    12:00 UTC (stability §14.g). Same boundary/catch-up/idempotency shape as
    `_inventory_alert_loop` — see that loop for why each step is there."""
    log.info("Operator digest scheduler started")
    while True:
        try:
            now = datetime.now(timezone.utc)
            caught_up = loop_state.missed_boundary(
                loop_state.OPERATOR_DIGEST,
                _previous_daily_run(now, _OPERATOR_DIGEST_HOUR_UTC), now,
                loop_state.DAILY_CATCHUP,
            )
            if caught_up is not None:
                log.warning("Operator digest: catching up the %s pass",
                            caught_up.isoformat())
                boundary = caught_up
            else:
                next_run = _next_daily_run(now, _OPERATOR_DIGEST_HOUR_UTC)
                sleep_secs = (next_run - now).total_seconds()
                log.info("Operator digest: next run at %s UTC (%.0f s)",
                         next_run.isoformat(), sleep_secs)
                time.sleep(max(sleep_secs, 1))
                woke_at = datetime.now(timezone.utc)
                boundary = (next_run if woke_at >= next_run
                            else _previous_daily_run(woke_at, _OPERATOR_DIGEST_HOUR_UTC))
        except Exception as e:
            log.error(
                "Operator digest scheduler error — retrying in %d s: %s",
                _DAILY_LOOP_RETRY_SECONDS, e, exc_info=True,
            )
            time.sleep(_DAILY_LOOP_RETRY_SECONDS)
            continue
        already_done = loop_state.last_boundary(loop_state.OPERATOR_DIGEST)
        if already_done is not None and already_done >= boundary:
            log.warning(
                "Operator digest: boundary %s already recorded (last=%s) — "
                "the clock did not advance past it, skipping this pass",
                boundary.isoformat(), already_done.isoformat(),
            )
            continue
        try:
            # Records its own pass (completed / skipped with a reason / failed):
            # unlike the tenant digests, the outcome here IS the signal.
            from backend.notifications.operator_digest import run_operator_digest
            result = run_operator_digest(boundary)
            log.info("Operator digest: %s", result)
        except Exception as e:
            log.error("Operator digest error: %s", e, exc_info=True)
            loop_state.mark_run(loop_state.OPERATOR_DIGEST, boundary,
                                status=loop_state.STATUS_FAILED,
                                error=f"{type(e).__name__}: {e}"[:500])


# By this UTC hour every zone the product supports (the westernmost is UTC-6)
# has started its new month.
ROI_RECAP_SETTLE_HOUR_UTC = 7


def _previous_month_start(now: datetime) -> datetime:
    """The most recent day-1 00:05 UTC boundary at or before `now`."""
    candidate = now.replace(day=1, hour=0, minute=5, second=0, microsecond=0)
    if candidate > now:
        if candidate.month == 1:
            candidate = candidate.replace(year=candidate.year - 1, month=12)
        else:
            candidate = candidate.replace(month=candidate.month - 1)
    return candidate


def _next_month_start(now: datetime) -> datetime:
    """Returns the next day-1 00:05 UTC boundary strictly after `now`."""
    candidate = now.replace(day=1, hour=0, minute=5, second=0, microsecond=0)
    if candidate <= now:
        if candidate.month == 12:
            candidate = candidate.replace(year=candidate.year + 1, month=1)
        else:
            candidate = candidate.replace(month=candidate.month + 1)
    return candidate


def _monthly_overstock_snapshot_loop() -> None:
    """Monthly pass on the 1st: snapshot each tenant's SOBRESTOCK value, then
    mail the previous month's recap (feature 3.2).

    Order is load-bearing: the snapshot taken now is the closing measurement of
    the month that just ended, so the recap's capital-freed figure only exists
    once it has been written."""
    log.info("Monthly overstock snapshot scheduler started")
    while True:
        try:
            now = datetime.now(timezone.utc)
            # The loud half of 11.28: the snapshot taken on the 1st is the
            # CLOSING measurement of the month that just ended, and nothing can
            # produce it afterwards. A missed 1st breaks that month's
            # "capital freed" figure permanently, so this one catches up for
            # three days rather than six hours.
            caught_up = loop_state.missed_boundary(
                loop_state.MONTHLY_OVERSTOCK, _previous_month_start(now), now,
                loop_state.MONTHLY_CATCHUP,
            )
            if caught_up is not None:
                log.warning("Overstock snapshot: catching up the %s pass",
                            caught_up.isoformat())
                boundary = caught_up
            else:
                next_run = _next_month_start(now)
                sleep_secs = (next_run - now).total_seconds()
                log.info("Overstock snapshot: next run at %s UTC (%.0f s)",
                         next_run.isoformat(), sleep_secs)
                time.sleep(max(sleep_secs, 1))
                woke_at = datetime.now(timezone.utc)
                boundary = (next_run if woke_at >= next_run
                            else _previous_month_start(woke_at))
        except Exception as e:
            log.error(
                "Overstock snapshot scheduler error — retrying in %d s: %s",
                _DAILY_LOOP_RETRY_SECONDS, e, exc_info=True,
            )
            time.sleep(_DAILY_LOOP_RETRY_SECONDS)
            continue
        # Same idempotency guard as `_inventory_alert_loop`, and more important
        # here: a duplicate run would re-snapshot SOBRESTOCK for a month that
        # already closed and mail the ROI recap twice. See that loop's comment
        # for why `continue` cannot busy-loop.
        already_done = loop_state.last_boundary(loop_state.MONTHLY_OVERSTOCK)
        if already_done is not None and already_done >= boundary:
            log.warning(
                "Overstock snapshot: boundary %s already recorded (last=%s) — "
                "the clock did not advance past it, skipping this pass",
                boundary.isoformat(), already_done.isoformat(),
            )
            continue
        try:
            from backend.inventory.service import run_monthly_overstock_snapshot
            run_monthly_overstock_snapshot()
        except Exception as e:
            log.error("Overstock snapshot error: %s", e, exc_info=True)
        try:
            from backend.inventory.roi_service import run_monthly_roi_emails
            sent = run_monthly_roi_emails()
            log.info("Monthly ROI recap: mailed %d tenants", sent)
        except Exception as e:
            log.error("Monthly ROI recap error: %s", e, exc_info=True)
        loop_state.mark_run(loop_state.MONTHLY_OVERSTOCK, boundary)
        # The recap is cut on each tenant's own calendar, so a tenant west of
        # UTC has not finished its month at 00:05 UTC on the 1st. The pass above
        # mails the tenants whose month is closed; this second one, once every
        # supported zone has rolled over, mails the rest. It is idempotent (the
        # send ledger), and a restart inside the wait loses nothing for good:
        # the next monthly pass finds the month still unsent and mails it.
        try:
            settle_at = boundary.replace(hour=ROI_RECAP_SETTLE_HOUR_UTC, minute=5)
            wait = (settle_at - datetime.now(timezone.utc)).total_seconds()
            if wait > 0:
                time.sleep(wait)
            from backend.inventory.roi_service import run_monthly_roi_emails
            sent = run_monthly_roi_emails()
            log.info("Monthly ROI recap (second pass): mailed %d tenants", sent)
        except Exception as e:
            log.error("Monthly ROI recap (second pass) error: %s", e, exc_info=True)


# Trial accounts last 24 hours (backend/trial/service.py). Hourly is late by at
# most an hour, and between the end and the sweep the tenant is already read
# only and refused at login, so the hour costs nothing but disk.
_TRIAL_REAPER_SECONDS = 3600


def _trial_reaper_loop() -> None:
    log.info("Trial reaper loop started")
    while True:
        try:
            from backend.trial.service import reap_expired_trials
            reap_expired_trials()
        except Exception as e:
            log.error("Trial reaper error: %s", e, exc_info=True)
        time.sleep(_TRIAL_REAPER_SECONDS)


# Billing (backend/billing/service.py). No payment provider sends an event when
# a grace window or a cancelled-but-paid period simply runs out, so the tier
# that state implies is applied here. Hourly: at most an hour late, in the
# customer's favour. A no-op on an installation with no billing rows.
_BILLING_SWEEP_SECONDS = 3600


def _billing_sweep_loop() -> None:
    log.info("Billing sweep loop started")
    while True:
        try:
            # ONVO first: its renewals and failures are read from ONVO's API
            # here (its webhooks are only a faster hint), then the rule runs.
            from backend.billing import providers as billing_providers
            from backend.billing.webhooks import refresh_onvo_all
            refreshed = refresh_onvo_all(billing_providers.load())
            if refreshed:
                log.info("Billing sweep: %d ONVO subscription(s) updated", refreshed)
            from backend.billing.service import reconcile_all
            changed = reconcile_all()
            if changed:
                log.info("Billing sweep: %d tenant(s) changed tier", changed)
        except Exception as e:
            log.error("Billing sweep error: %s", e, exc_info=True)
        time.sleep(_BILLING_SWEEP_SECONDS)


# Outbound webhook deliveries (backend/webhooks/service.py). The queue is the
# `webhook_deliveries` table; retries are scheduled there with their own
# next_attempt_at, so this only has to look often. SKIP LOCKED makes a second
# instance harmless.
_WEBHOOK_POLL_SECONDS = 5


def _webhook_delivery_loop() -> None:
    log.info("Webhook delivery loop started")
    while True:
        handled = 0
        try:
            from backend.webhooks.service import process_due
            handled = process_due()
        except Exception as e:
            log.error("Webhook delivery error: %s", e, exc_info=True)
        # A full batch means more is waiting: go again without the pause.
        if handled < 20:
            time.sleep(_WEBHOOK_POLL_SECONDS)


# Message outbox (backend/notifications/outbox.py): the table other services
# (the Rust API) write their email / WhatsApp requests into. Polled like the
# webhook queue, with the same SKIP LOCKED claim, so a second instance is harmless.
_OUTBOX_POLL_SECONDS = 5


def _outbox_drain_loop() -> None:
    log.info("Outbox drain loop started")
    while True:
        handled = 0
        try:
            from backend.notifications.outbox import process_due
            handled = process_due()
        except Exception as e:
            log.error("Outbox drain error: %s", e, exc_info=True)
        if handled < 20:
            time.sleep(_OUTBOX_POLL_SECONDS)
# Continuous audit export (backend/audit_stream/service.py). Python, not Rust,
# on purpose: delivery goes through the webhook SSRF guard and retry/signing
# code, which exist once. The config and cursor routes are Rust and only write
# `audit_streams`; the loop claims due destinations with a lease, so a second
# instance is harmless.
def _audit_stream_loop() -> None:
    from backend.audit_stream.service import run_loop
    run_loop()


# Scheduled management reports (backend/scheduled_reports/service.py). One pass a
# minute claims due schedules (FOR UPDATE SKIP LOCKED, one run per schedule per
# local period), builds the report and hands each recipient's mail to the
# outbox. The pass writes its own freshness row, so /health shows a loop that
# stopped. Exactly one scheduler runs the cron loops, and the claim is safe even
# if a second one does.
def _report_scheduler_loop() -> None:
    log.info("Report scheduler loop started")
    from backend.scheduled_reports import catalog
    while True:
        now = datetime.now(timezone.utc)
        try:
            from backend.scheduled_reports.service import process_due
            made = process_due(now)
            if made:
                log.info("Report scheduler: %d run(s) made", made)
            loop_state.mark_run(loop_state.SCHEDULED_REPORTS, now)
        except Exception as e:
            log.error("Report scheduler error: %s", e, exc_info=True)
            loop_state.mark_run(loop_state.SCHEDULED_REPORTS, now,
                                status=loop_state.STATUS_FAILED, error=type(e).__name__)
        time.sleep(catalog.POLL_SECONDS)


# Inventory sync from customers' databases (backend/inventory_sync/). A claim
# loop, not a cron loop: each due profile is leased (FOR UPDATE SKIP LOCKED),
# so it runs with the job worker and a second instance is harmless.
def _inventory_sync_loop() -> None:
    from backend.inventory_sync.scheduler import loop
    loop()


# File-drop sources (backend/file_drop/): SFTP / S3 directories that feed a
# dataset. Same claim-loop shape as the inventory sync.
def _file_drop_loop() -> None:
    from backend.file_drop.scheduler import loop
    loop()


# Sales kept in step with a company's database (backend/sales_sync/). Same
# claim-loop shape as the file drops.
def _sales_sync_loop() -> None:
    from backend.sales_sync.scheduler import loop
    loop()


# Online stores (backend/commerce/): Shopify, MercadoLibre, Tiendanube. Same
# claim-loop shape as the sales sync.
def _commerce_sync_loop() -> None:
    from backend.commerce.scheduler import loop
    loop()


# Accounting systems (backend/accounting/): QuickBooks Online, Xero. Same
# claim-loop shape.
def _accounting_sync_loop() -> None:
    from backend.accounting.scheduler import loop
    loop()


# Data-contract loads (backend/contract/jobs.py): `data_loads` is its own queue, leased row by row.
# Same claim-loop shape as the file drops; safe on N workers.
def _contract_load_loop() -> None:
    from backend.contract import jobs
    jobs.loop()


# Database connections the worker process needs. Each concurrent contract run holds up to
# `jobs.CONNECTIONS_PER_RUN` (the entity lock's connection, the applier's, a pooled one for the lease
# heartbeat); each training job holds one. The rest is the scheduler and the other claim loops.
_WORKER_POOL_BASE = 8


def worker_pool_size() -> int:
    """`max_conn` of the worker process's pool: never below the API's 20."""
    from backend.contract.jobs import CONNECTIONS_PER_RUN
    runs = settings.max_concurrent_jobs
    return max(20, _WORKER_POOL_BASE + runs * (1 + CONNECTIONS_PER_RUN))


def enabled_components() -> list[str]:
    """Thread names start() will launch under the current settings.

    The job-claim loop runs when worker_enabled; the cron loops (scheduled
    jobs, daily alerts, monthly snapshot, operator digest) when scheduler_enabled — they are split so a scaled-out deployment can run
    many claim loops but exactly one scheduler.
    """
    components: list[str] = []
    if settings.worker_enabled:
        components.append("job-worker")
        components.append("inventory-sync")
        components.append("file-drop")
        components.append("sales-sync")
        components.append("commerce-sync")
        components.append("accounting-sync")
        components.append("contract-load")
    if settings.scheduler_enabled:
        components += [
            "job-scheduler", "inventory-alerts", "overstock-snapshot",
            "operator-digest", "trial-reaper", "billing-sweep",
            "webhook-deliveries", "outbox-drain", "audit-stream", "report-scheduler",
        ]
    return components


_COMPONENT_TARGETS = {
    "job-scheduler":      _scheduler_loop,
    "inventory-alerts":   _inventory_alert_loop,
    "overstock-snapshot": _monthly_overstock_snapshot_loop,
    "operator-digest":    _operator_digest_loop,
    "trial-reaper":       _trial_reaper_loop,
    "billing-sweep":      _billing_sweep_loop,
    "webhook-deliveries": _webhook_delivery_loop,
    "outbox-drain":       _outbox_drain_loop,
    "audit-stream":       _audit_stream_loop,
    "report-scheduler":   _report_scheduler_loop,
    "inventory-sync":     _inventory_sync_loop,
    "file-drop":          _file_drop_loop,
    "sales-sync":         _sales_sync_loop,
    "commerce-sync":      _commerce_sync_loop,
    "accounting-sync":    _accounting_sync_loop,
    "contract-load":      _contract_load_loop,
}


def start() -> list[threading.Thread]:
    """Start the components this instance is configured to run.

    With worker_enabled: the job-claim loop, preceded by recovery of this
    instance's orphaned RUNNING jobs. With scheduler_enabled: the cron loops.
    Both default on (single-process dev); a split deployment turns them off in
    the API and on in the dedicated worker.
    """
    def _run():
        try:
            recover_orphaned_jobs()
        except Exception as e:
            log.error(f"Orphan recovery failed (continuing): {e}", exc_info=True)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_loop())
        except Exception as e:
            log.critical(f"Worker loop terminated unexpectedly: {e}", exc_info=True)

    threads: list[threading.Thread] = []
    for name in enabled_components():
        target = _run if name == "job-worker" else _COMPONENT_TARGETS[name]
        t = threading.Thread(target=target, daemon=True, name=name)
        t.start()
        threads.append(t)

    if threads:
        log.info(f"Started components: {[t.name for t in threads]} (id={worker_id()})")
    else:
        log.info("No worker components enabled in this instance")
    return threads
