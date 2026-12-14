"""Wave B migrations: status snapshot v2."""
from __future__ import annotations

MIGRATIONS: list[tuple[str, str]] = [
    # The planning-clock day a snapshot was computed under (NULL = the real clock). A frozen
    # run (a test, a golden capture) only accepts a snapshot with the same `as_of`, a live
    # run only accepts NULL, so a frozen result is never served as live (nor the reverse),
    # even on the same calendar day. A date marker, not data: nullable on purpose.
    ("add_snapshot_meta_as_of",
     # Catalog-checked, not `ADD COLUMN IF NOT EXISTS`: that still takes ACCESS EXCLUSIVE on
     # every boot (see add_users_has_password in db/migrations.py).
     """DO $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'public' AND table_name = 'inventory_status_snapshot_meta'
               AND column_name = 'as_of'
          ) THEN
            ALTER TABLE inventory_status_snapshot_meta ADD COLUMN as_of DATE;
          END IF;
        END $$"""),
]

STATUS_INPUT_TABLES: tuple[str, ...] = ()
