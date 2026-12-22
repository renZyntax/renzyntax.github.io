// Funciones puras para los paseos de Stella en /workspace/: dónde están los muebles, por
// dónde los rodea y qué rastro deja al caminar. Todo va en centímetros del cuarto, visto
// desde arriba: un punto es [x, z] y un yaw de 0 grados mira hacia +Z.
// Sin dependencias ni acceso al DOM para poder probarlas directo con Node.

const DEG_TO_RAD = Math.PI / 180;

// Los muebles que tocan el piso, medidos en scene/room.py. Una prueba compara estas
// medidas con las del modelo.
export const ROOM = { x: [0, 300], z: [0, 260] };
export const DESK = { x: [34, 186], z: [0, 70], height: 76 };
export const RUG = { x: [24, 156], z: [140, 236], height: 2 };
export const BED = { center: [236, 206], radius: 29, height: 10 };
const SHELF = { x: [218, 284], z: [0, 32] };
const CHAIR = { center: [112, 108], radius: 31 };
const COAT_RACK = { center: [262, 100], radius: 18 };
const BOXES = [DESK, SHELF];
const CIRCLES = [CHAIR, COAT_RACK, BED];

const GRID = 5;
// Lo mínimo entre su lomo y un mueble al planear el camino, y al seguirlo.
const ROUTE_CLEARANCE = 13;
const TRACK_CLEARANCE = 9;
// Más cerca que esto, el camino le cuesta más: prefiere pasar por lo abierto.
const COMFORT = 26;

const TURN_RADIUS = 14;
const LOOK_AHEAD = 13;
const TRACK_STEP = 1;
// Sale derecho lo que mide su pecho hacia adelante: si no, empezaría ya doblada.
const STRAIGHT_START = 8;
// Se cansa de buscar: con un rastro más largo que esto, algo salió mal.
const MAX_TRACK_LENGTH = 900;

/** La diferencia más corta entre dos ángulos, de -180 a 180. */
export function angleBetween(from, to) {
  return ((((to - from + 180) % 360) + 360) % 360) - 180;
}

/** Hacia dónde queda un punto visto desde otro. */
export function yawTowards([x, z], [toX, toZ]) {
  return Math.atan2(toX - x, toZ - z) / DEG_TO_RAD;
}

/** Un punto a cierta distancia de otro, hacia un yaw. */
export function stepFrom([x, z], yaw, distance) {
  return [
    x + distance * Math.sin(yaw * DEG_TO_RAD),
    z + distance * Math.cos(yaw * DEG_TO_RAD),
  ];
}

const gap = ([ax, az], [bx, bz]) => Math.hypot(bx - ax, bz - az);

function boxDistance([x, z], box) {
  const outX = Math.max(box.x[0] - x, x - box.x[1]);
  const outZ = Math.max(box.z[0] - z, z - box.z[1]);
  const outside = Math.hypot(Math.max(outX, 0), Math.max(outZ, 0));
  return outside + Math.min(Math.max(outX, outZ), 0);
}

/** A cuánto queda lo más cercano, un mueble o el borde del piso. Negativo, adentro. */
export function clearance(point) {
  const [x, z] = point;
  return Math.min(
    x - ROOM.x[0],
    ROOM.x[1] - x,
    z - ROOM.z[0],
    ROOM.z[1] - z,
    ...BOXES.map((box) => boxDistance(point, box)),
    ...CIRCLES.map(({ center, radius }) => gap(point, center) - radius),
  );
}

/** Alto del piso en un punto: la alfombra sube 2 cm. */
export function floorHeight(point) {
  return boxDistance(point, RUG) <= 0 ? RUG.height : 0;
}

/** Lo mismo, pero en rampa: el lomo no sube de golpe al pisar la alfombra. */
export function rampHeight(point, reach = 8) {
  const share = Math.min(Math.max(0.5 - boxDistance(point, RUG) / (2 * reach), 0), 1);
  return RUG.height * share * share * (3 - 2 * share);
}

