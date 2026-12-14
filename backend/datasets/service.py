import math
from pathlib import Path
from typing import Optional

from fastapi import UploadFile

from backend.config import settings
from backend.db.connection import query_one, query, execute
from backend.entitlements.service import enforce_limit, tenant_limits
from backend.tenants.service import get_tenant
from backend.utils.ids import generate_id

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".parquet", ".xls", ".json"}


def _enforce_dataset_size(tenant_id: str, size_bytes: int) -> None:
    """
    The tenant's plan (or per-tenant quota override) max_dataset_size_mb is the
    authoritative upload cap — an enterprise plan's 2000 MB must not be silently
    truncated by the global settings.max_upload_size_mb (200 MB). The global
    value only acts as an infra ceiling when the plan defines no limit (None).
    """
    size_mb = size_bytes / (1024 * 1024)
    tenant = get_tenant(tenant_id)
    plan_max_mb = tenant_limits(tenant)["max_dataset_size_mb"] if tenant else None
    if plan_max_mb is not None:
        # Raises 403 PLAN_LIMIT_REACHED; no-op in testing mode.
        enforce_limit(
            tenant_id, "max_dataset_size_mb", current=math.ceil(size_mb), adding=0
        )
    elif not settings.testing_mode and size_bytes > settings.max_upload_size_mb * 1024 * 1024:
        raise ValueError(
            f"File size {size_mb:.1f} MB exceeds "
            f"limit of {settings.max_upload_size_mb} MB"
        )


async def upload_dataset(
    tenant_id: str, user_id: str, file: UploadFile, *, track: bool = True,
) -> dict:
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"File type '{suffix}' not supported. Allowed: {sorted(ALLOWED_EXTENSIONS)}"
        )

    # Size refused BEFORE the bytes reach memory (backend/utils/uploads.py).
    from backend.utils.uploads import read_capped
    tenant = get_tenant(tenant_id)
    plan_max_mb = tenant_limits(tenant)["max_dataset_size_mb"] if tenant else None
    content = await read_capped(
        file, (plan_max_mb or settings.max_upload_size_mb) * 1024 * 1024,
        refuse=lambda n: _enforce_dataset_size(tenant_id, n),
    )
    size_bytes = len(content)

    dataset_id = generate_id("ds")

    # Binary file stays on disk
    from backend.storage import paths
    dst_dir = paths.dataset_dir(tenant_id, dataset_id)
    dst_dir.mkdir(parents=True, exist_ok=True)
    file_path = dst_dir / f"data{suffix}"
    with open(file_path, "wb") as f:
        f.write(content)

    # Rows and columns are stored when the file lands. They used to be filled
    # only by the column step of the wizard, so a file whose step never
    # finished showed size and type but no rows or columns, forever.
    from backend.dataframes.io import count_table
    row_count, column_count = count_table(content, suffix)

    execute(
        """INSERT INTO datasets
           (id, tenant_id, name, original_filename, file_type, file_path,
            size_bytes, row_count, column_count, uploaded_by, uploaded_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())""",
        (
            dataset_id,
            tenant_id,
            Path(file.filename).stem,
            file.filename,
            suffix.lstrip("."),
            str(file_path),
            size_bytes,
            row_count,
            column_count,
            user_id,
        ),
    )
    # A sales file just landed: grade the live forecasts against it in the
    # background (notification only; see forecast_check/tracking.py).
    # `track=False` is for a file whose columns nobody has confirmed yet (a sales
    # report that arrived by e-mail with a different header): grading forecasts
    # against it would be guessing a mapping.
    if track:
        from backend.datasources.service import _track_new_sales
        _track_new_sales(tenant_id, dataset_id)
    return get_dataset(tenant_id, dataset_id)


def for_client(row: dict) -> dict:
    """A dataset row as a response shows it: without where its file lives on the
    server, which no client can use and an attacker can. The routes apply it;
    everything inside the backend keeps reading `file_path`."""
    return {k: v for k, v in row.items() if k != "file_path"} if row else row


def get_dataset(tenant_id: str, dataset_id: str) -> Optional[dict]:
    return query_one(
        "SELECT * FROM datasets WHERE id = %s AND tenant_id = %s",
        (dataset_id, tenant_id),
    )


def list_datasets(tenant_id: str, skip: int = 0, limit: int = 50) -> list[dict]:
    # SQL connections are excluded on purpose: this list feeds the training
    # wizard's dataset picker, and a SQL source has no file to train on until
    # its query is materialized (which produces a normal 'file' row here).
    from backend.datasources.service import _fill_missing_counts
    rows = query(
        "SELECT * FROM datasets WHERE tenant_id = %s "
        "AND COALESCE(source_type, 'file') != 'sql' "
        "ORDER BY uploaded_at DESC LIMIT %s OFFSET %s",
        (tenant_id, limit, skip),
    )
    return [_fill_missing_counts(r) for r in rows]


# Gate answers about how a FILE is written (not about a session's choices):
# they belong to the dataset and are reused by every later load of it.
DATASET_SCOPED_ANSWERS = ("ambiguous_dot_thousands",)


def stored_format_answers(row: Optional[dict]) -> dict:
    """{issue_type: option_code} remembered on this dataset row."""
    answers = (row or {}).get("format_answers")
    return dict(answers) if isinstance(answers, dict) else {}


def remember_format_answers(tenant_id: str, dataset_id: str, chosen: dict) -> dict:
    """Store the dataset-scoped part of `chosen` on the dataset; returns what is stored."""
    from backend.db.connection import _json
    ds = get_dataset(tenant_id, dataset_id)
    if not ds:
        return {}
    answers = stored_format_answers(ds)
    fresh = {k: v for k, v in (chosen or {}).items() if k in DATASET_SCOPED_ANSWERS and v}
    if fresh and any(answers.get(k) != v for k, v in fresh.items()):
        answers.update(fresh)
        execute("UPDATE datasets SET format_answers = %s WHERE id = %s AND tenant_id = %s",
                (_json(answers), dataset_id, tenant_id))
    return answers


def update_stats(tenant_id: str, dataset_id: str, row_count: int, column_count: int) -> None:
    execute(
        "UPDATE datasets SET row_count = %s, column_count = %s WHERE id = %s AND tenant_id = %s",
        (row_count, column_count, dataset_id, tenant_id),
    )
