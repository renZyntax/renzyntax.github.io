// Pruebas del movimiento de /cuarto/ que corren con Node:  node --test "tests/*.test.mjs"
// Comprueban lo que pide la Fase 6 en su primer paso: la pantalla que se va escribiendo
// (static/js/room-monitor.js), los ratos en que mi avatar teclea (room-avatar.js), el
// vapor del café (room-steam.js) y los cuadros por segundo de ?medir (frameRate, en
// room-view.js). Que la página se mueva de verdad, y que quede quieta si el equipo pide
// menos movimiento, lo revisa tools/check-page.mjs en un navegador.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const JS_DIR = new URL("../static/js/", import.meta.url);
const { CODE_LINES } = await import(new URL("monitor-code.js", JS_DIR));
const monitor = await import(new URL("room-monitor.js", JS_DIR));
const avatar = await import(new URL("room-avatar.js", JS_DIR));
const steam = await import(new URL("room-steam.js", JS_DIR));
const { frameRate } = await import(new URL("room-view.js", JS_DIR));

const FRAME = 1 / 60;
const [EDITOR, ...TERMINALS] = monitor.PANELS;
const EDITOR_ROWS = monitor.rowCount(EDITOR);

// Un archivo de cuatro líneas: una con dos palabras, una vacía, una con sangría y otra.
const SMALL_FILE = [
  [[0, 3, "k"], [4, 2, "t"]],
  [],
  [[4, 3, "s"]],
  [[0, 1, "n"]],
];

