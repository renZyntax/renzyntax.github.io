// Funciones puras para el cuerpo de Stella en /workspace/: de una pose (room-stella-poses.js)
// al lugar, el giro y el largo de cada pieza de stella.glb. Las poses van en centímetros
// de ella, que mira a +Z con el piso en y = 0, y `root` dice en qué punto del cuarto está.
// Los ángulos van en grados: con yaw positivo voltea a su izquierda (+X) y con pitch
// positivo mira hacia arriba. No toca el DOM, para poder probarla directo con Node.

import {
  UP,
  add,
  combine,
  distance,
  normalize,
  rotate,
  scale,
  solveArm,
  subtract,
  turnAround,
  turnBetween,
} from "./room-arm.js";

const DEG_TO_RAD = Math.PI / 180;
const ACROSS = [1, 0, 0];
const FORWARD = [0, 0, 1];
const BACKWARD = [0, 0, -1];
const DOWN = [0, -1, 0];

const SIDES = { left: 1, right: -1 };
const TAIL_BONES = 7;

// Dos largos que no salen de ningún nodo: el cuello (`head` viene en su sitio de
// sentada) y el pie de atrás, del talón al tobillo.
const NECK_LENGTH = 5;
const HIND_FOOT_LENGTH = 3.6;

// Hacia dónde se doblan las patas cuando cuelgan rectas: la rodilla adelante (1) y el codo
// atrás (-1). Si la pata se levanta, ese lado gira con ella: así nunca se dobla al revés.
// Las dos salen, además, un poco hacia afuera. Con `isLevel`, si la pata va casi echada
// hacia atrás, la rodilla sale solo de costado: hacia adelante quedaría bajo el piso.
const KNEE = { sense: 1, outward: 0.25, isLevel: true };
const ELBOW = { sense: -1, outward: 0.12, isLevel: false };
// Mientras más alto, más echada tiene que ir la pata para que eso se note.
const LEVEL_POWER = 4;
// La paletilla resbala bajo la piel: suma este alcance a la pata de adelante.
const SHOULDER_SLIDE = 1.6;

// Desde dónde se ve el párpado a medio cerrar y desde dónde, cerrado del todo.
const HALF_LID = 0.3;
const CLOSED_LID = 0.75;
// Escondida, la lengua queda este tanto más adentro de la boca.
const TONGUE_DEPTH = 1.1;
// Las uñas guardadas quedan este tanto más adentro de la zarpa.
const CLAW_DEPTH = 1.3;

// Al sentarse, la figura entera crece desde el centro de su cuerpo mientras los huesos
// adelgazan dentro de ella. Los dos son lo que les falta, o les sobra, en ese momento.
const SEATED_CORE = [0, 7, -1];
const SEATED_GROWTH = 0.22;
const BONE_THINNING = 0.3;

/**
 * De qué nodo del modelo sale cada pieza de su cuerpo. Las dos patas de adelante usan
 * las mismas mallas, y las dos de atrás, también.
 */
export const PART_NODES = {
  sit_body: "sit_body",
  sit_leg: "sit_leg",
  head: "head",
  eyes: "eyes",
  lids_half: "lids_half",
  lids: "lids",
  tongue: "tongue",
  pelvis: "pelvis",
  belly: "belly",
  chest: "chest",
  neck: "neck",
  ...Object.fromEntries(
    Object.keys(SIDES).flatMap((side) => [
      [`front_upper_${side}`, "front_upper"],
      [`front_lower_${side}`, "front_lower"],
      [`front_paw_${side}`, "paw"],
      [`claws_${side}`, "claws"],
      [`hind_upper_${side}`, "hind_upper"],
      [`hind_lower_${side}`, "hind_lower"],
      [`hind_foot_${side}`, "hind_foot"],
      [`hind_paw_${side}`, "paw"],
    ]),
  ),
  ...Object.fromEntries(
    Array.from({ length: TAIL_BONES }, (_, i) => [`tail_${i + 1}`, `tail_${i + 1}`]),
  ),
};

