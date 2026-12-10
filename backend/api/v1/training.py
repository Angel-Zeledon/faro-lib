import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator

from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.config import settings
from backend.db import session_store
from backend.errors import AppError
from backend.schemas.common import ok
from backend.sessions import service as session_svc
from backend.sessions.state_machine import PRE_TRAIN_STATES
from backend.training import job_service

log = logging.getLogger(__name__)

router = APIRouter(tags=["training"])


class TrainRequest(BaseModel):
    """Optional launch preferences from the Quick Start wizard. Both are
    persisted into the base session's forecast_cfg for auditability."""
    user_horizon_days: Optional[int] = Field(default=None, ge=1, le=365)
    user_granularity: Literal["auto", "daily", "weekly", "monthly"] = "auto"
    # How the user's language says each granularity. Used only to name the
    # coarser sibling runs ("<name> · <label>"); the backend holds no Spanish,
    # so the client supplies the words. A missing label falls back to the
    # English identifier.
    granularity_labels: Optional[dict[Literal["daily", "weekly", "monthly"], str]] = None

    @field_validator("granularity_labels")
    @classmethod
    def _clean_labels(cls, v):
        if not v:
            return None
        cleaned = {k: " ".join(str(x).split())[:30] for k, x in v.items()}
        return {k: x for k, x in cleaned.items() if x} or None


def _ensure_job_slot(tenant_id: str) -> None:
    """Rate limit shared by every manual launch (train and retry): max 3
    queued/running jobs per tenant (bypassed in testing mode)."""
    if not settings.testing_mode:
        active = job_service.count_active_jobs_for_tenant(tenant_id)
        if active >= 3:
            raise AppError(
                "too_many_active_jobs",
                f"Too many active training jobs ({active}). "
                "Wait for a job to finish before queuing another.",
                status_code=429,
                params={"active": active, "max": 3},
            )


