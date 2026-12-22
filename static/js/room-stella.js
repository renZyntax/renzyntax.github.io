// Funciones puras para lo que hace Stella en /workspace/ y cuándo: saca lo que sigue de una
// baraja, encadena sus pasos (room-stella-plans.js) sin que nada salte entre uno y otro, y
// encima le pone la cabeza, que mira lo que le llama la atención, y el parpadeo. Dan una
// pose: room-stella-body.js la convierte en el lugar de cada pieza.
// Sin acceso al DOM para poder probarlas directo con Node.

import { pickNumber, turnHead } from "./room-avatar.js";
import { planHold } from "./room-stella-moves.js";
import { angleBetween, yawTowards } from "./room-stella-path.js";
import { ACTIVITIES, CAMERA_YAW, rest } from "./room-stella-plans.js";
import { SIT } from "./room-stella-poses.js";
import { SIZE, clamp } from "./room-stella-walk.js";

const DEG_TO_RAD = Math.PI / 180;

const FIRST_REST_SECONDS = { min: 2, max: 3 };

// Lo que la lleva por el cuarto y lo que hace en su sitio.
const ON_THE_MOVE = ["walk", "circles", "knead", "desk", "sleep"];
const IN_PLACE = ["sit", "lick", "blink", "tongue"];

// Lo que puede mirar, en centímetros del cuarto; a la cámara, siempre hacia el mismo lado.
const TARGETS = { him: [112, 123, 100], desk: [180, 92, 60] };
const CAMERA_PITCH = 25;
const AROUND = { yaw: 55, pitch: { min: -12, max: 14 } };
const INTERESTS = ["camera", "camera", "him", "around"];
const INTEREST_SECONDS = { min: 1.4, max: 3.6 };
// Hasta dónde voltea la cabeza sin girar el cuerpo.
const WIDEST_LOOK = 60;
const LOWEST_LOOK = -25;
const HIGHEST_LOOK = 30;

const BLINK_GAP_SECONDS = { min: 2.2, max: 6 };
const BLINK_SECONDS = 0.2;

/** Cómo se ve quieta: sentada en su sitio, mirando a la cámara. */
export const STILL_STELLA = {
  ...SIT,
  root: { ...SIT.root, at: [180, 0, 180], yaw: CAMERA_YAW },
};

function shuffle(names, random) {
  const shuffled = [...names];
  for (let i = shuffled.length - 1; i > 0; i -= 1) {
    const other = Math.floor((i + 1) * random());
    [shuffled[i], shuffled[other]] = [shuffled[other], shuffled[i]];
  }
  return shuffled;
}

/** Reparte: va a algún lado, hace algo en su sitio, va a otro… Al despertar se estira. */
function dealDeck(onTheMove, random) {
  const inPlace = shuffle(IN_PLACE, random);
  return onTheMove.flatMap((name) => [name, name === "sleep" ? "stretch" : inPlace.pop()]);
}

/** Una baraja con todo lo que hace, que no empieza por lo último que la llevó a algún lado. */
function nextDeck(last, random) {
  const [first, ...others] = shuffle(ON_THE_MOVE, random);
  return dealDeck(first === last ? [...others, first] : [first, ...others], random);
}

/** La primera: sale a caminar y deja la siesta para el final, que es cuando menos se mueve. */
function firstDeck(random) {
  const middle = ON_THE_MOVE.filter((name) => name !== "walk" && name !== "sleep");
  return dealDeck(["walk", ...shuffle(middle, random), "sleep"], random);
}

/** Lo que hace al abrir la página: sentada en su sitio, te mira. */
export function startStella(random) {
  return {
    doing: "sit",
    lastTrip: null,
    deck: firstDeck(random),
    queue: [],
    step: {
      ...planHold(STILL_STELLA, pickNumber(FIRST_REST_SECONDS, random)),
      look: "camera",
    },
    elapsed: 0,
    head: { yaw: 0, pitch: 0, yawSpeed: 0, pitchSpeed: 0 },
    gaze: { yaw: CAMERA_YAW, pitch: CAMERA_PITCH, secondsLeft: 0 },
    secondsToBlink: pickNumber(BLINK_GAP_SECONDS, random),
  };
}

/** Saca de la baraja lo que sigue. Si no halla por dónde ir, solo descansa. */
function drawActivity({ deck, lastTrip }, pose, random) {
  const [doing, ...left] = deck.length > 0 ? deck : nextDeck(lastTrip, random);
  return {
    doing,
    deck: left,
    lastTrip: ON_THE_MOVE.includes(doing) ? doing : lastTrip,
    queue: [...(ACTIVITIES[doing](pose, random) ?? []), rest],
  };
}

