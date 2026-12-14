"""The "why" of a SKU names the method that set its safety stock.

An intermittent SKU's cushion is read from its own realised lead-time demand
(`method = "lead_time_sums"`); a smooth SKU keeps the normal formula. The row's
`calc_explanation.safety_stock_method` says which, the rule-based explanation
adds one line for the empirical case only, and a SKU with no measured band
carries `normal` with every other number untouched.
"""
import math

import pytest

from backend.advice import sku as advice_sku
from backend.inventory.service import _Q90_Z, _safety_stock_method, _z_for
from backend.tests.test_calibrated_cushion_reaches_semaforo import (
    LEAD_TIME, OFFSET_95, _risk, _rows, _session, _sku, _stock,
)

# The helpers above come from a module that plans over the lead time alone
# (its band is keyed at LEAD_TIME = 15 days and its cushions carry no lead-time
# spread); a module's `pytestmark` does not travel with an import, so the same
# opt-in is declared here. Without it the protection interval is 15 + 7 (the
# assumed weekly review), no band is keyed at 22 days, and the row falls back
# to the normal formula with the assumed spread on top.
pytestmark = pytest.mark.usefixtures("no_review_period", "no_lead_time_spread")


def test_a_lead_time_sums_band_is_named_on_the_row(test_tenant):
    sku = _sku()
    _stock(test_tenant, sku, 50.0)
    sid = _session(test_tenant, {sku: ("croston", _risk("croston"))})
    calc = _rows(test_tenant, sid)[sku]["calc_explanation"]
    assert calc["safety_stock_method"] == "lead_time_sums"
    assert calc["safety_stock"] == pytest.approx(OFFSET_95)


def test_other_measured_bands_name_their_own_method(test_tenant):
    sku = _sku()
    _stock(test_tenant, sku, 50.0)
    sid = _session(test_tenant, {sku: ("croston", _risk("croston", method="residual_bank"))})
    assert _rows(test_tenant, sid)[sku]["calc_explanation"]["safety_stock_method"] == "residual_bank"


def test_no_band_is_the_normal_formula_and_the_numbers_do_not_move(test_tenant):
    sku = _sku()
    _stock(test_tenant, sku, 50.0)
    sid = _session(test_tenant, {sku: ("croston", None)})
    calc = _rows(test_tenant, sid)[sku]["calc_explanation"]
    assert calc["safety_stock_method"] == "normal"
    classical = _z_for(0.95) * (1.0 / _Q90_Z) * math.sqrt(LEAD_TIME)
    assert calc["safety_stock"] == pytest.approx(classical, abs=0.01)


def test_the_label_is_decided_by_the_same_test_as_the_number():
    # A band that cannot be read at this lead time (no offsets) is the formula.
    broken = {"method": "lead_time_sums", "cumulative_offsets": {}}
    assert _safety_stock_method(broken, 15, 0.95) == "normal"
    assert _safety_stock_method(None, 15, 0.95) == "normal"
    assert _safety_stock_method(_risk("croston"), LEAD_TIME, 0.95) == "lead_time_sums"


def _item(method):
    calc = {"final_qty": 40, "antes_moq": 40, "lead_time_demand": 30, "safety_stock": 37.5,
            "current_stock": 50, "incoming": 0, "moq": 1}
    if method:
        calc["safety_stock_method"] = method
    return {"calc_explanation": calc, "signal": "PEDIR_YA", "recommended_qty": 40,
            "has_forecast": True, "supplier": "Prov"}


def _codes(method):
    return [ln["code"] for ln in advice_sku.rule_lines(_item(method), lambda v: str(v))]


def test_the_explanation_adds_the_empirical_line_only_for_that_method():
    assert _codes("lead_time_sums")[:2] == ["qty_breakdown", "safety_method_empirical"]
    # Smooth SKUs and rows without the field read exactly as they did.
    assert _codes("normal") == _codes(None)
    assert "safety_method_empirical" not in _codes("normal")
    assert "safety_method_empirical" not in _codes("residual_bank")
