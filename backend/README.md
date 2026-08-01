# Agentic Rubik's Cube Solver -- backend core (checkpoint 1)

This is the foundation layer: a from-scratch, fully-tested cube engine and
Kociemba-style two-phase solver. No external cube libraries are used
anywhere -- every move, coordinate, table, and search routine is
implemented and verified in this repo.

## What's in this checkpoint

```
backend/
  cube/
    facelet.py     -- 54-char facelet cube model, simulated via a robust
                       3D piece-rotation engine (not hand-written index
                       tables, which are notoriously easy to get subtly
                       wrong). Also: scrambler, move optimizer, and a
                       pieces_snapshot() for 3D UI rendering.
    cubie.py        -- cubie-level model (corner/edge permutation +
                       orientation), derived from facelet.py and composed
                       via group multiplication.
    validator.py    -- checks a facelet state is a physically reachable
                       cube (important since users can hand-shuffle in
                       the UI, which can produce illegal states).
  solvers/kociemba/
    coords.py       -- twist / flip / slice / corner-perm / UD-edge-perm /
                       slice-sorted coordinate representations.
    movetables.py   -- precomputed (coordinate, move) -> new coordinate
                       tables, cached to disk on first run.
    pruning.py      -- BFS-generated admissible heuristics for phase 1
                       and phase 2, cached to disk on first run.
    solver.py       -- the two-phase IDA* search itself.

  test_engine.py    -- the full correctness suite described below.
```

## Why so much testing

Hand-deriving cube move tables from memory is a classic source of subtle,
hard-to-notice bugs (I hit two of them while building this: a wrong
facelet-adjacency table, and a sign error in the orientation-inverse
formula). Rather than trust memorized constants, this implementation:

1. Simulates moves as real 3D rotations of physical pieces (so an
   "impossible" cube state literally cannot be constructed by a move).
2. Derives the cubie-level move cubes *from* the verified 3D engine,
   instead of hand-typing them.
3. Derives corner/edge facelet-index tables *programmatically* from the
   3D engine's own coordinate system, instead of hand-typing them.
4. Cross-checks every move table against direct cube simulation before
   ever using it in the solver.

Run `python3 test_engine.py` to reproduce all of this.

## Solver results (15-scramble sample, 25-move scrambles)

- Average solution length: **~23 moves**
- Average solve time: **~0.7s** (max ~2.2s) after tables are cached
- First-run table generation (movetables + pruning): **~25-30s**, cached
  to `solvers/kociemba/_cache/*.pkl` after that

This is a straightforward two-phase search (first phase-1 solution found,
then completed with phase 2) -- not Kociemba's own highly-tuned
multi-candidate search, so solutions run a little longer than the ~20-move
near-optimal results you'd get from a production `kociemba` package, but
it's a real, independent implementation of the same algorithm family.

## Next up

- Layer-by-layer subagent (beginner method) -- best for the step-by-step
  educational playback in the UI
- CFOP-lite subagent (cross + F2L search, 2-look OLL/PLL) -- a speedcuber-
  style middle ground
- Tool layer wrapping all of this for the agent to call
- Orchestrator agent (small LLM router) + FastAPI server with move
  streaming
- React + Three.js 3D UI
