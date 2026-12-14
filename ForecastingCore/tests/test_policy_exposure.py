import pytest

from forecasting_core.policy.exposure import BOUNDS, exposure, param_bounds


def test_bounds():
    assert param_bounds("lead_time_days", 10) == (5, 20)
    assert param_bounds("lead_time_std_days", 0, lead_time=10) == (0, 5)
    assert param_bounds("service_level", 0.95) == (0.90, 0.98)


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
