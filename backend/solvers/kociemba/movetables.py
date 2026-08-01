"""
Move tables: for each coordinate space, how does applying one of the 18
face moves change the coordinate value? Precomputed once and cached to
disk (backend/solvers/kociemba/_cache/) since generation involves
iterating every coordinate value.

Each coordinate is tracked as a small array (co/eo/cp/ep-like) rather
than a full CubieCube, and updated using exactly the same composition
rule validated in cube/cubie.py's multiply(): new_x[i] = f(old_x[move's
permutation[i]], move's own orientation[i]). This keeps generation fast
and avoids re-deriving anything already proven correct.
"""
from __future__ import annotations
import math
import os
import pickle
from cube import cubie as cb
from . import coords as co

_CACHE_DIR = os.path.join(os.path.dirname(__file__), "_cache")
os.makedirs(_CACHE_DIR, exist_ok=True)

ALL_MOVES = cb.MOVE_NAMES  # 18
PHASE2_MOVES = ["U", "U2", "U'", "D", "D2", "D'", "R2", "L2", "F2", "B2"]  # 10


def _cache(name, builder):
    path = os.path.join(_CACHE_DIR, name + ".pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    table = builder()
    with open(path, "wb") as f:
        pickle.dump(table, f)
    return table


# ---- orientation coordinate transforms (operate on co/eo arrays directly) ----

def _twist_to_co(t: int) -> list[int]:
    c = [0] * 8
    for i in range(6, -1, -1):
        c[i] = t % 3
        t //= 3
    c[7] = (-sum(c[:7])) % 3
    return c


def _flip_to_eo(fcode: int) -> list[int]:
    e = [0] * 12
    for i in range(10, -1, -1):
        e[i] = fcode % 2
        fcode //= 2
    e[11] = sum(e[:11]) % 2
    return e


def _apply_co(c_arr, move_name):
    m = cb.MOVE_CUBE[move_name]
    return [(c_arr[m.cp[i]] + m.co[i]) % 3 for i in range(8)]


def _apply_eo(e_arr, move_name):
    m = cb.MOVE_CUBE[move_name]
    return [(e_arr[m.ep[i]] + m.eo[i]) % 2 for i in range(12)]


def build_twist_table():
    table = [[0] * 18 for _ in range(co.N_TWIST)]
    for t in range(co.N_TWIST):
        c_arr = _twist_to_co(t)
        for mi, mv in enumerate(ALL_MOVES):
            nc = _apply_co(c_arr, mv)
            table[t][mi] = co.twist(cb.CubieCube(co=nc))
    return table


def build_flip_table():
    table = [[0] * 18 for _ in range(co.N_FLIP)]
    for fcode in range(co.N_FLIP):
        e_arr = _flip_to_eo(fcode)
        for mi, mv in enumerate(ALL_MOVES):
            ne = _apply_eo(e_arr, mv)
            table[fcode][mi] = co.flip(cb.CubieCube(eo=ne))
    return table


# ---- slice coordinate (which 4 of 12 edge slots hold the E-slice edges) ----

def _slice_bits_to_ep(bits):
    ep = [0] * 12
    slice_ids = iter([8, 9, 10, 11])
    other_ids = iter(range(8))
    for i in range(12):
        ep[i] = next(slice_ids) if bits[i] else next(other_ids)
    return ep


def build_slice_table():
    table = [[0] * 18 for _ in range(co.N_SLICE)]
    for idx in range(co.N_SLICE):
        bits = co.unrank_choose(idx, 12, 4)
        ep = _slice_bits_to_ep(bits)
        for mi, mv in enumerate(ALL_MOVES):
            m = cb.MOVE_CUBE[mv]
            new_ep = [ep[m.ep[i]] for i in range(12)]
            table[idx][mi] = co.slice_coord(cb.CubieCube(ep=new_ep))
    return table


# ---- phase-2 coordinates: corner perm, ud-edge perm, slice-sorted perm ----

def build_corner_perm_table():
    table = [[0] * 18 for _ in range(co.N_CORNER_PERM)]
    for idx in range(co.N_CORNER_PERM):
        cp = co._unrank_perm(idx, 8)
        for mi, mv in enumerate(ALL_MOVES):
            m = cb.MOVE_CUBE[mv]
            new_cp = [cp[m.cp[i]] for i in range(8)]
            table[idx][mi] = co._perm_rank(new_cp)
    return table


def build_udedge_perm_table():
    """8 non-slice edges, only meaningful/used with the 10 phase-2 moves,
    which never move a slice edge into a U/D-edge slot."""
    table = [[0] * len(PHASE2_MOVES) for _ in range(co.N_UDEDGE_PERM)]
    for idx in range(co.N_UDEDGE_PERM):
        order = co._unrank_perm(idx, 8)
        ep = order + [8, 9, 10, 11]
        for mi, mv in enumerate(PHASE2_MOVES):
            m = cb.MOVE_CUBE[mv]
            new_ep = [ep[m.ep[i]] for i in range(12)]
            table[idx][mi] = co._perm_rank(new_ep[:8])
    return table


def build_slice_sorted_table():
    table = [[0] * len(PHASE2_MOVES) for _ in range(co.N_SLICE_SORTED)]
    for idx in range(co.N_SLICE_SORTED):
        order = co._unrank_perm(idx, 4)
        ep = [0, 1, 2, 3, 4, 5, 6, 7] + [8 + o for o in order]
        for mi, mv in enumerate(PHASE2_MOVES):
            m = cb.MOVE_CUBE[mv]
            new_ep = [ep[m.ep[i]] for i in range(12)]
            table[idx][mi] = co._perm_rank([e - 8 for e in new_ep[8:]])
    return table


class MoveTables:
    def __init__(self):
        self.twist = _cache("twist", build_twist_table)
        self.flip = _cache("flip", build_flip_table)
        self.slice = _cache("slice", build_slice_table)
        self.corner_perm = _cache("corner_perm", build_corner_perm_table)
        self.udedge_perm = _cache("udedge_perm", build_udedge_perm_table)
        self.slice_sorted = _cache("slice_sorted", build_slice_sorted_table)


_singleton: MoveTables | None = None


def get_tables() -> MoveTables:
    global _singleton
    if _singleton is None:
        _singleton = MoveTables()
    return _singleton
