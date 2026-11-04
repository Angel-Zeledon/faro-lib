"""The table explorer lists a company's tables first and a hosted platform's own
schemas (Supabase `auth`, `storage`...) after them, instead of burying the
company's tables under ~20 `auth.*` rows.

Runs against the local test PostgreSQL, which doubles as a "customer database"
here: the helper schemas are created and dropped inside the test.
"""

from __future__ import annotations

import pytest
import sqlalchemy

from backend.config import settings
from backend.datasources import catalog

_COMPANY = "zz_company_shop"


@pytest.fixture
def customer_conn():
    engine = sqlalchemy.create_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(sqlalchemy.text(f"CREATE SCHEMA IF NOT EXISTS {_COMPANY}"))
        conn.execute(sqlalchemy.text("CREATE SCHEMA IF NOT EXISTS auth"))
        conn.execute(sqlalchemy.text(f"CREATE TABLE {_COMPANY}.sales (id int)"))
        conn.execute(sqlalchemy.text(f"CREATE TABLE {_COMPANY}.products (id int)"))
        for i in range(5):
            conn.execute(sqlalchemy.text(f"CREATE TABLE auth.zz_platform_{i} (id int)"))
    try:
        with engine.connect() as conn:
            yield conn
    finally:
        with engine.begin() as conn:
            conn.execute(sqlalchemy.text(f"DROP SCHEMA {_COMPANY} CASCADE"))
            conn.execute(sqlalchemy.text("DROP TABLE IF EXISTS " + ", ".join(
                f"auth.zz_platform_{i}" for i in range(5))))
        engine.dispose()


def test_company_tables_come_before_platform_tables(customer_conn):
    listing = catalog.list_tables(customer_conn, "postgresql")["tables"]
    flags = [t["platform"] for t in listing]
    assert flags == sorted(flags), "a platform table is listed before a company table"
    by_key = {(t["schema"], t["name"]): t for t in listing}
    assert by_key[(_COMPANY, "sales")]["platform"] is False
    assert by_key[("auth", "zz_platform_0")]["platform"] is True
    first_platform = flags.index(True)
    assert listing.index(by_key[(_COMPANY, "sales")]) < first_platform
    # Hidden by nothing: the platform's tables are still listed.
    assert sum(1 for t in listing if t["schema"] == "auth") >= 5


def test_the_row_cap_cuts_the_platform_tables_not_the_company_ones(customer_conn):
    full = catalog.list_tables(customer_conn, "postgresql")["tables"]
    company_count = sum(1 for t in full if not t["platform"])
    capped = catalog.list_tables(customer_conn, "postgresql", cap=company_count)
    assert capped["truncated"] is True
    assert len(capped["tables"]) == company_count
    assert not any(t["platform"] for t in capped["tables"])
    assert (_COMPANY, "sales") in {(t["schema"], t["name"]) for t in capped["tables"]}


def test_platform_schema_set_is_shared_and_case_insensitive():
    assert catalog.is_platform_schema("AUTH")
    assert catalog.is_platform_schema("storage")
    assert not catalog.is_platform_schema("public")
    assert not catalog.is_platform_schema(None)
