// Funciones puras para lo que Stella hace en /workspace/ sin caminar: pasar de una pose a
// otra, esperar, dormir, saltar, lamerse, amasar, parpadear y sacar la lengua. Cada una sale
// de la pose en que está y da un paso, { seconds, poseAt(t) }, que empieza justo en esa pose:
// así nada salta, aunque el paso anterior haya terminado un poco torcido.
// Las poses van en centímetros de ella y su lugar (`root`), en centímetros del cuarto.
// Sin acceso al DOM para poder probarlas directo con Node.

import { add, distance, mix } from "./room-arm.js";
import { mixPoses, toBody, toRoom } from "./room-stella-body.js";
import { angleBetween } from "./room-stella-path.js";
import { LAND, LEAP } from "./room-stella-poses.js";
import { SIZE, clamp, glide, smooth } from "./room-stella-walk.js";

const DEG_TO_RAD = Math.PI / 180;

// Las zarpas, en el orden en que dan su paso, y de dónde cuelga cada una.
const PAW_TRUNKS = {
  hindLeft: "pelvis",
  frontLeft: "chest",
  hindRight: "pelvis",
  frontRight: "chest",
};
// Lo que se mueve menos que esto se acomoda sin levantar la zarpa.
const SMALLEST_STEP = 0.5;
const STEP_LIFT = 2;
const LONG_STEP = 7;
// Cada zarpa sale cuando la anterior va por esta parte de su paso.
const STEP_STAGGER = 0.6;
// Al pararse, el cuerpo sube primero y después retroceden las patas; al sentarse o echarse,
// al revés. Si el talón pasara pegado a una cadera baja, la rodilla daría un latigazo. Es la
// parte del movimiento que uno espera al otro, si la cadera sube o baja `FULL_RISE` o más.
const TRUNK_LEAD = 0.3;
const FULL_RISE = 5;
// En qué parte del movimiento la figura sentada reemplaza a los huesos.
const SEATED_SHARE = 0.18;
// La cola se adelanta al cuerpo: llega antes de que aparezca la de la figura entera.
const TAIL_SHARE = 0.75;
// Si tiene que girar más que esto para rodear el cuerpo, primero se alza.
const TAIL_AROUND = 45;
const RAISED_TAIL = 82;

const BREATH_SECONDS = 3.2;
const BREATH = 0.02;
// Dormida respira más hondo: con menos, enroscada no se nota.
const SLEEPING_BREATH = 0.04;
const TAIL_SWAY_SECONDS = 2.8;

const GRAVITY = 981;
// Lo que tardan las patas de atrás en estirarse contra el piso antes de volar.
const PUSH_SECONDS = 0.05;
const LEAN = 0.7;
const LANDING_DIP = 3.2;
const LANDING_DIP_SECONDS = 0.08;

const LICK_SECONDS = 0.46;
const LICK_RAISE_SECONDS = 0.6;
// La zarpa delante de la boca, colgando, y la cabeza que baja a buscarla.
const LICKED_PAW = { at: [1.1, 16, 8.2], yaw: -16, pitch: -30, roll: 0, claws: 0 };
const LICKING_HEAD = { yaw: 8, pitch: -24, roll: 6 };

const KNEADS_PER_SECOND = 1.1;
const KNEAD_LIFT = 3;
const KNEAD_REACH = 1.6;

/** De 0 a 1 y de vuelta a 0: sube en `rise` segundos y baja igual al final. */
function envelope(time, seconds, rise) {
  return smooth(time / rise) * smooth((seconds - time) / rise);
}

/** La cola: para rodear el cuerpo se alza, gira arriba y baja; así no barre lo de al lado. */
function mixTails(from, to, share) {
  const isAround = from.some(([yaw], i) => Math.abs(to[i][0] - yaw) > TAIL_AROUND);
  if (!isAround) return mixPoses(from, to, smooth(share));
  const turned = smooth((share - 0.2) / 0.6);
  const raised = glide(share / 0.4) - glide((share - 0.6) / 0.4);
  return mixPoses(from, to, turned).map(([yaw, pitch]) => [
    yaw,
    pitch + (RAISED_TAIL - pitch) * raised,
  ]);
}

/** El giro de una zarpa en el cuarto, y no visto desde el pecho o la cadera. */
const pawYaw = (pose, paw) => pose.root.yaw + pose[PAW_TRUNKS[paw]].yaw + pose[paw].yaw;

/**
 * Pasa a otra pose, y a otro sitio si se le da `root`. Cada zarpa se queda donde pisa
 * hasta que le toca su paso, primero las de la izquierda, aunque el cuerpo ya se mueva.
 */
