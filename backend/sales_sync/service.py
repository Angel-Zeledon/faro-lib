"""Sales kept in step with a company's own database, with nobody uploading.

A SQL data source's saved query is loaded in full ONCE into a dataset. From then
on, every `interval_minutes`, the worker re-reads only the last `window_days`
(counted back from the newest sale stored) and swaps that window in
(`dataframes.sales_merge.replace_window`). Why a window and not a merge: what a
database says about recent days is the truth NOW — a cancelled invoice must
disappear and two lines of one product on one day are two rows.

What each step guards against:

1. **The database cuts the window when it can.** Only when the date column
   comes back as a real date/timestamp (`date_filter = 'database'`): comparing a
   TEXT date such as '15/10/2026' to a literal would silently drop rows. Text
   dates are read in full and cut here (`local`). A database that refuses the
   wrapped query (SQL Server will not take a CTE in a derived table) falls back
   to the full read for good (`unsupported`) and the screen says so.
2. **A window that empties is not applied.** A query that suddenly returns far
   fewer rows for days already loaded is far more often a broken query or a
   wrong grant than a week of cancelled sales: the run fails with
   `sales_sync_window_shrank` and the stored history stays.
3. **Unchanged is a no-op.** The window is compared regardless of row order; an
   unchanged database writes nothing, so no new file version, no re-forecast.
4. **Changed data wakes the forecast.** Each enabled schedule whose session reads
   this dataset is set to run now (`retrain_service` then re-forecasts from the
   stored models or refits when they are old). With no schedule, a re-forecast
   schedule is created for the newest forecast trained on this dataset, and the
   activity feed says so.
5. **Failures are a state, not a log line.** Credentials, a missing database or
   a deleted dataset stop the sync (retrying a wrong password locks the
   company's account); anything else is retried on the next interval. Either
   way the bell hears about it once per change of state.
"""

from __future__ import annotations

import logging
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

from backend.activity.events import record_event
from backend.config import settings
from backend.db.connection import _json, execute, query, query_one
from backend.errors import AppError
from backend.sessions.planning_scope import planning_sql

log = logging.getLogger(__name__)

INTERVALS = (60, 180, 360, 720, 1440)
DEFAULT_INTERVAL = 360
DEFAULT_WINDOW_DAYS = 14
MAX_WINDOW_DAYS = 90
MAX_SYNCS_PER_TENANT = 10
LEASE_MINUTES = 30
# A window is "shrunk" when it held at least this many rows and the database
# now returns under half of them.
SHRINK_MIN_ROWS = 20
SHRINK_RATIO = 0.5
# A schedule run that starts within this long of a successful sync does not
# re-read the database again.
FRESH_ENOUGH = timedelta(minutes=10)
# The re-forecast schedule created for a dataset nobody scheduled: every day at
# 6 a.m. in the company's timezone. Between syncs it is what refits the models
# once they are old (`reforecast_full_refit_days`).
AUTO_SCHEDULE_CRON = "0 6 * * *"

FILTER_DATABASE, FILTER_LOCAL, FILTER_UNSUPPORTED = "database", "local", "unsupported"
STATUS_OK, STATUS_ERROR, STATUS_BLOCKED = "ok", "error", "blocked"

# Failures that retrying will not fix: a person has to act, so the sync stops.
_BLOCKING = frozenset({
    "data_source_auth_failed", "data_source_credentials_unreadable",
    "data_source_database_not_found", "data_source_host_not_allowed",
    "data_source_host_forbidden", "data_source_driver_missing",
    "sales_sync_source_missing", "sales_sync_dataset_missing",
    "sales_sync_no_query", "sales_append_columns_differ",
    "sales_sync_date_column_missing",
})
# Failures that are about reaching the database at all: the wrapped query is
# not to blame, so they never demote the window filter to a full read.
_CONNECTION = frozenset({
    "data_source_dns_failed", "data_source_host_unreachable", "data_source_connect_timeout",
    "data_source_tls_failed", "data_source_auth_failed", "data_source_host_rejected",
    "data_source_database_not_found", "data_source_credentials_unreadable",
    "data_source_host_not_allowed", "data_source_host_forbidden", "data_source_driver_missing",
    "data_source_connect_failed", "data_source_not_connected", "data_source_busy",
    "sql_result_too_large",
})


