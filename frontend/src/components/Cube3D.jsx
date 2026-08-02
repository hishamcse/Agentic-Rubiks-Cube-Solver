import React, { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { moveAngle, moveAxisVector, moveLayer, rotatePos, FACE_COLORS, PLASTIC } from "../lib/cubeMath.js";

const OFFSET = 1.05;
const AXIS_IDX = { x: 0, y: 1, z: 2 };
const STICKER_DIR = { R: [1, 0, 0], L: [-1, 0, 0], U: [0, 1, 0], D: [0, -1, 0], F: [0, 0, 1], B: [0, 0, -1] };

// The 6 static face centers -- the backend's pieces_snapshot only returns
// the 20 moving pieces (corners + edges), since centers never change
// slot. Without these (and a solid core behind them) the cube looks
// hollow through the gaps between cubies.
const CENTER_PIECES = [
  { pos: [1, 0, 0], stickers: { R: "R" } },
  { pos: [-1, 0, 0], stickers: { L: "L" } },
  { pos: [0, 1, 0], stickers: { U: "U" } },
  { pos: [0, -1, 0], stickers: { D: "D" } },
  { pos: [0, 0, 1], stickers: { F: "F" } },
  { pos: [0, 0, -1], stickers: { B: "B" } },
];

function easeInOutQuad(t) {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

function buildPieceMesh(stickers) {
  const geo = new THREE.BoxGeometry(0.92, 0.92, 0.92);
  // BoxGeometry material order: +x, -x, +y, -y, +z, -z
  const order = [
    ["R", [1, 0, 0]],
    ["L", [-1, 0, 0]],
    ["U", [0, 1, 0]],
    ["D", [0, -1, 0]],
    ["F", [0, 0, 1]],
    ["B", [0, 0, -1]],
  ];
  const materials = order.map(([face]) => {
    const hasSticker = stickers && stickers[face];
    const color = hasSticker ? FACE_COLORS[stickers[face]] : PLASTIC;
    return new THREE.MeshStandardMaterial({ color, roughness: 0.35, metalness: 0.05 });
  });
  const mesh = new THREE.Mesh(geo, materials);
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(geo),
    new THREE.LineBasicMaterial({ color: 0x0a0b0d, linewidth: 1 })
  );
  mesh.add(edges);
  return mesh;
}

const Cube3D = forwardRef(function Cube3D({ pieces, onMoveStart }, ref) {
  const containerRef = useRef(null);
  const stateRef = useRef({ scene: null, camera: null, renderer: null, controls: null, pieceEntries: [] });

  useEffect(() => {
    const container = containerRef.current;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x14161b);

    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    camera.position.set(5, 4.5, 6.5);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = 5;
    controls.maxDistance = 14;

    scene.add(new THREE.AmbientLight(0xffffff, 0.65));
    const key = new THREE.DirectionalLight(0xffffff, 0.9);
    key.position.set(6, 8, 4);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x7dd3fc, 0.25);
    fill.position.set(-6, -3, -4);
    scene.add(fill);

    // Solid inner core so gaps between cubies (especially visible at
    // diagonal angles, e.g. across a missing/rotating layer) show dark
    // plastic instead of the hollow scene background.
    const core = new THREE.Mesh(
      new THREE.BoxGeometry(2.05, 2.05, 2.05),
      new THREE.MeshStandardMaterial({ color: PLASTIC, roughness: 0.9 })
    );
    scene.add(core);

    function resize() {
      const w = container.clientWidth;
      const h = container.clientHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    }
    resize();
    window.addEventListener("resize", resize);

    let raf;
    function animate() {
      raf = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    }
    animate();

    stateRef.current = { scene, camera, renderer, controls, pieceEntries: [] };
    rebuild(pieces);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      controls.dispose();
      renderer.dispose();
      container.removeChild(renderer.domElement);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function rebuild(newPieces) {
    const st = stateRef.current;
    for (const entry of st.pieceEntries) st.scene.remove(entry.obj);
    const allPieces = [...(newPieces || []), ...CENTER_PIECES];
    st.pieceEntries = allPieces.map((p) => {
      const obj = buildPieceMesh(p.stickers);
      obj.position.set(p.pos[0] * OFFSET, p.pos[1] * OFFSET, p.pos[2] * OFFSET);
      st.scene.add(obj);
      return { pos: [...p.pos], obj };
    });
  }

  function rotateMove(move, duration = 260) {
    return new Promise((resolve) => {
      const st = stateRef.current;
      const axisArr = moveAxisVector(move);
      const axis = axisArr[0] ? "x" : axisArr[1] ? "y" : "z";
      const angleDeg = moveAngle(move);
      const layer = moveLayer(move);
      const idx = AXIS_IDX[axis];
      const angleRad = THREE.MathUtils.degToRad(angleDeg);
      const axisVec = new THREE.Vector3(...axisArr);

      const selected = st.pieceEntries.filter((e) => e.pos[idx] === layer);
      const pivot = new THREE.Group();
      st.scene.add(pivot);
      for (const e of selected) pivot.attach(e.obj);

      const start = performance.now();
      function step(now) {
        const t = Math.min(1, (now - start) / duration);
        const eased = easeInOutQuad(t);
        pivot.quaternion.setFromAxisAngle(axisVec, angleRad * eased);
        if (t < 1) {
          requestAnimationFrame(step);
        } else {
          // snap to exact final transform to avoid float drift over long solves
          const fullQuat = new THREE.Quaternion().setFromAxisAngle(axisVec, angleRad);
          for (const e of selected) {
            const newPos = rotatePos(e.pos, axis, angleDeg);
            e.obj.quaternion.premultiply(fullQuat);
            pivot.remove(e.obj);
            st.scene.add(e.obj);
            e.obj.position.set(newPos[0] * OFFSET, newPos[1] * OFFSET, newPos[2] * OFFSET);
            e.pos = newPos;
          }
          st.scene.remove(pivot);
          resolve();
        }
      }
      requestAnimationFrame(step);
    });
  }

  useImperativeHandle(ref, () => ({
    async playMove(move, duration) {
      onMoveStart && onMoveStart(move);
      await rotateMove(move, duration);
    },
    async playSequence(moves, duration, onStep) {
      for (let i = 0; i < moves.length; i++) {
        onStep && onStep(i, moves[i]);
        onMoveStart && onMoveStart(moves[i]);
        // eslint-disable-next-line no-await-in-loop
        await rotateMove(moves[i], duration);
      }
    },
    reset(newPieces) {
      rebuild(newPieces);
    },
  }));

  useEffect(() => {
    // whenever the pieces prop changes wholesale (e.g. after a scramble
    // fetched from the server), rebuild the scene from scratch
    if (stateRef.current.scene) rebuild(pieces);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pieces]);

  return <div ref={containerRef} style={{ width: "100%", height: "100%" }} />;
});

export default Cube3D;
