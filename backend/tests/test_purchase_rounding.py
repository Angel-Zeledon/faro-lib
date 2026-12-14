"""Purchase-rule rounding (supply-chain audit, scenario S4).

One order quantity, three screens: the panel (`_calc_recommended`), the
constrained plan (`purchase_plan_service`) and `/optimize`. They have to agree
on the supplier's minimum and box, and float noise must not cost a whole box.
"""
from uuid import uuid4

import pytest

from backend.inventory import service as inv_svc
from backend.inventory.service import _calc_recommended, _aggregate_stock_rows_by_sku


def _rec(moq, case_pack, need=37.0):
    """A net need of exactly `need`: no demand, the buyer's own minimum is the floor."""
    return _calc_recommended(current_stock=0.0, avg_daily=0.0, avg_std=0.0, lead_time=1,
                             moq=moq, service_level=0.95, min_stock=need, case_pack=case_pack)


class TestS4Table:
    def test_need_37_case_24_moq_1_is_two_boxes(self):
        assert _rec(1, 24) == 48.0

    def test_no_case_pack_keeps_the_need(self):
        assert _rec(1, None) == 37.0

    def test_moq_100_with_case_24_is_five_boxes(self):
        assert _rec(100, 24) == 120.0

    def test_moq_50_with_case_24_is_three_boxes(self):
        assert _rec(50, 24) == 72.0

    def test_need_zero_is_zero(self):
        assert _rec(100, 24, need=0.0) == 0.0


class TestFloatNoise:
    def test_float_noise_above_a_box_multiple_is_not_a_new_box(self):
        assert 0.1 * 3 * 160 != 48.0  # 48.00000000000001
        assert _calc_recommended(0.0, 0.1 * 3, 0.0, 160, 1, case_pack=24) == 48.0

    def test_noise_in_the_moq_branch_does_not_round_up_a_whole_unit(self):
        # MOQ 1 is the branch that used to `ceil` the raw need before the box
        # rounding saw it: 48.00000000000001 became 49 and then 72.
        assert _rec(1, 24, need=48.00000000000001) == 48.0
        assert _rec(1, None, need=48.00000000000001) == 48.0

    def test_a_real_fraction_still_rounds_up(self):
        assert _rec(1, None, need=37.2) == 38.0
        assert _rec(1, 24, need=48.1) == 72.0


class TestAggregateCasePack:
    def _rows(self):
        return [
            {"sku": "A", "warehouse": "principal", "current_stock": 5, "min_stock": 0,
             "case_pack": None, "shelf_life_days": None},
            {"sku": "A", "warehouse": "norte", "current_stock": 7, "min_stock": 0,
             "case_pack": 24, "shelf_life_days": None},
        ]

    def test_case_pack_comes_from_a_non_representative_row(self):
        out = _aggregate_stock_rows_by_sku(self._rows(), "principal")
        assert out["A"]["warehouse"] == "principal"
        assert out["A"]["case_pack"] == 24

    def test_the_representative_own_case_pack_wins(self):
        rows = self._rows()
        rows[0]["case_pack"] = 12
        assert _aggregate_stock_rows_by_sku(rows, "principal")["A"]["case_pack"] == 12

    def test_zero_or_missing_everywhere_stays_missing(self):
        rows = self._rows()
        rows[1]["case_pack"] = 0
        assert not _aggregate_stock_rows_by_sku(rows, "principal")["A"].get("case_pack")


def test_panel_and_constrained_plan_agree_on_the_case_pack(test_tenant):
    from backend.inventory import purchase_plan_service as plan
    tid = test_tenant["id"]
    sku = f"SKU-{uuid4().hex[:8].upper()}"
    inv_svc.upsert_stock(tid, sku, {"current_stock": 5.0, "warehouse": "principal"})
    inv_svc.upsert_stock(tid, sku, {"current_stock": 7.0, "warehouse": "norte", "case_pack": 24})
    stock_rows = inv_svc.list_stock(tid)
    from backend.inventory import warehouse_service as wh_svc
    default_wh = wh_svc.get_default_warehouse_name(tid)
    panel = _aggregate_stock_rows_by_sku(stock_rows, default_wh)[sku]
    attrs = plan._product_attributes(tid, default_wh)[sku]
    assert float(panel["case_pack"]) == attrs["case_pack"] == 24.0


