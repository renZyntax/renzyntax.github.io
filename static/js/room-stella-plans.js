// Funciones puras para cada cosa que hace Stella en /workspace/: pasear, dar vueltas, sentarse,
// lamerse, estirarse, parpadear lento, sacar la lengua, amasar, subir a la mesa y dormir en
// su cama. Cada una recibe la pose en que está y da la lista de lo que sigue: funciones que,
// cuando les toca, sacan su paso de la última pose real (room-stella-moves.js y
// room-stella-walk.js). Las que no hacen falta no devuelven nada. Un sitio es { point, yaw }:
// el punto va en centímetros del cuarto y el yaw, en grados.
// Sin acceso al DOM para poder probarlas directo con Node.

import { SIP_SECONDS, pickNumber } from "./room-avatar.js";
import {
  planHold,
  planKnead,
  planLanding,
  planLeap,
  planLick,
  planPose,
  planSleep,
  planSlowBlink,
  planTongue,
  planWiggle,
} from "./room-stella-moves.js";
import {
  BED,
  DESK,
  RUG,
  angleBetween,
  circleRoute,
  clearance,
  findRoute,
  followRoute,
  isClearTrack,
  rugEdgeDistance,
  stepFrom,
  trackLength,
  trackPoint,
  yawTowards,
} from "./room-stella-path.js";
import {
  BED_KNEAD,
  CROUCH,
  CURL,
  DESK_CROUCH,
  KNEAD,
  PERCH,
  SIT,
  STAND,
  STRETCH,
} from "./room-stella-poses.js";
import { clamp, planTurn, planWalk } from "./room-stella-walk.js";

const DEG_TO_RAD = Math.PI / 180;

// Hacia dónde queda quien mira la página. Se sienta hacia ahí, con este tanto de más o de
// menos, y se estira de costado, con este otro.
export const CAMERA_YAW = 45;
const FACING_SPREAD = 35;
const SIDEWAYS_SPREAD = 20;

const REST_SECONDS = { seated: { min: 3, max: 12 }, standing: { min: 3, max: 5 } };
const SIT_SECONDS = 1.1;
const RISE_SECONDS = 0.9;
const STRAIGHTEN_SECONDS = 0.35;
const CROUCH_SECONDS = 0.5;
const WIGGLE_SECONDS = 0.75;

// Un giro más chico que este lo corrige el paso que sigue, sin dar pasitos en el sitio.
const SMALLEST_TURN = 12;
// Si el camino sale más de costado que esto, primero gira en el sitio.
const WIDEST_START = 60;

// Dónde puede parar: lejos de todo y del borde de la alfombra, para que descanse pareja.
const SPOTS = { x: { min: 28, max: 272 }, z: { min: 98, max: 232 } };
const SPOT_CLEARANCE = 28;
const SPOT_RUG_MARGIN = 15;
const SHORTEST_STROLL = 90;
const TRIES = 40;

const CIRCLE_RADIUS = { min: 28, max: 35 };
const CIRCLE_LAPS = { min: 1.5, max: 2.5 };
const CIRCLE_CLEARANCE = 11;

const LICKS = { min: 5, max: 8 };
const TONGUE_SECONDS = { min: 2, max: 3.2 };
const STRETCH_SECONDS = { min: 0.9, max: 1.5 };
const KNEAD_SECONDS = { min: 5, max: 8 };

// La visita a la mesa, medida cuadro por cuadro: así no toca la taza ni la lámpara.
const DESK_START = [200, 106];
const DESK_LANDING = [180, 63];
const DESK_SEAT = { point: [179, 57], yaw: 8 };
const DESK_EXIT = { point: [180, 60], yaw: 20 };
const DESK_EXIT_REACH = 57;
const DESK_PEAKS = { up: 101, down: 90 };
const DESK_LOOK_SECONDS = { min: 2.5, max: 4 };

// Su cama: entra y sale por el lado que da al cuarto, a esta distancia del centro.
const BED_SIDE = -115;
const BED_SIDE_SPREAD = 55;
const BED_REACH = 48;
const BED_PEAKS = { up: 40, down: 30 };
// Para amasar se corre un poco hacia atrás: así las uñas no tocan el borde.
const BED_KNEAD_POINT = stepFrom(BED.center, CAMERA_YAW, -4);
const BED_KNEAD_SECONDS = { min: 4, max: 6 };
// Hacia dónde mira antes de enroscarse y ya enroscada: con la cara hacia la cámara.
const CURL_YAW = { before: 178, after: 135 };
const NAP_SECONDS = { min: 15, max: 30 };

