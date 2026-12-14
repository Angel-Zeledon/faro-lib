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

from backend.contract import appliers, loads, recipes, upload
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

    previews = 0
    applies = 0

    def preview(self, ctx: ApplyContext) -> DiffSummary:
        type(self).previews += 1
        return DiffSummary(new=sum(1 for _ in ctx.rows()))

    def apply(self, ctx: ApplyContext) -> ApplyCounts:
        type(self).applies += 1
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
            record_change(ctx, "suppliers", {"id": after["id"], "tenant_id": ctx.tenant_id}, before, after)
            counts.rows_applied += 1
        if ctx.chunk == self.fail_on_chunk:
            raise RuntimeError("boom")
        self.between_chunks(ctx)
        ctx.commit_chunk()

    def between_chunks(self, ctx):
        pass


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    SupplierApplier.previews = SupplierApplier.applies = 0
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


def _stage_parts(tenant_id, load_id, rows):
    """What staging leaves for a file load: one typed parquet part, each row with its file line."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    from backend.storage import paths
    folder = paths.load_staging_dir(tenant_id, load_id)
    folder.mkdir(parents=True, exist_ok=True)
    columns = {"_line": list(range(2, len(rows) + 2))}
    for key in rows[0]:
        columns[key] = [r[key] for r in rows]
    pq.write_table(pa.table(columns), folder / "part-0001.parquet")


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
    _stage_parts(tid, one["id"], [{"name": "A"}])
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
    assert result["status"] == "failed" and result["error"] == "internal_error"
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
    assert result["status"] == "failed" and result["error"] == "contract_counts_invariant"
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


# ── Fix round 1 ──────────────────────────────────────────────────────────────

def _later_overlapping(tid, name="S1", days=77):
    other = _make(tid, [{"name": name, "lead_time_days": days}], source_id="later")
    _ready(tid, other["id"])
    return other


def test_tenant_erasure_removes_load_files_and_export_includes_them(test_tenant, tmp_path):
    import zipfile, io
    from backend.storage import paths
    from backend.tenants.data_export import build_export_zip, delete_tenant
    tid = test_tenant["id"]
    pushed = _make(tid, ROWS)
    up = paths.load_dir(tid, "_incoming") / "a.csv"
    up.parent.mkdir(parents=True)
    up.write_bytes(b"name\nA\n")
    uploaded = loads.create_load(tid, None, source_id="f", entity="suppliers", manifest={}, file_path=str(up))
    (paths.load_dir(tid, "_incoming") / "left-over.csv").write_bytes(b"x")
    archive = zipfile.ZipFile(io.BytesIO(build_export_zip(tid)))
    names = archive.namelist()
    assert "data_loads.json" in names and "data_load_issues.json" in names and "load_recipes.json" in names
    assert f"loads/{pushed['id']}/raw.jsonl" in names and f"loads/{uploaded['id']}/raw.csv" in names
    exported = json.loads(archive.read("data_loads.json"))
    assert exported and all("file_path" not in r and "lease_owner" not in r for r in exported)
    assert (tmp_path / tid / "loads").exists()
    delete_tenant(tid)
    assert not (tmp_path / tid).exists()
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (tid,))["n"] == 0


def test_the_entity_lock_is_held_across_chunks(test_tenant):
    tid = test_tenant["id"]
    seen = {}

    class Gap(SupplierApplier):
        def between_chunks(self, ctx):
            if ctx.chunk == 0:
                ctx.conn.commit()          # the moment between two chunk transactions
                other = psycopg2.connect(os.environ["DATABASE_URL"])
                try:
                    with other.cursor() as cur:
                        cur.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
                        seen["lock_free_between_chunks"] = cur.fetchone()[0]
                finally:
                    other.rollback()
                    other.close()

    register_applier(Gap())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    done = _apply(tid, load["id"])
    assert done["status"] == "applied" and len(_suppliers(tid)) == 5
    assert seen == {"lock_free_between_chunks": False}
    # and it is released afterwards
    other = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with other.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
            assert cur.fetchone()[0] is True
    finally:
        other.rollback()
        other.close()


def test_undo_check_is_atomic_with_the_claim(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    a = _make(tid, [{"name": "S1", "lead_time_days": 40}], source_id="a")
    _ready(tid, a["id"])
    _apply(tid, a["id"])
    b = _later_overlapping(tid)
    real, state = appliers._try_lock, {"raced": False}

    def racing(conn, key):
        if not state["raced"]:
            state["raced"] = True
            _apply(tid, b["id"])           # a later load commits just before the claim takes the lock
        return real(conn, key)

    monkeypatch.setattr(appliers, "_try_lock", racing)
    with pytest.raises(AppError) as exc:
        appliers.request_undo(tid, a["id"], None)
    assert exc.value.code == "contract_undo_superseded"
    assert _status(a["id"]) == "applied" and _suppliers(tid) == {"S1": 77}


def test_run_undo_rechecks_under_the_lock(test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    a = _make(tid, [{"name": "S1", "lead_time_days": 40}], source_id="a")
    _ready(tid, a["id"])
    _apply(tid, a["id"])
    b = _later_overlapping(tid)
    _apply(tid, b["id"])
    execute("UPDATE data_loads SET status = 'undoing' WHERE id = %s", (a["id"],))
    result = appliers.run_undo(tid, a["id"], None)
    assert result["status"] == "applied" and result["error"] == "contract_undo_superseded"
    assert _suppliers(tid) == {"S1": 77}


def test_a_stale_second_run_apply_applies_once(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    appliers.request_apply(tid, load["id"], None)
    stale = loads.get_load(tid, load["id"])
    first = appliers.run_apply(tid, load["id"], None)
    assert first["status"] == "applied"
    monkeypatch.setattr(appliers, "_must_exist", lambda t, l: stale)    # a worker that read the row before
    again = appliers.run_apply(tid, load["id"], None)
    assert again["status"] == "applied" and SupplierApplier.applies == 1
    assert _status(load["id"]) == "applied" and len(_suppliers(tid)) == 5
    assert query_one("SELECT COUNT(*) AS n FROM data_load_changes WHERE load_id = %s", (load["id"],))["n"] == 5
    monkeypatch.undo()
    assert appliers.run_apply(tid, load["id"], None)["status"] == "applied" and SupplierApplier.applies == 1


def test_a_failed_undo_returns_the_load_to_applied_and_can_be_retried(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    assert "applied" in loads.LOAD_TRANSITIONS["undoing"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    _apply(tid, load["id"])
    appliers.request_undo(tid, load["id"], None)
    real = appliers.restore_load
    monkeypatch.setattr(appliers, "restore_load", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk")))
    result = appliers.run_undo(tid, load["id"], None)
    assert result["status"] == "applied" and result["error"] == "internal_error"
    assert len(_suppliers(tid)) == 5
    monkeypatch.setattr(appliers, "restore_load", real)
    appliers.request_undo(tid, load["id"], None)
    assert query_one("SELECT error FROM data_loads WHERE id = %s", (load["id"],))["error"] is None
    assert appliers.run_undo(tid, load["id"], None)["status"] == "undone" and _suppliers(tid) == {}


def test_api_hides_paths_leases_and_raw_errors(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier(fail_on_chunk=0))
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    _apply(tid, load["id"])
    for body in (client.get(f"{BASE}/loads/{load['id']}", headers=analyst_headers),
                 client.get(f"{BASE}/loads", headers=analyst_headers)):
        text = body.text
        assert "file_path" not in text and "lease_owner" not in text and "lease_until" not in text
        assert "boom" not in text and "RuntimeError" not in text
    one = client.get(f"{BASE}/loads/{load['id']}", headers=analyst_headers).json()["data"]
    assert one["error_code"] == "internal_error" and one["error_message"] and "error" not in one


def test_restore_skips_generated_columns_and_matches_on_row_key(test_tenant):
    from backend.db.connection import get_conn
    execute("DROP TABLE IF EXISTS zz_restore_probe")
    execute("CREATE TABLE zz_restore_probe (id TEXT PRIMARY KEY, n INT, doubled INT GENERATED ALWAYS AS (n * 2) STORED)")
    try:
        execute("INSERT INTO zz_restore_probe (id, n) VALUES ('a', 1), ('b', 2)")
        with get_conn() as conn:
            before = fetch_row(conn, "zz_restore_probe", {"id": "a"})
            execute("UPDATE zz_restore_probe SET n = 5 WHERE id = 'a'", conn=conn)
            appliers._restore_one(conn, "zz_restore_probe", {"id": "a"}, before)
            execute("DELETE FROM zz_restore_probe WHERE id = 'a'", conn=conn)
            appliers._restore_one(conn, "zz_restore_probe", {"id": "a"}, before)
        rows = {r["id"]: (r["n"], r["doubled"]) for r in query("SELECT * FROM zz_restore_probe")}
        assert rows == {"a": (1, 2), "b": (2, 4)}
    finally:
        execute("DROP TABLE IF EXISTS zz_restore_probe")


def test_record_change_requires_the_tenant_in_the_row_key(test_tenant):
    from backend.db.connection import get_conn
    tid = test_tenant["id"]
    load = _make(tid, ROWS)
    with get_conn() as conn:
        ctx = ApplyContext(tid, None, load, lambda: iter(()), {}, (), conn)
        with pytest.raises(ValueError):
            record_change(ctx, "suppliers", {"id": "x"}, None, {"id": "x"})
        with pytest.raises(ValueError):
            record_change(ctx, "suppliers", {"id": "x", "tenant_id": "someone-else"}, None, {"id": "x"})
        record_change(ctx, "suppliers", {"id": "x", "tenant_id": tid}, None, {"id": "x"})


def test_undo_of_a_no_changes_load_has_its_own_code(test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    one = _make(tid, ROWS)
    _ready(tid, one["id"])
    _apply(tid, one["id"])
    two = _make(tid, ROWS)
    assert two["no_changes_of"] == one["id"]
    with pytest.raises(AppError) as exc:
        appliers.request_undo(tid, two["id"], None)
    assert exc.value.code == "contract_undo_no_changes"


def test_json_push_and_upload_share_the_size_ceiling(client, analyst_headers, test_tenant, monkeypatch):
    from backend.api.v1 import data_contract
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 200)
    pushed = client.post(f"{BASE}/loads", headers=analyst_headers, json={"entity": "suppliers", "rows": ROWS * 20})
    assert pushed.status_code == 413 and pushed.json()["error_code"] == "file_too_large"
    big = client.post(f"{BASE}/loads", headers=analyst_headers,
                      files={"file": ("p.csv", b"name\n" + b"A\n" * 500, "text/csv")}, data={"entity": "suppliers"})
    assert big.status_code == 413
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (test_tenant["id"],))["n"] == 0


def test_recipe_must_match_the_loads_source_and_entity(test_tenant):
    tid = test_tenant["id"]
    recipe = recipes.save_revision(tid, "s1", "suppliers", None, mapping={})
    for source, entity in (("s2", "suppliers"), ("s1", "items")):
        with pytest.raises(AppError) as exc:
            loads.create_load(tid, None, source_id=source, entity=entity, manifest={}, rows=ROWS, recipe_id=recipe["id"])
        assert exc.value.code == "contract_recipe_mismatch"
    with pytest.raises(AppError):
        loads.create_load(tid, None, source_id="s1", entity="suppliers", manifest={}, rows=ROWS, recipe_id="rcp_nope")
    ok = loads.create_load(tid, None, source_id="s1", entity="suppliers", manifest={}, rows=ROWS, recipe_id=recipe["id"])
    assert ok["recipe_id"] == recipe["id"] and ok["recipe_revision"] == 1
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (tid,))["n"] == 1


def test_create_load_is_atomic(test_tenant, tmp_path, monkeypatch):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    one = _make(tid, ROWS)
    _ready(tid, one["id"])
    _apply(tid, one["id"])

    def boom(*a, **k):
        raise RuntimeError("issue insert failed")

    monkeypatch.setattr(loads, "add_issues", boom)
    with pytest.raises(RuntimeError):
        _make(tid, ROWS)                                  # would be a no_changes load
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (tid,))["n"] == 1
    assert [p.name for p in (tmp_path / tid / "loads").iterdir()] == [one["id"]]


def test_changes_key_index_covers_the_row_key():
    idx = query("SELECT indexdef FROM pg_indexes WHERE tablename = 'data_load_changes'")
    defs = " ".join(i["indexdef"] for i in idx)
    assert "(tenant_id, table_name, row_key)" in defs and "(tenant_id, table_name)" not in defs


def test_get_load_serves_a_stored_preview(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    for _ in range(3):
        body = client.get(f"{BASE}/loads/{load['id']}", headers=analyst_headers).json()["data"]
        assert body["preview"]["new"] == 5
    assert SupplierApplier.previews == 1
    assert query_one("SELECT preview FROM data_loads WHERE id = %s", (load["id"],))["preview"]["new"] == 5


def test_undo_reports_drift_without_blocking(test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, [{"name": "S1", "lead_time_days": 40}, {"name": "S2", "lead_time_days": 7}])
    _ready(tid, load["id"])
    _apply(tid, load["id"])
    execute("UPDATE suppliers SET lead_time_days = 99 WHERE tenant_id = %s AND name = 'S1'", (tid,))
    appliers.request_undo(tid, load["id"], None)
    done = appliers.run_undo(tid, load["id"], None)
    assert done["status"] == "undone" and _suppliers(tid) == {}
    assert done["counts"]["undo"] == {"restored": 2, "drifted": 1}


def test_concurrent_undo_of_one_load_succeeds_once(test_tenant):
    import threading
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    _apply(tid, load["id"])
    results = []

    def go():
        try:
            results.append(appliers.request_undo(tid, load["id"], None)["status"])
        except AppError as exc:
            results.append(exc.code)

    threads = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results)[1] == "undoing" and sorted(results)[0] in ("contract_bad_transition", "contract_load_busy")


def test_apply_and_undo_never_cross_tenants(client, analyst_headers, test_tenant):
    from backend.tenants.service import create_tenant
    other = create_tenant("pytest-x-" + os.urandom(3).hex())
    try:
        register_applier(SupplierApplier())
        theirs = _make(other["id"], ROWS)
        _ready(other["id"], theirs["id"])
        assert client.post(f"{BASE}/loads/{theirs['id']}/apply", headers=analyst_headers).status_code == 404
        _apply(other["id"], theirs["id"])
        assert client.post(f"{BASE}/loads/{theirs['id']}/undo", headers=analyst_headers).status_code == 404
        assert _status(theirs["id"]) == "applied"
    finally:
        execute("DELETE FROM suppliers WHERE tenant_id = %s", (other["id"],))
        execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


# ── Review fixes carried from Task 5 ─────────────────────────────────────────

def test_an_unlock_failure_does_not_undo_a_finished_apply(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    appliers.request_apply(tid, load["id"], None)
    real = appliers.query_one

    def dying_unlock(sql, params=(), **kw):
        if "pg_advisory_unlock" in sql:
            kw["conn"].close()                       # the session ends, which frees the lock server-side
            raise psycopg2.OperationalError("connection lost")
        return real(sql, params, **kw)

    monkeypatch.setattr(appliers, "query_one", dying_unlock)
    done = appliers.run_apply(tid, load["id"], None)
    assert done["status"] == "applied" and len(_suppliers(tid)) == 5
    assert _status(load["id"]) == "applied"


def test_a_failure_right_after_taking_the_lock_never_leaks_it(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    key = f"contract_apply:{tid}:suppliers"
    real_dedicated = appliers.dedicated_conn

    class CommitFails:
        def __init__(self, conn):
            self._conn = conn

        def __getattr__(self, name):
            return getattr(self._conn, name)

        def commit(self):
            raise psycopg2.OperationalError("commit failed")

    from contextlib import contextmanager

    @contextmanager
    def flaky():
        with real_dedicated() as conn:
            yield CommitFails(conn)

    monkeypatch.setattr(appliers, "dedicated_conn", flaky)
    with pytest.raises(psycopg2.OperationalError):
        with appliers._entity_lock(key):
            pytest.fail("the block must not run")
    monkeypatch.undo()
    other = psycopg2.connect(os.environ["DATABASE_URL"])    # a different session than any pooled one
    try:
        with other.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (key,))
            assert cur.fetchone()[0] is True
    finally:
        other.close()


def test_a_heartbeat_and_issues_do_not_wait_for_the_apply_to_finish(test_tenant):
    """The worker renews its lease (and a stager files issues) from other connections while an apply
    is writing; neither may queue behind the apply's own row lock."""
    import threading
    from forecasting_core.contract.issues import Issue
    tid = test_tenant["id"]
    seen = {}

    class Beat(SupplierApplier):
        def between_chunks(self, ctx):
            if ctx.chunk != 0:
                return

            def side():
                execute("UPDATE data_loads SET lease_owner = 'w', lease_until = NOW() + interval '5 minutes' WHERE id = %s",
                        (ctx.load["id"],))
                loads.add_issues(ctx.load["id"], [Issue("contract.test.note", "info")])

            thread = threading.Thread(target=side, daemon=True)
            thread.start()
            thread.join(timeout=5)
            seen["blocked"] = thread.is_alive()

    register_applier(Beat(chunk=2))
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    done = _apply(tid, load["id"])
    assert done["status"] == "applied" and seen == {"blocked": False}
    row = query_one("SELECT lease_owner FROM data_loads WHERE id = %s", (load["id"],))
    assert row["lease_owner"] == "w"
    assert query_one("SELECT COUNT(*) AS n FROM data_load_issues WHERE load_id = %s", (load["id"],))["n"] == 1


