r"""
The main orchestrator agent, implemented as a LangGraph `StateGraph`.

Graph shape:

    START -> validate --(invalid)--> END
                |
             (valid)
                v
          check_solved --(already solved)--> END
                |
           (needs solve)
                v
             route  <---------------------.
          /    |    \      \               |
   kociemba  layer  cfop   compare --------'
      |     _by_layer lite    (re-routes to whichever came out shortest)
       \       |      /
        \      |     /
         v     v    v
             animate
                |
                v
               END

Design notes for readers familiar with LangGraph:
  - `route` is a supervisor-style node: it never solves anything itself,
    only decides (via a structured-output call to a small LLM, or a
    rule-based fallback) which worker node to hand off to. This is the
    same "LLM as router, never solver" boundary described throughout
    this project -- now expressed as an actual graph edge structure
    instead of an if/elif chain.
  - `compare` is a second supervisor-style node: it runs all three
    workers via their shared tools, then re-enters the same conditional
    edge (`_route_to_worker`) that `route` uses, now pointed at whichever
    algorithm came out shortest.
  - Every node is a plain function over a TypedDict state and returns a
    partial update -- no node calls an LLM to decide cube moves; only
    `route` calls an LLM at all, and only to pick a literal from a closed
    set (enforced via a Pydantic schema + `with_structured_output`).
  - State updates are additive for `events` (each node appends to the
    running log), which is exactly what powers the UI's live "agent
    reasoning" panel.
"""
from __future__ import annotations
from typing import Literal, Optional, TypedDict
from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.graph import StateGraph, START, END

import tools as T
from . import llm_client

SolverChoice = Literal["kociemba", "layer_by_layer", "cfop_lite"]
RouteChoice = Literal["kociemba", "layer_by_layer", "cfop_lite", "compare"]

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


def algorithm_catalog() -> list[dict]:
    """Public metadata for the UI's mode selector / info panel."""
    items = [
        {"value": key, "label": v["label"], "blurb": v["blurb"], "summary": v["summary"],
         "self_contained": v["self_contained"]}
        for key, v in SUBAGENTS.items()
    ]
    items.append({"value": "compare", **COMPARE_INFO, "self_contained": None})
    return items


# --------------------------------------------------------------------------
# Graph state
# --------------------------------------------------------------------------

class AgentState(TypedDict, total=False):
    cube_state: str
    preference: Optional[str]
    user_text: Optional[str]

    events: list[dict]

    valid: bool
    validation_errors: list[str]

    choice: Optional[RouteChoice]
    route_reason: Optional[str]

    algorithm: Optional[str]
    moves: list[str]
    stages: list[dict]
    frames: list[dict]
    solved: bool


def _log(state: AgentState, text: str, phase: str, **extra) -> list[dict]:
    return state.get("events", []) + [{"type": "agent_thought", "text": text, "phase": phase, **extra}]


# --------------------------------------------------------------------------
# Router: a small LLM (structured output) with a rule-based fallback
# --------------------------------------------------------------------------

class SubagentChoice(BaseModel):
    """Schema the router LLM must fill in -- constrains it to a closed set
    of literal choices rather than free text, so its output can never be
    anything other than a valid graph edge."""
    subagent: RouteChoice = Field(description="Which solving subagent to dispatch to")
    reason: str = Field(description="One short clause explaining the pick")


_ROUTER_SYSTEM_PROMPT = (
    "You are a router for a Rubik's cube solving agent. You never solve the cube "
    "yourself -- you only pick which specialist subagent should handle the request:\n"
    "- kociemba: fast, near-optimal, the default for 'just solve it'\n"
    "- layer_by_layer: beginner method, best when the user wants to learn/see steps\n"
    "- cfop_lite: speedcubing-style F2L, best when the user mentions CFOP/speedcubing\n"
    "- compare: run all three and use whichever is shortest, when the user wants a "
    "comparison\n"
    "Pick exactly one."
)


def _rule_based_choice(user_text: str | None) -> tuple[RouteChoice, str]:
    text = (user_text or "").lower()
    if any(w in text for w in ("learn", "teach", "beginner", "step by step", "step-by-step", "explain")):
        return "layer_by_layer", "rule-based: request mentions learning/teaching"
    if any(w in text for w in ("compare", "which is best", "fastest vs")):
        return "compare", "rule-based: request asks for a comparison"
    if "cfop" in text or "speedcub" in text:
        return "cfop_lite", "rule-based: request mentions CFOP/speedcubing"
    return "kociemba", "rule-based: default (no LLM configured)"


def _llm_choice(user_text: str | None) -> tuple[RouteChoice, str] | None:
    if not llm_client.is_available():
        return None
    try:
        structured_llm = llm_client.get_llm().with_structured_output(SubagentChoice)
        result: SubagentChoice = structured_llm.invoke([
            SystemMessage(content=_ROUTER_SYSTEM_PROMPT),
            HumanMessage(content=user_text or "Solve the cube."),
        ])
        return result.subagent, f"router LLM decision: {result.reason}"
    except Exception:
        return None


def choose_subagent(preference: str | None, user_text: str | None) -> tuple[RouteChoice, str]:
    """Returns (choice, reason). Exposed standalone so routing logic can be
    unit-tested without running the whole graph."""
    if preference in ("kociemba", "layer_by_layer", "cfop_lite", "compare"):
        return preference, "explicit user preference"  # type: ignore[return-value]
    llm_pick = _llm_choice(user_text)
    if llm_pick:
        return llm_pick
    return _rule_based_choice(user_text)


# --------------------------------------------------------------------------
# Nodes
# --------------------------------------------------------------------------

