"""Known-answer tests for cannibalisation / halo detection around promotions.

Every series is synthetic, so the true effect on each sibling is known: the
detector must find the planted effects (with the right sign, size and windows)
and must report NOTHING where none was planted.
"""
import random
from datetime import date, timedelta

import pytest

from forecasting_core.evaluation.promotion_siblings import (
    MIN_WINDOWS, Z_NOISE, detect_sibling_effects, z_needed,
)

START = date(2025, 1, 1)
WINDOWS = [(60, 7), (140, 7), (220, 7), (300, 7)]    # (offset, length) of the focal's promotions


def _series(*, days=400, base=100.0, noise=0.10, seed=1, windows=(), effect=1.0,
            promoted=False, per_window_effect=None, step=1):
    """Units per observation: `base` with Gaussian noise (sd = noise * base);
    multiplied by `effect` (or `per_window_effect[k]`) inside each window.
    `promoted` flags the window rows as this SKU's own promotion."""
    rnd = random.Random(seed)
    mult = [1.0] * days
    flags = [False] * days
    for k, (off, length) in enumerate(windows):
        e = per_window_effect[k] if per_window_effect is not None else effect
        for i in range(off, off + length):
            mult[i] = e
            flags[i] = promoted
    out = []
    for i in range(days):
        units = max(0.0, base * mult[i] * (1 + rnd.gauss(0, noise)))
        out.append(((START + timedelta(days=i * step)).isoformat(), units, flags[i]))
    return out


def _focal(windows=WINDOWS, seed=100, **kw):
    return _series(windows=windows, effect=3.0, promoted=True, seed=seed, **kw)


def _attrs(**pairs):
    return {sku: {"category": c, "supplier": s} for sku, (c, s) in pairs.items()}


def _effects(res, focal="F"):
    return {e["sku"]: e for e in res["focal"][focal]["effects"]}


# ── The planted effect is found ──────────────────────────────────────────────

