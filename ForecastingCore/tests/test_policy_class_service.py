"""Hand-derived tests for ABC x XYZ matrix delta and the capital-vs-service curve (C11)."""
import pytest

from forecasting_core.policy.class_service import (
    LEVELS,
    SkuLoad,
    capital_service_curve,
    default_z,
    matrix_delta,
    safety_capital,
    validate_matrix,
)

Z = {0.90: 1.2816, 0.95: 1.645, 0.98: 2.054}


def z_stub(level: float) -> float:
    return Z[level]


def _skus():
    return [SkuLoad("S1", "A", "X", 40.0, 10.0), SkuLoad("S2", "A", "X", 60.0, 5.0)]


def test_levels_constant():
    assert LEVELS == (0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995)


def test_safety_capital_at_levels():
    # 0.95: SS = 1.645*40 = 65.8 and 1.645*60 = 98.7 ; capital 658 + 493.5 = 1151.5
    r = safety_capital(_skus(), lambda s: 0.95, z_stub)
    assert r.units == pytest.approx(164.5)
    assert r.capital == pytest.approx(1151.5)
    assert r.missing_cost == []
    # 0.98: SS = 82.16, 123.24 ; capital 821.6 + 616.2 = 1437.8
    assert safety_capital(_skus(), lambda s: 0.98, z_stub).capital == pytest.approx(1437.8)
    # 0.90: 51.264*10 + 76.896*5 = 512.64 + 384.48 = 897.12
    assert safety_capital(_skus(), lambda s: 0.90, z_stub).capital == pytest.approx(897.12)


def test_curve_marginals():
    pts = capital_service_curve(_skus(), levels=(0.90, 0.95, 0.98), z_fn=z_stub)
    assert [p.service_level for p in pts] == [0.90, 0.95, 0.98]
    assert [p.capital for p in pts] == pytest.approx([897.12, 1151.5, 1437.8])
    assert [p.safety_units for p in pts] == pytest.approx([128.16, 164.5, 205.4])
    assert pts[0].marginal_capital_per_pp is None
    assert pts[1].marginal_capital_per_pp == pytest.approx(50.876)    # (1151.5-897.12)/5
    assert pts[2].marginal_capital_per_pp == pytest.approx(95.4333, abs=1e-3)  # (1437.8-1151.5)/3
    assert not any(p.lower_bound for p in pts)


def test_matrix_delta():
    d = matrix_delta(_skus(), {("A", "X"): 0.95}, {("A", "X"): 0.98}, z_stub)
    assert d.skus_changed == 2
    assert d.capital_before == pytest.approx(1151.5)
    assert d.capital_after == pytest.approx(1437.8)
    assert d.delta == pytest.approx(286.3)   # 1437.8 - 1151.5
    cell = d.by_cell[("A", "X")]
    assert cell["skus"] == 2
    assert cell["capital_before"] == pytest.approx(1151.5)
    assert cell["capital_after"] == pytest.approx(1437.8)
    assert d.missing_cost == [] and d.lower_bound is False


def test_unchanged_cell_not_counted():
    skus = _skus() + [SkuLoad("S3", "B", "Y", 10.0, 1.0)]
    old = {("A", "X"): 0.95, ("B", "Y"): 0.90}
    new = {("A", "X"): 0.98, ("B", "Y"): 0.90}
    d = matrix_delta(skus, old, new, z_stub)
    assert d.skus_changed == 2
    assert ("B", "Y") not in d.by_cell
    # B.Y contributes 1.2816*10*1 = 12.816 to both totals and cancels in the delta
    assert d.capital_before == pytest.approx(1151.5 + 12.816)
    assert d.delta == pytest.approx(286.3)


def test_missing_cell_uses_fallback():
    # cell absent from old -> fallback 0.95 ; new says 0.98
    d = matrix_delta(_skus(), {}, {("A", "X"): 0.98}, z_stub)
    assert d.capital_before == pytest.approx(1151.5)
    assert d.skus_changed == 2


def test_missing_cost_reported():
    skus = _skus() + [SkuLoad("S9", "A", "X", 100.0, None)]
    r = safety_capital(skus, lambda s: 0.95, z_stub)
    assert r.units == pytest.approx(164.5 + 164.5)       # 1.645 * 100 = 164.5 added
    assert r.capital == pytest.approx(1151.5)           # no capital for the unknown cost
    assert r.missing_cost == ["S9"]
    pts = capital_service_curve(skus, levels=(0.90, 0.95), z_fn=z_stub)
    assert all(p.lower_bound for p in pts)
    d = matrix_delta(skus, {("A", "X"): 0.95}, {("A", "X"): 0.98}, z_stub)
    assert d.lower_bound is True
    assert d.missing_cost == ["S9"]
    assert d.skus_changed == 3


def test_empty_skus():
    r = safety_capital([], lambda s: 0.95, z_stub)
    assert (r.units, r.capital, r.missing_cost) == (0.0, 0.0, [])
    d = matrix_delta([], {}, {("A", "X"): 0.98}, z_stub)
    assert (d.skus_changed, d.capital_before, d.capital_after, d.delta) == (0, 0.0, 0.0, 0.0)
    assert d.missing_cost == [] and d.lower_bound is False and d.by_cell == {}
    pts = capital_service_curve([], levels=(0.90, 0.95), z_fn=z_stub)
    assert [p.capital for p in pts] == [0.0, 0.0] and not any(p.lower_bound for p in pts)


def test_default_z_matches_normal_table():
    assert default_z(0.95) == pytest.approx(1.6449, abs=1e-4)


def test_validate_matrix():
    assert validate_matrix({("A", "X"): 0.95, ("C", "X"): 0.90}) == []
    assert validate_matrix({("A", "X"): 0.40}) == ["level_out_of_range"]
    assert validate_matrix({("A", "X"): 0.9995}) == ["level_out_of_range"]
    assert validate_matrix({("A", "X"): 0.90, ("C", "X"): 0.93}) == ["not_monotone_in_abc"]
    # different XYZ columns are not compared
    assert validate_matrix({("A", "X"): 0.90, ("C", "Z"): 0.93}) == []


def test_by_cell_deltas_sum_to_total_delta():
    skus = _skus() + [SkuLoad("S3", "B", "Y", 10.0, 1.0), SkuLoad("S4", "C", "Z", 20.0, 2.0)]
    old = {("A", "X"): 0.95, ("B", "Y"): 0.90, ("C", "Z"): 0.95}
    new = {("A", "X"): 0.98, ("B", "Y"): 0.90, ("C", "Z"): 0.90}
    d = matrix_delta(skus, old, new, z_stub)
    assert set(d.by_cell) == {("A", "X"), ("C", "Z")}   # changed cells only
    # C.Z: before 1.645*20*2 = 65.8 ; after 1.2816*20*2 = 51.264
    assert d.by_cell[("C", "Z")]["capital_after"] == pytest.approx(51.264)
    assert sum(c["capital_after"] - c["capital_before"] for c in d.by_cell.values()) == pytest.approx(d.delta)
    assert d.delta == pytest.approx(286.3 + (51.264 - 65.8))


def test_curve_levels_must_be_strictly_ascending():
    with pytest.raises(ValueError):
        capital_service_curve(_skus(), levels=(0.90, 0.90), z_fn=z_stub)
    with pytest.raises(ValueError):
        capital_service_curve(_skus(), levels=(0.95, 0.90), z_fn=z_stub)
