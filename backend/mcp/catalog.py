"""The tools an AI client sees: curated ones for daily work, and four that reach everything.

## What changed on 2026-11-11, and why

Until then this catalogue was five reads, under the rule that an MCP client —
which cannot render StockAI's confirmation card or hold an undo token — is given
nothing that writes. The owner overturned that rule on 2026-11-11: StockAI is to
be a connector in Claude, ChatGPT or any MCP client offering **everything the
public REST API offers**, "with locks". The locks are:

1. **Scope.** A write needs a write-scope credential, exactly as over REST (a
   read key acts as a viewer, a write key as an analyst). A read credential is
   not even shown the write tools, and the inner REST call refuses it anyway.
2. **Annotations.** Every tool says whether it reads (`readOnlyHint`), whether
   it can destroy (`destructiveHint`), whether repeating it is harmless
   (`idempotentHint`), and that it touches nothing outside StockAI
   (`openWorldHint: false`) — so a client that asks a human before a write asks.
3. **Confirmation.** A destructive operation (every DELETE, recording or sending
   a purchase order, and the rest of `operations.DESTRUCTIVE_WRITES`) does not
   run unless the call carries `confirm: true`. Without it the tool answers
   with exactly what would happen, and nothing changes. This is enforced in
   `dispatch.CallContext.run`, the one function every tool goes through, so no
   tool can route around it.

## Curated tools and the generic four

Most questions a buyer asks are one of ~25 things — what to buy, the state of a
product, its forecast, the orders, the suppliers — and a model picks a tool by
reading its description. Those get a curated tool with a tight schema. The
other ~280 operations are reached through `search_operations` →
`describe_operation` → `call_operation` / `call_write_operation`, over the same
catalogue the REST API exposes (`operations.py`).

Reads and writes are two generic call tools, not one, so that the annotation on
each is TRUE: `call_operation` can only reach reads and says so;
`call_write_operation` can reach writes and destructive operations and says so,
and a client asks before using it.

## Every tool executes through the REST endpoint itself

A handler names catalogue operations by id and runs them with `ctx.run(...)`,
an in-process HTTP call carrying the caller's own credential (`dispatch.py` says
why). There is no second implementation of any business rule here — the
post-processing below only orders, caps and labels what the endpoint answered.
A curated tool may only run the operations it declares in `operations`
(enforced at runtime), and its `writes` / `destructive` flags must match what
those operations are (`test_mcp_full_surface.py`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from backend.mcp.dispatch import CallContext, ToolRefusal

# The semáforo, ordered the way a buyer reads it. Used when a catalogue is
# larger than one answer can carry: truncating an arbitrary slice would hide
# exactly the rows the question was about.
_URGENCY = {
    "PEDIR_YA": 0,
    "PEDIR_PRONTO": 1,
    "SIN_DATOS": 2,      # not knowing is not the same as being fine
    "SOBRESTOCK": 3,
    "OK": 4,
}

# How many SKUs one `get_inventory_status` answer carries by default.
DEFAULT_ITEM_LIMIT = 50
MAX_ITEM_LIMIT = 500

# How many of the excluded SKUs come back as a sample. The COUNT always
# comes back; the list is diagnostic and a long one earns nothing.
_EXCLUDED_SKU_SAMPLE = 20

GROUPS = ("planning", "inventory", "purchase-orders", "suppliers", "data", "training",
          "forecasts", "reports", "alerts", "discovery")

Handler = Callable[[CallContext, dict], Awaitable[Any]]


@dataclass(frozen=True)
class Tool:
    """One tool: its published descriptor, the function behind it, and what it may reach."""
    name: str
    title: str
    description: str
    group: str
    input_schema: dict[str, Any]
    handler: Handler
    # Catalogue operation ids the handler may run. Empty for the generic tools,
    # which reach the whole catalogue (`generic=True`).
    operations: tuple[str, ...] = ()
    writes: bool = False
    destructive: bool = False
    idempotent: bool = False
    generic: bool = False
    example_arguments: dict[str, Any] = field(default_factory=dict)

    @property
    def read_only(self) -> bool:
        return not self.writes

    @property
    def scope(self) -> str:
        return "write" if self.writes else "read"

    @property
    def needs_confirm(self) -> bool:
        return self.destructive

    def descriptor(self) -> dict[str, Any]:
        """What `tools/list` publishes."""
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {
                "title": self.title,
                "readOnlyHint": self.read_only,
                # Per the spec these two only mean something for a non-read
                # tool; they are stated for every tool so nothing is inferred.
                "destructiveHint": self.destructive,
                "idempotentHint": True if self.read_only else self.idempotent,
                "openWorldHint": False,
            },
        }


# ── Shared argument shapes ───────────────────────────────────────────────────

_SESSION_ARG = {
    "type": "string",
    "description": (
        "Forecast session to read. Omit it to use the tenant's active session — the same one "
        "the StockAI app is showing on screen."
    ),
}

_CONFIRM_ARG = {
    "type": "boolean",
    "description": (
        "Must be true for this to run. Without it nothing changes and the answer describes "
        "exactly what would happen — show that to the person and only repeat the call with "
        "confirm: true after they agree."
    ),
}

_IDEMPOTENCY_ARG = {
    "type": "string",
    "description": (
        "Optional. A unique value (a UUID) for this one order. Retrying with the same value "
        "returns the order already created instead of creating a second one."
    ),
}


def _schema(properties: dict, required: tuple[str, ...] = ()) -> dict:
    out: dict[str, Any] = {"type": "object", "properties": properties,
                           "additionalProperties": False}
    if required:
        out["required"] = list(required)
    return out


def _clamp_int(value: Any, *, default: int, low: int, high: int) -> int:
    """A number a model wrote, made safe without refusing the call.

    Models send `"50"`, `50.0` and occasionally nonsense. Refusing costs a whole
    round trip for something with an obvious reading, so anything unreadable
    falls back to the default and anything out of range is clamped.
    """
    if value is None:
        return default
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _text(args: dict, name: str) -> str | None:
    value = args.get(name)
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _required(args: dict, name: str) -> str:
    value = _text(args, name)
    if value is None:
        raise ToolRefusal("mcp_bad_arguments", f"`{name}` is required.")
    return value


async def _session_id(ctx: CallContext, args: dict) -> str:
    """The session named in the arguments, or the tenant's active one."""
    sid = _text(args, "session_id")
    if sid:
        return sid
    planning = (await ctx.run("get-planning")).data() or {}
    sid = planning.get("active_session_id")
    if not sid:
        raise ToolRefusal(
            "no_completed_session",
            "This tenant has no completed forecast session yet, so there is no forecast to "
            "read. That is a real answer, not a failure: a forecast has to be trained first "
            "(list_sessions, then start_training).",
        )
    return sid


