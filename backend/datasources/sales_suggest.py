"""The sales assistant: where a company's database keeps its sales, and the one
query that turns them into what StockAI trains on (date, product, units sold).

Owner's request, 2026-11-03. Sales reached StockAI from a database only through
a query somebody wrote by hand, and the same company keeps them in very
different shapes. Tested against seven of them (`erp_demo` and `v1`..`v6` in
the owner's Supabase): a plain sales table, one wide table with everything,
invoices plus invoice lines, English names with timestamps and several stores,
weekly sums, and an inventory ledger (kardex) where a sale is one movement type.

Deterministic, like the stock assistant (`inventory_sync/suggest.py`), whose
tokeniser it reuses: the same schema always gets the same proposals, it works
with no AI key, and every proposal says WHY it was made. The person confirms;
nothing here reads or writes data on its own (the service layer runs the
preview). Pure: no I/O.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.datasources.catalog import PLATFORM_SCHEMAS, qualified, quote_ident
from backend.inventory_sync.suggest import tokens

# What each column role is called, in Spanish, English and the usual ERP names.
_ROLE_WORDS: dict[str, tuple[str, ...]] = {
    "date": ("fecha", "date", "dia", "day", "fec", "sold", "soldat", "orderdate", "invoicedate",
             "fechaemision", "emision", "fechadocumento", "transactiondate", "createdat", "periodo",
             "semana", "week", "mes", "month", "timestamp", "fechaventa", "fechafactura"),
    "sku": ("sku", "codigo", "cod", "codarticulo", "articulo", "item", "itemcode", "producto",
            "product", "productid", "productcode", "material", "matnr", "referencia", "ref", "plu"),
    "qty": ("cantidad", "cant", "qty", "quantity", "unidades", "units", "unidadesvendidas",
            "vendidas", "sold", "piezas", "pcs", "volumen"),
    "store": ("tienda", "store", "sucursal", "bodega", "warehouse", "almacen", "local", "branch",
              "location", "puntoventa", "pos"),
    "doc": ("facturaid", "idfactura", "invoiceid", "orderid", "pedidoid", "documentoid", "docid",
            "headerid", "ticketid", "transaccionid", "transactionid", "factura", "documento"),
    "type": ("tipo", "type", "tipomovimiento", "movementtype", "clase", "concepto"),
}
# Words in a column that disqualify it from a role (a price is not a quantity).
_NOT_QTY = ("precio", "price", "costo", "cost", "monto", "amount", "total", "importe", "valor",
            "value", "stock", "existencia", "onhand", "saldo", "minimo", "minimum")
_SALES_TABLE = ("venta", "ventas", "sales", "sale", "factura", "facturas", "invoice", "invoices",
                "linea", "lineas", "lines", "line", "detalle", "detail", "pedido", "pedidos",
                "order", "orders", "ticket", "tickets", "transaccion", "transacciones",
                "transactions", "movimiento", "movimientos", "kardex", "semanal", "semana")
_NOT_SALES_TABLE = ("stock", "inventario", "inventory", "existencias", "existencia", "onhand", "proveedor",
                    "snapshot", "snapshots", "forecast", "forecasts", "override", "overrides", "session", "sessions",
                    "proveedores", "supplier", "suppliers", "vendor", "vendors", "usuario",
                    "users", "log", "audit", "config", "cliente", "clientes", "customer",
                    # What comes IN is not a sale: purchases, receptions, and a
                    # bill of materials (sku + quantity + created_at looked like
                    # sales on the owner's Supabase until these were named).
                    "purchase", "purchases", "compra", "compras", "recepcion", "recepciones",
                    "receipt", "receipts", "bom", "receta", "recetas", "recipe", "recipes",
                    "component", "components", "componente", "componentes", "logs", "audits")
_SALE_TYPES = ("venta", "ventas", "sale", "sales", "factura", "facturas", "invoice", "invoices")
# What LEFT the warehouse without being a sale to an end customer: a
# distribution centre's dispatches to its stores, issues, exits. They used to
# count as sales, so a CEDIS kardex trained on its stores' weekly batches and
# forward-buys — the bullwhip (supply-chain audit 2026-12-13). A kardex with
# only these is still proposed, but marked: the person confirms before
# dispatches are used as demand.
_DISPATCH_TYPES = ("salida", "salidas", "issue", "issues", "despacho", "despachos", "egreso",
                   "egresos", "dispatch", "dispatches", "shipment", "shipments")
DISPATCHES_AS_DEMAND = "dispatches_as_demand"
# Schemas a database platform or engine keeps for itself (Supabase's auth and
# storage, MySQL's and SQL Server's catalogues): never a company's sales, and
# reading them used six of the fifteen looks on the owner's Supabase.
_PLATFORM_SCHEMAS = PLATFORM_SCHEMAS  # one definition, shared with the schema browser
_DATE_TYPES = ("date", "time", "timestamp")
_NUMERIC_TYPES = ("int", "num", "dec", "float", "double", "real", "money", "number")


def _role_score(role: str, column: dict) -> float:
    name = str(column.get("name") or "")
    toks = tokens(name)
    flat = "".join(toks)
    ctype = str(column.get("type") or "").lower()
    words = _ROLE_WORDS[role]
    score = 0.0
    if flat in words:
        score = 1.0
    elif any(t in words for t in toks):
        score = 0.7
    if score == 0:
        return 0.0
    if role == "qty":
        if any(w in flat for w in _NOT_QTY):
            return 0.0
        if ctype and not any(n in ctype for n in _NUMERIC_TYPES):
            score *= 0.4
    if role == "date" and ctype:
        score = score + 0.2 if any(d in ctype for d in _DATE_TYPES) else score * 0.6
    if role == "sku" and flat in ("id",):
        return 0.0
    return score


def roles(columns: list[dict]) -> dict[str, tuple[str, float]]:
    """The best column for each role, with its score (roles nothing fits are absent)."""
    out: dict[str, tuple[str, float]] = {}
    for role in _ROLE_WORDS:
        best = max(((c["name"], _role_score(role, c)) for c in columns), key=lambda x: x[1], default=None)
        if best and best[1] > 0:
            out[role] = best
    # One column, one role: the date can also look like a "semana" doc, etc.
    if "doc" in out and out["doc"][0] in {out.get(r, ("",))[0] for r in ("sku", "qty", "date")}:
        out.pop("doc")
    return out


_LEDGER_TABLE = ("movimiento", "movimientos", "kardex", "movements", "ledger", "transacciones")


def table_score(name: str) -> float:
    toks = tokens(name)
    score = sum(1.0 for t in toks if t in _SALES_TABLE)
    # An inventory LEDGER ("movimientos_inventario", "kardex") is where many
    # ERPs keep their sales as one movement type: "inventario" must not bury it.
    if not any(t in _LEDGER_TABLE for t in toks):
        score -= sum(1.5 for t in toks if t in _NOT_SALES_TABLE)
    return score


def _date_expr(engine: str, col: str, ctype: str) -> str:
    q = quote_ident(engine, col)
    if "timestamp" in ctype or "datetime" in ctype or "time" in ctype:
        return {"mysql": f"DATE({q})", "mssql": f"CAST({q} AS date)",
                "oracle": f"TRUNC({q})"}.get(engine, f"CAST({q} AS date)")
    return q


def _ctype(columns: list[dict], name: str) -> str:
    return next((str(c.get("type") or "").lower() for c in columns if c["name"] == name), "")


def _proposal(kind: str, sql: str, score: float, reasons: list[str], tables: list[str],
              output: dict[str, Optional[str]], params: Optional[dict] = None,
              needs_confirmation: Optional[str] = None) -> dict:
    return {"kind": kind, "sql": sql, "score": round(score, 3), "reasons": reasons,
            "tables": tables, "output": output, "params": params or {},
            "needs_confirmation": needs_confirmation}


def _type_is(value: Any, types: tuple[str, ...]) -> bool:
    return str(value).strip().lower() in types


def propose(tables: list[dict], engine: str, *, type_values: Optional[dict] = None) -> list[dict]:
    """Ranked query proposals for `tables` ([{schema, name, columns:[{name, type}]}]).

    `type_values` maps "schema.table" to the distinct values of its movement-type
    column, read by the caller, so a ledger proposal can keep only the sales.
    Every proposal returns the columns fecha, sku, cantidad (+ tienda when the
    table has one), summed per day: that is the shape the trainer reads, and a
    sum makes several lines of one product on one day a single figure.
    """
    type_values = type_values or {}
    out: list[dict] = []
    by_key = {f"{t.get('schema') or ''}.{t['name']}": t for t in tables}

    for t in tables:
        cols = t.get("columns") or []
        r = roles(cols)
        key = f"{t.get('schema') or ''}.{t['name']}"
        target = qualified(engine, t.get("schema"), t["name"])
        tscore = table_score(t["name"])
        if tscore < 0:
            continue
        # A ledger: a type column whose values include a sale, or a table named so.
        ledger = "type" in r and ("qty" in r and "date" in r and "sku" in r) and (
            any(tok in ("movimiento", "movimientos", "kardex") for tok in tokens(t["name"]))
            or any(_type_is(v, _SALE_TYPES + _DISPATCH_TYPES) for v in type_values.get(key, [])))
        if {"date", "sku", "qty"} <= r.keys():
            d_col, s_col, q_col = r["date"][0], r["sku"][0], r["qty"][0]
            store = r.get("store", (None, 0))[0]
            date_sql = _date_expr(engine, d_col, _ctype(cols, d_col))
            group = [date_sql, quote_ident(engine, s_col)] + ([quote_ident(engine, store)] if store else [])
            select = [f"{date_sql} AS fecha", f"{quote_ident(engine, s_col)} AS sku"]
            if store:
                select.append(f"{quote_ident(engine, store)} AS tienda")
            qty = quote_ident(engine, q_col)
            reasons = [f"date:{d_col}", f"sku:{s_col}", f"qty:{q_col}"] + ([f"store:{store}"] if store else [])
            where = ""
            confirm: Optional[str] = None
            if ledger:
                tcol = r["type"][0]
                sale_vals = [v for v in type_values.get(key, []) if _type_is(v, _SALE_TYPES)]
                dispatch_vals = [v for v in type_values.get(key, []) if _type_is(v, _DISPATCH_TYPES)]
                if sale_vals or dispatch_vals:
                    vals = sale_vals or dispatch_vals
                    lits = ", ".join("'" + str(v).replace("'", "''") + "'" for v in vals)
                    where = f" WHERE {quote_ident(engine, tcol)} IN ({lits})"
                    if sale_vals:
                        reasons.append(f"ledger_type:{tcol}={','.join(map(str, sale_vals))}")
                    else:
                        # No sale type at all: these are dispatches, and only
                        # the person can say they are this company's demand.
                        reasons.append(f"ledger_dispatch:{tcol}={','.join(map(str, dispatch_vals))}")
                        confirm = DISPATCHES_AS_DEMAND
                else:
                    where = f" WHERE {qty} < 0"
                    reasons.append("ledger_negative")
                # A sale leaves the stock as a negative movement: units sold are its size.
                select.append(f"SUM(ABS({qty})) AS cantidad")
                kind = "ledger"
            else:
                select.append(f"SUM({qty}) AS cantidad")
                kind = "table"
            sql = f"SELECT {', '.join(select)} FROM {target}{where} GROUP BY {', '.join(group)}"
            score = (2.0 + tscore + r["date"][1] + r["sku"][1] + r["qty"][1] - (0.5 if ledger else 0)
                     - (1.0 if confirm else 0))
            out.append(_proposal(kind, sql, score, reasons, [key],
                                 {"date": "fecha", "sku": "sku", "qty": "cantidad", "store": "tienda" if store else None},
                                 needs_confirmation=confirm))
            continue
        # Invoice lines: product and units but no date, plus a document key that
        # a header table (with the date) shares.
        if {"sku", "qty"} <= r.keys() and "date" not in r and "doc" in r:
            doc = r["doc"][0]
            for h in tables:
                if h is t:
                    continue
                hcols = h.get("columns") or []
                hr = roles(hcols)
                if "date" not in hr:
                    continue
                hnames = {c["name"] for c in hcols}
                join_col = doc if doc in hnames else ("id" if "id" in hnames and any(
                    tok in tokens(doc) for tok in tokens(h["name"])) else None)
                if not join_col:
                    continue
                hkey = f"{h.get('schema') or ''}.{h['name']}"
                d_col = hr["date"][0]
                date_sql = _date_expr(engine, d_col, _ctype(hcols, d_col)).replace(
                    quote_ident(engine, d_col), f"h.{quote_ident(engine, d_col)}")
                s_sql = f"l.{quote_ident(engine, r['sku'][0])}"
                sql = (f"SELECT {date_sql} AS fecha, {s_sql} AS sku, SUM(l.{quote_ident(engine, r['qty'][0])}) AS cantidad "
                       f"FROM {qualified(engine, t.get('schema'), t['name'])} l "
                       f"JOIN {qualified(engine, h.get('schema'), h['name'])} h "
                       f"ON h.{quote_ident(engine, join_col)} = l.{quote_ident(engine, doc)} "
                       f"GROUP BY {date_sql}, {s_sql}")
                score = 2.0 + tscore + table_score(h["name"]) + r["sku"][1] + r["qty"][1] + hr["date"][1]
                out.append(_proposal("invoice_lines", sql, score,
                                     [f"lines:{t['name']}", f"header:{h['name']}", f"join:{join_col}={doc}",
                                      f"date:{d_col}", f"sku:{r['sku'][0]}", f"qty:{r['qty'][0]}"],
                                     [key, hkey], {"date": "fecha", "sku": "sku", "qty": "cantidad", "store": None}))
    # Same SQL from two table listings (a view and its base) is one proposal.
    seen, unique = set(), []
    for p in sorted(out, key=lambda p: -p["score"]):
        if p["sql"] not in seen:
            seen.add(p["sql"])
            unique.append(p)
    return unique


def candidate_tables(tables: list[dict], limit: int = 15) -> list[dict]:
    """The tables worth reading columns for: sales-like names first, never the
    ones that are clearly stock, suppliers or system tables."""
    ranked = sorted(((table_score(t["name"]), t) for t in tables
                     if (t.get("schema") or "").lower() not in _PLATFORM_SCHEMAS),
                    key=lambda x: -x[0])
    return [t for s, t in ranked if s >= 0][:limit]


def needs_type_values(columns: list[dict]) -> Optional[str]:
    """The movement-type column whose distinct values decide a ledger, if any."""
    r = roles(columns)
    return r["type"][0] if "type" in r and {"date", "sku", "qty"} <= r.keys() else None


def describe(proposal: dict) -> dict[str, Any]:
    """The parts of a proposal the screen words: kind and the role → column map."""
    reasons: dict[str, Any] = {}
    for r in proposal["reasons"]:
        k, _, v = r.partition(":")
        reasons[k] = v or True
    return {"kind": proposal["kind"], "parts": reasons}
