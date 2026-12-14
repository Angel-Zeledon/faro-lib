"""Streamed uploads, the sniff, and the worker's lease loop for data contract v2 loads."""
from __future__ import annotations

import hashlib
import json
import threading
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from starlette.datastructures import UploadFile

from backend.contract import appliers, jobs, loads, upload
from backend.contract.appliers import register_applier
from backend.dataframes import contract_stage
from backend.db.connection import execute, query, query_one
from backend.tests.test_contract_loads import BASE, ROWS, SupplierApplier, _ready, _status, _suppliers

MB = 1024 * 1024


@pytest.fixture(autouse=True)
def isolated(client, monkeypatch, tmp_path):
    """Files land in a temp folder, only the applier a test registers exists, and loads left over by
    other tests (other tenants) are put out of the worker's reach for the duration."""
    from backend.config import settings
    monkeypatch.setattr(settings, "storage_path", tmp_path)
    monkeypatch.setattr(appliers, "_APPLIERS", {})
    monkeypatch.setattr(appliers, "_discovered", True)
    SupplierApplier.previews = SupplierApplier.applies = 0
    execute("""UPDATE data_loads SET lease_owner = 'quarantine', lease_until = NOW() + interval '1 hour'
               WHERE lease_until IS NULL AND status IN ('received', 'answered', 'staging', 'applying', 'undoing')""")
    yield
    execute("UPDATE data_loads SET lease_owner = NULL, lease_until = NULL WHERE lease_owner = 'quarantine'")


def _csv(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_bytes(text.encode(encoding))
    return path


def _xlsx(path: Path, sheets: dict[str, list[list]], contract: str | None = None) -> Path:
    from openpyxl import Workbook
    from openpyxl.packaging.custom import StringProperty
    wb = Workbook(write_only=True)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    if contract is not None:
        wb.custom_doc_props.append(StringProperty(name="_contract", value=contract))
    wb.save(path)
    return path


def _upload_file(path: Path) -> UploadFile:
    return UploadFile(file=open(path, "rb"), filename=path.name)


def _item_headers(n: int = 6) -> list[str]:
    from forecasting_core.contract.entities import get_entity
    return [c.id for c in get_entity("items").columns[:n]]


# ── Streaming ────────────────────────────────────────────────────────────────

def test_upload_streams_without_loading_file(test_tenant, tmp_path):
    source = tmp_path / "big.csv"
    line = b"SKU-000001;Producto de prueba con descripcion larga;12,50;UN;ALMACEN-1\n"
    with open(source, "wb") as fh:
        fh.write(b"codigo;descripcion;precio;unidad;ubicacion\n")
        for _ in range((20 * MB) // len(line)):
            fh.write(line)
    assert source.stat().st_size >= 20 * MB
    with open(source, "rb") as fh:
        expected = hashlib.sha256(fh.read()).hexdigest()
    up = _upload_file(source)
    tracemalloc.start()
    try:
        dest, sha, size = upload.stream_upload(test_tenant["id"], "load_streamed", up, cap_bytes=100 * MB)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
        up.file.close()
    assert peak < 8 * MB
    assert sha == expected and size == source.stat().st_size
    assert dest.name == "raw.csv" and dest.parent.name == "load_streamed" and dest.stat().st_size == size


def test_too_large_blocks_and_removes_file(test_tenant, tmp_path, monkeypatch):
    tid = test_tenant["id"]
    source = _csv(tmp_path / "huge.csv", "a;b\n" + "1;2\n" * 400_000)        # about 1.5 MB
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 1 * MB)
    up = _upload_file(source)
    try:
        refused = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, upload=up)
    finally:
        up.file.close()
    row = query_one("SELECT * FROM data_loads WHERE id = %s", (refused["id"],))
    assert (row["status"], row["error"], row["file_path"], row["file_sha256"]) == (
        "failed", "contract.file.too_large", None, None)
    issue = query_one("SELECT code, severity, params FROM data_load_issues WHERE load_id = %s", (refused["id"],))
    assert (issue["code"], issue["severity"]) == ("contract.file.too_large", "block")
    assert issue["params"] == {"size_mb": 1.5, "limit_mb": 1}
    assert not list((tmp_path / tid / "loads" / refused["id"]).glob("raw*"))