/** Empieza el paso que sigue, desde la última pose, sin que la cabeza dé un salto. */
function startNextStep(stella, random) {
  const { step, elapsed, head } = stella;
  const last = step.poseAt(step.seconds);
  let next = null;
  let plan = stella;
  while (!next) {
    if (plan.queue.length === 0) plan = { ...plan, ...drawActivity(plan, last, random) };
    const [make, ...queue] = plan.queue;
    next = make(last, random);
    plan = { ...plan, queue };
  }

  // Lo que la pose nueva voltea de golpe lo carga el resorte, que lo suelta de a pocos.
  const first = next.poseAt(0);
  const turned = angleBetween(first.root.yaw + first.head.yaw, last.root.yaw + last.head.yaw);
  return {
    ...plan,
    step: next,
    elapsed: elapsed - step.seconds,
    head: {
      ...head,
      yaw: head.yaw + turned,
      pitch: head.pitch + last.head.pitch - first.head.pitch,
    },
    gaze: { ...stella.gaze, secondsLeft: 0 },
  };
}

/** Hacia dónde queda algo, visto desde su cabeza. */
function directionTo(target, { root, head }) {
  const [x, y, z] = root.at;
  const across = Math.hypot(target[0] - x, target[2] - z);
  const above = target[1] - y - head.at[1] * SIZE;
  return {
    yaw: yawTowards([x, z], [target[0], target[2]]),
    pitch: Math.atan2(above, across) / DEG_TO_RAD,
  };
}

function lookFor(name, pose, random) {
  if (name === "camera") return { yaw: CAMERA_YAW, pitch: CAMERA_PITCH };
  if (name in TARGETS) return directionTo(TARGETS[name], pose);
  return {
    yaw: pose.root.yaw + AROUND.yaw * (2 * random() - 1),
    pitch: pickNumber(AROUND.pitch, random),
  };
}

/** Qué mira: lo que manda el paso o, cada tanto, otra cosa que le interesa. */
function advanceGaze(gaze, look, pose, seconds, random) {
  if (look) return { ...lookFor(look, pose, random), secondsLeft: 0 };
  if (gaze.secondsLeft > seconds) {
    return { ...gaze, secondsLeft: gaze.secondsLeft - seconds };
  }
  const name = INTERESTS[Math.floor(INTERESTS.length * random())];
  return {
    ...lookFor(name, pose, random),
    secondsLeft: pickNumber(INTEREST_SECONDS, random),
  };
}

/** Lo que la cabeza voltea además de la pose; al andar o al saltar manda la pose. */
function headGoal({ isHeadFree }, { root, head }, gaze) {
  if (!isHeadFree) return { yaw: 0, pitch: 0 };
  const yaw = clamp(angleBetween(root.yaw, gaze.yaw), -WIDEST_LOOK, WIDEST_LOOK);
  return {
    yaw: yaw - head.yaw,
    pitch: clamp(gaze.pitch, LOWEST_LOOK, HIGHEST_LOOK) - head.pitch,
  };
}

/** Lo que hace después de esos segundos. */
export function advanceStella(stella, seconds, random) {
  let next = { ...stella, elapsed: stella.elapsed + seconds };
  while (next.elapsed >= next.step.seconds) next = startNextStep(next, random);

  const { step, elapsed } = next;
  const pose = step.poseAt(elapsed);
  const gaze = step.isHeadFree
    ? advanceGaze(next.gaze, step.look, pose, seconds, random)
    : next.gaze;
  const secondsToBlink = next.secondsToBlink - seconds;
  return {
    ...next,
    gaze,
    head: turnHead(next.head, headGoal(step, pose, gaze), seconds),
    secondsToBlink:
      secondsToBlink > -BLINK_SECONDS ? secondsToBlink : pickNumber(BLINK_GAP_SECONDS, random),
  };
}

/** Dónde está para mi avatar: lejos ("away"), viniendo a la mesa ("coming") o encima ("up"). */
export function deskVisit({ step }) {
  return step.visit ?? "away";
}

/** La pose de este momento, para room-stella-body.js. */
export function stellaPose({ step, elapsed, head, secondsToBlink }) {
  const pose = step.poseAt(elapsed);
  const blink = Math.sin(Math.PI * clamp(-secondsToBlink / BLINK_SECONDS, 0, 1));
  return {
    ...pose,
    head: {
      ...pose.head,
      yaw: pose.head.yaw + head.yaw,
      pitch: pose.head.pitch + head.pitch,
    },
    lids: Math.max(pose.lids, blink),
  };
}
