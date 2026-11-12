"""The database side of the OAuth server: clients, pending requests, codes,
grants and tokens.

Every credential this module hands out (client secret, code, access token,
refresh token) is 32 bytes of `secrets` randomness and is stored only as its
SHA-256 — the same reasoning as `api_key_auth.hash_key`: no dictionary to
attack, and the lookup stays one indexed equality.

Errors are `OAuthError(error, description, status)`, carrying the RFC 6749
error codes, because the callers of the token and registration endpoints are
programs that read `error`, not people.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import logging
import secrets
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlencode, urlsplit, urlunsplit

from backend.auth.api_key_auth import hash_key
from backend.config import settings
from backend.db.connection import execute, query, query_one, transaction

log = logging.getLogger(__name__)

ACCESS_PREFIX = "sat_"
REFRESH_PREFIX = "srt_"
CLIENT_ID_PREFIX = "sc_"
CLIENT_SECRET_PREFIX = "scs_"

ACCESS_TTL_SECONDS = 3600
REFRESH_TTL_DAYS = 30
CODE_TTL_SECONDS = 600
REQUEST_TTL_SECONDS = 600

SCOPE_READ = "mcp:read"
SCOPE_WRITE = "mcp:write"
SCOPES_SUPPORTED = (SCOPE_READ, SCOPE_WRITE)

AUTH_METHODS = ("none", "client_secret_post", "client_secret_basic")

# How long a client name may be when it is drawn on the consent screen. A
# registration is unauthenticated, so the name is whatever a stranger typed.
MAX_CLIENT_NAME = 80
MAX_REDIRECT_URIS = 10

_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")

# A grant's `last_used_at` is written at most once per window, like api_keys.
LAST_USED_THROTTLE = "1 minute"


class OAuthError(Exception):
    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status


# ── Where things are ─────────────────────────────────────────────────────────

def issuer() -> str:
    """The app's public origin. FRONTEND_URL is environment-only on purpose
    (CLAUDE.md): it is also where the verification links point, so it is the
    one value that is already right for every installation."""
    return settings.frontend_url.rstrip("/")


def mcp_url() -> str:
    return f"{issuer()}/api/v1/mcp"


def resource_metadata_url() -> str:
    return f"{issuer()}/.well-known/oauth-protected-resource/api/v1/mcp"


def www_authenticate(error: Optional[str] = None) -> str:
    """The challenge an MCP client follows to find this server (RFC 9728 §5.1)."""
    parts = ['Bearer realm="stockai"']
    if error:
        parts.append(f'error="{error}"')
    parts.append(f'resource_metadata="{resource_metadata_url()}"')
    parts.append(f'scope="{SCOPE_READ} {SCOPE_WRITE}"')
    return ", ".join(parts)


def protected_resource_metadata() -> dict:
    return {
        "resource": mcp_url(),
        "authorization_servers": [issuer()],
        "scopes_supported": list(SCOPES_SUPPORTED),
        "bearer_methods_supported": ["header"],
        "resource_name": "StockAI",
        "resource_documentation": f"{issuer()}/desarrolladores",
    }


def authorization_server_metadata() -> dict:
    base = f"{issuer()}/api/v1/oauth"
    return {
        "issuer": issuer(),
        "authorization_endpoint": f"{base}/authorize",
        "token_endpoint": f"{base}/token",
        "registration_endpoint": f"{base}/register",
        "revocation_endpoint": f"{base}/revoke",
        "scopes_supported": list(SCOPES_SUPPORTED),
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": list(AUTH_METHODS),
        "revocation_endpoint_auth_methods_supported": list(AUTH_METHODS),
        "service_documentation": f"{issuer()}/desarrolladores",
    }


def openid_configuration() -> dict:
    """Some clients look here first. Only what an OAuth client needs: this is
    not an OpenID provider (no id_token, no userinfo), and does not claim it."""
    meta = authorization_server_metadata()
    meta["subject_types_supported"] = ["public"]
    return meta


# ── Scopes ───────────────────────────────────────────────────────────────────

def scope_level(raw: Optional[str]) -> str:
    """'read' or 'write' from a space-separated scope string. Scopes we do not
    know are ignored (RFC 6749 §3.3 lets the server grant less); nothing known
    means read, the safer level."""
    names = set((raw or "").split())
    return "write" if SCOPE_WRITE in names else "read"


def scope_string(level: str) -> str:
    return f"{SCOPE_READ} {SCOPE_WRITE}" if level == "write" else SCOPE_READ


def effective_role(level: str, user_role: str) -> str:
    """What a token acts as: never more than the scope the person approved, and
    never more than the person's CURRENT role. 'write' is an analyst, as a write
    key is; no token is ever an admin."""
    if level == "write" and user_role in ("admin", "analyst"):
        return "analyst"
    return "viewer"


def normalise_resource(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    return value.strip().rstrip("/")


def check_resource(value: Optional[str]) -> Optional[str]:
    """RFC 8707: the one resource this server issues tokens for is the MCP URL."""
    if value is None or value == "":
        return None
    if normalise_resource(value) != mcp_url():
        raise OAuthError("invalid_target", "The only resource this server issues tokens for is "
                         f"{mcp_url()}.")
    return mcp_url()


# ── Redirect URIs ────────────────────────────────────────────────────────────

def _is_loopback(host: Optional[str]) -> bool:
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def redirect_uri_problem(uri: str) -> Optional[str]:
    """Why `uri` cannot be registered, or None. https anywhere; http only to the
    machine itself (a native client listening on a loopback port, RFC 8252)."""
    if not isinstance(uri, str) or not uri or len(uri) > 2000:
        return "redirect_uri must be a non-empty string"
    try:
        parts = urlsplit(uri)
    except ValueError:
        return "redirect_uri is not a URL"
    if parts.fragment:
        return "redirect_uri must not contain a fragment"
    if not parts.netloc or not parts.hostname:
        return "redirect_uri must be an absolute URL with a host"
    if parts.username or parts.password:
        return "redirect_uri must not carry credentials"
    if parts.scheme == "https":
        return None
    if parts.scheme == "http" and _is_loopback(parts.hostname):
        return None
    return "redirect_uri must use https, or http to a loopback address"


def _without_port(uri: str) -> str:
    p = urlsplit(uri)
    host = p.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    return urlunsplit((p.scheme, host, p.path, p.query, ""))


def redirect_uri_registered(registered: list[str], presented: str) -> bool:
    """Exact match — except that a loopback http URI may come back on any port,
    because a native client picks a free one at runtime (RFC 8252 §7.3)."""
    if presented in registered:
        return True
    try:
        p = urlsplit(presented)
    except ValueError:
        return False
    if p.scheme != "http" or not _is_loopback(p.hostname):
        return False
    bare = _without_port(presented)
    return any(
        urlsplit(r).scheme == "http" and _is_loopback(urlsplit(r).hostname)
        and _without_port(r) == bare
        for r in registered
    )


def with_params(uri: str, params: dict) -> str:
    """`uri` plus query parameters, keeping any query it already had."""
    p = urlsplit(uri)
    extra = urlencode({k: v for k, v in params.items() if v is not None})
    query_str = f"{p.query}&{extra}" if p.query else extra
    return urlunsplit((p.scheme, p.netloc, p.path, query_str, ""))


def redirect_host(uri: str) -> str:
    try:
        return urlsplit(uri).netloc
    except ValueError:
        return uri


# ── Clients (RFC 7591) ───────────────────────────────────────────────────────

def register_client(meta: dict, registered_from: str) -> dict:
    if not isinstance(meta, dict):
        raise OAuthError("invalid_client_metadata", "The registration body must be a JSON object.")
    uris = meta.get("redirect_uris")
    if not isinstance(uris, list) or not uris:
        raise OAuthError("invalid_redirect_uri", "redirect_uris is required and must be a non-empty list.")
    if len(uris) > MAX_REDIRECT_URIS:
        raise OAuthError("invalid_redirect_uri", f"At most {MAX_REDIRECT_URIS} redirect_uris.")
    for uri in uris:
        problem = redirect_uri_problem(uri)
        if problem:
            raise OAuthError("invalid_redirect_uri", f"{problem}: {uri!r}")

    method = meta.get("token_endpoint_auth_method") or "client_secret_basic"
    if method not in AUTH_METHODS:
        raise OAuthError("invalid_client_metadata",
                         f"token_endpoint_auth_method must be one of {', '.join(AUTH_METHODS)}.")
    grant_types = meta.get("grant_types") or ["authorization_code"]
    if not isinstance(grant_types, list) or any(
        g not in ("authorization_code", "refresh_token") for g in grant_types
    ):
        raise OAuthError("invalid_client_metadata",
                         "grant_types may only contain authorization_code and refresh_token.")
    response_types = meta.get("response_types") or ["code"]
    if response_types != ["code"]:
        raise OAuthError("invalid_client_metadata", "response_types may only be ['code'].")

    name = meta.get("client_name")
    name = (name.strip() if isinstance(name, str) else "")[:MAX_CLIENT_NAME]
    if not name:
        # Never blank on the consent screen: the host the code goes to is the
        # one name nobody can invent for somebody else's client.
        name = redirect_host(uris[0])
    client_uri = meta.get("client_uri") if isinstance(meta.get("client_uri"), str) else None

    client_id = CLIENT_ID_PREFIX + secrets.token_urlsafe(16)
    secret = None if method == "none" else CLIENT_SECRET_PREFIX + secrets.token_urlsafe(32)
    row = None
    with transaction() as conn:
        execute(
            """INSERT INTO oauth_clients (id, secret_hash, name, redirect_uris,
                                          token_endpoint_auth_method, client_uri, registered_from)
               VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s)""",
            (client_id, hash_key(secret) if secret else None, name, json.dumps(uris),
             method, client_uri, registered_from),
            conn=conn,
        )
        row = query_one("SELECT created_at FROM oauth_clients WHERE id = %s", (client_id,), conn=conn)
    out = {
        "client_id": client_id,
        "client_id_issued_at": int(row["created_at"].timestamp()),
        "client_name": name,
        "redirect_uris": uris,
        "token_endpoint_auth_method": method,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "scope": f"{SCOPE_READ} {SCOPE_WRITE}",
    }
    if client_uri:
        out["client_uri"] = client_uri
    if secret:
        out["client_secret"] = secret
        out["client_secret_expires_at"] = 0
    return out


def get_client(client_id: Optional[str]) -> Optional[dict]:
    if not client_id or not isinstance(client_id, str) or len(client_id) > 200:
        return None
    row = query_one(
        "SELECT id, secret_hash, name, redirect_uris, token_endpoint_auth_method "
        "FROM oauth_clients WHERE id = %s",
        (client_id,),
    )
    if not row:
        return None
    out = dict(row)
    uris = out["redirect_uris"]
    out["redirect_uris"] = json.loads(uris) if isinstance(uris, str) else list(uris)
    return out


@dataclass
class ClientCredentials:
    client_id: Optional[str]
    client_secret: Optional[str]
    method: str  # how the client presented itself: none | client_secret_post | client_secret_basic


def credentials_from(authorization: Optional[str], form: dict) -> ClientCredentials:
    if authorization and authorization.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(authorization[6:].strip()).decode()
            cid, _, secret = decoded.partition(":")
        except Exception:
            raise OAuthError("invalid_client", "Malformed Basic authorization header.", 401)
        from urllib.parse import unquote_plus
        return ClientCredentials(unquote_plus(cid), unquote_plus(secret), "client_secret_basic")
    if form.get("client_secret"):
        return ClientCredentials(form.get("client_id"), form.get("client_secret"), "client_secret_post")
    return ClientCredentials(form.get("client_id"), None, "none")


def authenticate_client(creds: ClientCredentials) -> dict:
    """The registered client, once it has proved it is that client.

    A public client (registered with `none`) proves nothing here: PKCE is what
    binds its code to it. A confidential one must present its secret, by
    either method — RFC 6749 lets the server accept both, and refusing the
    "other" one only breaks clients that guessed differently.
    """
    client = get_client(creds.client_id)
    if client is None:
        raise OAuthError("invalid_client", "Unknown client.", 401)
    if client["token_endpoint_auth_method"] == "none":
        if creds.client_secret:
            raise OAuthError("invalid_client", "This client was registered without a secret.", 401)
        return client
    if not creds.client_secret or not secrets.compare_digest(
        hash_key(creds.client_secret), client["secret_hash"] or ""
    ):
        raise OAuthError("invalid_client", "Client authentication failed.", 401)
    return client


# ── Pending authorization requests ───────────────────────────────────────────

def create_request(client_id: str, redirect_uri: str, level: str, state: Optional[str],
                   code_challenge: str, resource: Optional[str]) -> str:
    request_id = secrets.token_urlsafe(24)
    # Expired requests are swept by the next one created: they hold no tenant
    # data, and this keeps the table at a few minutes of traffic.
    execute("DELETE FROM oauth_authorization_requests WHERE expires_at < NOW()")
    execute(
        """INSERT INTO oauth_authorization_requests
               (id, client_id, redirect_uri, scope, state, code_challenge, resource, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, NOW() + make_interval(secs => %s))""",
        (request_id, client_id, redirect_uri, level, state, code_challenge, resource,
         REQUEST_TTL_SECONDS),
    )
    return request_id


def get_request(request_id: str) -> Optional[dict]:
    row = query_one(
        """SELECT r.id, r.client_id, r.redirect_uri, r.scope, r.state, r.code_challenge,
                  r.resource, c.name AS client_name, c.client_uri
             FROM oauth_authorization_requests r
             JOIN oauth_clients c ON c.id = r.client_id
            WHERE r.id = %s AND r.expires_at > NOW()""",
        (request_id,),
    )
    return dict(row) if row else None


def consume_request(request_id: str, conn) -> Optional[dict]:
    rows = query(
        """DELETE FROM oauth_authorization_requests
            WHERE id = %s AND expires_at > NOW()
        RETURNING id, client_id, redirect_uri, scope, state, code_challenge, resource""",
        (request_id,), conn=conn,
    )
    return dict(rows[0]) if rows else None


def issue_code(req: dict, tenant_id: str, user_id: str, level: str, conn) -> str:
    code = secrets.token_urlsafe(32)
    execute(
        """INSERT INTO oauth_codes (code_hash, tenant_id, user_id, client_id, redirect_uri, scope,
                                    code_challenge, resource, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW() + make_interval(secs => %s))""",
        (hash_key(code), tenant_id, user_id, req["client_id"], req["redirect_uri"], level,
         req["code_challenge"], req["resource"], CODE_TTL_SECONDS),
        conn=conn,
    )
    return code


# ── Tokens ───────────────────────────────────────────────────────────────────

def pkce_matches(verifier: Optional[str], challenge: str) -> bool:
    if not verifier or not (43 <= len(verifier) <= 128):
        return False
    digest = hashlib.sha256(verifier.encode("ascii", "ignore")).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return secrets.compare_digest(computed, challenge)


def _account_usable(user_id: str, tenant_id: str, since, conn=None) -> Optional[dict]:
    """The approving person's row when they may still act: same tenant, active,
    and no password change (session cut) after `since`. None otherwise."""
    row = query_one(
        "SELECT tenant_id, role, status, sessions_invalid_before FROM users WHERE id = %s",
        (user_id,), conn=conn,
    )
    if not row or row["tenant_id"] != tenant_id:
        return None
    if (row.get("status") or "active") != "active":
        return None
    cut = row.get("sessions_invalid_before")
    if cut is not None and since is not None and cut > since:
        return None
    return dict(row)


def _issue_pair(grant_id: str, level: str, conn) -> dict:
    access = ACCESS_PREFIX + secrets.token_urlsafe(32)
    refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
    execute(
        """INSERT INTO oauth_tokens (token_hash, grant_id, kind, expires_at)
           VALUES (%s, %s, 'access', NOW() + make_interval(secs => %s)),
                  (%s, %s, 'refresh', NOW() + make_interval(days => %s))""",
        (hash_key(access), grant_id, ACCESS_TTL_SECONDS,
         hash_key(refresh), grant_id, REFRESH_TTL_DAYS),
        conn=conn,
    )
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": ACCESS_TTL_SECONDS,
        "refresh_token": refresh,
        "scope": scope_string(level),
    }


@dataclass
class TokenOutcome:
    response: Optional[dict]
    # Facts for the activity log, recorded by the caller AFTER the transaction:
    # a grant that was created, or one revoked because a code or a refresh
    # token was replayed.
    created: Optional[dict] = None
    revoked: Optional[dict] = None
    error: Optional[OAuthError] = None


def exchange_code(client: dict, code: Optional[str], redirect_uri: Optional[str],
                  verifier: Optional[str], resource: Optional[str]) -> TokenOutcome:
    if not code:
        raise OAuthError("invalid_request", "code is required.")
    with transaction() as conn:
        row = query_one(
            "SELECT *, (expires_at < NOW()) AS expired FROM oauth_codes "
            "WHERE code_hash = %s FOR UPDATE",
            (hash_key(code),), conn=conn,
        )
        if row is None:
            return TokenOutcome(None, error=OAuthError("invalid_grant", "Unknown authorization code."))
        if row["client_id"] != client["id"]:
            # Not this client's code: say nothing more, and leave it for its owner.
            return TokenOutcome(None, error=OAuthError("invalid_grant", "Unknown authorization code."))
        if row["used_at"] is not None:
            # A replayed code (RFC 6749 §4.1.2): whoever holds it is not the
            # client that already redeemed it, so the tokens it bought go too.
            revoked = None
            if row["grant_id"]:
                revoked = _revoke_grant(row["grant_id"], None, "authorization_code_reused", conn)
            return TokenOutcome(None, revoked=revoked,
                                error=OAuthError("invalid_grant", "Authorization code already used."))
        # From here the code is spent whatever happens: one attempt per code.
        execute("UPDATE oauth_codes SET used_at = NOW() WHERE code_hash = %s",
                (row["code_hash"],), conn=conn)
        if row["expired"]:
            return TokenOutcome(None, error=OAuthError("invalid_grant", "Authorization code expired."))
        if redirect_uri != row["redirect_uri"]:
            return TokenOutcome(None, error=OAuthError(
                "invalid_grant", "redirect_uri does not match the authorization request."))
        if not pkce_matches(verifier, row["code_challenge"]):
            return TokenOutcome(None, error=OAuthError("invalid_grant", "PKCE verification failed."))
        try:
            wanted = check_resource(resource)
        except OAuthError as exc:
            return TokenOutcome(None, error=exc)
        if wanted is not None and row["resource"] is not None and wanted != row["resource"]:
            return TokenOutcome(None, error=OAuthError(
                "invalid_target", "resource does not match the authorization request."))
        account = _account_usable(row["user_id"], row["tenant_id"], row["created_at"], conn=conn)
        if account is None:
            return TokenOutcome(None, error=OAuthError(
                "invalid_grant", "The account that approved this request can no longer sign in."))

        grant = query_one(
            """INSERT INTO oauth_grants (tenant_id, user_id, client_id, scope, resource)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (row["tenant_id"], row["user_id"], client["id"], row["scope"],
             row["resource"] or mcp_url()),
            conn=conn,
        )
        execute("UPDATE oauth_codes SET grant_id = %s WHERE code_hash = %s",
                (grant["id"], row["code_hash"]), conn=conn)
        response = _issue_pair(grant["id"], row["scope"], conn)
    return TokenOutcome(response, created={
        "grant_id": grant["id"], "tenant_id": row["tenant_id"], "user_id": row["user_id"],
        "client_name": client["name"], "scope": row["scope"],
    })


