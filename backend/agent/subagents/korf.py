from .base import Subagent

INFO = Subagent(
    key="korf",
    tool="solve_korf",
    label="Korf optimal agent",
    blurb="provably shortest solution when it completes -- often falls back on real scrambles",
    summary=(
        "Richard Korf's 1997 approach: IDA* guided by the max of three exact pattern "
        "databases (a full 8-corner database plus his classical two 6-edge databases, "
        "~88M and ~42.5M states respectively), searched over all 18 moves with no "
        "subgroup reduction at all -- so whatever it returns is a shortest possible "
        "solution, not just a good one. The two 6-edge databases are built with a "
        "fully vectorized numpy BFS (each piece's own slot+orientation transition "
        "under a move is independent of every other piece, which is what makes "
        "vectorizing possible at all) -- about 2 minutes and ~1.8GB peak RAM each, "
        "one-time and cached. Measured honestly during development: this reliably "
        "solves scrambles needing an optimal solution of up to ~12-13 moves in a few "
        "seconds, but realistic 20-move scrambles consistently exceed its time budget "
        "in this pure-Python implementation and fall back to the near-optimal "
        "two-phase solver instead (labeled 'fallback_two_phase_solver_not_optimal' "
        "when that happens). A genuine, correct optimal solver -- just one whose "
        "practical hit rate on everyday scrambles is lower than the others here."
    ),
    self_contained=False,
)
