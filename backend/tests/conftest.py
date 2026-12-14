"""
Shared fixtures for all backend tests.

Isolation strategy:
  - session-scoped `client` — one FastAPI TestClient for the entire run
    (starts lifespan once: DB pool init + worker mocked out)
  - function-scoped `test_tenant` — unique tenant per test, CASCADE-deleted on teardown
  - All auth fixtures depend on `test_tenant`, so every test runs in isolation

Requires:
  - DATABASE_URL set in Backend/.env pointing to Supabase
  - forecasting_core is optional — mocked automatically if not installed
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from unittest import mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


def _inject_forecasting_core_mocks() -> None:
    """
    If forecasting_core is not installed, inject lightweight mock modules so that
    import-inside-function calls in runner.py and configuration.py don't ImportError.

    When the real package IS importable (this repo ships it as a sibling dir), do
    nothing — a blanket MagicMock would shadow real submodules like
    forecasting_core.data.profiler, making the inspect endpoint 503 and blocking
    the wizard state machine (DATASET_LOADED never advances → training 409).
    """
    try:
        import forecasting_core  # noqa: F401  — real package available
        return
    except Exception:
        pass

    if "forecasting_core" not in sys.modules:
        import types
        fc = mock.MagicMock()
        for mod in (
            "forecasting_core",
            "forecasting_core.engine",
            "forecasting_core.models",
            "forecasting_core.models.factory",
            "forecasting_core.config",
            "forecasting_core.config.config",
            "forecasting_core.monitoring",
            "forecasting_core.monitoring.drift",
        ):
            sys.modules[mod] = fc

        # forecasting_core.data.canonical needs real values — a plain MagicMock
        # breaks CanonicalColumnsRequest.validate_required() which does
        # `column in REQUIRED_FIELDS` and `FIELD_DEFAULTS.get(field)`.
        _canon = types.ModuleType("forecasting_core.data.canonical")
        _canon.REQUIRED_FIELDS = frozenset({"sku", "date", "demand"})
        _canon.FIELD_DEFAULTS = {
            "sku": None, "date": None, "demand": None,
            "store": "Tienda única", "region": "Sin región",
            "inventory": 0, "lead_time": 7,
            "price": None, "cost": None,
            "regular_price": None, "promo_price": None,
            "promo": None, "promo_type": None, "discount": None,
        }
        sys.modules["forecasting_core.data"] = mock.MagicMock()
        sys.modules["forecasting_core.data.canonical"] = _canon

_inject_forecasting_core_mocks()


def _check_db_reachable() -> str | None:
    """
    Returns None if the DB is reachable, or an error string if not.
    Called once at session start to gate all DB-dependent tests.
    """
    try:
        from backend.config import settings
        import psycopg2
        conn = psycopg2.connect(settings.database_url, connect_timeout=5)
        conn.close()
        return None
    except Exception as e:
        return str(e)


# Lazily evaluated once per test session
_DB_ERROR: str | None = "not_checked"


def _db_available() -> bool:
    global _DB_ERROR
    if _DB_ERROR == "not_checked":
        _DB_ERROR = _check_db_reachable()
    return _DB_ERROR is None


def pytest_collection_modifyitems(config, items):
    """Skip all tests that need DB if the DB is unreachable."""
    if _db_available():
        return
    skip_db = pytest.mark.skip(reason=f"DB unreachable: {_DB_ERROR}")
    for item in items:
        # Never skip: pure-Python generators, offline-marked tests, DB-free RAG tests
        if "TestSyntheticCSVGenerators" in str(item.nodeid):
            continue
        if "test_rag_security" in str(item.nodeid):
            continue
        if item.get_closest_marker("offline"):
            continue
        item.add_marker(skip_db)


# ── App / client ─────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def app():
    """FastAPI app with background worker suppressed."""
    with mock.patch("backend.workers.worker.start"):
        from backend.main import app as _app
        yield _app


@pytest.fixture(scope="session")
def client(app):
    """Single TestClient shared across the test session.

    Both outbound transports are patched here because the local .env carries
    REAL provider credentials (Resend, Twilio sandbox) — an unpatched test
    would bill/send for real. WhatsApp tests that assert delivery behavior
    monkeypatch `whatsapp._send` (or `send_whatsapp`) on top; transport tests
    target `whatsapp._transport_send`, mirroring the email convention.
    """
    with mock.patch("backend.notifications.email._send"), \
         mock.patch("backend.notifications.whatsapp._send"), \
         mock.patch("backend.notifications.sms._send"):
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c


@pytest.fixture(autouse=True)
def _testing_mode_is_declared_not_inherited():
    """Pin `TESTING_MODE` on, because the suite is written against it being on.

    The house rule is that a test which depends on a quota or a rate limit turns
    the mode off ITSELF (68 of them do). What was never pinned is the other
    direction: every other test assumed it was on, and inherited that from
    whatever `backend/.env` happened to say on the machine running them.

    On 2026-09-14 that file said `false`, and **34 tests went red accusing the
    warehouse split, the transfer lanes and the optimizer of being broken** —
    all eight affected files seed a second warehouse, and the free tier stops at
    one, so each died on `PLAN_LIMIT_REACHED` before reaching its subject. The
    fix was one line in a gitignored file nobody can see in `git status`, and
    finding it cost half an hour of blaming the most expensive code in the repo.

    Declaring it here makes the suite say what it needs instead of inheriting
    it. A test that wants the limits live still turns it off — that path is
    unchanged, and `test_tiers.py` and the chaos suites exercise it.
    """
    from backend.config import settings
    original = settings.testing_mode
    settings.testing_mode = True
    yield
    settings.testing_mode = original


@pytest.fixture(autouse=True)
def _sql_sources_may_reach_the_local_test_database():
    """The SQL data-source tests point a "customer database" at the test
    Postgres on 127.0.0.1 — a loopback address the SSRF policy refuses by
    default. Pinned on here (and declared, not inherited from .env); the
    tests of the policy itself turn it off."""
    from backend.config import settings
    original = settings.sql_sources_allow_private_hosts
    settings.sql_sources_allow_private_hosts = True
    yield
    settings.sql_sources_allow_private_hosts = original


@pytest.fixture(autouse=True)
def _forget_the_generated_encryption_key():
    """Drop the process-cached Fernet key between tests.

    `service_config/crypto.py` caches the key it reads or generates, because the
    alert loop encrypts inside a loop. Across tests that cache is a liar: one
    test sets `INTEGRATIONS_SECRET_KEY`, the next blanks it and gets the
    GENERATED key instead — a different one — so a secret stored by the first
    is no longer decryptable and the service silently reports itself
    unconfigured. That is correct behaviour and a terrible test fixture.
    """
    from backend.service_config import crypto
    crypto.reset_cache()
    yield
    crypto.reset_cache()


@pytest.fixture(autouse=True, scope="session")
def _db_pool_is_open():
    """Open the connection pool for the test session, whatever the test asks for.

    The pool used to be a side effect of the `client` fixture: TestClient's
    __enter__ fires FastAPI's startup, which calls init_pool. Any DB-touching
    test that does not request `client` therefore passed only when some earlier
    test had already built one. Run by node id it died in the `test_tenant`
    fixture with "DB pool not initialized — check DATABASE_URL in .env", which
    accuses an env var that is perfectly fine — measured on every test in
    test_notification_delivery_honesty.py, none of which take `client`.

    Guarded the same way workers/__main__.py guards it, and main.py's startup
    now reuses an already-open pool instead of replacing it.
    """
    from backend.config import settings
    from backend.db.connection import init_pool, pool_is_initialized

    if not pool_is_initialized() and settings.database_url:
        # Same ceiling the app opens at startup (backend/main.py:62), on purpose:
        # a stress test that fires 10 concurrent requests against a pool half
        # the production size measures a deployment nobody runs. It exhausted
        # at 10 and reported "connection pool exhausted" as if the product
        # could not take the load.
        init_pool(settings.database_url, min_conn=1, max_conn=20)
    yield


class _OfflineLLMMessages:
    """The `messages.create` surface, answering without a network call."""

    def create(self, model=None, max_tokens=1024, system=None, messages=None, **_):
        from backend.ai.local_llm import _ContentBlock, _LLMResponse, _Usage
        return _LLMResponse(
            content=[_ContentBlock(text="offline test narrative")],
            usage=_Usage(input_tokens=0, output_tokens=0),
        )


class _OfflineLLMClient:
    """Stands in for DeepSeek across the whole suite. See
    `_force_local_llm_in_tests` — no test may reach a billed API."""

    def __init__(self, *_a, **_k):
        self.messages = _OfflineLLMMessages()


@pytest.fixture(autouse=True, scope="session")
def _force_local_llm_in_tests():
    """
    backend/ai/local_llm.py::get_local_llm_client() returns a real DeepSeek
    client whenever DEEPSEEK_API_KEY is set in .env — the same .env the dev
    server reads, and it IS set on this machine. Without this, any test that
    reaches an AI call site fires a real, billed request, and stalls for a long
    time if that key's account has no credit (observed directly: a full-suite
    run died silently mid-test after several such calls each burned the
    client's retry/timeout budget). Autouse + session-scoped so every test is
    protected regardless of whether it uses the `client` fixture.

    The stub answers instead of raising, deliberately: consumers catch
    exceptions and fall back to rule-based text, so a raising stub would test
    the fallback everywhere and the LLM path nowhere. Tests that want the
    fallback pin `_get_client` to None themselves.
    """
    with mock.patch("backend.ai.local_llm.get_local_llm_client",
                    side_effect=lambda *a, **k: _OfflineLLMClient()):
        yield


@pytest.fixture(autouse=True)
def _company_ai_providers_stay_on_this_machine(request, monkeypatch):
    """A company's own AI provider (backend/ai/providers/) is called through
    `transport._resolve`. In the normal suite every address it resolves to
    must be loopback — the fake provider in `fake_llm_server.py` — so no test
    can bill a real OpenAI / Claude / Gemini key. The resolver's own refusals
    (private, metadata, DNS) still run first, so the SSRF tests see them.
    Opt out only with `@pytest.mark.live_llm` (skipped without real keys)."""
    if request.node.get_closest_marker("live_llm"):
        yield
        return
    import ipaddress
    from backend.ai.providers import transport
    real = transport._resolve

    def guarded(host, port, **kw):
        addresses = real(host, port, **kw)
        for ip in addresses:
            if not ipaddress.ip_address(str(ip)).is_loopback:
                raise RuntimeError(f"test tried to reach a real AI provider at {host} ({ip})")
        return addresses

    monkeypatch.setattr(transport, "_resolve", guarded)
    yield


@pytest.fixture(autouse=True)
def _no_background_accuracy_tracking(monkeypatch):
    """Every sales upload schedules a background accuracy reading
    (forecast_check/tracking.py). A daemon thread racing the next test's tenant
    teardown would make unrelated tests flaky, so the spawn is a no-op by
    default; the tracking tests call `track_dataset` directly or patch `_spawn`
    to run inline."""
    monkeypatch.setattr("backend.forecast_check.tracking._spawn", lambda fn: None)
    yield


@pytest.fixture(autouse=True)
def _default_whatsapp_bot_mode():
    """The dev .env may enable WHATSAPP_BOT_GENERIC_MODE (a stopgap while no
    hosted LLM is funded). Tests exercise the real smart bot, so force it off
    per test; the generic-mode tests opt in explicitly."""
    from backend.config import settings
    settings.whatsapp_bot_generic_mode = False
    yield


# ── Database helpers ──────────────────────────────────────────────────────────

@pytest.fixture
def test_tenant():
    """
    Creates a unique tenant before each test.
    Deletes it (CASCADE → users, sessions, jobs, datasets) on teardown.
    """
    from backend.tenants.service import create_tenant
    from backend.db.connection import execute
    name = f"pytest-{uuid4().hex[:10]}"
    tenant = create_tenant(name)
    yield tenant
    execute("DELETE FROM tenants WHERE id = %s", (tenant["id"],))


@pytest.fixture
def registered_user(test_tenant):
    """Admin user in test_tenant with verified email."""
    from backend.users import service as user_svc
    email = f"admin-{uuid4().hex[:8]}@example.com"
    password = "TestPass123!"
    user = user_svc.create_user(
        tenant_id=test_tenant["id"],
        email=email,
        password=password,
        role="admin",
        full_name="Test Admin",
    )
    user_svc.mark_verified(test_tenant["id"], user["id"])
    return {"user": user, "tenant": test_tenant, "password": password, "email": email}


@pytest.fixture
def auth_headers(client, registered_user):
    """Bearer auth headers for the test admin user."""
    resp = client.post("/api/v1/auth/login", json={
        "email": registered_user["email"],
        "password": registered_user["password"],
    })
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def analyst_user(test_tenant):
    """Analyst-role user in test_tenant."""
    from backend.users import service as user_svc
    email = f"analyst-{uuid4().hex[:8]}@example.com"
    password = "TestPass123!"
    user = user_svc.create_user(
        tenant_id=test_tenant["id"],
        email=email,
        password=password,
        role="analyst",
        full_name="Test Analyst",
    )
    user_svc.mark_verified(test_tenant["id"], user["id"])
    return {"user": user, "tenant": test_tenant, "password": password, "email": email}


@pytest.fixture
def analyst_headers(client, analyst_user):
    resp = client.post("/api/v1/auth/login", json={
        "email": analyst_user["email"],
        "password": analyst_user["password"],
    })
    assert resp.status_code == 200
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def viewer_user(test_tenant):
    """Viewer-role user in test_tenant."""
    from backend.users import service as user_svc
    email = f"viewer-{uuid4().hex[:8]}@pytest.example.com"
    password = "TestPass123!"
    user = user_svc.create_user(
        tenant_id=test_tenant["id"],
        email=email,
        password=password,
        role="viewer",
        full_name="Test Viewer",
    )
    user_svc.mark_verified(test_tenant["id"], user["id"])
    return {"user": user, "tenant": test_tenant, "password": password, "email": email}


@pytest.fixture
def viewer_headers(client, viewer_user):
    resp = client.post("/api/v1/auth/login", json={
        "email": viewer_user["email"],
        "password": viewer_user["password"],
    })
    assert resp.status_code == 200
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def make_tenant_user_headers(client):
    """
    Factory fixture for entitlements tests: creates a fresh tenant in a given
    trial state, plus a verified user with a given role, and returns login
    headers for that user.

    make_tenant_user_headers(role="analyst", expired_trial=False,
                             return_tenant_id=False)

    Every tenant created through the factory is tracked and CASCADE-deleted
    on teardown, mirroring `test_tenant`.
    """
    from backend.tenants.service import create_tenant
    from backend.db.connection import execute
    from backend.users import service as user_svc

    created_tenant_ids: list[str] = []

    def _make(role="analyst", expired_trial=False, return_tenant_id=False):
        tenant = create_tenant(f"pytest-{uuid4().hex[:10]}")
        tenant_id = tenant["id"]
        created_tenant_ids.append(tenant_id)

        if expired_trial:
            trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
        else:
            trial_ends_at = None
        execute(
            "UPDATE tenants SET trial_ends_at=%s WHERE id=%s",
            (trial_ends_at, tenant_id),
        )

        email = f"{role}-{uuid4().hex[:8]}@example.com"
        password = "TestPass123!"
        user = user_svc.create_user(
            tenant_id=tenant_id,
            email=email,
            password=password,
            role=role,
            full_name="Test User",
        )
        user_svc.mark_verified(tenant_id, user["id"])

        resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200, resp.text
        token = resp.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        if return_tenant_id:
            return headers, tenant_id
        return headers

    yield _make

    for tid in created_tenant_ids:
        execute("DELETE FROM tenants WHERE id = %s", (tid,))


# ── Resource helpers ──────────────────────────────────────────────────────────

@pytest.fixture
def test_session(client, auth_headers):
    """DRAFT session owned by registered_user. Cleaned up by test_tenant CASCADE."""
    resp = client.post(
        "/api/v1/sessions",
        json={"name": f"pytest-session-{uuid4().hex[:6]}", "description": "automated"},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    return resp.json()["data"]


@pytest.fixture
def csv_bytes():
    """Synthetic 5-SKU × 60-day CSV as bytes."""
    from tests.fixtures.synthetic_data import generate_csv_bytes
    return generate_csv_bytes(n_skus=5, n_days=60)


@pytest.fixture
def uploaded_dataset(client, auth_headers, csv_bytes):
    """Uploads a CSV and returns the dataset metadata dict."""
    resp = client.post(
        "/api/v1/datasets",
        files={"file": ("test_sales.csv", csv_bytes, "text/csv")},
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


@pytest.fixture
def configured_session(client, auth_headers, test_session, uploaded_dataset):
    """
    Session with dataset attached and all wizard steps completed
    (columns + features + models configured).
    Status: MODELS_CONFIGURED — ready for training trigger.
    """
    sid = test_session["id"]

    # Attach dataset
    client.post(
        f"/api/v1/sessions/{sid}/dataset",
        json={"dataset_id": uploaded_dataset["id"]},
        headers=auth_headers,
    )

    # Inspect — required to advance DATASET_LOADED → INSPECTED before columns
    # config can transition the wizard state machine.
    client.get(f"/api/v1/sessions/{sid}/inspect", headers=auth_headers)

    # Columns
    client.post(
        f"/api/v1/sessions/{sid}/configure/columns",
        json={"date_column": "date", "target_column": "sales", "sku_column": "sku"},
        headers=auth_headers,
    )

    # Features
    client.post(
        f"/api/v1/sessions/{sid}/configure/features",
        json={"lags": [1, 7], "rolling": [7], "diffs": [1], "calendar": True},
        headers=auth_headers,
    )

    # Models
    client.post(
        f"/api/v1/sessions/{sid}/configure/models",
        json={"mode": "selected", "selected_models": ["lightgbm"]},
        headers=auth_headers,
    )

    resp = client.get(f"/api/v1/sessions/{sid}", headers=auth_headers)
    return resp.json()["data"]


@pytest.fixture
def completed_session(configured_session, registered_user):
    """
    Session with synthetic training results seeded directly into the DB.
    Status: COMPLETED — use to test results/forecast endpoints.
    """
    from tests.fixtures.synthetic_data import seed_completed_session
    tid = registered_user["tenant"]["id"]
    sid = configured_session["id"]
    seed_completed_session(tid, sid, n_skus=3)
    return {**configured_session, "status": "COMPLETED"}


@pytest.fixture
def no_review_period(monkeypatch):
    """Plan with no order cadence (the pre-2026-12-07 arithmetic) for tests
    whose subject is something else — committed orders, consensus, events,
    lead time — and whose expected numbers are worked by hand over the lead
    time alone. The cadence (declared > learned > assumed weekly) has its own
    tests in test_supplier_review_period.py; this keeps the others about
    their own subject. Opt in per file with
    `pytestmark = pytest.mark.usefixtures("no_review_period")`."""
    from backend.inventory import service as inv_svc
    monkeypatch.setattr(inv_svc, "DEFAULT_REVIEW_PERIOD_DAYS", 0)


@pytest.fixture
def no_lead_time_spread(monkeypatch):
    """Plan with no ASSUMED lead-time spread (the pre-2026-12-13 arithmetic,
    where a supplier with no declared or learned spread got sigma_L = 0) for
    tests whose subject is something else and whose expected cushion is worked
    by hand without it. A declared or learned spread still applies. The
    assumption itself (DEFAULT_LEAD_TIME_CV x L, provenance `default`) is
    pinned in test_inventory_position_signal.py. Opt in per file with
    `pytestmark = pytest.mark.usefixtures("no_lead_time_spread")`."""
    from backend.inventory import service as inv_svc
    monkeypatch.setattr(inv_svc, "DEFAULT_LEAD_TIME_CV", 0.0)


@pytest.fixture(autouse=True)
def tenant_zone_is_the_machines(request, monkeypatch):
    """Every test's tenant lives in the machine's own time zone.

    The semáforo's "today" is the TENANT's calendar day (`service.tenant_today`,
    default zone America/Costa_Rica), while tests build their dates with
    `date.today()`, the machine's. Between midnight in one zone and midnight in
    the other the two disagree by a day, and a date-built expectation flakes.
    Pinning the zone to the machine's makes them one clock (and keeps offline
    tests off the database the zone is read from). A test about the zone itself
    opts out with `@pytest.mark.real_tenant_zone`."""
    if request.node.get_closest_marker("real_tenant_zone"):
        return
    from backend.inventory import service as inv_svc
    local_zone = datetime.now().astimezone().tzinfo
    monkeypatch.setattr(inv_svc, "_tenant_zone", lambda _tenant_id: local_zone)
