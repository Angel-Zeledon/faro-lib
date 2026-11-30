"""Which optional modules each company switched on."""

MIGRATIONS: list[tuple[str, str]] = [
    # One row per company and module the company has ever switched. No row means
    # off (the default). Switching off keeps the row (enabled = FALSE): who did it
    # and when stays answerable.
    ("create_tenant_modules",
     """CREATE TABLE IF NOT EXISTS tenant_modules (
         tenant_id   TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         module_key  TEXT NOT NULL,
         enabled     BOOLEAN NOT NULL DEFAULT FALSE,
         changed_by  TEXT,
         changed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         PRIMARY KEY (tenant_id, module_key)
     )"""),
]