export function planPose(from, to, seconds, root = from.root) {
  const goal = { ...to, root };
  const turned = angleBetween(from.root.yaw, root.yaw);
  const feet = Object.keys(PAW_TRUNKS).map((paw) => {
    const start = toRoom(from.root, from[paw].at, SIZE);
    const end = toRoom(root, to[paw].at, SIZE);
    const twist = angleBetween(pawYaw(from, paw), pawYaw(goal, paw));
    return { paw, start, end, twist, step: distance(start, end) / SIZE };
  });
  const steps = feet.filter(({ step }) => step > SMALLEST_STEP).map(({ paw }) => paw);
  const length = 1 / (1 + STEP_STAGGER * Math.max(steps.length - 1, 0));

  // Cuánto espera cada uno: positivo, las patas al cuerpo; negativo, el cuerpo a las patas.
  const rise = to.pelvis.at[1] - from.pelvis.at[1];
  const lead = steps.length > 0 ? TRUNK_LEAD * clamp(rise / FULL_RISE, -1, 1) : 0;
  const after = (share, wait) =>
    clamp((share - Math.max(wait, 0)) / (1 - Math.abs(lead)), 0, 1);

  const placePaw = ({ paw, start, end, twist, step }, share, pose) => {
    const turn = steps.indexOf(paw);
    const own = turn < 0 ? share : clamp(share / length - turn * STEP_STAGGER, 0, 1);
    const eased = smooth(own);
    const lift = turn < 0 ? 0 : STEP_LIFT * Math.min(step / LONG_STEP, 1);
    const at = toBody(pose.root, mix(start, end, eased), SIZE);
    // El talón sube y baja con la cadera (`pose` ya la trae), no con el paso: si no, la pata
    // no alcanza su zarpa.
    const { heel } = pose[paw];
    return {
      ...mixPoses(from[paw], to[paw], eased),
      ...(heel === undefined ? {} : { heel }),
      at: add(at, [0, lift * Math.sin(Math.PI * own) ** 1.2, 0]),
      yaw: pawYaw(from, paw) + twist * eased - pose.root.yaw - pose[PAW_TRUNKS[paw]].yaw,
    };
  };

  return {
    seconds,
    poseAt(time) {
      const share = clamp(time / seconds, 0, 1);
      if (share === 0) return from;
      if (share === 1) return goal;
      const eased = smooth(after(share, -lead));
      // De sentada a otra pose, la cola sale después, por la misma razón.
      const tailShare = from.seated > 0 ? share - (1 - TAIL_SHARE) : share;
      const pose = {
        ...mixPoses(from, goal, eased),
        tail: mixTails(from.tail, to.tail, clamp(tailShare / TAIL_SHARE, 0, 1)),
        seated:
          from.seated * smooth(1 - share / SEATED_SHARE) +
          to.seated * smooth(1 - (1 - share) / SEATED_SHARE),
      };
      pose.root.yaw = from.root.yaw + turned * eased;
      for (const foot of feet) pose[foot.paw] = placePaw(foot, after(share, lead), pose);
      return pose;
    },
  };
}

/** Un respiro tras otro, enteros: empieza y termina con el pecho como estaba. */
function breathAt(time, seconds, depth) {
  const breaths = Math.max(Math.round(seconds / BREATH_SECONDS), 1);
  return depth * Math.sin((Math.PI * breaths * time) / seconds) ** 2;
}

/** Se queda como está: respira y, de pie, mueve la cola despacio. La cabeza va libre. */
export function planHold(from, seconds) {
  return {
    seconds,
    isHeadFree: true,
    poseAt(time) {
      const strength = envelope(time, seconds, Math.min(seconds / 2, 0.8));
      const beat = (2 * Math.PI * time) / TAIL_SWAY_SECONDS;
      return {
        ...from,
        breath: from.breath + breathAt(time, seconds, BREATH),
        tail: from.tail.map(([yaw, pitch], i) => [
          yaw + strength * 2.2 * (i + 1) * Math.sin(beat - 0.5 * i),
          pitch,
        ]),
      };
    },
  };
}

/** Duerme como está: respira hondo y nada más se mueve. */
export function planSleep(from, seconds) {
  return {
    seconds,
    poseAt: (time) => ({
      ...from,
      breath: from.breath + breathAt(time, seconds, SLEEPING_BREATH),
    }),
  };
}