const placeOf = ({ root }) => ({ point: [root.at[0], root.at[2]], yaw: root.yaw });
const spread = (reach, random) => reach * (2 * random() - 1);
const gap = ([ax, az], [bx, bz]) => Math.hypot(bx - ax, bz - az);

/** Cambia de pose y, si se le da, de sitio: el alto no cambia. */
const changeTo = (pose, seconds, place = {}) => (from) => {
  const { point, yaw } = { ...placeOf(from), ...place };
  const at = [point[0], from.root.at[1], point[1]];
  return planPose(from, pose, seconds, { ...from.root, at, yaw });
};

/** Gira en el sitio; con `height`, con las patas juntas, como en la mesa o en su cama. */
const turnTo = (yaw, { side = 0, height = null } = {}) => (from) =>
  Math.abs(angleBetween(from.root.yaw, yaw)) < SMALLEST_TURN
    ? null
    : planTurn(placeOf(from).point, from.root.yaw, yaw, side, height);

const leapTo = ([x, z], height, peak) => (from) => planLeap(from, [x, height, z], peak);
const landIn = (pose, seconds) => (from) => planLanding(from, pose, seconds);

/** Se queda como está, mirando a `look` o a lo que le llame la atención. */
const holdFor = (range, look = null) => (from, random) => ({
  ...planHold(from, pickNumber(range, random)),
  look,
});

/** Lo que descansa entre una cosa y otra: sentada, más. */
export function rest(from, random) {
  const range = from.seated > 0 ? REST_SECONDS.seated : REST_SECONDS.standing;
  return holdFor(range)(from, random);
}

const standUp = ({ seated }) => (seated > 0 ? [changeTo(STAND, RISE_SECONDS)] : []);

/** Se sienta hacia la cámara, si no lo está ya: así se le ve la cara. */
function sitDown({ seated }, random) {
  if (seated > 0) return [];
  const yaw = CAMERA_YAW + spread(FACING_SPREAD, random);
  return [turnTo(yaw), changeTo(SIT, SIT_SECONDS, { yaw })];
}

/**
 * Sigue un camino desde donde está: lo que hace, dónde queda y cuánto tarda, o null si
 * rozaría algo. `nose` es lo que debe quedar libre delante de ella al llegar.
 */
function followPath({ yaw }, route, nose) {
  if (!route) return null;
  const heading = yawTowards(route[0], route[1]);
  const isSideways = Math.abs(angleBetween(yaw, heading)) > WIDEST_START;
  const track = followRoute(route, isSideways ? heading : yaw);
  if (!isClearTrack(track, nose)) return null;

  const turn = isSideways ? planTurn(route[0], yaw, heading) : null;
  const walk = planWalk(track);
  const [x, z, endYaw] = trackPoint(track, trackLength(track));
  return {
    makers: [() => turn, () => walk, changeTo(STAND, STRAIGHTEN_SECONDS)],
    end: { point: [x, z], yaw: endYaw },
    seconds: (turn?.seconds ?? 0) + walk.seconds + STRAIGHTEN_SECONDS,
  };
}

/** Un sitio donde puede quedarse y se la ve: mi silla tapa lo que tiene detrás. */
function isGoodSpot(point) {
  const [x, z] = point;
  const isHidden = Math.abs(x - z - 4) < 50 && x + z < 230;
  return (
    !isHidden &&
    clearance(point) >= SPOT_CLEARANCE &&
    rugEdgeDistance(point) >= SPOT_RUG_MARGIN
  );
}

const isOnRug = ([x, z]) => x > RUG.x[0] && x < RUG.x[1] && z > RUG.z[0] && z < RUG.z[1];

/** Prueba sitios al azar hasta que uno sirva, y da lo que `attempt` sacó de él. */
function searchSpots(attempt, random) {
  for (let i = 0; i < TRIES; i += 1) {
    const point = [pickNumber(SPOTS.x, random), pickNumber(SPOTS.z, random)];
    const found = isGoodSpot(point) ? attempt(point) : null;
    if (found) return found;
  }
  return null;
}

