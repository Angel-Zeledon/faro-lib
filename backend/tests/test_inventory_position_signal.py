"""
The semáforo judges the INVENTORY POSITION, and lead-time uncertainty is never
a silent default (supply-chain audit, 2026-12-13, task 1).

S3. A SKU with 50 units on the shelf and an open PO of 300 arriving tomorrow
was PEDIR_YA: `coverage_days = current_stock / demand` fed the signal, so the
8:00 email, the morning briefing and the `stockout.imminent` webhook all called
it critical while the goods were one day out. The signal now reads
`position_qty = current_stock + incoming due within the protection interval
(lead time + review period)`; a PO expected past that interval still does not
silence the alert. Physical `coverage_days` stays as it was, for display.

S2. `suppliers.lead_time_std INT NOT NULL DEFAULT 3` plus a form pre-filled
with "3" injected a lead-time spread of 3 days nobody declared, while a stock
row whose free-text supplier differed from the supplier card in case, accents
or spacing silently got 0. Now: learned > declared > assumed
`DEFAULT_LEAD_TIME_CV x L` (provenance `default`), names normalised on both
sides of every lookup.
"""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one

DEMAND = 22.0        # units / day, flat
DEMAND_SIGMA = 5.0   # one sigma of the forecast error per day
LEAD = 5             # days, typed on the SKU card
# No supplier cadence declared or learned -> DEFAULT_REVIEW_PERIOD_DAYS (7):
# the protection interval P = 5 + 7 = 12 days.
PROTECTION = 12


def _forecast(days: int = 40) -> dict:
    from backend.inventory.service import _Q90_Z
    return {"lightgbm": {"forecast": [
        {"date": (date(2026, 1, 1) + timedelta(days=i)).isoformat(),
         "value": DEMAND, "lower": DEMAND - DEMAND_SIGMA * _Q90_Z,
         "upper": DEMAND + DEMAND_SIGMA * _Q90_Z}
        for i in range(days)]}}


@pytest.fixture
def s3(test_tenant):
    """50 on the shelf, 22/day, 5-day lead time, no supplier on the SKU."""
    from backend.db import session_store
    from backend.inventory import service as inv_svc
    from backend.sessions.service import create_session

    tid = test_tenant["id"]
    sku = f"POS_{uuid4().hex[:8]}"
    sid = create_session(tid, "usr_test", "position-signal")["id"]
    inv_svc.upsert_stock(tid, sku, {
        "current_stock": 50, "lead_time_days": LEAD, "moq": 1,
        "unit_cost": 5.0, "warehouse": "principal"})
    session_store.set_forecasts(tid, sid, {sku: _forecast()})
    return {"tid": tid, "sid": sid, "sku": sku}


def _po(s, qty, *, generated_days_ago: float, supplier=None, po_number=None):
    po = query_one(
        """INSERT INTO inventory_po_log (tenant_id, reception_status, generated_at, po_number)
           VALUES (%s, 'pending', %s, %s) RETURNING id""",
        (s["tid"], datetime.now(timezone.utc) - timedelta(days=generated_days_ago),
         po_number))
    item = query_one(
        """INSERT INTO inventory_po_items
               (po_log_id, tenant_id, sku, supplier, final_qty, unit_cost, status, warehouse)
           VALUES (%s, %s, %s, %s, %s, 5.0, 'approved', 'principal') RETURNING id""",
        (po["id"], s["tid"], s["sku"], supplier, qty))
    return po["id"], item["id"]


def _accept_promise(s, po_id, item_id, supplier, promised: date):
    """A supplier proposed `promised` for the line and a person accepted it:
    the line's own expected date."""
    req = query_one(
        """INSERT INTO po_confirmation_requests
               (tenant_id, po_log_id, supplier, token_hash, expires_at, created_by)
           VALUES (%s, %s, %s, %s, NOW() + INTERVAL '30 days', 'usr_test') RETURNING id""",
        (s["tid"], po_id, supplier, uuid4().hex))
    conf = query_one(
        """INSERT INTO po_line_confirmations
               (tenant_id, request_id, po_log_id, po_item_id, revision, confirmed_qty,
                promised_date, status, submission_id)
           VALUES (%s, %s, %s, %s, 1, 300, %s, 'changed', %s) RETURNING id""",
        (s["tid"], req["id"], po_id, item_id, promised, uuid4().hex))
    execute(
        """INSERT INTO po_confirmation_acceptances (confirmation_id, tenant_id, po_log_id, accepted_by)
           VALUES (%s, %s, %s, 'usr_test')""",
        (conf["id"], s["tid"], po_id))


