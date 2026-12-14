"""The v2 entity registry and header/alias resolution (data contract v2, sections 1 and 3)."""
import pytest

from forecasting_core.contract.aliases import (
    detect_entity, normalise_header, resolve_enum, resolve_headers, v1_alias_table,
)
from forecasting_core.contract.entities import (
    COLUMN_TYPES, ENTITIES, LOAD_MODES, ColumnSpec, EntitySpec, all_entities, get_entity, level_for,
)
from forecasting_core.contract.entities_modules import MODULE_ENTITY_SPECS


def _spec(*columns: ColumnSpec) -> EntitySpec:
    return EntitySpec(id="t", number=99, es="t", key=(columns[0].id,), mode="master_upsert", columns=columns)


def _col(id, es, aliases=(), levels="KKK"):
    return ColumnSpec(id=id, es=es, type="text", levels=dict(zip("DRM", levels)), aliases=tuple(aliases))


# ---------------------------------------------------------------- registry shape

def test_core_and_module_entity_counts():
    assert len(ENTITIES) == 21
    assert len(MODULE_ENTITY_SPECS) == 12
    assert {e.number for e in ENTITIES.values()} == set(range(1, 18)) | {20, 21, 24, 33}
    assert {e.number for e in MODULE_ENTITY_SPECS.values()} == {18, 19, 22, 23, 25, 26, 27, 28, 29, 30, 31, 32}
    assert not set(ENTITIES) & set(MODULE_ENTITY_SPECS)
    assert len(all_entities()) == 33


def test_core_entities_have_no_module_and_module_entities_name_theirs():
    assert all(e.modules == () for e in ENTITIES.values())
    assert all(e.modules for e in MODULE_ENTITY_SPECS.values())
    owners = {e.number: set(e.modules) for e in MODULE_ENTITY_SPECS.values()}
    assert owners[18] == owners[19] == owners[26] == owners[27] == owners[31] == {"plant"}
    assert owners[22] == {"retail"}
    assert owners[23] == owners[25] == owners[28] == owners[30] == owners[32] == {"distributor"}
    assert owners[29] == {"retail", "distributor"}


def test_every_entity_key_column_is_K_for_all_profiles():
    for entity in all_entities().values():
        assert entity.key, entity.id
        for key in entity.key + entity.parent_key:
            levels = entity.column(key).levels
            assert levels == {"D": "K", "R": "K", "M": "K"}, (entity.id, key, levels)


def test_get_entity_finds_core_and_module_and_rejects_unknown():
    assert get_entity("items").number == 1
    assert get_entity("routings").modules == ("plant",)
    with pytest.raises(KeyError):
        get_entity("nope")


def test_registry_is_internally_consistent():
    for entity in all_entities().values():
        assert entity.mode in LOAD_MODES
        ids = [c.id for c in entity.columns]
        assert len(ids) == len(set(ids)), entity.id
        names = [c.es for c in entity.columns]
        assert len(names) == len(set(names)), entity.id
        for col in entity.columns:
            assert col.type in COLUMN_TYPES, (entity.id, col.id)
            assert set(col.levels) == {"D", "R", "M"}
            assert (col.type in ("enum", "enum_set")) == bool(col.enum), (entity.id, col.id)
            assert set(col.enum_aliases.values()) <= set(col.enum), (entity.id, col.id)
            if col.minimum is not None and col.maximum is not None:
                assert col.minimum <= col.maximum
        if entity.mode == "set_replace":
            assert entity.parent_key, entity.id
            assert set(entity.parent_key) <= set(entity.key) | {c.id for c in entity.columns}


def test_no_alias_is_claimed_twice_or_shadows_another_columns_exact_name():
    for entity in all_entities().values():
        owner: dict[str, str] = {}
        exact = {}
        for col in entity.columns:
            exact[normalise_header(col.id)] = col.id
            exact[normalise_header(col.es)] = col.id
        for col in entity.columns:
            for alias in col.aliases:
                n = normalise_header(alias)
                assert owner.setdefault(n, col.id) == col.id, (entity.id, alias, owner[n], col.id)
                assert exact.get(n, col.id) == col.id, (entity.id, alias, "shadows", exact[n])