# ── Planning ─────────────────────────────────────────────────────────────────

async def _planning_context(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-planning")).data()


async def _morning_briefing(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-morning-briefing",
                          query={"session_id": _text(args, "session_id")})).data()


async def _purchase_plan(ctx: CallContext, args: dict) -> Any:
    query: dict[str, Any] = {"session_id": _text(args, "session_id")}
    if args.get("window_days") is not None:
        query["window_days"] = _clamp_int(args["window_days"], default=14, low=1, high=90)
    return (await ctx.run("get-inventory-purchase-plan", query=query)).data()


# ── Inventory ────────────────────────────────────────────────────────────────

async def _inventory_status(ctx: CallContext, args: dict) -> Any:
    # A signal we do not have would otherwise filter everything away and come
    # back as a clean, confident "nothing to order" — the exact shape of an
    # answer that costs money.
    signal = (args.get("signal") or "").strip().upper() or None
    if signal and signal not in _URGENCY:
        raise ToolRefusal(
            "mcp_bad_arguments",
            f"Unknown signal {signal!r}. Valid signals: " + ", ".join(_URGENCY) + ".",
        )
    supplier = _text(args, "supplier")
    data = (await ctx.run("get-inventory-status", query={
        "session_id": _text(args, "session_id"),
        "signal": signal,
        "supplier": supplier,
        "sort": "urgency",
    })).data()

    items = data.get("items") or []
    total = len(items)
    limit = _clamp_int(args.get("limit"), default=DEFAULT_ITEM_LIMIT, low=1, high=MAX_ITEM_LIMIT)
    ordered = sorted(
        items,
        key=lambda i: (
            _URGENCY.get(i.get("signal"), 9),
            # Least cover first inside a signal. A missing figure sorts last.
            float("inf") if i.get("coverage_days") is None else i["coverage_days"],
            i.get("sku") or "",
        ),
    )
    data["items"] = ordered[:limit]

    # `summary` stays computed over the WHOLE filtered set, not the page. A
    # summary that counted only what fitted would tell a model there are 4 SKUs
    # to order when there are 300 — the most expensive possible lie here.
    data["returned_items"] = len(data["items"])
    data["total_matching_items"] = total
    data["truncated"] = total > len(data["items"])
    data["ordering"] = "urgency: PEDIR_YA, PEDIR_PRONTO, SIN_DATOS, SOBRESTOCK, OK; least coverage first"
    if data["truncated"]:
        data["truncation_note"] = (
            f"Showing the {len(data['items'])} most urgent of {total} matching SKUs. `summary` "
            f"counts all {total}. Narrow with `signal` or `supplier`, or raise `limit` "
            f"(max {MAX_ITEM_LIMIT})."
        )

    # "The filter matched nothing" and "there is nothing to buy" are different
    # facts, and an empty list looks like the second.
    if total == 0 and (signal or supplier):
        applied = ", ".join(
            part for part in (
                f"signal={signal}" if signal else None,
                f"supplier={supplier!r}" if supplier else None,
            ) if part
        )
        data["empty_reason"] = (
            f"No SKU matched the filter ({applied}). This is the filter matching nothing, NOT "
            f"a catalogue with nothing to order — call again without the filter before "
            f"reporting that stock is fine."
        )

    excluded = data.get("excluded_skus") or []
    data["excluded_skus_total"] = len(excluded)
    data["excluded_skus"] = excluded[:_EXCLUDED_SKU_SAMPLE]
    return data


async def _search_products(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-stock-page", query={
        "q": _text(args, "query"),
        "warehouse": _text(args, "warehouse"),
        "limit": _clamp_int(args.get("limit"), default=50, low=1, high=500),
        "offset": _clamp_int(args.get("offset"), default=0, low=0, high=10**9),
    })).data()


async def _sku_detail(ctx: CallContext, args: dict) -> Any:
    sku = _required(args, "sku")
    status_reply = await ctx.run("get-inventory-status", query={
        "session_id": _text(args, "session_id"), "skus": sku,
        "without_forecast": True,
    })
    status = status_reply.data()
    rows = [i for i in (status.get("items") or []) if i.get("sku") == sku]
    stock_reply = await ctx.run("get-inventory-stock-sku", path_params={"sku": sku})
    stock = None if stock_reply.status == 404 else stock_reply.data()
    out: dict[str, Any] = {
        "sku": sku,
        "signal_and_recommendation": rows[0] if rows else None,
        "stock_record": stock,
        "session_id": status.get("session_id"),
    }
    if not rows and stock is None:
        out["not_found"] = (
            f"StockAI has no product {sku!r}: no stock record and no forecast row. Check the "
            f"exact code with search_products."
        )
    elif not rows:
        out["no_signal_reason"] = (
            "The product has a stock record but no row in the forecast session, so there is no "
            "signal or recommendation for it (it may be new, or excluded from the forecast)."
        )
    return out


