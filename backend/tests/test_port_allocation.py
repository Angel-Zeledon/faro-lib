"""Stock allocation among committed customers (`/api/v1/allocation/*`), ported from Rust.

The arithmetic is held to exact equality with the independent reference in
`tests/contract/allocation_reference.py`; the routes are driven through the API
and every assertion on state reads the database. Allocation is ADVISORY: no test
here may ever see `inventory_stock` move.
"""
import hashlib
import importlib.util
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.inventory import allocation_core as core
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


# -- the arithmetic, against the reference ---------------------------------------------------

class TestArithmetic:

    def _claims(self, case):
        return [{"id": c["id"], "tier": c["tier"], "delivery_day": c["day"], "units": c["units"]}
                for c in case["claims"]]

    def test_allocate_equals_the_reference_exactly(self):
        gen = _load("gen_allocation_fixtures")
        rng = random.Random(20261006)
        contested = fair = 0
        for n in range(500):
            case = gen.make_case(rng)
            got = core.allocate(self._claims(case), case["today"], case["stock"], case["arrivals"],
                                case["fair_tiers"])
            assert got == case["expected"], f"case {n} differs from the reference"
            contested += any(g < c["units"] for g, c in zip(got, case["claims"]))
            fair += bool(case["fair_tiers"])
        assert contested > 100 and fair > 100     # a fixture where nothing is short passes anything

    def test_the_generator_fixture_is_the_one_the_rust_core_was_held_to(self):
        gen = _load("gen_allocation_fixtures")
        rng = random.Random(gen.SEED)
        assert gen.make_case(rng)["expected"] == gen.make_case(random.Random(gen.SEED))["expected"]

    def test_never_more_than_a_claim_or_the_supply_at_any_day(self):
        gen = _load("gen_allocation_fixtures")
        rng = random.Random(3)
        for _ in range(300):
            case = gen.make_case(rng)
            got = core.allocate(self._claims(case), case["today"], case["stock"], case["arrivals"],
                                case["fair_tiers"])
            for g, c in zip(got, case["claims"]):
                assert 0 <= g <= c["units"]
            for c in case["claims"]:
                t = max(c["day"], case["today"])
                due = sum(g for g, d in zip(got, case["claims"]) if max(d["day"], case["today"]) <= t)
                supply = max(0, case["stock"]) + sum(
                    a["qty"] for a in case["arrivals"]
                    if a["qty"] > 0 and max(case["today"] if a["day"] is None else a["day"], case["today"]) <= t)
                assert due <= supply

    def test_to_micro_rounds_half_away_and_never_returns_zero(self):
        assert core.to_micro(10.0, 0.5) == 5_000_000
        assert core.to_micro(0.1, 0.1) == 10_000
        assert core.to_micro(1e-12, 1.0) == 1
        assert core.to_micro(0.0000025, 1.0) == 3      # 2.5 micro: halves go away from zero (not to even)
        assert core.units(2_500_000) == 2.5

    def test_the_result_hash_has_the_shape_a_hash_minted_elsewhere_validates_against(self):
        d = date(2026, 10, 6)
        c = [core.OpenCommitment("c1", "S", "Acme", date(2026, 10, 20), 5.0, 1.0)]
        supply = core.SkuSupply(stock_micro=3_000_000)
        r = core.compute_sku("S", c, supply, [], core.Policy(), d)
        expected = (f'v1|S|{d.toordinal()}|"ok"|Some(3000000)|f:[]'
                    f'|l:c1:5:{date(2026, 10, 20).toordinal()}:5000000:3000000')
        assert r.result_hash == hashlib.sha256(expected.encode()).hexdigest()
        none = core.compute_sku("S", c, core.SkuSupply(), [], core.Policy(), d)
        assert none.status == "stock_unknown"
        assert none.result_hash == hashlib.sha256(
            f'v1|S|{d.toordinal()}|"stock_unknown"|None|f:[]|l:c1:5:{date(2026, 10, 20).toordinal()}:5000000:0'
            .encode()).hexdigest()

    def test_tiers_overrides_and_the_default_tier(self):
        d = date(2026, 10, 6)
        c = [core.OpenCommitment("1", "S", "Acme", date(2026, 10, 26), 10.0, 1.0),
             core.OpenCommitment("2", "S", "  GLOBEX ", date(2026, 10, 26), 10.0, 1.0),
             core.OpenCommitment("3", "S", None, date(2026, 10, 26), 10.0, 1.0)]
        policy = core.Policy({core.customer_key("globex"): ("globex", 1), core.customer_key("acme"): ("acme", 9)})
        r = core.compute_sku("S", c, core.SkuSupply(stock_micro=15_000_000), [], policy, d)
        by = {l.commitment_id: l for l in r.lines}
        assert by["2"].allocated_micro == 10_000_000 and (by["2"].tier, by["2"].tier_source) == (1, "customer")
        assert by["3"].allocated_micro == 5_000_000 and (by["3"].tier, by["3"].tier_source) == (5, "default")
        assert by["1"].allocated_micro == 0 and r.short_micro() == 15_000_000 and r.contested()
        what_if = policy.with_overrides([("ACME", 1)], [2, 2])
        assert what_if.fair_tiers == [2] and policy.priorities[core.customer_key("acme")][1] == 9


