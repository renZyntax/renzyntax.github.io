// Sigue el scroll en las páginas con varias secciones para que Stella salte de una
// línea separadora a otra. Con prefers-reduced-motion: reduce, se queda quieta.

import {
  leapDuration,
  leapSteps,
  pickLine,
  readingHeight,
  visibleStart,
} from "./stella-path.js";

const SEP_LINE_OFFSET = 59;
const WAKE_MS = 240;
const CROUCH_MS = 140;
const LAND_MS = 170;
const SLEEP_DELAY_MS = 5000;

/** Espera la cantidad indicada de milisegundos. */
function wait(ms) {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

function initStella() {
  const stella = document.querySelector(".stella");
  const body = stella?.querySelector(".stella-body");
  const firstLine = document.querySelector(".sep");
  const lines = firstLine
    ? [firstLine, ...document.querySelectorAll(".sec + .sec")]
    : [];

  if (!stella || !body || lines.length < 2) return;

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let currentLine = 0;
  let isLeaping = false;
  let frameId = null;
  let sleepTimer = null;

  /** Mide la altura de cada línea en coordenadas del documento. */
  function measureLines() {
    return lines.map(
      (element, index) =>
        element.getBoundingClientRect().top +
        window.scrollY +
        (index === 0 ? SEP_LINE_OFFSET : 0),
    );
  }

  /** Calcula qué línea le toca a Stella según el scroll actual. */
  function targetLine() {
    const height = readingHeight(
      window.scrollY,
      window.innerHeight,
      document.documentElement.scrollHeight,
    );
    return pickLine(measureLines(), height, currentLine);
  }

  /** Indica si alguna parte de Stella sigue dentro de la pantalla. */
  function isOnScreen() {
    const rect = stella.getBoundingClientRect();
    return (
      rect.bottom > 0 &&
      rect.top < window.innerHeight &&
      rect.right > 0 &&
      rect.left < window.innerWidth
    );
  }

  function cancelSleep() {
    if (sleepTimer !== null) {
      clearTimeout(sleepTimer);
      sleepTimer = null;
    }
  }

  function scheduleSleep() {
    cancelSleep();
    sleepTimer = setTimeout(() => {
      sleepTimer = null;
      stella.dataset.pose = "sleep";
    }, SLEEP_DELAY_MS);
  }

  /** Ejecuta la secuencia completa: despertar, agacharse, saltar, aterrizar y dormir. */
  async function leap() {
    isLeaping = true;
    cancelSleep();
    try {
      if (isOnScreen()) {
        if (stella.dataset.pose === "sleep") {
          stella.dataset.pose = "awake";
          await wait(WAKE_MS);
          if (reducedMotion.matches) {
            scheduleSleep();
            return;
          }
        }
        await body.animate(
          [{ transform: "scale(1, 1)" }, { transform: "scale(1.06, 0.86)" }],
          { duration: CROUCH_MS, easing: "ease-in" },
        ).finished;
      }

      if (reducedMotion.matches) {
        scheduleSleep();
        return;
      }

      const nextLine = targetLine();
      if (nextLine === currentLine) {
        scheduleSleep();
        return;
      }

      const from = stella.getBoundingClientRect();
      lines[nextLine].append(stella);
      currentLine = nextLine;
      const to = stella.getBoundingClientRect();

      const startX = from.left - to.left;
      const startY = visibleStart(
        from.top - to.top,
        to.top,
        window.innerHeight,
      );
      const goingRight = startX < 0;
      const sign = goingRight ? 1 : -1;
      const keyframes = leapSteps(startX, startY).map(
        ({ offset, x, y, pitch }) => ({
          offset,
          transform: `translate(${x}px, ${y}px) rotate(${sign * pitch}deg)`,
        }),
      );

      if (goingRight) {
        stella.dataset.facing = "right";
      } else {
        delete stella.dataset.facing;
      }
      stella.dataset.pose = "leap";

      await stella.animate(keyframes, {
        duration: leapDuration(startX, startY),
        easing: "linear",
      }).finished;

      stella.dataset.pose = "land";
      await body.animate(
        [{ transform: "scale(1.08, 0.84)" }, { transform: "scale(1, 1)" }],
        { duration: LAND_MS, easing: "ease-out" },
      ).finished;

      delete stella.dataset.facing;
      stella.dataset.pose = "awake";
      scheduleSleep();
    } finally {
      isLeaping = false;
    }

    check();
  }

  /** Revisa si Stella debe cambiar de línea. */
  function check() {
    if (isLeaping || reducedMotion.matches) return;
    if (targetLine() !== currentLine) {
      leap();
    }
  }

  /** Programa una revisión en el siguiente cuadro, sin acumular llamadas. */
  function scheduleCheck() {
    if (frameId !== null) return;
    frameId = requestAnimationFrame(() => {
      frameId = null;
      check();
    });
  }

  window.addEventListener("scroll", scheduleCheck, { passive: true });
  window.addEventListener("resize", scheduleCheck, { passive: true });
  check();
}

initStella();
