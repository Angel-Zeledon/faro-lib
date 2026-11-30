"""Online-store connections (Shopify, MercadoLibre, Tiendanube) — beta, read-only.

    GET    /commerce/vendors                    which connectors this installation offers
    GET    /commerce/connections                the company's connections (never credentials)
    POST   /commerce/connections                save a Shopify connection (domain + token)
    POST   /commerce/probe                      "Probar conexión" on credentials not saved yet
    POST   /commerce/oauth/start                begin MercadoLibre / Tiendanube authorisation
    GET    /commerce/oauth/callback             the vendor sends the person back here
    POST   /commerce/connections/{id}/test      staged probe of a saved connection
    POST   /commerce/connections/{id}/preview   what a sync would bring; writes nothing
    POST   /commerce/connections/{id}/sync      first sync / sync now
    PATCH  /commerce/connections/{id}           interval, window, stock on/off, pause
    DELETE /commerce/connections/{id}           stop and forget the credentials
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from backend import audit
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.commerce import service
from backend.config import settings
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(prefix="/commerce", tags=["commerce"])
log = logging.getLogger(__name__)

BINDING_COOKIE = "stockai_commerce_binding"
_COOKIE_PATH = "/api/v1/commerce"


class _Settings(BaseModel):
    interval_minutes: Optional[int] = None
    window_days: Optional[int] = None
    history_days: Optional[int] = None
    reforecast_on_change: Optional[bool] = None
    sync_stock: Optional[bool] = None


class ShopifyCreate(_Settings):
    name: Optional[str] = Field(default=None, max_length=100)
    shop_domain: str = Field(max_length=300)
    access_token: str = Field(max_length=300)


class ProbeBody(BaseModel):
    vendor: str = Field(max_length=20)
    shop_domain: Optional[str] = Field(default=None, max_length=300)
    access_token: Optional[str] = Field(default=None, max_length=300)


class OauthStart(BaseModel):
    vendor: str = Field(max_length=20)
    name: Optional[str] = Field(default=None, max_length=100)
    country: Optional[str] = Field(default=None, max_length=2)
    sync_stock: bool = False


class ConnectionPatch(_Settings):
    name: Optional[str] = Field(default=None, max_length=100)
    enabled: Optional[bool] = None


def _frontend() -> str:
    return settings.frontend_url.rstrip("/")


@router.get("/vendors")
def list_vendors(user: CurrentUser = Depends(get_current_user)):
    return ok(service.vendors(user.tenant_id))


@router.get("/connections")
def list_connections(user: CurrentUser = Depends(get_current_user)):
    return ok(service.list_connections(user.tenant_id))


@router.post("/connections")
def create_connection(body: ShopifyCreate, request: Request,
                      user: CurrentUser = Depends(require_analyst_or_above)):
    created = service.create_shopify(user.tenant_id, user.user_id, body.model_dump(exclude_none=True))
    audit.note(request, target_id=created["id"], label=created["name"],
               after={"vendor": created["vendor"], "shop": created["shop_ref"]})
    return ok(created)


@router.post("/probe")
def probe(body: ProbeBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """The staged check on credentials that are not saved. Reads one order and
    one stock row at most; stores nothing."""
    return ok(service.probe_credentials(body.vendor, body.model_dump()))


@router.post("/oauth/start")
def oauth_start(body: OauthStart, request: Request, user: CurrentUser = Depends(require_analyst_or_above)):
    from fastapi.responses import JSONResponse
    out, binding = service.oauth_start(user.tenant_id, user.user_id, body.vendor, body.model_dump())
    audit.note(request, target_id=out["connection_id"], after={"vendor": body.vendor})
    resp = JSONResponse(ok(out))
    resp.set_cookie(BINDING_COOKIE, binding, max_age=service.OAUTH_TTL_MINUTES * 60, path=_COOKIE_PATH,
                    httponly=True, secure=_frontend().startswith("https://"), samesite="lax")
    return resp


@router.get("/oauth/callback")
def oauth_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None,
                   error: Optional[str] = None):
    """The vendor's redirect. Public by nature (a browser navigation carries no
    bearer token): the single-use `state` plus the cookie set at start bind it to
    the company and browser that began the connection."""
    try:
        if error:
            raise AppError("commerce_oauth_denied", "The authorisation was declined.", status_code=409)
        row = service.oauth_finish(state or "", request.cookies.get(BINDING_COOKIE), code or "")
        target = f"{_frontend()}/archivos?store={row['id']}"
    except AppError as exc:
        target = f"{_frontend()}/archivos?store_error={exc.code}"
    except Exception:  # noqa: BLE001 - a browser redirect must always land somewhere readable
        log.exception("commerce oauth callback failed")
        target = f"{_frontend()}/archivos?store_error=commerce_oauth_failed"
    resp = RedirectResponse(target, status_code=302)
    resp.delete_cookie(BINDING_COOKIE, path=_COOKIE_PATH)
    return resp


@router.post("/connections/{connection_id}/test")
def test_connection(connection_id: str, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    result = service.test(user.tenant_id, connection_id)
    audit.note(request, target_id=connection_id, after={"ok": result["ok"], "failed_step": result["failed_step"]})
    return ok(result)


@router.post("/connections/{connection_id}/preview")
def preview(connection_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    return ok(service.preview(user.tenant_id, connection_id))


@router.post("/connections/{connection_id}/sync")
def sync(connection_id: str, request: Request, user: CurrentUser = Depends(require_analyst_or_above)):
    """First sync, or sync now. A failed run is a state, not a 500."""
    stats = service.run_now(user.tenant_id, connection_id)
    audit.note(request, target_id=connection_id, after={"error": stats.get("error"),
                                                        "changed": stats.get("changed")})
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
    audit.note(request, target_id=connection_id, label=row["name"],
               before={"dataset_id": row.get("sales_dataset_id")})
    return ok({"deleted": True, "dataset_id": row.get("sales_dataset_id")})
