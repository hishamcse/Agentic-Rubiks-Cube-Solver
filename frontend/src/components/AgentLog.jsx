import React, { useEffect, useRef } from "react";

const SUBAGENT_TAGS = {
  kociemba: { label: "KOCIEMBA", color: "#7dd3fc" },
  layer_by_layer: { label: "LAYER-BY-LAYER", color: "#ffb454" },
  cfop_lite: { label: "CFOP-LITE", color: "#4ade80" },
};

export default function AgentLog({ events, currentMoveIndex, totalMoves }) {
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [events, currentMoveIndex]);

  return (
    <div className="agent-log">
      <div className="agent-log-header">
        <span className="dot" />
        <span>agent reasoning</span>
        {totalMoves > 0 && (
          <span className="agent-log-progress">
            move {Math.min(currentMoveIndex + 1, totalMoves)} / {totalMoves}
          </span>
        )}
      </div>
      <div className="agent-log-body">
        {events.length === 0 && <div className="agent-log-empty">Waiting for a solve request&hellip;</div>}
        {events.map((e, i) => {
          const tag = e.subagent && SUBAGENT_TAGS[e.subagent];
          return (
            <div key={i} className="agent-log-line">
              <span className="agent-log-caret">{">"}</span>
              {tag && (
                <span className="agent-log-tag" style={{ color: tag.color, borderColor: tag.color }}>
                  {tag.label}
                </span>
              )}
              <span>{e.text}</span>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>
    </div>
  );
}