/** Un azar que se repite igual en cada corrida (mulberry32). */
function createRandom(seed) {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

function press(cursor, keys, lines = SMALL_FILE) {
  const { line, column } = monitor.typeKeys(lines, cursor, keys);
  return [line, column];
}

for (const name of ["room-monitor.js", "room-avatar.js", "room-steam.js"]) {
  test(`${name} no importa nada`, () => {
    assert.doesNotMatch(readFileSync(new URL(name, JS_DIR), "utf8"), /^\s*import\b/m);
  });
}

test("pantalla: entran 36 líneas a la izquierda y 16 en cada panel de la derecha", () => {
  assert.equal(EDITOR_ROWS, 36);
  assert.deepEqual(TERMINALS.map(monitor.rowCount), [16, 16]);
  assert.ok(CODE_LINES.length >= 68, "el archivo debe alcanzar para los tres paneles");
});

test("pantalla: cada tecla escribe una letra y la línea empieza en su sangría", () => {
  assert.deepEqual(press({ line: 0, column: 0 }, 1), [0, 1]);
  assert.deepEqual(press({ line: 0, column: 0 }, 6), [0, 6]);
  assert.deepEqual(press({ line: 2, column: 0 }, 1), [2, 5]);
});

test("pantalla: al final de la línea, la tecla siguiente baja a la otra", () => {
  assert.deepEqual(press({ line: 0, column: 6 }, 1), [1, 0]);
  assert.deepEqual(press({ line: 1, column: 0 }, 1), [2, 0]);
  assert.deepEqual(press({ line: 0, column: 0 }, 6 + 1 + 1 + 2), [2, 6]);
});

test("pantalla: al terminar el archivo, sigue con el comienzo", () => {
  assert.deepEqual(press({ line: 3, column: 1 }, 1), [4, 0]);
  assert.deepEqual(press({ line: 4, column: 0 }, 5), [4, 5]);
  assert.deepEqual(monitor.visibleCode(SMALL_FILE, { line: 4, column: 3 }, 2), [
    [[0, 1, "n"]],
    [[0, 3, "k"]],
  ]);
});

test("pantalla: se ve lo escrito y nada de lo que falta", () => {
  assert.deepEqual(monitor.visibleCode(SMALL_FILE, { line: 0, column: 2 }, 3), [
    [[0, 2, "k"]],
  ]);
  assert.deepEqual(monitor.visibleCode(SMALL_FILE, { line: 0, column: 4 }, 3), [
    [[0, 3, "k"]],
  ]);
  assert.deepEqual(monitor.visibleCode(SMALL_FILE, { line: 0, column: 5 }, 3), [
    [[0, 3, "k"], [4, 1, "t"]],
  ]);
});

test("pantalla: cuando se llena, sube una línea por vez", () => {
  const rows = 3;
  let previous = monitor.visibleCode(CODE_LINES, { line: 1, column: 0 }, rows);
  for (let line = 2; line < 200; line += 1) {
    const visible = monitor.visibleCode(CODE_LINES, { line, column: 0 }, rows);
    assert.equal(visible.length, rows);
    assert.deepEqual(visible.at(-1), [], "la línea nueva empieza vacía");
    if (line > 2) assert.deepEqual(visible[0], previous[1], `línea ${line}`);
    previous = visible;
  }
});

test("pantalla quieta: las 36 primeras líneas, completas y sin cursor", () => {
  const still = monitor.stillWriting(EDITOR);

  assert.deepEqual(
    monitor.visibleCode(CODE_LINES, still, EDITOR_ROWS),
    CODE_LINES.slice(0, EDITOR_ROWS),
  );
  assert.equal(monitor.caretBox(EDITOR, CODE_LINES, still), null);
});

test("pantalla: al abrir la página ya hay código, y queda sitio para ver escribir", () => {
  const { line, column } = monitor.startWriting();

  assert.ok(line >= EDITOR_ROWS / 2 && line < EDITOR_ROWS - 4, `empieza en la línea ${line}`);
  assert.equal(column, 0);
  assert.ok(CODE_LINES[line].length > 0, "no empieza en una línea vacía");
});

test("pantalla: nada se sale de su panel, ni el cursor", () => {
  const random = createRandom(7);
  let writing = monitor.startWriting();
  for (let i = 0; i < 4000; i += 1) {
    writing = monitor.advanceWriting(CODE_LINES, writing, 0.1 * random(), true);
    const code = monitor.visibleCode(CODE_LINES, writing, EDITOR_ROWS);
    const boxes = [
      ...monitor.codeBars(EDITOR, code),
      monitor.caretBox(EDITOR, CODE_LINES, writing),
    ];
    for (const { x, y, width, height } of boxes) {
      assert.ok(width > 0 && height > 0);
      assert.ok(x > EDITOR.x && x + width < EDITOR.x + EDITOR.width, `x ${x}, ancho ${width}`);
      assert.ok(y > EDITOR.y && y + height < EDITOR.y + EDITOR.height, `y ${y}`);
    }
  }
});

test("pantalla: el cursor va justo después de lo último que se escribió", () => {
  const code = [[[4, 20, "t"]]];
  const [bar] = monitor.codeBars(EDITOR, [[[4, 9, "t"]]]);
  const caret = monitor.caretBox(EDITOR, code, { line: 0, column: 13, idleSeconds: 0 });

  assert.equal(caret.x, bar.x + bar.width);
  assert.ok(caret.y <= bar.y && caret.y + caret.height >= bar.y + bar.height);
});

test("pantalla: tecleando cambia unas 12 veces por segundo, no en cada cuadro", () => {
  let writing = monitor.startWriting();
  let changes = 0;
  for (let i = 0; i < 60 * 20; i += 1) {
    const next = monitor.advanceWriting(CODE_LINES, writing, FRAME, true);
    if (monitor.hasChanged(writing, next)) changes += 1;
    writing = next;
  }
  assert.ok(changes >= 20 * 10 && changes <= 20 * 13, `${changes} cambios en 20 s`);
});

test("pantalla: escribe lo mismo a 30, 60 o 120 cuadros por segundo", () => {
  const [at30, at60, at120] = [30, 60, 120].map((fps) => {
    let writing = monitor.startWriting();
    for (let i = 0; i < fps * 30; i += 1) {
      writing = monitor.advanceWriting(CODE_LINES, writing, 1 / fps, true);
    }
    return writing.line;
  });
  assert.ok(Math.abs(at30 - at60) <= 1 && Math.abs(at120 - at60) <= 1, `${at30} ${at60} ${at120}`);
});

test("pantalla: en las pausas no escribe y el cursor parpadea", () => {
  const start = monitor.advanceWriting(CODE_LINES, monitor.startWriting(), 1, true);
  let writing = start;
  const seen = [];
  for (let i = 0; i < 60 * 3; i += 1) {
    writing = monitor.advanceWriting(CODE_LINES, writing, FRAME, false);
    const isOn = monitor.caretBox(EDITOR, CODE_LINES, writing) !== null;
    if (seen.at(-1) !== isOn) seen.push(isOn);
  }
  assert.deepEqual([writing.line, writing.column], [start.line, start.column]);
  assert.deepEqual(seen.slice(0, 4), [true, false, true, false]);
  assert.ok(seen.length <= 7, `parpadeó ${seen.length} veces en 3 s`);

  const typing = monitor.advanceWriting(CODE_LINES, writing, FRAME, true);
  assert.notEqual(monitor.caretBox(EDITOR, CODE_LINES, typing), null, "tecleando no parpadea");
});

/** Los ratos y las pausas, en segundos, de media hora de teclado. */
function recordRhythm(seconds = 1800) {
  const random = createRandom(11);
  let rhythm = avatar.startRhythm(random);
  const spells = [{ isTyping: rhythm.isTyping, seconds: 0 }];
  for (let i = 0; i < seconds / FRAME; i += 1) {
    rhythm = avatar.advanceRhythm(rhythm, FRAME, random);
    if (rhythm.isTyping !== spells.at(-1).isTyping) {
      spells.push({ isTyping: rhythm.isTyping, seconds: 0 });
    }
    spells.at(-1).seconds += FRAME;
  }
  return spells.slice(0, -1);
}

test("mi avatar teclea por ratos y con pausas más cortas", () => {
  const spells = recordRhythm();
  const typing = spells.filter((spell) => spell.isTyping).map((spell) => spell.seconds);
  const pauses = spells.filter((spell) => !spell.isTyping).map((spell) => spell.seconds);
  const total = (list) => list.reduce((sum, seconds) => sum + seconds, 0);

  assert.ok(spells[0].isTyping, "al abrir la página, está tecleando");
  assert.ok(Math.min(...typing) >= 2 && Math.max(...typing) <= 7.1);
  assert.ok(Math.min(...pauses) >= 0.5 && Math.max(...pauses) <= 3.1);
  const share = total(typing) / (total(typing) + total(pauses));
  assert.ok(share > 0.6 && share < 0.85, `teclea el ${(share * 100).toFixed(0)} % del tiempo`);
});

test("los ratos no se repiten como un ciclo", () => {
  const lengths = recordRhythm().map((spell) => spell.seconds.toFixed(1));

  for (let period = 1; period <= 12; period += 1) {
    const repeated = lengths.slice(period, period + 24).filter((length, i) => length === lengths[i]);
    assert.ok(repeated.length < 12, `se repite cada ${period} ratos`);
  }
});

const PUFFS = Array.from({ length: steam.PUFF_COUNT }, (_, index) => index);
// Medidas de la taza en scene/room.py: el café a 2 cm del borde y 3.5 cm de radio.
const MUG_RADIUS = 0.035;
const COFFEE_DEPTH = 0.02;

test("vapor: 5 o 6 cubitos que nacen en el café, suben y se achican", () => {
  assert.ok(PUFFS.length === 5 || PUFFS.length === 6);
  for (const index of PUFFS) {
    let previous = steam.steamPuff(index, 0);
    let births = 0;
    for (let i = 1; i <= 60 * 60; i += 1) {
      const puff = steam.steamPuff(index, i * FRAME);
      if (puff.y < previous.y) {
        births += 1;
        assert.ok(previous.size < 0.002, "al llegar arriba ya casi no se ve");
        assert.ok(puff.size < 0.006, "no aparece de golpe");
        assert.ok(puff.y < 0.01, "nace en el café");
      } else if (previous.y > 0.06) {
        assert.ok(puff.size <= previous.size, "arriba solo se achica");
      }
      assert.ok(puff.size > 0 && puff.size <= 0.04, `mide ${puff.size}`);
      assert.ok(puff.y >= 0 && puff.y <= 0.3, `sube ${puff.y}`);
      previous = puff;
    }
    assert.ok(births >= 10, `el cubito ${index} nació ${births} veces en un minuto`);
  }
});

test("vapor: dentro de la taza no cruza sus paredes, y arriba se mece poco", () => {
  for (const index of PUFFS) {
    for (let i = 0; i < 60 * 60; i += 1) {
      const { x, y, z, size } = steam.steamPuff(index, i * FRAME);
      const reach = Math.max(Math.abs(x), Math.abs(z)) + size / 2;
      if (y - size / 2 < COFFEE_DEPTH) {
        assert.ok(reach <= MUG_RADIUS, `a ${y.toFixed(3)} m llega a ${reach.toFixed(3)}`);
      }
      assert.ok(reach <= 0.07, `se va a ${reach.toFixed(3)} m del centro`);
    }
  }
});

test("vapor: se mueve sin saltos", () => {
  for (const index of PUFFS) {
    let previous = steam.steamPuff(index, 0);
    for (let i = 1; i <= 60 * 60; i += 1) {
      const puff = steam.steamPuff(index, i * FRAME);
      if (puff.y >= previous.y) {
        const moved = Math.hypot(puff.x - previous.x, puff.y - previous.y, puff.z - previous.z);
        assert.ok(moved < 0.004, `se movió ${(moved * 100).toFixed(1)} cm en un cuadro`);
      }
      previous = puff;
    }
  }
});

test("frameRate: cuadros por segundo desde las horas de los últimos cuadros", () => {
  const times = (count, gap) => Array.from({ length: count }, (_, i) => 500 + i * gap);

  assert.equal(frameRate(times(61, 1000 / 60)), 60);
  assert.equal(frameRate(times(31, 1000 / 30)), 30);
  assert.equal(frameRate(times(121, 1000 / 120)), 120);
  assert.equal(frameRate([500]), 0);
  assert.equal(frameRate([]), 0);
});
