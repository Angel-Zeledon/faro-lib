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
    _forget(addr)


def _forget(addr):
    execute("DELETE FROM learning_codes WHERE email = %s", (addr.lower(),))
    execute("DELETE FROM learning_candidates WHERE email = %s", (addr.lower(),))
    execute("DELETE FROM learning_exam_starts WHERE email_hash = %s", (cert._hash(addr.lower()),))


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
        practice = set()
        for f in [PRACTICE, *sorted((PRACTICE.parent / "learning").rglob("*.ts"))]:
            text = f.read_text(encoding="utf-8")
            # `q:` strings of the practice, scenario and check questions (the
            # first of a language triple included), single or double quoted.
            for m in re.finditer(r"""q: \[?\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""", text):
                practice.add((m[1] or m[2] or "").replace("\\'", "'"))
        assert len(practice) > 200
        exam = {q["q"] for q in json.loads((BANK / "es.json").read_text(encoding="utf-8"))["questions"]}
        assert not practice & exam


def test_the_home_page_states_the_servers_exam_rules():
    """The training home lists the exam's size, time, pass mark and wait; they
    are the server's numbers, written out there, and must not drift."""
    home = (Path(__file__).resolve().parents[2] / "Frontend" / "src" / "components" / "learning"
            / "LearningHome.tsx").read_text(encoding="utf-8")
    m = re.search(r"examVars = \{ size: (\d+), minutes: (\d+), needed: (\d+), hours: (\d+) \}", home)
    assert m, "examVars not found in LearningHome.tsx"
    from backend.learning.catalog import needed_to_pass
    assert tuple(int(x) for x in m.groups()) == (
        cert.EXAM_SIZE, cert.EXAM_MINUTES, needed_to_pass(cert.EXAM_SIZE), cert.RETAKE_HOURS)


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
        # Asking for a code proves nothing: no candidate yet, the name waits on the code.
        assert query_one("SELECT 1 AS x FROM learning_candidates WHERE email = %s", (email,)) is None
        assert query_one("SELECT full_name FROM learning_codes WHERE email = %s", (email,))["full_name"] == "Ana"
        wrong = "000000" if mail[email] != "000000" else "111111"
        r = client.post(f"{URL}/certification/verify", json={"email": email, "code": wrong})
        assert r.status_code == 400
        assert query_one("SELECT attempts FROM learning_codes WHERE email = %s", (email,))["attempts"] == 1
        r = client.post(f"{URL}/certification/verify", json={"email": email, "code": mail[email]})
        assert r.status_code == 200
        cand = query_one("SELECT * FROM learning_candidates WHERE email = %s", (email,))
        assert cand["verified_at"] and cand["full_name"] == "Ana"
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
        # The holder's email is on the certificate (owner's request, 2026-11-22).
        assert pub["full_name"] == "Ana Pérez" and pub["score"] == 29 and pub["email"] == email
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
        # Closed with what was saved in time (nothing): a result, not a limbo.
        row = _exam_row(exam_id)
        assert row["submitted_at"] is not None and (row["score"], row["passed"]) == (0, False)
        assert client.post(f"{URL}/certification/exams", json={}, headers=h).status_code == 429
        # After the wait, a new draw.
        execute("UPDATE learning_exam_starts SET started_at = NOW() - INTERVAL '25 hours' WHERE email_hash = %s",
                (cert._hash(email),))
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