def _row(s):
    from backend.inventory import service as inv_svc
    return next(i for i in inv_svc.get_inventory_status(s["tid"], s["sid"])
                if i["sku"] == s["sku"])


def _wh_row(s):
    from backend.inventory import service as inv_svc
    return next(i for i in inv_svc.get_inventory_status_by_warehouse(s["tid"], s["sid"])
                if i["sku"] == s["sku"] and i["warehouse"] == "principal")


def _run_alert_loop(s, monkeypatch):
    """The 8:00 loop for this tenant only, with the email and the webhook
    transport captured instead of sent."""
    from backend.inventory import service as inv_svc
    from backend.sessions import planning_service
    from backend.webhooks import service as hooks

    monkeypatch.setattr(inv_svc, "get_tenants_with_active_sessions",
                        lambda: [{"tenant_id": s["tid"]}])
    monkeypatch.setattr(planning_service, "resolve_active_session", lambda t: s["sid"])
    emails: list[dict] = []
    monkeypatch.setattr("backend.notifications.email.send_inventory_alert_email",
                        lambda **kw: emails.append(kw) or True)
    monkeypatch.setattr(hooks, "subscribers",
                        lambda tid, ev: [{"id": "hook", "warehouse_scope": None}])
    webhook_keys: list[str] = []
    monkeypatch.setattr(hooks, "run_transition",
                        lambda tid, kind, ev, current: webhook_keys.extend(current) or 0)
    inv_svc.run_daily_inventory_alerts()
    emailed = {i["sku"] for call in emails
               for i in call["critical_items"] + call["warning_items"]}
    return emailed, webhook_keys


# ── One PO, one mention (Wave A polish, Task 1 minor) ──────────────────────

class TestIncomingSourcesNameEachOrderOnce:
    """`incoming_split` keeps lines of one PO with different accepted promises
    as separate rows (they land on different days); the list the screen
    prints next to the quantity named that PO twice."""

    def test_two_promises_on_one_po_are_one_source(self):
        from backend.inventory.service import incoming_sources_by_key
        detail = [
            {"sku": "A", "warehouse": "principal", "kind": "po", "reference": "OC-000007",
             "source_id": "po-7", "qty": 100.0, "promised_arrival": "2026-03-01"},
            {"sku": "A", "warehouse": "principal", "kind": "po", "reference": "OC-000007",
             "source_id": "po-7", "qty": 50.0, "promised_arrival": "2026-03-20"},
            {"sku": "A", "warehouse": "principal", "kind": "po", "reference": "OC-000008",
             "source_id": "po-8", "qty": 20.0},
            {"sku": "A", "warehouse": "principal", "kind": "transfer", "reference": "Norte",
             "source_id": "tr-1", "qty": 5.0},
        ]
        assert incoming_sources_by_key(detail) == {("A", "principal"): [
            {"kind": "po", "reference": "OC-000007", "qty": 150.0},
            {"kind": "po", "reference": "OC-000008", "qty": 20.0},
            {"kind": "transfer", "reference": "Norte", "qty": 5.0},
        ]}


# ── One clock: the tenant's calendar day (Wave A polish, Task 1 minor) ──────

