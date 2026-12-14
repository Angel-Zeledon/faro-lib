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

# Where the contract's parser deliberately reads a cell differently from the v1 one (Task 3).
INTENTIONAL_NUMBER = {
    ("1234,567", None, None): 1234.567,    # v1: 1234567; four-digit head, so a plain decimal
    ("1234,567", False, None): 1234.567,
    ("0,125", None, None): 0.125,          # v1: 125; a zero head is a decimal, never a thousands group
    ("0,125", False, None): 0.125,
    ("0.125", None, True): 0.125,          # v1: 125; a zero head is never a thousands group
}
INTENTIONAL_AMBIGUOUS = {
    ("1.250.000",): [],                    # v1 asked about it; repeated dots can only be thousands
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
        assert stock_import.has_decimal_comma(case["samples"]) == case["out"], case
    for case in FIXTURE["parsers"]["dot_is_ambiguous"]:
        want = INTENTIONAL_AMBIGUOUS.get(tuple(case["samples"]), case["out"])
        assert stock_import.dot_is_ambiguous(case["samples"]) == want, case


def test_intentional_differences_are_all_present_in_the_corpus():
    keys = {_key(c) for c in FIXTURE["parsers"]["parse_number"]}
    assert set(INTENTIONAL_NUMBER) - keys <= {("1234,567", False, None)}
    assert any(tuple(c["samples"]) in INTENTIONAL_AMBIGUOUS for c in FIXTURE["parsers"]["dot_is_ambiguous"])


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
    "number": {"double precision"}, "qty": {"double precision"}, "money": {"double precision"},
    "pct": {"double precision"},
}

# registry column id -> DB column (None: stored elsewhere, so there is no 1:1 column)
_DB_NAMES = {
    "items": ("items", {"abc_class": "abc_class_override", "attr_size": None, "attr_colour": None}),
    "item_uoms": ("item_uoms", {"use": "uses"}),
    "customers": ("customers", {}),
    "price_lists": ("price_lists", {}),
    "calendars": ("location_calendars", {"date": "day"}),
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
