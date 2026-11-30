"""Known-answer tests for the promotion uplift learner (synthetic history)."""
import math
import random
from datetime import date, timedelta

from forecasting_core.evaluation.promotion_uplift import (
    learn_promotion_uplift, measure_promotion,
)


def _series(promos, base=100.0, uplift=3.0, dip=0.8, days=400, noise=0.05, seed=1,
            weekend=0.0):
    """Daily units: `base` with noise; x`uplift` inside each (start_offset, length)
    promotion; x`dip` for the same number of days right after."""
    rnd = random.Random(seed)
    start = date(2025, 1, 1)
    flags = [False] * days
    mult = [1.0] * days
    for (off, length) in promos:
        for k in range(length):
            flags[off + k] = True
            mult[off + k] = uplift
        for k in range(length, 2 * length):
            mult[off + k] = dip
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        wk = 1.0 + (weekend if d.weekday() >= 5 else 0.0)
        out.append((d.isoformat(), base * mult[i] * wk * (1 + rnd.gauss(0, noise)), flags[i]))
    return out


PROMOS = [(60, 5), (140, 5), (220, 5), (300, 5)]


def test_triple_sales_with_post_promo_dip_learns_about_three():
    res = learn_promotion_uplift({"A": _series(PROMOS)}, {"A": "cat"})
    a = res["skus"]["A"]
    assert a["n_promotions"] == 4
    assert abs(a["uplift"] - 3.0) < 0.2, a
    assert a["low"] < a["uplift"] < a["high"]
    assert a["low"] <= 3.0 <= a["high"] * 1.05
    # The dip is measured against the same baseline: 20% under.
    assert abs(a["dip_factor"] - 0.8) < 0.1, a


def test_dip_excluded_from_baseline():
    """If the dip leaked into the baseline the uplift would read above 3."""
    a = learn_promotion_uplift({"A": _series(PROMOS, dip=0.5)})["skus"]["A"]
    assert abs(a["uplift"] - 3.0) < 0.2, a
    assert abs(a["dip_factor"] - 0.5) < 0.1


def test_weekly_pattern_does_not_move_a_week_long_promotion():
    s = _series([(70, 7), (210, 7), (330, 7)], weekend=0.5)
    a = learn_promotion_uplift({"A": s})["skus"]["A"]
    assert abs(a["uplift"] - 3.0) < 0.3, a


def test_sparse_sku_is_shrunk_toward_its_category():
    rich = {f"R{i}": _series(PROMOS, uplift=2.0, seed=i) for i in range(4)}
    thin = {"T": _series([(100, 5)], uplift=4.0, seed=9)}
    cats = {**{k: "c" for k in rich}, "T": "c"}
    res = learn_promotion_uplift({**rich, **thin}, cats)["skus"]["T"]
    assert res["n_promotions"] == 1 and res["source"] == "shrunk"
    assert 2.0 < res["uplift"] < 4.0          # between its own 4 and the category's 2
    assert abs(res["raw_uplift"] - 4.0) < 0.3


def test_sku_without_promotions_takes_the_category_figure_and_says_so():
    # A has promotions in 'c'; B sells in 'c' but is flagged once on a window with no
    # usable baseline, so only the category speaks for it.
    a = _series(PROMOS, uplift=2.5)
    b = _series([(1, 3)], days=9)
    res = learn_promotion_uplift({"A": a, "B": b}, {"A": "c", "B": "c"})
    assert res["skus"]["B"]["source"] == "category"
    assert res["skus"]["B"]["n_promotions"] == 0
    assert abs(res["skus"]["B"]["uplift"] - 2.5) < 0.3


def test_no_promotion_flags_means_no_estimate():
    s = [(d, u, False) for d, u, _ in _series([])]
    assert learn_promotion_uplift({"A": s}) == {"skus": {}, "categories": {}}


def test_unsold_baseline_gives_no_estimate_not_infinity():
    s = [((date(2025, 1, 1) + timedelta(days=i)).isoformat(), 0.0, 20 <= i < 24)
         for i in range(100)]
    assert learn_promotion_uplift({"A": s})["skus"] == {}


def test_missing_days_count_as_zero_sales():
    full = _series(PROMOS, base=100.0)
    # An export that lists only days with a sale: remove ~half the non-promo days.
    rnd = random.Random(3)
    sparse = [r for r in full if r[2] or rnd.random() < 0.5]
    a = learn_promotion_uplift({"A": sparse})["skus"]["A"]
    # Zero-filling lowers the baseline to ~half, so the uplift reads ~6: the
    # point is that it is not fed as a gap-free series of 100s (which says 3).
    assert a["uplift"] > 4.5


def test_measure_promotion_reports_actual_uplift_of_a_window():
    obs = _series([(200, 6)], uplift=2.0)
    start = (date(2025, 1, 1) + timedelta(days=200)).isoformat()
    end = (date(2025, 1, 1) + timedelta(days=205)).isoformat()
    # Pass the series WITHOUT its own flag: the window is flagged by the call.
    plain = [(d, u, False) for d, u, _ in obs]
    m = measure_promotion(plain, start, end)
    assert abs(m["uplift"] - 2.0) < 0.2
    assert abs(m["dip_ratio"] - 0.8) < 0.1
    assert m["promo_units"] > 0 and m["baseline_units"] > 0


def test_measure_promotion_none_when_data_does_not_cover_the_window():
    obs = _series([], days=50)
    assert measure_promotion(obs, "2025-06-01", "2025-06-05") is None


def test_interval_widens_with_noise():
    quiet = learn_promotion_uplift({"A": _series(PROMOS, noise=0.02)})["skus"]["A"]
    # Different uplift each time -> larger spread between promotions.
    s = _series(PROMOS, noise=0.02)
    rnd = random.Random(5)
    loud_obs = [(d, u * (1 + (rnd.random() - 0.5) * 0.6 if f else 1), f) for d, u, f in s]
    loud = learn_promotion_uplift({"A": loud_obs})["skus"]["A"]
    assert (loud["high"] / loud["low"]) > (quiet["high"] / quiet["low"])
    assert math.isfinite(loud["high"])
