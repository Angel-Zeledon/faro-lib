"""
Session configuration routes — each endpoint corresponds to one wizard step.

Step flow:
  POST /sessions/{id}/dataset            → attach dataset
  GET  /sessions/{id}/inspect            → inspect + profile dataset
  GET  /sessions/{id}/health             → pre-training data health score + LLM diagnosis
  POST /sessions/{id}/configure/columns  → choose date/target/sku columns
  GET  /sessions/{id}/configure/columns
  POST /sessions/{id}/configure/features → configure feature engineering
  GET  /sessions/{id}/configure/features
  POST /sessions/{id}/configure/models   → select models + hyperparameters
  GET  /sessions/{id}/configure/models
  POST /sessions/{id}/configure/validation → training strategy
  GET  /sessions/{id}/configure/validation
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.datasets import service as ds_svc
from backend.datasets.service import get_dataset, update_stats
from backend.db import session_store
from backend.errors import AppError, internal_error
from backend.schemas.common import ok
from backend.schemas.configuration import (
    AttachDatasetRequest, BusinessConfigRequest, CanonicalColumnsRequest,
    ColumnsConfigRequest, FeaturesConfigRequest, ForecastConfigRequest,
    GuidedReadingRequest, ModelsConfigRequest, RemediationsRequest, ValidationConfigRequest,
)
from backend.sessions import service as session_svc

log = logging.getLogger(__name__)

router = APIRouter(tags=["configuration"])


def _get_session_or_404(tenant_id: str, session_id: str) -> dict:
    s = session_svc.get_session(tenant_id, session_id)
    if not s:
        raise AppError("session_not_found", "Session not found", status_code=404)
    return s


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Partial-save merge ─────────────────────────────────────────────────────
#
# Every wizard step posts one config blob, and a client is free to post only
# the fields its screen owns. `model_dump()` cannot serve that: it fills every
# omitted field with the schema default, so by the time a handler sees the dict
# "the client did not send lead_time_days" and "the client sent 7" are the same
# thing — and writing that dict wholesale reverted whatever the user had
# configured from another screen, while answering 200 with the reverted values.
# `model_dump(exclude_unset=True)` is what keeps the two apart (verified against
# pydantic 2.13.4 through FastAPI's own validation path: an omitted field is
# absent from the dump, a field sent with a value equal to its default is
# present in it).

def _apply_patch(base: dict, patch: dict, model: BaseModel) -> dict:
    """Overlay `patch` onto `base`, descending into nested request models."""
    merged = dict(base)
    for key, value in patch.items():
        sub = getattr(model, key, None)
        current = merged.get(key)
        # A nested request model gets the same treatment one level down: a body
        # that sets only `outlier_config.n_sigma` must not blank the rest of the
        # stored outlier config. Plain `Dict[...]` fields are deliberately NOT
        # deep-merged — canonical_mapping, hyperparameters, transforms and the
        # per-SKU override maps are user-supplied collections, and merging them
        # would make removing a key impossible.
        if isinstance(sub, BaseModel) and isinstance(value, dict) and isinstance(current, dict):
            merged[key] = _apply_patch({**sub.model_dump(), **current}, value, sub)
        else:
            merged[key] = value
    return merged


def _merge_config(body: BaseModel, stored: Optional[dict]) -> dict:
    """Build the config to persist from a body that may name only SOME fields.

    Three layers, lowest priority first:

      1. the schema defaults — this is what makes the FIRST save of a session
         (nothing stored yet) produce a COMPLETE, valid config rather than a
         one-key blob the training runner would later read holes out of. It
         also back-fills fields added to the schema after `stored` was written.
      2. whatever is already stored — everything the user configured earlier.
      3. the fields THIS request actually set.

    An explicit `null` counts as layer 3: pydantic records the key as set, so
    clearing a field on purpose still works.
    """
    return _apply_patch(
        {**body.model_dump(), **(stored or {})},
        body.model_dump(exclude_unset=True),
        body,
    )


def _persist_config(tenant_id: str, session_id: str, field: str, config: dict) -> dict:
    """Write a config blob and return what the database now holds.

    The response echoes THIS, not the request body — a client that trusts the
    echo is how the full-replace bug stayed invisible for so long. A write that
    comes back empty is reported as a failure instead of being echoed as a save.
    """
    stored = session_store.set_field(tenant_id, session_id, field, config)
    if stored is None:
        raise HTTPException(500, f"Configuration '{field}' could not be saved.")
    return stored


def _run_granularity_detection(
    tenant_id: str, dataset_id: str, date_col: Optional[str], group_col: Optional[str],
) -> Optional[dict]:
    """
    Reload the dataset file and re-classify per-SKU granularity using the
    user's CONFIRMED columns. Used by configure_columns as a safety net over
    the profiler's auto-detection at /inspect time — if the user corrects the
    date/SKU mapping, a conflict that wasn't visible before (or one that was
    a false positive) must be caught before training. Non-fatal: returns None
    (and logs) if the file can't be reloaded, since re-validation is a safety
    net, not a hard requirement to save the column configuration.
    """
    try:
        import os
        ds_meta = get_dataset(tenant_id, dataset_id)
        if not ds_meta or not os.path.exists(ds_meta["file_path"]):
            return None
        from forecasting_core.engine import ForecastEngine
        from forecasting_core.data.profiler import DataProfiler
        engine = ForecastEngine()
        engine.load_data(ds_meta["file_path"])
        return DataProfiler().detect_granularity(engine._df, date_col, group_col)
    except Exception as e:
        log.warning("granularity re-validation failed dataset=%s: %s", dataset_id, e)
        return None


# ── Dataset attachment ─────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/dataset")
def attach_dataset(
    session_id: str,
    body: AttachDatasetRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _get_session_or_404(user.tenant_id, session_id)
    ds = get_dataset(user.tenant_id, body.dataset_id)
    if not ds:
        raise AppError("dataset_not_found", "Dataset not found", status_code=404)

    session = session_svc.attach_dataset(user.tenant_id, session_id, body.dataset_id)
    if session["status"] == "DRAFT":
        try:
            session = session_svc.transition(user.tenant_id, session_id, "DATASET_LOADED", "inspect")
        except ValueError:
            pass
    return ok(session)


# ── Inspection ─────────────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/inspect")
def inspect_dataset(
    session_id: str,
    user: CurrentUser = Depends(get_current_user),
):
    s = _get_session_or_404(user.tenant_id, session_id)
    if not s.get("dataset_id"):
        raise AppError(
            "session_no_dataset",
            "No dataset attached. POST /sessions/{id}/dataset first.",
            status_code=400,
        )

    cached = session_store.get_field(user.tenant_id, session_id, "inspection")
    if cached:
        return ok(cached)

    ds_meta = get_dataset(user.tenant_id, s["dataset_id"])
    if not ds_meta:
        raise AppError(
            "dataset_file_missing", "Dataset file not found", status_code=404,
            params={"session": s["name"]},
        )

    import os
    if not os.path.exists(ds_meta["file_path"]):
        raise AppError(
            "dataset_file_missing",
            f"Dataset file not found on disk. Please re-upload the file for session '{s['name']}'.",
            status_code=404,
            params={"session": s["name"]},
        )

    try:
        from forecasting_core.engine import ForecastEngine
        from forecasting_core.data.profiler import DataProfiler
        engine = ForecastEngine()
        engine.load_data(ds_meta["file_path"])
        profile = engine.get_profile()
        col_options = engine.get_column_options()
        config_schema = engine.get_config_schema()

        profiler = DataProfiler()
        canonical_suggestions = profiler.get_canonical_mapping(engine._df)

        recommended = (profile or {}).get("recommended", {})
        granularity = profiler.detect_granularity(
            engine._df, recommended.get("date"), recommended.get("group"),
        )

        inspection = {
            "profile": profile,
            "column_options": col_options,
            "canonical_suggestions": canonical_suggestions,
            "config_schema": config_schema,
            "granularity": granularity,
            "inspected_at": _now(),
        }
        # The guided-upload reading of the same file, and the record of what was
        # already done to it. A guide that fails must say so (`guidance_error`):
        # an absent field would read as "nothing to ask".
        from backend.guided import service as guided_svc
        from backend.dataframes.guided import analyze_file
        try:
            inspection["guidance"] = analyze_file(ds_meta["file_path"], {})
            inspection["guidance_error"] = None
        except Exception as e:  # noqa: BLE001 - reported, never swallowed
            log.warning("guided reading failed session=%s: %s", session_id, e)
            inspection["guidance"] = None
            # A code: the screen says the guide could not run; the cause is in the log.
            inspection["guidance_error"] = "guided_reading_failed"
        inspection["guided_reading"] = guided_svc.applied(user.tenant_id, session_id)
        session_store.set_field(user.tenant_id, session_id, "inspection", inspection)

        if profile:
            # n_rows lives under profile["stats"], not at the top level, so this
            # stored 0 for every dataset ever uploaded — and the "use a file you
            # already uploaded" picker then advertised "8.0 MB · 0 filas", which
            # reads as a broken file. column_count worked only because
            # `columns` IS top-level.
            update_stats(
                user.tenant_id, s["dataset_id"],
                row_count=int((profile.get("stats") or {}).get("n_rows") or 0),
                column_count=len(profile.get("columns", {})),
            )

        # Decide on the status as it is NOW, not as it was when this request
        # began: reading a large file takes minutes, a request the browser gave
        # up on keeps running, and a retry started meanwhile finds the session
        # already INSPECTED. That answered 500 "INSPECTED → INSPECTED" after
        # redoing all the work (2026-11-03). The other reading's transition
        # stands; this one's result is just as valid.
        current = session_svc.get_session(user.tenant_id, session_id) or {}
        if current.get("status") == "DATASET_LOADED":
            try:
                session_svc.transition(user.tenant_id, session_id, "INSPECTED", "columns")
            except ValueError:
                after = (session_svc.get_session(user.tenant_id, session_id) or {}).get("status")
                if after != "INSPECTED":
                    raise

        return ok(inspection)

    except ImportError:
        raise HTTPException(status_code=503, detail="ML library not available")
    except Exception as e:
        from backend.dataframes.analysis import read_error_message
        kind = read_error_message(e)
        if kind == "empty":
            raise AppError(
                "dataset_file_empty",
                f"The file for session '{s['name']}' is empty or has no columns. "
                "Upload a CSV file with at least a header row and data.",
                status_code=422,
                params={"session": s["name"]},
            )
        if kind == "parser":
            log.warning("unreadable file session=%s: %s", session_id, e)
            raise AppError(
                "dataset_file_unreadable",
                f"Could not read the file for session '{s['name']}': invalid CSV format. "
                "Make sure the file is not corrupted and try again.",
                status_code=422,
                params={"session": s["name"]},
            )
        raise internal_error(e, "Inspection failed")


# ── Pre-training gate ──────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/data-gate")
def get_data_gate(session_id: str, user: CurrentUser = Depends(get_current_user)):
    """What is wrong with this file, and what the user may do about it.

    Evaluated against the CONFIRMED column mapping when there is one, so the
    panel the user answers is the same computation `POST /train` enforces.
    Falls back to the profiler's own recommendation before the mapping step.
    """
    from backend.sessions import data_gate as gate_svc

    _get_session_or_404(user.tenant_id, session_id)
    result = gate_svc.evaluate(user.tenant_id, session_id)
    if result is None:
        raise AppError(
            "session_no_dataset",
            "No dataset attached. POST /sessions/{id}/dataset first.",
            status_code=400,
        )
    chosen = gate_svc.chosen_remediations(user.tenant_id, session_id)
    from forecasting_core.data import gate as gate_mod
    return ok({
        **result,
        "chosen_remediations": chosen,
        "unresolved": gate_mod.unresolved(result, chosen),
    })


@router.post("/sessions/{session_id}/configure/remediations")
def configure_remediations(
    session_id: str,
    body: RemediationsRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Record how the user chose to handle each blocking-but-fixable finding.

    Choices are validated against the LIVE gate, not against a static list: an
    option that does not answer a finding this file actually has would sit in
    the config looking like a decision and change nothing at training time.
    """
    from backend.sessions import data_gate as gate_svc

    _get_session_or_404(user.tenant_id, session_id)
    result = gate_svc.evaluate(user.tenant_id, session_id)
    if result is None:
        raise AppError(
            "session_no_dataset",
            "No dataset attached. POST /sessions/{id}/dataset first.",
            status_code=400,
        )

    offered = {
        issue["type"]: {o["code"] for o in issue.get("remediations", [])}
        for issue in result.get("issues", [])
    }
    rejected = [
        f"{issue_type}={code}"
        for issue_type, code in body.remediations.items()
        if code not in offered.get(issue_type, set())
    ]
    if rejected:
        raise AppError(
            "remediation_not_offered",
            "These choices do not answer any finding in this file: "
            f"{', '.join(rejected)}.",
            status_code=422,
            params={"choices": ", ".join(rejected)},
        )

    stored = dict(session_store.get_field(user.tenant_id, session_id, "columns_cfg") or {})
    merged = {**(stored.get("remediations") or {}), **body.remediations}
    stored["remediations"] = merged
    stored["remediations_configured_at"] = _now()
    stored["remediations_configured_by"] = user.user_id
    session_store.set_field(user.tenant_id, session_id, "columns_cfg", stored)
    # How the FILE is written (e.g. "1.250") is remembered on the dataset so
    # the next load of the same source does not ask again.
    s = _get_session_or_404(user.tenant_id, session_id)
    if s.get("dataset_id"):
        from backend.datasets.service import remember_format_answers
        remember_format_answers(user.tenant_id, s["dataset_id"], body.remediations)

    from forecasting_core.data import gate as gate_mod
    return ok({
        "remediations": merged,
        "unresolved": gate_mod.unresolved(result, merged),
    })


