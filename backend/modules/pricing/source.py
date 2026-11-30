"""Which sales file the pricing module reads, and which of its columns are which.

The module never keeps its own copy of the sales: it reads the dataset a
completed planning session trained on, with the column mapping that session
stores. That is the company's own upload or its database sync, whatever the
session points at.
"""
from __future__ import annotations

from typing import Optional

from backend.datasets.service import get_dataset
from backend.db import session_store
from backend.errors import AppError
from backend.sessions import planning_service
from backend.sessions import service as session_svc
from backend.sessions.data_gate import resolve_columns
from backend.sessions.planning_scope import refuse_non_planning_session


def resolve(tenant_id: str, session_id: Optional[str] = None) -> dict:
    """`{session_id, dataset_id, path, cols}` for the given (or the active) session."""
    if session_id:
        refuse_non_planning_session(tenant_id, session_id)
    else:
        session_id = planning_service.resolve_active_session(tenant_id)
    if not session_id:
        raise AppError("pricing_no_session",
                       "No completed forecast session yet: the pricing module reads the sales file of one.",
                       status_code=409)
    session = session_svc.get_session(tenant_id, session_id)
    if not session:
        raise AppError("session_not_found", "Session not found", status_code=404)
    dataset = get_dataset(tenant_id, session["dataset_id"]) if session.get("dataset_id") else None
    if not dataset or not dataset.get("file_path"):
        raise AppError("pricing_no_session", "The session has no sales file.", status_code=409)
    resolved = resolve_columns(session_store.get_field(tenant_id, session_id, "columns_cfg") or {})
    if not (resolved["group"] and resolved["date"] and resolved["target"]):
        raise AppError("pricing_columns_not_mapped",
                       "The session does not map the product, date and units columns.",
                       status_code=409)
    return {
        "session_id": session_id, "dataset_id": dataset["id"], "path": dataset["file_path"],
        "cols": {"sku": resolved["group"], "date": resolved["date"], "units": resolved["target"],
                 "mapped": resolved.get("canonical_mapping") or {}},
    }
