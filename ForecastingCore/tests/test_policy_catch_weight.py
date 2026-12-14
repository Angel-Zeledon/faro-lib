"""Hand-derived tests for catch weight and purchase units (C14)."""
import pytest

from forecasting_core.policy.catch_weight import (
    kg_for_pieces, learned_average_weight, pieces_for_kg, to_purchase_units,
)


def test_spec_jamon():
    # first 5 are ignored by last_n=20; last 20 = ten x 4.5 + ten x 4.74 -> (45 + 47.4)/20 = 4.62
    ws = [4.1] * 5 + [4.5] * 10 + [4.74] * 10
    e = learned_average_weight(ws, 4.5, 4.0, 5.0)
    assert e.avg == pytest.approx(4.62)
    assert e.source == "learned" and e.n == 20 and e.discarded == 0


def test_pieces():
    # 100/4.62 = 21.645 -> 22 ; pack 6 -> next multiple of 6 = 24
    assert pieces_for_kg(100, 4.62) == 22
    assert pieces_for_kg(100, 4.62, pack=6) == 24


def test_kg_for_pieces():
    assert kg_for_pieces(22, 4.62) == pytest.approx(101.64)   # 22 * 4.62


def test_outliers_discarded():
    # 45.0 is outside [4, 5]; the other 9 x 4.5 average 4.5
    e = learned_average_weight([4.5] * 9 + [45.0], 4.2, 4.0, 5.0)
    assert e.discarded == 1 and e.n == 9
    assert e.avg == pytest.approx(4.5)
    assert e.source == "learned"


def test_few_obs_use_nominal():
    e = learned_average_weight([4.6, 4.7, 4.8], 4.5, 4.0, 5.0)
    assert e.avg == 4.5 and e.source == "nominal"


def test_purchase_units():
    assert to_purchase_units(84, 12) == (7, 84)        # 84/12 = 7
    assert to_purchase_units(85, 12) == (8, 96)        # 85/12 = 7.08 -> 8 -> 96
    assert to_purchase_units(83.9999999, 12) == (7, 84)  # 6-decimal guard: 6.99999999 -> 7.0


@pytest.mark.parametrize("bad", [0, -1.0, None])
def test_avg_weight_must_be_positive(bad):
    with pytest.raises(ValueError, match="avg_weight"):
        pieces_for_kg(100, bad)
    with pytest.raises(ValueError, match="avg_weight"):
        kg_for_pieces(5, bad)


def test_pallet_rounding():
    # factor 12, pallet_factor 10 cajas (=120 units). need 85 -> ceil(7.08)=8 cajas -> 10 cajas / 120 units
    assert to_purchase_units(85, 12, pallet_factor=10) == (10, 120)
    # need 125 -> ceil(10.42)=11 cajas -> 20 cajas / 240 units
    assert to_purchase_units(125, 12, pallet_factor=10) == (20, 240)
    # exactly one pallet stays one pallet
    assert to_purchase_units(120, 12, pallet_factor=10) == (10, 120)


@pytest.mark.parametrize("kw", [{"factor": 0}, {"factor": -1}, {"factor": 12, "pallet_factor": 0},
                                {"factor": 12, "pallet_factor": -5}])
def test_purchase_unit_guards(kw):
    f = kw.pop("factor")
    with pytest.raises(ValueError):
        to_purchase_units(10, f, **kw)


def test_fractional_pack_rejected():
    with pytest.raises(ValueError, match="pack"):
        pieces_for_kg(100, 4.62, pack=2.5)
    with pytest.raises(ValueError, match="pack"):
        pieces_for_kg(100, 4.62, pack=0)
    assert pieces_for_kg(100, 4.62, pack=6.0) == 24   # whole-valued float is fine
