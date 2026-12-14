"""The brand-sound preference ("Sonidos de la app") on /me/preferences.

Per user, stored next to language and theme so it follows the person to
another device. On by default, low volume, and the brand style (E) until the
person picks one: an untouched style is stored as NULL and follows the brand.
"""
import pytest

from backend.db.connection import execute, get_conn, query_one
from backend.db.migrations import _MIGRATIONS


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
        assert data["sound_variant"] == "E"
        assert data["sound_variant_choice"] is None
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

    def test_a_retired_style_reads_as_the_brand_sound(self, client, auth_headers, registered_user):
        # The first sketch stored A/B/C; the column may still hold one.
        client.patch("/api/v1/me/preferences", json={"sound_variant": "F"}, headers=auth_headers)
        execute(
            "UPDATE user_preferences SET sound_variant = 'B' WHERE user_id = %s",
            (registered_user["user"]["id"],),
        )
        got = client.get("/api/v1/me/preferences", headers=auth_headers).json()["data"]
        assert got["sound_variant"] == "E"

    def test_an_untouched_style_is_stored_as_null_and_follows_the_brand(
        self, client, auth_headers, registered_user,
    ):
        # Changing something else must not freeze today's brand sound in.
        client.patch("/api/v1/me/preferences", json={"theme": "light", "sound_enabled": False},
                     headers=auth_headers)
        row = _row(registered_user["user"]["id"])
        assert row["sound_variant"] is None
        got = client.get("/api/v1/me/preferences", headers=auth_headers).json()["data"]
        assert got["sound_variant"] == "E"
        assert got["sound_enabled"] is False

    def test_an_explicit_choice_stays_through_other_changes(self, client, auth_headers, registered_user):
        client.patch("/api/v1/me/preferences", json={"sound_variant": "D"}, headers=auth_headers)
        client.patch("/api/v1/me/preferences", json={"theme": "light"}, headers=auth_headers)
        assert _row(registered_user["user"]["id"])["sound_variant"] == "D"
        got = client.get("/api/v1/me/preferences", headers=auth_headers).json()["data"]
        assert got["sound_variant"] == "D"

    def test_the_column_follows_the_brand_by_default(self):
        # On a database that ran the earlier sketches (NOT NULL DEFAULT 'D'),
        # the one-shot migration made it nullable with no stored default.
        col = query_one(
            "SELECT is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = 'user_preferences' AND column_name = 'sound_variant'",
        )
        assert col["is_nullable"] == "YES"
        assert col["column_default"] is None

    def test_choosing_the_brand_again_stores_null(self, client, auth_headers, registered_user):
        # Mi cuenta's "Sonido de la marca (recomendado)": PATCH null (or "brand").
        for back_to_brand in (None, "brand"):
            client.patch("/api/v1/me/preferences", json={"sound_variant": "D"}, headers=auth_headers)
            got = client.get("/api/v1/me/preferences", headers=auth_headers).json()["data"]
            assert (got["sound_variant"], got["sound_variant_choice"]) == ("D", "D")

            resp = client.patch("/api/v1/me/preferences", json={"sound_variant": back_to_brand},
                                headers=auth_headers)
            assert resp.status_code == 200, back_to_brand
            assert _row(registered_user["user"]["id"])["sound_variant"] is None
            data = resp.json()["data"]
            assert (data["sound_variant"], data["sound_variant_choice"]) == ("E", None)

    def test_leaving_sound_variant_out_is_not_a_null(self, client, auth_headers, registered_user):
        client.patch("/api/v1/me/preferences", json={"sound_variant": "F"}, headers=auth_headers)
        client.patch("/api/v1/me/preferences", json={"sound_volume": "medium"}, headers=auth_headers)
        assert _row(registered_user["user"]["id"])["sound_variant"] == "F"


def _migration(name):
    return next(sql for n, sql in _MIGRATIONS if n == name)


class TestFollowBrandMigration:
    """The one-shot step that undid the earlier sketches' NOT NULL DEFAULT 'D'.

    Run inside one transaction that is rolled back: two throwaway schemas, one
    in the legacy state the step is for, one left legacy to prove the lookup
    only looks at the schema it runs in.
    """

    @pytest.fixture
    def cur(self):
        with get_conn() as conn:
            c = conn.cursor()
            try:
                for schema in ("sound_mig_legacy", "sound_mig_other"):
                    c.execute(f"CREATE SCHEMA {schema}")
                    c.execute(
                        f"CREATE TABLE {schema}.user_preferences ("
                        " user_id TEXT PRIMARY KEY,"
                        " sound_variant TEXT NOT NULL DEFAULT 'D')"
                    )
                c.execute(
                    "INSERT INTO sound_mig_legacy.user_preferences VALUES "
                    "('default', 'D'), ('from_b', 'D'), ('chose_e', 'E'), ('chose_f', 'F')"
                )
                c.execute("SET LOCAL search_path TO sound_mig_legacy")
                yield c
            finally:
                conn.rollback()

    def _variants(self, cur):
        cur.execute("SELECT user_id, sound_variant FROM user_preferences ORDER BY user_id")
        return {r["user_id"]: r["sound_variant"] for r in cur.fetchall()}  # dict rows

    def test_legacy_column_follows_the_brand_and_explicit_choices_survive_reruns(self, cur):
        step = _migration("user_preferences_sound_variant_follow_brand")

        cur.execute(step)
        assert self._variants(cur) == {
            "default": None, "from_b": None, "chose_e": "E", "chose_f": "F",
        }
        cur.execute(
            "SELECT is_nullable, column_default FROM information_schema.columns "
            "WHERE table_schema = 'sound_mig_legacy' AND table_name = 'user_preferences' "
            "AND column_name = 'sound_variant'"
        )
        col = cur.fetchone()
        assert (col["is_nullable"], col["column_default"]) == ("YES", None)

        # After the step, somebody picks D on purpose. Migrations re-run on
        # every start; the next run must leave that D alone — even though
        # another schema still has a legacy NOT NULL column.
        cur.execute("UPDATE user_preferences SET sound_variant = 'D' WHERE user_id = 'default'")
        cur.execute(step)
        assert self._variants(cur)["default"] == "D"

        cur.execute(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'sound_mig_other' AND table_name = 'user_preferences' "
            "AND column_name = 'sound_variant'"
        )
        assert cur.fetchone()["is_nullable"] == "NO", "the step only touches the schema it runs in"