def refresh(client: dict, refresh_token: Optional[str], scope: Optional[str],
            resource: Optional[str]) -> TokenOutcome:
    if not refresh_token:
        raise OAuthError("invalid_request", "refresh_token is required.")
    with transaction() as conn:
        row = query_one(
            """SELECT t.token_hash, t.used_at, (t.expires_at < NOW()) AS expired,
                      g.id AS grant_id, g.client_id, g.tenant_id, g.user_id, g.scope,
                      g.revoked_at, g.created_at AS grant_created_at
                 FROM oauth_tokens t JOIN oauth_grants g ON g.id = t.grant_id
                WHERE t.token_hash = %s AND t.kind = 'refresh'
                  FOR UPDATE OF t, g""",
            (hash_key(refresh_token),), conn=conn,
        )
        bad = OAuthError("invalid_grant", "Refresh token is invalid, expired or revoked.")
        if row is None or row["client_id"] != client["id"]:
            return TokenOutcome(None, error=bad)
        if row["revoked_at"] is not None:
            return TokenOutcome(None, error=bad)
        if row["used_at"] is not None:
            # Rotation's whole point: an old refresh token presented again means
            # two parties hold it. Neither can be told apart, so the grant ends.
            revoked = _revoke_grant(row["grant_id"], None, "refresh_token_reused", conn)
            return TokenOutcome(None, revoked=revoked, error=bad)
        if row["expired"]:
            return TokenOutcome(None, error=bad)
        if scope and scope_level(scope) == "write" and row["scope"] != "write":
            return TokenOutcome(None, error=OAuthError(
                "invalid_scope", "The grant does not include mcp:write."))
        try:
            check_resource(resource)
        except OAuthError as exc:
            return TokenOutcome(None, error=exc)
        if _account_usable(row["user_id"], row["tenant_id"], row["grant_created_at"], conn=conn) is None:
            return TokenOutcome(None, error=bad)
        execute("UPDATE oauth_tokens SET used_at = NOW() WHERE token_hash = %s",
                (row["token_hash"],), conn=conn)
        response = _issue_pair(row["grant_id"], row["scope"], conn)
    return TokenOutcome(response)


