"""
Inventory sync API (see `backend/inventory_sync/`).

Full parity with the screen, for the customer's developers. Both tags are
EXPOSED to `sk_live_*` keys (`api/public_surface.py`): a `read` key reads
profiles, health, runs and freshness; a `write` key (acting as analyst) also
configures, previews, runs, refreshes and pushes — exactly what an analyst can
do on the screen, with the same dry-run gate and safety brake.

* `status_router` (``inventory-sync-status``): reads, monitoring endpoints.
* `router` (``inventory-sync``): discovery, the doctor, profiles (also as
  versioned documents applied idempotently by slug), dry runs, enable / run /
  refresh, push ingest, recipes and the transform tester.

Every mutation requires analyst-or-above and accepts `Idempotency-Key`; the
audit middleware records each one (`audit/catalog.py`). Every error is a
stable code + params (`errors.<code>` / `isync.remedy.<code>` on screen).
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from backend import audit
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.errors import AppError
from backend.config import settings
from backend.inventory_sync import (
    document, doctor, engine, failures, idempotency, profiles, reader, scheduler, strategies, suggest,
)
from backend.inventory_sync import fields as F
from backend.schemas.common import ok

router = APIRouter(tags=["inventory-sync"])
status_router = APIRouter(tags=["inventory-sync-status"])


class ProfileBody(BaseModel):
    name:                   Optional[str] = Field(default=None, max_length=profiles.MAX_NAME)
    data_source_id:         Optional[str] = Field(default=None, max_length=64)
    source_kind:            Optional[str] = Field(default=None, max_length=20)
    source_schema:          Optional[str] = Field(default=None, max_length=256)
    source_object:          Optional[str] = Field(default=None, max_length=256)
    source_query:           Optional[str] = Field(default=None, max_length=100_000)
    mapping:                Optional[dict[str, Any]] = None
    filters:                Optional[list[dict[str, Any]]] = None
    default_warehouse:      Optional[str] = Field(default=None, max_length=F.MAX_TEXT)
    mode:                   Optional[str] = Field(default=None, max_length=20)
    watermark_column:       Optional[str] = Field(default=None, max_length=256)
    overlap_minutes:        Optional[int] = None
    interval_minutes:       Optional[int] = None
    missing_policy:         Optional[str] = Field(default=None, max_length=20)
    negative_policy:        Optional[str] = Field(default=None, max_length=20)
    duplicate_policy:       Optional[str] = Field(default=None, max_length=20)
    allow_new_warehouses:   Optional[bool] = None
    brake_max_vanished_pct: Optional[float] = None
    brake_min_row_ratio:    Optional[float] = None
    brake_max_rejected_pct: Optional[float] = None
    brake_max_jump_pct:     Optional[float] = None
    slug:                   Optional[str] = Field(default=None, max_length=63)
    priority:               Optional[int] = None
    stock_model:            Optional[str] = Field(default=None, max_length=20)
    model_config_:          Optional[dict[str, Any]] = Field(default=None, alias="model_config")
    freshness:              Optional[str] = Field(default=None, max_length=20)
    poll_seconds:           Optional[int] = None
    reconcile_minutes:      Optional[int] = None
    strategy:               Optional[str] = Field(default=None, max_length=30)
    # Optional warehouse / supplier master sources and the unknown-warehouse
    # policy (create / reject / default); see backend/inventory_sync/masters.py.
    masters:                Optional[dict[str, Any]] = None
    unknown_warehouse:      Optional[str] = Field(default=None, max_length=20)

    model_config = {"populate_by_name": True, "protected_namespaces": ()}


class RefreshBody(BaseModel):
    # One profile, or every live profile of the account when omitted.
    profile_id:   Optional[str] = Field(default=None, max_length=64)
    # Refresh only these SKUs (a page, a product card): fast, skips the cooldown.
    skus:         Optional[list[str]] = Field(default=None, max_length=1000)
    # How long to wait for the result before answering "still running".
    wait_seconds: Optional[float] = Field(default=None, ge=0, le=60)


class InspectBody(BaseModel):
    source_kind:   str = Field(max_length=20)
    source_schema: Optional[str] = Field(default=None, max_length=256)
    source_object: Optional[str] = Field(default=None, max_length=256)
    source_query:  Optional[str] = Field(default=None, max_length=100_000)


class RunBody(BaseModel):
    # Run despite the safety brake, once. A person looked at what tripped it
    # and decided the change is real (a warehouse closed, a catalogue purge).
    override_brake: bool = False


def _body(body: ProfileBody) -> dict:
    out = body.model_dump(exclude_unset=True, by_alias=True)
    out.pop("model_config_", None)
    return out


def _source_or_404(user: CurrentUser, source_id: str) -> dict:
    from backend.datasources.service import get_source
    src = get_source(user.tenant_id, source_id)
    if not src:
        raise AppError("data_source_not_found", f"Data source {source_id} not found",
                       status_code=404, params={"source_id": source_id})
    if src.get("source_type") != "sql":
        raise AppError("inventory_sync_source_not_database",
                       "Inventory sync reads a connected database, not an uploaded file.",
                       status_code=422)
    return src


# ── Reads (exposed) ───────────────────────────────────────────────────────────

@status_router.get("/inventory-sync/fields")
def get_fields(user: CurrentUser = Depends(get_current_user)):
    """The canonical fields, transforms, policies and limits the editor offers."""
    return ok({
        "fields": list(F.CANONICAL_FIELDS), "required": list(F.REQUIRED_FIELDS),
        "number_fields": list(F.NUMBER_FIELDS + F.INTEGER_FIELDS),
        "casts": list(F.CASTS), "cases": list(F.CASES), "decimals": list(F.DECIMALS),
        "filter_ops": list(F.FILTER_OPS), "source_kinds": list(profiles.SOURCE_KINDS),
        "modes": list(profiles.MODES), "missing_policies": list(profiles.MISSING_POLICIES),
        "negative_policies": list(profiles.NEGATIVE_POLICIES),
        "duplicate_policies": list(profiles.DUPLICATE_POLICIES),
        "freshness_modes": list(profiles.FRESHNESS),
        "stock_models": list(strategies.STOCK_MODELS),
        "strategies": list(strategies.STRATEGIES),
        "aggregates": list(strategies.AGGREGATES),
        "documented_limits": list(failures.LIMITS),
        "ledger_sign_modes": ["signed", "type_map", "in_out"],
        "egress_ips": [ip.strip() for ip in (getattr(settings, "inventory_sync_egress_ips", "") or "").split(",")
                       if ip.strip()],
        "limits": {"min_interval_minutes": profiles.min_interval(),
                   "min_poll_seconds": profiles.min_poll(),
                   "max_profiles": profiles.max_profiles(),
                   "max_rows_per_run": engine.max_rows_per_run(),
                   "dry_run_sample": engine.DRY_RUN_SAMPLE},
    })


@status_router.get("/inventory-sync/freshness")
def get_freshness(user: CurrentUser = Depends(get_current_user)):
    """How current the stock is: `state` is `fresh`, `stale` (a profile has
    not succeeded within its expected window), `blocked` (a profile is paused
    or blocked and needs someone) or `none` (no sync). `data_as_of` is the
    oldest last success among live profiles: the stock is at least that fresh.
    Each profile lists its own state and the reason code when not fresh.

    Warehouse scope: the answer carries timestamps, sync names and health, no
    stock and no warehouse, so a user limited to some warehouses sees it; but
    a sync writes EVERY warehouse, so `can_refresh` is false for them (the
    refresh endpoint refuses them)."""
    out = scheduler.freshness(user.tenant_id)
    out["can_refresh"] = not wscope.is_scoped(user)
    return ok(out)


@status_router.get("/inventory-sync/ownership")
def get_ownership(
    skus: Optional[str] = Query(
        default=None, max_length=40_000,
        description="Comma-separated SKUs to ask about (at most 1000). Omitted = every key a live "
                    "sync owns, up to 5000 (`truncated` says when there were more)."),
    user: CurrentUser = Depends(get_current_user),
):
    """Which stock fields of which (sku, warehouse) a live sync will overwrite
    at its next run, and which sync: the editors warn before a person saves a
    value the source will replace (the source wins; the replacement is
    counted and audit-logged). `items[].fields` are the fields the owning
    profile writes; `profiles[]` carries its name and `next_sync_at` (null for
    a push sync or an on-demand one: nobody can tell when it will write).

    Warehouse scope: a user limited to some warehouses gets only the keys of
    those warehouses."""
    from backend.inventory_sync import ownership
    wanted = None
    if skus is not None:
        wanted = [s.strip() for s in skus.split(",") if s.strip()]
        if len(wanted) > 1000:
            raise AppError("inventory_sync_too_many_skus", "Ask about at most 1000 SKUs at a time.",
                           status_code=422, params={"max": 1000, "count": len(wanted)})
        if not wanted:
            return ok({"items": [], "profiles": [], "truncated": False})
    visible = (lambda w: wscope.in_scope(user, w)) if wscope.is_scoped(user) else None
    return ok(ownership.owned_keys(user.tenant_id, wanted, warehouse_visible=visible))


@status_router.get("/inventory-sync/profiles")
def list_profiles(user: CurrentUser = Depends(get_current_user)):
    """Every inventory sync profile with its status: enabled, last success and
    its age, `stale` (no success within twice the interval), `braked` (the
    safety brake stopped the last run), the last error code and the fields the
    source owns."""
    wscope.require_company_wide(user)
    return ok([profiles.public(r) for r in profiles.list_for_tenant(user.tenant_id)])


@status_router.get("/inventory-sync/profiles/{profile_id}")
def get_profile(profile_id: str, user: CurrentUser = Depends(get_current_user)):
    """One inventory sync profile with the same status fields as the list."""
    wscope.require_company_wide(user)
    return ok(profiles.public(profiles.require(user.tenant_id, profile_id)))


@status_router.get("/inventory-sync/profiles/{profile_id}/runs")
def list_runs(profile_id: str, limit: int = Query(default=30, ge=1, le=200),
              user: CurrentUser = Depends(get_current_user)):
    """The run log of a profile, newest first: rows read, created, updated,
    unchanged and rejected, the outcome (success / failed / braked), the error
    code and the watermark each run started from and reached."""
    wscope.require_company_wide(user)
    return ok(profiles.list_runs(user.tenant_id, profile_id, limit))


# ── Discovery (internal: opens connections on demand) ─────────────────────────

@router.get("/inventory-sync/sources")
def list_database_sources(user: CurrentUser = Depends(require_analyst_or_above)):
    """The connected databases a profile can read from."""
    wscope.require_company_wide(user)
    from backend.db.connection import query
    rows = query(
        "SELECT id, name, connection_status, sql_config->>'engine' AS engine, "
        "sql_config->>'host' AS host, sql_config->>'database' AS database "
        "FROM datasets WHERE tenant_id = %s AND source_type = 'sql' ORDER BY name",
        (user.tenant_id,))
    return ok(rows)


@router.get("/inventory-sync/sources/{source_id}/discover")
def discover(source_id: str, refresh: bool = Query(False),
             user: CurrentUser = Depends(require_analyst_or_above)):
    """Every table / view / collection, plus the best stock candidates first."""
    wscope.require_company_wide(user)
    from backend.datasources.service import get_schema
    _source_or_404(user, source_id)
    schema = get_schema(user.tenant_id, source_id, refresh=refresh)
    tables = schema.get("tables") or []
    return ok({"tables": tables, "truncated": schema.get("truncated"),
               "candidates": suggest.rank_tables(tables), "cached_at": schema.get("cached_at")})


@router.get("/inventory-sync/sources/{source_id}/columns")
def columns(source_id: str, table: str = Query(..., min_length=1, max_length=256),
            schema: str = Query("", max_length=256),
            user: CurrentUser = Depends(require_analyst_or_above)):
    """A table's columns with sample values and the proposed mapping."""
    wscope.require_company_wide(user)
    from backend.datasources.service import get_table_columns
    src = _source_or_404(user, source_id)
    engine_name = (src.get("sql_config") or {}).get("engine")
    listing = get_table_columns(user.tenant_id, source_id, schema, table)
    cols = [dict(c) for c in listing.get("columns") or []]
    if engine_name != "mongodb":
        kind = {"data_source_id": source_id, "source_kind": "table", "source_schema": schema or None,
                "source_object": table, "mode": "full"}
        sampled = reader.sample_columns(user.tenant_id, kind, rows=20)
        samples = {c["name"]: c["samples"] for c in sampled["columns"]}
        for c in cols:
            c["samples"] = samples.get(c["name"], [])
    return ok({"columns": cols, "suggestion": suggest.suggest_mapping(cols),
               "truncated": listing.get("truncated")})


