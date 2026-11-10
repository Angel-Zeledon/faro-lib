"""The constrained purchase plan (GET /inventory/purchase-plan) and the fields
it reads: case packs and unit sizes on product rows, minimum orders and
containers on suppliers, price breaks and purchase budgets.

The Panel's status rows are stubbed so every quantity is hand-checkable; every
constraint itself is written through the real endpoints and read back by the
plan from the database. Every write asserts the row with a direct query, every
refusal asserts it unchanged.
"""
from __future__ import annotations

from datetime import date

import pytest

from backend.db.connection import query, query_one
from backend.inventory import purchase_plan_service as plan_svc
from backend.inventory import service as inv_svc
from tests.fixtures.planning_sessions import completed_session, tenant_of

BASE = "/api/v1/inventory"
PLAN = f"{BASE}/purchase-plan"


def _row(sku, signal, supplier, *, need=0.0, cost=10.0, d_day=1.0, lead=10, current=0.0,
         incoming=0.0, rop=None, moq=1.0, sale_price=None, category=None):
    """A status row shaped like `service._compute_inventory_status` returns it."""
    recommended = max(float(need), float(moq)) if signal in ("PEDIR_YA", "PEDIR_PRONTO") else 0.0
    return {
        "sku": sku, "display_name": sku, "signal": signal, "supplier": supplier,
        "supplier_id": None, "unit_cost": cost, "sale_price": sale_price, "moq": moq,
        "recommended_qty": recommended, "lead_time_days": lead, "current_stock": current,
        "incoming_qty": incoming, "reorder_point": rop, "category": category,
        "signal_thresholds": {"order_now_factor": 0.5, "overstock_factor": 3.0},
        "calc_explanation": {"daily_demand": d_day, "antes_moq": need},
    }


def _supplier(client, headers, **body):
    r = client.post(f"{BASE}/suppliers", json=body, headers=headers)
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def _stock(client, headers, sku, **body):
    r = client.put(f"{BASE}/stock/{sku}", json={"current_stock": 0, **body}, headers=headers)
    assert r.status_code == 200, r.text


@pytest.fixture
def world(client, test_tenant, analyst_headers, monkeypatch):
    """Two suppliers and four products, every constraint typed through the API.

      Andina (shipment 50, orders every 10 days):
        P1  PEDIR_YA      need 31 at 10, cases of 12 (stock row)
        P2  PEDIR_PRONTO  need 40 at 5, from 50 units on 4 (price break)
        P3  OK            reaches its reorder point (50) in 5 days at 2/day
      Norte (takes 100 units or more):
        P4  PEDIR_YA      need 60 at 2
    """
    tid = test_tenant["id"]
    andina = _supplier(client, analyst_headers, name="Andina", review_period_days=10,
                       shipment_cost=50)
    _supplier(client, analyst_headers, name="Norte", min_order_units=100)
    _stock(client, analyst_headers, "P1", case_pack=12)
    _stock(client, analyst_headers, "P2")
    _stock(client, analyst_headers, "P3")
    _stock(client, analyst_headers, "P4")
    r = client.post(f"{BASE}/suppliers/{andina['id']}/price-breaks",
                    json={"sku": "P2", "min_qty": 50, "unit_price": 4.0}, headers=analyst_headers)
    assert r.status_code == 201, r.text
    rows = [
        # max_qty = 2 x (10 + 30) - 5 = 75
        _row("P1", "PEDIR_YA", "Andina", need=30.2, cost=10.0, d_day=2.0, current=5.0),
        # max_qty = 4 x 40 - 30 = 130
        _row("P2", "PEDIR_PRONTO", "Andina", need=40, cost=5.0, d_day=4.0, current=30.0),
        # 60 on hand, reorder point 50, 2/day: 5 days away, inside the 10-day
        # review period. Brought forward: 50 + 2 x 10 - 60 = 10 units.
        _row("P3", "OK", "Andina", cost=3.0, d_day=2.0, current=60.0, rop=50.0),
        # max_qty = 5 x 40 - 10 = 190
        _row("P4", "PEDIR_YA", "Norte", need=60, cost=2.0, d_day=5.0, current=10.0),
        # Stock that needs nothing and has no supplier ordering: not in the plan.
        _row("P5", "SOBRESTOCK", "Andina", cost=1.0, d_day=1.0, current=500.0, rop=10.0),
    ]
    monkeypatch.setattr(inv_svc, "get_inventory_status",
                        lambda tenant_id, session_id, **kw: rows)
    return {"tid": tid, "andina": andina, "rows": rows}


_SESSIONS: dict = {}