def validate_node(state: AgentState) -> dict:
    result = T.call_tool("validate_cube", state=state["cube_state"])
    text = (f"Validating cube state -- valid" if result["valid"]
            else "Validating cube state -- INVALID: " + "; ".join(result["errors"]))
    return {
        "valid": result["valid"],
        "validation_errors": result["errors"],
        "events": _log(state, text, "validate", tool="validate_cube"),
    }


def check_solved_node(state: AgentState) -> dict:
    already = T.call_tool("is_solved", state=state["cube_state"])["solved"]
    if not already:
        return {"solved": False}
    return {
        "solved": True,
        "algorithm": None,
        "moves": [],
        "stages": [],
        "frames": [],
        "events": _log(state, "Cube is already solved -- nothing to do.", "check_solved"),
    }


def route_node(state: AgentState) -> dict:
    choice, reason = choose_subagent(state.get("preference"), state.get("user_text"))
    return {
        "choice": choice,
        "route_reason": reason,
        "events": _log(state, f"Choosing a subagent ({reason})...", "route"),
    }


def compare_node(state: AgentState) -> dict:
    events = _log(state, f"Running all three subagents to compare move count and time "
                          f"({COMPARE_INFO['summary']})", "compare", tool="compare_algorithms")
    cmp = T.call_tool("compare_algorithms", state=state["cube_state"])
    best = min(cmp["comparison"], key=lambda k: cmp["comparison"][k]["length"])
    events = events + [{
        "type": "agent_thought",
        "phase": "compare",
        "text": f"Comparison: {cmp['comparison']}. Shortest solution comes from {best} -- using it.",
        "comparison": cmp["comparison"],
    }]
    return {"choice": best, "events": events}


def _solve_with(state: AgentState, choice: SolverChoice) -> dict:
    agent = SUBAGENTS[choice]
    events = _log(state, f"Dispatching to the {agent['label']} ({agent['blurb']}).", "solve", subagent=choice)
    result = T.call_tool(agent["tool"], state=state["cube_state"])
    stages = result.get("stages", [{"name": "solve", "moves": result["moves"]}])
    for st in stages:
        if st["moves"]:
            events = events + [{
                "type": "agent_thought",
                "phase": "solve",
                "text": f"{agent['label']}: stage '{st['name']}' -- {len(st['moves'])} moves: "
                        f"{' '.join(st['moves'])}",
                "stage": st["name"],
                "moves": st["moves"],
                "subagent": choice,
            }]
    events = events + [{
        "type": "agent_thought",
        "phase": "solve",
        "text": f"Solved in {len(result['moves'])} moves. Preparing the step-by-step animation.",
        "subagent": choice,
    }]
    return {"algorithm": choice, "moves": result["moves"], "stages": stages, "events": events}


def kociemba_node(state: AgentState) -> dict:
    return _solve_with(state, "kociemba")


def layer_by_layer_node(state: AgentState) -> dict:
    return _solve_with(state, "layer_by_layer")


def cfop_lite_node(state: AgentState) -> dict:
    return _solve_with(state, "cfop_lite")


def animate_node(state: AgentState) -> dict:
    moves = state["moves"]
    applied = T.call_tool("apply_moves", state=state["cube_state"], moves=moves)
    solved = T.call_tool("is_solved", state=applied["state"])["solved"]
    anim = T.call_tool("moves_to_animation_frames", state=state["cube_state"], moves=moves)
    events = _log(state, "Done -- cube is solved." if solved
                  else "Warning: cube is NOT solved after applying moves.", "animate")
    return {"frames": anim["frames"], "solved": solved, "events": events}


# --------------------------------------------------------------------------
# Conditional edges
# --------------------------------------------------------------------------

def _after_validate(state: AgentState) -> str:
    return "valid" if state["valid"] else "invalid"


def _after_check_solved(state: AgentState) -> str:
    return "already_solved" if state.get("solved") else "needs_solve"


def _route_to_worker(state: AgentState) -> str:
    return state["choice"]


# --------------------------------------------------------------------------
# Graph assembly
# --------------------------------------------------------------------------

def build_graph():
    g = StateGraph(AgentState)

    g.add_node("validate", validate_node)
    g.add_node("check_solved", check_solved_node)
    g.add_node("route", route_node)
    g.add_node("compare", compare_node)
    g.add_node("kociemba", kociemba_node)
    g.add_node("layer_by_layer", layer_by_layer_node)
    g.add_node("cfop_lite", cfop_lite_node)
    g.add_node("animate", animate_node)

    g.add_edge(START, "validate")
    g.add_conditional_edges("validate", _after_validate, {"invalid": END, "valid": "check_solved"})
    g.add_conditional_edges("check_solved", _after_check_solved,
                             {"already_solved": END, "needs_solve": "route"})
    g.add_conditional_edges("route", _route_to_worker, {
        "kociemba": "kociemba", "layer_by_layer": "layer_by_layer",
        "cfop_lite": "cfop_lite", "compare": "compare",
    })
    # compare re-enters the same routing function, now pointed at a
    # concrete solver (its choice is overwritten to the shortest result)
    g.add_conditional_edges("compare", _route_to_worker, {
        "kociemba": "kociemba", "layer_by_layer": "layer_by_layer", "cfop_lite": "cfop_lite",
    })
    g.add_edge("kociemba", "animate")
    g.add_edge("layer_by_layer", "animate")
    g.add_edge("cfop_lite", "animate")
    g.add_edge("animate", END)

    return g.compile()


_compiled_graph = None


def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph()
    return _compiled_graph
