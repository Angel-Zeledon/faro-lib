"""Data contract v2 loads: status machine, idempotency, apply with before-images, undo, and the API.

A test-only applier for the `suppliers` entity stands in for the real ones (later tasks), so the
machinery is exercised against a real table.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg2
import pytest

from backend.contract import appliers, loads, recipes
from backend.contract.appliers import (
    ApplyContext, ApplyCounts, DiffSummary, fetch_row, record_change, register_applier,
)
from backend.db.connection import execute, query, query_one
from backend.errors import AppError

BASE = "/api/v1/contract/v2"


class SupplierApplier:
    """Writes `{name, lead_time_days}` rows into `suppliers` in chunks of `chunk` rows."""
    entity = "suppliers"

    def __init__(self, chunk: int = 2, fail_on_chunk: int | None = None, miscount: bool = False):
        self.chunk, self.fail_on_chunk, self.miscount = chunk, fail_on_chunk, miscount

    def preview(self, ctx: ApplyContext) -> DiffSummary:
        return DiffSummary(new=sum(1 for _ in ctx.rows()))

    def apply(self, ctx: ApplyContext) -> ApplyCounts:
        counts, batch = ApplyCounts(), []
        for staged in ctx.rows():
            counts.rows_in += 1
            batch.append(staged)
            if len(batch) == self.chunk:
                self._write(ctx, batch, counts)
                batch = []
        if batch:
            self._write(ctx, batch, counts)
        if self.miscount:
            counts.rows_in += 1
        return counts

    def _write(self, ctx, batch, counts):
        for staged in batch:
            name, days = staged.values["name"], staged.values.get("lead_time_days", 15)
            by_name = {"tenant_id": ctx.tenant_id, "name": name}
            before = fetch_row(ctx.conn, "suppliers", by_name)
            if before:
                execute("UPDATE suppliers SET lead_time_days = %s WHERE id = %s", (days, before["id"]), conn=ctx.conn)
            else:
                execute("INSERT INTO suppliers (tenant_id, name, lead_time_days) VALUES (%s, %s, %s)",
                        (ctx.tenant_id, name, days), conn=ctx.conn)
            after = fetch_row(ctx.conn, "suppliers", by_name)
            record_change(ctx, "suppliers", {"id": after["id"]}, before, after)
            counts.rows_applied += 1
        if ctx.chunk == self.fail_on_chunk:
            raise RuntimeError("boom")
        ctx.commit_chunk()


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Only the applier a test registers exists, and files land in a temp folder."""
    from backend.config import settings
    monkeypatch.setattr(settings, "storage_path", tmp_path)
    monkeypatch.setattr(appliers, "_APPLIERS", {})
    monkeypatch.setattr(appliers, "_discovered", True)


def _make(tenant_id, rows, *, source_id="src", entity="suppliers", user_id=None):
    return loads.create_load(tenant_id, user_id, source_id=source_id, entity=entity, manifest={}, rows=rows)


def _ready(tenant_id, load_id):
    for status in ("staging", "validated", "ready"):
        loads.transition(tenant_id, load_id, status)


def _apply(tenant_id, load_id):
    appliers.request_apply(tenant_id, load_id, None)
    return appliers.run_apply(tenant_id, load_id, None)


def _suppliers(tenant_id):
    return {r["name"]: r["lead_time_days"] for r in
            query("SELECT name, lead_time_days FROM suppliers WHERE tenant_id = %s", (tenant_id,))}


def _status(load_id):
    return query_one("SELECT status FROM data_loads WHERE id = %s", (load_id,))["status"]


ROWS = [{"name": f"S{i}", "lead_time_days": 10 + i} for i in range(1, 6)]


# ── Creating loads ───────────────────────────────────────────────────────────

def test_post_load_viewer_forbidden_and_no_row(client, viewer_headers, test_tenant):
    resp = client.post(f"{BASE}/loads", headers=viewer_headers, json={"entity": "suppliers", "rows": ROWS})
    assert resp.status_code == 403
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (test_tenant["id"],))["n"] == 0