def test_the_worker_blocks_a_file_past_the_ceiling_and_removes_it(test_tenant, tmp_path, monkeypatch):
    tid = test_tenant["id"]
    source = _csv(tmp_path / "in.csv", "a;b\n" + "1;2\n" * 400_000)
    load = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, file_path=str(source))
    kept = Path(query_one("SELECT file_path FROM data_loads WHERE id = %s", (load["id"],))["file_path"])
    assert kept.exists()
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 1 * MB)
    assert jobs.run_once("w1") is True
    row = query_one("SELECT * FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["error"], row["file_path"]) == ("failed", "contract.file.too_large", None)
    assert not kept.exists()
    issue = query_one("SELECT params FROM data_load_issues WHERE load_id = %s", (load["id"],))
    assert issue["params"]["limit_mb"] == 1 and issue["params"]["size_mb"] == 1.5


# ── Sniff: text ──────────────────────────────────────────────────────────────

def test_sniff_cp1252_accents(tmp_path):
    path = _csv(tmp_path / "in.csv", "código;descripción;precio\nA1;Árbol de Navidad;1,5\nA2;Piña colada;2,25\n", "cp1252")
    result = contract_stage.sniff(path)
    assert (result.encoding, result.separator, result.header_row) == ("cp1252", ";", 1)
    assert result.headers == ["código", "descripción", "precio"]
    assert result.preview[0] == {"código": "A1", "descripción": "Árbol de Navidad", "precio": "1,5"}
    assert result.rows_previewed == 2


def test_sniff_utf8_with_bom_and_pipes(tmp_path):
    path = _csv(tmp_path / "in.txt", "\ufeffcodigo|nombre\nA|Ñandú\n", "utf-8")
    result = contract_stage.sniff(path)
    assert (result.encoding, result.separator, result.headers) == ("utf-8-sig", "|", ["codigo", "nombre"])


def test_sniff_header_after_two_title_rows(tmp_path):
    path = _csv(tmp_path / "in.csv", "Reporte de ventas\nTienda Centro\ncodigo,descripcion,cantidad\nA1,Pan,3\nA2,Leche,4\n")
    result = contract_stage.sniff(path)
    assert result.header_row == 3 and result.separator == ","
    assert result.headers == ["codigo", "descripcion", "cantidad"]
    assert [r["codigo"] for r in result.preview] == ["A1", "A2"]


def test_sniff_previews_at_most_2000_rows(tmp_path):
    path = tmp_path / "million.csv"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("codigo,descripcion,cantidad\n")
        fh.writelines(f"SKU{i},Producto {i},{i % 50}\n" for i in range(1_000_000))
    started = time.perf_counter()
    result = contract_stage.sniff(path)
    elapsed = time.perf_counter() - started
    assert result.rows_previewed == 2000 == len(result.preview)
    assert result.preview[1999]["codigo"] == "SKU1999"
    assert elapsed < 2.0


# ── Sniff: workbooks ─────────────────────────────────────────────────────────

def test_sniff_reads_datos_sheet(tmp_path):
    path = _xlsx(tmp_path / "in.xlsx", {
        "Instrucciones": [["Llene la hoja datos"]],
        "datos": [["codigo", "descripcion"], ["A1", "Pan"], ["A2", "Leche"]]})
    result = contract_stage.sniff(path)
    assert result.sheet == "datos" and result.sheets == ["datos"]
    assert result.headers == ["codigo", "descripcion"] and result.rows_previewed == 2


def test_sniff_takes_the_first_sheet_when_none_is_named_datos(tmp_path):
    path = _xlsx(tmp_path / "in.xlsx", {"Hoja1": [["codigo", "cantidad"], ["A1", 3]], "Otra": [["x"], [1]]})
    result = contract_stage.sniff(path)
    assert result.sheet == "Hoja1" and result.preview == [{"codigo": "A1", "cantidad": 3}]


def test_two_datos_sheets_are_one_stream(tmp_path):
    path = _xlsx(tmp_path / "in.xlsx", {
        "datos": [["codigo", "cantidad"], ["A1", 1], ["A2", 2]],
        "notas": [["no leer"]],
        "Datos 2": [["codigo", "cantidad"], ["A3", 3]]})
    result = contract_stage.sniff(path)
    assert result.sheets == ["datos", "Datos 2"]
    assert [r["codigo"] for r in result.preview] == ["A1", "A2", "A3"]


def test_large_xlsx_sniffs_streaming(tmp_path):
    rows = [["codigo", "descripcion", "cantidad", "precio"]]
    rows += [[f"SKU{i}", f"Producto {i % 500}", i % 40, i % 97 + 0.5] for i in range(200_000)]
    path = _xlsx(tmp_path / "big.xlsx", {"datos": rows})
    del rows
    started = time.perf_counter()
    result = contract_stage.sniff(path)
    elapsed = time.perf_counter() - started
    assert result.rows_previewed == 2000 and result.headers[0] == "codigo"
    assert elapsed < 2.0
    tracemalloc.start()                      # memory is measured on a second pass: tracing slows the first
    try:
        contract_stage.sniff(path)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 64 * MB


def test_workbook_contract_property_is_read(tmp_path):
    path = _xlsx(tmp_path / "in.xlsx", {"datos": [["codigo"], ["A"]]}, contract="3.0")
    assert contract_stage.sniff(path).contract_version == "3.0"


def test_an_unknown_format_is_unreadable(tmp_path):
    path = tmp_path / "in.xlsx"
    path.write_bytes(b"not a workbook")
    with pytest.raises(contract_stage.UnreadableFile):
        contract_stage.sniff(path)


# ── Worker: staging ──────────────────────────────────────────────────────────

def _file_load(tid, path, *, entity=None, manifest=None):
    return loads.create_load(tid, None, source_id="s", entity=entity, manifest=manifest or {}, file_path=str(path))


def test_version_3_manifest_blocks(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "codigo,nombre\nA,B\n")
    by_manifest = _file_load(tid, path, entity="suppliers", manifest={"contract_version": "3.0"})
    path2 = _xlsx(tmp_path / "v3.xlsx", {"datos": [["codigo"], ["A"]]}, contract="3.0")
    by_property = _file_load(tid, path2, entity="suppliers")
    while jobs.run_once("w1"):
        pass
    for load in (by_manifest, by_property):
        row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load["id"],))
        assert (row["status"], row["error"]) == ("failed", "contract.file.version_unsupported")
        issue = query_one("SELECT severity, params FROM data_load_issues WHERE load_id = %s", (load["id"],))
        assert issue["severity"] == "block" and issue["params"]["version"] == "3.0"


def test_a_file_that_cannot_be_read_fails_with_its_name(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = tmp_path / "ventas.xlsx"
    path.write_bytes(b"garbage")
    load = _file_load(tid, path, entity="suppliers")
    assert jobs.run_once("w1") is True
    row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["error"]) == ("failed", "contract.file.unreadable")
    assert query_one("SELECT params FROM data_load_issues WHERE load_id = %s", (load["id"],))["params"] == {"name": "raw.xlsx"}


def test_entity_is_detected_from_the_headers_and_the_sniff_is_stored(test_tenant, tmp_path):
    tid = test_tenant["id"]
    headers = _item_headers()
    path = _csv(tmp_path / "in.csv", ";".join(headers) + "\n" + ";".join(f"v{i}" for i in range(len(headers))) + "\n")
    load = _file_load(tid, path)
    assert jobs.run_once("w1") is True
    row = query_one("SELECT * FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["entity"]) == ("validated", "items")
    assert row["counts"] == {"rows_in": 1}
    sniffed = row["manifest"]["sniff"]
    assert sniffed["headers"] == headers and sniffed["separator"] == ";" and len(sniffed["preview"]) == 1
    assert row["lease_owner"] is None and row["lease_until"] is None


def test_an_unrecognised_file_asks_for_the_entity_then_continues(client, analyst_headers, test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "foo,bar\n1,2\n")
    load = _file_load(tid, path)
    jobs.run_once("w1")
    row = query_one("SELECT status, entity FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["entity"]) == ("awaiting_answers", None)
    issue = query_one("SELECT code, severity FROM data_load_issues WHERE load_id = %s", (load["id"],))
    assert (issue["code"], issue["severity"]) == ("contract.file.entity_unknown", "ask")
    body = client.post(f"{BASE}/loads/{load['id']}/answers", headers=analyst_headers, json={"answers": {"entity": "suppliers"}})
    assert body.status_code == 200
    jobs.run_once("w1")
    row = query_one("SELECT status, entity FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["entity"]) == ("validated", "suppliers")


def test_a_given_entity_is_never_overridden_by_detection(test_tenant, tmp_path):
    tid = test_tenant["id"]
    headers = _item_headers()
    path = _csv(tmp_path / "in.csv", ";".join(headers) + "\n" + ";".join("x" for _ in headers) + "\n")
    load = _file_load(tid, path, entity="suppliers")
    jobs.run_once("w1")
    assert query_one("SELECT entity, status FROM data_loads WHERE id = %s", (load["id"],)) == {
        "entity": "suppliers", "status": "validated"}


def test_a_crashed_staging_is_run_again_after_its_lease_expires(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "codigo,nombre\nA,B\n")
    load = _file_load(tid, path, entity="suppliers")
    loads.transition(tid, load["id"], "staging")
    execute("UPDATE data_loads SET lease_owner = 'dead', lease_until = NOW() - interval '1 second' WHERE id = %s", (load["id"],))
    assert jobs.run_once("w2") is True
    assert _status(load["id"]) == "validated"


# ── Worker: leases ───────────────────────────────────────────────────────────

def _pending(tid, n):
    return [loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, rows=[{"name": f"L{i}"}])["id"]
            for i in range(n)]


def test_two_workers_lease_different_loads(test_tenant):
    ids = _pending(test_tenant["id"], 4)
    barrier = threading.Barrier(4)

    def lease(n):
        barrier.wait()
        return jobs.lease_next_load(f"w{n}")

    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lease, range(4)))
    assert sorted(g["id"] for g in got) == sorted(ids)
    assert {g["lease_owner"].split(":")[0] for g in got} == {"w0", "w1", "w2", "w3"}
    assert jobs.lease_next_load("w9") is None
    assert all(g["lease_until"] is not None for g in got)