def test_enum_spellings_resolve_to_ids():
    product_type = get_entity("items").column("product_type")
    assert resolve_enum(product_type, "Producto Terminado") == "finished_good"
    assert resolve_enum(product_type, "MATERIA PRIMA") == "raw_material"
    assert resolve_enum(product_type, "raw_material") == "raw_material"
    assert resolve_enum(product_type, "zapato") is None
    assert resolve_enum(get_entity("sales").column("document_type"), "nota de crédito") == "credit_note"
    assert resolve_enum(get_entity("locations").column("role"), "Centro de distribución") == "cedis"


# ---------------------------------------------------------------- levels

def test_level_for_combined_profiles():
    assert level_for("locations", "role", ["distribute"]) == "r"
    assert level_for("locations", "role", ["distribute", "retail"]) == "R"
    assert level_for("locations", "role", []) == "R"
    assert level_for("items", "item_code", ["retail"]) == "K"
    assert level_for("items", "product_type", ["manufacture"]) == "R"
    assert level_for("items", "product_type", ["distribute"]) == "o"
    assert level_for("items", "hs_code", ["retail"]) == "-"
    assert level_for("items", "hs_code", ["retail", "distribute"]) == "o"
    assert level_for("locations", "role", ["D", "R"]) == "R"
    with pytest.raises(ValueError):
        level_for("items", "item_code", ["bakery"])
    with pytest.raises(KeyError):
        level_for("items", "no_such_column", ["retail"])


# ---------------------------------------------------------------- 8.2 additions

PROFILES_8_2 = {
    "items": "temp_class hazmat_class sanitary_reg_no sanitary_reg_valid_to controlled_class substitution_group "
             "receipt_mrsl_days style_code attr_size attr_colour season_code mfg_strategy returnable",
    "item_uoms": "kind nominal_weight min_weight max_weight",
    "locations": "temp_classes capacity_by_class gln",
    "suppliers": "credit_limit rtv_allowed rtv_window_days rtv_restocking_fee_pct container_types",
    "item_suppliers": "priority share_pct",
    "price_breaks": "discount_pct deal_valid_from deal_valid_to",
    "item_location_policy": "backroom_max_qty inspection_days lot_sizing_rule poq_periods batch_fixed_qty mto",
    "customers": "credit_limit credit_status mrsl_days mrsl_pct price_list",
    "sales": "return_reason resaleable lot_code serial order_type",
    "inventory": "lot_status owner potency_pct weight",
    "receptions": "weight",
    "bom": "line_type output_share potency_adjusted attr_size",
    "supersessions": "type",
}


@pytest.mark.parametrize("entity_id", sorted(PROFILES_8_2))
def test_profiles_spec_additions_are_columns(entity_id):
    have = {c.id for c in get_entity(entity_id).columns}
    assert set(PROFILES_8_2[entity_id].split()) <= have


def test_profiles_spec_enum_values():
    assert get_entity("locations").column("role").enum[-3:] == ("customer_site", "subcontractor", "in_transit")
    assert get_entity("supersessions").column("type").enum == ("replace", "interchange")
    assert get_entity("inventory").column("lot_status").enum == ("released", "quarantine", "blocked", "recalled")
    assert get_entity("inventory").column("owner").enum == ("own", "consigned_in", "consigned_out", "customer")
    assert get_entity("item_uoms").column("kind").enum == ("inner", "case", "layer", "pallet", "catch")
    assert get_entity("items").column("mfg_strategy").enum == ("mts", "mto", "ato")


def test_split_pct_is_the_contracts_share_pct():
    cols = {c.id for c in get_entity("item_suppliers").columns}
    assert "share_pct" in cols and "split_pct" not in cols
    assert resolve_headers(["split_pct"], get_entity("item_suppliers")).mapping == {0: "share_pct"}


def test_contract_value_ranges():
    assert get_entity("items").column("shelf_life_days").minimum == 1
    assert get_entity("items").column("shelf_life_days").maximum == 3650
    assert get_entity("suppliers").column("lead_time_days").maximum == 365
    assert get_entity("suppliers").column("review_period_days").maximum == 90
    sl = get_entity("item_location_policy").column("service_level")
    assert (sl.minimum, sl.maximum) == (50, 99.9)


# ---------------------------------------------------------------- detection

def _es(entity_id):
    return [c.es for c in get_entity(entity_id).columns]


