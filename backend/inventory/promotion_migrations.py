"""Schema for planned promotions (see `inventory/promotion_service.py`).

A promotion is a company's plan ("20% off these SKUs from the 5th to the 12th"),
not a calendar fact, so it is not an `inventory_events` row: it names who it
applies to, carries the uplift StockAI learned for each of them at save time
(`uplift_snapshot`) and, once its dates have passed, the measured outcome
(`outcome`) that is compared against what was planned.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("create_promotions",
     """CREATE TABLE IF NOT EXISTS promotions (
         id               TEXT PRIMARY KEY,
         tenant_id        TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         name             TEXT NOT NULL,
         start_date       DATE NOT NULL,
         end_date         DATE NOT NULL,
         mechanic         TEXT NOT NULL
                          CHECK (mechanic IN ('discount_pct', 'price', 'two_for_one', 'display')),
         discount_pct     DOUBLE PRECISION,
         promo_price      DOUBLE PRECISION,
         scope_type       TEXT NOT NULL CHECK (scope_type IN ('sku', 'category')),
         scope_values     JSONB NOT NULL,
         warehouse        TEXT,
         typed_multiplier DOUBLE PRECISION NOT NULL DEFAULT 1.0,
         note             TEXT,
         active           BOOLEAN NOT NULL DEFAULT TRUE,
         uplift_snapshot  JSONB,
         outcome          JSONB,
         evaluated_at     TIMESTAMPTZ,
         created_by       TEXT,
         created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         CHECK (end_date >= start_date)
     )"""),
    ("create_promotions_tenant_idx",
     "CREATE INDEX IF NOT EXISTS promotions_tenant_idx ON promotions (tenant_id, start_date)"),
]
