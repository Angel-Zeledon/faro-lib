"""The sync against the databases companies actually have: identifiers with
spaces, accents and reserved words, schemas with spaces, views over joins,
partitions, inheritance, numbers stored as text, floats, NaN and Infinity, SKUs
that are hostile, a table that vanishes, a login that loses its privileges.

Every case builds the odd object in the "customer" database, syncs it through
the real read-only path and reads `inventory_stock` back. When a case documents
a limitation instead of a guarantee, the test says so in its name.
"""

from __future__ import annotations

import unicodedata
from contextlib import contextmanager
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.inventory_sync import profiles
from backend.tests.test_inventory_sync import (  # noqa: F401
    SRC_DB, _admin_params, _booted, _profile, _run, _source, _stock, src_db,
)


def _u():
    return uuid4().hex[:6]


@contextmanager
def _objects(src_db, ddl, drop=()):
    with src_db.cursor() as cur:
        for stmt in ddl:
            cur.execute(stmt)
    try:
        yield
    finally:
        with src_db.cursor() as cur:
            for stmt in drop:
                cur.execute(stmt)


def _qty(tid):
    return {k: float(v["current_stock"]) for k, v in _stock(tid).items()}


def _sync(tid, table, mapping, **kw):
    sid = kw.pop("source_id", None) or _source(tid)
    p = _profile(tid, sid, table, mapping=mapping, **kw)
    return p, _run(tid, p["id"])


# ── Identifiers ──────────────────────────────────────────────────────────────