def revoke_token(client: dict, token: Optional[str]) -> Optional[dict]:
    """RFC 7009: always "done", whether or not the token existed. A refresh
    token ends the whole grant; an access token only itself."""
    if not token:
        return None
    with transaction() as conn:
        row = query_one(
            """SELECT t.token_hash, t.kind, g.id AS grant_id, g.client_id
                 FROM oauth_tokens t JOIN oauth_grants g ON g.id = t.grant_id
                WHERE t.token_hash = %s""",
            (hash_key(token),), conn=conn,
        )
        if row is None or row["client_id"] != client["id"]:
            return None
        if row["kind"] == "access":
            execute("DELETE FROM oauth_tokens WHERE token_hash = %s", (row["token_hash"],), conn=conn)
            return None
        return _revoke_grant(row["grant_id"], None, "revoked_by_client", conn)


# ── Grants ───────────────────────────────────────────────────────────────────

def _revoke_grant(grant_id: str, by: Optional[str], reason: str, conn) -> Optional[dict]:
    """Mark the grant revoked and delete its tokens. Returns the facts for the
    activity log, or None when it was already revoked (nothing happened)."""
    rows = query(
        """UPDATE oauth_grants g
              SET revoked_at = NOW(), revoked_by = %s, revoked_reason = %s
             FROM oauth_clients c
            WHERE g.id = %s AND g.revoked_at IS NULL AND c.id = g.client_id
        RETURNING g.id, g.tenant_id, g.user_id, g.scope, c.name AS client_name""",
        (by, reason, grant_id), conn=conn,
    )
    execute("DELETE FROM oauth_tokens WHERE grant_id = %s", (grant_id,), conn=conn)
    if not rows:
        return None
    out = dict(rows[0])
    out["reason"] = reason
    out["revoked_by"] = by
    return out


