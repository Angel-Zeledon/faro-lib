"""Commitment fulfillment outlook (`/api/v1/committed-demand/outlook*`), ported from Rust.

The arithmetic (`backend/fulfillment/core.py`, `money.py`) is held to exact
equality with the plain-Python references in `tests/contract/`. The routes are
driven through the API with state read from the database.
"""
import importlib.util
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.fulfillment import core, data, money
from backend.inventory import service as inv_svc

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "tests" / "contract"


def _load(name: str):
    if str(CONTRACT) not in sys.path:
        sys.path.insert(0, str(CONTRACT))
    spec = importlib.util.spec_from_file_location(name, CONTRACT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class TestArithmeticMatchesTheReferences:

    def test_evaluate_sku_equals_the_reference_exactly(self):
        ref, gen = _load("fulfillment_reference"), _load("gen_fulfillment_fixtures")
        rnd = random.Random(5)
        verdicts = set()
        for i in range(1200):
            case = gen.sku_case(rnd) if i % 2 else gen.boundary_case(rnd)
            exp = ref.evaluate_sku(case["commitments"], case["stock"], case["lead"], case["arrivals"],
                                   case["today"])
            got = core.evaluate_sku(case["commitments"], case["stock"], case["lead"], case["arrivals"],
                                    case["today"])
            assert got == exp
            verdicts.update(r["verdict"] for r in got)
        assert verdicts == set(core.VERDICTS)

    def test_lead_time_and_arrival_helpers_equal_the_reference(self):
        ref = _load("fulfillment_reference")
        rnd = random.Random(9)
        for _ in range(500):
            n = rnd.choice([0, 1, 2, 3, 4, 10])
            avg = rnd.choice([None, 0.0, 0.4, 6.5, 7.2, 21.01])
            card = rnd.choice([None, 3, 30])
            dec = rnd.random() < 0.5
            assert core.po_lead_days(avg, n, card, dec) == ref.po_lead_days(avg, n, card, dec)
            row, rule = rnd.choice([None, 7, 90]), rnd.choice([None, 4, 60])
            la = rnd.choice([None, 0.0, 0.5, 1.5, 2.5, 12.5, 30.0])
            assert core.sku_lead_days(row, dec, rule, la) == ref.sku_lead_days(row, dec, rule, la)
            gen_day, today = rnd.randint(0, 100), rnd.randint(0, 100)
            lead, promise = rnd.choice([None, 5, 40]), rnd.choice([None, 20, 90])
            assert core.po_line_arrival(gen_day, lead, promise, today) == ref.po_line_arrival(
                gen_day, lead, promise, today)

    def test_money_equals_the_reference_exactly(self):
        ref, gen = _load("money_reference"), _load("gen_money_fixtures")
        rnd = random.Random(13)
        computed = 0
        for _ in range(2000):
            c = gen._case(rnd)
            p = lambda s: None if s is None else float(s)
            exp = ref.money(c["verdict"], p(c["shortfall"]), c["minimum"], p(c["price"]), p(c["cost"]))
            got = money.money(c["verdict"] in money.ELIGIBLE, p(c["shortfall"]), c["minimum"],
                              p(c["price"]), p(c["cost"]))
            assert got == exp
            computed += got["status"] == "computed"
        assert computed > 300
        rows = [money.money(True, 40.0, False, 12.5, 8.0), money.money(True, 1.0, True, None, None),
                money.money(False, 5.0, False, 1.0, 1.0)]
        assert money.rollup(rows) == ref.rollup(rows)

    def test_money_by_hand(self):
        m = money.money(True, 40.0, False, 12.5, 8.0)
        assert (m["amount_cents"], m["margin_cents"]) == (50_000, 18_000)
        assert money.money(True, 0.01, False, 0.5, None)["amount_cents"] == 1
        assert money.to_cents(-5_000) == -1 and money.fmt_cents(-5) == "-0.05"
        assert money.money(True, 4.0, False, 0.0, None)["status"] == "no_price"
        assert money.resolve_price(money.CONTRACT_CONFLICT, 9.0) == (None, None)
        assert money.resolve_price(money.contract_set(7.0), 9.0) == (7.0, "contract")

    def test_contract_prices(self):
        lines = [{"sku": "A", "unit_price": 9.5}, {"sku": "B", "unit_price": None}]
        assert data.contract_line_price(lines, "A") == money.contract_set(9.5)
        assert data.contract_line_price(lines, "B") == money.CONTRACT_ABSENT
        dup = [{"sku": "A", "unit_price": 1.0}, {"sku": "A", "unit_price": 2.0}]
        assert data.contract_line_price(dup, "A") == money.CONTRACT_CONFLICT
        assert data.contract_line_price([{"sku": "A", "unit_price": "9"}], "A") == money.CONTRACT_CONFLICT


def _stock(tid, sku, qty, price=None, cost=None, lead=None):
    d = {"current_stock": qty, "moq": 1.0}
    if lead:
        d["lead_time_days"] = lead
    if price is not None:
        d["sale_price"] = price
    if cost is not None:
        d["unit_cost"] = cost
    inv_svc.upsert_stock(tid, sku, d)


def _commit(tid, sku, qty, customer="ACME", days=20, prob=1.0, wh=None):
    return query_one(
        """INSERT INTO committed_demand (tenant_id, sku, delivery_date, quantity, customer, probability,
                                          warehouse_id, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, 'u') RETURNING id""",
        (tid, sku, date.today() + timedelta(days=days), qty, customer, prob, wh))["id"]


@pytest.fixture
def env(registered_user):
    return {"tid": registered_user["tenant"]["id"]}


URL = "/api/v1/committed-demand"


class TestList:

    def test_covered_by_stock_is_on_track(self, client, viewer_headers, env):
        _stock(env["tid"], "S1", 100.0)
        cid = _commit(env["tid"], "S1", 40.0)
        d = client.get(f"{URL}/outlook", headers=viewer_headers).json()["data"]
        assert d["scope"] == "company" and d["total"] == 1 and d["as_of"] == date.today().isoformat()
        it = d["items"][0]
        assert it["id"] == cid and it["verdict"] == "on_track" and it["reason"]["code"] == "covered_by_stock"
        assert it["shortfall_units"] == 0.0 and it["stock"] == 100.0 and it["money"]["status"] == "not_applicable"
        assert d["summary"]["on_track"] == 1 and d["currency"]["code"] == "CRC"

    def test_a_short_commitment_with_a_lead_time_is_at_risk_and_carries_the_money(self, client, auth_headers, env):
        _stock(env["tid"], "S1", 10.0, price=12.5, cost=8.0, lead=5)
        execute("UPDATE inventory_stock SET lead_time_set_by = 'u' WHERE tenant_id = %s", (env["tid"],))
        _commit(env["tid"], "S1", 50.0, days=20)
        it = client.get(f"{URL}/outlook", headers=auth_headers).json()["data"]["items"][0]
        assert it["verdict"] == "at_risk" and it["reason"]["code"] == "order_in_time"
        assert it["shortfall_units"] == 40.0 and it["lead_time_days"] == 5 and it["lead_time_source"] == "sku"
        assert it["money"]["amount_at_risk"] == "500.00" and it["money"]["margin_at_risk"] == "180.00"
        assert it["money"]["unit_price"] == "12.5000" and it["money"]["price_source"] == "sku"

    def test_no_stock_row_is_insufficient_data_never_zero(self, client, auth_headers, env):
        _commit(env["tid"], "NOSTOCK", 5.0)
        it = client.get(f"{URL}/outlook", headers=auth_headers).json()["data"]["items"][0]
        assert it["verdict"] == "insufficient_data" and it["reason"]["code"] == "no_stock_figure"
        assert it["stock"] is None and it["shortfall_units"] is None

    def test_filters_order_and_limit(self, client, auth_headers, env):
        _stock(env["tid"], "S1", 100.0)
        _stock(env["tid"], "S2", 0.0, lead=5)
        _commit(env["tid"], "S1", 10.0, "ACME", days=3)
        _commit(env["tid"], "S2", 10.0, "Globex", days=1)
        base = f"{URL}/outlook"
        d = client.get(base, headers=auth_headers).json()["data"]
        assert [i["sku"] for i in d["items"]][0] == "S2"      # problems first
        assert client.get(base, params={"sku": "S1"}, headers=auth_headers).json()["data"]["total"] == 1
        assert client.get(base, params={"customer": " GLOBEX "}, headers=auth_headers).json()["data"]["total"] == 1
        assert client.get(base, params={"verdict": "on_track"}, headers=auth_headers).json()["data"]["total"] == 1
        d = client.get(base, params={"limit": 1}, headers=auth_headers).json()["data"]
        assert len(d["items"]) == 1 and d["total"] == 2
        to = (date.today() + timedelta(days=2)).isoformat()
        assert client.get(base, params={"delivery_to": to}, headers=auth_headers).json()["data"]["total"] == 1
        for bad in ({"verdict": "bogus"}, {"limit": 0}, {"limit": 2001}, {"delivery_from": "x"}):
            assert client.get(base, params=bad, headers=auth_headers).status_code == 422

    def test_a_warehouse_limited_user_sees_only_their_commitments(self, client, viewer_headers, viewer_user, env):
        wh = f"wh_{uuid4().hex[:8]}"
        execute("INSERT INTO warehouses (id, tenant_id, name) VALUES (%s, %s, 'Norte')", (wh, env["tid"]))
        _stock(env["tid"], "S1", 100.0)
        _commit(env["tid"], "S1", 5.0, wh=wh)
        _commit(env["tid"], "S1", 6.0, wh=None)
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s",
                (f'["{wh}"]', viewer_user["user"]["id"]))
        d = client.get(f"{URL}/outlook", headers=viewer_headers).json()["data"]
        assert d["scope"] == "warehouses" and d["total"] == 1 and d["items"][0]["quantity"] == 5.0
        # The summary reads the same scoped load (it is allowed in
        # test_warehouse_scope_coverage for that reason): one commitment, 5 units.
        s = client.get(f"{URL}/outlook/summary", headers=viewer_headers).json()["data"]
        assert s["scope"] == "warehouses"
        assert (s["summary"]["total"], s["summary"]["units"]) == (1, 5.0)

    def test_another_company_sees_nothing(self, client, make_tenant_user_headers, env):
        _stock(env["tid"], "S1", 1.0)
        _commit(env["tid"], "S1", 5.0)
        other = make_tenant_user_headers(role="admin")
        assert client.get(f"{URL}/outlook", headers=other).json()["data"]["total"] == 0

    def test_unauthenticated_is_refused(self, client):
        for p in ("outlook", "outlook/summary", "x/outlook"):
            assert client.get(f"{URL}/{p}").status_code in (401, 403)


