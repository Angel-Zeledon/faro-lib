"""The data contract v2 loads API: every ingestion is a load with a status, a report and an undo.

Mounted under `/contract/v2` (see docs/specs/2026-12-14-data-contract-v2.md, 4.1 and 4.9).
Nothing here parses a file: a load is registered (`received`), a worker stages and validates it,
and applying or undoing is asked for here and done by the worker (`contract.appliers`).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.config import settings
from backend.contract import appliers, loads
from backend.contract.manifest import parse_manifest
from backend.errors import AppError
from backend.schemas.common import ok
from backend.storage import paths
from backend.utils.ids import generate_id

router = APIRouter(prefix="/contract/v2", tags=["data-contract"])

_UPLOAD_SUFFIXES = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".parquet", ".zip"}
_REJECTED_FORMATS = {"csv", "xlsx"}


class AnswersBody(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)


def _load_or_404(user: CurrentUser, load_id: str) -> dict:
    load = loads.get_load(user.tenant_id, load_id)
    if load is None:
        raise loads._not_found(load_id)
    return load


def _check_entity(entity: Optional[str]) -> None:
    if entity is None:
        return
    from forecasting_core.contract.entities import all_entities
    if entity not in all_entities():
        raise AppError("contract_entity_unknown", f"'{entity}' is not a data entity.",
                       status_code=422, params={"entity": entity})


def _size_cap(user: CurrentUser) -> int:
    """The plan's ceiling per upload (`max_dataset_size_mb`), or the installation's when the plan has none."""
    from backend.entitlements.service import tenant_limits
    from backend.tenants.service import get_tenant
    tenant = get_tenant(user.tenant_id)
    plan_max_mb = tenant_limits(tenant)["max_dataset_size_mb"] if tenant else None
    return int(plan_max_mb or settings.max_upload_size_mb) * 1024 * 1024


def _refuse_size(user: CurrentUser, size: int, cap: int) -> None:
    from backend.datasets.service import _enforce_dataset_size
    from backend.utils.uploads import too_large
    if size > cap:
        _enforce_dataset_size(user.tenant_id, size)      # the plan's own error when it is a plan ceiling
        raise too_large(size, cap)


async def _store_upload(user: CurrentUser, file) -> Path:
    """Stream the upload to a temporary file inside the tenant's folder, refusing past the plan's ceiling."""

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _UPLOAD_SUFFIXES:
        raise AppError("contract_file_type_unsupported", f"File type '{suffix}' is not supported.",
                       status_code=422, params={"suffix": suffix})
    cap = _size_cap(user)
    incoming = paths.load_dir(user.tenant_id, "_incoming")
    incoming.mkdir(parents=True, exist_ok=True)
    dest = incoming / f"{generate_id('up')}{suffix}"
    size = 0
    try:
        with open(dest, "wb") as fh:
            while True:
                block = await file.read(1 << 20)
                if not block:
                    break
                size += len(block)
                _refuse_size(user, size, cap)
                fh.write(block)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return dest


@router.post("/loads", status_code=202)
async def create_load(request: Request, user: CurrentUser = Depends(require_analyst_or_above)):
    """Register a load: a multipart `file` (with optional `entity`, `source_id`, `manifest`) or JSON
    `{entity, rows, source_id, recipe_id?}` pushed by an integration. Answers 202 at once."""
    content_type = (request.headers.get("content-type") or "").lower()
    stored: Optional[Path] = None
    rows = None
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise AppError("contract_file_missing", "Send the file in the 'file' field.", status_code=422)
        manifest = parse_manifest(form.get("manifest"))
        entity = form.get("entity") or manifest.get("entity")
        source_id = form.get("source_id") or manifest.get("source_id")
        recipe_id = form.get("recipe_id") or manifest.get("recipe_id")
        stored = await _store_upload(user, upload)
    else:
        cap = _size_cap(user)
        declared = request.headers.get("content-length", "")
        if declared.isdigit():
            _refuse_size(user, int(declared), cap)     # refused before a byte of the body is read
        raw_body = await request.body()
        _refuse_size(user, len(raw_body), cap)         # a sender that did not declare its length
        try:
            body = json.loads(raw_body)
        except ValueError:
            raise AppError("contract_body_invalid", "Send a JSON object or a multipart file.", status_code=422)
        if not isinstance(body, dict):
            raise AppError("contract_body_invalid", "Send a JSON object or a multipart file.", status_code=422)
        rows = body.get("rows")
        if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
            raise AppError("contract_rows_invalid", "`rows` must be a non-empty list of objects.",
                           status_code=422)
        manifest = parse_manifest(body.get("manifest"))
        entity = body.get("entity") or manifest.get("entity")
        source_id = body.get("source_id") or manifest.get("source_id")
        recipe_id = body.get("recipe_id") or manifest.get("recipe_id")
    try:
        _check_entity(entity)
        if entity:
            manifest = {**manifest, "entity": entity}
        load = loads.create_load(
            user.tenant_id, user.user_id, source_id=source_id or f"ui:{user.user_id}", entity=entity,
            manifest=manifest, file_path=str(stored) if stored else None, rows=rows, recipe_id=recipe_id)
    except BaseException:
        if stored is not None:
            stored.unlink(missing_ok=True)
        raise
    return ok({"load_id": load["id"], "status": load["status"], "no_changes_of": load["no_changes_of"]})


@router.get("/loads")
def list_loads(
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    entity: Optional[str] = None, status: Optional[str] = None, source_id: Optional[str] = None,
    user: CurrentUser = Depends(get_current_user),
):
    """The company's loads, newest first."""
    items, total = loads.list_loads(user.tenant_id, limit=limit, offset=offset, entity=entity,
                                    status=status, source_id=source_id)
    return ok({"items": [loads.public_load(i) for i in items], "total": total, "limit": limit, "offset": offset})


