"""
The main orchestrator agent. It never computes cube moves itself -- it
only decides *which* subagent/tool to call and narrates the process,
exactly the "LLM as router, not solver" design described to the user.

Decision policy:
  1. If the caller passes an explicit `preference`, honor it directly
     (no LLM needed -- this is what the UI's mode selector drives).
  2. Otherwise, if a small LLM is configured and reachable, ask it to
     pick a subagent given a one-line description of each.
  3. Otherwise, fall back to a fixed rule: default to the fast two-phase
     solver, unless the request text mentions learning/teaching/step-by-
     step, in which case default to the beginner method.

Either way, the result includes a list of narrated `events` (so the UI
can show a live "agent reasoning" panel) and per-move animation frames.
"""
from __future__ import annotations
from cube import facelet as fl
import tools as T
from . import llm_client

SUBAGENTS = {
    "kociemba": {
        "tool": "solve_kociemba",
        "label": "Kociemba two-phase agent",
        "blurb": "fast, near-optimal (~20-26 moves) -- best default",
        "summary": (
            "A from-scratch implementation of Herbert Kociemba's two-phase algorithm. "
            "Phase 1 searches (via IDA*, guided by precomputed BFS pruning tables) for a "
            "sequence that reduces the cube into the <U,D,R2,L2,F2,B2> subgroup; phase 2 "
            "finishes it from there using only those moves. Fully self-contained -- it "
            "never calls either of the other two solvers. Typically ~20-26 moves, under a "
            "second once its lookup tables are cached on first use."
        ),
        "self_contained": True,
    },
    "layer_by_layer": {
        "tool": "solve_layer_by_layer",
        "label": "Layer-by-layer agent",
        "blurb": "beginner method, more moves, clearest to watch step by step",
        "summary": (
            "Mimics how a human beginner solves. The cross and first-layer corners are "
            "genuine from-scratch search (pattern-database-guided IDA*) that actively "
            "protects earlier progress while placing each new piece. Searching the "
            "remaining stages (second layer + last layer) the same way turned out too "
            "slow/unreliable on some scrambles, so those are handed off to the two-phase "
            "solver to finish -- shown honestly as a 'second_layer_and_last_layer' stage "
            "rather than hidden. Produces more moves than the fast solver, but its "
            "stage-by-stage structure is the clearest to narrate and animate."
        ),
        "self_contained": False,
    },
    "cfop_lite": {
        "tool": "solve_cfop_lite",
        "label": "CFOP-lite agent",
        "blurb": "speedcubing-style F2L pair insertion, a middle ground",
        "summary": (
            "A speedcubing-style approach. Cross is solved via search, then F2L (first two "
            "layers) is solved one corner+edge pair at a time per slot -- the actual "
            "defining idea of real F2L -- using small dedicated pattern databases built for "
            "each slot. That part is genuinely custom and, unlike layer-by-layer, doesn't "
            "need to fall back. The final OLL+PLL step (orienting and permuting the last "
            "layer) hands off to the two-phase solver, same reasoning as layer-by-layer."
        ),
        "self_contained": False,
    },
}

COMPARE_INFO = {
    "label": "Compare all three",
    "blurb": "agent picks the shortest",
    "summary": (
        "Runs all three solvers above on the same scramble, reports move count and time "
        "for each, and the agent picks whichever produced the shortest solution."
    ),
}

_ROUTER_SYSTEM_PROMPT = (
    "You are a router for a Rubik's cube solving agent. Given the user's "
    "request, reply with EXACTLY one word: kociemba, layer_by_layer, "
    "cfop_lite, or compare. Do not explain, do not add punctuation."
)


def _rule_based_choice(user_text: str | None) -> str:
    text = (user_text or "").lower()
    if any(w in text for w in ("learn", "teach", "beginner", "step by step", "step-by-step", "explain")):
        return "layer_by_layer"
    if any(w in text for w in ("compare", "which is best", "fastest vs")):
        return "compare"
    if "cfop" in text or "speedcub" in text:
        return "cfop_lite"
    return "kociemba"


def _llm_choice(user_text: str | None) -> str | None:
    if not llm_client.is_available():
        return None
    prompt = user_text or "Solve the cube."
    try:
        msg = llm_client.chat([
            {"role": "system", "content": _ROUTER_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ])
        choice = (msg.get("content") or "").strip().lower()
        if choice in ("kociemba", "layer_by_layer", "cfop_lite", "compare"):
            return choice
    except Exception:
        pass
    return None


def algorithm_catalog() -> list[dict]:
    """Public metadata for the UI's mode selector / info panel."""
    items = [
        {"value": key, "label": v["label"], "blurb": v["blurb"], "summary": v["summary"],
         "self_contained": v["self_contained"]}
        for key, v in SUBAGENTS.items()
    ]
    items.append({"value": "compare", **COMPARE_INFO, "self_contained": None})
    return items


def choose_subagent(preference: str | None, user_text: str | None) -> tuple[str, str]:
    """Returns (choice, reason)."""
    if preference in ("kociemba", "layer_by_layer", "cfop_lite", "compare"):
        return preference, "explicit user preference"
    llm_pick = _llm_choice(user_text)
    if llm_pick:
        return llm_pick, "router LLM decision"
    return _rule_based_choice(user_text), "rule-based fallback (no LLM configured)"


def solve(state: str, preference: str | None = None, user_text: str | None = None) -> dict:
    events = []

    def log(text, **extra):
        events.append({"type": "agent_thought", "text": text, **extra})

    valid = T.call_tool("validate_cube", state=state)
    log(f"Validating cube state -- {'valid' if valid['valid'] else 'INVALID: ' + '; '.join(valid['errors'])}",
        tool="validate_cube")
    if not valid["valid"]:
        return {"events": events, "error": "invalid cube state", "details": valid["errors"]}

    if T.call_tool("is_solved", state=state)["solved"]:
        log("Cube is already solved -- nothing to do.")
        return {"events": events, "algorithm": None, "moves": [], "frames": [], "stages": []}

    choice, reason = choose_subagent(preference, user_text)
    log(f"Choosing a subagent ({reason})...")

    if choice == "compare":
        log(f"Running all three subagents to compare move count and time ({COMPARE_INFO['summary']})",
            tool="compare_algorithms")
        cmp = T.call_tool("compare_algorithms", state=state)
        best = min(cmp["comparison"], key=lambda k: cmp["comparison"][k]["length"])
        log(f"Comparison: {cmp['comparison']}. Shortest solution comes from {best} -- using it.")
        choice = best

    agent = SUBAGENTS[choice]
    log(f"Dispatching to the {agent['label']} ({agent['blurb']}).", subagent=choice)
    result = T.call_tool(agent["tool"], state=state)
    stages = result.get("stages", [{"name": "solve", "moves": result["moves"]}])
    for st in stages:
        if st["moves"]:
            log(f"{agent['label']}: stage '{st['name']}' -- {len(st['moves'])} moves: {' '.join(st['moves'])}",
                stage=st["name"])

    log(f"Solved in {len(result['moves'])} moves. Preparing the step-by-step animation.")
    anim = T.call_tool("moves_to_animation_frames", state=state, moves=result["moves"])

    final_state = fl.apply_moves(state, result["moves"])
    log("Done -- cube is solved." if fl.is_solved(final_state) else "Warning: cube is NOT solved after applying moves.")

    return {
        "events": events,
        "algorithm": choice,
        "moves": result["moves"],
        "stages": stages,
        "frames": anim["frames"],
        "solved": fl.is_solved(final_state),
    }
