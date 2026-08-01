"""
CFOP-lite solver -- structurally different from layer_by_layer.py: instead
of placing all 4 first-layer corners together and then all 4 second-layer
edges together, this solves F2L one *slot* at a time, each slot pairing a
corner with its matching edge and inserting them together (which is the
actual defining idea of F2L / CFOP, as opposed to the "corners then
edges" beginner approach).

  1. Cross               -- same search as layer_by_layer's cross stage
  2. F2L slot 1 (FR/DFR) -- corner+edge pair search, slots already placed
                             stay protected via their own PDB distance
  3. F2L slot 2 (FL/DLF)
  4. F2L slot 3 (BL/DBL)
  5. F2L slot 4 (BR/DRB)
  6. Finish (OLL+PLL)    -- via the two-phase solver, same rationale as
                             layer_by_layer.py's last step

Each F2L slot search has its own short time budget with a fallback to
the two-phase solver, for the same long-tail-safety reason described in
layer_by_layer.py.
"""
from __future__ import annotations
import time
from cube import cubie as cb
from cube import facelet as fl
from . import subsetcoords as sc
from .kociemba import solver as kociemba_solver

CROSS_EDGES = (4, 5, 6, 7)  # DR, DF, DL, DB

# F2L slots: (corner_id, edge_id), in the conventional DFR/FR, DLF/FL,
# DBL/BL, DRB/BR pairing.
F2L_SLOTS = [
    ("fr", 4, 8),
    ("fl", 5, 9),
    ("bl", 6, 10),
    ("br", 7, 11),
]


class _PDBs:
    def __init__(self):
        self.cross = sc.build_edge_subset_pdb(CROSS_EDGES, "cross")
        self.pairs = {}
        for name, corner_id, edge_id in F2L_SLOTS:
            coord_fn, table = sc.build_pair_pdb(corner_id, edge_id, name)
            self.pairs[name] = (corner_id, edge_id, coord_fn, table)


_singleton: _PDBs | None = None


def _get():
    global _singleton
    if _singleton is None:
        _singleton = _PDBs()
    return _singleton


def _edges_solved(cube, ids):
    return all(cube.ep[i] == i and cube.eo[i] == 0 for i in ids)


def _pair_solved(cube, corner_id, edge_id):
    return (cube.cp[corner_id] == corner_id and cube.co[corner_id] == 0
            and cube.ep[edge_id] == edge_id and cube.eo[edge_id] == 0)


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
    raise RuntimeError("CFOP stage search exceeded max depth")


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
        pass

    # Stages 2-5: F2L, one corner+edge pair at a time
    solved_pairs: list[tuple[int, int]] = []
    for name, corner_id, edge_id in F2L_SLOTS:
        _, _, coord_fn, table = pdbs.pairs[name]

        def h(c, coord_fn=coord_fn, table=table):
            penalty = sum(0 if _pair_solved(c, cid, eid) else 2 for cid, eid in solved_pairs)
            return table[coord_fn(c)] + penalty

        def g(c, corner_id=corner_id, edge_id=edge_id):
            return (_pair_solved(c, corner_id, edge_id)
                    and all(_pair_solved(c, cid, eid) for cid, eid in solved_pairs))

        try:
            m = [] if g(cube) else _ida_stage(cube, h, g, max_depth=12, time_budget=5.0)
            cube = cb.apply_moves_cubie(cube, m)
            stages.append({"name": f"f2l_slot_{name}", "moves": m})
            solved_pairs.append((corner_id, edge_id))
        except (RuntimeError, TimeoutError):
            break  # stop trying more F2L slots; finish stage covers the rest

    # Final stage: OLL + PLL (and any F2L slots that didn't get solved above)
    m_last = [] if cube.is_solved() else kociemba_solver.solve(cb.to_facelet(cube))
    stages.append({"name": "oll_pll_finish", "moves": m_last})

    all_moves = sum((s["moves"] for s in stages), [])
    return {"moves": fl.optimize_moves(all_moves), "stages": stages}
