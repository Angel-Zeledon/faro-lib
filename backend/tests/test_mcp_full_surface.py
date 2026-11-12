"""The MCP server reaches the whole public API — and the locks around its writes hold.

Owner's decision, 2026-11-11: StockAI over MCP offers everything the REST API
offers, "with locks". These are the walls that replaced the old
`test_every_tool_actually_only_calls_GET_endpoints`:

(a) every curated tool reaches only operations on the public surface, and its
    read/write/destructive flags match what those operations are;
(b) a read-scope credential executes no write — the write tools are not listed
    to it, and a write it attempts anyway changes nothing in the database;
(c) a destructive operation without `confirm: true` sends nothing and changes
    nothing, and with it succeeds for a write credential;
(d) every DELETE on the surface is destructive, and the destructive list has no
    stale entries;
(e) a write credential's write creates the row; a read credential's is denied;
(f) a tool can never reach the MCP endpoint itself;
(g) a response too large for a model's context is cut WITH a note;
(h) `Frontend/src/data/mcp-tools.json` is current.

Every write assertion reads the database directly. A tool result that says
`isError: false` is a claim; the row is the fact.
"""
import ast
import inspect
import json
import re
import textwrap
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.mcp import catalog, dispatch, operations

MCP = "/api/v1/mcp"


def rpc(method: str, params: dict | None = None, request_id=1) -> dict:
    body = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        body["params"] = params
    return body


def call(client, headers, tool: str, arguments: dict | None = None) -> dict:
    r = client.post(MCP, json=rpc("tools/call", {"name": tool, "arguments": arguments or {}}),
                    headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert "result" in body, body
    return body["result"]


def _key(client, auth_headers, tenant_id: str, role: str) -> dict:
    execute("UPDATE tenants SET tier = 'pro' WHERE id = %s", (tenant_id,))
    r = client.post("/api/v1/api-keys", json={"name": f"mcp-{role}-{uuid4().hex[:6]}",
                                              "role": role}, headers=auth_headers)
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['data']['key']}"}


@pytest.fixture
def write_key(client, auth_headers, test_tenant):
    return _key(client, auth_headers, test_tenant["id"], "analyst")


@pytest.fixture
def read_key(client, auth_headers, test_tenant):
    return _key(client, auth_headers, test_tenant["id"], "viewer")


@pytest.fixture
def mcp_app():
    from backend.main import app
    return app


@pytest.fixture
def sent(monkeypatch):
    """Every operation that actually left the MCP layer as an HTTP request."""
    calls: list[str] = []
    original = dispatch.CallContext._send

    async def spy(self, op, request):
        calls.append(op.id)
        return await original(self, op, request)

    monkeypatch.setattr(dispatch.CallContext, "_send", spy)
    return calls


def _public(app) -> set:
    """(method, path) of the REST surface, with `{x:path}` written as `{x}` the
    way the reference (and so the catalogue) spells it."""
    from backend.api.public_surface import public_endpoints
    return {(m, re.sub(r":path\}", "}", p)) for m, p in public_endpoints(app)}


def _supplier_count(tenant_id: str, name: str) -> int:
    return query_one("SELECT COUNT(*) AS n FROM suppliers WHERE tenant_id = %s AND name = %s",
                     (tenant_id, name))["n"]


def _api_writes(tenant_id: str) -> int:
    return query_one("SELECT COUNT(*) AS n FROM activity_logs "
                     "WHERE tenant_id = %s AND action = 'api_write'", (tenant_id,))["n"]


# ── (a) curated tools resolve to the public surface ─────────────────────────

