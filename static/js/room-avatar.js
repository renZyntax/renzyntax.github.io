// Funciones puras para lo que hace mi avatar en /workspace/ y cuándo: teclea por ratos, que
// marcan cuándo se escribe en la pantalla, mira sus paneles, toma café y voltea a ver a
// Stella cuando se sube a la mesa. Dan números sueltos: room-arm.js los convierte en el
// lugar de cada parte del cuerpo.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const TYPING_SECONDS = { min: 2.5, max: 6.5 };
const PAUSE_SECONDS = { min: 0.7, max: 2.6 };

// Cada tecla: la mano sube los dedos (grados), se corre hasta otra (metros) y baja.
const TAP_SECONDS = { min: 0.15, max: 0.26 };
const TAP_LIFT = { min: 4, max: 9 };
const TAP_SHIFT = { min: -0.015, max: 0.015 };
// Lo que tardan las manos en soltarse a teclear y en quedarse quietas.
const SETTLE_SECONDS = 0.3;

const FIRST_SIP_SECONDS = { min: 4, max: 7 };
const SIP_GAP_SECONDS = { min: 22, max: 50 };
// El sorbo, en segundos desde que suelta el teclado.
const GRAB_AT = 1.15;
const LIFT_AT = 1.3;
const DRINK_AT = 2.6;
const LOWER_AT = 4.2;
const PUT_DOWN_AT = 5.45;
const RETURN_AT = 5.6;
export const SIP_SECONDS = 6.7;
const TILT_SECONDS = 0.5;

// Hacia dónde voltea la cabeza, en grados: el yaw positivo es a su izquierda.
const GAZES = {
  editor: { yaw: 8, pitch: -6 },
  terminals: { yaw: -10, pitch: -5 },
  mug: { yaw: -30, pitch: -18 },
  front: { yaw: -12, pitch: 0 },
  drinking: { yaw: -12, pitch: 12 },
  stella: { yaw: -56, pitch: -8 },
};
const TERMINALS_CHANCE = 0.5;
// Lo que deja de teclear para mirarla cuando se sube a la mesa.
const WATCH_SECONDS = { min: 2.5, max: 4 };
// Qué tan rápido voltea: en medio segundo ya casi llegó.
const HEAD_STIFFNESS = 9;

/** Un número al azar entre dos. */
export function pickNumber({ min, max }, random) {
  return min + (max - min) * random();
}

/** Empieza tecleando. `random` da un número de 0 a 1, como Math.random. */
export function startRhythm(random) {
  return { isTyping: true, secondsLeft: pickNumber(TYPING_SECONDS, random) };
}

/** El rato que toca después de esos segundos: teclear, pausa, teclear… */
export function advanceRhythm({ isTyping, secondsLeft }, seconds, random) {
  if (seconds < secondsLeft) {
    return { isTyping, secondsLeft: secondsLeft - seconds };
  }
  const range = isTyping ? PAUSE_SECONDS : TYPING_SECONDS;
  return {
    isTyping: !isTyping,
    secondsLeft: pickNumber(range, random) - (seconds - secondsLeft),
  };
}

/** De 0 a 1 entre dos momentos, saliendo y llegando sin golpes. */
function ease(seconds, start, end) {
  const share = Math.min(Math.max((seconds - start) / (end - start), 0), 1);
  return share ** 3 * (share * (6 * share - 15) + 10);
}

function startTap(shift, random) {
  return {
    elapsed: 0,
    seconds: pickNumber(TAP_SECONDS, random),
    lift: pickNumber(TAP_LIFT, random),
    shift,
    nextShift: pickNumber(TAP_SHIFT, random),
  };
}

function advanceTap(tap, seconds, random) {
  const elapsed = tap.elapsed + seconds;
  if (elapsed < tap.seconds) return { ...tap, elapsed };
  return { ...startTap(tap.nextShift, random), elapsed: elapsed - tap.seconds };
}

/** Cuánto sube los dedos y cuánto se corrió una mano a media tecla. */
function tapPose({ elapsed, seconds, lift, shift, nextShift }, effort) {
  const share = elapsed / seconds;
  return {
    lift: effort * lift * Math.sin(Math.PI * share) ** 2,
    shift: effort * (shift + (nextShift - shift) * ease(share, 0, 1)),
  };
}

/** Lo que hace al abrir la página: teclear, con el primer sorbo cerca. */
export function startAvatar(random) {
  return {
    rhythm: startRhythm(random),
    effort: 1,
    leftTap: startTap(0, random),
    rightTap: startTap(0, random),
    secondsToSip: pickNumber(FIRST_SIP_SECONDS, random),
    sipSeconds: null,
    gaze: "editor",
    hasSeenStella: false,
    head: { yaw: 0, pitch: 0, yawSpeed: 0, pitchSpeed: 0 },
  };
}

/** Hacia dónde mira mientras toma: a la taza, al frente y otra vez a la taza. */
function sipGaze(seconds) {
  if (seconds < LIFT_AT) return "mug";
  if (seconds < DRINK_AT) return "front";
  if (seconds < LOWER_AT) return "drinking";
  if (seconds < LOWER_AT + 0.35) return "front";
  return seconds < RETURN_AT ? "mug" : "editor";
}

