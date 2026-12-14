"""S&OP forecast consensus routes, ported from Rust (`backend-rs/src/routes/consensus.rs`).

Two halves. The arithmetic (`backend/consensus/arithmetic.py`) is held to EXACT
equality with the independent reference in `tests/contract/consensus_reference.py`
over seeded random cases. The routes are driven through the API with every
assertion on state read straight from the database.
"""
import importlib.util
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from backend.consensus import arithmetic as math_
from backend.db.connection import execute, query, query_one

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "tests" / "contract"


def _load(name: str):
    if str(CONTRACT) not in sys.path:
        sys.path.insert(0, str(CONTRACT))
    spec = importlib.util.spec_from_file_location(name, CONTRACT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# -- the arithmetic, against the reference ----------------------------------------------

class TestArithmeticMatchesTheReference:

    def test_consensus_lines_equal_the_reference_exactly(self):
        ref, gen = _load("consensus_reference"), _load("gen_consensus_fixtures")
        rng = random.Random(7)
        nonempty = 0
        for _ in range(400):
            config, subs = gen._config(rng), gen._submissions(rng)
            expected = ref.consensus_lines(config, subs)
            assert math_.consensus_lines(config, subs) == expected
            nonempty += bool(expected)
        assert nonempty > 200      # a fixture that produces nothing would pass any implementation

    def test_forecast_value_added_equals_the_reference_exactly(self):
        ref, gen = _load("consensus_reference"), _load("gen_consensus_fixtures")
        rng = random.Random(11)
        verdicts = set()
        for _ in range(300):
            pts = gen._points(rng)
            exp = ref.forecast_value_added(pts)
            assert math_.forecast_value_added(pts) == exp
            verdicts.add(exp["verdict"])
            for key in ("function", "reason"):
                assert dict(math_.forecast_value_added_by(pts, lambda p, k=key: str(p[k]), lambda p: p)) == \
                    {r[key]: {k: v for k, v in r.items() if k != key} for r in ref.forecast_value_added_by(pts, key)}
        assert {"improved", "worsened", "too_little", "no_data"} <= verdicts

    def test_grouping_order_is_best_improvement_first_undefined_last(self):
        pts = [{"base": 100.0, "pct_bp": 0, "actual": 100.0, "k": "perfect"}] * 5 + \
              [{"base": 100.0, "pct_bp": 0, "actual": 150.0, "k": "same"}] * 5 + \
              [{"base": 100.0, "pct_bp": 5000, "actual": 150.0, "k": "better"}] * 5 + \
              [{"base": 100.0, "pct_bp": -5000, "actual": 150.0, "k": "worse"}] * 5
        rows = math_.forecast_value_added_by(pts, lambda p: p["k"], lambda p: p)
        assert [k for k, _ in rows] == ["better", "same", "worse", "perfect"]
        assert dict(rows)["perfect"]["improvement_pct"] is None

    def test_a_perfect_forecast_an_adjustment_spoiled_is_worsened_not_neutral(self):
        pts = [{"base": 10.0, "pct_bp": 1000, "actual": 10.0}] * 6
        assert math_.forecast_value_added(pts)["verdict"] == "worsened"

    def test_rounding_is_half_away_from_zero(self):
        assert [math_.div_round_half_away(n, 2) for n in (5, -5, 1, -1, 0)] == [3, -3, 1, -1, 0]


# -- fixtures --------------------------------------------------------------------------------

SKU = "SKU_001"


def _day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


@pytest.fixture
def env(registered_user, analyst_user):
    """A COMPLETED forecast with SKU_001..003, an admin and an analyst of one tenant."""
    from backend.sessions.service import create_session
    from tests.fixtures.synthetic_data import seed_completed_session
    tid = registered_user["tenant"]["id"]
    sid = create_session(tid, registered_user["user"]["id"], f"cons-{uuid4().hex[:6]}")["id"]
    seed_completed_session(tid, sid, n_skus=3)
    return {"tid": tid, "sid": sid, "admin": registered_user["user"]["id"], "analyst": analyst_user["user"]["id"]}


def _settings(client, headers, rule="priority", **over):
    body = {"rule": rule, "priority": ["sales", "finance", "operations"],
            "weights": {"sales": 2, "finance": 1, "operations": 1},
            "cap_down_bp": -10000, "cap_up_bp": 100000}
    body.update(over)
    return client.put("/api/v1/consensus/settings", json=body, headers=headers)


def _submit(client, headers, sid, *, sku=SKU, function="sales", start=0, end=29, bp=1500,
            reason="promotion", note=None):
    body = {"sku": sku, "function": function, "start_date": _day(start), "end_date": _day(end),
            "pct_bp": bp, "reason_code": reason}
    if note is not None:
        body["reason_note"] = note
    return client.post(f"/api/v1/sessions/{sid}/consensus/submissions", json=body, headers=headers)


def _code(resp) -> str:
    return resp.json().get("error_code")


def _count(table: str, tid: str) -> int:
    return query_one(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = %s", (tid,))["n"]


def _flag_approver(user_id: str):
    execute("UPDATE users SET can_approve_po = TRUE WHERE id = %s", (user_id,))


# -- settings ---------------------------------------------------------------------------------

class TestSettings:

    def test_an_unconfigured_company_sees_a_starting_point_that_says_nobody_chose_it(self, client, auth_headers, env):
        d = client.get("/api/v1/consensus/settings", headers=auth_headers).json()["data"]
        assert d["configured"] is False and d["updated"] is None
        assert d["functions"] == ["sales", "finance", "operations"]
        assert d["settings"]["rule"] == "priority"
        assert (d["settings"]["cap_down_bp"], d["settings"]["cap_up_bp"]) == (-5000, 5000)
        assert len(d["reasons"]) == 11 and d["reasons"][0] == "promotion"
        assert d["can_approve"] is True and d["approver_count"] == 1
        assert isinstance(d["candidates"], list) and len(d["candidates"]) == 2
        assert _count("consensus_settings", env["tid"]) == 0

    def test_everyone_may_read_but_candidates_are_for_the_admin(self, client, viewer_headers, analyst_headers, env):
        v = client.get("/api/v1/consensus/settings", headers=viewer_headers).json()["data"]
        assert v["candidates"] is None and v["can_approve"] is False
        assert v["can_submit"] == {"sales": False, "finance": False, "operations": False}
        assert client.get("/api/v1/consensus/settings", headers=analyst_headers).status_code == 200

    def test_the_admin_saves_the_rule_and_the_members_and_it_is_recorded(self, client, auth_headers, env):
        r = _settings(client, auth_headers, rule="weighted", cap_down_bp=-2000, cap_up_bp=5000,
                      members={"sales": [env["analyst"]], "finance": [env["admin"], env["analyst"]]})
        assert r.status_code == 200, r.text
        row = query_one("SELECT * FROM consensus_settings WHERE tenant_id = %s", (env["tid"],))
        assert (row["rule"], row["weight_sales"], row["weight_finance"], row["cap_down_bp"],
                row["cap_up_bp"], row["updated_by"]) == ("weighted", 2, 1, -2000, 5000, env["admin"])
        assert row["priority"] == ["sales", "finance", "operations"]
        members = {(m["function"], m["user_id"]) for m in query(
            "SELECT function, user_id FROM consensus_members WHERE tenant_id = %s", (env["tid"],))}
        assert members == {("sales", env["analyst"]), ("finance", env["admin"]), ("finance", env["analyst"])}
        d = r.json()["data"]
        assert d["configured"] is True and d["updated"]["by"] == env["admin"]
        assert {m["user_id"] for m in d["members"]["finance"]} == {env["admin"], env["analyst"]}
        ev = query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'consensus.rule_changed'",
                   (env["tid"],))
        assert len(ev) == 1 and ev[0]["context"]["rule"] == "weighted"

    def test_omitting_members_keeps_the_assignment_and_an_empty_object_clears_it(self, client, auth_headers, env):
        _settings(client, auth_headers, members={"sales": [env["analyst"]]})
        _settings(client, auth_headers)
        assert _count("consensus_members", env["tid"]) == 1
        _settings(client, auth_headers, members={})
        assert _count("consensus_members", env["tid"]) == 0

    @pytest.mark.parametrize("who", ["analyst_headers", "viewer_headers"])
    def test_only_an_admin_may_save(self, client, request, env, who):
        r = _settings(client, request.getfixturevalue(who))
        assert r.status_code == 403
        assert _count("consensus_settings", env["tid"]) == 0

    @pytest.mark.parametrize("over,code", [
        ({"rule": "majority"}, "consensus_rule_invalid"),
        ({"priority": ["sales", "sales", "finance"]}, "consensus_priority_invalid"),
        ({"priority": ["sales", "finance"]}, "consensus_priority_invalid"),
        ({"priority": ["sales", "finance", "legal"]}, "consensus_priority_invalid"),
        ({"rule": "weighted", "weights": {"sales": 0, "finance": 0, "operations": 0}}, "consensus_weights_invalid"),
    ])
    def test_a_rule_that_decides_nothing_is_refused(self, client, auth_headers, env, over, code):
        r = _settings(client, auth_headers, **over)
        assert r.status_code == 422 and _code(r) == code
        assert _count("consensus_settings", env["tid"]) == 0

    @pytest.mark.parametrize("over", [
        {"cap_down_bp": 1}, {"cap_down_bp": -10001}, {"cap_up_bp": -1}, {"cap_up_bp": 100001},
        {"weights": {"sales": 1001, "finance": 1, "operations": 1}}, {"weights": {"sales": 1}},
        {"cap_down_bp": "x"}, {"priority": "sales"},
    ])
    def test_out_of_range_numbers_are_a_validation_error(self, client, auth_headers, env, over):
        r = _settings(client, auth_headers, **over)
        assert r.status_code == 422 and _count("consensus_settings", env["tid"]) == 0

    def test_a_member_must_be_an_active_admin_or_analyst_of_this_company(self, client, auth_headers, viewer_user, env):
        for ids in ([viewer_user["user"]["id"]], ["usr_nobody"]):
            r = _settings(client, auth_headers, members={"sales": ids})
            assert r.status_code == 422 and _code(r) == "consensus_member_invalid"
        assert _count("consensus_settings", env["tid"]) == 0 and _count("consensus_members", env["tid"]) == 0

    def test_another_company_cannot_be_named_as_a_member(self, client, auth_headers, env, make_tenant_user_headers):
        _, other_tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
        foreign = query_one("SELECT id FROM users WHERE tenant_id = %s", (other_tid,))["id"]
        r = _settings(client, auth_headers, members={"finance": [foreign]})
        assert r.status_code == 422 and _code(r) == "consensus_member_invalid"


# -- submissions --------------------------------------------------------------------------------

class TestSubmissions:

    def test_an_admin_submits_for_any_function_and_the_ledger_records_it(self, client, auth_headers, env):
        r = _submit(client, auth_headers, env["sid"], function="finance", bp=-500, reason="seasonality")
        assert r.status_code == 201, r.text
        d = r.json()["data"]
        row = query_one("SELECT * FROM consensus_submissions WHERE id = %s", (d["id"],))
        assert (row["tenant_id"], row["session_id"], row["sku"], row["function"], row["pct_bp"],
                row["reason_code"], row["revision"], row["created_by"]) == (
            env["tid"], env["sid"], SKU, "finance", -500, "seasonality", 1, env["admin"])
        assert row["superseded_by"] is None
        assert d["created_by"] == env["admin"] and d["created_by_name"] == "Test Admin"
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = "
                       "'consensus.adjustment_submitted' AND resource = %s", (env["tid"], d["id"]))
        assert ev["context"]["adjustment"] == "-5.00%" and ev["context"]["function"] == "finance"

    def test_a_function_member_may_submit_for_their_function_only(self, client, auth_headers, analyst_headers, env):
        assert _submit(client, analyst_headers, env["sid"]).status_code == 403
        _settings(client, auth_headers, members={"sales": [env["analyst"]]})
        assert _submit(client, analyst_headers, env["sid"]).status_code == 201
        r = _submit(client, analyst_headers, env["sid"], function="finance")
        assert r.status_code == 403 and _code(r) == "consensus_not_member"
        assert r.json()["error_params"] == {"function": "finance"}
        assert _count("consensus_submissions", env["tid"]) == 1

    def test_a_viewer_cannot_submit(self, client, viewer_headers, env):
        assert _submit(client, viewer_headers, env["sid"]).status_code == 403
        assert _count("consensus_submissions", env["tid"]) == 0

    def test_a_correction_of_the_exact_period_supersedes_and_keeps_the_old_one(self, client, auth_headers, env):
        first = _submit(client, auth_headers, env["sid"], bp=1000).json()["data"]
        second = _submit(client, auth_headers, env["sid"], bp=2000).json()["data"]
        assert second["revision"] == 2
        old = query_one("SELECT superseded_by, superseded_at, pct_bp FROM consensus_submissions WHERE id = %s",
                        (first["id"],))
        assert old["superseded_by"] == second["id"] and old["superseded_at"] is not None and old["pct_bp"] == 1000
        base = f"/api/v1/sessions/{env['sid']}/consensus/submissions"
        current = client.get(base, headers=auth_headers).json()["data"]
        assert [i["id"] for i in current["items"]] == [second["id"]] and current["total"] == 1
        everything = client.get(base, params={"include_superseded": "true"}, headers=auth_headers).json()["data"]
        assert everything["total"] == 2

    def test_a_partly_overlapping_period_is_refused_not_silently_trimmed(self, client, auth_headers, env):
        first = _submit(client, auth_headers, env["sid"], start=0, end=29).json()["data"]
        r = _submit(client, auth_headers, env["sid"], start=10, end=40)
        assert r.status_code == 409 and _code(r) == "consensus_overlap"
        assert r.json()["error_params"]["submission_id"] == first["id"]
        assert _count("consensus_submissions", env["tid"]) == 1
        # A different function, or a different product, is not an overlap.
        assert _submit(client, auth_headers, env["sid"], function="finance", start=10, end=40).status_code == 201
        assert _submit(client, auth_headers, env["sid"], sku="SKU_002", start=10, end=40).status_code == 201

    @pytest.mark.parametrize("over,status,code", [
        ({"sku": "   "}, 422, "consensus_sku_required"),
        ({"function": "legal"}, 422, "consensus_function_invalid"),
        ({"reason": "because"}, 422, "consensus_reason_invalid"),
        ({"reason": "other"}, 422, "consensus_note_required"),
        ({"start": 10, "end": 5}, 422, "consensus_dates_invalid"),
        ({"start": 0, "end": 401}, 422, "consensus_dates_invalid"),
        ({"bp": -10001}, 422, "consensus_out_of_range"),
        ({"bp": 100001}, 422, "consensus_out_of_range"),
        ({"sku": "SKU_999"}, 404, "consensus_sku_unknown"),
    ])
    def test_every_refusal_writes_nothing(self, client, auth_headers, env, over, status, code):
        r = _submit(client, auth_headers, env["sid"], **over)
        assert r.status_code == status and _code(r) == code, r.text
        assert _count("consensus_submissions", env["tid"]) == 0

    def test_an_unparseable_date_is_a_coded_error(self, client, auth_headers, env):
        r = client.post(f"/api/v1/sessions/{env['sid']}/consensus/submissions", headers=auth_headers, json={
            "sku": SKU, "function": "sales", "start_date": "tomorrow", "end_date": _day(3), "pct_bp": 1,
            "reason_code": "promotion"})
        assert r.status_code == 422 and _code(r) == "date_invalid_iso"

    def test_other_with_a_note_is_accepted_and_the_note_is_trimmed(self, client, auth_headers, env):
        r = _submit(client, auth_headers, env["sid"], reason="other", note="  big tender  ")
        assert r.status_code == 201 and r.json()["data"]["reason_note"] == "big tender"

    def test_a_draft_session_cannot_carry_a_consensus(self, client, auth_headers, test_session, env):
        r = _submit(client, auth_headers, test_session["id"])
        assert r.status_code == 409 and _code(r) == "session_still_training"

    def test_an_archived_or_backtest_forecast_is_refused(self, client, auth_headers, env):
        execute("UPDATE sessions SET is_backtest = TRUE WHERE id = %s", (env["sid"],))
        r = _submit(client, auth_headers, env["sid"])
        assert r.status_code == 409 and _code(r) == "consensus_session_not_usable"
        assert r.json()["error_params"] == {"reason": "backtest"}
        execute("UPDATE sessions SET is_backtest = FALSE, archived_at = NOW() WHERE id = %s", (env["sid"],))
        r2 = _submit(client, auth_headers, env["sid"])
        assert r2.status_code == 409 and r2.json()["error_params"] == {"reason": "archived"}
        assert _count("consensus_submissions", env["tid"]) == 0

    def test_another_companys_session_does_not_exist(self, client, make_tenant_user_headers, env):
        other = make_tenant_user_headers(role="admin")
        r = _submit(client, other, env["sid"])
        assert r.status_code == 404 and _code(r) == "session_not_found"
        r = client.get(f"/api/v1/sessions/{env['sid']}/consensus/submissions", headers=other)
        assert r.status_code == 404

    def test_the_list_filters_and_paginates(self, client, auth_headers, env):
        for sku in ("SKU_001", "SKU_002", "SKU_003"):
            _submit(client, auth_headers, env["sid"], sku=sku)
        _submit(client, auth_headers, env["sid"], sku="SKU_001", function="finance")
        base = f"/api/v1/sessions/{env['sid']}/consensus/submissions"
        assert client.get(base, headers=auth_headers).json()["data"]["total"] == 4
        d = client.get(base, params={"sku": "SKU_001"}, headers=auth_headers).json()["data"]
        assert d["total"] == 2 and {i["function"] for i in d["items"]} == {"sales", "finance"}
        d = client.get(base, params={"function": "finance"}, headers=auth_headers).json()["data"]
        assert d["total"] == 1
        d = client.get(base, params={"limit": 2, "offset": 3}, headers=auth_headers).json()["data"]
        assert len(d["items"]) == 1 and d["total"] == 4 and d["limit"] == 2 and d["offset"] == 3
        for bad in ({"limit": 0}, {"limit": 5001}, {"offset": -1}, {"include_superseded": "maybe"}):
            assert client.get(base, params=bad, headers=auth_headers).status_code == 422

    def test_the_ledger_is_append_only_at_the_database(self, client, auth_headers, env):
        sub = _submit(client, auth_headers, env["sid"]).json()["data"]
        with pytest.raises(Exception):
            execute("UPDATE consensus_submissions SET pct_bp = 1 WHERE id = %s", (sub["id"],))
        assert query_one("SELECT pct_bp FROM consensus_submissions WHERE id = %s", (sub["id"],))["pct_bp"] == 1500