class TestCuratedToolsStayOnThePublicSurface:
    def test_every_declared_operation_is_a_public_route(self, mcp_app):
        public = _public(mcp_app)
        checked = 0
        for tool in catalog.TOOLS:
            if tool.generic:
                assert not tool.operations, tool.name
                continue
            assert tool.operations, f"{tool.name} declares no operation"
            for op_id in tool.operations:
                op = operations.get(mcp_app, op_id)
                assert op is not None, f"{tool.name} declares {op_id}, which is not in the catalogue"
                assert (op.method, op.path) in public, (
                    f"{tool.name} reaches {op.method} {op.path}, which an API key cannot call")
                checked += 1
        assert checked >= 25, f"only {checked} operations checked — the walk went blind"

    def test_flags_match_what_the_operations_are(self, mcp_app):
        """`readOnlyHint`/`destructiveHint` come from these flags, so a tool that
        understated its operations would skip the client's confirmation."""
        for tool in catalog.TOOLS:
            if tool.generic:
                continue
            ops = [operations.get(mcp_app, i) for i in tool.operations]
            assert tool.writes == any(not o.read_only for o in ops), tool.name
            assert tool.destructive == any(o.destructive for o in ops), tool.name

    def test_handlers_name_only_declared_operations(self):
        """Static half of the wall: every `ctx.run("<id>")` in a handler (and in
        the `_session_id` helper it may call) is declared by its tool."""
        helper_ops = {"_session_id": {"get-planning"}}
        for tool in catalog.TOOLS:
            if tool.generic:
                continue
            tree = ast.parse(textwrap.dedent(inspect.getsource(tool.handler)))
            used: set[str] = set()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                if isinstance(f, ast.Attribute) and f.attr == "run" and node.args \
                        and isinstance(node.args[0], ast.Constant):
                    used.add(node.args[0].value)
                if isinstance(f, ast.Name) and f.id in helper_ops:
                    used |= helper_ops[f.id]
            assert used, f"{tool.name}: no ctx.run found — the check went blind"
            assert used <= set(tool.operations), (
                f"{tool.name} runs {sorted(used - set(tool.operations))} without declaring them")

    def test_an_undeclared_operation_is_refused_at_runtime(self, client, write_key, sent):
        """Dynamic half: a handler that strays is stopped before anything is sent."""
        async def strays(ctx, args):
            return (await ctx.run("get-inventory-suppliers-page")).data()
        tool = catalog.BY_NAME["list_alerts"]
        # Tool is a frozen dataclass; swapped and restored by hand.
        object.__setattr__(tool, "handler", strays)
        try:
            result = call(client, write_key, "list_alerts")
        finally:
            object.__setattr__(tool, "handler", catalog._list_alerts)
        assert result["isError"] is True
        assert result["structuredContent"]["error_code"] == "mcp_undeclared_operation"
        assert sent == []


# ── (b) a read credential executes no write ─────────────────────────────────

class TestAReadCredentialCannotWrite:
    def test_write_tools_are_not_listed_to_a_read_key(self, client, read_key, write_key):
        read_names = {t["name"] for t in client.post(
            MCP, json=rpc("tools/list"), headers=read_key).json()["result"]["tools"]}
        write_tools = {t.name for t in catalog.TOOLS if t.writes}
        assert write_tools, "no write tools to hide — the check went blind"
        assert not (read_names & write_tools), f"shown to a read key: {read_names & write_tools}"
        for t in client.post(MCP, json=rpc("tools/list"),
                             headers=read_key).json()["result"]["tools"]:
            assert t["annotations"]["readOnlyHint"] is True, t["name"]
        # The pair: a write key is shown them.
        full = {t["name"] for t in client.post(
            MCP, json=rpc("tools/list"), headers=write_key).json()["result"]["tools"]}
        assert write_tools <= full

    def test_a_write_tool_called_anyway_changes_nothing(self, client, read_key, test_tenant,
                                                        sent):
        name = f"Read-key supplier {uuid4().hex[:6]}"
        result = call(client, read_key, "create_supplier", {"name": name})
        assert result["isError"] is True
        assert result["structuredContent"]["error_code"] == "mcp_write_scope_required"
        assert _supplier_count(test_tenant["id"], name) == 0
        assert sent == []

    def test_call_write_operation_with_a_read_key_changes_nothing(
        self, client, read_key, test_tenant, sent
    ):
        name = f"Generic read-key supplier {uuid4().hex[:6]}"
        result = call(client, read_key, "call_write_operation", {
            "operation_id": "post-inventory-suppliers", "body": {"name": name}})
        assert result["isError"] is True
        assert _supplier_count(test_tenant["id"], name) == 0
        assert sent == []

    def test_call_operation_refuses_a_write_operation(self, client, read_key, write_key,
                                                      test_tenant, sent):
        """The read tool is not a back door, for either credential."""
        name = f"Via read tool {uuid4().hex[:6]}"
        for headers in (read_key, write_key):
            result = call(client, headers, "call_operation", {
                "operation_id": "post-inventory-suppliers", "body": {"name": name}})
            assert result["isError"] is True
            assert result["structuredContent"]["error_code"] == "mcp_wrong_call_tool"
        assert _supplier_count(test_tenant["id"], name) == 0
        assert sent == []

    def test_the_rest_guard_is_the_second_wall(self, client, read_key, test_tenant,
                                               monkeypatch):
        """Even with this layer's scope check gone, the inner REST call carries
        the read key and its guard refuses: 403, nothing written."""
        monkeypatch.setattr(dispatch.CallContext, "scope", property(lambda self: "write"))
        name = f"Bypass attempt {uuid4().hex[:6]}"
        result = call(client, read_key, "create_supplier", {"name": name})
        assert result["isError"] is True
        assert result["structuredContent"]["status"] == 403
        assert result["structuredContent"]["error_code"] == "api_key_scope_insufficient"
        assert _supplier_count(test_tenant["id"], name) == 0

    def test_a_viewer_session_is_read_scope_too(self, client, viewer_headers, test_tenant):
        execute("UPDATE tenants SET tier = 'pro' WHERE id = %s", (test_tenant["id"],))
        name = f"Viewer supplier {uuid4().hex[:6]}"
        result = call(client, viewer_headers, "create_supplier", {"name": name})
        assert result["isError"] is True
        assert _supplier_count(test_tenant["id"], name) == 0

    def test_search_operations_shows_a_read_key_only_reads(self, client, read_key):
        result = call(client, read_key, "search_operations", {"query": "supplier", "limit": 50})
        data = result["structuredContent"]
        assert data["operations"], "nothing found — the check went blind"
        assert all(o["kind"] == "read" and o["scope"] == "read" for o in data["operations"])
        assert data["omitted_for_read_only_credential"] > 0


