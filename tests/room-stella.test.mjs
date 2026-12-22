// Pruebas de Stella en /workspace/ que corren con Node:  node --test "tests/*.test.mjs"
// Comprueban lo que pide la Fase 6: que los muebles que rodea midan lo mismo que en el
// modelo (static/js/room-stella-path.js), que al andar no patine y sus patas alcancen
// (room-stella-walk.js), que nada salte de un cuadro a otro (room-stella-moves.js, con las
// piezas de static/models/stella.glb), que en una hora simulada haga las diez cosas sin
// repetir una seguida ni pisar un mueble (room-stella.js y room-stella-plans.js), que mi
// avatar la mire una vez por visita a la mesa (room-avatar.js) y que su sombra vaya debajo
// de ella (room-stella-shadow.js). Que la página la muestre lo revisa
// tools/check-page.mjs en un navegador.

import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";

import { createRandom, readModel } from "./room-tools.mjs";

const JS_DIR = new URL("../static/js/", import.meta.url);
const load = (name) => import(new URL(name, JS_DIR));
const THREE = await import(
  new URL("../static/vendor/three/build/three.core.js", import.meta.url)
);
const avatar = await load("room-avatar.js");
const { PART_NODES, measureStella, placeStella, toRoom } = await load("room-stella-body.js");
const path = await load("room-stella-path.js");
const { ACTIVITIES } = await load("room-stella-plans.js");
const { SIT, STAND } = await load("room-stella-poses.js");
const { GROUNDS, shadowOn } = await load("room-stella-shadow.js");
const { SIZE, planTurn, planWalk } = await load("room-stella-walk.js");
const { STILL_STELLA, advanceStella, deskVisit, startStella, stellaPose } =
  await load("room-stella.js");
const { clearance } = path;

const FRAME = 1 / 60;
const SEED = 31;
// Dos largos de su cuerpo que no salen de ningún nodo, en centímetros de ella: de la planta
// al tobillo y, en las patas de atrás, del talón al tobillo.
const ANKLE = 1.2;
const HIND_FOOT = 3.6;

const MODEL = readModel("stella.glb");
const ROOM_MODEL = readModel("cuarto.glb");
const REST = measureStella(
  Object.fromEntries(
    Object.entries(MODEL).map(([name, { translation, scale }]) => [
      name,
      translation.map((value, axis) => (value * 100) / scale[axis]),
    ]),
  ),
);
// Cada zarpa de la pose y la pieza que la muestra.
const PAWS = {
  frontLeft: "front_paw_left",
  frontRight: "front_paw_right",
  hindLeft: "hind_paw_left",
  hindRight: "hind_paw_right",
};

const toVector = (numbers) => new THREE.Vector3(...numbers);
const toTurn = ({ turn }) => new THREE.Quaternion(...turn);
/** Cuántos grados hay entre dos giros. */
const spin = (a, b) => THREE.MathUtils.radToDeg(toTurn(a).angleTo(toTurn(b)));
/** Cuántos centímetros del cuarto hay entre dos piezas. */
const apart = (a, b) => 100 * toVector(a.position).distanceTo(toVector(b.position));
const isInAir = ({ root }) => root.pitch !== 0;

/** La caja de un mueble del modelo, en centímetros del cuarto. */
function boxOf(name) {
  const { translation, points } = ROOM_MODEL[name];
  const box = new THREE.Box3().setFromPoints(points).translate(toVector(translation));
  return { min: box.min.multiplyScalar(100), max: box.max.multiplyScalar(100) };
}

test("cada pieza de su cuerpo sale de un nodo del modelo, y no sobra ninguno", () => {
  const nodes = new Set(Object.values(PART_NODES));

  assert.deepEqual([...nodes].sort(), Object.keys(MODEL).sort());
});