/** Camina hasta un punto; si de frente rozaría algo, pasa antes por otro sitio. */
function walkTo(start, goal, random, nose) {
  const goFrom = (place) => followPath(place, findRoute(place.point, goal), nose);
  const throughSpot = (point) => {
    const detour = followPath(start, findRoute(start.point, point));
    const trip = detour && goFrom(detour.end);
    return (
      trip && {
        makers: [...detour.makers, ...trip.makers],
        seconds: detour.seconds + trip.seconds,
      }
    );
  };
  return goFrom(start) ?? searchSpots(throughSpot, random);
}

/** Pasea hasta otro lado del cuarto. */
function stroll(pose, random) {
  const start = placeOf(pose);
  const goThere = (point) =>
    gap(start.point, point) < SHORTEST_STROLL
      ? null
      : followPath(start, findRoute(start.point, point));
  const trip = searchSpots(goThere, random);
  return trip && [...standUp(pose), ...trip.makers];
}

/** Da vueltas alrededor de un punto: entra al círculo por su tangente, sin parar. */
function walkInCircles(pose, random) {
  const start = placeOf(pose);
  const goAround = (center) => {
    const radius = pickNumber(CIRCLE_RADIUS, random);
    const laps = pickNumber(CIRCLE_LAPS, random);
    const side = random() < 0.5 ? 1 : -1;
    const distance = gap(center, start.point);
    if (distance <= radius) return null;
    const entry = side * (Math.acos(radius / distance) / DEG_TO_RAD);
    const entryYaw = yawTowards(center, start.point) + entry;
    const circle = circleRoute(center, radius, entryYaw, laps, side);
    // Descarta rápido los que rozarían algo, antes de buscarles camino.
    if (circle.some((point) => clearance(point) < CIRCLE_CLEARANCE)) return null;
    const approach = findRoute(start.point, circle[0]);
    return approach && followPath(start, [...approach, ...circle.slice(1)]);
  };
  const trip = searchSpots(goAround, random);
  return trip && [...standUp(pose), ...trip.makers];
}

/** Amasa en la alfombra, que es donde sus uñas claras se notan. */
function kneadRug(pose, random) {
  const start = placeOf(pose);
  const goThere = (point) =>
    isOnRug(point) ? followPath(start, findRoute(start.point, point)) : null;
  const trip = searchSpots(goThere, random);
  if (!trip) return null;
  const yaw = CAMERA_YAW + spread(FACING_SPREAD, random);
  return [
    ...standUp(pose),
    ...trip.makers,
    turnTo(yaw),
    changeTo(KNEAD, 1, { yaw }),
    (from) => planKnead(from, pickNumber(KNEAD_SECONDS, random), true),
    changeTo(STAND, 1),
  ];
}

const lick = (from, random) => planLick(from, Math.floor(pickNumber(LICKS, random)));
const blink = (from) => ({ ...planSlowBlink(from), look: "camera" });
const showTongue = (from, random) => ({
  ...planTongue(from, pickNumber(TONGUE_SECONDS, random)),
  look: "camera",
});
// Antes de mirarte de lleno, voltea a verte.
const faceCamera = holdFor({ min: 0.8, max: 1.3 }, "camera");

/** Se estira de costado a la cámara, que es como se le ve el arco del lomo. */
function stretch(pose, random) {
  const sides = [CAMERA_YAW - 90, CAMERA_YAW + 90];
  const turnsFrom = (yaw) => Math.abs(angleBetween(pose.root.yaw, yaw));
  const side = turnsFrom(sides[0]) < turnsFrom(sides[1]) ? sides[0] : sides[1];
  const yaw = side + spread(SIDEWAYS_SPREAD, random);
  return [
    ...standUp(pose),
    turnTo(yaw),
    changeTo(STRETCH, 0.9, { yaw }),
    (from) => ({
      ...planHold(from, pickNumber(STRETCH_SECONDS, random)),
      isHeadFree: false,
    }),
    changeTo(STAND, 0.9),
  ];
}

/** Marca esos pasos para mi avatar: si ella viene hacia la mesa o ya está encima. */
const during = (visit, makers) =>
  makers.map((make) => (from, random) => {
    const step = make(from, random);
    return step && { ...step, visit };
  });

