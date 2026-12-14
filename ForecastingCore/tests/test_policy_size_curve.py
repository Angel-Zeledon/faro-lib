"""Hand-derived tests for size-curve learning and split (C15)."""
import random

import pytest

from forecasting_core.policy.size_curve import category_curve, learn_curve, split_by_curve

PRIOR = {"S": 0.25, "M": 0.5, "L": 0.25}


def test_learn_with_prior():
    # total 50, k 50 -> denominator 100 ; S (10+12.5)/100, M (30+25)/100, L (10+12.5)/100
    c = learn_curve({"S": 10, "M": 30, "L": 10}, PRIOR, k=50)
    assert c["S"] == pytest.approx(0.225)
    assert c["M"] == pytest.approx(0.55)
    assert c["L"] == pytest.approx(0.225)
    assert sum(c.values()) == pytest.approx(1.0)


def test_learn_union_of_keys_and_uniform_prior():
    # keys S,M,L (union with sizes); prior uniform 1/3 ; units S=50 -> S (50+50/3)/100 = 0.66667
    c = learn_curve({"S": 50}, None, sizes=["S", "M", "L"], k=50)
    assert c["S"] == pytest.approx(2 / 3)
    assert c["M"] == pytest.approx(1 / 6)
    assert sum(c.values()) == pytest.approx(1.0)


def test_split_largest_remainder():
    # raw 37*.225 = 8.325, 37*.55 = 20.35, 8.325 -> floors 8,20,8 = 36 ; M has .35 -> M gets the unit
    curve = {"S": 0.225, "M": 0.55, "L": 0.225}
    assert split_by_curve(37, curve) == {"S": 8, "M": 21, "L": 8}


def test_tie_goes_to_order():
    curve = {k: 1 / 3 for k in "SML"}
    assert split_by_curve(1, curve, order=["M", "S", "L"]) == {"M": 1, "S": 0, "L": 0}
    # default order: sorted keys L, M, S
    assert split_by_curve(1, curve) == {"L": 1, "M": 0, "S": 0}


def test_no_history_returns_prior():
    assert learn_curve({}, PRIOR) == pytest.approx(PRIOR)
    c = learn_curve({}, {}, sizes=["S", "M", "L"])
    assert c == pytest.approx({"S": 1 / 3, "M": 1 / 3, "L": 1 / 3})
    assert learn_curve({}, None) == {}
    with pytest.raises(ValueError):
        learn_curve({"S": -1}, PRIOR)
    assert split_by_curve(0, {"S": 0.5, "M": 0.5}) == {"S": 0, "M": 0}


def test_category_curve_weighted():
    # S (3*.2 + 1*.4)/4 = .25 ; M (1.8 + .4)/4 = .55 ; L (.6 + .2)/4 = .20
    c = category_curve([{"S": .2, "M": .6, "L": .2}, {"S": .4, "M": .4, "L": .2}], [3, 1])
    assert c == pytest.approx({"S": 0.25, "M": 0.55, "L": 0.20})
    assert sum(c.values()) == pytest.approx(1.0)
    # unweighted: S (.2+.4)/2 = .3
    assert category_curve([{"S": .2, "M": .8}, {"S": .4, "M": .6}])["S"] == pytest.approx(0.3)


def test_rejects_negative_values():
    with pytest.raises(ValueError):
        learn_curve({"S": 1}, PRIOR, k=-1)
    with pytest.raises(ValueError):
        split_by_curve(10, {"S": 1.2, "M": -0.2})
    with pytest.raises(ValueError):
        category_curve([{"S": 1.2, "M": -0.2}])


def test_target_rounds_half_up():
    # 2.5 -> 3 (not banker's 2), 0.5 -> 1
    assert sum(split_by_curve(2.5, {"S": 0.5, "M": 0.5}).values()) == 3
    assert sum(split_by_curve(0.5, {"S": 0.5, "M": 0.5}).values()) == 1


def test_split_sums_to_total():
    rng = random.Random(7)
    for _ in range(200):
        raw = [rng.random() + 0.01 for _ in range(rng.randint(1, 8))]
        t = sum(raw)
        curve = {f"s{i}": v / t for i, v in enumerate(raw)}
        total = rng.randint(1, 500)
        out = split_by_curve(total, curve)
        assert sum(out.values()) == total
        assert all(isinstance(v, int) and v >= 0 for v in out.values())