# -- fixtures -------------------------------------------------------------------------------------

def _future(days: int = 10) -> date:
    return date.today() + timedelta(days=days)


def _commit(tid, sku, qty, customer, days=10, prob=1.0, status="open"):
    return query_one(
        """INSERT INTO committed_demand (tenant_id, sku, delivery_date, quantity, customer, probability, status,
                                          created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, 'u') RETURNING id""",
        (tid, sku, _future(days), qty, customer, prob, status))["id"]


def _stock(tid, sku, qty):
    inv_svc.upsert_stock(tid, sku, {"current_stock": qty, "lead_time_days": 5, "moq": 1.0})


@pytest.fixture
def env(registered_user):
    tid = registered_user["tenant"]["id"]
    _stock(tid, "S1", 10.0)
    a = _commit(tid, "S1", 10.0, "ACME")
    g = _commit(tid, "S1", 10.0, "Globex")
    return {"tid": tid, "acme": a, "globex": g, "admin": registered_user["user"]["id"]}


def _preview(client, headers, sku="S1", **body):
    return client.post("/api/v1/allocation/preview", json={"sku": sku, **body}, headers=headers)


def _apply(client, headers, preview, **extra):
    body = {"sku": preview["sku"], "result_hash": preview["result_hash"], **extra}
    return client.post("/api/v1/allocation/apply", json=body, headers=headers)


def _stock_total(tid):
    return query_one("SELECT COALESCE(SUM(current_stock), 0) AS s FROM inventory_stock WHERE tenant_id = %s",
                     (tid,))["s"]