for (const name of readdirSync(JS_DIR).filter((file) => /^room-stella.*\.js$/.test(file))) {
  test(`${name} no toca la página ni Three.js`, () => {
    const code = readFileSync(new URL(name, JS_DIR), "utf8");
    const imports = [...code.matchAll(/from "([^"]+)"/g)].map(([, from]) => from);

    assert.doesNotMatch(code, /\b(document|window|navigator)\b/);
    for (const from of imports) assert.match(from, /^\.\/room-[a-z-]+\.js$/);
    if (/-(poses|path)\.js$/.test(name)) assert.doesNotMatch(code, /^\s*import\b/m);
  });
}

// Lo que cada mueble puede pasarse de su caja, en cm: los redondos la encierran, y la silla
// llega más allá hacia la mesa, donde ella no pasa.
const MARGINS = { desk: 0.2, shelf: 0.2, chair: 5.2, coat_rack: 2.2, cat_bed: 1.2 };

for (const [name, margin] of Object.entries(MARGINS)) {
  test(`muebles: el lugar que rodea por ${name} calza con el del modelo`, () => {
    const { min, max } = boxOf(name);
    const center = [(min.x + max.x) / 2, (min.z + max.z) / 2];
    const sides = [
      { step: [0.1, 0], reach: max.x - center[0], isWall: max.x > path.ROOM.x[1] - 1 },
      { step: [-0.1, 0], reach: center[0] - min.x, isWall: min.x < path.ROOM.x[0] + 1 },
      { step: [0, 0.1], reach: max.z - center[1], isWall: max.z > path.ROOM.z[1] - 1 },
      { step: [0, -0.1], reach: center[1] - min.z, isWall: min.z < path.ROOM.z[0] + 1 },
    ];
    for (const { step, reach } of sides.filter(({ isWall }) => !isWall)) {
      let steps = 0;
      while (clearance(center.map((value, i) => value + steps * step[i])) < 0) steps += 1;
      const past = steps / 10 - reach;
      assert.ok(past > -0.2 && past <= margin, `hacia [${step}] se pasa ${past.toFixed(1)} cm`);
    }
  });
}

test("muebles: nada de ellos sobresale a la altura de ella", () => {
  const height = 35;
  for (const name of Object.keys(MARGINS)) {
    const { translation, points } = ROOM_MODEL[name];
    for (const point of points) {
      const { x, y, z } = point.clone().add(toVector(translation)).multiplyScalar(100);
      if (y > height) continue;
      assert.ok(clearance([x, z]) <= 1.1, `${name} sobresale en [${x}, ${y}, ${z}]`);
    }
  }
});

test("muebles: su sombra cae a la altura y del tamaño de lo que pisa", () => {
  const [floor, rug, desk, cushion] = GROUNDS;
  const isNear = (value, wanted) => Math.abs(value - wanted) < 0.05;
  for (const [ground, name] of [[rug, "rug"], [desk, "desk"]]) {
    const { min, max } = boxOf(name);
    const sizes = [...ground.x, ...ground.z, ground.height];
    const wanted = [min.x, max.x, min.z, max.z, max.y];
    assert.ok(sizes.every((value, i) => isNear(value, wanted[i])), `${name}: ${sizes}`);
  }
  const inside = boxOf("floor");
  assert.deepEqual([floor.x, floor.z, floor.height], [path.ROOM.x, path.ROOM.z, 0]);
  assert.ok(isNear(floor.x[1], inside.max.x) && isNear(floor.z[1], inside.max.z));

  // El cojín, sin el borde de la cama: lo más alto a 12 cm del centro.
  const { translation, points } = ROOM_MODEL.cat_bed;
  const heights = points
    .map((point) => point.clone().add(toVector(translation)).multiplyScalar(100))
    .filter(({ x, z }) => Math.hypot(x - path.BED.center[0], z - path.BED.center[1]) < 12)
    .map(({ y }) => y);
  assert.ok(isNear(cushion.height, Math.max(...heights)), `${cushion.height} cm`);
});

