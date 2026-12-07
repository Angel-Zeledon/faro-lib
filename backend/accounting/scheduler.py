"""The loop that runs every due accounting connection.

A claim loop like `commerce.scheduler`: each due connection is leased
(`FOR UPDATE SKIP LOCKED`), so a second instance is harmless. Connections run one
after another on this thread; an interval is hours, not seconds.
"""

from __future__ import annotations

import logging
import time

from backend.accounting import service

log = logging.getLogger(__name__)

POLL_SECONDS = 60


def run_due_once(limit: int = 5) -> int:
    made = 0
    for row in service.claim_due(limit):
        try:
            service.run(dict(row))
        except Exception:  # noqa: BLE001 - run() does not raise unasked; this is the last net
            log.exception("accounting sync: %s failed outside run()", row.get("id"))
        made += 1
    return made


def loop() -> None:
    log.info("Accounting sync loop started")
    while True:
        made = 0
        try:
            made = run_due_once()
        except Exception as e:  # noqa: BLE001
            log.error("Accounting sync loop error: %s", e, exc_info=True)
        if made == 0:
            time.sleep(POLL_SECONDS)