@router.get("/loads/{load_id}")
def get_load(load_id: str, user: CurrentUser = Depends(get_current_user)):
    """The load's report: its row, counts, issues and, while it waits to be applied, a preview diff."""
    load = _load_or_404(user, load_id)
    return ok({**loads.public_load(load), "issues": loads.list_issues(user.tenant_id, load_id),
               "preview": appliers.stored_preview(user.tenant_id, load)})


@router.post("/loads/{load_id}/answers")
def answer_load(load_id: str, body: AnswersBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """Give the answers a paused load asked for; a worker then stages it again."""
    load = _load_or_404(user, load_id)
    merged = {**(load.get("answers") or {}), **body.answers}
    moved = loads.transition(user.tenant_id, load_id, "answered", answers=merged)
    return ok({"load_id": load_id, "status": moved["status"]})


@router.post("/loads/{load_id}/apply", status_code=202)
def apply_load(load_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    """Ask for a validated load to be written. A worker does it; poll the load for `applied`."""
    moved = appliers.request_apply(user.tenant_id, load_id, user.user_id)
    return ok({"load_id": load_id, "status": moved["status"]})


@router.post("/loads/{load_id}/undo", status_code=202)
def undo_load(load_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    """Ask for the last applied load of its source and entity to be taken back (up to 30 days)."""
    moved = appliers.request_undo(user.tenant_id, load_id, user.user_id)
    return ok({"load_id": load_id, "status": moved["status"]})


@router.get("/loads/{load_id}/rejected.{fmt}")
def rejected_rows(load_id: str, fmt: str, user: CurrentUser = Depends(get_current_user)):
    """The rows the load rejected, as a CSV or XLSX. Not available yet."""
    _load_or_404(user, load_id)
    if fmt not in _REJECTED_FORMATS:
        raise AppError("contract_rejected_format", "Use csv or xlsx.", status_code=404, params={"format": fmt})
    raise AppError("contract_rejected_not_ready", "The rejected-rows file is not ready.",
                   status_code=409, params={"load_id": load_id})


@router.get("/entities")
def list_entities(user: CurrentUser = Depends(get_current_user)):
    """The kinds of data that can be loaded now, with their Spanish name and number."""
    from forecasting_core.contract.entities import all_entities
    registry = all_entities()
    items = [{"entity": e, "number": registry[e].number, "es": registry[e].es, "mode": registry[e].mode}
             for e in appliers.listable_entities(user.tenant_id) if e in registry]
    return ok({"items": sorted(items, key=lambda i: i["number"])})
