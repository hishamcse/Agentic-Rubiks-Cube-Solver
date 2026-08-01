"""
Facelet-level Rubik's cube model.

Internally the cube is simulated as 20 physical pieces (8 corners, 12
edges) living at 3D grid positions in {-1,0,1}^3, each carrying a small
dict of {direction_vector: color} for its visible stickers. A face move
rotates the 90-degree layer of pieces using a real rotation matrix. This
is more verbose than hand-written facelet-index cycles but far less
error-prone, since it can't produce a physically impossible state --
every move is a genuine rigid rotation of a subset of pieces.

From this 3D model we derive:
  - a flat 54-character facelet string (U R F D L B, 9 each, row-major)
    used by the solvers.
  - a list of pieces (position + sticker colors) used by the 3D UI.
"""
from __future__ import annotations
import random
from typing import Dict, List, Tuple

FACES = "URFDLB"
Vec = Tuple[int, int, int]

DIR_TO_FACE: Dict[Vec, str] = {
    (1, 0, 0): "R", (-1, 0, 0): "L",
    (0, 1, 0): "U", (0, -1, 0): "D",
    (0, 0, 1): "F", (0, 0, -1): "B",
}

MOVE_NAMES = [
    "U", "U2", "U'", "R", "R2", "R'", "F", "F2", "F'",
    "D", "D2", "D'", "L", "L2", "L'", "B", "B2", "B'",
]

# (axis, layer coordinate value, base quarter-turn angle in degrees)
MOVE_DEF = {
    "R": ("x", 1, 90), "L": ("x", -1, -90),
    "U": ("y", 1, 90), "D": ("y", -1, -90),
    "F": ("z", 1, 90), "B": ("z", -1, -90),
}


def _rotate(v: Vec, axis: str, angle: int) -> Vec:
    x, y, z = v
    if axis == "x":
        if angle == 90:
            return (x, -z, y)
        if angle == -90:
            return (x, z, -y)
        return (x, -y, -z)  # 180
    if axis == "y":
        if angle == 90:
            return (z, y, -x)
        if angle == -90:
            return (-z, y, x)
        return (-x, y, -z)  # 180
    # axis == "z"
    if angle == 90:
        return (-y, x, z)
    if angle == -90:
        return (y, -x, z)
    return (-x, -y, z)  # 180


def _solved_pieces() -> Dict[Vec, Dict[Vec, str]]:
    pieces: Dict[Vec, Dict[Vec, str]] = {}
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            for z in (-1, 0, 1):
                nz = sum(1 for c in (x, y, z) if c != 0)
                if nz < 2:
                    continue  # skip core + face centers (fixed, handled separately)
                sticker: Dict[Vec, str] = {}
                for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                    if x * d[0] + y * d[1] + z * d[2] == 1:  # this coord matches the direction
                        sticker[d] = DIR_TO_FACE[d]
                pieces[(x, y, z)] = sticker
    return pieces


def _apply_move_pieces(pieces: Dict[Vec, Dict[Vec, str]], move: str) -> Dict[Vec, Dict[Vec, str]]:
    face = move[0]
    axis, layer, base_angle = MOVE_DEF[face]
    if move.endswith("2"):
        angle = 180
    elif move.endswith("'"):
        angle = -base_angle
    else:
        angle = base_angle
    idx = {"x": 0, "y": 1, "z": 2}[axis]
    new_pieces: Dict[Vec, Dict[Vec, str]] = {}
    for pos, stick in pieces.items():
        if pos[idx] == layer:
            npos = _rotate(pos, axis, angle)
            nstick = {_rotate(d, axis, angle): c for d, c in stick.items()}
            new_pieces[npos] = nstick
        else:
            new_pieces[pos] = stick
    return new_pieces


# Row-major facelet grid layout for each face (self-consistent; doesn't need
# to match any particular external drawing, only to round-trip correctly):
def _grid_position(face: str, r: int, c: int) -> Vec:
    if face == "U":
        return (c - 1, 1, -(r - 1))
    if face == "D":
        return (c - 1, -1, r - 1)
    if face == "F":
        return (c - 1, -(r - 1), 1)
    if face == "B":
        return (-(c - 1), -(r - 1), -1)
    if face == "L":
        return (-1, -(r - 1), -(c - 1))
    if face == "R":
        return (1, -(r - 1), c - 1)
    raise ValueError(face)


