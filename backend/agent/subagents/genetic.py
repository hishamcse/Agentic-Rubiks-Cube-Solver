from .base import Subagent

INFO = Subagent(
    key="genetic",
    tool="solve_genetic",
    label="Genetic algorithm agent",
    blurb="evolves a population of move sequences -- ~40-45 moves, reliable",
    summary=(
        "A genuinely different kind of algorithm from every other subagent here: no "
        "IDA* driving the overall solve, no search tree -- a population of move "
        "sequences evolved generation by generation (elitism, single-point crossover, "
        "macro-mutation, fresh 'immigrant' individuals each generation) toward "
        "Thistlethwaite's phase-1 goal, then his phase-2 goal, then fully solved. "
        "This went through two real redesigns while being built, kept honest here "
        "rather than smoothed over: v1 (Kociemba's own search heuristic as fitness) "
        "measurably got stuck oscillating between undoing its own moves. v2 (a "
        "smoother mismatch-count fitness plus a bounded local-search 'polish' step "
        "once individuals got close) still usually failed to converge in time, "
        "because polish's own internal search used that same crude count as its "
        "heuristic. v3 -- the current version -- fixed that: polish now uses the "
        "*actual* admissible pattern-database heuristics this project already built "
        "and proved fast for Thistlethwaite and Kociemba, so evolution handles broad "
        "exploration and proven exact search handles closing out each stage. That "
        "took it from failing on essentially every realistic scramble to converging "
        "reliably (10/10 in testing). Expect ~40-45 moves -- notably more than any "
        "search-based subagent here, but far better than the 150+ moves published "
        "'naive' genetic cube solvers report, and this is the one subagent whose "
        "solving process looks nothing like a search tree if you're watching it."
    ),
    self_contained=False,
)
