"""A load: one ingestion, from the moment it is received until it is applied or undone.

`data_loads` is the row, `LOAD_TRANSITIONS` the only legal moves between its statuses
(contract spec 4.1, rule R31). Everything that changes a status goes through `transition`,
which is one compare-and-set UPDATE, so two workers cannot both move the same load.

Idempotency: a load whose `(tenant, source_id, entity, file_sha256, recipe_revision)` equals an
already applied one is created directly as `applied` with `no_changes_of` pointing at it, and
nothing is written to the business tables.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from forecasting_core.contract.issues import Issue

from backend.contract import recipes, upload as uploads
from backend.db.connection import _json, execute, query, query_one, transaction
from backend.errors import AppError
from backend.storage import paths
from backend.utils.ids import generate_id

log = logging.getLogger(__name__)

NO_CHANGES_CODE = "contract.load.no_changes"

LOAD_TRANSITIONS: dict[str, frozenset[str]] = {
    "received": frozenset({"staging", "failed"}),
    "staging": frozenset({"validated", "awaiting_answers", "failed"}),
    "awaiting_answers": frozenset({"answered", "failed"}),
    "answered": frozenset({"staging"}),
    "validated": frozenset({"ready", "awaiting_answers", "failed"}),
    "ready": frozenset({"applying"}),
    "applying": frozenset({"applied", "failed"}),
    "applied": frozenset({"undoing"}),
    # Deviation from R31 (owner ruling, Wave B review): a failed undo goes back to `applied` with
    # `error` set, because the data is still live; the undo can be asked for again.
    "undoing": frozenset({"undone", "failed", "applied"}),
    "failed": frozenset(),
    "undone": frozenset(),
}

# Columns `transition` may set along with the status.
_JSON_FIELDS = frozenset({"counts", "scope", "answers", "manifest", "preview"})
_PLAIN_FIELDS = frozenset({
    "entity", "mode", "recipe_id", "recipe_revision", "error", "lease_owner", "lease_until",
    "file_path", "file_sha256", "no_changes_of", "contract_version",
})


def lease_lost(load_id: str) -> AppError:
    return AppError("contract_lease_lost", "This worker no longer holds the load's lease.",
                    status_code=409, params={"load_id": load_id})


def _not_found(load_id: str) -> AppError:
    return AppError("contract_load_not_found", "Load not found.", status_code=404,
                    params={"load_id": load_id})


def _clean(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}


_PRIVATE = frozenset({"file_path", "lease_owner", "lease_until", "error", "preview"})
_FAILED_TEXT = "The load did not finish; nothing was left half written."
_UNDO_FAILED_TEXT = "The undo did not finish; the data is as the load left it."


def public_load(load: dict) -> dict:
    """The load as the API shows it: no server paths, no worker lease, and the failure as a code plus
    a safe sentence (the exception text stays in the log)."""
    out = {k: v for k, v in load.items() if k not in _PRIVATE}
    if load.get("error"):
        out["error_code"] = load["error"]
        out["error_message"] = _UNDO_FAILED_TEXT if load["status"] == "applied" else _FAILED_TEXT
    return out


def get_load(tenant_id: str, load_id: str) -> Optional[dict]:
    return _clean(query_one("SELECT * FROM data_loads WHERE tenant_id = %s AND id = %s", (tenant_id, load_id)))


def list_loads(tenant_id: str, *, limit: int = 50, offset: int = 0, entity: Optional[str] = None,
               status: Optional[str] = None, source_id: Optional[str] = None) -> tuple[list[dict], int]:
    where, params = ["tenant_id = %s"], [tenant_id]
    for column, value in (("entity", entity), ("status", status), ("source_id", source_id)):
        if value:
            where.append(f"{column} = %s")
            params.append(value)
    clause = " AND ".join(where)
    total = query_one(f"SELECT COUNT(*) AS n FROM data_loads WHERE {clause}", tuple(params))["n"]
    rows = query(
        f"""SELECT * FROM data_loads WHERE {clause}
            ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s""",
        (*params, limit, offset),
    )
    return [_clean(r) for r in rows], int(total)


def list_issues(tenant_id: str, load_id: str) -> list[dict]:
    return [_clean(r) for r in query(
        """SELECT code, severity, params, column_id, lines, created_at FROM data_load_issues
           WHERE tenant_id = %s AND load_id = %s ORDER BY created_at, id""",
        (tenant_id, load_id),
    )]


def add_issues(load_id: str, issues: list[Issue], *, conn=None, owner: Optional[str] = None) -> None:
    """Attach findings to a load. The tenant is read from the load, so a caller cannot file
    an issue under the wrong company. With `owner` (a worker id) the insert happens only while that
    worker holds the load's lease; otherwise `contract_lease_lost` is raised."""
    for issue in issues:
        row = query_one(
            """INSERT INTO data_load_issues (id, load_id, tenant_id, code, severity, params, column_id, lines)
               SELECT %s, id, tenant_id, %s, %s, %s, %s, %s::int[] FROM data_loads
               WHERE id = %s AND (%s::text IS NULL OR lease_owner = %s) RETURNING id""",
            (generate_id("iss"), issue.code, issue.severity, _json(issue.params), issue.column,
             list(issue.lines) if issue.lines else None, load_id, owner, owner),
            conn=conn,
        )
        if row is None and owner is not None:
            raise lease_lost(load_id)


