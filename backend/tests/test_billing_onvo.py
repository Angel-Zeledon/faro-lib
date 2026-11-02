"""ONVO billing against a real database.

ONVO is the one provider whose word we never take from a request: its webhooks
carry only a static shared secret, and the payment happens in ONVO's iframe in
the browser. So every path here — the payer's return (`/billing/onvo/confirm`),
the webhook and the hourly sweep — must read the subscription from ONVO's API
(faked here by `OnvoFake`, shaped like the real test-API answers recorded on
2026-11-02) and apply THAT. The tests assert the database: `tenants.tier`,
`billing_subscriptions`, `billing_events`, the audit rows.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.billing import onvo_api, providers, service as billing_svc, webhooks
from backend.db.connection import execute, query, query_one

API = "/api/v1/billing"
PRICE = "cmpriceFULL0001"
PRICE_MAX = "cmpriceMAX00001"
WH_SECRET = "webhook_secret_pytest_onvo"
FUTURE = datetime.now(timezone.utc) + timedelta(days=25)


# ── Fixtures ─────────────────────────────────────────────────────────────────

def _clean():
    from backend.service_config import store
    execute("DELETE FROM service_config WHERE service = 'billing'")
    store.invalidate()


@pytest.fixture(autouse=True)
def _billing_rows_are_removed(client):
    _clean()
    yield
    execute("DELETE FROM billing_events WHERE tenant_id IS NULL "
            "OR tenant_id NOT IN (SELECT id FROM tenants)")
    _clean()


def _settings(monkeypatch, **values):
    for key, value in values.items():
        monkeypatch.setattr(f"backend.config.settings.{key}", value)


@pytest.fixture
def onvo_on(monkeypatch):
    """ONVO configured (webhook secret included), Stripe and PayPal off."""
    _settings(monkeypatch,
              stripe_secret_key="", stripe_webhook_secret="", stripe_price_id_full="",
              paypal_client_id="", paypal_client_secret="", paypal_webhook_id="",
              paypal_plan_id_full="", paypal_mode="sandbox",
              onvo_secret_key="onvo_test_secret_key_pytest",
              onvo_publishable_key="onvo_test_publishable_key_pytest",
              onvo_webhook_secret=WH_SECRET, onvo_price_id_full=PRICE,
              onvo_price_id_max=PRICE_MAX, stripe_price_id_max="", paypal_plan_id_max="",
              billing_price_usd_full=59.0, billing_price_usd_max=199.0)
    return True


class OnvoFake:
    """What ONVO 'holds' per subscription, and every call made to it."""

    def __init__(self, monkeypatch):
        self.subs: dict[str, dict] = {}
        self.calls: list[str] = []
        self.created_customers = 0
        self._clock = datetime.now(timezone.utc) - timedelta(hours=1)
        monkeypatch.setattr(onvo_api, "get_subscription", self._get)
        monkeypatch.setattr(onvo_api, "create_customer", self._customer)
        monkeypatch.setattr(onvo_api, "create_subscription", self._create)
        monkeypatch.setattr(onvo_api, "set_cancel_at_period_end", self._cancel)

    def _tick(self) -> str:
        self._clock += timedelta(seconds=1)
        return self._clock.isoformat().replace("+00:00", "Z")

    def _get(self, cfg, sub_id):
        self.calls.append(f"get:{sub_id}")
        if sub_id not in self.subs:
            raise providers.ProviderError("onvo", "subscription", 404)
        return dict(self.subs[sub_id])

    def _customer(self, cfg, *, name, email):
        self.calls.append("customer")
        self.created_customers += 1
        return f"cmcus{uuid4().hex[:12]}"

    def _create(self, cfg, *, tenant_id, customer_id, price_id):
        self.calls.append(f"create:{price_id}")
        sid = f"cmsub{uuid4().hex[:12]}"
        self.set(sid, tenant_id, status="incomplete", customer=customer_id, price=price_id)
        return dict(self.subs[sid])

    def _cancel(self, cfg, sub_id, value):
        self.calls.append(f"cancel:{sub_id}:{value}")
        self.subs[sub_id]["cancelAtPeriodEnd"] = bool(value)
        self.subs[sub_id]["updatedAt"] = self._tick()
        return dict(self.subs[sub_id])

    def set(self, sub_id, tenant_id, status="active", price=None, customer=None, **extra):
        """The shape ONVO's API really answers (trimmed)."""
        obj = {
            "id": sub_id, "status": status, "mode": "test",
            "customerId": customer or self.subs.get(sub_id, {}).get("customerId")
                          or f"cmcus{tenant_id[-8:]}",
            "currentPeriodEnd": FUTURE.isoformat().replace("+00:00", "Z"),
            "cancelAtPeriodEnd": None, "canceledAt": None, "endedAt": None,
            "metadata": {"tenant_id": tenant_id},
            "items": [{"priceId": price or (self.subs.get(sub_id, {}).get("items") or [{}])[0]
                       .get("priceId") or PRICE, "quantity": 1}],
            "updatedAt": self._tick(),
        }
        obj.update(extra)
        self.subs[sub_id] = obj
        return obj


