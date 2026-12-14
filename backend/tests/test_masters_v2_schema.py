"""Masters v2 schema (Wave B task 11): every table/column exists, nullable and provenance-ready."""
import pytest

from backend.db.connection import query, query_one


@pytest.fixture(scope="module", autouse=True)
def _schema():
    from backend.db import migrations
    migrations.run_all()


def _cols(table: str) -> dict[str, dict]:
    rows = query(
        "SELECT column_name, is_nullable, data_type, column_default FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = %s", (table,))
    return {r["column_name"]: r for r in rows}


NEW_TABLE_COLUMNS = {
    "items": "item_name category family brand product_type stock_uom barcode case_qty unit_volume_m3 "
             "unit_weight_kg shelf_life_days standard_cost standard_cost_currency list_price lifecycle_status "
             "launch_date end_date abc_class_override hs_code temp_class hazmat_class sanitary_reg_no "
             "sanitary_reg_valid_to controlled_class substitution_group receipt_mrsl_days style_code attrs "
             "season_code mfg_strategy returnable active attr_sources load_id created_at updated_at",
    "item_uoms": "factor kind uses is_default nominal_weight min_weight max_weight gtin load_id",
    "customers": "customer_name name_key segment priority_tier service_level channel ship_from_code tax_id "
                 "credit_limit credit_status mrsl_days mrsl_pct price_list active load_id created_at updated_at",
    "price_lists": "price currency valid_to channel load_id",
    "location_calendars": "day_kind note load_id",
    "legal_entities": "name currency tax_id load_id",
}

ADDED_COLUMNS = {
    "warehouses": "code role parent_code calendar_code receives_from_suppliers open_date close_date region city "
                  "active country timezone temp_classes capacity_by_class gln role_set_by parent_set_by",
    "suppliers": "code code_source currency country incoterm order_weekdays lead_time_pinned container_types "
                 "landed_cost_profile_code over_delivery_tolerance_pct credit_limit rtv_allowed rtv_window_days "
                 "rtv_restocking_fee_pct name_key",
    "sku_suppliers": "supplier_item_code currency purchase_uom pack_size pallet_qty layer_qty lead_time_std_days "
                     "share_pct priority location_code valid_from valid_to unit_cost_set_by pack_size_set_by "
                     "moq_set_by lead_time_set_by",
    "supplier_price_breaks": "discount_pct deal_valid_from deal_valid_to valid_from valid_to currency",
    "inventory_stock": "supply_type source_code planning_status display_min_qty max_qty backroom_max_qty "
                       "review_period_days safety_stock_qty safety_stock_days inspection_days lot_sizing_rule "
                       "poq_periods batch_fixed_qty mto stock_known stock_unknown_reason quality_hold_qty "
                       "reserved_qty consigned_in_qty owner buckets_as_of supply_type_set_by "
                       "planning_status_set_by display_min_qty_set_by max_qty_set_by review_period_days_set_by "
                       "safety_stock_qty_set_by safety_stock_days_set_by",
    "inventory_po_items": "line_status",
    "transfer_lanes": "from_type lead_time_std_days order_weekdays delivery_weekdays cutoff_time capacity_m3 "
                      "min_shipment_qty active lead_time_set_by",
}

# Columns with a stated meaning that carry a NOT NULL DEFAULT; everything else new is nullable.
NOT_NULL = {
    ("items", "active"), ("items", "attr_sources"), ("customers", "active"), ("item_uoms", "factor"), ("warehouses", "active"),
    ("suppliers", "lead_time_pinned"), ("inventory_stock", "stock_known"),
    ("transfer_lanes", "from_type"), ("transfer_lanes", "active"),
}


def test_new_tables_and_columns_exist():
    for table, names in NEW_TABLE_COLUMNS.items():
        cols = _cols(table)
        for name in names.split():
            assert name in cols, f"{table}.{name} missing"
            expect = "NO" if (table, name) in NOT_NULL else "YES"
            assert cols[name]["is_nullable"] == expect, f"{table}.{name}"
    for table, names in ADDED_COLUMNS.items():
        cols = _cols(table)
        for name in names.split():
            assert name in cols, f"{table}.{name} missing"
            expect = "NO" if (table, name) in NOT_NULL else "YES"
            assert cols[name]["is_nullable"] == expect, f"{table}.{name}"
    assert _cols("items")["attrs"]["data_type"] == "jsonb"
    assert _cols("item_uoms")["uses"]["data_type"] == "ARRAY"
    assert _cols("warehouses")["temp_classes"]["data_type"] == "ARRAY"
    assert _cols("suppliers")["order_weekdays"]["data_type"] == "smallint"
    assert _cols("transfer_lanes")["cutoff_time"]["data_type"] == "time without time zone"


