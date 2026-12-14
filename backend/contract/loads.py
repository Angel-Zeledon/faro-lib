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

from backend.contract import recipes
from backend.db.connection import _json, execute, query, query_one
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
    "undoing": frozenset({"undone", "failed"}),
    "failed": frozenset(),
    "undone": frozenset(),
}

# Columns `transition` may set along with the status.
_JSON_FIELDS = frozenset({"counts", "scope", "answers", "manifest"})
_PLAIN_FIELDS = frozenset({
    "entity", "mode", "recipe_id", "recipe_revision", "error", "lease_owner", "lease_until",
    "file_path", "file_sha256", "no_changes_of", "contract_version",
})


def _not_found(load_id: str) -> AppError:
    return AppError("contract_load_not_found", "Load not found.", status_code=404,
                    params={"load_id": load_id})


def _clean(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}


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


def add_issues(load_id: str, issues: list[Issue], *, conn=None) -> None:
    """Attach findings to a load. The tenant is read from the load, so a caller cannot file
    an issue under the wrong company."""
    for issue in issues:
        execute(
            """INSERT INTO data_load_issues (id, load_id, tenant_id, code, severity, params, column_id, lines)
               SELECT %s, id, tenant_id, %s, %s, %s, %s, %s::int[] FROM data_loads WHERE id = %s""",
            (generate_id("iss"), issue.code, issue.severity, _json(issue.params), issue.column,
             list(issue.lines) if issue.lines else None, load_id),
            conn=conn,
        )


def transition(tenant_id: str, load_id: str, to_status: str, *, conn=None, **fields: Any) -> dict:
    """Move a load to `to_status` if the machine allows it from where it is now, and set `fields`
    in the same statement. Raises `contract_bad_transition` (409) otherwise."""
    unknown = set(fields) - _JSON_FIELDS - _PLAIN_FIELDS
    if unknown:
        raise TypeError(f"transition cannot set {sorted(unknown)}")
    sources = [s for s, targets in LOAD_TRANSITIONS.items() if to_status in targets]
    sets, params = ["status = %s", "updated_at = NOW()"], [to_status]
    if to_status == "applied":
        sets.append("applied_at = NOW()")
    if to_status == "undone":
        sets.append("undone_at = NOW()")
    for name, value in fields.items():
        sets.append(f"{name} = %s")
        params.append(_json(value) if name in _JSON_FIELDS and value is not None else value)
    row = query_one(
        f"UPDATE data_loads SET {', '.join(sets)} WHERE tenant_id = %s AND id = %s AND status = ANY(%s) RETURNING *",
        (*params, tenant_id, load_id, sources), conn=conn,
    )
    if row is not None:
        return _clean(row)
    current = query_one("SELECT status FROM data_loads WHERE tenant_id = %s AND id = %s",
                        (tenant_id, load_id), conn=conn)
    if current is None:
        raise _not_found(load_id)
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


def _previous_applied(tenant_id: str, source_id: str, entity: str, sha: str,
                      revision: Optional[int]) -> Optional[dict]:
    return query_one(
        """SELECT id FROM data_loads
           WHERE tenant_id = %s AND source_id = %s AND entity = %s AND file_sha256 = %s
             AND recipe_revision IS NOT DISTINCT FROM %s
             AND status = 'applied' AND no_changes_of IS NULL
           ORDER BY applied_at DESC NULLS LAST LIMIT 1""",
        (tenant_id, source_id, entity, sha, revision),
    )


def create_load(tenant_id: str, user_id: Optional[str], *, source_id: str, entity: Optional[str],
                manifest: dict, file_path: Optional[str] = None, file_sha256: Optional[str] = None,
                rows: Optional[list[dict]] = None, recipe_id: Optional[str] = None) -> dict:
    """Register an ingestion. Pushed `rows` are written to `<load dir>/raw.jsonl` and their sha
    is the file's, so a repeated push is recognised like a repeated file. An uploaded `file_path`
    is moved into the load's folder as `raw.<ext>`."""
    load_id = generate_id("load")
    folder = paths.load_dir(tenant_id, load_id)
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

    recipe = recipes.get_recipe(tenant_id, recipe_id) if recipe_id else None
    if recipe is None and entity:
        recipe = recipes.current_recipe(tenant_id, source_id, entity)
    revision = recipe["revision"] if recipe else None

    previous = (_previous_applied(tenant_id, source_id, entity, file_sha256, revision)
                if entity and file_sha256 else None)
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
         previous["id"] if previous else None, user_id, status),
    )
    if previous:
        add_issues(load_id, [Issue(NO_CHANGES_CODE, "info", {"previous_load_id": previous["id"]})])
    return _clean(row)
