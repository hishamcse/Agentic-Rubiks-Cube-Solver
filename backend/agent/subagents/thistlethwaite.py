from .base import Subagent

INFO = Subagent(
    key="thistlethwaite",
    tool="solve_thistlethwaite",
    label="Thistlethwaite agent",
    blurb="the historical predecessor to Kociemba -- nested subgroup reduction",
    summary=(
        "Morwen Thistlethwaite's 1981 algorithm -- the group-theory reduction method "
        "Kociemba's own algorithm later improved on. This implementation reduces the "
        "cube through nested subgroups: first fixing all edge orientations (via "
        "IDA*, all 18 moves), then fixing corner orientation + confining the middle-"
        "slice edges to the middle slice (via IDA* restricted to the resulting "
        "14-move subgroup) -- the two phases Kociemba's algorithm famously collapses "
        "into a single step. From there, since that subgroup is exactly the same "
        "<U,D,R2,L2,F2,B2> subgroup Kociemba's own phase 2 targets, this subagent "
        "finishes by calling that same phase-2 search directly -- real code reuse "
        "between subagents, not a coincidence. Typically ~35-45 moves: worse than "
        "Kociemba (that's the whole point of comparing them), but a genuine "
        "from-scratch implementation of a historically important algorithm, not just "
        "a slower Kociemba."
    ),
    self_contained=False,
)
