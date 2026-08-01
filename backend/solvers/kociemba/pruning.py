"""
Pruning tables: lower-bound move-count heuristics used to make the IDA*
search in solver.py fast. Each table is built with a single BFS out from
the solved/goal coordinate, using the (already cross-validated) move
tables from movetables.py -- since the 18-move set is closed under
inversion, BFS distance-from-goal equals true distance-to-goal for
every node.

Phase 1 (moves: all 18) tracks two combined coordinates and takes their
max as the heuristic:
  - twist x slice   (2187 x 495)
  - flip  x slice   (2048 x 495)

Phase 2 (moves: the 10-move subgroup H) similarly combines:
  - corner_perm  x slice_sorted  (40320 x 24)
  - udedge_perm  x slice_sorted  (40320 x 24)
"""
from __future__ import annotations
import os
import pickle
from collections import deque
from cube import cubie as cb
from . import coords as co
from . import movetables as mt

_CACHE_DIR = mt._CACHE_DIR


def _cache(name, builder):
    path = os.path.join(_CACHE_DIR, name + ".pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    table = builder()
    with open(path, "wb") as f:
        pickle.dump(table, f)
    return table


def _bfs(size: int, goal_index: int, n_moves: int, neighbor_fn) -> bytearray:
    dist = bytearray([255]) * size
    dist[goal_index] = 0
    q = deque([goal_index])
    while q:
        cur = q.popleft()
        d = dist[cur]
        for mi in range(n_moves):
            nxt = neighbor_fn(cur, mi)
            if dist[nxt] == 255:
                dist[nxt] = d + 1
                q.append(nxt)
    return dist


def build_phase1_twist_slice(tables: mt.MoveTables):
    N_SLICE = co.N_SLICE
    goal_twist, goal_slice = 0, co.slice_coord(cb.CubieCube())

    def neighbor(cur, mi):
        t, s = divmod(cur, N_SLICE)
        return tables.twist[t][mi] * N_SLICE + tables.slice[s][mi]

    goal_index = goal_twist * N_SLICE + goal_slice
    return _bfs(co.N_TWIST * N_SLICE, goal_index, 18, neighbor)


def build_phase1_flip_slice(tables: mt.MoveTables):
    N_SLICE = co.N_SLICE
    goal_flip, goal_slice = 0, co.slice_coord(cb.CubieCube())

    def neighbor(cur, mi):
        fl, s = divmod(cur, N_SLICE)
        return tables.flip[fl][mi] * N_SLICE + tables.slice[s][mi]

    goal_index = goal_flip * N_SLICE + goal_slice
    return _bfs(co.N_FLIP * N_SLICE, goal_index, 18, neighbor)


def build_phase2_corner_slice(tables: mt.MoveTables):
    N_SS = co.N_SLICE_SORTED
    goal_cp = co.corner_perm_coord(cb.CubieCube())
    goal_ss = co.slice_sorted_coord(cb.CubieCube())
    p2_to_all = [mt.ALL_MOVES.index(m) for m in mt.PHASE2_MOVES]

    def neighbor(cur, mi):
        cpv, ss = divmod(cur, N_SS)
        return tables.corner_perm[cpv][p2_to_all[mi]] * N_SS + tables.slice_sorted[ss][mi]

    goal_index = goal_cp * N_SS + goal_ss
    return _bfs(co.N_CORNER_PERM * N_SS, goal_index, len(mt.PHASE2_MOVES), neighbor)


def build_phase2_udedge_slice(tables: mt.MoveTables):
    N_SS = co.N_SLICE_SORTED
    goal_ud = co.udedge_perm_coord(cb.CubieCube())
    goal_ss = co.slice_sorted_coord(cb.CubieCube())

    def neighbor(cur, mi):
        udv, ss = divmod(cur, N_SS)
        return tables.udedge_perm[udv][mi] * N_SS + tables.slice_sorted[ss][mi]

    goal_index = goal_ud * N_SS + goal_ss
    return _bfs(co.N_UDEDGE_PERM * N_SS, goal_index, len(mt.PHASE2_MOVES), neighbor)


class PruningTables:
    def __init__(self, tables: mt.MoveTables):
        self.twist_slice = _cache("prune_twist_slice", lambda: build_phase1_twist_slice(tables))
        self.flip_slice = _cache("prune_flip_slice", lambda: build_phase1_flip_slice(tables))
        self.corner_slice = _cache("prune_corner_slice", lambda: build_phase2_corner_slice(tables))
        self.udedge_slice = _cache("prune_udedge_slice", lambda: build_phase2_udedge_slice(tables))


_singleton: PruningTables | None = None


def get_pruning(tables: mt.MoveTables) -> PruningTables:
    global _singleton
    if _singleton is None:
        _singleton = PruningTables(tables)
    return _singleton
