"""Hand-derived tests for container / pallet / space maths (C04)."""
import pytest

from forecasting_core.business.container_plan import (
    CONTAINER_TYPES, ContainerPlan, TopUpLine, choose_containers, consolidate,
    fill, pallets_needed, space_projection, top_up,
)

C20 = CONTAINER_TYPES["20GP"]
C40 = CONTAINER_TYPES["40HC"]


def test_defaults_ruling_cr4():
    assert (CONTAINER_TYPES["20GP"].volume_m3, CONTAINER_TYPES["20GP"].payload_kg,
            CONTAINER_TYPES["20GP"].pallet_positions) == (33.2, 28200, 10)
    assert (CONTAINER_TYPES["40GP"].volume_m3, CONTAINER_TYPES["40GP"].payload_kg,
            CONTAINER_TYPES["40GP"].pallet_positions) == (67.7, 26700, 20)
    assert (CONTAINER_TYPES["40HC"].volume_m3, CONTAINER_TYPES["40HC"].payload_kg,
            CONTAINER_TYPES["40HC"].pallet_positions) == (76.3, 26500, 20)


def test_fill_binding_axis():
    # volume 30/33.2 = 0.9036 ; weight 27000/28200 = 0.9574 -> weight binds
    f = fill(30, 27000, {"20GP": 1})
    assert f.volume_pct == pytest.approx(0.9036, abs=1e-4)
    assert f.weight_pct == pytest.approx(0.9574, abs=1e-4)
    assert f.binding == "weight"
    assert f.pct == pytest.approx(0.9574, abs=1e-4)


def test_choose_min_count():
    # 2x40HC = 152.6 m3 >= 120 ; 40HC+20GP = 76.3+33.2 = 109.5 < 120 ; 20GP x4 = 4 containers
    plan = choose_containers(120, 20000, [C20, C40])
    assert plan.counts == {"40HC": 2}
    assert plan.capacity_m3 == pytest.approx(152.6)
    assert plan.cost is None


def test_choose_by_cost():
    # 20GP 2000, 40HC 3200. 2x40HC = 6400 ; 1x40HC + 2x20GP = 3200+4000 = 7200 (142.7 m3) ;
    # 4x20GP = 8000 (132.8 m3). 3x20GP = 99.6 < 120 does not fit. Fixture load 20,000 kg fits everywhere.
    a = type(C20)("20GP", 33.2, 28200, 10, unit_cost=2000)
    b = type(C40)("40HC", 76.3, 26500, 20, unit_cost=3200)
    plan = choose_containers(120, 20000, [a, b])
    assert plan.counts == {"40HC": 2}
    assert plan.cost == 6400


def test_weight_forces_two():
    # 30 m3 / 40,000 kg: no single box has payload >= 40,000 (28,200 / 26,500).
    # Two-box options: 2x20GP 56,400 kg / 66.4 m3 ; 20GP+40HC 54,700 / 109.5 ; 2x40HC 53,000 / 152.6.
    # Tie on count -> smallest capacity -> 2x20GP.
    plan = choose_containers(30, 40000, [C20, C40])
    assert plan.counts == {"20GP": 2}


def test_choose_none_when_nothing_fits():
    # max_each=1 with only 20GP: 33.2 m3 < 50
    assert choose_containers(50, 100, [C20], max_each=1) is None


def _plan(**counts):
    types = CONTAINER_TYPES
    return ContainerPlan(
        counts=dict(counts),
        capacity_m3=sum(types[k].volume_m3 * n for k, n in counts.items()),
        capacity_kg=sum(types[k].payload_kg * n for k, n in counts.items()),
        cost=None, fill=fill(0, 0, counts))


def test_top_up_reaches_target():
    # target 0.90*76.3 = 68.67 m3. pack = 24*0.05 = 1.2 m3 / 24*12 = 288 kg.
    # 13 packs: 52+15.6 = 67.6 (0.886 <0.90) ; 14 packs: 52+16.8 = 68.8 (0.9017) -> stop.
    line = TopUpLine("X", 0.05, 12, 24, 10, 1e9)
    added, f, why = top_up(52, 18000, _plan(**{"40HC": 1}), [line])
    assert added == {"X": 336}                      # 14 * 24
    assert f.volume_pct == pytest.approx(68.8 / 76.3, abs=1e-4)   # 0.9017
    assert f.weight_pct == pytest.approx(22032 / 26500, abs=1e-4)  # 18000 + 14*288 = 22032 -> 0.831
    assert why == "target"


def test_top_up_priority_and_cover_cap():
    # 40HC, load 40 m3 / 10,000 kg. X: 0.05 m3 x pack 24 = 1.2 m3, cover 5 d, max 48 units = 2 packs.
    # Y: 0.1 m3 x pack 10 = 1 m3, cover 20 d. Target 68.67.
    # X first: 2 packs -> 42.4. Y: need (68.67-42.4)=26.27 -> 27 packs -> 69.4 (26 -> 68.4 < 68.67).
    x = TopUpLine("X", 0.05, 12, 24, 5, 48)
    y = TopUpLine("Y", 0.1, 10, 10, 20, 1e9)
    added, f, why = top_up(40, 10000, _plan(**{"40HC": 1}), [y, x])   # given out of order
    assert added == {"X": 48, "Y": 270}
    assert f.volume_pct == pytest.approx(69.4 / 76.3, abs=1e-4)
    assert why == "target"


