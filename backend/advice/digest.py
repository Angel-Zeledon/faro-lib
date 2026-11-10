"""The account's advice, ready for the 08:00 digest (email and WhatsApp).

The digest reads the SAME advice the /compras panel shows (`service.get_advice`,
through the same cache): an item the model reworded and the grounding check
passed travels as that text; every other item is rendered from
`backend/notifications/locale.py` (`advice_<text_code>`), in the digest's
language. Whether any of it is the rule-based version is carried along, so the
message can say so — the same honesty the screen owes.

Items /compras already shows in its own panels are NOT left out here: the digest
has no such panels. Never raises — a digest must go out without its advice
rather than not at all.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from backend.notifications.locale import render, render_date

log = logging.getLogger(__name__)

DIGEST_ITEMS = 3
_DATE_PARAMS = ("due", "date", "peak_date", "order_by", "through", "latest")


def _localized_params(params: dict, language: str) -> dict:
    out = dict(params)
    for key in _DATE_PARAMS:
        value = out.get(key)
        if isinstance(value, str) and len(value) >= 10:
            try:
                d = date.fromisoformat(value[:10])
            except ValueError:
                continue
            out[key] = render_date(d) if language == "es" else d.isoformat()
    return out


def render_item(item: dict, language: str) -> str:
    """One item as the digest prints it."""
    if item.get("source") == "ai" and item.get("ai_text"):
        return str(item["ai_text"])
    try:
        return render(language, f"advice_{item['text_code']}",
                      **_localized_params(item.get("params") or {}, language))
    except (KeyError, IndexError, ValueError) as exc:
        log.warning("advice digest: cannot render %s: %s", item.get("text_code"), exc)
        return str(item.get("text") or "")


def advice_for_digest(tenant_id: str, user_id: str, app_url: str, *,
                      language: str = "es", limit: int = DIGEST_ITEMS) -> Optional[dict]:
    """{"items": [{"text", "url"}], "rules_only": bool} for the top advice, or
    None when there is none (or it could not be built)."""
    from backend.advice.service import get_advice
    from backend.auth.guards import CurrentUser

    try:
        # A company-wide recipient of the digest, at the least privilege: every
        # read behind the advice is a GET a viewer may make.
        result = get_advice(CurrentUser(user_id=user_id, tenant_id=tenant_id, role="viewer"),
                            language)
    except Exception as exc:  # noqa: BLE001 — the digest goes out without it
        log.warning("advice digest: failed for tenant=%s: %s", tenant_id, exc)
        return None
    items = (result or {}).get("items") or []
    if not items:
        return None
    base = (app_url or "").rstrip("/")
    top = items[:limit]
    return {
        "items": [{"text": render_item(i, language),
                   "url": f"{base}{(i.get('action') or {}).get('route') or '/compras'}"}
                  for i in top],
        "rules_only": all(i.get("source") != "ai" for i in top),
    }
