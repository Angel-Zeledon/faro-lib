"""OAuth 2.1 for MCP connectors (backend/oauth/, backend/api/v1/oauth.py).

Driven the way claude.ai and ChatGPT drive it: discover from the MCP 401,
register, send the browser to /authorize, approve as a signed-in person, trade
the code for tokens, call /api/v1/mcp, refresh, revoke. Every security check
is asserted against the database, not only the status code: a 400 on a
replayed code proves nothing if the grant it bought is still alive.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

import pytest

from backend.config import settings
from backend.db.connection import execute, query, query_one

MCP = "/api/v1/mcp"
REDIRECT = "https://claude.ai/api/mcp/auth_callback"


# ── helpers ──────────────────────────────────────────────────────────────────

def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _qs(url: str) -> dict:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


@pytest.fixture
def clients_made():
    made: list[str] = []
    yield made
    for cid in made:
        execute("DELETE FROM oauth_clients WHERE id = %s", (cid,))


@pytest.fixture
def register(client, clients_made):
    def _register(**meta):
        body = {"client_name": "Claude", "redirect_uris": [REDIRECT],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"]}
        body.update(meta)
        r = client.post("/api/v1/oauth/register", json=body)
        if r.status_code == 201:
            clients_made.append(r.json()["client_id"])
        return r
    return _register


@pytest.fixture
def paid(test_tenant):
    execute("UPDATE tenants SET tier = 'pro' WHERE id = %s", (test_tenant["id"],))
    return test_tenant


def start(client, client_id, challenge, *, redirect=REDIRECT, scope="mcp:read mcp:write",
          state="st-123", **extra):
    params = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect,
              "code_challenge": challenge, "code_challenge_method": "S256",
              "scope": scope, "state": state, **extra}
    return client.get("/api/v1/oauth/authorize", params=params, follow_redirects=False)


def request_id_from(resp) -> str:
    assert resp.status_code == 302, resp.text
    loc = resp.headers["location"]
    assert loc.startswith(f"{settings.frontend_url.rstrip('/')}/autorizar?"), loc
    return _qs(loc)["request"]


def decide(client, headers, request_id, approve=True, level=None):
    return client.post("/api/v1/oauth/authorize/decision",
                       json={"request_id": request_id, "approve": approve, "level": level},
                       headers=headers)


def token(client, **form):
    return client.post("/api/v1/oauth/token", data=form)


@pytest.fixture
def connect(client, register, paid):
    """The whole dance for `headers`' person at `level`; returns the tokens."""
    def _connect(headers, level="read"):
        reg = register().json()
        verifier, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        d = decide(client, headers, rid, level=level)
        assert d.status_code == 200, d.text
        code = _qs(d.json()["data"]["redirect_url"])["code"]
        t = token(client, grant_type="authorization_code", code=code, client_id=reg["client_id"],
                  redirect_uri=REDIRECT, code_verifier=verifier)
        assert t.status_code == 200, t.text
        out = t.json()
        out["client_id"] = reg["client_id"]
        out["grant_id"] = query_one(
            "SELECT g.id FROM oauth_grants g JOIN oauth_tokens t ON t.grant_id = g.id "
            "WHERE t.token_hash = %s",
            (hashlib.sha256(out["access_token"].encode()).hexdigest(),))["id"]
        out["headers"] = {"Authorization": f"Bearer {out['access_token']}"}
        return out
    return _connect