# ── (c) destructive needs confirm ────────────────────────────────────────────

def _destructive_ops():
    from backend.main import app
    return [o.id for o in operations.catalogue(app) if o.destructive]


def _example_arguments(op) -> dict:
    args = op.describe()["example_arguments"]
    args.pop("confirm", None)
    return args


class TestDestructiveNeedsConfirm:
    @pytest.mark.parametrize("op_id", _destructive_ops())
    def test_without_confirm_nothing_is_sent(self, client, write_key, test_tenant, mcp_app,
                                             sent, op_id):
        op = operations.get(mcp_app, op_id)
        before = _api_writes(test_tenant["id"])
        result = call(client, write_key, "call_write_operation", _example_arguments(op))
        assert result["isError"] is True, result
        data = result["structuredContent"]
        assert data["error_code"] == "mcp_confirmation_required", data
        assert data["executed"] is False
        assert data["would_run"]["method"] == op.method
        assert "NOT EXECUTED" in result["content"][0]["text"]
        assert sent == [], f"{op_id} was sent without confirm"
        assert _api_writes(test_tenant["id"]) == before

    def test_delete_stock_without_then_with_confirm(self, client, write_key, auth_headers,
                                                    test_tenant):
        sku = f"MCP-DEL-{uuid4().hex[:6]}"
        r = client.put(f"/api/v1/inventory/stock/{sku}", json={"current_stock": 5},
                       headers=auth_headers)
        assert r.status_code == 200, r.text

        def rows():
            return query_one("SELECT COUNT(*) AS n FROM inventory_stock "
                             "WHERE tenant_id = %s AND sku = %s", (test_tenant["id"], sku))["n"]
        assert rows() >= 1
        args = {"operation_id": "delete-inventory-stock-sku", "path_params": {"sku": sku}}
        refused = call(client, write_key, "call_write_operation", args)
        assert refused["isError"] is True
        assert rows() >= 1, "deleted without confirm"

        done = call(client, write_key, "call_write_operation", {**args, "confirm": True})
        assert done["isError"] is False, done
        assert rows() == 0

    def test_create_purchase_order_without_then_with_confirm(self, client, write_key,
                                                             auth_headers, test_tenant):
        r = client.post("/api/v1/inventory/suppliers",
                        json={"name": f"PO supplier {uuid4().hex[:6]}"}, headers=auth_headers)
        assert r.status_code in (200, 201), r.text
        supplier_id = r.json()["data"]["id"]
        sku = f"MCP-PO-{uuid4().hex[:6]}"
        client.put(f"/api/v1/inventory/stock/{sku}", json={"current_stock": 1},
                   headers=auth_headers)

        def orders():
            return query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s",
                             (test_tenant["id"],))["n"]
        before = orders()
        args = {"supplier_id": supplier_id, "lines": [{"sku": sku, "qty": 12, "unit_cost": 2}]}
        preview = call(client, write_key, "create_purchase_order", args)
        assert preview["isError"] is True
        assert preview["structuredContent"]["error_code"] == "mcp_confirmation_required"
        assert preview["structuredContent"]["would_run"]["body"]["lines"][0]["sku"] == sku
        assert orders() == before, "an order was recorded without confirm"

        done = call(client, write_key, "create_purchase_order", {**args, "confirm": True})
        assert done["isError"] is False, done
        assert orders() == before + 1

    def test_confirm_must_be_literally_true(self, client, write_key, test_tenant, sent):
        """"yes", 1 and "true" are a model guessing, not a person agreeing."""
        for value in ("true", "yes", 1):
            result = call(client, write_key, "call_write_operation", {
                "operation_id": "delete-inventory-stock-sku",
                "path_params": {"sku": "ANY"}, "confirm": value})
            assert result["structuredContent"]["error_code"] == "mcp_confirmation_required"
        assert sent == []


