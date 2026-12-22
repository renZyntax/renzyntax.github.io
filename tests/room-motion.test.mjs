// Pruebas del movimiento de /cuarto/ que corren con Node:  node --test "tests/*.test.mjs"
// Comprueban lo que pide la Fase 6 en sus dos primeros pasos: la pantalla que se va
// escribiendo (static/js/room-monitor.js), lo que hace mi avatar y cuándo
// (room-avatar.js), que su brazo llegue a la taza y a la boca sin atravesar nada
// (room-arm.js, con los modelos de static/models/), el vapor del café (room-steam.js) y
// los cuadros por segundo de ?medir (frameRate, en room-view.js). Que la página se mueva
// de verdad, y que quede quieta si el equipo pide menos movimiento, lo revisa
// tools/check-page.mjs en un navegador.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const JS_DIR = new URL("../static/js/", import.meta.url);
const MODELS_DIR = new URL("../static/models/", import.meta.url);
const THREE = await import(
  new URL("../static/vendor/three/build/three.core.js", import.meta.url)
);
const { CODE_LINES } = await import(new URL("monitor-code.js", JS_DIR));
const monitor = await import(new URL("room-monitor.js", JS_DIR));
const avatar = await import(new URL("room-avatar.js", JS_DIR));
const { placeAvatar } = await import(new URL("room-arm.js", JS_DIR));
const steam = await import(new URL("room-steam.js", JS_DIR));
const view = await import(new URL("room-view.js", JS_DIR));
const { frameRate } = view;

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

