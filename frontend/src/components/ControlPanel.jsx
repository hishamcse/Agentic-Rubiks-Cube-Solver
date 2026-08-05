import React, { useState } from "react";
import {
  Shuffle, RotateCcw, Wand2, Info, Zap, GraduationCap, Layers3, Scale, X,
  History, Target, Dna,
} from "lucide-react";

const FACES = ["U", "D", "L", "R", "F", "B"];
const SUFFIXES = ["", "2", "'"];

const MODE_ICONS = {
  kociemba: Zap,
  layer_by_layer: GraduationCap,
  cfop_lite: Layers3,
  thistlethwaite: History,
  korf: Target,
  genetic: Dna,
  compare: Scale,
};

const MODE_COLORS = {
  kociemba: "#7dd3fc",
  layer_by_layer: "#ffb454",
  cfop_lite: "#4ade80",
  thistlethwaite: "#a78bfa",
  korf: "#fb7185",
  genetic: "#2dd4bf",
  compare: "#c084fc",
};

// Matches lib/cubeMath.js FACE_COLORS -- ties each move-button group's
// accent to that face's actual sticker color on the 3D cube.
const FACE_COLORS = {
  U: "#f2f2f2",
  D: "#ffd500",
  L: "#ff6b00",
  R: "#e3241a",
  F: "#00a651",
  B: "#0051ba",
};

// Used only until the real /api/algorithms metadata loads, so the UI
// never renders empty.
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
        <h2><Shuffle size={13} strokeWidth={2.3} /> Scramble</h2>
        <div className="row">
          <button className="btn" disabled={busy} onClick={() => onScramble(20)}>
            <Shuffle size={14} strokeWidth={2.2} /> Random scramble
          </button>
          <button className="btn btn-ghost" disabled={busy} onClick={onReset}>
            <RotateCcw size={14} strokeWidth={2.2} /> Reset
          </button>
        </div>
        <p className="hint">Or turn faces by hand:</p>
        <div className="move-grid">
          {FACES.map((f) => (
            <div key={f} className="move-group" style={{ "--face-color": FACE_COLORS[f] }}>
              <div className="move-group-head">
                <span className="move-face-badge">{f}</span>
              </div>
              <div className="move-buttons-row">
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
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2><Wand2 size={13} strokeWidth={2.3} /> Solve</h2>
        <div className="mode-list">
          {modes.map((m) => {
            const isExpanded = expanded === m.value;
            const Icon = MODE_ICONS[m.value] || Zap;
            const color = MODE_COLORS[m.value] || "#7dd3fc";
            return (
              <div
                key={m.value}
                className={"mode-option" + (mode === m.value ? " active" : "")}
                style={{ "--accent": color }}
              >
                <label className="mode-option-main">
                  <input
                    type="radio"
                    name="mode"
                    value={m.value}
                    checked={mode === m.value}
                    onChange={() => setMode(m.value)}
                  />
                  <div className="mode-icon" style={{ color }}>
                    <Icon size={16} strokeWidth={2.1} />
                  </div>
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
                      {isExpanded ? <X size={12} /> : <Info size={12} />}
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
          <Wand2 size={15} strokeWidth={2.2} />
          {busy ? "Solving\u2026" : "Solve with agent"}
        </button>
        {solved && <p className="hint solved-hint">Cube is solved.</p>}
      </section>
    </div>
  );
}
