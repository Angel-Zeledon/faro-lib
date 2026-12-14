"""Entity specs owned by optional modules (`plant`, `retail`, `distributor`), per ruling R14.

They are data only: no table, applier or route exists for them in Wave B. Each module's
`ModuleManifest.contract_entities` names the ids it owns, and its tables ship with the module
(Wave D). Core never imports a module; the specs live here so the registry, templates and
header detection can describe them without a module being enabled.
"""
from __future__ import annotations

from forecasting_core.contract.entities import EntitySpec, _c, _entity

_E18 = _entity("resources", 18, "recursos_produccion", ("resource_code",), "master_upsert", (
    _c("resource_code", "codigo_recurso", "code", "KKK", aliases=("resource", "recurso", "linea produccion")),
    _c("resource_name", "nombre_recurso", "text", "--r"),
    _c("location_code", "codigo_ubicacion", "code", "--K", aliases=("planta", "plant")),
    _c("capacity_hours_week", "horas_semana", "number", "--K", feeds=("CAP",), minimum=0),
    _c("efficiency_pct", "eficiencia", "pct", "--o", feeds=("CAP",), minimum=0, maximum=100, default="default"),
    _c("calendar_code", "calendario", "code", "--o"),
    _c("active", "activo", "bool", "--r"),
), modules=("plant",))

_E19 = _entity("routings", 19, "rutas_produccion", ("item_code", "location_code", "resource_code"),
               "set_replace", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=("sku", "codigo")),
    _c("location_code", "codigo_ubicacion", "code", "KKK"),
    _c("resource_code", "codigo_recurso", "code", "KKK"),
    _c("sequence", "secuencia", "int", "--o", minimum=1),
    # exactly one of hours_per_unit / units_per_hour (checked by the applier)
    _c("hours_per_unit", "horas_por_unidad", "number", "--R", feeds=("CAP",), minimum=0),
    _c("units_per_hour", "unidades_por_hora", "number", "--R", feeds=("CAP",), minimum=0),
    _c("setup_hours", "horas_alistamiento", "number", "--o", feeds=("CAP",), minimum=0, default="default"),
    _c("batch_min_qty", "lote_minimo", "qty", "--r", feeds=("QTY",), minimum=0),
    _c("batch_multiple_qty", "multiplo_lote", "qty", "--r", feeds=("QTY",), minimum=0),
    _c("production_lead_time_days", "dias_produccion", "int", "--R", feeds=("ROP",), minimum=0,
       default="default"),
    _c("is_primary", "principal", "bool", "--o"),
), modules=("plant",), parent_key=("item_code", "location_code"))

_E22 = _entity("store_assortment", 22, "surtido_tiendas", ("item_code", "location_code"), "set_replace", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=("sku", "codigo")),
    _c("location_code", "codigo_ubicacion", "code", "KKK", aliases=("tienda", "store")),
    _c("ranged", "surtido", "bool", "-K-", feeds=("DRP",)),
    _c("valid_from", "vigente_desde", "date", "-o-"),
    _c("valid_to", "vigente_hasta", "date", "-o-"),
    _c("facings", "frentes", "int", "-o-", minimum=0),
    _c("planogram_code", "codigo_planograma", "code", "-o-"),
    # routed to E08 display_min_qty / max_qty by the core loader
    _c("presentation_min_qty", "minimo_exhibicion", "qty", "-r-", feeds=("ROP",), minimum=0),
    _c("shelf_capacity_qty", "capacidad_estante", "qty", "-r-", feeds=("QTY",), minimum=0),
), modules=("retail",), parent_key=("location_code",))

_E23 = _entity("landed_cost_profiles", 23, "costos_importacion", ("profile_code",), "master_upsert", (
    _c("profile_code", "codigo_perfil", "code", "KKK", aliases=("profile", "perfil")),
    _c("hs_code", "partida_arancelaria", "code", "o-o"),
    _c("freight_mode", "modo_flete", "enum", "r-r", enum=("pct", "per_m3", "per_kg", "per_container"),
       enum_aliases={"porcentaje": "pct", "por m3": "per_m3", "por kg": "per_kg", "por contenedor": "per_container"}),
    _c("freight_value", "valor_flete", "number", "r-r", minimum=0),
    _c("insurance_pct", "seguro_pct", "pct", "o-o", minimum=0, maximum=100),
    _c("duty_pct", "arancel", "pct", "r-r", minimum=0, maximum=100),
    _c("broker_fixed", "agente_aduanas", "money", "o-o", minimum=0),
    _c("other_pct", "otros_pct", "pct", "o-o", minimum=0, maximum=100),
    _c("fx_source", "fuente_tc", "enum", "o-o", enum=("manual", "daily_rate"),
       enum_aliases={"tasa diaria": "daily_rate"}),
    _c("valid_from", "vigente_desde", "date", "o-o"),
), modules=("distributor",))