for (const name of ["room-monitor.js", "room-avatar.js", "room-arm.js", "room-steam.js"]) {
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

/** Lo que hace mi avatar en cada cuadro, desde que se abre la página. */
function* playAvatar(seconds, seed = 21) {
  const random = createRandom(seed);
  let state = avatar.startAvatar(random);
  for (let i = 0; i < seconds / FRAME; i += 1) {
    yield { state, pose: avatar.avatarPose(state), time: i * FRAME };
    state = avatar.advanceAvatar(state, FRAME, random);
  }
}

/** Los cuadros de sus primeros sorbos, con un segundo antes y otro después. */
function recordSips(seconds = 100, seed = 21) {
  const frames = [...playAvatar(seconds, seed)];
  const isSipping = frames.map(({ state }) => state.sipSeconds !== null);
  return frames.filter((_, i) => isSipping.slice(Math.max(i - 60, 0), i + 60).includes(true));
}

test("mi avatar toma café a cada rato, siempre desde una pausa, y no teclea mientras", () => {
  const sips = [];
  let previous = null;
  for (const { state, time } of playAvatar(3600)) {
    if (state.sipSeconds !== null) {
      assert.ok(!avatar.isTyping(state), "teclea con la taza en la mano");
      if (previous.sipSeconds === null) sips.push({ start: time });
      sips.at(-1).end = time;
      assert.ok(!state.rhythm.isTyping, "soltó el teclado a media línea");
    } else if (previous?.sipSeconds != null) {
      assert.ok(avatar.isTyping(state), "al dejar la taza, vuelve a teclear");
    }
    previous = state;
  }
  assert.ok(sips[0].start >= 4 && sips[0].start <= 14, `el primero, a los ${sips[0].start} s`);
  assert.ok(sips.length > 40, `${sips.length} sorbos en una hora`);
  sips.slice(0, -1).forEach(({ start, end }, i) => {
    const wait = sips[i + 1].start - end;
    assert.ok(end - start > 5 && end - start < 8, `un sorbo de ${end - start} s`);
    assert.ok(wait >= 22 && wait <= 58, `esperó ${wait} s`);
  });
});

test("mi avatar teclea con las dos manos, a destiempo, y en las pausas las deja quietas", () => {
  const taps = { leftTap: 0, rightTap: 0 };
  const seen = { together: 0, frames: 0 };
  let typed = 0;
  let quiet = 0;
  let previous = null;
  for (const { state, pose } of playAvatar(600)) {
    quiet = avatar.isTyping(state) ? 0 : quiet + FRAME;
    if (avatar.isTyping(state)) typed += FRAME;
    for (const hand of ["leftTap", "rightTap"]) {
      const { lift, shift } = pose[hand];
      assert.ok(lift >= 0 && lift <= 9, `los dedos a ${lift}°: bajo 0 atraviesan las teclas`);
      assert.ok(Math.abs(shift) <= 0.02, `la mano se corrió ${shift} m`);
      if (quiet > 0.5) assert.deepEqual([lift, Math.abs(shift)], [0, 0], "se mueve en la pausa");
      if (previous && lift > 2 && previous[hand].lift <= 2) taps[hand] += 1;
    }
    if (avatar.isTyping(state)) {
      seen.frames += 1;
      if (Math.abs(pose.leftTap.lift - pose.rightTap.lift) < 1) seen.together += 1;
    }
    previous = pose;
  }
  for (const count of Object.values(taps)) {
    assert.ok(count / typed > 4 && count / typed < 6, `${count / typed} teclas por segundo`);
  }
  assert.ok(seen.together / seen.frames < 0.4, "las dos manos suben a la vez");
});

test("el vapor se apaga antes de que levante la taza y vuelve cuando la deja", () => {
  let sawSteamBack = false;
  for (const { state, pose } of recordSips()) {
    assert.ok(pose.steam >= 0 && pose.steam <= 1);
    if (pose.carry > 0) assert.equal(pose.steam, 0, "echa vapor sin la taza");
    if (state.sipSeconds === null && pose.steam === 1) sawSteamBack = true;
  }
  assert.ok(sawSteamBack);
  const sizes = PUFFS.map((index) => steam.steamPuff(index, 1.3, 0.001).size);
  assert.ok(sizes.every((size) => size > 0 && size < 0.001), "apagado, no se ve ni mide 0");
});

/** Las mallas de un .glb: dónde va cada nodo, sus vértices y sus triángulos. */
function readModel(name) {
  const file = readFileSync(new URL(name, MODELS_DIR));
  const jsonBytes = file.readUInt32LE(12);
  const gltf = JSON.parse(file.toString("utf8", 20, 20 + jsonBytes));
  const read = (index, width) => {
    const { bufferView, byteOffset = 0, componentType, count } = gltf.accessors[index];
    const start = 28 + jsonBytes + (gltf.bufferViews[bufferView].byteOffset ?? 0) + byteOffset;
    const Numbers = { 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }[componentType];
    const bytes = file.subarray(start, start + count * width * Numbers.BYTES_PER_ELEMENT);
    return new Numbers(new Uint8Array(bytes).buffer);
  };
  return Object.fromEntries(gltf.nodes.map(({ name: node, mesh, translation = [0, 0, 0] }) => {
    const [{ attributes, indices }] = gltf.meshes[mesh].primitives;
    const numbers = read(attributes.POSITION, 3);
    const corners = Array.from({ length: numbers.length / 3 }, (_, i) =>
      new THREE.Vector3().fromArray(numbers, i * 3));
    const unique = new Map(corners.map((corner) => [corner.toArray().join(), corner]));
    return [node, { translation, corners, indices: read(indices, 1), points: [...unique.values()] }];
  }));
}

const ROOM = readModel("cuarto.glb");
const BODY = readModel("avatar.glb");
const JOINTS = Object.fromEntries(
  Object.entries(BODY).map(([name, { translation }]) => [name, translation]),
);
const inRoom = ({ translation, points }) =>
  points.map((point) => point.clone().add(new THREE.Vector3(...translation)));
const MUG_BOX = new THREE.Box3().setFromPoints(inRoom(ROOM.mug));
const MUG_SIZE = (() => {
  const { min, max } = MUG_BOX;
  const radius = (max.z - min.z) / 2;
  return { base: [min.x + radius, min.y, min.z + radius], height: max.y - min.y, radius };
})();
const REST = { joints: JOINTS, mug: MUG_SIZE };
const MUG_BASE = new THREE.Vector3(...MUG_SIZE.base);
// Los vértices de lo que se mueve, desde el punto sobre el que gira.
const MOVING = {
  ...Object.fromEntries(
    Object.entries(BODY).filter(([name]) => name !== "body").map(([name, { points }]) => [name, points]),
  ),
  mug: inRoom(ROOM.mug).map((point) => point.sub(MUG_BASE)),
};

const toTurn = ({ turn }) => new THREE.Quaternion(...turn);
/** Pasa puntos de una parte al cuarto, igual que lo hace Three.js en la página. */
function putInRoom(points, place) {
  const turn = toTurn(place);
  const move = new THREE.Vector3(...place.position);
  return points.map((point) => point.clone().applyQuaternion(turn).add(move));
}

test("quieto, mi avatar y su taza quedan tal como salen del modelo", () => {
  const places = placeAvatar(REST, avatar.STILL_POSE);

  assert.deepEqual(Object.keys(places).sort(), Object.keys(MOVING).sort());
  for (const [name, place] of Object.entries(places)) {
    const rest = name === "mug" ? MUG_SIZE.base : JOINTS[name];
    const gap = new THREE.Vector3(...place.position).distanceTo(new THREE.Vector3(...rest));
    assert.ok(gap < 1e-9, `${name} se corrió ${gap} m`);
    assert.ok(toTurn(place).angleTo(new THREE.Quaternion()) < 1e-6, `${name} giró`);
  }
});

test("los huesos no se estiran y las manos no se sueltan de los brazos", () => {
  const span = (a, b) => new THREE.Vector3(...a).distanceTo(new THREE.Vector3(...b));
  for (const { pose } of recordSips()) {
    const places = placeAvatar(REST, pose);
    for (const side of ["left", "right"]) {
      const [arm, forearm, hand] = ["arm", "forearm", "hand"].map((part) => `${side}_${part}`);
      for (const [from, to] of [[arm, forearm], [forearm, hand]]) {
        const bone = new THREE.Vector3(...JOINTS[to]).sub(new THREE.Vector3(...JOINTS[from]));
        const [end] = putInRoom([bone], places[from]);
        const gap = end.distanceTo(new THREE.Vector3(...places[to].position));
        assert.ok(gap < 1e-6, `${to} quedó a ${gap} m de ${from}`);
      }
      const length = span(JOINTS[arm], JOINTS[forearm]) + span(JOINTS[forearm], JOINTS[hand]);
      const reach = span(places[arm].position, places[hand].position);
      assert.ok(reach < 0.98 * length, `el brazo, estirado al ${(100 * reach) / length} %`);
    }
  }
});

test("la taza va pegada a la mano y, al tomar, su borde toca la boca", () => {
  const middle = new THREE.Vector3(0, MUG_SIZE.height / 2, 0);
  const rim = MOVING.mug.filter(({ y }) => y > MUG_SIZE.height - 0.001);
  // La boca, en la cara: 3 cm sobre el cuello y 12 cm delante de él.
  const mouth = new THREE.Vector3(0, 0.03, -0.12);
  let grip = null;
  let sipped = 0;
  for (const { pose } of recordSips()) {
    const places = placeAvatar(REST, pose);
    if (pose.carry > 0) {
      const [center] = putInRoom([middle], places.mug);
      const inHand = center
        .sub(new THREE.Vector3(...places.right_hand.position))
        .applyQuaternion(toTurn(places.right_hand).invert());
      grip ??= inHand;
      assert.ok(inHand.distanceTo(grip) < 0.001, "la taza se corre en la mano");
    } else {
      assert.deepEqual(places.mug.position, MUG_SIZE.base, "la taza se mueve sola");
    }
    if (pose.tilt === 1) {
      sipped += 1;
      const [lips] = putInRoom([mouth], places.head);
      const gap = Math.min(...putInRoom(rim, places.mug).map((point) => point.distanceTo(lips)));
      assert.ok(gap < 0.015, `el borde quedó a ${(gap * 100).toFixed(1)} cm de la boca`);
      const up = new THREE.Vector3(0, 1, 0).applyQuaternion(toTurn(places.mug));
      assert.ok(up.y < 0.95 && up.z > 0, "la taza no se inclina hacia él");
    }
  }
  assert.ok(sipped > 30, `solo tomó ${sipped} cuadros`);
});

const cellKey = (a, b) => `${Math.floor(a * 100 + 1e-4)},${Math.floor(b * 100 + 1e-4)}`;

/** Tramos llenos de la cabeza a lo largo de z, por cada cubito de 1 cm en (x, y). */
function readHeadColumns() {
  const { corners, indices } = BODY.head;
  const columns = new Map();
  for (let i = 0; i < indices.length; i += 6) {
    // Dos triángulos seguidos son una cara: se toman las que miran a lo largo de z.
    const box = new THREE.Box3().setFromPoints(
      Array.from(indices.subarray(i, i + 6), (index) => corners[index]),
    );
    if (box.max.z - box.min.z > 1e-5) continue;
    const key = cellKey(box.min.x, box.min.y);
    columns.set(key, [...(columns.get(key) ?? []), box.min.z].sort((a, b) => a - b));
  }
  return columns;
}

/** El valor extremo de una medida por cada cubito que tocan los puntos. */
function mapCells(points, keyOf, valueOf, pick) {
  const cells = new Map();
  for (const point of points) {
    for (const [da, db] of [[0, 0], [-0.01, 0], [0, -0.01], [-0.01, -0.01]]) {
      const key = keyOf(point, da, db);
      cells.set(key, pick(cells.get(key) ?? valueOf(point), valueOf(point)));
    }
  }
  return cells;
}

test("el brazo y la taza no atraviesan nada en todo el sorbo", () => {
  const lamp = new THREE.Box3().setFromPoints([...inRoom(ROOM.lamp), ...inRoom(ROOM.lamp_bulb)]);
  const desk = new THREE.Box3().setFromPoints(inRoom(ROOM.desk));
  const onDesk = mapCells(
    [...inRoom(ROOM.mouse), ...inRoom(ROOM.keyboard)],
    ({ x, z }, dx, dz) => cellKey(x + dx, z + dz),
    ({ y }) => y,
    Math.max,
  );
  const chest = mapCells(
    inRoom(BODY.body).filter(({ y }) => y > 0.8),
    ({ x, y }, dx, dy) => cellKey(x + dx, y + dy),
    ({ z }) => z,
    Math.min,
  );
  const head = readHeadColumns();
  assert.ok(head.size > 200 && [...head.values()].every(({ length }) => length % 2 === 0));

  /** Cuánto se mete un punto en cada cosa, en metros. */
  function depths(point, headPlace) {
    const { x, y, z } = point;
    const isOverDesk = z < desk.max.z && x > desk.min.x && x < desk.max.x;
    const local = point
      .clone()
      .sub(new THREE.Vector3(...headPlace.position))
      .applyQuaternion(toTurn(headPlace).invert());
    const spans = head.get(cellKey(local.x, local.y)) ?? [];
    const inHead = spans.map((start, i) =>
      i % 2 === 0 ? Math.min(local.z - start, spans[i + 1] - local.z) : 0);
    return {
      "la mesa": isOverDesk && y > 0.7 ? desk.max.y - y : 0,
      "el mouse o el teclado": isOverDesk ? (onDesk.get(cellKey(x, z)) ?? 0) - y : 0,
      "la lámpara": lamp.containsPoint(point) ? lamp.max.z - z : 0,
      "la cabeza": Math.max(...inHead, 0),
      "el pecho": z < 1.05 ? z - (chest.get(cellKey(x, y)) ?? Infinity) : 0,
    };
  }

  // Los labios se apoyan en el borde: por eso la taza puede entrar algo más de medio cm.
  const allowed = { mug: 0.007, right_hand: 0.002, right_forearm: 0.002 };
  for (const { state, pose } of recordSips(45)) {
    const places = placeAvatar(REST, pose);
    for (const [name, limit] of Object.entries(allowed)) {
      for (const point of putInRoom(MOVING[name], places[name])) {
        for (const [thing, depth] of Object.entries(depths(point, places.head))) {
          const at = `a los ${state.sipSeconds?.toFixed(2)} s del sorbo`;
          assert.ok(depth <= limit, `${name} entra ${(depth * 100).toFixed(1)} cm en ${thing} ${at}`);
        }
      }
    }
  }
});

test("nada salta: en un cuadro, ninguna parte se mueve más de 2.5 cm", () => {
  const corners = Object.fromEntries(
    Object.entries(MOVING).map(([name, points]) => {
      const { min, max } = new THREE.Box3().setFromPoints(points);
      return [name, [min, max, new THREE.Vector3(min.x, max.y, min.z)]];
    }),
  );
  let previous = null;
  for (const { pose } of playAvatar(60)) {
    const places = placeAvatar(REST, pose);
    const now = Object.entries(corners).flatMap(([name, points]) =>
      putInRoom(points, places[name]).map((corner) => ({ name, corner })));
    now.forEach(({ name, corner }, i) => {
      const moved = previous ? corner.distanceTo(previous[i].corner) : 0;
      assert.ok(moved < 0.025, `${name} se movió ${(moved * 100).toFixed(1)} cm en un cuadro`);
    });
    previous = now;
  }
});

test("las caras que el modelo no trae nunca dan a la cámara", () => {
  const cameras = [-1, 0, 1].flatMap((a) => [-1, 0, 1].map((p) => new THREE.Vector3(
    ...view.cameraOffset(
      view.BASE_AZIMUTH + a * view.MAX_AZIMUTH_OFFSET,
      view.BASE_POLAR + p * view.MAX_POLAR_OFFSET,
      1,
    ),
  )));
  const missing = { head: [[-1, 0, 0], [0, -1, 0]] };
  for (const part of ["left_arm", "left_forearm", "left_hand"]) {
    missing[part] = [[-1, 0, 0], [0, -1, 0], [0, 0, -1]];
  }
  for (const { pose } of playAvatar(120)) {
    const places = placeAvatar(REST, pose);
    for (const [name, sides] of Object.entries(missing)) {
      for (const side of sides) {
        const normal = new THREE.Vector3(...side).applyQuaternion(toTurn(places[name]));
        const seen = Math.max(...cameras.map((camera) => camera.dot(normal)));
        assert.ok(seen < 0, `${name} muestra el lado ${side}`);
      }
    }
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