class TestTenantClock:
    """`ordered_at` was the UTC date of the order and `today` the server's
    local date: on a UTC server a Costa Rican order placed at 9 pm was dated
    tomorrow, one day late against a `today` that had already rolled over. Both
    are now the tenant's calendar date."""

    @pytest.mark.real_tenant_zone
    def test_tenant_today_is_the_date_in_the_tenants_zone(self, test_tenant):
        from backend.inventory import service as inv_svc
        # 03:00 UTC on 10 March is 21:00 on 9 March in Costa Rica (UTC-6),
        # the zone of a tenant that never chose one.
        now = datetime(2026, 3, 10, 3, 0, tzinfo=timezone.utc)
        assert inv_svc.tenant_today(test_tenant["id"], now=now) == date(2026, 3, 9)

    @pytest.mark.real_tenant_zone
    def test_ordered_at_is_the_tenants_calendar_date(self, s3):
        from backend.inventory import service as inv_svc
        po = query_one(
            """INSERT INTO inventory_po_log (tenant_id, reception_status, generated_at)
               VALUES (%s, 'pending', %s) RETURNING id""",
            (s3["tid"], datetime(2026, 3, 10, 3, 0, tzinfo=timezone.utc)))
        execute(
            """INSERT INTO inventory_po_items
                   (po_log_id, tenant_id, sku, supplier, final_qty, unit_cost, status, warehouse)
               VALUES (%s, %s, %s, NULL, 10, 5.0, 'approved', 'principal')""",
            (po["id"], s3["tid"], s3["sku"]))
        counted, _ = inv_svc.incoming_split(s3["tid"])
        row = next(r for r in counted if r["source_id"] == str(po["id"]))
        assert row["ordered_at"] == "2026-03-09"

    def test_the_status_judges_arrivals_against_the_tenants_today(self, s3, monkeypatch):
        """A transfer landing 15 days from the server's date is past the
        12-day interval; on a tenant clock 5 days later it is due."""
        from backend.inventory import service as inv_svc
        arrival = (date.today() + timedelta(days=PROTECTION + 3)).isoformat()
        monkeypatch.setattr(inv_svc, "incoming_split", lambda _tid: ([
            {"sku": s3["sku"], "warehouse": "principal", "qty": 300.0, "kind": "transfer",
             "reference": "principal", "source_id": "t", "expected_arrival": arrival}], []))
        assert _row(s3)["position_qty"] == pytest.approx(50.0)
        monkeypatch.setattr(inv_svc, "tenant_today",
                            lambda _tid, now=None: date.today() + timedelta(days=5))
        assert _row(s3)["position_qty"] == pytest.approx(350.0)
        assert _wh_row(s3)["position_qty"] == pytest.approx(350.0)


# ── S3: an order arriving inside the protection interval covers the SKU ──────

class TestS3IncomingWithinTheProtectionIntervalCovers:

    def test_without_the_po_the_sku_needs_ordering_now(self, s3):
        row = _row(s3)
        assert row["signal"] == "PEDIR_YA"
        assert 274 <= row["reorder_point"] <= 344
        assert row["position_qty"] == pytest.approx(50.0)
        assert row["covered_by_incoming"] is False

    def test_po_arriving_tomorrow_turns_the_signal_ok(self, s3):
        # Ordered 4 days ago on a 5-day lead time: expected tomorrow.
        _po(s3, 300, generated_days_ago=LEAD - 1)
        row = _row(s3)

        assert row["signal"] == "OK"
        assert row["covered_by_incoming"] is True
        assert row["position_qty"] == pytest.approx(350.0)
        assert row["position_coverage_days"] == pytest.approx(350.0 / DEMAND, abs=0.05)
        # Physical cover is unchanged, for display.
        assert row["coverage_days"] == pytest.approx(50.0 / DEMAND, abs=0.05)
        assert row["recommended_qty"] == 0
        assert 274 <= row["reorder_point"] <= 344

    def test_the_sentence_names_the_order_that_covers_it(self, s3):
        _po(s3, 300, generated_days_ago=LEAD - 1)
        row = _row(s3)
        assert row["explanation_params"]["covered_by_incoming"] is True
        assert row["explanation_params"]["incoming_due"] == pytest.approx(300.0)

    def test_per_warehouse_row_judges_the_same_position(self, s3):
        _po(s3, 300, generated_days_ago=LEAD - 1)
        row = _wh_row(s3)
        assert row["signal"] == "OK"
        assert row["covered_by_incoming"] is True
        assert row["position_qty"] == pytest.approx(350.0)
        assert row["position_coverage_days"] == pytest.approx(350.0 / DEMAND, abs=0.05)
        assert row["coverage_days"] == pytest.approx(50.0 / DEMAND, abs=0.05)

    def test_not_in_the_briefing_risks_or_warnings(self, s3):
        from backend.inventory import service as inv_svc
        _po(s3, 300, generated_days_ago=LEAD - 1)
        b = inv_svc.get_morning_briefing(s3["tid"], s3["sid"])
        listed = {i["sku"] for i in b["risks"] + b["warnings"]}
        assert s3["sku"] not in listed
        assert b["kpis"]["order_now"] == 0 and b["kpis"]["order_soon"] == 0
        # Still shown, as covered by what is on its way.
        assert [i["sku"] for i in b["covered_by_incoming"]] == [s3["sku"]]

    def test_no_email_and_no_webhook(self, s3, monkeypatch, registered_user):
        # Control: without the PO the same loop emails it and fires the hook.
        emailed, hooked = _run_alert_loop(s3, monkeypatch)
        assert s3["sku"] in emailed
        assert any(k.startswith(f"{s3['sku']}|") for k in hooked)

        _po(s3, 300, generated_days_ago=LEAD - 1)
        emailed, hooked = _run_alert_loop(s3, monkeypatch)
        assert s3["sku"] not in emailed
        assert not any(k.startswith(f"{s3['sku']}|") for k in hooked)


