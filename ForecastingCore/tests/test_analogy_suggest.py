"""Reference suggestion for a new product: known answers on a made-up catalogue."""
from forecasting_core.inference.analogy_suggest import (
    MIN_EARLY_PERIODS, early_sales_similarity, name_tokens, price_similarity,
    suggest_references,
)

NEW = {"sku": "NEW", "name": "Cafe Molido Premium 500g", "category": "Cafe",
       "brand": "Altura", "supplier": "Beneficio Sur", "unit_of_measure": "bag", "price": 10.0}

CATALOG = [
    # The true sibling: same category + brand + price band + near name.
    {"sku": "SIB", "name": "Cafe Molido Premium 250g", "category": "cafe", "brand": "ALTURA",
     "supplier": "Otro", "unit_of_measure": "bag", "price": 8.5},
    {"sku": "SAMECAT", "name": "Cafe Instantaneo", "category": "Cafe", "brand": "Otra",
     "supplier": "Otro", "unit_of_measure": "jar", "price": 30.0},
    {"sku": "SAMEBRAND", "name": "Taza ceramica", "category": "Hogar", "brand": "Altura",
     "supplier": "Otro", "unit_of_measure": "box", "price": 12.0},
    {"sku": "UNRELATED", "name": "Tornillo hexagonal", "category": "Ferreteria", "brand": "Acme",
     "supplier": "Acme SA", "unit_of_measure": "box", "price": 400.0},
    {"sku": "NOATTR"},
]


def _ranked(result):
    return [s["sku"] for s in result["suggestions"]]


def test_true_sibling_ranks_first_with_reasons():
    out = suggest_references(NEW, CATALOG)
    assert _ranked(out)[0] == "SIB"
    top = out["suggestions"][0]
    codes = {r["code"] for r in top["reasons"]}
    assert {"same_category", "same_brand", "similar_price", "similar_name",
            "same_unit_of_measure"} <= codes
    assert out["basis"] == "attributes"
    assert out["suggestions"][0]["score"] > out["suggestions"][1]["score"]
    assert "UNRELATED" not in _ranked(out) and "NOATTR" not in _ranked(out)


def test_never_suggests_itself_and_caps_at_five():
    many = [{"sku": f"C{i}", "category": "Cafe"} for i in range(9)] + [dict(NEW)]
    out = suggest_references({"sku": "NEW", "category": "Cafe"}, many)
    assert len(out["suggestions"]) == 5
    assert "NEW" not in _ranked(out)


def test_ranking_is_stable_on_ties():
    cands = [{"sku": s, "category": "Cafe"} for s in ("B", "A", "C")]
    out = suggest_references({"sku": "N", "category": "Cafe"}, cands)
    assert _ranked(out) == ["A", "B", "C"]


def test_no_attributes_and_no_sales_is_not_enough_data():
    out = suggest_references({"sku": "NEW"}, CATALOG)
    assert out == {"suggestions": [], "basis": None, "reason": "not_enough_data"}


def test_attributes_the_new_product_lacks_are_not_counted():
    # Only a category is known: a same-category product scores a full 1.0, one
    # of another category earns nothing and is not listed.
    out = suggest_references({"sku": "N", "category": "Cafe"}, CATALOG)
    assert _ranked(out) == ["SAMECAT", "SIB"]
    assert all(s["score"] == 1.0 for s in out["suggestions"])


def test_missing_candidate_attribute_earns_nothing_not_a_crash():
    out = suggest_references(NEW, [{"sku": "X", "category": "Cafe"}])
    assert _ranked(out) == ["X"]
    assert out["suggestions"][0]["score"] < 0.4


def test_price_similarity_bands():
    assert price_similarity(10, 12) == 1.0
    assert price_similarity(10, 40) == 0.0
    assert 0 < price_similarity(10, 20) < 1
    assert price_similarity(10, None) is None and price_similarity(0, 5) is None


def test_name_tokens_fold_accents_and_drop_stopwords():
    assert name_tokens("Café de la Casa 500g") == frozenset({"cafe", "casa", "500g"})


# ── early sales ──────────────────────────────────────────────────────────────

def test_early_sales_need_a_few_periods_on_both_sides():
    assert early_sales_similarity([5, 6], [5, 6, 7, 8]) is None
    assert early_sales_similarity([5, 6, 7], [5, 6]) is None
    assert MIN_EARLY_PERIODS == 3


def test_early_sales_are_read_since_each_first_sale():
    # Leading zeros (before launch) do not shift the comparison.
    a = early_sales_similarity([0, 0, 4, 8, 12, 16], [4, 8, 12, 16])
    assert a["score"] == 1.0 and a["periods"] == 4


def test_early_sales_level_and_shape():
    same_shape_double = early_sales_similarity([10, 20, 30, 40], [20, 40, 60, 80])
    assert same_shape_double["level_ratio"] == 0.5
    assert same_shape_double["correlation"] == 1.0
    opposite = early_sales_similarity([10, 20, 30, 40], [40, 30, 20, 10])
    assert opposite["correlation"] == -1.0
    assert opposite["score"] < same_shape_double["score"]


def test_sales_profile_picks_the_lookalike_among_equal_attributes():
    new = {"sku": "N", "category": "Cafe", "sales": [10, 18, 30, 41, 52]}
    cands = [
        {"sku": "FLAT", "category": "Cafe", "sales": [90, 90, 90, 90, 90]},
        {"sku": "RAMP", "category": "Cafe", "sales": [12, 20, 28, 45, 50]},
        {"sku": "SHORT", "category": "Cafe", "sales": [12, 20]},
    ]
    out = suggest_references(new, cands)
    assert out["basis"] == "attributes+early_sales"
    assert _ranked(out)[0] == "RAMP"
    ramp = out["suggestions"][0]
    assert "similar_early_sales" in {r["code"] for r in ramp["reasons"]}
    short = next(s for s in out["suggestions"] if s["sku"] == "SHORT")
    assert "similar_early_sales" not in {r["code"] for r in short["reasons"]}


def test_sales_alone_can_rank_when_no_attributes_exist():
    new = {"sku": "N", "sales": [1, 2, 3, 4]}
    out = suggest_references(new, [{"sku": "A", "sales": [1, 2, 3, 4]},
                                   {"sku": "B", "sales": [50, 50, 50, 50]}])
    assert out["basis"] == "early_sales"
    assert _ranked(out)[0] == "A"
