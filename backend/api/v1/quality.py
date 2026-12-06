"""Optional module `quality`: production runs, scrap model, process control.

Every route answers 409 `module_not_enabled` for a company that has the module
off (`module_user`). Reads need a signed-in user; anything that writes needs an
analyst or above.
"""
import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field

from backend.api.v1.modules import module_user
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.errors import AppError
from backend.modules.quality import service as svc
from backend.schemas.common import ok

router = APIRouter(prefix="/quality", tags=["quality"])

_READ = module_user("quality", get_current_user)
_WRITE = module_user("quality", require_analyst_or_above)


class MappingBody(BaseModel):
    timestamp: Optional[str] = None
    line: Optional[str] = None
    product: Optional[str] = None
    lot: Optional[str] = None
    qty_in: Optional[str] = None
    qty_scrap: Optional[str] = None
    qty_out: Optional[str] = None
    waste_pct: Optional[str] = None
    parameters: Optional[list[str]] = None


class FromDatasetBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    dataset_id: str = Field(min_length=1, max_length=100)
    mapping: MappingBody


class MaterializeBody(BaseModel):
    sql: Optional[str] = Field(default=None, max_length=20000)
    name: Optional[str] = Field(default=None, max_length=200)


class SettingsBody(BaseModel):
    target_scrap_pct: Optional[float] = Field(default=None, ge=0, le=100)
    baseline_runs: Optional[int] = Field(default=None, ge=5, le=5000)


class NarrativeBody(BaseModel):
    lang: str = Field(default="en", pattern="^(es|en|pt)$")


async def _read_upload(file: UploadFile, tenant_id: str) -> bytes:
    """The upload's bytes under the company's own per-file ceiling (25 MB free,
    5 MB trial), refused before they reach memory — as every other upload is.
    Reading the whole file first and checking only the installation's ceiling
    let a free company push a file of any size through this module."""
    from backend.inventory.bulk_import import check_file_size
    from backend.utils.uploads import read_capped
    return await read_capped(file, refuse=lambda n: check_file_size(tenant_id, n))


@router.post("/preview")
async def preview_upload(file: UploadFile = File(...), user: CurrentUser = Depends(_WRITE)):
    """Columns of a file and a guessed mapping, to confirm before importing."""
    return ok(svc.preview_file(await _read_upload(file, user.tenant_id), file.filename or ""))


@router.get("/source-datasets/{dataset_id}/preview")
def preview_source_dataset(dataset_id: str, user: CurrentUser = Depends(_READ)):
    """Columns and a guessed mapping of a dataset already stored (for example a materialized SQL query)."""
    return ok(svc.preview_dataset(user.tenant_id, dataset_id))


@router.post("/sources/{source_id}/materialize")
def materialize_source(source_id: str, body: MaterializeBody, user: CurrentUser = Depends(_WRITE)):
    """Snapshot a SQL data source's query as a dataset and preview it."""
    return ok(svc.materialize_source(user.tenant_id, user.user_id, source_id, body.sql, body.name))


@router.post("/datasets", status_code=201)
async def import_file(
    file: UploadFile = File(...),
    name: str = Form(...),
    mapping: str = Form(...),
    user: CurrentUser = Depends(_WRITE),
):
    """Import production runs from an uploaded CSV or Excel file with the confirmed column mapping (multipart: file, name, mapping JSON)."""
    try:
        mp = json.loads(mapping)
        if not isinstance(mp, dict):
            raise ValueError
    except ValueError:
        raise AppError("quality_mapping_invalid", "Column mapping is not valid JSON.", status_code=422,
                       params={"field": "mapping", "problem": "not_json", "reason": "not_json"}) from None
    return ok(svc.import_file(user.tenant_id, user.user_id, name, await _read_upload(file, user.tenant_id),
                              file.filename or "", mp))


@router.post("/datasets/from-dataset", status_code=201)
def import_from_dataset(body: FromDatasetBody, user: CurrentUser = Depends(_WRITE)):
    """Import production runs from an existing dataset (such as a materialized SQL query) with the confirmed column mapping."""
    return ok(svc.import_dataset(user.tenant_id, user.user_id, body.name, body.dataset_id,
                                 body.mapping.model_dump()))


@router.get("/datasets")
def list_datasets(user: CurrentUser = Depends(_READ)):
    """List the production datasets of the company, with whether each has been analyzed."""
    return ok(svc.list_datasets(user.tenant_id))


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, user: CurrentUser = Depends(_READ)):
    """One production dataset: its mapping, parameters, rejected-row counts and settings."""
    return ok(svc.get_dataset(user.tenant_id, dataset_id))


@router.patch("/datasets/{dataset_id}/settings")
def update_settings(dataset_id: str, body: SettingsBody, user: CurrentUser = Depends(_WRITE)):
    """Set the target scrap percentage and the number of baseline runs used for control limits. A field left out keeps its value; an explicit null clears it."""
    return ok(svc.update_settings(user.tenant_id, dataset_id, body.model_dump(exclude_unset=True)))


@router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: str, user: CurrentUser = Depends(_WRITE)):
    """Delete a production dataset with its runs and analysis. Core inventory data is untouched."""
    svc.delete_dataset(user.tenant_id, user.user_id, dataset_id)
    return ok({"deleted": True})


@router.get("/datasets/{dataset_id}/runs")
def list_runs(dataset_id: str, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
              user: CurrentUser = Depends(_READ)):
    """The stored production runs of a dataset, newest first."""
    return ok(svc.list_runs(user.tenant_id, dataset_id, limit, offset))


@router.post("/datasets/{dataset_id}/analyze")
def analyze(dataset_id: str, user: CurrentUser = Depends(_WRITE)):
    """Run the scrap model, influence, process-control and lot-effect analysis and store it. Refuses with a code when the data cannot support it."""
    return ok(svc.analyze(user.tenant_id, user.user_id, dataset_id))


@router.get("/datasets/{dataset_id}/analysis")
def get_analysis(dataset_id: str, user: CurrentUser = Depends(_READ)):
    """The latest stored analysis of a dataset, or its stored refusal code."""
    return ok(svc.get_analysis(user.tenant_id, dataset_id))


@router.post("/datasets/{dataset_id}/narrative")
def narrative(dataset_id: str, body: NarrativeBody, user: CurrentUser = Depends(_WRITE)):
    """A short plain-language summary of the findings; written by AI when available, otherwise the rule-based findings."""
    return ok(svc.narrative(user.tenant_id, dataset_id, body.lang))


@router.get("/datasets/{dataset_id}/material-impact")
def material_impact(dataset_id: str, user: CurrentUser = Depends(_READ)):
    """Read-only: what predicted scrap means for raw-material use through the bill of materials. Changes no purchase recommendation."""
    # Each material's stock on hand is summed over the warehouses the caller may see.
    return ok(svc.material_impact(user.tenant_id, dataset_id,
                                  visible=lambda rows: wscope.filter_rows(user, rows)))