def _session_of(headers) -> str:
    """One COMPLETED session per tenant: the plan refuses an id that is not a
    finished session of the caller's tenant (these tests used to send "s";
    the status rows themselves are stubbed)."""
    tid = tenant_of(headers)
    if tid not in _SESSIONS:
        _SESSIONS[tid] = completed_session(tid)
    return _SESSIONS[tid]


def _plan(client, headers, **params):
    r = client.get(PLAN, params={"session_id": _session_of(headers), **params},
                   headers=headers)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    return d, {ln["sku"]: ln for ln in d["lines"]}


def _binding(d, code):
    return next((b for b in d["binding"] if b["constraint"] == code), None)


class TestPlanFromTheDatabase:

    def test_every_constraint_is_read_and_applied(self, client, world, viewer_headers):
        """P1 31 -> 36 (3 cases). P2 40 -> 50 at 4 (saving 50 x 1 = 50 against
        10 units held ~10 days). P3 rides along (holding 10 units 5 days early
        costs well under the 50 shipment it saves). P4 60 -> 100 (Norte's
        minimum). A viewer may read the plan: it writes nothing."""
        d, lines = _plan(client, viewer_headers)
        assert d["status"] == "optimal"
        assert lines["P1"]["planned_qty"] == 36 and lines["P1"]["reasons"] == ["case_pack"]
        assert lines["P2"]["planned_qty"] == 50 and lines["P2"]["unit_price"] == 4.0
        assert lines["P2"]["reasons"] == ["price_break"]
        assert lines["P3"]["kind"] == "soon" and lines["P3"]["planned_qty"] == 10
        assert lines["P3"]["early_days"] == 5.0 and lines["P3"]["reasons"] == ["joint_replenishment"]
        assert lines["P4"]["planned_qty"] == 100 and lines["P4"]["reasons"] == ["supplier_minimum"]
        assert "P5" not in lines
        assert _binding(d, "joint_replenishment")["shipment_cost_saved"] == 50.0
        assert _binding(d, "supplier_minimum")["units"] == 40
        assert _binding(d, "price_break")["saving"] == 50.0
        assert d["summary"]["value"] == 360 + 200 + 30 + 200
        # The Panel's own quantity travels with the line, unchanged.
        assert lines["P1"]["recommended_qty"] == 30.2

    def test_window_days_moves_the_soon_horizon(self, client, world, analyst_headers):
        # 4 days ahead: P3 (5 days away) is no longer "soon".
        d, lines = _plan(client, analyst_headers, window_days=4)
        assert "P3" not in lines and d["window_days"] == 4

    def test_budget_binds_and_says_what_stayed(self, client, world, analyst_headers):
        """A company budget of 500. Uncovered PEDIR_YA weighs its cost per unit:
        P1 alone (360) would leave P4's 60 units uncovered (120), while P4 at
        its minimum (100 x 2 = 200) plus 2 cases of P1 (240) leaves 7 units of
        P1 (70). So: P1 24, P4 100, and the 60 left buys 12 units of P2
        (PEDIR_PRONTO, below its break). P3 is not brought: no money left."""
        r = client.post(f"{BASE}/budgets", json={"period_type": "month",
                                                 "period_start": date.today().isoformat(),
                                                 "amount": 500.0}, headers=analyst_headers)
        assert r.status_code in (200, 201), r.text
        d, lines = _plan(client, analyst_headers)
        assert (lines["P1"]["planned_qty"], lines["P4"]["planned_qty"],
                lines["P2"]["planned_qty"], lines["P3"]["planned_qty"]) == (24, 100, 12, 0)
        b = _binding(d, "budget")
        assert b["stays"] == {"PEDIR_YA": 1, "PEDIR_PRONTO": 1} and b["partial"] == 2
        assert b["skus"] == ["P1", "P2"]
        assert d["budgets"][0]["used"] == 500.0 and d["budgets"][0]["binding"] is True
        assert d["budgets"][0]["amount"] == 500.0

    def test_the_plan_writes_nothing(self, client, world, analyst_headers):
        tid = world["tid"]
        before = query("SELECT * FROM suppliers WHERE tenant_id = %s ORDER BY name", (tid,))
        _plan(client, analyst_headers)
        assert query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s",
                         (tid,))["n"] == 0
        assert query("SELECT * FROM suppliers WHERE tenant_id = %s ORDER BY name", (tid,)) == before

    def test_container_capacity_from_the_supplier_and_volume_from_the_product(
            self, client, test_tenant, analyst_headers, monkeypatch):
        # 150 units x 0.1 m3 = 15 m3 in containers of 10: 2, three quarters full.
        _supplier(client, analyst_headers, name="Mar", shipment_capacity_m3=10)
        _stock(client, analyst_headers, "C1", unit_volume_m3=0.1)
        rows = [_row("C1", "PEDIR_YA", "Mar", need=150, cost=1.0, d_day=10.0)]
        monkeypatch.setattr(inv_svc, "get_inventory_status", lambda *a, **k: rows)
        d, lines = _plan(client, analyst_headers)
        assert lines["C1"]["planned_qty"] == 150
        sup = next(s for s in d["suppliers"] if s["supplier"] == "Mar")
        assert sup["containers"] == 2 and sup["fill_volume"] == 0.75
        assert _binding(d, "container")["suppliers"][0]["containers"] == 2

    def test_an_empty_plan_says_when_products_could_not_be_judged(
            self, client, world, analyst_headers, monkeypatch):
        # Nothing to order AND two products with no stock on record: the screen
        # must say "we cannot tell", so the plan reports how many were blind.
        from backend.inventory import service as inv_svc
        rows = [_row("A", "SIN_DATOS", "Alfa"), _row("B", "SIN_DATOS", "Alfa"),
                _row("C", "OK", "Alfa")]
        monkeypatch.setattr(inv_svc, "get_inventory_status", lambda *a, **k: rows)
        d, lines = _plan(client, analyst_headers)
        assert lines == {} and d["summary"]["planned_lines"] == 0
        assert d["summary"]["products"] == 3
        assert d["summary"]["products_without_stock"] == 2

    def test_a_warehouse_scoped_user_is_refused(self, client, world, analyst_headers, monkeypatch):
        from backend.auth import warehouse_scope as wscope
        monkeypatch.setattr(wscope, "is_scoped", lambda user: True)
        r = client.get(PLAN, params={"session_id": _session_of(analyst_headers)},
                       headers=analyst_headers)
        assert r.status_code == 403

    def test_busy_solver_is_a_503(self, client, world, analyst_headers, monkeypatch):
        from backend.inventory import optimizer_service as opt_svc

        class Busy:
            def __enter__(self):
                raise opt_svc.OptimizerBusy()

            def __exit__(self, *a):
                return False
        monkeypatch.setattr(opt_svc, "solve_slot", lambda: Busy())
        r = client.get(PLAN, params={"session_id": _session_of(analyst_headers)},
                       headers=analyst_headers)
        assert r.status_code == 503 and r.json()["error_code"] == "optimizer_busy"


