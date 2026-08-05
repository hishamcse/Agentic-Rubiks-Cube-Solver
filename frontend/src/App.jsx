import React, { useEffect, useRef, useState } from "react";
import { SlidersHorizontal, BrainCircuit } from "lucide-react";
import Cube3D from "./components/Cube3D.jsx";
import ControlPanel from "./components/ControlPanel.jsx";
import AgentLog from "./components/AgentLog.jsx";
import { api } from "./lib/api.js";
import "./App.css";

const MODE_TO_TEXT = {
  kociemba: "solve it as fast as possible",
  layer_by_layer: "I want to learn how to solve this step by step",
  cfop_lite: "solve it using cfop",
  thistlethwaite: "solve it using the historical thistlethwaite algorithm",
  korf: "find the optimal shortest solution",
  genetic: "solve it using a genetic algorithm",
  compare: "compare all algorithms and use the best one",
};

export default function App() {
  const cubeRef = useRef(null);
  const [solvedState, setSolvedState] = useState(null);
  const [initialPieces, setInitialPieces] = useState(null);
  const [algorithms, setAlgorithms] = useState([]);
  const [state, setState] = useState(null);
  const [mode, setMode] = useState("kociemba");
  const [busy, setBusy] = useState(false);
  const [events, setEvents] = useState([]);
  const [resultAlgorithm, setResultAlgorithm] = useState(null);
  const [currentMoveIndex, setCurrentMoveIndex] = useState(-1);
  const [totalMoves, setTotalMoves] = useState(0);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState("controls");

  useEffect(() => {
    (async () => {
      try {
        const { state: solved } = await api.solvedState();
        const { pieces } = await api.pieces(solved);
        const { algorithms: algos } = await api.algorithms();
        setSolvedState(solved);
        setState(solved);
        setInitialPieces(pieces);
        setAlgorithms(algos);
      } catch (e) {
        setError(
          "Couldn't reach the backend API at " +
            (import.meta.env.VITE_API_BASE || "http://localhost:8000") +
            ". Is it running? (" + e.message + ")"
        );
      }
    })();
  }, []);

  const solved = state === solvedState;

  async function handleScramble(n) {
    setError(null);
    setBusy(true);
    setEvents([]);
    setResultAlgorithm(null);
    setCurrentMoveIndex(-1);
    setTotalMoves(0);
    try {
      const { state: newState, moves } = await api.scramble(n);
      cubeRef.current.reset(initialPieces); // snap back to solved
      setState(solvedState);
      await cubeRef.current.playSequence(moves, 140);
      setState(newState);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleManualMove(move) {
    setError(null);
    setBusy(true);
    try {
      await cubeRef.current.playMove(move, 220);
      const { state: newState } = await api.applyMove(state, move);
      setState(newState);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function handleReset() {
    setError(null);
    cubeRef.current.reset(initialPieces);
    setState(solvedState);
    setEvents([]);
    setResultAlgorithm(null);
    setCurrentMoveIndex(-1);
    setTotalMoves(0);
  }

  async function handleSolve() {
    setError(null);
    setBusy(true);
    setEvents([]);
    setResultAlgorithm(null);
    setCurrentMoveIndex(-1);
    setTotalMoves(0);
    setActiveTab("agent"); // the whole point of this tab existing
    try {
      const preference = mode === "kociemba" ? null : mode; // let default routing show off too
      const result = await api.solve(state, preference, MODE_TO_TEXT[mode]);
      setEvents(result.events || []);
      setResultAlgorithm(result.algorithm || null);
      const moves = result.moves || [];
      setTotalMoves(moves.length);
      if (moves.length > 0) {
        await cubeRef.current.playSequence(moves, 200, (i) => setCurrentMoveIndex(i));
      }
      setState(solvedState);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">&#9635;</span>
          <div>
            <div className="brand-title">Agentic Rubik&rsquo;s Cube Solver</div>
            <div className="brand-sub">small router LLM &middot; three solving subagents &middot; live 3D playback</div>
          </div>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <main className="layout">
        <div className="cube-stage">
          {initialPieces && <Cube3D ref={cubeRef} pieces={initialPieces} />}
        </div>
        <aside className="sidebar">
          <div className="tab-bar">
            <button
              className={"tab-btn" + (activeTab === "controls" ? " active" : "")}
              onClick={() => setActiveTab("controls")}
            >
              <SlidersHorizontal size={15} strokeWidth={2} />
              Controls
            </button>
            <button
              className={"tab-btn" + (activeTab === "agent" ? " active" : "")}
              onClick={() => setActiveTab("agent")}
            >
              <BrainCircuit size={15} strokeWidth={2} />
              Agent
              {busy && <span className="tab-live-dot" />}
            </button>
          </div>

          <div className="tab-body" hidden={activeTab !== "controls"}>
            <ControlPanel
              mode={mode}
              setMode={setMode}
              busy={busy || !state}
              solved={solved}
              algorithms={algorithms}
              onScramble={handleScramble}
              onManualMove={handleManualMove}
              onSolve={handleSolve}
              onReset={handleReset}
            />
          </div>

          <div className="tab-body tab-body-agent" hidden={activeTab !== "agent"}>
            <AgentLog
              events={events}
              busy={busy}
              algorithm={resultAlgorithm}
              currentMoveIndex={currentMoveIndex}
              totalMoves={totalMoves}
            />
          </div>
        </aside>
      </main>
    </div>
  );
}
