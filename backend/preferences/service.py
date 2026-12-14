from backend.db.connection import query_one, execute

# Brand sounds ("Sonidos de la app", Mi cuenta): on by default at the lowest
# volume, style D. The frontend owns what they sound like; this only stores the
# choice so it follows the person to another device.
SOUND_VARIANTS = ("D", "E", "F")
SOUND_DEFAULT_VARIANT = "D"
SOUND_VOLUMES = ("low", "medium")

_DEFAULTS = {
    "language": "es", "theme": "dark", "dm_sms_enabled": False,
    "sound_enabled": True, "sound_variant": SOUND_DEFAULT_VARIANT, "sound_volume": "low",
}

_COLUMNS = "language, theme, dm_sms_enabled, sound_enabled, sound_variant, sound_volume"


def ensure_table() -> None:
    execute("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            user_id        TEXT PRIMARY KEY,
            tenant_id      TEXT NOT NULL,
            language       TEXT NOT NULL DEFAULT 'es',
            theme          TEXT NOT NULL DEFAULT 'dark',
            dm_sms_enabled BOOLEAN NOT NULL DEFAULT FALSE,
            sound_enabled  BOOLEAN NOT NULL DEFAULT TRUE,
            sound_variant  TEXT NOT NULL DEFAULT 'D',
            sound_volume   TEXT NOT NULL DEFAULT 'low',
            updated_at     TIMESTAMPTZ DEFAULT NOW()
        )
    """)


def get_preferences(tenant_id: str, user_id: str) -> dict:
    row = query_one(
        f"SELECT {_COLUMNS} FROM user_preferences "
        "WHERE user_id = %s AND tenant_id = %s",
        (user_id, tenant_id),
    )
    if not row:
        return {**_DEFAULTS}
    prefs = dict(row)
    # A style from a retired set (the first A/B/C sketch) reads as the default.
    if prefs.get("sound_variant") not in SOUND_VARIANTS:
        prefs["sound_variant"] = SOUND_DEFAULT_VARIANT
    return prefs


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
    current = get_preferences(tenant_id, user_id)
    patch = {
        "language": language, "theme": theme, "dm_sms_enabled": dm_sms_enabled,
        "sound_enabled": sound_enabled, "sound_variant": sound_variant,
        "sound_volume": sound_volume,
    }
    new = {k: (v if v is not None else current[k]) for k, v in patch.items()}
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
        (user_id, tenant_id, new["language"], new["theme"], new["dm_sms_enabled"],
         new["sound_enabled"], new["sound_variant"], new["sound_volume"]),
    )
    return new
