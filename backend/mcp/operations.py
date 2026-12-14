"""The operation catalogue: every REST operation an API key may call, as MCP sees it.

## One surface, not two

The catalogue is built from `backend/scripts/export_public_api.iter_operations`,
which is built from `backend/api/public_surface.py` — the same rule that decides
what an `sk_live_*` key may call over REST and what the developer reference
publishes. A route added to an exposed tag appears here on the next start; a
route moved to an internal tag disappears from both at once. There is no list in
this file of what MCP may reach, so there is nothing to keep in step.

## Read, write, destructive

Every operation is one of three kinds, and the kind decides how a tool that
reaches it is annotated and whether it runs without a confirmation:

* **read** — a `GET`, or any operation a read-scope key may call (the
  read-scope POSTs only compute: a preview, a narrative, a prediction).
* **write** — everything else. Needs a write-scope credential, exactly as over
  REST: the guard in `backend/auth/guards.py` refuses it on the inner call even
  if this layer did not.
* **destructive** — a write with no inverse anywhere in the product, or one
  whose effect leaves the building. Every `DELETE` is destructive by rule (no
  per-route decision, so a new one cannot slip through unclassified); the
  non-DELETE ones are named in `DESTRUCTIVE_WRITES` with the reason. A
  destructive operation never runs unless the call carries `confirm: true`
  (owner's decision, 2026-11-11) — without it the tool answers with what WOULD
  happen and changes nothing.

`test_mcp_full_surface.py` pins every entry of `DESTRUCTIVE_WRITES` to a real
operation on the surface, so a renamed route cannot leave a stale entry that
silently stops guarding anything.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from backend.api.public_surface import API_PREFIX

# The path the MCP endpoint itself is mounted on. A tool may never dispatch to
# it: an operation that calls the server that is executing it is a loop with a
# rate limit as its only exit.
MCP_PATH = "/mcp"

# ── Non-DELETE writes with no inverse in the product ─────────────────────────
# (method, path without /api/v1) -> why it is irreversible. Every DELETE is
# destructive by rule and is not listed here.
DESTRUCTIVE_WRITES: dict[tuple[str, str], str] = {
    ("POST", "/contract/v2/loads/{load_id}/apply"):
        "writes the load's rows into the company's data; it can be taken back with `undo` only while "
        "it is the last load of its source and entity, within 30 days, and no later load touched the same rows",
    ("POST", "/contract/v2/loads/{load_id}/undo"):
        "puts back the rows the load changed; the load cannot be applied again, a new file has to be loaded",
    ("POST", "/promotions/{promotion_id}/evaluate"):
        "closes a finished promotion with its measured result; a measured promotion is "
        "history and can no longer be edited or deleted",
    ("POST", "/promotions/evaluate-due"):
        "closes every finished promotion with its measured result; a measured promotion is "
        "history and can no longer be edited or deleted",
    ("POST", "/pricing/recommendations/{rec_id}/approve"):
        "records the approved price in the pricing log and, when the company enabled it, "
        "overwrites the sale price on its stock rows; the previous price is only in the log",
    ("POST", "/inventory/log-po"):
        "records a purchase order; there is no way to void a recorded order through the API, "
        "and its units start counting as stock on the way",
    ("POST", "/inventory/po"):
        "records a purchase order written by hand; there is no way to void it through the API",
    ("POST", "/inventory/po/import"):
        "records one purchase order per order reference in the file; none of them can be "
        "voided through the API",
    ("POST", "/inventory/po/{po_log_id}/send"):
        "emails and WhatsApps the order's PDF to its suppliers; a message that left cannot be "
        "recalled (`unsend` only clears the sent mark)",
    ("POST", "/inventory/alerts/send-now"):
        "sends the inventory alert to the tenant's admins by email and WhatsApp now; a sent "
        "message cannot be recalled",
    ("POST", "/purchase-orders/{po_log_id}/erp-reference"):
        "writes the ERP's document number onto the order once; a different number is refused "
        "afterwards, so a wrong one cannot be corrected through the API",
    ("POST", "/inventory/bulk"):
        "overwrites stock on hand and planning values for every SKU in the file; the previous "
        "values are not kept",
    ("POST", "/inventory/shrinkage"):
        "takes units out of stock as breakage, expiry or samples; there is no endpoint that "
        "puts them back",
    ("POST", "/inventory/stock-counts/{count_id}/apply"):
        "writes a physical count's differences into stock, exactly once; it cannot be "
        "un-applied",
    ("POST", "/inventory/stock-counts/{count_id}/cancel"):
        "discards a count and every line counted in it; it cannot be reopened",
    ("POST", "/inventory/transfers/{transfer_id}/receive"):
        "moves the received units into the destination warehouse; a transfer reception has no "
        "undo",
    ("POST", "/inventory/transfers/{transfer_id}/close"):
        "writes the units that never arrived off as shrinkage; it cannot be reopened",
    ("POST", "/inventory/transfers/{transfer_id}/cancel"):
        "cancels a transfer; a cancelled transfer cannot be reopened",
    ("POST", "/data-sources/{source_id}/file"):
        "replaces the data source's file in place; nothing in the product restores the "
        "previous file",
    ("POST", "/data-sources/{source_id}/append"):
        "adds and UPDATES rows of the data source's file; there is no undo",
    ("POST", "/inventory-sync/profiles/{profile_id}/ingest"):
        "writes the pushed rows into stock; the previous values are not kept",
    ("POST", "/inventory-sync/profiles/{profile_id}/run"):
        "overwrites stock from the customer's database now, and with `override_brake` past "
        "the safety brake; the previous values are not kept",
    ("POST", "/webhooks/{webhook_id}/rotate-secret"):
        "issues a new signing secret and the old one stops verifying at once; every receiver "
        "still holding it starts rejecting deliveries",
}

# Query parameter names that page a list, in the order they are suggested.
_PAGING_PARAMS = ("limit", "offset", "skip", "page", "page_size", "cursor", "since")


@dataclass(frozen=True)
class Operation:
    id: str
    method: str
    path: str                       # without /api/v1
    tag: str
    scope: str                      # 'read' | 'write' (the key scope it needs)
    summary: str
    description: str
    parameters: tuple[dict, ...]
    request_body: dict | None
    success_status: int
    response_content_types: tuple[str, ...]
    read_only: bool
    destructive: bool
    destructive_reason: str
    route: Any = field(compare=False, repr=False, default=None)

    @property
    def path_params(self) -> list[dict]:
        return [p for p in self.parameters if p["in"] == "path"]

    @property
    def query_params(self) -> list[dict]:
        return [p for p in self.parameters if p["in"] == "query"]

    @property
    def header_params(self) -> list[dict]:
        return [p for p in self.parameters if p["in"] == "header"]

    @property
    def paging_params(self) -> list[str]:
        names = {p["name"] for p in self.query_params}
        return [n for n in _PAGING_PARAMS if n in names]

    @property
    def is_multipart(self) -> bool:
        return bool(self.request_body) and \
            self.request_body["content_type"].startswith("multipart/")

    @property
    def kind(self) -> str:
        if self.destructive:
            return "destructive"
        return "read" if self.read_only else "write"

    def summary_line(self) -> dict:
        return {
            "id": self.id,
            "method": self.method,
            "path": self.path,
            "tag": self.tag,
            "summary": self.summary,
            "kind": self.kind,
            "scope": self.scope,
        }

    def describe(self) -> dict:
        """Everything a model needs to build a correct `call_operation`."""
        example: dict[str, Any] = {"operation_id": self.id}
        pp = {p["name"]: p["example"] for p in self.path_params}
        if pp:
            example["path_params"] = pp
        qp = {p["name"]: p["example"] for p in self.query_params if p["required"]}
        if qp:
            example["query"] = qp
        if self.request_body is not None:
            example["body"] = self.request_body.get("example")
        if self.destructive:
            example["confirm"] = True
        return {
            "id": self.id,
            "method": self.method,
            "path": self.path,
            "tag": self.tag,
            "summary": self.summary,
            "description": self.description,
            "kind": self.kind,
            "scope": self.scope,
            "read_only": self.read_only,
            "destructive": self.destructive,
            "destructive_reason": self.destructive_reason or None,
            "needs_confirm": self.destructive,
            "call_with": "call_operation" if self.read_only else "call_write_operation",
            "parameters": list(self.parameters),
            "request_body": self.request_body,
            "success_status": self.success_status,
            "response_content_types": list(self.response_content_types),
            "paging_params": self.paging_params,
            "example_arguments": example,
        }


def _classify(method: str, path: str, scope: str) -> tuple[bool, bool, str]:
    """(read_only, destructive, reason) for one operation."""
    read_only = method == "GET" or scope == "read"
    if method == "DELETE":
        return False, True, (
            "deletes, archives, cancels or unlinks something; treated as irreversible by rule "
            "(every DELETE is)"
        )
    reason = DESTRUCTIVE_WRITES.get((method, path))
    if reason:
        return False, True, reason
    return read_only, False, ""


def _build(app) -> tuple[Operation, ...]:
    from backend.scripts.export_public_api import iter_operations

    ops: list[Operation] = []
    for route, e in iter_operations(app):
        if e["path"] == MCP_PATH or e["path"].startswith(MCP_PATH + "/"):
            continue
        read_only, destructive, reason = _classify(e["method"], e["path"], e["scope"])
        ops.append(Operation(
            id=e["id"],
            method=e["method"],
            path=e["path"],
            tag=e["tag"],
            scope=e["scope"],
            summary=e["summary"],
            description=e["description"],
            parameters=tuple(e["parameters"]),
            request_body=e["request_body"],
            success_status=e["success_status"],
            response_content_types=tuple(e["response_content_types"]),
            read_only=read_only,
            destructive=destructive,
            destructive_reason=reason,
            route=route,
        ))
    ops.sort(key=lambda o: (o.tag, o.path, o.method))
    return tuple(ops)


def catalogue(app) -> tuple[Operation, ...]:
    """The operations of THIS app object, computed once and kept on it.

    Kept on the app rather than in a module global: the test suite builds apps,
    and a cache keyed by anything else would hand one app another's routes.
    """
    cached = getattr(app.state, "_mcp_operations", None)
    if cached is None:
        cached = _build(app)
        app.state._mcp_operations = cached
        app.state._mcp_operations_by_id = {o.id: o for o in cached}
    return cached


def by_id(app) -> dict[str, Operation]:
    catalogue(app)
    return app.state._mcp_operations_by_id


def get(app, op_id: str) -> Operation | None:
    return by_id(app).get(op_id)


def is_mcp_path(path: str) -> bool:
    """True for the MCP endpoint itself, with or without the /api/v1 prefix."""
    bare = path[len(API_PREFIX):] if path.startswith(API_PREFIX) else path
    bare = "/" + bare.strip("/")
    return bare == MCP_PATH or bare.startswith(MCP_PATH + "/")


_WORD = re.compile(r"[a-z0-9]+")


def search(app, query: str = "", *, tag: str | None = None, kind: str | None = None,
           include_writes: bool = True) -> list[Operation]:
    """Operations matching every word of `query`, best match first.

    A word matches the id, method, path, tag, summary or description. The score
    favours the summary and path, which is what a person would scan.
    """
    words = _WORD.findall((query or "").lower())
    out: list[tuple[int, Operation]] = []
    for op in catalogue(app):
        if tag and op.tag != tag:
            continue
        if kind and op.kind != kind:
            continue
        if not include_writes and not op.read_only:
            continue
        head = f"{op.id} {op.method} {op.path} {op.tag} {op.summary}".lower()
        body = (op.description or "").lower()
        score = 0
        for w in words:
            if w in head:
                score += 3
            elif w in body:
                score += 1
            else:
                score = -1
                break
        if score < 0:
            continue
        out.append((score, op))
    out.sort(key=lambda pair: (-pair[0], pair[1].tag, pair[1].path, pair[1].method))
    return [op for _s, op in out]


def tags(app) -> list[str]:
    return sorted({o.tag for o in catalogue(app)})
