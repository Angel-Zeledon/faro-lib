import re
import secrets
from typing import Optional

import psycopg2

from backend.db.connection import query, query_one, execute, _json
from backend.utils.ids import generate_id
from backend.config import settings

# Nobody is put on a countdown any more. A new tenant lands on the free tier,
# which is a permanent home with short ceilings — not 14 days of everything
# followed by a locked account. `trial_ends_at` stays NULL, and the column stays
# in the schema for the one job it still does: suspending a single account by
# hand, by writing a past date into it.


def _slugify(name: str) -> str:
    """Lowercase, collapse non-alphanumerics to single hyphens, trim."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "tenant"


def create_tenant(name: str) -> dict:
    """
    Create a tenant with a unique slug. Two companies can share a display name,
    so on a slug collision we append a short random suffix and retry instead of
    returning a 500 (previously an unhandled UniqueViolation on duplicate names).

    New tenants start on the free tier with no quota override — limits come
    entirely from backend.entitlements.plans until the tenant is granted a
    custom override or moved to `paid` (which is a conversation, not a
    checkout).
    """
    tenant_id = generate_id("ten")
    base = _slugify(name)
    candidates = [base] + [f"{base}-{secrets.token_hex(2)}" for _ in range(4)]
    for slug in candidates:
        try:
            execute(
                """INSERT INTO tenants (id, name, slug, status, quota, settings, tier, created_at)
                   VALUES (%s, %s, %s, 'active', '{}', '{}', 'free', NOW())""",
                (tenant_id, name, slug),
            )
            return get_tenant(tenant_id)
        except psycopg2.errors.UniqueViolation:
            pass  # slug taken — try the next candidate
    # Extremely unlikely: fall back to a guaranteed-unique slug from the id.
    execute(
        """INSERT INTO tenants (id, name, slug, status, quota, settings, tier, created_at)
           VALUES (%s, %s, %s, 'active', '{}', '{}', 'free', NOW())""",
        (tenant_id, name, f"{base}-{tenant_id[-8:]}"),
    )
    return get_tenant(tenant_id)


def delete_empty_tenant(tenant_id: str) -> bool:
    """Remove a tenant that never got its first user. Returns whether it went.

    Signup creates the tenant before the user, so anything that stops the user
    being created leaves a tenant nobody can log into. This is the cleanup for
    exactly that window, and the `NOT EXISTS` is the safety catch: a tenant with
    even one user is never touched, so this can only ever remove a shell.
    """
    rows = query(
        """DELETE FROM tenants
           WHERE id = %s
             AND NOT EXISTS (SELECT 1 FROM users WHERE tenant_id = %s)
           RETURNING id""",
        (tenant_id, tenant_id),
    )
    return bool(rows)


def get_tenant(tenant_id: str) -> Optional[dict]:
    return query_one("SELECT * FROM tenants WHERE id = %s", (tenant_id,))


def get_quota(tenant_id: str) -> dict:
    from backend.entitlements.service import tenant_limits
    tenant = get_tenant(tenant_id)
    return tenant_limits(tenant) if tenant else tenant_limits({"quota": {}})


def check_session_quota(tenant_id: str) -> bool:
    if settings.testing_mode:
        return True  # testing mode: no quota enforcement
    from backend.sessions import service as session_svc
    max_sessions = get_quota(tenant_id)["max_sessions"]
    if max_sessions is None:
        return True  # unlimited, which is the shipped default
    return session_svc.count_saved_forecasts(tenant_id) < max_sessions


def get_settings(tenant_id: str) -> dict:
    """The tenant's `settings` JSONB, already parsed (RealDictCursor). Empty
    dict when the tenant is missing or has no settings yet."""
    row = query_one("SELECT settings FROM tenants WHERE id = %s", (tenant_id,))
    if not row or not row.get("settings"):
        return {}
    return dict(row["settings"])


def update_settings(tenant_id: str, patch: dict) -> dict:
    """Shallow-merge `patch` into the tenant's settings and persist. Returns the
    merged dict. Other top-level keys are preserved (never clobbered)."""
    merged = {**get_settings(tenant_id), **patch}
    execute("UPDATE tenants SET settings = %s WHERE id = %s", (_json(merged), tenant_id))
    return merged
