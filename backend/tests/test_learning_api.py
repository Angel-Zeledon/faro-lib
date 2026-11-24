"""Employee training (`/learning/*`): attempts are scored by the server, every
role records its own, only an administrator reads the team, and the rows go
with the person and with the tenant.

State is asserted straight from Postgres, not from the response.
"""
import re
from pathlib import Path

import pytest

from backend.db.connection import query, query_one
from backend.learning.catalog import MODULES, TRACKS, needed_to_pass

pytestmark = pytest.mark.integration

URL = "/api/v1/learning"
COPY = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "learningQuiz.ts"


def _rows(user_id):
    return query("SELECT * FROM learning_attempts WHERE user_id = %s ORDER BY created_at", (user_id,))


def _post(client, headers, module="today", picks=(0,) * 8, **extra):
    return client.post(f"{URL}/attempts", json={"module": module, "picks": list(picks), **extra}, headers=headers)


def test_module_keys_match_the_frontend_copy():
    """The backend catalog and QUIZ_ORDER in the copy name the same modules."""
    text = COPY.read_text(encoding="utf-8")
    m = re.search(r"export const QUIZ_ORDER: QuizKey\[\] = \[([^\]]*)\]", text)
    assert m, "QUIZ_ORDER not found in learningQuiz.ts"
    assert tuple(re.findall(r"'(\w+)'", m.group(1))) == MODULES
    for role, track in TRACKS.items():
        assert set(track) <= set(MODULES), role


def test_needed_to_pass_rounds_up():
    assert needed_to_pass(8) == 7
    assert needed_to_pass(10) == 8
    assert needed_to_pass(5) == 4


class TestRecordAttempt:
    def test_viewer_records_their_own_attempt_scored_by_the_server(self, client, viewer_headers, viewer_user):
        picks = [0, 0, 0, 0, 0, 0, 0, 2]          # 7 of 8 right
        r = _post(client, viewer_headers, picks=picks, lang="es", score=8)  # a claimed score is ignored
        assert r.status_code == 200, r.text
        rows = _rows(viewer_user["user"]["id"])
        assert len(rows) == 1
        row = rows[0]
        assert row["tenant_id"] == viewer_user["tenant"]["id"]
        assert row["module"] == "today"
        assert row["picks"] == picks
        assert (row["score"], row["total"], row["passed"], row["lang"]) == (7, 8, True, "es")

    def test_a_failing_score_is_recorded_as_not_passed(self, client, analyst_headers, analyst_user):
        r = _post(client, analyst_headers, module="orders", picks=[0, 1, 0, 2, 0, 0, 1, 0])  # 5 of 8
        assert r.status_code == 200, r.text
        row = _rows(analyst_user["user"]["id"])[0]
        assert (row["score"], row["passed"]) == (5, False)

    @pytest.mark.parametrize("body", [
        {"module": "nope", "picks": [0, 0, 0]},
        {"module": "today", "picks": []},
        {"module": "today", "picks": [0] * 51},
        {"module": "today", "picks": [0, -1, 0]},
    ])
    def test_invalid_bodies_are_refused_and_write_nothing(self, client, analyst_headers, analyst_user, body):
        r = client.post(f"{URL}/attempts", json=body, headers=analyst_headers)
        assert r.status_code == 422
        assert _rows(analyst_user["user"]["id"]) == []

    def test_unauthenticated_is_refused(self, client):
        r = client.post(f"{URL}/attempts", json={"module": "today", "picks": [0]})
        assert r.status_code in (401, 403)


class TestMyProgress:
    def test_track_best_score_and_completion(self, client, viewer_headers, viewer_user):
        # Viewer track: today, forecast, assistant, concepts.
        _post(client, viewer_headers, module="today", picks=[1] * 8)      # 0/8
        _post(client, viewer_headers, module="today", picks=[0] * 8)      # 8/8
        _post(client, viewer_headers, module="forecast", picks=[0] * 8)
        me = client.get(f"{URL}/me", headers=viewer_headers).json()["data"]
        assert me["role"] == "viewer"
        assert me["track"] == list(TRACKS["viewer"])
        assert me["modules"]["today"]["attempts"] == 2
        assert me["modules"]["today"]["best_score"] == 8
        assert sorted(me["passed"]) == ["forecast", "today"]
        assert me["completed_at"] is None
        assert me["company"] == viewer_user["tenant"]["name"]

        _post(client, viewer_headers, module="assistant", picks=[0] * 8)
        _post(client, viewer_headers, module="concepts", picks=[0] * 8)
        me = client.get(f"{URL}/me", headers=viewer_headers).json()["data"]
        last = query_one(
            "SELECT MAX(created_at) AS t FROM learning_attempts WHERE user_id = %s AND passed",
            (viewer_user["user"]["id"],),
        )["t"]
        assert me["completed_at"] == last.isoformat()

    def test_a_module_outside_the_track_does_not_complete_it(self, client, viewer_headers):
        _post(client, viewer_headers, module="team", picks=[0] * 8)
        me = client.get(f"{URL}/me", headers=viewer_headers).json()["data"]
        assert "team" in me["modules"] and me["passed"] == []


class TestTeamProgress:
    def test_admin_reads_every_person_in_their_tenant_only(
        self, client, auth_headers, analyst_headers, analyst_user, viewer_user, make_tenant_user_headers,
    ):
        _post(client, analyst_headers, module="start", picks=[0] * 8)
        other_headers = make_tenant_user_headers("analyst")
        _post(client, other_headers, module="start", picks=[0] * 8)

        r = client.get(f"{URL}/team", headers=auth_headers)
        assert r.status_code == 200, r.text
        rows = {row["user_id"]: row for row in r.json()["data"]}
        assert analyst_user["user"]["id"] in rows and viewer_user["user"]["id"] in rows
        tenant_ids = {query_one("SELECT tenant_id FROM users WHERE id = %s", (uid,))["tenant_id"] for uid in rows}
        assert tenant_ids == {analyst_user["tenant"]["id"]}
        a = rows[analyst_user["user"]["id"]]
        assert a["track"] == list(TRACKS["analyst"])
        assert a["modules"]["start"]["best_score"] == 8
        assert a["passed"] == ["start"]

    @pytest.mark.parametrize("who", ["analyst_headers", "viewer_headers"])
    def test_non_admins_are_refused(self, client, request, who):
        r = client.get(f"{URL}/team", headers=request.getfixturevalue(who))
        assert r.status_code == 403


class TestRowsLeaveWithTheirOwner:
    def test_deleting_the_user_deletes_their_attempts(self, client, analyst_headers, analyst_user):
        from backend.db.connection import execute
        _post(client, analyst_headers)
        uid = analyst_user["user"]["id"]
        assert len(_rows(uid)) == 1
        execute("DELETE FROM users WHERE id = %s", (uid,))
        assert _rows(uid) == []

    def test_tenant_erasure_lists_the_table(self):
        from backend.tenants import data_export
        text = Path(data_export.__file__).read_text(encoding="utf-8")
        assert '"learning_attempts",' in text
        assert ("learning_attempts", "learning_attempts", "*") in data_export._EXPORT_SPECS