/** Mide el modelo una vez: dónde nace cada hueso y cuánto mide. `joints`, en cm de ella. */
export function measureStella(joints) {
  const between = (from, to) => subtract(joints[to], joints[from]);
  const long = (from, to) => distance(joints[from], joints[to]);
  return {
    sitNeck: joints.sit_body,
    sitShoulder: joints.sit_leg,
    shoulder: between("chest", "front_upper"),
    neck: between("chest", "neck"),
    hip: between("pelvis", "hind_upper"),
    tail: between("pelvis", "tail_1"),
    belly: long("belly", "chest"),
    frontUpper: long("front_upper", "front_lower"),
    frontLower: long("front_lower", "paw"),
    hindUpper: long("hind_upper", "hind_lower"),
    hindLower: long("hind_lower", "hind_foot"),
    tailBone: long("tail_1", "tail_2"),
  };
}

function turnFrom({ yaw = 0, pitch = 0, roll = 0 }) {
  return combine(
    turnAround(UP, yaw),
    combine(turnAround(ACROSS, -pitch), turnAround(FORWARD, roll)),
  );
}

/** Lleva un punto de ella al cuarto, en cm. En el aire gira entera sobre `root.pivot`. */
export function toRoom(root, point, size) {
  const pivot = [0, root.pivot, 0];
  const turned = rotate(turnFrom(root), subtract(point, pivot));
  return add(root.at, scale(add(pivot, turned), size));
}

/** Al revés: en qué punto de ella queda uno del cuarto. */
export function toBody(root, point, size) {
  const pivot = [0, root.pivot, 0];
  const [x, y, z, w] = turnFrom(root);
  const flat = subtract(scale(subtract(point, root.at), 1 / size), pivot);
  return add(pivot, rotate([-x, -y, -z, w], flat));
}

/** Lleva un punto de su lado izquierdo al otro lado. */
const toSide = ([x, y, z], side) => [x * SIDES[side], y, z];

/**
 * Tiende un hueso de un punto a otro. Primero gira con el yaw del cuerpo y después va por
 * el camino más corto: al revés, lo ancho del muslo quedaría torcido.
 */
function layBone(from, to, along, yaw, restLength) {
  const bodyTurn = turnAround(UP, yaw);
  const direction = normalize(subtract(to, from));
  const turn = combine(turnBetween(rotate(bodyTurn, along), direction), bodyTurn);
  return { at: from, turn, stretch: distance(from, to) / restLength };
}

/** Dobla una pata de dos huesos para que llegue a `goal`, y da el yaw del cuerpo a los dos. */
function bendLeg(joint, upper, lower, goal, bend, side, yaw) {
  const elbow = add(joint, scale(DOWN, upper));
  const rest = { shoulder: joint, elbow, wrist: add(elbow, scale(DOWN, lower)) };
  const bodyTurn = turnAround(UP, yaw);
  // Vista desde el cuerpo, la dirección de la pata y sus dos lados en ángulo recto: la pata
  // girada un cuarto de vuelta y hacia el costado. Con cualquier otro par, una pata que
  // cruza al otro lado podría apuntar justo hacia donde se dobla, y la rodilla saltaría.
  const [x, y, z] = rotate(turnAround(UP, -yaw), normalize(subtract(goal, joint)));
  const flat = Math.hypot(y, z);
  const turned = [0, z / flat, -y / flat];
  const sideways = [flat, (-x * y) / flat, (-x * z) / flat];
  const { sense, outward, isLevel } = bend;
  const level = isLevel ? Math.max(-z / flat, 0) ** LEVEL_POWER : 0;
  const bendSide = add(
    scale(turned, sense * (1 - level)),
    scale(sideways, SIDES[side] * outward),
  );
  const leg = solveArm(rest, goal, rotate(bodyTurn, bendSide));
  return {
    middle: leg.elbow,
    end: leg.wrist,
    upperTurn: combine(leg.upperTurn, bodyTurn),
    lowerTurn: combine(leg.foreTurn, bodyTurn),
  };
}