def test_detect_entity_on_spec_samples():
    items = "codigo_producto,nombre_producto,categoria,tipo_producto,unidad_inventario,codigo_barras," \
            "unidades_por_caja,vida_util_dias,costo_estandar,precio_venta,estado".split(",")
    assert detect_entity(items) == ("items", 1.0)
    sales = "fecha,codigo_producto,codigo_ubicacion,codigo_cliente,cantidad,unidad,tipo_flujo,tipo_documento," \
            "documento,linea,venta_neta".split(",")
    assert detect_entity(sales) == ("sales", 1.0)
    suppliers = "codigo_proveedor,nombre_proveedor,email,moneda,dias_entrega,variabilidad_entrega_dias," \
                "dias_pedido,pedido_minimo_monto,tiempo_contractual".split(",")
    assert detect_entity(suppliers) == ("suppliers", 1.0)
    item_suppliers = "codigo_producto,codigo_proveedor,principal,costo_compra,moneda,unidad_compra," \
                     "multiplo_compra,pedido_minimo,dias_entrega".split(",")
    assert detect_entity(item_suppliers) == ("item_suppliers", 1.0)
    inventory = "fecha_corte,codigo_producto,codigo_ubicacion,existencia,lote,vencimiento".split(",")
    assert detect_entity(inventory) == ("inventory", 1.0)
    orders = "tipo_orden,orden,linea,codigo_proveedor,codigo_producto,codigo_ubicacion,fecha_orden," \
             "fecha_llegada_esperada,cantidad_pedida,cantidad_recibida,costo_compra,moneda".split(",")
    assert detect_entity(orders) == ("supply_orders", 1.0)
    bom = "codigo_producto_padre,codigo_componente,cantidad_por,por_cada,unidad,merma".split(",")
    assert detect_entity(bom) == ("bom", 1.0)


def test_detect_entity_accepts_english_ids_and_reports_partial_share():
    assert detect_entity(["item_code", "item_name", "category"]) == ("items", 1.0)
    entity, share = detect_entity(["codigo_producto", "nombre_producto", "categoria", "columna_rara"])
    assert entity == "items" and share == 0.75
    assert detect_entity(["foo", "bar"]) == (None, 0.0)
    assert detect_entity([]) == (None, 0.0)


def test_detect_entity_ignores_helper_columns():
    assert detect_entity(["codigo_producto", "nombre_producto", "_nota_interna"]) == ("items", 1.0)


def test_every_entity_template_header_detects_itself():
    for entity in all_entities().values():
        detected, share = detect_entity(_es(entity.id))
        assert share == 1.0, entity.id
        # shared header sets (for example E08 is a subset of nothing) must still pick the entity itself
        assert detected == entity.id, (entity.id, detected)
        assert detect_entity([c.id for c in entity.columns])[1] == 1.0


# ---------------------------------------------------------------- resolution

def test_exact_id_and_es_resolve_before_aliases():
    entity = get_entity("items")
    res = resolve_headers(["Codigo_Producto", "item_name", "CATEGORÍA"], entity)
    assert res.mapping == {0: "item_code", 1: "item_name", 2: "category"}
    assert res.ignored == [] and res.issues == []


def test_aliases_are_accent_and_case_blind_and_follow_registry_order():
    entity = get_entity("items")
    # "codigo" is an item_code alias, "producto" an item_name alias (a LatAm ERP export's meaning)
    res = resolve_headers(["Código", "Producto", "Costo Unitario ($)"], entity)
    assert res.mapping == {0: "item_code", 1: "item_name", 2: "standard_cost"}


def test_first_alias_in_order_wins_the_column():
    entity = get_entity("sales")
    # both are item_code aliases; "sku" comes before "producto" in the alias list
    res = resolve_headers(["producto", "sku"], entity)
    assert res.mapping[1] == "item_code"
    assert 0 not in res.mapping and res.ignored == ["producto"]


def test_alias_hitting_two_columns_asks():
    entity = _spec(_col("a", "col_a", ["importe"]), _col("b", "col_b", ["importe", "total"]))
    # once col_a is claimed by its exact header, "importe" is no longer contested
    res = resolve_headers(["col_a", "Importe", "total"], entity)
    assert res.mapping == {0: "a", 1: "b"} and res.ignored == ["total"]
    assert not [i for i in res.issues if i.code == "contract.column.mapped_twice"]

    res = resolve_headers(["Importe"], entity)
    assert res.mapping == {}
    [ask] = res.issues
    assert ask.code == "contract.column.mapped_twice" and ask.severity == "ask"
    assert ask.params == {"header": "Importe", "columns": ["a", "b"]}
    assert res.ignored == []  # a question, not an ignored column


