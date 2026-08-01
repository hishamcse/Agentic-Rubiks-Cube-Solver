"""
From-scratch two-phase (Kociemb-style) solver.

Phase 1: IDA* search over all 18 moves, in (twist, flip, slice) coordinate
space, guided by the twist-slice and flip-slice pruning tables, until the
cube lies in the subgroup H = <U,D,R2,L2,F2,B2>.

Phase 2: IDA* search over the 10 moves of H, in (corner_perm, udedge_perm,
slice_sorted) coordinate space, guided by the corner-slice and
udedge-slice pruning tables, until solved.

This is a straightforward (not maximally-optimal-length) two-phase
search: it takes the first phase-1 solution IDA* finds and completes it
with phase 2. Typical results are well under 30 moves, usually ~22-26 --
far better than a beginner method, though not quite as short as
Kociemba's own highly-tuned implementation which tries many phase-1
candidates before picking the shortest total.
"""
from __future__ import annotations
from cube import cubie as cb
from cube import facelet as fl
from . import coords as co
from . import movetables as mt
from . import pruning as pr

ALL_MOVES = cb.MOVE_NAMES
P2_MOVES = mt.PHASE2_MOVES
N_SLICE = co.N_SLICE
N_SS = co.N_SLICE_SORTED


class _Tables:
    def __init__(self):
        self.mv = mt.get_tables()
        self.pr = pr.get_pruning(self.mv)
        self.solved_slice = co.slice_coord(cb.CubieCube())


_singleton: _Tables | None = None


def _get():
    global _singleton
    if _singleton is None:
        _singleton = _Tables()
    return _singleton


def _search_phase1(t, s0, f, max_len, tabs: _Tables):
    prune_ts, prune_fs = tabs.pr.twist_slice, tabs.pr.flip_slice
    mvt, mvf, mvs = tabs.mv.twist, tabs.mv.flip, tabs.mv.slice
    goal_slice = tabs.solved_slice
    path: list[str] = []

    def h(tw, fl_, sl):
        return max(prune_ts[tw * N_SLICE + sl], prune_fs[fl_ * N_SLICE + sl])

    def dfs(tw, fl_, sl, g, threshold, last_face):
        if tw == 0 and fl_ == 0 and sl == goal_slice:
            return True
        est = h(tw, fl_, sl)
        if g + est > threshold:
            return False
        for mi, mv in enumerate(ALL_MOVES):
            face = mv[0]
            if face == last_face:
                continue
            ntw, nfl, nsl = mvt[tw][mi], mvf[fl_][mi], mvs[sl][mi]
            path.append(mv)
            if dfs(ntw, nfl, nsl, g + 1, threshold, face):
                return True
            path.pop()
        return False

    threshold = h(t, f, s0)
    while threshold <= max_len:
        if dfs(t, f, s0, 0, threshold, None):
            return path
        threshold += 1
    raise RuntimeError("phase 1 search exceeded max depth")


def _search_phase2(cp, ud, ss, max_len, tabs: _Tables):
    prune_cs, prune_us = tabs.pr.corner_slice, tabs.pr.udedge_slice
    mvc, mvu, mvs = tabs.mv.corner_perm, tabs.mv.udedge_perm, tabs.mv.slice_sorted
    p2_to_all = [ALL_MOVES.index(m) for m in P2_MOVES]
    path: list[str] = []

    def h(cpv, udv, ssv):
        return max(prune_cs[cpv * N_SS + ssv], prune_us[udv * N_SS + ssv])

    def dfs(cpv, udv, ssv, g, threshold, last_face):
        if cpv == 0 and udv == 0 and ssv == 0:
            return True
        est = h(cpv, udv, ssv)
        if g + est > threshold:
            return False
        for mi, mv in enumerate(P2_MOVES):
            face = mv[0]
            if face == last_face:
                continue
            ncp = mvc[cpv][p2_to_all[mi]]
            nud = mvu[udv][mi]
            nss = mvs[ssv][mi]
            path.append(mv)
            if dfs(ncp, nud, nss, g + 1, threshold, face):
                return True
            path.pop()
        return False

    threshold = h(cp, ud, ss)
    while threshold <= max_len:
        if dfs(cp, ud, ss, 0, threshold, None):
            return path
        threshold += 1
    raise RuntimeError("phase 2 search exceeded max depth")


def solve(facelet_state: str, phase1_max: int = 12, phase2_max: int = 18) -> list[str]:
    """Return a move sequence that solves the given facelet cube state."""
    tabs = _get()
    cube = cb.from_facelet(facelet_state)
    if cube.is_solved():
        return []

    t0, f0, s0 = co.twist(cube), co.flip(cube), co.slice_coord(cube)
    phase1_moves = _search_phase1(t0, s0, f0, phase1_max, tabs)

    mid_cube = cb.apply_moves_cubie(cube, phase1_moves)
    cp0 = co.corner_perm_coord(mid_cube)
    ud0 = co.udedge_perm_coord(mid_cube)
    ss0 = co.slice_sorted_coord(mid_cube)
    phase2_moves = _search_phase2(cp0, ud0, ss0, phase2_max, tabs)

    solution = phase1_moves + phase2_moves
    solution = fl.optimize_moves(solution)
    return solution
