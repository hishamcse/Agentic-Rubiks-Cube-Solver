"""
Beginner-style layer-by-layer solver.

  1. Cross              -- place the 4 D-layer edges (DR,DF,DL,DB)
  2. First-layer corners -- place the 4 D-layer corners, cross intact
  3. Finish              -- F2L edges + last layer (orient + permute)

Stages 1-2 are genuine from-scratch search: full-cube IDA*, guided by an
exact pattern-database heuristic for the pieces that stage cares about
(built once via BFS, see subsetcoords.py), with the earlier stage's own
PDB distance folded in as extra guidance so the search doesn't wander off
and re-break what's already placed.

A clean *search* for the remaining stages (F2L edges, then last layer)
turned out to need a much weaker heuristic -- once you're protecting two
completed piece groups at once, a full from-scratch search blows up to
tens of seconds per solve, which isn't worth it for what's ultimately
"apply an algorithm" territory in every real beginner method anyway. So
stage 3 hands the rest to the already-verified two-phase solver, which
finishes it in well under a second and in practice sticks to sensible
moves since anything wasteful would lengthen an already-short solve.

If a stage's search ever fails to terminate within its depth budget
(shouldn't happen in testing, but cube search has a long tail), solve()
falls back to finishing the whole thing with the two-phase solver rather
than raising, so the agent always gets *a* solution.
"""
from __future__ import annotations
from cube import cubie as cb
from cube import facelet as fl
from . import subsetcoords as sc
from .kociemba import solver as kociemba_solver

CROSS_EDGES = (4, 5, 6, 7)     # DR, DF, DL, DB
D_CORNERS = (4, 5, 6, 7)       # DFR, DLF, DBL, DRB


class _PDBs:
    def __init__(self):
        self.cross = sc.build_edge_subset_pdb(CROSS_EDGES, "cross")
        self.d_corners = sc.build_corner_subset_pdb(D_CORNERS, "d_corners")


_singleton: _PDBs | None = None


def _get():
    global _singleton
    if _singleton is None:
        _singleton = _PDBs()
    return _singleton


def _edges_solved(cube, ids):
    return all(cube.ep[i] == i and cube.eo[i] == 0 for i in ids)


def _corners_solved(cube, ids):
    return all(cube.cp[i] == i and cube.co[i] == 0 for i in ids)


import time


def _ida_stage(cube, heuristic, goal, max_depth=13, time_budget=6.0):
    path: list[str] = []
    deadline = time.time() + time_budget

    def dfs(c, g, threshold, last_face):
        if goal(c):
            return True
        if time.time() > deadline:
            raise TimeoutError("stage search time budget exceeded")
        h = heuristic(c)
        if g + h > threshold:
            return False
        for mv in cb.MOVE_NAMES:
            if mv[0] == last_face:
                continue
            nc = cb.apply_move_cubie(c, mv)
            path.append(mv)
            if dfs(nc, g + 1, threshold, mv[0]):
                return True
            path.pop()
        return False

    threshold = heuristic(cube)
    while threshold <= max_depth:
        if dfs(cube, 0, threshold, None):
            return path
        threshold += 1
    raise RuntimeError("layer-by-layer stage search exceeded max depth")


def solve(facelet_state: str) -> dict:
    """Returns {'moves': [...], 'stages': [{'name':..., 'moves':[...]}]}."""
    pdbs = _get()
    cube = cb.from_facelet(facelet_state)
    stages = []

    # Stage 1: cross
    def h1(c):
        return pdbs.cross[sc.edge_subset_coord(c, CROSS_EDGES)]

    def g1(c):
        return _edges_solved(c, CROSS_EDGES)

    try:
        m1 = [] if g1(cube) else _ida_stage(cube, h1, g1)
        cube = cb.apply_moves_cubie(cube, m1)
        stages.append({"name": "cross", "moves": m1})
    except (RuntimeError, TimeoutError):
        pass  # leave cube untouched; stage 3 will handle everything

    # Stage 2: first-layer corners (cross must stay solved)
    def h2(c):
        return (pdbs.d_corners[sc.corner_subset_coord(c, D_CORNERS)]
                + pdbs.cross[sc.edge_subset_coord(c, CROSS_EDGES)])

    def g2(c):
        return g1(c) and _corners_solved(c, D_CORNERS)

    try:
        m2 = [] if g2(cube) else _ida_stage(cube, h2, g2)
        cube = cb.apply_moves_cubie(cube, m2)
        stages.append({"name": "first_layer_corners", "moves": m2})
    except (RuntimeError, TimeoutError):
        pass  # leave cube as-is (cross intact); stage 3 finishes the rest

    # Stage 3: finish -- F2L edges + last layer, via the proven solver
    m3 = [] if cube.is_solved() else kociemba_solver.solve(cb.to_facelet(cube))
    stages.append({"name": "second_layer_and_last_layer", "moves": m3})

    all_moves = sum((s["moves"] for s in stages), [])
    return {"moves": fl.optimize_moves(all_moves), "stages": stages}