@pytest.fixture
def onvo(monkeypatch):
    return OnvoFake(monkeypatch)


def _tier(tenant_id):
    return query_one("SELECT tier, tier_source FROM tenants WHERE id = %s", (tenant_id,))


def _subs(tenant_id):
    return query("SELECT * FROM billing_subscriptions WHERE tenant_id = %s AND provider = 'onvo' "
                 "ORDER BY created_at", (tenant_id,))


def _onvo_event_count() -> int:
    # The database is shared with a local app: count, never expect zero.
    return query_one("SELECT COUNT(*) AS n FROM billing_events WHERE provider = 'onvo'")["n"]


def _checkout(client, headers):
    return client.post(f"{API}/checkout", json={"provider": "onvo"}, headers=headers)


def _webhook(client, payload, secret=WH_SECRET):
    headers = {"Content-Type": "application/json"}
    if secret is not None:
        headers["X-Webhook-Secret"] = secret
    return client.post(f"{API}/onvo/webhook", content=json.dumps(payload).encode(),
                       headers=headers)


def _paid_via_checkout(client, auth_headers, onvo, tid) -> str:
    """Checkout, ONVO takes the money, the payer returns: the tenant pays."""
    r = _checkout(client, auth_headers)
    assert r.status_code == 200, r.text
    sid = r.json()["data"]["onvo"]["subscription_id"]
    onvo.set(sid, tid, status="active")
    r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert _tier(tid) == {"tier": "pro", "tier_source": "billing"}
    return sid


# ── Configuration (pure) ─────────────────────────────────────────────────────

class _Cfg:
    def __init__(self, **kw):
        base = dict(
            stripe_secret_key="", stripe_webhook_secret="", stripe_price_id_full="",
            paypal_client_id="", paypal_client_secret="", paypal_webhook_id="",
            paypal_plan_id_full="", paypal_mode="sandbox", billing_price_usd_full=59.0,
            onvo_secret_key="", onvo_publishable_key="", onvo_webhook_secret="",
            onvo_price_id_full="", onvo_price_id_max="",
            stripe_price_id_max="", paypal_plan_id_max="", billing_price_usd_max=0.0,
        )
        base.update(kw)
        self.__dict__.update(base)


ONVO_ON = dict(onvo_secret_key="onvo_test_secret_key_x",
               onvo_publishable_key="onvo_test_publishable_key_x",
               onvo_price_id_full="cmprice")


class TestOnvoConfig:

    def test_three_fields_turn_onvo_on_and_the_webhook_secret_is_optional(self):
        cfg = providers.load(_Cfg(**ONVO_ON))
        assert cfg.enabled_providers() == ["onvo"]
        assert cfg.onvo_mode == "test"

    def test_nothing_set_names_the_three_variables(self):
        assert set(providers.load(_Cfg()).missing("onvo")) == {
            "ONVO_SECRET_KEY", "ONVO_PUBLISHABLE_KEY", "ONVO_PRICE_ID_FULL"}

    def test_keys_swapped_or_from_another_provider_are_refused(self):
        swapped = providers.load(_Cfg(**{**ONVO_ON,
                                         "onvo_secret_key": "onvo_test_publishable_key_x",
                                         "onvo_publishable_key": "onvo_test_secret_key_x"}))
        assert not swapped.is_configured("onvo")
        assert set(swapped.missing("onvo")) == {"ONVO_SECRET_KEY", "ONVO_PUBLISHABLE_KEY"}
        stripe_key = providers.load(_Cfg(**{**ONVO_ON, "onvo_secret_key": "sk_test_abc"}))
        assert stripe_key.missing("onvo") == ["ONVO_SECRET_KEY"]

    def test_a_test_key_with_a_live_key_is_off(self):
        mixed = providers.load(_Cfg(**{**ONVO_ON,
                                       "onvo_publishable_key": "onvo_live_publishable_key_x"}))
        assert not mixed.is_configured("onvo")
        assert set(mixed.missing("onvo")) == {"ONVO_SECRET_KEY", "ONVO_PUBLISHABLE_KEY"}

    def test_missing_names_never_carry_a_value(self):
        cfg = providers.load(_Cfg(onvo_secret_key="onvo_live_secret_key_SENSITIVE"))
        assert all("SENSITIVE" not in n for n in cfg.missing("onvo"))


