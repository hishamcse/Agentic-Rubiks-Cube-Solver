"""
Thistlethwaite's algorithm (1981), implemented as 3 phases:

  Phase 1 (all 18 moves):     orient all edges           -> reach G1 = <U,D,L,R,F2,B2>
  Phase 2 (G1's 14 moves):    orient corners + place      -> reach G2 = <U,D,R2,L2,F2,B2>
                               the middle-slice edges into
                               the middle slice ("domino
                               reduction")
  Phase 3 (G2's 10 moves):    finish

G2 here is *exactly* the subgroup H that Kociemba's own phase 1 reduces
to in a single step -- Kociemba's real innovation was collapsing what
Thistlethwaite does in two phases (1+2 above) into one. Because of that,
phase 3 doesn't need any new search code at all: it calls Kociemba's own
phase-2 solver directly. This is deliberate, documented code reuse, not
a shortcut -- the two algorithms genuinely share that subgroup.

The classical algorithm actually goes one step further, splitting the
G2->solved reduction into G2->G3->G4 (G3 = <U2,D2,L2,R2,F2,B2>) for a
slightly shorter theoretical result. This implementation stops at 3
phases -- correct and still a genuine nested-subgroup reduction distinct
from Kociemba in its first two phases, just without chasing the last
percent of Thistlethwaite's original move-count.
"""
from __future__ import annotations
import time
from cube import cubie as cb
from cube import facelet as fl
from solvers.kociemba import coords as co
from solvers.kociemba import movetables as mt
from solvers.kociemba.solver import _search_phase2 as _koc_search_phase2, _get as _koc_get
from . import pruning as pr

ALL_MOVES = cb.MOVE_NAMES
G1_MOVES = pr.G1_MOVES
N_SLICE = co.N_SLICE


class _Tables:
    def __init__(self):
        self.mv = mt.get_tables()
        self.pr = pr.get_pruning(self.mv)
        self.solved_slice = co.slice_coord(cb.CubieCube())


_singleton: _Tables | None = None


def _get() -> _Tables:
    global _singleton
    if _singleton is None:
        _singleton = _Tables()
    return _singleton


def _search_phase1(f0: int, max_len: int, tabs: _Tables, time_budget: float = 8.0) -> list[str]:
    """Orient all edges (flip -> 0), all 18 moves."""
    mvf = tabs.mv.flip
    prune = tabs.pr.flip_only
    path: list[str] = []
    deadline = time.time() + time_budget

    def dfs(f, g, threshold, last_face):
        if f == 0:
            return True
        if time.time() > deadline:
            raise TimeoutError("thistlethwaite phase 1 time budget exceeded")
        est = prune[f]
        if g + est > threshold:
            return False
        for mi, mv in enumerate(ALL_MOVES):
            if mv[0] == last_face:
                continue
            nf = mvf[f][mi]
            path.append(mv)
            if dfs(nf, g + 1, threshold, mv[0]):
                return True
            path.pop()
        return False

    threshold = prune[f0]
    while threshold <= max_len:
        if dfs(f0, 0, threshold, None):
            return path
        threshold += 1
    raise RuntimeError("thistlethwaite phase 1 search exceeded max depth")


def _search_phase2(t0: int, s0: int, max_len: int, tabs: _Tables, time_budget: float = 10.0) -> list[str]:
    """Orient corners + confine slice edges to the slice, using only G1's 14 moves."""
    mvt, mvs = tabs.mv.twist, tabs.mv.slice
    prune = tabs.pr.twist_slice_g1
    goal_slice = tabs.solved_slice
    path: list[str] = []
    deadline = time.time() + time_budget

    def h(t, s):
        return prune[t * N_SLICE + s]

    def dfs(t, s, g, threshold, last_face):
        if t == 0 and s == goal_slice:
            return True
        if time.time() > deadline:
            raise TimeoutError("thistlethwaite phase 2 time budget exceeded")
        est = h(t, s)
        if g + est > threshold:
            return False
        for mv in G1_MOVES:
            if mv[0] == last_face:
                continue
            mi = ALL_MOVES.index(mv)
            nt, ns = mvt[t][mi], mvs[s][mi]
            path.append(mv)
            if dfs(nt, ns, g + 1, threshold, mv[0]):
                return True
            path.pop()
        return False

    threshold = h(t0, s0)
    while threshold <= max_len:
        if dfs(t0, s0, 0, threshold, None):
            return path
        threshold += 1
    raise RuntimeError("thistlethwaite phase 2 search exceeded max depth")


def solve(facelet_state: str) -> dict:
    """Returns {'moves': [...], 'stages': [{'name':..., 'moves':[...]}]}."""
    tabs = _get()
    cube = cb.from_facelet(facelet_state)
    stages = []

    if cube.is_solved():
        return {"moves": [], "stages": [{"name": "already_solved", "moves": []}]}

    try:
        f0 = co.flip(cube)
        m1 = [] if f0 == 0 else _search_phase1(f0, 10, tabs)
        cube1 = cb.apply_moves_cubie(cube, m1)
        stages.append({"name": "phase1_orient_edges", "moves": m1})

        t0, s0 = co.twist(cube1), co.slice_coord(cube1)
        m2 = [] if (t0 == 0 and s0 == tabs.solved_slice) else _search_phase2(t0, s0, 14, tabs)
        cube2 = cb.apply_moves_cubie(cube1, m2)
        stages.append({"name": "phase2_domino_reduction", "moves": m2})
    except (RuntimeError, TimeoutError):
        # Long-tail safety net: hand the whole thing to the two-phase
        # solver rather than failing the request.
        from solvers.kociemba.solver import solve as kociemba_solve
        moves = kociemba_solve(facelet_state)
        return {"moves": moves, "stages": [{"name": "fallback_two_phase_solver", "moves": moves}]}

    koc_tabs = _koc_get()
    cp0 = co.corner_perm_coord(cube2)
    ud0 = co.udedge_perm_coord(cube2)
    ss0 = co.slice_sorted_coord(cube2)
    m3 = [] if (cp0 == 0 and ud0 == 0 and ss0 == 0) else _koc_search_phase2(cp0, ud0, ss0, 18, koc_tabs)
    stages.append({"name": "phase3_finish", "moves": m3})

    all_moves = m1 + m2 + m3
    return {"moves": fl.optimize_moves(all_moves), "stages": stages}
