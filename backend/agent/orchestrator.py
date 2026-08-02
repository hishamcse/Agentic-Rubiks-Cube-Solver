"""
Public entry point for the orchestrator agent. The actual orchestration
logic now lives in `agent/graph.py` as a LangGraph `StateGraph` -- this
module just invokes the compiled graph and translates its final state
into the same plain-dict contract the API/frontend already expect, so
nothing outside `agent/` needed to change.
"""
from __future__ import annotations
from . import graph as G

# Re-exported for backward compatibility (used by api/server.py and by
# anything that inspected these directly before the LangGraph rewrite).
SUBAGENTS = G.SUBAGENTS
COMPARE_INFO = G.COMPARE_INFO
algorithm_catalog = G.algorithm_catalog
choose_subagent = G.choose_subagent


def solve(state: str, preference: str | None = None, user_text: str | None = None) -> dict:
    initial: G.AgentState = {
        "cube_state": state,
        "preference": preference,
        "user_text": user_text,
        "events": [],
    }
    final = G.get_graph().invoke(initial)

    if not final.get("valid", True):
        return {
            "events": final["events"],
            "error": "invalid cube state",
            "details": final.get("validation_errors", []),
        }

    return {
        "events": final["events"],
        "algorithm": final.get("algorithm"),
        "moves": final.get("moves", []),
        "stages": final.get("stages", []),
        "frames": final.get("frames", []),
        "solved": final.get("solved", False),
    }
