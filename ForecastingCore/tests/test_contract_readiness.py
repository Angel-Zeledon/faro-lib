import pytest

from forecasting_core.contract.entities import all_entities
from forecasting_core.contract.readiness import (
    COMPONENT_INPUTS, COMPONENT_WEIGHTS, combined_weights, coverage, freshness,
    level, next_steps, q_for, score,
)


def test_profile_weights_sum_to_100():
    assert set(COMPONENT_WEIGHTS) == {f"C{i}" for i in range(1, 16)}
    assert all(sum(w[p] for w in COMPONENT_WEIGHTS.values()) == 100 for p in "DRM")


def test_combined_distribute_retail():
    w = combined_weights(["distribute", "retail"])
    assert w["C1"] == pytest.approx(1800 / 124)
    assert sum(w.values()) == pytest.approx(100)


def test_single_profile_is_its_own_weights():
    w = combined_weights(["manufacture"])
    assert w["C12"] == pytest.approx(16)


def test_only_sales_and_stock():
    assert score({"C1": 1.0, "C2": 1.0}, ["distribute"]) == 32
    assert level(32) == "initial"


def test_rule_lead_time_adds_half():
    assert score({"C1": 1.0, "C2": 1.0, "C4": 0.5}, ["distribute"]) == 37


@pytest.mark.parametrize("age,f", [(2, 1.0), (8, 0.5), (14, 0.0), (20, 0.0), (0, 1.0)])
def test_freshness_stock(age, f):
    assert freshness(age, 2) == pytest.approx(f)


def test_q_values():
    assert (q_for("supplier_rule"), q_for("derived"),
            q_for("derived", derived_from_assumed=True), q_for("preset")) == (0.5, 0.5, 0.0, 0.0)
    assert q_for("file") == q_for("sync") == q_for("user") == q_for("learned") == 1.0
    assert q_for("default") == 0.0 and q_for(None) == 0.0
    assert q_for("preset", confirmed=True) == 1.0


def test_levels():
    assert [level(s) for s in (0, 39, 40, 69, 70, 89, 90, 100)] == [
        "initial", "initial", "assumptions", "assumptions", "solid", "solid", "complete", "complete"]


def test_coverage_value_weighted():
    assert coverage([(100, 1.0), (300, 0.0)]) == pytest.approx(0.25)
    assert coverage([(100, 1.0)], f=0.5) == pytest.approx(0.5)
    assert coverage([]) == 0.0


def test_inputs_declared():
    assert "item_suppliers.lead_time_days" in COMPONENT_INPUTS["C4"]
    assert "suppliers.lead_time_std_days" in COMPONENT_INPUTS["C5"]
    assert {"item_suppliers.pack_size", "item_suppliers.moq", "suppliers.min_order_value",
            "suppliers.order_weekdays"} <= set(COMPONENT_INPUTS["C7"])
    assert set(COMPONENT_INPUTS["C10"]) == {"locations.role", "locations.parent_code", "lanes.lead_time_days"}
    assert "item_location_policy.service_level" in COMPONENT_INPUTS["C11"]


def test_every_input_resolves_to_a_registry_column_or_entity():
    ents = all_entities()
    for comp, inputs in COMPONENT_INPUTS.items():
        for name in inputs:
            if "." in name:
                ent, col = name.split(".", 1)
                assert ent in ents, (comp, name)
                ents[ent].column(col)
            else:
                assert name in ents, (comp, name)


def test_zero_cadence_rejected():
    with pytest.raises(ValueError):
        freshness(1, 0)


def test_coverage_clamps_negative():
    assert coverage([(100, 1.5), (-50, 1.0), (100, -1.0)]) == pytest.approx(0.5)


def test_next_steps_ranked_by_gap_times_exposure():
    steps = next_steps({"C1": 1.0, "C2": 1.0, "C4": 0.0, "C6": 0.0}, {"suppliers.lead_time_days": 4200.0, "item_suppliers.lead_time_days": 0.0, "item_suppliers.unit_cost": 100.0},
                       ["distribute"])
    assert steps[0]["component"] == "C4" and steps[0]["priority"] == pytest.approx(10 * 4200)
    assert steps[1]["component"] == "C6"
    assert all(s["component"] not in ("C1", "C2") for s in steps)
