"""Supersession chains, history stitching and interchange groups (C13).

Pure functions: standard library only. Inputs are never mutated.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True)
class Edge:
    old: str
    new: str
    effective: date  # a key of E21, so required
    factor: float = 1.0
    mode: str = "copy"  # copy | move
    location: str | None = None  # None = all locations
    kind: str = "replace"  # replace | interchange


@dataclass(frozen=True)
class Resolution:
    terminal: dict[str, str]
    cumulative_factor: dict[str, float]
    order: list[Edge]
    cycles: list[list[str]]
    ambiguous: list[str]
    dropped: list[Edge] = field(default_factory=list)  # duplicate (old, new) edges not used


def _cycle_groups(edges: Sequence[Edge]) -> list[set[str]]:
    """Strongly connected components that contain a cycle (size > 1 or a self-loop)."""
    graph: dict[str, set[str]] = defaultdict(set)
    nodes: set[str] = set()
    for e in edges:
        graph[e.old].add(e.new)
        nodes |= {e.old, e.new}
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    out: list[set[str]] = []
    counter = 0

    # iterative Tarjan: no recursion limit on long chains
    for root in sorted(nodes):
        if root in index:
            continue
        work = [(root, iter(sorted(graph.get(root, ()))))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(sorted(graph.get(w, ())))))
                    advanced = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
            if low[v] == index[v]:
                comp: set[str] = set()
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.add(w)
                    if w == v:
                        break
                if len(comp) > 1 or v in graph.get(v, ()):
                    out.append(comp)
    return out


def _overlap(a: Edge, b: Edge) -> bool:
    return a.location is None or b.location is None or a.location == b.location


def resolve_chains(edges: Sequence[Edge]) -> Resolution:
    rep = [e for e in edges if e.kind != "interchange"]
    for e in rep:
        if not math.isfinite(e.factor) or e.factor <= 0:
            raise ValueError(f"factor must be finite and > 0: {e.old}->{e.new}")

    # Duplicate (old, new) edges: per scope keep the latest effective; a location-specific
    # edge wins over the location=None edge (callers pass the edges of one location).
    dropped: list[Edge] = []
    kept: dict[tuple[str, str, str | None], Edge] = {}
    for e in sorted(rep, key=lambda e: e.effective):
        key = (e.old, e.new, e.location)
        if key in kept:
            dropped.append(kept[key])
        kept[key] = e
    specific = {(o, n) for (o, n, loc) in kept if loc is not None}
    rep = []
    for (o, n, loc), e in kept.items():
        if loc is None and (o, n) in specific:
            dropped.append(e)
        else:
            rep.append(e)

    groups = _cycle_groups(rep)
    cycles = sorted(sorted(g) for g in groups)
    in_cycle = [g for g in groups]
    rep = [e for e in rep if not any(e.old in g and e.new in g for g in in_cycle)]

    by_old: dict[str, list[Edge]] = defaultdict(list)
    for e in rep:
        by_old[e.old].append(e)
    ambiguous = sorted(
        o for o, es in by_old.items()
        if any(a.new != b.new and _overlap(a, b) for i, a in enumerate(es) for b in es[i + 1:])
    )
    amb = set(ambiguous)
    rep = [e for e in rep if e.old not in amb]

    # topological order of nodes (Kahn, deterministic), then edges by old's rank
    indeg: dict[str, int] = defaultdict(int)
    succ: dict[str, set[str]] = defaultdict(set)
    nodes: set[str] = set()
    for e in rep:
        nodes |= {e.old, e.new}
        if e.new not in succ[e.old]:
            succ[e.old].add(e.new)
            indeg[e.new] += 1
    ready = sorted(n for n in nodes if indeg[n] == 0)
    rank: dict[str, int] = {}
    while ready:
        n = ready.pop(0)
        rank[n] = len(rank)
        for m in sorted(succ.get(n, ())):
            indeg[m] -= 1
            if indeg[m] == 0:
                ready.append(m)
        ready.sort()
    order = sorted(rep, key=lambda e: (rank.get(e.old, 0), e.effective, e.new, e.location or ""))

    # terminal / cumulative_factor follow the effective-date order: a hop counts only if its
    # effective date is >= the previous hop's. Among an item's successors the location=None
    # edge is tried first, then the earliest effective.
    out_edges: dict[str, list[Edge]] = defaultdict(list)
    for e in sorted(rep, key=lambda e: (e.location is not None, e.location or "", e.effective, e.new)):
        out_edges[e.old].append(e)
    terminal: dict[str, str] = {}
    cumulative: dict[str, float] = {}
    for start in out_edges:
        cur, f, seen, prev = start, 1.0, {start}, date.min
        while True:
            nxt = next((e for e in out_edges.get(cur, ()) if e.effective >= prev and e.new not in seen), None)
            if nxt is None:
                break
            f *= nxt.factor
            cur, prev = nxt.new, nxt.effective
            seen.add(cur)
        terminal[start] = cur
        cumulative[start] = f
    return Resolution(terminal, cumulative, order, cycles, ambiguous, dropped)


def stitch_history(series: Mapping[str, Mapping[date, float]], edges: Sequence[Edge]
                   ) -> tuple[dict[str, dict[date, float]], list[dict]]:
    work: dict[str, dict[date, float]] = {k: dict(v) for k, v in series.items()}
    notes: list[dict] = []
    res = resolve_chains(edges)
    for e in sorted(res.dropped, key=lambda e: (e.old, e.new, e.location or "", e.effective)):
        notes.append({"old": e.old, "new": e.new, "dropped": True, "effective": e.effective,
                      "location": e.location})
    for e in res.order:
        old = work.get(e.old, {})
        moved = sorted(d for d in old if d < e.effective)
        if not moved:
            continue
        dest = work.setdefault(e.new, {})
        units = 0.0
        for d in moved:
            q = old[d]
            units += q
            dest[d] = dest.get(d, 0) + q * e.factor
        if e.mode == "move":
            for d in moved:
                del old[d]
        notes.append({"old": e.old, "new": e.new, "factor": e.factor,
                      "units_moved": units, "dates": moved})
    return work, notes


def interchange_groups(pairs: Sequence[tuple[str, str]]) -> list[frozenset[str]]:
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        parent[find(a)] = find(b)
    groups: dict[str, set[str]] = defaultdict(set)
    for x in list(parent):
        groups[find(x)].add(x)
    return sorted((frozenset(g) for g in groups.values()), key=lambda g: sorted(g))


def pooled_availability(group: Iterable[str], stock: Mapping[str, float | None]) -> float | None:
    """Pooled stock of an interchange group. An item with no stock record (missing or None)
    is unknown, not zero: the pool is then None ("unknown, not safe")."""
    total = 0.0
    for i in group:
        q = stock.get(i)
        if q is None:
            return None
        total += q
    return total
