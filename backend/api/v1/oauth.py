"""OAuth 2.1 for the MCP endpoint: what lets a person add StockAI as a custom
connector in claude.ai, Claude Desktop or ChatGPT.

The dance, as an MCP client performs it:

1. `POST /api/v1/mcp` with no token → 401 whose `WWW-Authenticate` names the
   protected-resource metadata (RFC 9728), which names this server (RFC 8414).
2. `POST /oauth/register` (RFC 7591): the client registers itself; nobody is
   signed in yet, so it is rate limited per address.
3. `GET /oauth/authorize`: validated here, then parked server-side and the
   browser sent to the app's consent page, `/autorizar?request=<id>`. A request
   whose client or redirect URI cannot be trusted is never redirected to that
   URI: the browser lands on /autorizar with an error code instead.
4. On /autorizar the signed-in person sees who is asking, where the answer goes
   and which company is being connected, and decides
   (`POST /oauth/authorize/decision`, their JWT). The answer is the URL to send
   the browser to: the client's redirect URI with `code` + `state`, or
   `error=access_denied`.
5. `POST /oauth/token`: the code (PKCE S256, one use, ten minutes) for an
   access token (`sat_…`, one hour) and a refresh token (`srt_…`, thirty days,
   rotated on every use; replaying an old one ends the connection).

The access token is then accepted wherever an `sk_live_*` key is
(`backend/auth/guards.py`). `GET/DELETE /oauth/grants` list and revoke the
connections ("Aplicaciones conectadas" on the API keys screen).
"""
from __future__ import annotations

import json
import logging
from typing import Optional
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from backend.activity.events import record_event
from backend.api.v1.auth import _check_rate
from backend.api.v1.trial import _client_address
from backend.auth.guards import CurrentUser, get_current_user
from backend.errors import AppError
from backend.oauth import service as oauth
from backend.oauth.service import OAuthError
from backend.schemas.common import ok

router = APIRouter(prefix="/oauth", tags=["oauth"])
# Mounted at the ROOT, not under /api/v1: RFC 8414 and RFC 9728 put the
# documents at /.well-known/... of the issuer and of the resource. The Next.js
# server (Frontend/next.config.mjs) forwards these paths here.
well_known_router = APIRouter(tags=["oauth-metadata"])
log = logging.getLogger(__name__)

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

# How many clients one address may register per hour. A registration costs one
# row; real clients register once per installation of themselves.
REGISTER_MAX_PER_HOUR = 20


def _oauth_error(exc: OAuthError) -> JSONResponse:
    headers = dict(_NO_STORE)
    if exc.status == 401:
        headers["WWW-Authenticate"] = 'Basic realm="stockai-oauth"'
    return JSONResponse(
        status_code=exc.status,
        content={"error": exc.error, "error_description": exc.description},
        headers=headers,
    )


async def _form(request: Request) -> dict:
    """The form body as a flat dict. Parsed by hand so the token endpoint does
    not depend on python-multipart; a repeated parameter is a malformed request
    (RFC 6749 §3.2), answered as such rather than silently taking one copy."""
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    raw = (await request.body()).decode("utf-8", "replace")
    if ctype == "application/json":
        try:
            data = json.loads(raw or "{}")
        except ValueError:
            raise OAuthError("invalid_request", "Body is not valid JSON.")
        if not isinstance(data, dict):
            raise OAuthError("invalid_request", "Body must be an object.")
        return {k: v for k, v in data.items() if isinstance(v, str)}
    parsed = parse_qs(raw, keep_blank_values=True)
    for key, values in parsed.items():
        if len(values) > 1:
            raise OAuthError("invalid_request", f"Parameter {key!r} was sent more than once.")
    return {k: v[0] for k, v in parsed.items()}


# ── Discovery ────────────────────────────────────────────────────────────────

