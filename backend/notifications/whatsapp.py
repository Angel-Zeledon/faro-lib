"""
WhatsApp notifications via the Twilio REST API.

Configured with TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN / TWILIO_WHATSAPP_FROM
in .env. Without them every send is a logged no-op, so the daily alert loop
can call this unconditionally.

Recipient numbers come from users.whatsapp_number (E.164, e.g. +573001234567).
"""

import logging

from backend.formatting import format_qty
from backend.notifications.locale import coverage_short, render, render_es
from backend.service_config.resolver import effective

log = logging.getLogger(__name__)

# Critical SKUs listed before the rest collapse into a "y N más" line.
_ALERT_MAX_CRITICAL_LINES = 5


def is_configured(tenant_id: str | None = None) -> bool:
    """True when this scope can actually send.

    `tenant_id` asks the question for a tenant that pasted its OWN Twilio
    sender: the instance may have no channel at all and this tenant still be
    able to message its own people, and answering "not configured" there would
    hide a channel that works.
    """
    cfg = effective(tenant_id)
    return bool(
        cfg.twilio_account_sid
        and cfg.twilio_auth_token
        and cfg.twilio_whatsapp_from
    )


def failure_reason(tenant_id: str | None = None) -> str:
    """Stable code for why a send failed — mirrors email.failure_reason()."""
    if tenant_id:
        from backend.entitlements.service import tenant_has_feature
        if not tenant_has_feature(tenant_id, "whatsapp_bot"):
            # Only the plan-gated sends can fail for this reason; the others
            # never ask this question with a locked tenant.
            return "plan_feature_locked"
    return "transport_error" if is_configured(tenant_id) else "not_configured"


def _transport_send(
    to_number: str, body: str, media_url: str | None,
    tenant_id: str | None = None,
) -> str | None:
    """Raw Twilio HTTP call. Raises on failure. Independently testable.
    Returns the Twilio message SID so callers can confirm delivery later."""
    import httpx

    cfg = effective(tenant_id)
    sid = cfg.twilio_account_sid
    data = {
        "From": cfg.twilio_whatsapp_from,
        "To": f"whatsapp:{to_number}",
        "Body": body,
    }
    if media_url:
        data["MediaUrl"] = media_url

    resp = httpx.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        auth=(sid, cfg.twilio_auth_token),
        data=data,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("sid")


def send_whatsapp(
    to_number: str, body: str, media_url: str | None = None,
    tenant_id: str | None = None,
    plan_gated: bool = False,
) -> bool:
    """
    Send a WhatsApp text (optionally with a media attachment, e.g. a PDF URL
    Twilio will fetch and deliver) to +E164 number. Returns True on success.
    Never raises — alerting must not break the caller's loop.

    `plan_gated=True` is for the bot and its alerts (daily/manual stock
    alerts, freshness warnings): a tenant whose plan lacks `whatsapp_bot` gets
    nothing sent — logged and False, not an error. Messages that are not the
    bot (supplier purchase orders, verification codes, the locked-plan reply
    itself) leave it False.
    """
    if plan_gated and tenant_id:
        from backend.entitlements.service import tenant_has_feature
        if not tenant_has_feature(tenant_id, "whatsapp_bot"):
            log.info("[whatsapp] skipped: plan has no whatsapp_bot tenant=%s", tenant_id)
            return False
    if not is_configured(tenant_id):
        log.warning("Twilio not configured — WhatsApp not sent to %s", to_number)
        return False
    if not to_number:
        return False

    try:
        _send(to_number, body, media_url, tenant_id)
        log.info("WhatsApp sent → %s", to_number)
        return True
    except Exception as exc:
        log.error("WhatsApp send failed to %s: %s", to_number, exc)
        return False


def _send(
    to_number: str, body: str, media_url: str | None,
    tenant_id: str | None = None,
) -> str | None:
    # Thin wrapper so tests (conftest) can patch the single `_send` entrypoint
    # while the dispatch logic in _transport_send stays independently testable —
    # same convention as notifications/email.py.
    return _transport_send(to_number, body, media_url, tenant_id)


