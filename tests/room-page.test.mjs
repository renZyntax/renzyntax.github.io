// Pruebas de /workspace/ que corren con Node:  node --test "tests/*.test.mjs"
// Comprueban lo que pide la especificación del 2026-12-17: el script de
// templates/workspace.html que elige el fondo antes de pintar, el onerror que avisa si un
// módulo no baja y las funciones puras de static/js/room-view.js (los dos fondos, el giro
// con el cursor y el encuadre).
// Los valores esperados de la cámara se calcularon aparte, con Python.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import vm from "node:vm";

const PROJECT = path.resolve(import.meta.dirname, "..");
const TEMPLATE = readFileSync(path.join(PROJECT, "templates", "workspace.html"), "utf8");
const ROOM_VIEW_PATH = path.join(PROJECT, "static", "js", "room-view.js");
const roomView = await import(new URL("../static/js/room-view.js", import.meta.url));

// Un <script> sin atributos: el que elige el fondo antes de pintar.
const PLAIN_SCRIPT = /<script>([\s\S]*?)<\/script>/g;
// El onerror del <script> que pide room.js.
const MODULE_ERROR = /<script type="module"[^>]*\bonerror="([^"]*)"/;
const TOLERANCE = 1e-4;

const THEME_COLORS = ["keyColor", "skyColor", "groundColor", "windowGlass"];
const THEME_NUMBERS = [
  "keyIntensity",
  "hemisphereIntensity",
  "environmentIntensity",
  "lampBulb",
  "lampLight",
  "monitorLight",
  "screenGlow",
];

// Las 8 esquinas del cubo de 0 a 1, con su centro.
const UNIT_CUBE = [0, 1].flatMap(x => [0, 1].flatMap(y => [0, 1].map(z => [x, y, z])));
const CUBE_CENTER = [0.5, 0.5, 0.5];

function getThemeScript() {
  const [match] = [...TEMPLATE.matchAll(PLAIN_SCRIPT)];
  return match?.[1] ?? "";
}

// Corre el script del fondo en un navegador falso. Devuelve el tema que dejó en
// document.documentElement.dataset.theme y lo que guardó en localStorage.
function runThemeScript({ search = "", stored = null, prefersDark = false, storage = "works" } = {}) {
  const dataset = {};
  const saved = [];
  const sandbox = {
    location: { search, href: `http://localhost:9466/workspace/${search}` },
    matchMedia: query => ({
      media: query,
      matches: prefersDark && query.replaceAll(" ", "") === "(prefers-color-scheme:dark)",
    }),
    document: {
      documentElement: {
        dataset,
        setAttribute(name, value) {
          if (name === "data-theme") dataset.theme = String(value);
        },
      },
    },
    URL,
    URLSearchParams,
  };
  if (storage === "throws on access") {
    // Así se porta Safari con las cookies bloqueadas: solo nombrarlo lanza un error.
    Object.defineProperty(sandbox, "localStorage", {
      get() {
        throw new Error("SecurityError: localStorage no está disponible");
      },
    });
  } else {
    sandbox.localStorage = {
      getItem(key) {
        if (storage === "throws on read") throw new Error("SecurityError: no se puede leer");
        return key === "room-theme" ? stored : null;
      },
      setItem(key, value) {
        saved.push([key, value]);
      },
    };
  }
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(getThemeScript(), sandbox);
  return { theme: dataset.theme, saved };
}

function assertClose(actual, expected, label, tolerance = TOLERANCE) {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `${label}: ${actual} debía ser ≈ ${expected}`,
  );
}

function assertOffset(offset, azimuth, polar) {
  assertClose(offset.azimuth, azimuth, "azimuth");
  assertClose(offset.polar, polar, "polar");
}

function assertPoint(point, expected) {
  assert.equal(point.length, 3);
  expected.forEach((value, index) => assertClose(point[index], value, `eje ${index}`));
}

function assertHalfSize(size, halfWidth, halfHeight) {
  assertClose(size.halfWidth, halfWidth, "halfWidth");
  assertClose(size.halfHeight, halfHeight, "halfHeight");
}