def transition(tenant_id: str, load_id: str, to_status: str, *, conn=None, fence: Optional[str] = None,
               **fields: Any) -> dict:
    """Move a load to `to_status` if the machine allows it from where it is now, and set `fields`
    in the same statement. Raises `contract_bad_transition` (409) otherwise. With `fence` (a worker
    id) the move also requires that worker to hold the lease, else `contract_lease_lost` (409)."""
    unknown = set(fields) - _JSON_FIELDS - _PLAIN_FIELDS
    if unknown:
        raise TypeError(f"transition cannot set {sorted(unknown)}")
    sources = [s for s, targets in LOAD_TRANSITIONS.items() if to_status in targets]
    sets, params = ["status = %s", "updated_at = NOW()", "attempts = 0"], [to_status]   # a move is progress
    if to_status == "applied":
        sets.append("applied_at = COALESCE(applied_at, NOW())")   # keeps the date when an undo failed
    if to_status == "staging":
        sets.append("preview = NULL")
    if to_status == "undone":
        sets.append("undone_at = NOW()")
    for name, value in fields.items():
        sets.append(f"{name} = %s")
        params.append(_json(value) if name in _JSON_FIELDS and value is not None else value)
    row = query_one(
        f"UPDATE data_loads SET {', '.join(sets)} WHERE tenant_id = %s AND id = %s AND status = ANY(%s) "
        f"AND (%s::text IS NULL OR lease_owner = %s) RETURNING *",
        (*params, tenant_id, load_id, sources, fence, fence), conn=conn,
    )
    if row is not None:
        return _clean(row)
    current = query_one("SELECT status, lease_owner FROM data_loads WHERE tenant_id = %s AND id = %s",
                        (tenant_id, load_id), conn=conn)
    if current is None:
        raise _not_found(load_id)
    if fence is not None and current["lease_owner"] != fence:
        raise lease_lost(load_id)
    raise AppError("contract_bad_transition",
                   f"A load that is {current['status']} cannot become {to_status}.",
                   status_code=409, params={"from": current["status"], "to": to_status, "load_id": load_id})


# ── Creating a load ──────────────────────────────────────────────────────────

def _normalised_line(row: dict) -> bytes:
    return (json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
            + "\n").encode("utf-8")


def _write_jsonl(path: Path, rows: Iterable[dict]) -> str:
    """Write one normalised object per line; return the sha256 of the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as fh:
        for row in rows:
            line = _normalised_line(row)
            digest.update(line)
            fh.write(line)
    os.replace(tmp, path)
    return digest.hexdigest()


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def idempotency_key(tenant_id: str, source_id: str, entity: Optional[str], sha: Optional[str],
                    revision: Optional[int]) -> str:
    """The advisory-lock key two identical ingestions share (`hashtext` of it is the lock id)."""
    return f"contract_load_idem:{tenant_id}:{source_id}:{entity}:{sha}:{revision}"


def _previous_applied(tenant_id: str, source_id: str, entity: str, sha: str,
                      revision: Optional[int], conn=None) -> Optional[dict]:
    return query_one(
        """SELECT id FROM data_loads
           WHERE tenant_id = %s AND source_id = %s AND entity = %s AND file_sha256 = %s
             AND recipe_revision IS NOT DISTINCT FROM %s
             AND status = 'applied' AND no_changes_of IS NULL
           ORDER BY applied_at DESC NULLS LAST LIMIT 1
           FOR SHARE""",
        (tenant_id, source_id, entity, sha, revision), conn=conn,
    )


def mark_no_changes(tenant_id: str, load_id: str, twin_id: str, *, owner: str, conn) -> Optional[dict]:
    """A load being staged turned out to repeat an applied one: end it `applied` with `no_changes_of`
    and its `no_changes` issue, the way `create_load` does for a file it recognises at once. The one
    edge into `applied` that does not come from `applying`, so it is a compare-and-set on the status
    (`staging`) and the lease token. None when the load was no longer this worker's."""
    row = query_one(
        """UPDATE data_loads SET status = 'applied', no_changes_of = %s, applied_at = NOW(), updated_at = NOW(),
                  attempts = 0, lease_owner = NULL, lease_until = NULL, error = NULL
           WHERE tenant_id = %s AND id = %s AND status = 'staging' AND lease_owner = %s RETURNING *""",
        (twin_id, tenant_id, load_id, owner), conn=conn)
    if row is None:
        return None
    add_issues(load_id, [Issue(NO_CHANGES_CODE, "info", {"previous_load_id": twin_id})], conn=conn)
    return _clean(row)


