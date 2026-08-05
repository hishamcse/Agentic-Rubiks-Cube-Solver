"""
A genetic/evolutionary algorithm solver -- structurally unlike every
other subagent in this project: no search tree driving the overall
solve, just a population of candidate move sequences evolved generation
by generation, refined by a bounded local search ("polish") step.

Version history, based on what empirical testing actually showed at
each step (kept here because it's the honest story of how this
subagent reached its current design, not just the end state):

  v1: staged fitness using Kociemba's own 2-phase split, evolution only.
      Usually didn't converge on real scrambles -- traced to Kociemba's
      admissible search heuristic having large flat plateaus that starve
      evolutionary gradient (confirmed by watching greedy descent on it
      visibly oscillate between undoing its own moves).

  v2: switched to a smoother Hamming-style piece-mismatch fitness, finer
      3-stage decomposition (reusing Thistlethwaite's phase boundaries),
      and added a bounded local-search "polish" step for individuals
      that get close -- turning this into a proper memetic algorithm.
      Better, but polish itself used that same crude mismatch count as
      its internal search heuristic, which meant polish was only
      reliably fast on the easiest stage (edge orientation) and still
      struggled on the harder ones.

  v3 (current): polish now uses the *actual* admissible pattern-database
      heuristics already built and proven fast elsewhere in this project
      -- Thistlethwaite's flip-only and twist+slice tables for stages 1
      and 2, Kociemba's own phase-2 tables for stage 3 -- instead of the
      crude count. Evolution still does the broad exploration and is
      what makes this a genetic algorithm; polish borrows proven, fast,
      *exact* search from this project's other subagents to reliably
      finish what evolution gets close to, rather than reinventing a
      weaker version of that search from scratch.
"""
from __future__ import annotations
import random
import time
from cube import cubie as cb
from cube import facelet as fl
from solvers.kociemba import coords as co
from solvers.kociemba.movetables import PHASE2_MOVES
from solvers.kociemba.solver import _get as koc_get
from solvers.thistlethwaite.pruning import G1_MOVES, get_pruning as get_tw_pruning
from solvers.kociemba.movetables import get_tables as get_koc_movetables

ALL_MOVES = cb.MOVE_NAMES
N_SLICE = co.N_SLICE
N_SS = co.N_SLICE_SORTED


class _PolishBudgetExceeded(Exception):
    pass


def _guided_polish(cube: cb.CubieCube, heuristic_fn, done_fn, move_pool: list[str],
                    max_extra: int, node_budget: int = 30000) -> list[str] | None:
    """Bounded IDA* using a real admissible heuristic (from the pruning
    tables built elsewhere in this project) rather than a crude proxy --
    this is what makes polish reliably fast rather than just usually
    fast. A hard node budget still bounds worst case: if a stage's own
    heuristic value is already very large, we exit fast rather than
    spending the budget searching a hopeless individual."""
    path: list[str] = []
    nodes = 0

    def dfs(c, g, threshold):
        nonlocal nodes
        if done_fn(c):
            return True
        nodes += 1
        if nodes > node_budget:
            raise _PolishBudgetExceeded()
        h = heuristic_fn(c)
        if g + h > threshold:
            return False
        for mv in move_pool:
            nc = cb.apply_move_cubie(c, mv)
            path.append(mv)
            if dfs(nc, g + 1, threshold):
                return True
            path.pop()
        return False

    start_h = heuristic_fn(cube)
    if start_h > max_extra:
        return None  # not close enough for this to be worth attempting
    try:
        for threshold in range(start_h, max_extra + 1):
            if dfs(cube, 0, threshold):
                return path
    except _PolishBudgetExceeded:
        return None
    return None


