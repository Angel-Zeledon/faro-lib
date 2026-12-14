"""Wave B migrations: data contract v2 tables (loads, issues, before-images, recipes)."""
from __future__ import annotations

MIGRATIONS: list[tuple[str, str]] = [
    # One row per ingestion (contract spec 4.1). `status` is the R31 machine kept by
    # backend/contract/loads.py. `lease_*` belong to the worker loop that stages a load.
    ("create_data_loads",
     """CREATE TABLE IF NOT EXISTS data_loads (
         id               TEXT PRIMARY KEY,
         tenant_id        TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         source_id        TEXT NOT NULL,
         entity           TEXT,
         contract_version TEXT NOT NULL DEFAULT '2.0',
         mode             TEXT,
         scope            JSONB,
         recipe_id        TEXT,
         recipe_revision  INT,
         answers          JSONB NOT NULL DEFAULT '{}'::jsonb,
         manifest         JSONB NOT NULL DEFAULT '{}'::jsonb,
         status           TEXT NOT NULL,
         counts           JSONB,
         file_sha256      TEXT,
         file_path        TEXT,
         no_changes_of    TEXT,
         created_by       TEXT,
         created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         applied_at       TIMESTAMPTZ,
         undone_at        TIMESTAMPTZ,
         lease_owner      TEXT,
         lease_until      TIMESTAMPTZ,
         error            TEXT,
         preview          JSONB
     )"""),
    ("add_data_loads_preview",
     "ALTER TABLE data_loads ADD COLUMN IF NOT EXISTS preview JSONB"),
    # Leases handed out since the load last changed status; the worker gives up on a load that was
    # leased three times without getting anywhere (a file that kills its worker).
    ("add_data_loads_attempts",
     "ALTER TABLE data_loads ADD COLUMN IF NOT EXISTS attempts INT"),
    # The worker's lease query: oldest claimable load by status.
    ("create_data_loads_lease_idx",
     "CREATE INDEX IF NOT EXISTS data_loads_lease_idx ON data_loads (status, lease_until, created_at)"),
    ("create_data_loads_source_idx",
     "CREATE INDEX IF NOT EXISTS data_loads_source_idx "
     "ON data_loads (tenant_id, source_id, entity, created_at DESC)"),
    ("create_data_load_issues",
     """CREATE TABLE IF NOT EXISTS data_load_issues (
         id         TEXT PRIMARY KEY,
         load_id    TEXT NOT NULL REFERENCES data_loads(id) ON DELETE CASCADE,
         tenant_id  TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         code       TEXT NOT NULL,
         severity   TEXT NOT NULL,
         params     JSONB NOT NULL DEFAULT '{}'::jsonb,
         column_id  TEXT,
         lines      INT[],
         created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_data_load_issues_idx",
     "CREATE INDEX IF NOT EXISTS data_load_issues_load_idx ON data_load_issues (load_id)"),
    # Before-images: what a row looked like before / after a load changed it.
    ("create_data_load_changes",
     """CREATE TABLE IF NOT EXISTS data_load_changes (
         id         BIGSERIAL PRIMARY KEY,
         load_id    TEXT NOT NULL REFERENCES data_loads(id) ON DELETE CASCADE,
         tenant_id  TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         table_name TEXT NOT NULL,
         row_key    JSONB NOT NULL,
         before     JSONB,
         after      JSONB,
         chunk      INT NOT NULL DEFAULT 0
     )"""),
    ("create_data_load_changes_load_idx",
     "CREATE INDEX IF NOT EXISTS data_load_changes_load_idx ON data_load_changes (load_id, id)"),
    # Undo asks "did a later load touch the same (table, row)?": the key must be indexed whole.
    ("drop_data_load_changes_key_idx", "DROP INDEX IF EXISTS data_load_changes_key_idx"),
    ("create_data_load_changes_rowkey_idx",
     "CREATE INDEX IF NOT EXISTS data_load_changes_rowkey_idx ON data_load_changes (tenant_id, table_name, row_key)"),
    # A recipe is the reusable answer to "how does this source's file map to the entity".
    ("create_load_recipes",
     """CREATE TABLE IF NOT EXISTS load_recipes (
         id               TEXT PRIMARY KEY,
         tenant_id        TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         source_id        TEXT NOT NULL,
         entity           TEXT NOT NULL,
         revision         INT NOT NULL,
         mapping          JSONB NOT NULL DEFAULT '{}'::jsonb,
         transforms       JSONB NOT NULL DEFAULT '{}'::jsonb,
         answers          JSONB NOT NULL DEFAULT '{}'::jsonb,
         filters          JSONB NOT NULL DEFAULT '{}'::jsonb,
         options          JSONB NOT NULL DEFAULT '{}'::jsonb,
         header_signature TEXT,
         created_by       TEXT,
         created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         UNIQUE (tenant_id, source_id, entity, revision)
     )"""),
]

STATUS_INPUT_TABLES: tuple[str, ...] = ()