class TestHardening:
    """The holes the 2026-11-22 security review found, closed."""

    def test_asking_for_a_code_cannot_rename_someone_else(self, client, mail, email):
        h = _sign_in(client, mail, email, name="Ana Pérez")
        client.post(f"{URL}/certification/code", json={"email": email, "full_name": "Someone Else"})
        assert query_one("SELECT full_name FROM learning_candidates WHERE email = %s", (email,))["full_name"] == "Ana Pérez"
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": _right_answers(exam_id)}, headers=h)
        assert query_one("SELECT full_name FROM learning_certificates WHERE exam_id = %s",
                         (exam_id,))["full_name"] == "Ana Pérez"

    def test_erasing_yourself_does_not_reset_the_wait(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": [None] * cert.EXAM_SIZE}, headers=h)
        assert client.delete(f"{URL}/certification/me", headers=h).status_code == 200
        h2 = _sign_in(client, mail, email)
        r = client.post(f"{URL}/certification/exams", json={}, headers=h2)
        assert r.status_code == 429
        cand = query_one("SELECT id FROM learning_candidates WHERE email = %s", (email,))
        assert query("SELECT id FROM learning_exams WHERE candidate_id = %s", (cand["id"],)) == []
        # The kept trace is a hash, never the address.
        assert query_one("SELECT 1 AS x FROM learning_exam_starts WHERE email_hash = %s", (email,)) is None

    def test_racing_starts_draw_one_exam(self, client, mail, email):
        import threading
        _sign_in(client, mail, email)
        cand = query_one("SELECT * FROM learning_candidates WHERE email = %s", (email,))
        results, errors = [], []

        def go():
            try:
                results.append(cert.start_exam(cand, "es")["id"])
            except Exception as exc:  # noqa: BLE001 - collected and asserted below
                errors.append(exc)
        threads = [threading.Thread(target=go) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        rows = query("SELECT id FROM learning_exams WHERE candidate_id = %s", (cand["id"],))
        assert len(rows) == 1
        assert set(results) <= {rows[0]["id"]}
        assert all(getattr(e, "code", None) == "learning_retake_wait" for e in errors)

    def test_saved_answers_are_graded_when_the_time_runs_out(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        right = _right_answers(exam_id)
        r = client.put(f"{URL}/certification/exams/{exam_id}/answers", json={"answers": right}, headers=h)
        assert r.status_code == 200
        assert _exam_row(exam_id)["answers"] == right
        # The tab closes, the time runs out, the candidate comes back.
        execute("UPDATE learning_exams SET expires_at = NOW() - INTERVAL '5 minutes' WHERE id = %s", (exam_id,))
        st = client.get(f"{URL}/certification/me", headers=h).json()["data"]
        assert st["open_exam"] is None and st["last_result"]["passed"] is True
        assert st["certificate"] and st["certificate"]["score"] == cert.EXAM_SIZE
        row = _exam_row(exam_id)
        assert row["submitted_at"] == row["expires_at"]

    def test_saving_answers_validates_them(self, client, mail, email):
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        r = client.put(f"{URL}/certification/exams/{exam_id}/answers",
                       json={"answers": [7] * cert.EXAM_SIZE}, headers=h)
        assert r.status_code == 422
        assert _exam_row(exam_id)["answers"] is None

    def test_one_certificate_per_candidate_in_the_database(self, client, mail, email):
        import psycopg2
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": _right_answers(exam_id)}, headers=h)
        cand = query_one("SELECT * FROM learning_candidates WHERE email = %s", (email,))
        with pytest.raises(psycopg2.Error):
            execute("""INSERT INTO learning_certificates (id, candidate_id, exam_id, full_name, score, total)
                       VALUES ('SAI-TEST-DUPE', %s, 'x', 'x', 30, 30)""", (cand["id"],))
        assert len(query("SELECT id FROM learning_certificates WHERE candidate_id = %s", (cand["id"],))) == 1

    def test_invisible_characters_never_reach_a_certificate(self):
        assert cert.clean_name("  Ana" + chr(0x202E) + "  Pérez" + chr(0x200B) + chr(0) + " ") == "Ana Pérez"

    def test_a_new_session_ends_the_old_one(self, client, mail, email):
        h1 = _sign_in(client, mail, email)
        h2 = _sign_in(client, mail, email)
        assert client.get(f"{URL}/certification/me", headers=h1).status_code == 401
        assert client.get(f"{URL}/certification/me", headers=h2).status_code == 200

    def test_code_mail_has_a_global_ceiling(self, client, mail, monkeypatch):
        from backend.api.v1 import learning as routes
        from backend.config import settings
        monkeypatch.setattr(routes, "CODE_GLOBAL_PER_HOUR", 2)
        monkeypatch.setattr(settings, "testing_mode", False)
        execute("DELETE FROM auth_rate_events WHERE key LIKE 'learning-code%%'")
        addrs = [f"ceil-{uuid4().hex[:8]}@pytest.example.com" for _ in range(3)]
        try:
            codes = [client.post(f"{URL}/certification/code", json={"email": a, "full_name": "Ana"},
                                 headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code
                     for i, a in enumerate(addrs)]
            assert codes == [200, 200, 429]
            assert query_one("SELECT 1 AS x FROM learning_codes WHERE email = %s", (addrs[2],)) is None
        finally:
            execute("DELETE FROM auth_rate_events WHERE key LIKE 'learning-code%%'")
            for a in addrs:
                _forget(a)

    def test_team_view_ignores_unverified_addresses(self, client, mail, auth_headers, test_tenant):
        from backend.users import service as user_svc
        addr = f"unverified-{uuid4().hex[:8]}@pytest.example.com"
        user = user_svc.create_user(tenant_id=test_tenant["id"], email=addr, password="TestPass123!",
                                    role="viewer", full_name="Unverified")
        try:
            h = _sign_in(client, mail, addr)
            exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
            client.post(f"{URL}/certification/exams/{exam_id}/submit",
                        json={"answers": _right_answers(exam_id)}, headers=h)
            rows = {r["user_id"]: r for r in client.get(f"{URL}/team", headers=auth_headers).json()["data"]}
            assert rows[user["id"]]["certificate"] is None
        finally:
            _forget(addr)


class TestCertificateDelivery:
    """The PDF download and the "you passed" mail (owner's request, 2026-11-22)."""

    def _pass(self, client, mail, email, monkeypatch, sent):
        from backend.notifications import email as m
        monkeypatch.setattr(m, "_send", lambda to, subject, html, attachment=None, tenant_id=None:
                            sent.append({"to": to, "subject": subject, "html": html, "attachment": attachment}))
        h = _sign_in(client, mail, email, name="Ana Pérez")
        exam_id = client.post(f"{URL}/certification/exams", json={"lang": "es"}, headers=h).json()["data"]["id"]
        client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": _right_answers(exam_id)}, headers=h)
        return query_one("SELECT * FROM learning_certificates WHERE exam_id = %s", (exam_id,)), h

    def test_passing_mails_the_certificate_with_its_pdf(self, client, mail, email, monkeypatch):
        sent = []
        c, _ = self._pass(client, mail, email, monkeypatch, sent)
        assert c is not None
        assert len(sent) == 1
        msg = sent[0]
        assert msg["to"] == email
        assert c["id"] in msg["html"] and f"/capacitacion/certificado/{c['id']}" in msg["html"]
        att = msg["attachment"]
        assert att["filename"] == f"certificado-stockai-{c['id']}.pdf"
        assert att["content_bytes"].startswith(b"%PDF")

    def test_a_failing_mail_never_takes_the_certificate_away(self, client, mail, email, monkeypatch):
        from backend.notifications import email as m

        def boom(*a, **k):
            raise RuntimeError("smtp down")
        monkeypatch.setattr(m, "_send", boom)
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        r = client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": _right_answers(exam_id)}, headers=h)
        assert r.status_code == 200 and r.json()["data"]["certificate"]
        assert query_one("SELECT 1 AS x FROM learning_certificates WHERE exam_id = %s", (exam_id,))

    def test_failing_the_exam_mails_nothing(self, client, mail, email, monkeypatch):
        from backend.notifications import email as m
        sent = []
        monkeypatch.setattr(m, "_send", lambda *a, **k: sent.append(a))
        h = _sign_in(client, mail, email)
        exam_id = client.post(f"{URL}/certification/exams", json={}, headers=h).json()["data"]["id"]
        client.post(f"{URL}/certification/exams/{exam_id}/submit", json={"answers": [None] * cert.EXAM_SIZE}, headers=h)
        assert sent == []

    def test_the_pdf_downloads_publicly(self, client, mail, email, monkeypatch):
        c, _ = self._pass(client, mail, email, monkeypatch, [])
        r = client.get(f"{URL}/certificates/{c['id']}/pdf")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/pdf"
        assert f"certificado-stockai-{c['id']}.pdf" in r.headers["content-disposition"]
        assert r.content.startswith(b"%PDF")
        assert client.get(f"{URL}/certificates/SAI-ZZZZ-9999/pdf").status_code == 404

