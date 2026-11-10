"""Unit tests for the editor read/write boundary helpers."""
import pytest

from backend.dataframes.io import read_table, write_rows


@pytest.mark.offline
def test_write_then_read_roundtrip(tmp_path):
    path = str(tmp_path / "data.csv")
    write_rows(path, ["sku", "qty"], [{"sku": "A", "qty": 1}, {"sku": "B", "qty": 2}])
    out = read_table(path)
    assert out["columns"] == ["sku", "qty"]
    assert out["rows"] == [{"sku": "A", "qty": 1}, {"sku": "B", "qty": 2}]


@pytest.mark.offline
def test_write_preserves_column_order_and_zero_rows(tmp_path):
    path = str(tmp_path / "empty.csv")
    write_rows(path, ["b", "a"], [])
    text = open(path, encoding="utf-8").read().splitlines()
    assert text[0] == "b,a"          # header preserved, order follows columns
    assert len(text) == 1            # header only, no data rows
    out = read_table(path)
    assert out["columns"] == ["b", "a"]
    assert out["rows"] == []


@pytest.mark.offline
def test_write_only_declared_columns(tmp_path):
    path = str(tmp_path / "sel.csv")
    # rows may carry extra keys; only declared columns are written, in order
    write_rows(path, ["a"], [{"a": 1, "extra": 9}])
    out = read_table(path)
    assert out["columns"] == ["a"]
    assert out["rows"] == [{"a": 1}]


@pytest.mark.offline
def test_read_never_rewrites_a_cells_text(tmp_path):
    """A column becomes numbers only when no cell loses a character doing so:
    codes with leading zeros, long barcodes and '1.50' prices keep their text."""
    from backend.dataframes.io import dataset_preview, read_rows
    path = tmp_path / "codes.csv"
    path.write_bytes(
        b"sku,ean,price,qty,adj,note\n"
        b"00123,7701234567890123456,1.50,5,-12.5,a\n"
        b"456,7701234567890123457,2.25,,3,\n"
    )
    expected = [
        {"sku": "00123", "ean": "7701234567890123456", "price": "1.50", "qty": 5, "adj": -12.5, "note": "a"},
        {"sku": "456", "ean": "7701234567890123457", "price": "2.25", "qty": None, "adj": 3, "note": None},
    ]
    assert read_table(str(path))["rows"] == expected
    assert dataset_preview(str(path), rows=10)["rows"] == expected
    assert read_rows(path.read_bytes(), fmt="csv") == expected
