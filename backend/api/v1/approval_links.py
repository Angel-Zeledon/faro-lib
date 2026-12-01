"""
Approve or reject a purchase order from a message, with no login: public on
purpose, credential = the link.

    GET  /approval-links/{token}            the confirmation page's data (reads only)
    POST /approval-links/{token}/decision   `{decision, comment?}`, an explicit POST

The links themselves are issued with the approval request and re-sent or revoked
by `POST /inventory/po/{id}/approval/links[/revoke]` (`api/v1/po_approvals.py`).
Everything that makes an open route like this safe lives in
`inventory/po_approval_link_service.py`: a 256-bit token stored only as a hash,
bound to one approver and one request, single use, expiring, one neutral 404 for
every bad link, per-address and per-link rate limits that count valid and
invalid links alike, and a decision that runs through the very function the app
uses.

A GET changes nothing (not even a "viewed" mark): a mail scanner that prefetches
the URL must not decide anything. The URL is the secret, so every answer,
errors included, says not to cache it, not to send it on as a referrer and not
to index it.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from backend.activity.events import record_event
from backend.api.v1.trial import _client_address
from backend.errors import AppError
from backend.inventory import po_approval_link_service as links
from backend.schemas.common import ok

router = APIRouter(prefix="/approval-links", tags=["approval-links"])

_NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
             "X-Robots-Tag": "noindex, nofollow"}


def _answer(content: dict, status_code: int = 200) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=jsonable_encoder(content), headers=_NO_STORE)


def _refusal(exc: AppError) -> JSONResponse:
    return _answer({"detail": exc.message, "error_code": exc.code, "error_params": exc.params},
                   exc.status_code)


async def _read_capped(request: Request) -> bytes:
    """The request body, refusing anything over the cap before it is all read."""
    too_large = AppError("approval_link_body_too_large", "The answer is too large", status_code=413,
                         params={"max_kb": links.MAX_BODY_BYTES // 1024})
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > links.MAX_BODY_BYTES:
        raise too_large
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > links.MAX_BODY_BYTES:
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)


def _view(address: str, token: str) -> dict:
    links.limit(address, token, write=False)
    return links.view(token)


@router.get("/{token}")
async def get_page(token: str, request: Request):
    """The order summary the approver decides on: a whitelist, never cost data."""
    try:
        return _answer(ok(await run_in_threadpool(_view, _client_address(request), token)))
    except AppError as exc:
        return _refusal(exc)


@router.post("/{token}/decision")
async def decide(token: str, request: Request):
    try:
        await run_in_threadpool(links.limit, _client_address(request), token, write=True)
        raw = await _read_capped(request)
        return _answer(ok(await run_in_threadpool(_decide_after_limit, token, raw)))
    except AppError as exc:
        return _refusal(exc)


def _decide_after_limit(token: str, raw: bytes) -> dict:
    # The rate limit already counted this request (before the body was read).
    done = links.decide_with_token(token, raw)
    outcome, decider = done.pop("outcome"), done.pop("decider")
    if outcome.get("changed"):
        record_event(
            decider.tenant_id, decider.user_id,
            "purchase.approval_approved" if done["decision"] == "approved"
            else "purchase.approval_rejected",
            resource=outcome["po_log_id"],
            details={"reference": done["reference"], "value": outcome.get("amount"),
                     "decision_comment": outcome.get("comment"),
                     "on_behalf_of": outcome.get("on_behalf_of_name"),
                     "channel": outcome.get("channel")})
    return done