// Que vaya en <head> y antes de los estilos se revisa en la página generada, porque el
// <head> lo arma templates/base.html: test_theme_script_runs_before_styles, en
// tests/test_room_page.py.
test("la plantilla del cuarto trae un solo <script> sin atributos: el del fondo", () => {
  const scripts = [...TEMPLATE.matchAll(PLAIN_SCRIPT)];

  assert.equal(scripts.length, 1, "debe haber un solo <script> sin atributos");
});

// [caso, navegador falso, fondo esperado]
const THEME_CASES = [
  ["?theme=light gana a lo guardado y al modo oscuro", { search: "?theme=light", stored: "night", prefersDark: true }, "light"],
  ["?theme=night gana a lo guardado y al modo claro", { search: "?theme=night", stored: "light" }, "night"],
  ["?theme= junto a otros parámetros", { search: "?view=desk&theme=light", prefersDark: true }, "light"],
  ["lo guardado gana al modo oscuro", { stored: "light", prefersDark: true }, "light"],
  ["lo guardado gana al modo claro", { stored: "night" }, "night"],
  ["sin nada guardado, el modo oscuro da noche", { prefersDark: true }, "night"],
  ["sin nada guardado, el modo claro da claro", {}, "light"],
  ["un ?theme= inválido se ignora", { search: "?theme=purple", stored: "light", prefersDark: true }, "light"],
  ["un valor guardado inválido se ignora", { stored: "blue", prefersDark: true }, "night"],
  ["si leer localStorage lanza, sigue el modo del equipo", { storage: "throws on read", prefersDark: true }, "night"],
  ["si nombrar localStorage lanza, sigue el modo del equipo", { storage: "throws on access" }, "light"],
  ["?theme= vale aunque localStorage lance", { search: "?theme=night", storage: "throws on access" }, "night"],
];

for (const [label, browser, expected] of THEME_CASES) {
  test(`fondo: ${label}`, () => {
    assert.equal(runThemeScript(browser).theme, expected);
  });
}

test("fondo: el ?theme= de la dirección no se guarda", () => {
  assert.deepEqual(runThemeScript({ search: "?theme=light", prefersDark: true }).saved, []);
});

// Si room.js o algo que importa no baja, room.js no llega a correr y no puede avisar él.
// Que el navegador llame a este onerror lo revisa tools/check-page.mjs.
test("si un módulo no baja, el estado de carga pasa a decir el aviso de la página", () => {
  const status = { textContent: "Cargando mi workspace…", dataset: { failure: "No se pudo." } };
  const body = { dataset: {} };
  const getElementById = id => (id === "room-status" ? status : null);

  vm.runInNewContext(TEMPLATE.match(MODULE_ERROR)?.[1] ?? "", { document: { body, getElementById } });

  assert.equal(status.textContent, "No se pudo.");
  assert.equal(body.dataset.error, "module");
});

test("room-view.js no importa nada", () => {
  assert.doesNotMatch(readFileSync(ROOM_VIEW_PATH, "utf8"), /^\s*import\b/m);
});

test("la cámara parte de 45° y 54.74°, y gira hasta 6° y 3°", () => {
  assert.equal(roomView.BASE_AZIMUTH, 45);
  assert.equal(roomView.BASE_POLAR, 54.74);
  assert.equal(roomView.MAX_AZIMUTH_OFFSET, 6);
  assert.equal(roomView.MAX_POLAR_OFFSET, 3);
});