class TestOptimizerRespectsCasePack:
    def _serialize(self, orders, planning):
        from forecasting_core.business.optimizer import OptimizationInput, OptimizationResult
        from backend.inventory.optimizer_service import serialize_optimization_result
        inp = OptimizationInput(
            skus=["S"], warehouses=["Norte", "Sur"], horizon=1,
            demand={("S", "Norte"): [0.0], ("S", "Sur"): [0.0]},
            stock0={("S", "Norte"): 0.0, ("S", "Sur"): 0.0},
            lead_time_buckets={"S": 0},
            holding_cost={"S": 1.0}, stockout_cost={"S": 10.0}, order_cost={"S": 1.0},
        )
        result = OptimizationResult(
            orders={("S", w, 1): q for w, q in orders.items()}, transfers={},
            inventory={}, shortages={}, total_cost=1.0, status="optimal")
        rows = [{"sku": "S", "warehouse": w, "unit_cost": 1.0, "supplier": "X"} for w in orders]
        out = serialize_optimization_result(inp, result, rows, planning=planning)
        return sum(o["qty"] for o in out["orders"]), out

    def test_total_is_a_multiple_of_the_case(self):
        total, _ = self._serialize({"Norte": 37.0}, {"S": {"moq": 1.0, "case_pack": 24.0}})
        assert total == 48

    def test_boxes_apply_after_the_moq_floor(self):
        total, _ = self._serialize({"Norte": 37.0}, {"S": {"moq": 50.0, "case_pack": 24.0}})
        assert total == 72

    def test_the_sku_total_is_rounded_once_across_warehouses(self):
        # 20 + 17 = 37 -> 48 in ONE order, not 24 + 24.
        total, _ = self._serialize({"Norte": 20.0, "Sur": 17.0},
                                   {"S": {"moq": 1.0, "case_pack": 24.0}})
        assert total == 48

    def test_without_a_case_pack_nothing_changes(self):
        total, _ = self._serialize({"Norte": 37.0}, {"S": {"moq": 1.0}})
        assert total == 37

    def test_resolve_planning_inputs_carries_the_case_pack(self, test_tenant):
        from backend.inventory.optimizer_service import resolve_planning_inputs
        tid = test_tenant["id"]
        sku = f"SKU-{uuid4().hex[:8].upper()}"
        inv_svc.upsert_stock(tid, sku, {"current_stock": 5.0, "case_pack": 24})
        planning = resolve_planning_inputs(tid, inv_svc.list_stock(tid))
        assert planning[sku]["case_pack"] == 24.0


class TestCasePackAliases:
    ALIASES = ["caja master", "Caja Máster", "caja maestra", "Empaque Master",
               "multiplo", "Múltiplo", "multiplo de compra", "unidades por caja",
               "Unidades por fardo", "unidades por bulto", "case pack", "Pack Size",
               "inner pack"]

    @pytest.mark.parametrize("header", ALIASES)
    def test_header_maps_to_case_pack(self, header):
        from backend.utils.stock_import import detect_mapping
        mapping = detect_mapping(["sku", "stock actual", header])
        assert mapping.get("case_pack") == header

    def test_empaque_alone_stays_the_unit_of_measure(self):
        # "empaque" already means the presentation text ("bolsa", "caja"), not a
        # number: stealing it would make every such cell a row error.
        from backend.utils.stock_import import detect_mapping
        mapping = detect_mapping(["sku", "empaque"])
        assert mapping.get("unit_of_measure") == "empaque"
        assert "case_pack" not in mapping

    def test_bare_pack_is_not_mapped(self):
        from backend.utils.stock_import import detect_mapping
        assert "case_pack" not in detect_mapping(["sku", "pack"])


class TestPOWarnings:
    def _log(self, tid, sku, qty, status="approved"):
        from backend.inventory import roi_service
        return roi_service.log_po_generation(
            tid, "sess-test",
            [{"sku": sku, "final_qty": qty, "recommended_qty": qty, "unit_cost": 1.0,
              "status": status, "supplier": "Acme"}])

    def _sku(self, tid, **data):
        sku = f"SKU-{uuid4().hex[:8].upper()}"
        inv_svc.upsert_stock(tid, sku, {"current_stock": 0.0, **data})
        return sku

    def test_below_moq_is_reported_not_blocked(self, test_tenant):
        tid = test_tenant["id"]
        sku = self._sku(tid, moq=100)
        po = self._log(tid, sku, 40)
        assert po["id"]
        assert {"sku": sku, "code": "below_moq"}.items() <= po["warnings"][0].items()
        assert [w["code"] for w in po["warnings"]] == ["below_moq"]

    def test_not_a_case_multiple_is_reported(self, test_tenant):
        tid = test_tenant["id"]
        sku = self._sku(tid, moq=1, case_pack=24)
        po = self._log(tid, sku, 37)
        assert [w["code"] for w in po["warnings"]] == ["not_case_multiple"]
        assert po["warnings"][0]["case_pack"] == 24.0

    def test_both_codes_can_apply_to_one_line(self, test_tenant):
        tid = test_tenant["id"]
        sku = self._sku(tid, moq=50, case_pack=24)
        po = self._log(tid, sku, 30)
        assert {w["code"] for w in po["warnings"]} == {"below_moq", "not_case_multiple"}

    def test_a_line_that_respects_the_rules_has_no_warnings(self, test_tenant):
        tid = test_tenant["id"]
        sku = self._sku(tid, moq=50, case_pack=24)
        assert self._log(tid, sku, 72)["warnings"] == []

    def test_rejected_lines_are_not_checked(self, test_tenant):
        tid = test_tenant["id"]
        sku = self._sku(tid, moq=50, case_pack=24)
        assert self._log(tid, sku, 0, status="rejected")["warnings"] == []

    def test_unknown_sku_has_nothing_to_break(self, test_tenant):
        assert self._log(test_tenant["id"], "NOT-IN-STOCK", 5)["warnings"] == []
