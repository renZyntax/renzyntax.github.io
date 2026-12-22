// Funciones puras para el cuerpo de mi avatar en /workspace/: de lo que hace en un momento
// (room-avatar.js) al lugar y el giro de cada parte del modelo y de su taza. Las medidas
// van en metros; los ángulos, en grados; y los giros, en cuaterniones [x, y, z, w].
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const DEG_TO_RAD = Math.PI / 180;
export const UP = [0, 1, 0];

// Dónde queda el centro de la taza en la mano, desde la muñeca y con la mano sobre las
// teclas. La mano toma el asa, que así queda tapada.
const GRIP = [0.003, -0.078, -0.09];
// La mano al agarrar la taza y al llevarla a la boca. Con -90 de roll, la palma mira a
// la izquierda; con más yaw, pasa delante de la taza y mira hacia él.
const GRASP = { yaw: -20, pitch: 0, roll: -90 };
const SIP = { yaw: 60, pitch: 30, roll: -90 };
// Hacia dónde apunta el codo en cada una.
const GRASP_ELBOW = [0, -1, 0];
const SIP_ELBOW = [0.8, -0.5, -0.4];

// La boca, desde el cuello y con la cabeza quieta.
const MOUTH = [0, 0.03, -0.12];
const MAX_TILT = 30;

export const add = (a, b) => a.map((value, i) => value + b[i]);
export const subtract = (a, b) => a.map((value, i) => value - b[i]);
export const scale = (a, factor) => a.map((value) => value * factor);
export const mix = (a, b, share) => a.map((value, i) => value + (b[i] - value) * share);
const dot = (a, b) => a.reduce((sum, value, i) => sum + value * b[i], 0);
export const normalize = (a) => scale(a, 1 / Math.hypot(...a));
export const distance = (a, b) => Math.hypot(...subtract(a, b));

function cross([ax, ay, az], [bx, by, bz]) {
  return [ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx];
}

/** El giro que resulta de hacer `first` y después `second`. */
export function combine(second, first) {
  const [ax, ay, az, aw] = second;
  const [bx, by, bz, bw] = first;
  return [
    aw * bx + ax * bw + ay * bz - az * by,
    aw * by - ax * bz + ay * bw + az * bx,
    aw * bz + ax * by - ay * bx + az * bw,
    aw * bw - ax * bx - ay * by - az * bz,
  ];
}

/** Gira un punto alrededor del origen. */
export function rotate(turn, point) {
  const axis = turn.slice(0, 3);
  const twist = scale(cross(axis, point), 2);
  return add(point, add(scale(twist, turn[3]), cross(axis, twist)));
}

export function turnAround(axis, degrees) {
  const half = (degrees * DEG_TO_RAD) / 2;
  return [...scale(axis, Math.sin(half)), Math.cos(half)];
}

/** Giro de una mano o de la cabeza: primero roll (z), después pitch (x) y al final yaw (y). */
function turnFromAngles({ yaw, pitch, roll = 0 }) {
  return combine(
    turnAround(UP, yaw),
    combine(turnAround([1, 0, 0], pitch), turnAround([0, 0, 1], roll)),
  );
}

/** El giro más corto que lleva una dirección a otra. */
export function turnBetween(from, to) {
  return normalize([...cross(from, to), 1 + dot(from, to)]);
}

function mixAngles(a, b, share) {
  const between = (key) => a[key] + (b[key] - a[key]) * share;
  return { yaw: between("yaw"), pitch: between("pitch"), roll: between("roll") };
}

/** Un punto de una curva de Bézier: sale hacia `leave` y llega desde `arrive`. */
function curvePoint(start, leave, arrive, end, share) {
  const a = mix(start, leave, share);
  const b = mix(leave, arrive, share);
  const c = mix(arrive, end, share);
  return mix(mix(a, b, share), mix(b, c, share), share);
}

/**
 * Dobla un brazo para que su muñeca llegue a `goal`, con el codo hacia `elbowSide`.
 * Los dos huesos conservan su largo: si la meta está muy lejos, el brazo se estira
 * hacia ella y no llega.
 */
export function solveArm({ shoulder, elbow, wrist }, goal, elbowSide) {
  const upper = distance(shoulder, elbow);
  const fore = distance(elbow, wrist);
  const reach = subtract(goal, shoulder);
  const span = Math.min(Math.hypot(...reach), upper + fore);
  const direction = normalize(reach);

  // El codo está en la recta del hombro a la meta y se sale de ella hacia su lado.
  const along = (upper ** 2 + span ** 2 - fore ** 2) / (2 * span);
  const out = Math.sqrt(Math.max(upper ** 2 - along ** 2, 0));
  const side = normalize(
    subtract(elbowSide, scale(direction, dot(elbowSide, direction))),
  );
  const bent = add(shoulder, add(scale(direction, along), scale(side, out)));
  const reached = add(shoulder, scale(direction, span));

  const boneTurn = (from, to, newFrom, newTo) =>
    turnBetween(
      normalize(subtract(to, from)),
      normalize(subtract(newTo, newFrom)),
    );
  return {
    elbow: bent,
    wrist: reached,
    upperTurn: boneTurn(shoulder, elbow, shoulder, bent),
    foreTurn: boneTurn(elbow, wrist, bent, reached),
  };
}