def test_post_load_analyst_creates_received(client, analyst_headers, test_tenant):
    csv = b"name,lead_time_days\nA,3\n"
    resp = client.post(f"{BASE}/loads", headers=analyst_headers, files={"file": ("p.csv", csv, "text/csv")},
                       data={"entity": "suppliers", "manifest": json.dumps({"mode": "master_upsert"})})
    assert resp.status_code == 202, resp.text
    data = resp.json()["data"]
    row = query_one("SELECT * FROM data_loads WHERE id = %s", (data["load_id"],))
    assert (row["status"], row["entity"], row["tenant_id"], row["mode"]) == (
        "received", "suppliers", test_tenant["id"], "master_upsert")
    assert row["source_id"].startswith("ui:")
    assert Path(row["file_path"]).name == "raw.csv" and Path(row["file_path"]).read_bytes() == csv
    import hashlib
    assert row["file_sha256"] == hashlib.sha256(csv).hexdigest()


def test_post_load_rejects_bad_entity_and_manifest(client, analyst_headers, test_tenant):
    bad_entity = client.post(f"{BASE}/loads", headers=analyst_headers, json={"entity": "nope", "rows": ROWS})
    assert bad_entity.status_code == 422 and bad_entity.json()["error_code"] == "contract_entity_unknown"
    bad_manifest = client.post(f"{BASE}/loads", headers=analyst_headers,
                               json={"rows": ROWS, "manifest": {"mode": "sideways"}})
    assert bad_manifest.json()["error_code"] == "contract_manifest_invalid"
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (test_tenant["id"],))["n"] == 0


def test_bad_transition_refused(test_tenant):
    load = _make(test_tenant["id"], ROWS)
    with pytest.raises(AppError) as exc:
        loads.transition(test_tenant["id"], load["id"], "applied")
    assert exc.value.code == "contract_bad_transition" and exc.value.status_code == 409
    assert _status(load["id"]) == "received"
    for source, targets in loads.LOAD_TRANSITIONS.items():
        assert source not in targets


def test_json_rows_load_writes_jsonl_and_is_idempotent(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    first = client.post(f"{BASE}/loads", headers=analyst_headers, json={"entity": "suppliers", "rows": ROWS})
    load_id = first.json()["data"]["load_id"]
    raw = Path(query_one("SELECT file_path FROM data_loads WHERE id = %s", (load_id,))["file_path"])
    assert raw.name == "raw.jsonl"
    lines = raw.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(ROWS) and lines[0] == '{"lead_time_days":11,"name":"S1"}'
    _ready(tid, load_id)
    _apply(tid, load_id)

    reordered = [dict(reversed(list(r.items()))) for r in ROWS]
    second = client.post(f"{BASE}/loads", headers=analyst_headers, json={"entity": "suppliers", "rows": reordered})
    again = query_one("SELECT * FROM data_loads WHERE id = %s", (second.json()["data"]["load_id"],))
    assert again["status"] == "applied" and again["no_changes_of"] == load_id
    assert again["file_sha256"] == query_one("SELECT file_sha256 FROM data_loads WHERE id = %s", (load_id,))["file_sha256"]
    issues = query("SELECT code, severity FROM data_load_issues WHERE load_id = %s", (again["id"],))
    assert [(i["code"], i["severity"]) for i in issues] == [("contract.load.no_changes", "info")]
    assert query_one("SELECT COUNT(*) AS n FROM data_load_changes WHERE load_id = %s", (again["id"],))["n"] == 0


def test_same_file_twice_is_no_changes(test_tenant, tmp_path):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    file = tmp_path / "in.csv"
    file.write_bytes(b"name\nA\n")
    one = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, file_path=str(file))
    assert one["status"] == "received" and one["no_changes_of"] is None
    _ready(tid, one["id"])
    _apply(tid, one["id"])
    file2 = tmp_path / "again.csv"
    file2.write_bytes(b"name\nA\n")
    two = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, file_path=str(file2))
    assert (two["status"], two["no_changes_of"]) == ("applied", one["id"])
    other_source = loads.create_load(tid, None, source_id="other", entity="suppliers", manifest={},
                                     file_path=str(tmp_path / "x.csv") if (tmp_path / "x.csv").write_bytes(b"name\nA\n") else "")
    assert other_source["status"] == "received"


