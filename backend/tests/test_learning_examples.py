"""The numbers the product teaches are the numbers the code computes.

Commit 2f153dab (2026-12-07) changed four purchasing rules (default review
period of 7 days, case-pack rounding, min stock as a floor under the cushion,
weighted learned lead time) and not one lesson was updated: the academy kept
printing reorder points of 139.11 and 393.10 for inputs the code now turns
into 199.15 and 451.59. Nothing could notice, because the examples were prose.

`fixtures/learning_examples.json` holds every numeric example of the learning
and landing content with its inputs and its published outputs. This test runs
the real functions of `inventory/service.py` on the inputs (no database) and
asserts they reproduce the published numbers, and that the content files still
carry the strings the fixture says they carry. An example edited in only one
of the two places fails here.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from backend.inventory import committed_demand_service, forecast_adjustment_service, lead_time_stats
from backend.inventory import service as svc

# Pure functions and text files: no database, so never skipped when it is down.
pytestmark = pytest.mark.offline

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "learning_examples.json").read_text(encoding="utf-8"))
EXAMPLES = FIXTURE["examples"]
DEFAULT_TOL = FIXTURE["tolerance_default"]


def _effective_demand(inp: dict) -> dict:
    """The planning rate the semaforo plans against, `avg_daily_eff`, built
    with the real functions it calls: a forecast adjustment
    (`demand_multiplier`) or a declared event (`_event_demand_multiplier`)
    counts on the days it covers inside the protection period P = L + R and
    scales the rate over all of P (so it adds exactly its own units), and
    committed customer units due inside P (`committed_units` / `extra_rate`)
    add an extra rate. The example's adjustment/event starts today."""
    d = inp["d"]
    protection = float(inp["L"] + inp.get("R", 0.0))
    today = date(2026, 1, 1)
    adj = inp.get("adjustment")
    if adj:
        mult, _ = forecast_adjustment_service.demand_multiplier(
            [{"id": "x", "pct": adj["pct"], "mode": "percent", "reason_code": "promo",
              "created_by": "t", "start_date": today,
              "end_date": today + timedelta(days=adj["days"] - 1)}],
            today, protection,
        )
        d *= mult
    if "event_multiplier" in inp:
        e = inp["event_multiplier"]
        mult, _ = svc._event_demand_multiplier(
            {"sku": "S"}, today, protection,
            [{"id": "e", "name": "Event", "multiplier": e["multiplier"], "start_date": today,
              "end_date": today + timedelta(days=e["days"] - 1)}],
            {},
        )
        d *= mult
    if inp.get("committed_units"):
        units, _ = committed_demand_service.committed_units(
            [{"id": "c", "delivery_date": today + timedelta(days=1),
              "quantity": inp["committed_units"], "probability": 1.0}],
            today, protection,
        )
        d += committed_demand_service.extra_rate(units, protection)
    return {**inp, "d": d}


def _lead_time_from_receptions(ex: dict) -> dict:
    """Inputs with L and lead_time_std taken from the receptions the example
    lists (newest first), the way the semaforo learns them: the weighted mean
    rounded to whole days, and the weighted standard deviation."""
    obs = ex.get("lead_time_observations_newest_first")
    if not obs:
        return _effective_demand(ex["inputs"])
    mean, std, _n = lead_time_stats.weighted_stats(obs)
    return _effective_demand({**ex["inputs"], "L": max(1, int(round(mean))), "lead_time_std": std})


def _plan(inp: dict) -> dict:
    """The cushion, reorder point and signal boundaries, built the way the
    semaforo builds them (`_compute_inventory_status`): protection interval
    L + R, cushion floored at the buyer's minimum stock."""
    d, sd, L, R = inp["d"], inp.get("sd", 0.0), inp["L"], inp.get("R", 0.0)
    sl = inp.get("service_level", 0.95)
    protection = L + R
    modelled = svc._safety_stock(
        sd, protection, sl, None, avg_daily=d,
        lead_time_std=inp.get("lead_time_std", 0.0), review_period=R,
    )
    safety = max(modelled, float(inp.get("min_stock", 0.0)))
    rop = d * protection + safety
    rop_days = rop / d
    return {
        "safety_stock": safety,
        "reorder_point": rop,
        "reorder_point_days": rop_days,
        "order_now_below_days": L * 0.5,
        "overstock_at_days": max(L * 3, rop_days * 2),
    }


def _signal_and_quantity(inp: dict, sc: dict, rop_days: float) -> tuple[float, str, float]:
    d, R = inp["d"], inp.get("R", 0.0)
    incoming = sc.get("incoming", 0.0)
    coverage = (sc["stock"] + incoming) / d
    signal = svc._calc_signal(coverage, inp["L"], rop_days, None)
    qty = svc._calc_recommended(
        sc["stock"], d, inp.get("sd", 0.0), inp["L"], inp.get("moq", 1),
        inp.get("service_level", 0.95), incoming=incoming,
        lead_time_std=inp.get("lead_time_std", 0.0), review_period=R,
        case_pack=inp.get("case_pack"), min_stock=inp.get("min_stock", 0.0),
    )
    return coverage, signal, svc._gate_recommended_by_signal(signal, qty)


def _ids(examples):
    return [e["id"] for e in examples]


