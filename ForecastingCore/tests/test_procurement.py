"""Procurement statistics and quotation reading, on synthetic data with known answers."""
import numpy as np
import pytest

from forecasting_core.procurement import negotiation as neg
from forecasting_core.procurement import price_history as ph
from forecasting_core.procurement import quote_comparison as qc
from forecasting_core.procurement import quote_lines as ql


# ── numbers and tables ───────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,want", [
    ("1,234.50", 1234.5), ("1.234,50", 1234.5), ("$ 2.5", 2.5), ("12", 12.0), ("1.234.567", 1234567.0),
    ("1,234", 1234.0), ("3,5", 3.5), (7, 7.0), ("n/a", None), ("", None), (None, None), ("-4,20", -4.2),
])
def test_parse_number(raw, want):
    assert ql.parse_number(raw) == want


def test_table_with_letterhead_and_spanish_headers_is_mapped_and_junk_rows_are_counted():
    rows = [
        ["Proveedor Acme S.A."], [None],
        ["Código", "Descripción", "Cantidad", "Precio unitario", "Moneda", "Plazo de entrega", "Validez"],
        ["A-100", "Tornillo 3mm", 500, "1.250,00", "usd", 10, "2026-12-31"],
        ["A-200", "Tuerca 3mm", 100, 0.5, None, None, None],
        ["A-300", "Sin precio", 10, None, None, None, None],
        [None, None, None, None, None, None, None],
    ]
    t = ql.extract_from_table(rows)
    assert t["header_row"] == 2
    assert t["mapping"]["unit_price"] == 3 and t["mapping"]["delivery_days"] == 5
    assert len(t["lines"]) == 2 and t["skipped"] == 1
    first = t["lines"][0]
    assert (first["code"], first["unit_price"], first["currency"], first["delivery_days"],
            first["valid_until"]) == ("A-100", 1250.0, "USD", 10, "2026-12-31")


def test_an_explicit_mapping_overrides_detection():
    rows = [["x", "y", "z"], ["P1", 3, 9.5]]
    t = ql.extract_from_table(rows, {"code": 0, "quantity": 1, "unit_price": 2}, header_row=0)
    assert t["lines"][0]["unit_price"] == 9.5 and t["lines"][0]["quantity"] == 3


# ── text (PDF) ───────────────────────────────────────────────────────────────

TEXT = """QUOTATION Q-77  Currency: USD
Valid until 2026-12-31   Lead time: 12 days
Code Description Qty Unit price Total
SKU-001 Widget blue 100 2.50 250.00
SKU-002 Gadget large 20 15.00 300.00
Subtotal 550.00
"""


def test_text_lines_are_classified_by_arithmetic_and_header_facts_apply():
    p = ql.parse_text_lines(TEXT)
    assert p["header"] == {"currency": "USD", "valid_until": "2026-12-31", "delivery_days": 12}
    got = {l["code"]: l for l in p["lines"]}
    assert set(got) == {"SKU-001", "SKU-002"}
    w = got["SKU-001"]
    assert (w["quantity"], w["unit_price"], w["currency"], w["delivery_days"]) == (100, 2.5, "USD", 12)
    assert w["confidence"] == 0.9 and w["description"] == "Widget blue"
    assert got["SKU-002"]["unit_price"] == 15.0


def test_a_bare_dollar_sign_never_decides_the_currency():
    assert ql.detect_currency("Total $ 100") is None
    assert ql.detect_currency("Prices in EUR") == "EUR"


# ── matching ─────────────────────────────────────────────────────────────────

CAT = [{"sku": "SKU-001", "display_name": "Widget blue 10cm"},
       {"sku": "SKU-002", "display_name": "Gadget large steel"},
       {"sku": "ZZ9", "display_name": "Bolt hex 8mm"}]


def test_exact_code_beats_everything_ignoring_case_and_punctuation():
    m = ql.match_lines([{"code": "sku 001", "description": "totally different"}], CAT)[0]
    assert (m["sku"], m["match_method"], m["match_confidence"]) == ("SKU-001", "exact_code", 1.0)


def test_fuzzy_description_shows_its_confidence_and_unrelated_text_is_not_matched():
    m = ql.match_lines([{"code": None, "description": "Large steel gadget"}], CAT)[0]
    assert m["sku"] == "SKU-002" and m["match_method"] == "fuzzy_description"
    assert ql.FUZZY_MIN <= m["match_confidence"] < 1.0
    none = ql.match_lines([{"code": "Q1", "description": "Chocolate cake"}], CAT)[0]
    assert none["sku"] is None and none["match_method"] == "none"


# ── price trend ──────────────────────────────────────────────────────────────

def _series(slope_per_day, n=30, noise=0.1, seed=3, base=100.0):
    rng = np.random.default_rng(seed)
    t = np.arange(n) * 15.0 + 700000
    return [(float(a), float(base + slope_per_day * (a - t[0]) + rng.normal(0, noise))) for a in t]


def test_theil_sen_recovers_a_known_trend_and_its_interval_covers_the_truth():
    true_slope = 0.04                      # per day -> 1.2 per 30 days
    pts = _series(true_slope)
    r = ph.forecast_price(pts, (30, 90))
    assert r["trend"] == "up"
    assert abs(r["slope_per_day"] - true_slope) < 0.004
    t_last = pts[-1][0]
    truth90 = 100.0 + true_slope * (t_last + 90 - pts[0][0])
    f90 = r["forecast"][1]
    assert f90["low"] <= truth90 <= f90["high"]
    assert abs(f90["price"] - truth90) < 1.0


