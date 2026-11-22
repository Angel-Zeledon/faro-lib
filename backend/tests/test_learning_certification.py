"""The public certification exam (`/learning/certification/*`, `/learning/certificates/*`).

State is asserted straight from Postgres. The walls: the browser never gets the
answer key, the server scores, an exam is spent when started, the clock is
enforced, a certificate is publicly verifiable and goes when its owner erases.
"""
import json
import re
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.learning import certification as cert
from backend.learning.catalog import MODULES

pytestmark = pytest.mark.integration

URL = "/api/v1/learning"
BANK = Path(cert.__file__).resolve().parent / "exam"
PRACTICE = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "learningQuiz.ts"


@pytest.fixture
def mail(monkeypatch):
    """Email 'configured', and the code captured instead of mailed."""
    sent = {}
    from backend.notifications import email as m
    monkeypatch.setattr(m, "is_configured", lambda tenant_id=None: True)

    def fake_send(to, code, lang="es"):
        sent[to] = code
        return True
    monkeypatch.setattr(m, "send_learning_code", fake_send)
    return sent


@pytest.fixture
def email():
    addr = f"cand-{uuid4().hex[:10]}@pytest.example.com"
    yield addr
    execute("DELETE FROM learning_codes WHERE email = %s", (addr,))
    execute("DELETE FROM learning_candidates WHERE email = %s", (addr,))


def _sign_in(client, mail, email, name="Ana Pérez"):
    r = client.post(f"{URL}/certification/code", json={"email": email, "full_name": name, "lang": "es"})
    assert r.status_code == 200, r.text
    r = client.post(f"{URL}/certification/verify", json={"email": email, "code": mail[email]})
    assert r.status_code == 200, r.text
    return {"X-Learning-Token": r.json()["data"]["token"]}


def _exam_row(exam_id):
    return query_one("SELECT * FROM learning_exams WHERE id = %s", (exam_id,))


def _right_answers(exam_id):
    return [item["order"].index(0) for item in _exam_row(exam_id)["questions"]]


class TestBank:
    def test_three_languages_have_the_same_questions(self):
        ids = {}
        for lang in ("es", "en", "pt"):
            data = json.loads((BANK / f"{lang}.json").read_text(encoding="utf-8"))
            ids[lang] = [(q["id"], q["module"], len(q["options"])) for q in data["questions"]]
        assert ids["es"] == ids["en"] == ids["pt"]
        assert {m for _, m, _ in ids["es"]} == set(MODULES)
        assert all(n == 4 for _, _, n in ids["es"])
        assert len({i for i, _, _ in ids["es"]}) == len(ids["es"])

    def test_no_exam_question_is_a_practice_question(self):
        """Practice answers ship to the browser; an exam question copied from
        them would come with its key."""
        practice = set(re.findall(r"^\s*q: '([^']+)'", PRACTICE.read_text(encoding="utf-8"), re.M))
        assert len(practice) > 40
        exam = {q["q"] for q in json.loads((BANK / "es.json").read_text(encoding="utf-8"))["questions"]}
        assert not practice & exam


