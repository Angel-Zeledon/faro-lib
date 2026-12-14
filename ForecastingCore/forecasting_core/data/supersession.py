"""Supersession chains, history stitching and interchange groups (C13).

Pure functions: standard library only. Inputs are never mutated.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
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
    counter = [0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in sorted(graph.get(v, ())):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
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

    for n in sorted(nodes):
        if n not in index:
            visit(n)
    return out


def _overlap(a: Edge, b: Edge) -> bool:
    return a.location is None or b.location is None or a.location == b.location


def resolve_chains(edges: Sequence[Edge]) -> Resolution:
    rep = [e for e in edges if e.kind != "interchange"]
    for e in rep:
        if e.factor <= 0:
            raise ValueError(f"factor must be > 0: {e.old}->{e.new}")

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

    first: dict[str, Edge] = {}
    for e in sorted(rep, key=lambda e: (e.location is not None, e.location or "", e.effective, e.new)):
        first.setdefault(e.old, e)
    terminal: dict[str, str] = {}
    cumulative: dict[str, float] = {}
    for start in first:
        cur, f, seen = start, 1.0, {start}
        while cur in first and first[cur].new not in seen:
            f *= first[cur].factor
            cur = first[cur].new
            seen.add(cur)
        terminal[start] = cur
        cumulative[start] = f
    return Resolution(terminal, cumulative, order, cycles, ambiguous)


def stitch_history(series: Mapping[str, Mapping[date, float]], edges: Sequence[Edge]
                   ) -> tuple[dict[str, dict[date, float]], list[dict]]:
    work: dict[str, dict[date, float]] = {k: dict(v) for k, v in series.items()}
    notes: list[dict] = []
    for e in resolve_chains(edges).order:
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
        notes.append({"old": e.old, "new": e.new, "units_moved": units, "dates": moved})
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


def pooled_availability(group: Iterable[str], stock: Mapping[str, float]) -> float:
    return sum(stock.get(i, 0.0) for i in group)
