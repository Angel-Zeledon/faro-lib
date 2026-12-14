"""v2 registry vs today's v1 importers: every v1 alias keeps resolving to the same field, the v1
alias tables are derived from the registry, and the number parsers delegate to `formats` without
changing results (data contract v2, section 1 principle 2 and section 8.1).

`fixtures/v1_aliases.json` is a snapshot taken from the code BEFORE the registry existed:
stock_import._ALIASES, bulk_import._SUPPLIER_ALIASES / _PO_ALIASES, the profiler's canonical
hints, and the outputs of the number parsers on a corpus.
"""
import json
from pathlib import Path

import pytest

from forecasting_core.contract import formats
from forecasting_core.contract.aliases import normalise_header, resolve_headers
from forecasting_core.contract.entities import get_entity
from forecasting_core.data.profiler import DataProfiler

from backend.inventory import bulk_import
from backend.utils import stock_import

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "v1_aliases.json").read_text(encoding="utf-8"))


def _pairs(table):
    return [(field, tuple(aliases)) for field, aliases in table]


# ---------------------------------------------------------------- aliases

def _v1_cases():
    sources = {
        "stock_import": FIXTURE["stock_import"],
        "supplier": FIXTURE["supplier"],
        "po": FIXTURE["po"],
        "profiler": [[f, a] for f, a in FIXTURE["profiler"].items()],
    }
    for source, table in sources.items():
        for field, aliases in table:
            for target in FIXTURE["targets"][source][field]:
                for alias in aliases:
                    yield source, field, alias, tuple(target)


V1_CASES = list(_v1_cases())


def test_fixture_covers_every_field_and_alias():
    assert len(V1_CASES) > 500
    for source in ("stock_import", "supplier", "po"):
        table = FIXTURE[source]
        assert {f for f, _ in table} == set(FIXTURE["targets"][source])


def test_every_v1_alias_resolves_to_the_same_field():
    exceptions = FIXTURE["exceptions"]
    wrong = []
    for source, field, alias, (entity_id, column) in V1_CASES:
        moved = exceptions.get(source, {}).get(field, {}).get(alias)
        if moved:
            entity_id, column = moved
        res = resolve_headers([alias], get_entity(entity_id))
        if res.mapping != {0: column}:
            wrong.append((source, field, alias, entity_id, column, res.mapping))
    assert not wrong, wrong[:10]


def test_profiler_hints_are_the_snapshot():
    live = {k: list(v) for k, v in DataProfiler._CANONICAL_ALIASES.items()}
    assert live == FIXTURE["profiler"]


def test_the_only_v1_aliases_that_move_are_the_documented_exceptions():
    # contract naming wins: the profiler's store alias "canal" is the contract's `channel`,
    # and "ciudad"/"city" are the contract's `city`.
    moved = FIXTURE["exceptions"]
    assert moved == {"profiler": {"store": {"canal": ["sales", "channel"]},
                                  "region": {"ciudad": ["locations", "city"], "city": ["locations", "city"]}}}
    assert resolve_headers(["canal"], get_entity("sales")).mapping == {0: "channel"}
    assert resolve_headers(["ciudad"], get_entity("locations")).mapping == {0: "city"}


def _assert_superset_in_order(live, snapshot):
    assert [f for f, _ in live] == [f for f, _ in snapshot]
    for (field, old), (_, new) in zip(snapshot, live):
        assert list(new)[:len(old)] == list(old), field  # old aliases first, same order
        assert len(set(new)) == len(new), field


def test_stock_importer_alias_table_is_untouched():
    assert _pairs(stock_import._ALIASES) == _pairs(FIXTURE["stock_import"])


def test_bulk_import_alias_tables_keep_every_old_alias_in_order():
    _assert_superset_in_order(bulk_import._SUPPLIER_ALIASES, FIXTURE["supplier"])
    _assert_superset_in_order(bulk_import._PO_ALIASES, FIXTURE["po"])


def test_bulk_import_alias_tables_are_derived_from_the_registry():
    from forecasting_core.contract.aliases import v1_alias_table
    assert bulk_import._SUPPLIER_ALIASES == v1_alias_table("suppliers", bulk_import.SUPPLIER_V1_COLUMNS)
    assert bulk_import._PO_ALIASES == v1_alias_table("supply_orders", bulk_import.PO_V1_COLUMNS)
    assert set(bulk_import.SUPPLIER_V1_COLUMNS) == set(bulk_import.SUPPLIER_FIELDS)
    assert set(bulk_import.PO_V1_COLUMNS) == set(bulk_import.PO_FIELDS)
    for column in bulk_import.SUPPLIER_V1_COLUMNS.values():
        get_entity("suppliers").column(column)
    for column in bulk_import.PO_V1_COLUMNS.values():
        get_entity("supply_orders").column(column)


