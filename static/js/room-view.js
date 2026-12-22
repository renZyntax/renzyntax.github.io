// Funciones puras para la cámara, el encuadre, los dos fondos y los cuadros por segundo
// de /workspace/.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const DEG_TO_RAD = Math.PI / 180;

export const BASE_AZIMUTH = 45;
export const BASE_POLAR = 54.74;
export const MAX_AZIMUTH_OFFSET = 6;
export const MAX_POLAR_OFFSET = 3;

export const THEMES = {
  night: {
    label: "Fondo: noche",
    keyColor: "#a9b8e8",
    keyIntensity: 0.9,
    skyColor: "#4a6a9c",
    groundColor: "#0b1a2a",
    hemisphereIntensity: 0.55,
    environmentIntensity: 0.12,
    windowGlass: "#1d3b53",
    lampBulb: 2.5,
    lampLight: 1.6,
    monitorLight: 0.35,
    screenGlow: 1.0,
  },
  light: {
    label: "Fondo: claro",
    keyColor: "#fff4e6",
    keyIntensity: 2.3,
    skyColor: "#ffffff",
    groundColor: "#cfcac0",
    hemisphereIntensity: 0.8,
    environmentIntensity: 0.45,
    windowGlass: "#9cc6e4",
    lampBulb: 0,
    lampLight: 0,
    monitorLight: 0,
    screenGlow: 0.7,
  },
};

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

/** Alterna entre el fondo de noche y el claro. */
export function nextTheme(theme) {
  return theme === "night" ? "light" : "night";
}

/** Convierte la posición del cursor en la ventana en el giro de cámara en grados. */
export function pointerOffset(x, y, width, height) {
  if (width <= 0 || height <= 0) {
    return { azimuth: 0, polar: 0 };
  }
  const nx = clamp((x / width) * 2 - 1, -1, 1);
  const ny = clamp((y / height) * 2 - 1, -1, 1);
  return {
    azimuth: nx * MAX_AZIMUTH_OFFSET,
    polar: ny * MAX_POLAR_OFFSET,
  };
}

/** Acerca un valor a su meta con suavizado exponencial. */
export function approach(current, target, seconds, rate) {
  return target + (current - target) * Math.exp(-rate * seconds);
}

/** Posición relativa [x, y, z] de la cámara desde azimut, polar (grados) y distancia. */
export function cameraOffset(azimuthDeg, polarDeg, distance) {
  const theta = azimuthDeg * DEG_TO_RAD;
  const phi = polarDeg * DEG_TO_RAD;
  const sinPhi = Math.sin(phi);
  return [
    distance * sinPhi * Math.sin(theta),
    distance * Math.cos(phi),
    distance * sinPhi * Math.cos(theta),
  ];
}

/** Semiancho y semialto proyectados de las esquinas de una caja desde un ángulo. */
export function projectedHalfSize(corners, center, azimuthDeg, polarDeg) {
  const theta = azimuthDeg * DEG_TO_RAD;
  const phi = polarDeg * DEG_TO_RAD;
  const rightX = Math.cos(theta);
  const rightZ = -Math.sin(theta);
  const upX = -Math.cos(phi) * Math.sin(theta);
  const upY = Math.sin(phi);
  const upZ = -Math.cos(phi) * Math.cos(theta);

  let halfWidth = 0;
  let halfHeight = 0;
  for (const [x, y, z] of corners) {
    const dx = x - center[0];
    const dy = y - center[1];
    const dz = z - center[2];
    halfWidth = Math.max(halfWidth, Math.abs(dx * rightX + dz * rightZ));
    halfHeight = Math.max(halfHeight, Math.abs(dx * upX + dy * upY + dz * upZ));
  }
  return { halfWidth, halfHeight };
}

/** Mayor semiancho y semialto proyectados en los 9 ángulos extremos del giro. */
export function fitHalfSize(corners, center) {
  let halfWidth = 0;
  let halfHeight = 0;
  for (const dAzimuth of [-MAX_AZIMUTH_OFFSET, 0, MAX_AZIMUTH_OFFSET]) {
    for (const dPolar of [-MAX_POLAR_OFFSET, 0, MAX_POLAR_OFFSET]) {
      const size = projectedHalfSize(
        corners,
        center,
        BASE_AZIMUTH + dAzimuth,
        BASE_POLAR + dPolar,
      );
      halfWidth = Math.max(halfWidth, size.halfWidth);
      halfHeight = Math.max(halfHeight, size.halfHeight);
    }
  }
  return { halfWidth, halfHeight };
}

/** Semialto del frustum ortográfico con margen para que el cuarto entre entero. */
export function frustumHalfHeight({ halfWidth, halfHeight }, aspect, margin = 1.06) {
  return margin * Math.max(halfHeight, halfWidth / aspect);
}

/** Cuadros por segundo desde las horas (ms) de los últimos cuadros dibujados. */
export function frameRate(times) {
  if (times.length < 2) return 0;
  return Math.round(((times.length - 1) * 1000) / (times.at(-1) - times[0]));
}