/** Acerca el hombro a la zarpa lo que falte para alcanzarla, hasta donde da la paletilla. */
function slideShoulder(rest, shoulder, goal) {
  const missing = distance(shoulder, goal) - (rest.frontUpper + rest.frontLower) * 0.999;
  if (missing <= 0) return shoulder;
  const direction = normalize(subtract(goal, shoulder));
  return add(shoulder, scale(direction, Math.min(missing, SHOULDER_SLIDE)));
}

function placeFrontLeg(rest, joint, side, paw, yaw) {
  const shoulder = slideShoulder(rest, joint, paw.at);
  const { frontUpper, frontLower } = rest;
  const leg = bendLeg(shoulder, frontUpper, frontLower, paw.at, ELBOW, side, yaw);
  const pawTurn = turnFrom({ yaw: yaw + (paw.yaw ?? 0), pitch: paw.pitch, roll: paw.roll });
  const parts = {
    [`front_upper_${side}`]: { at: shoulder, turn: leg.upperTurn },
    [`front_lower_${side}`]: { at: leg.middle, turn: leg.lowerTurn },
    [`front_paw_${side}`]: { at: leg.end, turn: pawTurn },
  };
  if (paw.claws > 0) {
    const inside = rotate(pawTurn, scale(BACKWARD, CLAW_DEPTH * (1 - paw.claws)));
    parts[`claws_${side}`] = { at: add(leg.end, inside), turn: pawTurn };
  }
  return parts;
}

function placeHindLeg(rest, pelvis, pelvisTurn, side, paw) {
  const hip = add(pelvis.at, rotate(pelvisTurn, toSide(rest.hip, side)));
  const yaw = pelvis.yaw + (paw.yaw ?? 0);
  const legTurn = turnAround(UP, yaw);
  // El talón: con `heel` 0, el pie entero va en el piso; con 90, para arriba.
  const lift = paw.heel * DEG_TO_RAD;
  const toHeel = rotate(legTurn, [0, Math.sin(lift), -Math.cos(lift)]);
  const heel = add(paw.at, scale(toHeel, HIND_FOOT_LENGTH));
  const { hindUpper, hindLower } = rest;
  const leg = bendLeg(hip, hindUpper, hindLower, heel, KNEE, side, yaw);
  const foot = layBone(leg.end, paw.at, DOWN, yaw, HIND_FOOT_LENGTH);
  return {
    [`hind_upper_${side}`]: { at: hip, turn: leg.upperTurn },
    [`hind_lower_${side}`]: { at: leg.middle, turn: leg.lowerTurn },
    [`hind_foot_${side}`]: { at: leg.end, turn: foot.turn },
    [`hind_paw_${side}`]: { at: paw.at, turn: turnFrom({ yaw, pitch: paw.pitch }) },
  };
}

/** La cola: cada tramo empieza donde termina el anterior. */
function placeTail(rest, start, bones) {
  const parts = {};
  let at = start;
  bones.forEach(([yaw, pitch], index) => {
    // Va hacia atrás: con pitch positivo, la punta sube.
    const turn = combine(turnAround(UP, yaw), turnAround(ACROSS, pitch));
    parts[`tail_${index + 1}`] = { at, turn };
    at = add(at, rotate(turn, scale(BACKWARD, rest.tailBone)));
  });
  return parts;
}

/** La cabeza con los ojos o los párpados, uno solo a la vez, y la lengua si asoma. */
function placeHead({ at, yaw, pitch, roll }, lids, tongue) {
  const place = { at, turn: turnFrom({ yaw, pitch, roll }) };
  const eyes = lids >= CLOSED_LID ? "lids" : lids >= HALF_LID ? "lids_half" : "eyes";
  const parts = { head: place, [eyes]: place };
  if (tongue > 0) {
    const inside = rotate(place.turn, [0, 0, -TONGUE_DEPTH * (1 - tongue)]);
    parts.tongue = { at: add(at, inside), turn: place.turn };
  }
  return parts;
}

