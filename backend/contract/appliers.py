"""Writing a validated load into the business tables, and taking it back.

An entity plugs in by adding `backend/contract/apply_<entity>.py` that calls `register_applier`;
this module imports every such file the first time an applier is asked for, so no shared file
needs editing.

`run_apply` and `run_undo` run in the worker, never in a request. The API only calls
`request_apply` / `request_undo`, which move the load to `applying` / `undoing` and return.

Chunks: an applier writes in chunks of at most `CHUNK_ROWS` rows and calls `ctx.commit_chunk()`
between them. Every row it changes is recorded with `record_change(s)` (before and after image) on
the same connection, so a chunk and its before-images commit together. If anything raises, the
chunks already committed are put back from their before-images, in reverse order, and the load
becomes `failed`: nothing stays half applied.

Locking: `run_apply` / `run_undo` hold one session-level advisory lock per (tenant, entity) on a
dedicated connection for their whole duration (chunk commits do not release it), and release it
in `finally`. `request_apply` / `request_undo` take the same key as a short transaction lock, so
they refuse (409 `contract_load_busy`) while a worker is writing.

Performance note (Tasks 6/7): restoring before-images is row by row. Batch it per table before
multi-million-row masters go through undo.
"""
from __future__ import annotations

import importlib
import json
import logging
import math
import pkgutil
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Protocol

import psycopg2.extras
from psycopg2 import sql

from forecasting_core.contract.issues import Issue

import backend.contract as _pkg
from backend.contract import loads
from backend.db.connection import _json, dedicated_conn, execute, get_conn, query, query_one, transaction
from backend.errors import AppError
from backend.storage import paths

log = logging.getLogger(__name__)

CHUNK_ROWS = 50_000
UNDO_WINDOW_DAYS = 30
_RESTORE_BATCH = 5_000


@dataclass
class StagedRow:
    line: int
    values: dict[str, Any]


@dataclass
class ApplyContext:
    tenant_id: str
    user_id: Optional[str]
    load: dict
    rows: Callable[[], Iterator[StagedRow]]
    answers: dict
    profiles: tuple[str, ...]
    conn: Any
    chunk: int = 0

    def commit_chunk(self) -> None:
        """End the current chunk: commit it with its before-images and start the next one.
        The entity lock is a session lock held by `run_apply`, so it is not touched here."""
        self.conn.commit()
        self.chunk += 1


@dataclass
class ApplyCounts:
    rows_in: int = 0
    rows_applied: int = 0
    rows_merged: int = 0
    rows_rejected: int = 0
    rows_filtered: int = 0

    def check_invariant(self) -> None:
        accounted = self.rows_applied + self.rows_merged + self.rows_rejected + self.rows_filtered
        if self.rows_in != accounted:
            raise AppError("contract_counts_invariant",
                           "The rows read do not add up to the rows applied, merged, rejected and filtered.",
                           status_code=500, params={"rows_in": self.rows_in, "accounted": accounted})


@dataclass
class DiffSummary:
    new: int = 0
    updated: int = 0
    unchanged: int = 0
    deactivated: int = 0
    zeroed: int = 0
    closed: int = 0
    buckets_replaced: int = 0
    top_changed_fields: dict[str, int] = field(default_factory=dict)
    money_delta: Optional[float] = None
    assumptions_removed: dict[str, int] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)


class EntityApplier(Protocol):
    entity: str

    def preview(self, ctx: ApplyContext) -> DiffSummary: ...

    def apply(self, ctx: ApplyContext) -> ApplyCounts: ...


# ── Registry ─────────────────────────────────────────────────────────────────

_APPLIERS: dict[str, EntityApplier] = {}
_discovered = False


def register_applier(applier: EntityApplier) -> None:
    _APPLIERS[applier.entity] = applier


def unregister_applier(entity: str) -> None:
    _APPLIERS.pop(entity, None)


def _discover() -> None:
    global _discovered
    if _discovered:
        return
    _discovered = True
    for info in pkgutil.iter_modules(_pkg.__path__):
        if info.name.startswith("apply_"):
            importlib.import_module(f"{_pkg.__name__}.{info.name}")


