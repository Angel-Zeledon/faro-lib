"""Hand-derived tests for supersession chains and history stitching (C13)."""
import copy
from datetime import date

import pytest

from forecasting_core.data.supersession import (
    Edge, interchange_groups, pooled_availability, resolve_chains, stitch_history,
)

EFF = date(2026, 3, 1)
D = lambda m, d: date(2026, m, d)  # noqa: E731


def _series():
    return {
        "A": {D(2, 27): 10, D(2, 28): 12, D(3, 2): 3},
        "B": {D(3, 1): 5, D(3, 2): 7},
    }


def test_copy_mode():
    # A before 03-01: 02-27 10*2=20, 02-28 12*2=24 ; 03-02 stays with A
    out, notes = stitch_history(_series(), [Edge("A", "B", EFF, factor=2.0)])
    assert out["B"] == {D(2, 27): 20, D(2, 28): 24, D(3, 1): 5, D(3, 2): 7}
    assert out["A"] == _series()["A"]
    assert notes == [{"old": "A", "new": "B", "factor": 2.0, "units_moved": 22, "dates": [D(2, 27), D(2, 28)]}]


def test_move_mode():
    out, _ = stitch_history(_series(), [Edge("A", "B", EFF, factor=2.0, mode="move")])
    assert out["B"] == {D(2, 27): 20, D(2, 28): 24, D(3, 1): 5, D(3, 2): 7}
    assert out["A"] == {D(3, 2): 3}


def test_overlap_sums():
    s = _series()
    s["B"][D(2, 28)] = 4
    out, _ = stitch_history(s, [Edge("A", "B", EFF, factor=2.0)])
    assert out["B"][D(2, 28)] == 28  # 12*2 + 4


def test_chain_two_hops():
    # A 02-27: 10 -> B 10*2 = 20 -> C 20*3 = 60 ; cumulative 2*3 = 6
    edges = [Edge("A", "B", EFF, factor=2.0), Edge("B", "C", date(2026, 6, 1), factor=3.0)]
    s = {"A": {D(2, 27): 10}}
    out, _ = stitch_history(s, edges)
    assert out["B"][D(2, 27)] == 20
    assert out["C"][D(2, 27)] == 60
    r = resolve_chains(edges)
    assert r.cumulative_factor["A"] == pytest.approx(6.0)
    assert r.terminal["A"] == "C"
    assert r.terminal["B"] == "C"
    assert r.cumulative_factor["B"] == pytest.approx(3.0)
    assert [e.old for e in r.order] == ["A", "B"]


def test_chain_order_independent_of_input_order():
    edges = [Edge("B", "C", date(2026, 6, 1), factor=3.0), Edge("A", "B", EFF, factor=2.0)]
    out, _ = stitch_history({"A": {D(2, 27): 10}}, edges)
    assert out["C"][D(2, 27)] == 60


def test_cycle_blocked():
    edges = [Edge("A", "B", EFF), Edge("B", "A", EFF)]
    r = resolve_chains(edges)
    assert r.cycles == [["A", "B"]]
    assert r.order == []
    s = _series()
    out, notes = stitch_history(s, edges)
    assert out == s and notes == []


def test_ambiguous_successors():
    edges = [Edge("A", "B", EFF), Edge("A", "C", EFF)]
    r = resolve_chains(edges)
    assert r.ambiguous == ["A"]
    assert r.order == []
    out, notes = stitch_history(_series(), edges)
    assert out == _series() and notes == []
    # different location scopes are not ambiguous
    r2 = resolve_chains([Edge("A", "B", EFF, location="X"), Edge("A", "C", EFF, location="Y")])
    assert r2.ambiguous == [] and len(r2.order) == 2


def test_ambiguous_none_versus_specific_location():
    # the None edge applies at X too, so A has two successors at X
    r = resolve_chains([Edge("A", "B", EFF), Edge("A", "C", EFF, location="X")])
    assert r.ambiguous == ["A"]


