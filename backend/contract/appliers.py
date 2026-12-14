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
"""
from __future__ import annotations

import importlib
import json
import logging
import pkgutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Protocol

import psycopg2.extras
from psycopg2 import sql

from forecasting_core.contract.issues import Issue

import backend.contract as _pkg
from backend.contract import loads
from backend.db.connection import _json, get_conn, query, query_one, transaction
from backend.errors import AppError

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
    lock_key: str = ""
    chunk: int = 0

    def commit_chunk(self) -> None:
        """End the current chunk: commit it with its before-images and start the next one.
        The entity lock is a transaction lock, so it is taken again for the new transaction."""
        self.conn.commit()
        self.chunk += 1
        if self.lock_key and not _try_lock(self.conn, self.lock_key):
            raise _busy(self.load.get("entity"))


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


def _busy(entity: Optional[str]) -> AppError:
    return AppError("contract_load_busy", "Another load of this data is being written. Try again in a moment.",
                    status_code=409, params={"entity": entity})


# ── Before-images ────────────────────────────────────────────────────────────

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
    """Remember one row's before and after image. `row_key` must identify the row on its own
    (include `tenant_id` when the table has one); `before=None` means the load inserted it."""
    record_changes(ctx, [(table, row_key, before, after)])


def record_changes(ctx: ApplyContext, items: list[tuple[str, dict, Optional[dict], Optional[dict]]]) -> None:
    if not items:
        return
    with ctx.conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            "INSERT INTO data_load_changes (load_id, tenant_id, table_name, row_key, before, after, chunk) VALUES %s",
            [(ctx.load["id"], ctx.tenant_id, t, _json(k), _json(b) if b is not None else None,
              _json(a) if a is not None else None, ctx.chunk) for t, k, b, a in items],
            page_size=1000,
        )


def _key_match(table: str, row_key: dict) -> sql.Composable:
    return sql.SQL(" AND ").join(
        sql.SQL("t.{c} = r.{c}").format(c=sql.Identifier(k)) for k in row_key)


def _restore_one(conn, table: str, row_key: dict, before: Optional[dict]) -> None:
    ident = sql.Identifier(table)
    with conn.cursor() as cur:
        if before is None:
            cur.execute(
                sql.SQL("DELETE FROM {} t USING jsonb_populate_record(NULL::{}, %s::jsonb) r WHERE ").format(ident, ident)
                + _key_match(table, row_key),
                (json.dumps(row_key),))
            return
        assignments = sql.SQL(", ").join(sql.SQL("{c} = r.{c}").format(c=sql.Identifier(c)) for c in before)
        cur.execute(
            sql.SQL("UPDATE {} t SET ").format(ident) + assignments
            + sql.SQL(" FROM jsonb_populate_record(NULL::{}, %s::jsonb) r WHERE ").format(ident)
            + _key_match(table, row_key),
            (json.dumps(before),))
        if cur.rowcount == 0:
            cur.execute(sql.SQL("INSERT INTO {} SELECT * FROM jsonb_populate_record(NULL::{}, %s::jsonb)")
                        .format(ident, ident), (json.dumps(before),))


def restore_load(conn, load_id: str) -> int:
    """Put back every row the load changed, newest change first. Returns how many were restored."""
    restored, cursor = 0, None
    while True:
        rows = query(
            """SELECT id, table_name, row_key, before FROM data_load_changes
               WHERE load_id = %s AND (%s::bigint IS NULL OR id < %s)
               ORDER BY id DESC LIMIT %s""",
            (load_id, cursor, cursor, _RESTORE_BATCH), conn=conn)
        if not rows:
            return restored
        for r in rows:
            _restore_one(conn, r["table_name"], r["row_key"], r["before"])
        restored += len(rows)
        cursor = rows[-1]["id"]


# ── Rows ─────────────────────────────────────────────────────────────────────

def _jsonl_rows(path: str) -> Iterator[StagedRow]:
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            if line.strip():
                yield StagedRow(line=n, values=json.loads(line))


def _row_source(load: dict) -> Callable[[], Iterator[StagedRow]]:
    """Pushed rows are read back from `raw.jsonl`. Staged files (Task 6) replace this reader."""
    path = load.get("file_path")
    if path and str(path).endswith(".jsonl") and Path(path).exists():
        return lambda: _jsonl_rows(path)
    return lambda: iter(())


def _tenant_profiles(tenant_id: str) -> tuple[str, ...]:
    row = query_one("SELECT settings FROM tenants WHERE id = %s", (tenant_id,))
    profile = ((row or {}).get("settings") or {}).get("business_profile") or []
    return tuple(profile) if isinstance(profile, (list, tuple)) else (str(profile),)


def _context(load: dict, user_id: Optional[str], conn, lock_key: str = "") -> ApplyContext:
    return ApplyContext(
        tenant_id=load["tenant_id"], user_id=user_id, load=load, rows=_row_source(load),
        answers=load.get("answers") or {}, profiles=_tenant_profiles(load["tenant_id"]),
        conn=conn, lock_key=lock_key)


def preview_load(tenant_id: str, load: dict) -> Optional[DiffSummary]:
    """What applying the load would change, or None when its entity has no applier."""
    applier = get_applier(load.get("entity"))
    if applier is None:
        return None
    with get_conn() as conn:
        return applier.preview(_context(load, None, conn))


# ── Requesting ───────────────────────────────────────────────────────────────

def _must_exist(tenant_id: str, load_id: str) -> dict:
    load = loads.get_load(tenant_id, load_id)
    if load is None:
        raise loads._not_found(load_id)
    return load


def _claim(tenant_id: str, load: dict, to_status: str) -> dict:
    """Move `load` to applying / undoing unless another load of the same entity is being written
    or holds the entity lock. State is untouched when it refuses."""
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
        return loads.transition(tenant_id, load["id"], to_status, conn=conn, lease_owner=None, lease_until=None)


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
    _check_undoable(tenant_id, load)
    return _claim(tenant_id, load, "undoing")


def _check_undoable(tenant_id: str, load: dict) -> None:
    later = query_one(
        """SELECT l2.id FROM data_loads l2
           WHERE l2.tenant_id = %s AND l2.entity = %s AND l2.status = 'applied' AND l2.id <> %s
             AND l2.applied_at > (SELECT applied_at FROM data_loads WHERE id = %s)
             AND EXISTS (SELECT 1 FROM data_load_changes c2 JOIN data_load_changes c1
                           ON c1.table_name = c2.table_name AND c1.row_key = c2.row_key
                         WHERE c2.load_id = l2.id AND c1.load_id = %s)
           ORDER BY l2.applied_at LIMIT 1""",
        (tenant_id, load["entity"], load["id"], load["id"], load["id"]))
    if later:
        raise AppError("contract_undo_superseded", "A later load changed the same rows.",
                       status_code=409, params={"load_id": load["id"], "later_load_id": later["id"]})
    if load.get("no_changes_of"):
        raise AppError("contract_undo_not_last", "This load changed nothing, so there is nothing to undo.",
                       status_code=409, params={"load_id": load["id"], "later_load_id": None})
    newer = query_one(
        """SELECT id FROM data_loads
           WHERE tenant_id = %s AND source_id = %s AND entity = %s AND status = 'applied'
             AND no_changes_of IS NULL AND id <> %s
             AND applied_at > (SELECT applied_at FROM data_loads WHERE id = %s)
           ORDER BY applied_at DESC LIMIT 1""",
        (tenant_id, load["source_id"], load["entity"], load["id"], load["id"]))
    if newer:
        raise AppError("contract_undo_not_last", "Only the last load of this source can be undone.",
                       status_code=409, params={"load_id": load["id"], "later_load_id": newer["id"]})
    old = query_one(
        "SELECT 1 AS old FROM data_loads WHERE id = %s AND applied_at < NOW() - make_interval(days => %s)",
        (load["id"], UNDO_WINDOW_DAYS))
    if old:
        raise AppError("contract_undo_expired", f"Loads can be undone for {UNDO_WINDOW_DAYS} days.",
                       status_code=409, params={"load_id": load["id"], "days": UNDO_WINDOW_DAYS})


# ── Running (worker) ─────────────────────────────────────────────────────────

def _failure_text(exc: BaseException) -> str:
    if isinstance(exc, AppError):
        return f"{exc.code}: {exc.message}"[:2000]
    return f"{type(exc).__name__}: {exc}"[:2000]


def _record(tenant_id: str, user_id: Optional[str], action: str, load: dict, rows: Optional[int]) -> None:
    from backend.activity.events import record_event
    record_event(tenant_id, user_id or "system", action, resource=load["id"],
                 details={"entity": load.get("entity"), "rows": rows})


def _fail(tenant_id: str, load_id: str, exc: BaseException, *, restore: bool) -> dict:
    log.error("load %s failed: %s", load_id, exc, exc_info=exc)
    error = _failure_text(exc)
    if restore:
        try:
            with transaction() as conn:
                restore_load(conn, load_id)
        except Exception as restore_exc:  # noqa: BLE001 - the load must still end as failed
            log.exception("load %s: restoring its before-images failed", load_id)
            error = f"{error} | restore_failed: {_failure_text(restore_exc)}"[:2000]
    return loads.transition(tenant_id, load_id, "failed", error=error)


def run_apply(tenant_id: str, load_id: str, user_id: Optional[str]) -> dict:
    """Write an `applying` load. If the entity lock is not free the load stays `applying` for the
    next lease. Any failure puts back what was written and ends as `failed`."""
    load = _must_exist(tenant_id, load_id)
    if load["status"] != "applying":
        raise AppError("contract_bad_transition", f"A load that is {load['status']} cannot be applied.",
                       status_code=409, params={"from": load["status"], "to": "applied", "load_id": load_id})
    applier = get_applier(load.get("entity"))
    if applier is None:
        return _fail(tenant_id, load_id, AppError("contract_entity_not_supported", "No applier.",
                                                  status_code=422, params={"entity": load.get("entity")}),
                     restore=False)
    key = _lock_key(tenant_id, load["entity"])
    try:
        with get_conn() as conn:
            if not _try_lock(conn, key):
                return load
            ctx = _context(load, user_id, conn, key)
            counts = applier.apply(ctx)
            counts.check_invariant()
            done = loads.transition(tenant_id, load_id, "applied", conn=conn, counts=asdict(counts))
    except Exception as exc:  # noqa: BLE001
        return _fail(tenant_id, load_id, exc, restore=True)
    _record(tenant_id, user_id, "data_load.applied", done, counts.rows_applied + counts.rows_merged)
    return done


def run_undo(tenant_id: str, load_id: str, user_id: Optional[str]) -> dict:
    """Put back every row an `undoing` load changed, all or nothing."""
    load = _must_exist(tenant_id, load_id)
    if load["status"] != "undoing":
        raise AppError("contract_bad_transition", f"A load that is {load['status']} cannot be undone.",
                       status_code=409, params={"from": load["status"], "to": "undone", "load_id": load_id})
    key = _lock_key(tenant_id, load["entity"])
    try:
        with get_conn() as conn:
            if not _try_lock(conn, key):
                return load
            restored = restore_load(conn, load_id)
            done = loads.transition(tenant_id, load_id, "undone", conn=conn)
    except Exception as exc:  # noqa: BLE001
        return _fail(tenant_id, load_id, exc, restore=False)
    _record(tenant_id, user_id, "data_load.undone", done, restored)
    return done
