"""The worker side of a load: lease one, run it, keep the lease alive (contract spec 4.7, steps 3-4).

`data_loads` is its own queue. A worker claims the oldest load that needs work with a lease
(`lease_owner`, `lease_until`, one more `attempts`); a worker that dies simply stops renewing and the
load is claimable again once the lease runs out. What "needs work" follows the status:

    received | answered | staging   sniff the file, find the entity, stage it
                                    (-> validated | awaiting_answers | failed); `staging` is here for a
                                    worker that died mid-way
    applying                        `appliers.run_apply`
    undoing                         `appliers.run_undo`

Safety rules:
- Fencing: every staging-side write (status moves, the manifest, issues, staged parts) is a
  compare-and-set on `lease_owner`; a worker that lost its lease gets `contract_lease_lost` and stops.
  Parts are written to a per-attempt scratch folder and only the owner publishes them.
- Attempts: any status move resets `attempts`; a load leased more than `MAX_LEASES_WITHOUT_PROGRESS`
  times without moving is failed (`contract_load_retried`) instead of killing workers forever.
- Fairness is first-come across tenants (oldest `created_at`); per-tenant fairness is Task 61's.

Database connections: a run uses up to `CONNECTIONS_PER_RUN` at once (the entity lock's dedicated
connection, the applier's, and a pooled one for the lease heartbeat and status writes);
`worker.worker_pool_size` sizes the worker's pool from that.
"""
from __future__ import annotations

import importlib
import logging
import os
import shutil
import re
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from forecasting_core.contract.aliases import V2_DETECTION_THRESHOLD, detect_entity
from forecasting_core.contract.entities import all_entities
from forecasting_core.contract.issues import Issue

from backend.config import settings
from backend.contract import appliers, loads, upload
from backend.dataframes import contract_stage
from backend.db.connection import _json, execute, query, query_one, transaction
from backend.errors import AppError
from backend.storage import paths

log = logging.getLogger(__name__)

LEASE_SECONDS = 300
HEARTBEAT_SECONDS = 60
POLL_SECONDS = 2.0
BUSY_RETRY_SECONDS = 30            # an apply that found the entity lock taken waits this long to be retried
CONNECTIONS_PER_RUN = 3
MAX_LEASES_WITHOUT_PROGRESS = 3
MAX_WAIT_FOR_LOCK_SECONDS = 3600
_LEASABLE = ("received", "answered", "staging", "applying", "undoing")


# ── Leases ───────────────────────────────────────────────────────────────────

def lease_next_load(worker_id: str, lease_seconds: int = LEASE_SECONDS) -> Optional[dict]:
    """Claim the oldest load that needs work and has no live lease. One statement, `SKIP LOCKED`, so
    workers never wait for each other and never take the same load. The lease is held under a token
    unique to this lease (`<worker id>:<uuid>`, in `lease_owner`): heartbeats and fenced writes
    compare the whole token, so an earlier lease of the very same worker id is fenced out too."""
    token = f"{worker_id}:{uuid.uuid4()}"
    row = query_one(
        """UPDATE data_loads SET lease_owner = %s, lease_until = NOW() + make_interval(secs => %s),
                                 attempts = COALESCE(attempts, 0) + 1
           WHERE id = (SELECT id FROM data_loads
                       WHERE status = ANY(%s) AND (lease_until IS NULL OR lease_until < NOW())
                       ORDER BY created_at, id
                       FOR UPDATE SKIP LOCKED LIMIT 1)
           RETURNING *""",
        (token, lease_seconds, list(_LEASABLE)))
    return loads._clean(row)


def renew_lease(load_id: str, worker_id: str, lease_seconds: int = LEASE_SECONDS) -> bool:
    """Push the lease out again. False when the load is no longer this worker's."""
    row = query_one(
        """UPDATE data_loads SET lease_until = NOW() + make_interval(secs => %s)
           WHERE id = %s AND lease_owner = %s RETURNING id""",
        (lease_seconds, load_id, worker_id))
    return row is not None