@router.post("/inventory-sync/sources/{source_id}/inspect")
def inspect(source_id: str, body: InspectBody,
            user: CurrentUser = Depends(require_analyst_or_above)):
    """Columns (from sample rows) and the proposed mapping for a saved query
    or a MongoDB pipeline — what the table listing cannot describe."""
    wscope.require_company_wide(user)
    src = _source_or_404(user, source_id)
    engine_name = (src.get("sql_config") or {}).get("engine") or "postgresql"
    probe = {"data_source_id": source_id, "source_kind": body.source_kind,
             "source_schema": body.source_schema, "source_object": body.source_object,
             "source_query": body.source_query, "mode": "full"}
    if body.source_kind == "query":
        from backend.datasources.sql_guard import validate_read_only_sql
        validate_read_only_sql(body.source_query or "", engine_name)
    elif body.source_kind in ("collection", "pipeline"):
        profiles._parse_json(body.source_query, list if body.source_kind == "pipeline" else dict) \
            if body.source_query or body.source_kind == "pipeline" else None
    sampled = reader.sample_columns(user.tenant_id, probe, rows=50)
    return ok({**sampled, "suggestion": suggest.suggest_mapping(sampled["columns"])})


def _no_pull_preview_of_push(cfg: dict) -> None:
    """A push sync has no database to read: its preview is a batch sent with
    `dry_run=true` to /ingest. Reading it as a pull answered "data source not
    found", after the page had already saved the profile."""
    if cfg.get("source_kind") == "push":
        raise AppError("inventory_sync_push_preview_by_batch",
                       "A push sync is previewed by sending a batch with dry_run=true to its ingest URL.",
                       status_code=409, params={"profile_id": cfg.get("id")})


