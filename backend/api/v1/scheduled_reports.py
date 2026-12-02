"""
Scheduled management reports by email: define, edit, pause, resume and delete a
recurring report, choose who receives it, read its run history, preview it, keep
the allow-list of external addresses, and the public unsubscribe link.

The worker pass that claims due schedules and queues the mail is
`backend/scheduled_reports/service.py`; this router is the person-driven side
(`management.py`). Nothing here sends mail: the preview renders for the caller
only and writes nothing.

* `GET    /scheduled-reports/catalog`           what can be chosen, the tenant's zone and the bounds
* `GET    /scheduled-reports`                   every schedule, with its recipients and who would be skipped
* `POST   /scheduled-reports`                   create (admin / analyst)
* `GET|PATCH|DELETE /scheduled-reports/{id}`
* `POST   /scheduled-reports/{id}/pause` / `resume`
* `GET    /scheduled-reports/{id}/runs`         the run history, with what the outbox did with each mail
* `POST   /scheduled-reports/preview`
* `GET|POST|DELETE /scheduled-reports/allowed-recipients[/{email}]`  (writes are admin only)
* `GET|POST /public/report-unsubscribe`         the signed link in every email (no login)

The tag is internal: a recurring report names company recipients and mails
company figures, so a person defines it, under their name.
"""

from __future__ import annotations

from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from backend.audit import note as audit_note, skip as audit_skip
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, require_admin, require_analyst_or_above, require_role
from backend.config import settings
from backend.entitlements.guards import require_active_analyst
from backend.schemas.common import ok
from backend.scheduled_reports import management as mgmt

router = APIRouter(tags=["scheduled-reports"])

# Admins and analysts read; the same two (past the trial guard) write.
require_staff = require_role("admin", "analyst")

ScheduleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=mgmt.MAX_NAME)]
Weekday = Optional[Annotated[int, Field(strict=True, ge=1, le=7)]]
MonthDay = Optional[Annotated[int, Field(strict=True, ge=1, le=28)]]
Hour = Annotated[int, Field(strict=True, ge=0, le=23)]
Sections = Annotated[list[str], Field(min_length=1, max_length=max(8, len(mgmt.catalog.SECTIONS)))]
Recipients = Optional[Annotated[list[str], Field(max_length=mgmt.MAX_RECIPIENTS)]]


class ScheduleCreate(BaseModel):
    name: ScheduleName
    sections: Sections
    frequency: Literal["weekly", "monthly"]
    weekday: Weekday = None
    day_of_month: MonthDay = None
    hour: Hour
    user_ids: Recipients = None
    external_emails: Recipients = None


class ScheduleUpdate(BaseModel):
    # A field left out keeps its value; an explicit null on name, sections or
    # frequency is refused (the defaults are not validated, only what is sent).
    name: ScheduleName = None  # type: ignore[assignment]
    sections: Sections = None  # type: ignore[assignment]
    frequency: Literal["weekly", "monthly"] = None  # type: ignore[assignment]
    weekday: Weekday = None
    day_of_month: MonthDay = None
    hour: Optional[Hour] = None
    user_ids: Recipients = None
    external_emails: Recipients = None


class PreviewBody(BaseModel):
    schedule_id: Optional[str] = None
    frequency: Optional[str] = None
    sections: Optional[Annotated[list[str], Field(max_length=8)]] = None
    name: Optional[Annotated[str, Field(min_length=1, max_length=mgmt.MAX_NAME)]] = None


class AllowedBody(BaseModel):
    email: str


class UnsubscribeBody(BaseModel):
    token: str


# ── Catalogue and schedules ──────────────────────────────────────────────────

@router.get("/scheduled-reports/catalog")
def catalog(user: CurrentUser = Depends(require_staff)):
    return ok(mgmt.catalogue(user.tenant_id))


@router.get("/scheduled-reports")
def list_schedules(user: CurrentUser = Depends(require_staff)):
    return ok(mgmt.list_schedules(user.tenant_id))