test("THEMES: noche y claro, con sus etiquetas, sus vidrios y sus luces", () => {
  const { THEMES } = roomView;

  assert.deepEqual(Object.keys(THEMES).sort(), ["light", "night"]);
  assert.equal(THEMES.night.label, "Fondo: noche");
  assert.equal(THEMES.light.label, "Fondo: claro");
  assert.equal(THEMES.night.windowGlass, "#1d3b53");
  assert.equal(THEMES.light.windowGlass, "#9cc6e4");
  for (const [name, theme] of Object.entries(THEMES)) {
    for (const key of THEME_COLORS) {
      assert.match(String(theme[key]), /^#[0-9a-f]{6}$/, `${name}.${key} debe ser "#rrggbb"`);
    }
    for (const key of THEME_NUMBERS) {
      assert.ok(Number.isFinite(theme[key]) && theme[key] >= 0, `${name}.${key} debe ser un número ≥ 0`);
    }
  }
  for (const key of ["lampBulb", "lampLight", "monitorLight"]) {
    assert.equal(THEMES.light[key], 0, `de día, ${key} va apagado`);
    assert.ok(THEMES.night[key] > 0, `de noche, ${key} va encendido`);
  }
});

test("nextTheme alterna entre noche y claro", () => {
  assert.equal(roomView.nextTheme("night"), "light");
  assert.equal(roomView.nextTheme("light"), "night");
});

test("pointerOffset: el centro de la ventana no gira", () => {
  assertOffset(roomView.pointerOffset(500, 300, 1000, 600), 0, 0);
});

test("pointerOffset: de un borde al otro, de −6° a 6° y de −3° a 3°", () => {
  assertOffset(roomView.pointerOffset(1000, 300, 1000, 600), 6, 0);
  assertOffset(roomView.pointerOffset(0, 0, 1000, 600), -6, -3);
  assertOffset(roomView.pointerOffset(500, 600, 1000, 600), 0, 3);
  assertOffset(roomView.pointerOffset(250, 450, 1000, 600), -3, 1.5);
});

test("pointerOffset: fuera de la ventana, se recorta", () => {
  assertOffset(roomView.pointerOffset(-200, 900, 1000, 600), -6, 3);
  assertOffset(roomView.pointerOffset(1500, -50, 1000, 600), 6, -3);
});

test("pointerOffset: con ancho o alto 0, no gira", () => {
  assertOffset(roomView.pointerOffset(10, 10, 0, 600), 0, 0);
  assertOffset(roomView.pointerOffset(10, 10, 800, 0), 0, 0);
});

test("approach se acerca a la meta como una exponencial", () => {
  assertClose(roomView.approach(0, 10, 1 / 8, 8), 6.3212, "un octavo de segundo");
  assertClose(roomView.approach(3, 7, 0, 6), 3, "sin tiempo");
  assertClose(roomView.approach(3, 7, 100, 6), 7, "mucho tiempo");
});

test("cameraOffset: la vista de base mira el cuarto en diagonal", () => {
  assertPoint(roomView.cameraOffset(45, 54.74, 1), [0.57735, 0.57735, 0.57735]);
});

test("cameraOffset: en los ejes", () => {
  assertPoint(roomView.cameraOffset(0, 90, 10), [0, 0, 10]);
  assertPoint(roomView.cameraOffset(90, 90, 2), [2, 0, 0]);
  assertPoint(roomView.cameraOffset(30, 0, 5), [0, 5, 0]);
});

test("projectedHalfSize: el cubo unitario de frente, a 45° y desde la vista de base", () => {
  assertHalfSize(roomView.projectedHalfSize(UNIT_CUBE, CUBE_CENTER, 0, 90), 0.5, 0.5);
  assertHalfSize(roomView.projectedHalfSize(UNIT_CUBE, CUBE_CENTER, 45, 90), 0.70711, 0.5);
  assertHalfSize(roomView.projectedHalfSize(UNIT_CUBE, CUBE_CENTER, 45, 54.74), 0.70711, 0.81647);
});

test("fitHalfSize: el mayor de los 9 ángulos, componente a componente", () => {
  // Un palo sobre x: lo más ancho sale a 39° y lo más alto, a 51° y 51.74°.
  const stick = [[-1, 0, 0], [1, 0, 0]];
  assertHalfSize(roomView.fitHalfSize(stick, [0, 0, 0]), 0.77715, 0.48123);
  assertHalfSize(roomView.fitHalfSize(UNIT_CUBE, CUBE_CENTER), 0.70711, 0.83047);
});

test("frustumHalfHeight: el margen sobre el lado que manda", () => {
  assertClose(roomView.frustumHalfHeight({ halfWidth: 2, halfHeight: 1 }, 1), 2.12, "aspecto 1");
  assertClose(roomView.frustumHalfHeight({ halfWidth: 2, halfHeight: 1 }, 4), 1.06, "aspecto 4");
  assertClose(roomView.frustumHalfHeight({ halfWidth: 2, halfHeight: 1 }, 1, 1), 2, "sin margen");
});
