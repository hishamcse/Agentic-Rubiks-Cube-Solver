import React, { useState } from "react";

const FACES = ["U", "D", "L", "R", "F", "B"];
const SUFFIXES = ["", "2", "'"];

// Used only if the backend hasn't responded yet -- overwritten by the
// real /api/algorithms metadata as soon as it loads, so the summaries
// shown always reflect what the backend actually does.
const FALLBACK_MODES = [
  { value: "kociemba", label: "Fast (two-phase)", blurb: "near-optimal, ~20-26 moves" },
  { value: "layer_by_layer", label: "Learn (beginner method)", blurb: "cross \u2192 first layer \u2192 finish" },
  { value: "cfop_lite", label: "CFOP-lite", blurb: "cross \u2192 F2L pairs \u2192 finish" },
  { value: "compare", label: "Compare all three", blurb: "agent picks the shortest" },
];

export default function ControlPanel({
  onScramble,
  onManualMove,
  onSolve,
  onReset,
  mode,
  setMode,
  busy,
  solved,
  algorithms,
}) {
  const [expanded, setExpanded] = useState(null);
  const modes = algorithms && algorithms.length ? algorithms : FALLBACK_MODES;

  return (
    <div className="panel">
      <section>
        <h2>Scramble</h2>
        <div className="row">
          <button className="btn" disabled={busy} onClick={() => onScramble(20)}>
            Random scramble
          </button>
          <button className="btn btn-ghost" disabled={busy} onClick={onReset}>
            Reset to solved
          </button>
        </div>
        <p className="hint">Or turn faces by hand:</p>
        <div className="move-grid">
          {FACES.map((f) => (
            <div key={f} className="move-group">
              <span className="move-face">{f}</span>
              {SUFFIXES.map((s) => (
                <button
                  key={s}
                  className="btn btn-move"
                  disabled={busy}
                  onClick={() => onManualMove(f + s)}
                >
                  {f + s}
                </button>
              ))}
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2>Solve</h2>
        <div className="mode-list">
          {modes.map((m) => {
            const isExpanded = expanded === m.value;
            return (
              <div key={m.value} className={"mode-option" + (mode === m.value ? " active" : "")}>
                <label className="mode-option-main">
                  <input
                    type="radio"
                    name="mode"
                    value={m.value}
                    checked={mode === m.value}
                    onChange={() => setMode(m.value)}
                  />
                  <div className="mode-text">
                    <div className="mode-label">{m.label}</div>
                    <div className="mode-desc">{m.blurb}</div>
                  </div>
                  {m.summary && (
                    <button
                      type="button"
                      className="mode-info-btn"
                      aria-label={isExpanded ? "Hide details" : "Show algorithm details"}
                      onClick={(e) => {
                        e.preventDefault();
                        setExpanded(isExpanded ? null : m.value);
                      }}
                    >
                      {isExpanded ? "\u2212" : "i"}
                    </button>
                  )}
                </label>
                {isExpanded && m.summary && (
                  <div className="mode-summary">
                    {m.summary}
                    {m.self_contained === false && (
                      <div className="mode-summary-flag">
                        Note: part of this algorithm hands off to the two-phase solver
                        to finish (see summary above) -- not fully self-contained.
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        <button className="btn btn-primary" disabled={busy || solved} onClick={onSolve}>
          {busy ? "Solving\u2026" : "Solve with agent"}
        </button>
        {solved && <p className="hint solved-hint">Cube is solved.</p>}
      </section>
    </div>
  );
}