/** Lugar y giro de la taza: de la mesa (`carry` 0) a la boca (`carry` 1). */
function placeMug({ joints, mug }, { head, carry, tilt }, headTurn) {
  const mouth = add(joints.head, rotate(headTurn, MOUTH));
  const toFace = rotate(turnAround(UP, head.yaw), [0, 0, 1]);
  const tiltTurn = turnAround(cross(UP, toFace), MAX_TILT * tilt);
  // Al inclinarse, la taza gira sobre el borde que toca la boca.
  const rim = add(scale(UP, mug.height), scale(toFace, mug.radius));
  const atMouth = subtract(mouth, rotate(tiltTurn, rim));

  const position = curvePoint(
    mug.base,
    add(mug.base, [0, 0.2, 0]),
    add(atMouth, add(scale(toFace, -0.14), [0, -0.05, 0])),
    atMouth,
    carry,
  );
  const yaw = (SIP.yaw - GRASP.yaw) * carry;
  return {
    position,
    turn: combine(tiltTurn, turnAround(UP, yaw)),
    tiltTurn,
  };
}

/** Lugar y giro de la mano que sostiene la taza: va pegada a ella. */
function holdMug({ mug }, { position, tiltTurn }, carry) {
  const turn = combine(tiltTurn, turnFromAngles(mixAngles(GRASP, SIP, carry)));
  const middle = add(position, rotate(tiltTurn, scale(UP, mug.height / 2)));
  return { wrist: subtract(middle, rotate(turn, GRIP)), turn };
}

/** La mano que teclea: sube los dedos y se corre entre las teclas. */
function typingHand(wrist, { lift, shift }) {
  return {
    wrist: add(wrist, [shift, 0, 0]),
    turn: turnFromAngles({ yaw: 0, pitch: lift }),
  };
}

/** La mano derecha: en las teclas, camino a la taza o con ella. */
function placeRightHand({ joints, mug }, pose, mugPlace) {
  const { reach, carry, rightTap } = pose;
  const typing = typingHand(joints.right_hand, rightTap);
  if (reach === 0) return typing;

  const holding = holdMug({ mug }, mugPlace, carry);
  if (reach === 1) return holding;
  const angles = mixAngles({ yaw: 0, pitch: rightTap.lift, roll: 0 }, GRASP, reach);
  return {
    wrist: curvePoint(
      typing.wrist,
      add(typing.wrist, [0.1, 0.12, 0.14]),
      add(holding.wrist, [0, 0.02, 0.18]),
      holding.wrist,
      reach,
    ),
    turn: turnFromAngles(angles),
  };
}

function armParts(name, joints, { wrist, turn }, elbowSide) {
  const shoulder = joints[`${name}_arm`];
  const rest = {
    shoulder,
    elbow: joints[`${name}_forearm`],
    wrist: joints[`${name}_hand`],
  };
  const arm = solveArm(rest, wrist, elbowSide ?? subtract(rest.elbow, shoulder));
  return {
    [`${name}_arm`]: { position: shoulder, turn: arm.upperTurn },
    [`${name}_forearm`]: { position: arm.elbow, turn: arm.foreTurn },
    [`${name}_hand`]: { position: arm.wrist, turn },
  };
}

/**
 * Lugar y giro de cada parte de mi avatar y de la taza en una pose. `rest` trae lo que
 * se mide una vez en los modelos: las articulaciones por nombre y la taza en la mesa.
 */
export function placeAvatar(rest, pose) {
  const { joints } = rest;
  const headTurn = turnFromAngles(pose.head);
  const mug = placeMug(rest, pose, headTurn);
  const rightRest = normalize(subtract(joints.right_forearm, joints.right_arm));
  const elbowSide = mix(
    mix(rightRest, GRASP_ELBOW, pose.reach),
    SIP_ELBOW,
    pose.carry,
  );
  return {
    head: { position: joints.head, turn: headTurn },
    ...armParts("left", joints, typingHand(joints.left_hand, pose.leftTap)),
    ...armParts("right", joints, placeRightHand(rest, pose, mug), elbowSide),
    mug: { position: mug.position, turn: mug.turn },
  };
}
