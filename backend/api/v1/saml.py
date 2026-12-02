"""SAML 2.0 sign-in endpoints (SP-initiated), the sibling of `/auth/sso`.

    GET  /auth/saml/start?email=   302 to the tenant's identity provider (public)
    POST /auth/saml/acs            the provider posts the signed Response here (public)

The configuration routes (admin only, written to the rows the sign-in reads):

    GET    /auth/saml/config        the tenant's configuration + what the IdP needs
    PUT    /auth/saml/config        save it; IdP given as pasted metadata XML or explicit fields
    DELETE /auth/saml/config        remove it
    GET    /auth/saml/sp-metadata   our service provider metadata, for the IdP's administrator

The tenant rules are the OIDC ones (`backend/auth/sso/service.py`): a domain
belongs to one tenant, new people are never administrators, roles map to analyst
or viewer only, and "require SSO" can only be switched on after an administrator
signed in through this very configuration. One more lock-out guard: while SSO is
required there is no password door, so a request that would change WHICH identity
provider is trusted (entity id, sign-on URL, or a certificate set sharing nothing
with the stored one) cannot also require SSO.

Everything else here ends in session issuance, which stays Python, and runs the
assertion validation in `backend/auth/saml/`.

Tag `auth`: an API key can never reach these.

The ACS answers with a 303 to `/auth/callback#code=...`, the same one-time
handoff social and OIDC sign-in use; `/auth/oauth/exchange` trades it for the
app's own tokens. A failure redirects to `/login?oauth_error=<code>`.
"""

from __future__ import annotations

import logging
from urllib.parse import parse_qs

from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.api.v1.auth import _check_rate
from backend.api.v1.trial import _client_address
from backend.auth.guards import CurrentUser, require_admin_even_if_suspended
from backend.auth.saml import config, service, store
from backend.auth.social import flow
from backend.auth.social.providers import SocialAuthError
from backend.auth.sso import service as sso_service
from backend.config import settings
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(prefix="/auth/saml", tags=["auth"])
log = logging.getLogger(__name__)

_COOKIE_PATH = "/api/v1/auth/saml"
# The base64 of the largest document `xmlsig` accepts, plus the other fields.
_MAX_FORM_BYTES = 768 * 1024


def _frontend() -> str:
    return settings.frontend_url.rstrip("/")


def _error_redirect(code: str, status_code: int = 302) -> RedirectResponse:
    """302 for the GET (`/start`); the ACS passes 303, so the browser that just
    POSTed to us follows with a GET and never re-sends the SAML response."""
    resp = RedirectResponse(f"{_frontend()}/login?oauth_error={code}", status_code=status_code)
    resp.delete_cookie(flow.BINDING_COOKIE, path=_COOKIE_PATH)
    return resp


def _rate(key: str, request: Request) -> None:
    _check_rate(f"{key}:{_client_address(request)}", max_attempts=20, window_secs=300)


@router.get("/start")
def start(request: Request, email: str = ""):
    try:
        _rate("saml-start", request)
    except AppError:
        return _error_redirect("too_many_attempts")
    try:
        url, started = service.begin(email)
    except SocialAuthError as exc:
        return _error_redirect(exc.code)
    except Exception:  # noqa: BLE001 - the person must land somewhere that says so
        log.exception("[saml] start failed")
        return _error_redirect("sso_failed")

    resp = RedirectResponse(url, status_code=302)
    secure = _frontend().startswith("https://")
    resp.set_cookie(
        flow.BINDING_COOKIE, started.binding,
        max_age=flow.FLOW_TTL_MINUTES * 60, path=_COOKIE_PATH, httponly=True,
        secure=secure,
        # The ACS request is a cross-site POST from the identity provider; a
        # Lax cookie is not sent on it. SameSite=None requires Secure, which
        # an https deployment has (an http one is a development setup).
        samesite="none" if secure else "lax",
    )
    return resp


async def _read_form(request: Request) -> dict[str, str] | None:
    """The urlencoded body, capped while it streams in. None when it is not
    the form the binding defines."""
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype != "application/x-www-form-urlencoded":
        return None
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > _MAX_FORM_BYTES:
        return None
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > _MAX_FORM_BYTES:
            return None
    try:
        parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True, max_num_fields=20,
                          strict_parsing=False)
    except (UnicodeDecodeError, ValueError):
        return None
    # A repeated field is ambiguous: refuse rather than pick one.
    if any(len(v) != 1 for v in parsed.values()):
        return None
    return {k: v[0] for k, v in parsed.items()}


