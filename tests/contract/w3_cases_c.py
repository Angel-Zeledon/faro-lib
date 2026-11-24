"""Wave 3, second pass (branch feat/rust-next-c): suppliers, price breaks and SKU
supplier links; warehouses and transfer lanes.

Same method as `w3_cases.py` (two identically seeded tenants, one per service, a
third as the foreign tenant; status, error code and params, masked body, and the
rows each side added or removed in the tables below), reusing its helpers. Run:

    python tests/contract/run_w3c.py --python http://127.0.0.1:8131 --rust http://127.0.0.1:8132 \
        --db postgresql://postgres:postgres@localhost:5547/m3 [--group suppliers|warehouses] [--only NAME]
"""

from __future__ import annotations

import json
from typing import Optional

import w3_cases as w
from w3_cases import API, C, Side, delta, dig, fill, mask

STATE = {
    "suppliers": """SELECT name, email, phone, whatsapp, lead_time_days, lead_time_std, review_period_days,
                           payment_terms, payment_terms_days, notes, active, lead_time_set_by, erp_code,
                           min_order_value, min_order_units, shipment_capacity_m3, shipment_capacity_kg,
                           shipment_cost
                      FROM suppliers WHERE tenant_id = %s ORDER BY name""",
    "sku_suppliers": """SELECT ss.sku, s.name, ss.is_primary, ss.unit_cost, ss.currency, ss.moq,
                               ss.lead_time_days, ss.notes
                          FROM sku_suppliers ss JOIN suppliers s ON s.id = ss.supplier_id
                         WHERE ss.tenant_id = %s ORDER BY ss.sku, s.name""",
    "price_breaks": """SELECT s.name, pb.sku, pb.min_qty, pb.unit_price, pb.notes
                         FROM supplier_price_breaks pb JOIN suppliers s ON s.id = pb.supplier_id
                        WHERE pb.tenant_id = %s ORDER BY s.name, pb.sku, pb.min_qty""",
    "lanes": """SELECT from_warehouse, to_warehouse, lead_time_days, cost_per_unit, fixed_cost
                  FROM transfer_lanes WHERE tenant_id = %s ORDER BY from_warehouse, to_warehouse""",
    "warehouses2": """SELECT name, is_default, demand_share FROM warehouses WHERE tenant_id = %s ORDER BY name""",
    "activity": w.STATE_QUERIES["activity"],
    "audit": """SELECT action, resource, user_id, context, status FROM activity_logs
                 WHERE tenant_id = %s AND action LIKE 'audit.%%' ORDER BY created_at, action""",
}


def capture(db, side: Side) -> dict:
    cur = db.cursor()
    out = {}
    for name, sql in STATE.items():
        cur.execute(sql, (side.fx.tenant_id,))
        out[name] = mask([list(r) for r in cur.fetchall()], side)
    return out


def seed(db, side: Side, foreign: bool = False) -> None:
    """Warehouses, a few stock rows, suppliers (one inactive, some with learned
    lead times), SKU links and price breaks: the same on every tenant."""
    w.seed_tenant(db, side)
    cur = db.cursor()
    tid = side.fx.tenant_id
    v = side.vars

    def sup(name, **kw):
        cols = {"name": name, **kw}
        cur.execute(f"INSERT INTO suppliers (tenant_id, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))}) "
                    "RETURNING id", (tid, *cols.values()))
        return cur.fetchone()[0]

    v["sup_acme"] = sup("Acme", email="ventas@acme.com", phone="+50688887777", lead_time_days=10,
                        lead_time_set_by="user", payment_terms="30 dias", payment_terms_days=30,
                        erp_code="E-1", notes="primero", min_order_value=100.0)
    v["sup_beta"] = sup("Beta")
    v["sup_gone"] = sup("Gamma", active=False, email="g@gamma.com")
    v["sup_delta"] = sup("Delta", lead_time_days=20, lead_time_set_by="user", review_period_days=7,
                         payment_terms="contado", payment_terms_days=0)
    v["sup_eps"] = sup("Epsilon")
    v["sup_zero"] = sup("Zeta")
    v["sup_few"] = sup("Eta")
    v["sup_busy"] = sup("Theta")
    # Learned lead times: Epsilon 4 usable, Zeta 3 same-day (unusable), Eta 2 (too few).
    w.seed_po(db, side, 3001, received=True, destination="principal",
              lines=[("A1", "principal", 1, "approved", "Epsilon")],
              observations=[("Epsilon", 4.0), ("epsilon", 6.0), ("Epsilon", 8.0), ("Epsilon", 13.0),
                            ("Zeta", 0.0), ("Zeta", 0.0), ("Zeta", 0.0), ("Eta", 5.0), ("Eta", 6.0)])
    for sku, sid, primary, cost, moq, lead in (
        ("A1", v["sup_acme"], True, 2.0, 6, None), ("A1", v["sup_beta"], False, 2.4, 12, 9),
        ("A2", v["sup_beta"], True, 3.0, 1, None), ("A2", v["sup_gone"], False, 1.0, 1, None),
    ):
        cur.execute("""INSERT INTO sku_suppliers (tenant_id, sku, supplier_id, is_primary, unit_cost, moq, lead_time_days)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""", (tid, sku, sid, primary, cost, moq, lead))
    for sku, qty, price in (("A1", 10, 2.0), ("A1", 50, 1.8), ("A2", 5, 2.9)):
        cur.execute("""INSERT INTO supplier_price_breaks (tenant_id, supplier_id, sku, min_qty, unit_price)
                       VALUES (%s, %s, %s, %s, %s) RETURNING id""", (tid, v["sup_acme"], sku, qty, price))
        v.setdefault("pb_" + sku + str(qty), cur.fetchone()[0])
    cur.execute("INSERT INTO transfer_lanes (tenant_id, from_warehouse, to_warehouse, lead_time_days, cost_per_unit, "
                "fixed_cost) VALUES (%s, 'principal', 'Norte', 3, 0.5, 10), (%s, 'Norte', 'Sur', 2, 0, 0)",
                (tid, tid))


