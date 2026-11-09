"""The loop that runs every due sales sync.

A claim loop, not a cron: each due sync is leased (`FOR UPDATE SKIP LOCKED`), so
it runs beside the job worker and a second instance is harmless. Syncs run one
after another on this thread; a company's interval is hours, not seconds.
"""

from __future__ import annotations

import logging
import time

from backend.sales_sync import service

log = logging.getLogger(__name__)

POLL_SECONDS = 30


def run_due_once(limit: int = 5) -> int:
    """Run the syncs that are due. Returns how many ran."""
    made = 0
    for row in service.claim_due(limit):
        try:
            service.run(dict(row))
        except Exception:  # noqa: BLE001 - run() does not raise; this is the last net
            log.exception("sales sync: %s failed outside run()", row.get("id"))
        made += 1
    return made


def loop() -> None:
    log.info("Sales sync loop started")
    while True:
        made = 0
        try:
            made = run_due_once()
        except Exception as e:  # noqa: BLE001
            log.error("Sales sync loop error: %s", e, exc_info=True)
        if made == 0:
            time.sleep(POLL_SECONDS)