def get_applier(entity: Optional[str]) -> Optional[EntityApplier]:
    _discover()
    return _APPLIERS.get(entity) if entity else None


def listable_entities(tenant_id: str) -> list[str]:
    """Entities a load can be applied for. Task 47 narrows this to the tenant's enabled modules."""
    _discover()
    return sorted(_APPLIERS)


def require_applier(entity: Optional[str]) -> EntityApplier:
    applier = get_applier(entity)
    if applier is None:
        raise AppError("contract_entity_not_supported",
                       "Loading this kind of data is not supported yet.",
                       status_code=422, params={"entity": entity})
    return applier


# ── Locking ──────────────────────────────────────────────────────────────────

def _lock_key(tenant_id: str, entity: Optional[str]) -> str:
    return f"contract_apply:{tenant_id}:{entity}"


def _try_lock(conn, key: str) -> bool:
    row = query_one("SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS ok", (key,), conn=conn)
    return bool(row and row["ok"])


@contextmanager
def _entity_lock(key: str):
    """Hold the entity's advisory lock on a dedicated connection until the block ends.
    Yields False (and holds nothing) when somebody else has it. Releasing never raises: a failed
    unlock closes the connection, which frees the lock server-side."""
    with dedicated_conn() as conn:
        got = False
        try:
            got = bool(query_one("SELECT pg_try_advisory_lock(hashtext(%s)) AS ok", (key,), conn=conn)["ok"])
            conn.commit()
            yield got
        finally:
            if got:
                try:
                    query_one("SELECT pg_advisory_unlock(hashtext(%s))", (key,), conn=conn)
                    conn.commit()
                except Exception:  # noqa: BLE001 - never hand a connection that may hold the lock back to the pool
                    log.exception("could not release the entity lock %s; closing its connection", key)
                    try:
                        conn.close()
                    except Exception:  # noqa: BLE001
                        pass


def _busy(entity: Optional[str]) -> AppError:
    return AppError("contract_load_busy", "Another load of this data is being written. Try again in a moment.",
                    status_code=409, params={"entity": entity})


# ── Before-images ────────────────────────────────────────────────────────────

@lru_cache(maxsize=256)
def _columns_cached(table: str) -> tuple[tuple[str, bool, bool], ...]:
    rows = query(
        """SELECT column_name, is_generated, identity_generation FROM information_schema.columns
           WHERE table_schema = current_schema() AND table_name = %s ORDER BY ordinal_position""", (table,))
    return tuple((r["column_name"], r["is_generated"] == "ALWAYS", r["identity_generation"] == "ALWAYS")
                 for r in rows)


def _table_columns(table: str) -> tuple[tuple[str, bool, bool], ...]:
    """(name, generated, identity-always) of each column. Empty (and not cached) for an unknown table."""
    cols = _columns_cached(table)
    if not cols:
        _columns_cached.cache_clear()
    return cols


def fetch_row(conn, table: str, row_key: dict) -> Optional[dict]:
    """The current row of `table` identified by `row_key`, as a JSON-able dict (None if absent).
    Appliers call this to build the `before` of `record_change`."""
    where = sql.SQL(" AND ").join(
        sql.SQL("{} = %s").format(sql.Identifier(k)) for k in row_key)
    stmt = sql.SQL("SELECT to_jsonb(t) AS r FROM {} t WHERE ").format(sql.Identifier(table)) + where
    with conn.cursor() as cur:
        cur.execute(stmt, tuple(row_key.values()))
        row = cur.fetchone()
    return dict(row["r"]) if row else None


def record_change(ctx: ApplyContext, table: str, row_key: dict, before: Optional[dict], after: Optional[dict]) -> None:
    """Remember one row's before and after image. `row_key` must identify the row on its own and,
    when the table has a `tenant_id` column, must carry the load's tenant; `before=None` means the
    load inserted the row."""
    record_changes(ctx, [(table, row_key, before, after)])


