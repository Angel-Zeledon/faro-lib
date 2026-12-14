"""The sales assistant finds the sales in each common shape of a company
database and proposes the query (date, product, units per day). The shapes are
the seven tested live against the owner's Supabase on 2026-11-03."""
from backend.datasources import sales_suggest as ss


def col(name, type_="text"):
    return {"name": name, "type": type_}


SCHEMA = [
    {"schema": "erp", "name": "ventas", "columns": [col("fecha", "date"), col("sku"), col("cantidad", "integer")]},
    {"schema": "erp", "name": "productos", "columns": [col("sku"), col("nombre"), col("categoria"), col("costo_unitario", "numeric")]},
    {"schema": "erp", "name": "inventario", "columns": [col("sku"), col("bodega"), col("existencia", "integer"), col("actualizado", "date")]},
    {"schema": "v1", "name": "movimientos", "columns": [
        col("fecha", "date"), col("sku"), col("producto"), col("unidades_vendidas", "integer"),
        col("stock_actual", "integer"), col("bodega"), col("precio_venta", "numeric")]},
    {"schema": "v3", "name": "sales", "columns": [
        col("sold_at", "timestamp without time zone"), col("item_code"), col("store"), col("qty", "integer")]},
    {"schema": "v4", "name": "facturas", "columns": [col("factura_id", "bigint"), col("fecha_emision", "date"), col("condicion")]},
    {"schema": "v4", "name": "factura_lineas", "columns": [
        col("factura_id", "bigint"), col("cod_articulo"), col("unidades", "integer"), col("precio_unitario", "numeric")]},
    {"schema": "v5", "name": "ventas_semana", "columns": [col("semana", "date"), col("sku"), col("unidades", "integer")]},
    {"schema": "v6", "name": "movimientos_inventario", "columns": [
        col("fecha", "date"), col("sku"), col("tipo"), col("cantidad", "bigint")]},
]


def _by_table(proposals):
    return {tuple(p["tables"]): p for p in proposals}


def test_every_shape_gets_a_proposal():
    props = _by_table(ss.propose(SCHEMA, "postgresql", type_values={
        "v6.movimientos_inventario": ["SALDO_INICIAL", "VENTA", "COMPRA"]}))
    assert ("erp.ventas",) in props
    assert ("v1.movimientos",) in props
    assert ("v3.sales",) in props
    assert ("v4.factura_lineas", "v4.facturas") in props
    assert ("v5.ventas_semana",) in props
    assert ("v6.movimientos_inventario",) in props


def test_stock_and_master_tables_are_not_taken_for_sales():
    tables = {t for p in ss.propose(SCHEMA, "postgresql") for t in p["tables"]}
    assert "erp.inventario" not in tables and "erp.productos" not in tables


def test_invoice_lines_are_joined_to_their_header_for_the_date():
    p = _by_table(ss.propose(SCHEMA, "postgresql"))[("v4.factura_lineas", "v4.facturas")]
    assert p["kind"] == "invoice_lines"
    assert 'JOIN "v4"."facturas" h ON h."factura_id" = l."factura_id"' in p["sql"]
    assert 'SUM(l."unidades")' in p["sql"] and 'h."fecha_emision" AS fecha' in p["sql"]


def test_a_timestamp_becomes_a_day_and_the_store_is_kept():
    p = _by_table(ss.propose(SCHEMA, "postgresql"))[("v3.sales",)]
    assert 'CAST("sold_at" AS date) AS fecha' in p["sql"] and '"store" AS tienda' in p["sql"]


def test_a_ledger_keeps_only_the_sales_movements_as_positive_units():
    p = _by_table(ss.propose(SCHEMA, "postgresql", type_values={
        "v6.movimientos_inventario": ["SALDO_INICIAL", "VENTA", "COMPRA"]}))[("v6.movimientos_inventario",)]
    assert p["kind"] == "ledger"
    assert "\"tipo\" IN ('VENTA')" in p["sql"] and 'SUM(ABS("cantidad"))' in p["sql"]


def test_a_ledger_without_readable_types_takes_the_exits():
    p = _by_table(ss.propose(SCHEMA, "postgresql"))[("v6.movimientos_inventario",)]
    assert '"cantidad" < 0' in p["sql"]


def test_a_price_or_a_stock_column_is_never_the_quantity():
    p = _by_table(ss.propose(SCHEMA, "postgresql"))[("v1.movimientos",)]
    assert 'SUM("unidades_vendidas")' in p["sql"]


def test_other_engines_quote_and_cast_their_own_way():
    mysql = _by_table(ss.propose(SCHEMA, "mysql"))[("v3.sales",)]["sql"]
    mssql = _by_table(ss.propose(SCHEMA, "mssql"))[("v3.sales",)]["sql"]
    assert "DATE(`sold_at`)" in mysql and "`v3`.`sales`" in mysql
    assert "CAST([sold_at] AS date)" in mssql and "[v3].[sales]" in mssql


def test_the_route_is_refused_to_a_viewer(client, viewer_headers):
    r = client.get("/api/v1/data-sources/ds_x/sales-suggest", headers=viewer_headers)
    assert r.status_code == 403


def test_a_platforms_own_schemas_are_never_read():
    tables = [{"schema": "auth", "name": "identities"}, {"schema": "storage", "name": "objects"},
              {"schema": "erp", "name": "ventas"}, {"schema": "public", "name": "orders"}]
    picked = {(t["schema"], t["name"]) for t in ss.candidate_tables(tables)}
    assert picked == {("erp", "ventas"), ("public", "orders")}


class _FakeSession:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConn:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1