@router.post("/scheduled-reports", status_code=201)
def create_schedule(body: ScheduleCreate, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    row = mgmt.create_schedule(
        user.tenant_id, user.user_id, name=body.name, sections=body.sections, frequency=body.frequency,
        weekday=body.weekday, day_of_month=body.day_of_month, hour=body.hour,
        user_ids=body.user_ids or [], external_emails=body.external_emails or [],
        raw_body=body.model_dump())
    audit_note(request, target_id=row["id"], label=row["name"], after=mgmt.change_summary(row))
    return ok(mgmt.schedule_json(user.tenant_id, row))


# Fixed paths first: `/{schedule_id}` would otherwise swallow them.

@router.post("/scheduled-reports/preview")
def preview(body: PreviewBody, user: CurrentUser = Depends(require_staff)):
    """Reads company figures and writes nothing: no trial guard, like a GET."""
    # The report is company-wide: a caller limited to some warehouses may not
    # receive one (see the recipient check), so may not preview one either.
    wscope.require_company_wide(user)
    if body.schedule_id is not None:
        s = mgmt.load_schedule(user.tenant_id, body.schedule_id)
        sections, frequency, name = list(s["sections"] or []), s["frequency"], s["name"]
    else:
        if body.sections is None:
            raise mgmt.value_error("sections", "send sections or a schedule_id")
        frequency = body.frequency if body.frequency is not None else "weekly"
        if frequency not in mgmt.catalog.FREQUENCIES:
            raise mgmt.value_error("frequency", "frequency must be 'weekly' or 'monthly'", frequency)
        sections, name = mgmt.clean_sections(body.sections), body.name or ""
    return ok(mgmt.preview(user.tenant_id, sections, frequency, name))


@router.get("/scheduled-reports/allowed-recipients")
def list_allowed(user: CurrentUser = Depends(require_staff)):
    return ok(mgmt.list_allowed(user.tenant_id))


@router.post("/scheduled-reports/allowed-recipients", status_code=201)
def add_allowed(body: AllowedBody, request: Request, response: Response,
                user: CurrentUser = Depends(require_admin)):
    require_active_analyst(user)
    email, created = mgmt.add_allowed(user.tenant_id, user.user_id, body.email)
    if created:
        audit_note(request, target_id=email, label=email, after={"allowed": True})
    else:
        # Already on the list: nothing changed, so nothing to audit.
        response.status_code = 200
        audit_skip(request)
    return ok({"email": email, "created": created})


@router.delete("/scheduled-reports/allowed-recipients/{email}")
def remove_allowed(email: str, request: Request, user: CurrentUser = Depends(require_admin)):
    require_active_analyst(user)
    removed = mgmt.remove_allowed(user.tenant_id, email)
    audit_note(request, target_id=removed, label=removed, before={"allowed": True})
    return ok({"removed": True})


@router.get("/scheduled-reports/{schedule_id}")
def get_schedule(schedule_id: str, user: CurrentUser = Depends(require_staff)):
    return ok(mgmt.schedule_json(user.tenant_id, mgmt.load_schedule(user.tenant_id, schedule_id)))


@router.patch("/scheduled-reports/{schedule_id}")
def update_schedule(schedule_id: str, body: ScheduleUpdate, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    before, after = mgmt.update_schedule(
        user.tenant_id, schedule_id, fields=body.model_dump(exclude_unset=True),
        raw_body=body.model_dump())
    audit_note(request, label=after["name"], before=mgmt.change_summary(before),
               after=mgmt.change_summary(after))
    return ok(mgmt.schedule_json(user.tenant_id, after))


@router.delete("/scheduled-reports/{schedule_id}")
def delete_schedule(schedule_id: str, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    gone = mgmt.delete_schedule(user.tenant_id, schedule_id)
    audit_note(request, label=gone["name"], before=mgmt.change_summary(gone))
    return ok({"deleted": True})


@router.post("/scheduled-reports/{schedule_id}/pause")
def pause_schedule(schedule_id: str, request: Request,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    before, after = mgmt.pause_schedule(user.tenant_id, schedule_id)
    audit_note(request, label=after["name"], before={"enabled": before["enabled"]},
               after={"enabled": False})
    return ok(mgmt.schedule_json(user.tenant_id, after))


@router.post("/scheduled-reports/{schedule_id}/resume")
def resume_schedule(schedule_id: str, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    row, before = mgmt.resume_schedule(user.tenant_id, schedule_id)
    if before is not None:
        audit_note(request, label=row["name"],
                   before={"enabled": False, "paused_reason": before["paused_reason"]},
                   after={"enabled": True})
    else:
        audit_skip(request)    # already running: nothing changed
    return ok(mgmt.schedule_json(user.tenant_id, row))


@router.get("/scheduled-reports/{schedule_id}/runs")
def runs(schedule_id: str, limit: int = Query(default=20, ge=1, le=100),
         user: CurrentUser = Depends(require_staff)):
    return ok(mgmt.run_history(user.tenant_id, schedule_id, limit))


# ── The unsubscribe link (public: the signed token is the credential) ────────

@router.get("/public/report-unsubscribe")
def unsubscribe_info(token: str = Query(default="")):
    return ok(mgmt.unsubscribe_info(settings.secret_key, token))


@router.post("/public/report-unsubscribe")
def unsubscribe(body: UnsubscribeBody):
    return ok(mgmt.unsubscribe(settings.secret_key, body.token))
