"""
Email notification service via SMTP (Gmail App Password).
All email templates live here. Credentials come from settings.

Delivery contract (two tiers, so no caller can report a send that never left):

* Transport tier — ``_transport_send`` / ``_send`` RAISE on every outcome that
  is not "handed to a live provider", including "no transport configured"
  (``EmailNotConfigured``). Returning quietly there is what made every caller
  below report success while nothing was sent.
* Public tier — every ``send_*`` returns ``bool``: True only when the message
  reached a transport. They never raise, so a failing mail server can never
  break a request or an alert loop. Callers that must tell the user (API
  responses, alert loops writing activity rows) branch on that bool.
"""

import html as html_lib
import base64
import logging
import smtplib
import ssl
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from backend.formatting import DEFAULT_CURRENCY, format_qty
from backend.inventory.value_completeness import floor_prefix
from backend.notifications.locale import render, render_es, render_month
from backend.service_config.resolver import effective

log = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """The message could not be handed to a transport."""


class EmailNotConfigured(EmailDeliveryError):
    """Neither Resend nor SMTP credentials are set — nothing can be sent."""


def is_configured(tenant_id: str | None = None) -> bool:
    """True when some transport can actually deliver. Mirrors whatsapp.is_configured().

    `tenant_id` asks the question for a tenant that configured its own sender:
    a deployment with no instance-level transport can still be able to mail
    THIS tenant's people, and answering "not configured" there would hide a
    channel that works.
    """
    cfg = effective(tenant_id)
    return bool(cfg.resend_api_key or (cfg.smtp_user and cfg.smtp_pass))


def failure_reason(tenant_id: str | None = None) -> str:
    """
    Stable code for why a send failed, for API payloads and activity rows.
    The two are fixed by different people: `not_configured` is an operator
    setting up credentials, `transport_error` is the provider rejecting us.
    """
    return "transport_error" if is_configured(tenant_id) else "not_configured"

# The brand's palette (Frontend/src/components/landing/theme.ts, "Petróleo"):
# a light card on a light page, the petrol band on top, teal for actions and
# codes. The traffic-light reds/ambers/greens below are the signals' own colours
# and stay as they are. Mail clients ignore CSS variables, so these are literal.
_APP_NAME = "StockAI"
_PETROL    = "#0C3A40"
_PRIMARY   = "#0F766E"
_BG        = "#F5F7F6"
_SURFACE   = "#FFFFFF"
_TEXT      = "#16262A"
_DIM       = "#566A6D"
_BORDER    = "#DFE6E4"
_CODE_BG   = "#EEF2F1"


def _base_html(title: str, body_html: str, footer: str | None = None) -> str:
    footer = footer if footer is not None else render_es("email_footer", app=_APP_NAME)
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="color-scheme" content="light"><title>{title}</title></head>
<body style="margin:0;padding:0;background:{_BG};font-family:system-ui,-apple-system,'Segoe UI',sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0">
    <tr><td align="center" style="padding:40px 20px;">
      <table width="520" cellpadding="0" cellspacing="0"
             style="background:{_SURFACE};border-radius:12px;border:1px solid {_BORDER};overflow:hidden;">
        <!-- Header -->
        <tr>
          <td style="padding:20px 32px;background:{_PETROL};">
            <span style="font-size:18px;font-weight:700;color:#FFFFFF;letter-spacing:-0.01em;">{_APP_NAME}</span>
          </td>
        </tr>
        <!-- Body -->
        <tr><td style="padding:32px;color:{_TEXT};font-size:14px;line-height:1.7;">
          {body_html}
        </td></tr>
        <!-- Footer -->
        <tr>
          <td style="padding:20px 32px;border-top:1px solid {_BORDER};color:{_DIM};font-size:11px;">
            &copy; 2026 {_APP_NAME}. {footer}
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def _button(text: str, url: str) -> str:
    return (
        f'<div style="margin:24px 0;">'
        f'<a href="{url}" style="display:inline-block;padding:12px 28px;'
        f'background:{_PRIMARY};color:#fff;border-radius:8px;font-weight:600;'
        f'font-size:14px;text-decoration:none;">{text}</a></div>'
    )


def _strong(text: str) -> str:
    """Emphasise a fragment inside a sentence without moving markup into the catalog."""
    return f'<strong style="color:{_TEXT};">{text}</strong>'


# Two different windows, and one label used to serve both: the 6-digit OTP
# (15 minutes) was announced as "30 horas" because it borrowed the setup link's
# number. Read them from config so the announcement cannot drift from the
# expiry the issuer actually wrote to the database.
def _otp_ttl_label() -> str:
    from backend.config import OTP_EXPIRE_MINUTES
    return render_es("minutes_duration", minutes=OTP_EXPIRE_MINUTES)


def _setup_link_ttl_label() -> str:
    from backend.config import SETUP_LINK_EXPIRE_HOURS
    return render_es("hours_duration", hours=SETUP_LINK_EXPIRE_HOURS)


def _send_resend(
    to: str, subject: str, html: str, attachment: dict | None = None,
    tenant_id: str | None = None,
) -> None:
    """Send via the Resend HTTP API. Raises on failure."""
    import httpx

    cfg = effective(tenant_id)
    payload = {
        "from": cfg.email_from,
        "to": [to],
        "subject": f"[{_APP_NAME}] {subject}",
        "html": html,
    }
    if attachment:
        payload["attachments"] = [{
            "filename": attachment["filename"],
            "content": base64.b64encode(attachment["content_bytes"]).decode("ascii"),
        }]

    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {cfg.resend_api_key}"},
        json=payload,
        timeout=15,
    )
    resp.raise_for_status()


_SMTP_TIMEOUT_SECONDS = 20


def _send_smtp(
    to: str, subject: str, html: str, attachment: dict | None = None,
    tenant_id: str | None = None,
) -> None:
    """Send via SMTP TLS (fallback transport). Raises on failure."""
    cfg = effective(tenant_id)
    msg = MIMEMultipart("mixed" if attachment else "alternative")
    msg["Subject"] = f"[{_APP_NAME}] {subject}"
    msg["From"]    = f"{_APP_NAME} <{cfg.smtp_user}>"
    msg["To"]      = to

    if attachment:
        body_part = MIMEMultipart("alternative")
        body_part.attach(MIMEText(html, "html", "utf-8"))
        msg.attach(body_part)
        part = MIMEApplication(attachment["content_bytes"], Name=attachment["filename"])
        part["Content-Disposition"] = f'attachment; filename="{attachment["filename"]}"'
        msg.attach(part)
    else:
        msg.attach(MIMEText(html, "html", "utf-8"))

    # Port 465 is implicit TLS (SSL from the first byte), the rest negotiate
    # STARTTLS. Either way the certificate is verified and the whole exchange has
    # a deadline: without one a mail server that accepts the connection and then
    # says nothing parks the request (or the worker thread) forever.
    if cfg.source_of("smtp_server") == "tenant":
        # A tenant's own server must be a public host: any signup is a tenant
        # admin, and the send would otherwise connect wherever it was pointed
        # inside the deployment's network. Raises, so the caller reports it.
        from backend.datasources import network
        network.resolve_allowed(str(cfg.smtp_server), int(cfg.smtp_port),
                                allow_private=network.allow_private_hosts())
    context = ssl.create_default_context()
    if cfg.smtp_port == 465:
        conn = smtplib.SMTP_SSL(cfg.smtp_server, cfg.smtp_port,
                                timeout=_SMTP_TIMEOUT_SECONDS, context=context)
    else:
        conn = smtplib.SMTP(cfg.smtp_server, cfg.smtp_port,
                            timeout=_SMTP_TIMEOUT_SECONDS)
    with conn as smtp:
        smtp.ehlo()
        if cfg.smtp_port != 465:
            smtp.starttls(context=context)
            smtp.ehlo()
        smtp.login(cfg.smtp_user, cfg.smtp_pass)
        smtp.sendmail(cfg.smtp_user, to, msg.as_string())