/** Sube a la mesa de un salto, se sienta a mirarme y baja. */
function visitDesk(pose, random) {
  const trip = walkTo(placeOf(pose), DESK_START, random);
  if (!trip) return null;
  const yaw = yawTowards(DESK_START, DESK_LANDING);
  const exit = stepFrom(DESK_EXIT.point, DESK_EXIT.yaw, DESK_EXIT_REACH);
  // Mide el salto el tiempo que haga falta para que yo termine el sorbo que ya empecé.
  const wait = SIP_SECONDS - trip.seconds - CROUCH_SECONDS - WIGGLE_SECONDS;
  return [
    ...during("coming", [
      ...standUp(pose),
      ...trip.makers,
      turnTo(yaw),
      (from) => ({ ...planHold(from, Math.max(wait, 0.8)), look: "desk" }),
      changeTo(CROUCH, CROUCH_SECONDS, { point: DESK_START, yaw }),
      (from) => planWiggle(from, WIGGLE_SECONDS),
      leapTo(DESK_LANDING, DESK.height, DESK_PEAKS.up),
    ]),
    ...during("up", [
      landIn(PERCH, 0.5),
      turnTo(DESK_SEAT.yaw, { side: 1, height: DESK.height }),
      changeTo(SIT, SIT_SECONDS, DESK_SEAT),
      holdFor(DESK_LOOK_SECONDS, "him"),
      ...(random() < 0.5 ? [lick] : [faceCamera, blink]),
      rest,
      changeTo(PERCH, 1, DESK_EXIT),
      changeTo(DESK_CROUCH, CROUCH_SECONDS),
      leapTo(exit, 0, DESK_PEAKS.down),
    ]),
    landIn(STAND, 0.6),
  ];
}

/** Entra a su cama de un saltito, amasa, da la vuelta, se enrosca y duerme. */
function nap(pose, random) {
  const { center, height } = BED;
  const start = placeOf(pose);
  const nearest = angleBetween(BED_SIDE, yawTowards(center, start.point));
  const enterSide = BED_SIDE + clamp(nearest, -BED_SIDE_SPREAD, BED_SIDE_SPREAD);
  const edge = stepFrom(center, enterSide, BED_REACH);
  const trip = walkTo(start, edge, random, 0);
  if (!trip) return null;
  const yaw = yawTowards(edge, center);
  const exitSide = BED_SIDE + spread(BED_SIDE_SPREAD, random);
  return [
    ...standUp(pose),
    ...trip.makers,
    turnTo(yaw),
    changeTo(CROUCH, CROUCH_SECONDS, { point: edge, yaw }),
    leapTo(center, height, BED_PEAKS.up),
    landIn(PERCH, 0.5),
    turnTo(CAMERA_YAW, { height }),
    changeTo(BED_KNEAD, 1, { point: BED_KNEAD_POINT, yaw: CAMERA_YAW }),
    (from) => planKnead(from, pickNumber(BED_KNEAD_SECONDS, random), true),
    changeTo(PERCH, 1, { point: center }),
    turnTo(CURL_YAW.before, { side: 1, height }),
    changeTo(CURL, 1.8, { yaw: CURL_YAW.after }),
    (from) => planSleep(from, pickNumber(NAP_SECONDS, random)),
    changeTo(PERCH, 1.4, { yaw: CURL_YAW.before }),
    turnTo(exitSide, { height }),
    changeTo(DESK_CROUCH, CROUCH_SECONDS, { yaw: exitSide }),
    leapTo(stepFrom(center, exitSide, BED_REACH), 0, BED_PEAKS.down),
    landIn(STAND, 0.6),
  ];
}

/**
 * Lo que sabe hacer. Cada función recibe la pose en que está y un azar, y da la lista de
 * lo que sigue, o null si no encontró por dónde ir.
 */
export const ACTIVITIES = {
  walk: stroll,
  circles: walkInCircles,
  knead: kneadRug,
  desk: visitDesk,
  sleep: nap,
  sit: sitDown,
  lick: (pose, random) => [...sitDown(pose, random), lick],
  blink: (pose, random) => [...sitDown(pose, random), faceCamera, blink, blink],
  tongue: (pose, random) => [...sitDown(pose, random), faceCamera, showTongue],
  stretch,
};