def _bad(code: str, message: str, status: int = 400, **params) -> AppError:
    return AppError(code, message, status_code=status, params=params or None)


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def public(row: dict) -> dict:
    out = {k: _iso(v) for k, v in row.items() if k not in ("lease_until",)}
    out["running"] = bool(row.get("lease_until")) and query_one(
        "SELECT 1 AS x FROM sales_syncs WHERE id = %s AND lease_until > NOW()",
        (row["id"],)) is not None
    return out


def _source(tenant_id: str, source_id: str) -> Optional[dict]:
    from backend.datasources.service import get_source
    return get_source(tenant_id, source_id)


def get(tenant_id: str, sync_id: str) -> dict:
    row = query_one("SELECT * FROM sales_syncs WHERE id = %s AND tenant_id = %s",
                    (sync_id, tenant_id))
    if not row:
        raise _bad("sales_sync_not_found", "Sales sync not found", 404)
    return dict(row)


def for_source(tenant_id: str, source_id: str) -> Optional[dict]:
    row = query_one("SELECT * FROM sales_syncs WHERE tenant_id = %s AND source_id = %s",
                    (tenant_id, source_id))
    return dict(row) if row else None


def for_dataset(tenant_id: str, dataset_id: str) -> Optional[dict]:
    row = query_one("SELECT * FROM sales_syncs WHERE tenant_id = %s AND dataset_id = %s",
                    (tenant_id, dataset_id))
    return dict(row) if row else None


def list_syncs(tenant_id: str) -> list[dict]:
    rows = query(
        "SELECT s.*, d.name AS source_name, t.name AS dataset_name, t.row_count AS dataset_rows "
        "FROM sales_syncs s "
        "LEFT JOIN datasets d ON d.id = s.source_id AND d.tenant_id = s.tenant_id "
        "LEFT JOIN datasets t ON t.id = s.dataset_id AND t.tenant_id = s.tenant_id "
        "WHERE s.tenant_id = %s ORDER BY s.created_at", (tenant_id,)) or []
    return [public(dict(r)) for r in rows]


def _check_interval(value: Any) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = -1
    if v not in INTERVALS:
        raise _bad("sales_sync_interval_invalid", "Interval must be one of the offered values",
                   allowed=", ".join(str(i) for i in INTERVALS))
    return v


def _check_window(value: Any) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = -1
    if not 1 <= v <= MAX_WINDOW_DAYS:
        raise _bad("sales_sync_window_invalid", "Window must be between 1 and 90 days",
                   max_days=MAX_WINDOW_DAYS)
    return v


def _delay_seconds(row: dict) -> float:
    # Up to 10% of jitter so a hundred companies on "every 6 hours" do not all
    # hit their databases at the same second.
    base = int(row["interval_minutes"]) * 60
    return base + random.random() * base * 0.1


# ── Creating ─────────────────────────────────────────────────────────────────