@router.post("/inventory-sync/dry-run")
def dry_run_unsaved(body: ProfileBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """Preview a configuration that is not saved yet. Writes nothing."""
    wscope.require_company_setting(user)
    cfg = profiles.normalize(user.tenant_id, _body(body))
    _no_pull_preview_of_push(cfg)
    return ok(engine.dry_run(user.tenant_id, cfg))


# ── Profiles (internal: they decide what is written to inventory) ─────────────

@router.post("/inventory-sync/profiles", status_code=201)
def create_profile(body: ProfileBody, request: Request,
                   idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key", max_length=128),
                   user: CurrentUser = Depends(require_analyst_or_above)):
    """Create a profile (off until previewed and enabled). Send
    `Idempotency-Key` to make a retried POST create it once."""
    wscope.require_company_setting(user)
    data = _body(body)

    def _do():
        row = profiles.create(user.tenant_id, user.user_id, data)
        audit.note(request, target_id=row["id"], label=row["name"],
                   after={"data_source_id": row["data_source_id"], "source_kind": row["source_kind"],
                          "mode": row["mode"], "fields": ",".join(F.owned_fields(row["mapping"]))})
        return profiles.public(row)
    result, _ = idempotency.run(user.tenant_id, idempotency_key, "create_profile", data, _do)
    return ok(result)


@router.patch("/inventory-sync/profiles/{profile_id}")
def update_profile(profile_id: str, body: ProfileBody, request: Request,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    """Change a profile. Changing what it writes turns it off until previewed
    again (`disabled_by_edit: true`)."""
    wscope.require_company_setting(user)
    row, disabled = profiles.update(user.tenant_id, profile_id, _body(body))
    audit.note(request, label=row["name"], after={"disabled_by_edit": disabled,
                                                  "config_hash": row["config_hash"]})
    return ok({**profiles.public(row), "disabled_by_edit": disabled})


@router.delete("/inventory-sync/profiles/{profile_id}")
def delete_profile(profile_id: str, request: Request,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    """Delete a profile with its run log. The stock it synced stays as it is."""
    wscope.require_company_setting(user)
    row = profiles.delete(user.tenant_id, profile_id)
    audit.note(request, label=row["name"])
    return ok({"deleted": profile_id})


@router.post("/inventory-sync/profiles/{profile_id}/dry-run")
def dry_run_saved(profile_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    """Preview a saved profile. A successful preview is what allows enabling
    it (until its configuration changes again)."""
    wscope.require_company_setting(user)
    row = profiles.require(user.tenant_id, profile_id)
    _no_pull_preview_of_push(row)
    result = engine.dry_run(user.tenant_id, row)
    profiles.mark_dry_run(user.tenant_id, profile_id, row["config_hash"])
    return ok(result)


@router.post("/inventory-sync/profiles/{profile_id}/enable")
def enable_profile(profile_id: str, request: Request,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    """Turn a profile on (refused with `inventory_sync_dry_run_required` until
    its current configuration was previewed)."""
    wscope.require_company_setting(user)
    row = profiles.set_enabled(user.tenant_id, profile_id, True)
    audit.note(request, label=row["name"])
    return ok(profiles.public(row))


@router.post("/inventory-sync/profiles/{profile_id}/disable")
def disable_profile(profile_id: str, request: Request,
                    user: CurrentUser = Depends(require_analyst_or_above)):
    """Turn a profile off: nothing runs on a schedule; refresh still works."""
    wscope.require_company_setting(user)
    row = profiles.set_enabled(user.tenant_id, profile_id, False)
    audit.note(request, label=row["name"])
    return ok(profiles.public(row))


@router.post("/inventory-sync/refresh")
def refresh(body: RefreshBody, request: Request,
            idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key", max_length=128),
            user: CurrentUser = Depends(require_analyst_or_above)):
    """'Refresh now': make the displayed stock current. Coalesces (a refresh
    that finds a run in flight joins it), honours a per-profile cooldown
    (`status: cooldown`, `retry_after_s`), refreshes only `skus` when given,
    and waits at most `wait_seconds` before answering `status: running` with
    the `data_as_of` of the last success — the stock shown is never blanked.
    Paused or blocked profiles answer with their reason instead of running."""
    wscope.require_company_setting(user)
    result, _ = idempotency.run(
        user.tenant_id, idempotency_key, "refresh", body.model_dump(),
        lambda: scheduler.refresh(user.tenant_id, user.user_id, profile_id=body.profile_id,
                                  skus=body.skus, wait_s=body.wait_seconds))
    audit.note(request, target_id=body.profile_id,
               after={"profiles": len(result["profiles"]), "scoped": bool(body.skus)})
    return ok(result)


# The rows are read from the raw request (a JSON array, or NDJSON for big
# batches), so FastAPI cannot infer a body: declared here, or the published
# spec and the generated SDKs offered a call that could not send any rows.
_INGEST_BODY = {"requestBody": {"required": True, "content": {
    "application/json": {"schema": {"type": "array", "items": {"type": "object"}}},
    "application/x-ndjson": {"schema": {"type": "string"}}}}}
_APPLY_BODY = {"requestBody": {"required": True, "content": {
    "application/json": {"schema": {"type": "object"}},
    "application/yaml": {"schema": {"type": "string"}}}}}


@router.post("/inventory-sync/profiles/{profile_id}/ingest", openapi_extra=_INGEST_BODY)
async def ingest_rows(profile_id: str, request: Request,
                      batch_id: Optional[str] = Query(default=None, max_length=128),
                      snapshot_id: Optional[str] = Query(default=None, max_length=128),
                      last: bool = Query(default=True),
                      dry_run: bool = Query(default=False),
                      user: CurrentUser = Depends(require_analyst_or_above)):
    """Push rows (or, for a ledger profile, movements) into a `push` profile.

    JSON body: `{"batch_id", "rows": [...], "snapshot_id"?, "last"?, "dry_run"?}`.
    NDJSON body (`Content-Type: application/x-ndjson`, one row per line): the
    same fields as query parameters. The rows go through the profile's mapping,
    validation, safety brake and run log, exactly like a pulled source.

    Idempotent per `batch_id`: a retry with the same rows answers the first
    run (`replayed: true`); the same id with different rows is refused
    (409 `inventory_sync_batch_id_reused`). Without `snapshot_id` a batch is
    partial (absent SKUs are not "gone"); parts of one `snapshot_id` are staged
    and the part with `last: true` applies the full snapshot with every brake."""
    wscope.require_company_setting(user)
    import asyncio
    import json as _json_mod
    from backend.inventory_sync import ingest
    raw = await request.body()
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype in ("application/x-ndjson", "application/ndjson", "application/jsonl"):
        rows = []
        for n, line in enumerate(raw.decode("utf-8", "replace").splitlines(), start=1):
            if line.strip():
                try:
                    rows.append(_json_mod.loads(line))
                except ValueError:
                    raise AppError("inventory_sync_ingest_invalid", f"Line {n} is not JSON.", status_code=422,
                                   params={"reason": "not_json", "path": f"line {n}"})
        body = {"batch_id": batch_id, "rows": rows, "snapshot_id": snapshot_id, "last": last, "dry_run": dry_run}
    else:
        try:
            body = _json_mod.loads(raw or b"{}")
        except ValueError:
            raise AppError("inventory_sync_ingest_invalid", "The body is not JSON.", status_code=422,
                           params={"reason": "not_json", "path": "$"})
        if not isinstance(body, dict):
            raise AppError("inventory_sync_ingest_invalid", "The body must be an object.", status_code=422,
                           params={"reason": "not_object", "path": "$"})
    result = await asyncio.to_thread(
        ingest.ingest, user.tenant_id, user.user_id, profile_id,
        batch_id=body.get("batch_id") or batch_id, rows=body.get("rows"),
        snapshot_id=body.get("snapshot_id") or snapshot_id,
        last=bool(body.get("last", last)), dry_run=bool(body.get("dry_run", dry_run)))
    audit.note(request, target_id=profile_id,
               after={"batch_id": str(body.get("batch_id") or batch_id)[:128],
                      "rows": len(body.get("rows") or []), "dry_run": bool(body.get("dry_run", dry_run))})
    return ok(result)


@router.post("/inventory-sync/profiles/{profile_id}/run", status_code=202)
def run_now(profile_id: str, request: Request, body: Optional[RunBody] = None,
            idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key", max_length=128),
            user: CurrentUser = Depends(require_analyst_or_above)):
    """'Sync now'. Answers at once with the run row (status `running`); poll
    `GET .../runs/{run_id}` for the outcome. `override_brake` runs once past
    the safety brake (audited). With `Idempotency-Key`, a retry does not start
    a second run."""
    wscope.require_company_setting(user)
    override = bool(body and body.override_brake)

    def _do():
        run = scheduler.start_manual(user.tenant_id, profile_id, user.user_id, override_brake=override)
        audit.note(request, target_id=profile_id, after={"run_id": run["id"], "override_brake": override})
        return _plain(run)
    result, _ = idempotency.run(user.tenant_id, idempotency_key, f"run:{profile_id}",
                                {"override": override}, _do)
    return ok(result)


def _plain(row: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in (row or {}).items()}


# ── Health, runs, the doctor (monitoring and diagnosis) ───────────────────────

def _health(row: dict) -> dict:
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    health = row.get("health") or "new"
    outcome = failures.outcome_of(row.get("health_reason")) if row.get("health_reason") else None
    stale = profiles.is_stale(row, now)
    ok_now = health in ("healthy", "new") and not stale and row.get("last_status") in (None, "success")
    last = row.get("last_success_at")
    return {
        "profile_id": row["id"], "slug": row.get("slug"), "name": row["name"],
        "status": "ok" if ok_now else ("stale" if health in ("healthy", "new") else health),
        "http_status": 200 if ok_now else 503,
        "health": health, "reason": row.get("health_reason"),
        "reason_category": outcome.category if outcome else None,
        "retries_on_its_own": outcome.retries if outcome else None,
        "remedy_key": f"isync.remedy.{row['health_reason']}" if row.get("health_reason") else None,
        "enabled": bool(row.get("enabled")), "freshness": row.get("freshness"),
        "last_success_at": last.isoformat() if last else None,
        "last_success_age_s": int((now - last).total_seconds()) if last else None,
        "data_as_of": row["data_as_of"].isoformat() if row.get("data_as_of") else None,
        "next_run_at": row["next_run_at"].isoformat() if row.get("next_run_at") else None,
        "consecutive_failures": int(row.get("consecutive_failures") or 0),
        "last_run_id": row.get("last_run_id"), "last_error_code": row.get("last_error_code"),
    }


@status_router.get("/inventory-sync/profiles/{profile_id}/health")
def profile_health(profile_id: str, strict: bool = Query(False),
                   user: CurrentUser = Depends(get_current_user)):
    """Machine-readable health for monitoring: `status` ok / stale / degraded /
    paused / blocked, `http_status` 200 or 503, the reason code with its
    category and whether it retries on its own, the last-success age and the
    next run. `strict=true` answers with that HTTP status itself (a 503 for an
    uptime checker), the same body either way."""
    wscope.require_company_wide(user)
    h = _health(profiles.require(user.tenant_id, profile_id))
    if strict:
        return JSONResponse(status_code=h["http_status"], content={"success": h["http_status"] == 200, "data": h})
    return ok(h)


@status_router.get("/inventory-sync/health")
def tenant_health(strict: bool = Query(False), user: CurrentUser = Depends(get_current_user)):
    """Every profile's health in one call; `status` is the worst of them."""
    wscope.require_company_wide(user)
    items = [_health(r) for r in profiles.list_for_tenant(user.tenant_id)]
    order = ["ok", "stale", "degraded", "paused", "blocked"]
    worst = max((i["status"] for i in items), key=lambda s: order.index(s) if s in order else 0, default="ok")
    code = 200 if worst == "ok" else 503
    body = {"status": worst, "http_status": code, "profiles": items}
    if strict:
        return JSONResponse(status_code=code, content={"success": code == 200, "data": body})
    return ok(body)


@status_router.get("/inventory-sync/overview")
def overview(user: CurrentUser = Depends(get_current_user)):
    """The sync screen's one answer: is the stock current, and what is waiting
    for a person. `state` is none / waiting / fresh / attention / blocked;
    `attention` lists what only a person can settle (a stock file held for a
    decision, a sync the safety brake paused, a source that refuses us, a sync
    that is late, rows a run refused), worst first, each with the ids the
    action needs; `sources` is every database, file-drop and push source with
    its freshness and last run. Unlike `/health` it never answers 503: it is for
    reading, not for an uptime checker."""
    wscope.require_company_wide(user)
    from backend.inventory_sync import health
    return ok(health.overview(user.tenant_id))


@status_router.get("/inventory-sync/profiles/{profile_id}/runs/{run_id}")
def run_detail(profile_id: str, run_id: str, user: CurrentUser = Depends(get_current_user)):
    """One run: counts, the outcome code with its category / stage / remedy
    key, rejected rows (with reasons), overwritten manual edits, warnings."""
    wscope.require_company_wide(user)
    from backend.db.connection import query_one
    profiles.require(user.tenant_id, profile_id)
    run = query_one("SELECT * FROM inventory_sync_runs WHERE id = %s AND profile_id = %s AND tenant_id = %s",
                    (run_id, profile_id, user.tenant_id))
    if not run:
        raise AppError("inventory_sync_run_not_found", "Run not found.", status_code=404, params={"run_id": run_id})
    out = _plain(run)
    out["outcome"] = failures.outcome_of(run["error_code"]).as_dict() if run.get("error_code") else None
    return ok(out)


@status_router.get("/inventory-sync/profiles/{profile_id}/runs/{run_id}/rejected.csv")
def run_rejected_csv(profile_id: str, run_id: str, user: CurrentUser = Depends(get_current_user)):
    """The run's rejected rows as CSV (row, sku, code, params): bounded to the
    sample the run kept."""
    wscope.require_company_wide(user)
    import csv
    import io
    import json as _j
    from backend.db.connection import query_one
    profiles.require(user.tenant_id, profile_id)
    run = query_one("SELECT rejected_sample FROM inventory_sync_runs WHERE id = %s AND profile_id = %s "
                    "AND tenant_id = %s", (run_id, profile_id, user.tenant_id))
    if not run:
        raise AppError("inventory_sync_run_not_found", "Run not found.", status_code=404, params={"run_id": run_id})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["row", "sku", "code", "params"])
    for r in run.get("rejected_sample") or []:
        sku = str(r.get("sku") or "")
        if sku[:1] in ("=", "+", "-", "@"):
            sku = "'" + sku          # never a formula in the customer's spreadsheet
        w.writerow([r.get("row"), sku, r.get("code"), _j.dumps(r.get("params") or {}, ensure_ascii=False)])
    return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="rejected-{run_id}.csv"'})


@router.post("/inventory-sync/profiles/{profile_id}/doctor")
def profile_doctor(profile_id: str, user: CurrentUser = Depends(require_analyst_or_above)):
    """The connection doctor for a saved profile: source, connection (dns,
    tcp, tls, auth, privileges, select, tables), object, columns, sample read,
    row estimate, index on the incremental column (with the CREATE INDEX to
    run), supported change capture. `first_failure` names the stage and code;
    `diagnostic` is a secret-free bundle to paste to a DBA."""
    wscope.require_company_setting(user)
    return ok(doctor.run(user.tenant_id, profiles.require(user.tenant_id, profile_id)))


@router.post("/inventory-sync/doctor")
def draft_doctor(body: ProfileBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """The connection doctor for an unsaved configuration."""
    wscope.require_company_setting(user)
    data = _body(body)
    try:
        cfg = profiles.normalize(user.tenant_id, data)
    except AppError:
        cfg = data
    return ok(doctor.run(user.tenant_id, cfg))


@router.get("/inventory-sync/profiles/{profile_id}/reconcile")
def reconcile(profile_id: str, sku: str = Query(..., min_length=1, max_length=200),
              warehouse: Optional[str] = Query(default=None, max_length=200),
              user: CurrentUser = Depends(require_analyst_or_above)):
    """Ledger profiles: StockAI says X, the running balance says Y, the
    source's SUM says Z — the difference and the movements behind it."""
    wscope.require_company_wide(user)
    from backend.inventory_sync import ledger
    row = profiles.require(user.tenant_id, profile_id)
    if (row.get("stock_model") or "snapshot") != "ledger":
        raise AppError("inventory_sync_model_invalid", "Reconciliation applies to ledger profiles.",
                       status_code=422, params={"reason": "not_ledger"})
    return ok(ledger.reconcile_view(user.tenant_id, row, sku, warehouse))


# ── Profiles as code ─────────────────────────────────────────────────────────

@status_router.get("/inventory-sync/schema/profile.json")
def profile_schema(user: CurrentUser = Depends(get_current_user)):
    """The JSON Schema (draft 2020-12) of a profile document,
    `stockai.inventory-sync/v1`. The importer validates against the same spec."""
    return JSONResponse(content=document.json_schema())


@status_router.get("/inventory-sync/profiles/{profile_id}/export")
def export_profile(profile_id: str, format: str = Query("json", pattern="^(json|yaml)$"),
                   user: CurrentUser = Depends(get_current_user)):
    """The profile as a versioned document to keep in git (JSON or YAML). The
    data source is referenced by its name; no secret is ever included."""
    wscope.require_company_wide(user)
    doc = document.from_profile(profiles.require(user.tenant_id, profile_id))
    if format == "yaml":
        import yaml
        return Response(content=yaml.safe_dump(doc, sort_keys=False, allow_unicode=True),
                        media_type="application/yaml")
    return ok(doc)


async def _read_document(request: Request) -> Any:
    import json as _j
    raw = await request.body()
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    try:
        if ctype in ("application/yaml", "application/x-yaml", "text/yaml"):
            import yaml
            return yaml.safe_load(raw.decode("utf-8"))
        return _j.loads(raw or b"{}")
    except Exception:  # noqa: BLE001
        raise AppError("inventory_sync_document_invalid", "$: the body is not valid JSON / YAML.",
                       status_code=422, params={"path": "$", "count": 1, "errors": [
                           {"path": "$", "code": "parse", "message": "$: not valid JSON / YAML", "params": {}}]})


@router.post("/inventory-sync/profiles/apply", openapi_extra=_APPLY_BODY)
async def apply_document(request: Request, dry_run: bool = Query(False),
                         idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key", max_length=128),
                         user: CurrentUser = Depends(require_analyst_or_above)):
    """Apply a profile document (JSON or YAML): created, or updated by its
    `slug` — idempotent, so CI can re-apply the file on every deploy and the
    second time answers `action: unchanged`. Errors name the exact path
    (`mapping.current_stock.cast: 'int' is not one of ...`). `dry_run=true`
    validates and previews without saving."""
    wscope.require_company_setting(user)
    import asyncio
    doc = await _read_document(request)
    if isinstance(doc, dict) and doc.get("slug") and not dry_run:
        pass
    result, replayed = await asyncio.to_thread(
        idempotency.run, user.tenant_id, idempotency_key, "apply", {"doc": doc, "dry_run": dry_run},
        lambda: document.apply(user.tenant_id, user.user_id, doc, dry_run=dry_run))
    audit.note(request, target_id=(result or {}).get("profile_id"),
               after={"action": (result or {}).get("action"), "dry_run": dry_run, "replayed": replayed})
    return ok(result)


@router.post("/inventory-sync/profiles/validate")
async def validate_document(request: Request, user: CurrentUser = Depends(require_analyst_or_above)):
    """Validate a profile document without touching anything: every problem
    with its path."""
    doc = await _read_document(request)
    errors = document.validate(doc)
    return ok({"valid": not errors, "errors": errors})


# ── Help for developers ──────────────────────────────────────────────────────

@router.get("/inventory-sync/recipes")
def recipes(engine_name: Optional[str] = Query(default=None, alias="engine", max_length=20),
            source_id: Optional[str] = Query(default=None, max_length=64),
            user: CurrentUser = Depends(require_analyst_or_above)):
    """Copy-paste material: least-privilege read-only GRANTs per engine (or
    for one data source), StockAI's egress IPs, example queries for common
    ERP schemas, a `stockai_inventory` view template and push forwarders."""
    from backend.inventory_sync import devtools
    database, schema = None, None
    if source_id:
        src = _source_or_404(user, source_id)
        cfg = src.get("sql_config") or {}
        engine_name, database = cfg.get("engine"), cfg.get("database")
    return ok(devtools.recipes(engine_name, database, schema))


@router.get("/inventory-sync/presets")
def list_presets(user: CurrentUser = Depends(require_analyst_or_above)):
    """ERP recipe presets (SAP, Oracle EBS, Dynamics, Business Central, JD
    Edwards, Infor M3, Odoo, Magento, WooCommerce, generic SCD2 / UNION
    ledgers): parameters, stock model, the gotchas each one guards against,
    and whether it was verified against a live system. Also the systems read
    another way (push, or a warehouse through an existing engine)."""
    from backend.inventory_sync import presets
    return ok(presets.catalogue())


class PresetBody(BaseModel):
    engine: str = Field(max_length=20)
    params: dict[str, Optional[str]] = Field(default_factory=dict)


@router.post("/inventory-sync/presets/{preset_id}/render")
def render_preset(preset_id: str, body: PresetBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """The profile body a preset produces for one engine and its parameters
    (client, company, organisations...). Nothing is saved: the body goes
    through the wizard's dry run like any other."""
    from backend.inventory_sync import presets
    if len(body.params) > 20:
        raise AppError("inventory_sync_preset_invalid", "Too many parameters.", status_code=422,
                       params={"reason": "param_unknown", "param": "…"})
    return ok(presets.render(preset_id[:60], body.engine, body.params))


class ViewBody(BaseModel):
    source_kind:   str = Field(max_length=20)
    source_schema: Optional[str] = Field(default=None, max_length=256)
    source_object: Optional[str] = Field(default=None, max_length=256)
    source_query:  Optional[str] = Field(default=None, max_length=100_000)
    mapping:       dict[str, Any]


@router.post("/inventory-sync/sources/{source_id}/suggest-view")
def suggest_view(source_id: str, body: ViewBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """The CREATE VIEW stockai_inventory statement (or MongoDB view pipeline)
    for this source and mapping: hand it to the DBA, then map the view at
    confidence 1.0. StockAI never runs it."""
    wscope.require_company_setting(user)
    from backend.datasources import catalog
    from backend.inventory_sync import devtools
    src = _source_or_404(user, source_id)
    eng = (src.get("sql_config") or {}).get("engine") or "postgresql"
    if eng == "mongodb":
        return ok({"engine": eng, "collection": body.source_object,
                   "pipeline": devtools.mongo_view_pipeline(body.mapping)})
    source = (catalog.qualified(eng, body.source_schema, body.source_object or "")
              if body.source_kind == "table" else f"(\n{(body.source_query or '').strip().rstrip(';')}\n) q")
    return ok({"engine": eng, "sql": devtools.view_sql(eng, source, body.mapping)})


class TransformBody(BaseModel):
    field: str = Field(max_length=40)
    spec:  dict[str, Any] = Field(default_factory=dict)
    value: Any = None


@router.post("/inventory-sync/transform-test")
def transform_test(body: TransformBody, user: CurrentUser = Depends(require_analyst_or_above)):
    """Try a field's transforms on one sample value: the output, or the
    rejection code a run would report."""
    from backend.inventory_sync import devtools
    return ok(devtools.test_transform(body.field, body.spec, body.value))
