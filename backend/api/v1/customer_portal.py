"""
The customer portal: a private, read-only link where a corporate customer sees
ONLY their own commitments (`inventory/customer_portal_service.py`).

Tenant routes (`/customer-portal/...`, a person's JWT, never an API key): list
the customers that have commitments, create / list / read / revoke / reopen a
link, switch `share_dates`, and set the promised date the tenant chooses to show.

Public routes (`/customer-portal/public/{token}`) are unauthenticated on
purpose, the credential is the link: read the page, and answer a commitment with
"received" or "the date does not work". They are the mirror of the supplier
confirmation link (`supplier_portal.py`) and keep its model:

* every bad link (malformed, unknown, revoked, expired) answers the one
  identical 404, so links cannot be probed;
* rate limits per address AND per link, counted for every request whether or not
  the link is valid, so the 429 reveals nothing either;
* the body is capped before it is parsed and every field is bounded;
* EVERY answer, errors included, carries `Cache-Control: no-store`,
  `Referrer-Policy: no-referrer` and `X-Robots-Tag: noindex, nofollow`: the URL
  is the secret.

The tag is INTERNAL in `api/public_surface.py`: handing a customer a private
window onto the order book is a person's decision, recorded under their name.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.api.v1.auth import _check_rate
from backend.api.v1.trial import _client_address
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, require_analyst_or_above
from backend.errors import AppError
from backend.inventory import customer_portal_service as svc
from backend.inventory import po_confirmation_core as core
from backend.schemas.common import ok

log = logging.getLogger(__name__)

router = APIRouter(prefix="/customer-portal", tags=["customer-portal"])

# (max requests, window seconds). Generous for a person on a phone, hopeless for
# a script: reading the page a few times, answering once or twice.
_READ_PER_ADDRESS = (120, 600)
_READ_PER_LINK = (60, 600)
_WRITE_PER_ADDRESS = (20, 600)
_WRITE_PER_LINK = (10, 600)

_HARDENING = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


def _answer(status_code: int, payload: dict) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=jsonable_encoder(payload),
                        headers=_HARDENING)


def _error(exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "error_code": exc.code, "error_params": exc.params},
        headers=_HARDENING)


def _internal_error() -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred.", "error_code": "internal_error",
                 "error_params": {}},
        headers=_HARDENING)


def _limit(request: Request, token: str, kind: str) -> None:
    per_address, per_link = ((_READ_PER_ADDRESS, _READ_PER_LINK) if kind == "read"
                             else (_WRITE_PER_ADDRESS, _WRITE_PER_LINK))
    _check_rate(f"customer_portal:{kind}:ip:{_client_address(request)}",
                max_attempts=per_address[0], window_secs=per_address[1])
    if core.token_is_wellformed(token):
        # The key is a digest, never the token itself: rate rows must not become
        # a second copy of the credential.
        _check_rate(f"customer_portal:{kind}:link:{core.hash_token(token)[:24]}",
                    max_attempts=per_link[0], window_secs=per_link[1])


def _read_view(request: Request, token: str) -> dict:
    _limit(request, token, "read")
    return svc.public_view(token)


# ── Public routes (no login: the link is the credential) ─────────────────────

@router.get("/public/{token}")
def public_view(token: str, request: Request):
    """The page: this customer's commitments and nothing else."""
    try:
        return _answer(200, ok(_read_view(request, token)))
    except AppError as e:
        return _error(e)
    except Exception:  # noqa: BLE001
        log.exception("customer portal: public view failed")
        return _internal_error()


async def _read_capped(request: Request) -> bytes:
    """The request body, refusing anything over the cap before it is parsed."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > svc.MAX_BODY_BYTES:
        raise svc.too_large()
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > svc.MAX_BODY_BYTES:
            raise svc.too_large()
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/public/{token}/respond")
async def public_respond(token: str, request: Request):
    """The customer's answer about one commitment: `received`, or `date_objection`
    with a comment. Append-only; it never edits a commitment."""
    try:
        await run_in_threadpool(_limit, request, token, "write")
        # The link first: an unknown token is the same 404 whatever the body is.
        link = await run_in_threadpool(svc.resolve, token)
        if link is None:
            raise svc.unavailable()
        raw = await _read_capped(request)
        ack = svc.parse_ack(raw)
        status_code, data = await run_in_threadpool(
            svc.record_answer, link, ack, _client_address(request))
        return _answer(status_code, ok(data))
    except AppError as e:
        return _error(e)
    except Exception:  # noqa: BLE001
        log.exception("customer portal: public respond failed")
        return _internal_error()


# ── Tenant routes ────────────────────────────────────────────────────────────
# Portal routes are company-wide: a user limited to some warehouses cannot open
# every warehouse's orders to a customer, so they are refused.

def _writer(user: CurrentUser = Depends(require_analyst_or_above)) -> CurrentUser:
    wscope.require_company_wide(user)
    return user


class CreateLinkBody(BaseModel):
    customer: str = Field(min_length=1, max_length=svc.MAX_CUSTOMER_LENGTH)
    language: str = Field(default="es", pattern="^(es|en)$")
    share_dates: bool = False
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=svc.MAX_EXPIRES_DAYS)


class UpdateLinkBody(BaseModel):
    share_dates: bool


class PromisedDateBody(BaseModel):
    commitment_id: str = Field(min_length=1, max_length=64)
    promised_date: Optional[str] = Field(max_length=32)     # required; null clears it


@router.get("/customers")
def list_customers(user: CurrentUser = Depends(wscope.company_wide)):
    return ok(svc.customers(user.tenant_id))


@router.get("/links")
def list_links(user: CurrentUser = Depends(wscope.company_wide)):
    return ok(svc.list_links(user.tenant_id))


@router.post("/links", status_code=201)
def create_link(body: CreateLinkBody, user: CurrentUser = Depends(_writer)):
    link, token, url = svc.create_link(
        user.tenant_id, user.user_id, body.customer, body.language, body.share_dates,
        body.expires_in_days or svc.DEFAULT_EXPIRES_DAYS)
    return ok({"link": link, "token": token, "url": url})


@router.get("/links/{link_id}")
def get_link(link_id: str, user: CurrentUser = Depends(wscope.company_wide)):
    return ok(svc.get_link(user.tenant_id, link_id))


@router.patch("/links/{link_id}")
def update_link(link_id: str, body: UpdateLinkBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.update_link(user.tenant_id, user.user_id, link_id, body.share_dates))


@router.post("/links/{link_id}/revoke")
def revoke_link(link_id: str, user: CurrentUser = Depends(_writer)):
    return ok(svc.revoke_link(user.tenant_id, user.user_id, link_id))


@router.post("/links/{link_id}/reopen")
def reopen_link(link_id: str, user: CurrentUser = Depends(_writer)):
    return ok(svc.reopen_link(user.tenant_id, user.user_id, link_id))


@router.put("/links/{link_id}/promised-dates")
def set_promised_date(link_id: str, body: PromisedDateBody, user: CurrentUser = Depends(_writer)):
    return ok(svc.set_promised_date(user.tenant_id, user.user_id, link_id, body.commitment_id,
                                    body.promised_date))