/** A cuánto queda el borde de la alfombra: descansar ahí la dejaría con las patas disparejas. */
export function rugEdgeDistance(point) {
  return Math.abs(boxDistance(point, RUG));
}

function isFreeLine(from, to, margin) {
  const steps = Math.ceil(gap(from, to) / 2);
  for (let i = 0; i <= steps; i += 1) {
    const share = steps === 0 ? 0 : i / steps;
    const point = from.map((value, axis) => value + (to[axis] - value) * share);
    if (clearance(point) < margin) return false;
  }
  return true;
}

/** Quita las esquinas que sobran: deja las que hacen falta para rodear algo. */
function straighten(points) {
  const kept = [points[0]];
  let index = 0;
  while (index < points.length - 1) {
    let next = points.length - 1;
    while (next > index + 1 && !isFreeLine(points[index], points[next], ROUTE_CLEARANCE)) {
      next -= 1;
    }
    kept.push(points[next]);
    index = next;
  }
  return kept;
}

/**
 * Busca un camino entre dos puntos rodeando los muebles (A* en una cuadrícula de 5 cm).
 * Devuelve sus esquinas, con los dos puntos incluidos, o null si no hay por dónde.
 */
export function findRoute(from, to) {
  if (isFreeLine(from, to, ROUTE_CLEARANCE)) return [from, to];

  const columns = Math.round(ROOM.x[1] / GRID) + 1;
  const rows = Math.round(ROOM.z[1] / GRID) + 1;
  const cellOf = ([x, z]) => Math.round(x / GRID) + columns * Math.round(z / GRID);
  const pointOf = (cell) => [(cell % columns) * GRID, Math.floor(cell / columns) * GRID];
  const start = cellOf(from);
  const goal = cellOf(to);
  const costs = new Map([[start, 0]]);
  const previous = new Map();
  const open = new Map([[start, gap(from, to)]]);
  const closed = new Set();

  while (open.size > 0) {
    let current = null;
    let lowest = Infinity;
    for (const [cell, estimate] of open) {
      if (estimate < lowest) [current, lowest] = [cell, estimate];
    }
    if (current === goal) {
      const cells = [];
      for (let cell = current; cell !== start; cell = previous.get(cell)) cells.push(cell);
      const corners = cells.reverse().slice(0, -1).map(pointOf);
      return straighten([from, ...corners, to]);
    }
    open.delete(current);
    closed.add(current);

    const column = current % columns;
    const row = Math.floor(current / columns);
    for (let dz = -1; dz <= 1; dz += 1) {
      for (let dx = -1; dx <= 1; dx += 1) {
        const [nextColumn, nextRow] = [column + dx, row + dz];
        if (nextColumn < 0 || nextColumn >= columns || nextRow < 0 || nextRow >= rows) continue;
        const next = nextColumn + columns * nextRow;
        if (closed.has(next)) continue;
        const point = pointOf(next);
        const room = clearance(point);
        if (room < ROUTE_CLEARANCE && next !== goal) continue;
        const effort = 1 + Math.max(COMFORT - room, 0) / COMFORT;
        const cost = costs.get(current) + GRID * Math.hypot(dx, dz) * effort;
        if (cost >= (costs.get(next) ?? Infinity)) continue;
        costs.set(next, cost);
        previous.set(next, current);
        open.set(next, cost + gap(point, to));
      }
    }
  }
  return null;
}

/** Cuánto mide el camino hasta cada una de sus esquinas. */
function measureRoute(route) {
  let travelled = 0;
  return route.map((point, i) => {
    if (i > 0) travelled += gap(route[i - 1], point);
    return travelled;
  });
}

