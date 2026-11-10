"""The constrained purchase plan, one constraint at a time and together.

Every expected quantity here is worked out by hand in the test's docstring or
comment; the solver must land on exactly that number.
"""
import pytest

from forecasting_core.business import purchase_constraints as pc
from forecasting_core.business.purchase_constraints import (
    BudgetCap, PlanLine, PriceTier, SupplierTerms, plan_purchases)


def need(key, qty, cost=10.0, signal="PEDIR_YA", supplier="S", **kw):
    return PlanLine(key=key, sku=key, supplier=supplier, kind="need", signal=signal,
                    need_qty=qty, unit_cost=cost, **kw)


def soon(key, qty, cost=5.0, supplier="S", **kw):
    return PlanLine(key=key, sku=key, supplier=supplier, kind="soon", signal="OK",
                    need_qty=qty, unit_cost=cost, **kw)


def by_key(result):
    return {ln["key"]: ln for ln in result.lines}


def binding(result, code):
    return next((b for b in result.binding if b["constraint"] == code), None)


class TestNoConstraint:

    def test_plan_is_the_need_and_nothing_binds(self):
        r = plan_purchases([need("A", 37), need("B", 5, signal="PEDIR_PRONTO")])
        assert r.status == "optimal"
        assert by_key(r)["A"]["planned_qty"] == 37 and by_key(r)["B"]["planned_qty"] == 5
        assert r.binding == [] and r.warnings == []

    def test_nothing_to_plan(self):
        r = plan_purchases([])
        assert r.status == "optimal" and r.lines == [] and r.binding == []


class TestMoqAndCasePack:

    def test_moq_raises_the_order_and_says_by_how_much(self):
        # need 37, MOQ 50 -> 50; the MOQ added 13 units = 130 at 10 each.
        r = plan_purchases([need("A", 37, moq=50)])
        line = by_key(r)["A"]
        assert line["planned_qty"] == 50 and line["reasons"] == ["moq"]
        b = binding(r, "moq")
        assert (b["products"], b["units"], b["value"]) == (1, 13, 130)

    def test_case_pack_rounds_to_whole_cases(self):
        # need 37 in cases of 12 -> 4 cases = 48; 11 units added.
        r = plan_purchases([need("A", 37, case_pack=12)])
        assert by_key(r)["A"]["planned_qty"] == 48
        assert by_key(r)["A"]["reasons"] == ["case_pack"]
        assert binding(r, "case_pack")["units"] == 11

    def test_moq_then_cases(self):
        # need 37 -> MOQ 40 (+3) -> cases of 12: 48 (+8).
        r = plan_purchases([need("A", 37, moq=40, case_pack=12)])
        assert by_key(r)["A"]["planned_qty"] == 48
        assert binding(r, "moq")["units"] == 3
        assert binding(r, "case_pack")["units"] == 8


class TestPriceBreaks:

    def test_steps_up_when_the_discount_beats_the_holding(self):
        # need 90 at 10; from 100 on, 9. Buying 100: credit 100 x 1 = 100 of
        # saving against 10 extra units x 0.05 holding = 0.5. Steps up to
        # exactly 100 (not to the 200 guard: units past the tier minimum earn
        # no discount credit, only holding).
        r = plan_purchases([need("A", 90, holding_per_unit=0.05, max_qty=200,
                                 price_tiers=(PriceTier(100, 9.0),))])
        line = by_key(r)["A"]
        assert line["planned_qty"] == 100 and line["unit_price"] == 9.0
        assert line["value"] == 900.0 and line["reasons"] == ["price_break"]
        assert binding(r, "price_break")["saving"] == 100.0

    def test_does_not_step_up_when_holding_costs_more(self):
        # tier 100 at 9.9: saving 100 x 0.1 = 10; holding 10 units x 2 = 20.
        r = plan_purchases([need("A", 90, holding_per_unit=2.0, max_qty=200,
                                 price_tiers=(PriceTier(100, 9.9),))])
        assert by_key(r)["A"]["planned_qty"] == 90
        assert by_key(r)["A"]["unit_price"] == 10.0
        assert binding(r, "price_break") is None

    def test_never_steps_up_past_the_coverage_guard(self):
        # The tier would save 100, but 100 units is more than the 95 the
        # product can hold without turning SOBRESTOCK.
        r = plan_purchases([need("A", 90, holding_per_unit=0.0, max_qty=95,
                                 price_tiers=(PriceTier(100, 9.0),))])
        assert by_key(r)["A"]["planned_qty"] == 90

    def test_need_already_in_the_tier_is_priced_at_it(self):
        r = plan_purchases([need("A", 120, price_tiers=(PriceTier(100, 9.0),))])
        line = by_key(r)["A"]
        assert line["planned_qty"] == 120 and line["unit_price"] == 9.0
        assert line["value"] == 1080.0
        assert binding(r, "price_break")["saving"] == 120.0