def rpc(method, params=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    return body


def grant_row(grant_id):
    return query_one("SELECT * FROM oauth_grants WHERE id = %s", (grant_id,))


def sessions_count(tenant_id):
    return query_one("SELECT COUNT(*) AS n FROM sessions WHERE tenant_id = %s", (tenant_id,))["n"]


# ── 1. Discovery ─────────────────────────────────────────────────────────────

class TestDiscovery:
    def test_protected_resource_metadata_names_the_mcp_url_and_the_issuer(self, client):
        issuer = settings.frontend_url.rstrip("/")
        for path in ("/.well-known/oauth-protected-resource",
                     "/.well-known/oauth-protected-resource/api/v1/mcp"):
            r = client.get(path)
            assert r.status_code == 200, path
            body = r.json()
            assert body["resource"] == f"{issuer}/api/v1/mcp"
            assert body["authorization_servers"] == [issuer]
            assert set(body["scopes_supported"]) == {"mcp:read", "mcp:write"}

    def test_authorization_server_metadata(self, client):
        issuer = settings.frontend_url.rstrip("/")
        body = client.get("/.well-known/oauth-authorization-server").json()
        assert body["issuer"] == issuer
        assert body["authorization_endpoint"] == f"{issuer}/api/v1/oauth/authorize"
        assert body["token_endpoint"] == f"{issuer}/api/v1/oauth/token"
        assert body["registration_endpoint"] == f"{issuer}/api/v1/oauth/register"
        assert body["code_challenge_methods_supported"] == ["S256"]
        assert set(body["grant_types_supported"]) == {"authorization_code", "refresh_token"}
        assert set(body["token_endpoint_auth_methods_supported"]) == {
            "none", "client_secret_post", "client_secret_basic"}
        assert client.get("/.well-known/openid-configuration").json()["issuer"] == issuer

    def test_the_mcp_401_points_at_the_metadata(self, client):
        r = client.post(MCP, json=rpc("ping"))
        assert r.status_code == 401
        challenge = r.headers["www-authenticate"]
        assert 'resource_metadata="' in challenge
        assert "/.well-known/oauth-protected-resource/api/v1/mcp" in challenge

    def test_an_invalid_access_token_also_carries_the_challenge(self, client):
        r = client.post(MCP, json=rpc("ping"), headers={"Authorization": "Bearer sat_nope"})
        assert r.status_code == 401
        assert 'error="invalid_token"' in r.headers["www-authenticate"]

    def test_browser_clients_get_open_cors_on_the_token_endpoint(self, client):
        r = client.options("/api/v1/oauth/token", headers={
            "Origin": "https://inspector.example", "Access-Control-Request-Method": "POST"})
        assert r.status_code == 204
        assert r.headers["access-control-allow-origin"] == "*"
        r = client.get("/.well-known/oauth-authorization-server",
                       headers={"Origin": "https://inspector.example"})
        assert r.headers["access-control-allow-origin"] == "*"
        assert "access-control-allow-credentials" not in r.headers

    def test_cors_stays_closed_on_the_rest_of_the_api(self, client):
        r = client.options("/api/v1/sessions", headers={
            "Origin": "https://inspector.example", "Access-Control-Request-Method": "POST"})
        assert r.headers.get("access-control-allow-origin") != "*"


# ── 2. Registration ──────────────────────────────────────────────────────────

class TestRegistration:
    def test_public_client_gets_an_id_and_no_secret(self, register):
        r = register()
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["client_id"].startswith("sc_") and "client_secret" not in body
        row = query_one("SELECT * FROM oauth_clients WHERE id = %s", (body["client_id"],))
        assert row["token_endpoint_auth_method"] == "none" and row["secret_hash"] is None

    def test_confidential_client_secret_is_stored_only_as_a_hash(self, register):
        body = register(token_endpoint_auth_method="client_secret_post").json()
        row = query_one("SELECT secret_hash FROM oauth_clients WHERE id = %s", (body["client_id"],))
        assert body["client_secret"]
        assert row["secret_hash"] == hashlib.sha256(body["client_secret"].encode()).hexdigest()

    @pytest.mark.parametrize("uri", [
        "http://evil.example/cb", "javascript:alert(1)", "https://claude.ai/cb#frag", "ftp://x/cb",
    ])
    def test_unsafe_redirect_uris_are_refused_and_nothing_is_stored(self, client, register, uri):
        before = query_one("SELECT COUNT(*) AS n FROM oauth_clients")["n"]
        r = register(redirect_uris=[uri])
        assert r.status_code == 400 and r.json()["error"] == "invalid_redirect_uri"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_clients")["n"] == before

    def test_loopback_http_is_allowed_for_native_clients(self, register):
        assert register(redirect_uris=["http://127.0.0.1:33418/callback"]).status_code == 201

    def test_registration_is_rate_limited_per_address(self, client, register, monkeypatch):
        monkeypatch.setattr(settings, "testing_mode", False)
        ip = f"203.0.113.{secrets.randbelow(200) + 1}"
        execute("DELETE FROM auth_rate_events WHERE key = %s", (f"oauth_register:{ip}",))
        from backend.api.v1 import oauth as oauth_api
        codes = []
        for _ in range(oauth_api.REGISTER_MAX_PER_HOUR + 1):
            r = client.post("/api/v1/oauth/register", headers={"X-Forwarded-For": ip},
                            json={"redirect_uris": [REDIRECT], "token_endpoint_auth_method": "none"})
            codes.append(r.status_code)
            if r.status_code == 201:
                execute("DELETE FROM oauth_clients WHERE id = %s", (r.json()["client_id"],))
        assert codes[:-1] == [201] * oauth_api.REGISTER_MAX_PER_HOUR
        assert codes[-1] == 429
        execute("DELETE FROM auth_rate_events WHERE key = %s", (f"oauth_register:{ip}",))


# ── 3. The full flow ─────────────────────────────────────────────────────────

class TestFullFlow:
    def test_register_authorize_token_call_refresh_revoke(
        self, client, register, paid, analyst_headers, analyst_user,
    ):
        reg = register().json()
        verifier, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))

        view = client.get(f"/api/v1/oauth/authorize/requests/{rid}", headers=analyst_headers)
        assert view.status_code == 200, view.text
        v = view.json()["data"]
        assert v["client_name"] == "Claude" and v["redirect_host"] == "claude.ai"
        assert v["tenant_name"] == paid["name"] and v["can_write"] is True
        assert v["requested_level"] == "write"

        d = decide(client, analyst_headers, rid, level="write")
        assert d.status_code == 200, d.text
        back = d.json()["data"]["redirect_url"]
        assert back.startswith(REDIRECT + "?")
        q = _qs(back)
        assert q["state"] == "st-123" and q["code"]
        # The pending request is consumed: it cannot be answered twice.
        assert query_one("SELECT 1 FROM oauth_authorization_requests WHERE id = %s", (rid,)) is None

        t = token(client, grant_type="authorization_code", code=q["code"], client_id=reg["client_id"],
                  redirect_uri=REDIRECT, code_verifier=verifier,
                  resource=f"{settings.frontend_url.rstrip('/')}/api/v1/mcp")
        assert t.status_code == 200, t.text
        tok = t.json()
        assert tok["access_token"].startswith("sat_") and tok["refresh_token"].startswith("srt_")
        assert tok["token_type"] == "Bearer" and tok["expires_in"] == 3600
        assert tok["scope"] == "mcp:read mcp:write"
        assert t.headers["cache-control"] == "no-store"

        grant = query_one("SELECT * FROM oauth_grants WHERE tenant_id = %s", (paid["id"],))
        assert grant["user_id"] == analyst_user["user"]["id"] and grant["scope"] == "write"
        # Only hashes are stored.
        hashes = {r["token_hash"] for r in query(
            "SELECT token_hash FROM oauth_tokens WHERE grant_id = %s", (grant["id"],))}
        assert tok["access_token"] not in hashes
        assert hashlib.sha256(tok["access_token"].encode()).hexdigest() in hashes
        # Audited like a key.
        assert query_one(
            "SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'account.oauth_grant_created'",
            (paid["id"],)) is not None

        h = {"Authorization": f"Bearer {tok['access_token']}"}
        listed = client.post(MCP, json=rpc("tools/list"), headers=h)
        assert listed.status_code == 200, listed.text
        assert listed.json()["result"]["tools"], "tools/list came back empty"
        # Metered in api_usage_daily like a key, under the grant.
        meter = query_one("SELECT calls, key_name FROM api_usage_daily WHERE tenant_id = %s AND api_key_id = %s",
                          (paid["id"], f"oauth:{grant['id']}"))
        assert meter is not None and meter["calls"] >= 1 and meter["key_name"] == "Claude"
        assert grant_row(grant["id"])["last_used_at"] is not None

        # Refresh rotates: a new pair, the old refresh token spent.
        r2 = token(client, grant_type="refresh_token", refresh_token=tok["refresh_token"],
                   client_id=reg["client_id"])
        assert r2.status_code == 200, r2.text
        tok2 = r2.json()
        assert tok2["refresh_token"] != tok["refresh_token"]
        assert query_one("SELECT used_at FROM oauth_tokens WHERE token_hash = %s",
                         (hashlib.sha256(tok["refresh_token"].encode()).hexdigest(),))["used_at"] is not None
        h2 = {"Authorization": f"Bearer {tok2['access_token']}"}
        assert client.post(MCP, json=rpc("tools/list"), headers=h2).status_code == 200

        # Revoked from the app: the next call is a 401 with the challenge.
        rv = client.delete(f"/api/v1/oauth/grants/{grant['id']}", headers=analyst_headers)
        assert rv.status_code == 200, rv.text
        assert grant_row(grant["id"])["revoked_at"] is not None
        assert query_one("SELECT COUNT(*) AS n FROM oauth_tokens WHERE grant_id = %s", (grant["id"],))["n"] == 0
        after = client.post(MCP, json=rpc("tools/list"), headers=h2)
        assert after.status_code == 401
        assert "resource_metadata" in after.headers["www-authenticate"]
        assert query_one(
            "SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'account.oauth_grant_revoked'",
            (paid["id"],)) is not None

    def test_the_token_works_on_rest_routes_a_key_can_call(self, client, connect, auth_headers):
        tok = connect(auth_headers)
        r = client.get("/api/v1/sessions", headers=tok["headers"])
        assert r.status_code == 200, r.text

    def test_confidential_client_must_authenticate(self, client, register, paid, analyst_headers):
        reg = register(token_endpoint_auth_method="client_secret_basic").json()
        verifier, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        code = _qs(decide(client, analyst_headers, rid).json()["data"]["redirect_url"])["code"]
        no_secret = token(client, grant_type="authorization_code", code=code, client_id=reg["client_id"],
                          redirect_uri=REDIRECT, code_verifier=verifier)
        assert no_secret.status_code == 401 and no_secret.json()["error"] == "invalid_client"
        basic = base64.b64encode(f"{reg['client_id']}:{reg['client_secret']}".encode()).decode()
        ok_ = client.post("/api/v1/oauth/token", headers={"Authorization": f"Basic {basic}"}, data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
            "code_verifier": verifier})
        assert ok_.status_code == 200, ok_.text


