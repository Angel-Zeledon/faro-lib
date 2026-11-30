"""Tables of the optional `quality` module. Everything is prefixed `quality_`."""

MIGRATIONS: list[tuple[str, str]] = [
    # One imported table of production runs. `mapping` is what the person
    # confirmed in the wizard (which column is the timestamp, the lot, ...).
    ("create_quality_datasets",
     """CREATE TABLE IF NOT EXISTS quality_datasets (
         id               TEXT PRIMARY KEY,
         tenant_id        TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         name             TEXT NOT NULL,
         source_kind      TEXT NOT NULL,
         source_ref       TEXT,
         mapping          JSONB NOT NULL DEFAULT '{}'::jsonb,
         parameters       JSONB NOT NULL DEFAULT '[]'::jsonb,
         run_count        INT NOT NULL DEFAULT 0,
         rejected         JSONB NOT NULL DEFAULT '{}'::jsonb,
         target_scrap_pct FLOAT,
         baseline_runs    INT,
         last_alerted_ts  TIMESTAMPTZ,
         created_by       TEXT,
         created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_quality_datasets_idx",
     "CREATE INDEX IF NOT EXISTS quality_datasets_tenant_idx ON quality_datasets (tenant_id, created_at DESC)"),
    ("create_quality_runs",
     """CREATE TABLE IF NOT EXISTS quality_runs (
         id          BIGSERIAL PRIMARY KEY,
         tenant_id   TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         dataset_id  TEXT NOT NULL REFERENCES quality_datasets(id) ON DELETE CASCADE,
         run_ts      TIMESTAMPTZ NOT NULL,
         line        TEXT,
         sku         TEXT,
         lot         TEXT,
         qty_in      FLOAT,
         qty_scrap   FLOAT,
         scrap_pct   FLOAT NOT NULL,
         params      JSONB NOT NULL DEFAULT '{}'::jsonb
     )"""),
    ("create_quality_runs_idx",
     "CREATE INDEX IF NOT EXISTS quality_runs_dataset_idx ON quality_runs (dataset_id, run_ts)"),
    # The latest analysis of a dataset (one row; a new analysis replaces it).
    ("create_quality_analyses",
     """CREATE TABLE IF NOT EXISTS quality_analyses (
         dataset_id    TEXT PRIMARY KEY REFERENCES quality_datasets(id) ON DELETE CASCADE,
         tenant_id     TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         status        TEXT NOT NULL,
         refusal_code  TEXT,
         refusal_params JSONB,
         result        JSONB,
         narrative     TEXT,
         narrative_source TEXT,
         analyzed_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
]