class TestBudget:

    def test_pedir_ya_first_then_best_value_per_money(self):
        """Budget 150, three lines of 10 units at 10 each (300 in all).
        A and B are PEDIR_YA, C PEDIR_PRONTO. A sells at 30, B at 12: per
        money spent A covers more lost sales, so A is covered whole (100) and
        B gets the 50 left (5 units). C stays uncovered."""
        r = plan_purchases(
            [need("A", 10, sale_price=30.0), need("B", 10, sale_price=12.0),
             need("C", 10, sale_price=50.0, signal="PEDIR_PRONTO")],
            budgets=[BudgetCap("bud", 150.0, frozenset({"A", "B", "C"}))])
        lines = by_key(r)
        assert (lines["A"]["planned_qty"], lines["B"]["planned_qty"], lines["C"]["planned_qty"]) == (10, 5, 0)
        assert lines["B"]["uncovered_qty"] == 5 and lines["C"]["uncovered_qty"] == 10
        b = binding(r, "budget")
        assert b["stays"] == {"PEDIR_YA": 1, "PEDIR_PRONTO": 1}
        assert b["partial"] == 1 and b["units"] == 15 and b["value"] == 150.0
        assert r.budgets == [{"key": "bud", "remaining": 150.0, "used": 150.0,
                              "left": 0.0, "binding": True}]

    def test_budget_never_buys_below_the_moq(self):
        # need 10, MOQ 20 at 10 each = 200 > 150: a partial order under the
        # MOQ is no order, so nothing is bought and the line stays uncovered.
        r = plan_purchases([need("A", 10, moq=20)],
                           budgets=[BudgetCap("bud", 150.0, frozenset({"A"}))])
        assert by_key(r)["A"]["planned_qty"] == 0
        assert binding(r, "budget")["stays"]["PEDIR_YA"] == 1

    def test_budget_only_caps_its_own_scope(self):
        r = plan_purchases([need("A", 10), need("B", 10, supplier="T")],
                           budgets=[BudgetCap("bud", 0.0, frozenset({"A"}))])
        assert by_key(r)["A"]["planned_qty"] == 0 and by_key(r)["B"]["planned_qty"] == 10

    def test_ample_budget_changes_nothing(self):
        plain = plan_purchases([need("A", 37, moq=40)])
        capped = plan_purchases([need("A", 37, moq=40)],
                                budgets=[BudgetCap("bud", 1e6, frozenset({"A"}))])
        assert by_key(capped)["A"]["planned_qty"] == by_key(plain)["A"]["planned_qty"] == 40
        assert binding(capped, "budget") is None

    def test_a_line_with_no_cost_is_never_free_under_a_budget(self):
        r = plan_purchases([need("A", 10, cost=None)],
                           budgets=[BudgetCap("bud", 1e6, frozenset({"A"}))])
        assert by_key(r)["A"]["planned_qty"] == 0
        assert by_key(r)["A"]["reasons"] == ["cost_unknown"]
        assert {"code": "cost_unknown_in_budget", "params": {"count": 1}} in r.warnings

    def test_a_line_with_no_cost_and_no_budget_is_planned(self):
        r = plan_purchases([need("A", 10, cost=None)])
        assert by_key(r)["A"]["planned_qty"] == 10 and by_key(r)["A"]["value"] is None