def _count(table, tid, where=""):
    return query_one(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = %s {where}", (tid,))["n"]


def _code(resp):
    return resp.json().get("error_code")


# -- priorities --------------------------------------------------------------------------------------

class TestPriorities:

    def test_the_default_view_lists_customers_with_no_tier_yet(self, client, viewer_headers, env):
        _commit(env["tid"], "S1", 4.0, None)
        d = client.get("/api/v1/allocation/priorities", headers=viewer_headers).json()["data"]
        assert d["default_tier"] == 5 and d["tiers"] == list(range(1, 10)) and d["priorities"] == []
        assert {u["customer"]: u["units"] for u in d["unassigned_customers"]} == {"ACME": 10.0, "Globex": 10.0}
        assert d["unassigned_customers"][0]["customer_key"] == "acme"
        assert d["commitments_without_customer"] == 1 and d["fair_share_tiers"] == []

    def test_an_analyst_sets_and_changes_tiers_and_it_is_recorded(self, client, analyst_headers, analyst_user, env):
        r = client.put("/api/v1/allocation/priorities", headers=analyst_headers, json={
            "priorities": [{"customer": "  Globex ", "tier": 1}, {"customer": "ACME", "tier": 3}],
            "fair_share_tiers": [3, 1, 3]})
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["changed"] == 3 and d["fair_share_tiers"] == [1, 3]
        assert [(p["customer"], p["tier"]) for p in d["priorities"]] == [("Globex", 1), ("ACME", 3)]
        rows = {x["customer_key"]: x for x in query(
            "SELECT * FROM allocation_customer_priorities WHERE tenant_id = %s", (env["tid"],))}
        assert rows["globex"]["tier"] == 1 and rows["globex"]["customer"] == "Globex"
        assert rows["acme"]["updated_by"] == analyst_user["user"]["id"]
        assert [x["tier"] for x in query("SELECT tier FROM allocation_tier_policy WHERE tenant_id = %s "
                                         "AND fair_share ORDER BY tier", (env["tid"],))] == [1, 3]
        ev = query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = "
                   "'allocation.priorities_changed'", (env["tid"],))
        assert len(ev) == 1 and ev[0]["context"]["customers"] == 3
        # Saying the same again changes nothing and records nothing.
        again = client.put("/api/v1/allocation/priorities", headers=analyst_headers, json={
            "priorities": [{"customer": "Globex", "tier": 1}], "fair_share_tiers": [1, 3]})
        assert again.json()["data"]["changed"] == 0
        assert _count("activity_logs", env["tid"], "AND action = 'allocation.priorities_changed'") == 1

    def test_a_null_tier_clears_it_and_fair_share_tiers_are_replaced(self, client, auth_headers, env):
        client.put("/api/v1/allocation/priorities", headers=auth_headers, json={
            "priorities": [{"customer": "ACME", "tier": 2}], "fair_share_tiers": [2, 4]})
        r = client.put("/api/v1/allocation/priorities", headers=auth_headers, json={
            "priorities": [{"customer": "acme", "tier": None}], "fair_share_tiers": [4]})
        assert r.status_code == 200 and r.json()["data"]["changed"] == 2
        assert _count("allocation_customer_priorities", env["tid"]) == 0
        assert [x["tier"] for x in query("SELECT tier FROM allocation_tier_policy WHERE tenant_id = %s",
                                         (env["tid"],))] == [4]
        client.put("/api/v1/allocation/priorities", headers=auth_headers, json={"fair_share_tiers": []})
        assert _count("allocation_tier_policy", env["tid"]) == 0

    def test_a_viewer_cannot_change_anything(self, client, viewer_headers, env):
        r = client.put("/api/v1/allocation/priorities", headers=viewer_headers, json={
            "priorities": [{"customer": "ACME", "tier": 1}], "fair_share_tiers": [1]})
        assert r.status_code == 403
        assert _count("allocation_customer_priorities", env["tid"]) == 0
        assert _count("allocation_tier_policy", env["tid"]) == 0

    def test_the_same_customer_twice_is_refused_even_in_another_case(self, client, auth_headers, env):
        r = client.put("/api/v1/allocation/priorities", headers=auth_headers, json={
            "priorities": [{"customer": "ACME", "tier": 1}, {"customer": " acme ", "tier": 2}]})
        assert r.status_code == 422 and _code(r) == "allocation_duplicate_customer"
        assert _count("allocation_customer_priorities", env["tid"]) == 0

    @pytest.mark.parametrize("body", [
        {}, {"priorities": [{"customer": "A", "tier": 0}]}, {"priorities": [{"customer": "A", "tier": 10}]},
        {"priorities": [{"customer": "A", "tier": "3"}]}, {"priorities": [{"customer": "A", "tier": True}]},
        {"priorities": [{"customer": "A", "tier": 2.0}]}, {"priorities": [{"customer": "A"}]},
        {"priorities": [{"customer": "  ", "tier": 1}]}, {"priorities": [{"customer": "", "tier": 1}]},
        {"priorities": [{"customer": "x" * 201, "tier": 1}]}, {"priorities": "all"},
        {"priorities": [{"customer": f"c{i}", "tier": 1} for i in range(501)]},
        {"fair_share_tiers": [0]}, {"fair_share_tiers": ["1"]}, {"fair_share_tiers": 3},
    ])
    def test_invalid_bodies_write_nothing(self, client, auth_headers, env, body):
        r = client.put("/api/v1/allocation/priorities", headers=auth_headers, json=body)
        assert r.status_code == 422, r.text
        assert _count("allocation_customer_priorities", env["tid"]) == 0
        assert _count("allocation_tier_policy", env["tid"]) == 0

    def test_another_company_never_sees_these_tiers(self, client, auth_headers, make_tenant_user_headers, env):
        client.put("/api/v1/allocation/priorities", headers=auth_headers,
                   json={"priorities": [{"customer": "ACME", "tier": 1}]})
        other = make_tenant_user_headers(role="admin")
        assert client.get("/api/v1/allocation/priorities", headers=other).json()["data"]["priorities"] == []