# ── Forecasts ────────────────────────────────────────────────────────────────

async def _sku_forecast(ctx: CallContext, args: dict) -> Any:
    sku = _required(args, "sku")
    sid = await _session_id(ctx, args)
    data = (await ctx.run("get-sessions-session_id-forecast-series-sku",
                          path_params={"session_id": sid, "sku": sku},
                          query={"model": _text(args, "model")})).data()
    if isinstance(data, dict):
        data.setdefault("session_id", sid)
    return data


async def _forecast_accuracy(ctx: CallContext, args: dict) -> Any:
    sid = await _session_id(ctx, args)
    data = (await ctx.run("get-sessions-session_id-accuracy",
                          path_params={"session_id": sid})).data()
    if isinstance(data, dict):
        data.setdefault("session_id", sid)
    return data


# ── Purchase orders ──────────────────────────────────────────────────────────

async def _list_purchase_orders(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-po-history-page", query={
        "status": _text(args, "status"),
        "q": _text(args, "query"),
        "limit": _clamp_int(args.get("limit"), default=50, low=1, high=100),
        "offset": _clamp_int(args.get("offset"), default=0, low=0, high=10**9),
    })).data()


async def _get_purchase_order(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-po-po_log_id-items",
                          path_params={"po_log_id": _required(args, "po_log_id")})).data()


async def _overdue_purchase_orders(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-po-overdue")).data()


async def _create_purchase_order(ctx: CallContext, args: dict) -> Any:
    body: dict[str, Any] = {
        "supplier_id": _required(args, "supplier_id"),
        "lines": args.get("lines") or [],
    }
    if _text(args, "destination_warehouse"):
        body["destination_warehouse"] = _text(args, "destination_warehouse")
    headers = {"Idempotency-Key": _text(args, "idempotency_key")} \
        if _text(args, "idempotency_key") else {}
    return (await ctx.run("post-inventory-po", body=body, headers=headers)).data()


async def _record_recommended_order(ctx: CallContext, args: dict) -> Any:
    sid = await _session_id(ctx, args)
    body: dict[str, Any] = {}
    if args.get("items"):
        body["items"] = args["items"]
    if _text(args, "destination_warehouse"):
        body["destination_warehouse"] = _text(args, "destination_warehouse")
    headers = {"Idempotency-Key": _text(args, "idempotency_key")} \
        if _text(args, "idempotency_key") else {}
    return (await ctx.run("post-inventory-log-po", query={"session_id": sid},
                          body=body, headers=headers)).data()


async def _send_purchase_order(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("post-inventory-po-po_log_id-send",
                          path_params={"po_log_id": _required(args, "po_log_id")},
                          body={"request_confirmation": bool(args.get("request_confirmation"))},
                          )).data()


async def _receive_purchase_order(ctx: CallContext, args: dict) -> Any:
    body: dict[str, Any] = {}
    if args.get("lines"):
        body["lines"] = args["lines"]
    if _text(args, "received_at"):
        body["received_at"] = _text(args, "received_at")
    return (await ctx.run("post-inventory-po-po_log_id-receive",
                          path_params={"po_log_id": _required(args, "po_log_id")},
                          body=body)).data()


# ── Suppliers ────────────────────────────────────────────────────────────────

async def _list_suppliers(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-suppliers-page", query={
        "q": _text(args, "query"),
        "limit": _clamp_int(args.get("limit"), default=50, low=1, high=200),
        "offset": _clamp_int(args.get("offset"), default=0, low=0, high=10**9),
    })).data()


async def _supplier_scorecard(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-inventory-suppliers-scorecard")).data()


_SUPPLIER_FIELDS = ("name", "email", "phone", "whatsapp", "lead_time_days",
                    "payment_terms", "notes")


async def _create_supplier(ctx: CallContext, args: dict) -> Any:
    body = {k: args[k] for k in _SUPPLIER_FIELDS if args.get(k) not in (None, "")}
    _required(args, "name")
    return (await ctx.run("post-inventory-suppliers", body=body)).data()


# ── Alerts, reports ──────────────────────────────────────────────────────────

async def _list_alerts(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-alerts", query={
        "limit": _clamp_int(args.get("limit"), default=20, low=1, high=100),
    })).data()


async def _dashboard_summary(ctx: CallContext, args: dict) -> Any:
    sid = await _session_id(ctx, args)
    return (await ctx.run("get-inventory-dashboard-summary",
                          query={"session_id": sid})).data()


# ── Data ─────────────────────────────────────────────────────────────────────

async def _list_data_sources(ctx: CallContext, args: dict) -> Any:
    return (await ctx.run("get-data-sources", query={
        "limit": _clamp_int(args.get("limit"), default=50, low=1, high=200),
    })).data()


async def _upload_sales_csv(ctx: CallContext, args: dict) -> Any:
    csv_text = args.get("csv_text")
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ToolRefusal("mcp_bad_arguments",
                          "`csv_text` is required: the CSV file's content, header row first.")
    filename = _text(args, "filename") or "sales.csv"
    if not filename.lower().endswith(".csv"):
        filename += ".csv"
    body: dict[str, Any] = {"file": {"filename": filename, "content": csv_text}}
    if _text(args, "name"):
        body["name"] = _text(args, "name")
    if _text(args, "description"):
        body["description"] = _text(args, "description")
    return (await ctx.run("post-data-sources-file", body=body)).data()


# ── Training ─────────────────────────────────────────────────────────────────