def test_leases_go_oldest_first(test_tenant):
    ids = _pending(test_tenant["id"], 2)
    assert jobs.lease_next_load("w1")["id"] == ids[0]
    assert jobs.lease_next_load("w2")["id"] == ids[1]


def test_expired_lease_is_released(test_tenant):
    tid = test_tenant["id"]
    (load_id,) = _pending(tid, 1)
    first = jobs.lease_next_load("w1", lease_seconds=300)
    assert first["id"] == load_id and jobs.lease_next_load("w2") is None      # a live lease is respected
    execute("UPDATE data_loads SET lease_until = NOW() - interval '1 second' WHERE id = %s", (load_id,))
    again = jobs.lease_next_load("w2")
    assert again["id"] == load_id and again["lease_owner"].startswith("w2:")
    assert jobs.renew_lease(load_id, first["lease_owner"]) is False             # the old owner has lost it
    assert jobs.renew_lease(load_id, again["lease_owner"]) is True


def test_terminal_and_waiting_statuses_are_not_leased(test_tenant):
    tid = test_tenant["id"]
    (load_id,) = _pending(tid, 1)
    for status in ("staging", "validated", "ready"):
        loads.transition(tid, load_id, status)
    execute("UPDATE data_loads SET status = 'awaiting_answers' WHERE id = %s", (load_id,))
    assert jobs.lease_next_load("w1") is None


def test_the_lease_is_renewed_while_a_load_runs(test_tenant, monkeypatch):
    tid = test_tenant["id"]
    (load_id,) = _pending(tid, 1)
    monkeypatch.setattr(jobs, "HEARTBEAT_SECONDS", 0.1)
    leased = jobs.lease_next_load("w1", lease_seconds=5)
    seen = {}

    def slow(_load_id, _worker=None):
        time.sleep(0.7)
        seen["until"] = query_one("SELECT lease_until FROM data_loads WHERE id = %s", (load_id,))["lease_until"]
        return None

    monkeypatch.setattr(jobs, "run_load", slow)
    jobs.run_leased(leased, "w1")
    assert seen["until"].isoformat() > leased["lease_until"]
    row = query_one("SELECT lease_owner, lease_until FROM data_loads WHERE id = %s", (load_id,))
    assert row["lease_owner"] is None and row["lease_until"] is None             # released at the end


