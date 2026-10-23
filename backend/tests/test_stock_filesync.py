"""A stock file as a sync source: what the analysis concludes, and what happens
to the stock when the file is applied, repeated, changed, wrong or suspicious.

State-based: every claim about stock reads inventory_stock.
"""

from __future__ import annotations

import pytest

from backend.db.connection import query, query_one
from backend.errors import AppError
from backend.inventory_sync import filesync, profiles, tablefile
from backend.tests.test_inventory_sync import _booted, _stock  # noqa: F401


def _t(text, name="x.csv"):
    return tablefile.read_table(name, text.encode("utf-8") if isinstance(text, str) else text)


def _mapped(analysis):
    return {f: m["column"] for f, m in analysis["mapping"].items()}


def _issue(analysis, code):
    return next((i for i in analysis["issues"] if i["code"] == code), None)


# ── What the analysis concludes ──────────────────────────────────────────────

class TestAnalysis:
    @pytest.mark.parametrize("header,expect", [
        ("Codigo,Descripcion,Existencia,Costo Unitario,Bodega",
         {"sku": "Codigo", "display_name": "Descripcion", "current_stock": "Existencia",
          "unit_cost": "Costo Unitario", "warehouse": "Bodega"}),
        ("SKU,Name,On Hand,Unit Cost,Warehouse",
         {"sku": "SKU", "current_stock": "On Hand", "unit_cost": "Unit Cost", "warehouse": "Warehouse"}),
        ("cod_articulo;almacen;saldo", {"sku": "cod_articulo", "warehouse": "almacen", "current_stock": "saldo"}),
        ("MATNR;WERKS;LABST", {"sku": "MATNR", "current_stock": "LABST"}),
        ("ItemId,InventLocationId,PhysicalInvent", {"sku": "ItemId", "current_stock": "PhysicalInvent"}),
        ("product_id,location_id,quantity", {"current_stock": "quantity"}),
        ("Referencia;Existencias;Precio costo", {"sku": "Referencia", "current_stock": "Existencias"}),
    ])
    def test_the_vocabularies_of_real_exports(self, header, expect):
        sep = ";" if ";" in header else ","
        body = sep.join(["A-100", "N", "5", "1"][: len(header.split(sep))])
        body2 = sep.join(["B-200", "S", "7", "2"][: len(header.split(sep))])
        a = filesync.analyze(_t(f"{header}\n{body}\n{body2}\nC-300{sep}N{sep}9\n"))
        got = _mapped(a)
        for field, col in expect.items():
            assert got.get(field) == col, (field, got)

    def test_headers_that_say_nothing_are_guessed_from_the_content(self):
        text = "Column1,Column2,Column3\n" + "".join(f"SKU{i:04d},Producto {i},{i * 3}\n" for i in range(1, 30))
        a = filesync.analyze(_t(text))
        assert a["mapping"]["sku"]["column"] == "Column1"
        assert a["mapping"]["current_stock"]["column"] == "Column3"
        assert a["mapping"]["sku"]["label"] == "low"
        assert _issue(a, "low_confidence")            # a person confirms a guess

    def test_a_headerless_file_still_finds_the_sku_and_the_quantity(self):
        a = filesync.analyze(_t("".join(f"P-{i:03d},{i * 2},{i}.5\n" for i in range(1, 20))))
        assert a["headerless"] is True
        assert "sku" in a["mapping"] and "current_stock" in a["mapping"]

    def test_a_file_with_no_stock_in_it_is_a_blocker(self):
        a = filesync.analyze(_t("Nombre,Apellido\nAna,Perez\nLuis,Gomez\nRosa,Diaz\n"))
        assert a["missing_required"] and _issue(a, "missing_required")["severity"] == "blocker"

    def test_the_file_wide_decimal_verdict(self):
        comma = filesync.analyze(_t("Codigo;Existencia\nA;1.234,5\nB;12,5\nC;7\n"))
        assert comma["decimal"] == "comma" and comma["decimal_evidence"]
        dot = filesync.analyze(_t("Codigo,Existencia\nA,1234.5\nB,12.5\nC,7\n"))
        assert dot["decimal"] == "dot" and dot["decimal_evidence"]
        whole = filesync.analyze(_t("Codigo,Existencia\nA,10\nB,12\nC,7\n"))
        assert whole["decimal"] == "dot" and not whole["decimal_evidence"]

    def test_a_dot_before_three_digits_is_asked_not_guessed(self):
        a = filesync.analyze(_t("Codigo;Existencia\nA;1.250\nB;980\nC;2.400\n"))
        assert a["decimal"] == "ambiguous" and _issue(a, "decimal_ambiguous")
        with pytest.raises(AppError) as e:           # and no profile until somebody answers
            filesync.profile_body(a, name="n")
        assert e.value.params["reason"] == "decimal_unanswered"
        assert filesync.profile_body(a, name="n", decimal="comma")["mapping"]["current_stock"]["decimal"] == "comma"

    def test_a_dash_is_a_question_not_a_silent_zero(self):
        a = filesync.analyze(_t("Codigo,Existencia\nA,5\nB,-\nC,3\n"))
        assert a["dash_as_zero"] and _issue(a, "dash_as_zero")["severity"] == "confirm"
        body = filesync.profile_body(a, name="n")
        assert body["mapping"]["current_stock"]["value_map"]["-"] == "0"
        assert "value_map" not in filesync.profile_body(a, name="n", treat_dash_as_zero=False)["mapping"]["current_stock"]

    def test_excel_ruined_barcodes_hold_the_file(self):
        a = filesync.analyze(_t("Codigo,Existencia\n7.50E+12,5\n7.51E+12,6\nA-1,2\n"))
        assert _issue(a, "sku_scientific")["severity"] == "hold" and _issue(a, "sku_scientific")["params"]["count"] == 2

    def test_duplicates_negatives_and_blank_skus_are_counted(self):
        a = filesync.analyze(_t("Codigo,Bodega,Existencia\nA,N,1\nA,N,2\nB,N,-3\n,N,4\nc,N,1\nC,N,1\n"))
        assert _issue(a, "duplicate_keys")["params"]["count"] == 2   # A/N twice, c/C case-insensitively
        assert _issue(a, "negative_stock")["params"]["count"] == 1
        assert _issue(a, "blank_sku")["params"]["count"] == 1

    def test_rows_the_reader_could_not_split_hold_the_file_above_two_percent(self):
        good = "".join(f"S{i},{i}\n" for i in range(40))
        bad = "".join(f"X{i},1,2,3,4,5\n" for i in range(5))
        a = filesync.analyze(_t("Codigo,Existencia\n" + good + bad))
        assert _issue(a, "unreadable_rows")["severity"] == "hold"
        a = filesync.analyze(_t("Codigo,Existencia\n" + good * 5 + "X,1,2,3\n"))
        assert _issue(a, "unreadable_rows")["severity"] == "warning"

    def test_the_person_can_correct_the_mapping(self):
        t = _t("Codigo,Cantidad,Reservado\nA,5,1\nB,6,2\nC,7,3\n")
        a = filesync.analyze(t, mapping_override={"current_stock": "Reservado"})
        assert _mapped(a)["current_stock"] == "Reservado" and a["mapping"]["current_stock"]["label"] == "high"
        with pytest.raises(AppError):
            filesync.analyze(t, mapping_override={"current_stock": "Nope"})

    def test_preview_is_the_first_rows_as_canonical_fields(self):
        a = filesync.analyze(_t("Codigo,Existencia\nA,1\nB,2\n"))
        assert a["preview"][0] == {"sku": "A", "current_stock": 1} or a["preview"][0]["sku"] == "A"