class TestSupplierMinimum:

    def test_minimum_value_is_reached_on_the_cheapest_line_to_hold(self):
        """A 10 at 10 + B 10 at 5 = 150; the supplier takes 250 or more. The
        missing 100 is 20 units of B (holding 0.1 each = 2) rather than 10 of
        A (holding 1 each = 10). Plan: A 10, B 30, value exactly 250."""
        r = plan_purchases(
            [need("A", 10, holding_per_unit=1.0, max_qty=100),
             need("B", 10, cost=5.0, holding_per_unit=0.1, max_qty=100)],
            suppliers=[SupplierTerms("S", min_order_value=250.0)])
        lines = by_key(r)
        assert lines["A"]["planned_qty"] == 10 and lines["B"]["planned_qty"] == 30
        assert r.suppliers[0]["value"] == 250.0
        assert lines["B"]["reasons"] == ["supplier_minimum"]
        assert binding(r, "supplier_minimum")["units"] == 20

    def test_minimum_units(self):
        r = plan_purchases(
            [need("A", 10, holding_per_unit=1.0, max_qty=100),
             need("B", 10, cost=5.0, holding_per_unit=0.1, max_qty=100)],
            suppliers=[SupplierTerms("S", min_order_units=50.0)])
        assert by_key(r)["A"]["planned_qty"] == 10 and by_key(r)["B"]["planned_qty"] == 40

    def test_minimum_is_met_at_the_price_the_supplier_invoices(self):
        """A needs 90 at 10; from 100 on the price is 9; the supplier's
        minimum is 950. 95 units at 10 would 'reach' 950 at the base price,
        but 95 is invoiced at 10 = 950 — valid; 100 units invoice 900 < 950.
        So the cheapest valid plan is 95 units at 10 (holding only)."""
        r = plan_purchases(
            [need("A", 90, holding_per_unit=0.01, max_qty=95,
                  price_tiers=(PriceTier(100, 9.0),))],
            suppliers=[SupplierTerms("S", min_order_value=950.0)])
        line = by_key(r)["A"]
        assert line["planned_qty"] == 95 and line["unit_price"] == 10.0
        assert line["value"] == 950.0

    def test_an_order_past_a_break_cannot_be_counted_at_the_base_price(self):
        """Need 90 at 10, from 100 on 9, guard 95, minimum 1000. Below 100 the
        most S invoices is 99 x 10 = 990 < 1000, and 100 units invoice only
        900. The smallest order that really reaches 1000 is 112 x 9 = 1008.
        (A model that let 100 units count at 10 would stop at 100.)"""
        r = plan_purchases(
            [need("A", 90, holding_per_unit=0.01, max_qty=95,
                  price_tiers=(PriceTier(100, 9.0),))],
            suppliers=[SupplierTerms("S", min_order_value=1000.0)])
        line = by_key(r)["A"]
        assert line["planned_qty"] == 112 and line["unit_price"] == 9.0
        assert line["value"] == 1008.0

    def test_unpriced_minimum_value_is_not_imposed_and_said(self):
        r = plan_purchases([need("A", 10, cost=None)],
                           suppliers=[SupplierTerms("S", min_order_value=500.0)])
        assert by_key(r)["A"]["planned_qty"] == 10
        assert {"code": "supplier_minimum_value_unpriced", "params": {"supplier": "S"}} in r.warnings


class TestContainer:

    def test_containers_are_whole_and_paid_space_carries_soon_products(self):
        """Container of 10 m3 at 100. A needs 30 units of 0.5 m3 = 15 m3 -> 2
        containers, 5 m3 free. B (soon, 8 units x 0.5 = 4 m3) fits in the
        space already paid for: each unit saves 100 x 0.05 = 5 of later
        freight and costs 0.1 to hold early, so it rides along."""
        r = plan_purchases(
            [need("A", 30, unit_volume=0.5),
             soon("B", 8, unit_volume=0.5, early_holding_per_unit=0.1, early_days=6)],
            suppliers=[SupplierTerms("S", capacity_volume=10.0, shipment_cost=100.0)])
        lines = by_key(r)
        assert lines["A"]["planned_qty"] == 30 and lines["B"]["planned_qty"] == 8
        sup = r.suppliers[0]
        assert sup["containers"] == 2 and sup["volume"] == 19.0 and sup["fill_volume"] == 0.95
        c = binding(r, "container")
        assert c["suppliers"][0]["containers"] == 2 and c["suppliers"][0]["shipment_cost"] == 200.0

    def test_a_product_that_would_need_another_container_stays(self):
        # 30 x 0.5 = 15 m3 already needs 2; B would add 6 m3 -> a third one.
        r = plan_purchases(
            [need("A", 30, unit_volume=0.5),
             soon("B", 12, unit_volume=0.5, early_holding_per_unit=0.1)],
            suppliers=[SupplierTerms("S", capacity_volume=10.0, shipment_cost=100.0)])
        assert by_key(r)["B"]["planned_qty"] == 0
        assert r.suppliers[0]["containers"] == 2

    def test_weight_capacity(self):
        # 40 units x 30 kg = 1200 kg; trucks of 1000 kg -> 2.
        r = plan_purchases([need("A", 40, unit_weight=30.0)],
                           suppliers=[SupplierTerms("S", capacity_weight=1000.0)])
        assert r.suppliers[0]["containers"] == 2 and r.suppliers[0]["fill_weight"] == 0.6

    def test_missing_size_is_said(self):
        r = plan_purchases([need("A", 10), need("B", 10, unit_volume=1.0)],
                           suppliers=[SupplierTerms("S", capacity_volume=33.0)])
        assert {"code": "container_missing_size", "params": {"supplier": "S", "count": 1}} in r.warnings


