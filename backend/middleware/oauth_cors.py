"""Open CORS, without credentials, on the OAuth paths a browser-based MCP
client calls from its own origin.

The app's CORSMiddleware admits only the app's origin, with credentials —
right for every other route, and exactly wrong here: a web MCP client (an
inspector, a chat app running in a browser) discovers this server, registers
and trades its code from an origin nobody can list in advance. None of these
paths reads a cookie or an Authorization header that a browser would attach on
its own, so `Access-Control-Allow-Origin: *` with no credentials gives a page
nothing it could not already get by asking the same URL from a server.

It sits OUTSIDE the app's CORSMiddleware (added after it): Starlette answers a
preflight from an unlisted origin with a 400 before any route runs, so the
preflight for these paths has to be answered here first.
"""
from __future__ import annotations

OPEN_PATHS = (
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-authorization-server",
    "/.well-known/openid-configuration",
    "/api/v1/oauth/register",
    "/api/v1/oauth/token",
    "/api/v1/oauth/revoke",
)

_ALLOW_HEADERS = b"Authorization, Content-Type, MCP-Protocol-Version"
_ALLOW_METHODS = b"GET, POST, OPTIONS"


def is_open_path(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in OPEN_PATHS)


class OAuthCorsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not is_open_path(scope.get("path", "")):
            return await self.app(scope, receive, send)

        headers = dict(scope.get("headers") or [])
        if scope.get("method") == "OPTIONS" and b"access-control-request-method" in headers:
            await send({
                "type": "http.response.start",
                "status": 204,
                "headers": [
                    (b"access-control-allow-origin", b"*"),
                    (b"access-control-allow-methods", _ALLOW_METHODS),
                    (b"access-control-allow-headers", _ALLOW_HEADERS),
                    (b"access-control-max-age", b"600"),
                ],
            })
            await send({"type": "http.response.body", "body": b""})
            return

        async def send_with_cors(message):
            if message["type"] == "http.response.start":
                kept = [(k, v) for k, v in message.get("headers", [])
                        if not k.lower().startswith(b"access-control-")]
                kept.append((b"access-control-allow-origin", b"*"))
                kept.append((b"access-control-expose-headers", b"WWW-Authenticate"))
                message = {**message, "headers": kept}
            await send(message)

        await self.app(scope, receive, send_with_cors)
