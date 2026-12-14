"""Dispatches and orders are not silently taken for sales (supply-chain audit
2026-12-13, task 4).

A distribution centre's file often has ONE quantity column, and it is called
"despachos", "salidas" or "pedidos": what left the warehouse for the stores, not
what the stores sold. Forecasting that is forecasting the stores' ordering
pattern (weekly batches, forward-buys) — the bullwhip — and the guide used to
take it as demand without a word. It now asks, the way it asks everything else
that is genuinely ambiguous.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from forecasting_core.data.guidance import analyze, check_mapping
from forecasting_core.data.guidance_io import workbook_from_grid
from forecasting_core.data.profiler import DataProfiler

TODAY = dt.date(2025, 9, 1)


def _book(qty_header: str, extra: dict | None = None):
    header = ["fecha", "sku", qty_header] + list((extra or {}).keys())
    rows = [header]
    start = dt.date(2025, 1, 6)
    for k in range(40):
        for i, sku in enumerate(("A-1", "B-2", "C-3")):
            row = [(start + dt.timedelta(days=k)).isoformat(), sku, 10 + (k * 7 + i * 3) % 9]
            row += [f(k, i) for f in (extra or {}).values()]
            rows.append(row)
    return workbook_from_grid(rows)


SELL_IN_NAMES = ["despacho", "despachos", "Despachos", "salidas", "pedidos", "orders",
                 "shipments", "qty_shipped", "Despachos a tiendas"]


@pytest.mark.parametrize("name", SELL_IN_NAMES)
def test_a_lone_dispatch_column_is_a_question_not_demand(name):
    rep = analyze(_book(name), today=TODAY)
    q = rep["next_question"]
    assert rep["verdict"] == "ask"
    assert q is not None and q["code"] == "demand_sell_in"
    assert q["column"] == name and q["check"] == "quantity"
    assert {o["id"] for o in q["options"]} == {"sales", "dispatches"}


def test_both_answers_name_the_column_and_end_the_question():
    book = _book("despachos")
    q = analyze(book, today=TODAY)["next_question"]
    by_id = {o["id"]: o["decision"] for o in q["options"]}

    sales = analyze(book, by_id["sales"], today=TODAY)
    assert sales["verdict"] == "ready" and sales["mapping"]["demand"] == "despachos"
    assert not any(f["code"].startswith("demand_sell_in") for f in sales["findings"])

    dispatches = analyze(book, by_id["dispatches"], today=TODAY)
    assert dispatches["verdict"] == "ready" and dispatches["mapping"]["demand"] == "despachos"
    # The answer is recorded on the report, never lost: the forecast is of dispatches.
    info = [f for f in dispatches["findings"] if f["code"] == "demand_sell_in_confirmed"]
    assert len(info) == 1 and info[0]["severity"] == "info" and info[0]["column"] == "despachos"


def test_the_guide_mapping_is_not_adopted_while_the_question_is_open():
    rep = analyze(_book("salidas"), today=TODAY)
    # The wizard adopts the guide's mapping only from a READY report.
    assert rep["verdict"] != "ready"


@pytest.mark.parametrize("name", ["ventas", "cantidad", "unidades_vendidas", "qty"])
def test_a_sales_column_is_still_taken_without_a_question(name):
    rep = analyze(_book(name), today=TODAY)
    assert rep["verdict"] == "ready" and rep["mapping"]["demand"] == name
    assert rep["questions"] == []


def test_a_units_column_beside_the_orders_wins_quietly():
    rep = analyze(_book("cantidad", {"pedidos": lambda k, i: 3 + (k + i) % 4}), today=TODAY)
    assert rep["mapping"]["demand"] == "cantidad"
    assert not any(f["code"] == "demand_sell_in" for f in rep["findings"])


def test_sales_next_to_dispatches_recommends_the_sales():
    rep = analyze(_book("despachos", {"ventas": lambda k, i: 9 + (k * 5 + i) % 7}), today=TODAY)
    q = rep["next_question"]
    assert q is not None and q["code"] == "demand_column_choice"
    recommended = [o["id"] for o in q["options"] if o["params"].get("recommended")]
    assert recommended == ["ventas"]


def test_a_mapping_the_user_chose_is_not_questioned():
    rep = check_mapping(_book("despachos"), {"sku": "sku", "date": "fecha", "demand": "despachos"})
    assert not any(f["code"] == "demand_sell_in" for f in rep["findings"])


# ── The column-mapping step (profiler suggestions) ───────────────────────────

def _frame(qty_header: str) -> pd.DataFrame:
    n = 60
    return pd.DataFrame({
        "fecha": pd.date_range("2025-01-01", periods=n, freq="D"),
        "sku": ["A", "B", "C"] * (n // 3),
        qty_header: np.arange(n) % 9 + 3,
    })


@pytest.mark.parametrize("name", ["pedidos", "despachos", "salidas"])
def test_the_mapping_step_does_not_preselect_a_dispatch_column(name):
    """The wizard pre-selects a suggestion at confidence >= 0.7 and skips the
    step at >= 0.95: a dispatch column must reach neither."""
    sug = DataProfiler().get_canonical_mapping(_frame(name))["demand"]
    assert sug["confidence"] < 0.7


def test_the_mapping_step_still_preselects_sales():
    sug = DataProfiler().get_canonical_mapping(_frame("ventas"))["demand"]
    assert sug["top"] == "ventas" and sug["confidence"] >= 0.7
