// Pruebas del salto de Stella que corren con Node:  node --test "tests/*.test.mjs"
// Comprueban los cálculos puros de static/js/stella-path.js: qué línea le toca según el
// scroll, hacia dónde mira, cuánto dura el salto, desde dónde empieza y por dónde va
// en el aire.
// Los valores esperados se calcularon aparte, con Python.
// Alturas y distancias en px; hacia abajo es positivo.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const MODULE_URL = new URL("../static/js/stella-path.js", import.meta.url);
const stellaPath = await import(MODULE_URL);

const TOLERANCE = 1e-3;

// Una página de 3000 px en una pantalla de 800: el scroll llega hasta 2200.
const VIEWPORT_HEIGHT = 800;
const PAGE_HEIGHT = 3000;
const LAST_SCROLL = PAGE_HEIGHT - VIEWPORT_HEIGHT;
// Las alturas de sus cuatro líneas, de arriba abajo.
const LINES = [300, 900, 1500, 2400];

function assertClose(actual, expected, label, tolerance = TOLERANCE) {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `${label}: ${actual} debía ser ≈ ${expected}`,
  );
}

// La altura de lectura en la página de ejemplo.
function getHeight(scrollTop) {
  return stellaPath.readingHeight(scrollTop, VIEWPORT_HEIGHT, PAGE_HEIGHT);
}

// Recorre la página por los scrolls dados y devuelve las líneas por las que pasa Stella.
function followScroll(scrolls, firstLine) {
  const visited = [firstLine];
  for (const scrollTop of scrolls) {
    const line = stellaPath.pickLine(LINES, getHeight(scrollTop), visited.at(-1));
    if (line !== visited.at(-1)) visited.push(line);
  }
  return visited;
}

test("stella-path.js no importa nada", () => {
  assert.doesNotMatch(readFileSync(MODULE_URL, "utf8"), /^\s*import\b/m);
});

test("la holgura es de 24 px y el salto sube 36 px", () => {
  assert.equal(stellaPath.LINE_SLACK, 24);
  assert.equal(stellaPath.LEAP_HEIGHT, 36);
});

// Qué parte de la página tiene delante el lector.

test("readingHeight: arriba del todo es 0", () => {
  assertClose(getHeight(0), 0, "sin bajar");
});

test("readingHeight: con el rebote de iOS, arriba, sigue en 0", () => {
  assertClose(getHeight(-60), 0, "scroll negativo");
});

test("readingHeight: baja con el scroll, desde el 30 % de la pantalla", () => {
  assertClose(getHeight(1), 241.2545, "1 px");
  assertClose(getHeight(1100), 1620, "a la mitad");
});

test("readingHeight: al final del scroll llega al final de la página", () => {
  assertClose(getHeight(LAST_SCROLL), PAGE_HEIGHT, "al final");
  assertClose(stellaPath.readingHeight(50, 900, 950), 950, "una página apenas más alta");
});

test("readingHeight: con el rebote de iOS, abajo, no se pasa de una pantalla", () => {
  assertClose(getHeight(LAST_SCROLL + 60), 3060, "60 px pasado del final");
});

test("readingHeight: una página sin scroll da 0", () => {
  assertClose(stellaPath.readingHeight(0, 900, 700), 0, "más baja que la pantalla");
  assertClose(stellaPath.readingHeight(0, 900, 900), 0, "igual a la pantalla");
  assertClose(stellaPath.readingHeight(12, 900, 900), 0, "igual, con rebote");
});

// Qué línea le toca.

// [caso, altura de lectura, línea en la que está, línea que le toca]
const PICK_CASES = [
  ["antes de la primera línea, la primera", 100, 0, 0],
  ["al bajar, no cambia apenas pasa la línea", 900, 0, 0],
  ["al bajar, no cambia dentro de la holgura", 923, 0, 0],
  ["al bajar, cambia al pasar la holgura", 924, 0, 1],
  ["al subir, no cambia dentro de la holgura", 877, 1, 1],
  ["al subir, cambia al pasar la holgura", 876, 1, 0],
  ["en medio de una sección, se queda", 1200, 1, 1],
  ["al bajar de golpe, va directo a la última", 2600, 0, 3],
  ["al bajar de golpe, la holgura es la de la siguiente", 1505, 0, 2],
  ["al subir de golpe, va directo a la que toca", 950, 3, 1],
  ["de vuelta arriba, la primera", 0, 3, 0],
];

for (const [label, height, current, expected] of PICK_CASES) {
  test(`pickLine: ${label}`, () => {
    assert.equal(stellaPath.pickLine(LINES, height, current), expected);
  });
}

test("pickLine: con altura 0 vuelve a la primera aunque las líneas estén arriba", () => {
  assert.equal(stellaPath.pickLine([5, 20], 0, 1), 0);
});