def test_worker_runs_enqueued_apply_and_undo(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    created = client.post(f"{BASE}/loads", headers=analyst_headers, json={"entity": "suppliers", "rows": ROWS})
    load_id = created.json()["data"]["load_id"]
    assert jobs.run_once("w1") is True                                            # received -> validated
    assert _status(load_id) == "validated"
    for status in ("ready",):
        loads.transition(tid, load_id, status)
    assert client.post(f"{BASE}/loads/{load_id}/apply", headers=analyst_headers).status_code == 202
    assert _status(load_id) == "applying" and _suppliers(tid) == {}
    assert jobs.run_once("w1") is True
    assert _status(load_id) == "applied" and len(_suppliers(tid)) == 5
    assert query_one("SELECT lease_owner FROM data_loads WHERE id = %s", (load_id,))["lease_owner"] is None
    assert client.post(f"{BASE}/loads/{load_id}/undo", headers=analyst_headers).status_code == 202
    assert jobs.run_once("w1") is True
    assert _status(load_id) == "undone" and _suppliers(tid) == {}
    assert jobs.run_once("w1") is False


def test_an_apply_that_finds_the_entity_lock_taken_is_retried_later(test_tenant):
    import os
    import psycopg2
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    (load_id,) = _pending(tid, 1)
    _ready(tid, load_id)
    appliers.request_apply(tid, load_id, None)
    other = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with other.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
        assert jobs.run_once("w1") is True
        row = query_one("SELECT status, lease_owner, lease_until > NOW() AS held FROM data_loads WHERE id = %s", (load_id,))
        assert (row["status"], row["lease_owner"].split(":")[0], row["held"]) == ("applying", "w1", True)
    finally:
        other.close()


def test_the_loop_runs_loads_until_stopped(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "codigo,nombre\nA,B\n")
    load = _file_load(tid, path, entity="suppliers")
    stop = threading.Event()
    thread = threading.Thread(target=jobs.loop, kwargs={"stop": stop, "worker_id": "loop-w", "concurrency": 2}, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 15
        while time.time() < deadline and _status(load["id"]) != "validated":
            time.sleep(0.1)
    finally:
        stop.set()
        thread.join(timeout=10)
    assert _status(load["id"]) == "validated" and not thread.is_alive()


# ── Staged rows ──────────────────────────────────────────────────────────────

def test_appliers_read_staged_parquet_parts_with_their_original_lines(test_tenant):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from backend.storage import paths
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    load = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, rows=[{"name": "raw"}])
    staging = paths.load_staging_dir(tid, load["id"])
    staging.mkdir(parents=True)
    pq.write_table(pa.table({"_line": [2, 3], "name": ["P1", "P2"], "lead_time_days": [7, None]}), staging / "part-0001.parquet")
    pq.write_table(pa.table({"_line": [9], "name": ["P3"], "lead_time_days": [9]}), staging / "part-0002.parquet")
    rows = list(appliers._row_source(loads.get_load(tid, load["id"]))())
    assert [(r.line, r.values) for r in rows] == [
        (2, {"name": "P1", "lead_time_days": 7}), (3, {"name": "P2", "lead_time_days": None}),
        (9, {"name": "P3", "lead_time_days": 9})]


def test_pushed_rows_are_still_read_from_raw_jsonl(test_tenant):
    load = loads.create_load(test_tenant["id"], None, source_id="s", entity="suppliers", manifest={}, rows=ROWS)
    rows = list(appliers._row_source(load)())
    assert [r.line for r in rows] == [1, 2, 3, 4, 5] and rows[0].values == {"lead_time_days": 11, "name": "S1"}


def test_the_worker_pool_covers_three_connections_per_contract_run(monkeypatch):
    from backend.config import settings
    from backend.workers import worker
    monkeypatch.setattr(settings, "max_concurrent_jobs", 2)
    assert worker.worker_pool_size() == 20
    monkeypatch.setattr(settings, "max_concurrent_jobs", 6)
    assert worker.worker_pool_size() >= 6 * (1 + jobs.CONNECTIONS_PER_RUN) + 8


# ── Fix round 1: the bounded workbook reader and hostile files ───────────────

def _prefixed_xlsx(path: Path, rows: list[list], *, sheet: str = "datos") -> Path:
    """A workbook written by hand with every element in an `x:` prefix, one inline string, and no
    `<dimension>` and no styles part: the shapes openpyxl's own reader trips over."""
    import zipfile
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    strings: list[str] = []

    def cell(ref: str, value) -> str:
        if isinstance(value, str) and value.startswith("inline:"):
            return f'<x:c r="{ref}" t="inlineStr"><x:is><x:t>{value[7:]}</x:t></x:is></x:c>'
        if isinstance(value, str):
            strings.append(value)
            return f'<x:c r="{ref}" t="s"><x:v>{len(strings) - 1}</x:v></x:c>'
        return f'<x:c r="{ref}"><x:v>{value}</x:v></x:c>'

    body = "".join(
        f'<x:row r="{i}">' + "".join(cell(f"{'ABCDEFG'[j]}{i}", v) for j, v in enumerate(row)) + "</x:row>"
        for i, row in enumerate(rows, start=1))
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        zf.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>')
        zf.writestr("xl/workbook.xml", f'<?xml version="1.0"?><x:workbook xmlns:x="{main}" xmlns:r="{rel}"><x:sheets>'
                    f'<x:sheet name="{sheet}" sheetId="1" r:id="rId7"/></x:sheets></x:workbook>')
        zf.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId7" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/s1.xml"/></Relationships>')
        zf.writestr("xl/worksheets/s1.xml", f'<?xml version="1.0"?><x:worksheet xmlns:x="{main}"><x:sheetData>{body}</x:sheetData></x:worksheet>')
        zf.writestr("xl/sharedStrings.xml", f'<?xml version="1.0"?><x:sst xmlns:x="{main}">'
                    + "".join(f"<x:si><x:t>{s}</x:t></x:si>" for s in strings) + "</x:sst>")
    return path


def test_a_namespace_prefixed_workbook_sniffs_and_openpyxl_is_left_alone(tmp_path):
    from openpyxl import Workbook, load_workbook
    from openpyxl.worksheet._read_only import ReadOnlyWorksheet
    plain = tmp_path / "plain.xlsx"
    wb = Workbook()
    for i in range(7):
        wb.active.append([i])
    wb.save(plain)

    def max_row():
        book = load_workbook(plain, read_only=True)
        try:
            return book.active.max_row
        finally:
            book.close()

    before_get_size, before_rows = ReadOnlyWorksheet._get_size, max_row()
    path = _prefixed_xlsx(tmp_path / "x.xlsx", [["codigo", "cantidad", "nota"], ["A1", 3, "inline:hola"], ["A2", 4.5, "x"]])
    result = contract_stage.sniff(path)
    assert result.sheet == "datos" and result.headers == ["codigo", "cantidad", "nota"]
    assert result.preview == [{"codigo": "A1", "cantidad": 3, "nota": "hola"}, {"codigo": "A2", "cantidad": 4.5, "nota": "x"}]
    assert ReadOnlyWorksheet._get_size is before_get_size
    assert not hasattr(ReadOnlyWorksheet, "_dimension_scan_bounded")
    assert max_row() == before_rows == 7


def test_workbook_dates_come_back_as_iso_text(tmp_path):
    import datetime
    path = _xlsx(tmp_path / "d.xlsx", {"datos": [["fecha", "cantidad"], [datetime.date(2026, 3, 5), 2], [datetime.datetime(2026, 3, 6, 10, 30), 3]]})
    result = contract_stage.sniff(path)
    assert result.header_row == 1
    assert [r["fecha"] for r in result.preview] == ["2026-03-05T00:00:00", "2026-03-06T10:30:00"]


def test_only_the_referenced_shared_strings_are_kept_and_reading_stops_early(tmp_path, monkeypatch):
    import zipfile
    path = _sst_workbook(tmp_path / "s.xlsx", 30_000, [0])
    seen = {"events": 0}
    real = contract_stage.safe_iterparse

    def counting(fh, events):
        for item in real(fh, events=events):
            seen["events"] += 1
            yield item

    monkeypatch.setattr(contract_stage, "safe_iterparse", counting)
    with zipfile.ZipFile(path) as zf:
        assert contract_stage._resolve_strings(zf, "xl/sharedStrings.xml", {2, 5}) == {
            2: "string-2-padding-padding", 5: "string-5-padding-padding"}
    assert seen["events"] < 100                      # six items of a 30,000-item part


def test_hostile_workbooks_are_refused_by_declared_size(test_tenant, tmp_path, monkeypatch):
    from backend.config import settings
    path = _prefixed_xlsx(tmp_path / "w.xlsx", [["codigo"], ["A"]])
    monkeypatch.setattr(settings, "contract_max_shared_strings_mb", 0)
    with pytest.raises(contract_stage.FileOverLimit) as exc:
        contract_stage.sniff(path)
    assert exc.value.params["limit_mb"] == 0
    monkeypatch.undo()
    monkeypatch.setattr(settings, "contract_max_uncompressed_mb", 0)        # each sheet is held to the same ceiling
    with pytest.raises(contract_stage.FileOverLimit):
        contract_stage.sniff(path)


def test_the_worker_turns_an_oversized_xls_or_sheet_into_too_large(test_tenant, tmp_path, monkeypatch):
    from backend.config import settings
    tid = test_tenant["id"]
    xls = tmp_path / "old.xls"
    xls.write_bytes(b"\xd0\xcf\x11\xe0" + b"0" * 4096)
    load = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, file_path=str(xls))
    monkeypatch.setattr(settings, "contract_max_xls_mb", 0)
    assert jobs.run_once("w1") is True
    row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["error"]) == ("failed", "contract.file.too_large")
    assert query_one("SELECT severity FROM data_load_issues WHERE load_id = %s", (load["id"],))["severity"] == "block"


def test_contract_max_uncompressed_mb_blocks_a_big_workbook(test_tenant, tmp_path, monkeypatch):
    from backend.config import settings
    tid = test_tenant["id"]
    path = _xlsx(tmp_path / "w.xlsx", {"datos": [["codigo"], ["A"]]})
    load = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, file_path=str(path))
    monkeypatch.setattr(settings, "contract_max_uncompressed_mb", 0)
    jobs.run_once("w1")
    row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["error"]) == ("failed", "contract.file.too_large")


# ── Fix round 1: attempts, own stale leases, one-statement release ──────────

