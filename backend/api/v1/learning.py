"""Employee training ("Capacitación", learning.stockai.es).

- `POST /learning/attempts`: a person records a finished test. Open to every
  role, viewers included: training is for everybody, and recording one's own
  test changes no business data. The server scores it.
- `GET /learning/me`: the caller's own progress and certificate data.
- `GET /learning/team`: every person's progress, for an administrator.

An INTERNAL router tag (`backend/api/public_surface.py`): a key is not a person
and never takes a test.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.auth.guards import CurrentUser, get_current_user, require_admin
from backend.errors import AppError
from backend.learning import service
from backend.learning.catalog import MAX_QUESTIONS, MODULES
from backend.schemas.common import ok

router = APIRouter(prefix="/learning", tags=["learning"])


class AttemptBody(BaseModel):
    module: str
    # The option picked for each question, as its index in the copy's order.
    picks: list[int] = Field(default_factory=list)
    lang: Optional[str] = None


@router.post("/attempts")
async def record_attempt(body: AttemptBody, user: CurrentUser = Depends(get_current_user)):
    if body.module not in MODULES:
        raise AppError("learning_unknown_module", "That training module does not exist.",
                       status_code=422, params={"module": body.module})
    if not 1 <= len(body.picks) <= MAX_QUESTIONS or any(p < 0 or p > 9 for p in body.picks):
        raise AppError("learning_invalid_answers", "The answers sent do not match a test.",
                       status_code=422)
    lang = body.lang if body.lang in ("es", "en", "pt") else None
    data = await run_in_threadpool(
        service.record_attempt, user.tenant_id, user.user_id, body.module, body.picks, lang,
    )
    return ok(data)


@router.get("/me")
async def my_progress(user: CurrentUser = Depends(get_current_user)):
    return ok(await run_in_threadpool(service.my_progress, user.tenant_id, user.user_id))


@router.get("/team")
async def team_progress(user: CurrentUser = Depends(require_admin)):
    return ok(await run_in_threadpool(service.team_progress, user.tenant_id))


# ── Public certification (no StockAI account) ────────────────────────────────
# A candidate proves an email with a code and then carries `X-Learning-Token`.
# These routes take no StockAI credential at all (public_surface rule 3).

from fastapi import Header  # noqa: E402

from backend.learning import certification as cert  # noqa: E402


class CodeBody(BaseModel):
    email: str
    full_name: str
    lang: Optional[str] = None


class VerifyBody(BaseModel):
    email: str
    code: str


class SubmitBody(BaseModel):
    # The position picked in each question's shown options; null = left blank.
    answers: list[Optional[int]]


class StartBody(BaseModel):
    lang: Optional[str] = None


def _valid_email(email: str) -> bool:
    e = cert.normalize_email(email)
    return 3 <= len(e) <= 254 and "@" in e and "." in e.split("@")[-1] and " " not in e


# Ceilings on the code mail, besides the per-address one: the IP bucket is a
# speed bump (the forwarded address can be forged, see api/v1/trial.py), the
# global bucket is the real ceiling on what this endpoint can make us send.
CODE_PER_IP_PER_HOUR = 10
CODE_GLOBAL_PER_HOUR = 300
LOOKUPS_PER_IP_PER_MINUTE = 60


@router.post("/certification/code")
async def certification_code(body: CodeBody, request: Request):
    from backend.api.v1.auth import _check_rate
    from backend.api.v1.trial import _client_address
    from backend.notifications import email as mail
    name = cert.clean_name(body.full_name or "")
    if not _valid_email(body.email):
        raise AppError("learning_email_invalid", "That email address is not valid.", status_code=422)
    if not 2 <= len(name) <= 120:
        raise AppError("learning_name_invalid", "Write the name that goes on the certificate.", status_code=422)
    if not mail.is_configured():
        # Degrade out loud: without a mail transport nobody can certify.
        raise AppError("learning_email_unavailable", "Email is not configured on this installation.",
                       status_code=503)
    _check_rate(f"learning-code:{cert.normalize_email(body.email)}", max_attempts=3, window_secs=900)
    _check_rate(f"learning-code-ip:{_client_address(request)}", max_attempts=CODE_PER_IP_PER_HOUR, window_secs=3600)
    _check_rate("learning-code-global", max_attempts=CODE_GLOBAL_PER_HOUR, window_secs=3600)
    code = await run_in_threadpool(cert.issue_code, body.email, name, body.lang)
    sent = await run_in_threadpool(mail.send_learning_code, cert.normalize_email(body.email), code,
                                   body.lang or "es")
    if not sent:
        raise AppError("learning_email_failed", "The code could not be sent to that address.", status_code=502)
    from backend.config import OTP_EXPIRE_MINUTES
    return ok({"sent": True, "expires_in_minutes": OTP_EXPIRE_MINUTES})


@router.post("/certification/verify")
async def certification_verify(body: VerifyBody):
    from backend.api.v1.auth import _check_rate
    _check_rate(f"learning-otp:{cert.normalize_email(body.email)}", max_attempts=10, window_secs=600)
    token = await run_in_threadpool(cert.verify_code, body.email, body.code)
    candidate = await run_in_threadpool(cert.candidate_for_token, token)
    return ok({"token": token, **await run_in_threadpool(cert.status, candidate)})


@router.get("/certification/me")
async def certification_me(x_learning_token: Optional[str] = Header(default=None)):
    candidate = await run_in_threadpool(cert.candidate_for_token, x_learning_token)
    return ok(await run_in_threadpool(cert.status, candidate))


@router.post("/certification/exams")
async def certification_start(body: StartBody, x_learning_token: Optional[str] = Header(default=None)):
    candidate = await run_in_threadpool(cert.candidate_for_token, x_learning_token)
    return ok(await run_in_threadpool(cert.start_exam, candidate, body.lang))


@router.put("/certification/exams/{exam_id}/answers")
async def certification_save(exam_id: str, body: SubmitBody,
                             x_learning_token: Optional[str] = Header(default=None)):
    candidate = await run_in_threadpool(cert.candidate_for_token, x_learning_token)
    return ok(await run_in_threadpool(cert.save_answers, candidate, exam_id, body.answers))


@router.post("/certification/exams/{exam_id}/submit")
async def certification_submit(exam_id: str, body: SubmitBody,
                               x_learning_token: Optional[str] = Header(default=None)):
    candidate = await run_in_threadpool(cert.candidate_for_token, x_learning_token)
    return ok(await run_in_threadpool(cert.submit_exam, candidate, exam_id, body.answers))


@router.delete("/certification/me")
async def certification_erase(x_learning_token: Optional[str] = Header(default=None)):
    candidate = await run_in_threadpool(cert.candidate_for_token, x_learning_token)
    await run_in_threadpool(cert.erase_candidate, candidate)
    return ok({"erased": True})


@router.get("/certificates/{code}")
async def certificate_public(code: str, request: Request):
    from backend.api.v1.auth import _check_rate
    from backend.api.v1.trial import _client_address
    _check_rate(f"learning-lookup-ip:{_client_address(request)}", max_attempts=LOOKUPS_PER_IP_PER_MINUTE,
                window_secs=60)
    return ok(await run_in_threadpool(cert.public_certificate, code))


@router.get("/certificates/{code}/pdf")
async def certificate_pdf(code: str, request: Request):
    """The certificate as a PDF download. Public like the verification page:
    the code is what its holder shares."""
    from fastapi.responses import Response
    from backend.api.v1.auth import _check_rate
    from backend.api.v1.trial import _client_address
    _check_rate(f"learning-lookup-ip:{_client_address(request)}", max_attempts=LOOKUPS_PER_IP_PER_MINUTE,
                window_secs=60)
    pdf, filename = await run_in_threadpool(cert.certificate_pdf, code)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "no-store"})