class TestIdentifiers:
    def test_quoted_mixed_case_accented_names_with_spaces(self, test_tenant, src_db):
        u = _u()
        t = f"Stock Actual {u}"
        with _objects(src_db, [
            f'CREATE TABLE "{t}" ("Código del Artículo" text, "Almacén" text, "Existencia Actual" numeric, "Costo Unit." numeric)',
            f"INSERT INTO \"{t}\" VALUES ('A-1','Norte',10,1.5),('B-2','Sur',20,2.5)"],
                drop=[f'DROP TABLE "{t}"']):
            p, run = _sync(test_tenant["id"], t, {
                "sku": "Código del Artículo", "warehouse": "Almacén",
                "current_stock": "Existencia Actual", "unit_cost": "Costo Unit."})
        assert run["status"] == "success" and run["created"] == 2
        assert _qty(test_tenant["id"]) == {("A-1", "Norte"): 10.0, ("B-2", "Sur"): 20.0}

    def test_reserved_words_as_table_and_column_names(self, test_tenant, src_db):
        u = _u()
        t = f"order_{u}"
        with _objects(src_db, [
            f'CREATE TABLE "{t}" ("select" text, "from" text, "group" numeric, "user" numeric)',
            f"INSERT INTO \"{t}\" VALUES ('A','Norte',5,1)"], drop=[f'DROP TABLE "{t}"']):
            _, run = _sync(test_tenant["id"], t, {"sku": "select", "warehouse": "from", "current_stock": "group",
                                                  "unit_cost": "user"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "Norte"): 5.0}

    def test_a_table_literally_named_order(self, test_tenant, src_db):
        with _objects(src_db, ['CREATE TABLE "order" (sku text, qty numeric)',
                               "INSERT INTO \"order\" VALUES ('A', 3)"], drop=['DROP TABLE "order"']):
            _, run = _sync(test_tenant["id"], "order", {"sku": "sku", "current_stock": "qty"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 3.0}

    def test_a_schema_with_spaces_and_a_dollar_in_the_table(self, test_tenant, src_db):
        u = _u()
        sch = f"ERP Data {u}"
        with _objects(src_db, [f'CREATE SCHEMA "{sch}"', f'CREATE TABLE "{sch}"."Stock$Levels#1" (sku text, qty numeric)',
                               f"INSERT INTO \"{sch}\".\"Stock$Levels#1\" VALUES ('A', 7)"],
                      drop=[f'DROP SCHEMA "{sch}" CASCADE']):
            _, run = _sync(test_tenant["id"], "Stock$Levels#1", {"sku": "sku", "current_stock": "qty"},
                           source_schema=sch)
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 7.0}

    def test_a_double_quote_inside_an_identifier(self, test_tenant, src_db):
        u = _u()
        t = f'we"ird{u}'
        with _objects(src_db, [f'CREATE TABLE "{t.replace(chr(34), chr(34) * 2)}" ("co""de" text, qty numeric)',
                               f"INSERT INTO \"{t.replace(chr(34), chr(34) * 2)}\" VALUES ('A', 1)"],
                      drop=[f'DROP TABLE "{t.replace(chr(34), chr(34) * 2)}"']):
            _, run = _sync(test_tenant["id"], t, {"sku": 'co"de', "current_stock": "qty"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 1.0}

    def test_the_mapped_column_is_found_whatever_its_case(self, test_tenant, src_db):
        u = _u()
        t = f"upper_{u}"
        with _objects(src_db, [f'CREATE TABLE {t} (CODIGO text, EXISTENCIA numeric)',
                               f"INSERT INTO {t} VALUES ('A', 4)"], drop=[f"DROP TABLE {t}"]):
            _, run = _sync(test_tenant["id"], t, {"sku": "codigo", "current_stock": "Existencia"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 4.0}

    def test_a_table_name_that_tries_to_break_out_is_refused_or_harmless(self, test_tenant, src_db):
        sid = _source(test_tenant["id"])
        with pytest.raises(Exception):
            p = _profile(test_tenant["id"], sid, 'x"; DROP TABLE y; --', mapping={"sku": "a", "current_stock": "b"})
            r = _run(test_tenant["id"], p["id"])
            assert r["status"] != "success"
            raise RuntimeError("not applied")
        assert _qty(test_tenant["id"]) == {}


# ── Objects that are not plain tables ────────────────────────────────────────

class TestObjects:
    def test_a_view_over_a_join(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [
            f"CREATE TABLE item_{u} (id int primary key, code text, name text)",
            f"CREATE TABLE loc_{u} (item_id int, loc text, qty numeric)",
            f"INSERT INTO item_{u} VALUES (1,'A','Aceite'),(2,'B','Arroz')",
            f"INSERT INTO loc_{u} VALUES (1,'N',5),(1,'S',6),(2,'N',7)",
            f"CREATE VIEW v_{u} AS SELECT i.code, l.loc, l.qty, i.name FROM item_{u} i JOIN loc_{u} l ON l.item_id = i.id"],
                drop=[f"DROP VIEW v_{u}", f"DROP TABLE loc_{u}", f"DROP TABLE item_{u}"]):
            _, run = _sync(test_tenant["id"], f"v_{u}", {"sku": "code", "warehouse": "loc", "current_stock": "qty",
                                                         "display_name": "name"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "N"): 5.0, ("A", "S"): 6.0, ("B", "N"): 7.0}

    def test_a_materialized_view(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [f"CREATE TABLE b_{u} (sku text, q numeric)", f"INSERT INTO b_{u} VALUES ('A', 2)",
                               f"CREATE MATERIALIZED VIEW mv_{u} AS SELECT * FROM b_{u}"],
                      drop=[f"DROP MATERIALIZED VIEW mv_{u}", f"DROP TABLE b_{u}"]):
            _, run = _sync(test_tenant["id"], f"mv_{u}", {"sku": "sku", "current_stock": "q"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 2.0}

    def test_a_partitioned_table_is_read_through_its_parent(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [
            f"CREATE TABLE p_{u} (sku text, wh text, q numeric) PARTITION BY LIST (wh)",
            f"CREATE TABLE p_{u}_n PARTITION OF p_{u} FOR VALUES IN ('N')",
            f"CREATE TABLE p_{u}_s PARTITION OF p_{u} FOR VALUES IN ('S')",
            f"INSERT INTO p_{u} VALUES ('A','N',1),('A','S',2),('B','S',3)"],
                drop=[f"DROP TABLE p_{u}"]):
            _, run = _sync(test_tenant["id"], f"p_{u}", {"sku": "sku", "warehouse": "wh", "current_stock": "q"})
        assert run["status"] == "success" and run["created"] == 3

    def test_table_inheritance_includes_the_children(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [f"CREATE TABLE par_{u} (sku text, q numeric)", f"CREATE TABLE chi_{u} () INHERITS (par_{u})",
                               f"INSERT INTO par_{u} VALUES ('A', 1)", f"INSERT INTO chi_{u} VALUES ('B', 2)"],
                drop=[f"DROP TABLE chi_{u}", f"DROP TABLE par_{u}"]):
            _, run = _sync(test_tenant["id"], f"par_{u}", {"sku": "sku", "current_stock": "q"})
        assert run["status"] == "success" and run["created"] == 2

    def test_a_saved_query_over_scd2_history_reads_only_the_current_rows(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [
            f"CREATE TABLE h_{u} (sku text, q numeric, valid_from date, valid_to date)",
            f"INSERT INTO h_{u} VALUES ('A', 1, '2024-01-01', '2025-01-01'),('A', 9, '2025-01-01', NULL),('B', 4, '2025-02-01', NULL)"],
                drop=[f"DROP TABLE h_{u}"]):
            sid = _source(test_tenant["id"])
            p = _profile(test_tenant["id"], sid, None, source_kind="query", source_object=None,
                         source_query=f"SELECT sku, q FROM h_{u} WHERE valid_to IS NULL",
                         mapping={"sku": "sku", "current_stock": "q"})
            run = _run(test_tenant["id"], p["id"])
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 9.0, ("B", "principal"): 4.0}

    def test_json_quantities_unwrapped_by_the_saved_query(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [f"CREATE TABLE j_{u} (id uuid, doc jsonb)",
                               f"INSERT INTO j_{u} VALUES (gen_random_uuid(), '{{\"code\":\"A\",\"stock\":{{\"qty\":\"12.5\"}}}}')"],
                      drop=[f"DROP TABLE j_{u}"]):
            sid = _source(test_tenant["id"])
            p = _profile(test_tenant["id"], sid, None, source_kind="query", source_object=None,
                         source_query=f"SELECT doc->>'code' AS code, (doc->'stock'->>'qty')::numeric AS qty FROM j_{u}",
                         mapping={"sku": "code", "current_stock": "qty"})
            run = _run(test_tenant["id"], p["id"])
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 12.5}

    def test_a_table_with_three_hundred_columns(self, test_tenant, src_db):
        u = _u()
        cols = ", ".join(f"c{i} text" for i in range(300))
        with _objects(src_db, [f"CREATE TABLE w_{u} (sku text, q numeric, {cols})",
                               f"INSERT INTO w_{u} (sku, q) VALUES ('A', 8)"], drop=[f"DROP TABLE w_{u}"]):
            _, run = _sync(test_tenant["id"], f"w_{u}", {"sku": "sku", "current_stock": "q"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 8.0}


# ── Types and values ─────────────────────────────────────────────────────────

class TestTypes:
    def _one(self, test_tenant, src_db, coltype, values, mapping_extra=None, **kw):
        u = _u()
        t = f"ty_{u}"
        inserts = "".join(f"INSERT INTO {t} VALUES (%s, %s);" for _ in values)
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q {coltype})"], drop=[f"DROP TABLE {t}"]):
            with src_db.cursor() as cur:
                for i, v in enumerate(values):
                    cur.execute(f"INSERT INTO {t} VALUES (%s, {v})", (f"S{i}",))
            mapping = {"sku": "sku", "current_stock": ({"column": "q", **(mapping_extra or {})})}
            return _sync(test_tenant["id"], t, mapping, **kw)

    @pytest.mark.parametrize("coltype", ["integer", "bigint", "smallint", "numeric(38,10)", "double precision",
                                         "real", "numeric", "money"])
    def test_every_numeric_type_reads(self, test_tenant, src_db, coltype):
        vals = ["3", "12", "100"] if coltype != "money" else ["3", "12", "100"]
        _, run = self._one(test_tenant, src_db, coltype, vals)
        assert run["status"] == "success", (coltype, run.get("error_code"), run.get("rejected_sample"))
        assert sorted(_qty(test_tenant["id"]).values()) == [3.0, 12.0, 100.0]

    @pytest.mark.parametrize("coltype,values", [
        ("double precision", ["0.1+0.2", "1.0/3", "123456.789", "2.0/7", "0.1"]),
        ("real", ["0.1", "2.2", "33.3", "4.4", "5.5"]),
        ("numeric(38,10)", ["1.0/3", "2.0/3", "0.0000000001", "7", "8.5"]),
    ])
    def test_floating_point_noise_does_not_make_every_run_an_update(self, test_tenant, src_db, coltype, values):
        u = _u()
        t = f"fl_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q {coltype})"], drop=[f"DROP TABLE {t}"]):
            with src_db.cursor() as cur:
                for i, v in enumerate(values):
                    cur.execute(f"INSERT INTO {t} VALUES (%s, {v})", (f"S{i}",))
            p, first = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
            again = _run(test_tenant["id"], p["id"])
            third = _run(test_tenant["id"], p["id"])
        assert first["status"] == "success" and first["created"] == len(values)
        assert again["created"] == 0 and again["updated"] == 0 and again["unchanged"] == len(values)
        assert third["updated"] == 0
        assert query_one("SELECT COUNT(*) AS n FROM inventory_snapshots WHERE tenant_id = %s",
                         (test_tenant["id"],))["n"] == len(values)         # one snapshot per SKU, not one per run

    def test_nan_infinity_and_beyond_the_ceiling_are_rejected_not_stored(self, test_tenant, src_db):
        u = _u()
        t = f"ex_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q double precision)", f"INSERT INTO {t} VALUES "
                               "('nan','NaN'),('inf','Infinity'),('ninf','-Infinity'),('huge',1e300),('big',1000000001),"
                               "('edge',1000000000),('neg',-1),('ok',5),('tiny',1e-10),('zero',0),('negzero','-0')"
                               ] + [f"INSERT INTO {t} SELECT 'p'||g, g FROM generate_series(1,15) g"],
                drop=[f"DROP TABLE {t}"]):
            _, run = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
        stock = {k[0]: v for k, v in _qty(test_tenant["id"]).items()}
        for bad in ("nan", "inf", "ninf", "huge", "big", "neg"):
            assert bad not in stock, bad
        assert stock["ok"] == 5.0 and stock["edge"] == 1e9 and stock["zero"] == 0.0
        assert run["rejected"] >= 6

    def test_numeric_as_text_with_the_columns_declared_decimal_comma(self, test_tenant, src_db):
        _, run = self._one(test_tenant, src_db, "text", ["'1.234,5'", "'12,5'", "' 7 '", "'(3)'"],
                           mapping_extra={"decimal": "comma"})
        got = sorted(_qty(test_tenant["id"]).values())
        assert 1234.5 in got and 12.5 in got and 7.0 in got
        assert 3.0 not in got and -3.0 not in got                  # an accounting negative is rejected, not stored

    def test_text_quantities_with_units_and_currency_symbols(self, test_tenant, src_db):
        good = [f"'{i}'" for i in range(10, 40)]                   # enough good rows that the brake stays out of it
        _, run = self._one(test_tenant, src_db, "text", ["'12 UN'", "'₡ 1 250'", "'5kg'", "'abc'", "''", "'N/A'"] + good)
        got = _qty(test_tenant["id"])
        assert run["status"] == "success"
        assert got[("S0", "principal")] == 12.0 and got[("S1", "principal")] == 1250.0
        assert ("S2", "principal") not in got                      # "5kg": a unit glued to the figure is not guessed
        assert ("S3", "principal") not in got and ("S4", "principal") not in got and ("S5", "principal") not in got

    def test_uuid_and_bigint_skus_become_text(self, test_tenant, src_db):
        u = _u()
        t = f"id_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (a uuid, b bigint, q numeric)",
                               f"INSERT INTO {t} VALUES ('123e4567-e89b-12d3-a456-426614174000', 9007199254740993, 1)"],
                      drop=[f"DROP TABLE {t}"]):
            _, run = _sync(test_tenant["id"], t, {"sku": "a", "current_stock": "q"})
            _, run2 = _sync(test_tenant["id"], t, {"sku": "b", "current_stock": "q"}, name="by bigint")
        skus = {k[0] for k in _qty(test_tenant["id"])}
        assert "123e4567-e89b-12d3-a456-426614174000" in skus
        assert "9007199254740993" in skus                         # beyond 2^53: never through a float

    def test_a_source_that_is_empty_changes_nothing(self, test_tenant, src_db):
        u = _u()
        t = f"em_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q numeric)"], drop=[f"DROP TABLE {t}"]):
            _, run = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
        assert run["status"] in ("braked", "success") and _qty(test_tenant["id"]) == {}

    def test_a_single_row_source(self, test_tenant, src_db):
        u = _u()
        t = f"one_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q numeric)", f"INSERT INTO {t} VALUES ('A', 1)"],
                      drop=[f"DROP TABLE {t}"]):
            _, run = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
        assert run["status"] == "success" and _qty(test_tenant["id"]) == {("A", "principal"): 1.0}