class TestSummaryAndDetail:

    def test_summary_rolls_up_by_customer_and_lists_data_gaps(self, client, viewer_headers, env):
        _stock(env["tid"], "S1", 0.0, price=2.0, lead=5)
        execute("UPDATE inventory_stock SET lead_time_set_by = 'u' WHERE tenant_id = %s", (env["tid"],))
        _commit(env["tid"], "S1", 10.0, "ACME", days=1)
        _commit(env["tid"], "NOSTOCK", 4.0, "Globex")
        d = client.get(f"{URL}/outlook/summary", headers=viewer_headers).json()["data"]
        assert d["summary"]["total"] == 2 and d["summary"]["will_miss"] == 1
        assert d["summary"]["money"]["amount_at_risk"] == "20.00"
        assert [c["customer"] for c in d["by_customer"]] == ["ACME", "Globex"]
        assert d["data_gaps"] == [{"reason": "no_stock_figure", "commitments": 1, "units": 4.0, "skus": ["NOSTOCK"]}]
        assert d["by_contract"] == []

    def test_detail_shows_competitors_supply_and_a_404_for_the_unseen(self, client, viewer_headers, env):
        _stock(env["tid"], "S1", 15.0)
        first = _commit(env["tid"], "S1", 10.0, "A", days=5)
        second = _commit(env["tid"], "S1", 10.0, "B", days=9)
        d = client.get(f"{URL}/{second}/outlook", headers=viewer_headers).json()["data"]
        assert d["commitment"]["id"] == second and d["later_commitments"] == 0
        assert [c["id"] for c in d["competing"]] == [first, second]
        assert d["competing"][1]["is_this"] is True and d["competing"][1]["cumulative_units"] == 20.0
        assert d["supply"]["stock"] == 15.0 and d["supply"]["stock_by_warehouse"][0]["current_stock"] == 15.0
        assert d["supply_units_at_delivery"] == 15.0
        r = client.get(f"{URL}/{first}/outlook", headers=viewer_headers).json()["data"]
        assert r["later_commitments"] == 1

    def test_detail_errors(self, client, auth_headers, make_tenant_user_headers, env):
        _stock(env["tid"], "S1", 5.0)
        cid = _commit(env["tid"], "S1", 1.0)
        r = client.get(f"{URL}/nope/outlook", headers=auth_headers)
        assert r.status_code == 404 and r.json()["error_code"] == "committed_demand_not_found"
        other = make_tenant_user_headers(role="admin")
        assert client.get(f"{URL}/{cid}/outlook", headers=other).status_code == 404
        execute("UPDATE committed_demand SET status = 'cancelled' WHERE id = %s", (cid,))
        r = client.get(f"{URL}/{cid}/outlook", headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "commitment_outlook_not_open"
        assert r.json()["error_params"] == {"status": "cancelled"}


def test_the_routes_are_internal_to_a_signed_in_person(client):
    from backend.api.public_surface import INTERNAL_TAGS
    assert "committed-demand" in INTERNAL_TAGS
    paths = {r.path for r in client.app.routes}
    assert {f"{URL}/outlook", f"{URL}/outlook/summary", f"{URL}/{{commitment_id}}/outlook"} <= paths