def _grid_direction(face: str) -> Vec:
    return {"U": (0, 1, 0), "D": (0, -1, 0), "F": (0, 0, 1),
            "B": (0, 0, -1), "L": (-1, 0, 0), "R": (1, 0, 0)}[face]


def _pieces_to_facelet(pieces: Dict[Vec, Dict[Vec, str]]) -> str:
    out = []
    for face in FACES:
        d = _grid_direction(face)
        for r in range(3):
            for c in range(3):
                if r == 1 and c == 1:
                    out.append(face)  # fixed center
                    continue
                pos = _grid_position(face, r, c)
                out.append(pieces[pos][d])
    return "".join(out)


SOLVED = "".join(f * 9 for f in FACES)
_SOLVED_PIECES = _solved_pieces()
assert _pieces_to_facelet(_SOLVED_PIECES) == SOLVED  # sanity check at import time


def _facelet_to_pieces(state: str) -> Dict[Vec, Dict[Vec, str]]:
    """Inverse of _pieces_to_facelet."""
    pieces: Dict[Vec, Dict[Vec, str]] = {pos: {} for pos in _SOLVED_PIECES}
    for face in FACES:
        d = _grid_direction(face)
        for r in range(3):
            for c in range(3):
                if r == 1 and c == 1:
                    continue
                pos = _grid_position(face, r, c)
                color = state[FACES.index(face) * 9 + r * 3 + c]
                pieces[pos][d] = color
    return pieces


def apply_move(state: str, move: str) -> str:
    """Apply a single move (e.g. 'R', 'R2', "R'") to a facelet state string."""
    pieces = _facelet_to_pieces(state)
    pieces = _apply_move_pieces(pieces, move)
    return _pieces_to_facelet(pieces)


def apply_moves(state: str, moves) -> str:
    if isinstance(moves, str):
        moves = moves.split()
    pieces = _facelet_to_pieces(state)
    for m in moves:
        pieces = _apply_move_pieces(pieces, m)
    return _pieces_to_facelet(pieces)


def is_solved(state: str) -> bool:
    for i in range(6):
        face = state[i * 9:i * 9 + 9]
        if len(set(face)) != 1:
            return False
    return True


def scramble(n_moves: int = 20, seed: int | None = None) -> tuple[str, list[str]]:
    """Return (scrambled_state, moves_applied) starting from solved."""
    rng = random.Random(seed)
    moves = []
    last_face = None
    while len(moves) < n_moves:
        m = rng.choice(MOVE_NAMES)
        if m[0] == last_face:
            continue
        moves.append(m)
        last_face = m[0]
    return apply_moves(SOLVED, moves), moves


def optimize_moves(moves: list[str]) -> list[str]:
    """Cancel/merge consecutive moves on the same face (R R R -> R', R R2 -> R', etc.)."""
    quarter = {f + s: q for f in "URFDLB" for s, q in (("", 1), ("2", 2), ("'", 3))}
    names = {(f, q): f + s for f in "URFDLB" for s, q in (("", 1), ("2", 2), ("'", 3))}
    out: list[tuple[str, int]] = []
    for m in moves:
        face, q = m[0], quarter[m]
        if out and out[-1][0] == face:
            nq = (out[-1][1] + q) % 4
            out.pop()
            if nq != 0:
                out.append((face, nq))
        else:
            out.append((face, q))
    return [names[t] for t in out]


def _build_facelet_index() -> Dict[Tuple[Vec, str], int]:
    """Reverse lookup: (3D position, face letter) -> flat facelet index (0..53).
    Used to derive corner/edge facelet tables programmatically instead of by
    hand, so they always match whatever _grid_position layout is in effect."""
    index: Dict[Tuple[Vec, str], int] = {}
    for face in FACES:
        base = FACES.index(face) * 9
        for r in range(3):
            for c in range(3):
                if r == 1 and c == 1:
                    continue
                pos = _grid_position(face, r, c)
                index[(pos, face)] = base + r * 3 + c
    return index


FACELET_INDEX = _build_facelet_index()


def pieces_snapshot(state: str) -> List[dict]:
    """Return a JSON-friendly list of pieces {pos:[x,y,z], stickers:{face:color}}
    for 3D rendering in the UI."""
    pieces = _facelet_to_pieces(state)
    result = []
    for pos, stick in pieces.items():
        result.append({
            "pos": list(pos),
            "stickers": {DIR_TO_FACE[d]: c for d, c in stick.items()},
        })
    return result
