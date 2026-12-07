"""Schema for accounting-system connections (see `service.py`).

`accounting_connections`: one per company file (a QuickBooks realm, a Xero
organisation). It owns, once stock has been applied, ONE push profile of the
inventory sync (`stock_profile_id`). `credentials_enc` is a Fernet-encrypted JSON
blob and is never returned by the API. `company_choices` holds, between the Xero
callback and the person's pick, the organisations one authorisation reached.

Additive. A company with no connection has an empty table: nothing else reads it.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("create_accounting_connections",
     """CREATE TABLE IF NOT EXISTS accounting_connections (
         id                   TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id            TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         vendor               TEXT NOT NULL CHECK (vendor IN ('quickbooks','xero')),
         name                 TEXT NOT NULL,
         company_ref          TEXT,
         company_name         TEXT,
         company_choices      JSONB,
         credentials_enc      TEXT,
         status               TEXT NOT NULL DEFAULT 'untested',
         enabled              BOOLEAN NOT NULL DEFAULT FALSE,
         interval_minutes     INT NOT NULL DEFAULT 360
                              CHECK (interval_minutes BETWEEN 60 AND 1440),
         stock_profile_id     TEXT,
         tested_at            TIMESTAMPTZ,
         last_test            JSONB,
         previewed_at         TIMESTAMPTZ,
         last_run_at          TIMESTAMPTZ,
         last_ok_at           TIMESTAMPTZ,
         last_error_code      TEXT,
         last_error_params    JSONB,
         last_stats           JSONB,
         next_run_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         lease_until          TIMESTAMPTZ,
         oauth_state_hash     TEXT,
         oauth_binding_hash   TEXT,
         oauth_started_at     TIMESTAMPTZ,
         created_by           TEXT,
         created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_accounting_connections_tenant_idx",
     "CREATE INDEX IF NOT EXISTS accounting_connections_tenant_idx ON accounting_connections (tenant_id)"),
    ("create_accounting_connections_company_idx",
     """CREATE UNIQUE INDEX IF NOT EXISTS accounting_connections_company_idx
        ON accounting_connections (tenant_id, vendor, company_ref) WHERE company_ref IS NOT NULL"""),
    ("create_accounting_connections_due_idx",
     "CREATE INDEX IF NOT EXISTS accounting_connections_due_idx ON accounting_connections (next_run_at) WHERE enabled"),
    ("create_accounting_connections_oauth_idx",
     """CREATE INDEX IF NOT EXISTS accounting_connections_oauth_idx
        ON accounting_connections (oauth_state_hash) WHERE oauth_state_hash IS NOT NULL"""),
]