def record_changes(ctx: ApplyContext, items: list[tuple[str, dict, Optional[dict], Optional[dict]]]) -> None:
    if not items:
        return
    for table, row_key, _, _ in items:
        if any(name == "tenant_id" for name, _g, _i in _table_columns(table)) \
                and row_key.get("tenant_id") != ctx.tenant_id:
            raise ValueError(f"the row_key for {table} must carry this load's tenant_id")
    with ctx.conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            "INSERT INTO data_load_changes (load_id, tenant_id, table_name, row_key, before, after, chunk) VALUES %s",
            [(ctx.load["id"], ctx.tenant_id, t, _json(k), _json(b) if b is not None else None,
              _json(a) if a is not None else None, ctx.chunk) for t, k, b, a in items],
            page_size=1000,
        )


def _key_match(row_key: dict) -> sql.Composable:
    return sql.SQL(" AND ").join(
        sql.SQL("t.{c} = k.{c}").format(c=sql.Identifier(k)) for k in row_key)


def _restore_one(conn, table: str, row_key: dict, before: Optional[dict]) -> None:
    """Put one row back. The row is found by `row_key`; generated columns are never written and
    GENERATED ALWAYS identity values only when the row has to be inserted again."""
    ident = sql.Identifier(table)
    key_json = json.dumps(row_key)
    with conn.cursor() as cur:
        if before is None:
            cur.execute(
                sql.SQL("DELETE FROM {} t USING jsonb_populate_record(NULL::{}, %s::jsonb) k WHERE ").format(ident, ident)
                + _key_match(row_key), (key_json,))
            return
        meta = {name: (generated, identity) for name, generated, identity in _table_columns(table)}
        known = [c for c in before if not meta or c in meta]
        updatable = [c for c in known if not (meta.get(c, (False, False))[0] or meta.get(c, (False, False))[1])]
        insertable = [c for c in known if not meta.get(c, (False, False))[0]]
        before_json = json.dumps(before)
        if updatable:
            assignments = sql.SQL(", ").join(sql.SQL("{c} = r.{c}").format(c=sql.Identifier(c)) for c in updatable)
            cur.execute(
                sql.SQL("UPDATE {} t SET ").format(ident) + assignments
                + sql.SQL(" FROM jsonb_populate_record(NULL::{}, %s::jsonb) r, "
                          "jsonb_populate_record(NULL::{}, %s::jsonb) k WHERE ").format(ident, ident)
                + _key_match(row_key), (before_json, key_json))
            found = cur.rowcount > 0
        else:
            cur.execute(sql.SQL("SELECT 1 FROM {} t, jsonb_populate_record(NULL::{}, %s::jsonb) k WHERE ")
                        .format(ident, ident) + _key_match(row_key), (key_json,))
            found = cur.fetchone() is not None
        if not found:
            cols = sql.SQL(", ").join(sql.Identifier(c) for c in insertable)
            cur.execute(
                sql.SQL("INSERT INTO {} ({}) OVERRIDING SYSTEM VALUE SELECT {} FROM jsonb_populate_record(NULL::{}, %s::jsonb)")
                .format(ident, cols, cols, ident), (before_json,))


def restore_load(conn, load_id: str, *, detect_drift: bool = False) -> tuple[int, int]:
    """Put back every row the load changed, newest change first. Returns (restored, drifted): a
    row has drifted when it no longer equals the image the load left (someone edited it since).
    Drift is only counted with `detect_drift`, and never stops the restore."""
    restored = drifted = 0
    cursor = None
    while True:
        rows = query(
            """SELECT id, table_name, row_key, before, after FROM data_load_changes
               WHERE load_id = %s AND (%s::bigint IS NULL OR id < %s)
               ORDER BY id DESC LIMIT %s""",
            (load_id, cursor, cursor, _RESTORE_BATCH), conn=conn)
        if not rows:
            return restored, drifted
        for r in rows:
            if detect_drift and fetch_row(conn, r["table_name"], r["row_key"]) != r["after"]:
                drifted += 1
            _restore_one(conn, r["table_name"], r["row_key"], r["before"])
        restored += len(rows)
        cursor = rows[-1]["id"]


# ── Rows ─────────────────────────────────────────────────────────────────────

def _jsonl_rows(path: str) -> Iterator[StagedRow]:
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            if line.strip():
                yield StagedRow(line=n, values=json.loads(line))


def _staged_rows(staging_dir: Path) -> Iterator[StagedRow]:
    from backend.dataframes.contract_stage import iter_staged_rows
    for line, values in iter_staged_rows(staging_dir):
        yield StagedRow(line=line, values=values)