def test_interchange_edges_never_stitch():
    s = _series()
    edges = [Edge("A", "B", EFF, kind="interchange")]
    out, notes = stitch_history(s, edges)
    assert out == s and notes == []
    r = resolve_chains(edges)
    assert r.order == [] and r.terminal == {}
    assert interchange_groups([("A", "B")]) == [frozenset({"A", "B"})]


def test_invalid_edges():
    with pytest.raises(ValueError):
        resolve_chains([Edge("A", "B", EFF, factor=0)])
    with pytest.raises(ValueError):
        resolve_chains([Edge("A", "B", EFF, factor=-1)])
    r = resolve_chains([Edge("A", "A", EFF)])
    assert r.cycles == [["A"]] and r.order == []


def test_merge_two_olds_into_one_new():
    s = {"A": {D(2, 1): 4}, "B": {D(2, 1): 5}}
    out, _ = stitch_history(s, [Edge("A", "C", EFF), Edge("B", "C", EFF)])
    assert out["C"] == {D(2, 1): 9}  # 4 + 5


def test_inputs_not_mutated():
    s = _series()
    before = copy.deepcopy(s)
    edges = [Edge("A", "B", EFF, factor=2.0, mode="move")]
    stitch_history(s, edges)
    assert s == before


def test_interchange_groups():
    g = interchange_groups([("A", "B"), ("B", "C"), ("D", "E")])
    assert g == [frozenset({"A", "B", "C"}), frozenset({"D", "E"})]
    assert pooled_availability({"A", "B", "C"}, {"A": 3, "B": 0, "C": 7}) == 10
    # unknown stock is not zero: one unknown member makes the pool unknown ("unknown, not safe")
    assert pooled_availability(["A", "Z"], {"A": 3}) is None
    assert pooled_availability(["A", "Z"], {"A": 3, "Z": None}) is None
    assert pooled_availability(["A", "Z"], {"A": 3, "Z": 0}) == 3


def test_duplicate_location_specific_wins_over_none():
    # A->B (None, 01-01) and A->B (X, 03-01): for location X each date moves once, via the X edge
    s = {"A": {D(2, 27): 10}}
    edges = [Edge("A", "B", date(2026, 1, 1), location=None), Edge("A", "B", EFF, location="X")]
    out, notes = stitch_history(s, edges)
    assert out["B"] == {D(2, 27): 10}  # once, not 20
    moved = [n for n in notes if "units_moved" in n]
    assert len(moved) == 1 and moved[0]["units_moved"] == 10
    dropped = [n for n in notes if n.get("dropped")]
    assert len(dropped) == 1 and dropped[0]["location"] is None


def test_duplicate_same_scope_keeps_latest_effective():
    s = {"A": {D(2, 27): 10, D(1, 15): 4}}
    edges = [Edge("A", "B", date(2026, 1, 1)), Edge("A", "B", EFF)]
    out, notes = stitch_history(s, edges)
    assert out["B"] == {D(2, 27): 10, D(1, 15): 4}  # each date once, with the 03-01 edge
    assert [n["effective"] for n in notes if n.get("dropped")] == [date(2026, 1, 1)]


def test_note_carries_factor():
    _, notes = stitch_history(_series(), [Edge("A", "B", EFF, factor=2.0)])
    assert notes[0]["factor"] == 2.0


def test_non_finite_factor_rejected():
    for f in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            resolve_chains([Edge("A", "B", EFF, factor=f)])


def test_long_chain_no_recursion_limit():
    n = 1500  # beyond the default recursion limit (1000)
    edges = [Edge(f"i{k}", f"i{k + 1}", EFF) for k in range(n)]
    assert resolve_chains(edges).cycles == []
    edges.append(Edge(f"i{n}", "i0", EFF))
    assert len(resolve_chains(edges).cycles[0]) == n + 1


def test_cumulative_factor_follows_effective_order():
    # B->C (eff 01-01) predates A->B (eff 03-01): the C hop is not part of A's chain
    edges = [Edge("A", "B", EFF, factor=2.0), Edge("B", "C", date(2026, 1, 1), factor=3.0)]
    r = resolve_chains(edges)
    assert r.terminal["A"] == "B" and r.cumulative_factor["A"] == pytest.approx(2.0)
    assert r.terminal["B"] == "C"
