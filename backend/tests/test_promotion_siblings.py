"""
Cannibalisation and halo around promotions (gap #15): read-only evidence.

Real Postgres rows, a real sales file read through the dataframe boundary, the
real engine rule. The history is synthetic with KNOWN effects: while F is on
promotion, B (same category) sells 30% less and D (same supplier) 30% more; C
(same category) does not move; E (neither) drops but is not F's sibling.
"""
import random
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute, query_one
from backend.inventory import promotion_service as svc
from backend.inventory import service as inv_svc
from backend.sessions.service import create_session

H0 = date(2025, 1, 1)
WINDOWS = [(60, 7), (140, 7), (220, 7), (300, 7)]
URL = "/api/v1/promotions/sibling-effects"


def _code() -> str:
    return uuid4().hex[:6].upper()


def _csv(f, others: dict, windows=WINDOWS, days=400, seed=5) -> bytes:
    """sku,date,units,promo. `others` maps a SKU to its multiplier inside F's
    windows. F is flagged as promoted inside them and triples."""
    rnd = random.Random(seed)
    inside = [False] * days
    for off, n in windows:
        for i in range(off, off + n):
            inside[i] = True
    lines = ["sku,date,units,promo"]
    for sku, eff in [(f, 3.0), *others.items()]:
        for i in range(days):
            m = eff if inside[i] else 1.0
            units = round(100 * m * (1 + rnd.gauss(0, 0.08)), 3)
            flag = 1 if sku == f and inside[i] else 0
            lines.append(f"{sku},{(H0 + timedelta(days=i)).isoformat()},{units},{flag}")
    return "\n".join(lines).encode()


def _planning_session(client, headers, tenant_id, csv: bytes) -> str:
    ds = client.post("/api/v1/datasets",
                     files={"file": (f"sib-{uuid4().hex[:6]}.csv", csv, "text/csv")},
                     headers=headers)
    assert ds.status_code == 201, ds.text
    sid = create_session(tenant_id, "usr_test", f"sib-{uuid4().hex[:6]}")["id"]
    execute("UPDATE sessions SET dataset_id = %s, status = 'COMPLETED', "
            "granularity = 'daily', updated_at = NOW() + interval '1 hour' WHERE id = %s",
            (ds.json()["data"]["id"], sid))
    session_store.set_field(tenant_id, sid, "columns_cfg", {
        "schema_version": "canonical_v1",
        "canonical_mapping": {"sku": "sku", "date": "date", "demand": "units", "promo": "promo"}})
    return sid


def _stock(tenant_id, sid, sku, category, supplier=None):
    inv_svc.upsert_stock(tenant_id, sku, {
        "current_stock": 50.0, "lead_time_days": 20, "moq": 1.0,
        "category": category, "supplier": supplier})
    pts = [{"date": (date.today() + timedelta(days=i)).isoformat(), "value": 10.0}
           for i in range(40)]
    session_store.set_forecasts(tenant_id, sid, {
        **(session_store.get_forecasts(tenant_id, sid) or {}),
        sku: {"lightgbm": {"forecast": pts}}})


@pytest.fixture
def tid(registered_user):
    return registered_user["tenant"]["id"]


@pytest.fixture
def world(client, auth_headers, tid):
    """F promoted 4 times; B cannibalised, C untouched, D halo, E not a sibling."""
    k = _code()
    f, b, c, d, e = (f"{x}-{k}" for x in "FBCDE")
    sid = _planning_session(client, auth_headers, tid,
                            _csv(f, {b: 0.7, c: 1.0, d: 1.3, e: 0.6}))
    _stock(tid, sid, f, "Cola", "Acme")
    _stock(tid, sid, b, "cola ", "Other")
    _stock(tid, sid, c, "Cola", None)
    _stock(tid, sid, d, "Snacks", "acme")
    _stock(tid, sid, e, "Bread", "Bakery")
    return {"sid": sid, "F": f, "B": b, "C": c, "D": d, "E": e}


def _focal(payload, sku):
    return {r["sku"]: r for r in payload["focal"]}[sku]


# ── The preview while planning ──────────────────────────────────────────────

