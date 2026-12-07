"""The accounting connectors' HTTP door: the online-store connectors' own
(`commerce.http`: timeouts, 429/5xx retry with Retry-After, no redirects), with
its failures re-coded so the screen says "the accounting system" and not "the
store". The test seams are `commerce.http._transport` and `commerce.http.sleep`.
"""

from __future__ import annotations

from typing import Any

import httpx

from backend.commerce import http as _door
from backend.errors import AppError


def _recode(exc: AppError) -> AppError:
    params = exc.params or None
    if exc.code == "commerce_unreachable":
        return AppError("accounting_unreachable", "The accounting system could not be reached.",
                        status_code=502, params=params)
    if exc.code == "commerce_rate_limited":
        return AppError("accounting_rate_limited",
                        "The accounting system asked us to slow down and kept refusing.",
                        status_code=429, params=params)
    if exc.code == "commerce_vendor_unavailable":
        return AppError("accounting_vendor_unavailable", "The accounting system's API is failing right now.",
                        status_code=502, params=params)
    if exc.code == "commerce_bad_response":
        return AppError("accounting_bad_response", "The accounting system answered unexpectedly.",
                        status_code=502, params=params)
    return exc


def request(method: str, url: str, **kwargs: Any) -> httpx.Response:
    try:
        return _door.request(method, url, **kwargs)
    except AppError as exc:
        raise _recode(exc) from None


def json_body(resp: httpx.Response, expect: type = dict) -> Any:
    try:
        return _door.json_body(resp, expect)
    except AppError as exc:
        raise _recode(exc) from None