def _row_source(load: dict) -> Callable[[], Iterator[StagedRow]]:
    """The rows an applier reads: the staged parquet parts of a file load, else the `raw.jsonl` of a
    pushed one. Each call of the returned function starts a fresh pass."""
    from backend.dataframes.contract_stage import staged_parts
    staging = paths.load_staging_dir(load["tenant_id"], load["id"])
    if staged_parts(staging):
        return lambda: _staged_rows(staging)
    path = load.get("file_path")
    if path and str(path).endswith(".jsonl") and Path(path).exists():
        return lambda: _jsonl_rows(path)
    if path:
        return _not_staged(load["id"])
    return lambda: iter(())


def _not_staged(load_id: str) -> Callable[[], Iterator[StagedRow]]:
    """A file load has no rows of its own until staging wrote them: reading it before then must fail
    loudly, never apply zero rows and call it done."""
    def rows() -> Iterator[StagedRow]:
        raise AppError("contract_load_not_staged", "The file of this load has not been staged yet.",
                       status_code=409, params={"load_id": load_id})
        yield  # pragma: no cover - makes this a generator, so the error surfaces on the first read
    return rows


def _tenant_profiles(tenant_id: str) -> tuple[str, ...]:
    row = query_one("SELECT settings FROM tenants WHERE id = %s", (tenant_id,))
    profile = ((row or {}).get("settings") or {}).get("business_profile") or []
    return tuple(profile) if isinstance(profile, (list, tuple)) else (str(profile),)


def _context(load: dict, user_id: Optional[str], conn) -> ApplyContext:
    return ApplyContext(
        tenant_id=load["tenant_id"], user_id=user_id, load=load, rows=_row_source(load),
        answers=load.get("answers") or {}, profiles=_tenant_profiles(load["tenant_id"]),
        conn=conn)


def preview_load(tenant_id: str, load: dict) -> Optional[DiffSummary]:
    """What applying the load would change, or None when its entity has no applier."""
    applier = get_applier(load.get("entity"))
    if applier is None:
        return None
    with get_conn() as conn:
        return applier.preview(_context(load, None, conn))


def stored_preview(tenant_id: str, load: dict) -> Optional[dict]:
    """The load's preview diff, computed once and kept on the load (cleared when it is staged
    again), so polling a load never re-runs the applier."""
    if load["status"] not in ("validated", "awaiting_answers", "ready"):
        return None
    if load.get("preview") is not None:
        return load["preview"]
    diff = preview_load(tenant_id, load)
    if diff is None:
        return None
    data = asdict(diff)
    if data["money_delta"] is not None and not math.isfinite(data["money_delta"]):
        data["money_delta"] = None
    execute("UPDATE data_loads SET preview = %s WHERE tenant_id = %s AND id = %s "
            "AND status IN ('validated', 'awaiting_answers', 'ready')",
            (_json(data), tenant_id, load["id"]))
    return data


# ── Requesting ───────────────────────────────────────────────────────────────

def _must_exist(tenant_id: str, load_id: str) -> dict:
    load = loads.get_load(tenant_id, load_id)
    if load is None:
        raise loads._not_found(load_id)
    return load


def _claim(tenant_id: str, load: dict, to_status: str) -> dict:
    """Move `load` to applying / undoing unless another load of the same entity is being written
    or holds the entity lock. For an undo, the eligibility check runs here, under the lock, in
    the same transaction as the move. State is untouched when it refuses."""
    entity = load.get("entity")
    with transaction() as conn:
        if not _try_lock(conn, _lock_key(tenant_id, entity)):
            raise _busy(entity)
        other = query_one(
            """SELECT id FROM data_loads
               WHERE tenant_id = %s AND entity = %s AND status IN ('applying', 'undoing') AND id <> %s""",
            (tenant_id, entity, load["id"]), conn=conn)
        if other:
            raise _busy(entity)
        if to_status == "undoing":
            fresh = loads._clean(query_one("SELECT * FROM data_loads WHERE tenant_id = %s AND id = %s",
                                           (tenant_id, load["id"]), conn=conn))
            if fresh and fresh["status"] == "applied":
                _check_undoable(tenant_id, fresh, conn)
        return loads.transition(tenant_id, load["id"], to_status, conn=conn,
                                lease_owner=None, lease_until=None, error=None)