/** Sentada, la figura entera; al lamerse, la pata de su izquierda se dobla. */
function placeSeated(rest, pose) {
  const growth = 1 - SEATED_GROWTH * (1 - pose.seated);
  const piece = (origin) => ({
    at: add(SEATED_CORE, scale(subtract(origin, SEATED_CORE), growth)),
    turn: turnFrom({}),
    stretch: growth,
    breath: growth - 1,
  });
  const body = { sit_body: piece(rest.sitNeck) };
  if (pose.lick > 0) {
    Object.assign(body, placeFrontLeg(rest, rest.sitShoulder, "left", pose.frontLeft, 0));
  } else {
    body.sit_leg = piece(rest.sitShoulder);
  }
  return body;
}

/** Los huesos, más delgados mientras la figura sentada los va tapando. */
function placeThinBones(rest, pose) {
  const thinning = BONE_THINNING * pose.seated;
  return Object.fromEntries(
    Object.entries(placeBones(rest, pose)).map(([name, part]) => [
      name,
      { ...part, breath: (part.breath ?? 0) - thinning },
    ]),
  );
}

/** De pie, echada o en el aire: el espinazo, las cuatro patas y la cola. */
function placeBones(rest, pose) {
  const { pelvis, chest, head, breath } = pose;
  const pelvisTurn = turnFrom(pelvis);
  const chestTurn = turnFrom(chest);
  const neckBase = add(chest.at, rotate(chestTurn, rest.neck));
  const tailBase = add(pelvis.at, rotate(pelvisTurn, rest.tail));
  const shoulderOf = (side) =>
    add(chest.at, rotate(chestTurn, toSide(rest.shoulder, side)));
  const middleYaw = (pelvis.yaw + chest.yaw) / 2;
  return {
    pelvis: { at: pelvis.at, turn: pelvisTurn, breath },
    belly: { ...layBone(pelvis.at, chest.at, FORWARD, middleYaw, rest.belly), breath },
    chest: { at: chest.at, turn: chestTurn, breath },
    neck: layBone(neckBase, head.at, FORWARD, chest.yaw, NECK_LENGTH),
    ...placeFrontLeg(rest, shoulderOf("left"), "left", pose.frontLeft, chest.yaw),
    ...placeFrontLeg(rest, shoulderOf("right"), "right", pose.frontRight, chest.yaw),
    ...placeHindLeg(rest, pelvis, pelvisTurn, "left", pose.hindLeft),
    ...placeHindLeg(rest, pelvis, pelvisTurn, "right", pose.hindRight),
    ...placeTail(rest, tailBase, pose.tail),
  };
}

/** Pasa de una pose a otra: 0 es la primera y 1, la segunda. Mezcla número por número. */
export function mixPoses(from, to, share) {
  if (typeof from === "number") return from + (to - from) * share;
  if (Array.isArray(from)) return from.map((value, i) => mixPoses(value, to[i], share));
  return Object.fromEntries(
    Object.keys(from).map((key) => [key, mixPoses(from[key], to[key], share)]),
  );
}

/**
 * Lugar (en metros del cuarto), giro y tamaño de cada pieza que se ve en una pose. Las
 * que no salen en la lista no se ven. `rest` viene de measureStella y `size` es cuántas
 * veces más grande que en la vida real va en el cuarto.
 */
export function placeStella(rest, pose, size) {
  const { root, seated } = pose;
  const parts = {
    ...(seated < 1 ? placeThinBones(rest, pose) : {}),
    ...(seated > 0 ? placeSeated(rest, pose) : {}),
    ...placeHead(pose.head, pose.lids, pose.tongue),
  };

  const rootTurn = turnFrom(root);
  return Object.fromEntries(
    Object.entries(parts).map(([name, { at, turn, stretch = 1, breath = 0 }]) => [
      name,
      {
        position: scale(toRoom(root, at, size), 0.01),
        turn: combine(rootTurn, turn),
        scale: [size * (1 + breath), size * (1 + breath), size * stretch],
      },
    ]),
  );
}
