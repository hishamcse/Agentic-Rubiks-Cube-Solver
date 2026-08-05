"""Run with: python3 test_engine.py (from the backend/ directory)"""
import random
import sys
import time

from cube import facelet as fl
from cube import cubie as cb
from cube import validator as val
from solvers.kociemba import coords as co
from solvers.kociemba import movetables as mt
from solvers.kociemba import pruning as pr
from solvers.kociemba import solver as sv
from solvers import layer_by_layer as lbl
from solvers import cfop_lite as cf
from solvers.thistlethwaite import solver as tw
from solvers.korf import solver as korf
from solvers.genetic import solver as ga


def section(name):
    print(f"\n== {name} ==")


def test_facelet_engine():
    section("facelet engine")
    assert fl.is_solved(fl.SOLVED)
    for f in "URFDLB":
        s = fl.SOLVED
        for _ in range(4):
            s = fl.apply_move(s, f)
        assert s == fl.SOLVED, f"{f}^4 != identity"
    for f in "URFDLB":
        s = fl.apply_move(fl.SOLVED, f)
        s = fl.apply_move(s, f + "'")
        assert s == fl.SOLVED
    for f in "URFDLB":
        assert fl.apply_move(fl.apply_move(fl.SOLVED, f), f) == fl.apply_move(fl.SOLVED, f + "2")
    for seed in range(30):
        state, _ = fl.scramble(25, seed=seed)
        pieces = fl._facelet_to_pieces(state)
        assert fl._pieces_to_facelet(pieces) == state
    print("OK: identities, inverses, doubles, round trips")


def test_cubie_engine():
    section("cubie engine")
    assert cb.to_facelet(cb.from_facelet(fl.SOLVED)) == fl.SOLVED
    for seed in range(50):
        state, _ = fl.scramble(25, seed=seed)
        assert cb.to_facelet(cb.from_facelet(state)) == state
    rng = random.Random(1)
    cube_c, state = cb.CubieCube(), fl.SOLVED
    for _ in range(300):
        m = rng.choice(fl.MOVE_NAMES)
        state = fl.apply_move(state, m)
        cube_c = cb.apply_move_cubie(cube_c, m)
        assert cb.to_facelet(cube_c) == state
    for trial in range(200):
        c = cb.CubieCube()
        seq = [rng.choice(fl.MOVE_NAMES) for _ in range(rng.randint(1, 15))]
        for m in seq:
            c = cb.apply_move_cubie(c, m)
        ci = cb.inverse(c)
        assert cb.multiply(c, ci).is_solved()
        assert cb.multiply(ci, c).is_solved()
    print("OK: round trips, 300-move facelet/cubie cross-check, 200 inverse checks")


def test_validator():
    section("validator")
    assert val.validate(fl.SOLVED)["valid"]
    state, _ = fl.scramble(30, seed=5)
    assert val.validate(state)["valid"]
    bad = list(fl.SOLVED)
    bad[1], bad[46] = bad[46], bad[1]  # impossible single-edge flip
    assert not val.validate("".join(bad))["valid"]
    print("OK: accepts legal states, rejects an impossible single-edge flip")


def test_coords_and_movetables():
    section("coordinates + move tables")
    tables = mt.get_tables()
    rng = random.Random(7)
    solved_slice = co.slice_coord(cb.CubieCube())
    solved_cp = co.corner_perm_coord(cb.CubieCube())
    for _ in range(300):
        seq = [rng.choice(cb.MOVE_NAMES) for _ in range(rng.randint(1, 20))]
        c = cb.CubieCube()
        for m in seq:
            c = cb.apply_move_cubie(c, m)
        t_, f_, s_, cp_ = 0, 0, solved_slice, solved_cp
        for m in seq:
            mi = cb.MOVE_NAMES.index(m)
            t_, f_, s_, cp_ = (tables.twist[t_][mi], tables.flip[f_][mi],
                               tables.slice[s_][mi], tables.corner_perm[cp_][mi])
        assert t_ == co.twist(c) and f_ == co.flip(c)
        assert s_ == co.slice_coord(c) and cp_ == co.corner_perm_coord(c)
    print("OK: twist/flip/slice/corner_perm move tables match ground truth (300 trials)")


def test_solver():
    section("two-phase solver")
    assert sv.solve(fl.SOLVED) == []
    lengths, times = [], []
    for seed in range(15):
        state, _ = fl.scramble(25, seed=seed + 100)
        t0 = time.time()
        solution = sv.solve(state)
        dt = time.time() - t0
        assert fl.is_solved(fl.apply_moves(state, solution)), f"solver produced wrong solution, seed {seed}"
        lengths.append(len(solution))
        times.append(dt)
    print(f"OK: 15 scrambles solved. avg len={sum(lengths)/len(lengths):.1f} "
          f"avg time={sum(times)/len(times):.2f}s max time={max(times):.2f}s")