async def _list_sessions(ctx: CallContext, args: dict) -> Any:
    status = args.get("status")
    if isinstance(status, str):
        status = [status]
    return (await ctx.run("get-sessions-summary", query={
        "q": _text(args, "query"),
        "status": status or None,
        "limit": _clamp_int(args.get("limit"), default=20, low=1, high=500),
        "skip": _clamp_int(args.get("offset"), default=0, low=0, high=10**9),
    })).data()


async def _training_status(ctx: CallContext, args: dict) -> Any:
    session_id = _required(args, "session_id")
    return (await ctx.run("get-sessions-session_id-train-status",
                          path_params={"session_id": session_id})).data()


async def _start_training(ctx: CallContext, args: dict) -> Any:
    body: dict[str, Any] = {}
    if args.get("horizon_days") is not None:
        body["user_horizon_days"] = _clamp_int(args["horizon_days"], default=30, low=1, high=365)
    if _text(args, "granularity"):
        body["user_granularity"] = _text(args, "granularity")
    return (await ctx.run("post-sessions-session_id-train",
                          path_params={"session_id": _required(args, "session_id")},
                          body=body or None)).data()


# ── Discovery: the generic four ─────────────────────────────────────────────

async def _search_operations(ctx: CallContext, args: dict) -> Any:
    from backend.mcp import operations as ops_mod

    tag = _text(args, "tag")
    kind = _text(args, "kind")
    if kind and kind not in ("read", "write", "destructive"):
        raise ToolRefusal("mcp_bad_arguments", "`kind` is one of read, write, destructive.")
    if tag and tag not in ops_mod.tags(ctx.app):
        raise ToolRefusal("mcp_bad_arguments",
                          f"Unknown tag {tag!r}. Tags: {', '.join(ops_mod.tags(ctx.app))}.")
    limit = _clamp_int(args.get("limit"), default=20, low=1, high=50)
    offset = _clamp_int(args.get("offset"), default=0, low=0, high=10**6)
    found = ops_mod.search(ctx.app, _text(args, "query") or "", tag=tag, kind=kind)
    hidden = 0
    if ctx.scope != "write":
        # A read credential is shown only what it can call. The count of what
        # was left out is reported, so "nothing matched" is never ambiguous.
        visible = [o for o in found if o.read_only and o.scope == "read"]
        hidden = len(found) - len(visible)
        found = visible
    page = found[offset:offset + limit]
    out: dict[str, Any] = {
        "total_matching": len(found),
        "returned": len(page),
        "offset": offset,
        "next_offset": offset + len(page) if offset + len(page) < len(found) else None,
        "operations": [o.summary_line() for o in page],
        "how_to_call": (
            "describe_operation(operation_id) for parameters, body shape and an example; then "
            "call_operation for kind=read, call_write_operation for kind=write or destructive "
            "(destructive ones also need confirm: true)."
        ),
    }
    if hidden:
        out["omitted_for_read_only_credential"] = hidden
        out["omitted_note"] = (
            f"{hidden} matching operation(s) change data or need a write-scope key and are not "
            f"shown: this connection uses a read-only credential."
        )
    return out


async def _describe_operation(ctx: CallContext, args: dict) -> Any:
    from backend.mcp import operations as ops_mod

    op_id = _required(args, "operation_id")
    op = ops_mod.get(ctx.app, op_id)
    if op is None:
        near = ops_mod.search(ctx.app, op_id.replace("-", " ").replace("_", " "))[:5]
        raise ToolRefusal(
            "mcp_unknown_operation",
            f"There is no operation {op_id!r}."
            + (f" Closest: {', '.join(o.id for o in near)}." if near else
               " Use search_operations to find one."),
        )
    out = op.describe()
    if not op.read_only and ctx.scope != "write":
        out["available_to_this_credential"] = False
        out["note"] = "This connection uses a read-only credential and cannot run this operation."
    return out


async def _call(ctx: CallContext, args: dict, *, writes: bool) -> Any:
    op = ctx.operation(_required(args, "operation_id"))
    if writes and op.read_only:
        raise ToolRefusal("mcp_wrong_call_tool",
                          f"{op.id} only reads; call it with call_operation.")
    if not writes and not op.read_only:
        raise ToolRefusal("mcp_wrong_call_tool",
                          f"{op.id} changes data ({op.kind}); it runs only through "
                          f"call_write_operation" + (", with confirm: true" if op.destructive
                                                      else "") + ".")
    headers: dict[str, Any] = {}
    if writes and _text(args, "idempotency_key"):
        names = {p["name"].lower(): p["name"] for p in op.header_params}
        if "idempotency-key" not in names:
            raise ToolRefusal("mcp_bad_arguments", f"{op.id} does not take an Idempotency-Key.")
        headers[names["idempotency-key"]] = _text(args, "idempotency_key")
    reply = await ctx.run(op.id, path_params=args.get("path_params") or {},
                          query=args.get("query") or {}, body=args.get("body"),
                          headers=headers)
    data = reply.data()          # raises on an error status
    return {"operation": op.id, "status": reply.status, "body": data}


async def _call_operation(ctx: CallContext, args: dict) -> Any:
    return await _call(ctx, args, writes=False)


async def _call_write_operation(ctx: CallContext, args: dict) -> Any:
    return await _call(ctx, args, writes=True)


_GENERIC_CALL_PROPS = {
    "operation_id": {"type": "string",
                     "description": "The operation id from search_operations, e.g. "
                                    "\"get-inventory-stock-sku\"."},
    "path_params": {"type": "object", "additionalProperties": True,
                    "description": "Values for the {placeholders} in the operation's path."},
    "query": {"type": "object", "additionalProperties": True,
              "description": "Query parameters, by name. Only the operation's declared ones."},
}


