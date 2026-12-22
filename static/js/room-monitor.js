// Funciones puras para el monitor de /workspace/: sus tres paneles, el código que se va
// escribiendo en el primero y su cursor. Las medidas son px de la textura.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

export const SCREEN_WIDTH = 512;
export const SCREEN_HEIGHT = 288;
export const TITLE_HEIGHT = 8;

const MARGIN = 8;
const GAP = 8;
const PAD_X = 8;
const PAD_Y = 6;
const CHAR_WIDTH = 3;
const BAR_HEIGHT = 4;
const LINE_STEP = 7;
// Más grande que una letra: en la página, la pantalla se ve tres o cuatro veces más chica.
const CARET_WIDTH = 6;
const CARET_HEIGHT = 6;

// Dos letras cada 1/12 de segundo: se lee como alguien que teclea rápido, y la textura
// solo se vuelve a subir 12 veces por segundo.
const STROKE_SECONDS = 1 / 12;
const KEYS_PER_STROKE = 2;
const BLINK_SECONDS = 1;

// Al abrir la página ya hay 26 líneas escritas: la siguiente es una función.
const FIRST_LINE = 26;

const COLUMN_WIDTH = (SCREEN_WIDTH - MARGIN * 2 - GAP) / 2;
const FULL_HEIGHT = SCREEN_HEIGHT - MARGIN * 2;
const HALF_HEIGHT = (FULL_HEIGHT - GAP) / 2;
const RIGHT_X = MARGIN + COLUMN_WIDTH + GAP;

/** El layout dwindle de kitty: a la izquierda, el panel activo, donde se escribe. */
export const PANELS = [
  {
    x: MARGIN,
    y: MARGIN,
    width: COLUMN_WIDTH,
    height: FULL_HEIGHT,
    borderColor: "#00ffff",
    titleColor: "#00ffff",
  },
  {
    x: RIGHT_X,
    y: MARGIN,
    width: COLUMN_WIDTH,
    height: HALF_HEIGHT,
    borderColor: "#ff3333",
    titleColor: "#125461",
  },
  {
    x: RIGHT_X,
    y: MARGIN + HALF_HEIGHT + GAP,
    width: COLUMN_WIDTH,
    height: HALF_HEIGHT,
    borderColor: "#ff3333",
    titleColor: "#125461",
  },
];

function rowTop(panel, row) {
  return panel.y + TITLE_HEIGHT + PAD_Y + row * LINE_STEP;
}

/** La línea que toca; al terminar el archivo, sigue con el comienzo. */
function codeLine(lines, index) {
  return lines[index % lines.length];
}

/** Columnas donde empieza y termina el texto de una línea; una vacía, en 0. */
function lineSpan(line) {
  if (line.length === 0) return { start: 0, end: 0 };
  const [lastColumn, lastLength] = line.at(-1);
  return { start: line[0][0], end: lastColumn + lastLength };
}

/** Líneas de código que entran en un panel. */
export function rowCount(panel) {
  const freeHeight = panel.height - TITLE_HEIGHT - PAD_Y * 2 - BAR_HEIGHT;
  return Math.floor(freeHeight / LINE_STEP) + 1;
}

/** Lo escrito al abrir la página. */
export function startWriting() {
  return { line: FIRST_LINE, column: 0, elapsed: 0, idleSeconds: 0 };
}

/** El panel lleno y sin cursor, para cuando el equipo pide menos movimiento. */
export function stillWriting(panel) {
  return {
    line: rowCount(panel) - 1,
    column: Infinity,
    elapsed: 0,
    idleSeconds: BLINK_SECONDS / 2,
  };
}

/** Línea y columna después de esas teclas; al final de una línea, la tecla es Enter. */
export function typeKeys(lines, { line, column }, keys) {
  for (let i = 0; i < keys; i += 1) {
    const { start, end } = lineSpan(codeLine(lines, line));
    if (column < end) {
      column = Math.max(column, start) + 1;
    } else {
      line += 1;
      column = 0;
    }
  }
  return { line, column };
}

/** Lo escrito después de esos segundos, que pudieron ser tecleando o en pausa. */
export function advanceWriting(lines, writing, seconds, isTyping) {
  if (!isTyping) {
    return { ...writing, idleSeconds: writing.idleSeconds + seconds };
  }
  const elapsed = writing.elapsed + seconds;
  const strokes = Math.floor(elapsed / STROKE_SECONDS);
  return {
    ...typeKeys(lines, writing, strokes * KEYS_PER_STROKE),
    elapsed: elapsed - strokes * STROKE_SECONDS,
    idleSeconds: 0,
  };
}

/** El cursor se queda encendido al teclear y parpadea en las pausas. */
function isCaretOn({ idleSeconds }) {
  return idleSeconds % BLINK_SECONDS < BLINK_SECONDS / 2;
}

/** Indica si hay que volver a dibujar la pantalla. */
export function hasChanged(before, after) {
  return (
    before.line !== after.line ||
    before.column !== after.column ||
    isCaretOn(before) !== isCaretOn(after)
  );
}

/** Las líneas que se ven: hasta `rows`, y la última, solo hasta donde va escrita. */
export function visibleCode(lines, { line, column }, rows) {
  const visible = [];
  for (let index = Math.max(0, line - rows + 1); index < line; index += 1) {
    visible.push(codeLine(lines, index));
  }
  const written = codeLine(lines, line)
    .filter(([start]) => start < column)
    .map(([start, length, token]) => [start, Math.min(length, column - start), token]);
  return [...visible, written];
}

/** Las barras de un panel, una por pieza de código, recortadas a su ancho. */
export function codeBars(panel, code) {
  const left = panel.x + PAD_X;
  const right = panel.x + panel.width - PAD_X;
  return code.flatMap((line, row) =>
    line
      .map(([column, length, token]) => {
        const x = left + column * CHAR_WIDTH;
        const width = Math.min(length * CHAR_WIDTH, right - x);
        return { x, y: rowTop(panel, row), width, height: BAR_HEIGHT, token };
      })
      .filter((bar) => bar.width > 0),
  );
}

/** El cursor, justo después de lo escrito; null mientras está apagado. */
export function caretBox(panel, lines, writing) {
  if (!isCaretOn(writing)) return null;
  const { start } = lineSpan(codeLine(lines, writing.line));
  const row = Math.min(writing.line, rowCount(panel) - 1);
  const x = panel.x + PAD_X + Math.max(writing.column, start) * CHAR_WIDTH;
  return {
    x: Math.min(x, panel.x + panel.width - PAD_X - CARET_WIDTH),
    y: rowTop(panel, row) - (CARET_HEIGHT - BAR_HEIGHT) / 2,
    width: CARET_WIDTH,
    height: CARET_HEIGHT,
  };
}