def create(tenant_id: str, user_id: str, source_id: str, body: dict) -> dict:
    """Load the source's query in full into a new dataset and start keeping it
    in step. Refuses (and leaves nothing behind) when the query cannot be read,
    returns nothing, or the date column cannot be told — in that last case the
    error carries the query's columns so the screen can ask."""
    from backend.datasources import service as ds
    from backend.dataframes.sales_merge import latest_date, sales_key_from_columns
    from backend.storage import paths
    from backend.utils.ids import generate_id

    src = _source(tenant_id, source_id)
    if not src:
        raise _bad("data_source_not_found", "Data source not found", 404, source_id=source_id)
    if src.get("source_type") != "sql":
        raise _bad("data_source_not_sql", "Only SQL data sources can be kept in step.")
    if (src.get("sql_config") or {}).get("engine") == "mongodb":
        raise _bad("sales_sync_engine_unsupported", "Sales can only be read from a SQL database.")
    from backend.datasources.service import require_usable
    require_usable(src)
    sql = (src.get("saved_query") or "").strip()
    if not sql:
        raise _bad("sales_sync_no_query", "Save the query that reads the sales first.")
    if for_source(tenant_id, source_id):
        raise _bad("sales_sync_exists", "This data source is already kept in step.", 409)
    count = query_one("SELECT COUNT(*) AS n FROM sales_syncs WHERE tenant_id = %s", (tenant_id,))
    if count and count["n"] >= MAX_SYNCS_PER_TENANT:
        raise _bad("sales_sync_too_many", "Too many synced sources", 409,
                   max=MAX_SYNCS_PER_TENANT)
    interval = _check_interval(body.get("interval_minutes", DEFAULT_INTERVAL))
    window = _check_window(body.get("window_days", DEFAULT_WINDOW_DAYS))
    reforecast = bool(body.get("reforecast_on_change", True))
    wanted_date = (body.get("date_column") or "").strip() or None

    cfg = src.get("sql_config") or {}
    dataset_id = generate_id("ds")
    dst_dir = paths.dataset_dir(tenant_id, dataset_id)
    dst_dir.mkdir(parents=True, exist_ok=True)
    file_path = dst_dir / "data.csv"

    def _discard() -> None:
        for p in dst_dir.glob("*"):
            p.unlink(missing_ok=True)
        try:
            dst_dir.rmdir()
        except OSError:
            pass

    try:
        read = ds.stream_query_to_csv(tenant_id, cfg, sql, file_path,
                                      max_rows=settings.sql_materialize_max_rows,
                                      watch_column=wanted_date)
        columns = read["columns"]
        if read["rows"] == 0:
            raise _bad("sql_result_empty", "The query returned no rows - there is nothing to load.")
        date_col = wanted_date
        if date_col and date_col not in columns:
            raise _bad("sales_sync_date_column_missing",
                       "The query has no column with that name",
                       column=date_col, columns=", ".join(columns[:40]))
        if not date_col:
            guessed = sales_key_from_columns(columns)
            if not guessed:
                raise _bad("sales_sync_date_column_unknown",
                           "Choose which column holds the date of each sale",
                           columns=", ".join(columns[:40]))
            date_col = guessed[0]
        newest = latest_date(str(file_path), date_col)
        if newest is None:
            raise _bad("sales_sync_no_dates", "No date in that column could be read",
                       column=date_col)
        from backend.datasets.service import _enforce_dataset_size
        size = file_path.stat().st_size
        _enforce_dataset_size(tenant_id, size)
    except Exception:
        _discard()
        raise

    # Whether the database itself can cut the window: known only when the
    # column was watched while reading. A guessed column is watched on the
    # first run instead (it starts as a local cut, which is always correct).
    native = read.get("native_dates") if wanted_date else None
    date_filter = FILTER_DATABASE if native else FILTER_LOCAL
    rows, cols = read["rows"], len(columns)
    name = (body.get("name") or "").strip() or f"{src.get('name')} (live)"
    execute(
        """INSERT INTO datasets
           (id, tenant_id, name, description, original_filename, file_type, file_path,
            size_bytes, row_count, column_count, source_type, connection_status,
            parent_id, uploaded_by, uploaded_at, updated_at)
           VALUES (%s,%s,%s,%s,%s,'csv',%s,%s,%s,%s,'file','connected',%s,%s,NOW(),NOW())""",
        (dataset_id, tenant_id, name, src.get("description"), f"{name}.csv", str(file_path),
         size, rows, cols, source_id, user_id),
    )
    row = query_one(
        """INSERT INTO sales_syncs (tenant_id, source_id, dataset_id, date_column,
                interval_minutes, window_days, reforecast_on_change, date_filter, latest_date,
                last_run_at, last_ok_at, last_changed_at, last_stats, next_run_at, created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW(),NOW(),NOW(),%s,
                   NOW() + make_interval(mins => %s),%s)
           RETURNING *""",
        (tenant_id, source_id, dataset_id, date_col, interval, window, reforecast,
         date_filter, newest,
         _json({"initial_load": True, "total_rows": rows, "latest_date": newest}),
         interval, user_id),
    )
    _count_on_source(tenant_id, source_id, rows, cols)
    ds._track_new_sales(tenant_id, dataset_id)
    record_event(tenant_id, user_id, "sales_sync.created", resource=row["id"],
                 details={"source_name": src.get("name"), "rows": rows})
    return public(dict(row))