def test_v2_template_headers_now_map_in_the_v1_importers():
    cols = ["codigo_proveedor", "nombre_proveedor", "variabilidad_entrega_dias", "dias_entre_pedidos"]
    mapping, _ = bulk_import.resolve_mapping(cols, None, bulk_import.SUPPLIER_FIELDS, bulk_import._SUPPLIER_ALIASES)
    assert mapping["name"] == "nombre_proveedor"
    assert mapping["lead_time_std"] == "variabilidad_entrega_dias"
    assert mapping["review_period_days"] == "dias_entre_pedidos"


# ---------------------------------------------------------------- parsers

# Where the contract's parser deliberately reads a cell differently from the v1 one (Task 3's
# zero-head / four-digit-head / repeated-separator rules, and "the user said dot is thousands, so
# the comma is the decimal mark"). One line of reason each.
INTENTIONAL_NUMBER = {
    ("1234,567", None, None): 1234.567,    # four-digit head: a plain decimal, not thousands
    ("1234,567", None, True): 1234.567,    # same, comma is the decimal mark when dots are thousands
    ("0,125", None, None): 0.125,          # a zero head is a decimal, never a thousands group
    ("0,125", None, True): 0.125,
    ("0.125", None, True): 0.125,          # zero head: never a thousands group, so read as the decimal it is
    ("0.125", True, None): 0.125,          # same, in a decimal-comma file
    ("1,250", None, True): 1.25,           # dots are thousands, so the comma is the decimal mark
    ("1,234,567", True, None): 1234567.0,  # v1 could not read it; a repeated comma is thousands
}
INTENTIONAL_DECIMAL_COMMA = {
    ("0,125",): True,                      # zero head: the comma is the decimal mark
    ("1234,567",): True,                   # four-digit head: the comma is the decimal mark
}
INTENTIONAL_AMBIGUOUS = {
    ("1.250.000",): [],                    # repeated dots can only be thousands: nothing to ask
    ("0.125",): [],                        # a zero head can only be a decimal
    ("12.345.678",): [],                   # repeated dots can only be thousands
    ("12.345.678", "980"): [],
    ("0.125", "1.250"): [],                # 0.125 proves the dot is the decimal mark
}


def _key(case):
    return (case["raw"], case["decimal_comma"], case["thousands_dot"])


def test_stock_import_parsers_unchanged():
    cases = FIXTURE["parsers"]["parse_number"]
    assert len(cases) >= 90
    changed = []
    for case in cases:
        got = stock_import.parse_number(case["raw"], case["decimal_comma"], case["thousands_dot"])
        want = INTENTIONAL_NUMBER.get(_key(case), case["out"])
        if got != want:
            changed.append((case, got))
    assert not changed, changed
    for case in FIXTURE["parsers"]["has_decimal_comma"]:
        want = INTENTIONAL_DECIMAL_COMMA.get(tuple(case["samples"]), case["out"])
        assert stock_import.has_decimal_comma(case["samples"]) == want, case
    for case in FIXTURE["parsers"]["dot_is_ambiguous"]:
        want = INTENTIONAL_AMBIGUOUS.get(tuple(case["samples"]), case["out"])
        assert stock_import.dot_is_ambiguous(case["samples"]) == want, case


def test_intentional_differences_are_all_present_in_the_corpus():
    """Strict: every listed difference is a corpus cell whose v1 output really differs."""
    numbers = {_key(c): c["out"] for c in FIXTURE["parsers"]["parse_number"]}
    assert set(INTENTIONAL_NUMBER) == {k for k in INTENTIONAL_NUMBER if k in numbers}
    for key, new in INTENTIONAL_NUMBER.items():
        assert numbers[key] != new, key
    for name, table in (("has_decimal_comma", INTENTIONAL_DECIMAL_COMMA), ("dot_is_ambiguous", INTENTIONAL_AMBIGUOUS)):
        corpus = {tuple(c["samples"]): c["out"] for c in FIXTURE["parsers"][name]}
        for key, new in table.items():
            assert key in corpus, (name, key)
            assert corpus[key] != new, (name, key)


def test_explicit_decimal_comma_answers_are_honoured_as_v1_read_them():
    # decimal_comma=False: commas are thousands ("1,5" is 15); True: the comma is the decimal mark
    assert stock_import.parse_number("1,5", decimal_comma=False) == 15.0
    assert stock_import.parse_number("10,00", decimal_comma=False) == 1000.0
    assert stock_import.parse_number("12,5", decimal_comma=True) == 12.5
    assert stock_import.parse_number("1.250", decimal_comma=True) == 1250.0
    assert stock_import.parse_number("1.250", thousands_dot=True) == 1250.0
    assert stock_import.parse_number("1.250") == 1.25