# ── 4. The code and the token endpoint refuse what they must ─────────────────

class TestTokenEndpointRefusals:
    def _code(self, client, register, headers):
        reg = register().json()
        verifier, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        code = _qs(decide(client, headers, rid).json()["data"]["redirect_url"])["code"]
        return reg, verifier, code

    def test_wrong_pkce_verifier_is_refused_and_burns_the_code(self, client, register, paid, analyst_headers):
        reg, verifier, code = self._code(client, register, analyst_headers)
        bad = token(client, grant_type="authorization_code", code=code, client_id=reg["client_id"],
                    redirect_uri=REDIRECT, code_verifier=pkce()[0])
        assert bad.status_code == 400 and bad.json()["error"] == "invalid_grant"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_grants WHERE tenant_id = %s", (paid["id"],))["n"] == 0
        again = token(client, grant_type="authorization_code", code=code, client_id=reg["client_id"],
                      redirect_uri=REDIRECT, code_verifier=verifier)
        assert again.status_code == 400, "a code survived a failed attempt"

    def test_reused_code_is_refused_and_revokes_what_it_bought(self, client, register, paid, analyst_headers):
        reg, verifier, code = self._code(client, register, analyst_headers)
        form = dict(grant_type="authorization_code", code=code, client_id=reg["client_id"],
                    redirect_uri=REDIRECT, code_verifier=verifier)
        first = token(client, **form)
        assert first.status_code == 200
        second = token(client, **form)
        assert second.status_code == 400 and second.json()["error"] == "invalid_grant"
        g = query_one("SELECT * FROM oauth_grants WHERE tenant_id = %s", (paid["id"],))
        assert g["revoked_at"] is not None and g["revoked_reason"] == "authorization_code_reused"
        r = client.post(MCP, json=rpc("ping"),
                        headers={"Authorization": f"Bearer {first.json()['access_token']}"})
        assert r.status_code == 401

    def test_redirect_uri_mismatch_at_the_token_endpoint(self, client, register, paid, analyst_headers):
        reg, verifier, code = self._code(client, register, analyst_headers)
        r = token(client, grant_type="authorization_code", code=code, client_id=reg["client_id"],
                  redirect_uri="https://claude.ai/other", code_verifier=verifier)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_grants WHERE tenant_id = %s", (paid["id"],))["n"] == 0

    def test_expired_code(self, client, register, paid, analyst_headers):
        reg, verifier, code = self._code(client, register, analyst_headers)
        execute("UPDATE oauth_codes SET expires_at = NOW() - INTERVAL '1 second' WHERE code_hash = %s",
                (hashlib.sha256(code.encode()).hexdigest(),))
        r = token(client, grant_type="authorization_code", code=code, client_id=reg["client_id"],
                  redirect_uri=REDIRECT, code_verifier=verifier)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_grants WHERE tenant_id = %s", (paid["id"],))["n"] == 0

    def test_another_clients_code_is_refused(self, client, register, paid, analyst_headers):
        reg, verifier, code = self._code(client, register, analyst_headers)
        other = register().json()
        r = token(client, grant_type="authorization_code", code=code, client_id=other["client_id"],
                  redirect_uri=REDIRECT, code_verifier=verifier)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_grants WHERE tenant_id = %s", (paid["id"],))["n"] == 0

    def test_unknown_client_at_the_token_endpoint(self, client):
        r = token(client, grant_type="authorization_code", code="x", client_id="sc_nobody",
                  redirect_uri=REDIRECT, code_verifier="v" * 50)
        assert r.status_code == 401 and r.json()["error"] == "invalid_client"

    def test_rotated_refresh_token_reuse_revokes_the_grant(self, client, connect, analyst_headers):
        tok = connect(analyst_headers)
        first = token(client, grant_type="refresh_token", refresh_token=tok["refresh_token"],
                      client_id=tok["client_id"])
        assert first.status_code == 200
        replay = token(client, grant_type="refresh_token", refresh_token=tok["refresh_token"],
                       client_id=tok["client_id"])
        assert replay.status_code == 400 and replay.json()["error"] == "invalid_grant"
        g = grant_row(tok["grant_id"])
        assert g["revoked_at"] is not None and g["revoked_reason"] == "refresh_token_reused"
        # The legitimate holder's NEW tokens die with it.
        r = client.post(MCP, json=rpc("ping"),
                        headers={"Authorization": f"Bearer {first.json()['access_token']}"})
        assert r.status_code == 401
        newer = token(client, grant_type="refresh_token", refresh_token=first.json()["refresh_token"],
                      client_id=tok["client_id"])
        assert newer.status_code == 400

    def test_rfc7009_revoking_the_refresh_token_ends_the_grant(self, client, connect, analyst_headers):
        tok = connect(analyst_headers)
        r = client.post("/api/v1/oauth/revoke", data={"token": tok["refresh_token"],
                                                      "client_id": tok["client_id"]})
        assert r.status_code == 200
        assert grant_row(tok["grant_id"])["revoked_at"] is not None
        assert client.post(MCP, json=rpc("ping"), headers=tok["headers"]).status_code == 401


