"""
Generic utilities for tracking a *subset* of pieces (e.g. just the 4 cross
edges, or just the 4 last-layer corners) rather than the whole cube, and
building an exact BFS distance table ("pattern database") for that
subset. Used by the layer-by-layer solver to build a strong, admissible
per-stage heuristic without needing full cube-group theory.
"""
from __future__ import annotations
import os
import pickle
from collections import deque
from cube import cubie as cb

_CACHE_DIR = os.path.join(os.path.dirname(__file__), "_cache")
os.makedirs(_CACHE_DIR, exist_ok=True)


def _cache(name, builder):
    path = os.path.join(_CACHE_DIR, name + ".pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    table = builder()
    with open(path, "wb") as f:
        pickle.dump(table, f)
    return table


def kperm_rank(assigned: list[int], n: int) -> int:
    """Rank of an ordered selection of len(assigned) distinct values from
    range(n) (a 'k-permutation of n'). Generalizes full permutation ranking
    to k < n via falling-factorial place values."""
    k = len(assigned)
    avail = list(range(n))
    rank = 0
    for i in range(k):
        pos = avail.index(assigned[i])
        place = 1
        for j in range(k - 1 - i):
            place *= (n - 1 - i - j)
        rank += pos * place
        avail.pop(pos)
    return rank


def kperm_unrank(rank: int, n: int, k: int) -> list[int]:
    avail = list(range(n))
    assigned = []
    for i in range(k):
        place = 1
        for j in range(k - 1 - i):
            place *= (n - 1 - i - j)
        pos, rank = divmod(rank, place)
        assigned.append(avail.pop(pos))
    return assigned


def n_kperm(n: int, k: int) -> int:
    total = 1
    for i in range(k):
        total *= (n - i)
    return total


# ---- edge-subset coordinate: track 4 named edges' slots + orientation ----

def edge_subset_coord(cube: cb.CubieCube, edge_ids: tuple) -> int:
    k = len(edge_ids)
    slots = [cube.ep.index(e) for e in edge_ids]
    orients = [cube.eo[s] for s in slots]
    pos_rank = kperm_rank(slots, 12)
    o = 0
    for x in orients:
        o = o * 2 + x
    return pos_rank * (2 ** k) + o


def edge_subset_from_coord(coord: int, edge_ids: tuple) -> cb.CubieCube:
    k = len(edge_ids)
    pos_rank, o = divmod(coord, 2 ** k)
    slots = kperm_unrank(pos_rank, 12, k)
    orients = [0] * k
    for i in range(k - 1, -1, -1):
        orients[i] = o % 2
        o //= 2
    ep = [None] * 12
    eo = [0] * 12
    for e_id, slot, orient in zip(edge_ids, slots, orients):
        ep[slot] = e_id
        eo[slot] = orient
    fillers = iter(e for e in range(12) if e not in edge_ids)
    for i in range(12):
        if ep[i] is None:
            ep[i] = next(fillers)
    return cb.CubieCube(ep=ep, eo=eo)


def build_edge_subset_pdb(edge_ids: tuple, name: str):
    k = len(edge_ids)
    def builder():
        size = n_kperm(12, k) * (2 ** k)
        goal = edge_subset_coord(cb.CubieCube(), edge_ids)
        dist = bytearray([255]) * size
        dist[goal] = 0
        q = deque([goal])
        while q:
            cur = q.popleft()
            d = dist[cur]
            c = edge_subset_from_coord(cur, edge_ids)
            for mi, mv in enumerate(cb.MOVE_NAMES):
                nc = cb.apply_move_cubie(c, mv)
                nxt = edge_subset_coord(nc, edge_ids)
                if dist[nxt] == 255:
                    dist[nxt] = d + 1
                    q.append(nxt)
        return dist
    return _cache(f"pdb_edges_{name}", builder)


# ---- corner-subset coordinate: track 4 named corners' slots + orientation ----

def corner_subset_coord(cube: cb.CubieCube, corner_ids: tuple) -> int:
    k = len(corner_ids)
    slots = [cube.cp.index(c) for c in corner_ids]
    orients = [cube.co[s] for s in slots]
    pos_rank = kperm_rank(slots, 8)
    o = 0
    for x in orients:
        o = o * 3 + x
    return pos_rank * (3 ** k) + o


def corner_subset_from_coord(coord: int, corner_ids: tuple) -> cb.CubieCube:
    k = len(corner_ids)
    pos_rank, o = divmod(coord, 3 ** k)
    slots = kperm_unrank(pos_rank, 8, k)
    orients = [0] * k
    for i in range(k - 1, -1, -1):
        orients[i] = o % 3
        o //= 3
    cp = [None] * 8
    co_ = [0] * 8
    for c_id, slot, orient in zip(corner_ids, slots, orients):
        cp[slot] = c_id
        co_[slot] = orient
    fillers = iter(c for c in range(8) if c not in corner_ids)
    for i in range(8):
        if cp[i] is None:
            cp[i] = next(fillers)
    return cb.CubieCube(cp=cp, co=co_)


def build_corner_subset_pdb(corner_ids: tuple, name: str):
    k = len(corner_ids)
    def builder():
        size = n_kperm(8, k) * (3 ** k)
        goal = corner_subset_coord(cb.CubieCube(), corner_ids)
        dist = bytearray([255]) * size
        dist[goal] = 0
        q = deque([goal])
        while q:
            cur = q.popleft()
            d = dist[cur]
            c = corner_subset_from_coord(cur, corner_ids)
            for mi, mv in enumerate(cb.MOVE_NAMES):
                nc = cb.apply_move_cubie(c, mv)
                nxt = corner_subset_coord(nc, corner_ids)
                if dist[nxt] == 255:
                    dist[nxt] = d + 1
                    q.append(nxt)
        return dist
    return _cache(f"pdb_corners_{name}", builder)


def build_pair_pdb(corner_id: int, edge_id: int, name: str):
    """Track exactly one corner + one edge together -- used for F2L slot
    (corner-edge pair) insertion in the CFOP-lite solver."""
    n_edge = n_kperm(12, 1) * 2

    def coord(cube: cb.CubieCube) -> int:
        cc = corner_subset_coord(cube, (corner_id,))
        ec = edge_subset_coord(cube, (edge_id,))
        return cc * n_edge + ec

    def from_coord(v: int) -> cb.CubieCube:
        cc, ec = divmod(v, n_edge)
        ccube = corner_subset_from_coord(cc, (corner_id,))
        ecube = edge_subset_from_coord(ec, (edge_id,))
        return cb.CubieCube(cp=ccube.cp, co=ccube.co, ep=ecube.ep, eo=ecube.eo)

    def builder():
        size = (n_kperm(8, 1) * 3) * n_edge
        goal = coord(cb.CubieCube())
        dist = bytearray([255]) * size
        dist[goal] = 0
        q = deque([goal])
        while q:
            cur = q.popleft()
            d = dist[cur]
            c = from_coord(cur)
            for mv in cb.MOVE_NAMES:
                nc = cb.apply_move_cubie(c, mv)
                nxt = coord(nc)
                if dist[nxt] == 255:
                    dist[nxt] = d + 1
                    q.append(nxt)
        return dist

    table = _cache(f"pdb_pair_{name}", builder)
    return coord, table