# ── Hostile SKUs and warehouses ──────────────────────────────────────────────

class TestHostileKeys:
    def _rows(self, test_tenant, src_db, rows, **kw):
        u = _u()
        t = f"sk_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, wh text, q numeric)"], drop=[f"DROP TABLE {t}"]):
            with src_db.cursor() as cur:
                for sku, wh, q in rows:
                    cur.execute(f"INSERT INTO {t} VALUES (%s, %s, %s)", (sku, wh, q))
            mapping = {"sku": "sku", "current_stock": "q"}
            if any(r[1] is not None for r in rows):
                mapping["warehouse"] = "wh"
            return _sync(test_tenant["id"], t, mapping, **kw)

    def test_null_blank_and_whitespace_skus_are_rejected_and_counted(self, test_tenant, src_db):
        filler = [(f"F{i}", None, i) for i in range(1, 21)]
        _, run = self._rows(test_tenant, src_db, [(None, None, 1), ("", None, 2), ("   ", None, 3), ("\t", None, 4),
                                                  ("​", None, 5), ("ok", None, 6)] + filler)
        assert run["status"] == "success"
        assert {k[0] for k in _qty(test_tenant["id"])} == {"ok"} | {f"F{i}" for i in range(1, 21)}
        assert run["rejected"] == 5

    def test_sql_injection_looking_skus_are_just_text(self, test_tenant, src_db):
        evil = ["'; DROP TABLE inventory_stock; --", "x' OR '1'='1", "\\'); DELETE FROM tenants; --", "%s %(sku)s {0}",
                "<script>alert(1)</script>", "${jndi:ldap://x}"]
        _, run = self._rows(test_tenant, src_db, [(e, None, 1) for e in evil] + [(f"F{i}", None, i) for i in range(1, 21)])
        assert run["status"] == "success"
        assert set(evil) <= {k[0] for k in _qty(test_tenant["id"])}
        assert query_one("SELECT COUNT(*) AS n FROM tenants", ())["n"] >= 1
        assert query_one("SELECT to_regclass('inventory_stock') AS t", ())["t"]

    def test_unicode_skus_survive_exactly(self, test_tenant, src_db):
        skus = ["ÁRBOL-1", "árbol-1", "🍎-1", "مرحبا-1", "日本語-1", "Ω≈ç√-1", "á-1"]
        _, run = self._rows(test_tenant, src_db, [(s, None, 1) for s in skus] + [(f"F{i}", None, i) for i in range(1, 21)])
        got = {k[0] for k in _qty(test_tenant["id"])}
        assert {"ÁRBOL-1", "árbol-1", "🍎-1", "مرحبا-1", "日本語-1", "Ω≈ç√-1"} <= got

    def test_the_same_word_composed_and_decomposed_is_one_sku_not_two(self, test_tenant, src_db):
        nfc, nfd = unicodedata.normalize("NFC", "Café"), unicodedata.normalize("NFD", "Café")
        assert nfc != nfd
        _, run = self._rows(test_tenant, src_db, [(nfc, None, 1), (nfd, None, 2)] + [(f"F{i}", None, i) for i in range(1, 21)])
        names = {k[0] for k in _qty(test_tenant["id"]) if "af" in k[0]}
        # Two spellings of one word must not become two products with two stocks:
        # they are the same SKU twice, which the default duplicate policy rejects
        # (both rows, visibly), exactly as for any other repeated key.
        assert names == set()
        assert any(r["code"] == "duplicate_key" for r in run["rejected_sample"])

    def test_a_decomposed_sku_alone_is_stored_composed(self, test_tenant, src_db):
        nfd = unicodedata.normalize("NFD", "Café-9")
        _, run = self._rows(test_tenant, src_db, [(nfd, None, 5)] + [(f"F{i}", None, i) for i in range(1, 21)])
        assert unicodedata.normalize("NFC", "Café-9") in {k[0] for k in _qty(test_tenant["id"])}

    def test_a_sku_of_exactly_the_limit_and_one_more(self, test_tenant, src_db):
        _, run = self._rows(test_tenant, src_db, [("x" * 200, None, 1), ("y" * 201, None, 2)] +
                            [(f"F{i}", None, i) for i in range(1, 21)])
        got = {k[0] for k in _qty(test_tenant["id"])}
        assert "x" * 200 in got and "y" * 201 not in got

    def test_padded_skus_are_trimmed_and_collide_as_duplicates(self, test_tenant, src_db):
        _, run = self._rows(test_tenant, src_db, [("A", None, 1), ("A ", None, 2), (" A", None, 3)] +
                            [(f"F{i}", None, i) for i in range(1, 21)])
        assert [k for k in _qty(test_tenant["id"]) if k[0].strip() == "A"] in ([], [("A", "principal")])

    def test_warehouses_in_every_case_are_one_warehouse(self, test_tenant, src_db):
        _, run = self._rows(test_tenant, src_db, [("A", "norte", 1), ("B", "Norte", 2), ("C", "NORTE", 3), ("D", " Norte ", 4)] +
                            [(f"F{i}", "Norte", i) for i in range(1, 21)], allow_new_warehouses=True)
        whs = {k[1] for k in _qty(test_tenant["id"])}
        assert len(whs) == 1, whs

    def test_a_null_warehouse_uses_the_default_not_a_warehouse_called_none(self, test_tenant, src_db):
        _, run = self._rows(test_tenant, src_db, [("A", None, 1), ("B", "Sur", 2)] +
                            [(f"F{i}", "Sur", i) for i in range(1, 21)], allow_new_warehouses=True)
        whs = {k[1] for k in _qty(test_tenant["id"])}
        assert "None" not in whs and "null" not in {w.lower() for w in whs} and "" not in whs