def _wire_service(monkeypatch, tables, columns_by_table):
    from backend.datasources import catalog, client, schema_cache, service

    schema_cache.clear()
    opened, conn = [], _FakeConn()

    def fake_open(cfg, **kw):
        opened.append(1)
        return _FakeSession(conn)

    def fake_list_columns(c, engine, schema, table, cap=0):
        cols = columns_by_table[(schema, table)]
        if cols is None:
            raise RuntimeError("permission denied")
        return {"schema": schema, "table": table, "truncated": False, "columns": cols}

    monkeypatch.setattr(service, "_connected_sql_source",
                        lambda tid, sid: {"id": sid, "sql_config": {"engine": "postgresql", "host": "h"}})
    monkeypatch.setattr(service, "get_schema", lambda tid, sid: {"tables": tables})
    monkeypatch.setattr(client, "open_session", fake_open)
    monkeypatch.setattr(catalog, "list_columns", fake_list_columns)
    return service, schema_cache, opened, conn


def test_every_table_is_read_over_one_connection(monkeypatch):
    by = {("erp", "ventas"): [col("fecha", "date"), col("sku"), col("cantidad", "integer")],
          ("v3", "sales"): [col("sold_at", "timestamp"), col("item_code"), col("qty", "integer")],
          ("erp", "pedidos"): [col("id")]}
    tables = [{"schema": s, "name": n} for s, n in by]
    service, _, opened, _ = _wire_service(monkeypatch, tables, by)
    out = service.suggest_sales_queries("ten_x", "ds_x")
    assert len(opened) == 1
    assert out["tables_read"] == 3
    assert {tuple(p["tables"]) for p in out["proposals"]} == {("erp.ventas",), ("v3.sales",)}


def test_an_unreadable_table_is_skipped_and_never_cached_as_empty(monkeypatch):
    by = {("erp", "ventas"): [col("fecha", "date"), col("sku"), col("cantidad", "integer")],
          ("erp", "facturas"): None}
    tables = [{"schema": s, "name": n} for s, n in by]
    service, schema_cache, _, conn = _wire_service(monkeypatch, tables, by)
    out = service.suggest_sales_queries("ten_x", "ds_x")
    assert out["tables_read"] == 1 and conn.rollbacks == 1
    # The shared cache holds the readable table and nothing for the other.
    keys = [k[-2:] for k in schema_cache._entries]
    assert ("erp", "ventas") in keys and ("erp", "facturas") not in keys


def test_purchases_and_a_bill_of_materials_are_not_sales():
    schema = SCHEMA + [
        {"schema": "public", "name": "bom_items", "columns": [
            col("parent_sku"), col("child_sku"), col("quantity", "double precision"),
            col("created_at", "timestamp with time zone")]},
        {"schema": "public", "name": "purchase_orders", "columns": [
            col("order_date", "date"), col("sku"), col("qty", "integer")]},
        {"schema": "erp", "name": "compras", "columns": [col("fecha", "date"), col("sku"), col("cantidad", "integer")]},
    ]
    tables = {t for p in ss.propose(schema, "postgresql") for t in p["tables"]}
    assert not tables & {"public.bom_items", "public.purchase_orders", "erp.compras"}
    assert "erp.ventas" in tables


# ── A distribution centre's kardex: dispatches are not sales (audit 2026-12-13) ──

def test_dispatch_and_issue_movements_are_not_taken_for_sales():
    p = _by_table(ss.propose(SCHEMA, "postgresql", type_values={
        "v6.movimientos_inventario": ["ENTRADA", "VENTA", "DESPACHO", "SALIDA", "EGRESO", "ISSUE"]}))[
        ("v6.movimientos_inventario",)]
    assert "\"tipo\" IN ('VENTA')" in p["sql"]
    assert p["needs_confirmation"] is None


def test_a_kardex_with_only_dispatches_is_proposed_but_never_silently():
    """Only "despacho"/"salida": the proposal says these are dispatches and
    waits for the person to confirm before they are used as demand."""
    p = _by_table(ss.propose(SCHEMA, "postgresql", type_values={
        "v6.movimientos_inventario": ["ENTRADA", "DESPACHO", "SALIDA"]}))[("v6.movimientos_inventario",)]
    assert p["kind"] == "ledger"
    assert p["needs_confirmation"] == "dispatches_as_demand"
    assert "\"tipo\" IN ('DESPACHO', 'SALIDA')" in p["sql"]
    assert "ledger_dispatch:tipo=DESPACHO,SALIDA" in p["reasons"]


def test_a_dispatch_only_kardex_ranks_below_a_real_sales_table():
    props = ss.propose(SCHEMA, "postgresql", type_values={
        "v6.movimientos_inventario": ["ENTRADA", "DESPACHO"]})
    order = [tuple(p["tables"]) for p in props]
    assert order.index(("erp.ventas",)) < order.index(("v6.movimientos_inventario",))


def test_a_ledger_named_otherwise_is_still_read_as_a_ledger_from_its_dispatch_types():
    """Before, a DESPACHO type value made it a ledger via the sale types; it
    must stay a ledger (summing entries and exits together would be worse)."""
    schema = [{"schema": "cedis", "name": "operaciones", "columns": [
        col("fecha", "date"), col("sku"), col("tipo"), col("cantidad", "integer")]}]
    (p,) = ss.propose(schema, "postgresql", type_values={"cedis.operaciones": ["ENTRADA", "DESPACHO"]})
    assert p["kind"] == "ledger" and p["needs_confirmation"] == "dispatches_as_demand"
    assert "\"tipo\" IN ('DESPACHO')" in p["sql"]


def test_every_proposal_carries_the_confirmation_field():
    for p in ss.propose(SCHEMA, "postgresql"):
        assert "needs_confirmation" in p