class TestPreview:
    def test_reports_the_planted_cannibalisation_and_halo_and_nothing_else(
            self, client, viewer_headers, tid, world):
        r = client.get(URL, params={"scope_type": "sku", "scope_values": [world["F"]]},
                       headers=viewer_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["status"] == "computed" and data["n_with_effects"] == 1
        f = _focal(data, world["F"])
        assert f["status"] == "effects" and f["n_windows"] == 4
        assert [w["start_date"] for w in f["windows"]] == [
            (H0 + timedelta(days=o)).isoformat() for o, _ in WINDOWS]
        eff = {x["sku"]: x for x in f["effects"]}
        assert set(eff) == {world["B"], world["D"]}
        assert eff[world["B"]]["direction"] == "cannibalized"
        assert eff[world["B"]]["relation"] == "category"
        assert eff[world["B"]]["change_pct"] == pytest.approx(-30.0, abs=5.0)
        assert eff[world["D"]]["direction"] == "halo"
        assert eff[world["D"]]["relation"] == "supplier"
        assert eff[world["D"]]["change_pct"] == pytest.approx(30.0, abs=6.0)
        assert len(eff[world["B"]]["windows"]) == 4
        # Reading writes nothing.
        assert query_one("SELECT COUNT(*) AS n FROM promotions WHERE tenant_id = %s",
                         (tid,))["n"] == 0

    def test_category_scope_takes_the_category_skus_as_the_promoted_ones(
            self, client, viewer_headers, world):
        r = client.get(URL, params={"scope_type": "category", "scope_values": ["COLA"]},
                       headers=viewer_headers)
        data = r.json()["data"]
        # F, B and C are all on promotion now: none is the others' sibling.
        assert {x["sku"] for x in data["focal"]} == {world["F"], world["B"], world["C"]}
        f = _focal(data, world["F"])
        assert {x["sku"] for x in f["effects"]} == {world["D"]}

    def test_not_enough_evidence_is_said_not_left_silent(
            self, client, auth_headers, viewer_headers, tid):
        k = _code()
        f, b = f"F-{k}", f"B-{k}"
        sid = _planning_session(client, auth_headers, tid, _csv(f, {b: 0.6}, windows=WINDOWS[:1]))
        _stock(tid, sid, f, "Cola")
        _stock(tid, sid, b, "Cola")
        data = client.get(URL, params={"scope_type": "sku", "scope_values": [f]},
                          headers=viewer_headers).json()["data"]
        entry = _focal(data, f)
        assert entry["status"] == "insufficient_evidence"
        assert entry["reason"] == "fewer_than_two_promotions"
        assert entry["effects"] == [] and data["n_with_effects"] == 0

    def test_without_a_forecast_the_reason_is_named(self, client, viewer_headers, tid):
        data = client.get(URL, params={"scope_type": "sku", "scope_values": ["NOPE"]},
                          headers=viewer_headers).json()["data"]
        assert data["status"] == "unavailable" and data["reason"] == "no_session"
        assert data["focal"] == []

    def test_a_bad_scope_is_refused_with_a_code(self, client, viewer_headers, world):
        r = client.get(URL, params={"scope_type": "brand", "scope_values": [world["F"]]},
                       headers=viewer_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "promotion_scope_invalid"
        r = client.get(URL, params={"scope_type": "sku", "scope_values": ["  "]},
                       headers=viewer_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "promotion_scope_empty"

    def test_another_tenant_learns_nothing_from_this_history(
            self, client, viewer_headers, make_tenant_user_headers, world):
        mine = client.get(URL, params={"scope_type": "sku", "scope_values": [world["F"]]},
                          headers=viewer_headers).json()["data"]
        assert mine["n_with_effects"] == 1
        other = make_tenant_user_headers(role="admin")
        r = client.get(URL, params={"scope_type": "sku", "scope_values": [world["F"]]},
                       headers=other)
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["status"] == "unavailable" and data["focal"] == []
        assert world["B"] not in r.text and world["D"] not in r.text


# ── Stored with the planned promotion; advisory only ────────────────────────

def _body(skus, start, end):
    return {"name": "Cola week", "start_date": start.isoformat(), "end_date": end.isoformat(),
            "mechanic": "discount_pct", "discount_pct": 20, "scope_type": "sku",
            "scope_values": list(skus)}


class TestStoredWithThePromotion:
    def test_planning_stores_the_evidence_viewer_cannot_refresh_analyst_can(
            self, client, viewer_headers, analyst_headers, tid, world):
        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([world["F"]], today, today + timedelta(days=10)))
        assert r.status_code == 201, r.text
        pid = r.json()["data"]["id"]
        snap = query_one("SELECT uplift_snapshot FROM promotions WHERE id = %s",
                         (pid,))["uplift_snapshot"]
        sib = snap["sibling_effects"]
        assert sib["status"] == "computed"
        f = _focal(sib, world["F"])
        assert {x["sku"]: x["direction"] for x in f["effects"]} == {
            world["B"]: "cannibalized", world["D"]: "halo"}

        execute("UPDATE promotions SET uplift_snapshot = uplift_snapshot - 'sibling_effects' "
                "WHERE id = %s", (pid,))
        r = client.post(f"/api/v1/promotions/{pid}/refresh-uplift", headers=viewer_headers)
        assert r.status_code == 403
        snap = query_one("SELECT uplift_snapshot FROM promotions WHERE id = %s",
                         (pid,))["uplift_snapshot"]
        assert "sibling_effects" not in snap

        r = client.post(f"/api/v1/promotions/{pid}/refresh-uplift", headers=analyst_headers)
        assert r.status_code == 200, r.text
        snap = query_one("SELECT uplift_snapshot FROM promotions WHERE id = %s",
                         (pid,))["uplift_snapshot"]
        assert _focal(snap["sibling_effects"], world["F"])["status"] == "effects"

    def test_the_siblings_purchase_recommendation_does_not_move(
            self, client, analyst_headers, tid, world):
        rows = lambda: {i["sku"]: i for i in inv_svc.get_inventory_status(tid, world["sid"])}  # noqa: E731
        before = rows()
        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([world["F"]], today, today + timedelta(days=30)))
        assert r.status_code == 201
        after = rows()
        for s in ("B", "C", "D"):
            assert after[world[s]]["recommended_qty"] == before[world[s]]["recommended_qty"]
            assert after[world[s]]["calc_explanation"]["events_applied"] == \
                before[world[s]]["calc_explanation"]["events_applied"]
        assert after[world["F"]]["recommended_qty"] > before[world["F"]]["recommended_qty"]

    def test_reading_supplier_mates_leaves_the_learned_uplift_identical(
            self, monkeypatch, tid, world):
        promo = {"id": None, "scope_type": "sku", "scope_values": [world["F"]]}
        today = date.today()
        with_mates = svc.learn(tid, promo, today)
        monkeypatch.setattr(svc, "_sibling_universe", lambda *_a, **_k: set())
        without = svc.learn(tid, promo, today)
        assert with_mates["skus"] == without["skus"]
        assert with_mates["categories"] == without["categories"]
        assert with_mates["history_source"] == without["history_source"]
        assert with_mates["status"] == "learned"
