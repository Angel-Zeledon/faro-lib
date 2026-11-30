"""The loop that runs every due online-store connection.

A claim loop like `sales_sync.scheduler`: each due connection is leased
(`FOR UPDATE SKIP LOCKED`), so a second instance is harmless. Connections run one
after another on this thread; a store's interval is hours, not seconds.
"""

from __future__ import annotations

import logging
import time

from backend.commerce import service

log = logging.getLogger(__name__)

POLL_SECONDS = 30


def run_due_once(limit: int = 5) -> int:
    made = 0
    for row in service.claim_due(limit):
        try:
            service.run(dict(row))
        except Exception:  # noqa: BLE001 - run() does not raise; this is the last net
            log.exception("commerce sync: %s failed outside run()", row.get("id"))
        made += 1
    return made


def loop() -> None:
    log.info("Commerce sync loop started")
    while True:
        made = 0
        try:
            made = run_due_once()
        except Exception as e:  # noqa: BLE001
            log.error("Commerce sync loop error: %s", e, exc_info=True)
        if made == 0:
            time.sleep(POLL_SECONDS)
