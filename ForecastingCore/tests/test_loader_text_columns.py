"""The column mapped to the product (and store) is read as text, whatever its header."""
from __future__ import annotations

import pytest

from forecasting_core.data.loader import DataLoader


def _csv(tmp_path, header):
    p = tmp_path / "s.csv"
    p.write_text(f"{header},fecha,cant\n00123,2025-01-06,4\n00123,2025-01-13,5\n00456,2025-01-06,1\n",
                 encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("header", ["Clave", "Modelo", "No. Parte", "Zorro"])
def test_csv_mapped_column_keeps_zeros(tmp_path, header):
    df = DataLoader().load(_csv(tmp_path, header), text_columns=[header])
    assert list(df[header].astype(str)) == ["00123", "00123", "00456"]


def test_unmapped_odd_header_is_a_number_as_before(tmp_path):
    df = DataLoader().load(_csv(tmp_path, "Zorro"))
    assert list(df["Zorro"]) == [123, 123, 456]


def test_known_code_headers_are_found_without_a_mapping(tmp_path):
    for header in ("Clave", "Modelo", "No. Parte"):
        df = DataLoader().load(_csv(tmp_path, header))
        assert list(df[header].astype(str)) == ["00123", "00123", "00456"], header


def test_plain_integer_codes_mapped_are_text_too(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("Zorro,fecha,cant\n7,2025-01-06,4\n8,2025-01-06,1\n", encoding="utf-8")
    df = DataLoader().load(str(p), text_columns=["Zorro"])
    assert list(df["Zorro"]) == ["7", "8"]


def test_excel_mapped_column_keeps_zeros(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Zorro", "fecha", "cant"])
    ws.append(["00123", "2025-01-06", 4])
    ws.append(["00456", "2025-01-06", 1])
    path = tmp_path / "s.xlsx"
    wb.save(path)
    df = DataLoader().load(str(path), text_columns=["Zorro"])
    assert list(df["Zorro"].astype(str)) == ["00123", "00456"]


def test_engine_load_reads_the_mapped_columns_as_text(tmp_path):
    from forecasting_core.engine import ForecastEngine
    path = _csv(tmp_path, "Zorro")
    eng = ForecastEngine()
    eng._ensure_config()
    eng._config.columns.group_keys = ["Zorro"]
    eng.load_data(path)
    assert list(eng._df["Zorro"].astype(str)) == ["00123", "00123", "00456"]