@well_known_router.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@well_known_router.get("/.well-known/oauth-protected-resource/api/v1/mcp", include_in_schema=False)
def protected_resource_metadata():
    return JSONResponse(oauth.protected_resource_metadata())


@well_known_router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
def authorization_server_metadata():
    return JSONResponse(oauth.authorization_server_metadata())


@well_known_router.get("/.well-known/openid-configuration", include_in_schema=False)
def openid_configuration():
    return JSONResponse(oauth.openid_configuration())


# ── Registration (RFC 7591) ──────────────────────────────────────────────────

@router.post("/register", summary="Register an OAuth client (RFC 7591)")
async def register(request: Request):
    address = _client_address(request)
    try:
        _check_rate(f"oauth_register:{address}", max_attempts=REGISTER_MAX_PER_HOUR,
                    window_secs=3600)
    except AppError:
        return JSONResponse(
            status_code=429,
            content={"error": "slow_down", "error_description": "Too many registrations from this address."},
            headers={"Retry-After": "3600", **_NO_STORE},
        )
    try:
        meta = json.loads((await request.body()) or b"{}")
    except ValueError:
        return _oauth_error(OAuthError("invalid_client_metadata", "Body is not valid JSON."))
    try:
        out = oauth.register_client(meta, address)
    except OAuthError as exc:
        return _oauth_error(exc)
    log.info("[oauth] client registered id=%s name=%r method=%s",
             out["client_id"], out["client_name"], out["token_endpoint_auth_method"])
    return JSONResponse(status_code=201, content=out, headers=_NO_STORE)


# ── Authorization ────────────────────────────────────────────────────────────

def _consent_page(**params) -> str:
    from urllib.parse import urlencode
    return f"{oauth.issuer()}/autorizar?{urlencode(params)}"


@router.get("/authorize", summary="Start an authorization (browser redirect)")
def authorize(
    client_id: Optional[str] = Query(None),
    redirect_uri: Optional[str] = Query(None),
    response_type: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    scope: Optional[str] = Query(None),
    code_challenge: Optional[str] = Query(None),
    code_challenge_method: Optional[str] = Query(None),
    resource: Optional[str] = Query(None),
):
    # Until the client and its redirect URI are known good, nothing is sent to
    # that URI (RFC 6749 §4.1.2.1): it could be anybody's.
    client = oauth.get_client(client_id)
    if client is None:
        return RedirectResponse(_consent_page(error="unknown_client"), status_code=302)
    if not redirect_uri:
        if len(client["redirect_uris"]) != 1:
            return RedirectResponse(_consent_page(error="invalid_redirect_uri"), status_code=302)
        redirect_uri = client["redirect_uris"][0]
    if not oauth.redirect_uri_registered(client["redirect_uris"], redirect_uri):
        return RedirectResponse(_consent_page(error="invalid_redirect_uri"), status_code=302)

    def back(error: str, description: str) -> RedirectResponse:
        return RedirectResponse(oauth.with_params(redirect_uri, {
            "error": error, "error_description": description, "state": state,
            "iss": oauth.issuer(),
        }), status_code=302)

    if response_type != "code":
        return back("unsupported_response_type", "Only response_type=code is supported.")
    if not code_challenge or code_challenge_method != "S256":
        return back("invalid_request", "PKCE with code_challenge_method=S256 is required.")
    if not (43 <= len(code_challenge) <= 128):
        return back("invalid_request", "code_challenge has the wrong length for S256.")
    try:
        bound = oauth.check_resource(resource)
    except OAuthError as exc:
        return back(exc.error, exc.description)
    if state is not None and len(state) > 1000:
        return back("invalid_request", "state is too long.")

    request_id = oauth.create_request(
        client["id"], redirect_uri, oauth.scope_level(scope), state, code_challenge, bound,
    )
    return RedirectResponse(_consent_page(request=request_id), status_code=302)


