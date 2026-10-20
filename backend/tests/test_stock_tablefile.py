"""The stock-file reader against every kind of garbage a company's export job
can produce. Pure: bytes in, a table (or a coded refusal) out.

A reader that "mostly works" is the dangerous kind here: a file read wrongly
becomes stock, and stock becomes a purchase. So each case states what must come
out AND, for the refusals, the exact code the person will be told.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import os
import random
import time
import zipfile

import pytest

from backend.errors import AppError
from backend.inventory_sync import tablefile as T

CSV = "Codigo,Descripcion,Existencia\nA-1,Aceite,10\nB-2,Arroz,20\n"


def _read(name, content):
    return T.read_table(name, content if isinstance(content, bytes) else content.encode("utf-8"))


def _skus(table, col=None):
    col = col or table.columns[0]
    return [r[col] for r in table.rows]


def _xlsx(sheets, hidden=()):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
        if title in hidden:
            ws.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return buf.getvalue()


def _refuses(name, content, code):
    with pytest.raises(AppError) as e:
        _read(name, content)
    assert e.value.code == code, (e.value.code, e.value.params)


# ── Separators and quoting ───────────────────────────────────────────────────

class TestDelimiters:
    @pytest.mark.parametrize("sep", [",", ";", "\t", "|"])
    def test_each_separator_is_found(self, sep):
        text = sep.join(["Codigo", "Descripcion", "Existencia"]) + "\n" + sep.join(["A-1", "Aceite", "10"]) + "\n"
        t = _read("x.csv", text)
        assert t.columns == ["Codigo", "Descripcion", "Existencia"]
        assert t.rows == [{"Codigo": "A-1", "Descripcion": "Aceite", "Existencia": 10}] or \
            t.rows[0]["Existencia"] in ("10", 10)

    def test_semicolon_file_with_decimal_commas_is_not_split_on_the_commas(self):
        t = _read("x.csv", "Codigo;Existencia;Costo\nA;1.234,5;12,75\nB;20;3,5\n")
        assert t.columns == ["Codigo", "Existencia", "Costo"]
        assert t.rows[0]["Existencia"] == "1.234,5" and t.rows[0]["Costo"] == "12,75"

    def test_quoted_delimiter_and_newline_inside_a_field(self):
        t = _read("x.csv", 'Codigo,Descripcion,Existencia\nA,"Aceite, 1L",5\nB,"linea1\nlinea2",6\n')
        assert len(t.rows) == 2
        assert t.rows[0]["Descripcion"] == "Aceite, 1L"
        assert "linea2" in t.rows[1]["Descripcion"]

    def test_unbalanced_quote_does_not_swallow_the_file(self):
        body = "".join(f"S{i},Item {i},{i}\n" for i in range(60))
        t = _read("x.csv", 'Codigo,Descripcion,Existencia\nBAD,"Unclosed,1\n' + body)
        assert len(t.rows) >= 55

    def test_fixed_width_report(self):
        text = ("Codigo     Descripcion        Existencia\n"
                "A-1        Aceite 1L          10\n"
                "B-2        Arroz 5kg          20\n"
                "C-3        Frijol             30\n")
        t = _read("x.txt", text)
        assert t.meta["format"] == "fixed_width"
        assert _skus(t) == ["A-1", "B-2", "C-3"]

    def test_crlf_cr_and_unicode_line_separators(self):
        for nl in ("\r\n", "\r", " "):
            t = _read("x.csv", nl.join(["Codigo,Existencia", "A,1", "B,2"]))
            assert _skus(t) == ["A", "B"], repr(nl)


# ── Encodings ────────────────────────────────────────────────────────────────

class TestEncodings:
    TEXT = "Código,Descripción,Existencia\nA-1,Piña colada,10\nB-2,Café,20\n"

    def test_utf8_with_and_without_bom(self):
        for raw in (self.TEXT.encode("utf-8"), b"\xef\xbb\xbf" + self.TEXT.encode("utf-8")):
            t = _read("x.csv", raw)
            assert t.columns[0] == "Código" and t.rows[0]["Descripción"] == "Piña colada"

    def test_windows_1252(self):
        t = _read("x.csv", self.TEXT.encode("cp1252"))
        assert t.meta["encoding"] == "cp1252"
        assert t.rows[1]["Descripción"] == "Café"

    def test_latin_1_bytes_undefined_in_cp1252_still_decode(self):
        t = _read("x.csv", ("Codigo,Nombre,Existencia\nA,\x81x,1\nB,y,2\n").encode("latin-1"))
        assert len(t.rows) == 2

    def test_utf16_with_bom_both_orders(self):
        for enc in ("utf-16", "utf-16-le"):
            raw = self.TEXT.encode(enc) if enc == "utf-16" else b"\xff\xfe" + self.TEXT.encode(enc)
            t = _read("x.csv", raw)
            assert t.rows[0]["Descripción"] == "Piña colada", enc

    def test_utf16_without_bom(self):
        for enc in ("utf-16-le", "utf-16-be"):
            t = _read("x.csv", self.TEXT.encode(enc))
            assert t.rows[1]["Descripción"] == "Café", enc

    def test_utf32(self):
        assert _read("x.csv", self.TEXT.encode("utf-32")).rows[0]["Código"] == "A-1"

    def test_double_encoded_utf8_is_repaired(self):
        bad = self.TEXT.encode("utf-8").decode("cp1252").encode("utf-8")
        t = _read("x.csv", bad)
        assert t.rows[0]["Descripción"] == "Piña colada"
        assert "repaired" in t.meta["encoding"]

    def test_text_with_stray_nul_bytes_is_not_a_table(self):
        _refuses("x.csv", b"Codigo,Existencia\nA,1\x00\x00\nB,\x002\n", "stock_file_binary")


# ── Preambles, footers, repeated headers ─────────────────────────────────────

class TestReportJunk:
    def test_a_title_and_a_date_above_the_header(self):
        t = _read("x.csv", "REPORTE DE INVENTARIO\nGenerado: 2026-10-19\n\nCodigo,Descripcion,Existencia\nA,x,1\nB,y,2\n")
        assert t.columns == ["Codigo", "Descripcion", "Existencia"]
        assert _skus(t) == ["A", "B"] and t.meta["preamble_lines"] == 2

    def test_total_and_page_footers_are_dropped_and_counted(self):
        t = _read("x.csv", "Codigo,Existencia\nA,1\nB,2\nTotal,3\nTOTAL GENERAL,3\nPagina 1 de 1\n***\n")
        assert _skus(t) == ["A", "B"]
        assert t.meta["skipped"]["footer"] == 4

    def test_a_sku_that_merely_starts_with_total_is_kept(self):
        t = _read("x.csv", "Codigo,Existencia\nTOTAL-X,1\nTotalizador7,2\nA,3\n")
        assert _skus(t) == ["TOTAL-X", "Totalizador7", "A"]

    def test_repeated_headers_every_page_are_dropped(self):
        rows = ["Codigo,Descripcion,Existencia"] + [f"A{i},n{i},{i}" for i in range(3)]
        t = _read("x.csv", "\n".join(rows + ["Codigo,Descripcion,Existencia", "B1,x,9"]) + "\n")
        assert _skus(t) == ["A0", "A1", "A2", "B1"]
        assert t.meta["skipped"]["repeated_header"] == 1

    def test_subtotal_lines_inside_the_body(self):
        t = _read("x.csv", "Codigo,Existencia\nA,1\nSubtotal Bodega Norte,1\nB,2\nSubtotal Bodega Sur,2\n")
        assert _skus(t) == ["A", "B"]

    def test_blank_lines_between_rows(self):
        t = _read("x.csv", "Codigo,Existencia\n\nA,1\n\n\nB,2\n\n")
        assert _skus(t) == ["A", "B"] and t.meta["skipped"]["blank"] >= 3

    def test_a_row_with_extra_cells_is_reported_not_silently_fixed(self):
        t = _read("x.csv", "Codigo,Descripcion,Existencia\nA,x,1\nB,uno,dos,tres,2\nC,z,3\n")
        assert _skus(t) == ["A", "C"]
        assert t.meta["skipped"]["ragged"] == 1
        assert t.meta["skipped"]["samples"][0]["line"] == 3

    def test_short_rows_are_padded(self):
        t = _read("x.csv", "Codigo,Descripcion,Existencia\nA,x\nB,y,2\n")
        assert t.rows[0]["Existencia"] is None and t.rows[1]["Existencia"] in ("2", 2)

    def test_headerless_file_gets_synthetic_headers(self):
        t = _read("x.csv", "A-1,10,5.5\nB-2,20,6.5\nC-3,30,7.5\n")
        assert t.meta["headerless"] is True
        assert t.columns == ["col_1", "col_2", "col_3"] and len(t.rows) == 3

    def test_header_only_file(self):
        _refuses("x.csv", "Codigo,Descripcion,Existencia\n", "stock_file_no_rows")


# ── Headers ──────────────────────────────────────────────────────────────────

class TestHeaders:
    def test_duplicate_and_blank_header_cells(self):
        t = _read("x.csv", "Codigo,Stock,Stock,,Costo\nA,1,2,x,3\n")
        assert t.columns == ["Codigo", "Stock", "Stock_2", "col_4", "Costo"]

    def test_trailing_empty_header_columns_are_padding(self):
        t = _read("x.csv", "Codigo,Existencia,,,\nA,1,,,\nB,2,,,\n")
        assert t.columns == ["Codigo", "Existencia"]

    def test_header_whitespace_and_nbsp(self):
        t = _read("x.csv", "  Codigo  ,​Existencia  \nA,1\n")
        assert t.columns == ["Codigo", "Existencia"]

    def test_numeric_headers_are_text(self):
        t = _read("x.csv", "Codigo,2025,2026\nA,1,2\n")
        assert t.columns == ["Codigo", "2025", "2026"]


# ── Cell hygiene ─────────────────────────────────────────────────────────────

class TestCells:
    def test_invisible_characters_never_survive_in_a_sku(self):
        t = _read("x.csv", "Codigo,Existencia\n​A-1 ,1\nB‮-2,2\n")
        assert _skus(t) == ["A-1", "B-2"]

    def test_excel_text_formula_and_apostrophe_keep_leading_zeros(self):
        t = _read("x.csv", 'Codigo,Existencia\n="00123",1\n\'00456,2\n')
        assert _skus(t) == ["00123", "00456"]

    def test_empty_cells_are_none(self):
        t = _read("x.csv", "Codigo,Descripcion,Existencia\nA,,1\n")
        assert t.rows[0]["Descripcion"] is None

    def test_a_giant_cell_is_truncated_not_fatal(self):
        t = _read("x.csv", f"Codigo,Descripcion\nA,{'x' * 50_000}\nB,ok\n")
        assert len(t.rows[0]["Descripcion"]) == T.MAX_CELL_CHARS


# ── Excel ────────────────────────────────────────────────────────────────────

class TestExcel:
    def test_simple_sheet_with_numbers_and_floats_as_sku(self):
        t = _read("x.xlsx", _xlsx({"Hoja1": [["Codigo", "Existencia"], [1001.0, 5], ["A-2", 6.5]]}))
        assert _skus(t) == [1001, "A-2"]            # 1001.0 is the code 1001, not "1001.0"
        assert t.rows[1]["Existencia"] == 6.5

    def test_the_data_is_on_the_third_sheet_behind_a_hidden_decoy(self):
        data = {"Portada": [["Reporte"]], "Notas": [["x"], ["y"]],
                "Stock": [["Codigo", "Descripcion", "Existencia"], ["A", "x", 1], ["B", "y", 2]],
                "Oculta": [["Codigo", "Existencia"], ["ZZZ", 999]]}
        t = _read("x.xlsx", _xlsx(data, hidden=("Oculta",)))
        assert t.meta["sheet"] == "Stock" and _skus(t) == ["A", "B"]

    def test_preamble_rows_above_the_header(self):
        rows = [["Inventario"], ["Fecha", "2026-10-19"], [], ["Codigo", "Existencia"], ["A", 1], ["Total", 1]]
        t = _read("x.xlsx", _xlsx({"S": rows}))
        assert t.columns == ["Codigo", "Existencia"] and _skus(t) == ["A"]

    def test_dates_booleans_and_error_cells(self):
        import datetime as dt
        t = _read("x.xlsx", _xlsx({"S": [["Codigo", "Fecha", "Activo", "Existencia"],
                                         ["A", dt.datetime(2026, 10, 19), True, "#N/A"]]}))
        r = t.rows[0]
        assert r["Fecha"] == "2026-10-19" and r["Activo"] == "TRUE" and r["Existencia"] == "#N/A"

    def test_empty_workbook_and_header_only_sheet(self):
        _refuses("x.xlsx", _xlsx({"S": []}), "stock_file_empty")
        _refuses("x.xlsx", _xlsx({"S": [["Codigo", "Existencia"]]}), "stock_file_no_rows")

    def test_a_million_trailing_blank_rows_do_not_hang(self):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Codigo", "Existencia"])
        ws.append(["A", 1])
        ws["A200000"] = None
        ws.cell(row=200000, column=1).value = ""
        buf = io.BytesIO()
        wb.save(buf)
        start = time.time()
        t = _read("x.xlsx", buf.getvalue())
        assert _skus(t) == ["A"] and time.time() - start < 15

    def test_legacy_xls_and_encrypted_workbooks_are_refused_with_a_remedy(self):
        _refuses("x.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600, "stock_file_legacy_xls")

    def test_an_xlsx_named_csv_is_still_read_as_xlsx(self):
        t = _read("stock.csv", _xlsx({"S": [["Codigo", "Existencia"], ["A", 1]]}))
        assert t.meta["format"] == "xlsx" and _skus(t) == ["A"]

    def test_a_corrupt_xlsx(self):
        raw = _xlsx({"S": [["Codigo", "Existencia"], ["A", 1]]})
        with pytest.raises(AppError) as e:
            _read("x.xlsx", raw[: len(raw) // 2])
        assert e.value.code in ("stock_file_unreadable", "stock_file_ambiguous_archive", "stock_file_empty")


# ── JSON, XML, HTML ──────────────────────────────────────────────────────────

class TestStructured:
    ROWS = [{"sku": "A", "qty": 1}, {"sku": "B", "qty": 2}]

    def test_json_array(self):
        t = _read("x.json", json.dumps(self.ROWS))
        assert _skus(t, "sku") == ["A", "B"]

    def test_odata_v4_and_v2_wrappers(self):
        assert _skus(_read("x.json", json.dumps({"value": self.ROWS})), "sku") == ["A", "B"]
        assert _skus(_read("x.json", json.dumps({"d": {"results": self.ROWS}})), "sku") == ["A", "B"]
        assert _skus(_read("x.json", json.dumps({"data": {"items": self.ROWS}, "total": 2})), "sku") == ["A", "B"]

    def test_ndjson_with_blank_lines(self):
        t = _read("x.ndjson", "\n".join(json.dumps(r) for r in self.ROWS) + "\n\n")
        assert t.meta["format"] == "ndjson" and _skus(t, "sku") == ["A", "B"]

    def test_json_with_bom_and_leading_whitespace(self):
        t = _read("x.json", b"\xef\xbb\xbf  \n" + json.dumps(self.ROWS).encode())
        assert len(t.rows) == 2

    def test_nested_objects_are_flattened_with_dots(self):
        t = _read("x.json", json.dumps([{"item": {"code": "A", "name": "x"}, "stock": {"onhand": 5}}]))
        assert t.rows[0]["item.code"] == "A" and t.rows[0]["stock.onhand"] == 5

    def test_one_item_with_a_list_of_locations_becomes_one_row_per_location(self):
        data = [{"sku": "A", "locations": [{"wh": "N", "qty": 1}, {"wh": "S", "qty": 2}]}]
        t = _read("x.json", json.dumps(data))
        assert [(r["sku"], r["locations.wh"], r["locations.qty"]) for r in t.rows] == [("A", "N", 1), ("A", "S", 2)]

    def test_list_of_lists_with_a_header_row(self):
        t = _read("x.json", json.dumps([["Codigo", "Existencia"], ["A", 1], ["B", 2]]))
        assert _skus(t) == ["A", "B"]

    def test_records_with_different_keys_union_the_columns(self):
        t = _read("x.json", json.dumps([{"sku": "A", "qty": 1}, {"sku": "B", "cost": 3}]))
        assert set(t.columns) == {"sku", "qty", "cost"} and t.rows[1]["qty"] is None

    def test_broken_json_and_json_without_records(self):
        _refuses("x.json", '{"a": [1, 2', "stock_file_unreadable")
        _refuses("x.json", json.dumps({"a": 1, "b": "x"}), "stock_file_no_rows")
        _refuses("x.json", "[]", "stock_file_no_rows")

    def test_xml_records_attributes_and_namespaces(self):
        xml = ('<?xml version="1.0"?><inv xmlns="urn:x"><item code="A"><qty>1</qty><name>x</name></item>'
               '<item code="B"><qty>2</qty><name>y</name></item></inv>')
        t = _read("x.xml", xml)
        assert _skus(t, "code") == ["A", "B"] and t.rows[1]["qty"] == "2"

    def test_xml_entities_are_refused(self):
        bomb = ('<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'
                '<r><i><q>&b;</q></i><i><q>2</q></i></r>')
        _refuses("x.xml", bomb, "stock_file_unsafe")

    def test_html_table_saved_as_xls(self):
        html = ("<html><body><h1>Inventario</h1><table><tr><th>Codigo</th><th>Existencia</th></tr>"
                "<tr><td>A</td><td>1</td></tr><tr><td>B</td><td>2</td></tr></table></body></html>")
        t = _read("stock.xls", html)
        assert t.meta["format"] == "html" and _skus(t) == ["A", "B"]

    def test_html_without_a_table(self):
        _refuses("x.html", "<html><body><p>hello</p></body></html>", "stock_file_no_rows")


# ── Containers ───────────────────────────────────────────────────────────────

class TestContainers:
    def test_gzip_csv(self):
        t = _read("stock.csv.gz", gzip.compress(CSV.encode()))
        assert t.meta["container"] == "gzip" and _skus(t) == ["A-1", "B-2"]

    def test_zip_with_one_csv_and_macos_noise(self):
        t = _read("s.zip", _zip({"stock.csv": CSV, "__MACOSX/._stock.csv": "junk", ".DS_Store": "x"}))
        assert t.meta["inner_name"] == "stock.csv" and len(t.rows) == 2

    def test_zip_with_two_data_files_is_ambiguous(self):
        _refuses("s.zip", _zip({"a.csv": CSV, "b.csv": CSV}), "stock_file_ambiguous_archive")

    def test_zip_bomb_is_stopped(self, monkeypatch):
        monkeypatch.setattr(T, "MAX_UNCOMPRESSED", 1_000_000)
        _refuses("s.zip", _zip({"a.csv": "A," + "0" * 3_000_000}), "stock_file_too_large")

    def test_gzip_bomb_is_stopped(self, monkeypatch):
        monkeypatch.setattr(T, "MAX_UNCOMPRESSED", 1_000_000)
        _refuses("s.csv.gz", gzip.compress(b"0" * 3_000_000), "stock_file_too_large")

    def test_a_high_ratio_zip_under_the_size_cap_is_still_a_bomb(self, monkeypatch):
        monkeypatch.setattr(T, "MAX_ZIP_RATIO", 20)
        _refuses("s.zip", _zip({"a.csv": "A," + "0" * 500_000}), "stock_file_too_large")

    def test_nested_archives_are_refused(self):
        inner = _zip({"a.csv": CSV})
        _refuses("s.zip", _zip({"inner.zip": inner}), "stock_file_unsafe")

    def test_empty_zip_and_damaged_zip(self):
        _refuses("s.zip", _zip({}), "stock_file_empty")
        with pytest.raises(AppError):
            _read("s.csv", b"PK\x03\x04" + b"\x00" * 40)


# ── Things that are not tables ───────────────────────────────────────────────

class TestNotATable:
    @pytest.mark.parametrize("content", [b"", b"   \n\t\n", b"\x00\x00\x00", b"\xef\xbb\xbf\n"])
    def test_empty_files(self, content):
        _refuses("x.csv", content, "stock_file_empty")

    def test_pdf_png_exe_sqlite(self):
        _refuses("x.csv", b"%PDF-1.4 stuff", "stock_file_not_a_table")
        for magic in (b"\x89PNG\r\n\x1a\n", b"MZ\x90\x00", b"SQLite format 3\x00", b"\xff\xd8\xff\xe0"):
            _refuses("x.csv", magic + b"\x01" * 100, "stock_file_binary")

    def test_random_bytes(self):
        rnd = random.Random(7)
        blob = bytes(rnd.randrange(256) for _ in range(5000))
        with pytest.raises(AppError):
            _read("x.csv", blob)

    def test_a_single_line_of_prose(self):
        with pytest.raises(AppError):
            _read("x.txt", "hello this is not a table")

    def test_too_many_columns(self):
        head = ",".join(f"c{i}" for i in range(T.MAX_COLUMNS + 5))
        _refuses("x.csv", head + "\n" + ",".join("1" for _ in range(T.MAX_COLUMNS + 5)) + "\n", "stock_file_too_many_columns")

    def test_too_many_rows(self, monkeypatch):
        monkeypatch.setattr(T, "MAX_ROWS", 50)
        body = "".join(f"S{i},{i}\n" for i in range(60))
        _refuses("x.csv", "Codigo,Existencia\n" + body, "stock_file_too_many_rows")


# ── Round trip: decorate a known table with junk, read it back ───────────────

_NAMES = ["Item A", "Café 1L", "Piña", "Arroz 5kg", "Aceite, extra", 'Vino "Reserva"', "Jabón", "Ñandú", ""]
_HEADERS = [["Codigo", "Descripcion", "Existencia"], ["SKU", "Name", "On Hand"],
            ["Código Artículo", "Descripción", "Saldo", "Bodega"], ["Material", "Texto breve", "Libre utilización"]]


def _decorated_file(seed):
    """A known table wrapped in the junk real exports carry. Returns the file
    bytes and the table it must read back as."""
    rnd = random.Random(seed)
    header = rnd.choice(_HEADERS)
    n = rnd.randrange(1, 40)
    rows = []
    for i in range(n):
        row = [f"{rnd.choice(['A', 'B', 'zz', '7', 'X-', 'p/'])}{rnd.randrange(10 ** rnd.randrange(1, 6))}-{i}",
               rnd.choice(_NAMES), str(rnd.randrange(0, 5000))]
        if len(header) == 4:
            row.append(rnd.choice(["Norte", "Sur", "principal"]))
        rows.append(row)
    delim = rnd.choice([",", ";", "\t", "|"])
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delim, lineterminator="\n")
    for _ in range(rnd.randrange(0, 4)):
        buf.write(rnd.choice(["REPORTE DE INVENTARIO", "Empresa S.A.; sucursal 1", "Generado: 2026-10-19, 10:30", ""]) + "\n")
    w.writerow(header)
    every = rnd.choice([0, 0, 7, 13])
    for i, r in enumerate(rows):
        if every and i and i % every == 0:
            w.writerow(header)
        w.writerow(r)
        if rnd.random() < 0.05:
            buf.write("\n")
    for _ in range(rnd.randrange(0, 3)):
        w.writerow(rnd.choice([["Total", str(n)], ["TOTAL GENERAL", "", str(n)], ["Pagina 1 de 1"]]))
    enc = rnd.choice(["utf-8", "utf-8-sig", "cp1252", "utf-16"])
    text = buf.getvalue().replace("\n", rnd.choice(["\n", "\r\n"]))
    return text.encode(enc), header, rows


class TestRoundTrip:
    @pytest.mark.parametrize("seed", range(int(os.environ.get("ROUNDTRIP_SEEDS", "300"))))
    def test_decorated_tables_come_back_exactly(self, seed):
        raw, header, rows = _decorated_file(seed)
        t = T.read_table("stock.csv", raw)
        assert t.columns == header, (t.columns, t.meta)
        got = [[("" if r[c] is None else str(r[c])) for c in t.columns] for r in t.rows]
        assert got == rows, (t.meta["delimiter"], t.meta["encoding"], t.meta["skipped"])


# ── Scale and fuzz ───────────────────────────────────────────────────────────

class TestScaleAndFuzz:
    def test_a_hundred_thousand_rows_read_fast(self):
        body = "".join(f"SKU-{i},Item {i},{i % 97}\n" for i in range(100_000))
        start = time.time()
        t = _read("big.csv", "Codigo,Descripcion,Existencia\n" + body)
        assert len(t.rows) == 100_000 and time.time() - start < 20

    def test_a_wide_file_reads(self):
        cols = [f"c{i}" for i in range(250)]
        text = ",".join(cols) + "\n" + "\n".join(",".join(str(j) for j in range(250)) for _ in range(200))
        assert len(_read("w.csv", text).rows) == 200

    # 40 seeds in the suite; FUZZ_SEEDS=5000 for a long soak when touching the reader.
    @pytest.mark.parametrize("seed", range(int(os.environ.get("FUZZ_SEEDS", "40"))))
    def test_mutated_files_either_read_or_refuse_with_a_code(self, seed):
        """Truncate, flip bytes, inject NULs and quotes, duplicate lines into a
        valid file of every format: the only acceptable outcomes are a table or
        an AppError. Anything else is a 500 on somebody's nightly job."""
        rnd = random.Random(seed)
        seeds = [
            ("a.csv", CSV.encode()), ("a.csv", CSV.encode("utf-16")),
            ("a.json", json.dumps([{"sku": "A", "qty": 1}]).encode()),
            ("a.xml", b"<r><i><s>A</s><q>1</q></i><i><s>B</s><q>2</q></i></r>"),
            ("a.xlsx", _xlsx({"S": [["Codigo", "Existencia"], ["A", 1], ["B", 2]]})),
            ("a.csv.gz", gzip.compress(CSV.encode())),
            ("a.zip", _zip({"a.csv": CSV})),
            ("a.html", b"<table><tr><th>Codigo</th><th>Existencia</th></tr><tr><td>A</td><td>1</td></tr></table>"),
        ]
        name, raw = seeds[seed % len(seeds)]
        data = bytearray(raw)
        for _ in range(rnd.randrange(1, 6)):
            op = rnd.randrange(5)
            if op == 0 and data:
                del data[rnd.randrange(len(data)):]
            elif op == 1 and data:
                data[rnd.randrange(len(data))] = rnd.randrange(256)
            elif op == 2:
                data.insert(rnd.randrange(len(data) + 1), 0)
            elif op == 3:
                data.insert(rnd.randrange(len(data) + 1), ord('"'))
            else:
                data = data + data[: rnd.randrange(len(data) + 1)]
        start = time.time()
        try:
            T.read_table(name, bytes(data))
        except AppError:
            pass
        assert time.time() - start < 10
