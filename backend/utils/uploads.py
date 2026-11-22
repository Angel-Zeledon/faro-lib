"""Reading an uploaded file without trusting its size.

Every upload route used to do `content = await file.read()` and only THEN
compare `len(content)` against the ceiling. The multipart parser has already
spooled the whole body to a temporary file by the time a handler runs, so the
size is known for free (`UploadFile.size`) — but the handler read all of it into
memory before looking. A free or trial tenant could POST a file of several
gigabytes and take the API process (every tenant's) down with it.

`read_capped` refuses on the known size first, then reads at most one byte past
the ceiling, so even an upload whose size the parser did not record cannot land
in memory whole.
"""

from __future__ import annotations

from typing import Callable

from fastapi import UploadFile

from backend.config import settings
from backend.errors import AppError


def _mb(size_bytes: int) -> float:
    return round(size_bytes / (1024 * 1024), 1)


def too_large(size_bytes: int, max_bytes: int) -> AppError:
    return AppError(
        "file_too_large",
        f"File size {_mb(size_bytes)} MB exceeds limit of {round(max_bytes / 1024 / 1024)} MB",
        status_code=413,
        params={"size_mb": _mb(size_bytes), "max_mb": round(max_bytes / 1024 / 1024)},
    )


def default_ceiling_bytes() -> int:
    """The installation's upload ceiling (MAX_UPLOAD_SIZE_MB)."""
    return int(settings.max_upload_size_mb) * 1024 * 1024


async def read_capped(
    file: UploadFile,
    max_bytes: int | None = None,
    *,
    refuse: Callable[[int], None] | None = None,
) -> bytes:
    """The upload's bytes, refusing anything over `max_bytes`.

    `refuse(size_bytes)` — when given — is the route's own size guard (a plan
    limit with its own error code); it is called with the declared size before
    anything is read, and again with the real size after. Without it, anything
    over `max_bytes` (default: the installation ceiling) is a 413
    `file_too_large`.
    """
    cap = default_ceiling_bytes() if max_bytes is None else int(max_bytes)

    def _check(size: int) -> None:
        if refuse is not None:
            refuse(size)
        if size > cap:
            raise too_large(size, cap)

    declared = getattr(file, "size", None)
    if declared is not None:
        _check(int(declared))
    content = await file.read(cap + 1)
    _check(len(content))
    # A spreadsheet or Parquet file small enough to upload can still expand to
    # gigabytes once loaded; refused here, before anything stores it.
    import os
    from backend.dataframes.io import decompression_verdict
    suffix = os.path.splitext(getattr(file, "filename", "") or "")[1]
    reason = decompression_verdict(content, suffix)
    if reason:
        raise AppError(
            "file_too_large", "The file is too large once decompressed.",
            status_code=413,
            params={"size_mb": _mb(len(content)), "max_mb": round(cap / 1024 / 1024),
                    "reason": reason},
        )
    return content
