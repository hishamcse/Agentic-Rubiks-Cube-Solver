"""
Coordinate representations of a CubieCube, used by the two-phase algorithm.

Phase 1 works in the subgroup H = <U,D,R2,L2,F2,B2> and is reached once:
  - twist  (corner orientation)  == 0
  - flip   (edge orientation)    == 0
  - slice  (which 4 edge slots hold the E-slice edges FR,FL,BL,BR) == 0

Phase 2 then solves the rest using only moves in H, tracked via:
  - corner permutation coordinate
  - the permutation of the 8 non-slice edges (U/D edges)
  - the permutation of the 4 slice edges among themselves
"""
from __future__ import annotations
import math
from cube import cubie as cb

N_TWIST = 3 ** 7        # 2187
N_FLIP = 2 ** 11        # 2048
N_SLICE = math.comb(12, 4)  # 495 -- which 4 of 12 edge slots hold slice edges
N_SLICE_SORTED = 24     # 4! -- order of the 4 slice edges once isolated
N_CORNER_PERM = math.factorial(8)   # 40320
N_UDEDGE_PERM = math.factorial(8)   # 40320 -- perm of the 8 non-slice edges

SLICE_EDGES = {8, 9, 10, 11}  # FR, FL, BL, BR


def twist(c: cb.CubieCube) -> int:
    v = 0
    for i in range(7):
        v = v * 3 + c.co[i]
    return v


def flip(c: cb.CubieCube) -> int:
    v = 0
    for i in range(11):
        v = v * 2 + c.eo[i]
    return v


def _choose_index(bits: list[int]) -> int:
    """Rank of a k-combination in the standard combinatorial number system
    (colex order): for set positions c_0 < c_1 < ... < c_{k-1}, rank =
    sum_i C(c_i, i+1). Bijective with unrank_choose below."""
    positions = [i for i, b in enumerate(bits) if b]
    rank = 0
    for i, c in enumerate(positions):
        rank += math.comb(c, i + 1)
    return rank


def unrank_choose(rank: int, n: int, k: int) -> list[int]:
    """Inverse of _choose_index: rank -> list of n bits with k ones."""
    positions = []
    c = n - 1
    for i in range(k, 0, -1):
        while math.comb(c, i) > rank:
            c -= 1
        positions.append(c)
        rank -= math.comb(c, i)
    bits = [0] * n
    for p in positions:
        bits[p] = 1
    return bits


def slice_coord(c: cb.CubieCube) -> int:
    bits = [1 if c.ep[i] in SLICE_EDGES else 0 for i in range(12)]
    return _choose_index(bits)


def slice_sorted_coord(c: cb.CubieCube) -> int:
    """Permutation (0..23) of the 4 slice edges among the 4 slice slots,
    assuming they already occupy those 4 slots (valid once slice_coord==0)."""
    order = [c.ep[i] - 8 for i in range(12) if c.ep[i] in SLICE_EDGES]
    return _perm_rank(order)


def corner_perm_coord(c: cb.CubieCube) -> int:
    return _perm_rank(c.cp)


def udedge_perm_coord(c: cb.CubieCube) -> int:
    """Permutation (0..40319) of the 8 non-slice edges, assuming they already
    occupy slots 0..7 (valid once slice_coord==0)."""
    order = [c.ep[i] for i in range(8)]
    return _perm_rank(order)


def _perm_rank(perm: list[int]) -> int:
    """Lehmer-code rank of a permutation of range(len(perm))."""
    perm = list(perm)
    n = len(perm)
    rank = 0
    for i in range(n):
        smaller = sum(1 for j in range(i + 1, n) if perm[j] < perm[i])
        rank += smaller * math.factorial(n - 1 - i)
    return rank


def _unrank_perm(rank: int, n: int) -> list[int]:
    elems = list(range(n))
    perm = []
    for i in range(n, 0, -1):
        f = math.factorial(i - 1)
        idx, rank = divmod(rank, f)
        perm.append(elems.pop(idx))
    return perm
