"""
A second, fully-vectorized way to build an edge-subset pattern database,
used only for the larger 6-edge groups Korf's classical split needs
(subsetcoords.py's direct-simulation BFS is fine for the small 4-edge
groups used elsewhere, but doesn't scale to 6-edge groups in reasonable
time).

Key trick: for a tracked piece currently at slot s, applying a move
sends it to a new slot and updates its orientation via a rule that only
depends on *that piece's own* (slot, orientation) pair and the move --
not on where any other piece is. That means the whole transition can be
expressed as small per-move lookup tables (12 slots -> 12 slots, plus an
orientation delta) and applied to every tracked piece independently and
in parallel with numpy, instead of simulating a full cube per state.

The state is encoded as (position_code, orientation_code) where
position_code is a simple base-12 packing of each tracked piece's slot
(not a minimal k-permutation rank) -- wastes some space on unreachable
digit combinations, but turns both directions of the encoding into pure
arithmetic, which is what makes this vectorizable at all. For k=6 that's
12**6 * 2**6 ~= 191M array slots (~191MB as uint8) versus the ~42.5M
truly-reachable states -- a deliberate memory-for-simplicity trade.
"""
from __future__ import annotations
import os
import numpy as np
from cube import cubie as cb

_CACHE_DIR = os.path.join(os.path.dirname(__file__), "_cache")
os.makedirs(_CACHE_DIR, exist_ok=True)


def _cache_npy(name: str, builder):
    path = os.path.join(_CACHE_DIR, name + ".npy")
    if os.path.exists(path):
        return np.load(path)
    arr = builder()
    np.save(path, arr)
    return arr


def _inverse_perm(perm: list[int]) -> list[int]:
    inv = [0] * len(perm)
    for i, p in enumerate(perm):
        inv[p] = i
    return inv


def _move_slot_tables():
    """For each of the 18 moves: new_slot[old_slot] (where a piece at
    old_slot ends up), and orient_delta[old_slot] (the bit to XOR into
    that piece's orientation)."""
    new_slot = np.zeros((18, 12), dtype=np.int64)
    orient_delta = np.zeros((18, 12), dtype=np.int64)
    for mi, mv in enumerate(cb.MOVE_NAMES):
        m = cb.MOVE_CUBE[mv]
        inv_ep = _inverse_perm(m.ep)
        for s in range(12):
            new_slot[mi, s] = inv_ep[s]
            orient_delta[mi, s] = m.eo[inv_ep[s]]
    return new_slot, orient_delta


def vec_edge_subset_coord(cube: cb.CubieCube, edge_ids: tuple) -> int:
    """Query-time coordinate for a live CubieCube, matching the encoding
    used by build_vectorized_edge_pdb below."""
    k = len(edge_ids)
    slots = [cube.ep.index(e) for e in edge_ids]
    orients = [cube.eo[s] for s in slots]
    pos_code, mult = 0, 1
    for s in slots:
        pos_code += s * mult
        mult *= 12
    orient_code, mult = 0, 1
    for o in orients:
        orient_code += o * mult
        mult *= 2
    return pos_code * (2 ** k) + orient_code


def build_vectorized_edge_pdb(edge_ids: tuple, name: str) -> np.ndarray:
    k = len(edge_ids)
    CHUNK = 1_000_000  # bounds peak memory regardless of frontier size

    def builder():
        new_slot, orient_delta = _move_slot_tables()
        new_slot = new_slot.astype(np.int8)
        orient_delta = orient_delta.astype(np.int8)
        n_orient = 2 ** k
        n_pos = 12 ** k
        size = n_pos * n_orient

        goal_pos, mult = 0, 1
        for s in edge_ids:
            goal_pos += s * mult
            mult *= 12
        goal_idx = goal_pos * n_orient

        dist = np.full(size, 255, dtype=np.uint8)
        dist[goal_idx] = 0
        frontier = np.array([goal_idx], dtype=np.int32)
        d = 0
        while frontier.size:
            d += 1
            next_layer_chunks = []
            for start in range(0, frontier.size, CHUNK):
                chunk = frontier[start:start + CHUNK]
                pos_code = (chunk // n_orient).astype(np.int32)
                orient_code = (chunk % n_orient).astype(np.int32)
                slots = np.empty((chunk.size, k), dtype=np.int8)
                tmp = pos_code.copy()
                for i in range(k):
                    slots[:, i] = (tmp % 12).astype(np.int8)
                    tmp //= 12
                orients = np.empty((chunk.size, k), dtype=np.int8)
                tmpo = orient_code.copy()
                for i in range(k):
                    orients[:, i] = (tmpo % 2).astype(np.int8)
                    tmpo //= 2

                for mi in range(18):
                    new_slots = new_slot[mi][slots]                        # (n,k) int8
                    new_orients = (orients + orient_delta[mi][slots]) % 2  # (n,k) int8
                    pos_new = np.zeros(chunk.size, dtype=np.int32)
                    mult = 1
                    for i in range(k):
                        pos_new += new_slots[:, i].astype(np.int32) * mult
                        mult *= 12
                    orient_new = np.zeros(chunk.size, dtype=np.int32)
                    mult = 1
                    for i in range(k):
                        orient_new += new_orients[:, i].astype(np.int32) * mult
                        mult *= 2
                    nxt = pos_new * n_orient + orient_new
                    mask = dist[nxt] == 255
                    if not mask.any():
                        continue
                    newly = nxt[mask]
                    dist[newly] = d
                    next_layer_chunks.append(newly)
            if not next_layer_chunks:
                break
            frontier = (np.unique(np.concatenate(next_layer_chunks))
                        if len(next_layer_chunks) > 1 else next_layer_chunks[0])
        return dist

    return _cache_npy(f"vec_edge_pdb_{name}", builder)