def test_layer_by_layer():
    section("layer-by-layer solver")
    lengths, times = [], []
    for seed in range(8):
        state, _ = fl.scramble(20, seed=seed + 200)
        t0 = time.time()
        result = lbl.solve(state)
        dt = time.time() - t0
        assert fl.is_solved(fl.apply_moves(state, result["moves"])), f"wrong solution, seed {seed}"
        lengths.append(len(result["moves"]))
        times.append(dt)
    print(f"OK: 8 scrambles solved. avg len={sum(lengths)/len(lengths):.1f} "
          f"avg time={sum(times)/len(times):.2f}s max time={max(times):.2f}s")


def test_cfop_lite():
    section("CFOP-lite solver")
    lengths, times = [], []
    for seed in range(8):
        state, _ = fl.scramble(20, seed=seed + 300)
        t0 = time.time()
        result = cf.solve(state)
        dt = time.time() - t0
        assert fl.is_solved(fl.apply_moves(state, result["moves"])), f"wrong solution, seed {seed}"
        lengths.append(len(result["moves"]))
        times.append(dt)
    print(f"OK: 8 scrambles solved. avg len={sum(lengths)/len(lengths):.1f} "
          f"avg time={sum(times)/len(times):.2f}s max time={max(times):.2f}s")


def test_agent_graph():
    section("LangGraph orchestrator")
    from agent import orchestrator as orch

    state, _ = fl.scramble(20, seed=999)
    r = orch.solve(state, preference="kociemba")
    assert r["algorithm"] == "kociemba" and r["solved"]
    assert fl.is_solved(fl.apply_moves(state, r["moves"]))

    r2 = orch.solve(state, user_text="I want to learn step by step")
    assert r2["algorithm"] == "layer_by_layer"

    r3 = orch.solve(fl.SOLVED)
    assert r3["moves"] == [] and r3["solved"]

    bad = list(fl.SOLVED)
    bad[1], bad[46] = bad[46], bad[1]
    r4 = orch.solve("".join(bad))
    assert "error" in r4

    print("OK: routing (explicit/rule-based), already-solved, and invalid-state paths "
          "all correct through the compiled graph")


def test_thistlethwaite():
    section("Thistlethwaite solver")
    lengths, times = [], []
    for seed in range(5):
        state, _ = fl.scramble(20, seed=seed + 400)
        t0 = time.time()
        result = tw.solve(state)
        dt = time.time() - t0
        assert fl.is_solved(fl.apply_moves(state, result["moves"])), f"wrong solution, seed {seed}"
        lengths.append(len(result["moves"]))
        times.append(dt)
    print(f"OK: 5 scrambles solved. avg len={sum(lengths)/len(lengths):.1f} "
          f"avg time={sum(times)/len(times):.2f}s max time={max(times):.2f}s")


def test_korf():
    section("Korf optimal solver")
    # Deliberately short scrambles: this solver's own documented, measured
    # characteristic is that realistic 20-move scrambles frequently exceed
    # its time budget and fall back (see agent/subagents/korf.py) -- this
    # test checks correctness on scrambles it can reliably solve within
    # budget quickly, not full performance.
    lengths, times = [], []
    for seed in range(3):
        state, _ = fl.scramble(8, seed=seed + 500)
        t0 = time.time()
        result = korf.solve(state, time_budget=20)
        dt = time.time() - t0
        assert fl.is_solved(fl.apply_moves(state, result["moves"])), f"wrong solution, seed {seed}"
        lengths.append(len(result["moves"]))
        times.append(dt)
    print(f"OK: 3 short scrambles solved (correctness only -- see subagent metadata for "
          f"honest performance notes on realistic scrambles). avg len={sum(lengths)/len(lengths):.1f} "
          f"avg time={sum(times)/len(times):.2f}s")


def test_genetic():
    section("Genetic algorithm solver")
    lengths, times = [], []
    for seed in range(5):
        state, _ = fl.scramble(20, seed=seed + 600)
        t0 = time.time()
        result = ga.solve(state, time_budget=30, seed=seed)
        dt = time.time() - t0
        assert fl.is_solved(fl.apply_moves(state, result["moves"])), f"wrong solution, seed {seed}"
        converged = "fallback" not in result["stages"][-1]["name"]
        lengths.append(len(result["moves"]))
        times.append(dt)
        if not converged:
            print(f"  (seed {seed} used its fallback -- acceptable, still correct)")
    print(f"OK: 5 scrambles solved correctly. avg len={sum(lengths)/len(lengths):.1f} "
          f"avg time={sum(times)/len(times):.2f}s max time={max(times):.2f}s")


if __name__ == "__main__":
    test_facelet_engine()
    test_cubie_engine()
    test_validator()
    test_coords_and_movetables()
    test_solver()
    test_layer_by_layer()
    test_cfop_lite()
    test_thistlethwaite()
    test_korf()
    test_genetic()
    test_agent_graph()
    print("\nALL TESTS PASSED")
