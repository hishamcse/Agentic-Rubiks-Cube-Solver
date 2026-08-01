# Setup & Run Guide — Agentic Rubik's Cube Solver

## Prerequisites

- **Python 3.10+** (uses modern type hints like `int | None`)
- **Node.js 18+** and npm
- (Optional) **Ollama**, only if you want a real LLM doing the routing instead of the rule-based fallback

## 1. Unzip / clone the project

```bash
cd rubiks-agentic-solver
```

You should have `backend/` and `frontend/` side by side.

## 2. Start the backend

```bash
cd backend

# (recommended) isolate dependencies
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

**Run the test suite first** — this also does the one-time table-building work so your first real request isn't slow:

```bash
python3 test_engine.py
```

Expect this to take **1-2 minutes** the first time (it's building and disk-caching move tables and pruning tables for all three solvers). You should see `ALL TESTS PASSED` at the end. If something fails here, stop and check the output before going further.

Now start the API server:

```bash
uvicorn api.server:app --reload --port 8000
```

Leave this running. You should see `Uvicorn running on http://127.0.0.1:8000`. Quick sanity check in a second terminal:

```bash
curl http://localhost:8000/api/solved_state
```

should return `{"state":"UUUUUUUUURRRRRRRRR..."}`.

## 3. Start the frontend

Open a **new** terminal (leave the backend running):

```bash
cd rubiks-agentic-solver/frontend

npm install
cp .env.example .env      # already points at http://localhost:8000
npm run dev
```

Open the URL it prints (typically **http://localhost:5173**).

## 4. Try it

- Click **"Random scramble"** — cube animates a scramble
- Pick a mode on the right (Fast / Learn / CFOP-lite / Compare all three) — click the small `(i)` next to a mode to read what that algorithm actually does
- Click **"Solve with agent"** — watch the agent's reasoning stream into the log panel on the right while the cube solves itself live in 3D
- Try the **move buttons** (U, U', U2, etc.) to manually mess it up instead of random-scrambling
- **"Reset to solved"** snaps it back instantly

## 5. (Optional) give the agent a real small LLM router

By default there's no LLM configured, and the orchestrator uses a rule-based policy to pick a subagent (still fully functional — this is intentional so the project runs out of the box). To wire up a real small model as the router:

```bash
ollama pull llama3.2:3b   # or phi3:mini, or any small tool-capable model
ollama serve
```

The backend picks this up automatically (`agent/llm_client.py` defaults to `http://localhost:11434/v1`). Override via env vars for a different host/model/provider:

```bash
export LLM_BASE_URL=http://localhost:11434/v1
export LLM_MODEL=phi3:mini
export LLM_API_KEY=ollama
```

Restart the backend (`uvicorn` command from step 2) after setting these.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Frontend shows "Couldn't reach the backend API" | Backend isn't running, or wrong port — check `.env`'s `VITE_API_BASE` matches uvicorn's port |
| First solve takes a while then works | Normal — table-building on first use if you skipped `test_engine.py` |
| CORS errors in browser console | Shouldn't happen (server allows all origins), but confirm you're hitting `/api/...` paths |
| Layer-by-layer mode occasionally takes ~10s | Known — it has a timeout/fallback so it won't hang indefinitely; see main README's "Known limitations" |
| `vite: not found` when building/running frontend | Run `npm install` first — `node_modules/` isn't checked into the zip |

## Command cheat sheet

```bash
# Backend (terminal 1)
cd backend && source .venv/bin/activate
uvicorn api.server:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm run dev

# Re-run backend tests any time
cd backend && python3 test_engine.py
```