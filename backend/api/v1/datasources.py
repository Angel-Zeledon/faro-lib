import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, field_validator

from backend import audit
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.datasets.service import for_client
from backend.datasources import service as svc
from backend.errors import AppError, internal_error
from backend.schemas.common import ok

router = APIRouter(prefix="/data-sources", tags=["data-sources"])
log = logging.getLogger(__name__)


# ── Request models ─────────────────────────────────────────────────────────────

class _SqlConnectionFields(BaseModel):
    """The connection fields. Every one is optional at the HTTP layer: a
    pasted `connection_string` may supply them, and on an edit an omitted
    field keeps its stored value. `backend/datasources/connection.py`
    validates the result and answers with a coded error."""
    host:                Optional[str] = Field(default=None, max_length=260)
    port:                Optional[int] = Field(default=None, ge=1, le=65535)
    database:            Optional[str] = Field(default=None, max_length=128)
    username:            Optional[str] = Field(default=None, max_length=128)
    password:            Optional[str] = Field(default=None, max_length=1024)
    engine:              Optional[str] = Field(default=None, max_length=20)
    ssl_mode:            Optional[str] = Field(default=None, max_length=20)
    # PEM text of the server's CA certificate; stored encrypted.
    ssl_ca:              Optional[str] = Field(default=None, max_length=70_000)
    connect_timeout_s:   Optional[int] = None
    statement_timeout_s: Optional[int] = None
    connection_string:   Optional[str] = Field(default=None, max_length=4096)
    # MongoDB only: the database the user authenticates against ("admin" when empty).
    auth_source:         Optional[str] = Field(default=None, max_length=128)