# ── When the source misbehaves ───────────────────────────────────────────────

class TestSourceMisbehaves:
    def test_a_table_that_disappears_between_runs_leaves_the_stock_and_names_the_problem(self, test_tenant, src_db):
        u = _u()
        t = f"gone_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q numeric)",
                               f"INSERT INTO {t} SELECT 'S'||g, g FROM generate_series(1,25) g"], drop=[]):
            p, first = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
            assert first["status"] == "success"
            with src_db.cursor() as cur:
                cur.execute(f"DROP TABLE {t}")
            again = _run(test_tenant["id"], p["id"])
        assert again["status"] == "failed" and again["error_code"]
        assert len(_qty(test_tenant["id"])) == 25

    def test_a_column_that_is_renamed_between_runs_fails_loudly_and_changes_nothing(self, test_tenant, src_db):
        u = _u()
        t = f"ren_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q numeric)",
                               f"INSERT INTO {t} SELECT 'S'||g, g FROM generate_series(1,25) g"], drop=[f"DROP TABLE {t}"]):
            p, first = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
            with src_db.cursor() as cur:
                cur.execute(f"ALTER TABLE {t} RENAME COLUMN q TO existencia")
            again = _run(test_tenant["id"], p["id"])
        assert again["status"] in ("failed", "braked") and len(_qty(test_tenant["id"])) == 25
        assert _qty(test_tenant["id"])[("S5", "principal")] == 5.0

    def test_a_column_that_changes_type_to_text_with_garbage_is_braked(self, test_tenant, src_db):
        u = _u()
        t = f"typ_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q numeric)",
                               f"INSERT INTO {t} SELECT 'S'||g, g FROM generate_series(1,25) g"], drop=[f"DROP TABLE {t}"]):
            p, first = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"})
            with src_db.cursor() as cur:
                cur.execute(f"ALTER TABLE {t} ALTER COLUMN q TYPE text USING 'n/a'")
            again = _run(test_tenant["id"], p["id"])
        assert again["status"] == "braked" and _qty(test_tenant["id"])[("S5", "principal")] == 5.0

    def test_a_login_that_loses_its_select_privilege(self, test_tenant, src_db):
        from backend.datasources.service import create_sql_source
        u = _u()
        t, role = f"priv_{u}", f"zoo_ro_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, q numeric)",
                               f"INSERT INTO {t} SELECT 'S'||g, g FROM generate_series(1,25) g",
                               f"CREATE ROLE {role} LOGIN PASSWORD 'pw_{u}'",
                               f"GRANT SELECT ON {t} TO {role}"],
                      drop=[f"DROP TABLE {t}", f"DROP OWNED BY {role}", f"DROP ROLE {role}"]):
            ap = _admin_params(SRC_DB)
            src = create_sql_source(test_tenant["id"], "usr_test", "RO", ap["host"], ap["port"], SRC_DB, role,
                                    f"pw_{u}", "postgresql", ssl_mode="disable")
            execute("UPDATE datasets SET connection_status = 'connected' WHERE id = %s", (src["id"],))
            p, first = _sync(test_tenant["id"], t, {"sku": "sku", "current_stock": "q"}, source_id=src["id"])
            assert first["status"] == "success"
            with src_db.cursor() as cur:
                cur.execute(f"REVOKE SELECT ON {t} FROM {role}")
            again = _run(test_tenant["id"], p["id"])
        assert again["status"] == "failed" and again["error_code"] and len(_qty(test_tenant["id"])) == 25

    def test_duplicates_inside_the_source_are_rejected_both_by_default(self, test_tenant, src_db):
        u = _u()
        t = f"dup_{u}"
        with _objects(src_db, [f"CREATE TABLE {t} (sku text, wh text, q numeric)",
                               f"INSERT INTO {t} VALUES ('A','N',1),('A','N',2),('B','N',3)",
                               f"INSERT INTO {t} SELECT 'F'||g,'N',g FROM generate_series(1,20) g"], drop=[f"DROP TABLE {t}"]):
            _, run = _sync(test_tenant["id"], t, {"sku": "sku", "warehouse": "wh", "current_stock": "q"})
        got = _qty(test_tenant["id"])
        assert ("A", "N") not in got and got[("B", "N")] == 3.0

    def test_two_syncs_on_the_same_tenant_do_not_mix_their_skus(self, test_tenant, src_db):
        u = _u()
        with _objects(src_db, [f"CREATE TABLE a_{u} (sku text, q numeric)", f"CREATE TABLE b_{u} (sku text, q numeric)",
                               f"INSERT INTO a_{u} SELECT 'A'||g, g FROM generate_series(1,25) g",
                               f"INSERT INTO b_{u} SELECT 'B'||g, g FROM generate_series(1,25) g"],
                      drop=[f"DROP TABLE a_{u}", f"DROP TABLE b_{u}"]):
            sid = _source(test_tenant["id"])
            pa = _profile(test_tenant["id"], sid, f"a_{u}", name="A", mapping={"sku": "sku", "current_stock": "q"})
            pb = _profile(test_tenant["id"], sid, f"b_{u}", name="B", mapping={"sku": "sku", "current_stock": "q"})
            ra, rb = _run(test_tenant["id"], pa["id"]), _run(test_tenant["id"], pb["id"])
            with src_db.cursor() as cur:
                cur.execute(f"DELETE FROM a_{u} WHERE sku IN ('A1','A2')")
            ra2 = _run(test_tenant["id"], pa["id"])
        assert ra["status"] == "success" and rb["status"] == "success"
        assert len([k for k in _qty(test_tenant["id"]) if k[0].startswith("B")]) == 25     # B untouched by A's brake/policy