# ── 5. /authorize never redirects to an untrusted URI ────────────────────────

class TestAuthorizeValidation:
    def test_unknown_client_lands_on_the_consent_page_error(self, client):
        _v, challenge = pkce()
        r = start(client, "sc_nobody", challenge)
        assert r.status_code == 302
        loc = r.headers["location"]
        assert "/autorizar?" in loc and _qs(loc)["error"] == "unknown_client"
        assert not loc.startswith(REDIRECT)

    def test_unregistered_redirect_uri_is_not_followed(self, client, register):
        reg = register().json()
        _v, challenge = pkce()
        r = start(client, reg["client_id"], challenge, redirect="https://evil.example/cb")
        loc = r.headers["location"]
        assert "evil.example" not in loc.split("?")[0]
        assert _qs(loc)["error"] == "invalid_redirect_uri"

    def test_missing_pkce_goes_back_to_the_client_with_an_error(self, client, register):
        reg = register().json()
        r = client.get("/api/v1/oauth/authorize", params={
            "response_type": "code", "client_id": reg["client_id"], "redirect_uri": REDIRECT,
            "state": "s1"}, follow_redirects=False)
        q = _qs(r.headers["location"])
        assert r.headers["location"].startswith(REDIRECT)
        assert q["error"] == "invalid_request" and q["state"] == "s1"

    def test_a_foreign_resource_is_refused(self, client, register):
        reg = register().json()
        _v, challenge = pkce()
        r = start(client, reg["client_id"], challenge, resource="https://other.example/mcp")
        assert _qs(r.headers["location"])["error"] == "invalid_target"

    def test_loopback_redirect_may_change_port(self, client, register):
        reg = register(redirect_uris=["http://127.0.0.1:1234/callback"]).json()
        _v, challenge = pkce()
        r = start(client, reg["client_id"], challenge, redirect="http://127.0.0.1:59999/callback")
        request_id_from(r)