/** Agachada, menea la cadera antes de saltar. */
export function planWiggle(from, seconds = 0.75) {
  return {
    seconds,
    poseAt(time) {
      const swing = envelope(time, seconds, 0.15) * Math.sin(2 * Math.PI * 3.4 * time);
      const { pelvis } = from;
      return {
        ...from,
        pelvis: {
          ...pelvis,
          at: add(pelvis.at, [0.7 * swing, 0.15 * Math.abs(swing), 0]),
          roll: pelvis.roll + 5 * swing,
        },
        tail: from.tail.map(([yaw, pitch], i) => [yaw - 5 * (i + 1) * swing, pitch]),
      };
    },
  };
}

/**
 * Salta desde donde está, ya de frente, hasta `to` ([x, alto, z]), con la gravedad de
 * verdad. `peak` es el alto al que llegan sus patas. Termina al tocar con las de adelante.
 */
export function planLeap(from, to, peak) {
  const { root } = from;
  const start = root.at;
  const across = Math.hypot(to[0] - start[0], to[2] - start[2]);

  const slack = (GRAVITY * PUSH_SECONDS) / 2;
  const speed = Math.sqrt(slack ** 2 + 2 * GRAVITY * (peak - start[1])) - slack;
  const apex = PUSH_SECONDS + speed / GRAVITY;
  const seconds = apex + Math.sqrt((2 * (peak - to[1])) / GRAVITY);

  // Mientras empuja acelera parejo; después, nada la frena de costado.
  const reached = (time) =>
    time < PUSH_SECONDS ? time ** 2 / (2 * PUSH_SECONDS) : time - PUSH_SECONDS / 2;
  const height = (time) => {
    const air = Math.max(time - PUSH_SECONDS, 0);
    return start[1] + speed * reached(time) - (GRAVITY * air ** 2) / 2;
  };
  const forward = across / reached(seconds);
  const rootAt = (time) => {
    const share = reached(time) / reached(seconds);
    const climb = speed - GRAVITY * Math.max(time - PUSH_SECONDS, 0);
    const lean = LEAN * (Math.atan2(climb, forward) / DEG_TO_RAD);
    const settled = 1 - smooth((time - apex) / (seconds - apex));
    return {
      ...root,
      at: [
        start[0] + (to[0] - start[0]) * share,
        height(time),
        start[2] + (to[2] - start[2]) * share,
      ],
      pitch: lean * smooth(time / 0.16) * (climb > 0 ? 1 : settled),
    };
  };

  const planted = ["hindLeft", "hindRight"].map((paw) => [
    paw,
    toRoom(root, from[paw].at, SIZE),
  ]);
  return {
    seconds,
    poseAt(time) {
      if (time <= 0) return from;
      const now = Math.min(time, seconds);
      const stretched = mixPoses(from, LEAP, smooth(now / 0.18));
      const landing = smooth((now - 0.5 * seconds) / (0.5 * seconds));
      const pose = { ...mixPoses(stretched, LAND, landing), root: rootAt(now) };
      // La cola sale al último: en la mesa tiene la lámpara justo detrás.
      const trailing = mixPoses(from.tail, LEAP.tail, smooth((now - 0.12) / 0.3));
      pose.tail = mixPoses(trailing, LAND.tail, landing);
      // Las de atrás no dejan el piso hasta que terminan de empujar.
      const pushed = rootAt(Math.min(now, PUSH_SECONDS));
      const release = smooth((now - PUSH_SECONDS) / 0.12);
      for (const [paw, point] of planted) {
        const at = mix(toBody(pushed, point, SIZE), pose[paw].at, release);
        pose[paw] = { ...pose[paw], at };
      }
      return pose;
    },
  };
}

/** Cae: las patas ceden con el golpe y se acomoda en la pose que sigue. */
export function planLanding(from, to, seconds = 0.5) {
  const settle = planPose(from, to, seconds);
  return {
    seconds,
    poseAt(time) {
      const pose = settle.poseAt(time);
      const beat = time / LANDING_DIP_SECONDS;
      const dip = LANDING_DIP * beat * Math.exp(1 - beat) * (1 - smooth(time / seconds));
      const lower = (part, share) => ({
        ...pose[part],
        at: add(pose[part].at, [0, -dip * share, 0]),
      });
      return {
        ...pose,
        pelvis: lower("pelvis", 0.7),
        chest: lower("chest", 1),
        head: lower("head", 1.15),
      };
    },
  };
}