class TestBuildLines:
    """Status rows -> engine lines: the numbers the plan rests on."""

    def test_need_line_numbers(self):
        rows = [_row("P1", "PEDIR_YA", "Andina", need=30.2, cost=10.0, d_day=2.0, current=5.0,
                     moq=40)]
        lines, shown = plan_svc.build_lines(rows, {"P1": {"case_pack": 12.0}}, {}, {}, 0.2, None)
        (ln,) = lines
        assert (ln.kind, ln.need_qty, ln.moq, ln.case_pack) == ("need", 31.0, 40.0, 12.0)
        assert ln.max_qty == 75                       # 2 x (10 + 30) - 5
        # waits (max(0, 5 - 20) + 31) / 2 = 15.5 days at 10 x 0.2 / 365 a day
        assert ln.holding_per_unit == pytest.approx(10 * 0.2 / 365 * 15.5)
        assert shown["P1"]["recommended_qty"] == 40.0

    def test_soon_line_only_for_a_supplier_that_orders(self):
        ok = _row("P3", "OK", "Andina", cost=3.0, d_day=2.0, current=60.0, rop=50.0)
        alone, _ = plan_svc.build_lines([ok], {}, {}, {}, 0.2, None)
        assert alone == []
        with_need = [ok, _row("P1", "PEDIR_YA", "andina", need=5)]
        lines, _ = plan_svc.build_lines(with_need, {}, {"andina": {"review_period_days": 10}},
                                        {}, 0.2, None)
        soon = next(ln for ln in lines if ln.sku == "P3")
        assert (soon.kind, soon.need_qty, soon.early_days) == ("soon", 10.0, 5.0)
        assert soon.early_holding_per_unit == pytest.approx(3 * 0.2 / 365 * 5)

    def test_soon_window_defaults_to_14_days(self):
        rows = [_row("P3", "OK", "Andina", cost=3.0, d_day=1.0, current=63.0, rop=50.0),
                _row("P1", "PEDIR_YA", "Andina", need=5)]
        lines, _ = plan_svc.build_lines(rows, {}, {}, {}, 0.2, None)
        soon = next(ln for ln in lines if ln.sku == "P3")
        assert soon.need_qty == 50 + 14 - 63            # 1 unit

    def test_incoming_already_covering_the_window_is_not_brought(self):
        rows = [_row("P3", "OK", "Andina", d_day=2.0, current=60.0, rop=50.0, incoming=40.0),
                _row("P1", "PEDIR_YA", "Andina", need=5)]
        lines, _ = plan_svc.build_lines(rows, {}, {}, {}, 0.2, None)
        assert [ln.sku for ln in lines] == ["P1"]