test("quieta: la figura entera, en su sitio y mirando a la cámara", () => {
  const places = placeStella(REST, STILL_STELLA, SIZE);
  const facing = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 4);

  assert.deepEqual(Object.keys(places).sort(), ["eyes", "head", "sit_body", "sit_leg"]);
  for (const [name, place] of Object.entries(places)) {
    const { translation, scale } = MODEL[PART_NODES[name]];
    const wanted = toVector(translation).applyQuaternion(facing);
    wanted.add(new THREE.Vector3(1.8, 0, 1.8));
    const gap = toVector(place.position).distanceTo(wanted);
    assert.ok(gap < 1e-6, `${name} se corrió ${gap} m`);
    assert.ok(toTurn(place).angleTo(facing) < 1e-6, `${name} no mira a la cámara`);
    assert.deepEqual(place.scale, scale, `${name} cambió de tamaño`);
  }
});

/** Lo que le falta a cada pata para llegar a su zarpa, en centímetros del cuarto. */
function legGaps(pose, places) {
  const gaps = { front: 0, hind: 0 };
  for (const side of ["left", "right"]) {
    const front = pose[side === "left" ? "frontLeft" : "frontRight"];
    const wanted = toVector(toRoom(pose.root, front.at, SIZE));
    const reached = toVector(places[`front_paw_${side}`].position).multiplyScalar(100);
    gaps.front = Math.max(gaps.front, reached.distanceTo(wanted));

    const foot = places[`hind_foot_${side}`];
    const ankle = new THREE.Vector3(0, (-HIND_FOOT * SIZE) / 100, 0)
      .applyQuaternion(toTurn(foot))
      .add(toVector(foot.position));
    const paw = toVector(places[`hind_paw_${side}`].position);
    gaps.hind = Math.max(gaps.hind, 100 * ankle.distanceTo(paw));
  }
  return gaps;
}

const onFloor = (point) => path.floorHeight(point);
const walkAlong = (route, yaw) => planWalk(path.followRoute(route, yaw));
// Las maneras de andar y de girar: el paso y el alto de lo que pisa.
const PACES = {
  "recto, hasta la alfombra": [
    walkAlong(path.findRoute([180, 180], [90, 185]), -87),
    onFloor,
  ],
  "rodeando la silla": [
    walkAlong(
      path.findRoute([180, 180], [40, 110]),
      path.yawTowards([180, 180], [40, 110]),
    ),
    onFloor,
  ],
  "en una curva cerrada": [walkAlong([[180, 180], [180, 120]], 90), onFloor],
  "en otra más cerrada": [walkAlong([[150, 190], [90, 190]], 60), onFloor],
  "en círculo, a un lado": [
    walkAlong(path.circleRoute([90, 190], 28, 0, 1.5, 1), 90),
    onFloor,
  ],
  "en círculo, al otro": [
    walkAlong(path.circleRoute([90, 190], 28, 0, 1.5, -1), -90),
    onFloor,
  ],
  "girando media vuelta": [planTurn([180, 180], 45, 225), onFloor],
  "girando media vuelta, al otro lado": [planTurn([180, 180], 45, -135, -1), onFloor],
  "girando un poco": [planTurn([180, 180], 45, 65), onFloor],
  "girando casi entera": [planTurn([180, 180], 45, 345, 1), onFloor],
  "girando en la mesa": [
    planTurn([180, 63], 188, 8, 1, path.DESK.height),
    () => path.DESK.height,
  ],
  "girando en su cama": [
    planTurn(path.BED.center, 45, 178, 1, path.BED.height),
    () => path.BED.height,
  ],
};

