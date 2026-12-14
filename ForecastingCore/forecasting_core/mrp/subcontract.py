"""Subcontract (toll manufacturing) dates (pure maths, no I/O)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class SubcontractDates:
    components_arrive: date  # at the subcontractor
    receipt_due: date  # finished goods back


def subcontract_dates(
    *, send_date: date, subcontract_lead_days: int, transit_to_days: int = 0
) -> SubcontractDates:
    """``receipt_due = send + lead`` (spec PLT-16).

    The subcontract lead is door-to-door: it already includes transit to and from the subcontractor.
    ``transit_to_days`` only sets when the components arrive there (``send + transit_to_days``).
    """
    if subcontract_lead_days < 0 or transit_to_days < 0:
        raise ValueError("negative_days")
    return SubcontractDates(
        components_arrive=send_date + timedelta(days=transit_to_days),
        receipt_due=send_date + timedelta(days=subcontract_lead_days),
    )


def components_ship_by(*, fg_need_date: date, subcontract_lead_days: int) -> date:
    """Latest date the components must leave so the finished goods are back by ``fg_need_date``.

    Door-to-door lead (see ``subcontract_dates``), so ``need - lead``; round-trips with ``subcontract_dates``.
    """
    if subcontract_lead_days < 0:
        raise ValueError("negative_days")
    return fg_need_date - timedelta(days=subcontract_lead_days)
