"""The advice cache: one model call per change of facts, not per page view.

`/compras` is opened many times a day and the facts behind its advice change a
few times a day at most. The key is (tenant, scope, language) and the row holds
the hash of the facts it was written from: a read whose facts hash the same is
served from here; any change of fact (a new stock count, an order received, a
day passing on a late order) produces a new hash and a new call.

How long a row is trusted depends on what it holds:

  * an AI-written answer — `AI_TTL` (a day): the hash already covers the data;
    the ceiling only bounds how long a wording lives;
  * the rule-based answer written because the model FAILED — `RULES_TTL`
    (fifteen minutes): long enough not to hammer a provider that is down or out
    of credit on every page view, short enough that fixing the key shows up
    within the quarter hour.

A rule-based answer written because there is no model at all is never stored:
it costs nothing to rebuild, and storing it would delay the first AI answer
after somebody configures a key.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from backend.db.connection import _json, execute, query_one

log = logging.getLogger(__name__)

AI_TTL = timedelta(hours=24)
RULES_TTL = timedelta(minutes=15)


def evidence_hash(*parts: Any) -> str:
    """Stable hash of JSON-able facts (key order does not matter)."""
    raw = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def read(tenant_id: str, scope: str, language: str, digest: str,
         now: Optional[datetime] = None) -> Optional[dict]:
    """The stored payload when it was written from these exact facts and is
    still inside its time to live; None otherwise. Never raises."""
    try:
        row = query_one(
            """SELECT evidence_hash, source, payload, created_at FROM ai_advice_cache
               WHERE tenant_id = %s AND scope = %s AND language = %s""",
            (tenant_id, scope, language),
        )
    except Exception as exc:  # noqa: BLE001 — a cache miss, never a failed page
        log.warning("advice cache read failed tenant=%s scope=%s: %s", tenant_id, scope, exc)
        return None
    if not row or row["evidence_hash"] != digest:
        return None
    now = now or datetime.now(timezone.utc)
    created = row["created_at"]
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    ttl = AI_TTL if row["source"] == "ai" else RULES_TTL
    if now - created > ttl:
        return None
    payload = dict(row["payload"] or {})
    payload["cached"] = True
    return payload


def write(tenant_id: str, scope: str, language: str, digest: str, source: str,
          payload: dict) -> None:
    """Store (replace) the advice for this key. Never raises."""
    try:
        execute(
            """INSERT INTO ai_advice_cache
                   (tenant_id, scope, language, evidence_hash, source, payload, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, NOW())
               ON CONFLICT (tenant_id, scope, language) DO UPDATE SET
                   evidence_hash = EXCLUDED.evidence_hash, source = EXCLUDED.source,
                   payload = EXCLUDED.payload, created_at = NOW()""",
            (tenant_id, scope, language, digest, source,
             _json({k: v for k, v in payload.items() if k != "cached"})),
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("advice cache write failed tenant=%s scope=%s: %s", tenant_id, scope, exc)