class TestOnvoNormalize:

    def test_a_fresh_subscription_is_pending_and_names_its_tenant(self):
        n = onvo_api.normalize_subscription({
            "id": "cmsub1", "status": "incomplete", "customerId": "cmcus1",
            "cancelAtPeriodEnd": None, "currentPeriodEnd": "2026-12-02T15:10:22.803Z",
            "endedAt": None, "metadata": {"tenant_id": "t1"},
            "items": [{"priceId": "cmprice"}], "updatedAt": "2026-11-02T15:10:22.862Z",
        })
        assert n["status"] == "incomplete"
        assert n["cancel_at_period_end"] is False      # null at ONVO, never None here
        assert (n["tenant_id"], n["plan"], n["provider_customer_id"]) == ("t1", "cmprice", "cmcus1")
        assert n["current_period_end"] == datetime(2026, 12, 2, 15, 10, 22, 803000, tzinfo=timezone.utc)

    def test_cancelled_at_once_keeps_the_paid_period(self):
        """ONVO's DELETE: canceled, canceledAt now, endedAt null. The period
        already paid stays the customer's (entitlement: until period end)."""
        from backend.billing.entitlement import SubscriptionState, grants_access
        n = onvo_api.normalize_subscription({
            "id": "cmsub1", "status": "canceled", "customerId": "c",
            "canceledAt": datetime.now(timezone.utc).isoformat(), "endedAt": None,
            "currentPeriodEnd": FUTURE.isoformat(), "updatedAt": FUTURE.isoformat(),
        })
        assert n["ended_at"] is None
        state = SubscriptionState(status=n["status"], current_period_end=n["current_period_end"],
                                  ended_at=n["ended_at"])
        now = datetime.now(timezone.utc)
        assert grants_access(state, now)
        assert not grants_access(state, FUTURE + timedelta(seconds=1))

    def test_an_id_that_is_not_an_onvo_id_never_reaches_a_url(self):
        assert not onvo_api.valid_id("../customers")
        assert not onvo_api.valid_id("abc?x=1")
        with pytest.raises(providers.ProviderError):
            onvo_api.get_subscription(providers.load(_Cfg(**ONVO_ON)), "../../x")


# ── Checkout ─────────────────────────────────────────────────────────────────