def create_load(tenant_id: str, user_id: Optional[str], *, source_id: str, entity: Optional[str],
                manifest: dict, file_path: Optional[str] = None, file_sha256: Optional[str] = None,
                rows: Optional[list[dict]] = None, recipe_id: Optional[str] = None,
                upload: Any = None) -> dict:
    """Register an ingestion. Pushed `rows` are written to `<load dir>/raw.jsonl` and their sha
    is the file's, so a repeated push is recognised like a repeated file. An uploaded `file_path`
    is moved into the load's folder as `raw.<ext>`; an `upload` (a file object with `.file` and
    `.filename`) is streamed there in 1 MiB blocks, and past the size ceiling the load is created
    `failed` with the block issue `contract.file.too_large` and nothing kept on disk. The row and its
    `no_changes` issue are one transaction; if anything fails the load's folder is removed again."""
    recipe = None
    if recipe_id:
        recipe = recipes.get_recipe(tenant_id, recipe_id)
        if recipe is None or recipe["source_id"] != source_id or (entity and recipe["entity"] != entity):
            raise AppError("contract_recipe_mismatch", "That recipe belongs to another source or kind of data.",
                           status_code=422, params={"recipe_id": recipe_id})
        entity = entity or recipe["entity"]
    load_id = generate_id("load")
    folder = paths.load_dir(tenant_id, load_id)
    refusal: Optional[Issue] = None
    try:
        if upload is not None:
            try:
                streamed, file_sha256, _ = uploads.stream_upload(tenant_id, load_id, upload)
                file_path = str(streamed)
            except uploads.FileTooLarge as too_large:
                refusal = Issue("contract.file.too_large", "block", too_large.params)
                file_path = file_sha256 = None
        if rows is not None:
            raw = paths.load_raw_jsonl(tenant_id, load_id)
            file_sha256 = _write_jsonl(raw, rows)
            file_path = str(raw)
        elif file_path:
            src = Path(file_path)
            if folder not in src.parents:
                folder.mkdir(parents=True, exist_ok=True)
                dest = folder / f"raw{src.suffix.lower()}"
                shutil.move(str(src), str(dest))
                file_path = str(dest)
            if not file_sha256:
                file_sha256 = sha256_of(Path(file_path))
        if recipe is None and entity:
            recipe = recipes.current_recipe(tenant_id, source_id, entity)
        revision = recipe["revision"] if recipe else None
        with transaction() as conn:
            previous = None
            if entity and file_sha256:
                # One decision at a time per identical ingestion: the lookup of an applied twin and
                # the insert below are the same transaction, under a lock on the idempotency key.
                query_one("SELECT pg_advisory_xact_lock(hashtext(%s))",
                          (idempotency_key(tenant_id, source_id, entity, file_sha256, revision),), conn=conn)
                previous = _previous_applied(tenant_id, source_id, entity, file_sha256, revision, conn=conn)
            status = "applied" if previous else "received"
            row = query_one(
                """INSERT INTO data_loads
                     (id, tenant_id, source_id, entity, contract_version, mode, scope, recipe_id, recipe_revision,
                      manifest, status, file_sha256, file_path, no_changes_of, created_by, applied_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                           CASE WHEN %s = 'applied' THEN NOW() END)
                   RETURNING *""",
                (load_id, tenant_id, source_id, entity, str(manifest.get("contract_version") or "2.0"),
                 manifest.get("mode"), _json(manifest["scope"]) if manifest.get("scope") is not None else None,
                 recipe["id"] if recipe else None, revision, _json(manifest), status, file_sha256, file_path,
                 previous["id"] if previous else None, user_id, status), conn=conn)
            if previous:
                add_issues(load_id, [Issue(NO_CHANGES_CODE, "info", {"previous_load_id": previous["id"]})], conn=conn)
            if refusal:
                add_issues(load_id, [refusal], conn=conn)
                row = transition(tenant_id, load_id, "failed", conn=conn, error=refusal.code)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return _clean(row)