/** Acerca un giro a su meta como un resorte amortiguado: no salta ni se pasa. */
function springTo(value, speed, goal, seconds) {
  const gap = value - goal;
  const push = (speed + HEAD_STIFFNESS * gap) * seconds;
  const decay = Math.exp(-HEAD_STIFFNESS * seconds);
  return [goal + (gap + push) * decay, (speed - HEAD_STIFFNESS * push) * decay];
}

/** La cabeza después de esos segundos: { yaw, pitch } y lo rápido que gira cada uno. */
export function turnHead(head, goal, seconds) {
  const [yaw, yawSpeed] = springTo(head.yaw, head.yawSpeed, goal.yaw, seconds);
  const [pitch, pitchSpeed] = springTo(head.pitch, head.pitchSpeed, goal.pitch, seconds);
  return { yaw, pitch, yawSpeed, pitchSpeed };
}

/**
 * El sorbo y el teclado después de esos segundos: mientras toma, no teclea. Si Stella
 * viene a la mesa o ya está encima, no agarra la taza, porque el brazo la tocaría.
 */
function advanceTurns(avatar, seconds, random, visit) {
  const { rhythm, secondsToSip, sipSeconds, gaze, hasSeenStella } = avatar;
  if (sipSeconds !== null) {
    const elapsed = sipSeconds + seconds;
    if (elapsed < SIP_SECONDS) {
      return { rhythm, secondsToSip, sipSeconds: elapsed, gaze: sipGaze(elapsed) };
    }
    return {
      rhythm: startRhythm(random),
      secondsToSip: pickNumber(SIP_GAP_SECONDS, random),
      sipSeconds: null,
      gaze: "editor",
    };
  }

  const left = Math.max(secondsToSip - seconds, 0);
  if (visit === "up" && !hasSeenStella) {
    const watch = { isTyping: false, secondsLeft: pickNumber(WATCH_SECONDS, random) };
    return { rhythm: watch, secondsToSip: left, sipSeconds, gaze: "stella" };
  }

  const next = advanceRhythm(rhythm, seconds, random);
  if (next.isTyping) {
    return { rhythm: next, secondsToSip: left, sipSeconds, gaze: "editor" };
  }
  if (left === 0 && visit === "away") {
    return { rhythm: next, secondsToSip: 0, sipSeconds: 0, gaze: "mug" };
  }
  const isNewPause = rhythm.isTyping;
  const looksAway = isNewPause && random() < TERMINALS_CHANCE;
  return {
    rhythm: next,
    secondsToSip: left,
    sipSeconds,
    gaze: looksAway ? "terminals" : isNewPause ? "editor" : gaze,
  };
}

/**
 * Lo que hace después de esos segundos. `visit` dice dónde está Stella: lejos ("away"),
 * viniendo a la mesa ("coming") o encima ("up").
 */
export function advanceAvatar(avatar, seconds, random, visit = "away") {
  const turns = advanceTurns(avatar, seconds, random, visit);
  const change = seconds / SETTLE_SECONDS;
  return {
    ...turns,
    hasSeenStella: visit === "up" && (avatar.hasSeenStella || turns.gaze === "stella"),
    effort: isTyping(turns)
      ? Math.min(avatar.effort + change, 1)
      : Math.max(avatar.effort - change, 0),
    leftTap: advanceTap(avatar.leftTap, seconds, random),
    rightTap: advanceTap(avatar.rightTap, seconds, random),
    head: turnHead(avatar.head, GAZES[turns.gaze], seconds),
  };
}

/** Si en este momento está tecleando: solo entonces se escribe en la pantalla. */
export function isTyping({ rhythm, sipSeconds }) {
  return sipSeconds === null && rhythm.isTyping;
}

/** La pose de este momento, para room-arm.js, y cuánto vapor echa el café. */
export function avatarPose({ effort, leftTap, rightTap, sipSeconds, head }) {
  const at = sipSeconds ?? 0;
  const { yaw, pitch } = head;
  const strength = ease(effort, 0, 1);
  return {
    head: { yaw, pitch },
    leftTap: tapPose(leftTap, strength),
    rightTap: tapPose(rightTap, strength),
    reach: ease(at, 0, GRAB_AT) - ease(at, RETURN_AT, SIP_SECONDS),
    carry: ease(at, LIFT_AT, DRINK_AT) - ease(at, LOWER_AT, PUT_DOWN_AT),
    tilt: ease(at, DRINK_AT, DRINK_AT + TILT_SECONDS) - ease(at, LOWER_AT - TILT_SECONDS, LOWER_AT),
    steam: 1 - ease(at, 0, GRAB_AT) + ease(at, RETURN_AT, SIP_SECONDS),
  };
}

/** La pose del modelo, tal cual: las manos en las teclas y la vista al frente. */
export const STILL_POSE = {
  head: { yaw: 0, pitch: 0 },
  leftTap: { lift: 0, shift: 0 },
  rightTap: { lift: 0, shift: 0 },
  reach: 0,
  carry: 0,
  tilt: 0,
  steam: 0,
};
