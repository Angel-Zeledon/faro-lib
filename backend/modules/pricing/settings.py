"""The company's pricing guard-rails and the one option that touches stock."""
from __future__ import annotations

from backend.activity.events import record_event
from backend.db.connection import execute, query_one
from backend.errors import AppError

DEFAULTS = {
    "min_margin_pct": 10.0, "max_step_pct": 10.0, "target_coverage_days": 90.0,
    "competitor_band_pct": None, "write_sale_price": False,
}
# (low, high) accepted for each numeric field.
_RANGES = {"min_margin_pct": (0.0, 95.0), "max_step_pct": (1.0, 50.0),
           "target_coverage_days": (7.0, 730.0), "competitor_band_pct": (0.0, 100.0)}


def get(tenant_id: str) -> dict:
    """The stored settings, or the defaults (reading never creates a row)."""
    row = query_one("SELECT * FROM pricing_settings WHERE tenant_id = %s", (tenant_id,))
    if not row:
        return {**DEFAULTS, "stored": False}
    return {**{k: row[k] for k in DEFAULTS}, "stored": True}


def update(tenant_id: str, user_id: str, changes: dict) -> dict:
    """Change the given fields; the others keep their value. Audited."""
    current = get(tenant_id)
    new = dict(current)
    for key, value in changes.items():
        if key not in DEFAULTS:
            continue
        if key == "write_sale_price":
            new[key] = bool(value)
            continue
        if value is None and key == "competitor_band_pct":
            new[key] = None
            continue
        low, high = _RANGES[key]
        try:
            num = float(value)
        except (TypeError, ValueError):
            num = None
        if num is None or not (low <= num <= high):
            raise AppError("pricing_invalid_setting",
                           f"{key} must be a number between {low:g} and {high:g}",
                           status_code=422,
                           # `reason` picks the screen's sentence for THIS setting
                           # (errors.pricing_invalid_setting.<field>): the field
                           # name itself is an identifier, not copy.
                           params={"field": key, "reason": key, "min": low, "max": high})
        new[key] = num
    execute(
        """INSERT INTO pricing_settings (tenant_id, min_margin_pct, max_step_pct, target_coverage_days,
                                         competitor_band_pct, write_sale_price, updated_by, updated_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
           ON CONFLICT (tenant_id) DO UPDATE SET
             min_margin_pct = EXCLUDED.min_margin_pct, max_step_pct = EXCLUDED.max_step_pct,
             target_coverage_days = EXCLUDED.target_coverage_days,
             competitor_band_pct = EXCLUDED.competitor_band_pct,
             write_sale_price = EXCLUDED.write_sale_price,
             updated_by = EXCLUDED.updated_by, updated_at = NOW()""",
        (tenant_id, new["min_margin_pct"], new["max_step_pct"], new["target_coverage_days"],
         new["competitor_band_pct"], new["write_sale_price"], user_id),
    )
    changed = sorted(k for k in DEFAULTS if new[k] != current[k])
    if changed:
        parts = [f"{k}={'on' if new[k] else 'off'}" if k == "write_sale_price" else k for k in changed]
        record_event(tenant_id, user_id, "pricing.settings_changed",
                     details={"pricing_option": ",".join(parts)})
    return get(tenant_id)