def _expire(load_id):
    execute("UPDATE data_loads SET lease_until = NOW() - interval '1 second' WHERE id = %s", (load_id,))


def test_every_lease_counts_an_attempt_and_progress_resets_it(test_tenant):
    tid = test_tenant["id"]
    (load_id,) = _pending(tid, 1)
    assert query_one("SELECT attempts FROM data_loads WHERE id = %s", (load_id,))["attempts"] in (None, 0)
    assert jobs.lease_next_load("w1")["attempts"] == 1
    _expire(load_id)
    assert jobs.lease_next_load("w2")["attempts"] == 2
    loads.transition(tid, load_id, "staging")                        # progress
    assert query_one("SELECT attempts FROM data_loads WHERE id = %s", (load_id,))["attempts"] == 0


def test_a_load_leased_three_times_without_progress_is_failed_as_retried(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "codigo,nombre\nA,B\n")
    load = _file_load(tid, path, entity="suppliers")
    for n in range(3):
        assert jobs.lease_next_load(f"dead{n}")["attempts"] == n + 1     # three runs that never finished
        _expire(load["id"])
    assert jobs.run_once("w9") is True                                    # the fourth lease gives up
    row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["error"]) == ("failed", "contract_load_retried")
    issue = query_one("SELECT code, severity, params FROM data_load_issues WHERE load_id = %s", (load["id"],))
    assert (issue["code"], issue["severity"], issue["params"]) == ("contract.file.unreadable", "block", {"name": "raw.csv", "reason": "retried"})


def test_an_apply_waiting_for_the_entity_lock_does_not_use_up_its_attempts(test_tenant):
    import os
    import psycopg2
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    (load_id,) = _pending(tid, 1)
    _ready(tid, load_id)
    appliers.request_apply(tid, load_id, None)
    other = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with other.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
        for _ in range(5):
            jobs.run_once("w1")
            _expire(load_id)
        assert _status(load_id) == "applying"
        assert query_one("SELECT COALESCE(attempts, 0) AS n FROM data_loads WHERE id = %s", (load_id,))["n"] == 0
    finally:
        other.close()


def test_the_lease_query_has_its_index():
    defs = " ".join(r["indexdef"] for r in query("SELECT indexdef FROM pg_indexes WHERE tablename = 'data_loads'"))
    assert "(status, lease_until, created_at)" in defs


# ── Fix round 1: fencing ─────────────────────────────────────────────────────

def test_a_worker_that_lost_its_lease_stops_writing(test_tenant, tmp_path, monkeypatch):
    """w1 is sniffing when its lease runs out and w2 takes the load over. Everything w1 would write
    afterwards (manifest, issues, the status move) is refused; w2's run is the one that lands."""
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "foo,bar\n1,2\n")                  # no entity: w1 would file an `ask` issue
    load = _file_load(tid, path)
    real_sniff = contract_stage.sniff
    stolen = {}

    def sniff_then_lose_the_lease(p):
        result = real_sniff(p)
        if not stolen:
            _expire(load["id"])
            stolen["by"] = jobs.lease_next_load("w2")
        return result

    monkeypatch.setattr(contract_stage, "sniff", sniff_then_lose_the_lease)
    leased = jobs.lease_next_load("w1")
    assert leased["id"] == load["id"]
    jobs.run_leased(leased, "w1")
    row = query_one("SELECT status, lease_owner, manifest FROM data_loads WHERE id = %s", (load["id"],))
    assert row["status"] == "staging" and row["lease_owner"].startswith("w2:") and "sniff" not in row["manifest"]
    assert query("SELECT 1 FROM data_load_issues WHERE load_id = %s", (load["id"],)) == []
    monkeypatch.undo()
    jobs.run_leased(stolen["by"], "w2")                                   # the owner finishes the job
    row = query_one("SELECT status, manifest FROM data_loads WHERE id = %s", (load["id"],))
    assert row["status"] == "awaiting_answers" and "sniff" in row["manifest"]
    assert [i["code"] for i in query("SELECT code FROM data_load_issues WHERE load_id = %s", (load["id"],))] == [
        "contract.file.entity_unknown"]


def test_only_the_lease_owner_publishes_staging_parts(test_tenant, tmp_path):
    from backend.errors import AppError
    from backend.storage import paths
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "codigo\nA\n")
    load = _file_load(tid, path, entity="suppliers")
    w1 = jobs.lease_next_load("w1")["lease_owner"]
    stale_dir = jobs.staging_workdir(load, w1)
    (stale_dir / "part-0001.parquet").write_bytes(b"stale")
    _expire(load["id"])
    w2 = jobs.lease_next_load("w2")["lease_owner"]
    with pytest.raises(AppError) as exc:
        jobs.publish_staging(load, w1, stale_dir)
    assert exc.value.code == "contract_lease_lost"
    final = paths.load_staging_dir(tid, load["id"])
    assert not final.exists() and not stale_dir.exists()
    fresh_dir = jobs.staging_workdir(load, w2)
    (fresh_dir / "part-0001.parquet").write_bytes(b"fresh")
    jobs.publish_staging(load, w2, fresh_dir)
    assert [p.read_bytes() for p in final.glob("part-*.parquet")] == [b"fresh"] and not fresh_dir.exists()
    assert stale_dir != fresh_dir


def test_fenced_writes_refuse_a_foreign_owner(test_tenant):
    from backend.errors import AppError
    from forecasting_core.contract.issues import Issue
    tid = test_tenant["id"]
    (load_id,) = _pending(tid, 1)
    token = jobs.lease_next_load("w1")["lease_owner"]
    with pytest.raises(AppError) as exc:
        loads.transition(tid, load_id, "staging", fence="w1:not-the-token")
    assert exc.value.code == "contract_lease_lost" and _status(load_id) == "received"
    with pytest.raises(AppError):
        loads.add_issues(load_id, [Issue("contract.test.note", "info")], owner="w1:not-the-token")
    loads.add_issues(load_id, [Issue("contract.test.note", "info")], owner=token)
    assert loads.transition(tid, load_id, "staging", fence=token)["status"] == "staging"


# ── Fix round 1: text sniff limits, and a file load that was never staged ───

def test_a_csv_field_over_the_reader_limit_is_unreadable_not_a_crash(tmp_path):
    path = _csv(tmp_path / "in.csv", 'codigo,nota\nA,"' + "x" * 200_000 + '"\n')
    with pytest.raises(contract_stage.UnreadableFile):
        contract_stage.sniff(path)


def test_one_giant_line_is_refused_without_reading_it_whole(tmp_path):
    path = tmp_path / "one-line.csv"
    with open(path, "wb") as fh:
        fh.write(b"a," * (15 * MB))                                        # 30 MB with no newline
    tracemalloc.start()
    try:
        with pytest.raises(contract_stage.UnreadableFile):
            contract_stage.sniff(path)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 8 * MB


