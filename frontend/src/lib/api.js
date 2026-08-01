const BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

async function post(path, body) {
  const res = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${path} failed: ${text}`);
  }
  return res.json();
}

async function get(path) {
  const res = await fetch(BASE + path);
  if (!res.ok) throw new Error(`${path} failed: ${res.statusText}`);
  return res.json();
}

export const api = {
  solvedState: () => get("/api/solved_state"),
  algorithms: () => get("/api/algorithms"),
  scramble: (n_moves = 20, seed = null) => post("/api/scramble", { n_moves, seed }),
  validate: (state) => post("/api/validate", { state }),
  applyMove: (state, move) => post("/api/apply_move", { state, move }),
  pieces: (state) => get("/api/pieces?state=" + encodeURIComponent(state)),
  solve: (state, preference, user_text) => post("/api/solve", { state, preference, user_text }),
};
