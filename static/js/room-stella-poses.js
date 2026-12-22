// Las poses clave de Stella en /workspace/: números sueltos que room-stella-body.js convierte
// en el lugar de cada pieza. Van en centímetros de ella, que mira a +Z con el piso en
// y = 0. De las patas se da el tobillo (a 1.2 de la planta) y, en las de atrás, cuánto
// levanta el talón (`heel`). La cola va por tramos: [yaw, pitch] de cada uno.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const ANKLE = 1.2;

const mirror = ([x, y, z]) => [-x, y, z];

/** Una pose entera desde lo que la distingue; lo que va a pares se refleja. */
function createPose({ front, frontRight, hind, hindRight, seated = 0, ...parts }) {
  const paw = { yaw: 0, pitch: 0, roll: 0, claws: 0 };
  const hindPaw = { yaw: 0, pitch: 0, heel: 65 };
  const right = (own, left) => own ?? { ...left, at: mirror(left.at), yaw: -(left.yaw ?? 0) };
  return {
    seated,
    root: { at: [0, 0, 0], yaw: 0, pitch: 0, pivot: 10 },
    lids: 0,
    tongue: 0,
    lick: 0,
    breath: 0,
    ...parts,
    pelvis: { yaw: 0, pitch: 0, roll: 0, ...parts.pelvis },
    chest: { yaw: 0, pitch: 0, roll: 0, ...parts.chest },
    head: { yaw: 0, pitch: 0, roll: 0, ...parts.head },
    frontLeft: { ...paw, ...front },
    frontRight: { ...paw, ...right(frontRight, front) },
    hindLeft: { ...hindPaw, ...hind },
    hindRight: { ...hindPaw, ...right(hindRight, hind) },
  };
}

/** De pie, como en sus fotos: el lomo en arco, las patas largas y la cola en alto. */
export const STAND = createPose({
  pelvis: { at: [0, 13.4, -5], pitch: 14 },
  chest: { at: [0, 12.7, 4.9], pitch: -8 },
  head: { at: [0, 18.4, 9.7] },
  front: { at: [1.9, ANKLE, 6] },
  hind: { at: [2.1, ANKLE, -7.2] },
  tail: [[0, 20], [0, 38], [0, 55], [0, 68], [0, 72], [0, 62], [0, 45]],
});

/** De pie en un sitio chico, como la mesa o su cama: las cuatro patas juntas. */
export const PERCH = createPose({
  pelvis: { at: [0, 13.8, -4], pitch: 24 },
  chest: { at: [0, 13.1, 4.2], pitch: -12 },
  head: { at: [0, 18.8, 8.8] },
  front: { at: [1.8, ANKLE, 4.6] },
  hind: { at: [2, ANKLE, -2.6] },
  tail: [[0, 40], [0, 64], [0, 80], [0, 88], [0, 86], [0, 74], [0, 56]],
});

/** Sentada con huesos: calza con la figura entera, que la va reemplazando al llegar. */
export const SIT = createPose({
  seated: 1,
  pelvis: { at: [0, 5.2, -4.6], pitch: 55 },
  chest: { at: [0, 12.2, 3], pitch: 40 },
  head: { at: [0, 19.4, 3.8] },
  front: { at: [1.85, 1.17, 6.15] },
  hind: { at: [2.95, 1.17, 3.75], heel: 4 },
  tail: [[60, -28], [129, -21], [150, -2], [166, -1], [179, -1], [192, -1], [208, -1]],
});

/** Se estira: el pecho abajo, las patas adelante y la cadera y la cola arriba. */
export const STRETCH = createPose({
  pelvis: { at: [0, 13.4, -6.4], pitch: -28 },
  chest: { at: [0, 5.6, 2.6], pitch: -8 },
  head: { at: [0, 9.6, 8.6], pitch: 14 },
  front: { at: [2.3, ANKLE, 12] },
  hind: { at: [2.2, ANKLE, -7.2], heel: 60 },
  tail: [[0, 45], [0, 62], [0, 78], [0, 88], [0, 84], [0, 66], [0, 40]],
});

