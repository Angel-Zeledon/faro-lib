"""Schema for shelf life and lots with expiry dates (see `lot_service.py`).

Additive and optional: NULL `shelf_life_days` and an empty `inventory_lots`
mean "this product does not expire", which is every company's state until
somebody types a number.
"""

MIGRATIONS: list[tuple[str, str]] = [
    # Per product (stock rows, like `case_pack`): days a unit stays sellable
    # after it is received. NULL = no shelf life, nothing is capped.
    ("add_inventory_stock_shelf_life_days",
     "ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS shelf_life_days INTEGER "
     "CHECK (shelf_life_days IS NULL OR shelf_life_days > 0)"),
    # A lot: units of one product (in one warehouse) that share an expiry date.
    # `quantity` is what was put on the shelf; what is still there is derived
    # from the stock row (FEFO), never stored twice. `po_log_id` ties a lot to
    # the reception that created it so undoing the reception removes it.
    ("create_inventory_lots",
     """CREATE TABLE IF NOT EXISTS inventory_lots (
         id          TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id   TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         sku         TEXT NOT NULL,
         warehouse   TEXT NOT NULL DEFAULT 'principal',
         lot_code    TEXT,
         expiry_date DATE NOT NULL,
         quantity    DOUBLE PRECISION NOT NULL CHECK (quantity > 0),
         po_log_id   TEXT,
         source      TEXT NOT NULL DEFAULT 'manual',
         created_by  TEXT,
         created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_inventory_lots_idx",
     "CREATE INDEX IF NOT EXISTS inventory_lots_tenant_sku_idx "
     "ON inventory_lots (tenant_id, sku, expiry_date)"),
    ("create_inventory_lots_po_idx",
     "CREATE INDEX IF NOT EXISTS inventory_lots_po_idx "
     "ON inventory_lots (tenant_id, po_log_id) WHERE po_log_id IS NOT NULL"),
]