# -- preview and versions ---------------------------------------------------------------------------

class TestPreview:

    def test_preview_needs_a_rule(self, client, auth_headers, env):
        r = client.get(f"/api/v1/sessions/{env['sid']}/consensus/preview", headers=auth_headers)
        assert r.status_code == 409 and _code(r) == "consensus_rule_not_configured"

    def test_preview_shows_the_consensus_the_rule_gives_and_writes_nothing(self, client, auth_headers, env):
        _settings(client, auth_headers, rule="weighted", weights={"sales": 3, "finance": 1, "operations": 0})
        _submit(client, auth_headers, env["sid"], function="sales", bp=1000)
        _submit(client, auth_headers, env["sid"], function="finance", bp=2000)
        _submit(client, auth_headers, env["sid"], function="operations", bp=9000)
        d = client.get(f"/api/v1/sessions/{env['sid']}/consensus/preview", headers=auth_headers).json()["data"]
        assert d["n_submissions"] == 3 and d["sku_count"] == 1 and d["line_count"] == 1
        line = d["lines"]["items"][0]
        assert line["pct_bp"] == 1250 and line["source"] is None     # (3*1000 + 1*2000) / 4
        assert {i["function"] for i in line["inputs"]} == {"sales", "finance", "operations"}
        assert line["start_date"] == _day(0) and line["end_date"] == _day(29)
        assert d["rule"]["rule"] == "weighted"
        assert _count("consensus_versions", env["tid"]) == 0

    def test_the_caps_clamp_what_a_function_asked_for(self, client, auth_headers, env):
        _settings(client, auth_headers, cap_up_bp=2000)
        _submit(client, auth_headers, env["sid"], bp=9000)
        line = client.get(f"/api/v1/sessions/{env['sid']}/consensus/preview",
                          headers=auth_headers).json()["data"]["lines"]["items"][0]
        assert line["pct_bp"] == 2000 and line["source"] == "sales"
        assert line["inputs"][0]["pct_bp"] == 9000 and line["inputs"][0]["capped"] is True

    def test_the_starting_rule_caps_at_50_pct_both_ways(self, client, auth_headers, env):
        """Bullwhip guard (supply-chain audit 2026-12-13): the rule a company is
        offered caps any function at +/-50%, so an +80% "override" saved with the
        starting point reaches planning as +50%, marked capped."""
        d = client.get("/api/v1/consensus/settings", headers=auth_headers).json()["data"]
        start = d["settings"]
        assert (start["cap_down_bp"], start["cap_up_bp"]) == (-5000, 5000)
        _settings(client, auth_headers, rule=start["rule"], priority=start["priority"],
                  weights=start["weights"], cap_down_bp=start["cap_down_bp"], cap_up_bp=start["cap_up_bp"])
        r = _submit(client, auth_headers, env["sid"], bp=8000)
        assert r.status_code in (200, 201), r.text
        line = client.get(f"/api/v1/sessions/{env['sid']}/consensus/preview",
                          headers=auth_headers).json()["data"]["lines"]["items"][0]
        assert line["pct_bp"] == 5000
        assert line["inputs"][0]["pct_bp"] == 8000 and line["inputs"][0]["capped"] is True
        row = query_one("SELECT cap_down_bp, cap_up_bp FROM consensus_settings WHERE tenant_id = %s",
                        (env["tid"],))
        assert (row["cap_down_bp"], row["cap_up_bp"]) == (-5000, 5000)

    def test_a_company_may_still_widen_the_caps(self, client, auth_headers, env):
        r = _settings(client, auth_headers, cap_down_bp=-10000, cap_up_bp=100000)
        assert r.status_code == 200, r.text
        _submit(client, auth_headers, env["sid"], bp=8000)
        line = client.get(f"/api/v1/sessions/{env['sid']}/consensus/preview",
                          headers=auth_headers).json()["data"]["lines"]["items"][0]
        assert line["pct_bp"] == 8000 and line["inputs"][0]["capped"] is False

    def test_preview_pages_and_filters_by_sku(self, client, auth_headers, env):
        _settings(client, auth_headers)
        for sku in ("SKU_001", "SKU_002", "SKU_003"):
            _submit(client, auth_headers, env["sid"], sku=sku)
        url = f"/api/v1/sessions/{env['sid']}/consensus/preview"
        d = client.get(url, params={"sku": "SKU_002"}, headers=auth_headers).json()["data"]
        assert d["lines"]["total"] == 1 and d["lines"]["items"][0]["sku"] == "SKU_002"
        d = client.get(url, params={"limit": 1, "offset": 1}, headers=auth_headers).json()["data"]
        assert len(d["lines"]["items"]) == 1 and d["lines"]["total"] == 3
        assert client.get(url, params={"limit": 1001}, headers=auth_headers).status_code == 422


