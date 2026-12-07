"""Serialised OAuth refreshes for connections whose credentials live encrypted in
a table row (online stores, accounting systems).

A refresh token that the vendor rotates is spent by the first caller that uses
it: the sync worker, a "Probar conexión" and a preview can all find the access
token expired at once, and the one that arrives second would be told the
authorisation is revoked and the connection blocked. The stored credentials are
locked (`FOR UPDATE`) for the refresh: a caller that arrives second reads the
pair the first one stored and spends nothing.
"""

from __future__ import annotations

import json
import time
from typing import Callable

# The tables a guard may lock. The name is interpolated into SQL, so it is
# checked against this set and never taken from input.
_TABLES = frozenset({"commerce_connections", "accounting_connections"})

Refresh = Callable[[dict], dict]


def stored_refresh_guard(table: str, connection_id: str, margin_s: int) -> Callable[[dict, Refresh], dict]:
    """`guard(current, do_refresh)` -> the credentials to use from now on.

    `do_refresh(creds)` spends `creds`' refresh token and returns the new
    credentials; the guard stores them encrypted before releasing the lock."""
    if table not in _TABLES:
        raise ValueError(f"no refresh guard for table {table!r}")

    def guard(current: dict, do_refresh: Refresh) -> dict:
        from backend.datasources import secrets
        from backend.db.connection import execute, query_one, transaction
        with transaction() as conn:
            r = query_one(f"SELECT credentials_enc FROM {table} WHERE id = %s FOR UPDATE",
                          (connection_id,), conn=conn)
            if not r or not r.get("credentials_enc"):
                return do_refresh(current)           # deleted meanwhile: nothing to store
            stored = json.loads(secrets.decrypt(r["credentials_enc"]))
            if (stored.get("refresh_token") != current.get("refresh_token")
                    and int(stored.get("expires_at") or 0) - time.time() > margin_s):
                return stored                         # somebody else just refreshed
            fresh = do_refresh(stored)
            execute(f"UPDATE {table} SET credentials_enc = %s, updated_at = NOW() WHERE id = %s",
                    (secrets.encrypt(json.dumps(fresh)), connection_id), conn=conn)
            return fresh
    return guard
