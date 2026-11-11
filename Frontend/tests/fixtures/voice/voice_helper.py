"""Database side of `tests/voice.mjs` that `lib/e2e_db.py` and
`fixtures/purchase_orders/po_helper.py` do not cover.

One job, against the LOCAL test database of ONE tenant the suite minted:

  set-quota <tenant_id> <limit_key> <value|null>
        write (or, with "null", remove) one per-tenant override in
        `tenants.quota` — the account-level escape hatch
        `entitlements.service.tenant_limits` reads on top of the tier. The suite
        uses it to put the company's `max_voice_ai_calls_per_day` at 0, so the
        daily voice ceiling can be reached without spending a single model call.
        Only the voice keys are accepted: this is not a general quota editor.

Anything that is not localhost / 127.0.0.1 is refused, like lib/e2e_db.py.
"""
import json
import os
import sys
from urllib.parse import urlparse

URL = os.environ.get("DATABASE_URL") or ""
if urlparse(URL).hostname not in ("localhost", "127.0.0.1"):
    sys.exit(f"refusing to run against a non-local database: {urlparse(URL).hostname}")

VOICE_KEYS = ("max_voice_ai_calls_per_day", "max_voice_transcription_seconds_per_day")


def set_quota(tenant_id: str, key: str, value: str) -> dict:
    if key not in VOICE_KEYS:
        sys.exit(f"only the voice ceilings can be set here, not {key}")
    import psycopg2
    conn = psycopg2.connect(URL)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT quota FROM tenants WHERE id = %s", (tenant_id,))
            row = cur.fetchone()
            if row is None:
                sys.exit(f"no such tenant {tenant_id}")
            quota = dict(row[0] or {})
            if value == "null":
                quota.pop(key, None)
            else:
                quota[key] = int(value)
            cur.execute("UPDATE tenants SET quota = %s::jsonb WHERE id = %s",
                        (json.dumps(quota), tenant_id))
        return {"quota": quota}
    finally:
        conn.close()


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    fn = {"set-quota": set_quota}.get(cmd)
    if fn is None:
        sys.exit(f"unknown command {cmd}")
    print(json.dumps(fn(*args), default=str))
