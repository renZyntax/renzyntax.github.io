// Funciones puras para lo que hace mi avatar en /cuarto/: por ahora, los ratos en que
// teclea, que marcan cuándo se escribe en la pantalla.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const TYPING_SECONDS = { min: 2.5, max: 6.5 };
const PAUSE_SECONDS = { min: 0.7, max: 2.6 };

function pickSeconds({ min, max }, random) {
  return min + (max - min) * random();
}

/** Empieza tecleando. `random` da un número de 0 a 1, como Math.random. */
export function startRhythm(random) {
  return { isTyping: true, secondsLeft: pickSeconds(TYPING_SECONDS, random) };
}

/** El rato que toca después de esos segundos: teclear, pausa, teclear… */
export function advanceRhythm({ isTyping, secondsLeft }, seconds, random) {
  if (seconds < secondsLeft) {
    return { isTyping, secondsLeft: secondsLeft - seconds };
  }
  const range = isTyping ? PAUSE_SECONDS : TYPING_SECONDS;
  return {
    isTyping: !isTyping,
    secondsLeft: pickSeconds(range, random) - (seconds - secondsLeft),
  };
}
