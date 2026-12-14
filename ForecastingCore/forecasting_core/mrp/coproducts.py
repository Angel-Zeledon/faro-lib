"""Co-product / by-product run sizing and potency adjustment (pure maths, no I/O)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

_EPS = 1e-9


@dataclass(frozen=True)
class Output:
    item: str
    share: float  # fraction of the run quantity, all shares sum to 1
    kind: str  # "co_product" | "by_product"


@dataclass
class RunPlan:
    run_qty: float
    pacing: str | None
    outputs: dict[str, float] = field(default_factory=dict)
    shortfall: dict[str, float] = field(default_factory=dict)  # co-products below their need
    surplus: dict[str, float] = field(default_factory=dict)  # any output above its need (-> scheduled receipt)
    unmet_by_product: dict[str, float] = field(default_factory=dict)  # max(0, need - output), by-products


def size_run(
    needs: Mapping[str, float], outputs: Sequence[Output], *, pacing: str | None = None
) -> RunPlan:
    """Size one joint run from the needs of its outputs.

    Each co-product with a need implies a run ``need / share``; the pacing product is the declared one or the
    one with the largest implied run (so every co-product need is met). A by-product need never drives the run:
    it is covered by what the run yields and the remainder is reported in ``unmet_by_product``
    (``max(0, need - output)``, also when ``run_qty > 0``).
    """
    if not outputs:
        raise ValueError("outputs_required")
    if abs(sum(o.share for o in outputs) - 1.0) > 1e-6:
        raise ValueError("shares_must_sum_to_one")
    by_item = {o.item: o for o in outputs}
    if len(by_item) != len(outputs):
        raise ValueError("duplicate_output_item")
    for o in outputs:
        if o.kind not in ("co_product", "by_product"):
            raise ValueError(f"invalid_kind:{o.kind}")
        if o.share <= 0:
            raise ValueError(f"share_must_be_positive:{o.item}")
    unknown = [i for i in needs if i not in by_item]
    if unknown:
        raise ValueError(f"unknown_output:{unknown[0]}")
    if pacing is not None and (pacing not in by_item or by_item[pacing].kind != "co_product"):
        raise ValueError("pacing_must_be_a_co_product")

    runs = {
        o.item: needs[o.item] / o.share
        for o in outputs
        if o.kind == "co_product" and needs.get(o.item, 0.0) > 0 and o.share > 0
    }
    if pacing is not None:
        run_qty = needs.get(pacing, 0.0) / by_item[pacing].share
        paced: str | None = pacing
    elif runs:
        paced = max(runs, key=lambda k: runs[k])
        run_qty = runs[paced]
    else:
        paced, run_qty = None, 0.0

    plan = RunPlan(run_qty=run_qty, pacing=paced)
    for o in outputs:
        made = run_qty * o.share
        need = needs.get(o.item, 0.0)
        plan.outputs[o.item] = made
        if made - need > _EPS:
            plan.surplus[o.item] = made - need
        elif need - made > _EPS:
            if o.kind == "by_product":
                plan.unmet_by_product[o.item] = need - made
            else:
                plan.shortfall[o.item] = need - made
    return plan


def potency_adjusted_qty(qty: float, *, potency_pct: float, standard_pct: float = 100.0) -> float:
    """Quantity of a potency-graded material needed to deliver ``qty`` at the standard potency: ``qty * standard / potency``."""
    if potency_pct <= 0 or standard_pct <= 0:
        raise ValueError("potency_must_be_positive")
    return qty * standard_pct / potency_pct