def _propose(client, headers, sid, name="Plan Q4", note=None):
    body = {"name": name}
    if note is not None:
        body["note"] = note
    return client.post(f"/api/v1/sessions/{sid}/consensus/versions", json=body, headers=headers)


class TestVersions:

    def _ready(self, client, auth_headers, env):
        _settings(client, auth_headers)
        _submit(client, auth_headers, env["sid"], bp=1500)
        return _propose(client, auth_headers, env["sid"]).json()["data"]

    def test_proposing_freezes_the_lines_and_the_rule_and_records_who_and_when(self, client, auth_headers, env):
        _settings(client, auth_headers)
        sub = _submit(client, auth_headers, env["sid"], bp=1500).json()["data"]
        r = _propose(client, auth_headers, env["sid"], name="  Plan Q4 ", note="for the board")
        assert r.status_code == 201, r.text
        d = r.json()["data"]
        row = query_one("SELECT * FROM consensus_versions WHERE id = %s", (d["id"],))
        assert (row["status"], row["name"], row["note"], row["line_count"], row["sku_count"], row["created_by"]) == (
            "proposed", "Plan Q4", "for the board", 1, 1, env["admin"])
        assert row["rule"]["rule"] == "priority"
        assert row["lines"][0]["pct_bp"] == 1500 and row["lines"][0]["inputs"][0]["submission_id"] == sub["id"]
        events = query("SELECT from_status, to_status, actor_id, comment FROM consensus_version_events "
                       "WHERE version_id = %s", (d["id"],))
        assert events == [{"from_status": None, "to_status": "proposed", "actor_id": env["admin"],
                           "comment": "for the board"}]
        assert d["lines"]["total"] == 1 and d["revised_inputs"] == 0 and d["expired"] is False
        assert d["can_approve"] is True and d["approver_count"] == 1 and len(d["events"]) == 1
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = "
                       "'consensus.version_proposed'", (env["tid"],))
        assert ev["context"]["plan_name"] == "Plan Q4" and ev["context"]["lines"] == 1

    def test_a_frozen_version_cannot_be_edited_even_by_sql(self, client, auth_headers, env):
        v = self._ready(client, auth_headers, env)
        with pytest.raises(Exception):
            execute("UPDATE consensus_versions SET name = 'x' WHERE id = %s", (v["id"],))
        with pytest.raises(Exception):
            execute("UPDATE consensus_version_events SET comment = 'x' WHERE version_id = %s", (v["id"],))

    def test_nothing_to_propose_and_no_rule_are_refused(self, client, auth_headers, env):
        assert _propose(client, auth_headers, env["sid"]).status_code == 409
        _settings(client, auth_headers)
        r = _propose(client, auth_headers, env["sid"])
        assert r.status_code == 409 and _code(r) == "consensus_nothing_to_propose"
        assert _count("consensus_versions", env["tid"]) == 0

    def test_a_rule_that_counts_nobody_has_nothing_to_propose(self, client, auth_headers, env):
        _settings(client, auth_headers, rule="weighted", weights={"sales": 0, "finance": 1, "operations": 1})
        _submit(client, auth_headers, env["sid"], function="sales")
        assert _code(_propose(client, auth_headers, env["sid"])) == "consensus_nothing_to_propose"

    @pytest.mark.parametrize("body", [{}, {"name": ""}, {"name": "   "}, {"name": "x" * 121}])
    def test_a_version_needs_a_name(self, client, auth_headers, env, body):
        _settings(client, auth_headers)
        _submit(client, auth_headers, env["sid"])
        r = client.post(f"/api/v1/sessions/{env['sid']}/consensus/versions", json=body, headers=auth_headers)
        assert r.status_code == 422 and _count("consensus_versions", env["tid"]) == 0

    def test_a_viewer_cannot_propose_and_an_analyst_can(self, client, auth_headers, viewer_headers, analyst_headers, env):
        _settings(client, auth_headers)
        _submit(client, auth_headers, env["sid"])
        assert _propose(client, viewer_headers, env["sid"]).status_code == 403
        assert _count("consensus_versions", env["tid"]) == 0
        assert _propose(client, analyst_headers, env["sid"]).status_code == 201

    def test_the_list_and_detail_read_back(self, client, auth_headers, viewer_headers, env):
        v = self._ready(client, auth_headers, env)
        lst = client.get("/api/v1/consensus/versions", headers=viewer_headers).json()["data"]
        assert [i["id"] for i in lst["items"]] == [v["id"]] and lst["max_versions"] == 1000
        assert lst["items"][0]["session_name"] and lst["items"][0]["created_by_name"] == "Test Admin"
        assert lst["statuses"] == ["proposed", "approved", "rejected", "withdrawn", "superseded"]
        assert client.get("/api/v1/consensus/versions", params={"session_id": "nope"},
                          headers=viewer_headers).json()["data"]["items"] == []
        d = client.get(f"/api/v1/consensus/versions/{v['id']}", params={"limit": 1, "sku": SKU},
                       headers=viewer_headers).json()["data"]
        assert d["lines"]["total"] == 1 and d["can_approve"] is False

    def test_another_company_sees_no_versions(self, client, auth_headers, make_tenant_user_headers, env):
        v = self._ready(client, auth_headers, env)
        other = make_tenant_user_headers(role="admin")
        assert client.get("/api/v1/consensus/versions", headers=other).json()["data"]["items"] == []
        r = client.get(f"/api/v1/consensus/versions/{v['id']}", headers=other)
        assert r.status_code == 404 and _code(r) == "consensus_version_not_found"
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=other)
        assert r.status_code == 404
        assert query_one("SELECT status FROM consensus_versions WHERE id = %s", (v["id"],))["status"] == "proposed"


