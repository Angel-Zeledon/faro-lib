"""
DB operations for session configuration blobs, results, and training logs.
Replaces 8+ per-session JSON files with JSONB columns in two tables.
"""

from typing import Any, Optional

from backend.db.connection import query, query_one, execute, _json, _sanitize

_CONFIG_FIELDS = frozenset({
    "dataset_ref",
    "inspection",
    "columns_cfg",
    "features_cfg",
    "models_cfg",
    "validation_cfg",
    "business_cfg",
    "forecast_cfg",
    "granularity_cfg",
})


# ── Session config blobs ───────────────────────────────────────────────────

def get_field(tenant_id: str, session_id: str, field: str) -> Optional[Any]:
    if field not in _CONFIG_FIELDS:
        raise ValueError(f"Unknown config field: {field}")
    row = query_one(
        f"SELECT {field} FROM session_configs WHERE session_id = %s AND tenant_id = %s",
        (session_id, tenant_id),
    )
    return row[field] if row else None


def set_field(tenant_id: str, session_id: str, field: str, value: Any) -> Optional[Any]:
    """Write one config blob and return it AS THE DATABASE NOW HOLDS IT.

    The returned value is a measurement, not an echo of the argument, and the
    two are not always the same: `_json` replaces NaN/Inf with None on the way
    in, so a handler that returned its own `value` to the client would report a
    number that Postgres stored as null. Callers that tell a user "saved" should
    report this, and should treat a None here (no row came back — the statement
    matched nothing) as a failed save rather than a silent success.
    """
    if field not in _CONFIG_FIELDS:
        raise ValueError(f"Unknown config field: {field}")
    row = query_one(
        f"""INSERT INTO session_configs (session_id, tenant_id, {field}, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (session_id) DO UPDATE
            SET {field} = EXCLUDED.{field}, updated_at = NOW()
            RETURNING {field}""",
        (session_id, tenant_id, _json(value)),
    )
    return row[field] if row else None


def clear_field(tenant_id: str, session_id: str, field: str) -> None:
    if field not in _CONFIG_FIELDS:
        raise ValueError(f"Unknown config field: {field}")
    execute(
        f"""UPDATE session_configs SET {field} = NULL, updated_at = NOW()
            WHERE session_id = %s AND tenant_id = %s""",
        (session_id, tenant_id),
    )


def get_all_configs(tenant_id: str, session_id: str) -> dict:
    row = query_one(
        "SELECT * FROM session_configs WHERE session_id = %s AND tenant_id = %s",
        (session_id, tenant_id),
    )
    return dict(row) if row else {}


# ── Session results ────────────────────────────────────────────────────────

def get_training_result(tenant_id: str, session_id: str) -> Optional[dict]:
    row = query_one(
        "SELECT training_result FROM session_results WHERE session_id = %s AND tenant_id = %s",
        (session_id, tenant_id),
    )
    return row["training_result"] if row else None


def set_training_result(tenant_id: str, session_id: str, value: dict) -> None:
    execute(
        """INSERT INTO session_results (session_id, tenant_id, training_result, updated_at)
           VALUES (%s, %s, %s, NOW())
           ON CONFLICT (session_id) DO UPDATE
           SET training_result = EXCLUDED.training_result, updated_at = NOW()""",
        (session_id, tenant_id, _json(value)),
    )


def decode_forecasts(row: Optional[dict]) -> Optional[dict]:
    """The forecasts of a session_results row: the compressed copy when there
    is one (every run saved since 2026-11-03), else the JSONB of older runs."""
    if not row:
        return None
    blob = row.get("forecasts_z")
    if blob is not None:
        import json
        import zlib
        return json.loads(zlib.decompress(bytes(blob)).decode("utf-8"))
    return row.get("forecasts")


def get_forecasts(tenant_id: str, session_id: str) -> Optional[dict]:
    row = query_one(
        "SELECT forecasts, forecasts_z FROM session_results WHERE session_id = %s AND tenant_id = %s",
        (session_id, tenant_id),
    )
    return decode_forecasts(row)


def _execute_on_own_connection(sql: str, params: tuple) -> None:
    """One large write on a connection opened for it and closed right after.

    A pooled connection that parses a large JSONB value (tens of MB for a
    1,000-product catalogue) keeps that memory for as long as it lives, and
    the next statement on it can push the database over its ceiling: on
    2026-11-03 production's Postgres was killed twice by the kernel, at 3 GB,
    each time a family member saved its forecasts. Closing the connection ends
    the backend process, which hands the memory back at once.
    """
    import psycopg2
    from backend.config import settings
    conn = psycopg2.connect(settings.database_url)
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, params)
    finally:
        conn.close()


def set_forecasts(tenant_id: str, session_id: str, value: dict) -> None:
    """Store a run's forecasts COMPRESSED (`forecasts_z`), with only the
    product list in the JSONB column (what SQL readers such as Consenso use).

    Parsed as JSONB, the series of a 1,000-product daily run (each model
    carries the full history) needed more than the database's 3 GB, and the
    kernel killed it on every save (production, 2026-11-03). As compressed
    bytes the database only stores them: memory is the size of the blob,
    roughly a tenth of the text."""
    import json
    import zlib
    import psycopg2
    text = json.dumps(_sanitize(value), separators=(",", ":"), default=str)
    blob = zlib.compress(text.encode("utf-8"), 6)
    skeleton = {str(k): {} for k in value}
    _execute_on_own_connection(
        """INSERT INTO session_results (session_id, tenant_id, forecasts, forecasts_z, updated_at)
           VALUES (%s, %s, %s, %s, NOW())
           ON CONFLICT (session_id) DO UPDATE
           SET forecasts = EXCLUDED.forecasts, forecasts_z = EXCLUDED.forecasts_z,
               updated_at = NOW()""",
        (session_id, tenant_id, _json(skeleton), psycopg2.Binary(blob)),
    )


# ── Training logs ──────────────────────────────────────────────────────────

def append_log(tenant_id: str, session_id: str, job_id: str, message: str) -> None:
    execute(
        """INSERT INTO training_logs (tenant_id, session_id, job_id, message, logged_at)
           VALUES (%s, %s, %s, %s, NOW())""",
        (tenant_id, session_id, job_id, message),
    )


def get_logs(tenant_id: str, session_id: str, job_id: str, tail: int = 100) -> list[str]:
    # Scoped by tenant and session as well as by job: every other read in this
    # module is tenant-scoped, and a read that trusts an id on its own is one
    # leaked or reused id away from returning another tenant's rows.
    rows = query(
        """SELECT message FROM training_logs
           WHERE job_id = %s AND tenant_id = %s AND session_id = %s
           ORDER BY logged_at DESC LIMIT %s""",
        (job_id, tenant_id, session_id, tail),
    )
    return [r["message"] for r in reversed(rows)]
