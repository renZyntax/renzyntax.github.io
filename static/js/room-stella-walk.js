// Funciones puras para el paso de Stella en /workspace/: de un rastro (room-stella-path.js) o
// de un giro en el sitio a su pose en cada momento. Cada zarpa pisa donde el cuerpo va a
// estar a la mitad de su apoyo y ahí se queda hasta que le toca avanzar: así no patina.
// El lugar en el cuarto va en centímetros del cuarto, y la pose, en centímetros de ella.
// Sin acceso al DOM para poder probarlas directo con Node.

import { PERCH, STAND } from "./room-stella-poses.js";
import {
  angleBetween,
  floorHeight,
  rampHeight,
  stepFrom,
  trackLength,
  trackPoint,
} from "./room-stella-path.js";

export const SIZE = 1.5;

// `hindReach` es cuánto más adelante que quieta pisan las zarpas de atrás. Al andar hace
// falta: si no, la pata llega estirada del todo atrás, se dobla entera bajo la cadera y la
// rodilla da un latigazo.
const WALK = { speed: 46, acceleration: 90, hindReach: 2 };
const TURN = { speed: 170, acceleration: 520, hindReach: 0 };
// Pasos por segundo de cada zarpa, y qué parte de cada paso está apoyada.
const STEPS_PER_SECOND = 1.75;
const SUPPORT = 0.64;
const SWING_SECONDS = (1 - SUPPORT) / STEPS_PER_SECOND;
// El orden de una gata al paso: atrás, adelante, y luego el otro lado.
const PAWS = {
  hindLeft: { phase: 0, side: 1, isFront: false },
  frontLeft: { phase: 0.25, side: 1, isFront: true },
  hindRight: { phase: 0.5, side: -1, isFront: false },
  frontRight: { phase: 0.75, side: -1, isFront: true },
};
// Cuánto levanta cada zarpa. La de atrás, menos: su pata es la que más se dobla.
const LIFT = { front: 2.3, hind: 1.6 };
// Con un paso de este largo ya levanta la zarpa entera; más corto, menos.
const FULL_STEP = 9;
// Al andar va un poco más baja que quieta, y el lomo sube y baja con cada paso.
const WALK_DIP = 0.9;
const BOB = 0.28;
const SWAY = 3;
const TAIL_SWAY = 7;
// Al girar en el sitio, el pecho sale primero y la cadera lo sigue.
const BEND = 16;

const DEG_TO_RAD = Math.PI / 180;

// Cómo se para y a qué alto está el suelo: en el piso del cuarto, o con las patas juntas
// en un sitio chico, como la mesa o su cama.
const ON_FLOOR = { base: STAND, heightAt: floorHeight, rampAt: rampHeight };
const perchedAt = (height) => ({
  base: PERCH,
  heightAt: () => height,
  rampAt: () => height,
});

export const clamp = (value, low, high) => Math.min(Math.max(value, low), high);

/** De 0 a 1 saliendo y llegando sin golpes. */
export function smooth(share) {
  const t = clamp(share, 0, 1);
  return t ** 3 * (t * (6 * t - 15) + 10);
}

/** Lo mismo, más parejo: así una zarpa o la cola no corren tanto a medio camino. */
export function glide(share) {
  const t = clamp(share, 0, 1);
  return t ** 2 * (3 - 2 * t);
}

/** Cuánto lleva recorrido en cada momento: arranca, sigue parejo y frena. */
function createProfile(length, { speed, acceleration, hindReach }) {
  const top = Math.min(speed, Math.sqrt(length * acceleration));
  const ramp = top / acceleration;
  const cruise = top > 0 ? length / top - ramp : 0;
  const seconds = cruise + 2 * ramp;
  return {
    seconds,
    hindReach,
    progressAt(time) {
      const t = clamp(time, 0, seconds);
      if (t < ramp) return (acceleration * t * t) / 2;
      if (t < seconds - ramp) return top * (t - ramp / 2);
      return length - (acceleration * (seconds - t) ** 2) / 2;
    },
    effortAt(time) {
      const t = clamp(time, 0, seconds);
      return Math.min(t / ramp, 1, (seconds - t) / ramp) * (top / speed);
    },
  };
}

