"""S&OP forecast consensus routes (originally ported from the Rust API, retired 2026-11-30).

* `GET  /consensus/settings`, `PUT /consensus/settings` (admin)
* `GET|POST /sessions/{id}/consensus/submissions`
* `GET  /sessions/{id}/consensus/preview`
* `POST /sessions/{id}/consensus/versions` (propose and freeze)
* `GET  /consensus/versions`, `GET /consensus/versions/{id}`
* `POST /consensus/versions/{id}/approve | reject | withdraw`
* `GET  /sessions/{id}/consensus/fva` (statistical vs adjusted vs actual)

The tag is INTERNAL (shared with `consensus_evidence.py`): a function's judgement
and the sign-off are recorded under a person's name, so no API key reaches these
routes. Every route needs company-wide access. The logic lives in
`backend/consensus/service.py`.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.consensus import service as svc
from backend.consensus.arithmetic import FUNCTIONS
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(tags=["consensus"])


def _reader(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    svc.caller_guard(user)
    return user


def _writer(user: CurrentUser = Depends(require_analyst_or_above)) -> CurrentUser:
    svc.caller_guard(user)
    return user


class WeightsBody(BaseModel):
    sales: int = Field(ge=0, le=1000)
    finance: int = Field(ge=0, le=1000)
    operations: int = Field(ge=0, le=1000)


class SettingsBody(BaseModel):
    rule: str
    priority: list[Any]
    weights: WeightsBody
    cap_down_bp: int = Field(ge=svc.MIN_BP, le=0)
    cap_up_bp: int = Field(ge=0, le=svc.MAX_BP)
    # Optional; when present it replaces the whole assignment.
    members: Optional[dict[str, Any]] = None


class SubmissionBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)
    function: str
    start_date: str
    end_date: str
    pct_bp: int = Field(ge=-1_000_000_000_000, le=1_000_000_000_000)
    reason_code: str
    reason_note: Optional[str] = Field(default=None, max_length=svc.MAX_NOTE_LENGTH)


class ProposeBody(BaseModel):
    name: str = Field(min_length=1, max_length=svc.MAX_NAME_LENGTH)
    note: Optional[str] = Field(default=None, max_length=svc.MAX_COMMENT_LENGTH)


class DecisionBody(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=svc.MAX_COMMENT_LENGTH)


def _members(raw: Optional[dict[str, Any]]) -> Optional[list[tuple[str, str]]]:
    if raw is None:
        return None
    out: list[tuple[str, str]] = []
    errors: list[dict] = []
    for f in FUNCTIONS:
        if f not in raw:
            continue
        ids = raw[f]
        if not isinstance(ids, list):
            errors.append({"type": "list_type", "loc": ("body", "members", f),
                           "msg": "Input should be a valid list", "input": ids})
            continue
        for i in ids:
            if isinstance(i, str) and 0 < len(i) <= 64:
                out.append((f, i))
            else:
                errors.append({"type": "string_type", "loc": ("body", "members", f),
                               "msg": "Input should be a valid string", "input": i})
    if errors:
        raise RequestValidationError(errors)
    return out


# -- Settings -----------------------------------------------------------------

@router.get("/consensus/settings")
def get_settings(user: CurrentUser = Depends(_reader)):
    return ok(svc.settings_response(user))


@router.put("/consensus/settings")
def put_settings(body: SettingsBody, user: CurrentUser = Depends(_writer)):
    if user.role != "admin":
        raise AppError("role_not_permitted", f"Role '{user.role}' not permitted. Required: ['admin']",
                       status_code=403, params={"role": user.role, "required": ["admin"]})
    members = _members(body.members)
    return ok(svc.save_settings(
        user, rule=body.rule, priority_raw=body.priority, weights=body.weights.model_dump(),
        cap_down=body.cap_down_bp, cap_up=body.cap_up_bp, members=members))


# -- Submissions --------------------------------------------------------------

@router.get("/sessions/{session_id}/consensus/submissions")
def list_submissions(
    session_id: str,
    sku: Optional[str] = Query(default=None, max_length=200),
    function: Optional[str] = Query(default=None, max_length=20),
    include_superseded: bool = Query(default=False),
    limit: int = Query(default=1000, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(_reader),
):
    return ok(svc.list_submissions(user, session_id, sku=sku or None, function=function or None,
                                   include_superseded=include_superseded, limit=limit, offset=offset))


@router.post("/sessions/{session_id}/consensus/submissions", status_code=201)
def create_submission(session_id: str, body: SubmissionBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.create_submission(
        user, session_id, sku=body.sku, function=body.function, start_date=body.start_date,
        end_date=body.end_date, pct_bp=body.pct_bp, reason_code=body.reason_code,
        reason_note=body.reason_note))


@router.get("/sessions/{session_id}/consensus/preview")
def preview(
    session_id: str,
    sku: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(_reader),
):
    return ok(svc.preview(user, session_id, sku=sku or None, limit=limit, offset=offset))


# -- Versions -----------------------------------------------------------------

@router.post("/sessions/{session_id}/consensus/versions", status_code=201)
def propose(session_id: str, body: ProposeBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.propose(user, session_id, name=body.name, note=body.note))


@router.get("/consensus/versions")
def list_versions(session_id: Optional[str] = Query(default=None, max_length=64),
                  user: CurrentUser = Depends(_reader)):
    return ok(svc.list_versions(user, session_id or None))


@router.get("/consensus/versions/{version_id}")
def get_version(
    version_id: str,
    sku: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(_reader),
):
    return ok(svc.version_detail(user, version_id, sku or None, offset, limit))


@router.post("/consensus/versions/{version_id}/approve")
def approve(version_id: str, body: DecisionBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.decide(user, version_id, "approve", body.comment))


@router.post("/consensus/versions/{version_id}/reject")
def reject(version_id: str, body: DecisionBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.decide(user, version_id, "reject", body.comment))


@router.post("/consensus/versions/{version_id}/withdraw")
def withdraw(version_id: str, body: DecisionBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.decide(user, version_id, "withdraw", body.comment))


# -- Forecast value added -----------------------------------------------------

@router.get("/sessions/{session_id}/consensus/fva")
def fva(session_id: str, user: CurrentUser = Depends(_reader)):
    return ok(svc.fva(user, session_id))