def test_preview_cells_and_columns_are_bounded(tmp_path):
    header = ",".join(f"c{i}" for i in range(300))
    row = ",".join(["y" * 1000] + ["1"] * 299)
    path = _csv(tmp_path / "wide.csv", header + "\n" + row + "\n")
    result = contract_stage.sniff(path)
    assert len(result.headers) == 200 and len(result.preview[0]) == 200
    assert len(result.preview[0]["c0"]) == 256


def test_a_file_load_with_no_staged_parts_is_never_read_as_zero_rows(test_tenant, tmp_path):
    from backend.errors import AppError
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    path = _csv(tmp_path / "in.csv", "name\nA\n")
    load = _file_load(tid, path, entity="suppliers")
    with pytest.raises(AppError) as exc:
        list(appliers._row_source(loads.get_load(tid, load["id"]))())
    assert exc.value.code == "contract_load_not_staged"
    _ready(tid, load["id"])
    appliers.request_apply(tid, load["id"], None)
    done = appliers.run_apply(tid, load["id"], None)
    assert (done["status"], done["error"]) == ("failed", "contract_load_not_staged")
    assert _suppliers(tid) == {}


def test_the_not_staged_error_is_in_every_language():
    text = (Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for code in ("contract_load_not_staged", "contract_load_retried"):
        assert len(__import__("re").findall(rf"['\"]errors\.{code}['\"]:", text)) == 3


# ── Fix round 1: one upload path ─────────────────────────────────────────────

def _chunked_multipart(filename: str, content: bytes, fields: dict | None = None):
    boundary = "stockai-test-boundary"
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (fields or {}).items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                 f"Content-Type: application/octet-stream\r\n\r\n".encode())
    parts.append(content)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    return {"content-type": f"multipart/form-data; boundary={boundary}"}, (p for p in parts)   # a generator: no Content-Length


def test_the_cap_is_the_smaller_of_the_plan_and_the_installation(test_tenant, monkeypatch):
    import backend.entitlements.service as entitlements
    from backend.config import settings
    tid = test_tenant["id"]
    monkeypatch.setattr(settings, "max_upload_size_mb", 200)
    monkeypatch.setattr(entitlements, "tenant_limits", lambda tenant: {"max_dataset_size_mb": 5})
    assert upload.size_cap_bytes(tid) == 5 * MB
    monkeypatch.setattr(settings, "max_upload_size_mb", 3)
    assert upload.size_cap_bytes(tid) == 3 * MB                         # the installation ceiling always applies
    monkeypatch.setattr(entitlements, "tenant_limits", lambda tenant: {"max_dataset_size_mb": None})
    assert upload.size_cap_bytes(tid) == 3 * MB


def test_the_route_has_one_upload_path():
    from backend.api.v1 import data_contract
    assert not hasattr(data_contract, "_store_upload") and not hasattr(data_contract, "_size_cap")


def test_a_chunked_multipart_past_the_cap_is_a_failed_load_with_no_file(client, analyst_headers, test_tenant, tmp_path, monkeypatch):
    tid = test_tenant["id"]
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 1000)
    headers, body = _chunked_multipart("big.csv", b"a,b\n" + b"1,2\n" * 2000, {"entity": "suppliers"})
    resp = client.post(f"{BASE}/loads", headers={**analyst_headers, **headers}, content=body)
    assert resp.status_code == 202, resp.text
    data = resp.json()["data"]
    assert data["status"] == "failed"
    row = query_one("SELECT status, error, file_path FROM data_loads WHERE id = %s", (data["load_id"],))
    assert (row["status"], row["error"], row["file_path"]) == ("failed", "contract.file.too_large", None)
    assert query_one("SELECT severity FROM data_load_issues WHERE load_id = %s", (data["load_id"],))["severity"] == "block"
    assert not list((tmp_path / tid / "loads" / data["load_id"]).glob("raw*"))


def test_multipart_content_length_is_checked_before_the_form_is_parsed(client, analyst_headers, test_tenant, monkeypatch):
    from starlette.requests import Request
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 200)

    async def never(self, *a, **k):
        raise AssertionError("the form was parsed")

    monkeypatch.setattr(Request, "form", never)
    resp = client.post(f"{BASE}/loads", headers=analyst_headers,
                       files={"file": ("p.csv", b"name\n" + b"A\n" * 500, "text/csv")}, data={"entity": "suppliers"})
    assert resp.status_code == 413 and resp.json()["error_code"] == "file_too_large"
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (test_tenant["id"],))["n"] == 0


def test_a_chunked_json_push_past_the_cap_is_a_failed_load(client, analyst_headers, test_tenant, monkeypatch):
    monkeypatch.setattr(upload, "size_cap_bytes", lambda tenant_id: 300)
    body = json.dumps({"entity": "suppliers", "rows": ROWS * 20}).encode()
    resp = client.post(f"{BASE}/loads?entity=suppliers&source_id=erp", headers={**analyst_headers, "content-type": "application/json"},
                       content=(body[i:i + 100] for i in range(0, len(body), 100)))
    assert resp.status_code == 202 and resp.json()["data"]["status"] == "failed"
    row = query_one("SELECT error, file_path FROM data_loads WHERE id = %s", (resp.json()["data"]["load_id"],))
    assert (row["error"], row["file_path"]) == ("contract.file.too_large", None)


def test_a_large_json_push_is_stored_raw_and_materialised_by_the_worker(client, analyst_headers, test_tenant, monkeypatch):
    from backend.api.v1 import data_contract
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    monkeypatch.setattr(data_contract, "_PUSH_INLINE_BYTES", 50)
    body = {"entity": "suppliers", "rows": ROWS}
    resp = client.post(f"{BASE}/loads?entity=suppliers&source_id=erp", headers=analyst_headers, json=body)
    assert resp.status_code == 202, resp.text
    load_id = resp.json()["data"]["load_id"]
    row = query_one("SELECT * FROM data_loads WHERE id = %s", (load_id,))
    assert Path(row["file_path"]).name == "raw.json" and row["status"] == "received" and row["source_id"] == "erp"
    assert json.loads(Path(row["file_path"]).read_bytes()) == body
    assert jobs.run_once("w1") is True
    row = query_one("SELECT * FROM data_loads WHERE id = %s", (load_id,))
    assert (row["status"], row["entity"], row["counts"]) == ("validated", "suppliers", {"rows_in": 5})
    assert Path(row["file_path"]).name == "raw.jsonl"
    assert len(Path(row["file_path"]).read_text(encoding="utf-8").splitlines()) == 5


def test_a_push_that_is_not_rows_is_unreadable(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = tmp_path / "raw.json"
    path.write_text(json.dumps({"entity": "suppliers", "rows": "nope"}))
    load = loads.create_load(tid, None, source_id="s", entity="suppliers", manifest={}, file_path=str(path))
    jobs.run_once("w1")
    row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load["id"],))
    assert (row["status"], row["error"]) == ("failed", "contract.file.unreadable")


