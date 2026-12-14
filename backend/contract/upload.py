"""Getting an uploaded file onto disk without reading it into memory (contract spec 4.7, step 1).

`stream_upload` copies the file in 1 MiB blocks to `storage/<tenant>/loads/<load_id>/raw.<ext>`
while hashing it. The size ceiling is checked as the bytes arrive, so an oversized file is refused
after at most one block past the limit and the partial copy is removed.
"""
from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path
from typing import Any, Optional

from backend.config import settings
from backend.errors import AppError
from backend.storage import paths

BLOCK = 1 << 20
MB = 1024 * 1024


class FileTooLarge(Exception):
    """The file is past the ceiling. Carries both sizes so the block issue can name them."""

    def __init__(self, size_bytes: int, limit_bytes: int):
        self.size_bytes, self.limit_bytes = size_bytes, limit_bytes
        super().__init__(f"{size_bytes} bytes exceeds {limit_bytes}")

    @property
    def params(self) -> dict:
        return {"size_mb": round(self.size_bytes / MB, 1), "limit_mb": round(self.limit_bytes / MB)}


ALLOWED_SUFFIXES = frozenset({".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".parquet", ".zip"})


def size_cap_bytes(tenant_id: str) -> int:
    """The ceiling per upload: the smaller of the plan's `max_dataset_size_mb` and the installation's
    `MAX_UPLOAD_SIZE_MB`. The installation ceiling always applies; plan numbers are unchanged."""
    from backend.entitlements.service import tenant_limits
    from backend.tenants.service import get_tenant
    tenant = get_tenant(tenant_id)
    plan_max_mb = tenant_limits(tenant)["max_dataset_size_mb"] if tenant else None
    limits = [int(mb) for mb in (plan_max_mb, settings.max_upload_size_mb) if mb]
    return min(limits) * MB


def uncompressed_bytes(path: Path) -> int:
    """What the file weighs once unpacked: an .xlsx or .zip is a zip archive; anything else is itself."""
    if path.suffix.lower() in (".xlsx", ".zip"):
        try:
            with zipfile.ZipFile(path) as archive:
                return sum(info.file_size for info in archive.infolist())
        except zipfile.BadZipFile:
            pass
    return path.stat().st_size


def _total_size(upload: Any, fallback: int) -> int:
    declared = getattr(upload, "size", None)
    if isinstance(declared, int) and declared >= fallback:
        return declared
    try:
        here = upload.file.tell()
        total = upload.file.seek(0, os.SEEK_END)
        upload.file.seek(here)
        return max(int(total), fallback)
    except (OSError, ValueError, AttributeError):
        return fallback


def stream_upload(tenant_id: str, load_id: str, upload: Any, *,
                  cap_bytes: Optional[int] = None) -> tuple[Path, str, int]:
    """Write `upload` to the load's folder as `raw.<ext>`; return (path, sha256, bytes).
    Raises `FileTooLarge` past the ceiling (the plan's, unless `cap_bytes` is given) with nothing left on disk."""
    cap = size_cap_bytes(tenant_id) if cap_bytes is None else cap_bytes
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:       # also keeps NTFS stream names ("a.csv:x") out of the path
        raise AppError("contract_file_type_unsupported", f"File type '{suffix}' is not supported.",
                       status_code=422, params={"suffix": suffix})
    folder = paths.load_dir(tenant_id, load_id)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"raw{suffix}"
    partial = folder / f"raw{suffix}.part"
    digest, size = hashlib.sha256(), 0
    try:
        with open(partial, "wb") as out:
            while True:
                block = upload.file.read(BLOCK)
                if not block:
                    break
                size += len(block)
                if size > cap:
                    raise FileTooLarge(_total_size(upload, size), cap)
                digest.update(block)
                out.write(block)
        os.replace(partial, dest)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return dest, digest.hexdigest(), size
