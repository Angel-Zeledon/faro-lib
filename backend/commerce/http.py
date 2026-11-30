"""One HTTP door for every connector: timeouts, 429/5xx retry, coded failures.

`_transport` and `sleep` are the test seams (an `httpx.MockTransport` and a no-op
sleep), so contract tests never touch the network and never wait.
"""

from __future__ import annotations

import time
from typing import Any, Optional

import httpx

from backend.errors import AppError

TIMEOUT_S = 30.0
MAX_ATTEMPTS = 4
MAX_WAIT_S = 60.0

_transport: Optional[httpx.BaseTransport] = None
sleep = time.sleep


def retry_after_seconds(resp: httpx.Response, attempt: int) -> float:
    """The vendor's `Retry-After` (seconds) when it sends one, else 1, 2, 4 ..."""
    raw = resp.headers.get("Retry-After")
    try:
        if raw is not None:
            return min(max(float(raw), 0.0), MAX_WAIT_S)
    except ValueError:
        pass
    return min(float(2 ** attempt), MAX_WAIT_S)


def request(method: str, url: str, *, headers: Optional[dict] = None, params: Optional[dict] = None,
            json: Any = None, data: Optional[dict] = None) -> httpx.Response:
    """Send one request. Retries 429 and 5xx; returns every other status to the
    caller (a 401 means different things to different vendors). Never follows
    redirects: the hosts are fixed, a redirect elsewhere is not ours to chase."""
    last: Optional[httpx.Response] = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False, transport=_transport) as client:
                resp = client.request(method, url, headers=headers, params=params, json=json, data=data)
        except httpx.TimeoutException:
            if attempt == MAX_ATTEMPTS - 1:
                raise AppError("commerce_unreachable", "The store did not answer in time.",
                               status_code=502, params={"reason": "timeout"}) from None
            sleep(min(float(2 ** attempt), MAX_WAIT_S))
            continue
        except httpx.HTTPError as exc:
            raise AppError("commerce_unreachable", "The store could not be reached.",
                           status_code=502, params={"reason": type(exc).__name__}) from None
        if resp.status_code == 429 or resp.status_code >= 500:
            last = resp
            if attempt < MAX_ATTEMPTS - 1:
                sleep(retry_after_seconds(resp, attempt) if resp.status_code == 429
                      else min(float(2 ** attempt), MAX_WAIT_S))
                continue
            break
        return resp
    assert last is not None
    if last.status_code == 429:
        raise AppError("commerce_rate_limited", "The store asked us to slow down and kept refusing.",
                       status_code=429, params={"retry_after": int(retry_after_seconds(last, 0))})
    raise AppError("commerce_vendor_unavailable", "The store's API is failing right now.",
                   status_code=502, params={"status": last.status_code})


def json_body(resp: httpx.Response, expect: type = dict) -> Any:
    """The parsed body, which must be a JSON `expect` (object by default, or
    list): a store answering an array where an object belongs, or the reverse, is
    a coded failure here instead of an AttributeError in the caller."""
    try:
        body = resp.json()
    except ValueError:
        raise AppError("commerce_bad_response", "The store answered with something that is not JSON.",
                       status_code=502, params={"status": resp.status_code}) from None
    if not isinstance(body, expect):
        raise AppError("commerce_bad_response", "The store answered with an unexpected JSON shape.",
                       status_code=502, params={"status": resp.status_code})
    return body