# --- profiles spec 8.2 new entities (shapes follow the spec's column lists) ---

_E25 = _entity("customer_items", 25, "productos_clientes", ("customer_code", "item_code"), "master_upsert", (
    _c("customer_code", "codigo_cliente", "code", "KKK"),
    _c("item_code", "codigo_producto", "code", "KKK"),
    _c("customer_item_code", "codigo_en_cliente", "code", "rrr"),
    _c("exclusive", "exclusivo", "bool", "ooo"),
    _c("valid_from", "vigente_desde", "date", "ooo"),
    _c("valid_to", "vigente_hasta", "date", "ooo"),
), modules=("distributor",))

_E26 = _entity("production_reports", 26, "reportes_produccion", ("order_ref", "report_date"), "document_upsert", (
    _c("order_ref", "orden", "code", "KKK"),
    _c("report_date", "fecha_reporte", "date", "KKK"),
    _c("item_code", "codigo_producto", "code", "--K"),
    _c("good_qty", "cantidad_buena", "qty", "--K", minimum=0),
    _c("scrap_qty", "cantidad_desperdicio", "qty", "--r", minimum=0),
    _c("consumed_item_code", "codigo_componente", "code", "--o"),
    _c("consumed_qty", "cantidad_consumida", "qty", "--o", minimum=0),
), modules=("plant",))

_E27 = _entity("families", 27, "familias", ("family_code",), "master_upsert", (
    _c("family_code", "codigo_familia", "code", "KKK"),
    _c("cycle_days", "dias_ciclo", "int", "--r", minimum=1),
    _c("min_run_qty", "corrida_minima", "qty", "--r", minimum=0),
    _c("sequence_rank", "orden_secuencia", "int", "--o"),
    _c("changeover_hours", "horas_cambio", "number", "--o", minimum=0),
), modules=("plant",))

_E28 = _entity("shipment_milestones", 28, "hitos_embarque", ("shipment_ref", "milestone"), "document_upsert", (
    _c("shipment_ref", "embarque", "code", "KKK"),
    _c("milestone", "hito", "enum", "KKK",
       enum=("production_done", "etd", "eta_port", "customs", "eta_warehouse"),
       enum_aliases={"produccion terminada": "production_done", "salida": "etd", "llegada puerto": "eta_port",
                     "aduana": "customs", "llegada bodega": "eta_warehouse"}),
    _c("planned_date", "fecha_planificada", "date", "o-r"),
    _c("actual_date", "fecha_real", "date", "o-o"),
), modules=("distributor",))

_E29 = _entity("otb_plan", 29, "plan_otb", ("category", "month"), "window_replace", (
    _c("category", "categoria", "text", "KKK"),
    _c("month", "mes", "date", "KKK"),
    _c("planned_sales", "ventas_planificadas", "money", "orr", minimum=0),
    _c("planned_end_stock", "inventario_final_planificado", "money", "orr", minimum=0),
    _c("planned_markdown", "rebaja_planificada", "money", "oro", minimum=0),
), modules=("retail", "distributor"))

_E30 = _entity("seasons", 30, "temporadas", ("season_code", "region"), "master_upsert", (
    _c("season_code", "codigo_temporada", "code", "KKK"),
    _c("region", "region", "text", "KKK"),
    _c("start_date", "fecha_inicio", "date", "rrr"),
    _c("peak_date", "fecha_pico", "date", "ooo"),
    _c("end_date", "fecha_fin", "date", "rrr"),
), modules=("distributor",))

_E31 = _entity("customer_forecasts", 31, "pronosticos_clientes", ("customer_code", "item_code", "period_start"),
               "set_replace", (
    _c("customer_code", "codigo_cliente", "code", "KKK"),
    _c("item_code", "codigo_producto", "code", "KKK"),
    _c("period_start", "inicio_periodo", "date", "KKK"),
    _c("qty", "cantidad", "qty", "KKK", minimum=0),
    _c("version", "version", "code", "--r", default="default"),
), modules=("plant",), parent_key=("customer_code",))

_E32 = _entity("customer_consumption", 32, "consumo_clientes", ("customer_site_code", "item_code", "date"),
               "window_replace", (
    _c("customer_site_code", "codigo_sitio_cliente", "code", "KKK"),
    _c("item_code", "codigo_producto", "code", "KKK"),
    _c("date", "fecha", "date", "KKK"),
    _c("qty", "cantidad", "qty", "KKK", minimum=0),
), modules=("distributor",))

MODULE_ENTITY_SPECS: dict[str, EntitySpec] = {e.id: e for e in (
    _E18, _E19, _E22, _E23, _E25, _E26, _E27, _E28, _E29, _E30, _E31, _E32,
)}
