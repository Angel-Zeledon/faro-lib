"""The data-contract v2 entity registry (contract spec section 3 and profiles spec 8.2).

Every entity is data: its columns with a stable English id, one canonical Spanish header (`es`),
fuzzy aliases, a requirement level per business profile, the calculations it feeds, the enum
values with their Spanish spellings, and the bounds the validator enforces. Pure: no I/O, no DB.

Conventions
- Levels per profile D (distribute), R (retail), M (manufacture), written "DRM" in `_c`:
  K key (a row without it is rejected) · R required for the numbers · r recommended ·
  o optional · - not applicable. A column's level for several declared profiles is the
  strongest one (`level_for`).
- `aliases` are written unaccented and lowercase, but matching is accent-, case- and
  punctuation-blind (`aliases.normalise_header`). `id` and `es` are exact matches and need not be
  repeated as aliases. Every alias of today's v1 tables (stock_import, bulk_import, the
  profiler's canonical hints) is kept; the v1 tables of the stock and supplier/PO importers are
  derived from these lists (`aliases.v1_alias_table`).
- `minimum` / `maximum` are in the column's display unit; for `pct` columns that is percentage
  points (service level 50-99.9), never fractions.
- `default_source` names the provenance of the substitute used when the column is absent
  (`default`, `derived`, `preset`, `rule`, `learned`); None means there is no substitute.
- `key` lists the columns that are K for every profile and identify the row; further identity
  columns (grain, line refs, validity) are optional columns documented in the spec.
- `min_exclusive` and `storage_scale` are metadata only: this module has no validator. The appliers
  (Tasks 13/14) enforce the exclusive bound and convert shown values to stored ones.
- Module entities (plant, retail, distributor) live in `entities_modules.py`.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping, Optional, Sequence

PROFILES = ("distribute", "retail", "manufacture")
_PROFILE_LEVEL_KEY = {"distribute": "D", "retail": "R", "manufacture": "M"}
LEVEL_ORDER = ("K", "R", "r", "o", "-")  # strongest first

COLUMN_TYPES = frozenset({
    "code", "text", "int", "number", "qty", "money", "pct", "bool", "date", "time",
    "weekdays", "enum", "enum_set", "currency", "country", "list", "json",
})
LOAD_MODES = frozenset({"master_upsert", "snapshot_replace", "window_replace", "document_upsert", "set_replace"})

_EMPTY: Mapping[str, str] = MappingProxyType({})


@dataclass(frozen=True)
class ColumnSpec:
    id: str
    es: str
    type: str
    levels: dict[str, str]
    aliases: tuple[str, ...] = ()
    feeds: tuple[str, ...] = ()
    enum: tuple[str, ...] = ()
    enum_aliases: Mapping[str, str] = _EMPTY
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    default_source: Optional[str] = None
    # the bound `minimum` is exclusive ("> 0" rather than ">= 0")
    min_exclusive: bool = False
    # stored value = displayed value x storage_scale (a pct shown as 95 and stored as 0.95 has 0.01)
    storage_scale: Optional[float] = None


@dataclass(frozen=True)
class EntitySpec:
    id: str
    number: int
    es: str
    key: tuple[str, ...]
    mode: str
    columns: tuple[ColumnSpec, ...]
    modules: tuple[str, ...] = ()
    parent_key: tuple[str, ...] = ()

    def column(self, column_id: str) -> ColumnSpec:
        for c in self.columns:
            if c.id == column_id:
                return c
        raise KeyError(f"{self.id} has no column {column_id!r}")


def _levels(text: str) -> dict[str, str]:
    if len(text) != 3 or any(ch not in "KRro-" for ch in text):
        raise ValueError(f"bad levels {text!r}")
    return {"D": text[0], "R": text[1], "M": text[2]}


def _c(id: str, es: str, type: str, levels: str, *, aliases: Sequence[str] = (), feeds: Sequence[str] = (),
       enum: Sequence[str] = (), enum_aliases: Optional[Mapping[str, str]] = None,
       minimum: Optional[float] = None, maximum: Optional[float] = None,
       default: Optional[str] = None, min_exclusive: bool = False,
       storage_scale: Optional[float] = None) -> ColumnSpec:
    return ColumnSpec(
        id=id, es=es, type=type, levels=_levels(levels), aliases=tuple(aliases), feeds=tuple(feeds),
        enum=tuple(enum), enum_aliases=MappingProxyType(dict(enum_aliases or {})),
        minimum=minimum, maximum=maximum, default_source=default, min_exclusive=min_exclusive,
        storage_scale=storage_scale,
    )


def _entity(id: str, number: int, es: str, key: Sequence[str], mode: str, columns: Sequence[ColumnSpec], *,
            modules: Sequence[str] = (), parent_key: Sequence[str] = ()) -> EntitySpec:
    if mode not in LOAD_MODES:
        raise ValueError(f"{id}: unknown load mode {mode!r}")
    ids = [c.id for c in columns]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{id}: duplicate column ids")
    for k in (*key, *parent_key):
        if k not in ids:
            raise ValueError(f"{id}: key column {k!r} is not a column")
    return EntitySpec(id=id, number=number, es=es, key=tuple(key), mode=mode, columns=tuple(columns),
                      modules=tuple(modules), parent_key=tuple(parent_key))


# --------------------------------------------------------------------------- v1 alias lists
# Copied verbatim (order included) from backend/utils/stock_import._ALIASES, backend/inventory/
# bulk_import._SUPPLIER_ALIASES/_PO_ALIASES and the profiler's _CANONICAL_ALIASES, so that every
# v1 header keeps resolving to the same field. Order inside a list matters: the first alias that
# finds a header wins the column.

_SKU = ("sku", "codigo", "codigo producto", "codigo articulo", "codigo item", "cod", "cod producto", "clave",
        "clave producto", "referencia", "ref", "item", "id producto", "id", "part number", "no parte",
        "articulo", "code", "product code", "item code")
_BARCODE = ("barcode", "codigo de barras", "codigo barras", "barras", "ean", "ean13", "upc")
_DISPLAY_NAME = ("display name", "nombre", "nombre producto", "descripcion", "descripcion producto", "detalle",
                 "producto", "product", "name", "description", "articulo descripcion")
_CURRENT_STOCK = ("current stock", "existencia", "existencias", "stock", "stock actual", "inventario",
                  "inventario actual", "cantidad", "cantidad actual", "saldo", "disponible", "on hand",
                  "qty on hand", "quantity", "unidades", "exist")
_MIN_STOCK = ("min stock", "stock minimo", "minimo", "existencia minima", "cantidad minima", "min",
              "minimum stock")
_LEAD_TIME = ("lead time days", "lead time", "leadtime", "dias entrega", "dias de entrega", "tiempo entrega",
              "tiempo de entrega", "plazo", "plazo entrega", "dias reposicion")
_UNIT_COST = ("unit cost", "costo", "costo unitario", "costo unit", "ultimo costo", "costo promedio",
              "precio compra", "precio de compra", "precio costo", "cost", "purchase price")
_SALE_PRICE = ("sale price", "precio", "precio venta", "precio de venta", "precio publico", "pvp", "price",
               "selling price")
_MOQ = ("moq", "pedido minimo", "compra minima", "cantidad minima compra", "lote minimo",
        "minimum order quantity")
_CASE_PACK = ("case pack", "units per case", "pack size", "unidades por caja", "unidades por empaque",
              "unidades por bulto", "caja master", "caja maestra", "empaque master", "multiplo",
              "multiplo de compra", "unidades por fardo", "inner pack")
_SHELF_LIFE = ("shelf life days", "shelf life", "shelf-life", "vida util", "vida util dias", "dias de vida util",
               "dias vida util", "vida de anaquel", "dias de caducidad", "caducidad dias", "dias vencimiento",
               "dias de vencimiento")
_UNIT_VOLUME = ("unit volume m3", "volume m3", "volumen m3", "volumen unitario m3", "volumen unitario")
_UNIT_WEIGHT = ("unit weight kg", "weight kg", "peso kg", "peso unitario kg", "peso unitario")
_SUPPLIER = ("supplier", "proveedor", "suplidor", "distribuidor", "vendor", "fabricante", "nombre proveedor")
_CATEGORY = ("category", "categoria", "rubro", "linea", "departamento", "grupo")
_BRAND = ("brand", "marca")
_UOM = ("unit of measure", "unidad", "unidad de medida", "um", "uom", "presentacion", "medida", "empaque")
_WAREHOUSE = ("warehouse", "bodega", "almacen", "deposito", "sucursal", "tienda", "ubicacion", "local", "centro",
              "sede", "punto de venta", "pdv")

_S_NAME = ("name", "supplier", "supplier name", "vendor", "nombre", "proveedor", "nombre proveedor",
           "nombre del proveedor", "razon social", "empresa", "suplidor")
_S_EMAIL = ("email", "e mail", "mail", "correo", "correo electronico", "email address")
_S_WHATSAPP = ("whatsapp", "whats app", "wa", "numero whatsapp", "whatsapp number")
_S_PHONE = ("phone", "telephone", "tel", "telefono", "celular", "movil", "contacto telefono")
_S_LEAD = ("lead time days", "lead time", "leadtime", "dias entrega", "dias de entrega", "tiempo entrega",
           "tiempo de entrega", "plazo entrega")
_S_LEAD_STD = ("lead time std", "lead time variability", "desviacion entrega", "variabilidad entrega",
               "variacion entrega")
_S_REVIEW = ("review period days", "review period", "periodo revision", "cadencia pedido", "dias entre pedidos",
             "frecuencia pedido")
_S_PAY_DAYS = ("payment terms days", "credit days", "dias credito", "dias de credito", "credito dias",
               "plazo pago dias")
_S_PAY_TERMS = ("payment terms", "terms", "condiciones pago", "condiciones de pago", "terminos pago",
                "forma de pago", "plazo pago", "credito")
_NOTES = ("notes", "notas", "observaciones", "comentarios", "nota")
_S_MIN_VALUE = ("min order value", "minimum order value", "pedido minimo monto", "monto minimo",
                "compra minima monto", "valor minimo pedido")
_S_MIN_UNITS = ("min order units", "minimum order units", "pedido minimo unidades", "unidades minimas",
                "compra minima unidades")
_S_CAP_M3 = ("shipment capacity m3", "container m3", "capacidad m3", "capacidad contenedor m3",
             "capacidad camion m3", "volumen contenedor")
_S_CAP_KG = ("shipment capacity kg", "container kg", "capacidad kg", "capacidad contenedor kg",
             "capacidad camion kg", "peso maximo envio")
_S_SHIP_COST = ("shipment cost", "freight cost", "costo flete", "flete", "costo envio", "costo contenedor",
                "costo camion")

_P_ORDER_REF = ("order ref", "order reference", "order", "order number", "order no", "po", "po number", "po ref",
                "orden", "numero orden", "no orden", "orden de compra", "oc", "numero oc", "referencia orden",
                "pedido", "numero pedido")
_P_SUPPLIER = ("supplier", "supplier name", "vendor", "proveedor", "nombre proveedor", "suplidor", "razon social")
_P_SKU = ("sku", "product code", "item code", "code", "codigo", "codigo producto", "codigo articulo", "cod",
          "clave", "referencia", "ref", "item", "articulo", "part number", "producto", "product", "descripcion",
          "description", "nombre")
_P_QTY = ("qty", "quantity", "order qty", "units", "cantidad", "cantidad pedida", "cantidad ordenada",
          "unidades", "cant")
_P_UNIT_COST = ("unit cost", "cost", "unit price", "price", "costo", "costo unitario", "precio", "precio compra",
                "precio unitario", "precio de compra")
_P_WAREHOUSE = ("warehouse", "destination", "destination warehouse", "bodega", "almacen", "deposito", "sucursal",
                "destino", "bodega destino")

# profiler _CANONICAL_ALIASES (underscores read as spaces)
_H_SKU = ("sku", "producto", "product", "articulo", "item", "codigo", "code", "referencia", "ref", "id")
_H_DATE = ("fecha", "date", "dt", "timestamp", "periodo", "mes", "semana")
_H_DEMAND = ("demanda", "demand", "ventas", "sales", "cantidad", "qty", "units", "unidades", "pedidos")
# "canal" is the contract's `channel` header, so the profiler's store alias "canal" is deliberately absent here.
_H_STORE = ("tienda", "store", "sucursal", "punto venta", "pdv", "local", "negocio")
_H_REGION = ("region", "zona", "area", "territory")
_H_INVENTORY = ("inventario", "inventory", "stock", "existencias", "disponible", "on hand")
_H_PRICE = ("precio", "price", "precio venta", "pvp", "selling price")
_H_COST = ("costo", "cost", "precio costo", "cog", "unit cost")
_H_REGULAR = ("precio regular", "regular price", "precio base", "precio lista", "list price")
_H_PROMO_PRICE = ("precio promo", "promo price", "precio promocional", "promotional price")
_H_PROMO = ("promocion", "promo", "oferta", "promotion", "is promo", "en promo")
_H_PROMO_TYPE = ("tipo promo", "promo type", "tipo oferta", "tipo promocion", "promotion type")
_H_DISCOUNT = ("descuento", "discount", "pct descuento", "descuento pct", "disc pct")


# --------------------------------------------------------------------------- core entities

_E01 = _entity("items", 1, "productos", ("item_code",), "master_upsert", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU, feeds=("ALL",)),
    _c("item_name", "nombre_producto", "text", "RRR", aliases=_DISPLAY_NAME, default="derived"),
    _c("category", "categoria", "text", "rrr", aliases=_CATEGORY, feeds=("KPI",), default="default"),
    _c("family", "familia", "text", "oor"),
    _c("brand", "marca", "text", "oro", aliases=_BRAND, feeds=("KPI",)),
    _c("product_type", "tipo_producto", "enum", "ooR", feeds=("MRP", "SIG"),
       enum=("finished_good", "raw_material", "component", "packaging", "kit"),
       enum_aliases={"producto terminado": "finished_good", "terminado": "finished_good",
                     "mercaderia": "finished_good", "reventa": "finished_good",
                     "mercaderia reventa": "finished_good", "materia prima": "raw_material",
                     "insumo": "raw_material", "componente": "component", "empaque": "packaging",
                     "envase": "packaging", "kit": "kit", "combo": "kit"},
       default="derived"),
    _c("stock_uom", "unidad_inventario", "code", "RRR", aliases=_UOM, default="default"),
    _c("barcode", "codigo_barras", "code", "oro", aliases=_BARCODE),
    _c("case_qty", "unidades_por_caja", "number", "rro", aliases=_CASE_PACK, feeds=("QTY",), minimum=0, min_exclusive=True,
       default="default"),
    _c("unit_volume_m3", "volumen_m3", "number", "ooo", aliases=_UNIT_VOLUME, minimum=0, min_exclusive=True),
    _c("unit_weight_kg", "peso_kg", "number", "ooo", aliases=_UNIT_WEIGHT, minimum=0, min_exclusive=True),
    _c("shelf_life_days", "vida_util_dias", "int", "rrr", aliases=_SHELF_LIFE, feeds=("POS", "QTY"),
       minimum=1, maximum=3650, default="default"),
    _c("standard_cost", "costo_estandar", "money", "rrR", aliases=_UNIT_COST, feeds=("VAL",), minimum=0,
       default="derived"),
    _c("list_price", "precio_venta", "money", "oro", aliases=_SALE_PRICE, feeds=("KPI",), minimum=0,
       default="derived"),
    _c("lifecycle_status", "estado", "enum", "rrr", feeds=("SIG", "FC"),
       enum=("active", "new", "phase_out", "discontinued"),
       enum_aliases={"activo": "active", "nuevo": "new", "en retiro": "phase_out", "descontinuando": "phase_out",
                     "descontinuado": "discontinued", "discontinuado": "discontinued", "inactivo": "discontinued"},
       default="default"),
    _c("launch_date", "fecha_lanzamiento", "date", "oro", feeds=("FC",), default="derived"),
    _c("abc_class", "clase_abc", "enum", "ooo", enum=("A", "B", "C"), default="learned"),
    _c("hs_code", "partida_arancelaria", "code", "o--"),
    # profiles spec 8.2
    _c("temp_class", "clase_temperatura", "text", "ooo"),
    _c("hazmat_class", "clase_peligrosidad", "text", "ooo"),
    _c("sanitary_reg_no", "registro_sanitario", "code", "ooo"),
    _c("sanitary_reg_valid_to", "vencimiento_registro", "date", "ooo"),
    _c("controlled_class", "clase_controlada", "text", "ooo"),
    _c("substitution_group", "grupo_sustitucion", "code", "ooo"),
    _c("receipt_mrsl_days", "vida_minima_recepcion_dias", "int", "ooo", minimum=0),
    _c("style_code", "codigo_estilo", "code", "oro"),
    _c("attr_size", "talla", "text", "oro"),
    _c("attr_colour", "color", "text", "oro"),
    _c("season_code", "codigo_temporada", "code", "ooo"),
    _c("mfg_strategy", "estrategia_fabricacion", "enum", "ooo", enum=("mts", "mto", "ato"),
       enum_aliases={"contra stock": "mts", "bajo pedido": "mto", "ensamble bajo pedido": "ato"}),
    _c("returnable", "retornable", "bool", "oro"),
))

_E02 = _entity("item_uoms", 2, "unidades", ("item_code", "uom"), "master_upsert", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("uom", "unidad", "code", "KKK", aliases=("unit of measure", "unidad de medida", "um", "presentacion", "medida")),
    _c("factor", "factor_a_unidad_inventario", "number", "KKK", aliases=("conversion", "equivalencia"),
       feeds=("ALL",), minimum=0, min_exclusive=True),
    _c("use", "uso", "enum_set", "rrr", enum=("purchase", "sales", "transfer", "production"),
       enum_aliases={"compra": "purchase", "compras": "purchase", "venta": "sales", "ventas": "sales",
                     "traslado": "transfer", "produccion": "production"}, default="default"),
    _c("is_default", "predeterminada", "bool", "ooo"),
    # profiles spec 8.2
    _c("kind", "tipo_unidad", "enum", "ooo", enum=("inner", "case", "layer", "pallet", "catch"),
       enum_aliases={"interno": "inner", "caja": "case", "cama": "layer", "capa": "layer", "tarima": "pallet",
                     "paleta": "pallet", "peso variable": "catch"}),
    _c("nominal_weight", "peso_nominal", "number", "ooo", minimum=0),
    _c("min_weight", "peso_minimo", "number", "ooo", minimum=0),
    _c("max_weight", "peso_maximo", "number", "ooo", minimum=0),
))

_LOCATION_ROLES = ("cedis", "warehouse", "store", "plant", "customer_site", "subcontractor", "in_transit")
_E03 = _entity("locations", 3, "ubicaciones", ("location_code",), "master_upsert", (
    _c("location_code", "codigo_ubicacion", "code", "KKK", aliases=_WAREHOUSE + ("location", "location code"),
       default="preset"),
    _c("location_name", "nombre_ubicacion", "text", "rrr", aliases=("location name",), default="derived"),
    _c("role", "rol", "enum", "rRR", feeds=("DRP",), enum=_LOCATION_ROLES,
       enum_aliases={"cedis": "cedis", "centro de distribucion": "cedis", "centro distribucion": "cedis",
                     "bodega": "warehouse", "almacen": "warehouse", "tienda": "store", "sucursal": "store",
                     "pdv": "store", "punto de venta": "store", "planta": "plant", "fabrica": "plant",
                     "sitio cliente": "customer_site", "sitio de cliente": "customer_site",
                     "subcontratista": "subcontractor", "maquila": "subcontractor",
                     "en transito": "in_transit"},
       default="preset"),
    _c("parent_code", "abastecida_por", "code", "oRr", feeds=("DRP",), default="default"),
    _c("receives_from_suppliers", "recibe_de_proveedores", "bool", "oro", default="preset"),
    _c("calendar_code", "calendario", "code", "orr", default="preset"),
    _c("legal_entity", "razon_social", "text", "ooo"),
    _c("open_date", "apertura", "date", "oro"),
    _c("close_date", "cierre", "date", "oro"),
    _c("region", "region", "text", "oro", aliases=_H_REGION),
    _c("city", "ciudad", "text", "oro", aliases=("city",)),
    _c("active", "activa", "bool", "rrr"),
    _c("demand_share_pct", "participacion_demanda", "pct", "o--", minimum=0, maximum=100, default="learned"),
    # profiles spec 8.2
    _c("temp_classes", "clases_temperatura", "list", "ooo"),
    _c("capacity_by_class", "capacidad_por_clase", "json", "ooo"),
    _c("gln", "gln", "code", "ooo"),
))

_E04 = _entity("calendars", 4, "calendarios", ("calendar_code", "date"), "window_replace", (
    _c("calendar_code", "codigo_calendario", "code", "KKK", aliases=("calendar", "calendario")),
    _c("date", "fecha", "date", "KKK", aliases=("date", "dia")),
    _c("day_kind", "tipo_dia", "enum", "KKK", feeds=("CAP",), enum=("working", "holiday", "closed", "half_day"),
       enum_aliases={"laborable": "working", "habil": "working", "feriado": "holiday", "festivo": "holiday",
                     "cerrado": "closed", "medio dia": "half_day", "media jornada": "half_day"}),
    _c("note", "nota", "text", "ooo", aliases=_NOTES),
))

_E05 = _entity("suppliers", 5, "proveedores", ("supplier_code",), "master_upsert", (
    _c("supplier_code", "codigo_proveedor", "code", "KKK",
       aliases=("supplier code", "vendor code", "vendor id", "id proveedor", "cod proveedor"), default="derived"),
    _c("erp_code", "codigo_erp", "code", "ooo", aliases=("erp code", "vendor number", "numero proveedor")),
    _c("supplier_name", "nombre_proveedor", "text", "RRR", aliases=_S_NAME),
    _c("tax_id", "identificacion_fiscal", "text", "ooo", aliases=("tax id", "ruc", "nit", "rfc", "cuit", "rut")),
    _c("email", "email", "text", "rrr", aliases=_S_EMAIL),
    _c("phone", "telefono", "text", "rrr", aliases=_S_PHONE),
    _c("whatsapp", "whatsapp", "text", "rrr", aliases=_S_WHATSAPP),
    _c("currency", "moneda", "currency", "ror", aliases=("currency", "divisa"), feeds=("VAL",), default="default"),
    _c("country", "pais", "country", "ooo", aliases=("country",), default="default"),
    _c("incoterm", "incoterm", "enum", "o-o",
       enum=("EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP", "FAS", "FOB", "CFR", "CIF")),
    _c("lead_time_days", "dias_entrega", "int", "RRr", aliases=_S_LEAD, feeds=("ROP", "SS", "POS", "SIG"),
       minimum=1, maximum=365, default="default"),
    _c("lead_time_std_days", "variabilidad_entrega_dias", "number", "rrr", aliases=_S_LEAD_STD, feeds=("SS",),
       minimum=0, default="default"),
    _c("lead_time_pinned", "tiempo_contractual", "bool", "ooo"),
    _c("order_weekdays", "dias_pedido", "weekdays", "rro", aliases=("order days", "weekdays"), feeds=("QTY",),
       default="default"),
    _c("review_period_days", "dias_entre_pedidos", "int", "rrr", aliases=_S_REVIEW, feeds=("SS", "ROP", "QTY"),
       minimum=1, maximum=90, default="default"),
    _c("min_order_value", "pedido_minimo_monto", "money", "roo", aliases=_S_MIN_VALUE, feeds=("QTY",), minimum=0,
       default="default"),
    _c("min_order_units", "pedido_minimo_unidades", "number", "ooo", aliases=_S_MIN_UNITS, feeds=("QTY",),
       minimum=0),
    _c("shipment_capacity_m3", "capacidad_envio_m3", "number", "ooo", aliases=_S_CAP_M3, minimum=0),
    _c("shipment_capacity_kg", "capacidad_envio_kg", "number", "ooo", aliases=_S_CAP_KG, minimum=0),
    _c("shipment_cost", "costo_flete", "money", "ooo", aliases=_S_SHIP_COST, minimum=0),
    _c("payment_terms_days", "dias_credito", "int", "ooo", aliases=_S_PAY_DAYS),
    _c("payment_terms", "condiciones_pago", "text", "ooo", aliases=_S_PAY_TERMS),
    _c("landed_cost_profile_code", "perfil_costo_importacion", "code", "o-o"),
    _c("over_delivery_tolerance_pct", "tolerancia_sobreentrega", "pct", "ooo", minimum=0, maximum=100,
       default="default"),
    _c("active", "activo", "bool", "rrr", aliases=("active",)),
    _c("notes", "notas", "text", "ooo", aliases=_NOTES),
    # profiles spec 8.2
    _c("credit_limit", "limite_credito", "money", "roo", minimum=0),
    _c("rtv_allowed", "permite_devolucion", "bool", "roo"),
    _c("rtv_window_days", "dias_devolucion", "int", "roo", minimum=0),
    _c("rtv_restocking_fee_pct", "cargo_reposicion_pct", "pct", "roo", minimum=0, maximum=100),
    _c("container_types", "tipos_contenedor", "list", "o-o",
       aliases=("container type", "container types", "tipo contenedor", "contenedor", "contenedores")),
))

_E06 = _entity("item_suppliers", 6, "productos_proveedores", ("item_code", "supplier_code"), "master_upsert", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("supplier_code", "codigo_proveedor", "code", "KKK", aliases=_SUPPLIER),
    _c("is_primary", "principal", "bool", "RRR", aliases=("primary", "is primary", "proveedor principal"),
       default="derived"),
    _c("priority", "prioridad", "int", "ooo", default="derived"),
    _c("supplier_item_code", "codigo_en_proveedor", "code", "ooo"),
    _c("unit_cost", "costo_compra", "money", "RrR", aliases=_UNIT_COST, feeds=("QTY", "VAL"), minimum=0,
       default="derived"),
    _c("currency", "moneda", "currency", "ror", aliases=("currency", "divisa"), feeds=("VAL",), default="derived"),
    _c("purchase_uom", "unidad_compra", "code", "rrr", aliases=("purchase uom", "uom compra"), default="default"),
    _c("pack_size", "multiplo_compra", "number", "rRr", aliases=_CASE_PACK, feeds=("QTY",), minimum=0,
       min_exclusive=True, default="derived"),
    _c("moq", "pedido_minimo", "number", "rrr", aliases=_MOQ, feeds=("QTY",), minimum=0, default="default"),
    _c("pallet_qty", "unidades_por_tarima", "number", "ooo", feeds=("QTY",), minimum=0),
    _c("layer_qty", "unidades_por_cama", "number", "ooo", feeds=("QTY",), minimum=0),
    _c("lead_time_days", "dias_entrega", "int", "ooo", aliases=_LEAD_TIME, feeds=("ROP",), minimum=1,
       maximum=365, default="rule"),
    _c("lead_time_std_days", "variabilidad_entrega_dias", "number", "ooo", feeds=("SS",), minimum=0,
       default="rule"),
    _c("share_pct", "reparto", "pct", "ooo", aliases=("split pct", "split"), minimum=0, maximum=100,
       default="derived"),
    _c("location_code", "codigo_ubicacion", "code", "ooo", aliases=_WAREHOUSE),
    _c("valid_from", "vigente_desde", "date", "ooo"),
    _c("valid_to", "vigente_hasta", "date", "ooo"),
))

_E07 = _entity("price_breaks", 7, "escalas_precio", ("item_code", "supplier_code", "min_qty"), "set_replace", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("supplier_code", "codigo_proveedor", "code", "KKK", aliases=_SUPPLIER),
    _c("min_qty", "cantidad_minima", "qty", "KKK", feeds=("QTY",), minimum=0),
    _c("unit_price", "precio_unitario", "money", "KKK", aliases=("unit price", "price", "precio"),
       feeds=("QTY",), minimum=0),
    _c("currency", "moneda", "currency", "rrr", aliases=("currency", "divisa")),
    _c("valid_from", "vigente_desde", "date", "ooo"),
    _c("valid_to", "vigente_hasta", "date", "ooo"),
    # profiles spec 8.2: deal rows
    _c("discount_pct", "descuento_pct", "pct", "ooo", minimum=0, maximum=100),
    _c("deal_valid_from", "oferta_desde", "date", "ooo"),
    _c("deal_valid_to", "oferta_hasta", "date", "ooo"),
), parent_key=("item_code", "supplier_code"))

_E08 = _entity("item_location_policy", 8, "politicas", ("item_code", "location_code"), "master_upsert", (
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("location_code", "codigo_ubicacion", "code", "KKK", aliases=_WAREHOUSE),
    _c("supply_type", "tipo_abastecimiento", "enum", "rRR", feeds=("DRP",), enum=("buy", "make", "transfer"),
       enum_aliases={"compra": "buy", "comprar": "buy", "fabricacion": "make", "fabricar": "make",
                     "produccion": "make", "traslado": "transfer", "trasladar": "transfer"},
       default="derived"),
    _c("source_code", "abastecido_desde", "code", "oro", feeds=("DRP",), default="derived"),
    _c("planning_status", "planificar", "enum", "rrr", feeds=("SIG", "DRP"),
       enum=("plan", "do_not_reorder", "phase_out", "not_stocked"),
       enum_aliases={"si": "plan", "planificar": "plan", "no reordenar": "do_not_reorder",
                     "no reponer": "do_not_reorder", "en retiro": "phase_out", "sin stock": "not_stocked",
                     "no almacenado": "not_stocked"}, default="default"),
    _c("service_level", "nivel_servicio", "pct", "rRr", feeds=("SS",), minimum=50, maximum=99.9, default="default", storage_scale=0.01),
    _c("min_qty", "stock_minimo", "qty", "ooo", aliases=_MIN_STOCK, feeds=("ROP",), minimum=0),
    _c("display_min_qty", "minimo_exhibicion", "qty", "-R-", feeds=("ROP",), minimum=0, default="default"),
    _c("max_qty", "stock_maximo", "qty", "oro", aliases=("capacidad estante", "capacidad_estante"), feeds=("QTY",),
       minimum=0),
    _c("review_period_days", "dias_revision", "int", "oro", feeds=("SS", "QTY"), minimum=1, maximum=90,
       default="rule"),
    _c("lead_time_days", "dias_entrega", "int", "ooo", aliases=_LEAD_TIME + ("reposicion", "lt"), feeds=("ROP",),
       minimum=1, maximum=365, default="rule"),
    _c("moq", "pedido_minimo", "qty", "ooo", aliases=_MOQ, feeds=("QTY",), minimum=0, default="rule"),
    _c("safety_stock_qty", "stock_seguridad", "qty", "ooo", feeds=("SS",), minimum=0, default="derived"),
    _c("safety_stock_days", "dias_seguridad", "number", "ooo", feeds=("SS",), minimum=0, default="derived"),
    # profiles spec 8.2
    _c("backroom_max_qty", "maximo_trastienda", "qty", "-r-", feeds=("QTY",), minimum=0),
    _c("inspection_days", "dias_inspeccion", "int", "ooo", minimum=0),
    _c("lot_sizing_rule", "regla_lote", "enum", "oor", feeds=("QTY",),
       enum=("lot_for_lot", "fixed_batch", "poq"),
       enum_aliases={"lote por lote": "lot_for_lot", "lote fijo": "fixed_batch", "cantidad fija": "fixed_batch",
                     "periodo de pedido": "poq"}),
    _c("poq_periods", "periodos_poq", "int", "ooo", minimum=1),
    _c("batch_fixed_qty", "lote_fijo", "qty", "oor", feeds=("QTY",), minimum=0),
    _c("mto", "fabricar_bajo_pedido", "bool", "ooo"),
))

_E09 = _entity("customers", 9, "clientes", ("customer_code",), "master_upsert", (
    _c("customer_code", "codigo_cliente", "code", "KKK", aliases=("customer code", "client code", "cliente"),
       default="derived"),
    _c("customer_name", "nombre_cliente", "text", "RRR", aliases=("customer name", "client name", "razon social")),
    _c("segment", "segmento", "text", "roo", aliases=("segment",)),
    _c("priority_tier", "prioridad", "int", "ooo", feeds=("ALLOC",), minimum=1, maximum=9),
    _c("service_level", "nivel_servicio_cliente", "pct", "ooo", feeds=("KPI",), minimum=50, maximum=99.9, storage_scale=0.01),
    _c("channel", "canal", "text", "ooo"),
    _c("ship_from_code", "despacha_desde", "code", "ooo"),
    _c("tax_id", "identificacion_fiscal", "text", "ooo", aliases=("tax id", "ruc", "nit", "rfc", "cuit", "rut")),
    _c("active", "activo", "bool", "rrr"),
    # profiles spec 8.2
    _c("credit_limit", "limite_credito", "money", "ooo", minimum=0),
    _c("credit_status", "estado_credito", "enum", "ooo", enum=("ok", "on_hold", "over_limit"),
       enum_aliases={"al dia": "ok", "bloqueado": "on_hold", "retenido": "on_hold", "excedido": "over_limit",
                     "sobre limite": "over_limit"}),
    _c("mrsl_days", "vida_minima_dias", "int", "ooo", minimum=0),
    _c("mrsl_pct", "vida_minima_pct", "pct", "ooo", minimum=0, maximum=100),
    _c("price_list", "lista_precios", "code", "ooo"),
))

_FLOW_TYPES = ("sale", "dispatch", "consumption", "transfer", "internal_use")
_DOC_TYPES = ("invoice", "ticket", "credit_note", "delivery_note", "issue", "adjustment")
_E10 = _entity("sales", 10, "ventas", ("date", "item_code"), "window_replace", (
    _c("date", "fecha", "date", "KKK", aliases=_H_DATE, feeds=("FC",)),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_H_SKU),
    _c("location_code", "codigo_ubicacion", "code", "rKr", aliases=_H_STORE + ("bodega", "almacen", "sede", "ubicacion"),
       feeds=("FC", "DRP"), default="preset"),
    _c("customer_code", "codigo_cliente", "code", "ror", feeds=("KPI",)),
    _c("quantity", "cantidad", "qty", "KKK", aliases=_H_DEMAND, feeds=("FC",)),
    _c("uom", "unidad", "code", "oor", default="default"),
    _c("flow_type", "tipo_flujo", "enum", "RRR", enum=_FLOW_TYPES,
       enum_aliases={"venta": "sale", "ventas": "sale", "despacho": "dispatch", "consumo": "consumption",
                     "traslado": "transfer", "uso interno": "internal_use", "consumo interno": "internal_use"}),
    _c("document_type", "tipo_documento", "enum", "rrr", enum=_DOC_TYPES,
       enum_aliases={"factura": "invoice", "boleta": "ticket", "tiquete": "ticket", "nota de credito": "credit_note",
                     "nota credito": "credit_note", "remision": "delivery_note", "nota de entrega": "delivery_note",
                     "salida": "issue", "ajuste": "adjustment"}, default="default"),
    _c("document_id", "documento", "code", "rro", aliases=("document", "document id", "factura", "folio")),
    _c("line_id", "linea", "code", "rro", aliases=("line", "line id")),
    _c("net_amount", "venta_neta", "money", "rro", aliases=("net amount", "importe", "monto neto"),
       feeds=("KPI",), default="derived"),
    _c("unit_price", "precio_unitario", "money", "oro", aliases=_H_PRICE, feeds=("FC",), minimum=0,
       default="derived"),
    _c("regular_price", "precio_regular", "money", "oro", aliases=_H_REGULAR, feeds=("FC",), default="derived"),
    _c("promo_flag", "en_promocion", "bool", "oro", aliases=_H_PROMO, feeds=("FC",), default="derived"),
    _c("promo_code", "codigo_promocion", "code", "ooo", aliases=_H_PROMO_TYPE),
    _c("unit_cost", "costo_venta", "money", "ooo", aliases=_H_COST, feeds=("KPI",)),
    _c("order_date", "fecha_pedido", "date", "ooo", default="derived"),
    _c("unfulfilled_qty", "cantidad_no_atendida", "qty", "ooo", feeds=("CENS",), minimum=0, default="default"),
    _c("on_hand_qty", "inventario", "qty", "ooo", aliases=_H_INVENTORY, feeds=("CENS",), minimum=0,
       default="derived"),
    _c("channel", "canal", "text", "oro", aliases=("channel",), feeds=("KPI",)),
    # profiles spec 8.2
    _c("return_reason", "motivo_devolucion", "text", "rrr"),
    _c("resaleable", "revendible", "bool", "rrr"),
    _c("lot_code", "lote", "code", "ooo", aliases=("lot", "lot code")),
    _c("serial", "serie", "code", "ooo"),
    _c("order_type", "tipo_pedido", "enum", "ooo", enum=("regular", "special_order"),
       enum_aliases={"normal": "regular", "pedido especial": "special_order", "especial": "special_order"},
       default="default"),
))

_E11 = _entity("inventory", 11, "inventario", ("item_code", "location_code"), "snapshot_replace", (
    _c("as_of_date", "fecha_corte", "date", "RRR", aliases=("as of date", "as of"), feeds=("POS", "CENS"),
       default="default"),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("location_code", "codigo_ubicacion", "code", "KKK", aliases=_WAREHOUSE),
    _c("on_hand_qty", "existencia", "qty", "KKK", aliases=_CURRENT_STOCK, feeds=("SIG", "POS", "QTY"), minimum=0),
    _c("uom", "unidad", "code", "oor", default="default"),
    _c("lot_code", "lote", "code", "orr", aliases=("lot", "lot code", "batch")),
    _c("expiry_date", "vencimiento", "date", "rrr",
       aliases=("expiry", "expiry date", "caducidad", "fecha vencimiento", "fecha de vencimiento"),
       feeds=("POS", "KPI")),
    _c("quality_hold_qty", "bloqueado", "qty", "oor", feeds=("POS",), minimum=0, default="default"),
    _c("reserved_qty", "reservado", "qty", "ooo", feeds=("POS",), minimum=0, default="default"),
    _c("unit_cost", "costo_inventario", "money", "ooo", feeds=("VAL",), minimum=0, default="derived"),
    # profiles spec 8.2
    _c("lot_status", "estado_lote", "enum", "ooo", enum=("released", "quarantine", "blocked", "recalled"),
       enum_aliases={"liberado": "released", "cuarentena": "quarantine", "bloqueado": "blocked",
                     "retirado": "recalled", "retiro": "recalled"}),
    _c("owner", "propietario", "enum", "ooo", enum=("own", "consigned_in", "consigned_out", "customer"),
       enum_aliases={"propio": "own", "consignacion recibida": "consigned_in",
                     "consignacion entregada": "consigned_out", "cliente": "customer"}),
    _c("potency_pct", "potencia_pct", "pct", "ooo", minimum=0),
    _c("weight", "peso", "number", "ooo", minimum=0),
))

_E12 = _entity("supply_orders", 12, "ordenes_abiertas", ("order_ref", "item_code", "location_code"),
               "document_upsert", (
    _c("order_type", "tipo_orden", "enum", "ooR", enum=("purchase", "production", "subcontract"),
       enum_aliases={"compra": "purchase", "produccion": "production", "subcontratacion": "subcontract",
                     "maquila": "subcontract"}, default="default"),
    _c("order_ref", "orden", "code", "KKK", aliases=_P_ORDER_REF),
    _c("line_ref", "linea", "code", "ooo", aliases=("line", "line ref"), default="derived"),
    _c("supplier_code", "codigo_proveedor", "code", "KKK", aliases=_P_SUPPLIER),
    _c("resource_code", "recurso", "code", "--r", feeds=("CAP",)),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_P_SKU),
    _c("location_code", "codigo_ubicacion", "code", "KKK", aliases=_P_WAREHOUSE, default="preset"),
    _c("order_date", "fecha_orden", "date", "rrr", aliases=("order date",), feeds=("LT",), default="default"),
    _c("expected_date", "fecha_llegada_esperada", "date", "RRR", aliases=("expected date", "fecha esperada"),
       feeds=("POS", "SIG"), default="derived"),
    _c("confirmed_date", "fecha_confirmada", "date", "ooo"),
    _c("ordered_qty", "cantidad_pedida", "qty", "KKK", aliases=_P_QTY, minimum=0),
    _c("received_qty", "cantidad_recibida", "qty", "ooo", minimum=0, default="default"),
    _c("open_qty", "cantidad_pendiente", "qty", "ooo", feeds=("POS",), minimum=0, default="derived"),
    _c("uom", "unidad", "code", "ooo", default="derived"),
    _c("unit_cost", "costo_compra", "money", "ror", aliases=_P_UNIT_COST, feeds=("VAL",), minimum=0,
       default="derived"),
    _c("currency", "moneda", "currency", "ror", aliases=("currency", "divisa"), feeds=("VAL",), default="derived"),
    _c("fx_rate", "tipo_cambio", "number", "ooo", aliases=("fx rate", "fx"), minimum=0),
    _c("status", "estado", "enum", "ooo", enum=("open", "confirmed", "shipped", "partial", "closed", "cancelled"),
       enum_aliases={"abierta": "open", "abierto": "open", "confirmada": "confirmed", "embarcada": "shipped",
                     "parcial": "partial", "cerrada": "closed", "cancelada": "cancelled"}, default="default"),
    # profiles spec 8.2 (shipment fields)
    _c("shipment_ref", "embarque", "code", "o-o"),
    _c("etd", "salida", "date", "o-o"),
    _c("eta", "llegada_puerto", "date", "o-o"),
))

_E13 = _entity("receptions", 13, "recepciones", ("supplier_code", "item_code", "receipt_date"), "document_upsert", (
    _c("reception_ref", "recepcion", "code", "rrr"),
    _c("line_ref", "linea", "code", "ooo"),
    _c("order_ref", "orden", "code", "RRR", aliases=_P_ORDER_REF),
    _c("supplier_code", "codigo_proveedor", "code", "KKK", aliases=_P_SUPPLIER, feeds=("LT",)),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_P_SKU),
    _c("location_code", "codigo_ubicacion", "code", "rrr", aliases=_P_WAREHOUSE),
    _c("order_date", "fecha_orden", "date", "RRR", feeds=("LT",), default="derived"),
    _c("receipt_date", "fecha_recepcion", "date", "KKK", feeds=("LT",)),
    _c("received_qty", "cantidad_recibida", "qty", "KKK", minimum=0),
    _c("ordered_qty", "cantidad_pedida", "qty", "ooo", minimum=0),
    _c("rejected_qty", "cantidad_rechazada", "qty", "ooo", feeds=("KPI",), minimum=0),
    _c("unit_cost", "costo_compra", "money", "ooo", minimum=0),
    _c("lot_code", "lote", "code", "ooo"),
    _c("expiry_date", "vencimiento", "date", "ooo"),
    # profiles spec 8.2
    _c("weight", "peso", "number", "ooo", minimum=0),
))

_E14 = _entity("customer_orders", 14, "pedidos_clientes", ("order_ref", "item_code"), "document_upsert", (
    _c("order_ref", "pedido", "code", "KKK", aliases=("order ref", "orden", "order"), default="derived"),
    _c("line_ref", "linea", "code", "ooo"),
    _c("customer_code", "codigo_cliente", "code", "ror", aliases=("cliente", "customer"), feeds=("KPI",)),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("location_code", "despacha_desde", "code", "rrr", aliases=_WAREHOUSE),
    _c("order_date", "fecha_pedido", "date", "ooo"),
    _c("due_date", "fecha_entrega", "date", "KKK", aliases=("due date",), feeds=("POS", "FC")),
    _c("promised_date", "fecha_prometida", "date", "ooo"),
    _c("open_qty", "cantidad_pendiente", "qty", "KKK", aliases=("cantidad", "open qty"), minimum=0),
    _c("kind", "tipo", "enum", "ooo", enum=("firm_order", "backorder", "commitment", "contract_release"),
       enum_aliases={"pedido firme": "firm_order", "firme": "firm_order", "pendiente de entrega": "backorder",
                     "compromiso": "commitment", "liberacion de contrato": "contract_release"},
       default="default"),
    _c("probability", "probabilidad", "pct", "ooo", aliases=("probability",), minimum=0, maximum=100,
       default="default"),
    _c("consumes_forecast", "dentro_del_pronostico", "bool", "rrr", feeds=("FC",), default="derived"),
    _c("priority", "prioridad", "int", "ooo", feeds=("ALLOC",), default="derived"),
    _c("unit_price", "precio_unitario", "money", "ooo", minimum=0),
    _c("note", "nota", "text", "ooo", aliases=("nota", "notes", "observaciones")),
    # profiles spec 8.2
    _c("channel", "canal", "text", "ooo"),
))

_E15 = _entity("transfers", 15, "traslados", ("transfer_ref", "item_code"), "document_upsert", (
    _c("transfer_ref", "traslado", "code", "KKK"),
    _c("line_ref", "linea", "code", "ooo"),
    _c("from_location_code", "origen", "code", "KKK"),
    _c("to_location_code", "destino", "code", "KKK"),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("ship_date", "fecha_envio", "date", "rrr"),
    _c("expected_date", "fecha_llegada_esperada", "date", "rrr", feeds=("POS",), default="derived"),
    _c("qty_sent", "cantidad_enviada", "qty", "KKK", minimum=0),
    _c("qty_received", "cantidad_recibida", "qty", "ooo", minimum=0, default="default"),
    _c("status", "estado", "enum", "ooo", enum=("open", "in_transit", "received", "cancelled"),
       enum_aliases={"abierto": "open", "en transito": "in_transit", "recibido": "received",
                     "cancelado": "cancelled"}, default="default"),
))

_E16 = _entity("lanes", 16, "rutas_y_horarios", ("from_code", "to_location_code"), "master_upsert", (
    _c("from_type", "origen_tipo", "enum", "KKK", enum=("supplier", "location"),
       enum_aliases={"proveedor": "supplier", "ubicacion": "location", "bodega": "location"}),
    _c("from_code", "origen", "code", "KKK"),
    _c("to_location_code", "destino", "code", "KKK"),
    _c("lead_time_days", "dias_entrega", "int", "oRo", aliases=_LEAD_TIME, feeds=("DRP", "ROP"), minimum=0,
       maximum=365, default="default"),
    _c("lead_time_std_days", "variabilidad_entrega_dias", "number", "ooo", feeds=("SS",), minimum=0),
    _c("order_weekdays", "dias_pedido", "weekdays", "rRr", feeds=("QTY",)),
    _c("delivery_weekdays", "dias_entrega_semana", "weekdays", "oro"),
    _c("cutoff_time", "hora_corte", "time", "ooo"),
    _c("cost_per_unit", "costo_por_unidad", "money", "ooo", minimum=0, default="default"),
    _c("fixed_cost", "costo_fijo", "money", "ooo", minimum=0, default="default"),
    _c("min_shipment_qty", "envio_minimo", "qty", "ooo", minimum=0),
    _c("capacity_m3", "capacidad_m3", "number", "ooo", minimum=0),
    _c("active", "activa", "bool", "rrr"),
))

_E17 = _entity("bom", 17, "lista_materiales", ("parent_item_code", "child_item_code"), "set_replace", (
    _c("parent_item_code", "codigo_producto_padre", "code", "KKK", aliases=("parent", "parent sku")),
    _c("child_item_code", "codigo_componente", "code", "KKK", aliases=("child", "child sku", "component")),
    _c("qty_per", "cantidad_por", "number", "KKK", aliases=("quantity", "cantidad"), feeds=("MRP",), minimum=0),
    _c("parent_batch_qty", "por_cada", "number", "ooo", minimum=0, default="default"),
    _c("uom", "unidad", "code", "ooo", aliases=("unit",)),
    _c("scrap_pct", "merma", "pct", "r-r", feeds=("MRP",), minimum=0, maximum=100, default="default"),
    _c("yield_pct", "rendimiento", "pct", "o-o", feeds=("MRP",), minimum=0, maximum=100, default="default"),
    _c("bom_version", "version", "code", "ooo", default="default"),
    _c("location_code", "codigo_ubicacion", "code", "ooo"),
    _c("valid_from", "vigente_desde", "date", "ooo"),
    _c("valid_to", "vigente_hasta", "date", "ooo"),
    _c("is_phantom", "fantasma", "bool", "ooo"),
    # profiles spec 8.2
    _c("line_type", "tipo_linea", "enum", "ooo", enum=("component", "co_product", "by_product", "kit"),
       enum_aliases={"componente": "component", "coproducto": "co_product", "co producto": "co_product",
                     "subproducto": "by_product"}, default="default"),
    _c("output_share", "participacion_salida", "pct", "ooo", minimum=0, maximum=100),
    _c("potency_adjusted", "ajustar_potencia", "bool", "ooo"),
    _c("attr_size", "talla", "text", "ooo"),
), parent_key=("parent_item_code",))

_E20 = _entity("promotions", 20, "promociones", ("promo_code",), "set_replace", (
    _c("promo_code", "codigo_promocion", "code", "KKK", aliases=("promo code", "promo")),
    _c("promo_name", "nombre_promocion", "text", "rrr"),
    _c("start_date", "fecha_inicio", "date", "KKK", aliases=("start date", "desde")),
    _c("end_date", "fecha_fin", "date", "KKK", aliases=("end date", "hasta")),
    _c("mechanic", "mecanica", "enum", "KKK", enum=("discount_pct", "price", "two_for_one", "display"),
       enum_aliases={"descuento": "discount_pct", "precio": "price", "2x1": "two_for_one",
                     "dos por uno": "two_for_one", "exhibicion": "display"}),
    _c("discount_pct", "descuento_pct", "pct", "ooo", aliases=_H_DISCOUNT, minimum=0, maximum=100),
    _c("promo_price", "precio_promocional", "money", "ooo", aliases=_H_PROMO_PRICE, minimum=0),
    _c("scope_type", "tipo_alcance", "enum", "KKK", enum=("item", "category", "customer"),
       enum_aliases={"producto": "item", "categoria": "category", "cliente": "customer"}),
    _c("scope_value", "valor_alcance", "code", "KKK"),
    _c("location_code", "codigo_ubicacion", "code", "ooo"),
    _c("expected_uplift_pct", "alza_esperada", "pct", "ooo", feeds=("FC",), default="learned"),
    _c("status", "estado", "enum", "ooo", enum=("planned", "cancelled"),
       enum_aliases={"planificada": "planned", "cancelada": "cancelled"}, default="default"),
), parent_key=("promo_code",))

_E21 = _entity("supersessions", 21, "reemplazos", ("old_item_code", "new_item_code"), "master_upsert", (
    _c("old_item_code", "codigo_producto_anterior", "code", "KKK"),
    _c("new_item_code", "codigo_producto_nuevo", "code", "KKK"),
    _c("factor", "factor", "number", "ooo", minimum=0, default="default"),
    _c("effective_date", "fecha_efectiva", "date", "KKK", feeds=("FC",)),
    _c("history_mode", "modo_historia", "enum", "ooo", enum=("copy", "move"),
       enum_aliases={"copiar": "copy", "mover": "move"}, default="default"),
    _c("location_code", "codigo_ubicacion", "code", "ooo"),
    # profiles spec 8.2
    _c("type", "tipo", "enum", "ooo", enum=("replace", "interchange"),
       enum_aliases={"reemplazo": "replace", "intercambio": "interchange"}, default="default"),
))

_E24 = _entity("price_lists", 24, "listas_precios", ("price_list_code", "item_code", "valid_from"), "set_replace", (
    _c("price_list_code", "codigo_lista_precios", "code", "KKK", aliases=("price list", "price list code")),
    _c("item_code", "codigo_producto", "code", "KKK", aliases=_SKU),
    _c("price", "precio", "money", "KKK", feeds=("KPI",), minimum=0),
    _c("currency", "moneda", "currency", "rrr", aliases=("currency", "divisa")),
    _c("valid_from", "vigente_desde", "date", "KKK"),
    _c("valid_to", "vigente_hasta", "date", "ooo"),
    _c("channel", "canal", "text", "ooo", aliases=("channel",)),
), parent_key=("price_list_code",))

_E33 = _entity("size_curves", 33, "curvas_talla", ("scope_type", "scope_value", "size"), "set_replace", (
    _c("scope_type", "tipo_alcance", "enum", "KKK", enum=("style", "category"),
       enum_aliases={"estilo": "style", "categoria": "category"}),
    _c("scope_value", "valor_alcance", "code", "KKK"),
    _c("size", "talla", "text", "KKK"),
    _c("share_pct", "participacion", "pct", "KKK", minimum=0, maximum=100, default="learned"),
), parent_key=("scope_type", "scope_value"))

ENTITIES: dict[str, EntitySpec] = {e.id: e for e in (
    _E01, _E02, _E03, _E04, _E05, _E06, _E07, _E08, _E09, _E10, _E11, _E12, _E13, _E14, _E15, _E16, _E17,
    _E20, _E21, _E24, _E33,
)}


# --------------------------------------------------------------------------- lookups

def _all_entities() -> dict[str, EntitySpec]:
    from forecasting_core.contract.entities_modules import MODULE_ENTITY_SPECS
    return {**ENTITIES, **MODULE_ENTITY_SPECS}


def all_entities() -> dict[str, EntitySpec]:
    """Core and module entity specs together, by id."""
    return _all_entities()


def get_entity(entity_id: str) -> EntitySpec:
    """The spec of a core or module entity. KeyError when the id is unknown."""
    spec = ENTITIES.get(entity_id)
    if spec is not None:
        return spec
    from forecasting_core.contract.entities_modules import MODULE_ENTITY_SPECS
    return MODULE_ENTITY_SPECS[entity_id]


def level_for(entity_id: str, column_id: str, profiles: Sequence[str]) -> str:
    """The requirement level of a column for a tenant that declares `profiles`: the strongest of
    the profiles' levels (K > R > r > o > -). Profiles may be given as `distribute`/`retail`/
    `manufacture` or as D/R/M. An empty list reads as every profile."""
    keys = [_PROFILE_LEVEL_KEY.get(p, p) for p in profiles] or ["D", "R", "M"]
    unknown = [k for k in keys if k not in ("D", "R", "M")]
    if unknown:
        raise ValueError(f"unknown profile(s): {unknown}")
    levels = get_entity(entity_id).column(column_id).levels
    return min((levels[k] for k in keys), key=LEVEL_ORDER.index)