# ── 6. Who may grant what ────────────────────────────────────────────────────

class TestConsentPermissions:
    def test_viewer_cannot_grant_write(self, client, register, paid, viewer_headers):
        reg = register().json()
        _v, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        view = client.get(f"/api/v1/oauth/authorize/requests/{rid}", headers=viewer_headers).json()["data"]
        assert view["can_write"] is False
        r = decide(client, viewer_headers, rid, level="write")
        assert r.status_code == 403 and r.json()["error_code"] == "oauth_write_not_allowed"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_codes WHERE tenant_id = %s", (paid["id"],))["n"] == 0
        # The request survives, so the viewer can still grant read from the page.
        assert query_one("SELECT 1 FROM oauth_authorization_requests WHERE id = %s", (rid,)) is not None
        ok_ = decide(client, viewer_headers, rid, level="read")
        assert ok_.status_code == 200
        assert query_one("SELECT scope FROM oauth_codes WHERE tenant_id = %s", (paid["id"],))["scope"] == "read"

    def test_deny_returns_access_denied_and_issues_nothing(self, client, register, paid, analyst_headers):
        reg = register().json()
        _v, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        r = decide(client, analyst_headers, rid, approve=False)
        q = _qs(r.json()["data"]["redirect_url"])
        assert q["error"] == "access_denied" and q["state"] == "st-123"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_codes WHERE tenant_id = %s", (paid["id"],))["n"] == 0

    def test_an_api_key_cannot_approve(self, client, register, paid, auth_headers):
        key = client.post("/api/v1/api-keys", json={"name": "k", "scope": "write"},
                          headers=auth_headers).json()["data"]["key"]
        reg = register().json()
        _v, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        r = decide(client, {"Authorization": f"Bearer {key}"}, rid, level="write")
        assert r.status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM oauth_codes WHERE tenant_id = %s", (paid["id"],))["n"] == 0

    def test_free_tier_is_offered_the_write_to_us_card_and_refused(
        self, client, register, test_tenant, analyst_headers, monkeypatch,
    ):
        monkeypatch.setattr(settings, "testing_mode", False)
        execute("UPDATE tenants SET tier = 'free' WHERE id = %s", (test_tenant["id"],))
        reg = register().json()
        _v, challenge = pkce()
        rid = request_id_from(start(client, reg["client_id"], challenge))
        view = client.get(f"/api/v1/oauth/authorize/requests/{rid}", headers=analyst_headers).json()["data"]
        assert view["feature_available"] is False
        r = decide(client, analyst_headers, rid, level="read")
        assert r.status_code == 403 and r.json()["error_code"] == "plan_feature_locked"
        assert query_one("SELECT COUNT(*) AS n FROM oauth_codes WHERE tenant_id = %s",
                         (test_tenant["id"],))["n"] == 0