class TestS3IncomingBeyondTheProtectionIntervalDoesNotSilence:

    def test_po_expected_at_day_60_keeps_the_alert(self, s3):
        supplier = f"Far-{uuid4().hex[:6]}"
        po_id, item_id = _po(s3, 300, generated_days_ago=1, supplier=supplier)
        _accept_promise(s3, po_id, item_id, supplier, date.today() + timedelta(days=60))
        row = _row(s3)

        assert row["calc_explanation"]["protection_interval_days"] == PROTECTION
        assert row["incoming_qty"] == pytest.approx(300.0)   # still on its way
        assert row["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")
        assert row["covered_by_incoming"] is False
        assert row["position_qty"] == pytest.approx(50.0)
        # R-2: the quantity subtracts the same eligible incoming the position
        # counts — none — so the PEDIR_* row asks for a real order.
        assert row["recommended_qty"] > 0
        assert row["calc_explanation"]["incoming"] == 0
        assert row["calc_explanation"]["incoming_beyond_protection"] == pytest.approx(300.0)

        wh = _wh_row(s3)
        assert wh["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")
        assert wh["position_qty"] == pytest.approx(50.0)
        assert wh["recommended_qty"] > 0

    def test_a_po_written_today_is_due_within_the_lead_time(self, s3):
        """No promise on the line: expected = order date + the SKU's lead time
        (5 days), inside P = 12."""
        _po(s3, 300, generated_days_ago=0)
        assert _row(s3)["position_qty"] == pytest.approx(350.0)

    def test_stock_only_rows_carry_the_fields(self, test_tenant):
        from backend.inventory import service as inv_svc
        tid = test_tenant["id"]
        sku = f"POSONLY_{uuid4().hex[:6]}"
        inv_svc.upsert_stock(tid, sku, {"current_stock": 5, "warehouse": "principal"})
        row = next(i for i in inv_svc.get_stock_only_status(tid) if i["sku"] == sku)
        assert row["covered_by_incoming"] is False
        assert row["position_qty"] is None and row["position_coverage_days"] is None


# ── R-1: excess judged on the position is named as coming from the PO ───────