def test_stock_import_parse_number_delegates_to_formats(monkeypatch):
    calls = []

    def spy(raw, *, decimal="auto"):
        calls.append((raw, decimal))
        return 42.0

    monkeypatch.setattr(formats, "parse_number", spy)
    assert stock_import.parse_number("1.250", thousands_dot=True) == 42.0
    assert stock_import.parse_number("7") == 42.0
    assert [d for _, d in calls] == ["comma", "auto"]


def test_stock_import_detectors_delegate_to_formats(monkeypatch):
    seen = []
    real = formats.detect_number_format

    def spy(values):
        seen.append(list(values))
        return real(values)

    monkeypatch.setattr(formats, "detect_number_format", spy)
    assert stock_import.has_decimal_comma(["12,5"]) is True
    assert stock_import.dot_is_ambiguous(["1.250"]) == ["1.250"]
    assert seen


# ---------------------------------------------------------------- registry vs the database

@pytest.fixture(scope="module")
def _schema():
    from backend.db import migrations
    migrations.run_all()


def _db_columns(table):
    from backend.db.connection import query
    rows = query("SELECT column_name, data_type FROM information_schema.columns "
                 "WHERE table_schema = current_schema() AND table_name = %s", (table,))
    return {r["column_name"]: r["data_type"] for r in rows}


_NUMERIC = {"number", "qty", "money", "pct"}
_DB_TYPE = {
    "code": {"text"}, "text": {"text"}, "currency": {"text"}, "country": {"text"}, "enum": {"text"},
    "int": {"integer", "smallint"}, "enum_set": {"ARRAY"}, "list": {"ARRAY"}, "json": {"jsonb"}, "bool": {"boolean"}, "date": {"date"},
    "number": {"double precision", "numeric"}, "weekdays": {"smallint"}, "time": {"time without time zone"}, "qty": {"double precision"}, "money": {"double precision"},
    "pct": {"double precision"},
}

# registry column id -> DB column (None: stored elsewhere, so there is no 1:1 column)
_DB_NAMES = {
    "items": ("items", {"abc_class": "abc_class_override", "attr_size": None, "attr_colour": None}),
    "item_uoms": ("item_uoms", {"use": "uses"}),
    "customers": ("customers", {}),
    "price_lists": ("price_lists", {}),
    "calendars": ("location_calendars", {"date": "day"}),
    "suppliers": ("suppliers", {"supplier_code": "code", "supplier_name": "name",
                                "lead_time_std_days": "lead_time_std"}),
    "item_suppliers": ("sku_suppliers", {"item_code": "sku", "supplier_code": None}),
    "price_breaks": ("supplier_price_breaks", {"item_code": "sku", "supplier_code": None}),
    "item_location_policy": ("inventory_stock", {"item_code": "sku", "location_code": "warehouse",
                                                 "min_qty": "min_stock"}),
    "lanes": ("transfer_lanes", {"from_code": "from_warehouse", "to_location_code": "to_warehouse"}),
    "locations": ("warehouses", {"location_code": "code", "location_name": "name", "legal_entity": "legal_entity",
                                 "demand_share_pct": "demand_share"}),
}


@pytest.mark.parametrize("entity_id", sorted(_DB_NAMES))
def test_registry_columns_match_the_master_tables(_schema, entity_id):
    table, renamed = _DB_NAMES[entity_id]
    db = _db_columns(table)
    assert db, f"table {table} missing"
    problems = []
    for col in get_entity(entity_id).columns:
        name = renamed.get(col.id, col.id)
        if name is None:
            continue
        if name not in db:
            problems.append(f"{col.id}: no column {name} in {table}")
        elif col.type in _DB_TYPE and db[name] not in _DB_TYPE[col.type]:
            if col.type == "enum" and db[name] == "text":
                continue
            problems.append(f"{col.id}: {col.type} vs {db[name]}")
    assert not problems, problems


def test_v1_alias_normalisation_matches_the_stock_importer():
    for header in ("Costo Unitario ($)", "Código", "UNIDAD_DE_MEDIDA", " Lead-Time (días) ", None, ""):
        assert normalise_header(header) == stock_import.normalize(header)


# ---------------------------------------------------------------- frozen old-vs-new grid

GRID = json.loads((Path(__file__).parent / "fixtures" / "v1_number_grid.json").read_text(encoding="utf-8"))