class TestCode:
    def test_no_mail_transport_refuses_out_loud_and_writes_nothing(self, client, monkeypatch, email):
        from backend.notifications import email as m
        monkeypatch.setattr(m, "is_configured", lambda tenant_id=None: False)
        r = client.post(f"{URL}/certification/code", json={"email": email, "full_name": "Ana"})
        assert r.status_code == 503
        assert r.json()["error_code"] == "learning_email_unavailable"
        assert query_one("SELECT 1 AS x FROM learning_candidates WHERE email = %s", (email,)) is None

    @pytest.mark.parametrize("body", [{"email": "not-an-email", "full_name": "Ana"},
                                      {"email": "a@b.co", "full_name": " "}])
    def test_bad_input_is_refused(self, client, mail, body):
        r = client.post(f"{URL}/certification/code", json=body)
        assert r.status_code == 422
        assert query_one("SELECT 1 AS x FROM learning_candidates WHERE email = %s", (body["email"],)) is None

    def test_wrong_code_counts_and_right_code_verifies(self, client, mail, email):
        client.post(f"{URL}/certification/code", json={"email": email.upper(), "full_name": "Ana"})
        cand = query_one("SELECT * FROM learning_candidates WHERE email = %s", (email,))
        assert cand and cand["verified_at"] is None          # stored lower-case
        wrong = "000000" if mail[email] != "000000" else "111111"
        r = client.post(f"{URL}/certification/verify", json={"email": email, "code": wrong})
        assert r.status_code == 400
        assert query_one("SELECT attempts FROM learning_codes WHERE email = %s", (email,))["attempts"] == 1
        r = client.post(f"{URL}/certification/verify", json={"email": email, "code": mail[email]})
        assert r.status_code == 200
        assert query_one("SELECT verified_at FROM learning_candidates WHERE email = %s", (email,))["verified_at"]
        assert query_one("SELECT used FROM learning_codes WHERE email = %s", (email,))["used"] is True
        # A used code does not open a second session.
        r = client.post(f"{URL}/certification/verify", json={"email": email, "code": mail[email]})
        assert r.status_code == 400

    def test_routes_need_the_session_token(self, client):
        assert client.get(f"{URL}/certification/me").status_code == 401
        assert client.post(f"{URL}/certification/exams", json={}).status_code == 401
        assert client.get(f"{URL}/certification/me", headers={"X-Learning-Token": "nope"}).status_code == 401


