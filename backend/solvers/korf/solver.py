"""
Korf's optimal solver: IDA* over all 18 moves (no subgroup reduction at
all), guided by the max of three admissible pattern databases (one full
corner database, two 6-edge databases -- see pruning.py).

Because there's no reduction, the search is over the *entire* problem at
once, so it additionally uses the standard "canonical move order"
pruning for optimal cube solvers: consecutive moves on the same axis
(e.g. R then L) are only explored in one fixed order, since the other
order reaches the same state and would otherwise be searched twice.
"""
from __future__ import annotations
import time
from cube import cubie as cb
from cube import facelet as fl
from solvers.kociemba import coords as co
from solvers.kociemba import movetables as mt
from . import pruning as pr
from . import vecpdb as vp

ALL_MOVES = cb.MOVE_NAMES
N_TWIST = co.N_TWIST

_AXIS = {"U": "y", "D": "y", "R": "x", "L": "x", "F": "z", "B": "z"}
_ORDER = {"U": 0, "D": 1, "R": 0, "L": 1, "F": 0, "B": 1}


class _Tables:
    def __init__(self):
        self.mv = mt.get_tables()
        self.pdbs = pr.get_pdbs(self.mv)


_singleton: _Tables | None = None


def _get() -> _Tables:
    global _singleton
    if _singleton is None:
        _singleton = _Tables()
    return _singleton


def _heuristic(cube: cb.CubieCube, tabs: _Tables) -> int:
    corner_idx = co.corner_perm_coord(cube) * N_TWIST + co.twist(cube)
    h = int(tabs.pdbs.corner[corner_idx])
    da = tabs.pdbs.edges_a[vp.vec_edge_subset_coord(cube, pr.EDGES_A)]
    if da > h:
        h = da
    db = tabs.pdbs.edges_b[vp.vec_edge_subset_coord(cube, pr.EDGES_B)]
    if db > h:
        h = db
    return h


def _search(cube: cb.CubieCube, max_depth: int, time_budget: float, tabs: _Tables) -> list[str]:
    path: list[str] = []
    deadline = time.time() + time_budget

    def dfs(c, g, threshold, last_face):
        if c.is_solved():
            return True
        if time.time() > deadline:
            raise TimeoutError("korf search time budget exceeded")
        est = _heuristic(c, tabs)
        if g + est > threshold:
            return False
        for mv in ALL_MOVES:
            face = mv[0]
            if last_face is not None:
                if face == last_face:
                    continue
                if _AXIS[face] == _AXIS[last_face] and _ORDER[face] < _ORDER[last_face]:
                    continue  # canonical order: skip the redundant ordering of a commuting pair
            nc = cb.apply_move_cubie(c, mv)
            path.append(mv)
            if dfs(nc, g + 1, threshold, face):
                return True
            path.pop()
        return False

    threshold = _heuristic(cube, tabs)
    while threshold <= max_depth:
        if dfs(cube, 0, threshold, None):
            return path
        threshold += 1
    raise RuntimeError("korf search exceeded max depth")


def solve(facelet_state: str, max_depth: int = 20, time_budget: float = 25.0) -> dict:
    """Returns {'moves': [...], 'stages': [{'name':..., 'moves':[...]}]}."""
    tabs = _get()
    cube = cb.from_facelet(facelet_state)
    if cube.is_solved():
        return {"moves": [], "stages": [{"name": "already_solved", "moves": []}]}

    try:
        moves = _search(cube, max_depth, time_budget, tabs)
        return {"moves": fl.optimize_moves(moves),
                "stages": [{"name": "optimal_search", "moves": moves}]}
    except (RuntimeError, TimeoutError):
        # Long-tail safety net: a hard scramble can occasionally exceed the
        # time budget even with an admissible heuristic. Fall back to the
        # near-optimal two-phase solver rather than hanging the request --
        # the result is then no longer *provably* optimal, and the stage
        # name says so honestly.
        from solvers.kociemba.solver import solve as kociemba_solve
        moves = kociemba_solve(facelet_state)
        return {"moves": moves, "stages": [{"name": "fallback_two_phase_solver_not_optimal", "moves": moves}]}
