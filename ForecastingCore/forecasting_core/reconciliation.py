"""MinT-shrink hierarchical forecast reconciliation (pure numpy).

Wired later by C27. The covariance estimate is the Schaefer-Strimmer
shrinkage towards the diagonal, so it stays positive definite for any
lambda > 0 when T > n.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np

_MIN_VARIANCE = 1e-9


@dataclass(frozen=True)
class SumMatrix:
    S: np.ndarray
    nodes: list[str]   # aggregates parent-first, then leaves sorted
    leaves: list[str]


def build_summing_matrix(parent_of: Mapping[str, str | None]) -> SumMatrix:
    """Build S (n_nodes x n_leaves) from a child -> parent mapping (roots map to None)."""
    children: dict[str, list[str]] = {k: [] for k in parent_of}
    roots: list[str] = []
    for node, parent in parent_of.items():
        if parent is None:
            roots.append(node)
        elif parent not in parent_of:
            raise ValueError(f"parent {parent!r} of {node!r} is not a node")
        else:
            children[parent].append(node)
    for kids in children.values():
        kids.sort()
    roots.sort()
    leaves = sorted(n for n in children if not children[n])
    aggregates: list[str] = []
    queue = list(roots)
    while queue:  # breadth-first: a parent always precedes its children
        node = queue.pop(0)
        if children.get(node):
            aggregates.append(node)
            queue.extend(children[node])
    nodes = aggregates + leaves
    if len(nodes) != len(parent_of):
        raise ValueError("parent_of contains a cycle")
    leaf_pos = {leaf: i for i, leaf in enumerate(leaves)}

    def under(node: str) -> list[str]:
        if not children.get(node):
            return [node]
        return [leaf for c in children[node] for leaf in under(c)]

    S = np.zeros((len(nodes), len(leaves)))
    for i, node in enumerate(nodes):
        for leaf in under(node):
            S[i, leaf_pos[leaf]] = 1.0
    return SumMatrix(S=S, nodes=nodes, leaves=leaves)


def _standardise(residuals: np.ndarray):
    """Return (Z, s, valid_mask). Columns with s == 0, or any input with T < 3, are invalid."""
    e = np.asarray(residuals, dtype=float)
    if e.ndim != 2:
        raise ValueError("residuals must have shape (T, n)")
    if not np.isfinite(e).all():
        raise ValueError("residuals contain non-finite values")
    T, n = e.shape
    if T < 2:
        s = np.zeros(n)
    else:
        s = e.std(axis=0, ddof=1)
    valid = (s > 0) & (T >= 3)
    Z = np.zeros_like(e)
    if valid.any():
        Z[:, valid] = (e[:, valid] - e[:, valid].mean(axis=0)) / s[valid]
    return Z, s, valid


def _lambda_and_r(Z: np.ndarray, valid: np.ndarray):
    T = Z.shape[0]
    Zv = Z[:, valid]
    k = Zv.shape[1]
    if k < 2:
        return 1.0, np.eye(k)
    R = Zv.T @ Zv / (T - 1)
    num = 0.0
    den = 0.0
    for i in range(k):
        for j in range(k):
            if i == j:
                continue
            w = Zv[:, i] * Zv[:, j]
            var = T / (T - 1) ** 3 * float(np.sum((w - w.mean()) ** 2))
            num += var
            den += R[i, j] ** 2
    lam = 1.0 if den == 0 else float(min(1.0, max(0.0, num / den)))
    return lam, R


def shrinkage_intensity(residuals: np.ndarray) -> float:
    """Schaefer-Strimmer lambda in [0, 1] with the diagonal as target.

    lambda = sum_{i!=j} Var(r_ij) / sum_{i!=j} r_ij^2, clipped; 1 when the denominator is 0.
    Degenerate columns (constant residuals) and T < 3 are excluded from R.
    """
    Z, _, valid = _standardise(residuals)
    return _lambda_and_r(Z, valid)[0]


def shrunk_covariance(residuals: np.ndarray) -> tuple[np.ndarray, float]:
    """W = D^1/2 [(1 - lambda) R + lambda I] D^1/2 with D = diag(s^2), ddof 1.

    Degenerate columns (s == 0) and any input with T < 3 are excluded from R: they get
    W_kk = max(s_k^2, 1e-9) and zero covariance, so lambda stays finite.
    """
    Z, s, valid = _standardise(residuals)
    lam, R = _lambda_and_r(Z, valid)
    n = Z.shape[1]
    W = np.zeros((n, n))
    idx = np.flatnonzero(valid)
    if len(idx):
        shrunk = (1 - lam) * R + lam * np.eye(len(idx))
        sd = s[idx]
        W[np.ix_(idx, idx)] = sd[:, None] * shrunk * sd[None, :]
    for k in np.flatnonzero(~valid):
        W[k, k] = max(float(s[k]) ** 2, _MIN_VARIANCE)
    return W, lam


def _pinv_reconcile(base: np.ndarray, S: np.ndarray, W: np.ndarray) -> np.ndarray:
    Wp = np.linalg.pinv(W)
    G = np.linalg.pinv(S.T @ Wp @ S)
    return S @ (G @ (S.T @ Wp @ base))


def mint_reconcile(base: np.ndarray, S: np.ndarray, W: np.ndarray | None = None) -> np.ndarray:
    """y~ = S (S'W^-1 S)^-1 S'W^-1 y^.  base is (n,) or (n, h); W None -> identity (OLS).

    When W is singular (e.g. lambda = 0 with collinear residuals) or S'W^-1 S is singular,
    W^-1 is replaced by pinv(W) and the inner inverse by pinv.
    """
    y = np.asarray(base, dtype=float)
    if not np.isfinite(y).all():
        raise ValueError("base forecasts contain non-finite values")
    S = np.asarray(S, dtype=float)
    if not np.isfinite(S).all():
        raise ValueError("S contains non-finite values")
    if W is not None and not np.isfinite(np.asarray(W, dtype=float)).all():
        raise ValueError("W contains non-finite values")
    if S.shape[1] == 1:
        return y.copy()
    n = S.shape[0]
    Wm = np.eye(n) if W is None else np.asarray(W, dtype=float)
    try:
        if np.linalg.matrix_rank(Wm) < n:
            raise np.linalg.LinAlgError("singular W")
        WinvS = np.linalg.solve(Wm, S)
        A = S.T @ WinvS
        if np.linalg.matrix_rank(A) < A.shape[0]:
            raise np.linalg.LinAlgError("singular S'W^-1 S")
        rhs = S.T @ np.linalg.solve(Wm, y)
        return S @ np.linalg.solve(A, rhs)
    except np.linalg.LinAlgError:
        return _pinv_reconcile(y, S, Wm)


def reconcile_nonneg(base, S, W=None) -> np.ndarray:
    """Reconcile, clip the leaves at 0 and re-aggregate bottom-up (the result stays coherent).

    Relies on the SumMatrix convention that the last S.shape[1] rows are the leaves.
    """
    S = np.asarray(S, dtype=float)
    out = mint_reconcile(base, S, W)
    m = S.shape[1]
    leaves = np.clip(out[-m:], 0.0, None)
    return S @ leaves


def proportional_split(top: float, shares: Mapping[str, float]) -> dict[str, float]:
    """Fallback when no residuals exist: split `top` by shares (normalised to sum 1)."""
    total = float(sum(shares.values()))
    if total <= 0:
        raise ValueError("shares must have a positive sum")
    return {k: top * v / total for k, v in shares.items()}