class TestExcessFromIncoming:
    """SOBRESTOCK stays judged on the position (an order that overshoots is
    actionable: reduce or cancel it), but a row that is overstocked only
    because of what is on its way says so, and is not shelf overstock."""

    def test_s3_with_600_arriving_tomorrow_is_projected_excess(self, s3):
        _po(s3, 600, generated_days_ago=LEAD - 1)
        row = _row(s3)
        assert row["signal"] == "SOBRESTOCK"
        assert row["excess_from_incoming"] is True
        assert row["covered_by_incoming"] is False
        assert row["position_qty"] == pytest.approx(650.0)
        assert row["coverage_days"] == pytest.approx(50.0 / DEMAND, abs=0.05)
        assert row["position_value"] == pytest.approx(650.0 * 5.0)

        wh = _wh_row(s3)
        assert wh["signal"] == "SOBRESTOCK"
        assert wh["excess_from_incoming"] is True
        assert wh["covered_by_incoming"] is False

    def test_shelf_overstock_is_not_projected_excess(self, s3):
        from backend.inventory import service as inv_svc
        inv_svc.upsert_stock(s3["tid"], s3["sku"], {"current_stock": 5000, "warehouse": "principal"})
        row = _row(s3)
        assert row["signal"] == "SOBRESTOCK"
        assert row["excess_from_incoming"] is False

    def test_rows_without_incoming_are_never_flagged(self, s3):
        row = _row(s3)
        assert row["excess_from_incoming"] is False

    def test_briefing_ranks_projected_excess_by_position_value_and_keeps_it_out_of_capital(
            self, test_tenant):
        from backend.db import session_store
        from backend.inventory import service as inv_svc
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        sid = create_session(tid, "usr_test", "excess-briefing")["id"]
        excess, shelf = f"EXC_{uuid4().hex[:6]}", f"SHELF_{uuid4().hex[:6]}"
        # 50 on hand (250 of value) + 600 tomorrow: 3250 of position value.
        inv_svc.upsert_stock(tid, excess, {"current_stock": 50, "lead_time_days": LEAD,
                                           "moq": 1, "unit_cost": 5.0, "warehouse": "principal"})
        # 700 on the shelf at 4.0: 2800 of real overstock capital.
        inv_svc.upsert_stock(tid, shelf, {"current_stock": 700, "lead_time_days": LEAD,
                                          "moq": 1, "unit_cost": 4.0, "warehouse": "principal"})
        session_store.set_forecasts(tid, sid, {excess: _forecast(), shelf: _forecast()})
        _po({"tid": tid, "sku": excess}, 600, generated_days_ago=LEAD - 1)

        b = inv_svc.get_morning_briefing(tid, sid)
        listed = [(i["sku"], i["excess_from_incoming"]) for i in b["overstocked"]
                  if i["sku"] in (excess, shelf)]
        # Ranked by what each one ties up: the shelf value, or for projected
        # excess the position value (it used to sort by the 250 on the shelf).
        assert listed == [(excess, True), (shelf, False)]
        # The capital figure is money on the shelf, not an order still on a truck.
        assert b["kpis"]["capital_in_overstock"] == pytest.approx(2800.0)

    def test_projected_excess_without_a_unit_cost_is_still_listed(self, test_tenant):
        """No unit cost means no value to rank by, not "nothing to say": the
        order on its way is still the excess and the buyer can still reduce or
        cancel it (Wave A polish, Task 1 minor). Listed after the valued rows,
        with no value."""
        from backend.db import session_store
        from backend.inventory import service as inv_svc
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        sid = create_session(tid, "usr_test", "excess-no-cost")["id"]
        unpriced, shelf = f"EXN_{uuid4().hex[:6]}", f"SHELF_{uuid4().hex[:6]}"
        inv_svc.upsert_stock(tid, unpriced, {"current_stock": 50, "lead_time_days": LEAD,
                                             "moq": 1, "warehouse": "principal"})
        inv_svc.upsert_stock(tid, shelf, {"current_stock": 700, "lead_time_days": LEAD,
                                          "moq": 1, "unit_cost": 4.0, "warehouse": "principal"})
        session_store.set_forecasts(tid, sid, {unpriced: _forecast(), shelf: _forecast()})
        _po({"tid": tid, "sku": unpriced}, 600, generated_days_ago=LEAD - 1)

        b = inv_svc.get_morning_briefing(tid, sid)
        listed = [i for i in b["overstocked"] if i["sku"] in (unpriced, shelf)]
        assert [(i["sku"], i["excess_from_incoming"]) for i in listed] == [
            (shelf, False), (unpriced, True)]
        assert listed[1]["position_value"] is None
        assert b["kpis"]["capital_in_overstock"] == pytest.approx(2800.0)


# ── S2: lead-time uncertainty ────────────────────────────────────────────────

def _obs(tid, supplier, days_list):
    for i, days in enumerate(days_list):
        po = query_one("INSERT INTO inventory_po_log (tenant_id, reception_status) "
                       "VALUES (%s, 'received') RETURNING id", (tid,))
        execute(
            "INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days, "
            "observed_at) VALUES (%s, %s, %s, %s, NOW() - (%s || ' days')::interval)",
            (tid, supplier, po["id"], days, str(i + 1)))


def _status_rows(tid, sid):
    from backend.inventory import service as inv_svc
    return {i["sku"]: i for i in inv_svc.get_inventory_status(tid, sid)}


@pytest.fixture
def s2(test_tenant):
    from backend.sessions.service import create_session
    tid = test_tenant["id"]
    sid = create_session(tid, "usr_test", "lead-time-std")["id"]
    return {"tid": tid, "sid": sid}


def _sku_with_supplier(s, supplier, *, stock=500.0, lead=LEAD):
    from backend.db import session_store
    from backend.inventory import service as inv_svc
    sku = f"S2_{uuid4().hex[:8]}"
    inv_svc.upsert_stock(s["tid"], sku, {
        "current_stock": stock, "lead_time_days": lead, "moq": 1, "unit_cost": 5.0,
        "supplier": supplier, "warehouse": "principal"})
    forecasts = session_store.get_forecasts(s["tid"], s["sid"]) or {}
    forecasts[sku] = _forecast()
    session_store.set_forecasts(s["tid"], s["sid"], forecasts)
    return sku