for (const [name, [plan, heightAt]] of Object.entries(PACES)) {
  test(`zarpas: ${name}, la que pisa no patina ni rota y las patas alcanzan`, () => {
    let previous = {};
    let [planted, seen] = [0, 0];
    for (let time = 0; time <= plan.seconds; time += FRAME) {
      const pose = plan.poseAt(time);
      const places = placeStella(REST, pose, SIZE);
      const gaps = legGaps(pose, places);
      const at = `a los ${time.toFixed(2)} s`;
      assert.ok(gaps.front <= 1.5, `le faltan ${gaps.front.toFixed(2)} cm adelante ${at}`);
      assert.ok(gaps.hind <= 0.6, `le faltan ${gaps.hind.toFixed(2)} cm atrás ${at}`);

      const now = {};
      for (const piece of Object.values(PAWS)) {
        const [x, y, z] = places[piece].position.map((value) => value * 100);
        const isDown = Math.abs(y - heightAt([x, z]) - ANKLE * SIZE) < 0.001;
        seen += 1;
        if (!isDown) continue;
        planted += 1;
        now[piece] = places[piece];
        if (!previous[piece]) continue;
        const moved = apart(places[piece], previous[piece]);
        assert.ok(moved < 0.01, `${piece} patina ${moved.toFixed(3)} cm ${at}`);
        const turned = spin(places[piece], previous[piece]);
        assert.ok(turned < 0.1, `${piece} rota ${turned.toFixed(2)}° ${at}`);
      }
      previous = now;
    }
    // Cada zarpa pasa en el piso casi dos tercios de su paso.
    const share = planted / seen;
    assert.ok(share > 0.55 && share < 0.85, `apoyadas el ${(100 * share).toFixed(0)} %`);
  });
}

// Los huesos que se tocan, en las patas y en la cola, y cuánto mide cada uno en el modelo,
// en centímetros del cuarto.
const BONES = [
  ...["left", "right"].flatMap((side) => [
    [`front_upper_${side}`, `front_lower_${side}`],
    [`front_lower_${side}`, `front_paw_${side}`],
    [`hind_upper_${side}`, `hind_lower_${side}`],
    [`hind_lower_${side}`, `hind_foot_${side}`],
  ]),
  ...[1, 2, 3, 4, 5, 6].map((i) => [`tail_${i}`, `tail_${i + 1}`]),
].map(([from, to]) => {
  const [start, end] = [from, to].map((name) => toVector(MODEL[PART_NODES[name]].translation));
  return [from, to, 100 * start.distanceTo(end)];
});

/** Lo peor de unos minutos con todas sus piezas puestas, y cuándo pasó. */
function watchPieces(minutes, seed) {
  const random = createRandom(seed);
  let stella = startStella(random);
  const worst = {};
  const done = new Set();
  let previous = null;
  let spinBefore = null;
  let wrongEyes = 0;
  const keep = (what, value, detail) => {
    if (value > (worst[what]?.value ?? -1)) worst[what] = { value, detail };
  };
  for (let i = 1; i <= (minutes * 60) / FRAME; i += 1) {
    const { step } = stella;
    stella = advanceStella(stella, FRAME, random);
    done.add(stella.doing);
    const pose = stellaPose(stella);
    const places = placeStella(REST, pose, SIZE);
    const at = `${stella.doing}, a los ${(i * FRAME).toFixed(2)} s`;
    if (["eyes", "lids_half", "lids"].filter((name) => places[name]).length !== 1) wrongEyes += 1;
    for (const [from, to, length] of BONES) {
      if (!places[from] || !places[to]) continue;
      keep("bone", Math.abs(apart(places[from], places[to]) - length), `${from}, ${at}`);
    }
    if (pose.seated < 1) {
      const gaps = legGaps(pose, places);
      keep("front", gaps.front, at);
      keep("hind", gaps.hind, at);
    }

    // En el aire manda la gravedad, y al caer se frena de un cuadro a otro.
    const inAir = isInAir(pose);
    if (previous && !inAir && !previous.inAir) {
      for (const [name, place] of Object.entries(places)) {
        const last = previous.places[name];
        if (last) keep("moved", apart(place, last), `${name}, ${at}`);
      }
      const headSpin = spin(places.head, previous.places.head);
      keep("spin", headSpin, at);
      if (stella.step !== step && spinBefore !== null) {
        keep("jerk", Math.abs(headSpin - spinBefore), at);
      }
      spinBefore = headSpin;
    } else {
      spinBefore = null;
    }
    previous = { places, inAir };
  }
  return { worst, done, wrongEyes };
}