@pytest.mark.parametrize("ex", [e for e in EXAMPLES if "published" in e], ids=lambda e: e["id"])
def test_published_numbers_are_what_the_code_computes(ex):
    tol = ex.get("tolerance", DEFAULT_TOL)
    plan = _plan(_lead_time_from_receptions(ex))
    for key, published in ex["published"].items():
        assert plan[key] == pytest.approx(published, abs=tol), (
            f"{ex['id']}: the content prints {key}={published}, the code computes {plan[key]:.4f}"
        )


@pytest.mark.parametrize("ex", [e for e in EXAMPLES if "scenarios" in e], ids=lambda e: e["id"])
def test_published_signals_and_quantities_are_what_the_code_decides(ex):
    tol = ex.get("tolerance", DEFAULT_TOL)
    inp = _lead_time_from_receptions(ex)
    rop_days = _plan(inp)["reorder_point_days"]
    for sc in ex["scenarios"]:
        coverage, signal, qty = _signal_and_quantity(inp, sc, rop_days)
        assert signal == sc["signal"], f"{ex['id']} stock={sc['stock']}: code says {signal}"
        if "quantity" in sc:
            assert qty == pytest.approx(sc["quantity"], abs=0.5), f"{ex['id']} stock={sc['stock']}: code orders {qty}"
        if "coverage_days" in sc:
            assert coverage == pytest.approx(sc["coverage_days"], abs=tol)


@pytest.mark.parametrize("ex", [e for e in EXAMPLES if "overstock_at_days" in e.get("published", {})], ids=lambda e: e["id"])
def test_published_signal_boundaries_are_where_the_signal_flips(ex):
    inp = _lead_time_from_receptions(ex)
    pub = ex["published"]
    L, rop_days = inp["L"], _plan(inp)["reorder_point_days"]
    ob = pub["overstock_at_days"]
    assert svc._calc_signal(ob - 0.05, L, rop_days, None) != "SOBRESTOCK", ex["id"]
    assert svc._calc_signal(ob + 0.05, L, rop_days, None) == "SOBRESTOCK", ex["id"]
    if "order_now_below_days" in pub:
        now = pub["order_now_below_days"]
        assert svc._calc_signal(now - 0.01, L, rop_days, None) == "PEDIR_YA", ex["id"]
        assert svc._calc_signal(now + 0.01, L, rop_days, None) == "PEDIR_PRONTO", ex["id"]


@pytest.mark.parametrize("ex", [e for e in EXAMPLES if "service_levels" in e], ids=lambda e: e["id"])
def test_service_level_cost_table(ex):
    tol = ex.get("tolerance", DEFAULT_TOL)
    inp = ex["inputs"]
    for row in ex["service_levels"]:
        ss = _plan({**inp, "service_level": row["service_level"]})["safety_stock"]
        assert ss == pytest.approx(row["safety_stock"], abs=tol)
        assert ss * ex["unit_cost"] == pytest.approx(row["money"], abs=tol * ex["unit_cost"] + 0.01)


@pytest.mark.parametrize("ex", EXAMPLES, ids=_ids(EXAMPLES))
def test_content_files_still_print_the_fixture_numbers(ex):
    for rel, needles in ex.get("texts", {}).items():
        path = ROOT / rel
        assert path.is_file(), f"{ex['id']}: {rel} does not exist"
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                pytest.fail(f"{ex['id']}: {rel} no longer contains {needle!r}", pytrace=False)


# -- The sample tables on the landing pages ----------------------------------

_ROW = re.compile(
    r"daily: '([\d.,]+)', stock: '([\d.,]+)', lead: '(\d+) \w+', "
    r"reorder: '(\d+) \w+', cover: '([\d.,]+) \w+', signal: (\d)"
)
_SIGNALS = ["PEDIR_YA", "PEDIR_PRONTO", "OK", "SOBRESTOCK"]
_LANDING_TABLES = [
    "Frontend/src/i18n/landingContent.ts",     # es + en
    "Frontend/src/i18n/landingContent.pt.ts",  # pt
]


def _num(text: str) -> float:
    return float(text.replace(",", "."))


@pytest.mark.parametrize("rel", _LANDING_TABLES)
def test_landing_sample_rows_follow_the_signal_rule(rel):
    """Every row of every sample table: cover = stock / daily, the published
    signal is the one `_calc_signal` returns for that cover, lead time and
    reorder point, and the reorder point already contains the default review
    period (it cannot be under lead time + 7 days)."""
    rows = _ROW.findall((ROOT / rel).read_text(encoding="utf-8"))
    assert len(rows) >= 19, f"{rel}: expected the sample rows, found {len(rows)}"
    for daily, stock, lead, reorder, cover, signal in rows:
        d, st, L, rop_days = _num(daily), _num(stock), int(lead), int(reorder)
        label = f"{rel} row daily={daily} stock={stock} lead={lead}"
        assert rop_days >= L + 7, f"{label}: reorder point {rop_days} d is under lead time + the default 7-day review"
        assert _num(cover) == pytest.approx(st / d, abs=0.06), f"{label}: cover is {st / d:.2f}"
        assert svc._calc_signal(st / d, L, rop_days, None) == _SIGNALS[int(signal)], (
            f"{label}: the code says {svc._calc_signal(st / d, L, rop_days, None)}"
        )
