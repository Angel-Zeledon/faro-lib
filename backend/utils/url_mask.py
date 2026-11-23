"""Show where a URL points without the credential it may carry.

Export links, share links and incoming-webhook addresses have nowhere else to
put their secret: it is in the path (Slack, Teams), in the query (`?sig=`,
`?dd-api-key=`) or before the host. Scheme and host say where; the rest is what
opens the door.
"""
from __future__ import annotations

from urllib.parse import urlsplit

MASKED_PATH = "/***"


def mask_url(url: str) -> str:
    """`https://host[:port]/***`, or `https://host` when there was nothing more."""
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return "***"
    host = parts.netloc.rpartition("@")[2]
    if not parts.scheme or not host:
        return "***"
    origin = f"{parts.scheme}://{host}"
    bare = (parts.path in ("", "/") and not parts.query and not parts.fragment
            and "@" not in parts.netloc)
    return origin if bare else origin + MASKED_PATH