def _evolve(cube, coarse_fitness_fn, polish_fn, population_size=150, generations=200,
            chromosome_len=10, mutation_rate=0.3, elite_frac=0.1, immigrant_frac=0.15,
            move_pool=None, time_budget=15.0, rng=None) -> list[str]:
    """Evolves toward a stage goal. `coarse_fitness_fn` ranks the
    population (cheap, doesn't need to be exact); `polish_fn(cube) ->
    moves|None` is tried on every individual each generation and is what
    actually closes out a solution once evolution gets close."""
    rng = rng or random.Random()
    move_pool = move_pool or ALL_MOVES
    deadline = time.time() + time_budget

    def random_chromosome():
        return [rng.choice(move_pool) for _ in range(chromosome_len)]

    population = [random_chromosome() for _ in range(population_size)]
    n_elite = max(2, int(population_size * elite_frac))
    n_immigrants = max(1, int(population_size * immigrant_frac))

    for _ in range(generations):
        if time.time() > deadline:
            raise TimeoutError("genetic algorithm time budget exceeded")
        scored = []
        for chrom in population:
            c = cb.apply_moves_cubie(cube, chrom)
            extra = polish_fn(c)
            if extra is not None:
                return chrom + extra
            scored.append((coarse_fitness_fn(c), chrom))
        scored.sort(key=lambda x: x[0])
        survivors = [c for _, c in scored[:max(n_elite, population_size // 3)]]

        new_pop = [c for _, c in scored[:n_elite]]
        new_pop += [random_chromosome() for _ in range(n_immigrants)]
        while len(new_pop) < population_size:
            p1, p2 = rng.choice(survivors), rng.choice(survivors)
            cut = rng.randint(1, chromosome_len - 1)
            child = p1[:cut] + p2[cut:]
            if rng.random() < mutation_rate:
                cut2 = rng.randint(0, chromosome_len - 1)
                child[cut2:] = [rng.choice(move_pool) for _ in range(chromosome_len - cut2)]
            new_pop.append(child)
        population = new_pop

    raise RuntimeError("genetic algorithm did not converge within the generation budget")


def solve(facelet_state: str, time_budget: float = 30.0, seed: int | None = None) -> dict:
    """Returns {'moves': [...], 'stages': [{'name':..., 'moves':[...]}]}."""
    cube = cb.from_facelet(facelet_state)
    if cube.is_solved():
        return {"moves": [], "stages": [{"name": "already_solved", "moves": []}]}

    koc_tabs = koc_get()
    tw_pruning = get_tw_pruning(get_koc_movetables())
    rng = random.Random(seed)
    third = time_budget / 3

    def stage1_coarse(c):
        return sum(1 for x in c.eo if x != 0)

    def stage1_heuristic(c):
        return tw_pruning.flip_only[co.flip(c)]

    def stage1_done(c):
        return co.flip(c) == 0

    def stage2_coarse(c):
        return sum(1 for x in c.co if x != 0)

    def stage2_heuristic(c):
        t, s = co.twist(c), co.slice_coord(c)
        return tw_pruning.twist_slice_g1[t * N_SLICE + s]

    def stage2_done(c):
        return co.twist(c) == 0 and co.slice_coord(c) == koc_tabs.solved_slice

    def stage3_coarse(c):
        return (sum(1 for i in range(8) if c.cp[i] != i)
                + sum(1 for i in range(12) if c.ep[i] != i))

    def stage3_heuristic(c):
        cp, ud, ss = co.corner_perm_coord(c), co.udedge_perm_coord(c), co.slice_sorted_coord(c)
        return max(koc_tabs.pr.corner_slice[cp * N_SS + ss], koc_tabs.pr.udedge_slice[ud * N_SS + ss])

    def stage3_done(c):
        return c.is_solved()

    try:
        m1 = _evolve(
            cube, stage1_coarse,
            lambda c: _guided_polish(c, stage1_heuristic, stage1_done, ALL_MOVES, max_extra=9),
            move_pool=ALL_MOVES, chromosome_len=8, time_budget=third, rng=rng)
        cube1 = cb.apply_moves_cubie(cube, m1)

        m2 = _evolve(
            cube1, stage2_coarse,
            lambda c: _guided_polish(c, stage2_heuristic, stage2_done, G1_MOVES, max_extra=11),
            move_pool=G1_MOVES, chromosome_len=8, time_budget=third, rng=rng)
        cube2 = cb.apply_moves_cubie(cube1, m2)

        m3 = _evolve(
            cube2, stage3_coarse,
            lambda c: _guided_polish(c, stage3_heuristic, stage3_done, PHASE2_MOVES, max_extra=15),
            move_pool=PHASE2_MOVES, chromosome_len=10, time_budget=third, rng=rng)

        moves = m1 + m2 + m3
        return {
            "moves": fl.optimize_moves(moves),
            "stages": [
                {"name": "stage1_evolve_orient_edges", "moves": m1},
                {"name": "stage2_evolve_orient_corners_and_slice", "moves": m2},
                {"name": "stage3_evolve_to_solved", "moves": m3},
            ],
        }
    except (RuntimeError, TimeoutError):
        from solvers.kociemba.solver import solve as kociemba_solve
        moves = kociemba_solve(facelet_state)
        return {"moves": moves, "stages": [{"name": "fallback_two_phase_solver", "moves": moves}]}