def revoke_grant(grant_id: str, by: str, reason: str) -> Optional[dict]:
    with transaction() as conn:
        return _revoke_grant(grant_id, by, reason, conn)


def list_grants(tenant_id: str, user_id: Optional[str]) -> list[dict]:
    """Active grants of the tenant; only `user_id`'s own when given."""
    sql = """SELECT g.id, g.user_id, u.email AS user_email, u.full_name AS user_name,
                    c.name AS client_name, c.redirect_uris, g.scope, g.created_at,
                    g.last_used_at
               FROM oauth_grants g
               JOIN oauth_clients c ON c.id = g.client_id
               LEFT JOIN users u ON u.id = g.user_id
              WHERE g.tenant_id = %s AND g.revoked_at IS NULL"""
    params: tuple = (tenant_id,)
    if user_id is not None:
        sql += " AND g.user_id = %s"
        params += (user_id,)
    sql += " ORDER BY g.created_at DESC"
    out = []
    for r in query(sql, params):
        d = dict(r)
        uris = d.pop("redirect_uris")
        uris = json.loads(uris) if isinstance(uris, str) else list(uris or [])
        d["redirect_host"] = redirect_host(uris[0]) if uris else None
        d["scope"] = scope_string(d["scope"])
        d["level"] = "write" if SCOPE_WRITE in d["scope"] else "read"
        out.append(d)
    return out


