"""Wave B migrations: masters v2 (items, units of measure, customers, price lists,
calendars, legal entities) and the planning/location columns added to existing core tables.

DDL only: no data is written here (backfills run in the worker, see backend/contract/backfills.py).
Every column is nullable unless a stated meaning says otherwise, and `*_set_by` columns hold the
provenance of the matching value (user | file | sync | supplier_rule | learned | derived | preset | default).
"""
from __future__ import annotations


def _add(table: str, columns: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [
        (f"masters_v2_add_{table}_{name}",
         f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {ddl}")
        for name, ddl in columns
    ]


MIGRATIONS: list[tuple[str, str]] = [
    ("masters_v2_create_items",
     """CREATE TABLE IF NOT EXISTS items (
         tenant_id             TEXT NOT NULL,
         item_code             TEXT NOT NULL,
         item_name             TEXT,
         category              TEXT,
         family                TEXT,
         brand                 TEXT,
         product_type          TEXT,
         stock_uom             TEXT,
         barcode               TEXT,
         case_qty              DOUBLE PRECISION,
         unit_volume_m3        DOUBLE PRECISION,
         unit_weight_kg        DOUBLE PRECISION,
         shelf_life_days       INT,
         standard_cost         DOUBLE PRECISION,
         standard_cost_currency TEXT,
         list_price            DOUBLE PRECISION,
         lifecycle_status      TEXT,
         launch_date           DATE,
         end_date              DATE,
         abc_class_override    TEXT,
         hs_code               TEXT,
         temp_class            TEXT,
         hazmat_class          TEXT,
         sanitary_reg_no       TEXT,
         sanitary_reg_valid_to DATE,
         controlled_class      TEXT,
         substitution_group    TEXT,
         receipt_mrsl_days     INT,
         style_code            TEXT,
         attrs                 JSONB,
         season_code           TEXT,
         mfg_strategy          TEXT,
         returnable            BOOLEAN,
         active                BOOLEAN NOT NULL DEFAULT TRUE,
         attr_sources          JSONB NOT NULL DEFAULT '{}'::jsonb,
         load_id               TEXT,
         created_at            TIMESTAMPTZ DEFAULT NOW(),
         updated_at            TIMESTAMPTZ DEFAULT NOW(),
         PRIMARY KEY (tenant_id, item_code)
     )"""),
    ("masters_v2_create_items_family_idx",
     "CREATE INDEX IF NOT EXISTS items_family_idx ON items (tenant_id, family)"),
    ("masters_v2_create_item_uoms",
     """CREATE TABLE IF NOT EXISTS item_uoms (
         tenant_id      TEXT NOT NULL,
         item_code      TEXT NOT NULL,
         uom            TEXT NOT NULL,
         factor         DOUBLE PRECISION NOT NULL CHECK (factor > 0),  -- stock units in 1 uom (caja = 12); key-required
         kind           TEXT,
         uses           TEXT[],
         is_default     BOOLEAN,
         nominal_weight DOUBLE PRECISION,
         min_weight     DOUBLE PRECISION,
         max_weight     DOUBLE PRECISION,
         gtin           TEXT,
         load_id        TEXT,
         PRIMARY KEY (tenant_id, item_code, uom)
     )"""),
    ("masters_v2_create_customers",
     """CREATE TABLE IF NOT EXISTS customers (
         id             TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id      TEXT NOT NULL,
         customer_code  TEXT NOT NULL,
         customer_name  TEXT,
         name_key       TEXT,
         segment        TEXT,
         priority_tier  SMALLINT CHECK (priority_tier BETWEEN 1 AND 9),  -- same scale as allocation_customer_priorities.tier
         service_level  DOUBLE PRECISION CHECK (service_level > 0 AND service_level < 1),  -- fraction 0-1, like inventory_stock.service_level
         channel        TEXT,
         ship_from_code TEXT,
         tax_id         TEXT,
         credit_limit   DOUBLE PRECISION,
         credit_status  TEXT,
         mrsl_days      INT,
         mrsl_pct       DOUBLE PRECISION,
         price_list     TEXT,
         active         BOOLEAN NOT NULL DEFAULT TRUE,
         load_id        TEXT,
         created_at     TIMESTAMPTZ DEFAULT NOW(),
         updated_at     TIMESTAMPTZ DEFAULT NOW(),
         UNIQUE (tenant_id, customer_code)
     )"""),
    ("masters_v2_create_price_lists",
     """CREATE TABLE IF NOT EXISTS price_lists (
         tenant_id       TEXT NOT NULL,
         price_list_code TEXT NOT NULL,
         item_code       TEXT NOT NULL,
         valid_from      DATE NOT NULL,
         price           DOUBLE PRECISION,
         currency        TEXT,
         valid_to        DATE,
         channel         TEXT,
         load_id         TEXT,
         PRIMARY KEY (tenant_id, price_list_code, item_code, valid_from)
     )"""),
    ("masters_v2_create_location_calendars",
     """CREATE TABLE IF NOT EXISTS location_calendars (
         tenant_id     TEXT NOT NULL,
         calendar_code TEXT NOT NULL,
         day           DATE NOT NULL,
         day_kind      TEXT CHECK (day_kind IN ('working', 'holiday', 'closed', 'half_day')),
         note          TEXT,
         load_id       TEXT,
         PRIMARY KEY (tenant_id, calendar_code, day)
     )"""),
    ("masters_v2_create_legal_entities",
     """CREATE TABLE IF NOT EXISTS legal_entities (
         tenant_id TEXT NOT NULL,
         code      TEXT NOT NULL,
         name      TEXT,
         currency  TEXT,
         tax_id    TEXT,
         load_id   TEXT,
         PRIMARY KEY (tenant_id, code)
     )"""),
]

MIGRATIONS += _add("warehouses", [
    ("code", "TEXT"), ("role", "TEXT"), ("parent_code", "TEXT"), ("calendar_code", "TEXT"),
    ("receives_from_suppliers", "BOOLEAN"), ("open_date", "DATE"), ("close_date", "DATE"),
    ("region", "TEXT"), ("city", "TEXT"), ("active", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ("country", "TEXT"), ("timezone", "TEXT"), ("temp_classes", "TEXT[]"),
    ("capacity_by_class", "JSONB"), ("gln", "TEXT"), ("role_set_by", "TEXT"),
    ("parent_set_by", "TEXT"),
])
MIGRATIONS.append(
    ("masters_v2_warehouses_code_uniq",
     "CREATE UNIQUE INDEX IF NOT EXISTS warehouses_tenant_code_uniq "
     "ON warehouses (tenant_id, code) WHERE code IS NOT NULL"))

# order_weekdays / delivery_weekdays (here and on transfer_lanes) are a SMALLINT 7-bit set:
# bit 0 = Monday ... bit 6 = Sunday (ISO weekday - 1), e.g. Monday+Thursday = 0b0001001 = 9.
# NULL = any day (labelled default).
MIGRATIONS += _add("suppliers", [
    ("code", "TEXT"), ("code_source", "TEXT"), ("currency", "TEXT"), ("country", "TEXT"),
    ("incoterm", "TEXT"), ("order_weekdays", "SMALLINT"),
    ("lead_time_pinned", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("container_types", "TEXT[]"), ("landed_cost_profile_code", "TEXT"),
    ("over_delivery_tolerance_pct", "DOUBLE PRECISION"),
    ("credit_limit", "DOUBLE PRECISION"), ("rtv_allowed", "BOOLEAN"),
    ("rtv_window_days", "INT"), ("rtv_restocking_fee_pct", "DOUBLE PRECISION"),
    ("name_key", "TEXT"),
])
MIGRATIONS.append(
    ("masters_v2_suppliers_code_uniq",
     "CREATE UNIQUE INDEX IF NOT EXISTS suppliers_tenant_code_uniq "
     "ON suppliers (tenant_id, code) WHERE code IS NOT NULL"))

MIGRATIONS += _add("sku_suppliers", [
    ("supplier_item_code", "TEXT"), ("currency", "TEXT"), ("purchase_uom", "TEXT"),
    ("pack_size", "DOUBLE PRECISION"), ("pallet_qty", "DOUBLE PRECISION"),
    ("layer_qty", "DOUBLE PRECISION"), ("lead_time_std_days", "DOUBLE PRECISION"),
    ("share_pct", "DOUBLE PRECISION"), ("priority", "INT"), ("location_code", "TEXT"),
    ("valid_from", "DATE"), ("valid_to", "DATE"), ("unit_cost_set_by", "TEXT"),
    ("pack_size_set_by", "TEXT"), ("moq_set_by", "TEXT"), ("lead_time_set_by", "TEXT"),
])

MIGRATIONS += _add("supplier_price_breaks", [
    ("discount_pct", "DOUBLE PRECISION"), ("deal_valid_from", "DATE"),
    ("deal_valid_to", "DATE"), ("valid_from", "DATE"), ("valid_to", "DATE"),
    ("currency", "TEXT"),
])

MIGRATIONS += _add("inventory_stock", [
    ("supply_type", "TEXT"), ("source_code", "TEXT"), ("planning_status", "TEXT"),
    ("display_min_qty", "DOUBLE PRECISION"), ("max_qty", "DOUBLE PRECISION"),
    ("backroom_max_qty", "DOUBLE PRECISION"), ("review_period_days", "INT"),
    ("safety_stock_qty", "DOUBLE PRECISION"), ("safety_stock_days", "DOUBLE PRECISION"),
    ("inspection_days", "INT"), ("lot_sizing_rule", "TEXT"), ("poq_periods", "INT"),
    ("batch_fixed_qty", "DOUBLE PRECISION"), ("mto", "BOOLEAN"),
    ("stock_known", "BOOLEAN NOT NULL DEFAULT TRUE"), ("stock_unknown_reason", "TEXT"),
    ("quality_hold_qty", "DOUBLE PRECISION"), ("reserved_qty", "DOUBLE PRECISION"),
    ("consigned_in_qty", "DOUBLE PRECISION"), ("owner", "TEXT"), ("buckets_as_of", "DATE"),
    ("supply_type_set_by", "TEXT"), ("planning_status_set_by", "TEXT"),
    ("display_min_qty_set_by", "TEXT"), ("max_qty_set_by", "TEXT"),
    ("review_period_days_set_by", "TEXT"), ("safety_stock_qty_set_by", "TEXT"),
    ("safety_stock_days_set_by", "TEXT"),
])

MIGRATIONS += _add("inventory_po_items", [("line_status", "TEXT")])

MIGRATIONS += _add("transfer_lanes", [
    ("from_type", "TEXT NOT NULL DEFAULT 'location'"),
    ("lead_time_std_days", "DOUBLE PRECISION"), ("order_weekdays", "SMALLINT"),
    ("delivery_weekdays", "SMALLINT"), ("cutoff_time", "TIME"),
    ("capacity_m3", "DOUBLE PRECISION"), ("min_shipment_qty", "DOUBLE PRECISION"),
    ("active", "BOOLEAN NOT NULL DEFAULT TRUE"), ("lead_time_set_by", "TEXT"),
])

STATUS_INPUT_TABLES: tuple[str, ...] = ("items", "item_uoms", "location_calendars", "legal_entities")
