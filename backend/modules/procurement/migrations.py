"""Tables of the procurement module. Everything is prefixed `procurement_`."""

MIGRATIONS: list[tuple[str, str]] = [
    # A supplier quotation a person confirmed (after reviewing what was read from
    # the file). `currency` NULL = the company's own currency. The file itself is
    # not kept: its name is, and the lines are what a person approved.
    ("create_procurement_quotes",
     """CREATE TABLE IF NOT EXISTS procurement_quotes (
         id              TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id       TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         supplier_name   TEXT NOT NULL,
         quote_ref       TEXT,
         currency        TEXT,
         source_filename TEXT,
         source_kind     TEXT NOT NULL DEFAULT 'manual',
         valid_until     DATE,
         shipment_cost   NUMERIC(20, 4),
         notes           TEXT,
         created_by      TEXT,
         created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_procurement_quotes_idx",
     "CREATE INDEX IF NOT EXISTS procurement_quotes_tenant_idx ON procurement_quotes (tenant_id, created_at DESC)"),
    # One screen "confirm" = one token: a repeated save (double click, retry after
    # a timeout) answers with the quote it already made instead of a second one.
    ("add_procurement_quotes_client_token",
     "ALTER TABLE procurement_quotes ADD COLUMN IF NOT EXISTS client_token TEXT"),
    ("create_procurement_quotes_token_uq",
     "CREATE UNIQUE INDEX IF NOT EXISTS procurement_quotes_token_uq "
     "ON procurement_quotes (tenant_id, client_token) WHERE client_token IS NOT NULL"),
    ("create_procurement_quote_lines",
     """CREATE TABLE IF NOT EXISTS procurement_quote_lines (
         id               TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id        TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         quote_id         TEXT NOT NULL REFERENCES procurement_quotes(id) ON DELETE CASCADE,
         line_no          INT NOT NULL,
         code             TEXT,
         description      TEXT,
         sku              TEXT,
         match_method     TEXT NOT NULL DEFAULT 'none',
         match_confidence NUMERIC(5, 3) NOT NULL DEFAULT 0,
         quantity         NUMERIC(20, 4),
         unit_price       NUMERIC(20, 6) NOT NULL,
         delivery_days    INT,
         moq              NUMERIC(20, 4),
         valid_until      DATE
     )"""),
    ("create_procurement_quote_lines_idx",
     "CREATE INDEX IF NOT EXISTS procurement_quote_lines_idx ON procurement_quote_lines (tenant_id, quote_id)"),
    ("create_procurement_quote_lines_sku_idx",
     "CREATE INDEX IF NOT EXISTS procurement_quote_lines_sku_idx ON procurement_quote_lines (tenant_id, sku)"),
]