# ── (d) classification ───────────────────────────────────────────────────────

class TestClassification:
    def test_every_delete_is_destructive(self, mcp_app):
        deletes = [o for o in operations.catalogue(mcp_app) if o.method == "DELETE"]
        assert len(deletes) >= 10, "too few DELETEs found — the walk went blind"
        unclassified = [o.id for o in deletes if not o.destructive]
        assert not unclassified, f"DELETE operations not marked destructive: {unclassified}"

    def test_the_named_destructive_writes_exist(self, mcp_app):
        on_surface = {(o.method, o.path) for o in operations.catalogue(mcp_app)}
        stale = [k for k in operations.DESTRUCTIVE_WRITES if k not in on_surface]
        assert not stale, f"DESTRUCTIVE_WRITES names operations that do not exist: {stale}"

    def test_the_owners_named_cases_are_destructive(self, mcp_app):
        for op_id in ("post-inventory-log-po", "post-inventory-po",
                      "post-inventory-po-po_log_id-send"):
            assert operations.get(mcp_app, op_id).destructive, op_id

    def test_the_catalogue_is_the_whole_public_surface(self, mcp_app):
        public = {(m, p) for m, p in _public(mcp_app) if p != "/mcp"}
        reachable = {(o.method, o.path) for o in operations.catalogue(mcp_app)}
        assert public == reachable, {"missing": sorted(public - reachable),
                                     "extra": sorted(reachable - public)}


# ── (e) the permission pair on a real write ─────────────────────────────────

class TestAWriteKeyWrites:
    def test_create_supplier_writes_the_row(self, client, write_key, test_tenant):
        name = f"MCP supplier {uuid4().hex[:6]}"
        result = call(client, write_key, "create_supplier",
                      {"name": name, "lead_time_days": 9})
        assert result["isError"] is False, result
        row = query_one("SELECT lead_time_days FROM suppliers WHERE tenant_id = %s AND name = %s",
                        (test_tenant["id"], name))
        assert row is not None and row["lead_time_days"] == 9

    def test_the_write_is_audited_as_the_key(self, client, write_key, test_tenant):
        """The inner request is a key's write, so the machine audit trail has it."""
        before = _api_writes(test_tenant["id"])
        name = f"Audited supplier {uuid4().hex[:6]}"
        result = call(client, write_key, "call_write_operation", {
            "operation_id": "post-inventory-suppliers", "body": {"name": name}})
        assert result["isError"] is False, result
        assert _supplier_count(test_tenant["id"], name) == 1
        assert _api_writes(test_tenant["id"]) == before + 1

    def test_a_rest_error_comes_back_readable(self, client, write_key):
        result = call(client, write_key, "call_operation", {
            "operation_id": "get-inventory-stock-sku",
            "path_params": {"sku": "does-not-exist-anywhere"}})
        assert result["isError"] is True
        assert result["structuredContent"]["status"] == 404
        assert "404" in result["content"][0]["text"]

    def test_upload_sales_csv_creates_a_data_source(self, client, write_key, test_tenant):
        name = f"MCP upload {uuid4().hex[:6]}"
        csv = "date,sku,quantity\n" + "".join(
            f"2026-10-{d:02d},SKU-{s},{d + s}\n" for d in range(1, 29) for s in range(3))
        result = call(client, write_key, "upload_sales_csv", {"csv_text": csv, "name": name})
        assert result["isError"] is False, result
        row = query_one("SELECT original_filename, row_count FROM datasets "
                        "WHERE tenant_id = %s AND name = %s", (test_tenant["id"], name))
        assert row is not None, "the tool said it uploaded, and no dataset row exists"
        assert row["original_filename"] == "sales.csv"
        assert row["row_count"] == 28 * 3


