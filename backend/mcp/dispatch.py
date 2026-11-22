"""How an MCP tool executes a REST operation: an in-process HTTP call into the app.

## Why through HTTP, and not by calling the endpoint function

A tool could call the router function directly, as the first five did. That
works for a read and is wrong for a write: the guards, the route-exposure check,
the key's scope, request validation, `Idempotency-Key`, the plan ceilings, the
rate window, metering and the machine audit trail are all wired to the HTTP
request — dependencies and middleware — not to the function. A write that
skipped them would be a second, unguarded API.

So every operation runs as a real request into the same ASGI app
(`httpx.AsyncClient(transport=ASGITransport(app))`), carrying the caller's own
credential header VERBATIM. Whatever credential the guards accept — an
`sk_live_*` key, a browser session, an OAuth access token — the inner request is
authenticated, scoped, limited and recorded exactly as the same call over REST
would be. Nothing here decides who may do what; it only forwards.

Consequence worth knowing: each operation a tool runs is one more API call
against the key's per-minute window and daily meter, on top of the `POST /mcp`
that carried it. That is the price of "exactly as over REST".

## The three refusals that happen before any request leaves

* an operation that is not on the public surface (it is not in the catalogue,
  so there is nothing to resolve the id to);
* the MCP endpoint itself (no recursion);
* path parameters that would make the URL resolve to a DIFFERENT route than the
  operation named (`sku = "../../api-keys"`): the built path is matched against
  the router and must land on the operation's own route.

Plus the two locks from the owner's decision of 2026-11-11, applied here so no
tool can route around them: a write needs a write credential, and a destructive
operation needs `confirm: true` on the call.
"""
from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, unquote, urlencode

from backend.api.public_surface import API_PREFIX
from backend.auth.guards import CurrentUser
from backend.mcp import operations as ops_mod
from backend.mcp.operations import Operation

log = logging.getLogger(__name__)

# How much JSON one tool answer carries before it is cut, in characters of its
# serialised form. Roughly 12k tokens: enough for a page of a list, small enough
# that one answer does not crowd a model's context out.
MAX_RESPONSE_CHARS = 50_000

# Headers copied from the MCP request onto every inner request. The credential
# (whichever header carried it) and the client's forwarded address, so the
# tenant's IP allowlist judges the real caller and not the loopback.
_FORWARDED_HEADERS = ("authorization", "x-api-key", "x-forwarded-for", "user-agent")

_TIMEOUT_SECONDS = 120.0


# ── Errors a tool turns into an `isError` result ─────────────────────────────

