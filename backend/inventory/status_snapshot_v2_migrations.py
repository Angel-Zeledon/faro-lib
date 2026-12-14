"""Wave B migrations: status snapshot v2."""
from __future__ import annotations

MIGRATIONS: list[tuple[str, str]] = [
    # The planning-clock day a snapshot was computed under (NULL = the real clock). A frozen
    # run (a test, a golden capture) only accepts a snapshot with the same `as_of`, a live
    # run only accepts NULL, so a frozen result is never served as live (nor the reverse),
    # even on the same calendar day. A date marker, not data: nullable on purpose.
    ("add_snapshot_meta_as_of",
     "ALTER TABLE inventory_status_snapshot_meta ADD COLUMN IF NOT EXISTS as_of DATE"),
]

STATUS_INPUT_TABLES: tuple[str, ...] = ()