const WATCHED = watchPieces(7, SEED);
/** Que lo peor no pase de su tope; si pasa, dice en qué pieza y cuándo. */
function assertAtMost(what, limit, unit) {
  const { value, detail } = WATCHED.worst[what];
  assert.ok(value <= limit, `${value.toFixed(2)} ${unit} (${detail})`);
}

test("en siete minutos con todas sus piezas, hace las diez cosas", () => {
  assert.deepEqual([...WATCHED.done].sort(), Object.keys(ACTIVITIES).sort());
});

test("nada salta: fuera del aire, ninguna pieza se mueve más de 5 cm en un cuadro", () => {
  assertAtMost("moved", 5, "cm");
});

test("la cabeza no salta: gira parejo, también al pasar de una cosa a otra", () => {
  assertAtMost("spin", 8, "grados en un cuadro");
  assertAtMost("jerk", 2.5, "grados más o menos que en el cuadro anterior");
});

test("se le ven los ojos o los párpados, uno solo a la vez", () => {
  assert.equal(WATCHED.wrongEyes, 0);
});

test("los huesos no se estiran ni se sueltan, haga lo que haga", () => {
  assertAtMost("bone", 0.001, "cm de más o de menos");
  assertAtMost("front", 2, "cm le faltan adelante");
  assertAtMost("hind", 1, "cm le faltan atrás");
});

test("empieza sentada donde se la ve quieta y a los 2 o 3 segundos sale a caminar", () => {
  for (let seed = 1; seed <= 10; seed += 1) {
    const random = createRandom(seed);
    let stella = startStella(random);
    const first = stellaPose(stella);
    assert.deepEqual([first.seated, first.root], [1, STILL_STELLA.root], "no empieza en su sitio");

    const { deck } = stella;
    let farthest = 0;
    for (let i = 1; i <= 15 / FRAME; i += 1) {
      stella = advanceStella(stella, FRAME, random);
      if (stella.deck === deck) {
        assert.ok(i * FRAME < 3.1, `a los ${(i * FRAME).toFixed(1)} s sigue sentada`);
        continue;
      }
      if (farthest === 0) {
        assert.ok(i * FRAME >= 2, `sale a los ${(i * FRAME).toFixed(1)} s`);
        assert.equal(stella.doing, "walk");
      }
      const { at } = stellaPose(stella).root;
      farthest = Math.max(farthest, 0.001, Math.hypot(at[0] - 180, at[2] - 180));
    }
    assert.ok(farthest > 60, `con la semilla ${seed} se alejó ${farthest.toFixed(0)} cm`);
  }
});

