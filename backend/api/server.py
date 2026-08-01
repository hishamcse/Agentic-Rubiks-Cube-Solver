"""
FastAPI server for the agentic Rubik's cube solver.

Endpoints:
  GET  /api/solved_state              -> the solved facelet string
  POST /api/scramble                  -> {state, moves}
  POST /api/validate                  -> {valid, errors}
  POST /api/apply_move                -> {state}
  GET  /api/pieces?state=...          -> {pieces}  (3D snapshot for the UI)
  POST /api/solve                     -> full agent result (events, moves,
                                          stages, frames) -- the frontend
                                          animates through `frames` locally.

Run with:  uvicorn api.server:app --reload --port 8000
"""
from __future__ import annotations
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import tools as T
from cube import facelet as fl
from agent import orchestrator as orch

app = FastAPI(title="Agentic Rubik's Cube Solver API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ScrambleRequest(BaseModel):
    n_moves: int = 20
    seed: int | None = None


class StateRequest(BaseModel):
    state: str


class ApplyMoveRequest(BaseModel):
    state: str
    move: str


class SolveRequest(BaseModel):
    state: str
    preference: str | None = None  # "kociemba" | "layer_by_layer" | "cfop_lite" | "compare" | None
    user_text: str | None = None


@app.get("/api/solved_state")
def solved_state():
    return {"state": fl.SOLVED}


@app.get("/api/algorithms")
def algorithms():
    return {"algorithms": orch.algorithm_catalog()}


@app.post("/api/scramble")
def scramble(req: ScrambleRequest):
    return T.call_tool("scramble_cube", n_moves=req.n_moves, seed=req.seed)


@app.post("/api/validate")
def validate(req: StateRequest):
    return T.call_tool("validate_cube", state=req.state)


@app.post("/api/apply_move")
def apply_move(req: ApplyMoveRequest):
    if len(req.state) != 54:
        raise HTTPException(400, "state must be a 54-character facelet string")
    return T.call_tool("apply_moves", state=req.state, moves=[req.move])


@app.get("/api/pieces")
def pieces(state: str):
    return T.call_tool("get_pieces_snapshot", state=state)


@app.post("/api/solve")
def solve(req: SolveRequest):
    if len(req.state) != 54:
        raise HTTPException(400, "state must be a 54-character facelet string")
    result = orch.solve(req.state, preference=req.preference, user_text=req.user_text)
    if "error" in result:
        raise HTTPException(400, result["error"] + ": " + "; ".join(result.get("details", [])))
    return result