def fetch_message_status(message_sid: str, tenant_id: str | None = None) -> str | None:
    """Current Twilio delivery status of a sent message ('delivered', 'failed',
    'undelivered', …), or None when the lookup itself fails."""
    import httpx

    cfg = effective(tenant_id)
    sid = cfg.twilio_account_sid
    try:
        resp = httpx.get(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages/{message_sid}.json",
            auth=(sid, cfg.twilio_auth_token),
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json().get("status")
    except Exception as exc:
        log.warning("WhatsApp status lookup failed for %s: %s", message_sid, exc)
        return None


def send_whatsapp_and_confirm(
    to_number: str, body: str, wait_seconds: float = 8.0,
    tenant_id: str | None = None,
) -> bool:
    """
    Send a WhatsApp text and confirm Twilio actually delivered it.

    Twilio ACCEPTS the API call and fails asynchronously (e.g. error 63015 when
    the recipient's sandbox opt-in expired), so a plain send_whatsapp() returns
    True for messages that never arrive. This variant polls the message status
    once after `wait_seconds` and returns False on failed/undelivered, letting
    the caller fall back to another channel. Blocking — call it from a
    background task, never inline in a request. Never raises.
    """
    if not is_configured(tenant_id) or not to_number:
        return False
    try:
        message_sid = _send(to_number, body, None, tenant_id)
    except Exception as exc:
        log.error("WhatsApp send failed to %s: %s", to_number, exc)
        return False

    # A patched/mocked transport (tests) yields no real SID — treat as accepted.
    if not isinstance(message_sid, str) or not message_sid:
        return True

    import time
    time.sleep(wait_seconds)
    status = fetch_message_status(message_sid, tenant_id)
    if status in ("failed", "undelivered"):
        log.warning("WhatsApp %s to %s not delivered (status=%s)", message_sid, to_number, status)
        return False
    log.info("WhatsApp sent → %s (status=%s)", to_number, status or "unknown")
    return True


def build_inventory_alert_text(
    critical_items: list[dict],
    warning_items: list[dict],
    inventory_url: str,
    transfer_count: int = 0,
    period: str = "daily",
    scope_warehouses: list[str] | None = None,
    advice: dict | None = None,
) -> str:
    """
    Compact daily-alert message: WhatsApp favours short, scannable text.

    `advice`: the account's top advice, as for the email digest
    (`backend/advice/digest.py`): listed before the link, with the rule-based
    note when it applies. None leaves the message as it was.

    Callers pass the FULL lists: the counts are taken before the message is
    trimmed to _ALERT_MAX_CRITICAL_LINES, so "y N más" states how many SKUs are
    really hidden. Passing a pre-sliced list made it say "y 5 más" while 37
    products were about to run out.

    `period`: the tenant's planning grain. `coverage_days` does NOT carry days
    for a period-trained session — a weekly session's coverage_days of 3 means
    3 WEEKS (inventory/service.py says so outright). The email digest was fixed
    for this and this one was not, and the function had no `period` parameter
    at all, so no caller COULD have passed it: the 08:00 email said "4 semanas"
    while the WhatsApp sent in the same loop iteration, off the same list, said
    "4d". A buyer reading the channel with the highest open rate in LatAm was
    told to order emergency stock they did not need.
    """
    lines: list[str] = []
    if scope_warehouses:
        # A user limited to some warehouses: say whose rows these are.
        lines.append(render_es("digest_scope_whatsapp", warehouses=", ".join(scope_warehouses)))
    n_crit = len(critical_items)
    if n_crit:
        lines.append(render_es(
            "alert_whatsapp_critical_one" if n_crit == 1 else "alert_whatsapp_critical_many",
            n=n_crit,
        ))
        for i in critical_items[:_ALERT_MAX_CRITICAL_LINES]:
            days = i.get("coverage_days")
            days_str = coverage_short(days, period) if days is not None else "—"
            qty = i.get("recommended_qty")
            qty_str = render_es("alert_whatsapp_order_qty", qty=f"{qty:,.0f}") if qty else ""
            lines.append(f"  • {i.get('display_name') or i.get('sku')} ({days_str}{qty_str})")
        if n_crit > _ALERT_MAX_CRITICAL_LINES:
            lines.append(render_es("alert_whatsapp_more", n=n_crit - _ALERT_MAX_CRITICAL_LINES))
    n_warn = len(warning_items)
    if n_warn:
        lines.append(render_es("alert_whatsapp_warning", n=n_warn))
    if transfer_count > 0:
        # Network-aware suggestion (feature 5.4): stock exists, it's just in
        # the wrong warehouse — no money needs to be spent.
        lines.append(render_es(
            "alert_whatsapp_transfer_one" if transfer_count == 1 else "alert_whatsapp_transfer_many",
            n=transfer_count,
        ))
    advice_items = (advice or {}).get("items") or []
    if advice_items:
        lines.append("")
        lines.append(render_es("digest_advice_whatsapp_title"))
        if advice.get("rules_only"):
            lines.append(render_es("digest_advice_rules_note"))
        lines.extend(f"• {a.get('text') or ''}" for a in advice_items)
        lines.append("")
    lines.append(render_es("alert_whatsapp_cta", url=inventory_url))
    return "\n".join(lines)


def build_freshness_reminder_text(
    sales_age_days: int | None,
    stock_age_days: int | None,
    upload_url: str,
    silent_warehouses: list[dict] | None = None,
    scope_warehouses: list[str] | None = None,
) -> str:
    """
    Data-freshness reminder for the highest open-rate channel in LatAm.

    Only the clock that triggered the reminder is mentioned — `stock_age_days`
    is None unless the stock itself went blind — so the message never pads
    itself with an age that is not part of the problem.
    """
    lines: list[str] = []
    if scope_warehouses:
        lines.append(render_es("digest_scope_whatsapp", warehouses=", ".join(scope_warehouses)))
    if sales_age_days is not None:
        lines.append(render_es("freshness_whatsapp_sales", days=sales_age_days))
    if stock_age_days is not None:
        lines.append(render_es("freshness_whatsapp_stock", days=stock_age_days))
    if silent_warehouses:
        listed = ", ".join(f'{w["name"]} ({int(w["days"])} d)' for w in silent_warehouses)
        lines.append(render_es("freshness_whatsapp_warehouses", list=listed))
    lines.append(render_es("freshness_whatsapp_cta", url=upload_url))
    return "\n".join(lines)


def _line_label(item: dict) -> str:
    return str(item.get("display_name") or item.get("sku") or "")


def build_po_supplier_text(supplier_name: str, po_log_id: str, items: list[dict],
                           confirm_url: str | None = None,
                           language: str = "es") -> str:
    """Short WhatsApp message accompanying a PO PDF sent to a supplier.
    `confirm_url` adds the supplier's confirmation link (a credential: only the
    message to that supplier carries it)."""
    n = len(items)
    lines = [
        render_es("po_supplier_header", supplier=supplier_name),
        render_es("po_supplier_count", n=n, s="s" if n != 1 else ""),
    ]
    for i in items[:10]:
        lines.append(render_es(
            "po_supplier_line",
            name=_line_label(i), qty=format_qty(i.get('final_qty') or 0),
        ))
    if n > 10:
        lines.append(render_es("po_supplier_more", n=n - 10))
    lines.append(render_es("po_supplier_footer", reference=po_log_id))
    if confirm_url:
        lines.append(render(language, "po_confirm_whatsapp", url=confirm_url))
    return "\n".join(lines)


def build_po_forward_text(reference: str, groups: list[dict]) -> str:
    """
    The message the BUYER receives on their own WhatsApp and forwards to each
    supplier (PENDIENTES #1). `groups`: [{"supplier": name, "items": [...]}] —
    one section per supplier so a mixed order can be forwarded piece by piece.
    """
    lines = [render_es("po_forward_header", reference=reference)]
    for g in groups:
        items = g.get("items") or []
        lines.append(render_es("po_forward_supplier", supplier=g.get("supplier") or "—"))
        for i in items[:15]:
            lines.append(render_es(
                "po_forward_line",
                name=_line_label(i), qty=format_qty(i.get('final_qty') or 0),
            ))
        if len(items) > 15:
            lines.append(render_es("po_forward_more", n=len(items) - 15))
    lines.append(render_es("po_forward_footer"))
    return "\n".join(lines)