def test_a_preview_is_not_stored_on_a_load_that_moved_on(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    stale = loads.get_load(tid, load["id"])
    real = appliers.preview_load

    def moves_on(tenant_id, row):
        diff = real(tenant_id, row)
        loads.transition(tenant_id, row["id"], "applying")       # the apply was requested meanwhile
        return diff

    monkeypatch.setattr(appliers, "preview_load", moves_on)
    assert appliers.stored_preview(tid, stale)["new"] == 5      # still answers the caller
    assert query_one("SELECT preview FROM data_loads WHERE id = %s", (load["id"],))["preview"] is None


def test_a_failure_that_attempted_no_restore_keeps_its_own_code(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = _make(tid, ROWS)
    _ready(tid, load["id"])
    _apply(tid, load["id"])
    appliers.request_undo(tid, load["id"], None)
    real, state = appliers.transaction, {"calls": 0}

    def flaky_once():
        state["calls"] += 1
        if state["calls"] == 1:
            raise psycopg2.OperationalError("blip")
        return real()

    monkeypatch.setattr(appliers, "transaction", flaky_once)
    out = appliers._fail(tid, load["id"], RuntimeError("x"), from_status="undoing", to_status="applied")
    assert out["status"] == "applied" and out["error"] == "internal_error"


def test_json_push_is_refused_by_content_length_before_the_body_is_read(client, analyst_headers, test_tenant, monkeypatch):
    from starlette.requests import Request
    from backend.api.v1 import data_contract
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 200)

    async def never(self):
        raise AssertionError("the body was read")

    monkeypatch.setattr(Request, "body", never)
    resp = client.post(f"{BASE}/loads", headers=analyst_headers, json={"entity": "suppliers", "rows": ROWS * 20})
    assert resp.status_code == 413 and resp.json()["error_code"] == "file_too_large"
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (test_tenant["id"],))["n"] == 0


def test_the_idempotency_check_runs_under_the_keys_lock(test_tenant, monkeypatch):
    """Two identical files arriving together must be decided one after the other: the lookup of an
    already-applied twin and the insert share a transaction that holds an advisory lock on the key."""
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    one = _make(tid, ROWS)
    _ready(tid, one["id"])
    _apply(tid, one["id"])
    row = query_one("SELECT file_sha256, recipe_revision FROM data_loads WHERE id = %s", (one["id"],))
    key = loads.idempotency_key(tid, "src", "suppliers", row["file_sha256"], row["recipe_revision"])
    real, seen = loads._previous_applied, {}

    def spy(*args, **kwargs):
        other = psycopg2.connect(os.environ["DATABASE_URL"])
        try:
            with other.cursor() as cur:
                cur.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))", (key,))
                seen["free"] = cur.fetchone()[0]
        finally:
            other.rollback()
            other.close()
        return real(*args, **kwargs)

    monkeypatch.setattr(loads, "_previous_applied", spy)
    again = _make(tid, ROWS)
    assert again["status"] == "applied" and again["no_changes_of"] == one["id"]
    assert seen == {"free": False}