def supplier_cases() -> list[C]:
    cs: list[C] = []
    add = cs.append
    I = f"{API}/inventory"
    SUP = f"{I}/suppliers"

    r = "GET /inventory/suppliers"
    add(C("suppliers list", "GET", SUP, route=r))
    add(C("suppliers list viewer", "GET", SUP, who="viewer", route=r))
    add(C("suppliers list read key", "GET", SUP, who="key_read", route=r))
    add(C("suppliers list no auth", "GET", SUP, who="none", route=r))

    r = "GET /inventory/suppliers/page"
    P = f"{SUP}/page"
    add(C("suppliers page default", "GET", P, route=r))
    add(C("suppliers page limit offset", "GET", f"{P}?limit=2&offset=1", route=r))
    add(C("suppliers page past the end", "GET", f"{P}?offset=500", route=r))
    add(C("suppliers page q name", "GET", f"{P}?q=ACM", route=r))
    add(C("suppliers page q email", "GET", f"{P}?q=acme.com", route=r))
    add(C("suppliers page q phone", "GET", f"{P}?q=8888", route=r))
    add(C("suppliers page q wildcard", "GET", f"{P}?q=%25", route=r))
    add(C("suppliers page q blank", "GET", f"{P}?q=%20%20", route=r))
    add(C("suppliers page q inactive is hidden", "GET", f"{P}?q=gamma", route=r))
    add(C("suppliers page limit 0", "GET", f"{P}?limit=0", route=r))
    add(C("suppliers page limit 201", "GET", f"{P}?limit=201", route=r))
    add(C("suppliers page offset negative text", "GET", f"{P}?limit=abc&offset=-1", route=r))
    add(C("suppliers page q too long", "GET", f"{P}?q={'x' * 101}", route=r))
    add(C("suppliers page viewer", "GET", P, who="viewer", route=r))
    add(C("suppliers page no auth", "GET", P, who="none", route=r))

    r = "POST /inventory/suppliers"
    add(C("supplier create minimal", "POST", SUP, who="analyst", body={"name": "Nuevo"}, route=r,
          save={"new1": "data.id"}))
    add(C("supplier create full", "POST", SUP, route=r, save={"new2": "data.id"}, body={
        "name": "Completo", "email": " compras@x.co ", "phone": "00506 8888-7777", "whatsapp": "+50688887777",
        "lead_time_days": 12, "lead_time_std": 4, "review_period_days": 14, "payment_terms": "45 dias",
        "notes": "n", "erp_code": "  E-9  ", "min_order_value": 50, "min_order_units": 10,
        "shipment_capacity_m3": 2.5, "shipment_capacity_kg": 100, "shipment_cost": 15.5}))
    add(C("supplier create terms parsed to days", "POST", SUP, route=r, body={"name": "Quince", "payment_terms": "quincenal"}))
    add(C("supplier create explicit days beat the text", "POST", SUP, route=r,
          body={"name": "Explicito", "payment_terms": "30 dias", "payment_terms_days": 7}))
    add(C("supplier create terms with no number", "POST", SUP, route=r,
          body={"name": "SinNumero", "payment_terms": "a convenir"}))
    add(C("supplier create immediate terms", "POST", SUP, route=r,
          body={"name": "Contado", "payment_terms": "Pago de contado"}))
    add(C("supplier create blank contact is null", "POST", SUP, route=r,
          body={"name": "Vacio", "email": "  ", "phone": "", "whatsapp": " ( ) "}))
    add(C("supplier create name taken", "POST", SUP, route=r, body={"name": "acme"}))
    add(C("supplier create name taken with spaces", "POST", SUP, route=r, body={"name": "  ACME  "}))
    add(C("supplier create name taken by deactivated", "POST", SUP, route=r, body={"name": "GAMMA"}))
    add(C("supplier create empty name", "POST", SUP, route=r, body={"name": ""}))
    add(C("supplier create missing name", "POST", SUP, route=r, body={}))
    add(C("supplier create body is a list", "POST", SUP, route=r, body=[1]))
    add(C("supplier create bad email", "POST", SUP, route=r, body={"name": "E1", "email": "no-at-sign"}))
    add(C("supplier create bad email two dots", "POST", SUP, route=r, body={"name": "E2", "email": "a@b..co"}))
    add(C("supplier create bad phone letters", "POST", SUP, route=r, body={"name": "P1", "phone": "abc"}))
    add(C("supplier create bad whatsapp intl", "POST", SUP, route=r, body={"name": "P2", "whatsapp": "+0123456789"}))
    add(C("supplier create local phone", "POST", SUP, route=r, body={"name": "P3", "phone": "8888-7777"}))
    add(C("supplier create bad lead time", "POST", SUP, route=r, body={"name": "L1", "lead_time_days": 0}))
    add(C("supplier create lead time too long", "POST", SUP, route=r, body={"name": "L2", "lead_time_days": 366}))
    add(C("supplier create lead time float", "POST", SUP, route=r, body={"name": "L3", "lead_time_days": 5.5}))
    add(C("supplier create lead std null", "POST", SUP, route=r, body={"name": "L4", "lead_time_std": None}))
    add(C("supplier create std too big", "POST", SUP, route=r, body={"name": "L5", "lead_time_std": 61}))
    add(C("supplier create review period", "POST", SUP, route=r, body={"name": "L6", "review_period_days": -1}))
    add(C("supplier create erp code too long", "POST", SUP, route=r, body={"name": "L7", "erp_code": "x" * 65}))
    add(C("supplier create negative constraint", "POST", SUP, route=r, body={"name": "M1", "min_order_value": -1}))
    add(C("supplier create constraint too big", "POST", SUP, route=r, body={"name": "M2", "shipment_cost": 2e9}))
    add(C("supplier create text constraint", "POST", SUP, route=r, body={"name": "M3", "min_order_units": "abc"}))
    add(C("supplier create types", "POST", SUP, route=r, body={"name": 5, "notes": [1], "payment_terms": 3}))
    add(C("supplier create unknown field ignored", "POST", SUP, route=r, body={"name": "Extra", "bogus": 1}))
    add(C("supplier create invalid json", "POST", SUP, route=r, raw=b"{nope", vol={"ctx", "loc"}))
    add(C("supplier create viewer denied", "POST", SUP, who="viewer", body={"name": "V1"}, route=r))
    add(C("supplier create no auth", "POST", SUP, who="none", body={"name": "V2"}, route=r))
    add(C("supplier create read key refused", "POST", SUP, who="key_read", body={"name": "V3"}, route=r))
    add(C("supplier create write key", "POST", SUP, who="key_write", body={"name": "KeyMade"}, route=r))

    r = "PATCH /inventory/suppliers/{id}"
    U = f"{SUP}/{{sup_acme}}"
    add(C("supplier patch name and contact", "PATCH", U, who="analyst", route=r,
          body={"name": "Acme SA", "email": "nuevo@acme.com", "phone": "+50622223333"}))
    add(C("supplier patch lead time declares it", "PATCH", f"{SUP}/{{sup_beta}}", route=r, body={"lead_time_days": 8}))
    add(C("supplier patch lead time null undoes a declared one", "PATCH", f"{SUP}/{{sup_delta}}", route=r,
          body={"lead_time_days": None}))
    add(C("supplier patch lead time null on an undeclared one", "PATCH", f"{SUP}/{{sup_eps}}", route=r,
          body={"lead_time_days": None}))
    add(C("supplier patch email null empties it", "PATCH", U, route=r, body={"email": None}))
    add(C("supplier patch blank email empties it", "PATCH", f"{SUP}/{{sup_delta}}", route=r, body={"email": "   "}))
    add(C("supplier patch notes and erp code null", "PATCH", U, route=r, body={"notes": None, "erp_code": None}))
    add(C("supplier patch erp code blank", "PATCH", f"{SUP}/{{sup_beta}}", route=r, body={"erp_code": "   "}))
    add(C("supplier patch terms re-derive the days", "PATCH", f"{SUP}/{{sup_beta}}", route=r,
          body={"payment_terms": "2 meses"}))
    add(C("supplier patch terms null clears the days", "PATCH", f"{SUP}/{{sup_delta}}", route=r,
          body={"payment_terms": None}))
    add(C("supplier patch terms with explicit days", "PATCH", f"{SUP}/{{sup_eps}}", route=r,
          body={"payment_terms": "30 dias", "payment_terms_days": 5}))
    add(C("supplier patch days null with terms", "PATCH", f"{SUP}/{{sup_zero}}", route=r,
          body={"payment_terms": "45 dias", "payment_terms_days": None}))
    add(C("supplier patch non clearable nulls are dropped", "PATCH", f"{SUP}/{{sup_few}}", route=r,
          body={"name": None, "lead_time_std": None, "review_period_days": None, "min_order_value": None}))
    add(C("supplier patch constraints", "PATCH", f"{SUP}/{{sup_few}}", route=r,
          body={"min_order_value": 10, "shipment_capacity_kg": 0, "lead_time_std": 5, "review_period_days": 3}))
    add(C("supplier patch empty body returns the row", "PATCH", f"{SUP}/{{sup_busy}}", route=r, body={}))
    add(C("supplier patch only unknown fields", "PATCH", f"{SUP}/{{sup_busy}}", route=r, body={"bogus": 1}))
    add(C("supplier patch same name keeps it", "PATCH", f"{SUP}/{{sup_busy}}", route=r, body={"name": "THETA"}))
    add(C("supplier patch rename to a taken name", "PATCH", f"{SUP}/{{sup_busy}}", route=r, body={"name": "beta"}))
    add(C("supplier patch rename to a deactivated name", "PATCH", f"{SUP}/{{sup_busy}}", route=r, body={"name": "gamma"}))
    add(C("supplier patch empty name", "PATCH", f"{SUP}/{{sup_busy}}", route=r, body={"name": ""}))
    add(C("supplier patch bad email", "PATCH", U, route=r, body={"email": "x"}))
    add(C("supplier patch bad phone", "PATCH", U, route=r, body={"whatsapp": "12"}))
    add(C("supplier patch lead time bounds", "PATCH", U, route=r, body={"lead_time_days": 0, "lead_time_std": 99}))
    add(C("supplier patch types", "PATCH", U, route=r, body={"notes": 5, "name": [1]}))
    add(C("supplier patch inactive", "PATCH", f"{SUP}/{{sup_gone}}", route=r, body={"notes": "x"}))
    add(C("supplier patch empty body on inactive", "PATCH", f"{SUP}/{{sup_gone}}", route=r, body={}))
    add(C("supplier patch not found", "PATCH", f"{SUP}/nope", route=r, body={"notes": "x"}))
    add(C("supplier patch foreign", "PATCH", f"{SUP}/{{foreign_sup}}", route=r, body={"notes": "x"}))
    add(C("supplier patch viewer denied", "PATCH", U, who="viewer", route=r, body={"notes": "v"}))
    add(C("supplier patch no auth", "PATCH", U, who="none", route=r, body={"notes": "v"}))
    add(C("supplier patch read key refused", "PATCH", U, who="key_read", route=r, body={"notes": "v"}))
    add(C("supplier patch write key", "PATCH", U, who="key_write", route=r, body={"notes": "by key"}))
    add(C("supplier patch the literal page route", "PATCH", f"{SUP}/page", route=r, body={"notes": "x"}))
    add(C("supplier patch invalid json", "PATCH", U, route=r, raw=b"[oops", vol={"ctx", "loc"}))

    r = "DELETE /inventory/suppliers/{id}"
    add(C("supplier delete viewer denied", "DELETE", f"{SUP}/{{sup_few}}", who="viewer", route=r))
    add(C("supplier delete no auth", "DELETE", f"{SUP}/{{sup_few}}", who="none", route=r))
    add(C("supplier delete read key refused", "DELETE", f"{SUP}/{{sup_few}}", who="key_read", route=r))
    add(C("supplier delete foreign", "DELETE", f"{SUP}/{{foreign_sup}}", route=r))
    add(C("supplier delete not found", "DELETE", f"{SUP}/nope", route=r))
    add(C("supplier delete the literal page route", "DELETE", f"{SUP}/page", route=r))
    add(C("supplier delete", "DELETE", f"{SUP}/{{sup_few}}", who="analyst", route=r))
    add(C("supplier delete again", "DELETE", f"{SUP}/{{sup_few}}", route=r))
    add(C("supplier delete with write key", "DELETE", f"{SUP}/{{sup_zero}}", who="key_write", route=r))
    add(C("supplier list after deletes", "GET", SUP, route="GET /inventory/suppliers"))
    add(C("supplier create name taken by the one just deactivated", "POST", SUP, route="POST /inventory/suppliers",
          body={"name": "eta"}))

    r = "POST /inventory/suppliers/{id}/reactivate"
    add(C("reactivate viewer denied", "POST", f"{SUP}/{{sup_few}}/reactivate", who="viewer", route=r))
    add(C("reactivate no auth", "POST", f"{SUP}/{{sup_few}}/reactivate", who="none", route=r))
    add(C("reactivate read key refused", "POST", f"{SUP}/{{sup_few}}/reactivate", who="key_read", route=r))
    add(C("reactivate not found", "POST", f"{SUP}/nope/reactivate", route=r))
    add(C("reactivate foreign", "POST", f"{SUP}/{{foreign_sup}}/reactivate", route=r))
    add(C("reactivate", "POST", f"{SUP}/{{sup_few}}/reactivate", who="analyst", route=r))
    add(C("reactivate an active one", "POST", f"{SUP}/{{sup_few}}/reactivate", route=r))
    add(C("reactivate the seeded inactive one", "POST", f"{SUP}/{{sup_gone}}/reactivate", who="key_write", route=r))

    # ── SKU links ───────────────────────────────────────────────────────────
    K = f"{I}/stock"
    r = "GET /inventory/stock/{sku}/suppliers"
    add(C("sku suppliers", "GET", f"{K}/A1/suppliers", route=r))
    add(C("sku suppliers hides inactive", "GET", f"{K}/A2/suppliers", route=r))
    add(C("sku suppliers none", "GET", f"{K}/B1/suppliers", route=r))
    add(C("sku suppliers unknown sku", "GET", f"{K}/NOPE/suppliers", route=r))
    add(C("sku suppliers with space", "GET", f"{K}/X%201/suppliers", route=r))
    add(C("sku suppliers viewer", "GET", f"{K}/A1/suppliers", who="viewer", route=r))
    add(C("sku suppliers no auth", "GET", f"{K}/A1/suppliers", who="none", route=r))
    add(C("sku suppliers read key", "GET", f"{K}/A1/suppliers", who="key_read", route=r))

    r = "PUT /inventory/stock/{sku}/suppliers/{supplier_id}"
    L = lambda sku, sup: f"{K}/{sku}/suppliers/{{{sup}}}"  # noqa: E731
    add(C("link default is primary", "PUT", L("B1", "sup_acme"), who="analyst", body={}, route=r))
    add(C("link second primary demotes the first", "PUT", L("B1", "sup_beta"), body={"unit_cost": 5, "moq": 3}, route=r))
    add(C("link not primary", "PUT", L("B1", "sup_delta"), route=r,
          body={"is_primary": False, "unit_cost": 4.5, "lead_time_days": 7, "notes": "alt"}))
    add(C("link update keeps unsent fields", "PUT", L("B1", "sup_delta"), route=r, body={"is_primary": False}))
    add(C("link no body", "PUT", L("B1", "sup_eps"), route=r))
    add(C("link currency foreign", "PUT", L("A1", "sup_beta"), route=r, body={"is_primary": False, "currency": " usd "}))
    add(C("link currency own is stored as null", "PUT", L("A1", "sup_beta"), route=r,
          body={"is_primary": False, "currency": "crc"}))
    add(C("link currency blank", "PUT", L("A1", "sup_beta"), route=r, body={"is_primary": False, "currency": " "}))
    add(C("link currency unsupported", "PUT", L("A1", "sup_beta"), route=r, body={"currency": "zzz"}))
    add(C("link currency too long", "PUT", L("A1", "sup_beta"), route=r, body={"currency": "x" * 9}))
    add(C("link moq below one", "PUT", L("B1", "sup_beta"), route=r, body={"moq": 0.5}))
    add(C("link lead time bounds", "PUT", L("B1", "sup_beta"), route=r, body={"lead_time_days": 0}))
    add(C("link is_primary null", "PUT", L("B1", "sup_beta"), route=r, body={"is_primary": None}))
    add(C("link types", "PUT", L("B1", "sup_beta"), route=r, body={"unit_cost": "x", "notes": 5, "moq": "y"}))
    add(C("link unit cost may be negative", "PUT", L("B1", "sup_beta"), route=r, body={"unit_cost": -2}))
    add(C("link inactive supplier", "PUT", L("B1", "sup_gone"), route=r, body={}))
    add(C("link unknown supplier", "PUT", L("B1", "nope"), route=r, body={}))
    add(C("link foreign supplier", "PUT", f"{K}/B1/suppliers/{{foreign_sup}}", route=r, body={}))
    add(C("link a sku with no stock row", "PUT", L("NOPE", "sup_beta"), route=r, body={"unit_cost": 1}))
    add(C("link viewer denied", "PUT", L("B1", "sup_beta"), who="viewer", route=r, body={}))
    add(C("link no auth", "PUT", L("B1", "sup_beta"), who="none", route=r, body={}))
    add(C("link read key refused", "PUT", L("B1", "sup_beta"), who="key_read", route=r, body={}))
    add(C("link write key", "PUT", L("P-001", "sup_beta"), who="key_write", route=r, body={"unit_cost": 1.5}))
    add(C("sku suppliers after the links", "GET", f"{K}/B1/suppliers", route="GET /inventory/stock/{sku}/suppliers"))

    r = "DELETE /inventory/stock/{sku}/suppliers/{supplier_id}"
    add(C("unlink viewer denied", "DELETE", L("B1", "sup_delta"), who="viewer", route=r))
    add(C("unlink no auth", "DELETE", L("B1", "sup_delta"), who="none", route=r))
    add(C("unlink read key refused", "DELETE", L("B1", "sup_delta"), who="key_read", route=r))
    add(C("unlink", "DELETE", L("B1", "sup_delta"), who="analyst", route=r))
    add(C("unlink again", "DELETE", L("B1", "sup_delta"), route=r))
    add(C("unlink unknown supplier", "DELETE", L("B1", "nope"), route=r))
    add(C("unlink foreign supplier", "DELETE", f"{K}/A1/suppliers/{{foreign_sup}}", route=r))
    add(C("unlink with write key", "DELETE", L("B1", "sup_eps"), who="key_write", route=r))

    # ── price breaks ────────────────────────────────────────────────────────
    PB = f"{I}/price-breaks"
    r = "GET /inventory/price-breaks"
    add(C("price breaks list", "GET", PB, route=r))
    add(C("price breaks by supplier", "GET", f"{PB}?supplier_id={{sup_acme}}", route=r))
    add(C("price breaks by sku", "GET", f"{PB}?sku=A1", route=r))
    add(C("price breaks by both", "GET", f"{PB}?supplier_id={{sup_acme}}&sku=A2", route=r))
    add(C("price breaks empty filters", "GET", f"{PB}?supplier_id=&sku=", route=r))
    add(C("price breaks foreign supplier", "GET", f"{PB}?supplier_id={{foreign_sup}}", route=r))
    add(C("price breaks viewer", "GET", PB, who="viewer", route=r))
    add(C("price breaks read key", "GET", PB, who="key_read", route=r))
    add(C("price breaks no auth", "GET", PB, who="none", route=r))

    r = "POST /inventory/suppliers/{id}/price-breaks"
    Q = f"{SUP}/{{sup_acme}}/price-breaks"
    add(C("price break create", "POST", Q, who="analyst", route=r,
          body={"sku": "A1", "min_qty": 100, "unit_price": 1.5, "notes": "volume"}))
    add(C("price break overwrites the same rung", "POST", Q, route=r,
          body={"sku": "A1", "min_qty": 100, "unit_price": 1.4}))
    add(C("price break zero price", "POST", Q, route=r, body={"sku": "A2", "min_qty": 1, "unit_price": 0}))
    add(C("price break for a sku with no stock", "POST", Q, route=r, body={"sku": "NOPE", "min_qty": 1, "unit_price": 1}))
    add(C("price break min_qty zero", "POST", Q, route=r, body={"sku": "A1", "min_qty": 0, "unit_price": 1}))
    add(C("price break negative price", "POST", Q, route=r, body={"sku": "A1", "min_qty": 1, "unit_price": -1}))
    add(C("price break empty sku", "POST", Q, route=r, body={"sku": "", "min_qty": 1, "unit_price": 1}))
    add(C("price break missing fields", "POST", Q, route=r, body={}))
    add(C("price break text numbers", "POST", Q, route=r, body={"sku": "A1", "min_qty": "abc", "unit_price": [1]}))
    add(C("price break numeric strings", "POST", Q, route=r, body={"sku": "A1", "min_qty": "7", "unit_price": "1.1"}))
    add(C("price break inactive supplier", "POST", f"{SUP}/{{sup_gone}}/price-breaks", route=r,
          body={"sku": "A1", "min_qty": 1, "unit_price": 1}))
    add(C("price break unknown supplier", "POST", f"{SUP}/nope/price-breaks", route=r,
          body={"sku": "A1", "min_qty": 1, "unit_price": 1}))
    add(C("price break foreign supplier", "POST", f"{SUP}/{{foreign_sup}}/price-breaks", route=r,
          body={"sku": "A1", "min_qty": 1, "unit_price": 1}))
    add(C("price break viewer denied", "POST", Q, who="viewer", route=r, body={"sku": "A1", "min_qty": 1, "unit_price": 1}))
    add(C("price break no auth", "POST", Q, who="none", route=r, body={"sku": "A1", "min_qty": 1, "unit_price": 1}))
    add(C("price break read key refused", "POST", Q, who="key_read", route=r,
          body={"sku": "A1", "min_qty": 1, "unit_price": 1}))
    add(C("price break write key", "POST", Q, who="key_write", route=r, body={"sku": "A1", "min_qty": 3, "unit_price": 2.2}))

    r = "DELETE /inventory/price-breaks/{id}"
    add(C("price break delete viewer denied", "DELETE", f"{PB}/{{pb_A110}}", who="viewer", route=r))
    add(C("price break delete no auth", "DELETE", f"{PB}/{{pb_A110}}", who="none", route=r))
    add(C("price break delete read key refused", "DELETE", f"{PB}/{{pb_A110}}", who="key_read", route=r))
    add(C("price break delete foreign", "DELETE", f"{PB}/{{foreign_pb}}", route=r))
    add(C("price break delete not found", "DELETE", f"{PB}/nope", route=r))
    add(C("price break delete the evaluate literal", "DELETE", f"{PB}/evaluate", route=r))
    add(C("price break delete", "DELETE", f"{PB}/{{pb_A110}}", who="analyst", route=r))
    add(C("price break delete again", "DELETE", f"{PB}/{{pb_A110}}", route=r))
    add(C("price break delete with write key", "DELETE", f"{PB}/{{pb_A150}}", who="key_write", route=r))
    add(C("price breaks at the end", "GET", PB, route="GET /inventory/price-breaks"))
    return cs