class ToolRefusal(Exception):
    """Refused before anything was sent. Carries the text the model reads."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class ConfirmationRequired(Exception):
    """A destructive operation was reached without `confirm: true`."""

    def __init__(self, op: Operation, request: dict):
        super().__init__(op.id)
        self.op = op
        self.request = request


class OperationFailed(Exception):
    """The operation ran and answered an error status."""

    def __init__(self, reply: "Reply"):
        super().__init__(f"{reply.op.id} -> {reply.status}")
        self.reply = reply


# ── The call context ─────────────────────────────────────────────────────────

@dataclass
class CallContext:
    """Who is calling and how to reach the app, for one MCP request."""
    app: Any
    user: CurrentUser
    headers: dict[str, str]
    client: tuple[str, int] = ("127.0.0.1", 0)
    base_url: str = "http://testserver/"
    # Set per tool call: whether the arguments carried `confirm: true`.
    confirmed: bool = False
    # The operations the running tool declared. A curated tool may only reach
    # what it declares (so its annotations cannot understate what it does);
    # None for the generic tools, which reach the whole catalogue.
    allowed_ops: frozenset[str] | None = None
    # Every operation actually dispatched in this context, in order, and the
    # last one (its paging parameters word the truncation note). Read by tests
    # — a destructive call without confirm must leave this empty.
    dispatched: list[str] = field(default_factory=list)
    last_op: Operation | None = None

    @classmethod
    def from_request(cls, request, user: CurrentUser) -> "CallContext":
        headers = {
            name: request.headers[name]
            for name in _FORWARDED_HEADERS if request.headers.get(name)
        }
        client = (request.client.host, request.client.port or 0) if request.client \
            else ("127.0.0.1", 0)
        return cls(app=request.app, user=user, headers=headers, client=client,
                   base_url=str(request.base_url))

    @property
    def scope(self) -> str:
        """'write' or 'read' — the same mapping a key's scope has to its role.

        A write key acts as an analyst and a read key as a viewer
        (`public_surface.SCOPE_ROLE`); a person's session acts as their role.
        """
        return "write" if self.user.role in ("admin", "analyst") else "read"

    def operation(self, op_id: str) -> Operation:
        op = ops_mod.get(self.app, op_id)
        if op is None:
            raise ToolRefusal(
                "mcp_unknown_operation",
                f"There is no operation {op_id!r} on StockAI's public API. Find the right id "
                f"with search_operations.",
                {"operation_id": op_id},
            )
        return op

    async def run(self, op_id: str, *, path_params: dict | None = None,
                  query: dict | None = None, body: Any = None,
                  headers: dict | None = None) -> "Reply":
        """Execute one catalogue operation as the caller. Every tool goes through here."""
        op = self.operation(op_id)
        if self.allowed_ops is not None and op.id not in self.allowed_ops:
            raise ToolRefusal(
                "mcp_undeclared_operation",
                f"This tool tried to reach {op.id}, which it does not declare. Nothing was sent.",
            )
        request = build_request(self.app, op, path_params or {}, query or {}, body,
                                headers or {})
        if not op.read_only and self.scope != "write":
            raise ToolRefusal(
                "mcp_write_scope_required",
                f"{op.method} {op.path} ({op.summary}) changes data, and this connection "
                f"uses a read-only credential. Nothing was changed. To allow writes, connect "
                f"StockAI with a write-scope API key.",
                {"operation_id": op.id, "required_scope": "write", "credential_scope": "read"},
            )
        if op.destructive and not self.confirmed:
            raise ConfirmationRequired(op, request)
        return await self._send(op, request)

    async def _send(self, op: Operation, request: dict) -> "Reply":
        import httpx

        if ops_mod.is_mcp_path(request["path"]):    # belt and braces: never in the catalogue
            raise ToolRefusal("mcp_recursion_refused",
                              "The MCP endpoint cannot call itself.")
        headers = dict(self.headers)
        headers.update(request["headers"])
        transport = httpx.ASGITransport(app=self.app, client=self.client,
                                        raise_app_exceptions=False)
        self.dispatched.append(op.id)
        self.last_op = op
        async with httpx.AsyncClient(transport=transport, base_url=self.base_url,
                                     timeout=_TIMEOUT_SECONDS) as client:
            kwargs: dict[str, Any] = {"params": request["query_pairs"], "headers": headers}
            if request["files"] is not None:
                kwargs["files"] = request["files"]
                kwargs["data"] = request["form"]
            elif request["json_body"] is not _NO_BODY:
                kwargs["json"] = request["json_body"]
            response = await client.request(op.method, API_PREFIX + request["path"], **kwargs)
        return Reply(op=op, status=response.status_code,
                     content_type=(response.headers.get("content-type") or "").split(";")[0].strip(),
                     content=response.content, headers=dict(response.headers),
                     url=API_PREFIX + request["path"] + (
                         "?" + urlencode(request["query_pairs"]) if request["query_pairs"] else ""))


_NO_BODY = object()


# ── Building the request ─────────────────────────────────────────────────────

def _scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _route_for(app, method: str, full_path: str):
    from starlette.routing import Match
    scope = {"type": "http", "path": full_path, "method": method, "root_path": "",
             "headers": [], "query_string": b""}
    for route in app.router.routes:
        match, _child = route.matches(scope)
        if match == Match.FULL:
            return route
    return None


def _file_part(name: str, value: Any) -> tuple:
    """A multipart file from what a model can write in JSON.

    A plain string is the file's text (a CSV pasted into the conversation); an
    object may say `filename` and carry `content` (text) or `content_base64`.
    """
    if isinstance(value, str):
        return (f"{name}.csv", value.encode("utf-8"), "text/csv")
    if isinstance(value, dict):
        filename = str(value.get("filename") or f"{name}.csv")
        if value.get("content_base64") is not None:
            try:
                data = base64.b64decode(str(value["content_base64"]), validate=True)
            except ValueError as exc:
                raise ToolRefusal("mcp_bad_file", f"`{name}.content_base64` is not valid "
                                  f"base64: {exc}") from exc
        elif value.get("content") is not None:
            data = str(value["content"]).encode("utf-8")
        else:
            raise ToolRefusal("mcp_bad_file", f"`{name}` needs `content` (text) or "
                              f"`content_base64`.")
        ctype = str(value.get("content_type") or (
            "text/csv" if filename.lower().endswith(".csv") else "application/octet-stream"))
        return (filename, data, ctype)
    raise ToolRefusal("mcp_bad_file", f"`{name}` must be the file's text, or an object with "
                      f"`filename` and `content` / `content_base64`.")


def build_request(app, op: Operation, path_params: dict, query: dict, body: Any,
                  headers: dict) -> dict:
    """Validate the arguments against the operation and build the request parts."""
    if not isinstance(path_params, dict) or not isinstance(query, dict) \
            or not isinstance(headers, dict):
        raise ToolRefusal("mcp_bad_arguments",
                          "`path_params`, `query` and `headers` must be objects.")

    # Path: every declared parameter, percent-encoded, and nothing undeclared.
    declared_path = {p["name"] for p in op.path_params}
    unknown = sorted(set(path_params) - declared_path)
    if unknown:
        raise ToolRefusal("mcp_bad_arguments",
                          f"{op.id} has no path parameter(s) {unknown}; it takes "
                          f"{sorted(declared_path) or 'none'}.")
    path = op.path
    for name in sorted(declared_path):
        if name not in path_params or path_params[name] in (None, ""):
            raise ToolRefusal("mcp_bad_arguments",
                              f"{op.id} needs the path parameter `{name}`.",
                              {"required": sorted(declared_path)})
        raw = _scalar(path_params[name])
        if "\x00" in raw:
            raise ToolRefusal("mcp_bad_arguments", f"`{name}` contains a NUL byte.")
        # `.` is unreserved, so quoting leaves a `..` segment intact — and the
        # HTTP client removes dot segments before sending. The route check
        # below passed on `/x/../y` (a `..` is a fine value for `{sku}`) while
        # `/y` is what ran: `DELETE /inventory/stock/../suppliers/{id}` looked
        # like unlinking a supplier from a SKU and deactivated the supplier.
        if raw.strip() in (".", ".."):
            raise ToolRefusal("mcp_bad_arguments",
                              f"`{name}` cannot be `.` or `..`.")
        # A `/` inside a value is percent-encoded above, so a whole-segment
        # `.`/`..` is the only way a value can become a dot segment.
        path = path.replace("{" + name + "}", quote(raw, safe=""))
    if ops_mod.is_mcp_path(path):
        raise ToolRefusal("mcp_recursion_refused",
                          "The MCP endpoint cannot be called through itself.")
    # The built URL must reach this operation's own route — never a neighbour,
    # never an internal route, never the MCP endpoint.
    route = _route_for(app, op.method, API_PREFIX + unquote(path))
    if route is None or (op.route is not None and route is not op.route):
        raise ToolRefusal("mcp_bad_arguments",
                          f"The path parameters given make {op.method} {op.path} resolve to a "
                          f"different endpoint. Pass ids exactly as StockAI returned them.",
                          {"path_params": path_params})

    # Query: declared names only, so a misspelt filter is an error and not a
    # silently ignored parameter that returns the unfiltered list.
    declared_query = {p["name"]: p for p in op.query_params}
    unknown = sorted(set(query) - set(declared_query))
    if unknown:
        raise ToolRefusal("mcp_bad_arguments",
                          f"{op.id} has no query parameter(s) {unknown}. It takes: "
                          f"{sorted(declared_query) or 'none'}.")
    pairs: list[tuple[str, str]] = []
    for name, value in query.items():
        if value is None:
            continue
        if isinstance(value, list):
            pairs.extend((name, _scalar(v)) for v in value)
        else:
            pairs.append((name, _scalar(value)))
    missing = [n for n, p in declared_query.items() if p["required"] and query.get(n) is None]
    if missing:
        raise ToolRefusal("mcp_bad_arguments",
                          f"{op.id} needs the query parameter(s) {missing}.")

    # Headers: only the ones the operation declares (Idempotency-Key, ...).
    # Never a credential — those come from the MCP request itself.
    declared_headers = {p["name"].lower(): p["name"] for p in op.header_params}
    out_headers: dict[str, str] = {}
    for name, value in headers.items():
        real = declared_headers.get(str(name).lower())
        if real is None:
            raise ToolRefusal("mcp_bad_arguments",
                              f"{op.id} accepts no header {name!r}. Declared: "
                              f"{sorted(declared_headers.values()) or 'none'}.")
        if value is not None:
            out_headers[real] = _scalar(value)

    # Body.
    json_body: Any = _NO_BODY
    files = None
    form: dict[str, str] = {}
    if op.request_body is None:
        if body not in (None, {}, []):
            raise ToolRefusal("mcp_bad_arguments", f"{op.id} takes no request body.")
    elif op.is_multipart:
        if body is None:
            body = {}
        if not isinstance(body, dict):
            raise ToolRefusal("mcp_bad_arguments",
                              f"{op.id} is a form upload: `body` must be an object of fields.")
        fields = {f["name"]: f for f in (op.request_body["schema"].get("fields") or [])}
        files = []
        for name, value in body.items():
            spec = fields.get(name)
            if spec is None:
                raise ToolRefusal("mcp_bad_arguments",
                                  f"{op.id} has no form field {name!r}. Fields: {sorted(fields)}.")
            if value is None:
                continue
            if spec.get("type") == "file":
                files.append((name, _file_part(name, value)))
            else:
                form[name] = _scalar(value)
        absent = [n for n, f in fields.items() if f.get("required") and body.get(n) is None]
        if absent:
            raise ToolRefusal("mcp_bad_arguments", f"{op.id} needs the field(s) {absent}.")
    else:
        if body is None and op.request_body.get("required"):
            raise ToolRefusal("mcp_bad_arguments",
                              f"{op.id} needs a JSON body. describe_operation shows its shape "
                              f"and an example.")
        if body is not None:
            json_body = body

    return {"path": path, "query_pairs": pairs, "headers": out_headers,
            "json_body": json_body, "files": files, "form": form}


def describe_request(op: Operation, request: dict) -> dict:
    """The request as a person would read it, for a confirmation preview."""
    out: dict[str, Any] = {"method": op.method, "path": API_PREFIX + request["path"]}
    if request["query_pairs"]:
        out["query"] = dict(request["query_pairs"])
    if request["json_body"] is not _NO_BODY:
        out["body"] = request["json_body"]
    if request["files"]:
        out["files"] = [{"field": n, "filename": f[0], "size_bytes": len(f[1])}
                        for n, f in request["files"]]
    if request["form"]:
        out["form"] = request["form"]
    return out


# ── The reply ────────────────────────────────────────────────────────────────

@dataclass
class Reply:
    op: Operation
    status: int
    content_type: str
    content: bytes
    headers: dict
    url: str

    @property
    def ok(self) -> bool:
        return self.status < 400

    @property
    def is_json(self) -> bool:
        return self.content_type in ("application/json", "") and bool(self.content) \
            or self.content_type.endswith("+json")

    def json(self) -> Any:
        try:
            return json.loads(self.content)
        except ValueError:
            return None

    def data(self) -> Any:
        """The response's `data`, unwrapped from the `{success, data, meta}` envelope.

        Raises `OperationFailed` on an error status, so a curated tool that
        calls several operations stops at the first failure and reports it.
        """
        if not self.ok:
            raise OperationFailed(self)
        if not self.content:
            return {"status": self.status, "note": "The operation succeeded with no content."}
        if not self.is_json:
            return binary_summary(self)
        body = self.json()
        if isinstance(body, dict) and "data" in body and "success" in body:
            return body["data"]
        return body


def binary_summary(reply: Reply) -> dict:
    """A file download, described instead of carried."""
    return {
        "operation": reply.op.id,
        "status": reply.status,
        "content_type": reply.content_type or "application/octet-stream",
        "size_bytes": len(reply.content),
        "download": {"method": reply.op.method, "path": reply.url},
        "note": (
            "This operation returns a file, which is not passed through MCP. Download it "
            "over the REST API with the same credential: "
            f"{reply.op.method} {reply.url}."
        ),
    }


_STATUS_HINTS = {
    400: "The request was refused as malformed; read the detail and correct the arguments.",
    401: "The credential was not accepted (wrong, revoked or expired). A person has to "
         "reconnect StockAI with a valid key.",
    403: "The credential may not do this (read-only key, role, plan or an endpoint a key "
         "cannot call). Nothing was changed.",
    404: "Not found. Check the id — list or search for it first rather than guessing.",
    409: "Conflict with the current state (already done, or a duplicate). Read the detail "
         "before retrying.",
    413: "The payload is larger than StockAI accepts.",
    422: "Validation failed: the detail names each field that is wrong. describe_operation "
         "shows the expected shape.",
    429: "Rate limited. Wait for `retry_after_seconds` before calling again; do not retry "
         "in a loop.",
}


def error_result(reply: Reply) -> dict:
    """An error status as a tool result the model can act on."""
    body = reply.json() if reply.is_json else None
    detail: Any = None
    code = None
    params = None
    if isinstance(body, dict):
        detail = body.get("detail")
        code = body.get("error_code")
        params = body.get("error_params")
        if isinstance(detail, dict) and not code:
            code = detail.get("code")
        if detail is None and isinstance(body.get("error"), dict):
            code = code or body["error"].get("code")
            detail = body["error"].get("message")
    elif reply.content:
        detail = reply.content[:500].decode("utf-8", "replace")
    if isinstance(detail, list):          # FastAPI's 422 list of field errors
        detail = detail[:20]
    structured: dict[str, Any] = {
        "operation": reply.op.id,
        "request": f"{reply.op.method} {reply.url}",
        "status": reply.status,
        "error_code": code,
        "detail": detail,
    }
    if params:
        structured["error_params"] = params
    retry = reply.headers.get("retry-after")
    if retry:
        structured["retry_after_seconds"] = retry
    hint = _STATUS_HINTS.get(reply.status) or (
        "StockAI failed on its side; the failure was logged." if reply.status >= 500 else "")
    if hint:
        structured["hint"] = hint
    text = (f"{reply.op.method} {reply.url} answered HTTP {reply.status}"
            + (f" ({code})" if code else "") + ": "
            + (detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False))
            + (f" — {hint}" if hint else ""))
    return {"content": [{"type": "text", "text": text}], "structuredContent": structured,
            "isError": True}


def refusal_result(exc: ToolRefusal) -> dict:
    structured = {"error_code": exc.code, "detail": exc.message, **exc.details}
    return {"content": [{"type": "text", "text": f"{exc.message} (code: {exc.code})"}],
            "structuredContent": structured, "isError": True}


def confirmation_result(exc: ConfirmationRequired) -> dict:
    """What WOULD happen, said plainly, with nothing changed."""
    op = exc.op
    planned = describe_request(op, exc.request)
    structured = {
        "error_code": "mcp_confirmation_required",
        "executed": False,
        "operation": op.id,
        "summary": op.summary,
        "would_run": planned,
        "why_it_needs_confirmation": op.destructive_reason,
        "what_it_does": op.description,
        "how_to_proceed": (
            "Show this to the person. Only if they agree, call the same tool again with the "
            "same arguments plus `confirm: true`."
        ),
    }
    text = (
        f"NOT EXECUTED — confirmation required. This would run {planned['method']} "
        f"{planned['path']} ({op.summary}). It cannot be undone: {op.destructive_reason}. "
        f"Nothing was changed. Ask the person; if they agree, repeat the call with "
        f"`confirm: true`.\nRequest that would be sent: "
        f"{json.dumps(planned, ensure_ascii=False, default=str)}"
    )
    return {"content": [{"type": "text", "text": text}], "structuredContent": structured,
            "isError": True}


# ── Fitting an answer into a model's context ─────────────────────────────────

def _lists(node: Any, path: tuple = (), depth: int = 0, out: list | None = None) -> list:
    """Every list in the payload (to depth 3) with the key path that reaches it."""
    out = [] if out is None else out
    if isinstance(node, list):
        out.append((path, node))
    if isinstance(node, dict) and depth < 3:
        for k, v in node.items():
            _lists(v, path + (k,), depth + 1, out)
    return out


def _replace(node: Any, path: tuple, value: Any) -> Any:
    if not path:
        return value
    copy = dict(node)
    copy[path[0]] = _replace(node[path[0]], path[1:], value)
    return copy


def _size(payload: Any) -> int:
    return len(json.dumps(payload, ensure_ascii=False, default=str))


def fit(payload: Any, op: Operation | None, limit: int | None = None) -> tuple[Any, str | None]:
    """The payload cut to `limit` characters, and a note saying exactly what was cut.

    The longest list is shortened to as many leading items as fit. When no list
    explains the size, the serialised text itself is cut. Never silently: the
    note names the field, the counts and how to ask for the rest.
    """
    limit = MAX_RESPONSE_CHARS if limit is None else limit
    total_chars = _size(payload)
    if total_chars <= limit:
        return payload, None
    paging = op.paging_params if op is not None else []
    how = (f"Ask for the rest with the query parameter(s) {', '.join(paging)}"
           if paging else
           "Narrow the request with the operation's filters (describe_operation lists them)")

    candidates = sorted(_lists(payload), key=lambda pl: _size(pl[1]), reverse=True)
    for path, items in candidates:
        if len(items) < 2:
            continue
        lo, hi = 0, len(items)
        while lo < hi:                       # most items that still fit
            mid = (lo + hi + 1) // 2
            if _size(_replace(payload, path, items[:mid])) + 400 <= limit:
                lo = mid
            else:
                hi = mid - 1
        if lo == 0:
            continue
        where = ".".join(str(p) for p in path) or "(the response list)"
        note = (f"Response truncated: kept the first {lo} of {len(items)} items of `{where}` "
                f"({total_chars} characters in full, the limit per answer is {limit}). {how}.")
        return _replace(payload, path, items[:lo]), note

    text = json.dumps(payload, ensure_ascii=False, default=str)
    note = (f"Response truncated: showing the first {limit} of {total_chars} characters of the "
            f"JSON answer. {how}.")
    return {"truncated_json_text": text[:limit]}, note