# ── The catalogue ────────────────────────────────────────────────────────────

TOOLS: tuple[Tool, ...] = (
    # planning
    Tool(
        name="get_planning_context",
        title="Planning context",
        group="planning",
        description=(
            "Start here. Returns which forecast session is active, at what granularity "
            "(daily/weekly/monthly) and over how many periods the numbers in the other tools "
            "were computed. `active_session_id` is what the other tools accept as `session_id`; "
            "read it each time rather than storing it, because it changes when a new run trains."
        ),
        input_schema=_schema({}),
        handler=_planning_context,
        operations=("get-planning",),
    ),
    Tool(
        name="get_morning_briefing",
        title="What to buy today",
        group="planning",
        description=(
            "The day's purchasing work: the risks worth acting on, the reason behind each "
            "recommendation, the suggested supplier and the estimated value. This is the tool "
            "for \"what should I buy today?\"; get_inventory_status is for \"what is the state "
            "of X?\"."
        ),
        input_schema=_schema({"session_id": _SESSION_ARG}),
        handler=_morning_briefing,
        operations=("get-inventory-morning-briefing",),
    ),
    Tool(
        name="get_purchase_plan",
        title="Purchase plan",
        group="planning",
        description=(
            "The purchase plan grouped by supplier, after the constraints are applied (MOQ, "
            "order multiples, joint replenishment, budget). Use it for \"what should I order "
            "from each supplier?\" — it returns what to buy per supplier with quantities and "
            "values, not the per-SKU traffic light."
        ),
        input_schema=_schema({
            "session_id": _SESSION_ARG,
            "window_days": {"type": "integer", "minimum": 1, "maximum": 90,
                            "description": "How far ahead a product counts as 'needs ordering "
                                           "soon' when grouping a supplier's order."},
        }),
        handler=_purchase_plan,
        operations=("get-inventory-purchase-plan",),
    ),
    # inventory
    Tool(
        name="get_inventory_status",
        title="Stock signal per SKU",
        group="inventory",
        description=(
            "The stock traffic light for every product: what state it is in and how much to "
            "order.\n\n"
            "Signals: PEDIR_YA (order now), PEDIR_PRONTO (order soon), OK, SOBRESTOCK (too "
            "much), SIN_DATOS (no stock on record — which means unknown, NOT safe).\n\n"
            "Per row, `recommended_qty` is how much to order, `coverage_days` how long the stock "
            "lasts at the forecast rate, and `lead_time_source` / `unit_cost_source` / "
            "`moq_source` say where each assumption came from: `user` (typed into StockAI), "
            "`file` (their own export), `supplier_rule`, `learned` (from their receptions) or "
            "`default` (StockAI had nothing and assumed). Treat a `default` as an assumption "
            "when you report it, not as the customer's own figure.\n\n"
            "Answers are capped and ordered by urgency; `summary` always counts the whole "
            "matching set, and `truncated` says when rows were left out. Filter with `signal` "
            "or `supplier` rather than raising `limit` when you can.\n\n"
            "If a filter matches nothing the answer carries `empty_reason`. That is the filter "
            "finding nothing, NOT a catalogue with nothing to order — never report stock as "
            "fine on the strength of it."
        ),
        input_schema=_schema({
            "session_id": _SESSION_ARG,
            "signal": {"type": "string",
                       "enum": ["PEDIR_YA", "PEDIR_PRONTO", "OK", "SOBRESTOCK", "SIN_DATOS"],
                       "description": "Return only SKUs carrying this signal."},
            "supplier": {"type": "string",
                         "description": "Return only SKUs whose supplier matches this name."},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ITEM_LIMIT,
                      "default": DEFAULT_ITEM_LIMIT,
                      "description": "How many SKUs to return, most urgent first."},
        }),
        handler=_inventory_status,
        operations=("get-inventory-status",),
        example_arguments={"signal": "PEDIR_YA", "limit": 20},
    ),
    Tool(
        name="search_products",
        title="Search products",
        group="inventory",
        description=(
            "Find products in the stock catalogue by SKU, category or supplier text, with stock "
            "on hand, minimum, lead time, cost and supplier per row. Paged: `total` says how "
            "many matched. Use it to find the exact SKU code before calling a per-SKU tool."
        ),
        input_schema=_schema({
            "query": {"type": "string", "description": "Text matched against SKU, category or "
                                                       "supplier."},
            "warehouse": {"type": "string", "description": "Only this warehouse's rows."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
        }),
        handler=_search_products,
        operations=("get-inventory-stock-page",),
        example_arguments={"query": "oil", "limit": 10},
    ),
    Tool(
        name="get_sku_detail",
        title="One product in full",
        group="inventory",
        description=(
            "Everything about one SKU in one call: its traffic-light signal, coverage and "
            "recommended order quantity from the active forecast (`signal_and_recommendation`), "
            "and its stock record — on hand, minimum, lead time, cost, MOQ and supplier "
            "(`stock_record`). Use the exact SKU code (search_products finds it)."
        ),
        input_schema=_schema({
            "sku": {"type": "string", "description": "The exact SKU code."},
            "session_id": _SESSION_ARG,
        }, required=("sku",)),
        handler=_sku_detail,
        operations=("get-inventory-status", "get-inventory-stock-sku"),
        example_arguments={"sku": "SKU-001"},
    ),
    # forecasts
    Tool(
        name="get_sku_forecast",
        title="Forecast for a SKU",
        group="forecasts",
        description=(
            "The demand forecast for one SKU: past actuals and forecast values per period, with "
            "the prediction interval and the model that produced it. Periods are in the "
            "session's granularity (get_planning_context says which)."
        ),
        input_schema=_schema({
            "sku": {"type": "string", "description": "The exact SKU code."},
            "session_id": _SESSION_ARG,
            "model": {"type": "string",
                      "description": "Only this model's forecast (default: the selected one)."},
        }, required=("sku",)),
        handler=_sku_forecast,
        operations=("get-planning", "get-sessions-session_id-forecast-series-sku"),
        example_arguments={"sku": "SKU-001"},
    ),
    Tool(
        name="get_forecast_accuracy",
        title="Forecast accuracy",
        group="forecasts",
        description=(
            "How accurate the forecast session is: error metrics overall and per SKU, compared "
            "against simple baselines, and which SKUs are least reliable. Use it before "
            "trusting a recommendation for a product with a large error."
        ),
        input_schema=_schema({"session_id": _SESSION_ARG}),
        handler=_forecast_accuracy,
        operations=("get-planning", "get-sessions-session_id-accuracy"),
    ),
    # purchase orders
    Tool(
        name="list_purchase_orders",
        title="Purchase orders",
        group="purchase-orders",
        description=(
            "The tenant's purchase orders, newest first, with number, supplier, status, value, "
            "sent and reception state. Paged (`limit`/`offset`); filter by `status` or search "
            "the order number with `query`. get_purchase_order returns one order's lines."
        ),
        input_schema=_schema({
            "status": {"type": "string",
                       "description": "Status filter, e.g. all, pending, received (default all)."},
            "query": {"type": "string", "description": "Matches the PO number."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
        }),
        handler=_list_purchase_orders,
        operations=("get-inventory-po-history-page",),
    ),
    Tool(
        name="get_purchase_order",
        title="Purchase order lines",
        group="purchase-orders",
        description=(
            "One purchase order's lines: SKU, ordered and received quantities, unit cost and "
            "supplier. `po_log_id` comes from list_purchase_orders."
        ),
        input_schema=_schema({"po_log_id": {"type": "string",
                                            "description": "The order's id."}},
                             required=("po_log_id",)),
        handler=_get_purchase_order,
        operations=("get-inventory-po-po_log_id-items",),
    ),
    Tool(
        name="list_overdue_purchase_orders",
        title="Overdue purchase orders",
        group="purchase-orders",
        description=(
            "Orders whose expected arrival date has passed without a full reception, with how "
            "many days late each is. The list to chase suppliers with."
        ),
        input_schema=_schema({}),
        handler=_overdue_purchase_orders,
        operations=("get-inventory-po-overdue",),
    ),
    Tool(
        name="create_purchase_order",
        title="Create a purchase order",
        group="purchase-orders",
        description=(
            "Records a purchase order written by hand: one supplier, the lines typed in, no "
            "forecast behind it. DESTRUCTIVE: a recorded order cannot be voided through the "
            "API and its units start counting as stock on the way. Without `confirm: true` it "
            "only describes what it would record. It does NOT send anything to the supplier "
            "(send_purchase_order does). Get `supplier_id` from list_suppliers."
        ),
        input_schema=_schema({
            "supplier_id": {"type": "string", "description": "The supplier's id."},
            "lines": {"type": "array", "minItems": 1, "items": {
                "type": "object",
                "properties": {
                    "sku": {"type": "string"},
                    "qty": {"type": "number", "exclusiveMinimum": 0},
                    "unit_cost": {"type": "number", "minimum": 0},
                },
                "required": ["sku", "qty"],
            }},
            "destination_warehouse": {"type": "string",
                                      "description": "Warehouse it goes to (default: the "
                                                     "default warehouse)."},
            "idempotency_key": _IDEMPOTENCY_ARG,
            "confirm": _CONFIRM_ARG,
        }, required=("supplier_id", "lines")),
        handler=_create_purchase_order,
        operations=("post-inventory-po",),
        writes=True, destructive=True,
        example_arguments={"supplier_id": "<supplier_id>",
                           "lines": [{"sku": "SKU-001", "qty": 24, "unit_cost": 3.5}]},
    ),
    Tool(
        name="record_recommended_purchase_order",
        title="Record the recommended order",
        group="purchase-orders",
        description=(
            "Records the order StockAI recommended for the forecast session as placed. With no "
            "`items`, every SKU StockAI says to order is recorded at its recommended quantity; "
            "with `items`, exactly those lines (`final_qty` is what was ordered). DESTRUCTIVE: "
            "a recorded order cannot be voided through the API. Without `confirm: true` it only "
            "describes what it would record. It does NOT send anything to the supplier."
        ),
        input_schema=_schema({
            "session_id": _SESSION_ARG,
            "items": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "sku": {"type": "string"},
                    "final_qty": {"type": "number", "minimum": 0},
                    "recommended_qty": {"type": "number", "minimum": 0},
                    "unit_cost": {"type": "number", "minimum": 0},
                    "supplier": {"type": "string"},
                },
                "required": ["sku"],
            }, "description": "Only these lines. Omit to record every recommended SKU."},
            "destination_warehouse": {"type": "string"},
            "idempotency_key": _IDEMPOTENCY_ARG,
            "confirm": _CONFIRM_ARG,
        }),
        handler=_record_recommended_order,
        operations=("get-planning", "post-inventory-log-po"),
        writes=True, destructive=True,
        example_arguments={"items": [{"sku": "SKU-001", "final_qty": 100}]},
    ),
    Tool(
        name="send_purchase_order",
        title="Send a purchase order to its suppliers",
        group="purchase-orders",
        description=(
            "Emails and WhatsApps the order's PDF to each of its suppliers and marks it sent. "
            "DESTRUCTIVE: a message that left cannot be recalled. Without `confirm: true` it "
            "only describes what it would send. Lines whose supplier has no contact details are "
            "reported as not sent."
        ),
        input_schema=_schema({
            "po_log_id": {"type": "string", "description": "The order's id."},
            "request_confirmation": {"type": "boolean", "default": False,
                                     "description": "Ask the supplier to confirm the date."},
            "confirm": _CONFIRM_ARG,
        }, required=("po_log_id",)),
        handler=_send_purchase_order,
        operations=("post-inventory-po-po_log_id-send",),
        writes=True, destructive=True,
    ),
    Tool(
        name="receive_purchase_order",
        title="Receive a purchase order",
        group="purchase-orders",
        description=(
            "Records that an order arrived — fully (no `lines`) or partially (the received "
            "quantity per SKU). Stock on hand rises by the received units and the supplier's "
            "real lead time is learned. Reversible: the REST operation "
            "post-inventory-po-po_log_id-unreceive undoes it."
        ),
        input_schema=_schema({
            "po_log_id": {"type": "string", "description": "The order's id."},
            "lines": {"type": "array", "items": {
                "type": "object",
                "properties": {"sku": {"type": "string"},
                               "received_qty": {"type": "number", "minimum": 0}},
                "required": ["sku", "received_qty"],
            }, "description": "Received quantity per SKU. Omit for a full reception."},
            "received_at": {"type": "string", "description": "ISO date it arrived (default: "
                                                             "today)."},
        }, required=("po_log_id",)),
        handler=_receive_purchase_order,
        operations=("post-inventory-po-po_log_id-receive",),
        writes=True,
    ),
    # suppliers
    Tool(
        name="list_suppliers",
        title="Suppliers",
        group="suppliers",
        description=(
            "The tenant's suppliers with id, contact details, lead time and payment terms. "
            "Paged; `query` matches name, phone or email. The `id` is what create_purchase_order "
            "takes as `supplier_id`."
        ),
        input_schema=_schema({
            "query": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
        }),
        handler=_list_suppliers,
        operations=("get-inventory-suppliers-page",),
    ),
    Tool(
        name="get_supplier_scorecard",
        title="Supplier scorecard",
        group="suppliers",
        description=(
            "How each supplier actually performs: promised vs learned lead time, on-time and "
            "fill rate from the receptions recorded. Use it to answer \"which supplier is "
            "reliable?\"."
        ),
        input_schema=_schema({}),
        handler=_supplier_scorecard,
        operations=("get-inventory-suppliers-scorecard",),
    ),
    Tool(
        name="create_supplier",
        title="Create a supplier",
        group="suppliers",
        description=(
            "Adds a supplier with contact details, lead time and payment terms. Returns the new "
            "supplier with its id. Not destructive: a supplier can be edited or deactivated "
            "later."
        ),
        input_schema=_schema({
            "name": {"type": "string"},
            "email": {"type": "string"},
            "phone": {"type": "string"},
            "whatsapp": {"type": "string"},
            "lead_time_days": {"type": "integer", "minimum": 1, "maximum": 365},
            "payment_terms": {"type": "string"},
            "notes": {"type": "string"},
        }, required=("name",)),
        handler=_create_supplier,
        operations=("post-inventory-suppliers",),
        writes=True,
        example_arguments={"name": "Distribuidora Andina", "lead_time_days": 7},
    ),
    # alerts
    Tool(
        name="list_alerts",
        title="Alerts",
        group="alerts",
        description=(
            "The tenant's recent alerts (stockouts coming, overdue orders, failed runs, "
            "data problems), newest first."
        ),
        input_schema=_schema({
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
        }),
        handler=_list_alerts,
        operations=("get-alerts",),
    ),
    # reports
    Tool(
        name="get_dashboard_summary",
        title="Dashboard summary",
        group="reports",
        description=(
            "The headline numbers of the inventory dashboard for a forecast session: how many "
            "SKUs are in each signal, the value to order, stock value and coverage. One call "
            "for \"how are we doing?\"."
        ),
        input_schema=_schema({"session_id": _SESSION_ARG}),
        handler=_dashboard_summary,
        operations=("get-planning", "get-inventory-dashboard-summary"),
    ),
    # data
    Tool(
        name="list_data_sources",
        title="Sales data sources",
        group="data",
        description=(
            "The sales-history sources this tenant's forecasts are trained on, with the id, the "
            "file name and when each was last updated. Use it to answer whether the numbers are "
            "based on fresh data."
        ),
        input_schema=_schema({
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50,
                      "description": "How many sources to return."},
        }),
        handler=_list_data_sources,
        operations=("get-data-sources",),
    ),
    Tool(
        name="upload_sales_csv",
        title="Upload sales history (CSV)",
        group="data",
        description=(
            "Creates a NEW data source from sales history given as CSV text (header row first; "
            "columns such as date, sku, quantity). StockAI detects the columns. It replaces "
            "nothing: existing sources and forecasts are untouched. Train on it by creating a "
            "session that uses it."
        ),
        input_schema=_schema({
            "csv_text": {"type": "string", "description": "The CSV file's full content."},
            "filename": {"type": "string", "description": "File name to store (default "
                                                          "sales.csv)."},
            "name": {"type": "string", "description": "Name for the data source."},
            "description": {"type": "string"},
        }, required=("csv_text",)),
        handler=_upload_sales_csv,
        operations=("post-data-sources-file",),
        writes=True,
        example_arguments={"csv_text": "date,sku,quantity\n2026-10-01,SKU-001,12\n",
                           "name": "October sales"},
    ),
    # training
    Tool(
        name="list_sessions",
        title="Forecast sessions",
        group="training",
        description=(
            "The tenant's forecast sessions (training runs) with id, name, status, dataset and "
            "dates, newest first. `status` filters, e.g. COMPLETED, RUNNING, FAILED."
        ),
        input_schema=_schema({
            "query": {"type": "string", "description": "Search name, description or dataset."},
            "status": {"type": "array", "items": {"type": "string"}},
            "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 20},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
        }),
        handler=_list_sessions,
        operations=("get-sessions-summary",),
    ),
    Tool(
        name="get_training_status",
        title="Forecast run status",
        group="training",
        description=(
            "Whether a forecast session has finished training. `status` goes QUEUED -> RUNNING "
            "-> COMPLETED or FAILED. Useful to say whether the numbers being read are the latest "
            "run or the previous one."
        ),
        input_schema=_schema({
            "session_id": {"type": "string", "description": "The session to report on. "
                                                            "Required."},
        }, required=("session_id",)),
        handler=_training_status,
        operations=("get-sessions-session_id-train-status",),
    ),
    Tool(
        name="start_training",
        title="Train or retrain a forecast",
        group="training",
        description=(
            "Queues a training run for a configured session, or a retrain of a completed one "
            "(same configuration, current data). Returns at once; poll get_training_status. "
            "Training takes minutes and counts against the plan's job limits."
        ),
        input_schema=_schema({
            "session_id": {"type": "string"},
            "horizon_days": {"type": "integer", "minimum": 1, "maximum": 365,
                             "description": "How many days ahead to forecast."},
            "granularity": {"type": "string", "enum": ["auto", "daily", "weekly", "monthly"]},
        }, required=("session_id",)),
        handler=_start_training,
        operations=("post-sessions-session_id-train",),
        writes=True,
    ),
    # discovery
    Tool(
        name="search_operations",
        title="Search all API operations",
        group="discovery",
        description=(
            "Finds any of StockAI's ~300 public API operations by text, beyond the curated "
            "tools: warehouses, transfers, stock counts, demand events, scenarios, webhooks, "
            "reports, data-source SQL, inventory sync and more. Returns operation ids with a "
            "one-line summary and their kind (read / write / destructive), paginated. Then "
            "describe_operation, then call_operation or call_write_operation."
        ),
        input_schema=_schema({
            "query": {"type": "string",
                      "description": "Words to match, e.g. \"transfer warehouse\"."},
            "tag": {"type": "string", "description": "Only this API area (e.g. inventory, "
                                                     "sessions, webhooks)."},
            "kind": {"type": "string", "enum": ["read", "write", "destructive"]},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
            "offset": {"type": "integer", "minimum": 0, "default": 0},
        }),
        handler=_search_operations,
        generic=True,
        example_arguments={"query": "transfer", "kind": "read"},
    ),
    Tool(
        name="describe_operation",
        title="Describe an API operation",
        group="discovery",
        description=(
            "Everything needed to call one operation: method and path, each parameter with its "
            "type, the request body's shape, the scope it needs, whether it is destructive "
            "(and why), and ready-to-use example arguments for call_operation / "
            "call_write_operation."
        ),
        input_schema=_schema({"operation_id": {"type": "string"}}, required=("operation_id",)),
        handler=_describe_operation,
        generic=True,
        example_arguments={"operation_id": "get-inventory-transfers"},
    ),
    Tool(
        name="call_operation",
        title="Run a read operation",
        group="discovery",
        description=(
            "Runs any READ operation of the public API by id (kind=read in search_operations), "
            "exactly as the REST API would with this connection's credential. Large answers "
            "are cut with a note saying how to page; file downloads are described, not "
            "returned. Operations that change data are refused here — they run through "
            "call_write_operation."
        ),
        input_schema=_schema(dict(_GENERIC_CALL_PROPS, body={
            "description": "JSON body, for the few read operations that take one (previews, "
                           "simulations)."}), required=("operation_id",)),
        handler=_call_operation,
        generic=True,
        example_arguments={"operation_id": "get-inventory-stock-sku",
                           "path_params": {"sku": "SKU-001"}},
    ),
    Tool(
        name="call_write_operation",
        title="Run a write operation",
        group="discovery",
        description=(
            "Runs any operation that CHANGES data (kind=write or destructive in "
            "search_operations), exactly as the REST API would with this connection's "
            "credential; needs a write-scope credential. A destructive operation (every "
            "delete, recording or sending a purchase order, overwriting stock, and the others "
            "describe_operation marks) does not run without `confirm: true`: without it the "
            "answer states exactly what would happen and nothing changes. Form uploads take "
            "the file in `body` as its text, or as {filename, content | content_base64}."
        ),
        input_schema=_schema(dict(
            _GENERIC_CALL_PROPS,
            body={"description": "The JSON body (object or list), or for a form upload an "
                                 "object of form fields."},
            idempotency_key={"type": "string",
                             "description": "Sent as Idempotency-Key, for operations that "
                                            "accept one: a retry with the same value does not "
                                            "act twice."},
            confirm=_CONFIRM_ARG,
        ), required=("operation_id",)),
        handler=_call_write_operation,
        generic=True,
        writes=True, destructive=True,
        example_arguments={"operation_id": "post-inventory-warehouses",
                           "body": {"name": "North warehouse"}},
    ),
)

BY_NAME: dict[str, Tool] = {t.name: t for t in TOOLS}


def visible_tools(scope: str) -> tuple[Tool, ...]:
    """The tools a credential of this scope is shown: a read credential sees no writes."""
    if scope == "write":
        return TOOLS
    return tuple(t for t in TOOLS if t.read_only)


def descriptors(scope: str = "write") -> list[dict[str, Any]]:
    """What `tools/list` publishes for a credential of this scope."""
    return [t.descriptor() for t in visible_tools(scope)]