def test_one_absurd_invoice_does_not_move_the_trend():
    pts = _series(0.04)
    clean = ph.forecast_price(pts)["slope_per_day"]
    pts[10] = (pts[10][0], 5000.0)
    assert abs(ph.forecast_price(pts)["slope_per_day"] - clean) < 0.003


def test_a_flat_noisy_series_is_flat_not_a_trend():
    r = ph.forecast_price(_series(0.0, noise=0.8, seed=11))
    assert r["trend"] == "flat"


def test_too_few_observations_or_too_short_a_span_is_refused_with_the_counts():
    with pytest.raises(ph.InsufficientPriceHistory) as e:
        ph.forecast_price([(1.0, 10.0), (40.0, 11.0), (80.0, 12.0)])
    assert e.value.n_observations == 3
    with pytest.raises(ph.InsufficientPriceHistory):
        ph.forecast_price([(float(d), 10.0) for d in range(1, 8)])   # 7 points, 6 days


# ── gaps, comparison, negotiation ────────────────────────────────────────────

def test_price_gaps_savings_equal_the_known_difference():
    obs = [
        {"sku": "A", "supplier": "S1", "warehouse": "north", "price": 10.0, "qty": 100},
        {"sku": "A", "supplier": "S1", "warehouse": "south", "price": 12.0, "qty": 50},
        {"sku": "A", "supplier": "S2", "warehouse": "north", "price": 11.0, "qty": 10},
        {"sku": "B", "supplier": "S1", "warehouse": "north", "price": 5.0, "qty": 100},     # one group
        {"sku": "C", "supplier": "S1", "warehouse": "north", "price": 5.00, "qty": 100},
        {"sku": "C", "supplier": "S2", "warehouse": "north", "price": 5.01, "qty": 100},   # < 1% gap
    ]
    gaps = ph.price_gaps(obs)
    assert [g["sku"] for g in gaps] == ["A"]
    g = gaps[0]
    assert g["best"]["avg_price"] == 10.0 and g["gap_pct"] == 20.0
    assert g["savings"] == pytest.approx(50 * 2.0 + 10 * 1.0)


def test_comparison_ranks_by_landed_only_when_every_option_has_it_and_never_ranks_unconverted():
    opts = [
        {"quote_line_id": "a", "unit_price_base": 10.0, "landed_unit_base": 11.5, "quantity": 100, "delivery_days": 5},
        {"quote_line_id": "b", "unit_price_base": 10.5, "landed_unit_base": 10.8, "quantity": 100, "delivery_days": 9},
        {"quote_line_id": "c", "unit_price_base": None, "landed_unit_base": None, "quantity": 100},
    ]
    r = qc.compare_options(opts, last_paid_price=12.0)
    assert r["ranked_by"] == "landed" and r["best_quote_line_id"] == "b"
    assert [o["quote_line_id"] for o in r["options"]] == ["b", "a", "c"]
    assert r["options"][2]["rank"] is None
    assert r["savings_vs_last_paid"] == pytest.approx((12.0 - 10.5) * 100)
    opts[0]["landed_unit_base"] = None
    r2 = qc.compare_options(opts, last_paid_price=None)
    assert r2["ranked_by"] == "unit_price" and r2["best_quote_line_id"] == "a"
    assert r2["savings_vs_last_paid"] is None


def test_savings_vs_last_paid_can_be_negative():
    r = qc.compare_options([{"quote_line_id": "a", "unit_price_base": 13.0, "quantity": 10}], 12.0)
    assert r["savings_vs_last_paid"] == pytest.approx(-10.0)


def test_negotiation_target_and_walk_away_follow_the_benchmark_and_none_without_one():
    above = neg.sku_position({"own_price": 12.0, "own_qty": 100, "benchmark_price": 10.0}, 3.0)
    assert above["status"] == "above_market" and above["gap_pct"] == 20.0
    assert above["target_price"] == 10.0 and above["walk_away_price"] == pytest.approx(10.3)
    assert above["potential_saving"] == 200.0
    cheap = neg.sku_position({"own_price": 9.0, "own_qty": 100, "benchmark_price": 10.0}, 3.0)
    assert cheap["status"] == "competitive" and cheap["target_price"] == 9.0 and cheap["potential_saving"] == 0.0
    nob = neg.sku_position({"own_price": 9.0, "own_qty": 100, "benchmark_price": None})
    assert nob["status"] == "no_benchmark" and nob["target_price"] is None and nob["walk_away_price"] is None


def test_findings_say_what_the_numbers_say():
    rows = [neg.sku_position({"sku": "A", "own_price": 12.0, "own_qty": 100, "benchmark_price": 10.0,
                              "benchmark_source": "quote", "trend": {"trend": "up", "change_pct_per_30_days": 1.5}}),
            neg.sku_position({"sku": "B", "own_price": 5.0, "own_qty": 10, "benchmark_price": None})]
    facts = {"window_months": 12, "volume": {"value": 1200.0, "n_orders": 3, "n_skus": 2, "share_pct": 40.0},
             "performance": {"on_time_measurable": True, "on_time_rate": 0.6,
                             "fill_measurable": True, "fill_rate": 0.99}, "skus": rows}
    codes = [f["code"] for f in neg.build_findings(facts)]
    assert codes == ["volume", "on_time_low", "above_market", "price_rising", "quote_cheaper", "no_benchmark"]
    assert "fill_low" not in codes
    assert "60.0%" in neg.render_english("Acme", neg.build_findings(facts))
