"""Schema for online-store connections (see `service.py`).

`commerce_connections`: one per store. It owns ONE sales dataset (`sales_dataset_id`,
created at the first sync) kept in step the way `sales_sync` does it, and, when the
company asks for stock, one push profile of the inventory sync (`stock_profile_id`).
`credentials_enc` is a Fernet-encrypted JSON blob and is never returned by the API.

Additive. A company with no connection has an empty table: nothing else reads it.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("create_commerce_connections",
     """CREATE TABLE IF NOT EXISTS commerce_connections (
         id                   TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id            TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         vendor               TEXT NOT NULL CHECK (vendor IN ('shopify','mercadolibre','tiendanube')),
         name                 TEXT NOT NULL,
         shop_ref             TEXT,
         credentials_enc      TEXT,
         status               TEXT NOT NULL DEFAULT 'untested',
         enabled              BOOLEAN NOT NULL DEFAULT FALSE,
         sync_stock           BOOLEAN NOT NULL DEFAULT FALSE,
         sales_dataset_id     TEXT,
         stock_profile_id     TEXT,
         interval_minutes     INT NOT NULL DEFAULT 360
                              CHECK (interval_minutes BETWEEN 60 AND 1440),
         window_days          INT NOT NULL DEFAULT 14 CHECK (window_days BETWEEN 1 AND 90),
         history_days         INT NOT NULL DEFAULT 365 CHECK (history_days BETWEEN 7 AND 1095),
         reforecast_on_change BOOLEAN NOT NULL DEFAULT TRUE,
         latest_date          DATE,
         tested_at            TIMESTAMPTZ,
         last_test            JSONB,
         last_run_at          TIMESTAMPTZ,
         last_ok_at           TIMESTAMPTZ,
         last_changed_at      TIMESTAMPTZ,
         last_error_code      TEXT,
         last_error_params    JSONB,
         last_stats           JSONB,
         stock_state          TEXT,
         stock_stats          JSONB,
         next_run_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         lease_until          TIMESTAMPTZ,
         oauth_state_hash     TEXT,
         oauth_started_at     TIMESTAMPTZ,
         oauth_country        TEXT,
         oauth_binding_hash   TEXT,
         created_by           TEXT,
         created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_commerce_connections_tenant_idx",
     "CREATE INDEX IF NOT EXISTS commerce_connections_tenant_idx ON commerce_connections (tenant_id)"),
    ("create_commerce_connections_shop_idx",
     """CREATE UNIQUE INDEX IF NOT EXISTS commerce_connections_shop_idx
        ON commerce_connections (tenant_id, vendor, shop_ref) WHERE shop_ref IS NOT NULL"""),
    ("create_commerce_connections_due_idx",
     "CREATE INDEX IF NOT EXISTS commerce_connections_due_idx ON commerce_connections (next_run_at) WHERE enabled"),
    ("create_commerce_connections_oauth_idx",
     """CREATE INDEX IF NOT EXISTS commerce_connections_oauth_idx
        ON commerce_connections (oauth_state_hash) WHERE oauth_state_hash IS NOT NULL"""),
]