@router.post("/acs")
async def acs(request: Request):
    try:
        _rate("saml-acs", request)
    except AppError:
        return _error_redirect("too_many_attempts", 303)

    form = await _read_form(request)
    if form is None:
        return _error_redirect("saml_response_invalid", 303)
    relay_state = form.get("RelayState")
    tenant_id = service.peek_tenant(relay_state)
    try:
        user, created = service.complete(
            relay_state, request.cookies.get(flow.BINDING_COOKIE), form.get("SAMLResponse"),
        )
    except SocialAuthError as exc:
        log.info("[saml] acs refused: %s", exc.code)
        if exc.code != "oauth_state_invalid":
            sso_service.record_refusal(tenant_id, exc.code)
        return _error_redirect(exc.code, 303)
    except Exception:  # noqa: BLE001
        log.exception("[saml] acs failed")
        return _error_redirect("sso_failed", 303)

    handoff = flow.issue_handoff(user, "sso", created)
    resp = RedirectResponse(f"{_frontend()}/auth/callback#code={handoff}", status_code=303)
    resp.delete_cookie(flow.BINDING_COOKIE, path=_COOKIE_PATH)
    return resp


# ── Administration ───────────────────────────────────────────────────────────

REASON = "changed_by_an_account_admin"


class SamlConfigBody(BaseModel):
    # The identity provider: pasted metadata, OR the three fields. Neither means
    # "keep the stored one".
    metadata_xml: Optional[str] = Field(None, max_length=config.MAX_METADATA_BYTES)
    idp_entity_id: Optional[str] = Field(None, max_length=1024)
    sso_url: Optional[str] = Field(None, max_length=2048)
    certificates: Optional[list[str]] = Field(None, max_length=20)
    allowed_domains: list[str] = Field(..., max_length=50)
    default_role: str = Field("viewer", max_length=20)
    enforce_sso: bool = False
    email_attribute: Optional[str] = Field(None, max_length=300)
    groups_attribute: Optional[str] = Field(None, max_length=300)
    group_roles: dict[str, Any] = Field(default_factory=dict, max_length=200)
    enabled: bool = True


@router.get("/config")
def get_config(user: CurrentUser = Depends(require_admin_even_if_suspended)):
    row = service.get_row(user.tenant_id)
    return ok({
        "instance_enabled": sso_service.instance_enabled(),
        "sp": {
            "entity_id": service.sp_entity_id(user.tenant_id),
            "acs_url": service.acs_url(),
        },
        "config": store.view(row, store.admin_has_signed_in(user.tenant_id)) if row else None,
    })


@router.get("/sp-metadata")
def sp_metadata(user: CurrentUser = Depends(require_admin_even_if_suspended)):
    if not sso_service.instance_enabled():
        raise AppError("sso_instance_disabled",
                       "Enterprise sign-in is not enabled on this installation.", status_code=409)
    xml = config.sp_metadata(service.sp_entity_id(user.tenant_id), service.acs_url())
    return Response(
        content=xml,
        media_type="application/samlmetadata+xml; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="stockai-saml-sp-metadata.xml"',
            "Cache-Control": "no-store",
        },
    )


@router.put("/config")
def put_config(body: SamlConfigBody, user: CurrentUser = Depends(require_admin_even_if_suspended)):
    saved = store.save_config(
        user.tenant_id, user.user_id, metadata_xml=body.metadata_xml,
        idp_entity_id=body.idp_entity_id, sso_url=body.sso_url, certificates=body.certificates,
        allowed_domains=body.allowed_domains, default_role=body.default_role,
        enforce_sso=body.enforce_sso, email_attribute=body.email_attribute,
        groups_attribute=body.groups_attribute, group_roles=body.group_roles,
        enabled=body.enabled,
    )
    record_event(user.tenant_id, user.user_id, "account.saml_config_changed",
                 resource="saml", details=saved, reason=REASON)
    row = service.get_row(user.tenant_id)
    return ok({"config": store.view(row, store.admin_has_signed_in(user.tenant_id)) if row else None})


@router.delete("/config")
def delete_config(user: CurrentUser = Depends(require_admin_even_if_suspended)):
    removed = store.delete_config(user.tenant_id)
    if removed is None:
        raise AppError("sso_not_configured", "No company sign-in is configured.", status_code=404)
    record_event(user.tenant_id, user.user_id, "account.saml_config_removed",
                 resource="saml", details={"idp_entity_id": removed}, reason=REASON)
    return ok({"removed": True})
