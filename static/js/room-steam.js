// Función pura para el vapor del café de /workspace/: cubitos que nacen en la taza, suben
// meciéndose y se achican hasta desaparecer. Las medidas van en metros.
// Sin dependencias ni acceso al DOM para poder probarla directo con Node.

export const PUFF_COUNT = 5;

const RISE_SECONDS = 3.6;
const RISE_HEIGHT = 0.27;
const PUFF_SIZE = 0.025;
// Un lado de 0 no se puede dibujar: las cuentas de la luz dividirían entre 0.
const MIN_SIZE = 0.0004;
// Parte de la subida en la que el cubito crece, todavía dentro de la taza.
const GROWTH = 0.18;
const START_REACH = 0.014;
const SWAY = 0.026;

/** Un número de 0 a 1 que parece al azar, pero es siempre el mismo para cada semilla. */
function noise(seed) {
  const value = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return value - Math.floor(value);
}

/**
 * Lugar y lado de un cubito de vapor a los `seconds` segundos, desde el centro del café.
 * Cada uno sube a su paso y en cada subida se mece distinto: así no se nota un ciclo.
 * Con menos `strength` (de 0 a 1) los cubitos se achican, para apagar el vapor de a pocos.
 */
export function steamPuff(index, seconds, strength = 1) {
  const riseSeconds = RISE_SECONDS * (0.85 + 0.3 * noise(index));
  const rises = seconds / riseSeconds + index / PUFF_COUNT;
  const rise = Math.floor(rises);
  const progress = rises - rise;

  const seed = PUFF_COUNT * (rise + 1) + index;
  const start = START_REACH * (2 * noise(seed + 0.3) - 1);
  const swing = Math.sin(2 * Math.PI * (progress * 1.3 + noise(seed + 0.6)));
  // La cámara mira en diagonal: sumar en x lo que se resta en z es ir de lado a lado.
  const side = start + SWAY * progress * swing;

  const scale =
    progress < GROWTH ? progress / GROWTH : (1 - progress) / (1 - GROWTH);
  return {
    x: side,
    y: RISE_HEIGHT * progress,
    z: -side,
    size: Math.max(PUFF_SIZE * scale * strength, MIN_SIZE),
  };
}