/** Lleva un punto del cuarto a los centímetros de ella, vistos desde `root`. */
export function toLocal(root, [x, z], height) {
  const turn = root.yaw * DEG_TO_RAD;
  const dx = x - root.at[0];
  const dz = z - root.at[2];
  return [
    (dx * Math.cos(turn) - dz * Math.sin(turn)) / SIZE,
    (height - root.at[1]) / SIZE,
    (dx * Math.sin(turn) + dz * Math.cos(turn)) / SIZE,
  ];
}

/**
 * Dónde apoya una zarpa si el pecho o la cadera están ahí: como quieta o, con `reach`,
 * esos centímetros más adelante.
 */
function restingPaw({ side, isFront }, [x, z, yaw], { base, heightAt }, reach) {
  const paw = isFront ? base.frontLeft : base.hindLeft;
  const trunk = isFront ? base.chest : base.pelvis;
  const ahead = stepFrom([x, z], yaw, (paw.at[2] - trunk.at[2] + reach) * SIZE);
  const point = stepFrom(ahead, yaw + 90, side * paw.at[0] * SIZE);
  return { point, yaw, height: heightAt(point) };
}

/** Una zarpa en un momento: apoyada donde pisó, o en el aire hacia el próximo apoyo. */
function pawAt(paw, time, profile, framesAt, ground) {
  const { seconds, hindReach } = profile;
  const part = paw.isFront ? "chest" : "pelvis";
  const contact = (count) => {
    const start = (count + paw.phase) / STEPS_PER_SECOND;
    // La que ya estaba en el piso al empezar sigue donde estaba: si no, daría un salto.
    const middle = start <= 0 ? 0 : start + SUPPORT / 2 / STEPS_PER_SECOND;
    const reach = paw.isFront ? 0 : hindReach * profile.effortAt(middle);
    return restingPaw(paw, framesAt(Math.min(middle, seconds))[part], ground, reach);
  };
  const cycle = time * STEPS_PER_SECOND - paw.phase;
  const count = Math.floor(cycle);
  const from = contact(count);
  if (cycle - count <= SUPPORT) return { ...from, lift: 0, share: 0, step: 0 };

  // La primera zarpa que sale lo hace al empezar, aunque su turno venga de antes.
  const end = (count + 1 + paw.phase) / STEPS_PER_SECOND;
  const start = Math.max(end - SWING_SECONDS, 0);
  const share = clamp((time - start) / (end - start), 0, 1);
  const to = contact(count + 1);
  const eased = glide(share);
  const lift = paw.isFront ? LIFT.front : LIFT.hind;
  const step = Math.hypot(to.point[0] - from.point[0], to.point[1] - from.point[1]) / SIZE;
  const turned = angleBetween(from.yaw, to.yaw);
  const effort = Math.min(Math.max(step, Math.abs(turned) / 6) / FULL_STEP, 1);
  return {
    point: from.point.map((value, i) => value + (to.point[i] - value) * eased),
    yaw: from.yaw + turned * eased,
    height: from.height + (to.height - from.height) * eased,
    lift: lift * effort * Math.sin(Math.PI * share) ** 1.2,
    share,
    step: effort,
  };
}

/** Cuánto inclina la zarpa en el aire: recoge la punta y la estira para pisar. */
const pawPitch = ({ share, step }) =>
  step * (share < 0.6 ? -55 * Math.sin((Math.PI * share) / 0.6) : 14 * Math.sin((Math.PI * (share - 0.6)) / 0.4));

