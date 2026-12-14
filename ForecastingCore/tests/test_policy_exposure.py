import pytest

from forecasting_core.contract.readiness import COMPONENT_INPUTS
from forecasting_core.policy.exposure import BOUNDS, PARAM_TO_INPUT, exposure, param_bounds


def test_bounds():
    assert param_bounds("lead_time_days", 10) == (5, 20)
    assert param_bounds("lead_time_std_days", 0, lead_time=10) == (0, 5)
    assert param_bounds("service_level", 95) == (90.0, 98.0)


def test_other_bounds():
    assert param_bounds("review_period_days", 7) == (3.5, 14)
    assert param_bounds("moq", 10) == (1, 20)
    assert param_bounds("pack_size", 6) == (1, 12)
    assert param_bounds("production_lead_time_days", 4) == (2, 12)
    assert param_bounds("expected_arrival_days", 3, lead_time=10) == (0, 10)


def test_std_needs_lead_time():
    with pytest.raises(ValueError):
        param_bounds("lead_time_std_days", 0)
    with pytest.raises(KeyError):
        param_bounds("nope", 1)
    assert "service_level" in BOUNDS


def test_exposure():
    assert exposure(10, 100, 300) == 1000
    assert exposure(10, 300, 100) == 1000


def test_service_level_is_in_registry_percent():
    assert param_bounds("service_level", 99.0) == (90.0, 98.0)


def test_every_bound_maps_to_inputs_in_component_inputs():
    all_inputs = {n for names in COMPONENT_INPUTS.values() for n in names}
    assert set(PARAM_TO_INPUT) == set(BOUNDS)
    for param, inputs in PARAM_TO_INPUT.items():
        assert inputs and set(inputs) <= all_inputs, param