def test_underscore_helper_columns_ignored():
    entity = get_entity("items")
    res = resolve_headers(["codigo_producto", "_comentario", "_fila_original", "  _x "], entity)
    assert res.mapping == {0: "item_code"}
    assert res.ignored == [] and res.issues == []


def test_unmapped_header_is_ignored_with_an_info_issue():
    res = resolve_headers(["codigo_producto", "Color favorito"], get_entity("items"))
    assert res.mapping == {0: "item_code"}
    assert res.ignored == ["Color favorito"]
    [issue] = res.issues
    assert (issue.code, issue.severity, issue.params) == ("contract.column.ignored", "info",
                                                         {"column": "Color favorito"})


def test_missing_required_lists_columns_that_are_key_for_every_profile():
    res = resolve_headers(["nombre_producto"], get_entity("items"))
    assert res.missing_required == ["item_code"]
    res = resolve_headers(["fecha", "codigo_producto"], get_entity("sales"))
    assert res.missing_required == ["quantity"]
    res = resolve_headers(["codigo_producto", "nombre_producto"], get_entity("items"))
    assert res.missing_required == []


def test_a_repeated_header_maps_once():
    res = resolve_headers(["codigo_producto", "codigo_producto"], get_entity("items"))
    assert res.mapping == {0: "item_code"}
    assert res.ignored == ["codigo_producto"]


# ---------------------------------------------------------------- v1 table derivation

def test_v1_alias_table_keeps_listed_order_then_adds_contract_names():
    table = dict(v1_alias_table("suppliers", {"name": "supplier_name", "lead_time_std": "lead_time_std_days"}))
    assert table["name"][:3] == ("name", "supplier", "supplier name")
    assert "supplier name" in table["name"] and "nombre proveedor" in table["name"]
    assert table["lead_time_std"][-2:] == ("lead time std days", "variabilidad entrega dias")
    assert len(set(table["name"])) == len(table["name"])
    assert list(dict(v1_alias_table("suppliers", {"name": "supplier_name", "email": "email"}))) == ["name", "email"]


# ---------------------------------------------------------------- fix round 1

def test_supplier_container_types_is_the_list_column_the_db_has():
    cols = {c.id: c for c in get_entity("suppliers").columns}
    assert "container_type" not in cols
    assert cols["container_types"].type == "list"
    from forecasting_core.contract.formats import parse_list
    assert parse_list("20; 40HC") == ["20", "40HC"]
    assert parse_list("truck") == ["truck"]
    assert parse_list("40, 40,20|truck") == ["40", "20", "truck"]
    assert parse_list(None) == [] and parse_list("  ") == []
    assert resolve_headers(["Tipo contenedor"], get_entity("suppliers")).mapping == {0: "container_types"}


def test_lot_sizing_rule_values():
    col = get_entity("item_location_policy").column("lot_sizing_rule")
    assert col.enum == ("lot_for_lot", "fixed_batch", "poq")
    assert resolve_enum(col, "lote fijo") == "fixed_batch"
    assert get_entity("item_location_policy").column("safety_stock_days").type == "number"


def test_percent_columns_stored_as_fractions_declare_the_conversion():
    for entity_id in ("item_location_policy", "customers"):
        assert get_entity(entity_id).column("service_level").storage_scale == 0.01
    # every other pct column is stored as shown
    for entity in all_entities().values():
        for col in entity.columns:
            if col.id != "service_level":
                assert col.storage_scale is None, (entity.id, col.id)


def test_strictly_positive_columns_have_an_exclusive_minimum():
    factor = get_entity("item_uoms").column("factor")
    assert (factor.minimum, factor.min_exclusive) == (0, True)
    assert get_entity("items").column("case_qty").min_exclusive
    assert not get_entity("items").column("standard_cost").min_exclusive


def test_price_list_validity_start_is_part_of_the_key():
    e = get_entity("price_lists")
    assert e.key == ("price_list_code", "item_code", "valid_from")
    assert e.column("valid_from").levels == {"D": "K", "R": "K", "M": "K"}