def test_top_up_cover_cap_stop():
    # Only X (max 2 packs): 40 + 2.4 = 42.4 < 68.67, no more allowed -> cover_cap
    x = TopUpLine("X", 0.05, 12, 24, 5, 48)
    added, f, why = top_up(40, 10000, _plan(**{"40HC": 1}), [x])
    assert added == {"X": 48}
    assert why == "cover_cap"


def test_top_up_no_candidates():
    added, f, why = top_up(40, 10000, _plan(**{"40HC": 1}), [])
    assert added == {} and why == "no_candidates"


def test_top_up_never_exceeds_capacity():
    # load 62, case 8 m3: 62+8 = 70 <= 76.3 (0.917) ; next 78 > 76.3 -> capacity
    line = TopUpLine("C", 8, 1, 1, 1, 1e9)
    added, f, why = top_up(62, 1000, _plan(**{"40HC": 1}), [line], target=1.0, hard_cap=1.0)
    assert added == {"C": 1}
    assert f.pct == pytest.approx(70 / 76.3, abs=1e-3)   # 0.917
    assert why == "capacity"


def test_consolidate_same_origin():
    orders = [
        {"origin": "Shenzhen", "supplier": "S1", "volume_m3": 30, "weight_kg": 9000},
        {"origin": "Shenzhen", "supplier": "S2", "volume_m3": 25, "weight_kg": 6000},
    ]
    g = consolidate(orders)
    assert list(g) == ["Shenzhen"]
    assert g["Shenzhen"]["volume_m3"] == 55          # 30 + 25
    assert g["Shenzhen"]["weight_kg"] == 15000       # 9000 + 6000
    assert g["Shenzhen"]["suppliers"] == ["S1", "S2"]
    assert g["Shenzhen"]["indexes"] == [0, 1]


def test_space_projection():
    # cap 100, open 60. w1: 60+30-10 = 80 ; w2: 80+40-10 = 110 -> overflow 10 ; w3: 110+0-10 = 100 -> 0 overflow
    # (closing is carried as stored; overflow is closing - cap)
    r = space_projection(60, [30, 40, 0], [10, 10, 10], 100)
    assert [w.closing_m3 for w in r] == [80, 110, 100]
    assert [w.overflow_m3 for w in r] == [0, 10, 0]
    assert [w.week for w in r] == [1, 2, 3]


def test_pallets_needed():
    # 1450/60 = 24.17 -> 25
    assert pallets_needed(1450, 60) == 25
    # float guard: 120/60 exactly 2
    assert pallets_needed(120.0000001, 60) == 2


def test_top_up_zero_dimension_line_is_skipped_not_looped():
    # Z has zero volume and zero weight: adding packs never changes fill -> skipped (would loop forever).
    # W has pack 0 -> skipped. X is normal: 40 + 24*0.05*... same as target test (14 packs from 52 m3).
    z = TopUpLine("Z", 0.0, 0.0, 10, 1, 1e9)
    w = TopUpLine("W", 0.1, 1, 0, 2, 1e9)
    x = TopUpLine("X", 0.05, 12, 24, 10, 1e9)
    skipped = []
    added, f, why = top_up(52, 18000, _plan(**{"40HC": 1}), [z, w, x], skipped=skipped)
    assert added == {"X": 336}
    assert sorted(skipped) == ["W", "Z"]
    assert why == "target"


def test_top_up_weight_only_line_closed_form():
    # 20GP (33.2 m3, 28,200 kg), load 10 m3 / 20,000 kg. Line: 0 m3, 100 kg per pack of 1.
    # target 0.90 -> weight 25,380 -> (25,380-20,000)/100 = 53.8 -> 54 packs; volume pct stays 0.30.
    line = TopUpLine("K", 0.0, 100, 1, 1, 1e9)
    added, f, why = top_up(10, 20000, _plan(**{"20GP": 1}), [line])
    assert added == {"K": 54}
    assert f.weight_pct == pytest.approx(25400 / 28200, abs=1e-6)
    assert why == "target"


def test_space_projection_length_mismatch():
    with pytest.raises(ValueError):
        space_projection(0, [1, 2], [1], 10)


def test_consolidate_requires_origin():
    with pytest.raises(ValueError, match="origin"):
        consolidate([{"supplier": "S1", "volume_m3": 1, "weight_kg": 1}])


def test_choose_cost_mode_tie_prefers_smaller_capacity_then_larger_type():
    # Two types, same unit cost 100: A 10 m3 / 1000 kg, B 20 m3 / 1000 kg. Load 15 m3.
    # Candidates costing 100: B alone (20 m3). Costing 200: 2A (20 m3, 2000 kg) -> cost 100 wins.
    from forecasting_core.business.container_plan import ContainerType
    a = ContainerType("A", 10, 1000, 1, unit_cost=100)
    b = ContainerType("B", 20, 1000, 1, unit_cost=100)
    assert choose_containers(15, 500, [a, b]).counts == {"B": 1}
    # Load 20 m3: B (cost 100, cap 20) vs 2A (cost 200). B.
    # Equal cost 200, load 25 m3: 2B (40 m3) vs A+B (30 m3) -> smaller capacity A+B.
    assert choose_containers(25, 500, [a, b]).counts == {"A": 1, "B": 1}


def test_choose_rejects_more_than_four_types():
    from forecasting_core.business.container_plan import ContainerType
    ts = [ContainerType(str(i), 10, 1000, 1) for i in range(5)]
    with pytest.raises(ValueError):
        choose_containers(1, 1, ts)