/** El punto del camino que mira al seguirlo: un poco más allá del que tiene más cerca. */
function aimPoint(route, marks, travelled) {
  const end = route.length - 1;
  if (travelled > marks[end]) {
    // Pasado el final, sigue derecho: así llega sin doblarse.
    const heading = yawTowards(route[end - 1], route[end]);
    return stepFrom(route[end], heading, travelled - marks[end]);
  }
  // Busca el tramo partiendo por la mitad: un círculo tiene casi cien.
  let [low, high] = [0, end];
  while (high - low > 1) {
    const middle = Math.floor((low + high) / 2);
    if (marks[middle] < travelled) low = middle;
    else high = middle;
  }
  const length = marks[high] - marks[low];
  const share = length === 0 ? 1 : (travelled - marks[low]) / length;
  return route[low].map((value, axis) => value + (route[high][axis] - value) * share);
}

/** Cuánto del camino lleva recorrido: el punto más cercano, sin volver atrás. */
function advanceAlong(route, marks, travelled, point) {
  let best = travelled;
  let nearest = Infinity;
  for (let s = travelled; s <= Math.min(travelled + 8, marks.at(-1) + 1); s += 0.5) {
    const distance = gap(aimPoint(route, marks, s), point);
    if (distance < nearest) [best, nearest] = [s, distance];
  }
  return best;
}

/**
 * El rastro que deja al seguir un camino, saliendo hacia `yaw`: un punto por centímetro,
 * [x, z, yaw], sin curvas más cerradas que su radio de giro. El yaw no da saltos de 360.
 */
export function followRoute(route, yaw) {
  const marks = measureRoute(route);
  const maxTurn = TRACK_STEP / TURN_RADIUS / DEG_TO_RAD;
  const track = [[...route[0], yaw]];
  let travelled = 0;
  while (travelled < marks.at(-1) - TRACK_STEP / 2 && track.length < MAX_TRACK_LENGTH) {
    const [x, z, heading] = track.at(-1);
    travelled = advanceAlong(route, marks, travelled, [x, z]);
    const aim = aimPoint(route, marks, travelled + LOOK_AHEAD);
    const wanted = angleBetween(heading, yawTowards([x, z], aim));
    const turn = Math.min(Math.max(wanted * 0.18, -maxTurn), maxTurn);
    const next = track.length > STRAIGHT_START ? heading + turn : heading;
    track.push([...stepFrom([x, z], next, TRACK_STEP), next]);
  }
  return track;
}

/** Dónde está y hacia dónde mira a cierta distancia de la salida; antes y después, derecho. */
export function trackPoint(track, distance) {
  const last = track.length - 1;
  const position = distance / TRACK_STEP;
  if (position <= 0 || position >= last) {
    const [x, z, yaw] = track[position <= 0 ? 0 : last];
    const beyond = position <= 0 ? distance : distance - last * TRACK_STEP;
    return [...stepFrom([x, z], yaw, beyond), yaw];
  }
  const index = Math.floor(position);
  const share = position - index;
  return track[index].map((value, i) => value + (track[index + 1][i] - value) * share);
}

export function trackLength(track) {
  return (track.length - 1) * TRACK_STEP;
}

/** Si por ese rastro pasa sin rozar nada, desde la cola hasta `nose` cm más allá del final. */
export function isClearTrack(track, nose = 20) {
  const end = trackLength(track) + nose;
  for (let s = 0; s <= end; s += 2) {
    if (clearance(trackPoint(track, s)) < TRACK_CLEARANCE) return false;
  }
  return true;
}

/** Un camino en círculo desde un punto del borde: `laps` vueltas, y sale derecho. */
export function circleRoute(center, radius, startYaw, laps, side) {
  const points = [];
  const steps = Math.round(laps * 36);
  for (let i = 0; i <= steps; i += 1) {
    points.push(stepFrom(center, startYaw + side * i * 10, radius));
  }
  const [before, last] = points.slice(-2);
  return [...points, stepFrom(last, yawTowards(before, last), 20)];
}
