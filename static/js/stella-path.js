// Funciones puras para el recorrido y el salto de Stella entre líneas.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const RAD_TO_DEG = 180 / Math.PI;
const STELLA_HEIGHT = 96;
const MIN_LEAP_MS = 480;
const MAX_LEAP_MS = 900;
const LEAP_STEPS = 24;
const MAX_PITCH = 50;
const LANDING_PITCH = 20;

export const LINE_SLACK = 24;
export const LEAP_HEIGHT = 36;

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

/** Altura de la página que tienes delante según el scroll y el tamaño de la ventana. */
export function readingHeight(scrollTop, viewportHeight, pageHeight) {
  const range = pageHeight - viewportHeight;
  if (scrollTop <= 0 || range <= 0) {
    return 0;
  }
  const progress = Math.min(scrollTop / range, 1);
  return scrollTop + viewportHeight * (0.3 + 0.7 * progress);
}

/** Línea que le toca a Stella según la altura de lectura, con holgura en el borde. */
export function pickLine(lines, height, current) {
  if (height <= 0) {
    return 0;
  }
  let target = 0;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i] <= height) {
      target = i;
    }
  }
  if (target > current && height < lines[current + 1] + LINE_SLACK) {
    return current;
  }
  if (target < current && height > lines[current] - LINE_SLACK) {
    return current;
  }
  return target;
}

/** Hacia dónde mira Stella en el salto según su desplazamiento horizontal. */
export function leapFacing(startX, facing) {
  if (Math.abs(startX) < 1) {
    return facing;
  }
  return startX < 0 ? "right" : "left";
}

/** Duración del salto en ms según la distancia recorrida. */
export function leapDuration(distanceX, distanceY) {
  const distance = Math.hypot(distanceX, distanceY);
  return clamp(Math.round(380 + 16 * Math.sqrt(distance)), MIN_LEAP_MS, MAX_LEAP_MS);
}

/** Desplazamiento vertical inicial limitado al borde por donde entra Stella. */
export function visibleStart(startY, landingTop, viewportHeight) {
  return clamp(startY, -(landingTop + STELLA_HEIGHT), viewportHeight - landingTop);
}

/** Pasos del arco de salto desde (startX, startY) hasta (0, 0), con su inclinación. */
export function leapSteps(startX, startY) {
  const apex = Math.min(startY, 0) - LEAP_HEIGHT;
  const a = startY - apex;
  const b = -apex;
  const sqrtA = Math.sqrt(a);
  const top = sqrtA / (sqrtA + Math.sqrt(b));
  const horizontal = Math.abs(startX);
  const steps = [];

  for (let i = 0; i <= LEAP_STEPS; i += 1) {
    const t = i / LEAP_STEPS;
    const x = startX * (1 - t) || 0;
    const y = apex + a * ((t - top) / top) ** 2 || 0;
    const slopeY = (2 * a * (t - top)) / top ** 2;
    let pitch = clamp(
      Math.atan2(slopeY, horizontal) * RAD_TO_DEG,
      -MAX_PITCH,
      MAX_PITCH,
    );
    if (t < 0.1) {
      pitch *= t / 0.1;
    } else if (t > 0.85) {
      const k = (t - 0.85) / 0.15;
      pitch = pitch * (1 - k) + LANDING_PITCH * k;
    }
    steps.push({ offset: t, x, y, pitch: pitch || 0 });
  }
  return steps;
}