def test_cannibalised_sibling_is_reported_with_size_windows_and_relation():
    obs = {"F": _focal(), "B": _series(windows=WINDOWS, effect=0.7, seed=2)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", "acme"), B=("cola", "other")))
    f = res["focal"]["F"]
    assert f["status"] == "effects" and f["reason"] is None
    assert f["n_windows"] == 4
    assert [w["start_date"] for w in f["windows"]] == [
        (START + timedelta(days=o)).isoformat() for o, _ in WINDOWS]
    b = _effects(res)["B"]
    assert b["direction"] == "cannibalized"
    assert b["relation"] == "category"
    assert b["change_pct"] == pytest.approx(-30.0, abs=5.0)
    assert b["n_windows"] == 4 and b["n_consistent"] == 4
    assert [w["start_date"] for w in b["windows"]] == [w["start_date"] for w in f["windows"]]
    assert all(w["change_pct"] < 0 for w in b["windows"])


def test_halo_sibling_is_reported_with_the_opposite_sign():
    obs = {"F": _focal(), "H": _series(windows=WINDOWS, effect=1.3, seed=3)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", "acme"), H=("snacks", "acme")))
    h = _effects(res)["H"]
    assert h["direction"] == "halo"
    assert h["relation"] == "supplier"
    assert h["change_pct"] == pytest.approx(30.0, abs=6.0)


def test_only_siblings_are_considered_and_unaffected_siblings_are_silent():
    obs = {
        "F": _focal(),
        "B": _series(windows=WINDOWS, effect=0.7, seed=2),          # same category, -30%
        "C": _series(seed=4),                                       # same category, no effect
        "D": _series(windows=WINDOWS, effect=0.6, seed=5),          # NOT a sibling, -40%
    }
    attrs = _attrs(F=("cola", None), B=("Cola ", None), C=("cola", None), D=("bread", None))
    res = detect_sibling_effects(obs, ["F"], attrs)
    eff = _effects(res)
    assert set(eff) == {"B"}                       # category match ignores case and spaces
    assert eff["B"]["relation"] == "category"
    assert res["focal"]["F"]["n_siblings"] == 2    # B and C were checked, D was not


def test_two_consistent_windows_are_enough():
    two = WINDOWS[:2]
    obs = {"F": _focal(windows=two), "B": _series(windows=two, effect=0.6, seed=6, noise=0.05)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    b = _effects(res)["B"]
    assert MIN_WINDOWS == 2 and b["n_windows"] == 2
    assert b["change_pct"] == pytest.approx(-40.0, abs=5.0)


def test_weekly_history_works_at_its_own_grain():
    weeks = [(30, 2), (60, 2), (90, 2), (120, 2)]
    obs = {
        "F": _focal(windows=weeks, days=150, step=7, noise=0.08),
        "B": _series(windows=weeks, effect=0.65, days=150, step=7, noise=0.08, seed=7),
    }
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    b = _effects(res)["B"]
    assert b["direction"] == "cannibalized" and b["n_windows"] == 4
    assert b["change_pct"] == pytest.approx(-35.0, abs=6.0)


# ── Nothing where nothing was planted ───────────────────────────────────────

@pytest.mark.parametrize("seed", range(10))
def test_no_effect_reports_nothing(seed):
    """Siblings that only carry noise: across 10 histories x 6 siblings (60
    chances for a false alarm), not one sibling is reported."""
    obs = {"F": _focal(seed=1000 + seed)}
    attrs = {"F": {"category": "cola", "supplier": "acme"}}
    for k in range(6):
        s = f"S{k}"
        obs[s] = _series(seed=seed * 100 + k, noise=0.10 + 0.05 * k, base=20.0 + 30 * k)
        attrs[s] = {"category": "cola" if k % 2 else None, "supplier": "acme" if k % 2 == 0 else None}
    res = detect_sibling_effects(obs, ["F"], attrs)
    f = res["focal"]["F"]
    assert f["effects"] == []
    assert f["status"] == "insufficient_evidence" and f["reason"] == "no_consistent_effect"
    assert f["n_siblings"] == 6


def test_a_single_past_promotion_is_not_evidence():
    one = WINDOWS[:1]
    obs = {"F": _focal(windows=one), "B": _series(windows=one, effect=0.5, seed=2)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    f = res["focal"]["F"]
    assert f["effects"] == []
    assert f["status"] == "insufficient_evidence" and f["reason"] == "fewer_than_two_promotions"
    assert f["n_windows"] == 1


def test_a_drop_in_one_window_and_a_rise_in_another_is_not_consistent():
    obs = {"F": _focal(windows=WINDOWS[:2]),
           "B": _series(windows=WINDOWS[:2], per_window_effect=[0.5, 1.6], seed=2, noise=0.05)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    assert res["focal"]["F"]["effects"] == []


def test_one_big_drop_among_unaffected_windows_is_not_reported():
    obs = {"F": _focal(),
           "B": _series(windows=WINDOWS, per_window_effect=[0.4, 1.0, 1.0, 1.0], seed=2)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    assert res["focal"]["F"]["effects"] == []


def test_a_small_drop_buried_in_noise_is_not_reported():
    obs = {"F": _focal(), "B": _series(windows=WINDOWS, effect=0.97, noise=0.35, seed=9)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    assert res["focal"]["F"]["effects"] == []


def test_a_sibling_promoted_at_the_same_time_is_not_compared():
    """A category-wide promotion lifts everyone: the sibling's own promotion,
    not cannibalisation, explains its numbers, so those windows do not count."""
    obs = {"F": _focal(), "B": _series(windows=WINDOWS, effect=0.7, promoted=True, seed=2)}
    res = detect_sibling_effects(obs, ["F"], _attrs(F=("cola", None), B=("cola", None)))
    f = res["focal"]["F"]
    assert f["effects"] == []
    assert f["reason"] == "no_comparable_windows"


def test_no_siblings_and_no_history_say_why():
    obs = {"F": _focal(), "Z": _series(windows=WINDOWS, effect=0.5)}
    res = detect_sibling_effects(obs, ["F", "GHOST"],
                                 _attrs(F=("cola", None), Z=("bread", None), GHOST=("cola", None)))
    assert res["focal"]["F"]["reason"] == "no_siblings"
    assert res["focal"]["GHOST"]["reason"] == "no_history"


def test_other_skus_of_the_same_promotion_are_not_siblings():
    obs = {"F": _focal(), "G": _focal(seed=101), "B": _series(windows=WINDOWS, effect=0.7, seed=2)}
    res = detect_sibling_effects(obs, ["F", "G"],
                                 _attrs(F=("cola", None), G=("cola", None), B=("cola", None)))
    assert set(_effects(res, "F")) == {"B"}
    assert set(_effects(res, "G")) == {"B"}


def test_the_post_promotion_rebound_of_the_sibling_stays_out_of_its_baseline():
    """A cannibalised sibling that catches up right after the promotion: the
    catch-up is not "normal", and counting it as baseline would overstate the
    drop. The measured change stays near the planted -30%."""
    days = 400
    rnd = random.Random(11)
    mult = [1.0] * days
    for off, length in WINDOWS:
        for i in range(off, off + length):
            mult[i] = 0.7
        for i in range(off + length, off + 2 * length):
            mult[i] = 1.4
    b = [((START + timedelta(days=i)).isoformat(), 100 * mult[i] * (1 + rnd.gauss(0, 0.05)), False)
         for i in range(days)]
    res = detect_sibling_effects({"F": _focal(), "B": b}, ["F"],
                                 _attrs(F=("cola", None), B=("cola", None)))
    assert _effects(res)["B"]["change_pct"] == pytest.approx(-30.0, abs=4.0)


def test_the_noise_bar_rises_with_the_number_of_siblings_checked():
    assert z_needed(1) == Z_NOISE
    assert z_needed(6) > z_needed(1)
    assert z_needed(50) > 3.0 > z_needed(6)


def test_a_large_category_does_not_drown_a_clear_effect():
    """Forty silent siblings raise the bar; a clear -30% still clears it."""
    obs = {"F": _focal(), "B": _series(windows=WINDOWS, effect=0.7, seed=2)}
    attrs = {"F": {"category": "cola"}, "B": {"category": "cola"}}
    for k in range(40):
        obs[f"S{k}"] = _series(seed=500 + k, noise=0.2)
        attrs[f"S{k}"] = {"category": "cola"}
    res = detect_sibling_effects(obs, ["F"], attrs)
    assert set(_effects(res)) == {"B"}
    assert res["focal"]["F"]["n_siblings"] == 41