def _release(load: dict, worker_id: str) -> None:
    """Give the lease up, in one statement. A load still waiting to be applied or undone (the entity
    lock was taken) keeps it for a while, so the same worker does not spin on it ahead of everything
    else. The wait does not count as an attempt (it is given back, once per lease) until the load has
    been waiting for `MAX_WAIT_FOR_LOCK_SECONDS`: after that every lease counts and a load stuck behind
    a lock that never frees is eventually given up."""
    execute(
        """UPDATE data_loads SET
               lease_until = CASE WHEN status IN ('applying', 'undoing') THEN NOW() + make_interval(secs => %s) END,
               lease_owner = CASE WHEN status IN ('applying', 'undoing') THEN lease_owner END,
               attempts = CASE WHEN status IN ('applying', 'undoing')
                                    AND updated_at > NOW() - make_interval(secs => %s)
                               THEN GREATEST(COALESCE(attempts, 0) - 1, 0) ELSE attempts END
           WHERE id = %s AND lease_owner = %s""",
        (BUSY_RETRY_SECONDS, MAX_WAIT_FOR_LOCK_SECONDS, load["id"], worker_id))


# ── Running one load ─────────────────────────────────────────────────────────

class _Block(Exception):
    """The file cannot be loaded; `issue` says why."""

    def __init__(self, issue: Issue):
        self.issue = issue
        super().__init__(issue.code)


def _get(load_id: str) -> Optional[dict]:
    return loads._clean(query_one("SELECT * FROM data_loads WHERE id = %s", (load_id,)))


def _version_supported(version: object) -> bool:
    return version is None or str(version).split(".")[0] == "2"


def _file_name(load: dict) -> str:
    return Path(load["file_path"]).name if load.get("file_path") else ""


def _save(load: dict, entity: Optional[str], sniffed: Optional[contract_stage.SniffResult],
          owner: Optional[str]) -> dict:
    manifest = dict(load.get("manifest") or {})
    if sniffed is not None:
        manifest["sniff"] = sniffed.as_dict()
    row = query_one(
        """UPDATE data_loads SET entity = %s, manifest = %s, updated_at = NOW()
           WHERE id = %s AND (%s::text IS NULL OR lease_owner = %s) RETURNING id""",
        (entity, _json(manifest), load["id"], owner, owner))
    if row is None:
        raise loads.lease_lost(load["id"])
    return {**load, "entity": entity, "manifest": manifest}


def staging_workdir(load: dict, owner: str) -> Path:
    """A scratch folder for one attempt at staging a load. Parts are written here and only
    `publish_staging` (the lease owner) moves them into `staging/`, so a worker that lost its lease
    can leave nothing in the load's real folder."""
    tag = re.sub(r"[^A-Za-z0-9_-]", "_", owner.split(":", 1)[-1])[:16]
    folder = paths.load_dir(load["tenant_id"], load["id"]) / f"staging.tmp-{tag}-{(load.get('attempts') or 0)}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


_PUBLISH_RETRY_SECONDS = 0.2
_PUBLISH_RETRIES = 5


def _rename_aside(final: Path, aside: Path) -> None:
    """Move `staging/` out of the way. On Windows the rename fails while anything holds a file in it
    open (a scanner, a reader), so it is retried a few times before the attempt is given up."""
    for attempt in range(_PUBLISH_RETRIES):
        try:
            os.replace(final, aside)
            return
        except PermissionError:
            if attempt == _PUBLISH_RETRIES - 1:
                raise
            time.sleep(_PUBLISH_RETRY_SECONDS)


def publish_staging(load: dict, owner: str, workdir: Path) -> Path:
    """Make a finished attempt's parts the load's `staging/`, while `owner` holds the lease (checked
    under a row share lock a takeover has to wait for). The old parts are renamed aside first, the
    new folder renamed into place, and the old ones deleted best-effort: there is no moment with a
    half-replaced `staging/`. When the old ones cannot be moved the attempt fails cleanly with
    `contract_staging_busy` and nothing of it is left behind."""
    final = paths.load_staging_dir(load["tenant_id"], load["id"])
    aside = final.with_name(f"staging.old-{uuid.uuid4().hex[:8]}")
    try:
        with transaction() as conn:
            held = query_one("SELECT id FROM data_loads WHERE id = %s AND lease_owner = %s FOR SHARE",
                             (load["id"], owner), conn=conn)
            if held is None:
                raise loads.lease_lost(load["id"])
            if final.exists():
                try:
                    _rename_aside(final, aside)
                except PermissionError as exc:
                    raise AppError("contract_staging_busy", "The previous staged rows are in use.",
                                   status_code=409, params={"load_id": load["id"]}) from exc
            os.replace(workdir, final)
    except BaseException:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    shutil.rmtree(aside, ignore_errors=True)
    return final


