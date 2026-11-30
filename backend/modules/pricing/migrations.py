"""Tables of the optional pricing module. All prefixed `pricing_`; none touches
a core table."""

MIGRATIONS: list[tuple[str, str]] = [
    # One row per company: the guard-rails every recommendation respects and the
    # one option that lets an approval reach the stock row's sale price.
    ("pricing_create_settings",
     """CREATE TABLE IF NOT EXISTS pricing_settings (
         tenant_id            TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
         min_margin_pct       DOUBLE PRECISION NOT NULL DEFAULT 10,
         max_step_pct         DOUBLE PRECISION NOT NULL DEFAULT 10,
         target_coverage_days DOUBLE PRECISION NOT NULL DEFAULT 90,
         competitor_band_pct  DOUBLE PRECISION,
         write_sale_price     BOOLEAN NOT NULL DEFAULT FALSE,
         updated_by           TEXT,
         updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),

    # The prices the company recorded in this module (and the ones its approved
    # recommendations became). Append-only: a price is never edited.
    ("pricing_create_price_log",
     """CREATE TABLE IF NOT EXISTS pricing_price_log (
         id                TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id         TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         sku               TEXT NOT NULL,
         price             DOUBLE PRECISION NOT NULL CHECK (price > 0),
         previous_price    DOUBLE PRECISION,
         effective_date    DATE NOT NULL,
         source            TEXT NOT NULL,
         recommendation_id TEXT,
         note              TEXT,
         created_by        TEXT NOT NULL,
         created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("pricing_create_price_log_idx",
     "CREATE INDEX IF NOT EXISTS pricing_price_log_sku_idx "
     "ON pricing_price_log (tenant_id, sku, effective_date DESC)"),

    # Competitor prices the company typed or imported. Never scraped.
    ("pricing_create_competitor_prices",
     """CREATE TABLE IF NOT EXISTS pricing_competitor_prices (
         id          TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id   TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         sku         TEXT NOT NULL,
         competitor  TEXT NOT NULL,
         price       DOUBLE PRECISION NOT NULL CHECK (price > 0),
         observed_on DATE NOT NULL,
         url         TEXT,
         source      TEXT NOT NULL DEFAULT 'manual',
         created_by  TEXT NOT NULL,
         created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("pricing_create_competitor_prices_idx",
     "CREATE INDEX IF NOT EXISTS pricing_competitor_prices_sku_idx "
     "ON pricing_competitor_prices (tenant_id, sku, competitor, observed_on DESC)"),

    # The last elasticity analysis: one row per SKU (its full result) and one
    # header row saying which session/dataset it was computed from and when.
    ("pricing_create_analysis",
     """CREATE TABLE IF NOT EXISTS pricing_analysis (
         tenant_id    TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
         session_id   TEXT,
         dataset_id   TEXT,
         status       TEXT NOT NULL,
         meta         JSONB NOT NULL DEFAULT '{}'::jsonb,
         computed_by  TEXT,
         computed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("pricing_create_elasticity",
     """CREATE TABLE IF NOT EXISTS pricing_elasticity (
         tenant_id    TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         sku          TEXT NOT NULL,
         result       JSONB NOT NULL,
         computed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         PRIMARY KEY (tenant_id, sku)
     )"""),

    # Suggestions a person approves or dismisses. The numbers are the ones the
    # person saw (payload), so approval is of THAT suggestion.
    ("pricing_create_recommendations",
     """CREATE TABLE IF NOT EXISTS pricing_recommendations (
         id                TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id         TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         sku               TEXT NOT NULL,
         session_id        TEXT,
         status            TEXT NOT NULL DEFAULT 'proposed',
         action            TEXT NOT NULL,
         current_price     DOUBLE PRECISION NOT NULL,
         recommended_price DOUBLE PRECISION NOT NULL,
         payload           JSONB NOT NULL,
         created_by        TEXT,
         created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         decided_by        TEXT,
         decided_at        TIMESTAMPTZ,
         sale_price_written BOOLEAN NOT NULL DEFAULT FALSE
     )"""),
    ("pricing_create_recommendations_idx",
     "CREATE INDEX IF NOT EXISTS pricing_recommendations_idx "
     "ON pricing_recommendations (tenant_id, status, created_at DESC)"),
]