def _tenant_name(tenant_id: str) -> Optional[str]:
    from backend.db.connection import query_one
    row = query_one("SELECT name FROM tenants WHERE id = %s", (tenant_id,))
    return (row or {}).get("name")


def _person(user: CurrentUser) -> CurrentUser:
    """Approving or reviewing a connection is a person's act. A machine
    credential never gets here (the `oauth` tag is internal, so `get_current_user`
    already refused it); this is the second lock on the same door."""
    if user.is_machine:
        raise AppError("api_key_route_not_exposed",
                       "This endpoint cannot be called with an API key.", status_code=403)
    return user


def _request_gone() -> AppError:
    return AppError(
        "oauth_request_expired",
        "This authorization request has expired or was already answered. Start the "
        "connection again from the app that asked.",
        status_code=410,
    )


@router.get("/authorize/requests/{request_id}", summary="What the consent page shows")
def authorize_request(request_id: str, user: CurrentUser = Depends(get_current_user)):
    _person(user)
    req = oauth.get_request(request_id)
    if req is None:
        raise _request_gone()
    from backend.entitlements.service import tenant_has_feature
    can_write = user.role in ("admin", "analyst")
    return ok({
        "client_name": req["client_name"],
        "client_uri": req.get("client_uri"),
        "redirect_host": oauth.redirect_host(req["redirect_uri"]),
        "tenant_name": _tenant_name(user.tenant_id),
        "user_role": user.role,
        "requested_level": req["scope"],
        "can_write": can_write,
        # MCP is a paid feature: the page shows the "write to us" card instead
        # of the buttons, and the decision endpoint refuses the same way.
        "feature_available": tenant_has_feature(user.tenant_id, "mcp"),
    })


class DecisionBody(BaseModel):
    request_id: str
    approve: bool
    # 'read' | 'write'. Omitted: what the client asked for, capped by the role.
    level: Optional[str] = None


@router.post("/authorize/decision", summary="Approve or deny a pending authorization")
def authorize_decision(body: DecisionBody, user: CurrentUser = Depends(get_current_user)):
    _person(user)
    req = oauth.get_request(body.request_id)
    if req is None:
        raise _request_gone()

    if not body.approve:
        from backend.db.connection import transaction
        with transaction() as conn:
            consumed = oauth.consume_request(body.request_id, conn)
        if consumed is None:
            raise _request_gone()
        return ok({"redirect_url": oauth.with_params(consumed["redirect_uri"], {
            "error": "access_denied",
            "error_description": "The user denied the request.",
            "state": consumed["state"], "iss": oauth.issuer(),
        })})

    level = body.level or req["scope"]
    if level not in ("read", "write"):
        raise AppError("oauth_invalid_level", "level must be 'read' or 'write'.", status_code=422)
    if level == "write" and user.role not in ("admin", "analyst"):
        # Checked before anything is consumed: a viewer who tries is told why,
        # and can still approve read access from the same page.
        raise AppError(
            "oauth_write_not_allowed",
            "Your role can only grant read access.",
            status_code=403, params={"role": user.role},
        )
    from backend.entitlements.service import ensure_feature
    ensure_feature(user.tenant_id, "mcp")

    from backend.db.connection import transaction
    with transaction() as conn:
        consumed = oauth.consume_request(body.request_id, conn)
        if consumed is None:
            raise _request_gone()
        code = oauth.issue_code(consumed, user.tenant_id, user.user_id, level, conn)
    log.info("[oauth] code issued client=%s tenant=%s level=%s",
             consumed["client_id"], user.tenant_id, level)
    return ok({"redirect_url": oauth.with_params(consumed["redirect_uri"], {
        "code": code, "state": consumed["state"], "iss": oauth.issuer(),
    })})


# ── Tokens ───────────────────────────────────────────────────────────────────

def _record_created(facts: dict) -> None:
    record_event(
        facts["tenant_id"], facts["user_id"], "account.oauth_grant_created",
        resource=facts["client_name"], reason="connected_by_a_person",
        details={"client_name": facts["client_name"], "level": facts["scope"]},
    )