class CreateSqlSourceRequest(_SqlConnectionFields):
    name:        str = Field(min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name cannot be empty")
        return v.strip()


class UpdateSqlConfigRequest(_SqlConnectionFields):
    clear_ssl_ca: bool = False


class ParseConnectionStringRequest(BaseModel):
    connection_string: str = Field(min_length=1, max_length=4096)


class ExecuteQueryRequest(BaseModel):
    sql:    str
    limit:  int = Field(default=500, ge=1, le=5000)
    offset: int = Field(default=0, ge=0, le=svc.MAX_QUERY_OFFSET)

    @field_validator("sql")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("sql cannot be empty")
        return v


class MaterializeRequest(BaseModel):
    sql:  Optional[str] = None   # defaults to the source's saved query
    name: Optional[str] = None   # defaults to "<source name> (SQL)" — UI sends localized


class ExportQueryRequest(BaseModel):
    sql:    Optional[str] = None   # defaults to the source's saved query
    format: str = Field(default="xlsx", pattern="^(xlsx|csv)$")


class SaveQueryRequest(BaseModel):
    sql: str

    @field_validator("sql")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("sql cannot be empty")
        return v


class RenameSourceRequest(BaseModel):
    name:        str
    description: Optional[str] = None

    @field_validator("name")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name cannot be empty")
        return v


class SaveAsNewRequest(BaseModel):
    name:    Optional[str] = None
    columns: list[str]
    rows:    list[dict]

    @field_validator("columns")
    @classmethod
    def _cols_not_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("At least one column is required")
        return v


def _service_error(e: ValueError) -> Exception:
    """Data-source service failure → 400.

    An ``AppError`` is a ValueError that already carries its own status, code
    and params; hand it straight back so migrating a service message to a code
    is enough — otherwise this wrapper would flatten it to English prose and
    the user would keep reading English.

    Any OTHER ValueError is a reader's (pandas, the codecs): its text can name a
    path of this server and says nothing a person can act on. The log keeps it.
    """
    if isinstance(e, AppError):
        return e
    log.warning("data source request failed: %s", e, exc_info=e)
    return AppError("dataset_load_failed", "The data file could not be read.", status_code=400)


def _ds_or_404(tenant_id: str, source_id: str) -> dict:
    src = svc.get_source(tenant_id, source_id)
    if not src:
        raise AppError(
            "data_source_not_found", f"Data source {source_id} not found",
            status_code=404, params={"source_id": source_id},
        )
    return src


# ── List / Get ─────────────────────────────────────────────────────────────────

@router.get("")
def list_sources(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    user: CurrentUser = Depends(get_current_user),
):
    sources = svc.list_sources(user.tenant_id, skip=skip, limit=limit)
    total = svc.count_sources(user.tenant_id)
    return ok({"items": [for_client(s) for s in sources], "total": total, "skip": skip, "limit": limit})


@router.get("/{source_id}")
def get_source(
    source_id: str,
    user: CurrentUser = Depends(get_current_user),
):
    src = _ds_or_404(user.tenant_id, source_id)
    return ok(for_client(src))


# ── Create file source ─────────────────────────────────────────────────────────

@router.post("/file")
async def create_file_source(
    request: Request,
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    user: CurrentUser = Depends(require_analyst_or_above),
):
    try:
        src = await svc.create_file_source(
            user.tenant_id, user.user_id, file, name=name, description=description
        )
        audit.note(request, target_id=src.get("id"), label=src.get("name"),
                   after={"rows": src.get("row_count"), "size_bytes": src.get("size_bytes")})
        return ok(for_client(src))
    except ValueError as e:
        raise _service_error(e)


# ── Create SQL source ──────────────────────────────────────────────────────────

@router.post("/sql/parse")
def parse_connection_string(
    body: ParseConnectionStringRequest,
    # Only someone who may create a connection needs to read one apart.
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Read a pasted connection string (URL, JDBC, ADO.NET or libpq) into the
    form's fields. The password is never sent back — only whether the string
    had one; the form sends the string again on save."""
    return ok(svc.parse_connection_string_public(body.connection_string))


@router.post("/sql")
def create_sql_source(
    body: CreateSqlSourceRequest,
    request: Request,
    # A viewer must not be able to point the company at a database of their
    # choosing, or store credentials under the tenant's name.
    user: CurrentUser = Depends(require_analyst_or_above),
):
    try:
        src = svc.create_sql_source(
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            name=body.name,
            host=body.host,
            port=body.port,
            database=body.database,
            username=body.username,
            password=body.password,
            engine=body.engine,
            description=body.description,
            ssl_mode=body.ssl_mode,
            ssl_ca=body.ssl_ca,
            connect_timeout_s=body.connect_timeout_s,
            statement_timeout_s=body.statement_timeout_s,
            connection_string=body.connection_string,
            auth_source=body.auth_source,
        )
        # Where it points, never the password or the certificate itself.
        stored = svc.get_source(user.tenant_id, src["id"]) or {}
        audit.note(request, target_id=src.get("id"), label=body.name,
                   after=svc.connection_summary(stored.get("sql_config") or {}))
        return ok(for_client(src))
    except ValueError as e:
        raise _service_error(e)


# ── Replace file ───────────────────────────────────────────────────────────────

@router.post("/{source_id}/file")
async def replace_file(
    source_id: str,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        src = await svc.replace_file_source(user.tenant_id, user.user_id, source_id, file)
        return ok(for_client(src))
    except ValueError as e:
        raise _service_error(e)


# ── Sales assistant ────────────────────────────────────────────────────────────

@router.get("/{source_id}/sales-suggest")
def sales_suggest(
    source_id: str,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Where this database keeps its sales, and the query that imports them
    (date, product, units per day), ranked, each with the columns it read and
    why. The first proposal comes with a few real rows. Reads only."""
    _ds_or_404(user.tenant_id, source_id)
    try:
        return ok(svc.suggest_sales_queries(user.tenant_id, source_id))
    except ValueError as e:
        raise _service_error(e)


# ── Add rows to a file ─────────────────────────────────────────────────────────

@router.post("/{source_id}/append")
async def append_file(
    request: Request,
    source_id: str,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Add new sales (new days, a new product) to this file source instead of
    replacing it. Rows are matched by date and product (and store): new ones
    are added, existing ones are updated, none are removed. The answer carries
    `append` with what happened (added / replaced / total_rows)."""
    _ds_or_404(user.tenant_id, source_id)
    try:
        src = await svc.append_file_source(user.tenant_id, user.user_id, source_id, file)
    except ValueError as e:
        raise _service_error(e)
    audit.note(request, target_id=source_id, label=src.get("name"), after=src.get("append"))
    return ok(for_client(src))


# ── Update SQL config ──────────────────────────────────────────────────────────

@router.patch("/{source_id}/sql-config")
def update_sql_config(
    source_id: str,
    body: UpdateSqlConfigRequest,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    before = _ds_or_404(user.tenant_id, source_id)
    try:
        src = svc.update_sql_config(
            tenant_id=user.tenant_id,
            source_id=source_id,
            host=body.host,
            port=body.port,
            database=body.database,
            username=body.username,
            password=body.password,
            engine=body.engine,
            ssl_mode=body.ssl_mode,
            ssl_ca=body.ssl_ca,
            clear_ssl_ca=body.clear_ssl_ca,
            connect_timeout_s=body.connect_timeout_s,
            statement_timeout_s=body.statement_timeout_s,
            connection_string=body.connection_string,
            auth_source=body.auth_source,
        )
    except ValueError as e:
        raise _service_error(e)
    after = (svc.get_source(user.tenant_id, source_id) or {}).get("sql_config") or {}
    old = before.get("sql_config") or {}
    audit.note(request, label=before.get("name"),
               before=svc.connection_summary(old),
               after={**svc.connection_summary(after),
                      # Whether a secret changed — never the secret.
                      "password_changed": after.get("password_enc") != old.get("password_enc"),
                      "ssl_ca_changed": after.get("ssl_ca_enc") != old.get("ssl_ca_enc")})
    return ok(for_client(src))


# ── Test SQL connection ────────────────────────────────────────────────────────

@router.post("/{source_id}/test-connection")
def test_connection(
    source_id: str,
    request: Request,
    # Not a read: the probe stores its verdict in `datasets.connection_status`,
    # which gates execute-query and materialize for everybody. A viewer must not
    # be able to flip it (nor to make the server open connections on demand).
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Staged connection test: dns, tcp, tls, auth, privileges, select,
    tables — each ok / warning / failed / skipped with a code. See
    `backend/datasources/probe.py`."""
    src = _ds_or_404(user.tenant_id, source_id)
    try:
        result = svc.test_sql_connection(user.tenant_id, source_id)
    except ValueError as e:
        raise _service_error(e)
    audit.note(request, label=src.get("name"),
               after={"ok": result.get("ok"), "failed_stage": result.get("failed_stage"),
                      "error": result.get("error"),
                      "can_write": (result.get("write_access") or {}).get("can_write")})
    return ok(result)


# ── Schema browser ─────────────────────────────────────────────────────────────

@router.get("/{source_id}/schema")
def get_schema(
    source_id: str,
    refresh: bool = Query(False),
    # Opens a connection to the customer's database: same bar as running a
    # query there.
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        return ok(svc.get_schema(user.tenant_id, source_id, refresh=refresh))
    except ValueError as e:
        raise _service_error(e)


@router.get("/{source_id}/schema/columns")
def get_schema_columns(
    source_id: str,
    table: str = Query(..., min_length=1, max_length=256),
    schema: str = Query("", max_length=256),
    refresh: bool = Query(False),
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        return ok(svc.get_table_columns(user.tenant_id, source_id, schema, table, refresh=refresh))
    except ValueError as e:
        raise _service_error(e)


# ── Execute SQL query ──────────────────────────────────────────────────────────

# Both routes below run CALLER-WRITTEN SQL on the customer's own database. They
# only read (sql_guard + a read-only transaction), but choosing what to read out
# of a company's ERP is not a viewer's call, and a `read` API key acts as a
# viewer: analyst-or-above, which for a key means a `write`-scope key.

@router.post("/{source_id}/execute-query")
def execute_query(
    source_id: str,
    body: ExecuteQueryRequest,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    from backend.datasources.sql_guard import statement_hash
    _ds_or_404(user.tenant_id, source_id)
    try:
        result = svc.execute_sql_query(user.tenant_id, source_id, body.sql,
                                       limit=body.limit, offset=body.offset)
    except ValueError as e:
        raise _service_error(e)
    # The trail records WHICH statement ran (a hash, not the text — a query
    # can name customers) and how much came back.
    audit.note(request, after={"statement_sha256": statement_hash(body.sql),
                               "rows": result.get("row_count")})
    return ok(result)


# ── Materialize SQL query into a CSV dataset ──────────────────────────────────

@router.post("/{source_id}/materialize")
def materialize_source(
    source_id: str,
    body: MaterializeRequest,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    from backend.datasources.sql_guard import statement_hash
    src = _ds_or_404(user.tenant_id, source_id)
    try:
        dataset = svc.materialize_sql_source(
            user.tenant_id, user.user_id, source_id, sql=body.sql, name=body.name
        )
    except ValueError as e:
        raise _service_error(e)
    ran = (body.sql or src.get("saved_query") or "").strip()
    audit.note(request, label=src.get("name"),
               after={"statement_sha256": statement_hash(ran),
                      "rows": dataset.get("row_count"), "dataset_id": dataset.get("id")})
    return ok(for_client(dataset))


# ── Export SQL query result as Excel ───────────────────────────────────────────

@router.post("/{source_id}/export-query")
def export_query(
    source_id: str,
    body: ExportQueryRequest,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """The FULL result as .xlsx (default) or .csv, under the same row ceiling
    as materialize. The result is read completely before the response starts
    (so a failure is still a coded error), then streamed from a spool file."""
    from fastapi.responses import StreamingResponse

    from backend.datasources.sql_guard import statement_hash

    src = _ds_or_404(user.tenant_id, source_id)
    try:
        out = svc.export_sql_query(user.tenant_id, source_id, sql=body.sql, fmt=body.format)
    except ValueError as e:
        raise _service_error(e)
    ran = (body.sql or src.get("saved_query") or "").strip()
    audit.note(request, label=src.get("name"),
               after={"statement_sha256": statement_hash(ran), "rows": out.rows,
                      "format": out.extension})
    return StreamingResponse(
        out.chunks(),
        media_type=out.media_type,
        headers={"Content-Disposition": f'attachment; filename="query-result.{out.extension}"',
                 "X-Row-Count": str(out.rows)},
    )


# ── Save SQL query ─────────────────────────────────────────────────────────────

@router.patch("/{source_id}/query")
def save_query(
    source_id: str,
    body: SaveQueryRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        src = svc.save_sql_query(user.tenant_id, source_id, body.sql)
    except ValueError as e:
        raise _service_error(e)
    return ok(for_client(src))


# ── Preview ────────────────────────────────────────────────────────────────────

@router.get("/{source_id}/preview")
def get_preview(
    source_id: str,
    rows: int = Query(100, ge=1, le=1000),
    sheet: Optional[str] = Query(None),
    user: CurrentUser = Depends(get_current_user),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        result = svc.get_preview(user.tenant_id, source_id, rows=rows, sheet=sheet)
        return ok(result)
    except ValueError as e:
        raise _service_error(e)


# ── In-app editor ────────────────────────────────────────────────────────────

@router.get("/{source_id}/edit-table")
def edit_table(
    source_id: str,
    user: CurrentUser = Depends(get_current_user),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        result = svc.load_editable_table(user.tenant_id, source_id)
        return ok(result)
    except ValueError as e:
        raise _service_error(e)


@router.post("/{source_id}/save-as-new")
def save_as_new(
    source_id: str,
    body: SaveAsNewRequest,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        new_ds = svc.save_edited_as_new(
            user.tenant_id, user.user_id, source_id, body.name, body.columns, body.rows
        )
        return ok(for_client(new_ds))
    except ValueError as e:
        raise _service_error(e)


# ── Rename / update metadata ───────────────────────────────────────────────────

@router.patch("/{source_id}")
def rename_source(
    source_id: str,
    body: RenameSourceRequest,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    before = _ds_or_404(user.tenant_id, source_id)
    src = svc.rename_source(user.tenant_id, source_id, body.name, description=body.description)
    audit.note(request, label=src.get("name"),
               before={"name": before.get("name"), "description": before.get("description")},
               after={"name": src.get("name"), "description": src.get("description")})
    return ok(for_client(src))


# ── Delete ─────────────────────────────────────────────────────────────────────

@router.delete("/{source_id}")
def delete_source(
    source_id: str,
    request: Request,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    import psycopg2
    src = _ds_or_404(user.tenant_id, source_id)
    audit.note(request, label=src.get("name"),
               before={"name": src.get("name"), "rows": src.get("row_count"),
                       "size_bytes": src.get("size_bytes")})
    try:
        svc.delete_source(user.tenant_id, source_id)
    except psycopg2.errors.ForeignKeyViolation:
        raise AppError(
            "data_source_in_use",
            "Cannot delete: this data source is still referenced by one or more sessions.",
            status_code=409,
        )
    from backend.activity.service import log_action
    log_action(user.tenant_id, user.user_id, "dataset.delete", resource=source_id,
               context={"name": src.get("name"), "filename": src.get("original_filename")})
    return ok({"deleted": source_id})


# ── Statistical analysis ───────────────────────────────────────────────────────

def _check_iso_dates(**dates: Optional[str]) -> None:
    """Reject a date filter that is not YYYY-MM-DD with a 422 instead of the
    500 pandas' parser error used to become."""
    from datetime import date as _date
    for field, value in dates.items():
        if not value:
            continue
        try:
            _date.fromisoformat(value[:10])
        except ValueError:
            raise AppError(
                "date_invalid_iso",
                f"{field} must be an ISO date (YYYY-MM-DD)",
                params={"field": field},
            )


@router.get("/{source_id}/analyze")
def analyze_source(
    source_id: str,
    date_col: Optional[str] = Query(None),
    target_col: Optional[str] = Query(None),
    sku_col: Optional[str] = Query(None),
    sheet: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    user: CurrentUser = Depends(get_current_user),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        df = svc.load_dataframe(user.tenant_id, source_id, sheet=sheet)
    except ValueError as e:
        raise _service_error(e)

    detected = svc.detect_columns(df)
    dc = date_col or detected["date_col"]
    tc = target_col or detected["target_col"]
    sc = sku_col if sku_col is not None else detected.get("sku_col")

    if not dc or dc not in df.columns:
        raise HTTPException(status_code=400, detail=f"Date column '{dc}' not found. Columns: {list(df.columns)}")
    if not tc or tc not in df.columns:
        raise HTTPException(status_code=400, detail=f"Target column '{tc}' not found. Columns: {list(df.columns)}")
    if sc and sc not in df.columns:
        sc = None

    _check_iso_dates(date_from=date_from, date_to=date_to)
    from backend.dataframes.series import filter_dataframe_by_date
    df = filter_dataframe_by_date(df, dc, date_from, date_to)

    try:
        from forecasting_core.analysis.analyzer import TimeSeriesAnalyzer
        analyzer = TimeSeriesAnalyzer(df, date_col=dc, target_col=tc, group_col=sc or None)
        summary_df = analyzer.summary()
    except (ValueError, TypeError) as e:
        # A column that exists but holds the wrong kind of data (text as the
        # target, numbers as the date): the caller's mapping, not a server fault.
        log.info("analysis refused the mapping: %s", e)
        raise AppError("analysis_failed", "The data could not be analyzed with these columns.",
                       status_code=422)
    except Exception as e:
        raise internal_error(e, "Analysis failed")

    import math

    def _clean(v):
        if isinstance(v, float) and math.isnan(v):
            return None
        if hasattr(v, "item"):
            return v.item()
        return v

    rows = [{k: _clean(v) for k, v in row.items()} for _, row in summary_df.iterrows()]

    return ok({
        "date_col":  dc,
        "target_col": tc,
        "sku_col":   sc,
        "detected":  detected,
        "columns":   list(df.columns),
        "summary":   rows,
    })


@router.get("/{source_id}/analyze/{sku_id:path}")
def analyze_sku(
    source_id: str,
    sku_id: str,
    date_col: str = Query(...),
    target_col: str = Query(...),
    sku_col: Optional[str] = Query(None),
    sheet: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    user: CurrentUser = Depends(get_current_user),
):
    _ds_or_404(user.tenant_id, source_id)
    try:
        df = svc.load_dataframe(user.tenant_id, source_id, sheet=sheet)
    except ValueError as e:
        raise _service_error(e)

    # The names arrive as query text. A name that is not a column (the audit
    # sent a date, "2026-10-01") surfaced from deep in pandas as KeyError and was
    # reported as a 500 "Analysis failed: '2026-10-01'" — a caller mistake, so it
    # is a 400 that names the column, like the sibling /analyze route.
    for col in (date_col, target_col, sku_col):
        if col and col not in df.columns:
            raise AppError(
                "upload_column_missing",
                f"Column '{col}' not found in the data source",
                status_code=400,
                params={"column": col, "columns": ", ".join(map(str, df.columns))},
            )
    _check_iso_dates(date_from=date_from, date_to=date_to)

    try:
        from backend.dataframes.series import filter_dataframe_by_date
        df = filter_dataframe_by_date(df, date_col, date_from, date_to)
        from forecasting_core.analysis.analyzer import TimeSeriesAnalyzer
        analyzer = TimeSeriesAnalyzer(df, date_col=date_col, target_col=target_col, group_col=sku_col or None)
        sku_arg = sku_id if sku_col else None
        report = analyzer.analyze(sku_arg)
    except (ValueError, TypeError) as e:
        # A column that exists but holds the wrong kind of data (text as the
        # target, numbers as the date): the caller's mapping, not a server fault.
        log.info("analysis refused the mapping: %s", e)
        raise AppError("analysis_failed", "The data could not be analyzed with these columns.",
                       status_code=422)
    except Exception as e:
        raise internal_error(e, "Analysis failed")

    from backend.dataframes.series import dataframe_series, detect_outliers
    series = dataframe_series(df, date_col, target_col, sku_col, sku_id)

    # Detect outliers via Tukey IQR fences (Q1 − 1.5×IQR … Q3 + 1.5×IQR)
    outliers = detect_outliers(series)

    import math

    def _sanitize(obj):
        if isinstance(obj, dict):
            return {k: _sanitize(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_sanitize(v) for v in obj]
        if isinstance(obj, float) and math.isnan(obj):
            return None
        if hasattr(obj, "item"):
            return obj.item()
        return obj

    return ok({"sku": sku_id, "report": _sanitize(report), "series": series, "outliers": outliers})


# ── Sales kept in step with the database (backend/sales_sync/) ────────────────

class SalesSyncCreate(BaseModel):
    # The column that dates each sale. Optional: when the query's headers make
    # it obvious it is found; when not, the refusal lists the columns to pick from.
    date_column: Optional[str] = Field(default=None, max_length=200)
    interval_minutes: Optional[int] = None
    window_days: Optional[int] = None
    reforecast_on_change: Optional[bool] = None
    # The dataset's name; the screen sends it in the user's language.
    name: Optional[str] = Field(default=None, max_length=200)


class SalesSyncPatch(BaseModel):
    date_column: Optional[str] = Field(default=None, max_length=200)
    interval_minutes: Optional[int] = None
    window_days: Optional[int] = None
    reforecast_on_change: Optional[bool] = None
    enabled: Optional[bool] = None


def _sync_or_404(tenant_id: str, source_id: str) -> dict:
    from backend.sales_sync import service as sync_svc
    row = sync_svc.for_source(tenant_id, source_id)
    if not row:
        raise AppError("sales_sync_not_found", "This data source is not kept in step",
                       status_code=404)
    return row


@router.get("/{source_id}/sales-sync")
def get_sales_sync(source_id: str, user: CurrentUser = Depends(get_current_user)):
    """The sync of this source, or null when it has none."""
    from backend.sales_sync import service as sync_svc
    _ds_or_404(user.tenant_id, source_id)
    row = sync_svc.for_source(user.tenant_id, source_id)
    return ok(sync_svc.public(row) if row else None)


@router.post("/{source_id}/sales-sync")
def create_sales_sync(source_id: str, body: SalesSyncCreate, request: Request,
                      user: CurrentUser = Depends(require_analyst_or_above)):
    """Load the saved query in full into a new dataset and keep it in step:
    every interval the last days are re-read from the database."""
    from backend.sales_sync import service as sync_svc
    src = _ds_or_404(user.tenant_id, source_id)
    created = sync_svc.create(user.tenant_id, user.user_id, source_id,
                              body.model_dump(exclude_none=True))
    audit.note(request, target_id=created["id"], label=src.get("name"),
               after={"dataset_id": created["dataset_id"],
                      "date_column": created["date_column"],
                      "interval_minutes": created["interval_minutes"],
                      "window_days": created["window_days"]})
    return ok(created)


@router.patch("/{source_id}/sales-sync")
def update_sales_sync(source_id: str, body: SalesSyncPatch, request: Request,
                      user: CurrentUser = Depends(require_analyst_or_above)):
    """Change how often the sync runs, how many days it re-reads, which column
    dates the sales, whether new sales wake the forecast, or pause it. Turning
    a stopped sync back on runs it at once."""
    from backend.sales_sync import service as sync_svc
    row = _sync_or_404(user.tenant_id, source_id)
    changes = body.model_dump(exclude_none=True)
    updated = sync_svc.update(user.tenant_id, row["id"], changes)
    audit.note(request, target_id=row["id"],
               before={k: sync_svc.public(row).get(k) for k in changes},
               after={k: updated.get(k) for k in changes})
    return ok(updated)


@router.delete("/{source_id}/sales-sync")
def delete_sales_sync(source_id: str, request: Request,
                      user: CurrentUser = Depends(require_analyst_or_above)):
    """Stop keeping the dataset in step. The dataset and its forecasts stay."""
    from backend.sales_sync import service as sync_svc
    row = _sync_or_404(user.tenant_id, source_id)
    sync_svc.delete(user.tenant_id, row["id"])
    audit.note(request, target_id=row["id"], before={"dataset_id": row["dataset_id"]})
    return ok({"deleted": True, "dataset_id": row["dataset_id"]})


@router.post("/{source_id}/sales-sync/run")
def run_sales_sync(source_id: str, request: Request,
                   user: CurrentUser = Depends(require_analyst_or_above)):
    """Sync now instead of waiting for the interval. Returns the run's numbers
    and the sync's state after it (a failed run is a state, not a 500)."""
    from backend.sales_sync import service as sync_svc
    row = _sync_or_404(user.tenant_id, source_id)
    stats = sync_svc.run_now(user.tenant_id, row["id"])
    audit.note(request, target_id=row["id"], after={"error": stats.get("error"),
                                                     "changed": stats.get("changed")})
    return ok({"run": stats, "sync": sync_svc.public(sync_svc.get(user.tenant_id, row["id"]))})