@router.get("/sessions/{session_id}/configure/remediations")
def get_remediations(session_id: str, user: CurrentUser = Depends(get_current_user)):
    from backend.sessions import data_gate as gate_svc

    _get_session_or_404(user.tenant_id, session_id)
    return ok({"remediations": gate_svc.chosen_remediations(user.tenant_id, session_id)})


# ── Guided upload ──────────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/guided-reading")
def get_guided_reading(
    session_id: str,
    decisions: Optional[str] = Query(None, description="JSON object: the answers so far"),
    mapping: Optional[str] = Query(None, description="JSON object: a mapping to check"),
    user: CurrentUser = Depends(get_current_user),
):
    """What the guide makes of the ORIGINAL file, given the answers so far.

    Read-only and repeatable: the wizard calls it again after each answer, so the
    conversation moves one question at a time. Also returns the record of any
    fixes already applied to this session's file.
    """
    from backend.guided import service as guided_svc

    s = _get_session_or_404(user.tenant_id, session_id)
    report = guided_svc.preview(
        user.tenant_id, s,
        guided_svc.parse_json_param(decisions, "decisions"),
        guided_svc.parse_json_param(mapping, "mapping"),
    )
    return ok({"report": report, "applied": guided_svc.applied(user.tenant_id, session_id)})


