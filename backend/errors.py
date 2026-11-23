"""
User-facing application errors carrying a STABLE machine code.

This is the reusable pattern for keeping backend code English while the user
still sees Spanish. Instead of raising a hardcoded Spanish sentence, raise an
``AppError`` with:

  - ``code``   — a stable snake_case English identifier (e.g. ``reception_over_pending``)
  - ``params`` — the dynamic values that would have been interpolated (sku, qty…)
  - ``message``— an English fallback sentence, shown only when the client has no
                 mapping for ``code``
  - ``status_code`` — the HTTP status the API responds with

The FastAPI handler (``backend/main.py`` → ``app_error_handler``) serializes it
to the existing error envelope, adding ``error_code`` and ``error_params`` next
to ``detail`` (the English fallback) without breaking the ``detail`` contract.
The frontend maps ``error_code`` → an ``errors.<code>`` i18n string (es + en),
interpolating ``params`` — so the localized (Spanish) wording lives in exactly
one place and the backend stays English.

``AppError`` subclasses ``ValueError`` on purpose: existing ``except ValueError``
handlers (the API layer's service-error catches, the WhatsApp tool layer) keep
working and fall back to the English ``message`` via ``str(exc)`` until they are
migrated to consume ``code``/``params`` directly in later slices.
"""

from __future__ import annotations

from typing import Any, Optional


class AppError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 422,
        params: Optional[dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.params: dict[str, Any] = dict(params or {})


def internal_error(exc: BaseException, what: str) -> AppError:
    """An unexpected failure inside a route, answered the way the global 500
    handler answers one: a stable code and nothing about the internals.

    `raise HTTPException(500, detail=str(e))` used to hand the exception text
    (SQL fragments, file paths, a library's English) to whoever called — an
    API key, the MCP connector, the person behind it. The text belongs in the
    log, with its traceback; the caller gets `internal_error`, which every
    screen already translates."""
    import logging
    logging.getLogger("backend.errors").error("%s failed: %s", what, exc, exc_info=exc)
    return AppError("internal_error", "An unexpected error occurred.", status_code=500)