/** Agachada, a punto de saltar: mira a dónde va. */
export const CROUCH = createPose({
  pelvis: { at: [0, 7.2, -5.2], pitch: 18 },
  chest: { at: [0, 8.6, 4.6], pitch: 18 },
  head: { at: [0, 14.6, 8.2], pitch: 32 },
  front: { at: [1.9, ANKLE, 6.4] },
  hind: { at: [2.4, ANKLE, -4], heel: 28 },
  tail: [[0, -30], [0, -18], [0, -6], [0, 0], [0, 6], [0, 10], [0, 12]],
});

/** Agachada en la mesa: con la cola en alto y hacia adelante, por la lámpara de atrás. */
export const DESK_CROUCH = {
  ...CROUCH,
  tail: [[0, 48], [0, 78], [0, 98], [0, 112], [0, 118], [0, 112], [0, 100]],
};

/** En el aire, estirada: las patas de adelante buscan dónde caer. */
export const LEAP = createPose({
  pelvis: { at: [0, 11.6, -5.8], pitch: 6 },
  chest: { at: [0, 12.4, 5.6], pitch: 10 },
  head: { at: [0, 17.4, 11.4], pitch: 0 },
  front: { at: [1.8, 6.4, 13.6], pitch: 10 },
  hind: { at: [2, 4.4, -13.4], heel: 78, pitch: -60 },
  tail: [[0, 8], [0, 12], [0, 14], [0, 14], [0, 12], [0, 8], [0, 4]],
});

/** Al caer: el peso adelante y las patas de atrás recogidas, por llegar. */
export const LAND = createPose({
  pelvis: { at: [0, 12.4, -4.4], pitch: -14 },
  chest: { at: [0, 9.8, 5.2], pitch: -6 },
  head: { at: [0, 15.6, 10.2], pitch: 4 },
  front: { at: [1.9, ANKLE, 7] },
  hind: { at: [2.2, 3.6, -4.6], heel: 50, pitch: -20 },
  tail: [[0, 30], [0, 44], [0, 52], [0, 50], [0, 40], [0, 26], [0, 12]],
});

/** Amasando: echada sobre las patas de atrás, con los ojos cerrados de gusto. */
export const KNEAD = createPose({
  pelvis: { at: [0, 6.8, -5.4], pitch: 26 },
  chest: { at: [0, 10.4, 3.8], pitch: 14 },
  head: { at: [0, 16.2, 8], pitch: -12 },
  front: { at: [2, ANKLE, 7.6] },
  hind: { at: [2.8, ANKLE, -1.6], heel: 10 },
  tail: [[24, -34], [52, -14], [78, -2], [98, 0], [114, 0], [128, 0], [140, 0]],
  lids: 1,
});

/** Amasando en su cama: la cola descansa sobre el borde, que es redondo y más alto. */
export const BED_KNEAD = {
  ...KNEAD,
  tail: [[24, -10], [70, 0], [106, 0], [118, 0], [128, 0], [139, 0], [150, 0]],
};

/**
 * Enroscada en su cama: el lomo sobre un círculo, con la cabeza encima de las zarpas y la
 * cola alrededor. Las patas se hunden un poco en el cojín.
 */
export const CURL = createPose({
  pelvis: { at: [-1.3, 3.7, -5], yaw: 105, pitch: 6 },
  chest: { at: [4.9, 4.6, 1.8], yaw: -20 },
  head: { at: [0.4, 3.6, 5.2], yaw: -112, pitch: -6, roll: 14 },
  front: { at: [0.6, ANKLE, 5.2], yaw: -60 },
  frontRight: { at: [-0.6, ANKLE, 3], yaw: -50 },
  hind: { at: [1.4, ANKLE, -4.2], yaw: -55, heel: 4 },
  hindRight: { at: [-2.4, ANKLE, 0.6], yaw: -105, heel: 4 },
  tail: [[148, -42], [173, -34], [198, -14], [223, 0], [248, 0], [273, 0], [298, 0]],
  lids: 1,
  breath: 0.06,
});