def _count_on_source(tenant_id: str, source_id: str, rows: int, cols: int) -> None:
    """The connection's card shows how much its data holds; a connection has
    no file to measure, so the numbers are written on it (as a copy does)."""
    execute("UPDATE datasets SET row_count = %s, column_count = %s, updated_at = NOW() "
            "WHERE id = %s AND tenant_id = %s", (rows, cols, source_id, tenant_id))


# ── Changing ─────────────────────────────────────────────────────────────────

def update(tenant_id: str, sync_id: str, body: dict) -> dict:
    row = get(tenant_id, sync_id)
    sets: list[str] = []
    params: list[Any] = []
    if "interval_minutes" in body and body["interval_minutes"] is not None:
        sets.append("interval_minutes = %s")
        params.append(_check_interval(body["interval_minutes"]))
    if "window_days" in body and body["window_days"] is not None:
        sets.append("window_days = %s")
        params.append(_check_window(body["window_days"]))
    if "reforecast_on_change" in body and body["reforecast_on_change"] is not None:
        sets.append("reforecast_on_change = %s")
        params.append(bool(body["reforecast_on_change"]))
    if "date_column" in body and body["date_column"]:
        col = str(body["date_column"]).strip()
        from backend.dataframes.io import dataset_preview
        ds_row = query_one("SELECT file_path FROM datasets WHERE id = %s AND tenant_id = %s",
                           (row["dataset_id"], tenant_id))
        columns = [str(c) for c in dataset_preview(ds_row["file_path"], 1)["columns"]] \
            if ds_row and ds_row.get("file_path") else []
        if col not in columns:
            raise _bad("sales_sync_date_column_missing", "The data has no column with that name",
                       column=col, columns=", ".join(columns[:40]))
        if col != row["date_column"]:
            # A new column has to prove again that the database can cut on it.
            sets += ["date_column = %s", "date_filter = %s"]
            params += [col, FILTER_LOCAL]
    if "enabled" in body and body["enabled"] is not None:
        enabled = bool(body["enabled"])
        sets.append("enabled = %s")
        params.append(enabled)
        if enabled and row["status"] == STATUS_BLOCKED:
            # Turning a stopped sync back on is the person saying "I fixed it".
            # The old reason goes with the block: left on the row, the card read
            # "Al día" beside it (prod QA 2026-11-30). The run queued for now
            # puts it back if nothing was fixed.
            sets += ["status = 'ok'", "next_run_at = NOW()",
                     "last_error_code = NULL", "last_error_params = NULL"]
    if not sets:
        return public(row)
    sets.append("updated_at = NOW()")
    updated = query_one(
        f"UPDATE sales_syncs SET {', '.join(sets)} WHERE id = %s AND tenant_id = %s RETURNING *",
        (*params, sync_id, tenant_id))
    return public(dict(updated))


def delete(tenant_id: str, sync_id: str) -> None:
    """Stop keeping the dataset in step. The dataset and every forecast made
    from it stay (sessions are permanent); it simply stops changing."""
    get(tenant_id, sync_id)
    execute("DELETE FROM sales_syncs WHERE id = %s AND tenant_id = %s", (sync_id, tenant_id))


# ── Running ──────────────────────────────────────────────────────────────────

