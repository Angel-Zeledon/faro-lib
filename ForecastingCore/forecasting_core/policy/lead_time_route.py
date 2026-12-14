"""Lead-time sigma per item x supplier x route, shrunk toward the parent level (C12).

Pure functions: numpy and the standard library only, no clock, no I/O.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

MIN_OBS = 5
SHRINK_K = 5.0


@dataclass(frozen=True)
class SigmaEstimate:
    value: float
    n: int
    weight_own: float
    source: str  # 'item_supplier' | 'route' | 'supplier' | 'default'


@dataclass(frozen=True)
class LevelStats:
    level: str
    n: int
    sd: float  # SAMPLE std (ddof 1)


def _own_stats(own, level: str) -> tuple[str, int, float]:
    """Return (level, n, sample variance) for observations or a LevelStats."""
    if isinstance(own, LevelStats):
        if own.sd < 0:
            raise ValueError("sd must be >= 0")
        return own.level, int(own.n), float(own.sd) ** 2
    arr = np.asarray(list(own), dtype=float)
    n = int(arr.size)
    var = float(np.var(arr, ddof=1)) if n > 1 else 0.0
    return level, n, var


def shrunk_sigma(own, parent_sigma: float | None, *, k: float = SHRINK_K,
                 min_obs: int = MIN_OBS, level: str = "item_supplier") -> SigmaEstimate | None:
    lvl, n, s2 = _own_stats(own, level)
    min_obs = max(2, min_obs)  # a sample variance needs at least two points
    if n < min_obs:
        return None
    if parent_sigma is None:
        return SigmaEstimate(math.sqrt(s2), n, 1.0, lvl)
    var = (n * s2 + k * parent_sigma ** 2) / (n + k)
    return SigmaEstimate(math.sqrt(var), n, n / (n + k), lvl)


def shrunk_mean(own_obs, parent_mean: float | None, *, k: float = SHRINK_K,
                min_obs: int = MIN_OBS) -> float | None:
    arr = np.asarray(list(own_obs), dtype=float)
    n = int(arr.size)
    if n < max(2, min_obs):
        return None
    mean = float(arr.mean())
    if parent_mean is None:
        return mean
    return (n * mean + k * parent_mean) / (n + k)


def resolve_sigma(levels: Sequence, supplier_sigma: float | None, lead_time: float,
                  *, default_cv: float = 0.2) -> SigmaEstimate:
    """Walk levels (most specific first); each is shrunk toward the resolved sigma of the
    levels after it, then supplier_sigma, then default_cv * lead_time."""
    if lead_time < 0:
        raise ValueError("lead_time must be >= 0")
    if supplier_sigma is not None:
        base = SigmaEstimate(float(supplier_sigma), 0, 0.0, "supplier")
    else:
        base = SigmaEstimate(default_cv * lead_time, 0, 0.0, "default")
    resolved = base
    for entry in reversed(list(levels)):
        if isinstance(entry, LevelStats):
            est = shrunk_sigma(entry, resolved.value, level=entry.level)
        else:
            name, obs = entry
            est = shrunk_sigma(obs, resolved.value, level=name)
        if est is not None:
            resolved = est
    return resolved
