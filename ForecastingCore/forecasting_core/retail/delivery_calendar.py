"""Store delivery calendar (RET-21).

``delivery_weekdays`` is the codebase weekday bitmask (``int``, bit 0 = Monday ... bit 6 = Sunday)
or any iterable of weekday numbers (0 = Monday). A nominal delivery on a holiday moves to the next
non-holiday day; duplicates collapse.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Collection, Iterable, Iterator


def _weekday_set(delivery_weekdays: int | Iterable[int]) -> frozenset[int]:
    if isinstance(delivery_weekdays, int):
        days = frozenset(i for i in range(7) if delivery_weekdays >> i & 1)
    else:
        days = frozenset(int(d) for d in delivery_weekdays)
    if not days or any(d < 0 or d > 6 for d in days):
        raise ValueError("delivery_weekdays must name at least one weekday in 0..6")
    return days


def _stream(first_nominal: date, days: frozenset[int], holidays: Collection[date]) -> Iterator[date]:
    """Shifted delivery dates for nominal deliveries from ``first_nominal`` on, ascending, unique."""
    last: date | None = None
    d = first_nominal
    while True:
        if d.weekday() in days:
            s = d
            while s in holidays:
                s += timedelta(days=1)
            if last is None or s > last:
                last = s
                yield s
        d += timedelta(days=1)


def deliveries(start: date, delivery_weekdays: int | Iterable[int], holidays: Collection[date], n: int) -> list[date]:
    days = _weekday_set(delivery_weekdays)
    out: list[date] = []
    if n <= 0:
        return out
    # same look-back as next_delivery: a nominal delivery before ``start`` can be shifted onto/after it
    for s in _stream(start - timedelta(days=28), days, holidays):
        if s < start:
            continue
        out.append(s)
        if len(out) == n:
            return out
    return out  # pragma: no cover


def next_delivery(on_or_after: date, delivery_weekdays: int | Iterable[int], holidays: Collection[date]) -> date:
    days = _weekday_set(delivery_weekdays)
    # a holiday-shifted delivery nominally earlier can land on/after the date: look back a few weeks
    for s in _stream(on_or_after - timedelta(days=28), days, holidays):
        if s >= on_or_after:
            return s
    raise AssertionError("unreachable")  # pragma: no cover


def review_period_days(delivery_date: date, delivery_weekdays: int | Iterable[int], holidays: Collection[date]) -> int:
    """Days from this delivery to the next one."""
    nxt = next_delivery(delivery_date + timedelta(days=1), delivery_weekdays, holidays)
    return (nxt - delivery_date).days


def order_to_delivery(order_date: date, *, lead_days: int, delivery_weekdays: int | Iterable[int],
                      holidays: Collection[date]) -> date:
    return next_delivery(order_date + timedelta(days=lead_days), delivery_weekdays, holidays)