# ── 7. The token is held to exactly what a key is ────────────────────────────

class TestTokenSemantics:
    def test_read_token_cannot_write_and_state_is_unchanged(self, client, connect, auth_headers, paid):
        tok = connect(auth_headers, level="read")
        before = sessions_count(paid["id"])
        r = client.post("/api/v1/sessions", json={"name": "from-claude"}, headers=tok["headers"])
        assert r.status_code == 403 and r.json()["error_code"] == "api_key_scope_insufficient"
        assert sessions_count(paid["id"]) == before

    def test_write_token_writes(self, client, connect, analyst_headers, paid):
        tok = connect(analyst_headers, level="write")
        before = sessions_count(paid["id"])
        r = client.post("/api/v1/sessions", json={"name": "from-claude"}, headers=tok["headers"])
        assert r.status_code == 201, r.text
        assert sessions_count(paid["id"]) == before + 1

    def test_write_is_capped_by_the_persons_current_role(self, client, connect, analyst_headers,
                                                         analyst_user, paid):
        tok = connect(analyst_headers, level="write")
        execute("UPDATE users SET role = 'viewer' WHERE id = %s", (analyst_user["user"]["id"],))
        before = sessions_count(paid["id"])
        r = client.post("/api/v1/sessions", json={"name": "after-demotion"}, headers=tok["headers"])
        assert r.status_code == 403
        assert sessions_count(paid["id"]) == before

    def test_admin_write_token_acts_as_an_analyst_not_an_admin(self, connect, auth_headers):
        tok = connect(auth_headers, level="write")
        from backend.oauth.service import resolve_access_token
        assert resolve_access_token(tok["access_token"])["role"] == "analyst"
        read = connect(auth_headers, level="read")
        assert resolve_access_token(read["access_token"])["role"] == "viewer"

    @pytest.mark.parametrize("path", ["/api/v1/users", "/api/v1/api-keys", "/api/v1/oauth/grants"])
    def test_refused_on_routes_no_machine_credential_may_call(self, client, connect, auth_headers, path):
        tok = connect(auth_headers)
        r = client.get(path, headers=tok["headers"])
        assert r.status_code == 403 and r.json()["error_code"] == "api_key_route_not_exposed"

    def test_refused_calls_are_not_metered(self, client, connect, auth_headers, paid):
        tok = connect(auth_headers)
        client.get("/api/v1/users", headers=tok["headers"])
        assert query_one("SELECT 1 FROM api_usage_daily WHERE tenant_id = %s AND api_key_id = %s",
                         (paid["id"], f"oauth:{tok['grant_id']}")) is None

    def test_plan_downgrade_stops_an_existing_token(self, client, connect, auth_headers, paid, monkeypatch):
        tok = connect(auth_headers)
        monkeypatch.setattr(settings, "testing_mode", False)
        execute("UPDATE tenants SET tier = 'free' WHERE id = %s", (paid["id"],))
        r = client.post(MCP, json=rpc("ping"), headers=tok["headers"])
        assert r.status_code == 403 and r.json()["error_code"] == "plan_feature_locked"
        # The MCP gate itself refused, not the generic API one: today every plan
        # with the API also has MCP, so only the feature name tells them apart.
        assert r.json()["error_params"]["feature"] == "mcp"

    def test_deactivated_person_is_a_401(self, client, connect, analyst_headers, analyst_user, paid):
        tok = connect(analyst_headers)
        from backend.users import service as user_svc
        user_svc.update_status(paid["id"], analyst_user["user"]["id"], "inactive")
        assert client.post(MCP, json=rpc("ping"), headers=tok["headers"]).status_code == 401
        r = token(client, grant_type="refresh_token", refresh_token=tok["refresh_token"],
                  client_id=tok["client_id"])
        assert r.status_code == 400

    def test_password_change_is_a_401(self, client, connect, analyst_headers, analyst_user, paid):
        tok = connect(analyst_headers)
        from backend.users import service as user_svc
        user_svc.update_password(paid["id"], analyst_user["user"]["id"], "AnotherPass456!")
        assert client.post(MCP, json=rpc("ping"), headers=tok["headers"]).status_code == 401

    def test_rate_limit_applies_per_grant(self, client, connect, auth_headers, monkeypatch):
        tok = connect(auth_headers)
        from backend.auth import api_key_auth
        monkeypatch.setattr(settings, "testing_mode", False)
        monkeypatch.setattr(api_key_auth, "RATE_MAX_PER_MINUTE", 2)
        codes = [client.post(MCP, json=rpc("ping"), headers=tok["headers"]).status_code for _ in range(3)]
        assert codes == [200, 200, 429]

    def test_erasing_the_tenant_takes_the_grant(self, client, connect, auth_headers, paid):
        tok = connect(auth_headers)
        from backend.tenants.data_export import delete_tenant
        delete_tenant(paid["id"])
        assert grant_row(tok["grant_id"]) is None
        assert client.post(MCP, json=rpc("ping"), headers=tok["headers"]).status_code == 401