@router.post("/sessions/{session_id}/configure/guided-reading")
def configure_guided_reading(
    session_id: str,
    body: GuidedReadingRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Apply the guide's fixes as a recorded, deterministic transformation.

    Writes a NEW dataset (the original is never modified), re-attaches the
    session to it and stores the fix list with the session. Refuses with
    `guided_reading_not_ready` while any question is open or the file is
    unusable, so a half-answered conversation can never change the data.
    `revert` re-attaches the original file.
    """
    from backend.guided import service as guided_svc

    s = _get_session_or_404(user.tenant_id, session_id)
    result = guided_svc.apply(user.tenant_id, user.user_id, s, body.decisions,
                              body.mapping, revert=body.revert)
    return ok(result)


# ── Columns ────────────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/configure/columns")
def configure_columns(
    session_id: str,
    body: dict,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    from pydantic import ValidationError

    # Determine request schema from body shape. Validate old-style schema eagerly
    # (before the session lookup) so that missing required fields return 422 rather
    # than 404 from the resource check below.
    is_canonical = "canonical_mapping" in body
    if not is_canonical:
        try:
            _req_pre = ColumnsConfigRequest(**body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors())

    s = _get_session_or_404(user.tenant_id, session_id)
    inspection = session_store.get_field(user.tenant_id, session_id, "inspection") or {}
    real_columns = [c["name"] for c in inspection.get("profile", {}).get("columns", [])]

    # This endpoint accepts two different schemas, so a partial save may only
    # merge onto a stored config of the SAME shape. Merging a canonical body
    # onto an old-style blob (or the reverse) would leave both vocabularies in
    # one row, and the runner reads whichever it finds first.
    stored_cols = session_store.get_field(user.tenant_id, session_id, "columns_cfg") or {}
    stored_is_canonical = stored_cols.get("schema_version") == "canonical_v1"
    merge_base = stored_cols if stored_cols and stored_is_canonical == is_canonical else None

    if is_canonical:
        # The wizard's column-mapping step is where a user lands here, so both
        # failures share one code and carry what is wrong as `reason`: each field
        # and its problem for a body of the wrong shape (not `str(exc)`, which
        # echoes the values and the library's links); our own sentence for a
        # mapping that does not fit the file.
        try:
            req = CanonicalColumnsRequest(**body)
        except ValidationError as exc:
            reason = "; ".join(f"{'.'.join(str(p) for p in err['loc']) or 'body'}: {err['msg']}"
                               for err in exc.errors())
            raise AppError(
                "columns_config_invalid", f"The column mapping is not valid: {reason}",
                status_code=422, params={"reason": reason},
            )
        try:
            req.validate_required(real_columns)
        except ValueError as e:
            raise AppError(
                "columns_config_invalid", str(e), status_code=422,
                params={"reason": str(e)},
            )
        config = {
            **_merge_config(req, merge_base),
            "schema_version": "canonical_v1",
            "configured_at":  _now(),
            "configured_by":  user.user_id,
        }
    else:
        req_old = _req_pre  # reuse validated instance from early check

        def _require_column(value: Optional[str], field_label: str):
            if not value or not value.strip():
                raise AppError(
                    "column_required",
                    f"The '{field_label}' column is required and was not provided. "
                    f"Select one of the available columns: {', '.join(real_columns)}.",
                    status_code=422,
                    # Lower-cased so the param is a stable token ("date",
                    # "target") the frontend can name in Spanish, not a label
                    # it would have to render in English.
                    params={
                        "field": field_label.lower(),
                        "columns": ", ".join(real_columns),
                    },
                )
            if real_columns and value not in real_columns:
                raise AppError(
                    "column_not_in_file",
                    f"Column '{value}' does not exist in the uploaded file. "
                    f"Available columns: {', '.join(real_columns)}.",
                    status_code=422,
                    params={"column": value, "columns": ", ".join(real_columns)},
                )

        _require_column(req_old.date_column, "Date")
        _require_column(req_old.target_column, "Target")
        if req_old.sku_column is not None and req_old.sku_column.strip():
            if real_columns and req_old.sku_column not in real_columns:
                raise AppError(
                    "column_not_in_file",
                    f"Column '{req_old.sku_column}' (SKU) does not exist in the uploaded file. "
                    f"Available columns: {', '.join(real_columns)}.",
                    status_code=422,
                    params={"column": req_old.sku_column, "columns": ", ".join(real_columns)},
                )
        config = {
            **_merge_config(req_old, merge_base),
            "configured_at": _now(),
            "configured_by": user.user_id,
        }

    config = _persist_config(user.tenant_id, session_id, "columns_cfg", config)
    if s["status"] in ("INSPECTED", "COLUMNS_CONFIGURED", "FEATURES_CONFIGURED",
                        "MODELS_CONFIGURED", "COMPLETED", "FAILED"):
        try:
            session_svc.transition(user.tenant_id, session_id, "COLUMNS_CONFIGURED", "features")
        except ValueError:
            pass

    confirmed_date  = config.get("date_column") or (config.get("canonical_mapping") or {}).get("date")
    confirmed_group = config.get("sku_column") or (config.get("canonical_mapping") or {}).get("sku")
    granularity = _run_granularity_detection(user.tenant_id, s["dataset_id"], confirmed_date, confirmed_group)

    response = dict(config)
    if granularity is not None:
        response["granularity"] = granularity

    return ok(response)


@router.get("/sessions/{session_id}/configure/columns")
def get_columns_config(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    return ok(session_store.get_field(user.tenant_id, session_id, "columns_cfg"))


# ── Features ───────────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/configure/features")
def configure_features(
    session_id: str,
    body: FeaturesConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    s = _get_session_or_404(user.tenant_id, session_id)
    stored = session_store.get_field(user.tenant_id, session_id, "features_cfg")
    config = {**_merge_config(body, stored), "configured_at": _now()}
    config = _persist_config(user.tenant_id, session_id, "features_cfg", config)

    if s["status"] in ("COLUMNS_CONFIGURED", "FEATURES_CONFIGURED",
                        "MODELS_CONFIGURED", "COMPLETED", "FAILED"):
        try:
            session_svc.transition(user.tenant_id, session_id, "FEATURES_CONFIGURED", "models")
        except ValueError:
            pass
    return ok(config)


@router.get("/sessions/{session_id}/configure/features")
def get_features_config(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    return ok(session_store.get_field(user.tenant_id, session_id, "features_cfg"))


# ── Models ─────────────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/configure/models")
def configure_models(
    session_id: str,
    body: ModelsConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    s = _get_session_or_404(user.tenant_id, session_id)
    stored = session_store.get_field(user.tenant_id, session_id, "models_cfg")
    config = {**_merge_config(body, stored), "configured_at": _now()}
    config = _persist_config(user.tenant_id, session_id, "models_cfg", config)

    if s["status"] in ("FEATURES_CONFIGURED", "MODELS_CONFIGURED",
                        "COMPLETED", "FAILED", "CANCELLED"):
        try:
            session_svc.transition(user.tenant_id, session_id, "MODELS_CONFIGURED", "validation")
        except ValueError:
            pass
    return ok(config)


@router.get("/sessions/{session_id}/configure/models")
def get_models_config(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    return ok(session_store.get_field(user.tenant_id, session_id, "models_cfg"))


# ── Validation ─────────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/configure/validation")
def configure_validation(
    session_id: str,
    body: ValidationConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _get_session_or_404(user.tenant_id, session_id)
    stored = session_store.get_field(user.tenant_id, session_id, "validation_cfg")
    config = {**_merge_config(body, stored), "configured_at": _now()}
    return ok(_persist_config(user.tenant_id, session_id, "validation_cfg", config))


@router.get("/sessions/{session_id}/configure/validation")
def get_validation_config(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    return ok(session_store.get_field(user.tenant_id, session_id, "validation_cfg"))


# ── Full session config summary ────────────────────────────────────────────

@router.get("/sessions/{session_id}/config-summary")
def get_config_summary(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    cfg = session_store.get_all_configs(user.tenant_id, session_id)
    return ok({
        "dataset": cfg.get("dataset_ref"),
        "columns": cfg.get("columns_cfg"),
        "features": cfg.get("features_cfg"),
        "models": cfg.get("models_cfg"),
        "validation": cfg.get("validation_cfg"),
    })


# ── Combined upload + attach (Frontend alias) ─────────────────────────────

@router.post("/sessions/{session_id}/upload", status_code=201)
async def upload_and_attach(
    session_id: str,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_analyst_or_above),
):
    s = _get_session_or_404(user.tenant_id, session_id)

    try:
        meta = await ds_svc.upload_dataset(user.tenant_id, user.user_id, file)
    except AppError:
        # Already carries its own code/params — wrapping it would strip them.
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    session_svc.attach_dataset(user.tenant_id, session_id, meta["id"])
    # Invalidate cached inspection
    session_store.clear_field(user.tenant_id, session_id, "inspection")

    if s["status"] == "DRAFT":
        try:
            session_svc.transition(user.tenant_id, session_id, "DATASET_LOADED", "inspect")
        except ValueError:
            pass

    return ok(ds_svc.for_client(meta))


# ── Frontend alias routes ─────────────────────────────────────────────────

@router.get("/sessions/{session_id}/profile")
def get_profile_alias(session_id: str, user: CurrentUser = Depends(get_current_user)):
    return inspect_dataset(session_id, user)


@router.get("/sessions/{session_id}/columns")
def get_columns_alias(session_id: str, user: CurrentUser = Depends(get_current_user)):
    return get_columns_config(session_id, user)


@router.post("/sessions/{session_id}/columns")
def post_columns_alias(
    session_id: str,
    body: dict,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    return configure_columns(session_id, body, user)


@router.post("/sessions/{session_id}/config/features")
def config_features_alias(
    session_id: str,
    body: FeaturesConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    return configure_features(session_id, body, user)


@router.post("/sessions/{session_id}/config/training")
def config_training_alias(
    session_id: str,
    body: ValidationConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    return configure_validation(session_id, body, user)


@router.post("/sessions/{session_id}/config/models")
def config_models_alias(
    session_id: str,
    body: ModelsConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    return configure_models(session_id, body, user)


# ── New config endpoints ───────────────────────────────────────────────────

@router.post("/sessions/{session_id}/config/forecast")
def configure_forecast(
    session_id: str,
    body: ForecastConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _get_session_or_404(user.tenant_id, session_id)
    stored = session_store.get_field(user.tenant_id, session_id, "forecast_cfg")
    config = {**_merge_config(body, stored), "configured_at": _now()}
    return ok(_persist_config(user.tenant_id, session_id, "forecast_cfg", config))


@router.get("/sessions/{session_id}/config/forecast")
def get_forecast_config(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    return ok(session_store.get_field(user.tenant_id, session_id, "forecast_cfg"))


@router.post("/sessions/{session_id}/config/business")
def configure_business(
    session_id: str,
    body: BusinessConfigRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _get_session_or_404(user.tenant_id, session_id)
    stored = session_store.get_field(user.tenant_id, session_id, "business_cfg")
    config = {**_merge_config(body, stored), "configured_at": _now()}
    return ok(_persist_config(user.tenant_id, session_id, "business_cfg", config))


@router.get("/sessions/{session_id}/config/business")
def get_business_config(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _get_session_or_404(user.tenant_id, session_id)
    return ok(session_store.get_field(user.tenant_id, session_id, "business_cfg"))


# ── Data Health Check ──────────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/health")
def get_data_health(
    session_id: str,
    refresh: bool = Query(False, description="Force re-analysis even if cached"),
    user: CurrentUser = Depends(get_current_user),
):
    """
    Pre-training data health check.

    Runs DataQualityChecker on the uploaded dataset using auto-detected or
    user-configured columns. Returns a global health score (0–100), a per-SKU
    breakdown, and an optional LLM narrative diagnosis.

    Result is cached inside the 'inspection' blob. Re-uploading the dataset
    or passing ?refresh=true forces a fresh analysis.
    """
    s = _get_session_or_404(user.tenant_id, session_id)

    if not s.get("dataset_id"):
        raise AppError(
            "session_no_dataset",
            "No dataset attached. POST /sessions/{id}/dataset first.",
            status_code=400,
        )

    inspection = session_store.get_field(user.tenant_id, session_id, "inspection")
    if not inspection:
        raise AppError(
            "dataset_not_inspected",
            "Dataset not inspected yet. Call GET /sessions/{id}/inspect first.",
            status_code=400,
        )

    if not refresh and inspection.get("health"):
        return ok(inspection["health"])

    # Resolve columns: prefer user-configured, fall back to profiler recommendations
    col_cfg    = session_store.get_field(user.tenant_id, session_id, "columns_cfg") or {}
    recommended = inspection.get("profile", {}).get("recommended", {})

    dt_col     = col_cfg.get("date_column")   or recommended.get("date")
    target_col = col_cfg.get("target_column") or recommended.get("target")
    group_col  = col_cfg.get("sku_column")    or recommended.get("group")

    if not dt_col or not target_col:
        raise AppError(
            "columns_not_configured",
            "Cannot determine date/target columns. "
            "Call GET /sessions/{id}/inspect first, or configure columns via "
            "POST /sessions/{id}/configure/columns.",
            status_code=400,
        )

    ds_meta = get_dataset(user.tenant_id, s["dataset_id"])
    if not ds_meta:
        raise AppError(
            "dataset_file_missing", "Dataset file not found on disk", status_code=404,
            params={"session": s["name"]},
        )

    try:
        from backend.dataframes.io import read_dataframe
        fp = ds_meta["file_path"]
        df = read_dataframe(fp)
    except Exception as exc:
        raise internal_error(exc, "Could not load dataset")

    try:
        from forecasting_core.data.quality import DataQualityChecker
        checker = DataQualityChecker(
            dt_col=dt_col,
            target_col=target_col,
            group_col=group_col,
            min_history=20,
            seasonal_period=7,
        )
        reports = checker.check(df)
    except ImportError:
        raise HTTPException(503, "forecasting_core not available")
    except Exception as exc:
        raise internal_error(exc, "Quality check failed")

    sku_reports = {sku: r.to_dict() for sku, r in reports.items()}

    # Weighted global score (by series length)
    total_rows = sum(r.n_rows for r in reports.values())
    if total_rows > 0:
        global_score = sum(
            r.quality_score * r.n_rows for r in reports.values()
        ) / total_rows
    else:
        global_score = 0.0
    global_score = round(global_score, 1)

    if global_score >= 75:
        status = "HEALTHY"
        can_train = True
    elif global_score >= 40:
        status = "NEEDS_ATTENTION"
        can_train = True
    else:
        status = "POOR"
        can_train = False

    # Diagnosis runs on the local LLM; it returns None gracefully if unavailable.
    diagnosis, diagnosis_reason = _llm_health_narrative(
        global_score, status, sku_reports,
        inspection.get("profile", {}),
        tenant_id=user.tenant_id,
    )

    report = {
        "global_score":  global_score,
        "status":        status,
        "can_train":     can_train,
        "n_skus":        len(sku_reports),
        "sku_reports":   sku_reports,
        "diagnosis":     diagnosis,
        # Why there is no written diagnosis: a provider code when the
        # company's own AI provider failed, else "not_configured"/"llm_error".
        "diagnosis_degraded": diagnosis is None,
        "diagnosis_reason":   diagnosis_reason,
        "columns_used":  {"date": dt_col, "target": target_col, "group": group_col},
        "analyzed_at":   _now(),
    }

    # Cache inside existing inspection blob (no DB migration needed)
    updated = {**inspection, "health": report}
    session_store.set_field(user.tenant_id, session_id, "inspection", updated)

    return ok(report)


# ── Dataset Analysis ──────────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/analysis")
def get_dataset_analysis(
    session_id: str,
    user: CurrentUser = Depends(get_current_user),
):
    """Rich dataset analysis for the pre-column wizard step."""
    try:
        return _get_dataset_analysis_impl(session_id, user)
    except (AppError, HTTPException):
        # AppError is a ValueError, not an HTTPException — without it listed
        # here the impl's own 404/400 codes would be swallowed by the catch-all
        # below and re-raised as a 500.
        raise
    except Exception as exc:
        log.exception(f"Unhandled error in analysis for session {session_id}")
        raise internal_error(exc, "Analysis failed") from exc


def _get_dataset_analysis_impl(session_id: str, user):
    s = _get_session_or_404(user.tenant_id, session_id)

    inspection = session_store.get_field(user.tenant_id, session_id, "inspection")
    if not inspection:
        raise AppError(
            "dataset_not_inspected",
            "Dataset not inspected yet. Call GET /sessions/{id}/inspect first.",
            status_code=400,
        )

    cached = inspection.get("analysis")
    if cached:
        return ok(cached)

    if not s.get("dataset_id"):
        raise AppError(
            "session_no_dataset", "No dataset attached.", status_code=400,
        )

    ds_meta = get_dataset(user.tenant_id, s["dataset_id"])
    if not ds_meta:
        raise AppError("dataset_not_found", "Dataset not found", status_code=404)

    import os
    fp = ds_meta["file_path"]
    if not os.path.exists(fp):
        raise AppError(
            "dataset_file_missing", "Dataset file not found on disk", status_code=404,
            params={"session": s["name"]},
        )

    col_cfg    = session_store.get_field(user.tenant_id, session_id, "columns_cfg") or {}
    recommended = inspection.get("profile", {}).get("recommended", {})

    dt_col     = col_cfg.get("date_column")   or recommended.get("date")
    target_col = col_cfg.get("target_column") or recommended.get("target")
    group_col  = col_cfg.get("sku_column")    or recommended.get("group")

    from backend.dataframes.analysis import analyze_dataset
    try:
        result = {
            **analyze_dataset(
                fp, dt_col, target_col, group_col,
                freq_label=recommended.get("freq", "unknown"),
            ),
            "analyzed_at": _now(),
        }
    except Exception as exc:
        raise internal_error(exc, "Could not load dataset")

    try:
        session_store.set_field(user.tenant_id, session_id, "inspection", {**inspection, "analysis": result})
    except Exception as exc:
        log.warning(f"Could not cache analysis for session {session_id}: {exc}")
    return ok(result)


# ── Model Hyperparameter Schemas ───────────────────────────────────────────────

_MODEL_HYPERPARAMS: dict = {
    "lightgbm": [
        {"name": "n_estimators",     "type": "int",   "default": 300,  "min": 50,    "max": 2000, "desc": "Number of boosting iterations"},
        {"name": "learning_rate",    "type": "float", "default": 0.05, "min": 0.001, "max": 0.5,  "desc": "Step size shrinkage — lower = more robust, slower"},
        {"name": "num_leaves",       "type": "int",   "default": 31,   "min": 10,    "max": 300,  "desc": "Max leaves per tree — controls complexity"},
        {"name": "max_depth",        "type": "int",   "default": -1,   "min": -1,    "max": 20,   "desc": "Max tree depth (-1 = unlimited)"},
        {"name": "min_child_samples","type": "int",   "default": 20,   "min": 1,     "max": 200,  "desc": "Min observations per leaf — reduces overfit"},
        {"name": "feature_fraction", "type": "float", "default": 0.8,  "min": 0.1,   "max": 1.0,  "desc": "Fraction of features used per tree"},
        {"name": "bagging_fraction", "type": "float", "default": 0.8,  "min": 0.1,   "max": 1.0,  "desc": "Row sampling fraction per iteration"},
        {"name": "lambda_l1",        "type": "float", "default": 0.0,  "min": 0.0,   "max": 10.0, "desc": "L1 regularization (sparsity)"},
        {"name": "lambda_l2",        "type": "float", "default": 0.0,  "min": 0.0,   "max": 10.0, "desc": "L2 regularization (weight decay)"},
    ],
    "xgboost": [
        {"name": "n_estimators",      "type": "int",   "default": 300,  "min": 50,    "max": 2000, "desc": "Number of trees"},
        {"name": "learning_rate",     "type": "float", "default": 0.05, "min": 0.001, "max": 0.5,  "desc": "Step size shrinkage (eta)"},
        {"name": "max_depth",         "type": "int",   "default": 6,    "min": 1,     "max": 15,   "desc": "Maximum tree depth"},
        {"name": "subsample",         "type": "float", "default": 0.8,  "min": 0.1,   "max": 1.0,  "desc": "Row sampling fraction"},
        {"name": "colsample_bytree",  "type": "float", "default": 0.8,  "min": 0.1,   "max": 1.0,  "desc": "Column sampling per tree"},
        {"name": "min_child_weight",  "type": "int",   "default": 1,    "min": 1,     "max": 50,   "desc": "Min sum of weights in a leaf"},
        {"name": "gamma",             "type": "float", "default": 0.0,  "min": 0.0,   "max": 5.0,  "desc": "Min loss reduction for node split"},
        {"name": "reg_alpha",         "type": "float", "default": 0.0,  "min": 0.0,   "max": 10.0, "desc": "L1 regularization"},
        {"name": "reg_lambda",        "type": "float", "default": 1.0,  "min": 0.0,   "max": 10.0, "desc": "L2 regularization"},
    ],
    "prophet": [
        {"name": "changepoint_prior_scale",  "type": "float",  "default": 0.05,        "min": 0.001, "max": 0.5,  "desc": "Flexibility of trend change points"},
        {"name": "seasonality_prior_scale",  "type": "float",  "default": 10.0,        "min": 0.1,   "max": 50.0, "desc": "Strength of seasonal components"},
        {"name": "holidays_prior_scale",     "type": "float",  "default": 10.0,        "min": 0.1,   "max": 50.0, "desc": "Strength of holiday effects"},
        {"name": "seasonality_mode",         "type": "select", "default": "additive",  "options": ["additive", "multiplicative"], "desc": "Additive vs multiplicative seasonality"},
        {"name": "n_changepoints",           "type": "int",    "default": 25,          "min": 5,     "max": 100,  "desc": "Number of potential trend changepoints"},
    ],
    "arima": [
        {"name": "max_p",                    "type": "int",    "default": 5,    "min": 0, "max": 10,  "desc": "Max autoregressive order"},
        {"name": "max_q",                    "type": "int",    "default": 5,    "min": 0, "max": 10,  "desc": "Max moving average order"},
        {"name": "max_d",                    "type": "int",    "default": 2,    "min": 0, "max": 3,   "desc": "Max differencing order"},
        {"name": "seasonal",                 "type": "bool",   "default": True,                      "desc": "Include seasonal ARIMA terms"},
        {"name": "information_criterion",    "type": "select", "default": "aic", "options": ["aic", "bic", "hqic"], "desc": "Model selection criterion"},
    ],
    "ets": [
        {"name": "error",            "type": "select", "default": "add", "options": ["add", "mul"],          "desc": "Error component type"},
        {"name": "trend",            "type": "select", "default": "add", "options": ["add", "mul", "none"],  "desc": "Trend component type"},
        {"name": "seasonal",         "type": "select", "default": "add", "options": ["add", "mul", "none"],  "desc": "Seasonal component type"},
        {"name": "seasonal_periods", "type": "int",    "default": 7,    "min": 2, "max": 365,               "desc": "Number of periods per season"},
    ],
    "croston": [
        {"name": "alpha",   "type": "float",  "default": 0.1,          "min": 0.01, "max": 0.5,                   "desc": "Smoothing parameter"},
        {"name": "variant", "type": "select", "default": "optimized",  "options": ["classic", "optimized", "sba"], "desc": "SBA variant reduces forecast bias"},
    ],
    "lstm": [
        {"name": "hidden_size",  "type": "int",   "default": 64,    "min": 16,     "max": 512,  "desc": "LSTM hidden units per layer"},
        {"name": "num_layers",   "type": "int",   "default": 2,     "min": 1,      "max": 5,    "desc": "Number of stacked LSTM layers"},
        {"name": "dropout",      "type": "float", "default": 0.2,   "min": 0.0,    "max": 0.5,  "desc": "Dropout rate between layers"},
        {"name": "epochs",       "type": "int",   "default": 50,    "min": 10,     "max": 200,  "desc": "Training epochs"},
        {"name": "learning_rate","type": "float", "default": 0.001, "min": 0.0001, "max": 0.01, "desc": "Adam optimizer learning rate"},
        {"name": "batch_size",   "type": "int",   "default": 32,    "min": 8,      "max": 256,  "desc": "Mini-batch size"},
    ],
}


@router.get("/sessions/{session_id}/models/hyperparams")
def get_model_hyperparams(
    session_id: str,
    user: CurrentUser = Depends(get_current_user),
):
    """Return hyperparameter schemas for all available models."""
    _get_session_or_404(user.tenant_id, session_id)
    return ok(_MODEL_HYPERPARAMS)


def _llm_health_narrative(
    global_score: float,
    status: str,
    sku_reports: dict,
    profile: dict,
    tenant_id: Optional[str] = None,
) -> tuple[Optional[dict], Optional[str]]:
    """Ask the tenant's model for a 3-field business-language diagnosis.
    Returns (diagnosis, None) or (None, reason code)."""
    from backend.ai.local_llm import LLMNotConfigured
    from backend.ai.providers.errors import ProviderError
    try:
        import json
        from backend.ai.local_llm import get_llm_client

        n_skus    = len(sku_reports)
        stats     = profile.get("stats", {})
        n_rows    = stats.get("n_rows", 0)
        date_min  = stats.get("date_min", "?")
        date_max  = stats.get("date_max", "?")

        low_score  = sum(1 for r in sku_reports.values() if r.get("quality_score", 100) < 50)
        intermit   = sum(1 for r in sku_reports.values() if r.get("is_intermittent", False))

        issues: list[str] = []
        for sku, r in list(sku_reports.items())[:10]:
            for w in r.get("warnings", []):
                issues.append(f"  - {sku}: {w}")
        issues_text = "\n".join(issues[:15]) if issues else "  - No critical issues found"

        prompt = (
            "You are a data quality auditor for a demand forecasting platform used by "
            "logistics and distribution companies.\n\n"
            f"Dataset summary:\n"
            f"- Global health score: {global_score}/100  (status: {status})\n"
            f"- Products/SKUs analyzed: {n_skus}\n"
            f"- Total rows: {n_rows:,}\n"
            f"- Date range: {date_min} to {date_max}\n"
            f"- SKUs with low data quality (score < 50): {low_score}\n"
            f"- Intermittent demand SKUs (high zero-ratio): {intermit}\n"
            f"- Issues detected:\n{issues_text}\n\n"
            "Write a concise business diagnosis. "
            "Respond ONLY with valid JSON — no extra text:\n"
            "{\n"
            '  "executive_summary": "2-3 sentence overview for management. Mention business impact.",\n'
            '  "risks": "1-2 sentences on what forecast accuracy risks these data issues create.",\n'
            '  "recommendation": "1-2 sentences on the single most important action the analyst should take now."\n'
            "}\n\n"
            "Rules: never mention algorithm names (IQR, PSI, ADF, KPSS, etc.). "
            "Use business language only (inventory risk, demand signal, data gaps). "
            "Each field under 120 words."
        )

        client = get_llm_client(tenant_id)
        msg = client.messages.create(
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )

        text = msg.content[0].text.strip()
        if "{" in text and "}" in text:
            start = text.index("{")
            end   = text.rindex("}") + 1
            parsed = json.loads(text[start:end])
            if isinstance(parsed, dict):
                return parsed, None
        return None, "malformed_response"
    except ProviderError as exc:
        log.warning("LLM health narrative: company provider failed: %s", exc.code)
        return None, exc.code
    except LLMNotConfigured:
        return None, "not_configured"
    except Exception as exc:
        log.warning("LLM health narrative failed: %s", exc)
        return None, "llm_error"