def warehouse_cases() -> list[C]:
    cs: list[C] = []
    add = cs.append
    W = f"{API}/inventory/warehouses"
    LN = f"{W}/lanes"

    r = "GET /inventory/warehouses"
    add(C("warehouses list", "GET", W, route=r))
    add(C("warehouses list viewer", "GET", W, who="viewer", route=r))
    add(C("warehouses list read key", "GET", W, who="key_read", route=r))
    add(C("warehouses list no auth", "GET", W, who="none", route=r))
    add(C("warehouses list scoped Norte", "GET", W, who="analyst", scope=["Norte"], route=r))
    add(C("warehouses list scoped nothing", "GET", W, who="analyst", scope=[], route=r))

    r = "POST /inventory/warehouses"
    add(C("warehouse create", "POST", W, who="analyst", body={"name": "Este"}, route=r))
    add(C("warehouse create trims and keeps the case", "POST", W, body={"name": "  Oeste Alto  "}, route=r))
    add(C("warehouse create case variant is the existing one", "POST", W, body={"name": "norte"}, route=r))
    add(C("warehouse create existing ignores is_default", "POST", W, body={"name": "Sur", "is_default": True}, route=r))
    add(C("warehouse create invisible characters are stripped", "POST", W,
          body={"name": "Cen​tro‮"}, route=r))
    add(C("warehouse create only invisible characters", "POST", W, body={"name": "​​"}, route=r))
    add(C("warehouse create default flag", "POST", W, body={"name": "Nueva", "is_default": True}, route=r))
    add(C("warehouse create blank name", "POST", W, body={"name": "   "}, route=r))
    add(C("warehouse create empty name", "POST", W, body={"name": ""}, route=r))
    add(C("warehouse create missing name", "POST", W, body={}, route=r))
    add(C("warehouse create types", "POST", W, body={"name": 3, "is_default": "maybe"}, route=r))
    add(C("warehouse create is_default text true", "POST", W, body={"name": "TextoTrue", "is_default": "yes"}, route=r))
    add(C("warehouse create invalid json", "POST", W, raw=b"{", route=r, vol={"ctx", "loc"}))
    add(C("warehouse create viewer denied", "POST", W, who="viewer", body={"name": "V"}, route=r))
    add(C("warehouse create no auth", "POST", W, who="none", body={"name": "V"}, route=r))
    add(C("warehouse create read key refused", "POST", W, who="key_read", body={"name": "V"}, route=r))
    add(C("warehouse create write key", "POST", W, who="key_write", body={"name": "ConLlave"}, route=r))
    add(C("warehouse create scoped analyst refused", "POST", W, who="analyst", scope=["Norte"], body={"name": "X"}, route=r))

    r = "PATCH /inventory/warehouses/{name}"
    add(C("warehouse share set", "PATCH", f"{W}/Norte", who="analyst", body={"demand_share": 40}, route=r))
    add(C("warehouse share second", "PATCH", f"{W}/Sur", body={"demand_share": 12.5}, route=r))
    add(C("warehouse share clear with null", "PATCH", f"{W}/Norte", body={"demand_share": None}, route=r))
    add(C("warehouse share empty body clears", "PATCH", f"{W}/Sur", body={}, route=r))
    add(C("warehouse share hundred", "PATCH", f"{W}/principal", body={"demand_share": 100}, route=r))
    add(C("warehouse share numeric string", "PATCH", f"{W}/principal", body={"demand_share": "7"}, route=r))
    add(C("warehouse share name with a space", "PATCH", f"{W}/Oeste%20Alto", body={"demand_share": 1}, route=r))
    add(C("warehouse share above 100", "PATCH", f"{W}/Norte", body={"demand_share": 101}, route=r))
    add(C("warehouse share negative", "PATCH", f"{W}/Norte", body={"demand_share": -0.5}, route=r))
    add(C("warehouse share text", "PATCH", f"{W}/Norte", body={"demand_share": "lots"}, route=r))
    add(C("warehouse share list", "PATCH", f"{W}/Norte", body={"demand_share": [1]}, route=r))
    add(C("warehouse share unknown", "PATCH", f"{W}/Nowhere", body={"demand_share": 5}, route=r))
    add(C("warehouse share name is exact", "PATCH", f"{W}/norte", body={"demand_share": 5}, route=r))
    add(C("warehouse share the lanes literal", "PATCH", LN, body={"demand_share": 5}, route=r))
    add(C("warehouse share viewer denied", "PATCH", f"{W}/Norte", who="viewer", body={"demand_share": 5}, route=r))
    add(C("warehouse share no auth", "PATCH", f"{W}/Norte", who="none", body={"demand_share": 5}, route=r))
    add(C("warehouse share read key refused", "PATCH", f"{W}/Norte", who="key_read", body={"demand_share": 5}, route=r))
    add(C("warehouse share write key", "PATCH", f"{W}/Norte", who="key_write", body={"demand_share": 9}, route=r))
    add(C("warehouse share scoped analyst refused", "PATCH", f"{W}/Norte", who="analyst", scope=["Norte"],
          body={"demand_share": 5}, route=r))

    r = "PUT /inventory/warehouses/{name}/legal-entity"
    E = f"{W}/Norte/legal-entity"
    add(C("legal entity set", "PUT", E, body={"legal_entity": "  Acme   SA  "}, route=r))
    add(C("legal entity set on another", "PUT", f"{W}/Sur/legal-entity", body={"legal_entity": "Beta"}, route=r))
    add(C("legal entity clear with blank", "PUT", E, body={"legal_entity": "   "}, route=r))
    add(C("legal entity clear with null", "PUT", f"{W}/Sur/legal-entity", body={"legal_entity": None}, route=r))
    add(C("legal entity empty body", "PUT", E, body={}, route=r))
    add(C("legal entity too long after collapsing", "PUT", E, body={"legal_entity": "x" * 121}, route=r))
    add(C("legal entity exactly the maximum", "PUT", E, body={"legal_entity": "y" * 120}, route=r))
    add(C("legal entity too long for the field", "PUT", E, body={"legal_entity": "z" * 241}, route=r))
    add(C("legal entity type", "PUT", E, body={"legal_entity": 5}, route=r))
    add(C("legal entity unknown warehouse", "PUT", f"{W}/Nowhere/legal-entity", body={"legal_entity": "A"}, route=r))
    add(C("legal entity analyst denied", "PUT", E, who="analyst", body={"legal_entity": "A"}, route=r))
    add(C("legal entity viewer denied", "PUT", E, who="viewer", body={"legal_entity": "A"}, route=r))
    add(C("legal entity no auth", "PUT", E, who="none", body={"legal_entity": "A"}, route=r))
    add(C("legal entity write key denied", "PUT", E, who="key_write", body={"legal_entity": "A"}, route=r))
    add(C("legal entity read key refused", "PUT", E, who="key_read", body={"legal_entity": "A"}, route=r))

    r = "GET /inventory/warehouses/lanes"
    add(C("lanes list", "GET", LN, route=r))
    add(C("lanes list viewer", "GET", LN, who="viewer", route=r))
    add(C("lanes list read key", "GET", LN, who="key_read", route=r))
    add(C("lanes list no auth", "GET", LN, who="none", route=r))
    add(C("lanes list scoped Sur sees lanes touching it", "GET", LN, who="analyst", scope=["Sur"], route=r))
    add(C("lanes list scoped principal", "GET", LN, who="analyst", scope=["principal"], route=r))
    add(C("lanes list scoped nothing", "GET", LN, who="analyst", scope=[], route=r))

    r = "PUT /inventory/warehouses/lanes"

    def lane(frm, to, days, **kw):
        return {"from_warehouse": frm, "to_warehouse": to, "lead_time_days": days, **kw}

    add(C("lane create", "PUT", LN, who="analyst", body=lane("Sur", "principal", 5, cost_per_unit=0.25, fixed_cost=12), route=r))
    add(C("lane update", "PUT", LN, body=lane("principal", "Norte", 4), route=r))
    add(C("lane canonical case", "PUT", LN, body=lane(" norte ", "SUR", 0, cost_per_unit=1, fixed_cost=0), route=r))
    add(C("lane same warehouse", "PUT", LN, body=lane("Norte", "norte", 1), route=r))
    add(C("lane unknown origin", "PUT", LN, body=lane("Nowhere", "Norte", 1), route=r))
    add(C("lane unknown destination", "PUT", LN, body=lane("Norte", "Nowhere", 1), route=r))
    add(C("lane negative lead time", "PUT", LN, body=lane("Sur", "Norte", -1), route=r))
    add(C("lane lead time above 365", "PUT", LN, body=lane("Sur", "Norte", 366), route=r))
    add(C("lane lead time float", "PUT", LN, body=lane("Sur", "Norte", 1.5), route=r))
    add(C("lane negative costs", "PUT", LN, body=lane("Sur", "Norte", 1, cost_per_unit=-1, fixed_cost=-2), route=r))
    add(C("lane empty names", "PUT", LN, body=lane("", "", 1), route=r))
    add(C("lane missing fields", "PUT", LN, body={}, route=r))
    add(C("lane types", "PUT", LN, body={"from_warehouse": 1, "to_warehouse": [], "lead_time_days": "x", "cost_per_unit": "y"}, route=r))
    add(C("lane viewer denied", "PUT", LN, who="viewer", body=lane("Sur", "Norte", 1), route=r))
    add(C("lane no auth", "PUT", LN, who="none", body=lane("Sur", "Norte", 1), route=r))
    add(C("lane read key refused", "PUT", LN, who="key_read", body=lane("Sur", "Norte", 1), route=r))
    add(C("lane write key", "PUT", LN, who="key_write", body=lane("Sur", "Norte", 6), route=r))
    add(C("lane scoped analyst refused", "PUT", LN, who="analyst", scope=["Norte"], body=lane("Sur", "Norte", 1), route=r))

    r = "DELETE /inventory/warehouses/lanes"
    q = "?from_warehouse=Sur&to_warehouse=Norte"
    add(C("lane delete viewer denied", "DELETE", LN + q, who="viewer", route=r))
    add(C("lane delete no auth", "DELETE", LN + q, who="none", route=r))
    add(C("lane delete read key refused", "DELETE", LN + q, who="key_read", route=r))
    add(C("lane delete scoped analyst refused", "DELETE", LN + q, who="analyst", scope=["Norte"], route=r))
    add(C("lane delete names are exact", "DELETE", f"{LN}?from_warehouse=sur&to_warehouse=norte", route=r))
    add(C("lane delete missing query", "DELETE", LN, route=r))
    add(C("lane delete empty query", "DELETE", f"{LN}?from_warehouse=&to_warehouse=Norte", route=r))
    add(C("lane delete", "DELETE", LN + q, who="analyst", route=r))
    add(C("lane delete again", "DELETE", LN + q, route=r))
    add(C("lane delete with write key", "DELETE", f"{LN}?from_warehouse=Norte&to_warehouse=Sur", who="key_write", route=r))
    add(C("lanes list at the end", "GET", LN, route="GET /inventory/warehouses/lanes"))
    add(C("warehouses list at the end", "GET", W, route="GET /inventory/warehouses"))
    return cs


