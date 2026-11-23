"""The public certification exam (learning.stockai.es).

Anyone may certify: they prove an email with a 6-digit code, take a 30-question
exam drawn from the bank in `exam/<lang>.json`, and with 80 % right get a
certificate whose code anyone can verify.

What keeps the certificate honest:
- the bank lives on the server; the browser receives each question with its
  options already shuffled and never learns which one is right, not even after
  submitting (the result says how many were right per module, not which);
- the draw is random per exam (two per module, the rest from anywhere), so two exams differ;
- one exam per RETAKE_HOURS per EMAIL: the start is reserved atomically in
  `learning_exam_starts` (keyed by a hash of the email, outside the
  candidate's cascade), so erasing yourself, racing two starts or abandoning
  an exam does not buy a fresh draw;
- the name on a certificate is applied only after the email's code is right;
- an exam has a time limit. Answers are saved on the server as the candidate
  goes (`save_answers`); an exam left open past its time is graded with what
  was saved, so a closed tab or a dropped connection never loses the work.
It is still an online, unproctored exam, and the certificate says what it is:
"passed the StockAI user exam", not a proctored qualification.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import random
import re
import secrets
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from backend.config import OTP_EXPIRE_MINUTES, settings
from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.learning.catalog import MODULES, needed_to_pass

EXAM_SIZE = 30
PER_MODULE = 2                 # 11 modules x 2 = 22, plus 8 drawn from the rest
EXAM_MINUTES = 60
RETAKE_HOURS = 24
TOKEN_HOURS = 12
CODE_MAX_ATTEMPTS = 5
# A submit in flight when the clock ran out is still accepted for this long.
GRACE = timedelta(minutes=1)
LANGS = ("es", "en", "pt")

log = logging.getLogger(__name__)

_BANK_DIR = Path(__file__).resolve().parent / "exam"
_CERT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(value: str) -> str:
    return hmac.new(settings.secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def clean_name(name: str) -> str:
    """The name as it may be printed: no control, format (bidi, zero-width)
    or surrogate characters, single spaces."""
    kept = "".join(ch for ch in (name or "") if unicodedata.category(ch)[0] != "C")
    return re.sub(r"\s+", " ", kept).strip()


@lru_cache(maxsize=None)
def bank(lang: str) -> dict[str, dict]:
    """The questions of one language, by id, in file order."""
    path = _BANK_DIR / f"{lang}.json"
    if not path.exists():
        path = _BANK_DIR / "es.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {q["id"]: q for q in data["questions"]}


def _lang(lang: str | None) -> str:
    return lang if lang in LANGS else "es"


def _iso(v):
    return v.isoformat() if v else None


# ── Codes and sessions ───────────────────────────────────────────────────────

def issue_code(email: str, full_name: str, lang: str | None) -> str:
    """A fresh code for `email`. The name rides on the code and reaches the
    candidate only once the code is right: asking for a code proves nothing."""
    email = normalize_email(email)
    code = f"{random.SystemRandom().randint(0, 999999):06d}"
    execute("DELETE FROM learning_codes WHERE email = %s AND used = FALSE", (email,))
    execute(
        """INSERT INTO learning_codes (id, email, code_hash, expires_at, full_name, lang)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (str(uuid.uuid4()), email, _hash(code), _now() + timedelta(minutes=OTP_EXPIRE_MINUTES),
         clean_name(full_name), _lang(lang)),
    )
    return code


def verify_code(email: str, code: str) -> str:
    """Burn a right code, create or rename the candidate, return a session token.
    Earlier tokens of the candidate stop working: one live session per email."""
    email = normalize_email(email)
    row = query_one(
        """SELECT id, code_hash, full_name, lang FROM learning_codes
            WHERE email = %s AND used = FALSE AND expires_at > NOW() AND attempts < %s
            ORDER BY created_at DESC LIMIT 1""",
        (email, CODE_MAX_ATTEMPTS),
    )
    if not row or not hmac.compare_digest(row["code_hash"], _hash((code or "").strip())):
        if row:
            execute("UPDATE learning_codes SET attempts = attempts + 1 WHERE id = %s", (row["id"],))
        raise AppError("learning_code_invalid", "Invalid or expired code.", status_code=400)
    execute("UPDATE learning_codes SET used = TRUE WHERE id = %s", (row["id"],))
    cand = query_one(
        """INSERT INTO learning_candidates (id, email, full_name, lang, verified_at)
           VALUES (%s, %s, %s, %s, NOW())
           ON CONFLICT (email) DO UPDATE
              SET full_name = COALESCE(NULLIF(EXCLUDED.full_name, ''), learning_candidates.full_name),
                  lang = EXCLUDED.lang,
                  verified_at = COALESCE(learning_candidates.verified_at, NOW())
           RETURNING id""",
        (str(uuid.uuid4()), email, row["full_name"] or "", _lang(row["lang"])),
    )
    execute("DELETE FROM learning_tokens WHERE candidate_id = %s OR expires_at < NOW()", (cand["id"],))
    token = secrets.token_urlsafe(32)
    execute(
        "INSERT INTO learning_tokens (token_hash, candidate_id, expires_at) VALUES (%s, %s, %s)",
        (_hash(token), cand["id"], _now() + timedelta(hours=TOKEN_HOURS)),
    )
    return token