class TestS2LeadTimeSpread:

    def test_erratic_supplier_carries_over_three_times_the_cushion(self, s2):
        steady = f"Steady-{uuid4().hex[:6]}"
        erratic = f"Erratic-{uuid4().hex[:6]}"
        _obs(s2["tid"], steady, [5, 5, 5, 5])
        _obs(s2["tid"], erratic, [2, 12, 2, 12, 2, 12])
        a = _sku_with_supplier(s2, steady)
        b = _sku_with_supplier(s2, erratic)
        rows = _status_rows(s2["tid"], s2["sid"])
        ss_a = rows[a]["calc_explanation"]["safety_stock"]
        ss_b = rows[b]["calc_explanation"]["safety_stock"]
        assert rows[a]["calc_explanation"]["lead_time_std_source"] == "learned"
        assert rows[b]["calc_explanation"]["lead_time_std_source"] == "learned"
        assert ss_b / ss_a > 3

    def test_supplier_without_declared_spread_is_assumed_and_says_so(self, s2):
        from backend.inventory.defaults import DEFAULT_LEAD_TIME_CV
        name = f"Quiet-{uuid4().hex[:6]}"
        execute("INSERT INTO suppliers (tenant_id, name) VALUES (%s, %s)", (s2["tid"], name))
        assert query_one("SELECT lead_time_std FROM suppliers WHERE tenant_id = %s AND name = %s",
                         (s2["tid"], name))["lead_time_std"] is None
        sku = _sku_with_supplier(s2, name)
        row = _status_rows(s2["tid"], s2["sid"])[sku]
        exp = row["calc_explanation"]
        assert exp["lead_time_std_days"] == pytest.approx(DEFAULT_LEAD_TIME_CV * LEAD)
        assert exp["lead_time_std_source"] == "default"
        assert row["lead_time_std_days"] == pytest.approx(DEFAULT_LEAD_TIME_CV * LEAD)
        assert row["lead_time_std_source"] == "default"

    def test_no_supplier_at_all_uses_the_assumption_not_zero(self, s2):
        from backend.inventory.defaults import DEFAULT_LEAD_TIME_CV
        sku = _sku_with_supplier(s2, None)
        exp = _status_rows(s2["tid"], s2["sid"])[sku]["calc_explanation"]
        assert exp["lead_time_std_days"] == pytest.approx(DEFAULT_LEAD_TIME_CV * LEAD)
        assert exp["lead_time_std_source"] == "default"

    def test_declared_spread_is_used_and_labelled(self, s2):
        name = f"Declared-{uuid4().hex[:6]}"
        execute("INSERT INTO suppliers (tenant_id, name, lead_time_std) VALUES (%s, %s, 2.5)",
                (s2["tid"], name))
        sku = _sku_with_supplier(s2, name)
        exp = _status_rows(s2["tid"], s2["sid"])[sku]["calc_explanation"]
        assert exp["lead_time_std_days"] == pytest.approx(2.5)
        assert exp["lead_time_std_source"] == "supplier_rule"

    def test_per_warehouse_rows_carry_the_same_spread(self, s2):
        from backend.inventory import service as inv_svc
        from backend.inventory.defaults import DEFAULT_LEAD_TIME_CV
        sku = _sku_with_supplier(s2, None)
        wh = next(i for i in inv_svc.get_inventory_status_by_warehouse(s2["tid"], s2["sid"])
                  if i["sku"] == sku)
        assert wh["lead_time_std_days"] == pytest.approx(DEFAULT_LEAD_TIME_CV * LEAD)
        assert wh["lead_time_std_source"] == "default"