/** Una hora de la página, en el orden de moveScene: ella se mueve primero y él, después. */
function recordHour(seed) {
  const random = createRandom(seed);
  let stella = startStella(random);
  let me = avatar.startAvatar(random);
  const things = [];
  const visits = [];
  const strays = { looks: 0 };
  let nearest = { gap: Infinity, detail: "" };
  let visit = null;
  for (let i = 1; i <= 3600 / FRAME; i += 1) {
    const before = { stella, me };
    stella = advanceStella(stella, FRAME, random);
    const where = deskVisit(stella);
    me = avatar.advanceAvatar(me, FRAME, random, where);
    const time = i * FRAME;
    if (stella.deck !== before.stella.deck) {
      // Si no halló por dónde ir, solo le queda descansar.
      const isDone = stella.queue.length > 0;
      things.push({ name: stella.doing, isDone, last: before.stella.step });
    }

    // La mira de corrido: cuenta cada vez que empieza y los segundos que lleva.
    const isLooking = me.gaze === "stella";
    if (where === "away") {
      visit = null;
      if (isLooking) strays.looks += 1;
    } else {
      if (!visit) visits.push((visit = { looks: [], sips: 0, typed: 0, up: 0, waited: 0 }));
      if (isLooking && before.me.gaze !== "stella") visit.looks.push(0);
      if (isLooking) visit.looks[visit.looks.length - 1] += FRAME;
      if (isLooking && avatar.isTyping(me)) visit.typed += 1;
      const isSipping = me.sipSeconds !== null;
      if (isSipping && (where === "up" || before.me.sipSeconds === null)) visit.sips += 1;
      if (where === "up") {
        visit.up += FRAME;
        if (visit.looks.length === 0) visit.waited += FRAME;
      }
    }

    // Una zarpa que pisa se queda más de un tercio de segundo: con diez miradas por
    // segundo no se escapa ninguna.
    if (i % 6 !== 0) continue;
    const pose = stellaPose(stella);
    for (const paw of Object.keys(PAWS)) {
      const [x, y, z] = toRoom(pose.root, pose[paw].at, SIZE);
      if (y > path.BED.height) continue;
      const gap = clearance([x, z]);
      if (gap < nearest.gap) {
        nearest = { gap, detail: `${paw}, ${stella.doing}, a los ${time.toFixed(1)} s` };
      }
    }
  }
  // La última visita puede quedar a medias.
  if (visit) visits.pop();
  return { things, visits, strays, nearest };
}

const HOUR = recordHour(SEED);
const ORDER = HOUR.things.map(({ name }) => name);

test("una hora simulada: hace las diez cosas y ninguna dos veces seguidas", () => {
  const done = HOUR.things.filter(({ isDone }) => isDone).map(({ name }) => name);

  assert.deepEqual([...new Set(done)].sort(), Object.keys(ACTIVITIES).sort());
  assert.ok(ORDER.length > 150 && ORDER.length < 260, `${ORDER.length} cosas en una hora`);
  const lost = ORDER.length - done.length;
  assert.ok(lost <= 5, `${lost} veces no halló por dónde ir`);
  ORDER.slice(1).forEach((name, i) => {
    assert.notEqual(name, ORDER[i], `repite ${name}, la número ${i + 2}`);
  });
});

test("una hora simulada: tampoco repite el paseo, aunque haga otra cosa en medio", () => {
  const outings = ["walk", "circles", "knead", "desk", "sleep"];
  const trips = ORDER.filter((name) => outings.includes(name));

  assert.ok(trips.length > 60, `${trips.length} paseos`);
  trips.slice(1).forEach((name, i) => assert.notEqual(name, trips[i], `repite ${name}`));
});

test("una hora simulada: descansa de 3 a 12 segundos entre dos cosas; de pie, menos", () => {
  const rests = HOUR.things.slice(1).map(({ last }) => ({
    seconds: last.seconds,
    isSeated: last.poseAt(0).seated > 0,
  }));

  assert.ok(rests.some(({ isSeated }) => isSeated) && rests.some(({ isSeated }) => !isSeated));
  for (const { seconds, isSeated } of rests) {
    assert.ok(seconds >= 3 && seconds <= (isSeated ? 12 : 5), `descansó ${seconds.toFixed(1)} s`);
  }
});

test("una hora simulada: con las patas en el piso, nunca pisa un mueble", () => {
  const { gap, detail } = HOUR.nearest;
  assert.ok(gap > 0, `entró ${-gap.toFixed(1)} cm (${detail})`);
});

test("lo que hace no se repite como un ciclo", () => {
  for (let period = 1; period <= 20; period += 1) {
    const pairs = ORDER.slice(period).map((name, i) => name === ORDER[i]);
    const share = pairs.filter(Boolean).length / pairs.length;
    assert.ok(share < 0.45, `se repite el ${(100 * share).toFixed(0)} % cada ${period} cosas`);
  }
});