class TestConstraintFields:
    """The new fields: a permission pair on each write path, and the importers."""

    def test_supplier_fields_viewer_denied_analyst_writes(self, client, test_tenant,
                                                          analyst_headers, viewer_headers):
        tid = test_tenant["id"]
        sup = _supplier(client, analyst_headers, name="Pacifico", min_order_value=1500,
                        shipment_capacity_m3=33)
        row = query_one("SELECT * FROM suppliers WHERE id = %s", (sup["id"],))
        assert row["min_order_value"] == 1500 and row["shipment_capacity_m3"] == 33
        denied = client.patch(f"{BASE}/suppliers/{sup['id']}",
                              json={"min_order_value": 1, "shipment_cost": 9},
                              headers=viewer_headers)
        assert denied.status_code == 403
        row = query_one("SELECT * FROM suppliers WHERE id = %s", (sup["id"],))
        assert row["min_order_value"] == 1500 and row["shipment_cost"] is None
        ok = client.patch(f"{BASE}/suppliers/{sup['id']}",
                          json={"min_order_units": 200, "shipment_capacity_kg": 24000,
                                "shipment_cost": 1800},
                          headers=analyst_headers)
        assert ok.status_code == 200, ok.text
        row = query_one("SELECT * FROM suppliers WHERE id = %s AND tenant_id = %s",
                        (sup["id"], tid))
        assert (row["min_order_units"], row["shipment_capacity_kg"], row["shipment_cost"],
                row["min_order_value"]) == (200, 24000, 1800, 1500)

    def test_supplier_fields_refuse_negatives(self, client, analyst_headers, test_tenant):
        r = client.post(f"{BASE}/suppliers", json={"name": "Neg", "min_order_value": -1},
                        headers=analyst_headers)
        assert r.status_code == 422
        assert query("SELECT 1 FROM suppliers WHERE tenant_id = %s AND name = 'Neg'",
                     (test_tenant["id"],)) == []

    def test_product_fields_viewer_denied_analyst_writes(self, client, test_tenant,
                                                         analyst_headers, viewer_headers):
        tid = test_tenant["id"]
        _stock(client, analyst_headers, "K1")
        denied = client.patch(f"{BASE}/stock/K1", json={"case_pack": 24}, headers=viewer_headers)
        assert denied.status_code == 403
        assert query_one("SELECT case_pack FROM inventory_stock WHERE tenant_id = %s AND sku = 'K1'",
                         (tid,))["case_pack"] is None
        ok = client.patch(f"{BASE}/stock/K1",
                          json={"case_pack": 24, "unit_volume_m3": 0.02, "unit_weight_kg": 6.5},
                          headers=analyst_headers)
        assert ok.status_code == 200, ok.text
        row = query_one("SELECT case_pack, unit_volume_m3, unit_weight_kg FROM inventory_stock "
                        "WHERE tenant_id = %s AND sku = 'K1'", (tid,))
        assert (row["case_pack"], row["unit_volume_m3"], row["unit_weight_kg"]) == (24, 0.02, 6.5)

    def test_supplier_import_reads_the_constraint_columns(self, client, analyst_headers,
                                                          test_tenant):
        text = ("Proveedor;Monto minimo;Capacidad m3;Costo flete\n"
                "Lacteos Norte;1.500,50;33;1200\n")
        r = client.post(f"{BASE}/suppliers/import",
                        files={"file": ("s.csv", text.encode("utf-8"), "text/csv")},
                        headers=analyst_headers)
        assert r.status_code == 200, r.text
        row = query_one("SELECT * FROM suppliers WHERE tenant_id = %s AND name = 'Lacteos Norte'",
                        (test_tenant["id"],))
        assert (row["min_order_value"], row["shipment_capacity_m3"], row["shipment_cost"]) == \
            (1500.5, 33, 1200)

    def test_stock_import_reads_case_pack_and_sizes(self, client, analyst_headers, test_tenant):
        text = ("Codigo,Existencia,Unidades por caja,Volumen m3,Peso kg\n"
                "Z1,10,12,0.05,2.5\n")
        r = client.post(f"{BASE}/bulk", headers=analyst_headers,
                        files={"file": ("s.csv", text.encode("utf-8"), "text/csv")})
        assert r.status_code == 200, r.text
        row = query_one("SELECT case_pack, unit_volume_m3, unit_weight_kg FROM inventory_stock "
                        "WHERE tenant_id = %s AND sku = 'Z1'", (test_tenant["id"],))
        assert (row["case_pack"], row["unit_volume_m3"], row["unit_weight_kg"]) == (12, 0.05, 2.5)
