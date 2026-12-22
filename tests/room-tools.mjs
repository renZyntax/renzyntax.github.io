// Herramientas que comparten las pruebas de /workspace/: un azar que se repite y los modelos
// de static/models/, leídos sin navegador. Su nombre no termina en .test.mjs, así que
// `node --test "tests/*.test.mjs"` no lo corre como una prueba.

import { readFileSync } from "node:fs";

const MODELS_DIR = new URL("../static/models/", import.meta.url);
const THREE = await import(
  new URL("../static/vendor/three/build/three.core.js", import.meta.url)
);

/** Un azar que se repite igual en cada corrida (mulberry32). */
export function createRandom(seed) {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

/** Las mallas de un .glb: dónde va cada nodo, su escala, sus vértices y sus triángulos. */
export function readModel(name) {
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
  return Object.fromEntries(gltf.nodes.map((node) => {
    const { name: piece, mesh, translation = [0, 0, 0], scale = [1, 1, 1] } = node;
    const [{ attributes, indices }] = gltf.meshes[mesh].primitives;
    const numbers = read(attributes.POSITION, 3);
    const corners = Array.from({ length: numbers.length / 3 }, (_, i) =>
      new THREE.Vector3().fromArray(numbers, i * 3));
    const unique = new Map(corners.map((corner) => [corner.toArray().join(), corner]));
    const points = [...unique.values()];
    return [piece, { translation, scale, corners, indices: read(indices, 1), points }];
  }));
}