def run(args, fx_a, db, h, group: str) -> list:
    secret = fx_a.secret
    fx_a = h.make_fixture(args.python, secret)
    fx_b = h.make_fixture(args.python, secret)
    fx_c = h.make_fixture(args.python, secret)
    print(f"tenants: python {fx_a.tenant_id}, rust {fx_b.tenant_id}, foreign {fx_c.tenant_id}")
    sides = {"py": Side("py", args.python, fx_a), "rs": Side("rs", args.rust, fx_b)}
    foreign = Side("fx", args.python, fx_c)
    results = []
    cases = {"suppliers": supplier_cases, "warehouses": warehouse_cases}[group]()
    try:
        for s in (*sides.values(), foreign):
            seed(db, s)
        cur = db.cursor()
        cur.execute("SELECT id FROM supplier_price_breaks WHERE tenant_id = %s LIMIT 1", (fx_c.tenant_id,))
        foreign_pb = cur.fetchone()[0]
        for s in sides.values():
            s.vars["foreign_sup"] = foreign.vars["sup_acme"]
            s.vars["foreign_pb"] = foreign_pb
        foreign_before = capture(db, foreign)

        def scope_of(side: Side, names: Optional[list]) -> None:
            ids = None if names is None else [side.wh[n] for n in names if n in side.wh]
            db.cursor().execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s",
                                (None if ids is None else json.dumps(ids), side.fx.analyst_id))

        for case in cases:
            if args.only and args.only not in case.name:
                continue
            out = {}
            for name, side in sides.items():
                token = h.auth_for(side.fx, case.who)
                if case.who.startswith("key_") and token is None:
                    out[name] = None
                    continue
                scope_of(side, case.scope)
                if case.prepare:
                    case.prepare(side, db)
                before = capture(db, side)
                r = h.http(side.base, case.method, fill(case.path, side), token=token,
                           body=fill(case.body, side), raw_body=case.raw, content_type=case.ctype)
                for var, path in case.save.items():
                    try:
                        side.vars[var] = dig(r.body, path)
                    except (KeyError, IndexError, TypeError):
                        pass
                after = capture(db, side)
                out[name] = (r, delta(before, after), mask(r.body, side))
                scope_of(side, None)
            if out["py"] is None or out["rs"] is None:
                results.append((h.Case(case.name, case.method, case.path, route=case.route), "SKIP",
                                ["no API key in this tenant"]))
                continue
            (rp, dp, bp), (rr, dr, br) = out["py"], out["rs"]
            problems = []
            if rp.status != rr.status:
                problems.append(f"status python={rp.status} rust={rr.status}")
            problems += h.diff(h.normalize(bp, case.vol), h.normalize(br, case.vol))
            for hd in ("www-authenticate", "retry-after"):
                if rp.headers.get(hd) != rr.headers.get(hd):
                    problems.append(f"header {hd}: python={rp.headers.get(hd)!r} rust={rr.headers.get(hd)!r}")
            if dp != dr:
                for table in sorted(set(dp) | set(dr)):
                    if dp.get(table) != dr.get(table):
                        problems.append(f"state {table}: python={json.dumps(dp.get(table))[:600]} "
                                        f"rust={json.dumps(dr.get(table))[:600]}")
            if args.dump:
                print(f"\n--- {case.name}\nPY {rp.status} {json.dumps(rp.body)[:1500]}"
                      f"\nRS {rr.status} {json.dumps(rr.body)[:1500]}\nSTATE PY {json.dumps(dp)[:800]}"
                      f"\nSTATE RS {json.dumps(dr)[:800]}")
            results.append((h.Case(case.name, case.method, case.path, route=case.route),
                            "FAIL" if problems else "PASS", problems))
        foreign_delta = delta(foreign_before, capture(db, foreign))
        results.append((h.Case("foreign tenant untouched", "-", "-", route="(tenant scope)"),
                        "FAIL" if foreign_delta else "PASS",
                        [f"another tenant's rows were written: {table}: {json.dumps(d)[:800]}"
                         for table, d in sorted(foreign_delta.items())]))
    finally:
        if not args.keep:
            for fx in (fx_a, fx_b, fx_c):
                h.erase_fixture(args.python, fx)
    return results
