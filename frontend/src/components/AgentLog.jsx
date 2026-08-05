import React, { useEffect, useMemo, useRef } from "react";
import {
  ShieldCheck, GitBranch, Scale, Cpu, Sparkles, Loader2,
  Zap, GraduationCap, Layers3, CircleDot, ChevronRight,
  History, Target, Dna,
} from "lucide-react";

const PHASES = [
  { key: "validate", label: "Validate", icon: ShieldCheck },
  { key: "route", label: "Route", icon: GitBranch },
  { key: "solve", label: "Solve", icon: Cpu },
  { key: "animate", label: "Finish", icon: Sparkles },
];

const SUBAGENT_META = {
  kociemba: { label: "KOCIEMBA", color: "#7dd3fc", Icon: Zap },
  layer_by_layer: { label: "LAYER-BY-LAYER", color: "#ffb454", Icon: GraduationCap },
  cfop_lite: { label: "CFOP-LITE", color: "#4ade80", Icon: Layers3 },
  thistlethwaite: { label: "THISTLETHWAITE", color: "#a78bfa", Icon: History },
  korf: { label: "KORF", color: "#fb7185", Icon: Target },
  genetic: { label: "GENETIC", color: "#2dd4bf", Icon: Dna },
};

const PHASE_META = {
  validate: { color: "#7dd3fc", Icon: ShieldCheck },
  check_solved: { color: "#7dd3fc", Icon: ShieldCheck },
  route: { color: "#ffb454", Icon: GitBranch },
  compare: { color: "#ffb454", Icon: Scale },
  solve: { color: "#4ade80", Icon: Cpu },
  animate: { color: "#c084fc", Icon: Sparkles },
};

// Pull a trailing "... -- N moves: R2 U ..." move list out of an event's
// text so it can render as individual chips instead of a wall of text.
function splitMoves(event) {
  if (event.moves && event.moves.length) {
    const idx = event.text.indexOf(" moves:");
    const prefix = idx !== -1 ? event.text.slice(0, idx + 7) : event.text;
    return { prefix, moves: event.moves };
  }
  return { prefix: event.text, moves: null };
}

function currentPhaseIndex(events, busy) {
  if (!events.length) return busy ? 0 : -1;
  const last = events[events.length - 1].phase;
  const idx = PHASES.findIndex((p) => p.key === last || (last === "check_solved" && p.key === "validate")
    || (last === "compare" && p.key === "route"));
  return idx === -1 ? PHASES.length - 1 : idx;
}

function ComparisonBars({ comparison }) {
  const entries = Object.entries(comparison);
  const max = Math.max(...entries.map(([, v]) => v.length));
  return (
    <div className="cmp-bars">
      {entries.map(([name, v]) => {
        const meta = SUBAGENT_META[name];
        return (
          <div key={name} className="cmp-row">
            <span className="cmp-label" style={{ color: meta?.color }}>{meta?.label || name}</span>
            <div className="cmp-track">
              <div
                className="cmp-fill"
                style={{ width: `${(v.length / max) * 100}%`, background: meta?.color }}
              />
            </div>
            <span className="cmp-value">{v.length}mv &middot; {v.time_s}s</span>
          </div>
        );
      })}
    </div>
  );
}

function EventCard({ event, index }) {
  const meta = PHASE_META[event.phase] || PHASE_META.solve;
  const Icon = meta.Icon;
  const subMeta = event.subagent && SUBAGENT_META[event.subagent];
  const { prefix, moves } = splitMoves(event);

  return (
    <div className="ev-card" style={{ animationDelay: `${Math.min(index, 12) * 35}ms`, "--accent": meta.color }}>
      <div className="ev-icon" style={{ color: meta.color, borderColor: meta.color }}>
        <Icon size={13} strokeWidth={2.2} />
      </div>
      <div className="ev-body">
        <div className="ev-top">
          {subMeta && (
            <span className="ev-tag" style={{ color: subMeta.color, borderColor: subMeta.color }}>
              <subMeta.Icon size={10} strokeWidth={2.5} />
              {subMeta.label}
            </span>
          )}
          {event.stage && <span className="ev-stage">{event.stage.replaceAll("_", " ")}</span>}
        </div>
        <div className="ev-text">{prefix}</div>
        {moves && (
          <div className="move-chip-row">
            {moves.map((m, i) => (
              <span key={i} className="move-chip">{m}</span>
            ))}
          </div>
        )}
        {event.comparison && <ComparisonBars comparison={event.comparison} />}
      </div>
    </div>
  );
}

export default function AgentLog({ events, busy, algorithm, currentMoveIndex, totalMoves }) {
  const endRef = useRef(null);
  const phaseIdx = useMemo(() => currentPhaseIndex(events, busy), [events, busy]);
  const subMeta = algorithm && SUBAGENT_META[algorithm];
  const progressPct = totalMoves > 0 ? ((currentMoveIndex + 1) / totalMoves) * 100 : 0;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [events, currentMoveIndex]);

  return (
    <div className="agent-panel">
      <div className="stepper">
        {PHASES.map((p, i) => {
          const Icon = p.icon;
          const state = i < phaseIdx ? "done" : i === phaseIdx ? (busy ? "active" : "done") : "pending";
          return (
            <React.Fragment key={p.key}>
              <div className={"step " + state}>
                <div className="step-icon">
                  {state === "active" ? <Loader2 size={13} className="spin" /> : <Icon size={13} strokeWidth={2.2} />}
                </div>
                <span className="step-label">{p.label}</span>
              </div>
              {i < PHASES.length - 1 && <ChevronRight size={13} className={"step-arrow " + (i < phaseIdx ? "done" : "")} />}
            </React.Fragment>
          );
        })}
      </div>

      {subMeta && (
        <div className="algo-banner" style={{ "--accent": subMeta.color }}>
          <subMeta.Icon size={15} strokeWidth={2.2} style={{ color: subMeta.color }} />
          <span>Solving with <strong>{subMeta.label.replace(/-/g, " ").toLowerCase()}</strong></span>
        </div>
      )}

      {totalMoves > 0 && (
        <div className="playback-bar">
          <div className="playback-track">
            <div className="playback-fill" style={{ width: `${progressPct}%` }} />
          </div>
          <span className="playback-count">
            <CircleDot size={11} /> move {Math.min(currentMoveIndex + 1, totalMoves)} / {totalMoves}
          </span>
        </div>
      )}

      <div className="agent-log-body">
        {events.length === 0 && (
          <div className="agent-log-empty">
            <BrainIdle />
            <p>No solve running yet.</p>
            <p className="dim">Hit &ldquo;Solve with agent&rdquo; on the Controls tab to watch it think.</p>
          </div>
        )}
        {events.map((e, i) => (
          <EventCard key={i} event={e} index={i} />
        ))}
        <div ref={endRef} />
      </div>
    </div>
  );
}

function BrainIdle() {
  return (
    <div className="brain-idle">
      <GitBranch size={26} strokeWidth={1.5} />
    </div>
  );
}
