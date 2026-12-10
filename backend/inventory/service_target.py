"""
What the company's "nivel de servicio" MEANS — one setting, company-wide.

The safety stock is sized for a service level, and there are two textbook
readings of that one percentage:

* ``cycle`` (P1, the "cycle service level"): the probability of NOT running out
  during a replenishment cycle. 95% = out of stock in 1 cycle of 20, however
  few units that stock-out costs. This is what the product has always computed
  (`service._z_for`), and it stays the default, byte for byte.
* ``fill_rate`` (P2): the share of the units customers ask for that are served
  from stock. 95% = 5 of every 100 units demanded are short. This is what most
  distributors actually measure ("¿qué porcentaje de lo que me pidieron
  despaché?"), and for the same percentage it usually needs a much smaller
  cushion, because a cycle that runs short typically runs short by little.

The setting lives on the tenant's GLOBAL planning rule (`stock_defaults`, scope
'global'), next to the semáforo's multipliers (`signal_thresholds.py`), for one
reason beyond tidiness: `stock_defaults` is one of the `STATUS_INPUT_TABLES`,
so a write here invalidates the cached status (`status_snapshot`) inside the
database. Stored anywhere without a trigger, a change would leave the old
numbers served for up to an hour with nothing saying so.

NULL means "nobody chose" and resolves to ``cycle`` — distinct from a company
that chose cycle on purpose (the GET says which).

The math that USES the setting lives in `service.py` (`_fill_rate_z`), beside
the cycle formula it replaces, so the status code hash covers both.
"""

from __future__ import annotations

from typing import Optional

from backend.db.connection import execute, query_one
from backend.errors import AppError

SERVICE_TARGET_CYCLE = "cycle"
SERVICE_TARGET_FILL_RATE = "fill_rate"
SERVICE_TARGETS: tuple[str, ...] = (SERVICE_TARGET_CYCLE, SERVICE_TARGET_FILL_RATE)
DEFAULT_SERVICE_TARGET = SERVICE_TARGET_CYCLE

# Where the resolved value came from: the company's own choice, or our default.
SOURCE_GLOBAL = "global"
SOURCE_DEFAULT = "default"


def resolve_service_target(rule_index: Optional[dict]) -> str:
    """THE function every status pass reads the setting through.

    `rule_index` is `stock_defaults_service.build_rule_index(tenant_id)`, which
    the status pass already loads once — so this costs no query. Anything
    unrecognised (a hand-edited row, a value from a future version) resolves
    to the default rather than to a guess."""
    rule = ((rule_index or {}).get("global") or {}).get("") or {}
    value = rule.get("service_target")
    return value if value in SERVICE_TARGETS else DEFAULT_SERVICE_TARGET


def get_service_target(tenant_id: str) -> dict:
    """What the settings screen shows: the effective value, whether somebody
    chose it, and the options."""
    row = query_one(
        """SELECT service_target, updated_at FROM stock_defaults
           WHERE tenant_id = %s AND scope_type = 'global' AND scope_value = ''""",
        (tenant_id,),
    )
    stored = (row or {}).get("service_target")
    chosen = stored in SERVICE_TARGETS
    return {
        "service_target": stored if chosen else DEFAULT_SERVICE_TARGET,
        "source": SOURCE_GLOBAL if chosen else SOURCE_DEFAULT,
        "default": DEFAULT_SERVICE_TARGET,
        "options": list(SERVICE_TARGETS),
    }


def set_service_target(tenant_id: str, value: object) -> dict:
    """Validate and store the company's choice. Never reports a save that did
    not land (silent-failures, question 1)."""
    if value not in SERVICE_TARGETS:
        raise AppError(
            "service_target_invalid",
            f"service_target must be one of {', '.join(SERVICE_TARGETS)}",
            params={"value": str(value), "allowed": list(SERVICE_TARGETS)},
        )
    execute(
        """INSERT INTO stock_defaults (tenant_id, scope_type, scope_value, service_target)
           VALUES (%s, 'global', '', %s)
           ON CONFLICT (tenant_id, scope_type, scope_value)
           DO UPDATE SET service_target = EXCLUDED.service_target,
                         updated_at = NOW()""",
        (tenant_id, value),
    )
    saved = get_service_target(tenant_id)
    if saved["service_target"] != value or saved["source"] != SOURCE_GLOBAL:
        raise AppError(
            "service_target_not_saved",
            "The service level definition could not be saved",
            status_code=500,
        )
    return saved
