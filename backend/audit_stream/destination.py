"""Save-time check of the audit-stream destination URL.

The first of two checks (the second is `service._send`, through the webhook SSRF
guard, on every delivery). It is deliberately strict: a URL whose authority two
parsers could read differently is refused instead of guessed at. Reuses the one
address classifier (`backend/datasources/network.py`); only the error codes and
texts are this feature's (`audit_stream_*`).
"""
from __future__ import annotations

import ipaddress
import re
import unicodedata
from datetime import date, datetime, timezone
from typing import Optional

from backend.datasources import network
from backend.errors import AppError

MAX_URL_LENGTH = 2048
PREFIX = "audit_stream"

_ISO_INSTANT = re.compile(
    r"(\d{4}-\d{2}-\d{2})[Tt](\d{2}:\d{2}:\d{2})(\.\d+)?([Zz]|[+-]\d{2}:\d{2})", re.ASCII)
_ISO_DATE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}", re.ASCII)


def _bad() -> AppError:
    return AppError(f"{PREFIX}_url_invalid",
                    "The URL must be https://host/path without credentials.", status_code=422)


def parse_https(url: str) -> tuple[str, int]:
    """`https://host[:port]/path` -> (host lowercased without brackets, port)."""
    if (not url or len(url) > MAX_URL_LENGTH
            or any(unicodedata.category(c) == "Cc" or c.isspace() or c == "\\" for c in url)):
        raise _bad()
    if url[:8].lower() != "https://":
        raise _bad()
    rest = url[8:]
    end = len(rest)
    for i, c in enumerate(rest):
        if c in "/?#":
            end = i
            break
    authority = rest[:end]
    if not authority or "@" in authority or not authority.isascii():
        raise _bad()
    port_text: Optional[str]
    if authority.startswith("["):
        inner = authority[1:]
        close = inner.find("]")
        if close < 0:
            raise _bad()
        after = inner[close + 1:]
        if after == "":
            port_text = None
        elif after.startswith(":"):
            port_text = after[1:]
        else:
            raise _bad()
        host = inner[:close]
    elif ":" in authority:
        host, _, port_text = authority.rpartition(":")
    else:
        host, port_text = authority, None
    if not host:
        raise _bad()
    if any(c in host for c in ":[]"):
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            raise _bad()
    if port_text is None:
        port = 443
    else:
        if not port_text or not (port_text.isascii() and port_text.isdigit()):
            raise _bad()
        port = int(port_text)
        if not 0 < port <= 65535:
            raise _bad()
    return host.lower(), port


def host_of(url: str) -> Optional[str]:
    try:
        return parse_https(url)[0]
    except AppError:
        return None


def check_destination(url: str, *, allow_private: bool) -> None:
    """Parse, resolve, and refuse unless EVERY address the host resolves to is
    allowed."""
    host, port = parse_https(url)
    try:
        addresses = network.resolve(host, port)
    except AppError as exc:
        if exc.code != "data_source_dns_failed":
            raise
        reason = (exc.params or {}).get("reason", "not_found")
        raise AppError(f"{PREFIX}_host_unresolvable", f"The host name {host} does not resolve.",
                       status_code=422, params={"host": host, "reason": reason}) from exc
    if not addresses:
        raise AppError(f"{PREFIX}_host_unresolvable", f"The host name {host} does not resolve.",
                       status_code=422, params={"host": host, "reason": "not_found"})
    for ip in addresses:
        verdict = network.classify(ip, allow_private=allow_private)
        if verdict.allowed:
            continue
        category = verdict.category
        if category in ("private", "loopback"):
            raise AppError(
                f"{PREFIX}_host_not_allowed",
                f"The host {host} resolves to {ip.compressed} ({category}), which this installation "
                f"does not send to. A self-hosted installation can allow private networks with "
                f"{network.ALLOW_PRIVATE_SETTING}=true.",
                status_code=422,
                params={"host": host, "address": ip.compressed, "category": category,
                        "setting": network.ALLOW_PRIVATE_SETTING})
        raise AppError(
            f"{PREFIX}_host_forbidden",
            f"The host {host} resolves to {ip.compressed} ({category}), an address nothing may be sent to.",
            status_code=422,
            params={"host": host, "address": ip.compressed, "category": category})


def parse_since(text: str) -> Optional[datetime]:
    """`since` as an instant: an RFC 3339 timestamp, or a date (midnight UTC)."""
    t = text.strip()
    m = _ISO_INSTANT.fullmatch(t)
    if m:
        day, clock, frac, zone = m.groups()
        frac = (frac or "")[:7].ljust(7, "0")[:7] if frac else ""
        zone = "+00:00" if zone in ("Z", "z") else zone
        try:
            dt = datetime.fromisoformat(f"{day}T{clock}{frac}{zone}")
        except ValueError:
            return None
        return dt.astimezone(timezone.utc)
    if _ISO_DATE.fullmatch(t):
        try:
            d = date.fromisoformat("-".join(p.zfill(2) if i else p.zfill(4)
                                           for i, p in enumerate(t.split("-"))))
        except ValueError:
            return None
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    return None
