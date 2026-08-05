"""
The agent's toolbox. Every tool is a small, stateless, pure function:
it takes a facelet state string (plus whatever else it needs) and
returns a plain dict. The orchestrator agent is responsible for holding
"the current cube state" across a sequence of tool calls -- the tools
themselves don't remember anything, which keeps them trivially testable
and safe to expose to an LLM via function calling.

TOOLS maps tool name -> {description, parameters (JSON schema), fn}.
"""
from __future__ import annotations
from cube import facelet as fl
from cube import validator as val
from solvers.kociemba import solver as kociemba_solver
from solvers import layer_by_layer
from solvers import cfop_lite
from solvers.thistlethwaite import solver as thistlethwaite_solver
from solvers.korf import solver as korf_solver
from solvers.genetic import solver as genetic_solver


def _scramble_cube(n_moves: int = 20, seed: int | None = None) -> dict:
    state, moves = fl.scramble(n_moves, seed=seed)
    return {"state": state, "moves": moves}


def _validate_cube(state: str) -> dict:
    return val.validate(state)


def _apply_moves(state: str, moves) -> dict:
    if isinstance(moves, str):
        moves = moves.split()
    return {"state": fl.apply_moves(state, moves)}


def _is_solved(state: str) -> dict:
    return {"solved": fl.is_solved(state)}


def _optimize_moves(moves: list[str]) -> dict:
    return {"moves": fl.optimize_moves(moves)}


def _solve_kociemba(state: str) -> dict:
    moves = kociemba_solver.solve(state)
    return {"moves": moves, "length": len(moves), "algorithm": "kociemba_two_phase"}


def _solve_layer_by_layer(state: str) -> dict:
    result = layer_by_layer.solve(state)
    result["algorithm"] = "layer_by_layer"
    result["length"] = len(result["moves"])
    return result


def _solve_cfop_lite(state: str) -> dict:
    result = cfop_lite.solve(state)
    result["algorithm"] = "cfop_lite"
    result["length"] = len(result["moves"])
    return result


def _solve_thistlethwaite(state: str) -> dict:
    result = thistlethwaite_solver.solve(state)
    result["algorithm"] = "thistlethwaite"
    result["length"] = len(result["moves"])
    return result


def _solve_korf(state: str) -> dict:
    result = korf_solver.solve(state)
    result["algorithm"] = "korf"
    result["length"] = len(result["moves"])
    return result


def _solve_genetic(state: str) -> dict:
    result = genetic_solver.solve(state)
    result["algorithm"] = "genetic"
    result["length"] = len(result["moves"])
    return result


def _moves_to_animation_frames(state: str, moves) -> dict:
    """Turn a move list into a list of {move, pieces} snapshots -- one per
    move, for the 3D UI to animate through."""
    if isinstance(moves, str):
        moves = moves.split()
    frames = []
    cur = state
    for m in moves:
        cur = fl.apply_move(cur, m)
        frames.append({"move": m, "pieces": fl.pieces_snapshot(cur)})
    return {"frames": frames}


def _get_pieces_snapshot(state: str) -> dict:
    return {"pieces": fl.pieces_snapshot(state)}


def _compare_algorithms(state: str) -> dict:
    """Run every solver on the same scramble and report move counts and
    timings, so the agent (or the user) can compare strategies."""
    import time
    results = {}
    for name, fn in (("kociemba", _solve_kociemba),
                      ("layer_by_layer", _solve_layer_by_layer),
                      ("cfop_lite", _solve_cfop_lite),
                      ("thistlethwaite", _solve_thistlethwaite),
                      ("korf", _solve_korf),
                      ("genetic", _solve_genetic)):
        t0 = time.time()
        r = fn(state)
        results[name] = {"length": r["length"], "time_s": round(time.time() - t0, 3)}
    return {"comparison": results}


