# Agentic Rubik's Cube Solver

**An AI agent that solves a Rubik's cube by orchestrating three from-scratch solving algorithms — not by asking an LLM to solve it directly.**

A small router LLM (or a rule-based fallback when none is configured) decides *which* solving subagent to dispatch to; the subagents themselves are deterministic search/algorithm code. The cube renders and animates live in 3D as the agent works.

**Author:** ___Syed Jarullah Hisham___ — ___SDE 2 @ IQVIA___

---

## Table of contents

- [Motivation & design philosophy](#motivation--design-philosophy)
- [System architecture](#system-architecture)
- [The cube engine](#the-cube-engine)
- [The three solving subagents](#the-three-solving-subagents)
- [Tool layer](#tool-layer)
- [The orchestrator agent](#the-orchestrator-agent)
- [Request flow, end to end](#request-flow-end-to-end)
- [API reference](#api-reference)
- [Frontend: 3D rendering & animation sync](#frontend-3d-rendering--animation-sync)
- [Project structure](#project-structure)
- [Design decisions & honest tradeoffs](#design-decisions--honest-tradeoffs)
- [Setup & Run Guide](#setup--run-guide)
- [Tech stack](#tech-stack)
- [Possible next steps](#possible-next-steps)

---

## Motivation & design philosophy

Most "AI solves a Rubik's cube" demos either (a) hard-code a solver and bolt an LLM chat wrapper on top for narration, or (b) ask an LLM to output moves directly, which produces unreliable, often-wrong solutions since move sequences require exact combinatorial correctness that language models aren't well suited to.

This project takes a third path, deliberately:

> **The LLM is a router, never a solver.** It only ever decides *which* deterministic subagent to call and narrates what happened. All actual cube-solving is exact, verified, deterministic code.

This keeps the system fast, always-correct, and honest about what "AI" is doing versus what's classical search/algorithms — while still being a genuine multi-agent system: a main orchestrator deciding when to dispatch to which specialist subagent, each of which independently combines a set of shared tools.

```mermaid
flowchart LR
    A["Small router LLM\n(or rule-based fallback)"] -->|picks one| B{Which subagent?}
    B --> C[Kociemba\ntwo-phase]
    B --> D[Layer-by-layer\nbeginner method]
    B --> E[CFOP-lite]
    C & D & E --> F["Deterministic search /\ncoordinate math\n(never an LLM)"]
    F --> G[Verified move sequence]
```

---

## System architecture

```mermaid
flowchart TB
    UI["3D UI (React + Three.js)\nscramble · manual turns · solve · live playback"]
    API["FastAPI server\n(backend/api/server.py)"]
    ORCH["Orchestrator agent\n(backend/agent/orchestrator.py)"]
    LLM["Router LLM client\n(Ollama-compatible, optional)"]
    TOOLS["Tool layer\n(backend/tools.py)\n11 stateless tools"]
    KOC["Kociemba two-phase\nsolver"]
    LBL["Layer-by-layer\nsolver"]
    CFOP["CFOP-lite\nsolver"]
    ENGINE["Cube engine\n(backend/cube/)\nfacelet + cubie models, validator, scrambler"]

    UI <--> API
    API --> ORCH
    ORCH -.optional decision.-> LLM
    ORCH --> TOOLS
    TOOLS --> KOC
    TOOLS --> LBL
    TOOLS --> CFOP
    KOC --> ENGINE
    LBL --> ENGINE
    CFOP --> ENGINE
    LBL -.finishes via.-> KOC
    CFOP -.finishes via.-> KOC
```

Note the two dotted "finishes via" edges — an honest architectural detail explained in [Design decisions](#design-decisions--honest-tradeoffs): the beginner-method and CFOP-lite subagents each do genuine custom search for their signature stages, then hand the remainder off to the two-phase solver rather than using a slow/unreliable custom search for stages that don't add much pedagogical value.

---

## The cube engine

`backend/cube/` is the foundation everything else builds on, and the part most worth trusting completely — so it's built to be self-verifying rather than relying on memorized cube-notation constants (a classic source of subtle bugs).

```mermaid
flowchart LR
    subgraph "cube/facelet.py"
        P["20 physical pieces\nat 3D grid positions\n{-1,0,1}^3"]
        M["Move = real 3D\nrotation matrix\napplied to a layer"]
        FS["54-char facelet string\n(U R F D L B, 9 each)"]
        P --> M --> FS
    end
    subgraph "cube/cubie.py"
        CC["CubieCube\ncorner/edge permutation\n+ orientation"]
    end
    FS -->|derived, not hand-typed| CC
    V["cube/validator.py\nchecks color counts,\norientation parity,\npermutation parity"]
    FS --> V
```

**Why 3D rotation matrices instead of hand-written facelet-index tables:** early in building this, hand-derived index cycles produced a physically impossible state (two opposite-face colors on one corner) — a real bug caught during development. Switching to literal 3D piece rotation makes an impossible state structurally unreachable: every move is a genuine rigid rotation of a subset of pieces, so correctness follows from geometry instead of careful bookkeeping.

Everything downstream (corner/edge facelet-index tables, cubie-level move definitions) is then *derived* from this verified engine rather than transcribed from memory, and cross-checked against it in `test_engine.py`:

- Round trips (facelet ⇄ cubie ⇄ facelet) on hundreds of random scrambles
- Group identities: `R⁴ = identity` for all 6 faces, `move` then `move'` = identity, `move move = move2`
- 300-move-long random walks checked step-by-step against independent move-table computation
- 200 inverse checks (`multiply(c, inverse(c))` solved, both directions)

---

## The three solving subagents

| | Kociemba two-phase | Layer-by-layer | CFOP-lite |
|---|---|---|---|
| **Style** | Optimal-ish algorithmic | Human beginner method | Speedcubing-style |
| **Self-contained?** | ✅ Yes, fully | ⚠️ Cross + first-layer corners only | ⚠️ Cross + F2L only |
| **Typical length** | ~20-26 moves | ~30-45 moves | ~40-55 moves |
| **Typical time** | < 1s | 1-10s | 1-3s |
| **Best for** | "Just solve it" default | Watching a clear stage-by-stage story | Watching genuine F2L pair insertion |

### 1. Kociemba two-phase (`backend/solvers/kociemba/`)

A from-scratch implementation of Herbert Kociemba's two-phase algorithm.

```mermaid
flowchart TB
    S0[Scrambled cube] --> P1
    subgraph P1["Phase 1 — IDA* search, all 18 moves"]
        direction TB
        C1["Coordinates: corner twist,\nedge flip, UD-slice position"]
        C2["Admissible heuristic:\nBFS pruning tables\n(twist⊗slice, flip⊗slice)"]
        C1 --> C2
    end
    P1 -->|"cube reduced into\n⟨U,D,R2,L2,F2,B2⟩ subgroup"| P2
    subgraph P2["Phase 2 — IDA* search, 10 moves"]
        direction TB
        C3["Coordinates: corner perm,\nUD-edge perm, slice-sorted perm"]
        C4["Admissible heuristic:\nBFS pruning tables\n(corner⊗slice, udedge⊗slice)"]
        C3 --> C4
    end
    P2 --> S1[Solved]
```

All move tables and pruning tables are generated once via BFS and cached to disk (`_cache/*.pkl`) — a one-time ~25-30s cost, then near-instant.

### 2. Layer-by-layer (`backend/solvers/layer_by_layer.py`)

Mimics a human beginner: places the cross, then the first-layer corners, each via genuine from-scratch search — full-cube IDA*, guided by an *exact* pattern-database heuristic (built via BFS) for just the pieces that stage cares about, plus the previous stage's own PDB distance folded in so the search doesn't wander off and re-break what's already placed.

```mermaid
flowchart LR
    A[Scrambled] --> B["Stage 1: Cross\n(4 D-layer edges)\ncustom PDB + IDA*"]
    B --> C["Stage 2: First-layer corners\n(4 D-layer corners)\ncustom PDB + IDA*,\nprotects cross"]
    C --> D["Stage 3: Finish\n(F2L + OLL + PLL)\nvia two-phase solver"]
    D --> E[Solved]
```

Each of the two custom stages has a ~6-second time budget with a graceful fallback (finish the rest via the two-phase solver) rather than risking a hang on a hard scramble — see [Design decisions](#design-decisions--honest-tradeoffs).

### 3. CFOP-lite (`backend/solvers/cfop_lite.py`)

Structurally different from layer-by-layer: instead of placing all 4 first-layer corners together and then all 4 second-layer edges together, this solves F2L **one slot at a time**, each slot pairing a corner with its matching edge and inserting them together — the actual defining idea of real F2L.

```mermaid
flowchart LR
    A[Scrambled] --> B["Cross\ncustom PDB + IDA*"]
    B --> C["F2L slot 1\n(FR / DFR pair)"]
    C --> D["F2L slot 2\n(FL / DLF pair)"]
    D --> E["F2L slot 3\n(BL / DBL pair)"]
    E --> F["F2L slot 4\n(BR / DRB pair)"]
    F --> G["Finish: OLL + PLL\nvia two-phase solver"]
    G --> H[Solved]
```

Each F2L-pair pattern database is tiny (corner × edge, one of each = 576 states), so this search is fast and reliable — it doesn't need the fallback path layer-by-layer sometimes does.

---

## Tool layer

`backend/tools.py` wraps the cube engine and all three solvers as small, **stateless** functions — each takes a facelet state string (plus whatever else it needs) and returns a plain dict. This is what makes them safe to expose to an LLM as function-calling tools: no hidden state, trivially testable in isolation.

| Tool | Purpose |
|---|---|
| `scramble_cube` | Random scramble from solved |
| `validate_cube` | Physical-reachability check |
| `apply_moves` | Apply a move sequence |
| `is_solved` | Solved check |
| `optimize_moves` | Cancel/merge redundant same-face moves |
| `solve_kociemba` / `solve_layer_by_layer` / `solve_cfop_lite` | Each subagent's entry point |
| `compare_algorithms` | Run all three, report length + time |
| `moves_to_animation_frames` | Per-move 3D piece snapshots for the UI |
| `get_pieces_snapshot` | Current 3D layout for rendering |

---

## The orchestrator agent

`backend/agent/graph.py` implements the orchestrator as an actual **LangGraph `StateGraph`** — not just a diagram of one. It never computes cube moves itself; every node either routes, dispatches to a subagent's tool, or prepares the animation.

```mermaid
flowchart TD
    START([START]) --> validate
    validate -->|invalid| END1([END])
    validate -->|valid| check_solved
    check_solved -->|already solved| END2([END])
    check_solved -->|needs solve| route_subagents

    route_subagents -->|kociemba_subagent| kociemba_solver
    route_subagents -->|layer_by_layer_subagent| layer_by_layer_solver
    route_subagents -->|cfop_lite_subagent| cfop_lite_solver
    route_subagents -->|compare_solvers| compare

    compare -.re-routes to shortest.-> kociemba
    compare -.-> layer_by_layer
    compare -.-> cfop_lite

    kociemba --> animate
    layer_by_layer --> animate
    cfop_lite --> animate
    animate --> END3([END])
```

This is the real graph — generated straight from the compiled LangGraph object via `graph.get_graph().draw_mermaid()`, not hand-drawn.

**`route`** is a supervisor-style node with a small-LLM decision path and a rule-based fallback, same policy as before but now expressed as a graph node + conditional edge instead of an if/elif chain:

1. **Explicit preference** (from the UI's mode selector) → used directly, no LLM involved.
2. **Router LLM configured & reachable** → `langchain_openai.ChatOpenAI` (pointed at any OpenAI-compatible endpoint, Ollama by default) called with **`.with_structured_output()`** against a small Pydantic schema (`SubagentChoice`, a `Literal["kociemba","layer_by_layer","cfop_lite","compare"]` field) — so the LLM's output is constrained to a closed set of valid graph edges by construction, not parsed from free text.
3. **Neither available** → rule-based keyword policy (`"learn"/"teach"` → `layer_by_layer`, `"compare"` → `compare`, `"cfop"` → `cfop_lite`, else → `kociemba`).

**`compare`** is a second supervisor node: it runs all three subagents' tools, picks whichever produced the shortest solution, and re-enters the *same* conditional-edge function (`_route_to_worker`) that `route` uses — so there's only one place that maps a choice string to a worker node.

Every node returns a partial state update; `events` is accumulated additively across the whole run (each node appends its own log lines), which is exactly what streams into the UI's live "agent reasoning" panel. `backend/agent/orchestrator.py` is now a thin wrapper: it builds the initial state, calls `graph.get_graph().invoke(...)`, and translates the final state back into the same plain-dict shape the API and frontend already expected — so nothing outside `agent/` needed to change for this rewrite.

---

## Request flow, end to end

```mermaid
sequenceDiagram
    participant U as User (browser)
    participant F as Frontend (React)
    participant A as FastAPI (/api/solve)
    participant O as orchestrator.solve()
    participant G as LangGraph (graph.invoke)
    participant T as Tools
    participant S as Chosen solver

    U->>F: click "Solve with agent"
    F->>A: POST /api/solve {state, preference}
    A->>O: orch.solve(state, preference)
    O->>G: graph.invoke(initial_state)
    G->>T: validate_cube(state)  [validate node]
    T-->>G: {valid: true}
    G->>T: is_solved(state)  [check_solved node]
    T-->>G: {solved: false}
    G->>G: route node -- LLM (structured output) or rule-based
    G->>T: solve_<algorithm>(state)  [worker node]
    T->>S: solve(state)
    S-->>T: {moves, stages}
    T-->>G: result
    G->>T: apply_moves + is_solved + moves_to_animation_frames  [animate node]
    T-->>G: frames (one 3D snapshot per move)
    G-->>O: final graph state
    O-->>A: {events, algorithm, moves, stages, frames}
    A-->>F: JSON response
    F->>F: play events into agent log,\nanimate cube through frames
    F-->>U: live 3D solve playback
```

---

## API reference

All endpoints are in `backend/api/server.py`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/solved_state` | The solved facelet string |
| `GET` | `/api/algorithms` | Metadata (label, blurb, full summary) for each algorithm, powering the UI's info panel |
| `POST` | `/api/scramble` | `{n_moves, seed}` → `{state, moves}` |
| `POST` | `/api/validate` | `{state}` → `{valid, errors}` |
| `POST` | `/api/apply_move` | `{state, move}` → `{state}` |
| `GET` | `/api/pieces?state=...` | 3D piece snapshot for rendering |
| `POST` | `/api/solve` | `{state, preference?, user_text?}` → full agent result |

---

## Frontend: 3D rendering & animation sync

The trickiest part of the UI is keeping 50+ move animated solves from drifting out of sync with the backend's authoritative cube state. The fix: **the exact same rotation math lives in both places.**

```mermaid
flowchart LR
    subgraph Backend
        BP["cube/facelet.py\n_rotate(pos, axis, angle)"]
    end
    subgraph Frontend
        FP["lib/cubeMath.js\nrotatePos(pos, axis, angle)"]
    end
    BP -. "identical formulas,\nkept in lockstep" .- FP
```

`Cube3D.jsx` tracks all 26 cubies (20 moving pieces from the backend's `pieces_snapshot`, plus 6 static face centers and a solid inner core added purely for rendering — see below) as individual Three.js objects. For each move: select the pieces in that layer, reparent them into a temporary pivot group, animate the pivot's rotation over ~200-260ms, then **snap to an exactly-computed final transform** (using the same integer rotation formulas as the backend) rather than trusting accumulated floating-point rotation — this is what prevents visible drift over a long solve.

The 6 face centers and the solid core box are frontend-only additions (the backend's piece data only includes the 20 pieces that actually move, since centers never change slot) — without them, gaps between cubies revealed the hollow scene background at certain viewing angles.

---

## Project structure

```
rubiks-agentic-solver/
├── backend/
│   ├── cube/
│   │   ├── facelet.py        # 3D-rotation-based cube model, scrambler
│   │   ├── cubie.py          # corner/edge permutation + orientation
│   │   └── validator.py      # physical-reachability checks
│   ├── solvers/
│   │   ├── kociemba/
│   │   │   ├── coords.py     # coordinate representations
│   │   │   ├── movetables.py # precomputed move tables (cached)
│   │   │   ├── pruning.py    # BFS pruning tables (cached)
│   │   │   └── solver.py     # two-phase IDA* search
│   │   ├── subsetcoords.py   # generic k-permutation + PDB utilities
│   │   ├── layer_by_layer.py
│   │   └── cfop_lite.py
│   ├── agent/
│   │   ├── llm_client.py     # ChatOpenAI (Ollama-compatible) router LLM client
│   │   ├── graph.py           # LangGraph StateGraph: nodes, edges, routing
│   │   └── orchestrator.py    # thin wrapper: invoke() + translate to API shape
│   ├── api/
│   │   └── server.py         # FastAPI endpoints
│   ├── tools.py               # stateless tool layer
│   ├── test_engine.py         # full correctness suite
│   └── requirements.txt
└── frontend/
    └── src/
        ├── components/
        │   ├── Cube3D.jsx     # Three.js scene + move animation
        │   ├── ControlPanel.jsx
        │   └── AgentLog.jsx
        ├── lib/
        │   ├── api.js
        │   └── cubeMath.js    # rotation math mirrored from backend
        └── App.jsx
```

---

## Design decisions & honest tradeoffs

This project is documented the way it was actually built, including the parts that didn't go as first planned:

1. **3D rotation matrices over hand-written facelet tables.** An early attempt at hand-typed move-index cycles produced a physically impossible cube state. Rebuilding on real 3D rotation simulation made that entire bug class structurally unreachable.

2. **Layer-by-layer and CFOP-lite hand off to Kociemba for their final stage(s).** A fully from-scratch search for F2L-and-beyond, protecting all earlier progress, occasionally took 30-100+ seconds or risked hanging on hard scrambles. Rather than ship something slow or flaky, both subagents do genuine custom search for their signature/pedagogically-interesting stages, then call the already-verified two-phase solver to finish — labeled honestly in the returned stage list (e.g. `"second_layer_and_last_layer"`) rather than hidden. CFOP-lite's F2L search is the exception: its per-slot pattern databases are small enough that it never needs to fall back.

3. **A hard per-stage time budget with graceful fallback**, rather than an unbounded search, for layer-by-layer's custom stages — a rare hard scramble degrades to "finish via two-phase solver" instead of hanging the request.

4. **The router LLM is genuinely optional.** The whole system works with zero LLM configured, using a small rule-based policy, specifically so the project is testable immediately without any model setup.

5. **Manual "shuffling" uses move buttons, not click-and-drag on the cube faces** — a deliberate scope cut given the complexity of reliable 3D drag-to-turn interaction, not an oversight.

6. **The orchestrator is a LangGraph `StateGraph`, not a hand-rolled if/elif router.** This was a deliberate rewrite (the routing logic itself didn't need to change) to make the "LLM decides, tools/solvers execute" boundary an explicit, inspectable graph structure — `route` and `compare` are the only nodes that ever make a decision; every other node is a deterministic function over shared state. `agent/orchestrator.py` stayed as a one-function wrapper so nothing outside `agent/` needed to change.

---

## Setup & Run Guide

### Prerequisites

- **Python 3.10+** (uses modern type hints like `int | None`)
- **Node.js 18+** and npm
- (Optional) **Ollama**, only if you want a real LLM doing the routing instead of the rule-based fallback

### 1. Unzip / clone the project

```bash
cd rubiks-agentic-solver
```

You should have `backend/` and `frontend/` side by side.

### 2. Start the backend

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

### 3. Start the frontend

Open a **new** terminal (leave the backend running):

```bash
cd rubiks-agentic-solver/frontend

npm install
cp .env.example .env      # already points at http://localhost:8000
npm run dev
```

Open the URL it prints (typically **http://localhost:5173**).

### 4. Try it

- Click **"Random scramble"** — cube animates a scramble
- Pick a mode on the right (Fast / Learn / CFOP-lite / Compare all three) — click the small `(i)` next to a mode to read what that algorithm actually does
- Click **"Solve with agent"** — watch the agent's reasoning stream into the log panel on the right while the cube solves itself live in 3D
- Try the **move buttons** (U, U', U2, etc.) to manually mess it up instead of random-scrambling
- **"Reset to solved"** snaps it back instantly

### 5. (Optional) give the agent a real small LLM router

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

### Troubleshooting

| Symptom | Likely cause |
|---|---|
| Frontend shows "Couldn't reach the backend API" | Backend isn't running, or wrong port — check `.env`'s `VITE_API_BASE` matches uvicorn's port |
| First solve takes a while then works | Normal — table-building on first use if you skipped `test_engine.py` |
| CORS errors in browser console | Shouldn't happen (server allows all origins), but confirm you're hitting `/api/...` paths |
| Layer-by-layer mode occasionally takes ~10s | Known — it has a timeout/fallback so it won't hang indefinitely; see main README's "Known limitations" |
| `vite: not found` when building/running frontend | Run `npm install` first — `node_modules/` isn't checked into the zip |

### Command cheat sheet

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

---

## Tech stack

| Layer | Technology |
|---|---|
| Cube engine & solvers | Python 3.10+, pure standard library (no external cube libraries) |
| Agent orchestration | **LangGraph** (`StateGraph`) |
| Router LLM (optional) | **LangChain** (`langchain_openai.ChatOpenAI`) against any OpenAI-compatible endpoint — tested against Ollama |
| API | FastAPI + Uvicorn |
| Frontend | React 18 + Vite |
| 3D rendering | Three.js (raw, via `OrbitControls`) |
| Styling | Hand-written CSS, Space Grotesk + JetBrains Mono |

---

## Possible next steps

- Build a genuine from-scratch F2L search for layer-by-layer, reusing the pair-PDB technique that already works well in CFOP-lite, removing its dependency on the Kociemba fallback
- A genuine from-scratch last-layer (OLL/PLL) search or classic case-based 2-look algorithm table, so *no* subagent needs to call another to finish
- Real click-and-drag face turning in the 3D view
- Streaming (SSE/WebSocket) agent events instead of a single batched response, for very long solves
- Add a LangGraph checkpointer (e.g. `MemorySaver`, or a persistent store) if this ever grows into a multi-turn conversational agent rather than one-shot solves — the graph is already structured to make that a small addition, not a rewrite
- Turn each subagent node into a small `create_react_agent` sub-graph over its own tool subset, if per-subagent LLM reasoning (beyond routing) is ever wanted