test("al bajar y subir de a pocos pasa por cada línea una sola vez", () => {
  const scrolls = Array.from({ length: LAST_SCROLL / 20 + 1 }, (_, index) => index * 20);

  assert.deepEqual(followScroll(scrolls, 0), [0, 1, 2, 3]);
  assert.deepEqual(followScroll(scrolls.toReversed(), 3), [3, 2, 1, 0]);
});

test("si el dedo tiembla en el borde de una línea, no va y viene", () => {
  // La altura 924, donde cambia a la línea 1, cae cerca de los 545 px de scroll.
  const scrolls = Array.from({ length: 40 }, (_, index) => 545 + (index % 2 ? 10 : -10));

  assert.deepEqual(followScroll(scrolls, 0), [0, 1]);
});

// El salto.

test("leapDuration: más lejos, más largo, entre 480 y 900 ms", () => {
  assert.equal(stellaPath.leapDuration(0, 0), 480);
  assert.equal(stellaPath.leapDuration(30, 20), 480);
  assert.equal(stellaPath.leapDuration(300, 0), 657);
  assert.equal(stellaPath.leapDuration(-300, 400), 738);
  assert.equal(stellaPath.leapDuration(0, -1200), 900);
});

test("leapFacing: mira hacia donde salta", () => {
  assert.equal(stellaPath.leapFacing(-180, "left"), "right");
  assert.equal(stellaPath.leapFacing(-180, "right"), "right");
  assert.equal(stellaPath.leapFacing(180, "right"), "left");
  assert.equal(stellaPath.leapFacing(180, "left"), "left");
});

test("leapFacing: si cae derecho, sigue mirando al mismo lado", () => {
  for (const startX of [0, 0.4, -0.4]) {
    assert.equal(stellaPath.leapFacing(startX, "right"), "right", `a ${startX} px`);
    assert.equal(stellaPath.leapFacing(startX, "left"), "left", `a ${startX} px`);
  }
});

test("visibleStart: si se ve desde dónde sale, no cambia", () => {
  assert.equal(stellaPath.visibleStart(-300, 500, 800), -300);
  assert.equal(stellaPath.visibleStart(250, 100, 800), 250);
});

test("visibleStart: si no se ve, entra por el borde de la pantalla", () => {
  assert.equal(stellaPath.visibleStart(-2000, 500, 800), -596, "por arriba");
  assert.equal(stellaPath.visibleStart(2000, 500, 800), 300, "por abajo");
});

// [caso, inicio, lo más alto que sube, algunos pasos: [índice, x, y, pitch]]
const LEAP_CASES = [
  ["baja hacia la izquierda", [180, -620], -656, [
    [0, 180, -620, 0],
    [1, 172.5, -634.0713, -20.8333],
    [3, 157.5, -651.8039, -35.7355],
    [6, 135, -652.3781, 33.7616],
    [12, 90, -559.8375, 50],
    [18, 45, -342.3781, 50],
    [21, 22.5, -186.8039, 45],
    [23, 7.5, -65.7379, 28.3333],
    [24, 0, 0, 20],
  ]],
  ["sube hacia la derecha", [-180, 540], -36, [
    [0, -180, 540, 0],
    [1, -172.5, 481.5625, -20.8333],
    [3, -157.5, 374.0625, -50],
    [6, -135, 236.25, -50],
    [12, -90, 45, -50],
    [18, -45, -33.75, -26.5651],
    [21, -22.5, -30.9375, 34.0582],
    [23, -7.5, -13.4375, 28.3333],
    [24, 0, 0, 20],
  ]],
  ["baja derecho", [0, -300], -336, [
    [0, 0, -300, 0],
    [1, 0, -311.1374, -20.8333],
    [3, 0, -327.246, -50],
    [6, 0, -335.9932, 50],
    [12, 0, -297.9909, 50],
    [18, 0, -185.9932, 50],
    [21, 0, -102.246, 45],
    [23, 0, -36.1374, 28.3333],
    [24, 0, 0, 20],
  ]],
];

for (const [label, [startX, startY], apex, samples] of LEAP_CASES) {
  test(`leapSteps: ${label}`, () => {
    const steps = stellaPath.leapSteps(startX, startY);

    assert.equal(steps.length, 25);
    steps.forEach((step, index) => {
      assert.deepEqual(Object.keys(step).sort(), ["offset", "pitch", "x", "y"]);
      assertClose(step.offset, index / 24, `offset del paso ${index}`);
      assert.ok(Math.abs(step.pitch) <= 50, `el paso ${index} se inclina ${step.pitch}°`);
    });
    for (const [index, x, y, pitch] of samples) {
      assertClose(steps[index].x, x, `x del paso ${index}`);
      assertClose(steps[index].y, y, `y del paso ${index}`);
      assertClose(steps[index].pitch, pitch, `pitch del paso ${index}`);
    }
    const highest = Math.min(...steps.map(step => step.y));
    assert.ok(
      highest >= apex && highest < apex + 1,
      `lo más alto fue ${highest} y debía quedar junto a ${apex}`,
    );
  });
}