def candidate_for_token(token: str | None) -> dict:
    if not token:
        raise AppError("learning_session_required", "Sign in with your email code first.", status_code=401)
    row = query_one(
        """SELECT c.* FROM learning_tokens t JOIN learning_candidates c ON c.id = t.candidate_id
            WHERE t.token_hash = %s AND t.expires_at > NOW()""",
        (_hash(token),),
    )
    if not row:
        raise AppError("learning_session_required", "Sign in with your email code first.", status_code=401)
    return row


# ── The exam ─────────────────────────────────────────────────────────────────

def _draw(lang: str) -> list[dict]:
    rng = random.SystemRandom()
    by_module: dict[str, list[str]] = {}
    for qid, q in bank(lang).items():
        by_module.setdefault(q["module"], []).append(qid)
    picked: list[str] = []
    for m in MODULES:
        ids = by_module.get(m, [])
        picked += rng.sample(ids, min(PER_MODULE, len(ids)))
    rest = [qid for qid in bank(lang) if qid not in picked]
    picked += rng.sample(rest, min(EXAM_SIZE - len(picked), len(rest)))
    rng.shuffle(picked)
    out = []
    for qid in picked:
        order = list(range(len(bank(lang)[qid]["options"])))
        rng.shuffle(order)
        out.append({"id": qid, "order": order})
    return out


def _public_exam(exam: dict) -> dict:
    """What the browser gets: text and options in the shown order, no key, the
    answers saved so far and the server's clock (the page counts down against
    it, not against a browser clock that may be wrong)."""
    b = bank(exam["lang"])
    saved = exam.get("answers")
    return {
        "id": exam["id"],
        "expires_at": _iso(exam["expires_at"]),
        "server_now": _iso(_now()),
        "answers": saved if isinstance(saved, list) and len(saved) == len(exam["questions"]) else None,
        "questions": [{"q": b[item["id"]]["q"], "options": [b[item["id"]]["options"][i] for i in item["order"]]}
                      for item in exam["questions"]],
    }


def certificate_of(candidate_id: str) -> dict | None:
    return query_one("SELECT * FROM learning_certificates WHERE candidate_id = %s", (candidate_id,))


def _cert_public(c: dict | None, email: str | None) -> dict | None:
    """A certificate as anyone holding its code sees it. The owner asked for the
    holder's email on it (2026-11-22): it identifies who certified."""
    if not c:
        return None
    return {"code": c["id"], "full_name": c["full_name"], "email": email, "issued_at": _iso(c["issued_at"]),
            "score": c["score"], "total": c["total"], "lang": c.get("lang") or "es"}


def learning_origin() -> str:
    return (settings.learning_url or settings.frontend_url or "").rstrip("/")


def verify_url(code: str) -> str:
    return f"{learning_origin()}/capacitacion/certificado/{code}"


def certificate_pdf(code: str) -> tuple[bytes, str]:
    """The certificate as a PDF, and its file name."""
    from backend.learning.certificate_pdf import render_certificate_pdf
    pub = public_certificate(code)
    pdf = render_certificate_pdf(pub, pub["email"] or "", pub["lang"], verify_url(pub["code"]))
    return pdf, f"certificado-stockai-{pub['code']}.pdf"


def _mail_certificate(candidate: dict, cert: dict, lang: str) -> None:
    """The "you passed" mail with the PDF. Never fails the exam: the certificate
    exists and is on screen whatever the mail does; a failure is logged."""
    try:
        from backend.learning.certificate_pdf import render_certificate_pdf
        from backend.notifications.email import send_learning_certificate
        pub = _cert_public(cert, candidate["email"])
        url = verify_url(pub["code"])
        pdf = render_certificate_pdf(pub, candidate["email"], lang, url)
        if not send_learning_certificate(candidate["email"], pub, url, pdf, lang):
            log.error("certificate %s issued but its mail was not sent", pub["code"])
    except Exception:  # noqa: BLE001 - the mail is a courtesy; the certificate stands
        log.exception("certificate mail failed for candidate %s", candidate["id"])


def _new_cert_code() -> str:
    rng = secrets.SystemRandom()
    body = "".join(rng.choice(_CERT_ALPHABET) for _ in range(8))
    return f"SAI-{body[:4]}-{body[4:]}"


