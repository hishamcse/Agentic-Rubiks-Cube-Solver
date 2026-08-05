from .base import Subagent

INFO = Subagent(
    key="cfop_lite",
    tool="solve_cfop_lite",
    label="CFOP-lite agent",
    blurb="speedcubing-style F2L pair insertion, a middle ground",
    summary=(
        "A speedcubing-style approach. Cross is solved via search, then F2L (first two "
        "layers) is solved one corner+edge pair at a time per slot -- the actual "
        "defining idea of real F2L -- using small dedicated pattern databases built for "
        "each slot. That part is genuinely custom and, unlike layer-by-layer, doesn't "
        "need to fall back. The final OLL+PLL step (orienting and permuting the last "
        "layer) hands off to the two-phase solver, same reasoning as layer-by-layer."
    ),
    self_contained=False,
)