class TestDecisions:

    def _proposed(self, client, auth_headers, env, who_proposes=None):
        _settings(client, auth_headers)
        _submit(client, auth_headers, env["sid"], bp=1500)
        return _propose(client, who_proposes or auth_headers, env["sid"]).json()["data"]

    def _status(self, vid):
        return query_one("SELECT status FROM consensus_versions WHERE id = %s", (vid,))["status"]

    def test_the_only_approver_may_approve_their_own_proposal_and_it_is_marked(self, client, auth_headers, env):
        v = self._proposed(client, auth_headers, env)
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={"comment": " ok "},
                        headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["status"] == "approved" and d["self_approved"] is True and d["superseded"] == 0
        row = query_one("SELECT * FROM consensus_versions WHERE id = %s", (v["id"],))
        assert (row["status"], row["decided_by"], row["decision_comment"], row["self_approved"]) == (
            "approved", env["admin"], "ok", True)
        assert row["decided_at"] is not None
        last = query("SELECT from_status, to_status, details FROM consensus_version_events WHERE version_id = %s "
                     "ORDER BY id", (v["id"],))[-1]
        assert last == {"from_status": "proposed", "to_status": "approved", "details": {"self_approved": True}}
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = "
                       "'consensus.version_approved'", (env["tid"],))
        assert ev["context"]["plan_name"] == "Plan Q4" and ev["context"]["superseded"] == 0

    def test_with_another_approver_around_nobody_approves_their_own(self, client, auth_headers, analyst_headers, env):
        _flag_approver(env["analyst"])
        v = self._proposed(client, auth_headers, env)
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=auth_headers)
        assert r.status_code == 403 and _code(r) == "consensus_self_approval"
        assert self._status(v["id"]) == "proposed"
        ok_ = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=analyst_headers)
        assert ok_.status_code == 200 and ok_.json()["data"]["self_approved"] is False
        assert query_one("SELECT decided_by, self_approved FROM consensus_versions WHERE id = %s", (v["id"],)) == {
            "decided_by": env["analyst"], "self_approved": False}

    def test_an_analyst_not_flagged_as_approver_cannot_decide(self, client, auth_headers, analyst_headers, viewer_headers, env):
        v = self._proposed(client, auth_headers, env)
        for h in (analyst_headers, viewer_headers):
            r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=h)
            assert r.status_code == 403
        assert self._status(v["id"]) == "proposed"
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/reject", json={"comment": "no way"},
                        headers=analyst_headers)
        assert r.status_code == 403 and _code(r) == "consensus_not_approver"
        assert self._status(v["id"]) == "proposed"

    def test_approving_a_second_version_supersedes_the_first_and_one_stays_published(self, client, auth_headers, env):
        first = self._proposed(client, auth_headers, env)
        client.post(f"/api/v1/consensus/versions/{first['id']}/approve", json={}, headers=auth_headers)
        _submit(client, auth_headers, env["sid"], bp=2500)       # revises the input the first froze
        second = _propose(client, auth_headers, env["sid"], name="Plan v2").json()["data"]
        r = client.post(f"/api/v1/consensus/versions/{second['id']}/approve", json={}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["superseded"] == 1
        assert self._status(first["id"]) == "superseded" and self._status(second["id"]) == "approved"
        assert query_one("SELECT COUNT(*) AS n FROM consensus_versions WHERE tenant_id = %s AND status = 'approved'",
                         (env["tid"],))["n"] == 1
        ev = query("SELECT details FROM consensus_version_events WHERE version_id = %s AND to_status = 'superseded'",
                   (first["id"],))
        assert ev == [{"details": {"superseded_by": second["id"]}}]

    def test_a_proposal_built_on_a_figure_since_revised_is_stale(self, client, auth_headers, env):
        v = self._proposed(client, auth_headers, env)
        _submit(client, auth_headers, env["sid"], bp=2500)         # supersedes the frozen input
        shown = client.get(f"/api/v1/consensus/versions/{v['id']}", headers=auth_headers).json()["data"]
        assert shown["revised_inputs"] == 1
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=auth_headers)
        assert r.status_code == 409 and _code(r) == "consensus_version_stale"
        assert self._status(v["id"]) == "proposed"

    def test_a_consensus_whose_periods_all_passed_cannot_be_approved(self, client, auth_headers, env):
        v = self._proposed(client, auth_headers, env)
        execute("ALTER TABLE consensus_versions DISABLE TRIGGER consensus_versions_guard")
        try:
            execute("UPDATE consensus_versions SET lines = jsonb_set(lines, '{0,end_date}', '\"2001-01-01\"') "
                    "WHERE id = %s", (v["id"],))
        finally:
            execute("ALTER TABLE consensus_versions ENABLE TRIGGER consensus_versions_guard")
        assert client.get(f"/api/v1/consensus/versions/{v['id']}", headers=auth_headers).json()["data"]["expired"] is True
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=auth_headers)
        assert r.status_code == 409 and _code(r) == "consensus_version_expired"

    def test_rejecting_and_withdrawing_need_a_reason(self, client, auth_headers, env):
        v = self._proposed(client, auth_headers, env)
        for body in ({}, {"comment": "no"}, {"comment": "  "}):
            r = client.post(f"/api/v1/consensus/versions/{v['id']}/reject", json=body, headers=auth_headers)
            assert r.status_code == 422 and _code(r) == "consensus_reason_required"
            assert r.json()["error_params"] == {"min": 3}
        assert self._status(v["id"]) == "proposed"
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/reject", json={"comment": "numbers off"},
                        headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["status"] == "rejected"
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = "
                       "'consensus.version_rejected'", (env["tid"],))
        assert ev["context"]["decision_comment"] == "numbers off"

    def test_an_approved_version_can_be_withdrawn_but_nothing_moves_twice(self, client, auth_headers, env):
        v = self._proposed(client, auth_headers, env)
        url = f"/api/v1/consensus/versions/{v['id']}"
        assert client.post(f"{url}/withdraw", json={"comment": "too early"}, headers=auth_headers).status_code == 409
        client.post(f"{url}/approve", json={}, headers=auth_headers)
        again = client.post(f"{url}/approve", json={}, headers=auth_headers)
        assert again.status_code == 409 and _code(again) == "consensus_transition_invalid"
        assert again.json()["error_params"] == {"from": "approved", "to": "approved"}
        r = client.post(f"{url}/withdraw", json={"comment": "plan changed"}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["status"] == "withdrawn"
        assert self._status(v["id"]) == "withdrawn"
        rej = client.post(f"{url}/reject", json={"comment": "too late"}, headers=auth_headers)
        assert rej.status_code == 409
        stages = [(e["from_status"], e["to_status"]) for e in query(
            "SELECT from_status, to_status FROM consensus_version_events WHERE version_id = %s ORDER BY id", (v["id"],))]
        assert stages == [(None, "proposed"), ("proposed", "approved"), ("approved", "withdrawn")]

    def test_the_decision_body_is_required(self, client, auth_headers, env):
        v = self._proposed(client, auth_headers, env)
        r = client.post(f"/api/v1/consensus/versions/{v['id']}/approve", headers=auth_headers)
        assert r.status_code == 422
        assert self._status(v["id"]) == "proposed"

    def test_planning_reads_only_the_approved_version(self, client, auth_headers, env):
        from backend.inventory import forecast_adjustment_service as fas
        v = self._proposed(client, auth_headers, env)
        assert fas._published_consensus(env["tid"], env["sid"]) is None
        client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=auth_headers)
        published = fas._published_consensus(env["tid"], env["sid"])
        assert published is not None and published["id"] == v["id"]


