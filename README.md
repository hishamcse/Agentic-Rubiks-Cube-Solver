# Agentic Rubik's Cube Solver

An agent that solves a Rubik's cube using a small router LLM (or a
rule-based fallback -- it works with no LLM configured at all) to pick
between three from-scratch solving subagents, with a live 3D playback UI.

```
backend/     Python: cube engine, three solvers, tool layer, agent, API
frontend/    React + Three.js: 3D cube, controls, live agent reasoning log
```

## Quick start

### 1. Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install fastapi uvicorn pydantic

python3 test_engine.py     # optional: verifies the cube engine + solvers
                            # (first run also builds/caches the solver
                            # lookup tables -- ~1-2 minutes, one-time cost)

uvicorn api.server:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env       # points at http://localhost:8000 by default
npm run dev
```

Open the printed localhost URL. Click "Random scramble", then pick a
solving mode and hit "Solve with agent" -- you'll see the agent's
reasoning stream in on the right while the cube animates the solution
live in 3D.

### 3. (Optional) give the agent a real small LLM router

By default there's no LLM configured, and the orchestrator uses a
rule-based policy to pick a subagent (still fully functional -- this is
intentional so the project runs out of the box). To wire up a real small
model as the router:

```bash
ollama pull llama3.2:3b   # or phi3:mini, or any small tool-capable model
ollama serve
```

The backend will pick this up automatically (`agent/llm_client.py`
defaults to `http://localhost:11434/v1`). Override via `LLM_BASE_URL` /
`LLM_MODEL` / `LLM_API_KEY` env vars for a different host or provider.

## How it fits together

- **Cube engine** (`backend/cube/`) -- a robust 3D-rotation-based cube
  simulation (facelet + cubie level), a validator, and a scrambler.
- **Three solving subagents** (`backend/solvers/`):
  - `kociemba/` -- from-scratch two-phase algorithm (coordinates, move
    tables, BFS pruning tables, IDA*). Fast, ~20-26 moves.
  - `layer_by_layer.py` -- genuine search-based cross + first-layer
    corners, then a fast finish. Clearest for step-by-step teaching.
  - `cfop_lite.py` -- cross + F2L solved one corner-edge pair at a time
    (the actual defining idea of F2L), then a fast finish.
- **Tool layer** (`backend/tools.py`) -- stateless functions wrapping all
  of the above, each with a name/description/JSON-schema, so an LLM can
  call them via function calling.
- **Orchestrator agent** (`backend/agent/orchestrator.py`) -- routes to a
  subagent (LLM decision if configured, else rule-based), narrates each
  step, and returns per-move 3D animation frames.
- **API** (`backend/api/server.py`) -- FastAPI endpoints the frontend
  calls; see its docstring for the full list.
- **Frontend** (`frontend/src/`) -- `Cube3D.jsx` renders and animates 26
  individual cubie meshes using the *exact same* rotation math as the
  backend (`lib/cubeMath.js` mirrors `cube/facelet.py`), so playback never
  drifts out of sync even over 50+ move solves.

## Known limitations / honest notes

- Manual "shuffling" is done via move buttons (U, U', U2, ...) rather
  than dragging cube faces directly in 3D -- a deliberate scope cut, not
  an oversight.
- The layer-by-layer subagent's search occasionally hits a hard scramble
  where its stage-2 search is slow; it has a ~6s-per-stage timeout and
  falls back gracefully to finishing with the two-phase solver rather
  than hanging, so first-layer corners are sometimes solved
  algorithmically rather than via the from-scratch search. CFOP-lite
  doesn't have this problem (its per-slot search spaces are much
  smaller) and is the more reliable "watch it work stage by stage" demo.
- First run builds and disk-caches all lookup tables (`_cache/*.pkl`
  under each solver's folder) -- expect ~1-2 minutes the very first time
  any solver is used; near-instant after that.