class TestExam:
    def test_start_draws_from_every_module_and_sends_no_key(self, client, mail, email):
        h = _sign_in(client, mail, email)
        r = client.post(f"{URL}/certification/exams", json={"lang": "es"}, headers=h)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert len(data["questions"]) == cert.EXAM_SIZE
        assert set(data["questions"][0]) == {"q", "options"}
        row = _exam_row(data["id"])
        bank = cert.bank("es")
        modules = [bank[i["id"]]["module"] for i in row["questions"]]
        assert all(modules.count(m) >= cert.PER_MODULE for m in MODULES)
        assert len({i["id"] for i in row["questions"]}) == cert.EXAM_SIZE
        # The options arrive in the stored shuffled order.
        first = row["questions"][0]
        assert data["questions"][0]["options"] == [bank[first["id"]]["options"][k] for k in first["order"]]

    def test_starting_again_resumes_the_open_exam(self, client, mail, email):
        h = _sign_in(client, mail, email)
        a = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        b = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        assert a == b
        cand = query_one("SELECT id FROM learning_candidates WHERE email = %s", (email,))
        assert len(query("SELECT id FROM learning_exams WHERE candidate_id = %s", (cand["id"],))) == 1

    def test_passing_issues_a_verifiable_certificate(self, client, mail, email):
        h = _sign_in(client, mail, email, name="Ana Pérez")
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        answers = _right_answers(exam_id)
        answers[0] = (answers[0] + 1) % 4                       # 29 of 30
        r = client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": answers}, headers=h)
        assert r.status_code == 200, r.text
        res = r.json()["data"]
        assert (res["score"], res["passed"]) == (29, True)
        row = _exam_row(exam_id)
        assert (row["score"], row["passed"]) == (29, True) and row["submitted_at"]
        c = query_one("SELECT * FROM learning_certificates WHERE exam_id = %s", (exam_id,))
        assert c and c["full_name"] == "Ana Pérez" and re.fullmatch(r"SAI-[A-Z2-9]{4}-[A-Z2-9]{4}", c["id"])
        pub = client.get(f"{URL}/certificates/{c['id'].lower()}").json()["data"]
        assert pub["full_name"] == "Ana Pérez" and pub["score"] == 29 and "email" not in pub
        # Certified: no second exam.
        r = client.post(f"{URL}/certification/exams", json={}, headers=h)
        assert r.status_code == 409
        assert len(query("SELECT id FROM learning_exams WHERE candidate_id = %s", (c["candidate_id"],))) == 1

    def test_failing_issues_nothing_and_waits_before_a_retake(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        answers = [None] * cert.EXAM_SIZE
        r = client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": answers}, headers=h)
        assert r.status_code == 200
        assert r.json()["data"]["passed"] is False and r.json()["data"]["score"] == 0
        assert query_one("SELECT 1 AS x FROM learning_certificates WHERE exam_id = %s", (exam_id,)) is None
        r = client.post(f"{URL}/certification/exams", json={}, headers=h)
        assert r.status_code == 429
        cand = query_one("SELECT id FROM learning_candidates WHERE email = %s", (email,))
        assert len(query("SELECT id FROM learning_exams WHERE candidate_id = %s", (cand["id"],))) == 1
        # A second submit of the same exam is refused and changes nothing.
        r = client.post(f"{URL}/certification/exams/{exam_id}/submit",
                        json={"answers": _right_answers(exam_id)}, headers=h)
        assert r.status_code == 409
        assert _exam_row(exam_id)["score"] == 0

    def test_an_abandoned_exam_still_spends_the_attempt(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        execute("UPDATE learning_exams SET expires_at = NOW() - INTERVAL '5 minutes' WHERE id = %s", (exam_id,))
        r = client.post(f"{URL}/certification/exams/{exam_id}/submit",
                        json={"answers": _right_answers(exam_id)}, headers=h)
        assert r.status_code == 409                               # the clock ran out
        assert _exam_row(exam_id)["submitted_at"] is None
        assert client.post(f"{URL}/certification/exams", json={}, headers=h).status_code == 429
        # After the wait, a new draw.
        execute("UPDATE learning_exams SET started_at = NOW() - INTERVAL '25 hours' WHERE id = %s", (exam_id,))
        r = client.post(f"{URL}/certification/exams", json={}, headers=h)
        assert r.status_code == 200 and r.json()["data"]["id"] != exam_id

    def test_wrong_number_of_answers_is_refused(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        r = client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": [0]}, headers=h)
        assert r.status_code == 422
        assert _exam_row(exam_id)["submitted_at"] is None

    def test_another_candidates_exam_is_not_found(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        other = f"other-{uuid4().hex[:8]}@pytest.example.com"
        try:
            h2 = _sign_in(client, mail, other)
            r = client.post(f"{URL}/certification/exams/{exam_id}/submit",
                            json={"answers": _right_answers(exam_id)}, headers=h2)
            assert r.status_code == 404
            assert _exam_row(exam_id)["submitted_at"] is None
        finally:
            execute("DELETE FROM learning_candidates WHERE email = %s", (other,))
            execute("DELETE FROM learning_codes WHERE email = %s", (other,))


class TestEraseAndCompanies:
    def test_erasing_removes_everything_and_the_certificate_stops_verifying(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": _right_answers(exam_id)}, headers=h)
        code = query_one("SELECT id FROM learning_certificates WHERE exam_id = %s", (exam_id,))["id"]
        assert client.delete(f"{URL}/certification/me", headers=h).status_code == 200
        assert query_one("SELECT 1 AS x FROM learning_candidates WHERE email = %s", (email,)) is None
        assert query_one("SELECT 1 AS x FROM learning_exams WHERE id = %s", (exam_id,)) is None
        assert query_one("SELECT 1 AS x FROM learning_codes WHERE email = %s", (email,)) is None
        assert client.get(f"{URL}/certificates/{code}").status_code == 404
        assert client.get(f"{URL}/certification/me", headers=h).status_code == 401

    def test_admin_sees_a_certificate_earned_with_an_employees_email(
        self, client, mail, auth_headers, analyst_user,
    ):
        addr = analyst_user["email"]
        try:
            h = _sign_in(client, mail, addr, name="Test Analyst")
            exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
            client.post(f"{URL}/certification/exams/{exam_id}/submit",
                        json={"answers": _right_answers(exam_id)}, headers=h)
            rows = {r["user_id"]: r for r in client.get(f"{URL}/team", headers=auth_headers).json()["data"]}
            c = rows[analyst_user["user"]["id"]]["certificate"]
            assert c and c["code"] == query_one(
                "SELECT id FROM learning_certificates WHERE exam_id = %s", (exam_id,))["id"]
        finally:
            execute("DELETE FROM learning_candidates WHERE email = %s", (addr.lower(),))
            execute("DELETE FROM learning_codes WHERE email = %s", (addr.lower(),))