# ── (f) no recursion ─────────────────────────────────────────────────────────

class TestNoRecursion:
    def test_the_mcp_endpoint_is_not_an_operation(self, mcp_app):
        assert operations.get(mcp_app, "post-mcp") is None
        assert not any(operations.is_mcp_path(o.path) for o in operations.catalogue(mcp_app))

    def test_calling_it_by_id_is_refused(self, client, write_key, sent):
        for tool in ("call_operation", "call_write_operation"):
            result = call(client, write_key, tool, {"operation_id": "post-mcp",
                                                    "body": {"jsonrpc": "2.0"}})
            assert result["isError"] is True
            assert result["structuredContent"]["error_code"] == "mcp_unknown_operation"
        assert sent == []

    def test_a_path_parameter_cannot_steer_the_request_elsewhere(self, client, write_key, sent):
        for sku in ("../../mcp", "x/../../../mcp", "../../api-keys"):
            result = call(client, write_key, "call_operation", {
                "operation_id": "get-inventory-stock-sku", "path_params": {"sku": sku}})
            assert result["isError"] is True, sku
            assert result["structuredContent"]["error_code"] in (
                "mcp_recursion_refused", "mcp_bad_arguments"), result
        assert sent == []


# ── (g) truncation is said out loud ─────────────────────────────────────────

class TestTruncation:
    def test_a_big_list_is_cut_with_a_note_naming_how_to_page(self, client, write_key,
                                                             test_tenant, monkeypatch):
        from backend.inventory import service as inv_svc
        for i in range(40):
            inv_svc.upsert_stock(test_tenant["id"], f"TRUNC-{i:03d}", {"current_stock": i})
        monkeypatch.setattr(dispatch, "MAX_RESPONSE_CHARS", 3000)
        result = call(client, write_key, "call_operation", {
            "operation_id": "get-inventory-stock-page", "query": {"limit": 40}})
        assert result["isError"] is False, result
        data = result["structuredContent"]
        assert data["response_truncated"] is True
        note = data["response_truncation_note"]
        assert "of 40 items" in note and "limit" in note and "offset" in note, note
        assert len(result["content"][0]["text"]) <= 3000 + 1000

    def test_an_answer_that_fits_is_not_marked(self, client, write_key):
        result = call(client, write_key, "search_operations", {"query": "warehouse", "limit": 3})
        assert "response_truncated" not in result["structuredContent"]

    def test_text_without_a_list_is_cut_with_a_note(self):
        payload, note = dispatch.fit({"blob": "x" * 5000}, None, limit=1000)
        assert note and "1000 of" in note
        assert len(payload["truncated_json_text"]) == 1000

    def test_a_file_download_is_described_not_returned(self, client, write_key):
        result = call(client, write_key, "call_operation",
                      {"operation_id": "get-inventory-template.csv"})
        assert result["isError"] is False, result
        body = result["structuredContent"]["body"]
        assert body["content_type"].startswith("text/csv")
        assert body["size_bytes"] > 0
        assert "/api/v1/inventory/template.csv" in body["note"]


# ── (h) the exported tool list is current ───────────────────────────────────

class TestTheExport:
    def test_committed_mcp_tools_json_is_current(self):
        from backend.scripts import export_mcp_tools as exporter
        committed = exporter.SNAPSHOT.read_text(encoding="utf-8")
        assert committed == exporter.render(), (
            "Frontend/src/data/mcp-tools.json is stale. Run\n"
            "    python -m backend.scripts.export_mcp_tools")

    def test_check_mode_fails_on_a_stale_file(self, tmp_path, monkeypatch):
        from backend.scripts import export_mcp_tools as exporter
        stale = tmp_path / "mcp-tools.json"
        stale.write_text("{}\n", encoding="utf-8")
        monkeypatch.setattr(exporter, "SNAPSHOT", stale)
        assert exporter.main(["--check"]) == 1

    def test_the_export_counts_agree_with_the_tools(self):
        from backend.scripts import export_mcp_tools as exporter
        data = json.loads(exporter.SNAPSHOT.read_text(encoding="utf-8"))
        tools = data["tools"]
        assert data["counts"]["tools"] == len(tools) == len(catalog.TOOLS)
        assert data["counts"]["write"] == sum(1 for t in tools if t["scope"] == "write")
        assert data["counts"]["destructive"] == sum(1 for t in tools if t["destructive"])
        assert {t["group"] for t in tools} <= set(catalog.GROUPS)
