"""
Pattern databases for Korf's optimal IDA* solver: a full 8-corner
database (3^7 x 8! = 88,179,840 states) plus Korf's classical two 6-edge
databases (P(12,6) x 2^6 = 42,577,920 states each) -- the max of the
three is an admissible heuristic for IDA*, so whatever the search
returns is a shortest possible solution, not just a good one.

The corner database's transition decomposes into two pieces Kociemba's
solver already computed and cached (corner permutation and orientation
each evolve independently of the other), so it's built as pure array
arithmetic over those two small tables -- see build_full_corner_pdb.

The two 6-edge databases use vecpdb.py's fully-vectorized builder: a
tracked piece's (slot, orientation) transition under a move only depends
on that piece's own state, not on where any other piece is, so the
whole BFS can be done with numpy array operations instead of per-state
cube simulation -- the only way an ~42.5M-state table like this builds
in about 2 minutes on modest hardware (~1.8GB peak RAM) rather than the
tens of minutes to hours a naive per-state Python simulation would take.
"""
from __future__ import annotations
import os
import numpy as np
from cube import cubie as cb
from solvers.kociemba import coords as co
from solvers.kociemba import movetables as mt
from . import vecpdb as vp

_CACHE_DIR = os.path.join(os.path.dirname(__file__), "_cache")
os.makedirs(_CACHE_DIR, exist_ok=True)

# Korf's classical two 6-edge groups (any fixed partition of the 12
# edges into two groups of 6 works; this is just one valid choice).
EDGES_A = (0, 1, 2, 4, 5, 8)    # UR, UF, UL, DR, DF, FR
EDGES_B = (3, 6, 7, 9, 10, 11)  # UB, DL, DB, FL, BL, BR


def _cache_npy(name: str, builder):
    path = os.path.join(_CACHE_DIR, name + ".npy")
    if os.path.exists(path):
        return np.load(path)
    arr = builder()
    np.save(path, arr)
    return arr


def build_full_corner_pdb(tables: mt.MoveTables) -> np.ndarray:
    """BFS over the combined (corner permutation x corner orientation)
    space, done as vectorized array arithmetic over the already-cached
    corner_perm and twist move tables -- no per-state cube simulation.

    Memory-conscious on purpose: this space is 88,179,840 states, so
    naively building 18 full-size candidate arrays before deduplicating
    can spike well past a few GB. Instead each move's candidates are
    filtered against `dist` (marking hits immediately) before moving to
    the next move, and everything stays in int32 (the state space fits
    comfortably under 2^31)."""
    def builder():
        n_twist = np.int32(co.N_TWIST)          # 2187
        n_perm = co.N_CORNER_PERM                # 40320
        size = n_perm * co.N_TWIST               # 88,179,840
        twist_arr = np.array(tables.twist, dtype=np.int32)        # (2187, 18)
        perm_arr = np.array(tables.corner_perm, dtype=np.int32)   # (40320, 18)

        dist = np.full(size, 255, dtype=np.uint8)
        dist[0] = 0
        frontier = np.zeros(1, dtype=np.int32)
        d = 0
        while frontier.size:
            d += 1
            perm_idx = frontier // n_twist
            twist_idx = frontier % n_twist
            new_chunks = []
            for mi in range(18):
                nxt = perm_arr[perm_idx, mi] * n_twist + twist_arr[twist_idx, mi]
                mask = dist[nxt] == 255
                if not mask.any():
                    continue
                newly = nxt[mask]
                dist[newly] = d  # mark immediately so later moves this
                                  # layer see it and skip re-adding it
                new_chunks.append(newly)
            if not new_chunks:
                break
            frontier = np.unique(np.concatenate(new_chunks)) if len(new_chunks) > 1 else new_chunks[0]
        return dist
    return _cache_npy("full_corner_pdb", builder)


class KorfPDBs:
    def __init__(self, tables: mt.MoveTables):
        self.corner = build_full_corner_pdb(tables)
        self.edges_a = vp.build_vectorized_edge_pdb(EDGES_A, "edgesA")
        self.edges_b = vp.build_vectorized_edge_pdb(EDGES_B, "edgesB")


_singleton: KorfPDBs | None = None


def get_pdbs(tables: mt.MoveTables) -> KorfPDBs:
    global _singleton
    if _singleton is None:
        _singleton = KorfPDBs(tables)
    return _singleton