def request_apply(tenant_id: str, load_id: str, user_id: Optional[str]) -> dict:
    """`ready -> applying`. The worker does the writing."""
    load = _must_exist(tenant_id, load_id)
    require_applier(load.get("entity"))
    return _claim(tenant_id, load, "applying")


def request_undo(tenant_id: str, load_id: str, user_id: Optional[str]) -> dict:
    """`applied -> undoing`, if the load is the last one applied for its source and entity, is at
    most 30 days old and no later load changed the same rows."""
    load = _must_exist(tenant_id, load_id)
    require_applier(load.get("entity"))
    if load["status"] != "applied":
        raise AppError("contract_bad_transition", f"A load that is {load['status']} cannot become undoing.",
                       status_code=409, params={"from": load["status"], "to": "undoing", "load_id": load_id})
    return _claim(tenant_id, load, "undoing")


def _check_undoable(tenant_id: str, load: dict, conn=None) -> None:
    later = query_one(
        """SELECT l2.id FROM data_loads l2
           WHERE l2.tenant_id = %s AND l2.entity = %s AND l2.status = 'applied' AND l2.id <> %s
             AND l2.applied_at > (SELECT applied_at FROM data_loads WHERE id = %s)
             AND EXISTS (SELECT 1 FROM data_load_changes c2 JOIN data_load_changes c1
                           ON c1.tenant_id = c2.tenant_id AND c1.table_name = c2.table_name AND c1.row_key = c2.row_key
                         WHERE c2.load_id = l2.id AND c1.load_id = %s)
           ORDER BY l2.applied_at LIMIT 1""",
        (tenant_id, load["entity"], load["id"], load["id"], load["id"]), conn=conn)
    if later:
        raise AppError("contract_undo_superseded", "A later load changed the same rows.",
                       status_code=409, params={"load_id": load["id"], "later_load_id": later["id"]})
    if load.get("no_changes_of"):
        raise AppError("contract_undo_no_changes", "This load changed nothing, so there is nothing to undo.",
                       status_code=409, params={"load_id": load["id"], "previous_load_id": load["no_changes_of"]})
    newer = query_one(
        """SELECT id FROM data_loads
           WHERE tenant_id = %s AND source_id = %s AND entity = %s AND status = 'applied'
             AND no_changes_of IS NULL AND id <> %s
             AND applied_at > (SELECT applied_at FROM data_loads WHERE id = %s)
           ORDER BY applied_at DESC LIMIT 1""",
        (tenant_id, load["source_id"], load["entity"], load["id"], load["id"]), conn=conn)
    if newer:
        raise AppError("contract_undo_not_last", "Only the last load of this source can be undone.",
                       status_code=409, params={"load_id": load["id"], "later_load_id": newer["id"]})
    old = query_one(
        "SELECT 1 AS old FROM data_loads WHERE id = %s AND applied_at < NOW() - make_interval(days => %s)",
        (load["id"], UNDO_WINDOW_DAYS), conn=conn)
    if old:
        raise AppError("contract_undo_expired", f"Loads can be undone for {UNDO_WINDOW_DAYS} days.",
                       status_code=409, params={"load_id": load["id"], "days": UNDO_WINDOW_DAYS})


# ── Running (worker) ─────────────────────────────────────────────────────────

def _error_code(exc: BaseException) -> str:
    """The only thing about a failure that is stored on the load (and so reaches the API): a code.
    The exception text and traceback go to the log."""
    return exc.code if isinstance(exc, AppError) else "internal_error"


def _record(tenant_id: str, user_id: Optional[str], action: str, load: dict, rows: Optional[int]) -> None:
    from backend.activity.events import record_event
    record_event(tenant_id, user_id or "system", action, resource=load["id"],
                 details={"entity": load.get("entity"), "rows": rows})