def _transport_send(
    to: str, subject: str, html: str, attachment: dict | None = None,
    tenant_id: str | None = None,
) -> None:
    """
    Dispatch an email: Resend when RESEND_API_KEY is set, SMTP as fallback.
    Raises on transport failure so callers can report `email_sent=False`.

    "No transport configured" raises too: it is a non-delivery like any other,
    and returning quietly here made every `try: _send() ... return True`
    caller claim it had mailed an invite / a verification link / a purchase
    order that no one ever received.

    `tenant_id` selects a tenant's own transport when it configured one. It is
    passed by the sends that carry the TENANT's identity to the tenant's own
    people — an inventory alert, a purchase order to a supplier. Platform mail
    (verification, password reset, invitations) deliberately stays on the
    instance transport: those speak for the installation, not for a customer,
    and a tenant must not be able to send the address that resets a password.
    """
    # A trial login is a made-up address on a TLD that does not exist. Handing
    # it to a provider would only earn a bounce against our sender.
    from backend.trial.service import is_trial_email
    if is_trial_email(to):
        raise EmailDeliveryError(f"Trial account address, never mailed: {to}")

    cfg = effective(tenant_id)

    if cfg.resend_api_key:
        _send_resend(to, subject, html, attachment, tenant_id)
        log.info("Email sent via Resend → %s | subject: %s", to, subject)
        return

    if not cfg.smtp_user or not cfg.smtp_pass:
        raise EmailNotConfigured(
            f"No email transport configured (RESEND_API_KEY / SMTP) — nothing sent to {to}"
        )

    _send_smtp(to, subject, html, attachment, tenant_id)
    log.info("Email sent via SMTP → %s | subject: %s", to, subject)


def _send(
    to: str, subject: str, html: str, attachment: dict | None = None,
    tenant_id: str | None = None,
) -> None:
    # Thin wrapper so tests (conftest) can patch the single `_send` entrypoint
    # while the dispatch logic in _transport_send stays independently testable.
    _transport_send(to, subject, html, attachment, tenant_id)


# Rows an inventory digest lists before collapsing the rest into a "+N more"
# line. A mail client is not a dashboard — the table stays scannable while the
# headline count stays the real one.
_ALERT_MAX_CRITICAL_ROWS = 10
_ALERT_MAX_WARNING_ROWS  = 5


# ── Public interface ──────────────────────────────────────────────────────────

def send_verification_email(to: str, full_name: str, verify_url: str) -> bool:
    """Send account verification link. Returns True if sent successfully."""
    # Escaped: `full_name` is whatever the signup form was sent, and this mail
    # goes to an address the sender need not own — unescaped, anybody could have
    # StockAI deliver their HTML (a fake "reset" link) from its own domain.
    name = html_lib.escape(full_name or to.split("@")[0])
    html = _base_html(
        "Verify your email",
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">Welcome, {name}!</p>
        <p style="color:{_DIM};margin:0 0 20px;">
          Thanks for signing up for {_APP_NAME}. Please verify your email address
          to activate your account.
        </p>
        {_button("Verify my email", verify_url)}
        <p style="color:{_DIM};font-size:12px;">
          This link expires in 24 hours. If you didn't create an account, you can safely ignore this email.
        </p>
        """,
    )
    try:
        _send(to, "Verify your email address", html)
        return True
    except Exception as exc:
        log.error("Failed to send verification email to %s: %s", to, exc)
        return False


def send_password_reset_email(to: str, reset_url: str) -> bool:
    """Send password reset link. Returns True if sent successfully."""
    html = _base_html(
        "Reset your password",
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">Reset your password</p>
        <p style="color:{_DIM};margin:0 0 20px;">
          We received a request to reset the password for your {_APP_NAME} account.
          Click the button below to choose a new password.
        </p>
        {_button("Reset my password", reset_url)}
        <p style="color:{_DIM};font-size:12px;">
          This link expires in 15 minutes. If you didn't request a password reset,
          you can safely ignore this email — your password won't change.
        </p>
        """,
    )
    try:
        _send(to, "Password reset request", html)
        return True
    except Exception as exc:
        log.error("Failed to send password reset email to %s: %s", to, exc)
        return False