/** La pose entera a un momento del paso. */
function poseAt(time, profile, framesAt, lookAhead, ground) {
  const { base, rampAt } = ground;
  const frames = framesAt(time);
  const [x, z, yaw] = frames.center;
  const root = { at: [x, rampAt([x, z]), z], yaw, pitch: 0, pivot: base.root.pivot };
  const effort = profile.effortAt(time);
  const beat = 2 * Math.PI * STEPS_PER_SECOND * time;

  const place = (part, bob) => {
    const [px, pz, partYaw] = frames[part];
    const height = base[part].at[1] - WALK_DIP * effort + BOB * effort * bob;
    const [lx, ly, lz] = toLocal(root, [px, pz], rampAt([px, pz]) + height * SIZE);
    return { at: [lx, ly, lz], yaw: angleBetween(yaw, partYaw) };
  };
  const pelvis = place("pelvis", Math.cos(2 * beat));
  const chest = place("chest", Math.cos(2 * beat + Math.PI * 0.8));
  const sway = SWAY * effort * Math.sin(beat);

  const headStep = base.head.at.map((value, i) => value - base.chest.at[i]);
  const chestTurn = chest.yaw * DEG_TO_RAD;
  const headPlace = {
    at: [
      chest.at[0] + headStep[2] * Math.sin(chestTurn),
      chest.at[1] + headStep[1] - 0.6 * effort,
      chest.at[2] + headStep[2] * Math.cos(chestTurn) + 0.5 * effort,
    ],
    yaw: clamp(angleBetween(yaw, lookAhead(time)), -55, 55),
    pitch: -5 * effort,
    roll: 0,
  };

  const paws = Object.fromEntries(
    Object.entries(PAWS).map(([name, paw]) => {
      const now = pawAt(paw, time, profile, framesAt, ground);
      const at = toLocal(root, now.point, now.height);
      // El giro de una zarpa se cuenta desde su pecho o su cadera: así, apoyada, no rota.
      const trunk = paw.isFront ? chest : pelvis;
      const local = {
        at: [at[0], at[1] + base[name].at[1] + now.lift, at[2]],
        yaw: angleBetween(yaw, now.yaw) - trunk.yaw,
        pitch: pawPitch(now),
      };
      if (paw.isFront) return [name, { ...local, roll: 0, claws: 0 }];
      // El talón sube cuando la pata queda atrás y baja cuando pisa adelante.
      const behind = pelvis.at[2] + base.hindLeft.at[2] - base.pelvis.at[2] - at[2];
      const heel = clamp(base.hindLeft.heel + 3 * behind + 6 * now.lift, 42, 86);
      return [name, { ...local, heel }];
    }),
  );

  return {
    ...base,
    root,
    pelvis: { ...pelvis, pitch: base.pelvis.pitch, roll: sway },
    chest: { ...chest, pitch: base.chest.pitch, roll: -sway },
    head: headPlace,
    ...paws,
    tail: base.tail.map(([tailYaw, pitch], i) => [
      tailYaw + pelvis.yaw + (TAIL_SWAY * (i + 1) * effort * Math.sin(beat - 0.45 * i)) / 3,
      pitch,
    ]),
  };
}

function createSteps(length, pace, framesOf, lookOf, ground = ON_FLOOR) {
  const profile = createProfile(length, pace);
  const framesAt = (time) => framesOf(profile.progressAt(time));
  return {
    // Al llegar, las últimas zarpas terminan su paso.
    seconds: profile.seconds + (1 - SUPPORT / 2) / STEPS_PER_SECOND,
    poseAt: (time) =>
      poseAt(time, profile, framesAt, (now) => lookOf(profile.progressAt(now)), ground),
  };
}

/** Camina por un rastro. */
export function planWalk(track) {
  const length = trackLength(track);
  return createSteps(
    length,
    WALK,
    (distance) => ({
      center: trackPoint(track, distance),
      chest: trackPoint(track, distance + STAND.chest.at[2] * SIZE),
      pelvis: trackPoint(track, distance + STAND.pelvis.at[2] * SIZE),
    }),
    (distance) => trackPoint(track, Math.min(distance + 24, length))[2],
  );
}

/**
 * Gira en el sitio hasta mirar a `toYaw`, por el lado más corto o por `side`. Con
 * `perchHeight`, gira con las patas juntas a ese alto, como en la mesa o en su cama.
 */
export function planTurn(point, fromYaw, toYaw, side = 0, perchHeight = null) {
  const ground = perchHeight === null ? ON_FLOOR : perchedAt(perchHeight);
  const { base } = ground;
  let turn = angleBetween(fromYaw, toYaw);
  if (side !== 0 && Math.sign(turn) === -side) turn += side * 360;
  const total = Math.abs(turn);
  const direction = Math.sign(turn);
  const yawAt = (angle) => fromYaw + direction * clamp(angle, 0, total);
  return createSteps(
    total,
    TURN,
    (angle) => {
      const bend = BEND * Math.sin((Math.PI * angle) / Math.max(total, 1)) ** 2;
      const around = (yaw, distance) => [...stepFrom(point, yaw, distance), yaw];
      return {
        center: [...point, yawAt(angle)],
        chest: around(yawAt(angle + bend), base.chest.at[2] * SIZE),
        pelvis: around(yawAt(angle - bend), base.pelvis.at[2] * SIZE),
      };
    },
    (angle) => yawAt(angle + 40),
    ground,
  );
}
