"""Schema for sales kept in step with a company's database (see `service.py`).

* `sales_syncs`: one per SQL data source. It owns ONE dataset (`dataset_id`)
  that is loaded in full once and then, every `interval_minutes`, has its last
  `window_days` re-read from the database and swapped in. `latest_date` is the
  newest sale stored, so the next window starts from the data and not from the
  calendar (a sync that was off for a month still closes the gap).
  `date_filter` says where the window is cut: `database` (the column is a real
  date, the query is wrapped with a WHERE), `local` (text dates: everything is
  read and cut here) or `unsupported` (the database refused the wrapped query).

Additive. A company with no sync has an empty table: nothing else reads it.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("create_sales_syncs",
     """CREATE TABLE IF NOT EXISTS sales_syncs (
         id                   TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id            TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         source_id            TEXT NOT NULL,
         dataset_id           TEXT NOT NULL,
         date_column          TEXT NOT NULL,
         interval_minutes     INT NOT NULL DEFAULT 360
                              CHECK (interval_minutes BETWEEN 60 AND 1440),
         window_days          INT NOT NULL DEFAULT 14 CHECK (window_days BETWEEN 1 AND 90),
         reforecast_on_change BOOLEAN NOT NULL DEFAULT TRUE,
         enabled              BOOLEAN NOT NULL DEFAULT TRUE,
         status               TEXT NOT NULL DEFAULT 'ok',
         date_filter          TEXT NOT NULL DEFAULT 'local',
         latest_date          DATE,
         last_run_at          TIMESTAMPTZ,
         last_ok_at           TIMESTAMPTZ,
         last_changed_at      TIMESTAMPTZ,
         last_error_code      TEXT,
         last_error_params    JSONB,
         last_stats           JSONB,
         next_run_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         lease_until          TIMESTAMPTZ,
         created_by           TEXT,
         created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         UNIQUE (tenant_id, source_id)
     )"""),
    ("create_sales_syncs_due_idx",
     "CREATE INDEX IF NOT EXISTS sales_syncs_due_idx ON sales_syncs (next_run_at) WHERE enabled"),
    ("create_sales_syncs_dataset_idx",
     "CREATE INDEX IF NOT EXISTS sales_syncs_dataset_idx ON sales_syncs (tenant_id, dataset_id)"),
]
