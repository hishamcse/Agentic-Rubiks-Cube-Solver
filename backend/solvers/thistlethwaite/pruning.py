"""
Two small pruning tables specific to Thistlethwaite's first two phases.
Both reuse Kociemba's already-built twist/flip/slice move tables
(solvers/kociemba/movetables.py) rather than re-deriving move behavior
from scratch -- only the BFS *goal* and *allowed move subset* differ.
"""
from __future__ import annotations
import os
import pickle
from collections import deque
from cube import cubie as cb
from solvers.kociemba import coords as co
from solvers.kociemba import movetables as mt

_CACHE_DIR = os.path.join(os.path.dirname(__file__), "_cache")
os.makedirs(_CACHE_DIR, exist_ok=True)

# G1 = <U,D,L,R,F2,B2> -- the subgroup reached once all edges are oriented.
G1_MOVES = ["U", "U2", "U'", "D", "D2", "D'", "L", "L2", "L'", "R", "R2", "R'", "F2", "B2"]
_G1_TO_ALL = [cb.MOVE_NAMES.index(m) for m in G1_MOVES]


def _cache(name, builder):
    path = os.path.join(_CACHE_DIR, name + ".pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    table = builder()
    with open(path, "wb") as f:
        pickle.dump(table, f)
    return table


def build_flip_only_table(tables: mt.MoveTables):
    """Phase 1 goal: flip == 0 (all edges oriented), reachable with all 18 moves."""
    def builder():
        dist = bytearray([255]) * co.N_FLIP
        dist[0] = 0
        q = deque([0])
        while q:
            cur = q.popleft()
            d = dist[cur]
            for mi in range(18):
                nxt = tables.flip[cur][mi]
                if dist[nxt] == 255:
                    dist[nxt] = d + 1
                    q.append(nxt)
        return dist
    return _cache("flip_only", builder)


def build_twist_slice_g1_table(tables: mt.MoveTables):
    """Phase 2 goal: twist == 0 and slice == goal (domino reduction), reachable
    using only the 14 moves of G1."""
    N_SLICE = co.N_SLICE
    goal_slice = co.slice_coord(cb.CubieCube())
    goal_index = 0 * N_SLICE + goal_slice

    def builder():
        size = co.N_TWIST * N_SLICE
        dist = bytearray([255]) * size
        dist[goal_index] = 0
        q = deque([goal_index])
        while q:
            cur = q.popleft()
            d = dist[cur]
            t, s = divmod(cur, N_SLICE)
            for mi in _G1_TO_ALL:
                nt = tables.twist[t][mi]
                ns = tables.slice[s][mi]
                nxt = nt * N_SLICE + ns
                if dist[nxt] == 255:
                    dist[nxt] = d + 1
                    q.append(nxt)
        return dist
    return _cache("twist_slice_g1", builder)


class ThistlethwaitePruning:
    def __init__(self, tables: mt.MoveTables):
        self.flip_only = build_flip_only_table(tables)
        self.twist_slice_g1 = build_twist_slice_g1_table(tables)


_singleton: ThistlethwaitePruning | None = None


def get_pruning(tables: mt.MoveTables) -> ThistlethwaitePruning:
    global _singleton
    if _singleton is None:
        _singleton = ThistlethwaitePruning(tables)
    return _singleton
