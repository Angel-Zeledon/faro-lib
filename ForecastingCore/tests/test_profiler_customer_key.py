"""A customer column is never the series key.

Supply-chain audit 2026-12-13: with columns ``fecha, cliente, codigo_producto,
cantidad`` the profiler proposed ``cliente`` as the group key (the name-hint
list contained "cliente"/"customer" and the first match won), so the forecast
was built per customer instead of per product. The customer column must stay in
the file as an attribute, and the gate must say so.
"""
from datetime import date, timedelta

import pandas as pd
import pytest

from forecasting_core.data import gate
from forecasting_core.data.guidance import classify_name
from forecasting_core.data.profiler import DataProfiler

CUSTOMER_NAMES = [
    "cliente", "Cliente", "customer", "client", "razon_social", "Razón Social",
    "ruc", "nit", "rfc", "codigo_cliente", "id_cliente", "customer_id", "cliente_nombre",
]


def _rows(customer_col: str = "cliente") -> list:
    out = []
    for d in range(60):
        day = (date(2025, 1, 1) + timedelta(days=d)).isoformat()
        for s in range(3):
            out.append({
                "fecha": day,
                "codigo_producto": f"P-{s:03d}",
                customer_col: f"C{(d + s) % 5}",
                "cantidad": 10 + (d + s) % 7,
            })
    return out


def _df(order: list, customer_col: str = "cliente") -> pd.DataFrame:
    df = pd.DataFrame(_rows(customer_col))
    order = [customer_col if c == "cliente" else c for c in order]
    return df[order]


ORDERS = [
    ["fecha", "cliente", "codigo_producto", "cantidad"],
    ["fecha", "codigo_producto", "cliente", "cantidad"],
    ["cliente", "fecha", "codigo_producto", "cantidad"],
]


@pytest.mark.parametrize("order", ORDERS)
def test_the_product_column_is_the_key_whatever_the_column_order(order):
    prof = DataProfiler().profile(_df(order))
    assert prof["recommended"]["group"] == "codigo_producto"


@pytest.mark.parametrize("name", CUSTOMER_NAMES)
def test_no_customer_like_name_is_ever_proposed_as_the_key(name):
    df = _df(ORDERS[0], name)
    prof = DataProfiler().profile(df)
    assert prof["recommended"]["group"] == "codigo_producto"
    # kept, not dropped
    assert name in [c["name"] for c in prof["columns"]]
    assert name in df.columns


@pytest.mark.parametrize("name", CUSTOMER_NAMES)
def test_a_file_with_only_a_customer_column_does_not_get_the_customer_as_key(name):
    df = _df(ORDERS[0], name).drop(columns=["codigo_producto"])
    prof = DataProfiler().profile(df)
    assert prof["recommended"]["group"] is None


def test_the_canonical_sku_suggestion_skips_customer_codes():
    df = _df(["fecha", "codigo_cliente", "codigo_producto", "cantidad"], "codigo_cliente")
    sku = DataProfiler().get_canonical_mapping(df)["sku"]
    assert sku["top"] == "codigo_producto"
    assert "codigo_cliente" not in sku["candidates"]


def test_a_customer_code_is_not_a_product_code_by_name():
    roles = classify_name("codigo_cliente")
    assert "customer" in roles and not roles & {"sku_strong", "sku_medium"}
    assert "customer" in classify_name("Razón Social")
    assert "customer" not in classify_name("codigo_producto")


def _gate(df, **kw):
    return DataProfiler().evaluate_gate(
        df, "fecha", "cantidad", kw.get("group", "codigo_producto"),
        group_cols=kw.get("group_cols"),
    )


def test_the_gate_tells_the_user_the_customer_column_was_not_used_as_product():
    dq = _gate(_df(ORDERS[0]))
    issue = next(i for i in dq["issues"] if i["type"] == "customer_column_not_key")
    assert issue["classification"] == gate.ADVISORY
    assert issue["severity"] == "info"
    assert issue["remediable"] is False and issue["remediations"] == []
    assert issue["params"]["columns"] == ["cliente"]
    assert issue["column_names"] == "cliente"
    assert dq["outcome"] == "clear" and not dq["blocking"]


def test_no_notice_without_a_customer_column():
    df = _df(ORDERS[0]).drop(columns=["cliente"])
    assert "customer_column_not_key" not in {i["type"] for i in _gate(df)["issues"]}


def test_no_notice_when_the_person_chose_the_customer_as_part_of_the_key():
    dq = _gate(_df(ORDERS[0]), group_cols=["codigo_producto", "cliente"])
    assert "customer_column_not_key" not in {i["type"] for i in dq["issues"]}


def test_the_profile_gate_carries_the_notice_too():
    prof = DataProfiler().profile(_df(ORDERS[1]))
    assert "customer_column_not_key" in {i["type"] for i in prof["data_quality"]["issues"]}


@pytest.mark.parametrize("measure,product", [("cantidad", "codigo_producto"), ("unidades", "sku")])
def test_a_quantity_column_before_the_product_is_never_the_key(measure, product):
    rows = [{"fecha": r["fecha"], measure: r["cantidad"], product: r["codigo_producto"]}
            for r in _rows()]
    prof = DataProfiler().profile(pd.DataFrame(rows))
    assert prof["recommended"]["group"] == product
    assert prof["recommended"]["target"] == measure


def test_id_still_counts_as_a_key_name_as_a_word():
    df = pd.DataFrame([{"fecha": r["fecha"], "id": r["codigo_producto"], "cantidad": r["cantidad"]}
                       for r in _rows()])
    assert DataProfiler().profile(df)["recommended"]["group"] == "id"
