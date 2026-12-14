"""`1.250` in a sales quantity column is asked about, not read as 1.25 (audit t4)."""
from datetime import date, timedelta

import pandas as pd

from forecasting_core.data import gate
from forecasting_core.data.profiler import DataProfiler


def _df(values):
    return pd.DataFrame({"sku": ["A"] * len(values),
                         "fecha": [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(len(values))],
                         "cantidad": values})


def test_text_column_of_dot_thousands_is_asked():
    issues = gate.detect_ambiguous_dot_thousands(_df(["1.250", "980", "12.500"] * 10), "cantidad")
    assert len(issues) == 1
    i = issues[0]
    assert i["type"] == "ambiguous_dot_thousands" and i["classification"] == gate.BLOCKING_FIXABLE
    assert {o["code"] for o in i["remediations"]} == {"separator_dot_is_thousands", "separator_dot_is_decimal"}
    assert i["params"]["as_thousands"] == "1250" and i["params"]["as_decimal"] == "1.250"


def test_numeric_column_is_judged_on_the_raw_text():
    raw = pd.Series(["1.250", "980", "12.500"] * 10)
    df = _df([1.25, 980.0, 12.5] * 10)                 # what pandas made of it
    assert not gate.detect_ambiguous_dot_thousands(df, "cantidad")
    assert gate.detect_ambiguous_dot_thousands(df, "cantidad", raw)


def test_a_decimal_comma_or_a_short_decimal_settles_it():
    assert not gate.detect_ambiguous_dot_thousands(_df(["1.250", "3,50", "980"]), "cantidad")
    assert not gate.detect_ambiguous_dot_thousands(_df(["1.250", "3.50", "980"]), "cantidad")
    assert not gate.detect_ambiguous_dot_thousands(_df(["0.125", "1.250"]), "cantidad")


def test_plain_quantities_are_not_questioned():
    assert not gate.detect_ambiguous_dot_thousands(_df([5, 7, 1250]), "cantidad")
    assert not gate.detect_ambiguous_dot_thousands(_df(["5", "70", "1250"]), "cantidad", pd.Series(["5", "70", "1250"]))
    assert not gate.detect_ambiguous_dot_thousands(_df([1.5, 2.25]), "cantidad", pd.Series(["1.5", "2.25"]))


def test_gate_blocks_until_answered_and_catalogue_is_honest():
    gate.validate_catalogue()
    rows = []
    for sku in ("A", "B", "C"):
        for i in range(60):
            rows.append({"sku": sku, "fecha": (date(2025, 1, 1) + timedelta(days=i)).isoformat(),
                         "cantidad": ["1.250", "980", "12.500"][i % 3]})
    df = pd.DataFrame(rows)
    dq = DataProfiler().evaluate_gate(df, "fecha", "cantidad", "sku")
    assert "ambiguous_dot_thousands" in {i["type"] for i in dq["issues"]}
    assert gate.unresolved(dq, {}) .count("ambiguous_dot_thousands") == 1
    assert "ambiguous_dot_thousands" not in gate.unresolved(dq, {"ambiguous_dot_thousands": "separator_dot_is_thousands"})