def get_grant(grant_id: str, tenant_id: str) -> Optional[dict]:
    row = query_one(
        "SELECT id, tenant_id, user_id, revoked_at FROM oauth_grants WHERE id = %s AND tenant_id = %s",
        (grant_id, tenant_id),
    )
    return dict(row) if row else None


# ── Resolving an access token (called by the auth guard) ─────────────────────

def looks_like_access_token(credential: str) -> bool:
    return credential.startswith(ACCESS_PREFIX)


def resolve_access_token(credential: str) -> Optional[dict]:
    """The principal behind an access token, or None for every reason it cannot
    act (unknown, expired, revoked grant, person removed, deactivated, moved,
    or a password change since the approval) — told apart by nobody."""
    row = query_one(
        """SELECT g.id AS grant_id, g.tenant_id, g.user_id, g.scope,
                  g.created_at AS grant_created_at, c.name AS client_name
             FROM oauth_tokens t
             JOIN oauth_grants g ON g.id = t.grant_id
             JOIN oauth_clients c ON c.id = g.client_id
            WHERE t.token_hash = %s AND t.kind = 'access'
              AND t.expires_at > NOW() AND g.revoked_at IS NULL""",
        (hash_key(credential),),
    )
    if row is None:
        return None
    account = _account_usable(row["user_id"], row["tenant_id"], row["grant_created_at"])
    if account is None:
        return None
    out = dict(row)
    out["role"] = effective_role(row["scope"], account["role"])
    return out


def touch_grant(grant_id: str) -> None:
    execute(
        f"""UPDATE oauth_grants SET last_used_at = NOW()
             WHERE id = %s AND (last_used_at IS NULL
                   OR last_used_at < NOW() - INTERVAL '{LAST_USED_THROTTLE}')""",
        (grant_id,),
    )


def meter_id(grant_id: str) -> str:
    """The `api_usage_daily.api_key_id` (and rate bucket) an OAuth grant is
    counted under. Prefixed so it can never collide with a key's uuid."""
    return f"oauth:{grant_id}"