def sweep_orphan_staging(max_age_seconds: float = LEASE_SECONDS) -> int:
    """At worker start: delete scratch (`staging.tmp-*`) and moved-aside (`staging.old-*`) folders
    older than a lease, left by an attempt that died. Returns how many were removed."""
    cutoff = time.time() - max_age_seconds
    removed = 0
    for folder in paths.all_load_dirs():
        for orphan in (*folder.glob("staging.tmp-*"), *folder.glob("staging.old-*")):
            try:
                if orphan.is_dir() and orphan.stat().st_mtime < cutoff:
                    shutil.rmtree(orphan)
                    removed += 1
            except OSError:
                log.warning("could not remove orphaned staging folder %s", orphan)
    return removed


def _jsonl_headers(path: Path) -> tuple[list[str], int]:
    """Column names (of the first row) and the row count of a pushed `raw.jsonl`."""
    import json
    first: list[str] = []
    count = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                if not first:
                    first = list(json.loads(line))
                count += 1
    return first, count


def _materialise_push(load: dict, path: Path, owner: Optional[str]) -> tuple[dict, Optional[dict]]:
    """A large JSON push is stored as sent (`raw.json`); the rows are read here, not in the API, and
    written as the normalised `raw.jsonl` every later step reads. The load's `file_sha256` becomes the
    hash of those normalised rows, so the same rows pushed small (normalised in the API) or large are
    one load: when an applied twin exists, the load ends `applied` as no-changes. Returns the load and,
    in that case, the finished row."""
    import json
    unreadable = _Block(Issue("contract.file.unreadable", "block", {"name": path.name}))
    try:
        with open(path, "rb") as fh:
            body = json.load(fh)
    except (ValueError, UnicodeDecodeError) as exc:
        raise unreadable from exc
    rows = body.get("rows") if isinstance(body, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise unreadable
    raw = paths.load_raw_jsonl(load["tenant_id"], load["id"])
    sha = loads._write_jsonl(raw, rows)
    named = body.get("entity") if isinstance(body.get("entity"), str) else None
    row = query_one(
        """UPDATE data_loads SET file_path = %s, file_sha256 = %s, entity = COALESCE(entity, %s), updated_at = NOW()
           WHERE id = %s AND (%s::text IS NULL OR lease_owner = %s) RETURNING *""",
        (str(raw), sha, named, load["id"], owner, owner))
    if row is None:
        raise loads.lease_lost(load["id"])
    load = loads._clean(row)
    if load["entity"] and owner is not None:
        with transaction() as conn:
            query_one("SELECT pg_advisory_xact_lock(hashtext(%s))",
                      (loads.idempotency_key(load["tenant_id"], load["source_id"], load["entity"], sha,
                                             load["recipe_revision"]),), conn=conn)
            twin = loads._previous_applied(load["tenant_id"], load["source_id"], load["entity"], sha,
                                           load["recipe_revision"], conn=conn)
            if twin:
                done = loads.mark_no_changes(load["tenant_id"], load["id"], twin["id"], owner=owner, conn=conn)
                if done is None:
                    raise loads.lease_lost(load["id"])
                return load, done
    return load, None


def _resolve_entity(load: dict, headers: list[str]) -> Optional[str]:
    """The entity named on the load, else the one answered on screen, else the one whose headers the
    file matches at least 80 %."""
    if load.get("entity"):
        return load["entity"]
    registry = all_entities()
    answered = (load.get("answers") or {}).get("entity")
    if answered in registry:
        return answered
    detected, share = detect_entity(headers)
    return detected if detected and share >= V2_DETECTION_THRESHOLD else None


def _check_size(load: dict, path: Path) -> None:
    cap = upload.size_cap_bytes(load["tenant_id"])
    size = path.stat().st_size
    if size > cap:
        raise _Block(Issue("contract.file.too_large", "block", upload.FileTooLarge(size, cap).params))
    if path.suffix.lower() == ".xls" and size > settings.contract_max_xls_mb * upload.MB:
        raise _Block(Issue("contract.file.too_large", "block",
                           upload.FileTooLarge(size, settings.contract_max_xls_mb * upload.MB).params))
    unpacked, ceiling = upload.uncompressed_bytes(path), settings.contract_max_uncompressed_mb * upload.MB
    if unpacked > ceiling:
        raise _Block(Issue("contract.file.too_large", "block", upload.FileTooLarge(unpacked, ceiling).params))


def _stage_with(load: dict, sniffed: Optional[contract_stage.SniffResult], rows_in: int,
                owner: Optional[str]) -> dict:
    """Task 7's `staging.run_staging` when it exists; until then everything the sniff saw is taken as valid."""
    try:
        staging = importlib.import_module("backend.contract.staging")
    except ModuleNotFoundError:
        staging = None
    if staging is not None and hasattr(staging, "run_staging"):
        return staging.run_staging(load, sniffed, owner=owner)
    return loads.transition(load["tenant_id"], load["id"], "validated", fence=owner, counts={"rows_in": rows_in})


def _stage(load: dict, owner: Optional[str]) -> dict:
    tenant_id, load_id = load["tenant_id"], load["id"]
    path = Path(load["file_path"]) if load.get("file_path") else None
    if path is None or not path.exists():
        raise _Block(Issue("contract.file.unreadable", "block", {"name": _file_name(load)}))
    _check_size(load, path)
    if path.suffix.lower() == ".json":
        load, finished = _materialise_push(load, path, owner)
        if finished is not None:
            return finished
        path = Path(load["file_path"])
    if not _version_supported((load.get("manifest") or {}).get("contract_version")):
        raise _Block(Issue("contract.file.version_unsupported", "block",
                           {"version": str(load["manifest"]["contract_version"])}))
    sniffed: Optional[contract_stage.SniffResult] = None
    if path.suffix.lower() == ".jsonl":
        headers, rows_in = _jsonl_headers(path)
    else:
        try:
            sniffed = contract_stage.sniff(path)
        except contract_stage.FileOverLimit as exc:
            raise _Block(Issue("contract.file.too_large", "block", exc.params)) from exc
        except contract_stage.UnreadableFile as exc:
            log.info("load %s: unreadable file: %s", load_id, exc)
            raise _Block(Issue("contract.file.unreadable", "block", {"name": _file_name(load)})) from exc
        if not _version_supported(sniffed.contract_version):
            raise _Block(Issue("contract.file.version_unsupported", "block", {"version": sniffed.contract_version}))
        headers, rows_in = sniffed.headers, sniffed.rows_previewed
    entity = _resolve_entity(load, headers)
    load = _save(load, entity, sniffed, owner)
    if entity is None:
        loads.add_issues(load_id, [Issue("contract.file.entity_unknown", "ask",
                                         {"choices": [e.id for e in sorted(all_entities().values(), key=lambda e: e.number)]})],
                         owner=owner)
        return loads.transition(tenant_id, load_id, "awaiting_answers", fence=owner)
    return _stage_with(load, sniffed, rows_in, owner)


def _discard_file(load: dict, owner: Optional[str]) -> bool:
    """Forget the load's file and delete it, but only while `owner` holds the lease: the row is
    updated first, compare-and-set, and the file is removed only if that update was ours."""
    if not load.get("file_path"):
        return False
    row = query_one(
        """UPDATE data_loads SET file_path = NULL WHERE id = %s AND (%s::text IS NULL OR lease_owner = %s)
           RETURNING id""", (load["id"], owner, owner))
    if row is None:
        return False
    Path(load["file_path"]).unlink(missing_ok=True)
    return True


def _fail_staging(load: dict, code: str, owner: Optional[str]) -> dict:
    return loads.transition(load["tenant_id"], load["id"], "failed", fence=owner, error=code,
                            lease_owner=None, lease_until=None)


def _stage_load(load: dict, owner: Optional[str] = None) -> dict:
    """Stage a load. With `owner` every write is fenced on that worker still holding the lease; a
    worker that lost it gets `contract_lease_lost` and writes nothing more."""
    if load["status"] != "staging":
        load = loads.transition(load["tenant_id"], load["id"], "staging", fence=owner)
    try:
        return _stage(load, owner)
    except _Block as block:
        loads.add_issues(load["id"], [block.issue], owner=owner)
        if block.issue.code == "contract.file.too_large":
            _discard_file(load, owner)                           # the oversized copy is not kept
        return _fail_staging(load, block.issue.code, owner)
    except AppError as exc:
        if exc.code == "contract_lease_lost":
            raise
        log.error("load %s failed while staging: %s", load["id"], exc, exc_info=exc)
        return _fail_staging(load, exc.code, owner)
    except Exception as exc:  # noqa: BLE001 - a load must never be left in `staging`
        log.error("load %s failed while staging: %s", load["id"], exc, exc_info=exc)
        return _fail_staging(load, "internal_error", owner)


def _give_up(load: dict, owner: Optional[str]) -> dict:
    """The load was leased more times than it can have needed without ever changing status: whatever
    is in it keeps killing the worker. Stop offering it."""
    tenant_id, load_id = load["tenant_id"], load["id"]
    log.error("load %s was leased %s times without progress; giving up", load_id, load.get("attempts"))
    if load["status"] in ("applying", "undoing"):
        back = "applied" if load["status"] == "undoing" else "failed"
        return appliers._fail(tenant_id, load_id, AppError("contract_load_retried", "The load kept failing."),
                              from_status=load["status"], to_status=back, restore=load["status"] == "applying")
    if load["status"] == "answered":                  # the machine has no answered -> failed edge
        loads.transition(tenant_id, load_id, "staging", fence=owner)
    loads.add_issues(load_id, [Issue("contract.file.unreadable", "block",
                                     {"name": _file_name(load), "reason": "retried"})], owner=owner)
    return loads.transition(tenant_id, load_id, "failed", fence=owner, error="contract_load_retried",
                            lease_owner=None, lease_until=None)


def run_load(load_id: str, worker_id: Optional[str] = None) -> Optional[dict]:
    """Do whatever the load's status asks for, once. Never raises for a failed load: it ends `failed`
    (or `applied` again after a failed undo) with its error code."""
    load = _get(load_id)
    if load is None:
        return None
    status = load["status"]
    if (load.get("attempts") or 0) > MAX_LEASES_WITHOUT_PROGRESS and status in _LEASABLE:
        return _give_up(load, worker_id)
    if status in ("received", "answered", "staging"):
        try:
            return _stage_load(load, worker_id)
        except AppError as exc:                # lost a race for the status or the lease: someone else has it
            if exc.code in ("contract_bad_transition", "contract_lease_lost"):
                return _get(load_id)
            raise
    if status == "applying":
        return appliers.run_apply(load["tenant_id"], load_id, load.get("created_by"))
    if status == "undoing":
        return appliers.run_undo(load["tenant_id"], load_id, load.get("created_by"))
    return load


def run_leased(load: dict, worker_id: Optional[str] = None) -> Optional[dict]:
    """Run a load this worker has leased, renewing the lease every `HEARTBEAT_SECONDS` meanwhile.
    The lease token is the one `lease_next_load` stored on the load (`worker_id` is only for logs)."""
    token = load["lease_owner"]
    stop = threading.Event()

    def beat() -> None:
        while not stop.wait(HEARTBEAT_SECONDS):
            try:
                if not renew_lease(load["id"], token):
                    log.warning("load %s: the lease %s is no longer held", load["id"], token)
            except Exception:  # noqa: BLE001 - a missed beat is retried at the next one
                log.exception("load %s: lease renewal failed", load["id"])

    heart = threading.Thread(target=beat, daemon=True, name=f"lease-{load['id']}")
    heart.start()
    try:
        return run_load(load["id"], token)
    except Exception:  # noqa: BLE001 - the lease runs out and the load is looked at again
        log.exception("load %s: the run raised", load["id"])
        return None
    finally:
        stop.set()
        heart.join(timeout=5)
        try:
            _release(load, token)
        except Exception:  # noqa: BLE001
            log.exception("load %s: could not release its lease", load["id"])


def run_once(worker_id: str) -> bool:
    """Lease and run one load. False when nothing was waiting."""
    load = lease_next_load(worker_id)
    if load is None:
        return False
    run_leased(load, worker_id)
    return True


def loop(stop: Optional[threading.Event] = None, worker_id: Optional[str] = None,
         concurrency: Optional[int] = None) -> None:
    """The worker's load loop: keep up to `concurrency` loads running (`max_concurrent_jobs` by default)."""
    from backend.workers.worker import worker_id as default_worker_id
    stop = stop or threading.Event()
    wid = worker_id or default_worker_id()
    slots = max(1, concurrency or settings.max_concurrent_jobs)
    running: set[Future] = set()
    try:
        swept = sweep_orphan_staging()
        if swept:
            log.info("Contract load loop: removed %d orphaned staging folder(s)", swept)
    except Exception:  # noqa: BLE001 - housekeeping must not stop the loop
        log.exception("could not sweep orphaned staging folders")
    log.info("Contract load loop started (id=%s, concurrency=%d)", wid, slots)
    with ThreadPoolExecutor(max_workers=slots, thread_name_prefix="contract-load") as pool:
        while not stop.is_set():
            running = {f for f in running if not f.done()}
            claimed = False
            try:
                while len(running) < slots:
                    load = lease_next_load(wid)
                    if load is None:
                        break
                    running.add(pool.submit(run_leased, load, wid))
                    claimed = True
            except Exception:  # noqa: BLE001 - the database may be restarting; try again shortly
                log.exception("contract load loop: could not lease a load")
            if not claimed:
                stop.wait(POLL_SECONDS)
