"""What every connector shares: the rows it produces, what it reports it could
not use, and the staged connection probe."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from backend.errors import AppError

# One row per order line. The sales dataset keeps exactly these columns, always,
# so a window swap never sees "the columns changed".
SALES_COLUMNS = ["date", "sku", "quantity", "unit_price", "order_id", "channel"]
MAX_SAMPLES = 8
# Safety ceilings: a store this big needs a different tool, and we say so.
MAX_ORDER_ROWS = 500_000
MAX_STOCK_ROWS = 200_000


@dataclass
class Report:
    """What a read could not use. Nothing is invented to fill a gap: a variant
    without a SKU is counted and named here, and left out of the data."""
    skipped: dict[str, int] = field(default_factory=dict)
    samples: dict[str, list[str]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def skip(self, kind: str, example: Optional[str] = None) -> None:
        self.skipped[kind] = self.skipped.get(kind, 0) + 1
        if example:
            bucket = self.samples.setdefault(kind, [])
            if len(bucket) < MAX_SAMPLES and example not in bucket:
                bucket.append(example[:80])

    def warn(self, code: str) -> None:
        if code not in self.warnings:
            self.warnings.append(code)

    def to_dict(self) -> dict:
        return {"skipped": dict(self.skipped), "samples": dict(self.samples),
                "warnings": list(self.warnings)}


def to_number(value: Any) -> Optional[float]:
    """A vendor number (they send strings and ints alike); None when it is not one."""
    try:
        if value is None or isinstance(value, bool):
            return None
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if num == num and abs(num) != float("inf") else None


def clean_sku(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def run_probe(steps: list[tuple[str, Callable[[], Optional[dict]]]]) -> dict:
    """Run the staged checks in order and stop at the first failure.

    Each step either returns (optionally a dict of facts to show) or raises an
    `AppError`, which becomes that step's failure with its code and params, so
    the screen can say in words which stage failed. Later stages are `skipped`.
    """
    out: list[dict] = []
    facts: dict = {}
    failed: Optional[str] = None
    for step_id, fn in steps:
        if failed:
            out.append({"id": step_id, "status": "skipped"})
            continue
        try:
            got = fn() or {}
            facts.update(got)
            out.append({"id": step_id, "status": "ok"})
        except AppError as exc:
            failed = step_id
            out.append({"id": step_id, "status": "failed", "code": exc.code,
                        "params": exc.params or {}})
    return {"ok": failed is None, "failed_step": failed, "steps": out, "facts": facts}


class Connector:
    vendor = ""

    def probe(self) -> dict:  # pragma: no cover - interface
        raise NotImplementedError

    def read_sales(self, since: str, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        """Order lines dated `since` (ISO date) or later. `limit` caps the rows
        for a preview."""
        raise NotImplementedError

    def read_stock(self, limit: Optional[int] = None) -> tuple[list[dict], Report]:
        """One row per SKU: {sku, current_stock, display_name}."""
        raise NotImplementedError
