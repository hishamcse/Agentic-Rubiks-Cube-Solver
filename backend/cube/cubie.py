"""
Cubie-level cube representation used by the from-scratch Kociemba two-phase
solver. A CubieCube is:

  cp[i] = which corner cubie currently sits at corner slot i   (0..7)
  co[i] = that corner's orientation                            (0..2)
  ep[i] = which edge cubie currently sits at edge slot i        (0..11)
  eo[i] = that edge's orientation                               (0..1)

Rather than hand-transcribing the classic move constants (easy to get
subtly wrong), the six basic quarter-turn cubes are *derived* from the
already-verified facelet-level move application, then composed with a
standard group-multiplication rule to build every other move and the
move tables. This is cross-checked with round-trip tests in tests.py.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple
from . import facelet as fl

CORNERS = ["URF", "UFL", "ULB", "UBR", "DFR", "DLF", "DBL", "DRB"]
EDGES = ["UR", "UF", "UL", "UB", "DR", "DF", "DL", "DB", "FR", "FL", "BL", "BR"]

# 3D position of each named corner/edge, using x=R(+1)/L(-1), y=U(+1)/D(-1),
# z=F(+1)/B(-1) -- derived directly from the piece's name, then looked up
# against the facelet grid's own reverse index. This guarantees the tables
# always match whatever layout facelet.py actually uses, instead of relying
# on hand-transcribed magic numbers.
_AXIS = {"U": (1, "y"), "D": (-1, "y"), "R": (1, "x"), "L": (-1, "x"), "F": (1, "z"), "B": (-1, "z")}


def _name_to_pos(name: str) -> fl.Vec:
    coord = {"x": 0, "y": 0, "z": 0}
    for letter in name:
        val, axis = _AXIS[letter]
        coord[axis] = val
    return (coord["x"], coord["y"], coord["z"])


CORNER_FACELET = [tuple(fl.FACELET_INDEX[(_name_to_pos(name), letter)] for letter in name)
                   for name in CORNERS]
EDGE_FACELET = [tuple(fl.FACELET_INDEX[(_name_to_pos(name), letter)] for letter in name)
                 for name in EDGES]

CORNER_COLOR = [tuple(fl.SOLVED[f] for f in trip) for trip in CORNER_FACELET]
EDGE_COLOR = [tuple(fl.SOLVED[f] for f in pair) for pair in EDGE_FACELET]


@dataclass
class CubieCube:
    cp: List[int] = field(default_factory=lambda: list(range(8)))
    co: List[int] = field(default_factory=lambda: [0] * 8)
    ep: List[int] = field(default_factory=lambda: list(range(12)))
    eo: List[int] = field(default_factory=lambda: [0] * 12)

    def copy(self) -> "CubieCube":
        return CubieCube(self.cp[:], self.co[:], self.ep[:], self.eo[:])

    def is_solved(self) -> bool:
        return (self.cp == list(range(8)) and all(o == 0 for o in self.co)
                and self.ep == list(range(12)) and all(o == 0 for o in self.eo))


def from_facelet(state: str) -> CubieCube:
    cp, co, ep, eo = [0] * 8, [0] * 8, [0] * 12, [0] * 12
    for i in range(8):
        colors = tuple(state[f] for f in CORNER_FACELET[i])
        s = set(colors)
        found = None
        for j in range(8):
            if set(CORNER_COLOR[j]) == s:
                for o in range(3):
                    if all(CORNER_COLOR[j][(k - o) % 3] == colors[k] for k in range(3)):
                        found = (j, o)
                        break
                if found:
                    break
        if not found:
            raise ValueError(f"invalid cube state at corner slot {i}: {colors}")
        cp[i], co[i] = found
    for i in range(12):
        colors = tuple(state[f] for f in EDGE_FACELET[i])
        s = set(colors)
        found = None
        for j in range(12):
            if set(EDGE_COLOR[j]) == s:
                for o in range(2):
                    if all(EDGE_COLOR[j][(k - o) % 2] == colors[k] for k in range(2)):
                        found = (j, o)
                        break
                if found:
                    break
        if not found:
            raise ValueError(f"invalid cube state at edge slot {i}: {colors}")
        ep[i], eo[i] = found
    return CubieCube(cp, co, ep, eo)


def to_facelet(cube: CubieCube) -> str:
    state = list(fl.SOLVED)
    for i in range(8):
        j, o = cube.cp[i], cube.co[i]
        for k in range(3):
            state[CORNER_FACELET[i][k]] = CORNER_COLOR[j][(k - o) % 3]
    for i in range(12):
        j, o = cube.ep[i], cube.eo[i]
        for k in range(2):
            state[EDGE_FACELET[i][k]] = EDGE_COLOR[j][(k - o) % 2]
    return "".join(state)


def multiply(a: CubieCube, b: CubieCube) -> CubieCube:
    """Composition: apply cube-move a, then cube-move b."""
    cp = [a.cp[b.cp[i]] for i in range(8)]
    co = [(a.co[b.cp[i]] + b.co[i]) % 3 for i in range(8)]
    ep = [a.ep[b.ep[i]] for i in range(12)]
    eo = [(a.eo[b.ep[i]] + b.eo[i]) % 2 for i in range(12)]
    return CubieCube(cp, co, ep, eo)


def inverse(a: CubieCube) -> CubieCube:
    cp = [0] * 8
    for i in range(8):
        cp[a.cp[i]] = i
    co = [(3 - a.co[cp[i]]) % 3 for i in range(8)]
    ep = [0] * 12
    for i in range(12):
        ep[a.ep[i]] = i
    eo = [a.eo[ep[i]] for i in range(12)]  # mod-2 negation is a no-op
    return CubieCube(cp, co, ep, eo)


# --- Basic quarter-turn cubes, derived from the verified facelet moves ---
_IDENTITY = CubieCube()
_BASE_QUARTER = {f: from_facelet(fl.apply_move(fl.SOLVED, f)) for f in "URFDLB"}

# Full table of all 18 face turns as CubieCubes.
MOVE_CUBE: dict[str, CubieCube] = {}
for _f in "URFDLB":
    q = _BASE_QUARTER[_f]
    MOVE_CUBE[_f] = q
    MOVE_CUBE[_f + "2"] = multiply(q, q)
    MOVE_CUBE[_f + "'"] = multiply(multiply(q, q), q)

MOVE_NAMES = fl.MOVE_NAMES  # 18 moves, same order/names as the facelet module


def apply_move_cubie(cube: CubieCube, move: str) -> CubieCube:
    return multiply(cube, MOVE_CUBE[move])


def apply_moves_cubie(cube: CubieCube, moves) -> CubieCube:
    if isinstance(moves, str):
        moves = moves.split()
    for m in moves:
        cube = apply_move_cubie(cube, m)
    return cube