test("mi avatar la mira una vez por visita a la mesa, sin teclear ni tomar café", () => {
  assert.ok(HOUR.visits.length >= 10, `${HOUR.visits.length} visitas en una hora`);
  assert.equal(HOUR.strays.looks, 0, "la mira sin que esté en la mesa");
  for (const { looks, sips, typed, up, waited } of HOUR.visits) {
    assert.ok(up > 5, `estuvo ${up.toFixed(1)} s en la mesa`);
    assert.equal(looks.length, 1, `la miró ${looks.length} veces`);
    assert.ok(looks[0] >= 2.4 && looks[0] <= 4.1, `la miró ${looks[0].toFixed(1)} s`);
    assert.ok(waited < 0.1, `tardó ${waited.toFixed(1)} s en mirarla`);
    assert.equal(typed, 0, "teclea mientras la mira");
    assert.equal(sips, 0, "toma café con ella cerca de la taza");
  }
});

/** Dónde cae un punto del cuarto, en metros, en la textura de la sombra. */
function toShadow({ matrix }, [x, , z]) {
  const [a, b, c, d, e, f] = matrix;
  return { u: a * x + b * z + c, v: d * x + e * z + f };
}

const onDesk = { ...SIT, root: { ...SIT.root, at: [179, path.DESK.height, 57], yaw: 8 } };
const [FLOOR, RUG_GROUND, DESK_GROUND, CUSHION] = GROUNDS;

test("sombra: entera sobre lo que pisa y nada en lo que le queda más alto o más lejos", () => {
  const strengths = (pose) =>
    GROUNDS.map((ground) => Math.round(100 * shadowOn(ground, pose).strength) / 100);

  // En el piso, la mesa y el cojín le quedan más altos; la alfombra sube 2 cm y sí la recibe.
  assert.deepEqual(strengths(STILL_STELLA), [1, 1, 0, 0]);
  // En la mesa, lo de abajo queda lejos.
  assert.deepEqual(strengths(onDesk), [0, 0, 1, 0]);

  const inBed = { ...SIT, root: { ...SIT.root, at: [236, path.BED.height, 206] } };
  assert.ok(shadowOn(CUSHION, inBed).strength > 0.99);
  const standing = shadowOn(FLOOR, { ...STAND, root: STILL_STELLA.root }).strength;
  assert.ok(standing > 0.6 && standing < 1, `de pie, ${standing.toFixed(2)}`);
});

test("sombra: va debajo de ella, a lo largo de su lomo", () => {
  const walking = PACES["rodeando la silla"][0];
  const poses = [STILL_STELLA, onDesk, ...[1, 2, 3].map((time) => walking.poseAt(time))];
  for (const pose of poses) {
    const inMeters = (point) => toRoom(pose.root, point, SIZE).map((value) => value / 100);
    const [hip, chest] = [inMeters(pose.pelvis.at), inMeters(pose.chest.at)];
    const shadow = shadowOn(pose === onDesk ? DESK_GROUND : RUG_GROUND, pose);
    const middle = toShadow(shadow, hip.map((value, axis) => (value + chest[axis]) / 2));

    assert.ok(Math.hypot(middle.u - 0.5, middle.v - 0.5) < 1e-6, "no está centrada en ella");
    assert.ok(toShadow(shadow, chest).v > 0.55, "no va de la cadera al pecho");
    assert.ok(Math.abs(toShadow(shadow, chest).u - 0.5) < 1e-6, "no sigue su lomo");
    for (const paw of Object.keys(PAWS)) {
      const { u, v } = toShadow(shadow, inMeters(pose[paw].at));
      assert.ok(u > 0 && u < 1 && v > 0 && v < 1, `${paw} pisa fuera de la sombra`);
    }
  }
});
