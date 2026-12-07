"""Pricing module, "Liquidación" view: what dead capital could be cleared at.

Read-only. For every SKU the core dead-capital list names, the floor economics
(floor price from the company's minimum margin, the deepest discount that keeps
it, the money recovered at the floor against the capital at cost) and, ONLY
when the SKU has a demand baseline and a significant elasticity, the markdown
the module's own optimizer proposes for the chosen clearance horizon. A SKU
that sells nothing gets no sales promise; an unpriced one says so.
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from forecasting_core.pricing import recommend_price, units_at

from backend.db.connection import execute, query, query_one
from backend.inventory import service as inv
from backend.tests.test_module_pricing import _company, _sales

API = "/api/v1/pricing"
CL_A_STOCK = 3300.0


def _stalled(sku, e, seed, quiet_days=40):
    """Sales that follow a known curve and then stop for the last `quiet_days`."""
    df = _sales(sku, e, seed)
    df.loc[df.index[-quiet_days:], "sales"] = 0.0
    return df


def _dataset():
    frames = [_sales("CL-A", -1.5, 1), _stalled("CL-S", -2.0, 2)]
    return pd.concat(frames).to_csv(index=False).encode()


def _backdate(tid, sku, days=120):
    """The stock row's snapshots, moved `days` into the past: the level has not
    fallen since, so the core dead-capital list counts the SKU."""
    execute("UPDATE inventory_snapshots SET recorded_at = %s WHERE tenant_id = %s AND sku = %s",
            (datetime.now(timezone.utc) - timedelta(days=days), tid, sku))


@pytest.fixture
def clearance_company(client, auth_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    assert client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers).status_code == 200
    info = _company(client, auth_headers, tid, _dataset())
    # `_company` stocks its own SKUs; these are the ones this file is about.
    stock = {
        # Sells about 48 units/day at 10 (e = -1.5): ~69 days of stock, so the
        # clearance horizon decides the answer (see the markdown test).
        "CL-A": {"current_stock": CL_A_STOCK, "unit_cost": 6.0, "sale_price": 10.0},
        "CL-S": {"current_stock": 300.0, "unit_cost": 6.0, "sale_price": 10.0},     # stopped selling
        "CL-N": {"current_stock": 50.0, "sale_price": 10.0},                        # no unit cost
        "CL-Z": {"current_stock": 40.0, "unit_cost": 0.0, "sale_price": 10.0},      # cost typed as 0
    }
    for sku, row in stock.items():
        inv.upsert_stock(tid, sku, {**row, "category": "Limpieza"})
        _backdate(tid, sku)
    assert client.post(f"{API}/analysis/run", json={}, headers=auth_headers).status_code == 200
    return info


def _get(client, headers, **params):
    r = client.get(f"{API}/clearance", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _by_sku(data):
    return {i["sku"]: i for i in data["items"]}


def test_a_sku_that_stopped_selling_gets_floor_economics_and_no_markdown(
        client, viewer_headers, clearance_company):
    data = _get(client, viewer_headers)
    row = _by_sku(data)["CL-S"]
    # Its elasticity is known and clear: the analysis saw the earlier price moves.
    assert row["elasticity"]["significant"] is True
    # ...but nothing sold in the last weeks, so there is no demand to promise a pace on.
    assert row["baseline_units_per_day"] is None
    assert row["markdown"] is None and row["hold_code"] == "no_demand_baseline"
    # The floor economics hold without any curve: cost 6 at the default 10% margin on price.
    floor = 6.0 / 0.9
    assert row["floor_price"] == pytest.approx(round(floor + 0.005, 2), abs=0.006)
    assert row["floor_price"] >= floor
    assert row["current_price"] == 10.0 and row["price_source"] == "sale_price"
    assert row["capital_at_cost"] == pytest.approx(300 * 6.0)
    assert row["recovery_at_floor"] == pytest.approx(300 * row["floor_price"])
    assert row["recovery_vs_capital"] == pytest.approx(300 * (row["floor_price"] - 6.0))
    assert row["max_discount_pct"] == pytest.approx((1 - row["floor_price"] / 10.0) * 100, abs=0.01)
    assert data["min_margin_pct"] == 10.0


def test_a_sku_with_demand_and_a_clear_elasticity_gets_the_optimizers_markdown(
        client, auth_headers, clearance_company):
    tid = clearance_company["tid"]
    client.put(f"{API}/settings", json={"min_margin_pct": 20, "max_step_pct": 30}, headers=auth_headers)
    rows = {}
    for weeks in (4, 8, 12):
        data = _get(client, auth_headers, weeks=weeks)
        assert data["weeks"] == weeks and data["target_coverage_days"] == weeks * 7
        row = rows[weeks] = _by_sku(data)["CL-A"]
        eff = row["elasticity"]
        assert eff["significant"] is True and eff["source"] == "sku"
        q0 = row["baseline_units_per_day"]
        assert q0 > 0 and row["baseline_source"] == "sales_history"
        # The module's own optimizer, in overstock mode, with the horizon as target coverage.
        expected = recommend_price(
            current_price=10.0, unit_cost=6.0, units_per_day=q0, elasticity=eff["elasticity"],
            ci_low=eff["ci_low"], ci_high=eff["ci_high"], signal=row["signal"], overstock=True,
            current_stock=CL_A_STOCK, min_margin_pct=20.0, max_step_pct=30.0,
            observed_min=eff["price_min"], observed_max=eff["price_max"],
            target_coverage_days=weeks * 7)
        md = row["markdown"]
        if expected["action"] == "hold":
            assert md is None and row["hold_code"] == expected["code"], weeks
            continue
        assert row["hold_code"] is None
        assert md["recommended_price"] == expected["recommended_price"]
        assert md["code"] == expected["code"] and md["change_pct"] == expected["change_pct"]
        assert row["floor_price"] <= md["recommended_price"] < 10.0
        p = md["recommended_price"]
        assert md["units_per_day"] == pytest.approx(units_at(q0, 10.0, p, eff["elasticity"]))
        assert md["units_per_day_low"] == pytest.approx(units_at(q0, 10.0, p, eff["ci_high"]))
        assert md["units_per_day_high"] == pytest.approx(units_at(q0, 10.0, p, eff["ci_low"]))
        assert md["units_per_day_low"] < md["units_per_day"] < md["units_per_day_high"]
        assert md["days_to_clear"] == pytest.approx(CL_A_STOCK / md["units_per_day"])

    # The horizon is what decides, not decoration: ~69 days of stock at today's price.
    # 4 weeks cannot be reached inside the margin floor: the deepest allowed price.
    assert rows[4]["markdown"]["code"] == "target_not_reached"
    assert rows[4]["markdown"]["recommended_price"] == rows[4]["floor_price"] == 7.5
    # 8 weeks is reached with a smaller markdown than the floor.
    assert rows[8]["markdown"]["code"] == "markdown_reaches_target"
    assert 7.5 < rows[8]["markdown"]["recommended_price"] < 10.0
    assert rows[8]["markdown"]["days_to_clear"] <= 56 + 1e-6
    # 12 weeks: today's pace already clears it, so no markdown and no invented one.
    assert rows[12]["markdown"] is None and rows[12]["hold_code"] == "coverage_within_target"

    # Read-only: nothing stored, no price written anywhere.
    assert query("SELECT 1 FROM pricing_recommendations WHERE tenant_id = %s", (tid,)) == []
    assert query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,)) == []
    assert query_one("SELECT sale_price FROM inventory_stock WHERE tenant_id = %s AND sku = 'CL-A'",
                     (tid,))["sale_price"] == 10.0


def test_an_unpriced_sku_is_listed_with_its_reason_never_at_zero(client, auth_headers, clearance_company):
    data = _get(client, auth_headers)
    rows = _by_sku(data)
    for sku in ("CL-N", "CL-Z"):
        row = rows[sku]
        assert row["hold_code"] == "no_unit_cost" and row["markdown"] is None, sku
        for key in ("floor_price", "capital_at_cost", "recovery_at_floor", "recovery_vs_capital",
                    "max_discount_pct"):
            assert row[key] is None, (sku, key)
    assert data["unpriced_sku_count"] == 2
    # Totals add only what has a cost: CL-A and CL-S.
    assert data["total_capital_at_cost"] == pytest.approx(CL_A_STOCK * 6.0 + 300 * 6.0)
    assert data["total_recovery_at_floor"] == pytest.approx(
        rows["CL-A"]["recovery_at_floor"] + rows["CL-S"]["recovery_at_floor"])


def test_the_window_is_the_core_dead_capital_window(client, auth_headers, clearance_company):
    assert {"CL-A", "CL-S", "CL-N", "CL-Z"} <= set(_by_sku(_get(client, auth_headers, window_days=60)))
    # 120 days still is not 180: nothing of ours qualifies at the longer window.
    longer = _by_sku(_get(client, auth_headers, window_days=180))
    assert not {"CL-A", "CL-S", "CL-N", "CL-Z"} & set(longer)
    assert client.get(f"{API}/clearance", params={"weeks": 0}, headers=auth_headers).status_code == 422
    assert client.get(f"{API}/clearance", params={"window_days": 3}, headers=auth_headers).status_code == 422


def test_an_urgent_stock_signal_is_never_marked_down(client, auth_headers, clearance_company, monkeypatch):
    from backend.modules.pricing import context as pricing_context
    real = pricing_context.load_inventory_context

    def urgent(tid, sid):
        ctx = real(tid, sid)
        ctx.setdefault("CL-A", {})["signal"] = "PEDIR_YA"
        return ctx
    monkeypatch.setattr(pricing_context, "load_inventory_context", urgent)
    row = _by_sku(_get(client, auth_headers))["CL-A"]
    assert row["markdown"] is None and row["hold_code"] == "stock_signal_urgent"
    assert row["floor_price"] is not None


def test_before_any_analysis_the_floor_economics_are_still_shown(client, auth_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    inv.upsert_stock(tid, "CL-S", {"current_stock": 300.0, "unit_cost": 6.0, "sale_price": 10.0})
    _backdate(tid, "CL-S")
    data = _get(client, auth_headers)
    assert data["analysis"] is None and data["analysis_status"] is None
    row = _by_sku(data)["CL-S"]
    assert row["markdown"] is None and row["hold_code"] is not None
    assert row["capital_at_cost"] == pytest.approx(1800.0) and row["floor_price"] is not None


def test_an_analysis_that_could_not_estimate_says_why_and_still_prices_the_floor(
        client, auth_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    no_price = _sales("CL-S", -2.0, 2).drop(columns=["price"]).to_csv(index=False).encode()
    _company(client, auth_headers, tid, no_price)
    assert client.post(f"{API}/analysis/run", json={}, headers=auth_headers).status_code == 200
    assert query_one("SELECT status FROM pricing_analysis WHERE tenant_id = %s", (tid,))["status"]         == "no_price_column"
    inv.upsert_stock(tid, "CL-S", {"current_stock": 300.0, "unit_cost": 6.0, "sale_price": 10.0})
    _backdate(tid, "CL-S")
    data = _get(client, auth_headers)
    # Not "never analysed": the reason the analysis gave, and no markdown.
    assert data["analysis"] is None and data["analysis_status"] == "no_price_column"
    row = _by_sku(data)["CL-S"]
    assert row["markdown"] is None and row["elasticity"]["significant"] is False
    assert row["capital_at_cost"] == pytest.approx(1800.0) and row["floor_price"] is not None


def test_module_off_refuses_the_clearance_view(client, analyst_headers, test_tenant):
    r = client.get(f"{API}/clearance", headers=analyst_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "module_not_enabled"


def test_a_warehouse_scoped_user_is_refused_the_clearance_view(
        client, auth_headers, analyst_headers, analyst_user, clearance_company):
    execute("UPDATE users SET warehouse_scope = '[]'::jsonb WHERE id = %s", (analyst_user["user"]["id"],))
    r = client.get(f"{API}/clearance", headers=analyst_headers)
    assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals"
    execute("UPDATE users SET warehouse_scope = NULL WHERE id = %s", (analyst_user["user"]["id"],))
    assert client.get(f"{API}/clearance", headers=analyst_headers).status_code == 200
