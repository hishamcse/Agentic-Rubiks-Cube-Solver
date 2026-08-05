from .base import Subagent

INFO = Subagent(
    key="kociemba",
    tool="solve_kociemba",
    label="Kociemba two-phase agent",
    blurb="fast, near-optimal (~20-26 moves) -- best default",
    summary=(
        "A from-scratch implementation of Herbert Kociemba's two-phase algorithm. "
        "Phase 1 searches (via IDA*, guided by precomputed BFS pruning tables) for a "
        "sequence that reduces the cube into the <U,D,R2,L2,F2,B2> subgroup; phase 2 "
        "finishes it from there using only those moves. Fully self-contained -- it "
        "never calls another subagent to finish. Typically ~20-26 moves, under a "
        "second once its lookup tables are cached on first use."
    ),
    self_contained=True,
)
