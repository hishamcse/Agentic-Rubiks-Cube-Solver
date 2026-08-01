// Mirrors backend/cube/facelet.py's MOVE_DEF and _rotate() exactly, so
// animating a move client-side lands on the same integer grid position
// the backend computed.

export const MOVE_DEF = {
  R: { axis: "x", layer: 1, angle: 90 },
  L: { axis: "x", layer: -1, angle: -90 },
  U: { axis: "y", layer: 1, angle: 90 },
  D: { axis: "y", layer: -1, angle: -90 },
  F: { axis: "z", layer: 1, angle: 90 },
  B: { axis: "z", layer: -1, angle: -90 },
};

export function moveAngle(move) {
  const face = move[0];
  const base = MOVE_DEF[face].angle;
  if (move.endsWith("2")) return 180;
  if (move.endsWith("'")) return -base;
  return base;
}

export function moveAxisVector(move) {
  const axis = MOVE_DEF[move[0]].axis;
  return axis === "x" ? [1, 0, 0] : axis === "y" ? [0, 1, 0] : [0, 0, 1];
}

export function moveLayer(move) {
  return MOVE_DEF[move[0]].layer;
}

export function rotatePos([x, y, z], axis, angle) {
  if (axis === "x") {
    if (angle === 90) return [x, -z, y];
    if (angle === -90) return [x, z, -y];
    return [x, -y, -z]; // 180
  }
  if (axis === "y") {
    if (angle === 90) return [z, y, -x];
    if (angle === -90) return [-z, y, x];
    return [-x, y, -z]; // 180
  }
  // z
  if (angle === 90) return [-y, x, z];
  if (angle === -90) return [y, -x, z];
  return [-x, -y, z]; // 180
}

export const FACE_COLORS = {
  U: 0xf2f2f2,
  D: 0xffd500,
  F: 0x00a651,
  B: 0x0051ba,
  R: 0xe3241a,
  L: 0xff6b00,
};

export const PLASTIC = 0x111318;