class TestJointReplenishment:

    def test_brings_forward_when_it_saves_a_shipment(self):
        """Shipment 50. B would need its own shipment in 5 days; holding its
        20 units early costs 20 x 0.5 = 10 < 50. B rides along."""
        r = plan_purchases(
            [need("A", 10), soon("B", 20, early_holding_per_unit=0.5, early_days=5)],
            suppliers=[SupplierTerms("S", shipment_cost=50.0)])
        lines = by_key(r)
        assert lines["B"]["planned_qty"] == 20 and lines["B"]["reasons"] == ["joint_replenishment"]
        j = binding(r, "joint_replenishment")
        assert j["shipments_saved"] == 1 and j["shipment_cost_saved"] == 50.0

    def test_does_not_when_holding_early_costs_more(self):
        # 20 x 3 = 60 > 50.
        r = plan_purchases(
            [need("A", 10), soon("B", 20, early_holding_per_unit=3.0)],
            suppliers=[SupplierTerms("S", shipment_cost=50.0)])
        assert by_key(r)["B"]["planned_qty"] == 0
        assert binding(r, "joint_replenishment") is None

    def test_saves_the_shipment_only_if_every_soon_product_comes(self):
        """B costs 10 early, C 45: bringing both (55) saves one 50 shipment —
        not worth it; bringing B alone saves nothing (C still ships later)."""
        r = plan_purchases(
            [need("A", 10), soon("B", 10, early_holding_per_unit=1.0),
             soon("C", 10, early_holding_per_unit=4.5)],
            suppliers=[SupplierTerms("S", shipment_cost=50.0)])
        assert by_key(r)["B"]["planned_qty"] == 0 and by_key(r)["C"]["planned_qty"] == 0

    def test_soon_products_never_create_a_shipment_of_their_own(self):
        r = plan_purchases([need("A", 10, supplier="T"),
                            soon("B", 20, early_holding_per_unit=0.0)],
                           suppliers=[SupplierTerms("S", shipment_cost=50.0)])
        assert by_key(r)["B"]["planned_qty"] == 0

    def test_soon_products_fill_a_minimum_before_padding_a_need(self):
        """Minimum 200: A 10 x 10 = 100 is short by 100. B (soon, 20 x 5 =
        100, early holding 0.01/unit) fills it for 0.2; padding A would cost
        holding 1/unit."""
        r = plan_purchases(
            [need("A", 10, holding_per_unit=1.0, max_qty=100),
             soon("B", 20, early_holding_per_unit=0.01)],
            suppliers=[SupplierTerms("S", min_order_value=200.0)])
        assert by_key(r)["A"]["planned_qty"] == 10 and by_key(r)["B"]["planned_qty"] == 20


