"""Validate that a facelet string represents a physically reachable cube
state -- important because the UI lets a user click-shuffle by hand,
which can otherwise produce an impossible state (wrong sticker counts,
a single flipped edge, a single twisted corner, or a swapped pair)."""
from __future__ import annotations
from . import cubie as cb


def _permutation_parity(perm: list[int]) -> int:
    n = len(perm)
    seen = [False] * n
    parity = 0
    for i in range(n):
        if seen[i]:
            continue
        j, cycle_len = i, 0
        while not seen[j]:
            seen[j] = True
            j = perm[j]
            cycle_len += 1
        parity += cycle_len - 1
    return parity % 2


def validate(state: str) -> dict:
    """Returns {'valid': bool, 'errors': [str, ...]}."""
    errors = []

    if len(state) != 54:
        return {"valid": False, "errors": ["state must be exactly 54 characters"]}

    counts = {c: state.count(c) for c in "URFDLB"}
    for face, n in counts.items():
        if n != 9:
            errors.append(f"face '{face}' appears {n} times (expected 9)")
    if errors:
        return {"valid": False, "errors": errors}

    try:
        cube = cb.from_facelet(state)
    except ValueError as e:
        return {"valid": False, "errors": [str(e)]}

    if sum(cube.co) % 3 != 0:
        errors.append("corner twist sum is not a multiple of 3 (a corner is twisted)")
    if sum(cube.eo) % 2 != 0:
        errors.append("edge flip sum is not even (an edge is flipped)")

    cp_parity = _permutation_parity(cube.cp)
    ep_parity = _permutation_parity(cube.ep)
    if cp_parity != ep_parity:
        errors.append("corner/edge permutation parity mismatch (two pieces are swapped)")

    return {"valid": len(errors) == 0, "errors": errors}