def test_only_listed_file_types_are_stored(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    for name in ("evil.exe", "data.csv:stream", "noext"):
        up = UploadFile(file=__import__("io").BytesIO(b"a\n1\n"), filename=name)
        with pytest.raises(Exception) as exc:
            upload.stream_upload(tid, "load_x", up, cap_bytes=MB)
        assert getattr(exc.value, "code", "") == "contract_file_type_unsupported"
    resp = client.post(f"{BASE}/loads", headers=analyst_headers, files={"file": ("evil.exe", b"MZ", "application/octet-stream")})
    assert resp.status_code == 422 and resp.json()["error_code"] == "contract_file_type_unsupported"
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (tid,))["n"] == 0


def test_the_matched_twin_is_share_locked_while_the_no_changes_load_is_written(test_tenant, monkeypatch):
    import os
    import psycopg2
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    one = loads.create_load(tid, None, source_id="src", entity="suppliers", manifest={}, rows=ROWS)
    _ready(tid, one["id"])
    appliers.request_apply(tid, one["id"], None)
    appliers.run_apply(tid, one["id"], None)
    real, seen = loads._previous_applied, {}

    def spy(*args, **kwargs):
        found = real(*args, **kwargs)
        other = psycopg2.connect(os.environ["DATABASE_URL"])
        try:
            with other.cursor() as cur:
                cur.execute("SET lock_timeout = '300ms'")
                try:
                    cur.execute("SELECT id FROM data_loads WHERE id = %s FOR UPDATE", (found["id"],))
                    seen["blocked"] = False
                except psycopg2.errors.LockNotAvailable:
                    seen["blocked"] = True
        finally:
            other.rollback()
            other.close()
        return found

    monkeypatch.setattr(loads, "_previous_applied", spy)
    again = loads.create_load(tid, None, source_id="src", entity="suppliers", manifest={}, rows=ROWS)
    assert again["no_changes_of"] == one["id"] and seen == {"blocked": True}


# ── Fix round 2 ──────────────────────────────────────────────────────────────

def test_each_lease_has_its_own_token_and_an_old_one_is_fenced_out(test_tenant):
    from backend.errors import AppError
    tid = test_tenant["id"]
    (load_id,) = _pending(tid, 1)
    first = jobs.lease_next_load("w1")
    _expire(load_id)
    second = jobs.lease_next_load("w1")                                   # the very same worker id
    old, new = first["lease_owner"], second["lease_owner"]
    assert old != new and old.startswith("w1:") and new.startswith("w1:")
    assert jobs.renew_lease(load_id, old) is False and jobs.renew_lease(load_id, new) is True
    with pytest.raises(AppError) as exc:
        loads.transition(tid, load_id, "staging", fence=old)
    assert exc.value.code == "contract_lease_lost"
    assert not hasattr(jobs, "reclaim_own_leases")                        # nothing is ever reclaimed by a name


def test_publishing_staging_moves_the_old_parts_aside_atomically(test_tenant, tmp_path, monkeypatch):
    import sys
    from backend.errors import AppError
    from backend.storage import paths
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "codigo\nA\n")
    load = _file_load(tid, path, entity="suppliers")
    token = jobs.lease_next_load("w1")["lease_owner"]
    final = paths.load_staging_dir(tid, load["id"])
    first = jobs.staging_workdir(load, token)
    (first / "part-0001.parquet").write_bytes(b"old")
    jobs.publish_staging(load, token, first)
    held = open(final / "part-0001.parquet", "rb")                         # something still has the old part open
    monkeypatch.setattr(jobs, "_PUBLISH_RETRY_SECONDS", 0.01)
    second = jobs.staging_workdir(load, token)
    (second / "part-0001.parquet").write_bytes(b"new")
    try:
        if sys.platform == "win32":
            with pytest.raises(AppError) as exc:                           # a directory with an open file cannot be renamed
                jobs.publish_staging(load, token, second)
            assert exc.value.code == "contract_staging_busy"
            assert (final / "part-0001.parquet").read_bytes() == b"old" and not second.exists()
        else:
            jobs.publish_staging(load, token, second)
            assert (final / "part-0001.parquet").read_bytes() == b"new"
    finally:
        held.close()
    if sys.platform == "win32":
        third = jobs.staging_workdir(load, token)
        (third / "part-0001.parquet").write_bytes(b"new")
        jobs.publish_staging(load, token, third)
        assert [p.read_bytes() for p in final.glob("part-*")] == [b"new"]
    assert not list(final.parent.glob("staging.old-*")) and not list(final.parent.glob("staging.tmp-*"))


def test_orphaned_scratch_and_aside_folders_are_swept_at_start(test_tenant, tmp_path):
    import os
    from backend.storage import paths
    tid = test_tenant["id"]
    base = paths.load_dir(tid, "load_sweep")
    stale = [base / "staging.tmp-w1-0", base / "staging.old-abc"]
    fresh = base / "staging.tmp-w2-0"
    keep = base / "staging"
    for folder in (*stale, fresh, keep):
        folder.mkdir(parents=True)
        (folder / "part-0001.parquet").write_bytes(b"x")
    old = time.time() - jobs.LEASE_SECONDS - 60
    for folder in stale:
        os.utime(folder, (old, old))
    assert jobs.sweep_orphan_staging() == 2
    assert [f.exists() for f in stale] == [False, False] and fresh.exists() and keep.exists()


def _sst_workbook(path: Path, n_strings: int, referenced: list[int]) -> Path:
    import zipfile
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    cells = "".join(f'<c r="{"ABCDEFGH"[i]}1" t="s"><v>{ix}</v></c>' for i, ix in enumerate(referenced))
    row2 = "".join(f'<c r="{"ABCDEFGH"[i]}2" t="s"><v>{ix}</v></c>' for i, ix in enumerate(referenced))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="datos" sheetId="1" r:id="rId1"/></sheets></workbook>')
        zf.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="x" Target="worksheets/s.xml"/></Relationships>')
        zf.writestr("xl/worksheets/s.xml", f'<worksheet xmlns="{main}"><sheetData><row r="1">{cells}</row><row r="2">{row2}</row></sheetData></worksheet>')
        with zf.open("xl/sharedStrings.xml", "w") as out:
            out.write(f'<?xml version="1.0"?><sst xmlns="{main}">'.encode())
            for start in range(0, n_strings, 10_000):
                out.write("".join(f"<si><t>string-{i}-padding-padding</t></si>" for i in range(start, min(start + 10_000, n_strings))).encode())
            out.write(b"</sst>")
    return path


