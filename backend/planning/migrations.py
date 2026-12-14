"""Wave B migrations: planning tables."""
from __future__ import annotations

MIGRATIONS: list[tuple[str, str]] = []

STATUS_INPUT_TABLES: tuple[str, ...] = ("transfer_lanes", "bom_items", "tenant_modules")