# -- forecast value added ------------------------------------------------------------------------------

class TestForecastValueAdded:

    def _evidence(self, env, sku, rows):
        for offset, base, actual in rows:
            execute("""INSERT INTO consensus_evidence (tenant_id, session_id, sku, period, base, actual, dataset_id)
                       VALUES (%s, %s, %s, %s, %s, %s, 'ds1')""",
                    (env["tid"], env["sid"], sku, date.today() + timedelta(days=offset), base, actual))

    def test_before_anything_is_submitted_it_says_so(self, client, auth_headers, env):
        d = client.get(f"/api/v1/sessions/{env['sid']}/consensus/fva", headers=auth_headers).json()["data"]
        assert d["status"] == "no_adjustments" and d["n_submissions"] == 0 and d["evidence"] is None

    def test_with_adjustments_but_no_actuals_yet_it_says_so(self, client, auth_headers, env):
        _submit(client, auth_headers, env["sid"])
        d = client.get(f"/api/v1/sessions/{env['sid']}/consensus/fva", headers=auth_headers).json()["data"]
        assert d["status"] == "no_evidence" and d["n_submissions"] == 1

    def test_it_grades_each_adjustment_against_what_really_sold(self, client, auth_headers, viewer_headers, env):
        _settings(client, auth_headers)
        up = _submit(client, auth_headers, env["sid"], sku="SKU_001", function="sales", start=-10, end=0,
                     bp=5000).json()["data"]            # +50% where reality was +50%: a good bet
        _submit(client, auth_headers, env["sid"], sku="SKU_002", function="finance", start=-10, end=0, bp=0)
        _submit(client, auth_headers, env["sid"], sku="SKU_003", function="sales", start=-10, end=0, bp=1000)
        self._evidence(env, "SKU_001", [(-i, 100.0, 150.0) for i in range(6)])
        self._evidence(env, "SKU_002", [(-i, 100.0, 100.0) for i in range(6)])
        d = client.get(f"/api/v1/sessions/{env['sid']}/consensus/fva", headers=viewer_headers).json()["data"]
        assert d["status"] == "ok" and d["n_submissions"] == 3
        assert (d["n_neutral"], d["n_ungraded"], d["n_graded_submissions"]) == (1, 1, 1)
        assert d["evidence"]["rows"] == 12 and d["evidence"]["dataset_id"] == "ds1"
        fn = {r["function"]: r for r in d["by_function"]}
        assert fn["sales"]["verdict"] == "improved" and fn["sales"]["improvement_pct"] == pytest.approx(100.0)
        assert fn["sales"]["n_points"] == 6 and "finance" not in fn
        assert d["by_user"][0]["user"] == env["admin"] and d["by_user"][0]["name"] == "Test Admin"
        assert d["by_reason"][0]["reason"] == "promotion"
        assert d["by_submission"][0]["submission_id"] == up["id"]
        assert d["by_submission"][0]["submission"]["sku"] == "SKU_001"
        assert d["consensus"] == []

    def test_a_published_consensus_is_graded_too(self, client, auth_headers, env):
        _settings(client, auth_headers)
        _submit(client, auth_headers, env["sid"], sku="SKU_001", start=-10, end=20, bp=5000)
        v = _propose(client, auth_headers, env["sid"]).json()["data"]
        client.post(f"/api/v1/consensus/versions/{v['id']}/approve", json={}, headers=auth_headers)
        self._evidence(env, "SKU_001", [(-i, 100.0, 150.0) for i in range(6)])
        d = client.get(f"/api/v1/sessions/{env['sid']}/consensus/fva", headers=auth_headers).json()["data"]
        assert len(d["consensus"]) == 1
        c = d["consensus"][0]
        assert c["version_id"] == v["id"] and c["status"] == "approved" and c["fva"]["n_points"] == 6
        assert c["fva"]["verdict"] == "improved" and c["decided_by_name"] == "Test Admin"

    def test_another_company_gets_a_404(self, client, make_tenant_user_headers, env):
        other = make_tenant_user_headers(role="admin")
        assert client.get(f"/api/v1/sessions/{env['sid']}/consensus/fva", headers=other).status_code == 404


class TestSurface:

    def test_the_tag_is_internal_so_no_key_reaches_it(self, client):
        from backend.api.public_surface import INTERNAL_TAGS
        assert "consensus" in INTERNAL_TAGS
        paths = {r.path for r in client.app.routes if "consensus" in getattr(r, "path", "")}
        assert {"/api/v1/consensus/settings", "/api/v1/consensus/versions",
                "/api/v1/consensus/versions/{version_id}/approve",
                "/api/v1/sessions/{session_id}/consensus/fva"} <= paths

    def test_unauthenticated_calls_are_refused(self, client, env):
        for path in ("/api/v1/consensus/settings", "/api/v1/consensus/versions",
                     f"/api/v1/sessions/{env['sid']}/consensus/preview"):
            assert client.get(path).status_code in (401, 403)