/** Sentada, se lleva la zarpa a la boca y le da unos lengüetazos. */
export function planLick(from, licks) {
  const seconds = 2 * LICK_RAISE_SECONDS + licks * LICK_SECONDS;
  const lowerAt = seconds - LICK_RAISE_SECONDS;
  return {
    seconds,
    poseAt(time) {
      const up =
        smooth(time / LICK_RAISE_SECONDS) - smooth((time - lowerAt) / LICK_RAISE_SECONDS);
      if (up <= 0) return from;
      const isLicking = time > LICK_RAISE_SECONDS && time < lowerAt;
      const stroke = isLicking ? ((time - LICK_RAISE_SECONDS) / LICK_SECONDS) % 1 : 0;
      // La lengua sale abajo y sube con la cabeza; vuelve a bajar ya guardada.
      const nod = Math.sin(2 * Math.PI * stroke);
      const { frontLeft, head } = from;
      const paw = mixPoses(frontLeft, LICKED_PAW, up);
      return {
        ...from,
        lick: 1,
        frontLeft: {
          ...paw,
          at: add(paw.at, [0, -0.35 * nod, 2 * Math.sin(Math.PI * up)]),
        },
        head: {
          ...head,
          yaw: head.yaw + LICKING_HEAD.yaw * up,
          pitch: head.pitch + LICKING_HEAD.pitch * up - 6 * nod,
          roll: head.roll + LICKING_HEAD.roll * up,
        },
        tongue: isLicking ? clamp(1.6 * Math.sin(Math.PI * clamp(stroke / 0.7, 0, 1)), 0, 1) : 0,
        lids: up > 0.6 ? 0.5 : from.lids,
      };
    },
  };
}

/** Una zarpa que amasa: sube, va adelante, baja con las uñas afuera y jala. */
function kneadPaw(paw, cycle, strength) {
  const share = cycle - Math.floor(cycle);
  const inAir = share < 0.4;
  const air = share / 0.4;
  const press = (share - 0.4) / 0.6;
  const reach = inAir ? -1 + 2 * smooth(air) : 1 - 2 * smooth(press);
  const lift = inAir ? KNEAD_LIFT * Math.sin(Math.PI * air) : 0;
  const claws = inAir ? smooth((air - 0.5) / 0.5) : 1 - smooth((press - 0.6) / 0.4);
  return {
    paw: {
      ...paw,
      at: add(paw.at, [0, strength * lift, (strength * reach * KNEAD_REACH) / 2]),
      pitch: paw.pitch + strength * (inAir ? 24 * Math.sin(Math.PI * air) : 0),
      claws: claws * strength,
    },
    // Cuánto se apoya en esa zarpa: el hombro baja con ella.
    weight: inAir ? 0 : strength * Math.sin(Math.PI * press),
  };
}

/** Amasa con una zarpa y con la otra. Con `isBlissful`, a ratos saca la lengua. */
export function planKnead(from, seconds, isBlissful) {
  return {
    seconds,
    poseAt(time) {
      const strength = envelope(time, seconds, 0.6);
      const beat = time * KNEADS_PER_SECOND;
      const left = kneadPaw(from.frontLeft, beat, strength);
      const right = kneadPaw(from.frontRight, beat + 0.5, strength);
      const lean = left.weight - right.weight;
      const drop = 0.5 * (left.weight + right.weight);
      const { chest, head } = from;
      const isOut = isBlissful && time > 0.3 * seconds && time < 0.8 * seconds;
      const out = isOut ? envelope(time - 0.3 * seconds, 0.5 * seconds, 0.25) : 0;
      return {
        ...from,
        frontLeft: left.paw,
        frontRight: right.paw,
        chest: {
          ...chest,
          at: add(chest.at, [0.4 * lean, -drop, 0]),
          roll: chest.roll - 5 * lean,
        },
        head: { ...head, at: add(head.at, [0.3 * lean, -0.8 * drop, 0]), roll: head.roll - 2 * lean },
        tongue: out,
      };
    },
  };
}

/** Parpadea despacio, como cuando un gato te quiere: medio, cerrado, medio. */
export function planSlowBlink(from) {
  const seconds = 1.6;
  return {
    seconds,
    isHeadFree: true,
    poseAt(time) {
      const lids = clamp(1.9 * Math.sin((Math.PI * time) / seconds) - 0.55, 0, 1);
      return { ...from, lids: Math.max(from.lids, lids) };
    },
  };
}

/** Saca la lengua un rato, con los ojos cerrados, como en su foto. */
export function planTongue(from, seconds) {
  return {
    seconds,
    isHeadFree: true,
    poseAt(time) {
      const out = envelope(time, seconds, 0.22);
      const calm = envelope(time, seconds, 0.7);
      return {
        ...from,
        tongue: out,
        lids: Math.max(from.lids, calm),
        head: { ...from.head, pitch: from.head.pitch + 5 * calm, roll: from.head.roll + 4 * calm },
      };
    },
  };
}
