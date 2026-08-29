<h2 align="center"><img width="60" height="60" alt="image" src="https://github.com/user-attachments/assets/ac5178ba-06eb-4d96-a800-197b2540d8b0" /> <img width="50" height="50" alt="image" src="https://github.com/user-attachments/assets/d0770c35-7bb6-423c-995f-d01c5951093e" /> <img width="60" height="60" alt="image" src="https://github.com/user-attachments/assets/2bedc7a7-151f-49dc-abd3-c551015f9522" />
<div>Agentic Rubik's Cube Solver</div></h2>
 
**An AI agent that solves a Rubik's cube by orchestrating six subagents implementing 6 from-scratch solving algorithms — not by asking an LLM to solve it directly.**
 
A small router LLM (or a rule-based fallback when none is configured) decides *which* solving subagent to dispatch to, via a real LangGraph `StateGraph`; the subagents themselves are deterministic search, group-theory reduction, or evolutionary code. The cube renders and animates live in 3D as the agent works.

https://github.com/user-attachments/assets/9798f868-c7d8-4b16-8d73-34e55fc6133a


---

## Table of contents

- [Motivation & design philosophy](#motivation--design-philosophy)
- [System architecture](#system-architecture)
- [The cube engine](#the-cube-engine)
- [The six solving subagents](#the-six-solving-subagents)
- [The modularized subagent registry](#the-modularized-subagent-registry)
- [Tool layer](#tool-layer)
- [The orchestrator agent (LangGraph)](#the-orchestrator-agent-langgraph)
- [Request flow, end to end](#request-flow-end-to-end)
- [API reference](#api-reference)
- [Frontend](#frontend)
- [Project structure](#project-structure)
- [Design decisions & honest tradeoffs](#design-decisions--honest-tradeoffs)
- [Setup & Run Guide](#setup--run-guide)
- [Tech stack](#tech-stack)
- [Possible next steps](#possible-next-steps)

---

## Motivation & design philosophy
 
Most "AI solves a Rubik's cube" demos either (a) hard-code a solver and bolt an LLM chat wrapper on top for narration, or (b) ask an LLM to output moves directly, which produces unreliable, often-wrong solutions since move sequences require exact combinatorial correctness that language models aren't well suited to.
 
This project takes a third path, deliberately:
 
> **The LLM is a router, never a solver. It only ever decides *which* deterministic subagent to call and narrates what happened. All actual cube-solving is exact, verified, deterministic (or evolutionary-but-verified) code.**
 
This keeps the system fast, always-correct, and honest about what "AI" is doing versus what's classical search/group theory/evolutionary computation — while still being a genuine multi-agent system: a main orchestrator, built as an actual LangGraph graph, deciding when to dispatch to which specialist subagent.
 
```mermaid
flowchart LR
    A["Small router LLM\n(structured output, or\nrule-based fallback)"] -->|picks one| B{Which subagent?}
    B --> C[Kociemba\ntwo-phase]
    B --> D[Thistlethwaite]
    B --> E[Korf optimal]
    B --> F[Layer-by-layer]
    B --> G[CFOP-lite]
    B --> H[Genetic\nalgorithm]
    C & D & E & F & G & H --> I["Deterministic search / group\ntheory / evolutionary code\n(never an LLM)"]
    I --> J[Verified move sequence]
```
 
---
 
## System architecture
 
```mermaid
flowchart TB
    UI["3D UI (React + Three.js)\nscramble . manual turns . solve . live playback"]
    API["FastAPI server\n(backend/api/server.py)"]
    ORCH["orchestrator.solve()\n(thin wrapper around the graph)"]
    GRAPH["LangGraph StateGraph\n(backend/agent/graph.py)"]
    REG["Subagent registry\n(backend/agent/subagents/)\n6 metadata records"]
    LLM["Router LLM client\n(LangChain ChatOpenAI,\nOllama-compatible, optional)"]
    TOOLS["Tool layer\n(backend/tools.py)\n14 stateless tools"]
    ENGINE["Cube engine\n(backend/cube/)\nfacelet + cubie models, validator, scrambler"]
 
    UI <--> API
    API --> ORCH
    ORCH --> GRAPH
    GRAPH -->|builds nodes/edges from| REG
    GRAPH -.optional decision.-> LLM
    GRAPH --> TOOLS
    TOOLS --> ENGINE
```
 
The registry is what makes this genuinely extensible: `graph.py` never hard-codes "kociemba" or "korf" anywhere — it loops over `agent.subagents.SUBAGENTS` and builds one graph node + one routing edge per entry. Adding subagent #7 means writing its solver, adding one tool entry, adding one metadata file, and registering it — zero edits to the graph itself.
 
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
 
Everything downstream is then *derived* from this verified engine and cross-checked against it in `test_engine.py`: round trips on hundreds of random scrambles, group identities (`R^4 = identity`, `move` then `move'` = identity, etc.), 300-move-long random walks checked step-by-step, and 200 inverse checks.
 
---
 
## The six solving subagents
 
| | Style | Self-contained? | Typical length | Typical time |
|---|---|---|---|---|
| **Kociemba two-phase** | Optimal-ish algorithmic | Yes | ~20-26 moves | < 1s |
| **Thistlethwaite** | Historical nested-subgroup reduction | Last phase reuses Kociemba's | ~25-29 moves | < 1s (after one-time table build) |
| **Korf optimal** | Provably shortest (pattern-DB IDA*) | Falls back to Kociemba on hard scrambles | Optimal when it completes; else ~20-26 | Seconds if optimal <=~12-13 moves; often exceeds budget on realistic 20-move scrambles |
| **Layer-by-layer** | Human beginner method | Finish hands off to Kociemba | ~30-45 moves | 1-35s (search-budget dependent) |
| **CFOP-lite** | Speedcubing-style F2L pairs | Finish hands off to Kociemba | ~40-55 moves | 1-5s |
| **Genetic algorithm** | Evolutionary, no search tree | Falls back to Kociemba if a stage can't converge | ~40-45 moves | 3-25s |
 
### 1. Kociemba two-phase (`backend/solvers/kociemba/`)
 
A from-scratch implementation of Herbert Kociemba's two-phase algorithm.
 
```mermaid
flowchart TB
    S0[Scrambled cube] --> P1
    subgraph P1["Phase 1 - IDA*, all 18 moves"]
        direction TB
        C1["Coordinates: corner twist,\nedge flip, UD-slice position"]
        C2["Admissible heuristic:\nBFS pruning tables\n(twist x slice, flip x slice)"]
        C1 --> C2
    end
    P1 -->|"cube reduced into\nU,D,R2,L2,F2,B2 subgroup"| P2
    subgraph P2["Phase 2 - IDA*, 10 moves"]
        direction TB
        C3["Coordinates: corner perm,\nUD-edge perm, slice-sorted perm"]
        C4["Admissible heuristic:\nBFS pruning tables\n(corner x slice, udedge x slice)"]
        C3 --> C4
    end
    P2 --> S1[Solved]
```
 
All move tables and pruning tables are generated once via BFS and cached to disk — a one-time ~25-30s cost, then near-instant. Every other subagent below reuses pieces of this one rather than reinventing them.
 
### 2. Thistlethwaite (`backend/solvers/thistlethwaite/`)
 
The historical predecessor to Kociemba's algorithm — the group-theory reduction method Kociemba's own two-phase approach later improved on by merging its middle two phases into one.
 
```mermaid
flowchart LR
    A[Scrambled] --> B["Phase 1: orient all edges\ncustom IDA*, all 18 moves"]
    B --> C["Phase 2: orient corners +\nconfine slice edges\ncustom IDA*, restricted\nto the resulting 14-move\nsubgroup"]
    C --> D["Phase 3: finish\ncalls Kociemba's own\nphase-2 search directly"]
    D --> E[Solved]
```
 
Phase 3 needs no new code at all: after phases 1-2, the cube sits in exactly the same subgroup H = U,D,R2,L2,F2,B2 that Kociemba's own phase 1 reduces to — so this subagent calls Kociemba's phase-2 search function directly. Real, documented code reuse between subagents, not a shortcut.
 
### 3. Korf optimal (`backend/solvers/korf/`)
 
Richard Korf's 1997 approach: IDA* over **all 18 moves with no subgroup reduction at all**, guided by the max of three exact pattern databases — so whatever it returns is a shortest possible solution, not just a good one.
 
```mermaid
flowchart TB
    A[Scrambled cube] --> B["IDA*, all 18 moves,\ncanonical move-order pruning"]
    B --> C{"heuristic = max of:"}
    C --> D["Full 8-corner PDB\n88,179,840 states"]
    C --> E["6-edge PDB A\n42,577,920 states"]
    C --> F["6-edge PDB B\n42,577,920 states"]
    D & E & F --> G{Completes within\ntime budget?}
    G -->|yes| H["Provably shortest\nsolution"]
    G -->|no| I["Falls back to\nKociemba, near-optimal,\nnot guaranteed shortest"]
```
 
**The engineering story worth telling here:** the first working version used three smaller 4-edge groups (reusing PDBs already built for other subagents) to keep build time down. It worked, but tested far too weak a heuristic for realistic scrambles. Rebuilding Korf's actual classical 6-edge split required solving a real performance problem: naively BFS-ing a 42.5-million-state pattern database in pure Python would take tens of minutes to hours. The fix was recognizing that a tracked piece's (slot, orientation) transition under a move depends only on *that piece's own* current state, not on any other piece — which means the entire BFS can be expressed as small per-move lookup tables applied with **fully vectorized numpy operations** across the whole state space at once, instead of simulating a full cube per state. That took each 6-edge table from an impractical build time down to about 2 minutes (~1.8GB peak RAM), and the full 8-corner table (88M states) builds similarly fast by reusing two small tables Kociemba's solver already computed (corner permutation and orientation evolve independently of each other, so their combination is pure arithmetic, not simulation).
 
**Measured honestly:** this reliably solves scrambles needing an optimal solution of up to ~12-13 moves in a few seconds. Realistic 20-move scrambles consistently exceed the default time budget in this pure-Python implementation and fall back to Kociemba's near-optimal answer instead (labeled `fallback_two_phase_solver_not_optimal` when that happens). A genuine, correct, verified-against-literature optimal solver (its corner PDB's max distance came out to exactly 11, matching published values) — just one whose hit rate on everyday scrambles is lower than the others here. Kept as-is per a deliberate decision not to invest further engineering time into raw search speed here.
 
### 4. Layer-by-layer (`backend/solvers/layer_by_layer.py`)
 
Mimics a human beginner: places the cross, then the first-layer corners, each via genuine from-scratch search — full-cube IDA*, guided by an *exact* pattern-database heuristic (built via BFS) for just the pieces that stage cares about, plus the previous stage's own PDB distance folded in so the search doesn't wander off and re-break what's already placed.
 
```mermaid
flowchart LR
    A[Scrambled] --> B["Stage 1: Cross\ncustom PDB + IDA*"]
    B --> C["Stage 2: First-layer corners\ncustom PDB + IDA*,\nprotects cross"]
    C --> D["Stage 3: Finish\nF2L + OLL + PLL\nvia Kociemba"]
    D --> E[Solved]
```
 
Each custom stage has a time budget with a graceful fallback (finish the rest via Kociemba) rather than risking a hang on a hard scramble.
 
### 5. CFOP-lite (`backend/solvers/cfop_lite.py`)
 
Structurally different from layer-by-layer: instead of placing all 4 first-layer corners together and then all 4 second-layer edges together, this solves F2L **one slot at a time**, each slot pairing a corner with its matching edge and inserting them together — the actual defining idea of real F2L.
 
```mermaid
flowchart LR
    A[Scrambled] --> B["Cross\ncustom PDB + IDA*"]
    B --> C["F2L slot 1"] --> D["F2L slot 2"] --> E["F2L slot 3"] --> F["F2L slot 4"]
    F --> G["Finish: OLL + PLL\nvia Kociemba"]
    G --> H[Solved]
```
 
Each F2L-pair pattern database is tiny (one corner x one edge = 576 states), so this search is fast and reliable — it doesn't need the fallback path layer-by-layer sometimes does.
 
### 6. Genetic algorithm (`backend/solvers/genetic/`)
 
No search tree drives the overall solve — a population of move sequences is evolved generation by generation toward Thistlethwaite's phase boundaries, then fully solved.
 
```mermaid
flowchart TB
    A[Scrambled] --> B["Stage 1 population:\nevolve toward\nall edges oriented"]
    B --> C["Stage 2 population:\nevolve toward\ncorners oriented +\nslice confined"]
    C --> D["Stage 3 population:\nevolve toward\nfully solved"]
    D --> E[Solved]
 
    subgraph EachGen["Each generation, each stage"]
        F[Score population] --> G["Elitism + immigrants\n+ crossover + macro-mutation"]
        F -.individual close to goal.-> H["Polish: bounded IDA* using\nREAL admissible heuristics from\nThistlethwaite / Kociemba's tables"]
        H -.found exact finish.-> I[Return immediately]
    end
```
 
**This subagent's version history is kept in its own code comments and UI summary, deliberately, because the debugging process is the interesting part:**
 
- **v1** used Kociemba's own admissible search heuristic as fitness. It measurably got stuck oscillating between undoing its own last move — traced by watching a greedy-descent test cycle `U`, `U'`, `U`, `U'` forever, because that heuristic has large flat plateaus that starve evolutionary/greedy gradient even though it's excellent for IDA* pruning.
- **v2** switched to a smoother Hamming-style piece-mismatch fitness and added a bounded local-search "polish" step for individuals that got close, turning it into a proper memetic algorithm. Still usually failed to converge — traced this time to polish's own internal search using that same crude mismatch count as *its* heuristic, so it wasn't reliably finding exact finishes even from genuinely close starting points.
- **v3 (current)** fixed that: polish now uses the actual admissible pattern-database heuristics already built and proven fast for Thistlethwaite and Kociemba elsewhere in this project, instead of a crude proxy. Evolution handles broad exploration (the genuinely "genetic" part); proven exact search closes out each stage.
That change took measured convergence from 0/6 scrambles to **10/10**, averaging ~40-45 moves. Notably more than any search-based subagent here, but far better than the 150+ moves published "naive" genetic cube solvers report — and it's the one subagent whose solving process looks nothing like a search tree if you're watching it live.
 
---
 
## The modularized subagent registry
 
Originally, all subagent metadata (label, blurb, honest summary, which tool it calls) lived inline inside `graph.py`, which got harder to navigate as subagents were added. It's now `backend/agent/subagents/`:
 
```mermaid
flowchart TB
    BASE["base.py\nSubagent dataclass\nkey, tool, label, blurb,\nsummary, self_contained"]
    K["kociemba.py"] --> BASE
    T["thistlethwaite.py"] --> BASE
    KO["korf.py"] --> BASE
    L["layer_by_layer.py"] --> BASE
    C["cfop_lite.py"] --> BASE
    G["genetic.py"] --> BASE
    INIT["__init__.py\nSUBAGENTS registry\nalgorithm_catalog()"]
    K & T & KO & L & C & G --> INIT
    INIT --> GRAPH["graph.py builds one node +\none routing edge per entry"]
    INIT --> API["api/server.py's /api/algorithms\nexposes this to the UI"]
```
 
Adding subagent #7: write its solver under `backend/solvers/`, add a `solve_<name>` tool in `tools.py`, add a new `<name>.py` file here following the existing pattern, add it to the list in `__init__.py`. `graph.py` picks it up automatically — no edits needed there.
 
---
 
## Tool layer
 
`backend/tools.py` wraps the cube engine and all six solvers as small, **stateless** functions — each takes a facelet state string (plus whatever else it needs) and returns a plain dict. This is what makes them safe to expose to an LLM as function-calling tools: no hidden state, trivially testable in isolation.
 
| Tool | Purpose |
|---|---|
| `scramble_cube` | Random scramble from solved |
| `validate_cube` | Physical-reachability check |
| `apply_moves` | Apply a move sequence |
| `is_solved` | Solved check |
| `optimize_moves` | Cancel/merge redundant same-face moves |
| `solve_kociemba` / `solve_thistlethwaite` / `solve_korf` / `solve_layer_by_layer` / `solve_cfop_lite` / `solve_genetic` | Each subagent's entry point |
| `compare_algorithms` | Run all six, report length + time |
| `moves_to_animation_frames` | Per-move 3D piece snapshots for the UI |
| `get_pieces_snapshot` | Current 3D layout for rendering |
 
---
 
## The orchestrator agent (LangGraph)
 
`backend/agent/graph.py` implements the orchestrator as an actual **LangGraph `StateGraph`**. It never computes cube moves itself; every node either routes, dispatches to a subagent's tool, or prepares the animation.
 
```mermaid
flowchart TD
    START([START]) --> validate
    validate -->|invalid| END1([END])
    validate -->|valid| check_solved
    check_solved -->|already solved| END2([END])
    check_solved -->|needs solve| route
 
    route -->|per SUBAGENTS registry| kociemba
    route --> thistlethwaite
    route --> korf
    route --> layer_by_layer
    route --> cfop_lite
    route --> genetic
    route -->|compare| compare
 
    compare -.re-routes to shortest.-> kociemba
    compare -.-> thistlethwaite
    compare -.-> korf
    compare -.-> layer_by_layer
    compare -.-> cfop_lite
    compare -.-> genetic
 
    kociemba --> animate
    thistlethwaite --> animate
    korf --> animate
    layer_by_layer --> animate
    cfop_lite --> animate
    genetic --> animate
    animate --> END3([END])
```
 
This is a faithful rendering of the actual compiled graph structure (generated via `graph.get_graph().draw_mermaid()` during development, not hand-drawn) — every subagent node and edge is built by looping over the registry, not hard-coded.
 
**`route`** is a supervisor-style node with a small-LLM decision path and a rule-based fallback:
 
1. **Explicit preference** (from the UI's mode selector) -> used directly, no LLM involved.
2. **Router LLM configured & reachable** -> `langchain_openai.ChatOpenAI` (pointed at any OpenAI-compatible endpoint, Ollama by default) called with **`.with_structured_output()`** against a Pydantic schema (`SubagentChoice`, a `Literal[...]` field built dynamically from whatever's registered) — so the LLM's output is constrained to a closed set of valid graph edges by construction, not parsed from free text.
3. **Neither available** -> rule-based keyword policy (`"learn"/"teach"` -> layer-by-layer, `"compare"` -> compare, `"cfop"` -> CFOP-lite, `"thistlethwaite"/"historical"` -> Thistlethwaite, `"optimal"/"shortest"/"korf"` -> Korf, `"genetic"/"evolve"` -> genetic, else -> Kociemba).
**`compare`** is a second supervisor node: it runs every registered subagent's tool, picks whichever produced the shortest solution, and re-enters the *same* conditional-edge function (`_route_to_worker`) that `route` uses — so there's only one place that maps a choice string to a worker node.
 
Every node returns a partial state update; `events` is accumulated additively across the whole run (each node appends its own log lines), which is exactly what streams into the UI's live "agent reasoning" panel. `backend/agent/orchestrator.py` is a thin wrapper: it builds the initial state, calls `graph.get_graph().invoke(...)`, and translates the final state back into the plain-dict shape the API and frontend expect.
 
---
 
## Request flow, end to end
 
```mermaid
sequenceDiagram
    participant U as User (browser)
    participant F as Frontend (React)
    participant A as FastAPI (/api/solve)
    participant O as orchestrator.solve()
    participant Gr as LangGraph (graph.invoke)
    participant T as Tools
    participant S as Chosen solver
 
    U->>F: click "Solve with agent"
    F->>A: POST /api/solve state, preference
    A->>O: orch.solve(state, preference)
    O->>Gr: graph.invoke(initial_state)
    Gr->>T: validate_cube(state)  [validate node]
    T-->>Gr: valid true
    Gr->>T: is_solved(state)  [check_solved node]
    T-->>Gr: solved false
    Gr->>Gr: route node -- LLM structured output, or rule-based
    Gr->>T: solve_algorithm(state)  [worker node, generic per registry]
    T->>S: solve(state)
    S-->>T: moves, stages
    T-->>Gr: result
    Gr->>T: apply_moves + is_solved + moves_to_animation_frames  [animate node]
    T-->>Gr: frames, one 3D snapshot per move
    Gr-->>O: final graph state
    O-->>A: events, algorithm, moves, stages, frames
    A-->>F: JSON response
    F->>F: play events into agent log, animate cube through frames
    F-->>U: live 3D solve playback
```
 
---
 
## API reference
 
All endpoints are in `backend/api/server.py`.
 
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/solved_state` | The solved facelet string |
| `GET` | `/api/algorithms` | Metadata (label, blurb, full summary) for all 6 subagents + compare, powering the UI's info panel |
| `POST` | `/api/scramble` | `{n_moves, seed}` -> `{state, moves}` |
| `POST` | `/api/validate` | `{state}` -> `{valid, errors}` |
| `POST` | `/api/apply_move` | `{state, move}` -> `{state}` |
| `GET` | `/api/pieces?state=...` | 3D piece snapshot for rendering |
| `POST` | `/api/solve` | `{state, preference?, user_text?}` -> full agent result |
 
---
 
## Frontend
 
`frontend/src/` is React + Vite + raw Three.js.
 
**Layout:** a tab bar (Controls / Agent) rather than one long stacked panel — the live agent-reasoning view used to compete for screen space with the scramble/solve controls, so it's now its own tab with a pulsing live-indicator dot while a solve is running.
 
**Controls tab (`ControlPanel.jsx`):** scramble/reset buttons, a 6x3 manual move-button grid (each face group accented with that face's actual sticker color, tying the controls visually to the cube), and a mode list with one card per registered algorithm — icon, blurb, and an expandable info panel showing the same honest summary text the backend serves from `agent/subagents/`, so the UI can never drift out of sync with what the code actually does.
 
**Agent tab (`AgentLog.jsx`):** a 4-step stepper (Validate -> Route -> Solve -> Finish) with live icons; an algorithm banner colored per subagent; a playback progress bar synced to the actual move index; each log entry as an icon-tagged card rather than a plain text line; move sequences rendered as individual chips instead of one long string; and, in compare mode, an actual bar-chart visualization of move count + time per algorithm.
 
**3D rendering & animation sync (`Cube3D.jsx`):** the trickiest part of the UI is keeping 50+ move animated solves from drifting out of sync with the backend's authoritative cube state. The fix: **the exact same rotation math lives in both places** (`cube/facelet.py`'s `_rotate()` and `lib/cubeMath.js`'s `rotatePos()`, kept in lockstep). For each move: select the pieces in that layer, reparent them into a temporary pivot group, animate the pivot's rotation over ~200-260ms, then snap to an *exactly computed* final transform (same integer rotation formulas as the backend) rather than trusting accumulated floating-point rotation — this is what prevents visible drift over a long solve. The 20 moving pieces come from the backend's `pieces_snapshot`; 6 static face centers and a solid inner core box are added purely on the frontend (centers never change slot, so the backend doesn't track them, but without them the cube looked hollow through gaps between cubies at certain angles).
 
---
 
## Project structure
 
```
rubiks-agentic-solver/
+-- backend/
|   +-- cube/
|   |   +-- facelet.py          # 3D-rotation-based cube model, scrambler
|   |   +-- cubie.py            # corner/edge permutation + orientation
|   |   +-- validator.py        # physical-reachability checks
|   +-- solvers/
|   |   +-- kociemba/
|   |   |   +-- coords.py       # coordinate representations
|   |   |   +-- movetables.py   # precomputed move tables (cached)
|   |   |   +-- pruning.py      # BFS pruning tables (cached)
|   |   |   +-- solver.py       # two-phase IDA* search
|   |   +-- thistlethwaite/
|   |   |   +-- pruning.py      # flip-only + twist/slice-in-G1 tables
|   |   |   +-- solver.py       # 3-phase reduction, phase 3 = Kociemba's
|   |   +-- korf/
|   |   |   +-- pruning.py      # full corner PDB (numpy-vectorized)
|   |   |   +-- vecpdb.py       # vectorized 6-edge PDB builder
|   |   |   +-- solver.py       # optimal IDA*, canonical move order
|   |   +-- genetic/
|   |   |   +-- solver.py       # memetic algorithm (evolution + guided polish)
|   |   +-- subsetcoords.py     # generic k-permutation + PDB utilities
|   |   +-- layer_by_layer.py
|   |   +-- cfop_lite.py
|   +-- agent/
|   |   +-- subagents/
|   |   |   +-- base.py         # Subagent metadata dataclass
|   |   |   +-- kociemba.py, thistlethwaite.py, korf.py,
|   |   |   |   layer_by_layer.py, cfop_lite.py, genetic.py
|   |   |   +-- __init__.py     # SUBAGENTS registry, algorithm_catalog()
|   |   +-- llm_client.py       # ChatOpenAI (Ollama-compatible) router LLM
|   |   +-- graph.py            # LangGraph StateGraph, built from the registry
|   |   +-- orchestrator.py     # thin wrapper: invoke() + translate to API shape
|   +-- api/
|   |   +-- server.py           # FastAPI endpoints
|   +-- tools.py                 # stateless tool layer
|   +-- test_engine.py           # full correctness suite
|   +-- requirements.txt
+-- frontend/
    +-- src/
        +-- components/
        |   +-- Cube3D.jsx       # Three.js scene + move animation
        |   +-- ControlPanel.jsx # scramble/manual moves/mode selector
        |   +-- AgentLog.jsx     # live agent reasoning timeline
        +-- lib/
        |   +-- api.js
        |   +-- cubeMath.js      # rotation math mirrored from backend
        +-- App.jsx
```
 
---
 
## Design decisions & honest tradeoffs
 
This project is documented the way it was actually built, including the parts that didn't go as first planned:
 
1. **3D rotation matrices over hand-written facelet tables.** An early attempt at hand-typed move-index cycles produced a physically impossible cube state. Rebuilding on real 3D rotation simulation made that entire bug class structurally unreachable.
2. **Layer-by-layer and CFOP-lite hand off to Kociemba for their final stage(s).** A fully from-scratch search for F2L-and-beyond, protecting all earlier progress, occasionally took 30-100+ seconds or risked hanging on hard scrambles. Both subagents do genuine custom search for their signature stages, then call the already-verified two-phase solver to finish — labeled honestly in the returned stage list rather than hidden. CFOP-lite's F2L search is the exception: its per-slot pattern databases are small enough that it never needs to fall back.
3. **Thistlethwaite's phase 3 calls Kociemba's phase 2 directly**, rather than implementing the classical algorithm's further G2->G3->G4 split. Both target the exact same subgroup, so this is real code reuse, not a shortcut — and it's why Thistlethwaite here produces noticeably fewer moves in practice than the historical algorithm's own reported averages.
4. **Korf's optimal solver required rebuilding once.** The first working version used a weaker (3x4-edge-group) heuristic to keep pattern-database build time low; it worked, but was too slow to be useful on realistic scrambles. Rebuilding to Korf's actual classical 6-edge split required a genuinely vectorized numpy BFS (a tracked piece's transition depends only on its own state, which is what makes vectorizing possible) to keep build time to ~2 minutes per table instead of tens of minutes to hours. Even after that, realistic 20-move scrambles still often exceed the time budget in pure Python — a real, disclosed limitation, not glossed over, and a deliberate decision not to invest further engineering time into raw search speed for this subagent.
5. **The genetic algorithm went through three real redesigns**, each traced to a specific, verifiable bug rather than just "try different hyperparameters": v1's fitness function had gradient-starving plateaus (caught by watching it oscillate `U`/`U'` forever); v2's local-search polish step used the same weak heuristic as its fitness function; v3 fixed that by having polish borrow the *actual* admissible heuristics already proven fast for Thistlethwaite and Kociemba. That took measured convergence from 0/6 to 10/10 scrambles.
6. **The orchestrator is a LangGraph `StateGraph`, not a hand-rolled if/elif router**, and subagent metadata lives in a small registry package (`agent/subagents/`) rather than inline in the graph file — both deliberate rewrites (behavior didn't need to change) to make the "LLM decides, tools/solvers execute" boundary an explicit, inspectable, and extensible structure.
7. **A hard per-stage time budget with graceful fallback**, rather than an unbounded search, for every subagent whose custom search can occasionally run long (layer-by-layer, Korf, genetic) — a rare hard scramble degrades to "finish via two-phase solver" instead of hanging the request.
8. **The router LLM is genuinely optional.** The whole system works with zero LLM configured, using a small rule-based policy, specifically so the project is testable immediately without any model setup.
9. **Manual "shuffling" uses move buttons, not click-and-drag on the cube faces** — a deliberate scope cut given the complexity of reliable 3D drag-to-turn interaction, not an oversight.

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
| Cube engine & solvers | Python 3.10+, standard library + numpy (for Korf's vectorized pattern databases) |
| Agent orchestration | **LangGraph** (`StateGraph`) |
| Router LLM (optional) | **LangChain** (`langchain_openai.ChatOpenAI`) against any OpenAI-compatible endpoint — tested against Ollama |
| API | FastAPI + Uvicorn |
| Frontend | React 18 + Vite |
| 3D rendering | Three.js (raw, via `OrbitControls`) |
| Icons | lucide-react |
| Styling | Hand-written CSS, Space Grotesk + JetBrains Mono |
 
---
 
## Possible next steps
 
- Speed up Korf's raw per-node search performance (the pattern databases are already correct and reasonably fast to build; the remaining bottleneck is pure-Python IDA* throughput on deep searches) so it reliably completes on realistic 20-move scrambles instead of usually falling back
- A genuine from-scratch last-layer (OLL/PLL) search or classic case-based 2-look algorithm table, so layer-by-layer/CFOP-lite don't need Kociemba to finish
- Real click-and-drag face turning in the 3D view
- Streaming (SSE/WebSocket) agent events instead of a single batched response, for very long solves
- A LangGraph checkpointer (e.g. `MemorySaver`) if this ever grows into a multi-turn conversational agent rather than one-shot solves
- Roux or Petrus as further subagents (block-building methods, structurally distinct from every current subagent) if more variety is wanted

---

## Other Related Works

- https://github.com/hishamcse/agentarium-multi-framework-agents
- https://github.com/hishamcse/Evolvarium-Advanced-Agentic-AI-Systems
- https://github.com/hishamcse/LinkGenius-AI
- https://github.com/hishamcse/Nexus-Agentic-OS
- https://github.com/hishamcse/hexarena-othello-llm-DRL-agent-arena

---

<div align="center">

**Built by [Syed Jarullah Hisham](https://github.com/hishamcse)** <br/>
SDE 2 @ IQVIA · BE (.NET & Agentic AI)

<br/>

*If this helped you understand agent systems, consider starring ⭐*

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:2b6cb0,50:1a2a4a,100:0a0d12&height=100&section=footer" width="100%"/>

</div>