# ── Applying it ──────────────────────────────────────────────────────────────

def _profile(tid, csv_text, **overrides):
    """Analyse a file, make its profile, preview and enable it: what the screen's
    confirm button does."""
    table = _t(csv_text)
    analysis = filesync.analyze(table)
    body = filesync.profile_body(analysis, name="file", decimal=overrides.pop("decimal", None) or
                                 (analysis["decimal"] if analysis["decimal"] != "ambiguous" else "dot"),
                                 fresh_tenant=True)
    body.update(overrides)
    p = profiles.create(tid, "usr_test", body)
    rows, _, _ = filesync.align(p, table)
    from backend.inventory_sync import ingest
    ingest.ingest(tid, "usr_test", p["id"], batch_id=f"preview-{p['id'][:8]}", rows=rows, dry_run=True)
    profiles.set_enabled(tid, p["id"], True)
    return profiles.get(tid, p["id"]), table


def _apply(tid, profile, csv_text, key, **kw):
    return filesync.apply(tid, "usr_test", profile, _t(csv_text), key, **kw)


def _qty(tid):
    return {k: float(v["current_stock"]) for k, v in _stock(tid).items()}


BASE = "Codigo,Bodega,Existencia,Costo\n" + "".join(f"S{i:02d},Norte,{i * 10},{i}.5\n" for i in range(1, 11))


