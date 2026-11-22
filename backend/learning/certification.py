"""The public certification exam (learning.stockai.es).

Anyone may certify: they prove an email with a 6-digit code, take a 30-question
exam drawn from the bank in `exam/<lang>.json`, and with 80 % right get a
certificate whose code anyone can verify.

What keeps the certificate honest:
- the bank lives on the server; the browser receives each question with its
  options already shuffled and never learns which one is right, not even after
  submitting (the result says how many were right per module, not which);
- the draw is random per exam (four per module plus two), so two exams differ;
- one exam per RETAKE_HOURS: starting an exam spends the attempt, so opening
  one to read the questions and abandoning it does not buy a fresh draw;
- an exam has a time limit, checked on submit.
It is still an online, unproctored exam, and the certificate says what it is:
"passed the StockAI user exam", not a proctored qualification.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import random
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from backend.config import OTP_EXPIRE_MINUTES, settings
from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.learning.catalog import MODULES, needed_to_pass

EXAM_SIZE = 30
PER_MODULE = 4                 # 7 modules x 4 = 28, plus 2 drawn from the rest
EXAM_MINUTES = 60
RETAKE_HOURS = 24
TOKEN_HOURS = 12
CODE_MAX_ATTEMPTS = 5
LANGS = ("es", "en", "pt")

_BANK_DIR = Path(__file__).resolve().parent / "exam"
_CERT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(value: str) -> str:
    return hmac.new(settings.secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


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


# ── Codes and sessions ───────────────────────────────────────────────────────

def issue_code(email: str, full_name: str, lang: str | None) -> str:
    """Create (or rename) the candidate and a fresh code for `email`."""
    email = normalize_email(email)
    execute(
        """INSERT INTO learning_candidates (id, email, full_name, lang)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (email) DO UPDATE SET full_name = EXCLUDED.full_name, lang = EXCLUDED.lang""",
        (str(uuid.uuid4()), email, full_name.strip(), _lang(lang)),
    )
    code = f"{random.SystemRandom().randint(0, 999999):06d}"
    execute("DELETE FROM learning_codes WHERE email = %s AND used = FALSE", (email,))
    execute(
        "INSERT INTO learning_codes (id, email, code_hash, expires_at) VALUES (%s, %s, %s, %s)",
        (str(uuid.uuid4()), email, _hash(code), _now() + timedelta(minutes=OTP_EXPIRE_MINUTES)),
    )
    return code


def verify_code(email: str, code: str) -> str:
    """Burn a right code and return a session token for the candidate."""
    email = normalize_email(email)
    row = query_one(
        """SELECT id, code_hash FROM learning_codes
            WHERE email = %s AND used = FALSE AND expires_at > NOW() AND attempts < %s
            ORDER BY created_at DESC LIMIT 1""",
        (email, CODE_MAX_ATTEMPTS),
    )
    if not row or not hmac.compare_digest(row["code_hash"], _hash((code or "").strip())):
        if row:
            execute("UPDATE learning_codes SET attempts = attempts + 1 WHERE id = %s", (row["id"],))
        raise AppError("learning_code_invalid", "Invalid or expired code.", status_code=400)
    execute("UPDATE learning_codes SET used = TRUE WHERE id = %s", (row["id"],))
    cand = query_one("SELECT id FROM learning_candidates WHERE email = %s", (email,))
    execute("UPDATE learning_candidates SET verified_at = COALESCE(verified_at, NOW()) WHERE id = %s", (cand["id"],))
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


def _public_questions(exam: dict) -> list[dict]:
    """What the browser gets: text and options in the shown order, no key."""
    b = bank(exam["lang"])
    return [{"q": b[item["id"]]["q"], "options": [b[item["id"]]["options"][i] for i in item["order"]]}
            for item in exam["questions"]]


def _iso(v):
    return v.isoformat() if v else None


def certificate_of(candidate_id: str) -> dict | None:
    return query_one(
        "SELECT * FROM learning_certificates WHERE candidate_id = %s ORDER BY issued_at LIMIT 1",
        (candidate_id,),
    )


def _cert_public(c: dict | None) -> dict | None:
    if not c:
        return None
    return {"code": c["id"], "full_name": c["full_name"], "issued_at": _iso(c["issued_at"]),
            "score": c["score"], "total": c["total"]}


def status(candidate: dict) -> dict:
    """The candidate's state: open exam, last result, when they may start again."""
    cert = certificate_of(candidate["id"])
    last = query_one(
        "SELECT * FROM learning_exams WHERE candidate_id = %s ORDER BY started_at DESC LIMIT 1",
        (candidate["id"],),
    )
    open_exam = None
    next_at = None
    if last and last["submitted_at"] is None and last["expires_at"] > _now():
        open_exam = {"id": last["id"], "expires_at": _iso(last["expires_at"]),
                     "questions": _public_questions(last)}
    elif last and not cert:
        retry = last["started_at"] + timedelta(hours=RETAKE_HOURS)
        if retry > _now():
            next_at = _iso(retry)
    last_result = None
    if last and last["submitted_at"] is not None:
        last_result = {"score": last["score"], "total": last["total"], "passed": last["passed"],
                       "submitted_at": _iso(last["submitted_at"])}
    return {
        "email": candidate["email"],
        "full_name": candidate["full_name"],
        "certificate": _cert_public(cert),
        "open_exam": open_exam,
        "last_result": last_result,
        "next_attempt_at": next_at,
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
    if st["next_attempt_at"]:
        raise AppError("learning_retake_wait", "You can take the exam again later.", status_code=429,
                       params={"next_attempt_at": st["next_attempt_at"]})
    lang = _lang(lang or candidate.get("lang"))
    questions = _draw(lang)
    exam_id = str(uuid.uuid4())
    expires = _now() + timedelta(minutes=EXAM_MINUTES)
    execute(
        """INSERT INTO learning_exams (id, candidate_id, lang, questions, expires_at, total)
           VALUES (%s, %s, %s, %s::jsonb, %s, %s)""",
        (exam_id, candidate["id"], lang, json.dumps(questions), expires, len(questions)),
    )
    return {"id": exam_id, "expires_at": _iso(expires),
            "questions": _public_questions({"lang": lang, "questions": questions})}


def _new_cert_code() -> str:
    rng = secrets.SystemRandom()
    body = "".join(rng.choice(_CERT_ALPHABET) for _ in range(8))
    return f"SAI-{body[:4]}-{body[4:]}"


def submit_exam(candidate: dict, exam_id: str, answers: list[int | None]) -> dict:
    exam = query_one(
        "SELECT * FROM learning_exams WHERE id = %s AND candidate_id = %s", (exam_id, candidate["id"]),
    )
    if not exam:
        raise AppError("learning_exam_not_found", "That exam does not exist.", status_code=404)
    if exam["submitted_at"] is not None:
        raise AppError("learning_exam_submitted", "That exam was already submitted.", status_code=409)
    # A minute of grace for the request in flight when the clock ran out.
    if _now() > exam["expires_at"] + timedelta(minutes=1):
        raise AppError("learning_exam_expired", "The time for that exam ran out.", status_code=409)
    items = exam["questions"]
    if len(answers) != len(items):
        raise AppError("learning_invalid_answers", "The answers sent do not match the exam.", status_code=422)
    b = bank(exam["lang"])
    by_module: dict[str, dict[str, int]] = {}
    score = 0
    for item, pos in zip(items, answers):
        module = b[item["id"]]["module"]
        cell = by_module.setdefault(module, {"right": 0, "total": 0})
        cell["total"] += 1
        right = pos is not None and 0 <= pos < len(item["order"]) and item["order"][pos] == 0
        if right:
            score += 1
            cell["right"] += 1
    total = len(items)
    passed = score >= needed_to_pass(total)
    updated = query_one(
        """UPDATE learning_exams SET submitted_at = NOW(), answers = %s::jsonb, score = %s, passed = %s
            WHERE id = %s AND submitted_at IS NULL RETURNING id""",
        (json.dumps(answers), score, passed, exam_id),
    )
    if not updated:
        raise AppError("learning_exam_submitted", "That exam was already submitted.", status_code=409)
    cert = None
    if passed and not certificate_of(candidate["id"]):
        for _ in range(5):
            code = _new_cert_code()
            try:
                execute(
                    """INSERT INTO learning_certificates (id, candidate_id, exam_id, full_name, score, total, lang)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (code, candidate["id"], exam_id, candidate["full_name"], score, total, exam["lang"]),
                )
                break
            except Exception:
                continue
        cert = certificate_of(candidate["id"])
    return {"score": score, "total": total, "needed": needed_to_pass(total), "passed": passed,
            "by_module": by_module, "certificate": _cert_public(cert),
            "next_attempt_at": None if passed else _iso(exam["started_at"] + timedelta(hours=RETAKE_HOURS))}


def public_certificate(code: str) -> dict:
    c = query_one("SELECT * FROM learning_certificates WHERE id = %s", ((code or "").strip().upper(),))
    if not c:
        raise AppError("learning_certificate_not_found", "No certificate has that code.", status_code=404)
    return _cert_public(c)


def erase_candidate(candidate: dict) -> None:
    """Everything about the candidate goes: tokens, exams, certificate, codes."""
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
    return {r["email"]: _cert_public(r) for r in rows}