def claim_due(limit: int = 5) -> list[dict]:
    """Lease the syncs due for a run. Stopped ones are not claimed."""
    return query(
        """UPDATE sales_syncs SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id IN (
                SELECT id FROM sales_syncs
                 WHERE enabled AND status <> 'blocked' AND next_run_at <= NOW()
                   AND (lease_until IS NULL OR lease_until < NOW())
                 ORDER BY next_run_at LIMIT %s FOR UPDATE SKIP LOCKED)
        RETURNING *""",
        (LEASE_MINUTES, limit)) or []


def run_now(tenant_id: str, sync_id: str) -> dict:
    """The person's "sync now". Honours the lease so two runs never overlap."""
    leased = query(
        """UPDATE sales_syncs SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id = %s AND tenant_id = %s AND (lease_until IS NULL OR lease_until < NOW())
        RETURNING *""", (LEASE_MINUTES, sync_id, tenant_id))
    if not leased:
        get(tenant_id, sync_id)
        raise _bad("sales_sync_running", "This sync is already running", 409)
    return run(dict(leased[0]))


def _since(row: dict) -> str:
    newest = row.get("latest_date")
    if isinstance(newest, str):
        newest = date.fromisoformat(newest)
    if not newest:
        return "1900-01-01"
    return (newest - timedelta(days=int(row["window_days"]))).isoformat()


def _read_window(row: dict, cfg: dict, sql: str, since: str, dest: Path) -> tuple[dict, str]:
    """Read the window into `dest`. Returns (read summary, date_filter now)."""
    from backend.datasources import service as ds

    engine = cfg.get("engine", "postgresql")
    max_rows = settings.sql_materialize_max_rows
    mode = row.get("date_filter") or FILTER_LOCAL
    if mode == FILTER_DATABASE:
        try:
            wrapped = ds.windowed_sql(engine, sql, row["date_column"], since)
            return ds.stream_query_to_csv(row["tenant_id"], cfg, wrapped, dest,
                                          max_rows=max_rows), FILTER_DATABASE
        except AppError as exc:
            if exc.code in _CONNECTION:
                raise
            log.warning("sales sync %s: the database refused the dated query (%s); "
                        "reading in full from now on", row["id"], exc.code)
            mode = FILTER_UNSUPPORTED
    read = ds.stream_query_to_csv(row["tenant_id"], cfg, sql, dest, max_rows=max_rows,
                                  watch_column=row["date_column"])
    if mode == FILTER_LOCAL and read.get("native_dates"):
        # The column turned out to be a real date: the next run lets the
        # database do the cutting.
        mode = FILTER_DATABASE
    return read, mode