def _fail(tenant_id: str, load_id: str, exc: BaseException, *, from_status: str = "applying",
          to_status: str = "failed", restore: bool = False) -> dict:
    """End a run that raised. The status moves first, compare-and-set from `from_status`; before-images
    are put back in that same transaction, and only if this call is the one that moved it, so a run that
    lost a race can never undo a load another worker applied."""
    log.error("load %s failed: %s", load_id, exc, exc_info=exc)

    def move(conn, error: str) -> Optional[dict]:
        return query_one(
            """UPDATE data_loads SET status = %s, error = %s, updated_at = NOW()
               WHERE tenant_id = %s AND id = %s AND status = %s RETURNING *""",
            (to_status, error, tenant_id, load_id, from_status), conn=conn)

    try:
        with transaction() as conn:
            row = move(conn, _error_code(exc))
            if row is None:
                return loads.get_load(tenant_id, load_id)
            if restore:
                restore_load(conn, load_id)
            return loads._clean(row)
    except Exception:  # noqa: BLE001 - the load must still leave `applying`
        log.exception("load %s: %s", load_id, "restoring its before-images failed" if restore
                      else "moving it to its end status failed")
        with transaction() as conn:
            row = move(conn, "contract_restore_failed" if restore else _error_code(exc))
        return loads._clean(row) if row else loads.get_load(tenant_id, load_id)


def _lock_row(conn, tenant_id: str, load_id: str) -> Optional[dict]:
    """Read the load again and let go of the row at once. The entity's session lock is what keeps
    two runs apart, so the row lock is only taken to read a settled status (`FOR NO KEY UPDATE` does
    not block an issue insert's key-share), and it is not held through the run: the worker's lease
    heartbeat updates this row from another connection while the run is writing."""
    row = loads._clean(query_one(
        "SELECT * FROM data_loads WHERE tenant_id = %s AND id = %s FOR NO KEY UPDATE",
        (tenant_id, load_id), conn=conn))
    conn.commit()
    return row


def run_apply(tenant_id: str, load_id: str, user_id: Optional[str]) -> dict:
    """Write an `applying` load. If the entity lock is not free the load stays `applying` for the
    next lease. Once the lock is held the status is read again under a row lock: a load some other
    worker already finished is returned untouched. Any failure puts back what was written and ends
    as `failed`."""
    load = _must_exist(tenant_id, load_id)
    if load["status"] != "applying":
        return load
    with _entity_lock(_lock_key(tenant_id, load["entity"])) as got:
        if not got:
            return load
        try:
            with get_conn() as conn:
                row = _lock_row(conn, tenant_id, load_id)
                if row is None or row["status"] != "applying":
                    return row or load
                applier = require_applier(row.get("entity"))
                counts = applier.apply(_context(row, user_id, conn))
                counts.check_invariant()
                done = loads.transition(tenant_id, load_id, "applied", conn=conn, counts=asdict(counts))
        except Exception as exc:  # noqa: BLE001
            return _fail(tenant_id, load_id, exc, restore=True)
    _record(tenant_id, user_id, "data_load.applied", done, counts.rows_applied + counts.rows_merged)
    return done


def run_undo(tenant_id: str, load_id: str, user_id: Optional[str]) -> dict:
    """Put back every row an `undoing` load changed, all or nothing, after checking again, under the
    lock, that it can still be undone. A failure returns the load to `applied` (its data is still
    live) with the error code set, and the undo can be asked for again."""
    load = _must_exist(tenant_id, load_id)
    if load["status"] != "undoing":
        return load
    with _entity_lock(_lock_key(tenant_id, load["entity"])) as got:
        if not got:
            return load
        try:
            with get_conn() as conn:
                row = _lock_row(conn, tenant_id, load_id)
                if row is None or row["status"] != "undoing":
                    return row or load
                _check_undoable(tenant_id, row, conn)
                restored, drifted = restore_load(conn, load_id, detect_drift=True)
                counts = {**(row.get("counts") or {}), "undo": {"restored": restored, "drifted": drifted}}
                done = loads.transition(tenant_id, load_id, "undone", conn=conn, counts=counts)
        except Exception as exc:  # noqa: BLE001
            return _fail(tenant_id, load_id, exc, from_status="undoing", to_status="applied")
    _record(tenant_id, user_id, "data_load.undone", done, restored)
    return done