def _record_revoked(facts: dict, actor: Optional[str] = None) -> None:
    reason = {
        "refresh_token_reused": "oauth_token_replayed",
        "authorization_code_reused": "oauth_token_replayed",
    }.get(facts["reason"], "revoked_by_a_person")
    record_event(
        facts["tenant_id"], actor or facts["user_id"], "account.oauth_grant_revoked",
        resource=facts["id"], reason=reason,
        details={"client_name": facts["client_name"]},
    )


@router.post("/token", summary="Exchange a code or a refresh token (RFC 6749)")
async def token(request: Request):
    try:
        form = await _form(request)
        creds = oauth.credentials_from(request.headers.get("authorization"), form)
        client = oauth.authenticate_client(creds)
        grant_type = form.get("grant_type")
        if grant_type == "authorization_code":
            outcome = oauth.exchange_code(
                client, form.get("code"), form.get("redirect_uri"),
                form.get("code_verifier"), form.get("resource"),
            )
        elif grant_type == "refresh_token":
            outcome = oauth.refresh(
                client, form.get("refresh_token"), form.get("scope"), form.get("resource"),
            )
        else:
            raise OAuthError("unsupported_grant_type",
                             "grant_type must be authorization_code or refresh_token.")
    except OAuthError as exc:
        return _oauth_error(exc)

    # Recorded after the transaction committed, never inside it: an activity row
    # must not outlive a rolled-back grant, nor roll one back by failing.
    if outcome.created:
        _record_created(outcome.created)
    if outcome.revoked:
        log.warning("[oauth] grant %s revoked: %s", outcome.revoked["id"], outcome.revoked["reason"])
        _record_revoked(outcome.revoked)
    if outcome.error is not None:
        return _oauth_error(outcome.error)
    return JSONResponse(outcome.response, headers=_NO_STORE)


@router.post("/revoke", summary="Revoke a token (RFC 7009)")
async def revoke(request: Request):
    try:
        form = await _form(request)
        creds = oauth.credentials_from(request.headers.get("authorization"), form)
        client = oauth.authenticate_client(creds)
    except OAuthError as exc:
        return _oauth_error(exc)
    revoked = oauth.revoke_token(client, form.get("token"))
    if revoked:
        _record_revoked(revoked)
    # 200 whether or not the token existed (RFC 7009 §2.2).
    return JSONResponse({}, headers=_NO_STORE)


# ── Connected apps ───────────────────────────────────────────────────────────

@router.get("/grants", summary="Connected AI apps")
def list_grants(user: CurrentUser = Depends(get_current_user)):
    """The person's own connections; an admin sees the whole company's."""
    _person(user)
    rows = oauth.list_grants(user.tenant_id, None if user.role == "admin" else user.user_id)
    for r in rows:
        r["is_own"] = r["user_id"] == user.user_id
    return ok(rows)


@router.delete("/grants/{grant_id}", summary="Disconnect an AI app")
def delete_grant(grant_id: str, user: CurrentUser = Depends(get_current_user)):
    """Anyone may disconnect their own; an admin, anyone's in the company. Its
    tokens stop working on the next call."""
    _person(user)
    grant = oauth.get_grant(grant_id, user.tenant_id)
    if grant is None or grant["revoked_at"] is not None:
        raise AppError("oauth_grant_not_found", "Connection not found.", status_code=404)
    if grant["user_id"] != user.user_id and user.role != "admin":
        raise AppError(
            "oauth_grant_not_yours",
            "Only an administrator can disconnect someone else's app.",
            status_code=403,
        )
    revoked = oauth.revoke_grant(grant_id, user.user_id, "revoked_in_app")
    if revoked:
        _record_revoked(revoked, actor=user.user_id)
    return ok({"revoked": grant_id})