class TestOnvoCheckout:

    def test_viewer_and_analyst_are_refused_and_nothing_is_created(
        self, client, viewer_headers, analyst_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        for headers in (viewer_headers, analyst_headers):
            assert _checkout(client, headers).status_code == 403
        assert onvo.calls == []
        assert _subs(tid) == []
        assert billing_svc.customer_id_for(tid, "onvo") is None

    def test_an_admin_gets_what_the_payment_frame_needs_and_the_tier_does_not_move(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        r = _checkout(client, auth_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["provider"] == "onvo" and data["url"] is None
        frame = data["onvo"]
        assert frame["public_key"] == "onvo_test_publishable_key_pytest"
        assert frame["sdk_url"] == "https://sdk.onvopay.com/sdk.js"
        assert frame["mode"] == "test"
        assert "onvo_test_secret_key_pytest" not in r.text      # never the secret
        rows = _subs(tid)
        assert [(x["provider_subscription_id"], x["status"]) for x in rows] == [
            (frame["subscription_id"], "incomplete")]
        assert billing_svc.customer_id_for(tid, "onvo") == frame["customer_id"]
        assert onvo.subs[frame["subscription_id"]]["metadata"] == {"tenant_id": tid}
        # Opening the payment frame is not paying.
        assert _tier(tid)["tier"] == "free"
        assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                     "AND action = 'audit.billing.checkout_started'", (tid,))

    def test_a_second_click_pays_the_same_subscription(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        first = _checkout(client, auth_headers).json()["data"]["onvo"]
        second = _checkout(client, auth_headers).json()["data"]["onvo"]
        assert first["subscription_id"] == second["subscription_id"]
        assert onvo.calls.count(f"create:{PRICE}") == 1
        assert onvo.created_customers == 1
        assert len(_subs(tid)) == 1

    def test_a_click_after_paying_unseen_applies_the_payment_instead_of_selling_twice(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        """The payer closed the tab before the return was confirmed, then
        clicked 'buy' again: ONVO says it is paid, so nothing is sold twice."""
        tid = registered_user["tenant"]["id"]
        sid = _checkout(client, auth_headers).json()["data"]["onvo"]["subscription_id"]
        onvo.set(sid, tid, status="active")
        r = _checkout(client, auth_headers)
        assert r.status_code == 409
        assert r.json()["error_code"] == "billing_subscription_active"
        assert onvo.calls.count(f"create:{PRICE}") == 1
        assert _tier(tid) == {"tier": "pro", "tier_source": "billing"}

    def test_max_is_sold_on_its_own_price_and_lands_on_max(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        r = client.post(f"{API}/checkout", json={"provider": "onvo", "plan": "max"},
                        headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["plan"] == "max"
        sid = r.json()["data"]["onvo"]["subscription_id"]
        assert f"create:{PRICE_MAX}" in onvo.calls
        assert _subs(tid)[0]["plan"] == PRICE_MAX
        onvo.set(sid, tid, status="active")
        r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert _tier(tid) == {"tier": "max", "tier_source": "billing"}

    def test_a_pending_pro_is_never_reused_for_a_max_click(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        pro = _checkout(client, auth_headers).json()["data"]["onvo"]["subscription_id"]
        r = client.post(f"{API}/checkout", json={"provider": "onvo", "plan": "max"},
                        headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["onvo"]["subscription_id"] != pro
        assert sorted(x["plan"] for x in _subs(tid)) == sorted([PRICE, PRICE_MAX])

    def test_max_without_an_onvo_max_price_is_refused(
        self, client, auth_headers, registered_user, onvo_on, onvo, monkeypatch,
    ):
        _settings(monkeypatch, onvo_price_id_max="")
        r = client.post(f"{API}/checkout", json={"provider": "onvo", "plan": "max"},
                        headers=auth_headers)
        assert r.status_code == 409
        assert r.json()["error_code"] == "billing_plan_not_available"
        assert onvo.calls == []

    def test_an_onvo_outage_is_a_stated_502_and_records_nothing(
        self, client, auth_headers, registered_user, onvo_on, monkeypatch,
    ):
        tid = registered_user["tenant"]["id"]

        def _down(cfg, **kw):
            raise providers.ProviderError("onvo", "customer", kind="unreachable")
        monkeypatch.setattr(onvo_api, "create_customer", _down)
        r = _checkout(client, auth_headers)
        assert r.status_code == 502
        assert r.json()["error_code"] == "billing_provider_unavailable"
        assert _subs(tid) == []
        assert "onvo_test_secret_key_pytest" not in r.text

    def test_onvo_off_is_a_stated_refusal(
        self, client, auth_headers, registered_user, onvo_on, onvo, monkeypatch,
    ):
        _settings(monkeypatch, onvo_price_id_full="")
        r = _checkout(client, auth_headers)
        assert r.status_code == 409
        assert r.json()["error_code"] == "billing_provider_not_configured"
        assert "ONVO_PRICE_ID_FULL" in r.json()["error_params"]["missing"]
        assert onvo.calls == []


# ── The payer's return ───────────────────────────────────────────────────────

class TestOnvoConfirm:

    def test_paid_at_onvo_makes_the_tenant_paid_and_records_the_state_once(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _paid_via_checkout(client, auth_headers, onvo, tid)
        events = query("SELECT event_id, event_type, outcome FROM billing_events "
                       "WHERE tenant_id = %s", (tid,))
        assert len(events) == 1
        assert events[0]["event_id"].startswith(f"state:{sid}:")
        assert (events[0]["event_type"], events[0]["outcome"]) == ("confirm", "applied_tier_changed")
        assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                     "AND action = 'billing.plan_activated'", (tid,))
        assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                     "AND action = 'audit.billing.payment_checked'", (tid,))
        # The same state asked again is the same event: nothing new.
        r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["outcome"] == "duplicate"
        assert len(query("SELECT 1 FROM billing_events WHERE tenant_id = %s", (tid,))) == 1

    def test_the_browsers_word_is_not_evidence(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        """onSuccess fired, but ONVO says the subscription is still unpaid."""
        tid = registered_user["tenant"]["id"]
        sid = _checkout(client, auth_headers).json()["data"]["onvo"]["subscription_id"]
        r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid}, headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["data"]["tier"] == "free"
        assert _tier(tid)["tier"] == "free"
        assert _subs(tid)[0]["status"] == "incomplete"

    def test_a_viewer_cannot_confirm(
        self, client, auth_headers, viewer_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _checkout(client, auth_headers).json()["data"]["onvo"]["subscription_id"]
        onvo.set(sid, tid, status="active")
        r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid}, headers=viewer_headers)
        assert r.status_code == 403
        assert _tier(tid)["tier"] == "free"
        assert query("SELECT 1 FROM billing_events WHERE tenant_id = %s", (tid,)) == []

    def test_another_tenants_subscription_cannot_be_confirmed_here(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        """Somebody pastes a paid subscription id of another company: refused
        without even asking ONVO, and neither company changes."""
        from backend.tenants.service import create_tenant
        other = create_tenant(f"other-{uuid4().hex[:6]}")
        try:
            sid = f"cmsub{uuid4().hex[:12]}"
            billing_svc.record_pending_subscription(other["id"], "onvo", sid, status="incomplete")
            onvo.set(sid, other["id"], status="active")
            tid = registered_user["tenant"]["id"]
            r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid},
                            headers=auth_headers)
            assert r.status_code == 404
            assert r.json()["error_code"] == "billing_no_subscription"
            assert f"get:{sid}" not in onvo.calls
            assert _tier(tid)["tier"] == "free"
            assert _tier(other["id"])["tier"] == "free"
            assert query("SELECT 1 FROM billing_events WHERE event_id LIKE %s", (f"%{sid}%",)) == []
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))

    def test_an_onvo_outage_on_return_is_a_502_and_the_sweep_catches_up(
        self, client, auth_headers, registered_user, onvo_on, onvo, monkeypatch,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _checkout(client, auth_headers).json()["data"]["onvo"]["subscription_id"]
        onvo.set(sid, tid, status="active")
        real_get = onvo_api.get_subscription

        def _down(cfg, sub_id):
            raise providers.ProviderError("onvo", "subscription", kind="unreachable")
        monkeypatch.setattr(onvo_api, "get_subscription", _down)
        r = client.post(f"{API}/onvo/confirm", json={"subscription_id": sid}, headers=auth_headers)
        assert r.status_code == 502
        assert _tier(tid)["tier"] == "free"
        # The pending row was not lost: the hourly sweep reads it later.
        monkeypatch.setattr(onvo_api, "get_subscription", real_get)
        assert webhooks.refresh_onvo_all(providers.load()) >= 1
        assert _tier(tid) == {"tier": "pro", "tier_source": "billing"}


# ── Webhook: a hint, never the evidence ──────────────────────────────────────

class TestOnvoWebhook:

    def test_without_a_webhook_secret_every_delivery_is_refused(
        self, client, registered_user, onvo_on, onvo, monkeypatch,
    ):
        _settings(monkeypatch, onvo_webhook_secret="")
        before = _onvo_event_count()
        r = _webhook(client, {"type": "subscription.renewal.succeeded",
                              "data": {"id": "cminv1", "subscriptionId": "cmsubX"}})
        assert r.status_code == 503
        assert onvo.calls == []
        assert _onvo_event_count() == before

    @pytest.mark.parametrize("secret", [None, "", "webhook_secret_wrong"])
    def test_a_wrong_or_missing_secret_is_400_and_nothing_is_read_or_written(
        self, client, registered_user, onvo_on, onvo, secret,
    ):
        tid = registered_user["tenant"]["id"]
        sid = f"cmsub{uuid4().hex[:12]}"
        onvo.set(sid, tid, status="active")
        before = _onvo_event_count()
        r = _webhook(client, {"type": "subscription.renewal.succeeded",
                              "data": {"id": "cminv1", "subscriptionId": sid}}, secret=secret)
        assert r.status_code == 400
        assert onvo.calls == []
        assert _tier(tid)["tier"] == "free"
        assert _onvo_event_count() == before

    def test_the_payload_is_ignored_and_onvo_is_asked(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        """A renewal 'succeeded' payload, while ONVO's API says past_due: the
        API wins, the tenant keeps paid inside the grace and is warned."""
        tid = registered_user["tenant"]["id"]
        sid = _paid_via_checkout(client, auth_headers, onvo, tid)
        onvo.set(sid, tid, status="past_due")
        r = _webhook(client, {"type": "subscription.renewal.succeeded",
                              "data": {"id": "cminv2", "status": "paid", "subscriptionId": sid}})
        assert r.status_code == 200, r.text
        row = _subs(tid)[0]
        assert row["status"] == "past_due" and row["past_due_since"] is not None
        assert _tier(tid)["tier"] == "pro"
        assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                     "AND action = 'billing.payment_failed'", (tid,))

    def test_a_payment_intent_finds_its_tenant_by_customer(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _checkout(client, auth_headers).json()["data"]["onvo"]["subscription_id"]
        customer = billing_svc.customer_id_for(tid, "onvo")
        onvo.set(sid, tid, status="active")
        r = _webhook(client, {"type": "payment-intent.succeeded",
                              "data": {"id": "cmpi1", "customerId": customer}})
        assert r.status_code == 200, r.text
        assert _tier(tid) == {"tier": "pro", "tier_source": "billing"}

    def test_another_products_subscription_in_the_same_account_is_never_applied(
        self, client, registered_user, onvo_on, onvo,
    ):
        """The ONVO account may sell other products. A subscription we never
        opened, to another price, is recorded and ignored — even when its
        metadata names one of our tenants."""
        tid = registered_user["tenant"]["id"]
        sid = f"cmsub{uuid4().hex[:12]}"
        onvo.set(sid, tid, status="active", price="cmpriceOTHERPRODUCT")
        r = _webhook(client, {"type": "subscription.renewal.succeeded",
                              "data": {"id": "cminv9", "subscriptionId": sid}})
        assert r.status_code == 200
        assert r.json()["outcome"] == "ignored_foreign_price"
        assert _tier(tid)["tier"] == "free"
        assert _subs(tid) == []

    def test_an_unhandled_type_is_recorded_once_and_changes_nothing(
        self, client, registered_user, onvo_on, onvo,
    ):
        payload = {"type": "mobile-transfer.received", "data": {"id": "cmmt1"}}
        assert _webhook(client, payload).json()["outcome"] == "ignored_unhandled_type"
        assert _webhook(client, payload).json()["outcome"] == "duplicate"
        assert onvo.calls == []
        rows = query("SELECT outcome FROM billing_events WHERE provider = 'onvo' "
                     "AND event_id = 'mobile-transfer.received:cmmt1'")
        assert [r["outcome"] for r in rows] == ["ignored_unhandled_type"]

    def test_an_older_state_read_late_never_overwrites_a_newer_one(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _paid_via_checkout(client, auth_headers, onvo, tid)
        newer = onvo.subs[sid]["updatedAt"]
        old = (datetime.fromisoformat(newer.replace("Z", "+00:00")) - timedelta(minutes=5))
        onvo.subs[sid] = {**onvo.subs[sid], "status": "unpaid",
                          "updatedAt": old.isoformat().replace("+00:00", "Z")}
        r = _webhook(client, {"type": "subscription.renewal.failed",
                              "data": {"subscriptionId": sid}})
        assert r.status_code == 200
        assert r.json()["outcome"] == "stale_ignored"
        assert _subs(tid)[0]["status"] == "active"
        assert _tier(tid)["tier"] == "pro"


# ── Managing it: cancel / resume (ONVO has no portal) ────────────────────────

class TestOnvoCancel:

    def test_viewer_denied_admin_schedules_the_end_and_keeps_paid_until_then(
        self, client, auth_headers, viewer_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _paid_via_checkout(client, auth_headers, onvo, tid)
        r = client.post(f"{API}/onvo/cancel", json={"cancel_at_period_end": True},
                        headers=viewer_headers)
        assert r.status_code == 403
        assert not any(c.startswith("cancel:") for c in onvo.calls)
        assert _subs(tid)[0]["cancel_at_period_end"] is False

        r = client.post(f"{API}/onvo/cancel", json={"cancel_at_period_end": True},
                        headers=auth_headers)
        assert r.status_code == 200, r.text
        assert f"cancel:{sid}:True" in onvo.calls
        row = _subs(tid)[0]
        assert row["cancel_at_period_end"] is True
        assert _tier(tid)["tier"] == "pro"
        assert r.json()["data"]["subscription"]["access_until"] is not None
        assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                     "AND action = 'audit.billing.cancellation_changed'", (tid,))
        # The period runs out: the sweep drops the plan, deletes nothing.
        decision = billing_svc.reconcile_tenant(tid, now=FUTURE + timedelta(hours=1))
        assert decision.changed and decision.tier == "free"
        assert _subs(tid)

    def test_resume_undoes_the_scheduled_end(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _paid_via_checkout(client, auth_headers, onvo, tid)
        client.post(f"{API}/onvo/cancel", json={"cancel_at_period_end": True}, headers=auth_headers)
        r = client.post(f"{API}/onvo/cancel", json={"cancel_at_period_end": False},
                        headers=auth_headers)
        assert r.status_code == 200, r.text
        assert f"cancel:{sid}:False" in onvo.calls
        assert _subs(tid)[0]["cancel_at_period_end"] is False
        assert r.json()["data"]["can_manage"] is True

    def test_nothing_to_cancel_is_404_and_onvo_is_not_called(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        r = client.post(f"{API}/onvo/cancel", json={"cancel_at_period_end": True},
                        headers=auth_headers)
        assert r.status_code == 404
        assert onvo.calls == []

    def test_the_portal_says_onvo_is_managed_in_the_app(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        _paid_via_checkout(client, auth_headers, onvo, tid)
        status = client.get(f"{API}/status", headers=auth_headers).json()["data"]
        assert status["can_manage"] is True
        assert status["subscription"]["provider"] == "onvo"
        r = client.post(f"{API}/portal", json={}, headers=auth_headers)
        assert r.status_code == 409
        assert r.json()["error_code"] == "billing_manage_in_app"


# ── The sweep ────────────────────────────────────────────────────────────────

class TestOnvoSweep:

    def test_a_renewal_failure_seen_only_by_the_sweep_is_applied(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        sid = _paid_via_checkout(client, auth_headers, onvo, tid)
        onvo.set(sid, tid, status="unpaid")
        assert webhooks.refresh_onvo_all(providers.load()) == 1
        assert _subs(tid)[0]["status"] == "unpaid"
        assert _tier(tid) == {"tier": "free", "tier_source": "billing"}
        # Nothing new at ONVO: the next sweep changes nothing.
        assert webhooks.refresh_onvo_all(providers.load()) == 0

    def test_one_unreadable_subscription_does_not_stop_the_others(
        self, client, auth_headers, registered_user, onvo_on, onvo,
    ):
        tid = registered_user["tenant"]["id"]
        _paid_via_checkout(client, auth_headers, onvo, tid)
        ghost = f"cmsub{uuid4().hex[:12]}"
        billing_svc.record_pending_subscription(tid, "onvo", ghost, status="incomplete")
        sid = [s for s in onvo.subs if s != ghost][0]
        onvo.set(sid, tid, status="past_due")
        assert webhooks.refresh_onvo_all(providers.load()) == 1   # ghost 404s, sid applies
        assert {r["provider_subscription_id"]: r["status"] for r in _subs(tid)}[sid] == "past_due"

    def test_with_onvo_off_the_sweep_asks_nobody(self, onvo, monkeypatch):
        _settings(monkeypatch, onvo_secret_key="", onvo_publishable_key="",
                  onvo_price_id_full="")
        assert webhooks.refresh_onvo_all(providers.load()) == 0
        assert onvo.calls == []
