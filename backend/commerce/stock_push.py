"""Stock read from another system, pushed through the inventory sync.

Shared by the online-store connectors (`commerce.service`) and the accounting
connectors (`accounting.service`): one push profile per connection
(`source_kind = push`, a full snapshot), previewed with a dry run before it is
enabled, and every snapshot passes the inventory sync's own safety brake, the
same one a stock file meets. A SKU the other system does not list is never
zeroed because it is absent (`missing_policy = ignore`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, Optional
from uuid import uuid4

from backend.db.connection import query, query_one

PART_ROWS = 5000
PREVIEW_ROWS = 2000


def target_warehouse(tenant_id: str) -> tuple[Optional[str], bool]:
    """(warehouse the stock lands in, whether a new warehouse may be created).

    The other system's stock is ONE total per SKU, so it needs ONE warehouse to
    land in: a company with none yet gets it created (as the first stock file
    does); a company with a default warehouse, or only one, uses that; with
    several and no default it is (None, False) and the rows are refused
    (`unknown_warehouse`) rather than guessed into the wrong place."""
    houses = query("SELECT name, is_default FROM warehouses WHERE tenant_id = %s", (tenant_id,)) or []
    chosen = next((h["name"] for h in houses if h["is_default"]), None) or (
        houses[0]["name"] if len(houses) == 1 else None)
    return chosen, not houses


def ensure_profile(tenant_id: str, user_id: str, profile_id: Optional[str], name: str,
                   interval_minutes: int, fields: Iterable[str] = ("sku", "current_stock", "display_name"),
                   suffix: str = "") -> dict:
    """The connection's push profile: the existing one, or a new one mapping
    `fields` (each read from the column of the same name)."""
    from backend.inventory_sync import profiles
    if profile_id:
        existing = profiles.get(tenant_id, profile_id)
        if existing:
            return existing
    name = name[:100]
    if query_one("SELECT 1 AS x FROM inventory_sync_profiles WHERE tenant_id = %s AND name = %s",
                 (tenant_id, name)):
        name = f"{name[:90]} ({suffix[:6]})"
    chosen, allow_new = target_warehouse(tenant_id)
    return profiles.create(tenant_id, user_id, {
        "name": name, "source_kind": "push", "stock_model": "snapshot",
        "allow_new_warehouses": allow_new, "default_warehouse": chosen,
        "mapping": {f: {"column": f} for f in fields},
        "missing_policy": "ignore", "negative_policy": "reject", "duplicate_policy": "reject",
        "interval_minutes": max(profiles.min_interval(), int(interval_minutes)),
    })


def push_snapshot(tenant_id: str, user_id: str, profile: dict, rows: list[dict], key_prefix: str) -> dict:
    """Push `rows` as one full snapshot. Returns the inventory sync's run (its
    `status` is `success`, `braked`, or a failure). Raises the sync's own
    `AppError`s (a paused profile, a refused batch)."""
    from backend.inventory_sync import ingest, profiles
    if not profile.get("enabled"):
        ingest.ingest(tenant_id, user_id, profile["id"], batch_id=f"preview-{uuid4().hex[:16]}",
                      rows=rows[:PREVIEW_ROWS], dry_run=True)
        profiles.set_enabled(tenant_id, profile["id"], True)
    key = f"{key_prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    pieces = [rows[i:i + PART_ROWS] for i in range(0, len(rows), PART_ROWS)]
    out: dict = {}
    for n, piece in enumerate(pieces, start=1):
        out = ingest.ingest(tenant_id, user_id, profile["id"], batch_id=f"{key}-{n}", rows=piece,
                            snapshot_id=key, last=(n == len(pieces)))
    return out.get("run") or {}
