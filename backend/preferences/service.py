from backend.db.connection import query_one, execute

# Brand sounds ("Sonidos de la app", Mi cuenta): on by default at the lowest
# volume. The frontend owns what they sound like; this only stores the choice
# so it follows the person to another device.
#
# `sound_variant` is stored only when the person picks a style; NULL means
# "the brand sound", which is SOUND_DEFAULT_VARIANT — E ("Calidez"), chosen by
# the owner on 2026-12-13. Changing the brand sound later is this one constant:
# everybody who never picked follows it, and an explicit choice stays.
SOUND_VARIANTS = ("D", "E", "F")
SOUND_DEFAULT_VARIANT = "E"
# Passed as `sound_variant` to go back to following the brand (stores NULL).
SOUND_BRAND = "brand"
SOUND_VOLUMES = ("low", "medium")

_DEFAULTS = {
    "language": "es", "theme": "dark", "dm_sms_enabled": False,
    "sound_enabled": True, "sound_variant": None, "sound_volume": "low",
}

_FIELDS = ("language", "theme", "dm_sms_enabled", "sound_enabled", "sound_variant", "sound_volume")
_COLUMNS = ", ".join(_FIELDS)


def ensure_table() -> None:
    execute("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            user_id        TEXT PRIMARY KEY,
            tenant_id      TEXT NOT NULL,
            language       TEXT NOT NULL DEFAULT 'es',
            theme          TEXT NOT NULL DEFAULT 'dark',
            dm_sms_enabled BOOLEAN NOT NULL DEFAULT FALSE,
            sound_enabled  BOOLEAN NOT NULL DEFAULT TRUE,
            sound_variant  TEXT,
            sound_volume   TEXT NOT NULL DEFAULT 'low',
            updated_at     TIMESTAMPTZ DEFAULT NOW()
        )
    """)


def _stored(tenant_id: str, user_id: str) -> dict:
    """The row as stored: `sound_variant` may be NULL (follows the brand)."""
    row = query_one(
        f"SELECT {_COLUMNS} FROM user_preferences "
        "WHERE user_id = %s AND tenant_id = %s",
        (user_id, tenant_id),
    )
    return dict(row) if row else {**_DEFAULTS}


def _resolved(stored: dict) -> dict:
    """What the API returns: `sound_variant` is the style in effect;
    `sound_variant_choice` is what the person picked, or None while they follow
    the brand — so a client can mirror the choice without freezing today's
    brand sound into it."""
    prefs = dict(stored)
    choice = prefs.get("sound_variant")
    prefs["sound_variant_choice"] = choice if choice in SOUND_VARIANTS else None
    prefs["sound_variant"] = prefs["sound_variant_choice"] or SOUND_DEFAULT_VARIANT
    return prefs


def get_preferences(tenant_id: str, user_id: str) -> dict:
    return _resolved(_stored(tenant_id, user_id))


def update_preferences(
    tenant_id: str,
    user_id: str,
    language: str | None = None,
    theme: str | None = None,
    dm_sms_enabled: bool | None = None,
    sound_enabled: bool | None = None,
    sound_variant: str | None = None,
    sound_volume: str | None = None,
) -> dict:
    # Merge onto the STORED row, not the resolved one: changing the theme must
    # not turn "follows the brand sound" into an explicit choice of today's.
    current = _stored(tenant_id, user_id)
    patch = {
        "language": language, "theme": theme, "dm_sms_enabled": dm_sms_enabled,
        "sound_enabled": sound_enabled, "sound_variant": sound_variant,
        "sound_volume": sound_volume,
    }
    new = {k: (v if v is not None else current[k]) for k, v in patch.items()}
    if sound_variant == SOUND_BRAND:
        new["sound_variant"] = None
    execute(
        f"""INSERT INTO user_preferences (user_id, tenant_id, {_COLUMNS}, updated_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
           ON CONFLICT (user_id) DO UPDATE
           SET language = EXCLUDED.language, theme = EXCLUDED.theme,
               dm_sms_enabled = EXCLUDED.dm_sms_enabled,
               sound_enabled = EXCLUDED.sound_enabled,
               sound_variant = EXCLUDED.sound_variant,
               sound_volume = EXCLUDED.sound_volume,
               updated_at = NOW()""",
        (user_id, tenant_id, *(new[f] for f in _FIELDS)),
    )
    return _resolved(new)