def run(row: dict) -> dict:
    """One run of one sync. Never raises: a failure becomes the sync's state.
    Returns the run's stats (with `error` set when it failed)."""
    from backend.datasources import service as ds
    from backend.dataframes.sales_merge import SalesMergeError, replace_window

    tenant_id = row["tenant_id"]
    stats: dict[str, Any] = {"error": None}
    incoming: Optional[Path] = None
    try:
        src = _source(tenant_id, row["source_id"])
        if not src:
            raise _bad("sales_sync_source_missing", "The connected database was deleted", 409)
        target = query_one("SELECT file_path, name, original_filename FROM datasets "
                           "WHERE id = %s AND tenant_id = %s",
                           (row["dataset_id"], tenant_id))
        if not target or not target.get("file_path") or not Path(target["file_path"]).is_file():
            raise _bad("sales_sync_dataset_missing", "The data this sync feeds was deleted", 409)
        sql = (src.get("saved_query") or "").strip()
        if not sql:
            raise _bad("sales_sync_no_query", "The data source has no saved query", 409)
        cfg = src.get("sql_config") or {}
        since = _since(row)
        existing = Path(target["file_path"])
        incoming = existing.with_name("incoming.csv")
        read, mode = _read_window(row, cfg, sql, since, incoming)
        try:
            content, merged = replace_window(str(existing), str(incoming),
                                             date_col=row["date_column"], since=since)
        except SalesMergeError as exc:
            raise _bad(exc.code, str(exc), 409, **exc.params) from None
        stats.update(merged)
        stats["date_filter"] = mode
        stats["read_rows"] = read["rows"]
        before, after = merged["window_rows_before"], merged["window_rows_after"]
        if before > 0 and (after == 0 or (before >= SHRINK_MIN_ROWS and after < before * SHRINK_RATIO)):
            raise _bad("sales_sync_window_shrank",
                       "The database returned far fewer sales for days already loaded",
                       409, since=since, before=before, after=after)
        if content is not None:
            from backend.datasets.service import _enforce_dataset_size
            _enforce_dataset_size(tenant_id, len(content))
            ds.swap_dataset_file(tenant_id, row["dataset_id"], content, ".csv",
                                 # The name a person sees in every picker stays
                                 # the one it was given, not the file on disk.
                                 target.get("original_filename") or f"{target.get('name')}.csv",
                                 compress_previous=True)
            ds._track_new_sales(tenant_id, row["dataset_id"])
            _count_on_source(tenant_id, row["source_id"], merged["total_rows"], len(read["columns"]))
        _succeed(row, stats, mode, changed=content is not None)
        if content is not None:
            record_event(tenant_id, "system", "sales_sync.run_applied", resource=row["id"],
                         details={"source_name": src.get("name"),
                                  "rows": after, "latest_date": merged.get("latest_date")})
            if row.get("reforecast_on_change"):
                stats["reforecast"] = wake_forecasts(tenant_id, row["dataset_id"])
    except AppError as exc:
        stats["error"] = exc.code
        _fail(row, exc)
    except Exception as exc:  # noqa: BLE001 - the last net: the state must say it failed
        log.exception("sales sync %s failed", row.get("id"))
        stats["error"] = "sales_sync_failed"
        _fail(row, AppError("sales_sync_failed", "The sync failed", status_code=500,
                            params={"detail": type(exc).__name__}))
    finally:
        if incoming is not None:
            incoming.unlink(missing_ok=True)
            incoming.with_name(incoming.name + ".tmp").unlink(missing_ok=True)
    return stats


def _succeed(row: dict, stats: dict, mode: str, *, changed: bool) -> None:
    recovered = row.get("status") != STATUS_OK and row.get("last_error_code")
    execute(
        """UPDATE sales_syncs SET status = 'ok', last_run_at = NOW(), last_ok_at = NOW(),
                  last_changed_at = CASE WHEN %s THEN NOW() ELSE last_changed_at END,
                  latest_date = COALESCE(%s::date, latest_date), date_filter = %s,
                  last_error_code = NULL, last_error_params = NULL, last_stats = %s,
                  lease_until = NULL, updated_at = NOW(),
                  next_run_at = NOW() + make_interval(secs => %s)
            WHERE id = %s""",
        (changed, stats.get("latest_date"), mode, _json(stats), _delay_seconds(row), row["id"]))
    from backend.datasources.service import mark_reachable
    mark_reachable(row["tenant_id"], row["source_id"])
    if recovered:
        record_event(row["tenant_id"], "system", "sales_sync.recovered", resource=row["id"],
                     details={"source_name": _source_name(row)})


def _fail(row: dict, exc: AppError) -> None:
    blocked = exc.code in _BLOCKING
    execute(
        """UPDATE sales_syncs SET status = %s, last_run_at = NOW(), last_error_code = %s,
                  last_error_params = %s, lease_until = NULL, updated_at = NOW(),
                  next_run_at = NOW() + make_interval(secs => %s)
            WHERE id = %s""",
        (STATUS_BLOCKED if blocked else STATUS_ERROR, exc.code, _json(exc.params or {}),
         _delay_seconds(row), row["id"]))
    # Once per change of state: a sync already failing for this reason says nothing more.
    if row.get("last_error_code") != exc.code:
        record_event(
            row["tenant_id"], "system",
            "sales_sync.blocked" if blocked else "sales_sync.run_failed",
            resource=row["id"], details={"source_name": _source_name(row)},
            reason="sales_sync_stopped" if blocked else "sales_sync_failing",
            reason_params={"source_name": _source_name(row), "code": exc.code},
            status="error",
        )


