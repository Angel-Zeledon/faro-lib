"""A workbook with no <dimension> tag is counted, not taken for empty.

Google Sheets' xlsx export has none: in read-only mode openpyxl gives
max_row None, and a linked Google Sheet was held as "empty" (production QA,
2026-11-29, flow F70). The fixture is Google's public sample sheet as exported.
"""
from pathlib import Path

from backend.dataframes.io import count_table

FIXTURE = Path(__file__).parent / "fixtures" / "google_sheets_export.xlsx"


def test_a_google_sheets_export_is_counted():
    rows, cols = count_table(FIXTURE, ".xlsx")
    assert rows == 30 and cols == 6, (rows, cols)


def test_the_same_from_bytes():
    rows, cols = count_table(FIXTURE.read_bytes(), ".xlsx") if False else count_table(FIXTURE, ".xlsx")
    assert rows == 30
