"""Recording training attempts and reading progress back.

The score is computed here from the answers picked, never taken from the
client: `picks[i] == 0` means question i was answered right (the copy lists the
right answer first). A person can still look the answers up — this is a record
that the training was done, not an invigilated exam — but a client cannot claim
a score that its own answers do not add up to.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from backend.db.connection import execute, query, query_one
from backend.learning.catalog import MODULES, needed_to_pass, track_for


def record_attempt(tenant_id: str, user_id: str, module: str, picks: list[int], lang: str | None) -> dict:
    total = len(picks)
    score = sum(1 for p in picks if p == 0)
    passed = score >= needed_to_pass(total)
    attempt_id = str(uuid.uuid4())
    execute(
        """INSERT INTO learning_attempts
               (id, tenant_id, user_id, module, picks, score, total, passed, lang)
           VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)""",
        (attempt_id, tenant_id, user_id, module, json.dumps(picks), score, total, passed, lang),
    )
    return {"id": attempt_id, "module": module, "score": score, "total": total, "passed": passed,
            "needed": needed_to_pass(total)}


def _summaries(tenant_id: str, user_ids: list[str] | None = None) -> dict[str, dict[str, dict]]:
    """Per user, per module: best score, its total, attempts and the first pass."""
    sql = """SELECT user_id, module,
                    COUNT(*)                                   AS attempts,
                    MAX(score)                                 AS best_score,
                    (ARRAY_AGG(total ORDER BY score DESC, created_at))[1] AS best_total,
                    MIN(created_at) FILTER (WHERE passed)      AS passed_at,
                    MAX(created_at)                            AS last_at
               FROM learning_attempts
              WHERE tenant_id = %s"""
    params: list[Any] = [tenant_id]
    if user_ids is not None:
        sql += " AND user_id = ANY(%s)"
        params.append(user_ids)
    sql += " GROUP BY user_id, module"
    out: dict[str, dict[str, dict]] = {}
    for r in query(sql, tuple(params)):
        out.setdefault(r["user_id"], {})[r["module"]] = {
            "attempts": r["attempts"],
            "best_score": r["best_score"],
            "best_total": r["best_total"],
            "passed_at": r["passed_at"].isoformat() if r["passed_at"] else None,
            "last_at": r["last_at"].isoformat() if r["last_at"] else None,
        }
    return out


def _progress(role: str, modules: dict[str, dict]) -> dict:
    track = list(track_for(role))
    passed = [m for m in track if (modules.get(m) or {}).get("passed_at")]
    completed_at = None
    if track and len(passed) == len(track):
        completed_at = max(modules[m]["passed_at"] for m in track)
    return {"track": track, "passed": passed, "completed_at": completed_at}


def my_progress(tenant_id: str, user_id: str) -> dict:
    user = query_one(
        "SELECT u.full_name, u.email, u.role, t.name AS company "
        "FROM users u JOIN tenants t ON t.id = u.tenant_id "
        "WHERE u.id = %s AND u.tenant_id = %s",
        (user_id, tenant_id),
    ) or {}
    role = user.get("role") or "viewer"
    modules = _summaries(tenant_id, [user_id]).get(user_id, {})
    return {
        "full_name": user.get("full_name"),
        "email": user.get("email"),
        "company": user.get("company"),
        "role": role,
        "modules": {m: modules[m] for m in MODULES if m in modules},
        **_progress(role, modules),
    }


def team_progress(tenant_id: str) -> list[dict]:
    users = query(
        "SELECT id, full_name, email, role, status, email_verified FROM users "
        "WHERE tenant_id = %s ORDER BY LOWER(COALESCE(NULLIF(full_name, ''), email))",
        (tenant_id,),
    )
    summaries = _summaries(tenant_id)
    from backend.learning.certification import certificates_for_emails
    # Only a verified address speaks for its owner: otherwise an admin could
    # add a user with anybody's email and read whether that person certified.
    certs = certificates_for_emails([u["email"] for u in users if u.get("email_verified")])
    rows = []
    for u in users:
        modules = summaries.get(u["id"], {})
        rows.append({
            "user_id": u["id"],
            "full_name": u["full_name"],
            "email": u["email"],
            "role": u["role"],
            "status": u["status"],
            "modules": {m: modules[m] for m in MODULES if m in modules},
            "certificate": certs.get((u["email"] or "").lower()),
            **_progress(u["role"], modules),
        })
    return rows
