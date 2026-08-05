from .base import Subagent

INFO = Subagent(
    key="layer_by_layer",
    tool="solve_layer_by_layer",
    label="Layer-by-layer agent",
    blurb="beginner method, more moves, clearest to watch step by step",
    summary=(
        "Mimics how a human beginner solves. The cross and first-layer corners are "
        "genuine from-scratch search (pattern-database-guided IDA*) that actively "
        "protects earlier progress while placing each new piece. Searching the "
        "remaining stages (second layer + last layer) the same way turned out too "
        "slow/unreliable on some scrambles, so those are handed off to the two-phase "
        "solver to finish -- shown honestly as a 'second_layer_and_last_layer' stage "
        "rather than hidden. Produces more moves than the fast solver, but its "
        "stage-by-stage structure is the clearest to narrate and animate."
    ),
    self_contained=False,
)
