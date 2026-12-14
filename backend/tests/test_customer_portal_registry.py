"""Registry checks for the customer portal (`backend/api/v1/customer_portal.py`).

Pure reads of the shared registries and sources, so a one-sided edit turns red:

* the portal's event / audit vocabulary is declared and its reason exists;
* the page copy and error codes exist in both languages;
* the tenant-erasure and export lists know the three tables, and no export
  carries a credential;
* the migrations never hold a plaintext token.

The routes, the token handling and the public whitelist are driven end to end
by `test_port_customer_portal.py`. No database is needed.
"""

import re
from pathlib import Path

import pytest

from backend.activity.events import EVENTS, REASONS
from backend.audit.catalog import LEGACY
from backend.inventory.customer_portal_migrations import MIGRATIONS
from backend.tenants import data_export

# Pure source and registry reads: they must run (and fail) with no database.
pytestmark = pytest.mark.offline

ROOT = Path(__file__).resolve().parents[2]
PORTAL = "\n".join((ROOT / "backend" / p).read_text(encoding="utf-8") for p in (
    "api/v1/customer_portal.py", "inventory/customer_portal_service.py"))
TRANSLATIONS = (ROOT / "Frontend" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")

PORTAL_EVENTS = sorted(a for a in EVENTS if a.startswith("customer_portal."))


def test_there_are_seven_portal_events():
    assert len(PORTAL_EVENTS) == 7


def test_the_warning_event_names_a_declared_reason():
    assert EVENTS["customer_portal.date_objected"].severity == "warning"
    assert "customer_date_objection" in REASONS
    assert '"customer_date_objection"' in PORTAL  # the service passes it


def _quote(key: str) -> str:
    return f"'{key}'"


def test_copy_exists_in_both_languages():
    def count(key: str) -> int:
        return len(re.findall(rf"^\s*'{re.escape(key)}':", TRANSLATIONS, re.MULTILINE))

    keys = [f"events.action.{a}" for a in PORTAL_EVENTS]
    keys += [f"audit.action.{LEGACY[a][1]}" for a in PORTAL_EVENTS]
    keys += ["audit.target.customer_portal_link", "events.reason.customer_date_objection"]
    codes = set(re.findall(r'"(customer_portal_[a-z_]+)"', PORTAL)) | {"too_many_attempts"}
    keys += [f"errors.{c}" for c in sorted(codes)]
    for key in keys:
        assert count(key) == 2, f"{key}: expected one es and one en entry, found {count(key)}"


def test_parameterised_error_codes_are_translated_with_their_params():
    for code, params in (("customer_portal_body_too_large", "{max_kb}"),
                         ("customer_portal_link_limit", "{max}")):
        for m in re.finditer(rf"'errors\.{code}':\s*'([^']*)'", TRANSLATIONS):
            assert params in m.group(1)


def test_migrations_never_hold_a_plaintext_token():
    ddl = " ".join(sql for _, sql in MIGRATIONS)
    assert "token_hash      TEXT NOT NULL UNIQUE" in ddl
    assert not re.search(r"\btoken\s+TEXT", ddl)
    names = [n for n, _ in MIGRATIONS]
    assert len(names) == len(set(names))
    for table in ("customer_portal_links", "customer_portal_promised_dates", "customer_portal_events"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in ddl
        assert "ON DELETE CASCADE" in ddl


def test_erasure_and_export_know_the_portal_tables():
    tables = ("customer_portal_events", "customer_portal_promised_dates", "customer_portal_links")
    for t in tables:
        assert t in data_export._DELETE_ORDER
    order = data_export._DELETE_ORDER
    assert order.index("customer_portal_events") < order.index("customer_portal_links")
    assert order.index("customer_portal_promised_dates") < order.index("committed_demand")
    specs = {name: cols for name, _table, cols in data_export._EXPORT_SPECS}
    for t in tables:
        assert t in specs
    assert "token_hash" not in specs["customer_portal_links"]
    assert "ip_hash" not in specs["customer_portal_events"]