@router.post("/sessions/{session_id}/train", status_code=202)
def start_training(
    session_id: str,
    body: Optional[TrainRequest] = None,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    s = session_svc.get_session(user.tenant_id, session_id)
    if not s:
        raise AppError("session_not_found", "Session not found", status_code=404)

    if s["status"] not in PRE_TRAIN_STATES:
        # Re-launching an already-trained (or still-running) session is a normal
        # mis-click in the wizard, so the status travels as a param.
        raise AppError(
            "session_not_trainable",
            f"Session must be in {sorted(PRE_TRAIN_STATES)} to start training. "
            f"Current status: {s['status']}",
            status_code=409,
            params={"status": s["status"]},
        )

    # Validate required configs are present in DB
    missing = []
    for field in ("columns_cfg", "models_cfg"):
        if not session_store.get_field(user.tenant_id, session_id, field):
            missing.append(field.replace("_cfg", ""))
    if missing:
        raise AppError(
            "training_config_incomplete",
            f"Missing required configuration: {missing}. "
            "Complete the wizard steps before training.",
            status_code=422,
            params={"missing": ", ".join(missing)},
        )

    _ensure_job_slot(user.tenant_id)

    from backend.sessions import family_service as fam
    family = fam.launch_training_family(
        user.tenant_id, session_id, user.user_id,
        user_horizon_days=body.user_horizon_days if body else None,
        user_granularity=body.user_granularity if body else "auto",
        granularity_labels=body.granularity_labels if body else None,
    )
    return ok({"job_id": family["base_job_id"], "status": "QUEUED", "family": family})


@router.post("/sessions/{session_id}/retry", status_code=202)
def retry_training(
    session_id: str,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Re-queue a FAILED training run as it was: the same session, with its own
    stored configuration and dataset. Unlike `/train` it does not re-plan the
    granularity family, so retrying one failed member re-runs only that member.

    Same guards as a launch: the queued-job slots, the data gate and the daily
    training ceiling. 409 `session_not_retryable` from any status other than
    FAILED, and for an archived session."""
    s = session_svc.get_session(user.tenant_id, session_id)
    if not s:
        raise AppError("session_not_found", "Session not found", status_code=404)
    from backend.sessions import family_service as fam
    fam.ensure_retryable(s)
    _ensure_job_slot(user.tenant_id)
    job_id = fam.retry_failed_session(user.tenant_id, session_id, user.user_id)
    return ok({"job_id": job_id, "session_id": session_id, "status": "QUEUED"})


@router.get("/sessions/{session_id}/jobs")
def list_jobs(session_id: str, user: CurrentUser = Depends(get_current_user)):
    session_svc.get_session(user.tenant_id, session_id)  # 404 check
    jobs = job_service.list_jobs_for_session(user.tenant_id, session_id)
    return ok(jobs)


@router.get("/jobs/active")
def list_active_jobs(user: CurrentUser = Depends(get_current_user)):
    """Training runs of this tenant that are queued or running right now.

    Declared before ``/jobs/{job_id}`` so "active" is not read as a job id. Backs
    the app-wide "training in progress" indicator and lets the training screen
    resume from server state after the user navigated away.
    """
    return ok({"families": job_service.list_active_training(user.tenant_id)})


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: CurrentUser = Depends(get_current_user)):
    job = job_service.get_job(user.tenant_id, job_id)
    if not job:
        raise AppError("job_not_found", "Job not found", status_code=404)
    return ok(job)


@router.get("/jobs/{job_id}/logs")
def get_job_logs(
    job_id: str,
    user: CurrentUser = Depends(get_current_user),
    # Bounded: a negative value reached SQL as `LIMIT -1` and answered 500.
    tail: int = Query(200, ge=0, le=5000),
):
    job = job_service.get_job(user.tenant_id, job_id)
    if not job:
        raise AppError("job_not_found", "Job not found", status_code=404)

    lines = session_store.get_logs(user.tenant_id, job["session_id"], job_id, tail=tail)
    return ok({"job_id": job_id, "lines": lines, "total": len(lines)})


@router.get("/sessions/{session_id}/train/status")
def get_train_status(session_id: str, user: CurrentUser = Depends(get_current_user)):
    """
    Returns the latest job status for this session.
    Alias used by the Frontend — maps to GET /jobs/{job_id} for the most recent job.
    """
    s = session_svc.get_session(user.tenant_id, session_id)
    if not s:
        raise AppError("session_not_found", "Session not found", status_code=404)

    last_job_id = s.get("last_job_id")
    if not last_job_id:
        return ok({"session_id": session_id, "status": s["status"], "job": None})

    job = job_service.get_job(user.tenant_id, last_job_id)
    return ok({
        "session_id": session_id,
        "status": s["status"],
        "job_id": last_job_id,
        "job": job,
    })


@router.delete("/jobs/{job_id}", status_code=200)
def cancel_job(job_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    # Resolve first so a missing job is a 404 with its own code instead of the
    # service's English "Job not found" arriving as a 409.
    existing = job_service.get_job(user.tenant_id, job_id)
    if not existing:
        raise AppError("job_not_found", "Job not found", status_code=404)
    try:
        job = job_service.cancel_job(user.tenant_id, job_id)
    except ValueError as e:
        raise AppError(
            "job_not_cancellable", str(e), status_code=409,
            params={"status": existing["status"]},
        )

    # The job row is already CANCELLED at this point. If the SESSION row does not
    # follow, swallowing that left the session sitting in QUEUED with no job
    # behind it — the history screen then showed "En cola" for a run that had
    # been cancelled, forever, and nobody could tell why. The cancellation is
    # real either way, so the job is still returned; the flag says whether the
    # session caught up, and the failure is logged instead of vanishing.
    session_updated = True
    try:
        session_svc.force_status(user.tenant_id, job["session_id"], "CANCELLED")
    except Exception as exc:
        session_updated = False
        log.error(
            "[cancel] job %s cancelled but session %s left in %s: %s",
            job_id, job["session_id"], existing["status"], exc, exc_info=True,
        )

    return ok({**job, "session_status_updated": session_updated})
