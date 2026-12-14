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
    """``receipt_due = send + lead`` (spec PLT-16); components reach the subcontractor ``transit_to_days`` after sending."""
    return SubcontractDates(
        components_arrive=send_date + timedelta(days=transit_to_days),
        receipt_due=send_date + timedelta(days=subcontract_lead_days),
    )


def components_ship_by(
    *, fg_need_date: date, subcontract_lead_days: int, transit_to_days: int = 0
) -> date:
    """Latest date the components must leave so the finished goods are back by ``fg_need_date``.

    Round-trips with ``subcontract_dates``: ``receipt_due`` is measured from the send (departure) date, so the
    lead already contains the transit to the subcontractor and ``transit_to_days`` does not move the date.
    It is accepted only for call-site symmetry with ``subcontract_dates`` (where it sets ``components_arrive``).
    """
    del transit_to_days  # intentionally unused, see docstring
    return fg_need_date - timedelta(days=subcontract_lead_days)