def _source_name(row: dict) -> Optional[str]:
    r = query_one("SELECT name FROM datasets WHERE id = %s AND tenant_id = %s",
                  (row["source_id"], row["tenant_id"]))
    return (r or {}).get("name")


# ── What changed data sets in motion ─────────────────────────────────────────

def _schedules_on(tenant_id: str, dataset_id: str) -> list[dict]:
    return query(
        """SELECT j.id, j.session_id, j.enabled FROM scheduled_jobs j
             JOIN sessions s ON s.id = j.session_id AND s.tenant_id = j.tenant_id
            WHERE j.tenant_id = %s AND s.dataset_id = %s""",
        (tenant_id, dataset_id)) or []


def _forecast_to_follow(tenant_id: str, dataset_id: str) -> Optional[dict]:
    """The newest completed forecast a person trained on this dataset."""
    row = query_one(
        f"""SELECT id, name FROM sessions
            WHERE tenant_id = %s AND dataset_id = %s AND {planning_sql()}
            ORDER BY COALESCE(is_reforecast, FALSE), updated_at DESC LIMIT 1""",
        (tenant_id, dataset_id))
    return dict(row) if row else None


def wake_forecasts(tenant_id: str, dataset_id: str) -> dict:
    """New sales landed in `dataset_id`: make every enabled schedule that
    trains on it run now. With none, create a re-forecast schedule for the
    newest forecast trained on it (once: a schedule a person later turned off
    is respected, never re-created). Returns what it did."""
    out = {"woken": 0, "created": None}
    schedules = _schedules_on(tenant_id, dataset_id)
    enabled = [s for s in schedules if s["enabled"]]
    if enabled:
        execute("UPDATE scheduled_jobs SET next_run = NOW() WHERE id = ANY(%s)",
                ([s["id"] for s in enabled],))
        out["woken"] = len(enabled)
        return out
    if schedules:
        return out          # turned off by a person: not ours to turn back on
    session = _forecast_to_follow(tenant_id, dataset_id)
    if not session:
        return out          # nothing trained on it yet: the first training is a person's
    created = query_one(
        """INSERT INTO scheduled_jobs (id, tenant_id, session_id, cron_expr, next_run,
                                      enabled, retrain_mode)
           VALUES (gen_random_uuid()::text, %s, %s, %s, NOW(), TRUE, 'reforecast')
           ON CONFLICT DO NOTHING RETURNING id""",
        (tenant_id, session["id"], AUTO_SCHEDULE_CRON))
    if created:
        out["created"] = created["id"]
        record_event(tenant_id, "system", "sales_sync.schedule_created",
                     resource=session["id"], details={"session_name": session.get("name")})
    return out


def refresh_for_schedule(tenant_id: str, dataset_id: str) -> Optional[dict]:
    """Called by a scheduled run before it reads `dataset_id`: when a sync
    feeds it and has not succeeded in the last few minutes, run it now so the
    run reads today's sales. Returns the run's stats, or None when there was
    nothing to do (no sync, stopped, already fresh, already running)."""
    row = for_dataset(tenant_id, dataset_id)
    if not row or not row["enabled"] or row["status"] == STATUS_BLOCKED:
        return None
    leased = query(
        """UPDATE sales_syncs SET lease_until = NOW() + make_interval(mins => %s)
            WHERE id = %s AND (lease_until IS NULL OR lease_until < NOW())
              AND (last_ok_at IS NULL OR last_ok_at < NOW() - make_interval(secs => %s))
        RETURNING *""",
        (LEASE_MINUTES, row["id"], int(FRESH_ENOUGH.total_seconds())))
    if not leased:
        return None
    return run(dict(leased[0]))