def send_change_password_code(to: str, code: str) -> bool:
    """Send a 6-digit password-change verification code. Returns True if sent."""
    html = _base_html(
        render_es("change_password_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render_es("change_password_email_heading")}
        </p>
        <p style="color:{_DIM};margin:0 0 24px;">
          {render_es("change_password_email_intro", app=_APP_NAME)}
        </p>
        <div style="text-align:center;margin:24px 0;">
          <span style="display:inline-block;letter-spacing:10px;font-size:36px;
                       font-weight:800;color:{_PRIMARY};background:#EEF2F1;
                       border:1px solid #DFE6E4;border-radius:10px;
                       padding:14px 24px;font-family:monospace;">{code}</span>
        </div>
        <p style="color:{_DIM};font-size:12px;margin:0;">
          {render_es("change_password_email_expiry", duration=_strong(_otp_ttl_label()))}
        </p>
        """,
    )
    try:
        _send(to, render_es("change_password_email_subject"), html)
        return True
    except Exception as exc:
        log.error("Failed to send password-change code to %s: %s", to, exc)
        return False


def send_password_reset_otp(to: str, code: str) -> bool:
    """Send a 6-digit OTP for forgot-password flow. Returns True if sent."""
    html = _base_html(
        render_es("password_reset_otp_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render_es("password_reset_otp_email_heading")}
        </p>
        <p style="color:{_DIM};margin:0 0 24px;">
          {render_es("password_reset_otp_email_intro", app=_APP_NAME)}
        </p>
        <div style="text-align:center;margin:24px 0;">
          <span style="display:inline-block;letter-spacing:10px;font-size:36px;
                       font-weight:800;color:{_PRIMARY};background:#EEF2F1;
                       border:1px solid #DFE6E4;border-radius:10px;
                       padding:14px 24px;font-family:monospace;">{code}</span>
        </div>
        <p style="color:{_DIM};font-size:12px;margin:0;">
          {render_es("password_reset_otp_email_expiry", duration=_strong(_otp_ttl_label()))}
        </p>
        """,
    )
    try:
        _send(to, render_es("password_reset_otp_email_subject"), html)
        return True
    except Exception as exc:
        log.error("Failed to send password-reset OTP to %s: %s", to, exc)
        return False


def send_account_setup_email(to: str, full_name: str, setup_url: str) -> bool:
    """Sent to a user created by an admin — prompts them to verify via link. Returns True on success."""
    name = html_lib.escape(full_name or to.split("@")[0])
    html = _base_html(
        render_es("account_setup_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render_es("account_setup_email_heading", app=_APP_NAME, name=name)}
        </p>
        <p style="color:{_DIM};margin:0 0 20px;">
          {render_es("account_setup_email_intro", app=_APP_NAME)}
        </p>
        {_button(render_es("account_setup_email_cta"), setup_url)}
        <p style="color:{_DIM};font-size:12px;">
          {render_es("account_setup_email_expiry", duration=_setup_link_ttl_label())}
        </p>
        """,
    )
    try:
        _send(to, render_es("account_setup_email_subject", app=_APP_NAME), html)
        return True
    except Exception as exc:
        log.error("Failed to send account setup email to %s: %s", to, exc)
        return False


def send_po_approval_request_email(
    *, to: str, approver_name: str, requester_name: str, po_ref: str,
    amount_text: str, url: str, tenant_id: str | None = None,
    decision_url: str | None = None,
) -> bool:
    """Tell an approver an order is waiting for their decision. Only tenants
    that configured an approval rule ever send this. Returns True on success.

    `decision_url` (a one-time decision link, see
    `inventory/po_approval_link_service.py`) adds a second button that opens the
    confirmation page; without it the mail is exactly what it always was."""
    decide = ""
    if decision_url:
        from backend.inventory.po_approval_link_service import LINK_TTL_HOURS
        decide = (
            _button(render_es("po_approval_request_decide_cta"), decision_url)
            + f'<p style="color:{_DIM};margin:0 0 20px;font-size:13px;">'
            + render_es("po_approval_request_decide_note", hours=LINK_TTL_HOURS) + "</p>"
        )
    html = _base_html(
        render_es("po_approval_request_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render_es("po_approval_request_heading", ref=html_lib.escape(po_ref))}
        </p>
        <p style="color:{_DIM};margin:0 0 20px;">
          {render_es("po_approval_request_body",
                     requester=html_lib.escape(requester_name or "-"),
                     ref=html_lib.escape(po_ref), amount=html_lib.escape(amount_text))}
        </p>
        {_button(render_es("po_approval_request_cta"), url)}
        {decide}
        """,
    )
    try:
        _send(to, render_es("po_approval_request_subject", ref=po_ref, amount=amount_text),
              html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send approval request email to %s: %s", to, exc)
        return False


def send_po_approval_decision_email(
    *, to: str, requester_name: str, decider_name: str, approved: bool, po_ref: str,
    amount_text: str, comment: str | None, url: str, tenant_id: str | None = None,
) -> bool:
    """Tell the person who asked what was decided, and why when they said."""
    verdict = "approved" if approved else "rejected"
    why = (f'<p style="margin:0 0 20px;">{render_es("po_approval_decision_comment")}: '
           f'<em>{html_lib.escape(comment)}</em></p>') if comment else ""
    html = _base_html(
        render_es(f"po_approval_decision_{verdict}_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render_es(f"po_approval_decision_{verdict}_heading", ref=html_lib.escape(po_ref))}
        </p>
        <p style="color:{_DIM};margin:0 0 20px;">
          {render_es(f"po_approval_decision_{verdict}_body",
                     decider=html_lib.escape(decider_name or "-"),
                     ref=html_lib.escape(po_ref), amount=html_lib.escape(amount_text))}
        </p>
        {why}
        {_button(render_es("po_approval_decision_cta"), url)}
        """,
    )
    try:
        _send(to, render_es(f"po_approval_decision_{verdict}_subject", ref=po_ref),
              html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send approval decision email to %s: %s", to, exc)
        return False


# Period -> the locale catalog's unit key stem. Unknown/legacy degrades to
# "day", matching how the service layer's _days_per_period degrades.
_COVERAGE_UNIT_STEM = {"daily": "day", "weekly": "week", "monthly": "month"}


def _coverage_label(value: float, period: str) -> str:
    """"4" + weekly -> "4 semanas". Singular handled, because "1 semanas" in a
    digest a buyer reads at 8 in the morning is the kind of sloppiness that
    makes the rest of the number look untrustworthy too."""
    stem = _COVERAGE_UNIT_STEM.get(period or "daily", "day")
    rounded = round(value)
    if rounded == 1:
        return render_es(f"unit_{stem}_one")
    return render_es(f"unit_{stem}_many", n=f"{value:.0f}")


def _advice_block(advice: dict | None) -> str:
    """The digest's "advice for today" list. Every text is escaped: it carries
    product, supplier and customer names typed by people, and the model's
    wording."""
    items = (advice or {}).get("items") or []
    if not items:
        return ""
    rows = "".join(
        f'<li style="margin:0 0 10px;font-size:13px;line-height:1.5;">'
        f'{html_lib.escape(str(i.get("text") or ""))} '
        f'<a href="{html_lib.escape(str(i.get("url") or ""), quote=True)}" '
        f'style="color:{_PRIMARY};font-weight:600;text-decoration:none;">'
        f'{render_es("digest_advice_link")} &rarr;</a></li>'
        for i in items
    )
    note = (
        f'<p style="color:{_DIM};font-size:11px;margin:0 0 8px;">'
        f'{render_es("digest_advice_rules_note")}</p>'
    ) if advice.get("rules_only") else ""
    return (
        f'<p style="font-size:15px;font-weight:700;margin:24px 0 8px;">'
        f'{render_es("digest_advice_title")}</p>'
        f'{note}<ul style="margin:0;padding-left:18px;">{rows}</ul>'
    )


def send_inventory_alert_email(
    to: str,
    critical_items: list[dict],
    warning_items: list[dict],
    inventory_url: str,
    period: str = "daily",
    tenant_id: str | None = None,
    scope_warehouses: list[str] | None = None,
    advice: dict | None = None,
) -> bool:
    """
    Daily digest: SKUs at risk of stockout. Returns True if sent.

    `advice`: the account's top advice (`backend/advice/digest.py`):
    {"items": [{"text", "url"}], "rules_only": bool}, printed under the table
    with a line saying so when it is the rule-based version. None leaves the
    message exactly as it was.

    `scope_warehouses`: set only for a recipient limited to some warehouses.
    The lists are then their warehouses' rows, the subject and the body name
    those warehouses, and each row says which warehouse it is in. None leaves
    the message exactly as it was.

    Callers pass the FULL lists. Trimming for readability happens here, after
    the counts are taken, so the subject and body report how many SKUs are
    really at risk — callers used to slice to [:10]/[:5] and the digest then
    announced "10 SKUs" when 47 were about to run out.
    """
    _RED  = "#ef4444"
    _AMB  = "#f59e0b"
    _GRN  = "#22c55e"

    def _row(item: dict, color: str, badge: str) -> str:
        # Catalogue values come from the tenant's own files and ERP syncs.
        sku   = html_lib.escape(str(item.get("sku", "")))
        name  = html_lib.escape(str(item.get("display_name") or ""))
        days  = item.get("coverage_days")
        recom = item.get("recommended_qty")
        prov  = html_lib.escape(str(item.get("supplier") or "—"))
        if scope_warehouses and item.get("warehouse"):
            # A scoped digest can hold the same SKU once per warehouse.
            name = f'{name} · {html_lib.escape(str(item["warehouse"]))}'.strip(" ·")
        # Coverage is expressed in the tenant's OWN planning unit. This used to
        # render "días" whatever the period was, so a weekly tenant read "4
        # días" for four WEEKS of cover — the digest understating the cushion by
        # a factor of seven, on the one screen that tells a buyer to act today.
        days_str  = _coverage_label(days, period) if days is not None else "—"
        recom_str = f"{recom:,.0f}" if recom else "—"
        return (
            f'<tr style="border-bottom:1px solid #DFE6E4;">'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:12px;">{sku}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{_DIM};">{name}</td>'
            f'<td style="padding:10px 12px;">'
            f'  <span style="background:{color}20;color:{color};padding:2px 8px;'
            f'  border-radius:20px;font-size:11px;font-weight:700;">{badge}</span>'
            f'</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{color};font-weight:600;">{days_str}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{_GRN};font-weight:700;">{recom_str}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{_DIM};">{prov}</td>'
            f'</tr>'
        )

    def _more_row(hidden: int) -> str:
        return (
            f'<tr style="border-bottom:1px solid #DFE6E4;">'
            f'<td colspan="6" style="padding:10px 12px;font-size:12px;color:{_DIM};">'
            f'{render_es("alert_email_more_row", n=hidden, s="s" if hidden != 1 else "")}'
            f'</td></tr>'
        )

    n_critical = len(critical_items)
    n_warning  = len(warning_items)

    badge_critical = render_es("alert_email_badge_critical")
    badge_warning  = render_es("alert_email_badge_warning")
    all_items = [_row(i, _RED, badge_critical) for i in critical_items[:_ALERT_MAX_CRITICAL_ROWS]]
    if n_critical > _ALERT_MAX_CRITICAL_ROWS:
        all_items.append(_more_row(n_critical - _ALERT_MAX_CRITICAL_ROWS))
    all_items += [_row(i, _AMB, badge_warning) for i in warning_items[:_ALERT_MAX_WARNING_ROWS]]
    if n_warning > _ALERT_MAX_WARNING_ROWS:
        all_items.append(_more_row(n_warning - _ALERT_MAX_WARNING_ROWS))

    subject_prefix = (
        render_es("alert_email_subject_critical",
                  n=n_critical, s="s" if n_critical > 1 else "")
        if n_critical else
        render_es("alert_email_subject_warning",
                  n=n_warning, s="s" if n_warning > 1 else "")
    )

    def _th(label: str) -> str:
        return (
            f'<th style="padding:8px 12px;text-align:left;color:{_DIM};'
            f'font-size:10px;text-transform:uppercase;">{label}</th>'
        )

    table_html = (
        '<table width="100%" style="border-collapse:collapse;font-size:13px;">'
        '<thead><tr style="background:#EEF2F1;">'
        + "".join(_th(render_es(k)) for k in (
            "alert_email_col_sku", "alert_email_col_name", "alert_email_col_signal",
            "alert_email_col_coverage", "alert_email_col_order", "alert_email_col_supplier",
        ))
        + '</tr></thead><tbody>'
        + "".join(all_items) +
        '</tbody></table>'
    )

    summary_critical = (
        f'<span style="color:#ef4444;font-weight:600;">'
        f'{render_es("alert_email_summary_critical", n=n_critical, s="s" if n_critical > 1 else "")}'
        f'</span> '
    ) if n_critical else ''
    summary_warning = (
        f'<span style="color:#f59e0b;">'
        f'{render_es("alert_email_summary_warning", n=n_warning, s="s" if n_warning > 1 else "")}'
        f'</span>'
    ) if n_warning else ''

    scope_line = ""
    if scope_warehouses:
        scope_text = html_lib.escape(", ".join(scope_warehouses))
        scope_line = (
            f'<p style="color:{_DIM};margin:0 0 12px;font-size:13px;">'
            f'{render_es("digest_scope_line", warehouses=scope_text)}</p>'
        )
        subject_prefix = render_es(
            "digest_scope_subject", subject=subject_prefix,
            warehouses=", ".join(scope_warehouses))

    html = _base_html(
        render_es("alert_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 4px;">{render_es("alert_email_title")}</p>
        {scope_line}
        <p style="color:{_DIM};margin:0 0 24px;font-size:13px;">
          {summary_critical}
          {summary_warning}
        </p>
        {table_html}
        {_advice_block(advice)}
        {_button(render_es("alert_email_cta"), inventory_url)}
        <p style="color:{_DIM};font-size:11px;margin:0;">
          {render_es("alert_email_footer")}
        </p>
        """,
    )
    try:
        _send(to, subject_prefix, html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send inventory alert to %s: %s", to, exc)
        return False


def send_supplier_lead_time_alert_email(
    to: str,
    deviations: list[dict],
    scorecard_url: str,
    tenant_id: str | None = None,
) -> bool:
    """
    Daily digest: suppliers whose recent lead time drifted significantly off
    their own history (feature 3.3). Rows come from
    supplier_health_service.get_lead_time_deviations(). Returns True if sent.
    """
    _RED = "#ef4444"
    _AMB = "#f59e0b"

    def _row(d: dict) -> str:
        # `severity` / `lead_time_recent` / `n_recent` are payload keys owned by
        # supplier_health_service, not user-facing copy — read, never rendered.
        color = _RED if d.get("severity") == "high" else _AMB
        return (
            f'<tr style="border-bottom:1px solid #DFE6E4;">'
            f'<td style="padding:10px 12px;font-size:13px;font-weight:600;">{html_lib.escape(str(d.get("supplier", "")))}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{color};font-weight:700;">'
            f'  {render_es("lead_time_email_days", days=d.get("lead_time_recent"))}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{_DIM};">'
            f'  {render_es("lead_time_email_days", days=d.get("lead_time_historical"))}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{color};font-weight:600;">'
            f'  {render_es("lead_time_email_deviation_days", days=d.get("deviation_days"))}</td>'
            f'<td style="padding:10px 12px;font-size:12px;color:{_DIM};">'
            f'  {render_es("lead_time_email_receptions_ratio", recent=d.get("n_recent"), baseline=d.get("n_baseline"))}</td>'
            f'</tr>'
        )

    n = len(deviations)
    subject = render_es("lead_time_email_subject", n=n, s="es" if n > 1 else "")

    def _th(label: str) -> str:
        return (
            f'<th style="padding:8px 12px;text-align:left;color:{_DIM};'
            f'font-size:10px;text-transform:uppercase;">{label}</th>'
        )

    table_html = (
        '<table width="100%" style="border-collapse:collapse;font-size:13px;">'
        '<thead><tr style="background:#EEF2F1;">'
        + "".join(_th(render_es(k)) for k in (
            "lead_time_email_col_supplier", "lead_time_email_col_current",
            "lead_time_email_col_historical", "lead_time_email_col_deviation",
            "lead_time_email_col_receptions",
        ))
        + '</tr></thead><tbody>'
        + "".join(_row(d) for d in deviations)
        + '</tbody></table>'
    )

    html = _base_html(
        render_es("lead_time_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 4px;">
          {render_es("lead_time_email_heading")}
        </p>
        <p style="color:{_DIM};margin:0 0 24px;font-size:13px;">
          {render_es("lead_time_email_body_many" if n > 1 else "lead_time_email_body_one", n=n)}
        </p>
        {table_html}
        {_button(render_es("lead_time_email_cta"), scorecard_url)}
        <p style="color:{_DIM};font-size:11px;margin:0;">
          {render_es("lead_time_email_footer")}
        </p>
        """,
    )
    try:
        _send(to, subject, html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send supplier lead-time alert to %s: %s", to, exc)
        return False


def _warehouse_list(silent_warehouses: list[dict]) -> str:
    """'Norte (12 d), Sur (9 d)' - names are tenant data, so they are escaped."""
    import html as _html
    return ", ".join(
        f'{_html.escape(str(w["name"]))} ({int(w["days"])} d)' for w in silent_warehouses)


def send_data_freshness_reminder_email(
    to: str,
    sales_age_days: int | None,
    stock_age_days: int | None,
    upload_url: str,
    tenant_id: str | None = None,
    silent_warehouses: list[dict] | None = None,
    scope_warehouses: list[str] | None = None,
) -> bool:
    """
    The reminder that reaches a buyer who stopped opening the app.

    `scope_warehouses`: set only for a recipient limited to some warehouses;
    the message then names them (and `silent_warehouses` holds theirs only).

    `silent_warehouses` ([{name, days}]) names the warehouses that stopped
    reporting while the others kept going; empty/None leaves the message as it
    was.

    Sent by `notifications.freshness_service.run_daily_freshness_reminders`.
    `stock_age_days` is passed only when the stock clock is what triggered the
    reminder, so the email never lists an age that is not part of the problem.
    Returns True if the message reached a transport.
    """
    blocks: list[str] = []
    if sales_age_days is not None:
        blocks.append(
            f'<p style="color:{_DIM};margin:0 0 14px;">'
            f'{render_es("freshness_email_sales", days=sales_age_days)}</p>'
        )
    if stock_age_days is not None:
        blocks.append(
            f'<p style="color:{_DIM};margin:0 0 14px;">'
            f'{render_es("freshness_email_stock", days=stock_age_days)}</p>'
        )

    if silent_warehouses:
        blocks.append(
            f'<p style="color:{_DIM};margin:0 0 14px;">'
            f'{render_es("freshness_email_warehouses", list=_warehouse_list(silent_warehouses))}</p>'
        )

    if scope_warehouses:
        blocks.insert(0, (
            f'<p style="color:{_DIM};margin:0 0 14px;">'
            f'{render_es("digest_scope_line", warehouses=html_lib.escape(", ".join(scope_warehouses)))}</p>'
        ))

    html = _base_html(
        render_es("freshness_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 12px;">
          {render_es("freshness_email_title")}
        </p>
        {"".join(blocks)}
        {_button(render_es("freshness_email_cta"), upload_url)}
        <p style="color:{_DIM};font-size:11px;margin:0;">
          {render_es("freshness_email_footer")}
        </p>
        """,
    )
    if sales_age_days is not None:
        subject = render_es("freshness_email_subject", days=sales_age_days)
    elif stock_age_days is not None:
        subject = render_es("freshness_email_subject_stock", days=stock_age_days)
    else:
        subject = render_es("freshness_email_subject_warehouses")
    if scope_warehouses:
        subject = render_es("digest_scope_subject", subject=subject,
                            warehouses=", ".join(scope_warehouses))
    try:
        _send(to, subject, html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send data-freshness reminder to %s: %s", to, exc)
        return False


# Rows each operator-digest section lists before collapsing into "+N more".
_OPERATOR_DIGEST_MAX_ROWS = 15


def _digest_time(value) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if hasattr(value, "strftime") else str(value or "")


def send_operator_digest_email(
    to: str, failures: dict, window_start, window_end,
) -> bool:
    """The daily list of what failed on this installation (stability §14.g).

    Built by `notifications.operator_digest.run_operator_digest`. Platform
    mail: it speaks for the installation, so it always uses the instance
    transport, never a tenant's. Returns True if the message reached a transport.
    """
    from html import escape

    def _row(headline: str, detail: str) -> str:
        return (
            f'<li style="margin:0 0 10px;">{_strong(escape(headline))}'
            f'<br><span style="color:{_DIM};font-size:12px;">{escape(detail)}</span></li>'
        )

    def _section(title_key: str, rows: list[str]) -> str:
        if not rows:
            return ""
        shown = rows[:_OPERATOR_DIGEST_MAX_ROWS]
        more = len(rows) - len(shown)
        tail = (f'<li style="color:{_DIM};">{escape(render_es("operator_digest_more", n=more))}</li>'
                if more > 0 else "")
        return (
            f'<p style="font-weight:700;margin:20px 0 8px;">'
            f'{escape(render_es(title_key, n=len(rows)))}</p>'
            f'<ul style="padding-left:18px;margin:0;">{"".join(shown)}{tail}</ul>'
        )

    no_error = render_es("operator_digest_no_error")
    jobs = [
        _row(render_es("operator_digest_job_line",
                       tenant=j.get("tenant_name") or j.get("tenant_id"),
                       session=j.get("session_name") or j.get("session_id"),
                       at=_digest_time(j.get("failed_at"))),
             j.get("error") or no_error)
        for j in failures.get("jobs", [])
    ]
    schedules = [
        _row(render_es("operator_digest_job_line",
                       tenant=s.get("tenant_name") or s.get("tenant_id"),
                       session=s.get("session_name") or s.get("session_id"),
                       at=_digest_time(s.get("failed_at"))),
             s.get("error") or no_error)
        for s in failures.get("schedules", [])
    ]
    loops = [
        _row(render_es("operator_digest_loop_line",
                       loop=lp.get("loop"), status=lp.get("last_status"),
                       at=_digest_time(lp.get("last_run_at"))),
             lp.get("last_error") or no_error)
        for lp in failures.get("loops", [])
    ]
    events = [
        _row(render_es("operator_digest_event_line",
                       tenant=e.get("tenant_name") or e.get("tenant_id"),
                       action=e.get("action"), at=_digest_time(e.get("failed_at"))),
             e.get("detail") or no_error)
        for e in failures.get("events", [])
    ]
    total = len(jobs) + len(schedules) + len(loops) + len(events)

    title = render_es("operator_digest_title")
    html = _base_html(
        title,
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 12px;">{title}</p>
        <p style="color:{_DIM};margin:0 0 8px;">
          {escape(render_es("operator_digest_intro",
                            start=_digest_time(window_start), end=_digest_time(window_end)))}
        </p>
        {_section("operator_digest_section_jobs", jobs)}
        {_section("operator_digest_section_schedules", schedules)}
        {_section("operator_digest_section_loops", loops)}
        {_section("operator_digest_section_events", events)}
        <p style="color:{_DIM};font-size:11px;margin:24px 0 0;">
          {escape(render_es("operator_digest_footer"))}
        </p>
        """,
    )
    subject = render_es("operator_digest_subject", n=total, s="" if total == 1 else "s")
    try:
        _send(to, subject, html)
        return True
    except Exception as exc:
        log.error("Failed to send operator digest to %s: %s", to, exc)
        return False


def send_training_complete_email(
    to: str, session_name: str, dashboard_url: str,
    tenant_id: str | None = None,
) -> bool:
    """Notify user when a training job finishes. Returns True if sent."""
    html = _base_html(
        "Training complete",
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">Training complete ✓</p>
        <p style="color:{_DIM};margin:0 0 20px;">
          Your forecast session <strong style="color:{_TEXT};">{html_lib.escape(str(session_name))}</strong>
          has finished training. Head to the dashboard to view your results,
          model metrics, and inventory recommendations.
        </p>
        {_button("View results", dashboard_url)}
        """,
    )
    try:
        _send(to, f"Training complete — {session_name}", html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send training complete email to %s: %s", to, exc)
        return False


def send_po_to_supplier_email(
    *,
    to: str,
    supplier_name: str,
    po_log_id: str,
    items: list[dict],
    pdf_bytes: bytes,
    pdf_filename: str,
    po_ref: str | None = None,
    tenant_id: str | None = None,
    confirm_url: str | None = None,
    confirm_expires_text: str | None = None,
    language: str = "es",
) -> bool:
    """Send a purchase order's PDF to its supplier. Returns True if sent.

    `confirm_url` (optional) is the supplier's confirmation link — a credential,
    so it is only ever placed in the message addressed to that supplier."""
    ref = po_ref or po_log_id
    confirm_html = ""
    if confirm_url:
        expiry = (f'<p style="color:{_DIM};font-size:11px;margin:8px 0 0;">'
                  f'{html_lib.escape(render(language, "po_confirm_email_expiry", date=confirm_expires_text))}</p>'
                  if confirm_expires_text else "")
        confirm_html = (
            f'<p style="color:{_DIM};margin:20px 0 12px;">'
            f'{html_lib.escape(render(language, "po_confirm_email_text"))}</p>'
            + _button(render(language, "po_confirm_email_button"),
                      html_lib.escape(confirm_url, quote=True))
            + expiry
        )
    def _row(item: dict) -> str:
        # This mail leaves the company: the supplier's client renders it.
        sku = html_lib.escape(str(item.get("sku", "")))
        name = html_lib.escape(str(item.get("display_name") or item.get("sku", "")))
        qty = item.get("final_qty") or 0
        return (
            f'<tr style="border-bottom:1px solid #DFE6E4;">'
            f'<td style="padding:8px 10px;font-family:monospace;font-size:12px;">{sku}</td>'
            f'<td style="padding:8px 10px;font-size:12px;color:{_DIM};">{name}</td>'
            f'<td style="padding:8px 10px;font-size:12px;font-weight:600;">{format_qty(qty)}</td>'
            f'</tr>'
        )

    def _th(label: str) -> str:
        return (
            f'<th style="padding:8px 10px;text-align:left;color:{_DIM};'
            f'font-size:10px;text-transform:uppercase;">{label}</th>'
        )

    table_html = (
        '<table width="100%" style="border-collapse:collapse;font-size:13px;">'
        '<thead><tr style="background:#EEF2F1;">'
        + "".join(_th(render_es(k)) for k in (
            "po_email_col_sku", "po_email_col_product", "po_email_col_qty",
        ))
        + '</tr></thead><tbody>' + "".join(_row(i) for i in items) + '</tbody></table>'
    )

    html = _base_html(
        render_es("po_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">{render_es("po_email_title")}</p>
        <p style="color:{_DIM};margin:0 0 20px;">
          {render_es("po_email_body", supplier=supplier_name)}
        </p>
        {table_html}
        {confirm_html}
        <p style="color:{_DIM};font-size:11px;margin:20px 0 0;">
          {render_es("po_email_reference", reference=ref)}
        </p>
        """,
    )
    try:
        _send(to, render_es("po_email_subject", reference=ref), html,
              attachment={"filename": pdf_filename, "content_bytes": pdf_bytes},
              tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send PO email to supplier %s <%s>: %s", supplier_name, to, exc)
        return False


def send_supplier_response_email(
    *, to: str, supplier_name: str, po_ref: str, confirmed: int, changed: int,
    declined: int, url: str, language: str = "es", tenant_id: str | None = None,
) -> bool:
    """Tell the buyer that a supplier answered the confirmation link. Returns
    True on success. The supplier's free-text notes are NOT in this message:
    they are the supplier's words and are read on the order, escaped."""
    safe_supplier = html_lib.escape(supplier_name)
    safe_ref = html_lib.escape(po_ref)
    if changed == 0 and declined == 0:
        body = render(language, "po_response_email_all_ok",
                      supplier=safe_supplier, reference=safe_ref)
    else:
        body = render(language, "po_response_email_changes",
                      supplier=safe_supplier, reference=safe_ref,
                      confirmed=confirmed, changed=changed, declined=declined)
    html = _base_html(
        render(language, "po_response_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render(language, "po_response_email_title")}
        </p>
        <p style="color:{_DIM};margin:0 0 20px;">{body}</p>
        {_button(render(language, "po_response_email_button"), html_lib.escape(url, quote=True))}
        """,
    )
    try:
        _send(to, render(language, "po_response_email_subject",
                         supplier=supplier_name, reference=po_ref),
              html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send supplier response email to %s: %s", to, exc)
        return False


# ── Monthly recap ─────────────────────────────────────────────────────────────
# Amounts follow the tenant's currency setting (backend/api/v1/currency.py), not
# a hardcoded colón: this email is the one figure-bearing message StockAI sends on
# its own initiative, and a customer on USD used to read ₡ in the subject line.
# LatAm convention throughout: period as the thousands separator, comma for the
# decimals — which is why this does not go through `formatting.money`.
def _fmt_money(value: float, currency: dict | None = None) -> str:
    """Amount in the tenant's currency, LatAm-punctuated: ₡1.250.000 / $9.402,55.
    `currency` is what `currency_of(tenant_id)` returns; omitting it renders the
    anchor market's colón, exactly as this did before the setting existed."""
    cur = currency or DEFAULT_CURRENCY
    symbol = cur.get("symbol") or DEFAULT_CURRENCY["symbol"]
    declared = cur.get("decimals")
    decimals = declared if isinstance(declared, int) else 0
    whole, _, cents = f"{value:,.{decimals}f}".partition(".")
    out = symbol + whole.replace(",", ".")
    return f"{out},{cents}" if cents else out


def _month_label(month_key: str) -> str:
    """'2026-06' -> 'junio de 2026'. The month names, the joiner and the ordering
    all belong to the copy catalog — the PDF needs the same three and had grown
    its own copy of the list."""
    year, month = (int(p) for p in month_key.split("-"))
    return render_month(year, month)


def _recap_metric_block(value: str, label: str, note: str, color: str) -> str:
    """One big-number tile. `note` states where the number comes from."""
    return (
        f'<td style="padding:14px 16px;vertical-align:top;">'
        f'<div style="font-size:30px;font-weight:800;color:{color};line-height:1;">{value}</div>'
        f'<div style="font-size:13px;font-weight:600;color:{_TEXT};margin-top:6px;">{label}</div>'
        f'<div style="font-size:11px;color:{_DIM};margin-top:4px;line-height:1.5;">{note}</div>'
        f'</td>'
    )


def send_monthly_roi_email(to: str, report: dict, roi_url: str,
                           currency: dict | None = None,
                           tenant_id: str | None = None) -> bool:
    """
    Monthly recap of what the buyer did with StockAI.

    Every figure comes straight from `get_month_report`; metrics that could not
    be derived from the tenant's own records are omitted from the email rather
    than shown as zero. Returns True if the email was handed to the transport.

    `currency` is the tenant's currency setting, resolved once per tenant by the
    caller (the recap loop mails several recipients from one report).
    """
    _GRN = "#22c55e"
    _RED = "#ef4444"
    month_label = _month_label(report["month"])

    tiles: list[str] = []

    adoption = report.get("adoption_rate")
    if adoption is not None:
        tiles.append(_recap_metric_block(
            f"{round(adoption * 100)}%",
            render_es("roi_email_metric_adoption_label"),
            render_es("roi_email_metric_adoption_note",
                      followed=report["recommendations_followed"],
                      shown=report["recommendations_shown"]),
            _PRIMARY,
        ))

    risks = report.get("urgent_lines_ordered")
    if risks:
        tiles.append(_recap_metric_block(
            f"{risks}",
            render_es("roi_email_metric_urgent_lines_label"),
            render_es("roi_email_metric_urgent_lines_note"),
            _RED,
        ))

    capital = report.get("capital_freed")
    if capital is not None:
        tiles.append(_recap_metric_block(
            _fmt_money(capital, currency),
            render_es("roi_email_metric_capital_label"),
            render_es("roi_email_metric_capital_note"),
            _GRN,
        ))

    managed = report.get("managed_purchase_value")
    if managed is not None:
        # When some ordered lines are left out of the sum — no unit cost, or a
        # foreign currency with no rate — the figure is a floor. /impacto prints
        # it as "≥ X" (stability 2.6, O4); this tile printed the partial sum as
        # the month's total (math audit 2026-10-01), and then still did for a
        # month whose only gap was an unconverted line. The flag and both counts
        # come from value_completeness, the rule every total shares.
        complete = report.get("managed_purchase_value_complete") is not False
        note = render_es("roi_email_metric_purchases_note")
        if not complete:
            missing = []
            without_cost = int(report.get("managed_purchase_lines_without_cost") or 0)
            unconverted = int(report.get("managed_purchase_lines_unconverted") or 0)
            if without_cost:
                missing.append(render_es("roi_email_metric_purchases_without_cost",
                                         n=without_cost))
            if unconverted:
                missing.append(render_es("roi_email_metric_purchases_unconverted",
                                         n=unconverted))
            if missing:
                note = (f'{note} {render_es("roi_email_metric_purchases_floor")} '
                        f'{"; ".join(missing)}.')
        tiles.append(_recap_metric_block(
            floor_prefix(complete) + _fmt_money(managed, currency),
            render_es("roi_email_metric_purchases_label"),
            note,
            _TEXT,
        ))

    # Two tiles per row keeps the layout readable in narrow mail clients.
    rows = "".join(
        f'<tr>{"".join(tiles[i:i + 2])}</tr>' for i in range(0, len(tiles), 2)
    )
    tiles_html = (
        f'<table width="100%" style="border-collapse:collapse;background:#EEF2F1;'
        f'border-radius:10px;margin:0 0 20px;">{rows}</table>'
    )

    headline = (
        render_es("roi_email_headline_capital",
                  month=month_label, amount=_fmt_money(capital, currency))
        if capital is not None
        else render_es("roi_email_headline_default", month=month_label)
    )
    title = render_es("roi_email_title", month=month_label)

    html = _base_html(
        title,
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">{title}</p>
        <p style="color:{_DIM};margin:0 0 20px;font-size:13px;">{headline}</p>
        {tiles_html}
        {_button(render_es("roi_email_cta"), roi_url)}
        <p style="color:{_DIM};font-size:11px;margin:0;line-height:1.6;">
          {render_es("roi_email_footer")}
        </p>
        """,
    )

    subject = (
        render_es("roi_email_subject_capital",
                  month=month_label, amount=_fmt_money(capital, currency))
        if capital is not None
        else render_es("roi_email_subject_default", month=month_label)
    )
    try:
        _send(to, subject, html, tenant_id=tenant_id)
        return True
    except Exception as exc:
        log.error("Failed to send monthly recap to %s: %s", to, exc)
        return False


def send_upgrade_request_email(
    *,
    to: str,
    tenant_name: str,
    tenant_id: str,
    requester: str,
    limit_key: str | None,
    message: str,
    contact: str,
) -> bool:
    """Tell us that a customer wants to pay. Returns True if sent.

    Deliberately in English and deliberately plain: this one goes to us, not to
    a customer, so it is not end-user copy and needs no locale catalog. It is
    also not the record — `upgrade_requests` is. If this send fails the row is
    already committed, which is the whole point: the most expensive silent
    failure this product could have is losing an "I want to pay you".
    """
    # Every field here is typed by the customer — a trial tenant can file one.
    esc = html_lib.escape
    tenant_name_h, requester_h = esc(tenant_name or ""), esc(requester or "")
    contact_h, message_h, limit_h = esc(contact or ""), esc(message or ""), esc(limit_key or "")
    html = _base_html(
        "Upgrade request",
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">{tenant_name_h} wants more room</p>
        <p style="color:{_DIM};margin:0 0 4px;">Tenant: <strong style="color:{_TEXT};">{tenant_name_h}</strong> ({tenant_id})</p>
        <p style="color:{_DIM};margin:0 0 4px;">Asked by: <strong style="color:{_TEXT};">{requester_h}</strong></p>
        <p style="color:{_DIM};margin:0 0 4px;">Reach them at: <strong style="color:{_TEXT};">{contact_h or "—"}</strong></p>
        <p style="color:{_DIM};margin:0 0 20px;">Hit the limit: <strong style="color:{_TEXT};">{limit_h or "—"}</strong></p>
        <p style="color:{_TEXT};margin:0 0 8px;white-space:pre-wrap;">{message_h or "(no message)"}</p>
        <p style="color:{_DIM};font-size:12px;">
          Move them over with: UPDATE tenants SET tier = 'pro' (or 'max', or 'corporate') WHERE id = '{tenant_id}';
        </p>
        """,
    )
    try:
        _send(to, f"Upgrade request — {tenant_name}", html)
        return True
    except Exception as exc:
        log.error("Failed to send upgrade request email to %s: %s", to, exc)
        return False


def send_feedback_email(
    *,
    to: str,
    tenant_name: str,
    tenant_id: str,
    report: dict,
    screenshot=None,
) -> bool:
    """Tell the instance contact about a feedback report. Returns True if sent.

    Goes to us, not to a customer, so like the upgrade request it is plain
    English and needs no locale catalog. Everything the person typed is escaped:
    this is HTML that a person controls. The screenshot, when there is one,
    travels as an attachment (both transports support it); the stored file in
    `storage/feedback/` stays the record. The log line names ids only.
    """
    def esc(value) -> str:
        return html_lib.escape(str(value)) if value not in (None, "") else "—"

    def yes_no(flag) -> str:
        return "yes" if flag else "no"

    body = f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">Feedback from {esc(tenant_name)}</p>
        <p style="color:{_DIM};margin:0 0 4px;">Report: <strong style="color:{_TEXT};">{esc(report.get("id"))}</strong> · tenant {esc(tenant_id)}</p>
        <p style="color:{_DIM};margin:0 0 4px;">From: <strong style="color:{_TEXT};">{esc(report.get("account_email"))}</strong></p>
        <p style="color:{_DIM};margin:0 0 4px;">Error code: <strong style="color:{_TEXT};">{esc(report.get("error_code"))}</strong></p>
        <p style="color:{_DIM};margin:0 0 4px;">Page: <strong style="color:{_TEXT};">{esc(report.get("page_path"))}</strong> · app {esc(report.get("app_version"))}</p>
        <p style="color:{_DIM};margin:0 0 4px;">Browser: {esc(report.get("user_agent"))}</p>
        <p style="color:{_DIM};margin:0 0 4px;">May e-mail them about this report: <strong style="color:{_TEXT};">{yes_no(report.get("consent_reply"))}</strong></p>
        <p style="color:{_DIM};margin:0 0 16px;">Product-news opt-in: <strong style="color:{_TEXT};">{yes_no(report.get("consent_news"))}</strong></p>
        <p style="color:{_TEXT};margin:0 0 16px;white-space:pre-wrap;">{esc(report.get("message"))}</p>
        <p style="color:{_DIM};font-size:12px;">{"Screenshot attached." if screenshot is not None else "No screenshot was included."}</p>
    """
    attachment = None
    if screenshot is not None:
        attachment = {
            "filename": f"feedback-{report.get('id')}.{screenshot.ext}",
            "content_bytes": screenshot.content,
        }
    try:
        _send(to, f"Feedback — {tenant_name}", _base_html("Feedback", body), attachment)
        return True
    except Exception as exc:
        log.error("Failed to send feedback email for report %s: %s", report.get("id"), exc)
        return False


def send_learning_code(to: str, code: str, lang: str = "es") -> bool:
    """The 6-digit code that opens the public certification exam. True if sent."""
    from backend.config import OTP_EXPIRE_MINUTES
    from backend.notifications.locale import render
    html = _base_html(
        render(lang, "learning_code_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">
          {render(lang, "learning_code_email_heading")}
        </p>
        <p style="color:{_DIM};margin:0 0 24px;">
          {render(lang, "learning_code_email_intro")}
        </p>
        <div style="text-align:center;margin:24px 0;">
          <span style="display:inline-block;letter-spacing:10px;font-size:36px;
                       font-weight:800;color:{_PRIMARY};background:#EEF2F1;
                       border:1px solid #DFE6E4;border-radius:10px;
                       padding:14px 24px;font-family:monospace;">{code}</span>
        </div>
        <p style="color:{_DIM};font-size:12px;margin:0;">
          {render(lang, "learning_code_email_expiry", minutes=OTP_EXPIRE_MINUTES)}
        </p>
        """,
        footer=render(lang, "learning_email_footer"),
    )
    try:
        _send(to, render(lang, "learning_code_email_subject"), html)
        return True
    except Exception as exc:
        log.error("Failed to send the certification code to %s: %s", to, exc)
        return False


def send_learning_certificate(to: str, cert: dict, url: str, pdf: bytes, lang: str = "es") -> bool:
    """The certificate, attached as a PDF, with the link anyone can verify it at."""
    import html as html_lib
    from backend.notifications.locale import render
    html = _base_html(
        render(lang, "learning_cert_email_title"),
        f"""
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;color:{_TEXT};">
          {render(lang, "learning_cert_email_heading", name=html_lib.escape(cert["full_name"]))}
        </p>
        <p style="color:{_DIM};margin:0 0 8px;">
          {render(lang, "learning_cert_email_intro", score=cert["score"], total=cert["total"], code=_strong(cert["code"]))}
        </p>
        {_button(render(lang, "learning_cert_email_button"), html_lib.escape(url))}
        """,
        footer=render(lang, "learning_email_footer"),
    )
    try:
        _send(to, render(lang, "learning_cert_email_subject"), html,
              attachment={"filename": f"certificado-stockai-{cert['code']}.pdf", "content_bytes": pdf,
                          "content_type": "application/pdf"})
        return True
    except Exception as exc:
        log.error("Failed to send the certificate %s to %s: %s", cert.get("code"), to, exc)
        return False