def test_a_new_recipe_revision_defeats_idempotency(test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    one = _make(tid, ROWS)
    _ready(tid, one["id"])
    _apply(tid, one["id"])
    recipes.save_revision(tid, "src", "suppliers", None, mapping={"a": "b"})
    two = _make(tid, ROWS)
    assert two["status"] == "received" and two["recipe_revision"] == 1


# ── Apply ────────────────────────────────────────────────────────────────────

def test_apply_without_applier_422(client, analyst_headers, test_tenant):
    load = _make(test_tenant["id"], ROWS, entity="suppliers")
    _ready(test_tenant["id"], load["id"])
    resp = client.post(f"{BASE}/loads/{load['id']}/apply", headers=analyst_headers)
    assert resp.status_code == 422 and resp.json()["error_code"] == "contract_entity_not_supported"
    assert _status(load["id"]) == "ready"


def test_apply_returns_202_and_enqueues(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    resp = client.post(f"{BASE}/loads/{load['id']}/apply", headers=analyst_headers)
    assert resp.status_code == 202 and resp.json()["data"]["status"] == "applying"
    assert _status(load["id"]) == "applying" and _suppliers(tid) == {}

    done = appliers.run_apply(tid, load["id"], None)
    assert done["status"] == "applied" and done["applied_at"]
    assert _suppliers(tid) == {r["name"]: r["lead_time_days"] for r in ROWS}
    assert done["counts"] == {"rows_in": 5, "rows_applied": 5, "rows_merged": 0, "rows_rejected": 0, "rows_filtered": 0}
    # one before-image per row, spread over three chunks of at most two rows
    assert [r["chunk"] for r in query("SELECT chunk FROM data_load_changes WHERE load_id = %s ORDER BY id",
                                      (load["id"],))] == [0, 0, 1, 1, 2]
    event = query_one("SELECT action, resource FROM activity_logs WHERE tenant_id = %s AND action = 'data_load.applied'", (tid,))
    assert event["resource"] == load["id"]


def test_get_load_reports_issues_counts_and_preview(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    body = client.get(f"{BASE}/loads/{load['id']}", headers=analyst_headers).json()["data"]
    assert body["status"] == "ready" and body["preview"]["new"] == 5 and body["issues"] == []
    assert client.get(f"{BASE}/loads/nope", headers=analyst_headers).status_code == 404
    listing = client.get(f"{BASE}/loads", headers=analyst_headers).json()["data"]
    assert [i["id"] for i in listing["items"]] == [load["id"]] and listing["total"] == 1


def test_entities_lists_only_entities_with_appliers(client, viewer_headers):
    assert client.get(f"{BASE}/entities", headers=viewer_headers).json()["data"]["items"] == []
    register_applier(SupplierApplier())
    items = client.get(f"{BASE}/entities", headers=viewer_headers).json()["data"]["items"]
    assert [(i["entity"], i["number"], i["es"]) for i in items] == [("suppliers", 5, "proveedores")]
    assert appliers.listable_entities("any") == ["suppliers"]


def test_concurrent_apply_same_entity_is_refused(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    holder = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with holder.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
        resp = client.post(f"{BASE}/loads/{load['id']}/apply", headers=analyst_headers)
    finally:
        holder.rollback()
        holder.close()
    assert resp.status_code == 409 and resp.json()["error_code"] == "contract_load_busy"
    assert _status(load["id"]) == "ready" and _suppliers(tid) == {}

    # another load of the same entity already applying also refuses, state unchanged
    first = _make(tid, ROWS, source_id="a")
    _ready(tid, first["id"])
    appliers.request_apply(tid, first["id"], None)
    second = _make(tid, [{"name": "Z"}], source_id="b")
    _ready(tid, second["id"])
    resp = client.post(f"{BASE}/loads/{second['id']}/apply", headers=analyst_headers)
    assert resp.status_code == 409 and _status(second["id"]) == "ready"


def test_a_held_lock_leaves_the_load_applying_for_the_next_lease(test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    appliers.request_apply(tid, load["id"], None)
    holder = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with holder.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
        result = appliers.run_apply(tid, load["id"], None)
    finally:
        holder.rollback()
        holder.close()
    assert result["status"] == "applying" and _suppliers(tid) == {}


def test_failure_mid_apply_restores_before_images(test_tenant):
    tid = test_tenant["id"]
    execute("INSERT INTO suppliers (tenant_id, name, lead_time_days) VALUES (%s, 'S1', 15)", (tid,))
    before = _suppliers(tid)
    register_applier(SupplierApplier(chunk=2, fail_on_chunk=1))
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    result = _apply(tid, load["id"])
    assert result["status"] == "failed" and "boom" in result["error"]
    assert _suppliers(tid) == before == {"S1": 15}
    assert query_one("SELECT COUNT(*) AS n FROM suppliers WHERE tenant_id = %s", (tid,))["n"] == 1


def test_rows_invariant_enforced(test_tenant):
    with pytest.raises(AppError) as exc:
        ApplyCounts(rows_in=3, rows_applied=1, rows_merged=1, rows_rejected=0, rows_filtered=0).check_invariant()
    assert exc.value.code == "contract_counts_invariant"
    ApplyCounts(rows_in=4, rows_applied=1, rows_merged=1, rows_rejected=1, rows_filtered=1).check_invariant()

    tid = test_tenant["id"]
    register_applier(SupplierApplier(miscount=True))
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    result = _apply(tid, load["id"])
    assert result["status"] == "failed" and "contract_counts_invariant" in result["error"]
    assert _suppliers(tid) == {}


# ── Undo ─────────────────────────────────────────────────────────────────────

def test_undo_restores_and_is_refused_when_superseded(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    execute("INSERT INTO suppliers (tenant_id, name, lead_time_days) VALUES (%s, 'S1', 15)", (tid,))
    register_applier(SupplierApplier())
    first = _make(tid, [{"name": "S1", "lead_time_days": 40}, {"name": "S2", "lead_time_days": 7}])
    _ready(tid, first["id"])
    _apply(tid, first["id"])
    assert _suppliers(tid) == {"S1": 40, "S2": 7}

    resp = client.post(f"{BASE}/loads/{first['id']}/undo", headers=analyst_headers)
    assert resp.status_code == 202 and resp.json()["data"]["status"] == "undoing"
    assert _suppliers(tid) == {"S1": 40, "S2": 7}          # nothing moves until the worker runs it
    undone = appliers.run_undo(tid, first["id"], None)
    assert undone["status"] == "undone" and undone["undone_at"]
    assert _suppliers(tid) == {"S1": 15}
    assert query_one("SELECT 1 AS x FROM activity_logs WHERE tenant_id = %s AND action = 'data_load.undone'", (tid,))

    # a later load over the same row blocks the undo of the earlier one
    a = _make(tid, [{"name": "S1", "lead_time_days": 21}], source_id="a")
    _ready(tid, a["id"])
    _apply(tid, a["id"])
    b = _make(tid, [{"name": "S1", "lead_time_days": 22}], source_id="b")
    _ready(tid, b["id"])
    _apply(tid, b["id"])
    resp = client.post(f"{BASE}/loads/{a['id']}/undo", headers=analyst_headers)
    assert resp.status_code == 409 and resp.json()["error_code"] == "contract_undo_superseded"
    assert resp.json()["error_params"]["later_load_id"] == b["id"]
    assert _status(a["id"]) == "applied" and _suppliers(tid) == {"S1": 22}


def test_undo_only_the_last_load_of_a_source_within_thirty_days(test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    a = _make(tid, [{"name": "A1"}])
    _ready(tid, a["id"])
    _apply(tid, a["id"])
    b = _make(tid, [{"name": "B1"}])
    _ready(tid, b["id"])
    _apply(tid, b["id"])
    with pytest.raises(AppError) as exc:
        appliers.request_undo(tid, a["id"], None)
    assert exc.value.code == "contract_undo_not_last" and exc.value.params["later_load_id"] == b["id"]
    execute("UPDATE data_loads SET applied_at = NOW() - INTERVAL '32 days' WHERE id = %s", (a["id"],))
    execute("UPDATE data_loads SET applied_at = NOW() - INTERVAL '31 days' WHERE id = %s", (b["id"],))
    with pytest.raises(AppError) as exc:
        appliers.request_undo(tid, b["id"], None)
    assert exc.value.code == "contract_undo_expired"
    assert _status(b["id"]) == "applied"
    with pytest.raises(AppError) as exc:
        appliers.request_undo(tid, "missing", None)
    assert exc.value.status_code == 404


# ── Permissions ──────────────────────────────────────────────────────────────

def test_apply_and_undo_permission_pairs(client, viewer_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    assert client.post(f"{BASE}/loads/{load['id']}/apply", headers=viewer_headers).status_code == 403
    assert _status(load["id"]) == "ready"
    assert client.post(f"{BASE}/loads/{load['id']}/apply", headers=analyst_headers).status_code == 202
    appliers.run_apply(tid, load["id"], None)

    assert client.post(f"{BASE}/loads/{load['id']}/undo", headers=viewer_headers).status_code == 403
    assert _status(load["id"]) == "applied"
    assert client.post(f"{BASE}/loads/{load['id']}/undo", headers=analyst_headers).status_code == 202
    assert _status(load["id"]) == "undoing"


def test_answers_permission_pair_and_moves_to_answered(client, viewer_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    load = _make(tid, ROWS)
    loads.transition(tid, load["id"], "staging")
    loads.transition(tid, load["id"], "awaiting_answers")
    body = {"answers": {"absent_items": "zero"}}
    assert client.post(f"{BASE}/loads/{load['id']}/answers", headers=viewer_headers, json=body).status_code == 403
    assert _status(load["id"]) == "awaiting_answers"
    resp = client.post(f"{BASE}/loads/{load['id']}/answers", headers=analyst_headers, json=body)
    assert resp.status_code == 200 and resp.json()["data"]["status"] == "answered"
    assert query_one("SELECT answers FROM data_loads WHERE id = %s", (load["id"],))["answers"] == body["answers"]


def test_rejected_rows_is_not_ready_yet(client, analyst_headers, test_tenant):
    load = _make(test_tenant["id"], ROWS)
    for fmt in ("csv", "xlsx"):
        resp = client.get(f"{BASE}/loads/{load['id']}/rejected.{fmt}", headers=analyst_headers)
        assert resp.status_code == 409 and resp.json()["error_code"] == "contract_rejected_not_ready"


def test_loads_do_not_cross_tenants(client, analyst_headers, test_tenant):
    from backend.tenants.service import create_tenant
    other = create_tenant("pytest-other-" + os.urandom(3).hex())
    try:
        theirs = _make(other["id"], ROWS)
        assert client.get(f"{BASE}/loads/{theirs['id']}", headers=analyst_headers).status_code == 404
        assert client.get(f"{BASE}/loads", headers=analyst_headers).json()["data"]["total"] == 0
    finally:
        execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


# ── Recipes ──────────────────────────────────────────────────────────────────

def test_recipe_revisions_and_header_signature(test_tenant):
    tid = test_tenant["id"]
    assert recipes.current_recipe(tid, "s", "suppliers") is None
    one = recipes.save_revision(tid, "s", "suppliers", "u", mapping={"a": "name"})
    two = recipes.save_revision(tid, "s", "suppliers", "u", mapping={"a": "name", "b": "email"})
    assert (one["revision"], two["revision"]) == (1, 2)
    assert recipes.current_recipe(tid, "s", "suppliers")["id"] == two["id"]
    assert recipes.header_signature(["Código ", "Nombre"], "Hoja1") == recipes.header_signature(["codigo", "NOMBRE"], "hoja1")
    assert recipes.header_signature(["a", "b"], None) != recipes.header_signature(["b", "a"], None)
