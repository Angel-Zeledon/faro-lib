"""Reading and switching a company's optional modules."""
from __future__ import annotations

from backend.activity.events import record_event
from backend.db.connection import execute, query
from backend.errors import AppError
from backend.modules import registry


def enabled_keys(tenant_id: str) -> set[str]:
    rows = query("SELECT module_key FROM tenant_modules WHERE tenant_id = %s AND enabled", (tenant_id,))
    return {r["module_key"] for r in rows if r["module_key"] in registry.KEYS}


def is_enabled(tenant_id: str, key: str) -> bool:
    return key in enabled_keys(tenant_id)


def list_for(tenant_id: str) -> list[dict]:
    """Every module, with whether this company has it on."""
    on = enabled_keys(tenant_id)
    return [{"key": m.key, "route": m.route, "enabled": m.key in on} for m in registry.MODULES]


def set_enabled(tenant_id: str, user_id: str, key: str, enabled: bool) -> list[dict]:
    if key not in registry.KEYS:
        raise AppError("module_not_found", "No such module", status_code=404, params={"module": key})
    execute(
        """INSERT INTO tenant_modules (tenant_id, module_key, enabled, changed_by, changed_at)
           VALUES (%s, %s, %s, %s, NOW())
           ON CONFLICT (tenant_id, module_key)
           DO UPDATE SET enabled = EXCLUDED.enabled, changed_by = EXCLUDED.changed_by, changed_at = NOW()""",
        (tenant_id, key, bool(enabled), user_id),
    )
    record_event(tenant_id, user_id, "module.enabled" if enabled else "module.disabled",
                 resource=key, details={"module": key})
    return list_for(tenant_id)


def require_enabled(tenant_id: str, key: str) -> None:
    """A module's routes answer only for a company that switched it on. Not a
    plan lock: the company's own administrator switches it on in Configuración,
    and the answer says so (`module_not_enabled`, with the module)."""
    if not is_enabled(tenant_id, key):
        raise AppError(
            "module_not_enabled",
            "This optional module is off for this company. An administrator can switch it on in Settings.",
            status_code=409, params={"module": key},
        )