class TestApplying:
    def test_a_file_becomes_stock_and_repeating_it_changes_nothing(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        run = _apply(tid, p, BASE, "h1")
        assert run["status"] == "success" and run["created"] == 10
        stock = _stock(tid)
        assert float(stock[("S03", "Norte")]["current_stock"]) == 30
        assert float(stock[("S03", "Norte")]["unit_cost"]) == 3.5
        again = _apply(tid, p, BASE, "h1")                      # same bytes, same key: replayed
        assert again["id"] == run["id"]
        assert query_one("SELECT COUNT(*) AS n FROM inventory_sync_runs WHERE profile_id = %s", (p["id"],))["n"] >= 1
        third = _apply(tid, p, BASE, "h2")                      # same rows, new key: nothing to write
        assert third["created"] == 0 and third["updated"] == 0 and third["unchanged"] == 10

    def test_a_changed_file_updates_only_what_changed(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        changed = BASE.replace("S05,Norte,50,5.5", "S05,Norte,55,5.5")
        run = _apply(tid, p, changed, "h2")
        assert run["updated"] == 1 and run["unchanged"] == 9
        assert _qty(tid)[("S05", "Norte")] == 55

    def test_headers_reordered_and_recased_are_the_same_file(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        same = "EXISTENCIA,COSTO,codigo,BODEGA\n" + "".join(f"{i * 11},{i}.5,S{i:02d},Norte\n" for i in range(1, 11))
        t = _t(same)
        assert filesync.check_against(p, t, filesync.analyze(t)) is None
        run = filesync.apply(tid, "usr_test", p, t, "h2")
        assert run["status"] == "success" and _qty(tid)[("S03", "Norte")] == 33

    def test_a_missing_mapped_column_holds_the_file_and_never_applies(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        broken = "Codigo,Bodega,Cantidad\nS01,Norte,999\n"
        t = _t(broken)
        hold = filesync.check_against(p, t, filesync.analyze(t))
        assert hold["code"] == "file_drop_stock_columns_changed"
        with pytest.raises(AppError):
            filesync.apply(tid, "usr_test", p, t, "h2")
        assert _qty(tid)[("S01", "Norte")] == 10

    def test_a_switch_of_decimal_convention_holds_the_file(self, test_tenant):
        tid = test_tenant["id"]
        dot = "Codigo,Existencia\nA,12.5\nB,3.5\nC,7\n"
        p, _ = _profile(tid, dot)
        assert profiles.get(tid, p["id"])["mapping"]["current_stock"]["decimal"] == "dot"
        t = _t("Codigo;Existencia\nA;12,5\nB;3,5\nC;7\n")
        hold = filesync.check_against(p, t, filesync.analyze(t))
        assert hold["code"] == "file_drop_stock_decimal_changed" and hold["params"] == {"was": "dot", "now": "comma"}
        # whole numbers prove nothing, so they are not a switch
        t2 = _t("Codigo,Existencia\nA,12\nB,3\n")
        assert filesync.check_against(p, t2, filesync.analyze(t2)) is None

    def test_decimal_comma_quantities_are_not_read_as_thousands(self, test_tenant):
        tid = test_tenant["id"]
        text = "Codigo;Existencia\nA;12,5\nB;1.234,5\nC;7\n"
        p, _ = _profile(tid, text)
        _apply(tid, p, text, "h1")
        assert _qty(tid) == {("A", "principal"): 12.5, ("B", "principal"): 1234.5, ("C", "principal"): 7.0}

    def test_the_dash_is_zero_only_after_the_person_said_so(self, test_tenant):
        tid = test_tenant["id"]
        text = "Codigo,Existencia\nA,5\nB,-\nC,3\n"
        p, _ = _profile(tid, text)
        _apply(tid, p, text, "h1")
        assert _qty(tid)[("B", "principal")] == 0.0

    def test_duplicates_negatives_and_garbage_cells_are_rejected_rows_not_stock(self, test_tenant):
        tid = test_tenant["id"]
        good = "".join(f"G{i:02d},N,{i}\n" for i in range(1, 21))
        text = "Codigo,Bodega,Existencia\nA,N,1\nA,N,2\nB,N,-3\nC,N,abc\nD,N,\n" + good
        p, _ = _profile(tid, text, allow_new_warehouses=True)
        run = _apply(tid, p, text, "h1")
        assert run["status"] == "success" and run["created"] == 20               # only the G rows
        assert {k[0] for k in _qty(tid)} == {f"G{i:02d}" for i in range(1, 21)}
        codes = {r["code"] for r in run["rejected_sample"]}
        assert "not_a_number" in codes and run["rejected"] >= 4

    def test_an_unknown_warehouse_is_refused_once_there_is_stock(self, test_tenant):
        from backend.inventory import warehouse_service as wh_svc
        tid = test_tenant["id"]
        wh_svc.create_warehouse(tid, "Norte")
        p, _ = _profile(tid, BASE, allow_new_warehouses=False)
        _apply(tid, p, BASE, "h1")
        typo = BASE.replace("S01,Norte", "S01,Nroet")
        run = _apply(tid, p, typo, "h2")
        assert ("S01", "Nroet") not in _qty(tid)                       # the typo did not invent a warehouse
        assert query_one("SELECT COUNT(*) AS n FROM warehouses WHERE tenant_id = %s AND name = 'Nroet'",
                         (tid,))["n"] == 0
        assert run["rejected"] >= 1 and _qty(tid)[("S01", "Norte")] == 10

    def test_a_first_file_into_an_empty_catalogue_with_new_warehouses_forbidden_is_braked_not_lost(
            self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE, allow_new_warehouses=False)
        run = _apply(tid, p, BASE, "h1")
        assert run["status"] == "braked" and _qty(tid) == {}

    def test_a_big_file_goes_through_in_parts(self, test_tenant, monkeypatch):
        tid = test_tenant["id"]
        monkeypatch.setattr(filesync, "PART_ROWS", 700)
        text = "Codigo,Existencia\n" + "".join(f"B{i:05d},{i % 50}\n" for i in range(3000))
        p, _ = _profile(tid, text)
        run = _apply(tid, p, text, "big")
        assert run["status"] == "success" and run["created"] == 3000
        assert query_one("SELECT COUNT(*) AS n FROM inventory_stock WHERE tenant_id = %s", (tid,))["n"] == 3000
        parts = query_one("SELECT COUNT(*) AS n FROM inventory_sync_ingest_batches WHERE profile_id = %s", (p["id"],))["n"]
        assert parts == 5

    def test_a_partial_file_never_treats_absent_skus_as_gone(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        run = _apply(tid, p, "Codigo,Bodega,Existencia,Costo\nS01,Norte,999,1.5\n", "delta", partial=True)
        assert run["status"] == "success" and run["updated"] == 1
        assert len(_qty(tid)) == 10 and _qty(tid)[("S01", "Norte")] == 999

    def test_another_company_never_sees_it(self, test_tenant):
        from backend.tenants.service import create_tenant
        tid = test_tenant["id"]
        other = create_tenant("Another company")["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        assert len(_stock(tid)) == 10 and _stock(other) == {}
        other_p, _ = _profile(other, BASE.replace("Norte", "Sur"))
        _apply(other, other_p, BASE.replace("Norte", "Sur"), "h1")
        assert {k[1] for k in _stock(tid)} == {"Norte"} and {k[1] for k in _stock(other)} == {"Sur"}


# ── The brake and the person ─────────────────────────────────────────────────

class TestBrake:
    def test_a_truncated_export_is_braked_and_a_person_can_override(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        truncated = "Codigo,Bodega,Existencia,Costo\nS01,Norte,10,1.5\nS02,Norte,20,2.5\n"
        run = _apply(tid, p, truncated, "h2")
        assert run["status"] == "braked" and run["error_code"].startswith("brake_")
        assert len(_qty(tid)) == 10 and _qty(tid)[("S03", "Norte")] == 30           # nothing changed
        paused = profiles.get(tid, p["id"])
        assert paused["health"] == "paused"
        with pytest.raises(AppError) as e:                                            # and stays paused
            _apply(tid, paused, BASE, "h3")
        assert e.value.code == "inventory_sync_paused"
        forced = _apply(tid, paused, truncated, "h2:ok", override_brake=True)
        assert forced["status"] == "success"
        assert profiles.get(tid, p["id"])["health"] != "paused"
        assert _apply(tid, profiles.get(tid, p["id"]), BASE, "h4")["status"] == "success"

    def test_a_mass_quantity_jump_is_braked(self, test_tenant):
        tid = test_tenant["id"]
        rows = 30                                       # the jump check needs 20+ matching rows
        boxes = "Codigo,Bodega,Existencia\n" + "".join(f"S{i:02d},Norte,{i * 10}\n" for i in range(1, rows + 1))
        p, _ = _profile(tid, boxes)
        _apply(tid, p, boxes, "h1")
        # The ERP now exports units instead of cases: every quantity x100.
        units = "Codigo,Bodega,Existencia\n" + "".join(f"S{i:02d},Norte,{i * 1000}\n" for i in range(1, rows + 1))
        run = _apply(tid, p, units, "h2")
        assert run["status"] == "braked" and run["error_code"] == "brake_mass_quantity_change"
        assert _qty(tid)[("S03", "Norte")] == 30

    def test_an_all_rejected_file_is_braked(self, test_tenant):
        tid = test_tenant["id"]
        p, _ = _profile(tid, BASE)
        _apply(tid, p, BASE, "h1")
        run = _apply(tid, p, "Codigo,Bodega,Existencia,Costo\n" + "".join(
            f"S{i:02d},Norte,n/a,1\n" for i in range(1, 11)), "h2")
        assert run["status"] == "braked"
        assert _qty(tid)[("S03", "Norte")] == 30