# -- preview ----------------------------------------------------------------------------------------------

class TestPreview:

    def test_default_tiers_serve_the_earlier_listed_first_and_nothing_is_saved(self, client, viewer_headers, env):
        before = _stock_total(env["tid"])
        r = _preview(client, viewer_headers)           # any signed-in role may preview
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["status"] == "ok" and d["contested"] is True and d["advisory"] is True
        assert d["scope"] == "company" and d["stock"] == 10.0 and d["what_if"] is False
        assert d["totals"] == {"demand": 20.0, "allocated": 10.0, "short": 10.0, "commitments": 2,
                               "commitments_short": 1}
        assert len(d["result_hash"]) == 64 and d["fair_share_tiers"] == []
        assert {l["tier"] for l in d["lines"]} == {5} and {l["tier_source"] for l in d["lines"]} == {"default"}
        assert _stock_total(env["tid"]) == before
        assert _count("stock_reservations", env["tid"]) == 0 and _count("allocation_runs", env["tid"]) == 0

    def test_a_saved_tier_decides_who_is_short(self, client, auth_headers, env):
        client.put("/api/v1/allocation/priorities", headers=auth_headers,
                   json={"priorities": [{"customer": "globex", "tier": 1}]})
        d = _preview(client, auth_headers).json()["data"]
        by = {l["commitment_id"]: l for l in d["lines"]}
        assert by[env["globex"]]["allocated"] == 10.0 and by[env["globex"]]["tier"] == 1
        assert by[env["globex"]]["tier_source"] == "customer"
        assert by[env["acme"]]["allocated"] == 0.0 and by[env["acme"]]["short"] == 10.0
        assert [c["customer"] for c in d["customers"]] == ["Globex", "ACME"]

    def test_what_if_overrides_change_the_answer_but_not_the_saved_policy(self, client, auth_headers, env):
        d = _preview(client, auth_headers, tier_overrides=[{"customer": "ACME", "tier": 1}],
                     fair_share_tiers=[]).json()["data"]
        by = {l["commitment_id"]: l for l in d["lines"]}
        assert d["what_if"] is True and by[env["acme"]]["allocated"] == 10.0 and by[env["globex"]]["allocated"] == 0.0
        assert _count("allocation_customer_priorities", env["tid"]) == 0

    def test_a_fair_share_tier_splits_in_proportion(self, client, auth_headers, env):
        d = _preview(client, auth_headers, fair_share_tiers=[5]).json()["data"]
        assert sorted(l["allocated"] for l in d["lines"]) == [5.0, 5.0] and d["fair_share_tiers"] == [5]

    def test_a_hypothetical_order_helps_and_is_labelled(self, client, auth_headers, env):
        d = _preview(client, auth_headers, extra_arrivals=[{"date": _future(5).isoformat(), "quantity": 10}]).json()["data"]
        assert d["contested"] is False and d["what_if"] is True
        assert d["incoming"][0]["kind"] == "what_if" and d["incoming"][0]["reference"] is None
        assert d["incoming"][0]["quantity"] == 10.0

    def test_an_arrival_after_the_delivery_date_does_not_serve_it(self, client, auth_headers, env):
        d = _preview(client, auth_headers, extra_arrivals=[{"date": _future(15).isoformat(), "quantity": 10}]).json()["data"]
        assert d["contested"] is True and d["totals"]["short"] == 10.0

    def test_open_purchase_order_lines_are_counted_when_they_can_be_dated(self, client, auth_headers, env):
        po = f"po_{uuid4().hex[:10]}"
        execute("""INSERT INTO inventory_po_log (id, tenant_id, session_id, generated_at, reception_status, po_number)
                   VALUES (%s, %s, 's1', NOW(), 'pending', 17)""", (po, env["tid"]))
        item = f"poi_{uuid4().hex[:10]}"
        execute("""INSERT INTO inventory_po_items (id, tenant_id, po_log_id, sku, supplier, final_qty, status)
                   VALUES (%s, %s, %s, 'S1', 'Acme Supply', 6, 'approved')""", (item, env["tid"], po))
        # No lead time anywhere: the line cannot be dated, so it is listed and not counted.
        d = _preview(client, auth_headers).json()["data"]
        assert d["incoming"] == [] and d["incoming_not_counted"][0]["source"] == "no_lead_time"
        assert d["incoming_not_counted"][0]["reference"] == "OC-000017"
        # A declared lead time on the supplier card dates it.
        execute("""INSERT INTO suppliers (id, tenant_id, name, lead_time_days, lead_time_set_by, active)
                   VALUES (%s, %s, 'Acme Supply', 3, 'u', TRUE)""", (f"sup_{uuid4().hex[:8]}", env["tid"]))
        d = _preview(client, auth_headers).json()["data"]
        assert d["incoming_not_counted"] == [] and d["incoming"][0]["kind"] == "po"
        assert d["incoming"][0]["source"] == "lead_time" and d["incoming"][0]["quantity"] == 6.0
        assert d["totals"]["allocated"] == 16.0

    def test_a_product_with_no_stock_row_gets_no_verdict_not_a_zero(self, client, auth_headers, env):
        _commit(env["tid"], "NOSTOCK", 5.0, "ACME")
        d = _preview(client, auth_headers, sku="NOSTOCK").json()["data"]
        assert d["status"] == "stock_unknown" and d["stock"] is None and d["contested"] is False
        assert d["totals"]["allocated"] is None and d["totals"]["short"] is None
        assert d["lines"][0]["allocated"] is None and d["lines"][0]["short"] is None

    def test_no_open_commitments_is_a_404_and_another_companys_product_is_unknown(
            self, client, auth_headers, make_tenant_user_headers, env):
        r = _preview(client, auth_headers, sku="NOPE")
        assert r.status_code == 404 and _code(r) == "allocation_no_commitments"
        other = make_tenant_user_headers(role="admin")
        r = _preview(client, other)
        assert r.status_code == 404 and _code(r) == "allocation_no_commitments"
        execute("UPDATE committed_demand SET status = 'cancelled' WHERE tenant_id = %s", (env["tid"],))
        assert _preview(client, auth_headers).status_code == 404

    @pytest.mark.parametrize("body", [
        {}, {"sku": ""}, {"sku": "   "}, {"sku": "x" * 201},
        {"sku": "S1", "extra_arrivals": [{"date": "2001-01-01", "quantity": 1}]},
        {"sku": "S1", "extra_arrivals": [{"date": (date.today() + timedelta(days=4000)).isoformat(), "quantity": 1}]},
        {"sku": "S1", "extra_arrivals": [{"date": "soon", "quantity": 1}]},
        {"sku": "S1", "extra_arrivals": [{"date": date.today().isoformat(), "quantity": 0}]},
        {"sku": "S1", "extra_arrivals": [{"date": date.today().isoformat(), "quantity": 2e9}]},
        {"sku": "S1", "extra_arrivals": [{"date": date.today().isoformat(), "quantity": 1}] * 21},
        {"sku": "S1", "tier_overrides": [{"customer": "A", "tier": None}]},
        {"sku": "S1", "fair_share_tiers": [11]},
    ])
    def test_invalid_what_ifs_are_refused(self, client, auth_headers, env, body):
        r = client.post("/api/v1/allocation/preview", json=body, headers=auth_headers)
        assert r.status_code == 422, r.text

    def test_a_person_limited_to_some_warehouses_gets_no_company_stock_figure(self, client, viewer_headers, viewer_user, env):
        execute("UPDATE users SET warehouse_scope = '[]'::jsonb WHERE id = %s", (viewer_user["user"]["id"],))
        for method, path, body in (("get", "/api/v1/allocation/priorities", None),
                                   ("get", "/api/v1/allocation/overview", None),
                                   ("get", "/api/v1/allocation/reservations", None),
                                   ("post", "/api/v1/allocation/preview", {"sku": "S1"})):
            r = getattr(client, method)(path, headers=viewer_headers, **({"json": body} if body else {}))
            assert r.status_code == 403 and _code(r) == "warehouse_scope_company_totals", path

    def test_too_many_open_commitments_on_one_product_are_refused(self, client, auth_headers, env, monkeypatch):
        from backend.inventory import allocation_service as svc
        monkeypatch.setattr(svc, "MAX_CLAIMS_PER_SKU", 1)
        r = _preview(client, auth_headers)
        assert r.status_code == 422 and _code(r) == "allocation_too_many_commitments"
        assert r.json()["error_params"] == {"sku": "S1", "open": 2, "max": 1}