class TestSupplierNameVariantsMatch:

    @pytest.mark.parametrize("variant", ["Distribuidora Pérez {tag} ", "distribuidora perez {tag}",
                                         "  DISTRIBUIDORA   PEREZ {TAG}"])
    def test_declared_spread_and_cadence_reach_the_variant(self, s2, variant):
        # The card says "Distribuidora Pérez <tag>"; the stock row says it differently.
        tag = uuid4().hex[:6]
        execute("INSERT INTO suppliers (tenant_id, name, lead_time_std, review_period_days) "
                "VALUES (%s, %s, 4, 10)", (s2["tid"], f"Distribuidora Pérez {tag}"))
        sku = _sku_with_supplier(s2, variant.format(tag=tag, TAG=tag.upper()))
        exp = _status_rows(s2["tid"], s2["sid"])[sku]["calc_explanation"]
        assert exp["lead_time_std_days"] == pytest.approx(4.0)
        assert exp["lead_time_std_source"] == "supplier_rule"
        assert exp["review_period_days"] == pytest.approx(10.0)
        assert exp["review_period_source"] == "user"

    def test_learned_lead_time_reaches_the_variant(self, s2):
        tag = uuid4().hex[:6]
        _obs(s2["tid"], f"Distribuidora Pérez {tag}", [9, 9, 9])
        sku = _sku_with_supplier(s2, f"distribuidora  perez {tag} ")
        row = _status_rows(s2["tid"], s2["sid"])[sku]
        assert row["lead_time_source"] == "learned"
        assert row["lead_time_days"] == 9
        assert row["lead_time_observations"] == 3

    def test_the_helper(self):
        from backend.inventory.supplier_key import supplier_key
        assert supplier_key("Distribuidora Pérez ") == supplier_key("distribuidora perez")
        assert supplier_key("  DISTRIBUIDORA \t PÉREZ") == "distribuidora perez"
        assert supplier_key("Distribuidora Pérez S.A.") == supplier_key("distribuidora perez SA")
        # Dots and commas go; dashes are part of the name.
        assert supplier_key("Pérez, Ltda.") == "perez ltda"
        assert supplier_key("Andina-Norte") == "andina-norte"
        assert supplier_key(None) == "" and supplier_key("   ") == ""

    def test_a_lead_time_rule_reaches_the_variant(self, s2):
        """A stock_defaults lead-time rule for "Distribuidora Perez" applies to a
        stock row that says "Distribuidora Pérez", and the preview counts it."""
        from backend.inventory import stock_defaults_service as sd
        tag = uuid4().hex[:6]
        sd.set_stock_default(s2["tid"], "supplier", f"Distribuidora Perez {tag}",
                             {"lead_time_days": 9, "moq": 6})
        sku = _sku_with_supplier(s2, f"Distribuidora Pérez {tag}")
        execute("UPDATE inventory_stock SET lead_time_set_by = NULL, moq_set_by = NULL "
                "WHERE tenant_id = %s AND sku = %s", (s2["tid"], sku))
        row = _status_rows(s2["tid"], s2["sid"])[sku]
        assert row["lead_time_days"] == 9
        assert row["lead_time_source"] == "supplier_rule"
        assert row["calc_explanation"]["lead_time_rule_scope"] == "supplier"
        preview = sd.count_affected_skus(s2["tid"], "supplier", f"distribuidora perez {tag}")
        assert preview["matched_skus"] == 1

    def test_the_supplier_card_lead_time_reaches_sa_vs_s_a(self, s2):
        tag = uuid4().hex[:6]
        execute("INSERT INTO suppliers (tenant_id, name, lead_time_days, lead_time_set_by) "
                "VALUES (%s, %s, 11, 'user')", (s2["tid"], f"Perez {tag} S.A."))
        sku = _sku_with_supplier(s2, f"Pérez {tag} SA")
        execute("UPDATE inventory_stock SET lead_time_set_by = NULL "
                "WHERE tenant_id = %s AND sku = %s", (s2["tid"], sku))
        row = _status_rows(s2["tid"], s2["sid"])[sku]
        assert row["lead_time_days"] == 11
        assert row["lead_time_source"] == "supplier_rule"

    def test_a_signal_threshold_override_reaches_the_variant(self, s2):
        from backend.inventory import signal_thresholds as sig
        tag = uuid4().hex[:6]
        sig.set_signal_thresholds(s2["tid"], "supplier", f"Distribuidora Perez {tag} S.A.",
                                  {"order_now_factor": 0.6, "overstock_factor": 4.0})
        sku = _sku_with_supplier(s2, f"distribuidora pérez {tag} sa")
        th = _status_rows(s2["tid"], s2["sid"])[sku]["signal_thresholds"]
        assert th["source"] == "supplier"
        assert th["overstock_factor"] == pytest.approx(4.0)

    def test_a_scenario_supplier_delay_reaches_the_variant(self):
        from backend.scenarios.service import _apply_supply_rules
        rows = [{"sku": "A", "supplier": "Distribuidora Pérez S.A.", "lead_time_days": 10},
                {"sku": "B", "supplier": "Otro", "lead_time_days": 10}]
        out, _learned, _sl = _apply_supply_rules(
            [{"type": "supplier_delay", "supplier": "distribuidora perez sa", "extra_days": 5}],
            rows, {}, 0.95)
        assert [r["lead_time_days"] for r in out] == [15, 10]