TOOLS = {
    "scramble_cube": {
        "description": "Generate a random scramble from the solved state.",
        "parameters": {
            "type": "object",
            "properties": {
                "n_moves": {"type": "integer", "description": "Number of scramble moves", "default": 20},
                "seed": {"type": "integer", "description": "Optional RNG seed for reproducibility"},
            },
        },
        "fn": _scramble_cube,
    },
    "validate_cube": {
        "description": "Check whether a facelet cube state is physically reachable "
                        "(correct sticker counts, orientation/permutation parity).",
        "parameters": {
            "type": "object",
            "properties": {"state": {"type": "string", "description": "54-char facelet state"}},
            "required": ["state"],
        },
        "fn": _validate_cube,
    },
    "apply_moves": {
        "description": "Apply a sequence of moves to a cube state and return the resulting state.",
        "parameters": {
            "type": "object",
            "properties": {
                "state": {"type": "string"},
                "moves": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["state", "moves"],
        },
        "fn": _apply_moves,
    },
    "is_solved": {
        "description": "Check whether a cube state is solved.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _is_solved,
    },
    "optimize_moves": {
        "description": "Cancel/merge redundant consecutive same-face moves in a move list.",
        "parameters": {
            "type": "object",
            "properties": {"moves": {"type": "array", "items": {"type": "string"}}},
            "required": ["moves"],
        },
        "fn": _optimize_moves,
    },
    "solve_kociemba": {
        "description": "Solve a cube with the from-scratch two-phase (Kociemba-style) algorithm. "
                        "Fast, near-optimal move count (~20-26 moves). Best default choice.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _solve_kociemba,
    },
    "solve_layer_by_layer": {
        "description": "Solve a cube with the beginner layer-by-layer method (cross, then first-layer "
                        "corners, then a finish). More moves than Kociemba, but its stage structure "
                        "is the clearest to narrate/animate step by step for a human learning the cube.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _solve_layer_by_layer,
    },
    "solve_cfop_lite": {
        "description": "Solve a cube with a CFOP-lite method: cross, then F2L one corner+edge pair "
                        "at a time (four slots), then a finish. A speedcubing-style middle ground "
                        "between the beginner method and the optimal two-phase solver.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _solve_cfop_lite,
    },
    "solve_thistlethwaite": {
        "description": "Solve a cube with Thistlethwaite's nested-subgroup reduction algorithm -- "
                        "the historical predecessor to Kociemba's. More moves than Kociemba "
                        "(~35-45 vs ~20-26), included for comparison and its historical value.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _solve_thistlethwaite,
    },
    "solve_korf": {
        "description": "Solve a cube with Korf's optimal IDA* algorithm -- guarantees the "
                        "mathematically shortest possible solution when it completes within its "
                        "time budget, at the cost of being much slower and more variable than "
                        "every other solver here; can fall back to a near-optimal (not guaranteed "
                        "shortest) answer on hard scrambles.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _solve_korf,
    },
    "solve_genetic": {
        "description": "Solve a cube with a genetic/evolutionary algorithm -- no search tree at "
                        "all, a population of move sequences evolved against Kociemba's own "
                        "phase goals as fitness. The slowest and least predictable solver here; "
                        "included as a genuinely different kind of algorithm to compare against "
                        "the search-based ones, not as a fast option.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _solve_genetic,
    },
    "compare_algorithms": {
        "description": "Run all three solving algorithms on the same cube state and report move "
                        "count + time for each, to help decide/explain which one to use.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _compare_algorithms,
    },
    "moves_to_animation_frames": {
        "description": "Expand a move list into a per-move sequence of 3D piece snapshots for "
                        "animating the solve in the UI.",
        "parameters": {
            "type": "object",
            "properties": {
                "state": {"type": "string"},
                "moves": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["state", "moves"],
        },
        "fn": _moves_to_animation_frames,
    },
    "get_pieces_snapshot": {
        "description": "Get the current 3D piece layout (position + sticker colors) for rendering.",
        "parameters": {"type": "object", "properties": {"state": {"type": "string"}}, "required": ["state"]},
        "fn": _get_pieces_snapshot,
    },
}


def call_tool(name: str, **kwargs) -> dict:
    if name not in TOOLS:
        raise ValueError(f"unknown tool: {name}")
    return TOOLS[name]["fn"](**kwargs)


def tool_schemas() -> list[dict]:
    """OpenAI/Ollama-style function-calling tool schemas."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            },
        }
        for name, spec in TOOLS.items()
    ]