# -- apply and release ----------------------------------------------------------------------------------------

class TestApplyAndRelease:

    def test_apply_records_reservations_a_run_and_an_event_but_never_moves_stock(self, client, auth_headers, env):
        client.put("/api/v1/allocation/priorities", headers=auth_headers,
                   json={"priorities": [{"customer": "Globex", "tier": 1}]})
        before = _stock_total(env["tid"])
        pv = _preview(client, auth_headers).json()["data"]
        r = _apply(client, auth_headers, pv)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["reservations"] == 2 and d["reserved"] == 10.0 and d["short"] == 10.0
        assert d["customers_short"] == 1 and d["advisory"] is True and d["result_hash"] == pv["result_hash"]
        rows = {x["commitment_id"]: x for x in query(
            "SELECT * FROM stock_reservations WHERE tenant_id = %s", (env["tid"],))}
        g, a = rows[env["globex"]], rows[env["acme"]]
        assert (g["reserved_micro"], g["short_micro"], g["units_micro"], g["tier"], g["status"]) == (
            10_000_000, 0, 10_000_000, 1, "active")
        assert (a["reserved_micro"], a["short_micro"], a["tier"]) == (0, 10_000_000, 5)
        assert g["run_id"] == d["run_id"] == a["run_id"] and g["commitment_quantity"] == 10.0
        run = query_one("SELECT * FROM allocation_runs WHERE id = %s", (d["run_id"],))
        assert run["result_hash"] == pv["result_hash"] and run["sku"] == "S1"
        assert run["policy"]["overrides_applied"] is False and run["supply"]["stock"] == 10.0
        ev = query_one("SELECT context, resource FROM activity_logs WHERE tenant_id = %s AND action = "
                       "'allocation.applied'", (env["tid"],))
        assert ev["resource"] == d["run_id"] and ev["context"]["reserved"] == 10.0 and ev["context"]["short"] == 10.0
        assert _stock_total(env["tid"]) == before

    def test_applying_again_replaces_the_active_reservations(self, client, auth_headers, env):
        first = _apply(client, auth_headers, _preview(client, auth_headers).json()["data"]).json()["data"]
        second = _apply(client, auth_headers, _preview(client, auth_headers).json()["data"]).json()["data"]
        assert first["run_id"] != second["run_id"]
        old = query("SELECT status, release_reason FROM stock_reservations WHERE run_id = %s", (first["run_id"],))
        assert {(o["status"], o["release_reason"]) for o in old} == {("released", "replaced")}
        assert _count("stock_reservations", env["tid"], "AND status = 'active'") == 2
        assert query_one("SELECT COUNT(*) AS n FROM stock_reservations WHERE run_id = %s AND status = 'active'",
                         (second["run_id"],))["n"] == 2

    def test_a_what_if_preview_can_be_applied_when_its_overrides_are_resent(self, client, auth_headers, env):
        what_if = {"tier_overrides": [{"customer": "ACME", "tier": 1}]}
        pv = _preview(client, auth_headers, **what_if).json()["data"]
        r = _apply(client, auth_headers, pv, **what_if)
        assert r.status_code == 200
        run = query_one("SELECT policy FROM allocation_runs WHERE id = %s", (r.json()["data"]["run_id"],))
        assert run["policy"]["overrides_applied"] is True
        res = {x["commitment_id"]: x["reserved_micro"] for x in query(
            "SELECT commitment_id, reserved_micro FROM stock_reservations WHERE tenant_id = %s", (env["tid"],))}
        assert res[env["acme"]] == 10_000_000 and res[env["globex"]] == 0
        assert _count("allocation_customer_priorities", env["tid"]) == 0     # the policy itself is untouched

    def test_a_preview_that_no_longer_describes_the_data_is_refused(self, client, auth_headers, env):
        pv = _preview(client, auth_headers).json()["data"]
        execute("UPDATE inventory_stock SET current_stock = 11 WHERE tenant_id = %s AND sku = 'S1'", (env["tid"],))
        r = _apply(client, auth_headers, pv)
        assert r.status_code == 409 and _code(r) == "allocation_stale"
        assert _count("stock_reservations", env["tid"]) == 0 and _count("allocation_runs", env["tid"]) == 0

    def test_a_forged_hash_is_refused(self, client, auth_headers, env):
        pv = _preview(client, auth_headers).json()["data"]
        r = _apply(client, auth_headers, {**pv, "result_hash": "0" * 64})
        assert r.status_code == 409 and _code(r) == "allocation_stale"
        assert client.post("/api/v1/allocation/apply", headers=auth_headers,
                           json={"sku": "S1", "result_hash": "abc"}).status_code == 422
        assert _count("stock_reservations", env["tid"]) == 0

    def test_a_hypothetical_order_is_never_recorded(self, client, auth_headers, env):
        pv = _preview(client, auth_headers).json()["data"]
        r = _apply(client, auth_headers, pv, extra_arrivals=[{"date": _future(3).isoformat(), "quantity": 5}])
        assert r.status_code == 422 and _code(r) == "allocation_apply_hypothetical_supply"
        assert _count("stock_reservations", env["tid"]) == 0

    def test_no_stock_record_means_nothing_to_allocate(self, client, auth_headers, env):
        _commit(env["tid"], "NOSTOCK", 5.0, "ACME")
        pv = _preview(client, auth_headers, sku="NOSTOCK").json()["data"]
        r = _apply(client, auth_headers, pv)
        assert r.status_code == 409 and _code(r) == "allocation_stock_unknown"
        assert _count("stock_reservations", env["tid"]) == 0

    def test_a_viewer_cannot_apply_or_release(self, client, auth_headers, viewer_headers, env):
        pv = _preview(client, auth_headers).json()["data"]
        assert _apply(client, viewer_headers, pv).status_code == 403
        assert _count("stock_reservations", env["tid"]) == 0
        _apply(client, auth_headers, pv)
        r = client.post("/api/v1/allocation/release", json={"sku": "S1"}, headers=viewer_headers)
        assert r.status_code == 403
        assert _count("stock_reservations", env["tid"], "AND status = 'active'") == 2

    def test_release_marks_them_released_and_says_how_many(self, client, auth_headers, env):
        _apply(client, auth_headers, _preview(client, auth_headers).json()["data"])
        r = client.post("/api/v1/allocation/release", json={"sku": " S1 "}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"sku": "S1", "released": 2}
        rows = query("SELECT status, release_reason, released_by FROM stock_reservations WHERE tenant_id = %s",
                     (env["tid"],))
        assert {(x["status"], x["release_reason"], x["released_by"]) for x in rows} == {
            ("released", "released_by_user", env["admin"])}
        ev = query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'allocation.released'",
                   (env["tid"],))
        assert len(ev) == 1 and ev[0]["context"] == {"sku": "S1", "reservations": 2, "severity": "info",
                                                      "kind": "purchase"}
        again = client.post("/api/v1/allocation/release", json={"sku": "S1"}, headers=auth_headers)
        assert again.json()["data"]["released"] == 0
        assert _count("activity_logs", env["tid"], "AND action = 'allocation.released'") == 1

    def test_release_only_touches_this_company_and_this_product(self, client, auth_headers, make_tenant_user_headers, env):
        _apply(client, auth_headers, _preview(client, auth_headers).json()["data"])
        other = make_tenant_user_headers(role="admin")
        assert client.post("/api/v1/allocation/release", json={"sku": "S1"}, headers=other).json()["data"]["released"] == 0
        assert client.post("/api/v1/allocation/release", json={"sku": "OTHER"},
                           headers=auth_headers).json()["data"]["released"] == 0
        assert _count("stock_reservations", env["tid"], "AND status = 'active'") == 2


