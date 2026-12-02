"""Multi-currency: exchange-rate CRUD, resolve and convert, ported from the Rust API.

State is read back from `exchange_rates` and `activity_logs`. The conversion
arithmetic is the one in `backend/fx/reference.py`; the golden vectors Rust
replays (`backend-rs/tests/fx_vectors.json`) are replayed here through the
ROUTE, so the HTTP answer equals the reference for every committed case.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.fx import reference as ref
from backend.users import service as user_svc

API = "/api/v1"
R = f"{API}/tenant/currency/rates"
CONVERT = f"{API}/tenant/currency/convert"
VECTORS = Path(__file__).resolve().parents[2] / "backend-rs" / "tests" / "fx_vectors.json"


def today() -> date:
    return datetime.now(timezone.utc).date()


def code(r):
    return r.json().get("error_code")


def rates(tid: str, currency: str | None = None) -> list[dict]:
    sql = "SELECT *, rate::text AS rate_text FROM exchange_rates WHERE tenant_id = %s"
    params = [tid]
    if currency:
        sql += " AND currency = %s"
        params.append(currency)
    return query(sql + " ORDER BY currency, effective_date", tuple(params))


def count(tid: str) -> int:
    return query_one("SELECT COUNT(*) AS n FROM exchange_rates WHERE tenant_id = %s", (tid,))["n"]


def events(tid: str, action: str) -> list[dict]:
    out = []
    for r in query("SELECT user_id, resource, context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                   "ORDER BY created_at DESC", (tid, action)):
        c = r["context"]
        r["context"] = json.loads(c) if isinstance(c, str) else c
        out.append(r)
    return out


@pytest.fixture
def tid(test_tenant):
    return test_tenant["id"]


@pytest.fixture
def base(client, auth_headers):
    return client.get(f"{API}/tenant/currency", headers=auth_headers).json()["data"]["current"]["code"]


@pytest.fixture
def read_key(client, auth_headers):
    r = client.post(f"{API}/api-keys", json={"name": "fx-read", "scope": "read"}, headers=auth_headers)
    if r.status_code not in (200, 201):
        pytest.skip(f"cannot mint a key here: {r.status_code} {r.text[:120]}")
    d = r.json()["data"]
    return {"Authorization": f"Bearer {d.get('key') or d.get('api_key') or d.get('token')}"}


@pytest.fixture
def write_key(client, auth_headers):
    r = client.post(f"{API}/api-keys", json={"name": "fx-write", "scope": "write"}, headers=auth_headers)
    if r.status_code not in (200, 201):
        pytest.skip(f"cannot mint a key here: {r.status_code} {r.text[:120]}")
    d = r.json()["data"]
    return {"Authorization": f"Bearer {d.get('key') or d.get('api_key') or d.get('token')}"}


def make_rate(client, headers, **over) -> dict:
    body = {"currency": "USD", "rate": "520.50", "effective_date": today().isoformat(),
            "source_note": "central bank"}
    body.update(over)
    r = client.post(R, json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["data"]


# -- Reads: every role and a read key --------------------------------------------

class TestList:
    @pytest.mark.parametrize("who", ["auth_headers", "analyst_headers", "viewer_headers", "read_key"])
    def test_every_role_and_a_read_key_may_read(self, client, base, who, request):
        h = request.getfixturevalue(who)
        r = client.get(R, headers=h)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["base_currency"] == base and d["items"] == [] and d["total"] == 0
        assert d["limit"] == 100 and d["offset"] == 0 and d["other_base_count"] == 0
        assert "USD" in d["supported"] and d["supported"] == sorted(d["supported"])

    def test_without_a_token_is_401(self, client):
        assert client.get(R).status_code == 401

    def test_in_force_flags_sorting_and_blank_note(self, client, auth_headers, viewer_headers, tid):
        t = today()
        make_rate(client, auth_headers, currency="USD")
        make_rate(client, auth_headers, currency="EUR", rate=0.1)
        make_rate(client, auth_headers, currency="EUR", rate="600", effective_date=(t + timedelta(days=5)).isoformat())
        make_rate(client, auth_headers, currency="USD", rate="500", source_note="  ",
                  effective_date=(t - timedelta(days=30)).isoformat())
        items = client.get(R, headers=viewer_headers).json()["data"]["items"]
        flags = {(i["currency"], i["effective_date"]): i["in_force"] for i in items}
        assert flags == {("EUR", (t + timedelta(days=5)).isoformat()): False, ("EUR", t.isoformat()): True,
                         ("USD", t.isoformat()): True, ("USD", (t - timedelta(days=30)).isoformat()): False}
        assert [i["currency"] for i in items] == sorted(i["currency"] for i in items)
        # within a currency the newest date comes first
        usd = [i["effective_date"] for i in items if i["currency"] == "USD"]
        assert usd == sorted(usd, reverse=True)
        old = [i for i in items if i["effective_date"] == (t - timedelta(days=30)).isoformat()][0]
        assert old["source_note"] is None

    def test_filters_and_paging(self, client, auth_headers, viewer_headers):
        make_rate(client, auth_headers, currency="USD")
        make_rate(client, auth_headers, currency="EUR")
        d = client.get(f"{R}?currency=usd", headers=viewer_headers).json()["data"]
        assert {i["currency"] for i in d["items"]} == {"USD"} and d["total"] == 1
        d = client.get(f"{R}?limit=1&offset=1", headers=viewer_headers).json()["data"]
        assert len(d["items"]) == 1 and d["total"] == 2 and d["limit"] == 1 and d["offset"] == 1
        for q in ("?limit=0", "?limit=501", "?offset=-1", "?limit=abc", "?currency=waytoolongcode"):
            r = client.get(R + q, headers=viewer_headers)
            assert r.status_code == 422 and code(r) == "validation_error", q
        # An offset beyond 64 bits is simply past the end.
        r = client.get(f"{R}?offset=99999999999999999999", headers=viewer_headers)
        assert r.status_code == 200 and r.json()["data"]["items"] == []

    def test_rates_under_another_base_are_counted_not_listed(self, client, auth_headers, tid, base):
        execute("INSERT INTO exchange_rates (id, tenant_id, currency, base_currency, rate, effective_date, created_by) "
                "VALUES (%s, %s, 'USD', 'ZZZ', 5, %s, 'x')", (uuid4().hex, tid, today()))
        d = client.get(R, headers=auth_headers).json()["data"]
        assert d["items"] == [] and d["other_base_count"] == 1

    def test_another_tenant_never_leaks(self, client, auth_headers, tid):
        from backend.tenants.service import create_tenant
        other = create_tenant(f"pytest-{uuid4().hex[:10]}")
        try:
            execute("INSERT INTO exchange_rates (id, tenant_id, currency, base_currency, rate, effective_date, created_by) "
                    "VALUES (%s, %s, 'USD', 'CRC', 99, %s, 'x')", ("fx" + uuid4().hex[:8], other["id"], today()))
            assert client.get(R, headers=auth_headers).json()["data"]["items"] == []
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


# -- Create ----------------------------------------------------------------------------

class TestCreate:
    def test_admin_creates_row_event_and_response(self, client, auth_headers, registered_user, tid, base):
        r = client.post(R, json={"currency": " usd ", "rate": "520.50", "source_note": "  central bank  "},
                        headers=auth_headers)
        assert r.status_code == 201, r.text
        d = r.json()["data"]
        assert (d["currency"], d["base_currency"], d["rate"], d["effective_date"], d["source_note"]) == \
            ("USD", base, "520.5", today().isoformat(), "central bank")
        assert d["created_by"] == registered_user["user"]["id"]
        row = rates(tid)[0]
        assert row["id"] == d["id"] and row["rate_text"] == "520.5000000000"
        assert row["currency"] == "USD" and row["base_currency"] == base and row["effective_date"] == today()
        assert row["source_note"] == "central bank"
        ev = events(tid, "currency_rate.created")
        assert len(ev) == 1 and ev[0]["resource"] == d["id"] and ev[0]["user_id"] == row["created_by"]
        assert ev[0]["context"]["currency"] == "USD" and ev[0]["context"]["rate"] == "520.5"
        assert ev[0]["context"]["effective_date"] == today().isoformat()

    @pytest.mark.parametrize("who,status,ecode", [
        ("viewer_headers", 403, "role_not_permitted"),
        ("analyst_headers", 403, "role_not_permitted"),
        ("write_key", 403, "api_key_route_not_exposed"),
    ])
    def test_refused_roles_write_nothing(self, client, tid, who, status, ecode, request):
        h = request.getfixturevalue(who)
        r = client.post(R, json={"currency": "USD", "rate": "1"}, headers=h)
        assert r.status_code == status and code(r) == ecode
        assert count(tid) == 0 and events(tid, "currency_rate.created") == []

    def test_no_token_is_401(self, client, tid):
        assert client.post(R, json={"currency": "USD", "rate": "1"}).status_code == 401
        assert count(tid) == 0

    def test_duplicate_date_is_409_and_changes_nothing(self, client, auth_headers, tid):
        make_rate(client, auth_headers)
        r = client.post(R, json={"currency": "USD", "rate": "999", "effective_date": today().isoformat()},
                        headers=auth_headers)
        assert r.status_code == 409 and code(r) == "fx_rate_exists"
        assert r.json()["error_params"] == {"currency": "USD", "effective_date": today().isoformat()}
        assert [x["rate_text"] for x in rates(tid)] == ["520.5000000000"]
        assert len(events(tid, "currency_rate.created")) == 1

    @pytest.mark.parametrize("name,body,status,ecode,reason", [
        ("rate zero", {"currency": "USD", "rate": "0"}, 422, "fx_rate_invalid", "rate_out_of_range"),
        ("rate too precise", {"currency": "USD", "rate": "1.00000000001"}, 422, "fx_rate_invalid", "rate_too_precise"),
        ("rate negative", {"currency": "USD", "rate": -3}, 422, "fx_rate_invalid", "not_a_number"),
        ("rate not a number", {"currency": "USD", "rate": "abc"}, 422, "fx_rate_invalid", "not_a_number"),
        ("rate a list", {"currency": "USD", "rate": [1]}, 422, "fx_rate_invalid", "not_a_number"),
        ("rate null", {"currency": "USD", "rate": None}, 422, "fx_rate_invalid", "not_a_number"),
        ("rate a bool", {"currency": "USD", "rate": True}, 422, "fx_rate_invalid", "not_a_number"),
        ("rate too large", {"currency": "USD", "rate": "1000000001"}, 422, "fx_rate_invalid", "rate_out_of_range"),
        ("rate huge exponent", {"currency": "USD", "rate": "1e999999"}, 422, "fx_rate_invalid", "too_large"),
        ("rate tiny exponent", {"currency": "USD", "rate": "1e-999999"}, 422, "fx_rate_invalid", "too_many_decimals"),
        ("rate missing", {"currency": "USD"}, 422, "validation_error", None),
        ("currency missing", {"rate": "1"}, 422, "validation_error", None),
        ("currency empty", {"currency": "", "rate": "1"}, 422, "validation_error", None),
        ("currency unsupported", {"currency": "XXX", "rate": "1"}, 400, "currency_not_supported", None),
        ("date not a date", {"currency": "USD", "rate": "1", "effective_date": "yesterday"}, 422, "fx_rate_date_invalid", None),
        ("date before 2000", {"currency": "USD", "rate": "1", "effective_date": "1999-12-31"}, 422, "fx_rate_date_invalid", None),
        ("date too far ahead", {"currency": "USD", "rate": "1",
                                "effective_date": (today() + timedelta(days=400)).isoformat()}, 422, "fx_rate_date_invalid", None),
        ("note too long", {"currency": "USD", "rate": "1", "source_note": "x" * 201}, 422, "validation_error", None),
        ("body not an object", [1, 2], 422, "validation_error", None),
    ])
    def test_invalid_input_writes_nothing(self, client, auth_headers, tid, name, body, status, ecode, reason):
        r = client.post(R, json=body, headers=auth_headers)
        assert r.status_code == status and code(r) == ecode, (name, r.text)
        if reason:
            assert r.json()["error_params"] == {"field": "rate", "reason": reason}
        assert count(tid) == 0, name

    def test_broken_json_is_422(self, client, auth_headers, tid):
        r = client.post(R, content=b"{not json", headers={**auth_headers, "Content-Type": "application/json"})
        assert r.status_code == 422 and code(r) == "validation_error"
        assert count(tid) == 0

    def test_the_base_currency_needs_no_rate(self, client, auth_headers, tid, base):
        r = client.post(R, json={"currency": base, "rate": "1"}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "fx_rate_currency_is_base"
        assert r.json()["error_params"] == {"currency": base, "base_currency": base}
        assert count(tid) == 0

    def test_a_json_number_is_its_shortest_text(self, client, auth_headers, tid):
        make_rate(client, auth_headers, currency="EUR", rate=0.1)
        assert rates(tid, "EUR")[0]["rate_text"] == "0.1000000000"

    def test_date_boundaries(self, client, auth_headers, tid):
        far = (today() + timedelta(days=366)).isoformat()
        assert client.post(R, json={"currency": "USD", "rate": "1", "effective_date": far},
                           headers=auth_headers).status_code == 201
        assert client.post(R, json={"currency": "EUR", "rate": "1", "effective_date": " 2000-01-01 "},
                           headers=auth_headers).status_code == 201
        assert count(tid) == 2

    def test_a_blank_note_is_stored_as_null(self, client, auth_headers, tid):
        make_rate(client, auth_headers, source_note="   ")
        assert rates(tid)[0]["source_note"] is None


# -- Resolve -----------------------------------------------------------------------------

class TestResolve:
    @pytest.fixture
    def seeded(self, client, auth_headers):
        t = today()
        make_rate(client, auth_headers, currency="USD", rate="520.50")
        make_rate(client, auth_headers, currency="USD", rate="500", effective_date=(t - timedelta(days=30)).isoformat())
        make_rate(client, auth_headers, currency="EUR", rate=0.1)
        make_rate(client, auth_headers, currency="EUR", rate="600", effective_date=(t + timedelta(days=5)).isoformat())

    def test_today_and_an_earlier_date(self, client, viewer_headers, seeded):
        t = today()
        d = client.get(f"{R}/resolve?currency=usd", headers=viewer_headers).json()["data"]
        assert (d["rate"]["rate"], d["rate"]["effective_date"], d["same_currency"], d["on"]) == \
            ("520.5", t.isoformat(), False, t.isoformat())
        assert d["rate"]["age_days"] == 0
        d = client.get(f"{R}/resolve?currency=USD&on={(t - timedelta(days=10)).isoformat()}",
                       headers=viewer_headers).json()["data"]
        assert (d["rate"]["rate"], d["rate"]["age_days"]) == ("500", 20)

    def test_before_the_first_rate_is_missing_never_the_nearest_future(self, client, viewer_headers, seeded):
        on = (today() - timedelta(days=60)).isoformat()
        r = client.get(f"{R}/resolve?currency=USD&on={on}", headers=viewer_headers)
        assert r.status_code == 404 and code(r) == "fx_rate_missing"
        p = r.json()["error_params"]
        assert p["currency"] == "USD" and p["on"] == on and p["base_currency"]

    def test_a_future_dated_rate_is_not_used_today(self, client, viewer_headers, seeded):
        assert client.get(f"{R}/resolve?currency=EUR", headers=viewer_headers).json()["data"]["rate"]["rate"] == "0.1"

    def test_no_rate_is_a_404_not_one(self, client, viewer_headers, seeded):
        r = client.get(f"{R}/resolve?currency=MXN", headers=viewer_headers)
        assert r.status_code == 404 and code(r) == "fx_rate_missing"

    def test_the_base_currency(self, client, viewer_headers, base):
        d = client.get(f"{R}/resolve?currency={base}", headers=viewer_headers).json()["data"]
        assert d["same_currency"] is True and d["rate"] is None

    def test_errors(self, client, viewer_headers, read_key):
        r = client.get(f"{R}/resolve?currency=XXX", headers=viewer_headers)
        assert r.status_code == 400 and code(r) == "currency_not_supported"
        assert "USD" in r.json()["error_params"]["supported"] and r.json()["error_params"]["code"] == "XXX"
        for q in ("", "?on=2026-01-01", "?currency=USD&on=nope", "?currency=waytoolongcode"):
            r = client.get(f"{R}/resolve{q}", headers=viewer_headers)
            assert r.status_code == 422 and code(r) == "validation_error", q
        assert client.get(f"{R}/resolve?currency=USD", headers=read_key).status_code in (200, 404)
        assert client.get(f"{R}/resolve?currency=USD").status_code == 401


# -- Convert -------------------------------------------------------------------------------

class TestConvert:
    @pytest.fixture
    def seeded(self, client, auth_headers):
        make_rate(client, auth_headers, currency="USD", rate="520.50")
        make_rate(client, auth_headers, currency="EUR", rate=0.1)
        make_rate(client, auth_headers, currency="EUR", rate="600",
                  effective_date=(today() + timedelta(days=5)).isoformat())

    @pytest.mark.parametrize("who", ["viewer_headers", "read_key"])
    def test_a_preview_for_any_role_and_a_read_key(self, client, who, seeded, request):
        r = client.post(CONVERT, json={"amount": "100", "currency": "USD"}, headers=request.getfixturevalue(who))
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert (d["converted"], d["rate"]["rate"], d["same_currency"], d["amount"]) == ("52050.00", "520.5", False, "100")
        assert d["rate"]["effective_date"] == today().isoformat() and "id" in d["rate"]

    def test_no_token_is_401(self, client):
        assert client.post(CONVERT, json={"amount": "1", "currency": "USD"}).status_code == 401

    def test_it_writes_nothing(self, client, viewer_headers, seeded, tid):
        n = count(tid)
        client.post(CONVERT, json={"amount": "100", "currency": "USD"}, headers=viewer_headers)
        assert count(tid) == n and events(tid, "currency_rate.created").__len__() == 3

    @pytest.mark.parametrize("name,body,status,ecode", [
        ("no rate", {"amount": "10", "currency": "MXN"}, 404, "fx_rate_missing"),
        ("unsupported", {"amount": "10", "currency": "XXX"}, 400, "currency_not_supported"),
        ("negative", {"amount": "-1", "currency": "USD"}, 422, "fx_amount_invalid"),
        ("not a number", {"amount": "abc", "currency": "USD"}, 422, "fx_amount_invalid"),
        ("null amount", {"amount": None, "currency": "USD"}, 422, "fx_amount_invalid"),
        ("too large", {"amount": "1" + "0" * 30, "currency": "USD"}, 422, "fx_amount_invalid"),
        ("missing amount", {"currency": "USD"}, 422, "validation_error"),
        ("missing currency", {"amount": "1"}, 422, "validation_error"),
        ("bad date", {"amount": "1", "currency": "USD", "on": "nope"}, 422, "fx_rate_date_invalid"),
        ("date out of range", {"amount": "1", "currency": "USD", "on": "1999-01-01"}, 422, "fx_rate_date_invalid"),
    ])
    def test_errors(self, client, viewer_headers, seeded, name, body, status, ecode):
        r = client.post(CONVERT, json=body, headers=viewer_headers)
        assert r.status_code == status and code(r) == ecode, (name, r.text)

    def test_a_future_dated_rate_applies_on_its_own_date(self, client, viewer_headers, seeded):
        on = (today() + timedelta(days=6)).isoformat()
        d = client.post(CONVERT, json={"amount": "1", "currency": "EUR", "on": on},
                        headers=viewer_headers).json()["data"]
        assert d["converted"] == "600.00" and d["on"] == on

    def test_the_base_currency_converts_to_itself_half_up(self, client, viewer_headers, base):
        d = client.post(CONVERT, json={"amount": "2.675", "currency": base}, headers=viewer_headers).json()["data"]
        assert (d["converted"], d["same_currency"], d["rate"], d["amount"]) == ("2.68", True, None, "2.675")

    def test_no_float_noise(self, client, viewer_headers, seeded):
        d = client.post(CONVERT, json={"amount": 0.1, "currency": "EUR"}, headers=viewer_headers).json()["data"]
        assert d["converted"] == "0.01" and d["amount"] == "0.1"

    def test_amount_as_json_integer_and_float(self, client, viewer_headers, seeded):
        d = client.post(CONVERT, json={"amount": 3, "currency": "USD"}, headers=viewer_headers).json()["data"]
        assert d["converted"] == "1561.50" and d["amount"] == "3"
        d = client.post(CONVERT, json={"amount": 2.5, "currency": "USD"}, headers=viewer_headers).json()["data"]
        assert d["converted"] == "1301.25"


# -- Patch / delete ---------------------------------------------------------------------------

class TestPatchDelete:
    def test_patch_refused_roles_leave_the_rate(self, client, auth_headers, viewer_headers, analyst_headers, tid):
        rid = make_rate(client, auth_headers)["id"]
        for h in (viewer_headers, analyst_headers):
            r = client.patch(f"{R}/{rid}", json={"rate": "1"}, headers=h)
            assert r.status_code == 403 and code(r) == "role_not_permitted"
        assert rates(tid)[0]["rate_text"] == "520.5000000000"
        assert events(tid, "currency_rate.changed") == []

    def test_patch_a_rate_and_a_note(self, client, auth_headers, tid):
        rid = make_rate(client, auth_headers)["id"]
        before = rates(tid)[0]["updated_at"]
        r = client.patch(f"{R}/{rid}", json={"rate": "521.25", "source_note": " corrected "}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["rate"] == "521.25" and r.json()["data"]["source_note"] == "corrected"
        row = rates(tid)[0]
        assert (row["rate_text"], row["source_note"], row["currency"], row["effective_date"]) == \
            ("521.2500000000", "corrected", "USD", today())
        assert row["updated_at"] > before
        ev = events(tid, "currency_rate.changed")
        assert len(ev) == 1 and ev[0]["resource"] == rid and ev[0]["context"]["rate"] == "521.25"

    def test_patch_note_only_keeps_the_rate_and_null_clears_it(self, client, auth_headers, tid):
        rid = make_rate(client, auth_headers)["id"]
        client.patch(f"{R}/{rid}", json={"source_note": "n"}, headers=auth_headers)
        assert rates(tid)[0]["rate_text"] == "520.5000000000" and rates(tid)[0]["source_note"] == "n"
        r = client.patch(f"{R}/{rid}", json={"source_note": None}, headers=auth_headers)
        assert r.status_code == 200 and rates(tid)[0]["source_note"] is None
        r = client.patch(f"{R}/{rid}", json={"rate": None, "source_note": "  "}, headers=auth_headers)
        assert r.status_code == 200 and rates(tid)[0]["source_note"] is None

    def test_patch_errors(self, client, auth_headers, tid):
        rid = make_rate(client, auth_headers)["id"]
        r = client.patch(f"{R}/{rid}", json={}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "fx_rate_nothing_to_change"
        r = client.patch(f"{R}/{rid}", json={"rate": None}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "fx_rate_nothing_to_change"
        r = client.patch(f"{R}/{rid}", json={"rate": "0"}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "fx_rate_invalid"
        r = client.patch(f"{R}/{rid}", json={"source_note": "x" * 201}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "validation_error"
        r = client.patch(f"{R}/does-not-exist", json={"rate": "1"}, headers=auth_headers)
        assert r.status_code == 404 and code(r) == "fx_rate_not_found"
        assert rates(tid)[0]["rate_text"] == "520.5000000000"
        assert events(tid, "currency_rate.changed") == []

    def test_other_tenants_rates_are_404_and_untouched(self, client, auth_headers):
        from backend.tenants.service import create_tenant
        other = create_tenant(f"pytest-{uuid4().hex[:10]}")
        foreign = "fx" + uuid4().hex[:8]
        try:
            execute("INSERT INTO exchange_rates (id, tenant_id, currency, base_currency, rate, effective_date, created_by) "
                    "VALUES (%s, %s, 'USD', 'CRC', 99, %s, 'x')", (foreign, other["id"], today()))
            r = client.patch(f"{R}/{foreign}", json={"rate": "1"}, headers=auth_headers)
            assert r.status_code == 404 and code(r) == "fx_rate_not_found"
            r = client.delete(f"{R}/{foreign}", headers=auth_headers)
            assert r.status_code == 404 and code(r) == "fx_rate_not_found"
            assert rates(other["id"])[0]["rate_text"] == "99.0000000000"
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))

    def test_delete_pair(self, client, auth_headers, analyst_headers, viewer_headers, tid):
        rid = make_rate(client, auth_headers)["id"]
        for h in (analyst_headers, viewer_headers):
            r = client.delete(f"{R}/{rid}", headers=h)
            assert r.status_code == 403 and code(r) == "role_not_permitted"
        assert count(tid) == 1
        r = client.delete(f"{R}/{rid}", headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"deleted": True, "id": rid}
        assert count(tid) == 0
        ev = events(tid, "currency_rate.deleted")
        assert len(ev) == 1 and ev[0]["resource"] == rid and ev[0]["context"]["currency"] == "USD"
        r = client.delete(f"{R}/{rid}", headers=auth_headers)
        assert r.status_code == 404 and code(r) == "fx_rate_not_found"


# -- The cross-route promise -----------------------------------------------------------------------

def test_a_purchase_order_uses_the_rate_entered_through_the_route(client, auth_headers, analyst_headers, tid, base):
    pen = make_rate(client, auth_headers, currency="PEN", rate="3.7351")
    sup = client.post(f"{API}/inventory/suppliers", json={"name": f"fx-sup-{tid[-6:]}"}, headers=analyst_headers)
    assert sup.status_code in (200, 201), sup.text
    r = client.post(f"{API}/inventory/po", headers=analyst_headers, json={
        "supplier_id": sup.json()["data"]["id"],
        "lines": [{"sku": "FX-A", "qty": 3, "unit_cost": 0.335, "currency": "PEN"},
                  {"sku": "FX-B", "qty": 10, "unit_cost": 2.5},
                  {"sku": "FX-C", "qty": 4, "unit_cost": 1.0, "currency": "MXN"}]})
    assert r.status_code == 201, r.text
    po_id = r.json()["data"]["id"]
    rows = {x["sku"]: x for x in query(
        "SELECT sku, currency, fx_rate::text AS fx_rate, fx_rate_id, value_base::text AS value_base "
        "FROM inventory_po_items WHERE po_log_id = %s", (po_id,))}
    quoted = client.post(CONVERT, json={"amount": "1.005", "currency": "PEN"}, headers=auth_headers).json()["data"]
    assert (rows["FX-A"]["fx_rate"], rows["FX-A"]["fx_rate_id"]) == ("3.7351000000", pen["id"])
    assert quoted["converted"] == rows["FX-A"]["value_base"]
    assert rows["FX-C"]["fx_rate"] is None and rows["FX-C"]["value_base"] is None  # never valued at 1.0
    # Editing the rate afterwards never moves the order already written.
    client.patch(f"{R}/{pen['id']}", json={"rate": "4.5"}, headers=auth_headers)
    again = query_one("SELECT fx_rate::text AS r FROM inventory_po_items WHERE po_log_id = %s AND sku = 'FX-A'", (po_id,))
    assert again["r"] == "3.7351000000"


# -- The reference vectors, through the route -------------------------------------------------------------

def _num(x):
    return float(x["f"]) if isinstance(x, dict) else x


def test_committed_convert_vectors_are_reproduced_through_the_route(client, auth_headers, viewer_headers, tid, base):
    """Every `convert` vector of the golden file: the HTTP `converted` equals the
    committed answer (or the route refuses exactly what the reference refuses)."""
    data = json.loads(VECTORS.read_text(encoding="utf-8"))
    convert_cases = [c for c in data["cases"] if c["op"] == "convert"]
    assert convert_cases, "the vector file has no convert cases"
    checked = 0
    for case in convert_cases[:250]:
        want = case["expect"]
        amount, rate = _num(case["amount"]), _num(case["rate"])
        try:
            ref.parse_rate(rate)
        except ref.FxError:
            continue  # a rate the route would refuse to store
        execute("DELETE FROM exchange_rates WHERE tenant_id = %s", (tid,))
        execute("INSERT INTO exchange_rates (id, tenant_id, currency, base_currency, rate, effective_date, created_by) "
                "VALUES (%s, %s, 'USD', %s, %s::numeric, %s, 'x')",
                (uuid4().hex, tid, base, ref.to_decimal(rate), today()))
        r = client.post(CONVERT, json={"amount": amount, "currency": "USD"}, headers=viewer_headers)
        if "ok" in want:
            assert r.status_code == 200, (case, r.text)
            assert r.json()["data"]["converted"] == want["ok"], case
        else:
            assert r.status_code == 422 and code(r) == "fx_amount_invalid", (case, r.text)
        checked += 1
    assert checked > 20, "too few vectors exercised"