def test_resolving_a_late_shared_string_keeps_memory_flat(tmp_path):
    path = _sst_workbook(tmp_path / "late.xlsx", 400_000, [0, 399_999])
    tracemalloc.start()
    try:
        result = contract_stage.sniff(path)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert result.headers == ["string-0-padding-padding", "string-399999-padding-padding"]
    assert result.rows_previewed == 1
    assert peak < 64 * MB


def test_blank_rows_are_not_scanned_without_bound(tmp_path, monkeypatch):
    import zipfile
    path = _prefixed_xlsx(tmp_path / "x.xlsx", [["codigo"], ["A"]])
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    blanks = "".join(f'<x:row r="{i}"/>' for i in range(1, 31))
    sheet = parts["xl/worksheets/s1.xml"].decode().replace("<x:sheetData>", f"<x:sheetData>{blanks}")
    parts["xl/worksheets/s1.xml"] = sheet.encode()
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    monkeypatch.setattr(contract_stage, "_MAX_SCANNED_ROWS", 10)
    assert contract_stage.sniff(path).headers == []                       # the budget ran out inside the blank rows
    monkeypatch.setattr(contract_stage, "_MAX_SCANNED_ROWS", 1000)
    assert contract_stage.sniff(path).headers == ["codigo"]


def test_workbook_xml_and_its_rels_are_capped(tmp_path, monkeypatch):
    path = _prefixed_xlsx(tmp_path / "x.xlsx", [["codigo"], ["A"]])
    monkeypatch.setattr(contract_stage, "_SMALL_PART_BYTES", 10)
    with pytest.raises(contract_stage.FileOverLimit):
        contract_stage.sniff(path)


def test_the_oversized_file_cleanup_is_fenced(test_tenant, tmp_path):
    tid = test_tenant["id"]
    path = _csv(tmp_path / "in.csv", "a;b\n1;2\n")
    load = _file_load(tid, path, entity="suppliers")
    kept = Path(query_one("SELECT file_path FROM data_loads WHERE id = %s", (load["id"],))["file_path"])
    token = jobs.lease_next_load("w1")["lease_owner"]
    assert jobs._discard_file(loads.get_load(tid, load["id"]), "someone-else") is False
    assert kept.exists() and query_one("SELECT file_path FROM data_loads WHERE id = %s", (load["id"],))["file_path"]
    assert jobs._discard_file(loads.get_load(tid, load["id"]), token) is True
    assert not kept.exists() and query_one("SELECT file_path FROM data_loads WHERE id = %s", (load["id"],))["file_path"] is None


def test_an_apply_stuck_behind_a_lock_for_hours_is_eventually_given_up(test_tenant):
    import os
    import psycopg2
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    (load_id,) = _pending(tid, 1)
    _ready(tid, load_id)
    appliers.request_apply(tid, load_id, None)
    execute("UPDATE data_loads SET updated_at = NOW() - interval '3 hours' WHERE id = %s", (load_id,))
    other = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with other.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(hashtext(%s))", (f"contract_apply:{tid}:suppliers",))
        for _ in range(6):
            jobs.run_once("w1")
            _expire(load_id)
    finally:
        other.close()
    row = query_one("SELECT status, error FROM data_loads WHERE id = %s", (load_id,))
    assert (row["status"], row["error"]) == ("failed", "contract_load_retried")


def _push_headers(analyst_headers, **extra):
    return {**analyst_headers, **extra}


def test_a_large_push_must_carry_its_envelope_in_the_query(client, analyst_headers, test_tenant, monkeypatch):
    from backend.api.v1 import data_contract
    tid = test_tenant["id"]
    monkeypatch.setattr(data_contract, "_PUSH_INLINE_BYTES", 50)
    body = {"entity": "suppliers", "rows": ROWS}
    for query_string in ("", "?entity=suppliers", "?source_id=erp"):
        resp = client.post(f"{BASE}/loads{query_string}", headers=analyst_headers, json=body)
        assert resp.status_code == 422 and resp.json()["error_code"] == "contract.push.envelope_in_query"
    bad = client.post(f"{BASE}/loads?entity=nope&source_id=erp", headers=analyst_headers, json=body)
    assert bad.status_code == 422 and bad.json()["error_code"] == "contract_entity_unknown"
    v3 = client.post(f"{BASE}/loads?entity=suppliers&source_id=erp", json=body,
                     headers={**analyst_headers, "X-Contract-Manifest": json.dumps({"contract_version": "3.0"})})
    assert v3.status_code == 422 and v3.json()["error_code"] == "contract_manifest_invalid"
    assert query_one("SELECT COUNT(*) AS n FROM data_loads WHERE tenant_id = %s", (tid,))["n"] == 0
    ok = client.post(f"{BASE}/loads?entity=suppliers&source_id=erp", json=body, headers={
        **analyst_headers, "X-Contract-Manifest": json.dumps({"mode": "master_upsert", "scope": {"locations": ["A"]}})})
    assert ok.status_code == 202, ok.text
    row = query_one("SELECT mode, scope, entity, source_id FROM data_loads WHERE id = %s", (ok.json()["data"]["load_id"],))
    assert row == {"mode": "master_upsert", "scope": {"locations": ["A"]}, "entity": "suppliers", "source_id": "erp"}


def test_a_large_push_and_a_small_one_of_the_same_rows_are_the_same_load(client, analyst_headers, test_tenant, monkeypatch):
    from backend.api.v1 import data_contract
    tid = test_tenant["id"]
    register_applier(SupplierApplier())
    small = client.post(f"{BASE}/loads?source_id=erp", headers=analyst_headers, json={"entity": "suppliers", "rows": ROWS})
    first = small.json()["data"]["load_id"]
    assert small.status_code == 202
    jobs.run_once("w1")
    loads.transition(tid, first, "ready")
    appliers.request_apply(tid, first, None)
    jobs.run_once("w1")
    assert _status(first) == "applied"
    monkeypatch.setattr(data_contract, "_PUSH_INLINE_BYTES", 50)
    reordered = [dict(reversed(list(r.items()))) for r in ROWS]
    big = client.post(f"{BASE}/loads?entity=suppliers&source_id=erp", headers=analyst_headers, json={"rows": reordered})
    assert big.status_code == 202, big.text
    second = big.json()["data"]["load_id"]
    assert jobs.run_once("w1") is True
    row = query_one("SELECT status, no_changes_of, file_sha256 FROM data_loads WHERE id = %s", (second,))
    assert (row["status"], row["no_changes_of"]) == ("applied", first)
    assert row["file_sha256"] == query_one("SELECT file_sha256 FROM data_loads WHERE id = %s", (first,))["file_sha256"]
    assert [i["code"] for i in query("SELECT code FROM data_load_issues WHERE load_id = %s", (second,))] == ["contract.load.no_changes"]


def test_the_envelope_error_is_in_every_language():
    text = (Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for code in ("contract.push.envelope_in_query", "contract_staging_busy"):
        assert len(__import__("re").findall(rf"['\"]errors\.{code}['\"]:", text)) == 3
