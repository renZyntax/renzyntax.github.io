// Funciones puras para la sombra de Stella en /workspace/: dónde cae sobre cada cosa que pisa
// y qué tan oscura, según lo alto que va. Cada una lleva encima una lámina de su mismo
// tamaño donde se dibuja: así la sombra no se corta en el borde de la alfombra ni sigue en
// el aire al pasar el de la mesa.
// Sin acceso al DOM para poder probarlas directo con Node.

import { toRoom } from "./room-stella-body.js";
import { BED, DESK, ROOM, RUG } from "./room-stella-path.js";
import { SIZE, clamp } from "./room-stella-walk.js";

// El cojín es redondo: las esquinas de esta caja quedan escondidas dentro del borde.
const CUSHION_REACH = 16;
const [BED_X, BED_Z] = BED.center;

/** Lo que pisa: de dónde a dónde va y qué tan alto queda, en centímetros del cuarto. */
export const GROUNDS = [
  { x: ROOM.x, z: ROOM.z, height: 0 },
  { x: RUG.x, z: RUG.z, height: RUG.height },
  { x: DESK.x, z: DESK.z, height: DESK.height },
  {
    x: [BED_X - CUSHION_REACH, BED_X + CUSHION_REACH],
    z: [BED_Z - CUSHION_REACH, BED_Z + CUSHION_REACH],
    height: BED.height,
  },
];

// Cuánto sale la sombra más allá de su cadera y de su pecho, y hacia cada costado.
const REACH_ALONG = 15.5;
const REACH_ACROSS = 17;
// El alto de su lomo cuando está sentada, con la sombra entera, y lo que puede subir desde
// ahí hasta que ya no hace sombra.
const SEATED_HEIGHT = 13;
const FADE_HEIGHT = 40;
// Si lo que pisa le queda más alto que ella, no le hace sombra. La alfombra sube 2 cm y sí
// la recibe desde el piso.
const STEP_UP = 3;
const STEP_FADE = 5;

/** Qué tan oscura cae sobre algo, de 0 a 1. */
function shadowStrength(feet, back, height) {
  const isUnder = clamp(1 + (feet - height + STEP_UP) / STEP_FADE, 0, 1);
  return isUnder * clamp(1 - (back - height - SEATED_HEIGHT) / FADE_HEIGHT, 0, 1);
}

/**
 * Su sombra sobre algo que pisa: qué tan oscura cae y la matriz de 3 × 3, fila por fila,
 * que pasa un punto del cuarto, [x, z] en metros, a su lugar en la textura. Va a lo largo
 * de su lomo, de la cadera al pecho.
 */
export function shadowOn({ height }, { root, pelvis, chest }) {
  const [hipX, hipY, hipZ] = toRoom(root, pelvis.at, SIZE);
  const [chestX, chestY, chestZ] = toRoom(root, chest.at, SIZE);
  const yaw = Math.atan2(chestX - hipX, chestZ - hipZ);
  const [sin, cos] = [Math.sin(yaw), Math.cos(yaw)];
  const center = [(hipX + chestX) / 200, (hipZ + chestZ) / 200];

  const length = (Math.hypot(chestX - hipX, chestZ - hipZ) + 2 * REACH_ALONG) / 100;
  const width = (2 * REACH_ACROSS) / 100;
  const across = [cos / width, -sin / width];
  const along = [sin / length, cos / length];
  const middle = ([x, z]) => 0.5 - x * center[0] - z * center[1];
  return {
    strength: shadowStrength(root.at[1], (hipY + chestY) / 2, height),
    matrix: [...across, middle(across), ...along, middle(along), 0, 0, 1],
  };
}
