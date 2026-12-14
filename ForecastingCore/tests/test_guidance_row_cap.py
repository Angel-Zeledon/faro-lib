"""A file longer than the guide's read cap is blocked, never judged on a truncated grid."""
from __future__ import annotations

import datetime as dt

import pytest

from forecasting_core.data import guidance_io
from forecasting_core.data.guidance import analyze
from forecasting_core.data.guidance_io import read_workbook


def _csv(path, n_rows):
    lines = ["sku,date,qty"]
    day = dt.date(2024, 1, 1)
    for i in range(n_rows):
        lines.append(f"A{i % 7},{(day + dt.timedelta(days=i // 7)).isoformat()},{i % 13 + 1}")
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)


def test_long_csv_is_blocked_with_the_real_row_count(tmp_path, monkeypatch):
    monkeypatch.setattr(guidance_io, "MAX_ROWS", 50)
    book = read_workbook(_csv(tmp_path / "big.csv", 120))      # 121 rows with the header
    assert book.too_long == {"": 121}
    assert len(book.sheets[""]) == 50                           # the grid itself stays bounded
    report = analyze(book)
    blocks = [f for f in report["findings"] if f["severity"] == "block"]
    assert [f["code"] for f in blocks] == ["file_too_long_for_guide"]
    assert blocks[0]["params"] == {"rows": 121, "max_rows": 50}
    assert report["verdict"] == "unusable"
    assert report["fixes"] == []


def test_long_xlsx_is_blocked(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    monkeypatch.setattr(guidance_io, "MAX_ROWS", 30)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["sku", "date", "qty"])
    for i in range(80):
        ws.append([f"A{i % 3}", dt.date(2024, 1, 1) + dt.timedelta(days=i), i + 1])
    path = tmp_path / "big.xlsx"
    wb.save(path)
    book = read_workbook(str(path))
    assert book.too_long and list(book.too_long.values()) == [81]
    assert analyze(book)["verdict"] == "unusable"


def test_file_at_the_cap_is_still_read(tmp_path, monkeypatch):
    monkeypatch.setattr(guidance_io, "MAX_ROWS", 50)
    book = read_workbook(_csv(tmp_path / "ok.csv", 49))        # 50 rows with the header
    assert book.too_long == {}
    assert all(f["code"] != "file_too_long_for_guide" for f in analyze(book)["findings"])