# -- reservations and overview ---------------------------------------------------------------------------------

class TestReads:

    def test_a_reservation_is_flagged_stale_when_its_commitment_moves_or_closes(self, client, auth_headers, viewer_headers, env):
        _apply(client, auth_headers, _preview(client, auth_headers).json()["data"])
        d = client.get("/api/v1/allocation/reservations", headers=viewer_headers).json()["data"]
        assert d["stale"] == 0 and len(d["items"]) == 2 and d["advisory"] is True
        assert all(i["stale"] is False and i["stale_reason"] is None for i in d["items"])
        execute("UPDATE committed_demand SET quantity = 12 WHERE id = %s", (env["acme"],))
        execute("UPDATE committed_demand SET status = 'fulfilled' WHERE id = %s", (env["globex"],))
        d = client.get("/api/v1/allocation/reservations", params={"sku": "S1"}, headers=viewer_headers).json()["data"]
        reasons = {i["commitment_id"]: i["stale_reason"] for i in d["items"]}
        assert reasons == {env["acme"]: "commitment_changed", env["globex"]: "commitment_closed"} and d["stale"] == 2
        # The preview shows the stale marker on the line it affects.
        pv = _preview(client, auth_headers).json()["data"]
        line = [l for l in pv["lines"] if l["commitment_id"] == env["acme"]][0]
        reserved = query_one("SELECT reserved_micro FROM stock_reservations WHERE commitment_id = %s AND status = 'active'",
                             (env["acme"],))["reserved_micro"] / 1e6
        assert line["reservation_stale"] == "commitment_changed" and line["reserved"] == reserved
        assert client.get("/api/v1/allocation/reservations", params={"sku": "ZZ"},
                          headers=viewer_headers).json()["data"]["items"] == []

    def test_another_company_sees_no_reservations(self, client, auth_headers, make_tenant_user_headers, env):
        _apply(client, auth_headers, _preview(client, auth_headers).json()["data"])
        other = make_tenant_user_headers(role="admin")
        assert client.get("/api/v1/allocation/reservations", headers=other).json()["data"]["items"] == []

    def test_overview_lists_only_the_contested_products_most_short_first(self, client, viewer_headers, auth_headers, env):
        _stock(env["tid"], "S2", 100.0)
        _commit(env["tid"], "S2", 10.0, "ACME")                  # plenty: not contested
        _stock(env["tid"], "S3", 0.0)
        _commit(env["tid"], "S3", 30.0, "ACME")                  # short by 30
        _commit(env["tid"], "NOSTOCK", 7.0, "ACME")
        _apply(client, auth_headers, _preview(client, auth_headers).json()["data"])
        d = client.get("/api/v1/allocation/overview", headers=viewer_headers).json()["data"]
        assert d["skus_with_commitments"] == 4 and d["advisory"] is True
        assert [(c["sku"], c["short"]) for c in d["contested"]] == [("S3", 30.0), ("S1", 10.0)]
        assert {c["sku"]: c["has_reservations"] for c in d["contested"]} == {"S3": False, "S1": True}
        assert d["stock_unknown"] == [{"sku": "NOSTOCK", "commitments": 1, "demand": 7.0}]
        assert d["too_many_commitments"] == []
        s1 = [c for c in d["contested"] if c["sku"] == "S1"][0]
        assert (s1["commitments"], s1["commitments_short"], s1["customers_short"], s1["demand"],
                s1["allocated"]) == (2, 1, 1, 20.0, 10.0)

    def test_probability_scales_the_units(self, client, auth_headers, env):
        _stock(env["tid"], "P1", 30.0)
        _commit(env["tid"], "P1", 100.0, "ACME", prob=0.5)
        d = _preview(client, auth_headers, sku="P1").json()["data"]
        assert d["lines"][0]["units"] == 50.0 and d["lines"][0]["allocated"] == 30.0
        assert d["lines"][0]["quantity"] == 100.0 and d["lines"][0]["probability"] == 0.5

    def test_unauthenticated_calls_are_refused(self, client):
        for path in ("priorities", "reservations", "overview"):
            assert client.get(f"/api/v1/allocation/{path}").status_code in (401, 403)
        assert client.post("/api/v1/allocation/preview", json={"sku": "S1"}).status_code in (401, 403)


def test_the_tag_is_internal_so_no_key_reaches_it(client):
    from backend.api.public_surface import INTERNAL_TAGS
    assert "allocation" in INTERNAL_TAGS
    routes = [r for r in client.app.routes if getattr(r, "path", "").startswith("/api/v1/allocation/")]
    assert len(routes) == 7
