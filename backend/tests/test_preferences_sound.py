"""The brand-sound preference ("Sonidos de la app") on /me/preferences.

Per user, stored next to language and theme so it follows the person to
another device. On by default, style D, low volume.
"""
from backend.db.connection import execute, query_one


def _row(user_id):
    return query_one(
        "SELECT sound_enabled, sound_variant, sound_volume FROM user_preferences "
        "WHERE user_id = %s",
        (user_id,),
    )


class TestSoundPreferences:
    def test_defaults_for_a_user_who_never_chose(self, client, viewer_headers):
        resp = client.get("/api/v1/me/preferences", headers=viewer_headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["sound_enabled"] is True
        assert data["sound_variant"] == "D"
        assert data["sound_volume"] == "low"

    def test_roundtrip_is_stored_on_the_user(self, client, auth_headers, registered_user):
        resp = client.patch(
            "/api/v1/me/preferences",
            json={"sound_enabled": False, "sound_variant": "F", "sound_volume": "medium"},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert (data["sound_enabled"], data["sound_variant"], data["sound_volume"]) == (False, "F", "medium")

        row = _row(registered_user["user"]["id"])
        assert row["sound_enabled"] is False
        assert row["sound_variant"] == "F"
        assert row["sound_volume"] == "medium"

        got = client.get("/api/v1/me/preferences", headers=auth_headers).json()["data"]
        assert got["sound_variant"] == "F"

    def test_a_partial_patch_keeps_the_other_fields(self, client, auth_headers, registered_user):
        client.patch(
            "/api/v1/me/preferences",
            json={"theme": "light", "sound_variant": "E"},
            headers=auth_headers,
        )
        client.patch("/api/v1/me/preferences", json={"sound_volume": "medium"}, headers=auth_headers)
        row = query_one(
            "SELECT theme, sound_enabled, sound_variant, sound_volume FROM user_preferences "
            "WHERE user_id = %s",
            (registered_user["user"]["id"],),
        )
        assert row["theme"] == "light"
        assert row["sound_enabled"] is True
        assert row["sound_variant"] == "E"
        assert row["sound_volume"] == "medium"

    def test_any_role_sets_its_own_sound_preference(self, client, viewer_headers):
        # A personal display preference, like the theme: a viewer may change
        # it (only for themselves — the row is keyed by the caller's user id).
        resp = client.patch(
            "/api/v1/me/preferences", json={"sound_enabled": False}, headers=viewer_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["sound_enabled"] is False

    def test_invalid_values_are_refused_and_change_nothing(self, client, auth_headers, registered_user):
        client.patch("/api/v1/me/preferences", json={"sound_variant": "D"}, headers=auth_headers)
        for body in ({"sound_variant": "A"}, {"sound_variant": "Z"}, {"sound_volume": "loud"}):
            resp = client.patch("/api/v1/me/preferences", json=body, headers=auth_headers)
            assert resp.status_code == 400, body
        row = _row(registered_user["user"]["id"])
        assert row["sound_variant"] == "D"
        assert row["sound_volume"] == "low"

    def test_the_migration_adds_the_columns(self):
        cols = {
            r["column_name"]
            for r in [
                query_one(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'user_preferences' AND column_name = %s",
                    (c,),
                )
                for c in ("sound_enabled", "sound_variant", "sound_volume")
            ]
            if r
        }
        assert cols == {"sound_enabled", "sound_variant", "sound_volume"}

    def test_a_retired_style_reads_as_the_default(self, client, auth_headers, registered_user):
        # The first sketch stored A/B/C; the column may still hold one.
        client.patch("/api/v1/me/preferences", json={"sound_variant": "E"}, headers=auth_headers)
        execute(
            "UPDATE user_preferences SET sound_variant = 'B' WHERE user_id = %s",
            (registered_user["user"]["id"],),
        )
        got = client.get("/api/v1/me/preferences", headers=auth_headers).json()["data"]
        assert got["sound_variant"] == "D"