class TestTogether:

    def test_budget_against_a_supplier_minimum(self):
        """S takes 300 or more; the budget left is 200. A (S, 10 x 10) cannot
        be ordered at all; D (T, 15 x 10 = 150) fits. The plan says the budget
        is what left A in PEDIR_YA."""
        r = plan_purchases(
            [need("A", 10, max_qty=100), need("D", 15, supplier="T")],
            suppliers=[SupplierTerms("S", min_order_value=300.0)],
            budgets=[BudgetCap("bud", 200.0, frozenset({"A", "D"}))])
        lines = by_key(r)
        assert lines["A"]["planned_qty"] == 0 and lines["D"]["planned_qty"] == 15
        assert binding(r, "budget")["stays"]["PEDIR_YA"] == 1
        assert binding(r, "budget")["skus"] == ["A"]

    def test_all_constraints_at_once(self):
        """Supplier S: minimum 1000, containers of 20 m3 at 300.
        A: need 37, MOQ 40, cases of 12 -> 48 (4.8 m3 at 0.1), price 10 (480).
        B: need 50 at 8, from 60 on 7 (holding 0.01) -> 60 x 7 = 420 (6 m3).
        C: soon, 10 x 5 = 50 (1 m3), early holding 0.1 each.
        48 + 60 + 10 units = 11.8 m3: one container. Value 480 + 420 + 50 =
        950 < 1000, so at least 50 more (8 units of B at 7: the cheapest to
        hold, already in its tier). The container is paid for and has room:
        each extra unit of B saves 300 x 0.1/20 = 1.5 of later freight and
        costs 0.01 to hold, so B keeps filling it until the budget stops it:
        (1100 - 480 - 50) / 7 = 81.4 -> B = 81, value 480 + 567 + 50 = 1097,
        13.9 m3 in one container. Of B's 31 units above its need: 10 the
        price break, 8 the supplier minimum, 13 the container."""
        r = plan_purchases(
            [need("A", 37, moq=40, case_pack=12, unit_volume=0.1, holding_per_unit=0.5, max_qty=200),
             need("B", 50, cost=8.0, unit_volume=0.1, holding_per_unit=0.01, max_qty=200,
                  price_tiers=(PriceTier(60, 7.0),)),
             soon("C", 10, unit_volume=0.1, early_holding_per_unit=0.1)],
            suppliers=[SupplierTerms("S", min_order_value=1000.0, capacity_volume=20.0,
                                     shipment_cost=300.0)],
            budgets=[BudgetCap("bud", 1100.0, frozenset({"A", "B", "C"}))])
        lines = by_key(r)
        assert (lines["A"]["planned_qty"], lines["B"]["planned_qty"], lines["C"]["planned_qty"]) == (48, 81, 10)
        assert lines["B"]["unit_price"] == 7.0
        assert r.suppliers[0]["containers"] == 1 and r.suppliers[0]["value"] == 1097.0
        assert r.suppliers[0]["volume"] == pytest.approx(13.9)
        # No need was left uncovered, so the budget is not reported as binding.
        assert binding(r, "budget") is None
        assert lines["A"]["reasons"] == ["moq", "case_pack"]
        assert lines["B"]["reasons"] == ["price_break", "supplier_minimum", "container_fill"]
        assert binding(r, "price_break")["units"] == 10
        assert binding(r, "supplier_minimum")["units"] == 8
        assert binding(r, "container_fill")["units"] == 13
        assert lines["C"]["reasons"] == ["joint_replenishment"]

    def test_container_fill_stops_at_the_coverage_guard(self):
        """Same freight credit, no budget: B fills paid space only up to the
        units it can sell within its guard (100), never past it."""
        r = plan_purchases(
            [need("B", 50, cost=8.0, unit_volume=0.1, holding_per_unit=0.01, max_qty=100)],
            suppliers=[SupplierTerms("S", capacity_volume=20.0, shipment_cost=300.0)])
        assert by_key(r)["B"]["planned_qty"] == 100
        assert by_key(r)["B"]["reasons"] == ["container_fill"]


class TestUnsolved:

    def test_a_solver_failure_returns_each_line_at_its_floor_and_says_so(self, monkeypatch):
        monkeypatch.setattr(pc, "_solve", lambda *a, **k: None)
        r = plan_purchases([need("A", 37, moq=40), soon("B", 5)],
                           budgets=[BudgetCap("bud", 10.0, frozenset({"A"}))])
        assert r.status == "unsolved"
        assert by_key(r)["A"]["planned_qty"] == 40 and by_key(r)["B"]["planned_qty"] == 0
        assert {"code": "constraints_not_applied", "params": {}} in r.warnings
        assert r.binding == []


def test_duplicate_keys_refused():
    with pytest.raises(ValueError):
        plan_purchases([need("A", 1), need("A", 2)])