# ── suppliers.lead_time_std: nullable, decimal, no invented 3 ────────────────

class TestLeadTimeStdColumn:

    def test_column_is_numeric_nullable_without_default(self):
        col = query_one(
            """SELECT data_type, is_nullable, column_default FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'suppliers'
                  AND column_name = 'lead_time_std'""")
        assert col == {"data_type": "numeric", "is_nullable": "YES", "column_default": None}

    def test_migration_clears_the_old_default_once(self):
        """Run the migration's own SQL against a table shaped like the old
        column: 3 (the default and the form pre-fill) becomes NULL, anything
        else stays; running it again changes nothing (a 3 declared AFTER the
        migration is a real declaration)."""
        from backend.db.migrations import lead_time_std_to_numeric_sql
        table = f"probe_suppliers_{uuid4().hex[:8]}"
        execute(f"CREATE TABLE {table} (id INT, lead_time_std INT NOT NULL DEFAULT 3)")
        try:
            execute(f"INSERT INTO {table} VALUES (1, 3), (2, 5), (3, 0)")
            execute(lead_time_std_to_numeric_sql(table))
            got = {r["id"]: r["lead_time_std"] for r in query(f"SELECT * FROM {table}")}
            assert got == {1: None, 2: 5, 3: 0}
            execute(f"INSERT INTO {table} (id, lead_time_std) VALUES (4, 3)")
            execute(f"INSERT INTO {table} (id) VALUES (5)")
            execute(lead_time_std_to_numeric_sql(table))
            got = {r["id"]: r["lead_time_std"] for r in query(f"SELECT * FROM {table}")}
            assert got[4] == 3 and got[5] is None
        finally:
            execute(f"DROP TABLE IF EXISTS {table}")


class TestSupplierFormLeadTimeStd:

    def test_create_without_spread_stores_null(self, client, analyst_headers, test_tenant):
        name = f"NoStd-{uuid4().hex[:6]}"
        r = client.post("/api/v1/inventory/suppliers", headers=analyst_headers,
                        json={"name": name})
        assert r.status_code == 201, r.text
        assert r.json()["data"]["lead_time_std"] is None
        assert query_one("SELECT lead_time_std FROM suppliers WHERE tenant_id = %s AND name = %s",
                         (test_tenant["id"], name))["lead_time_std"] is None

    def test_decimal_spread_is_kept_and_null_clears_it(self, client, analyst_headers, test_tenant):
        name = f"DecStd-{uuid4().hex[:6]}"
        r = client.post("/api/v1/inventory/suppliers", headers=analyst_headers,
                        json={"name": name, "lead_time_std": 1.5})
        assert r.status_code == 201, r.text
        sid = r.json()["data"]["id"]
        stored = query_one("SELECT lead_time_std FROM suppliers WHERE id = %s", (sid,))
        assert float(stored["lead_time_std"]) == 1.5

        r = client.patch(f"/api/v1/inventory/suppliers/{sid}", headers=analyst_headers,
                         json={"lead_time_std": None})
        assert r.status_code == 200, r.text
        assert query_one("SELECT lead_time_std FROM suppliers WHERE id = %s",
                         (sid,))["lead_time_std"] is None

    def test_viewer_cannot_change_it(self, client, analyst_headers, viewer_headers):
        name = f"ViewStd-{uuid4().hex[:6]}"
        sid = client.post("/api/v1/inventory/suppliers", headers=analyst_headers,
                          json={"name": name, "lead_time_std": 2}).json()["data"]["id"]
        r = client.patch(f"/api/v1/inventory/suppliers/{sid}", headers=viewer_headers,
                         json={"lead_time_std": None})
        assert r.status_code == 403
        assert float(query_one("SELECT lead_time_std FROM suppliers WHERE id = %s",
                               (sid,))["lead_time_std"]) == 2.0