def _issue_certificate(candidate: dict, exam: dict, score: int, total: int) -> dict | None:
    """One certificate per candidate (unique index). A code collision draws
    another code; a certificate already there is returned as it is."""
    for _ in range(8):
        execute(
            """INSERT INTO learning_certificates (id, candidate_id, exam_id, full_name, score, total, lang)
               VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (_new_cert_code(), candidate["id"], exam["id"], candidate["full_name"], score, total, exam["lang"]),
        )
        cert = certificate_of(candidate["id"])
        if cert:
            return cert
    raise AppError("learning_certificate_failed", "The certificate could not be issued.", status_code=500)


def _grade(candidate: dict, exam: dict, answers: list[int | None], *, closing_late: bool) -> dict:
    """Score `answers`, close the exam once (a racing close loses), issue the
    certificate on a pass. `closing_late` closes an exam whose time ran out
    with what was saved."""
    items = exam["questions"]
    b = bank(exam["lang"])
    by_module: dict[str, dict[str, int]] = {}
    score = 0
    for item, pos in zip(items, answers):
        cell = by_module.setdefault(b[item["id"]]["module"], {"right": 0, "total": 0})
        cell["total"] += 1
        if isinstance(pos, int) and 0 <= pos < len(item["order"]) and item["order"][pos] == 0:
            score += 1
            cell["right"] += 1
    total = len(items)
    passed = score >= needed_to_pass(total)
    closed = query_one(
        """UPDATE learning_exams SET submitted_at = %s, answers = %s::jsonb, score = %s, passed = %s
            WHERE id = %s AND submitted_at IS NULL RETURNING id""",
        (exam["expires_at"] if closing_late else _now(), json.dumps(answers), score, passed, exam["id"]),
    )
    if not closed:
        raise AppError("learning_exam_submitted", "That exam was already submitted.", status_code=409)
    cert = _issue_certificate(candidate, exam, score, total) if passed and not certificate_of(candidate["id"]) else None
    if cert:
        _mail_certificate(candidate, cert, exam["lang"])
    return {"score": score, "total": total, "needed": needed_to_pass(total), "passed": passed,
            "by_module": by_module,
            "certificate": _cert_public(cert or (certificate_of(candidate["id"]) if passed else None), candidate["email"]),
            "next_attempt_at": None if passed else _iso(exam["started_at"] + timedelta(hours=RETAKE_HOURS))}


def _close_expired(candidate: dict) -> None:
    """Grade, with what was saved, every exam of the candidate whose time (and
    grace) ran out unsubmitted."""
    for exam in query(
        """SELECT * FROM learning_exams
            WHERE candidate_id = %s AND submitted_at IS NULL AND expires_at < %s""",
        (candidate["id"], _now() - GRACE),
    ):
        saved = exam["answers"] if isinstance(exam["answers"], list) else []
        answers = (saved + [None] * len(exam["questions"]))[: len(exam["questions"])]
        try:
            _grade(candidate, exam, answers, closing_late=True)
        except AppError:
            pass   # closed by a racing request in the meantime: nothing to do


def _next_attempt_at(candidate: dict) -> str | None:
    row = query_one("SELECT started_at FROM learning_exam_starts WHERE email_hash = %s",
                    (_hash(candidate["email"]),))
    if row and row["started_at"] + timedelta(hours=RETAKE_HOURS) > _now():
        return _iso(row["started_at"] + timedelta(hours=RETAKE_HOURS))
    return None


def status(candidate: dict) -> dict:
    """The candidate's state: open exam, last result, when they may start again."""
    _close_expired(candidate)
    cert = certificate_of(candidate["id"])
    last = query_one(
        "SELECT * FROM learning_exams WHERE candidate_id = %s ORDER BY started_at DESC LIMIT 1",
        (candidate["id"],),
    )
    open_exam = _public_exam(last) if last and last["submitted_at"] is None else None
    last_result = None
    if last and last["submitted_at"] is not None:
        last_result = {"score": last["score"], "total": last["total"], "passed": last["passed"],
                       "submitted_at": _iso(last["submitted_at"])}
    return {
        "email": candidate["email"],
        "full_name": candidate["full_name"],
        "certificate": _cert_public(cert, candidate["email"]),
        "open_exam": open_exam,
        "last_result": last_result,
        "next_attempt_at": None if (cert or open_exam) else _next_attempt_at(candidate),
        "exam": {"size": EXAM_SIZE, "minutes": EXAM_MINUTES, "needed": needed_to_pass(EXAM_SIZE),
                 "retake_hours": RETAKE_HOURS},
    }


def start_exam(candidate: dict, lang: str | None) -> dict:
    st = status(candidate)
    if st["certificate"]:
        raise AppError("learning_already_certified", "You are already certified.", status_code=409,
                       params={"code": st["certificate"]["code"]})
    if st["open_exam"]:
        return st["open_exam"]
    # Reserve the attempt: one row per email, replaced only once the wait is
    # over. Two racing starts: one gets the row, the other gets nothing back.
    reserved = query_one(
        """INSERT INTO learning_exam_starts (email_hash, started_at) VALUES (%s, NOW())
           ON CONFLICT (email_hash) DO UPDATE SET started_at = EXCLUDED.started_at
              WHERE learning_exam_starts.started_at < NOW() - make_interval(hours => %s)
           RETURNING started_at""",
        (_hash(candidate["email"]), RETAKE_HOURS),
    )
    if not reserved:
        again = status(candidate)
        if again["open_exam"]:
            return again["open_exam"]
        raise AppError("learning_retake_wait", "You can take the exam again later.", status_code=429,
                       params={"next_attempt_at": again["next_attempt_at"]})
    lang = _lang(lang or candidate.get("lang"))
    questions = _draw(lang)
    exam = query_one(
        """INSERT INTO learning_exams (id, candidate_id, lang, questions, started_at, expires_at, total)
           VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s) RETURNING *""",
        (str(uuid.uuid4()), candidate["id"], lang, json.dumps(questions), reserved["started_at"],
         reserved["started_at"] + timedelta(minutes=EXAM_MINUTES), len(questions)),
    )
    return _public_exam(exam)


def _open_exam(candidate: dict, exam_id: str) -> dict:
    exam = query_one(
        "SELECT * FROM learning_exams WHERE id = %s AND candidate_id = %s", (exam_id, candidate["id"]),
    )
    if not exam:
        raise AppError("learning_exam_not_found", "That exam does not exist.", status_code=404)
    if exam["submitted_at"] is not None:
        raise AppError("learning_exam_submitted", "That exam was already submitted.", status_code=409)
    return exam


def _check_answers(exam: dict, answers: list[int | None]) -> None:
    if len(answers) != len(exam["questions"]) or any(
        a is not None and not 0 <= a < len(item["order"]) for a, item in zip(answers, exam["questions"])
    ):
        raise AppError("learning_invalid_answers", "The answers sent do not match the exam.", status_code=422)


def save_answers(candidate: dict, exam_id: str, answers: list[int | None]) -> dict:
    """Keep the answers so far, while the exam is open (grace included)."""
    exam = _open_exam(candidate, exam_id)
    if _now() > exam["expires_at"] + GRACE:
        _close_expired(candidate)
        raise AppError("learning_exam_expired", "The time for that exam ran out.", status_code=409)
    _check_answers(exam, answers)
    execute("UPDATE learning_exams SET answers = %s::jsonb WHERE id = %s AND submitted_at IS NULL",
            (json.dumps(answers), exam_id))
    return {"saved": True}


def submit_exam(candidate: dict, exam_id: str, answers: list[int | None]) -> dict:
    exam = _open_exam(candidate, exam_id)
    if _now() > exam["expires_at"] + GRACE:
        # Too late to take these answers; what was saved in time is graded.
        _close_expired(candidate)
        raise AppError("learning_exam_expired", "The time for that exam ran out.", status_code=409)
    _check_answers(exam, answers)
    return _grade(candidate, exam, answers, closing_late=False)


def public_certificate(code: str) -> dict:
    c = query_one(
        """SELECT k.*, c.email FROM learning_certificates k JOIN learning_candidates c ON c.id = k.candidate_id
            WHERE k.id = %s""",
        ((code or "").strip().upper(),),
    )
    if not c:
        raise AppError("learning_certificate_not_found", "No certificate has that code.", status_code=404)
    return _cert_public(c, c["email"])


def erase_candidate(candidate: dict) -> None:
    """Everything about the candidate goes: tokens, exams, certificate, codes.
    Only the hashed start time stays (learning_exam_starts), so erasing does
    not reset the wait; it holds no name and no address."""
    execute("DELETE FROM learning_codes WHERE email = %s", (candidate["email"],))
    execute("DELETE FROM learning_candidates WHERE id = %s", (candidate["id"],))


def certificates_for_emails(emails: list[str]) -> dict[str, dict]:
    """Certificates by (lower-case) email: how a company sees its people's."""
    if not emails:
        return {}
    rows = query(
        """SELECT c.email, k.* FROM learning_certificates k JOIN learning_candidates c ON c.id = k.candidate_id
            WHERE c.email = ANY(%s)""",
        ([normalize_email(e) for e in emails],),
    )
    return {r["email"]: _cert_public(r, r["email"]) for r in rows}
