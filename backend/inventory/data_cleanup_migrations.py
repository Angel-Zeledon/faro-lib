"""Schema for backend/inventory/bulk_clear.py: one row per bulk clear, with
what it removed, so it can be undone."""

MIGRATIONS = [
    ("create_data_cleanups",
     """CREATE TABLE IF NOT EXISTS data_cleanups (
         id           TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id    TEXT NOT NULL,
         kind         TEXT NOT NULL CHECK (kind IN ('inventory', 'suppliers')),
         row_count    INT  NOT NULL,
         payload      JSONB NOT NULL,
         created_by   TEXT,
         created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         restored_at  TIMESTAMPTZ,
         restored_by  TEXT,
         restored_count INT,
         skipped_count  INT
     )"""),
    ("create_data_cleanups_idx",
     "CREATE INDEX IF NOT EXISTS data_cleanups_tenant_idx ON data_cleanups (tenant_id, created_at DESC)"),
]