DECLARED = json.loads((Path(__file__).parent / "fixtures" / "v1_number_grid_declared.json").read_text(encoding="utf-8"))
GRID_INTENTIONAL = {(r, dc, td): v for r, dc, td, v in DECLARED["parse_number"]}
GRID_INTENTIONAL_DECIMAL_COMMA = {tuple(c): v for c, v in DECLARED["has_decimal_comma"]}
GRID_INTENTIONAL_AMBIGUOUS = {tuple(c): v for c, v in DECLARED["dot_is_ambiguous"]}


def difference_reason(cell: str, thousands_dot=None):
    """Why the contract reads `cell` differently from v1; None means there is no accepted reason."""
    import re
    c = re.sub(r"^[^\d.,]+|[^\d.,]+$", "", cell.strip().lstrip("-").strip("()- "))
    if re.fullmatch(r"0[.,]\d{3}", c):
        return "zero head: a decimal, never a thousands group"
    if re.fullmatch(r"\d{4,}[.,]\d{3}", c):
        return "head of four or more digits: a plain decimal"
    if "." in c and "," in c:
        return "both separators: the last one is the decimal mark, and a malformed grouping is rejected"
    if re.fullmatch(r"\d{1,3}(\.\d{3}){2,}|\d{1,3}(,\d{3}){2,}", c):
        return "repeated separator: only thousands (nothing to ask) / cannot be the decimal mark"
    if re.fullmatch(r"\d+([.,]\d+){2,}", c):
        return "repeated separator with a malformed grouping is rejected"
    if thousands_dot and re.fullmatch(r"\d{1,3},\d{3}", c):
        return "the user said dots are thousands, so the comma is the decimal mark"
    if re.fullmatch(r"\d*[.,]\d*[.,]?\d*", c) and (c.startswith((".", ",")) or c.endswith((".", ","))):
        return "dangling separator is not a number"
    return None


def test_number_grid_is_frozen_and_wide():
    assert len(GRID["parse_number"]) > 1400
    assert {tuple(c) for c in GRID["combos"]} == {(None, None), (True, None), (False, None), (None, True),
                                                  (True, True)}


def test_new_parse_number_equals_v1_on_the_whole_grid_except_the_declared_cells():
    undeclared = []
    for raw, dc, td, old in GRID["parse_number"]:
        got = stock_import.parse_number(raw, dc, td)
        want = GRID_INTENTIONAL.get((raw, dc, td), old)
        if got != want:
            undeclared.append((raw, dc, td, old, got))
    assert not undeclared, (len(undeclared), undeclared[:40])


def test_grid_detectors_equal_v1_except_the_declared_cells():
    bad = []
    for cells, old in GRID["has_decimal_comma"]:
        want = GRID_INTENTIONAL_DECIMAL_COMMA.get(tuple(cells), old)
        if stock_import.has_decimal_comma(cells) != want:
            bad.append(("has_decimal_comma", cells, old))
    for cells, old in GRID["dot_is_ambiguous"]:
        want = GRID_INTENTIONAL_AMBIGUOUS.get(tuple(cells), old)
        if stock_import.dot_is_ambiguous(cells) != want:
            bad.append(("dot_is_ambiguous", cells, old))
    assert not bad, (len(bad), bad[:40])


def test_declared_grid_differences_are_real():
    old = {(r, dc, td): o for r, dc, td, o in GRID["parse_number"]}
    for key, new in GRID_INTENTIONAL.items():
        assert key in old and old[key] != new, key


def test_every_declared_grid_difference_has_a_reason():
    unexplained = [k for k in GRID_INTENTIONAL if difference_reason(k[0], k[2]) is None]
    unexplained += [c for c in GRID_INTENTIONAL_DECIMAL_COMMA if difference_reason(c[0]) is None]
    unexplained += [c for c in GRID_INTENTIONAL_AMBIGUOUS if difference_reason(c[0]) is None]
    assert not unexplained, unexplained[:30]


def test_v1_readable_figures_stay_readable_in_every_mode():
    # the explicit answer picks the preferred reading; it never makes a v1-readable cell unreadable
    for raw in ("3.5", "10.5", "12.50", "1.0", "122.43", "0.5", ".5", "1,234.56"):
        for dc, td in ((True, None), (None, True), (True, True)):
            assert stock_import.parse_number(raw, dc, td) is not None, (raw, dc, td)
    assert stock_import.parse_number("1.234,56", decimal_comma=False) == 1234.56
    assert stock_import.parse_number("9.331,2", decimal_comma=False) == 9331.2
    assert stock_import.parse_number("1,5", decimal_comma=False) == 15.0
