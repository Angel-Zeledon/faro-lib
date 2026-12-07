"""Accounting-system connections (QuickBooks Online, Xero) — beta, read-only.

    GET    /accounting/vendors                      which connectors this installation offers
    GET    /accounting/connections                  the company's connections (never credentials)
    POST   /accounting/oauth/start                  begin the vendor's authorisation
    GET    /accounting/oauth/callback               the vendor sends the person back here
    POST   /accounting/connections/{id}/company     pick the Xero organisation (several authorised)
    POST   /accounting/connections/{id}/test        staged probe
    POST   /accounting/connections/{id}/preview     what an import would change; writes no data
    POST   /accounting/connections/{id}/import      first import / import now
    PATCH  /accounting/connections/{id}             name, interval, pause
    DELETE /accounting/connections/{id}             stop and forget the credentials
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from backend import audit
from backend.accounting import service
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.config import settings
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(prefix="/accounting", tags=["accounting"])
log = logging.getLogger(__name__)

BINDING_COOKIE = "stockai_accounting_binding"
_COOKIE_PATH = "/api/v1/accounting"


class OauthStart(BaseModel):
    vendor: str = Field(max_length=20)
    name: Optional[str] = Field(default=None, max_length=100)


class CompanyChoice(BaseModel):
    company_id: str = Field(max_length=100)


class ConnectionPatch(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    enabled: Optional[bool] = None
    interval_minutes: Optional[int] = None


def _frontend() -> str:
    return settings.frontend_url.rstrip("/")


@router.get("/vendors")
def list_vendors(user: CurrentUser = Depends(get_current_user)):
    return ok(service.vendors(user.tenant_id))


@router.get("/connections")
def list_connections(user: CurrentUser = Depends(get_current_user)):
    return ok(service.list_connections(user.tenant_id))


@router.post("/oauth/start")
def oauth_start(body: OauthStart, request: Request, user: CurrentUser = Depends(require_analyst_or_above)):
    out, binding = service.oauth_start(user.tenant_id, user.user_id, body.vendor, body.model_dump())
    audit.note(request, target_id=out["connection_id"], after={"vendor": body.vendor})
    resp = JSONResponse(ok(out))
    resp.set_cookie(BINDING_COOKIE, binding, max_age=service.OAUTH_TTL_MINUTES * 60, path=_COOKIE_PATH,
                    httponly=True, secure=_frontend().startswith("https://"), samesite="lax")
    return resp


@router.get("/oauth/callback")
def oauth_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None,
                   error: Optional[str] = None, realmId: Optional[str] = None):  # noqa: N803 - Intuit's name
    """The vendor's redirect. Public by nature (a browser navigation carries no
    bearer token): the single-use `state` plus the cookie set at start bind it to
    the company and browser that began the connection."""
    try:
        if error:
            raise AppError("accounting_oauth_denied", "The authorisation was declined.", status_code=409)
        row = service.oauth_finish(state or "", request.cookies.get(BINDING_COOKIE), code or "", realmId)
        target = f"{_frontend()}/archivos?accounting={row['id']}"
    except AppError as exc:
        target = f"{_frontend()}/archivos?accounting_error={exc.code}"
    except Exception:  # noqa: BLE001 - a browser redirect must always land somewhere readable
        log.exception("accounting oauth callback failed")
        target = f"{_frontend()}/archivos?accounting_error=accounting_oauth_failed"
    resp = RedirectResponse(target, status_code=302)
    resp.delete_cookie(BINDING_COOKIE, path=_COOKIE_PATH)
    return resp


@router.post("/connections/{connection_id}/company")
def choose_company(connection_id: str, body: CompanyChoice, request: Request,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    out = service.choose_company(user.tenant_id, connection_id, body.company_id)
    audit.note(request, target_id=out["id"], after={"company": out.get("company_name")})
    return ok(out)


@router.post("/connections/{connection_id}/test")
def test_connection(connection_id: str, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    result = service.test(user.tenant_id, connection_id)
    audit.note(request, target_id=connection_id, after={"ok": result["ok"], "failed_step": result["failed_step"]})
    return ok(result)


@router.post("/connections/{connection_id}/preview")
def preview(connection_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    return ok(service.preview(user.tenant_id, connection_id))


@router.post("/connections/{connection_id}/import")
def import_now(connection_id: str, request: Request, user: CurrentUser = Depends(require_analyst_or_above)):
    """First import, or import now. A failed run is a state, not a 500; an import
    past the plan's SKU ceiling is refused with PLAN_LIMIT_REACHED (403)."""
    stats = service.apply_now(user.tenant_id, connection_id)
    audit.note(request, target_id=connection_id, after={"error": stats.get("error"),
                                                        "items": stats.get("items_read")})
    return ok({"run": stats, "connection": service.public(service.get(user.tenant_id, connection_id))})


@router.patch("/connections/{connection_id}")
def patch_connection(connection_id: str, body: ConnectionPatch, request: Request,
                     user: CurrentUser = Depends(require_analyst_or_above)):
    changes = body.model_dump(exclude_none=True)
    before = service.public(service.get(user.tenant_id, connection_id))
    updated = service.update(user.tenant_id, connection_id, changes)
    audit.note(request, target_id=connection_id, before={k: before.get(k) for k in changes},
               after={k: updated.get(k) for k in changes})
    return ok(updated)


@router.delete("/connections/{connection_id}")
def delete_connection(connection_id: str, request: Request,
                      user: CurrentUser = Depends(require_analyst_or_above)):
    row = service.delete(user.tenant_id, connection_id)
    audit.note(request, target_id=connection_id, label=row["name"], before={"vendor": row["vendor"]})
    return ok({"deleted": True})