def test_primary_keys_and_unique_indexes():
    def pk(table):
        return [r["attname"] for r in query(
            "SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid "
            "AND a.attnum = ANY(i.indkey) WHERE i.indrelid = %s::regclass AND i.indisprimary "
            "ORDER BY array_position(i.indkey, a.attnum)", (table,))]
    assert pk("items") == ["tenant_id", "item_code"]
    assert pk("item_uoms") == ["tenant_id", "item_code", "uom"]
    assert pk("price_lists") == ["tenant_id", "price_list_code", "item_code", "valid_from"]
    assert pk("location_calendars") == ["tenant_id", "calendar_code", "day"]
    assert pk("legal_entities") == ["tenant_id", "code"]
    assert pk("customers") == ["id"]
    for table in ("warehouses", "suppliers"):
        idx = query_one(
            "SELECT indexdef FROM pg_indexes WHERE tablename = %s AND indexdef ILIKE %s",
            (table, "%(tenant_id, code)%WHERE%"))
        assert idx and "UNIQUE" in idx["indexdef"]


def test_run_all_idempotent():
    from backend.db import migrations
    migrations.run_all()
    migrations.run_all()
    assert "item_code" in _cols("items")


def test_status_input_tables_registered():
    from backend.db.migrations import STATUS_INPUT_TABLES
    from backend.inventory.masters_v2_migrations import STATUS_INPUT_TABLES as MINE
    assert MINE == ("items", "item_uoms", "location_calendars", "legal_entities")
    assert set(MINE) <= set(STATUS_INPUT_TABLES)


NEW_STOCK = ("supply_type", "planning_status", "display_min_qty", "max_qty", "safety_stock_qty",
             "quality_hold_qty", "reserved_qty", "owner", "supply_type_set_by", "mto")


def test_existing_writers_still_work(test_tenant):
    from backend.inventory import service, supplier_service, warehouse_service
    tid = test_tenant["id"]
    wh = warehouse_service.create_warehouse(tid, "Norte")
    row = query_one("SELECT * FROM warehouses WHERE tenant_id = %s AND name = 'Norte'", (tid,))
    assert row["code"] is None and row["role"] is None and row["active"] is True
    assert wh["name"] == "Norte"

    sup = supplier_service.create_supplier(tid, {"name": "Acme", "lead_time_days": 10})
    srow = query_one("SELECT * FROM suppliers WHERE id = %s", (sup["id"],))
    assert srow["code"] is None and srow["code_source"] is None and srow["currency"] is None
    assert srow["lead_time_pinned"] is False

    supplier_service.upsert_sku_supplier(tid, "SKU-1", sup["id"], {"unit_cost": 5.0, "moq": 10})
    ss = query_one("SELECT * FROM sku_suppliers WHERE tenant_id = %s AND sku = 'SKU-1'", (tid,))
    assert ss["unit_cost"] == 5.0
    for col in ("supplier_item_code", "pack_size", "share_pct", "valid_from", "unit_cost_set_by"):
        assert ss[col] is None

    service.upsert_stock(tid, "SKU-1", {"current_stock": 3, "min_stock": 1})
    st = query_one("SELECT * FROM inventory_stock WHERE tenant_id = %s AND sku = 'SKU-1'", (tid,))
    assert st["stock_known"] is True
    for col in NEW_STOCK:
        assert st[col] is None


def test_new_table_checks_and_types():
    assert _cols("customers")["priority_tier"]["data_type"] == "smallint"
    assert _cols("inventory_po_items")["line_status"]["data_type"] == "text"
    assert _cols("customers")["active"]["column_default"].lower() == "true"
    import psycopg2
    from backend.db.connection import execute
    for sql in (
        "INSERT INTO customers (tenant_id, customer_code, priority_tier) VALUES ('t', 'c', 10)",
        "INSERT INTO customers (tenant_id, customer_code, service_level) VALUES ('t', 'c', 95)",
        "INSERT INTO item_uoms (tenant_id, item_code, uom, factor) VALUES ('t', 'i', 'caja', 0)",
        "INSERT INTO location_calendars (tenant_id, calendar_code, day, day_kind) VALUES ('t', 'c', '2026-01-01', 'bogus')",
    ):
        with pytest.raises(psycopg2.errors.CheckViolation):
            execute(sql)


def test_transfer_lane_defaults():
    cols = _cols("transfer_lanes")
    assert "location" in cols["from_type"]["column_default"]
    assert cols["active"]["column_default"].lower() == "true"


def test_status_input_tables_have_bump_triggers():
    for table in ("items", "item_uoms", "location_calendars", "legal_entities"):
        for op in ("insert", "update", "delete"):
            row = query_one("SELECT 1 AS x FROM pg_trigger WHERE tgname = %s", (f"status_bump_{table}_{op}",))
            assert row, f"missing bump trigger {table} {op}"