# ── 8. Connected apps: list and revoke (permission pair) ─────────────────────

class TestConnectedApps:
    def test_a_person_lists_their_own_and_an_admin_the_companys(
        self, client, connect, analyst_headers, viewer_headers, auth_headers,
    ):
        a = connect(analyst_headers)
        v = connect(viewer_headers)
        own = client.get("/api/v1/oauth/grants", headers=viewer_headers).json()["data"]
        assert [g["id"] for g in own] == [v["grant_id"]]
        everyone = {g["id"] for g in client.get("/api/v1/oauth/grants", headers=auth_headers).json()["data"]}
        assert everyone == {a["grant_id"], v["grant_id"]}

    def test_viewer_cannot_revoke_someone_elses(self, client, connect, analyst_headers, viewer_headers):
        a = connect(analyst_headers)
        r = client.delete(f"/api/v1/oauth/grants/{a['grant_id']}", headers=viewer_headers)
        assert r.status_code == 403
        assert grant_row(a["grant_id"])["revoked_at"] is None
        assert client.post(MCP, json=rpc("ping"), headers=a["headers"]).status_code == 200

    def test_owner_revokes_their_own(self, client, connect, viewer_headers):
        v = connect(viewer_headers)
        r = client.delete(f"/api/v1/oauth/grants/{v['grant_id']}", headers=viewer_headers)
        assert r.status_code == 200
        assert grant_row(v["grant_id"])["revoked_at"] is not None

    def test_admin_revokes_anyones(self, client, connect, analyst_headers, auth_headers, registered_user):
        a = connect(analyst_headers)
        r = client.delete(f"/api/v1/oauth/grants/{a['grant_id']}", headers=auth_headers)
        assert r.status_code == 200
        g = grant_row(a["grant_id"])
        assert g["revoked_at"] is not None and g["revoked_by"] == registered_user["user"]["id"]
        assert client.post(MCP, json=rpc("ping"), headers=a["headers"]).status_code == 401

    def test_a_revoked_grant_stops_its_tokens_even_if_rows_remain(self, client, connect, analyst_headers):
        """Revoking deletes the tokens too; this pins the second lock — the
        grant's own revoked_at — in case a token row ever outlives it."""
        a = connect(analyst_headers)
        execute("UPDATE oauth_grants SET revoked_at = NOW() WHERE id = %s", (a["grant_id"],))
        assert client.post(MCP, json=rpc("ping"), headers=a["headers"]).status_code == 401

    def test_another_tenants_grant_is_not_found(self, client, connect, analyst_headers,
                                                make_tenant_user_headers):
        a = connect(analyst_headers)
        other_admin = make_tenant_user_headers(role="admin")
        r = client.delete(f"/api/v1/oauth/grants/{a['grant_id']}", headers=other_admin)
        assert r.status_code == 404
        assert grant_row(a["grant_id"])["revoked_at"] is None
