// Escena 3D de /workspace/: carga cuarto.glb, avatar.glb y stella.glb, enciende la lámpara
// y el monitor de noche, cambia de tema, gira suavemente la cámara con el cursor y mueve
// lo que se mueve: mi avatar, el código de la pantalla, la taza, el vapor del café y
// Stella con su sombra. Con prefers-reduced-motion: reduce, todo se queda quieto.

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { CODE_LINES } from "./monitor-code.js";
import { placeAvatar } from "./room-arm.js";
import {
  STILL_POSE,
  advanceAvatar,
  avatarPose,
  isTyping,
  startAvatar,
} from "./room-avatar.js";
import {
  PANELS,
  SCREEN_HEIGHT,
  SCREEN_WIDTH,
  TITLE_HEIGHT,
  advanceWriting,
  caretBox,
  codeBars,
  hasChanged,
  rowCount,
  startWriting,
  stillWriting,
  visibleCode,
} from "./room-monitor.js";
import { PUFF_COUNT, steamPuff } from "./room-steam.js";
import { PART_NODES, measureStella, placeStella } from "./room-stella-body.js";
import { GROUNDS, shadowOn } from "./room-stella-shadow.js";
import {
  STILL_STELLA,
  advanceStella,
  deskVisit,
  startStella,
  stellaPose,
} from "./room-stella.js";
import {
  BASE_AZIMUTH,
  BASE_POLAR,
  THEMES,
  approach,
  cameraOffset,
  fitHalfSize,
  frameRate,
  frustumHalfHeight,
  nextTheme,
  pointerOffset,
} from "./room-view.js";

const LAMP_TARGET = [1.4, 0.76, 0.48];

const CAMERA_DISTANCE = 10;
const APPROACH_RATE = 6;
// Al volver a la pestaña, el primer cuadro llega tarde: sin este tope, todo saltaría.
const MAX_FRAME_SECONDS = 0.1;
const DAY_WINDOW_GLASS = new THREE.Color("#9cc6e4");
const CARET_COLOR = "#00ffff";
const PANEL_BORDER = 2;
const PANEL_RADIUS = 6;
const STEAM_COLOR = "#f4f1ea";
// El café queda 2 cm por debajo del borde de la taza (_build_mug, en scene/room.py).
const COFFEE_DEPTH = 0.02;
// Medio milímetro sobre lo que está debajo, para que una sombra no parpadee contra él.
const SHADOW_GAP = 0.0005;
// La sombra de la taza en la mesa: hasta dónde llega, y su negro del centro al borde.
// Copia la que se calcula al armar el modelo, que aquí se quedaría sin la taza.
const MUG_SHADOW_REACH = 0.16;
const MUG_SHADOW_STOPS = [
  [0, 0.27],
  [0.29, 0.26],
  [0.38, 0.16],
  [0.5, 0.08],
  [0.68, 0.03],
  [1, 0],
];
// A esta altura de la mesa, la taza ya no le hace sombra.
const MUG_SHADOW_HEIGHT = 0.12;
// La de Stella, del centro al borde: la que tenía pintada en el piso cuando estaba quieta.
const STELLA_SHADOW_STOPS = [
  [0, 0.22],
  [0.35, 0.15],
  [0.5, 0.115],
  [0.65, 0.07],
  [0.8, 0.035],
  [0.9, 0.014],
  [1, 0],
];
const RATE_REFRESH_MS = 500;

const CODE_COLORS = {
  k: "#c792ea",
  f: "#82aaff",
  b: "#7fdbca",
  o: "#7fdbca",
  t: "#d6deeb",
  s: "#addb67",
  n: "#ffeb95",
  c: "#575656",
};

/** Traza un rectángulo con esquinas redondeadas en un contexto 2D. */
function traceRoundedRect(ctx, x, y, width, height, radius) {
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + width - radius, y);
  ctx.arcTo(x + width, y, x + width, y + radius, radius);
  ctx.lineTo(x + width, y + height - radius);
  ctx.arcTo(x + width, y + height, x + width - radius, y + height, radius);
  ctx.lineTo(x + radius, y + height);
  ctx.arcTo(x, y + height, x, y + height - radius, radius);
  ctx.lineTo(x, y + radius);
  ctx.arcTo(x, y, x + radius, y, radius);
  ctx.closePath();
}

/** Dibuja un panel de kitty con sus barras de código y, si lo hay, su cursor. */
function drawPanel(ctx, panel, code, caret = null) {
  ctx.save();
  traceRoundedRect(ctx, panel.x, panel.y, panel.width, panel.height, PANEL_RADIUS);
  ctx.clip();
  ctx.fillStyle = panel.titleColor;
  ctx.fillRect(panel.x, panel.y, panel.width, TITLE_HEIGHT);
  for (const bar of codeBars(panel, code)) {
    ctx.fillStyle = CODE_COLORS[bar.token] ?? CODE_COLORS.t;
    ctx.fillRect(bar.x, bar.y, bar.width, bar.height);
  }
  if (caret) {
    ctx.fillStyle = CARET_COLOR;
    ctx.fillRect(caret.x, caret.y, caret.width, caret.height);
  }
  ctx.restore();

  traceRoundedRect(
    ctx,
    panel.x + PANEL_BORDER / 2,
    panel.y + PANEL_BORDER / 2,
    panel.width - PANEL_BORDER,
    panel.height - PANEL_BORDER,
    PANEL_RADIUS,
  );
  ctx.strokeStyle = panel.borderColor;
  ctx.lineWidth = PANEL_BORDER;
  ctx.stroke();
}

/** Dibuja la pantalla: lo escrito hasta ahora y, a la derecha, dos paneles fijos. */
function drawMonitor(ctx, writing) {
  const [editor, ...terminals] = PANELS;
  const editorRows = rowCount(editor);

  ctx.fillStyle = "#011627";
  ctx.fillRect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT);
  drawPanel(
    ctx,
    editor,
    visibleCode(CODE_LINES, writing, editorRows),
    caretBox(editor, CODE_LINES, writing),
  );

  let firstLine = editorRows;
  for (const panel of terminals) {
    const lastLine = firstLine + rowCount(panel);
    drawPanel(ctx, panel, CODE_LINES.slice(firstLine, lastLine));
    firstLine = lastLine;
  }
}

/** Crea la pantalla: su textura y cómo mostrar en ella lo escrito. */
function createMonitorScreen() {
  const screenCanvas = document.createElement("canvas");
  screenCanvas.width = SCREEN_WIDTH;
  screenCanvas.height = SCREEN_HEIGHT;
  const ctx = screenCanvas.getContext("2d");
  const texture = new THREE.CanvasTexture(screenCanvas);
  texture.colorSpace = THREE.SRGBColorSpace;

  return {
    texture,
    show(writing) {
      drawMonitor(ctx, writing);
      texture.needsUpdate = true;
    },
  };
}

/** Mide la taza en la mesa: el centro de su fondo, su alto y su radio. */
function measureMug(mug) {
  const { min, max } = new THREE.Box3().setFromObject(mug);
  // El asa sale hacia x: el radio se mide a lo largo de z.
  const radius = (max.z - min.z) / 2;
  return {
    base: [min.x + radius, min.y, min.z + radius],
    height: max.y - min.y,
    radius,
  };
}

/** Crea una sombra redonda y suave, para algo que se mueve, sobre una lámina echada. */
function createSoftShadow(width, depth, stops) {
  const shadowCanvas = document.createElement("canvas");
  shadowCanvas.width = 128;
  shadowCanvas.height = 128;
  const ctx = shadowCanvas.getContext("2d");
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [stop, alpha] of stops) {
    gradient.addColorStop(stop, `rgba(0, 0, 0, ${alpha})`);
  }
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);

  return new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({
      map: new THREE.CanvasTexture(shadowCanvas),
      transparent: true,
      depthWrite: false,
      toneMapped: false,
    }),
  );
}

/**
 * Crea la lámina donde se dibuja la sombra de Stella sobre algo que pisa. Sus UV son el
 * lugar en el cuarto, en metros: la matriz de la textura pone la sombra debajo de ella.
 */
function createGroundShadow({ x, z, height }) {
  const [left, right, back, front] = [...x, ...z].map((value) => value / 100);
  const shadow = createSoftShadow(right - left, front - back, STELLA_SHADOW_STOPS);
  shadow.geometry.translate(
    (left + right) / 2,
    height / 100 + SHADOW_GAP,
    (back + front) / 2,
  );
  const { position, uv } = shadow.geometry.attributes;
  for (let i = 0; i < position.count; i += 1) {
    uv.setXY(i, position.getX(i), position.getZ(i));
  }

  const { map } = shadow.material;
  map.matrixAutoUpdate = false;
  // En una copia más chica, el borde ya no sería transparente y teñiría toda la lámina.
  map.generateMipmaps = false;
  map.minFilter = THREE.LinearFilter;
  return shadow;
}

/**
 * Prepara lo que mueve mi avatar: las partes de su cuerpo y la taza con su sombra.
 * Devuelve cómo ponerlo todo en una pose.
 */
function createPoser(scene, avatarModel, mug, mugSize) {
  const parts = Object.fromEntries(
    avatarModel.children.map((part) => [part.name, part]),
  );
  const joints = Object.fromEntries(
    avatarModel.children.map((part) => [part.name, part.position.toArray()]),
  );
  // La taza gira sobre el centro de su fondo, que no es el centro de su malla.
  parts.mug = new THREE.Group();
  parts.mug.position.fromArray(mugSize.base);
  const shadowSize = 2 * MUG_SHADOW_REACH;
  const shadow = createSoftShadow(shadowSize, shadowSize, MUG_SHADOW_STOPS);
  scene.add(parts.mug, shadow);
  parts.mug.attach(mug);

  return (pose) => {
    const places = placeAvatar({ joints, mug: mugSize }, pose);
    for (const [name, { position, turn }] of Object.entries(places)) {
      parts[name].position.fromArray(position);
      parts[name].quaternion.fromArray(turn);
    }
    const [x, y, z] = places.mug.position;
    const deskHeight = mugSize.base[1];
    shadow.position.set(x, deskHeight + SHADOW_GAP, z);
    shadow.material.opacity = Math.max(1 - (y - deskHeight) / MUG_SHADOW_HEIGHT, 0);
  };
}

/**
 * Prepara a Stella: una copia de la malla que toca por cada pieza de su cuerpo (las patas
 * de los dos lados salen de la misma) y su sombra. Devuelve cómo ponerla en una pose.
 */
function createStella(scene, stellaModel) {
  // El modelo viene en metros y con su tamaño del cuarto; ella se mide en sus centímetros.
  const size = stellaModel.children[0].scale.x;
  const rest = measureStella(
    Object.fromEntries(
      stellaModel.children.map((node) => [
        node.name,
        node.position.toArray().map((value) => (value * 100) / size),
      ]),
    ),
  );
  const parts = Object.entries(PART_NODES).map(([name, node]) => [
    name,
    stellaModel.getObjectByName(node).clone(),
  ]);
  const shadows = GROUNDS.map((ground) => [ground, createGroundShadow(ground)]);
  scene.add(...[...parts, ...shadows].map(([, mesh]) => mesh));

  return (pose) => {
    const places = placeStella(rest, pose, size);
    for (const [name, part] of parts) {
      const place = places[name];
      part.visible = Boolean(place);
      if (!place) continue;
      part.position.fromArray(place.position);
      part.quaternion.fromArray(place.turn);
      part.scale.fromArray(place.scale);
    }
    for (const [ground, shadow] of shadows) {
      const { strength, matrix } = shadowOn(ground, pose);
      shadow.visible = strength > 0;
      shadow.material.opacity = strength;
      shadow.material.map.matrix.set(...matrix);
    }
  };
}

/** Crea el vapor sobre el café: cubitos iguales que se mueven en una sola llamada. */
function createSteam({ base, height }) {
  const steam = new THREE.InstancedMesh(
    new THREE.BoxGeometry(1, 1, 1),
    new THREE.MeshStandardMaterial({ color: STEAM_COLOR, roughness: 1 }),
    PUFF_COUNT,
  );
  steam.position.set(base[0], base[1] + height - COFFEE_DEPTH, base[2]);
  steam.frustumCulled = false;

  const matrix = new THREE.Matrix4();
  return {
    mesh: steam,
    show(seconds, strength) {
      steam.visible = strength > 0;
      for (let index = 0; index < PUFF_COUNT; index += 1) {
        const { x, y, z, size } = steamPuff(index, seconds, strength);
        matrix.makeScale(size, size, size).setPosition(x, y, z);
        steam.setMatrixAt(index, matrix);
      }
      steam.instanceMatrix.needsUpdate = true;
    },
  };
}

/** Con ?medir en la dirección, muestra los cuadros por segundo en una esquina. */
function createRateLabel(stage) {
  if (!new URLSearchParams(window.location.search).has("medir")) return null;
  const label = document.createElement("p");
  label.className = "room-rate";
  stage.append(label);

  let times = [];
  let shownAt = 0;
  return {
    count(now) {
      times = times.filter((time) => time > now - 1000);
      times.push(now);
      if (now - shownAt < RATE_REFRESH_MS) return;
      shownAt = now;
      label.textContent = `${frameRate(times)} cuadros por segundo`;
    },
    showStill() {
      times = [];
      label.textContent = "Quieto: tu equipo pide menos movimiento";
    },
  };
}

/** Asigna UV planas sobre X e Y desde la caja de la geometría. */
function applyPlanarUVs(geometry) {
  geometry.computeBoundingBox();
  const { min, max } = geometry.boundingBox;
  const spanX = max.x - min.x || 1;
  const spanY = max.y - min.y || 1;
  const positions = geometry.attributes.position;
  const uvs = new Float32Array(positions.count * 2);

  for (let i = 0; i < positions.count; i += 1) {
    uvs[i * 2] = (positions.getX(i) - min.x) / spanX;
    uvs[i * 2 + 1] = (positions.getY(i) - min.y) / spanY;
  }
  geometry.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
}

async function initRoom() {
  const canvas = document.getElementById("room");
  const statusElement = document.getElementById("room-status");
  const themeButton = document.getElementById("theme-toggle");

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch {
    statusElement.textContent =
      "Tu navegador no puede mostrar el diorama 3D de mi workspace.";
    document.body.dataset.error = "webgl";
    return;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = THREE.NeutralToneMapping;

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const roomEnvironment = new RoomEnvironment();
  scene.environment = pmrem.fromScene(roomEnvironment, 0.04).texture;
  roomEnvironment.dispose();
  pmrem.dispose();

  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 50);

  const keyLight = new THREE.DirectionalLight();
  keyLight.position.set(0.45, 1.0, 0.75);
  const hemisphereLight = new THREE.HemisphereLight();
  scene.add(keyLight, keyLight.target, hemisphereLight);

  const loader = new GLTFLoader();
  // import.meta.resolve pasa por el mapa de importación, que le pone a cada modelo la
  // huella de su contenido: uno viejo del caché no calzaría con este código.
  const [roomModel, avatarModel, stellaModel] = await Promise.all(
    ["cuarto", "avatar", "stella"].map(async (name) => {
      const gltf = await loader.loadAsync(import.meta.resolve(`/models/${name}.glb`));
      return gltf.scene;
    }),
  );
  scene.add(roomModel, avatarModel);
  roomModel.updateWorldMatrix(true, true);

  // Los materiales pueden compartirse entre piezas: se clonan antes de ajustarlos.
  const windowGlassMaterials = [];
  const windowGlass = roomModel.getObjectByName("window_glass");
  if (windowGlass) {
    windowGlass.traverse((object) => {
      if (!object.isMesh || !object.material) return;
      object.material = object.material.clone();
      windowGlassMaterials.push(object.material);
    });
  }

  const lampBulbMaterials = [];
  let lampLight = null;
  const lampBulb = roomModel.getObjectByName("lamp_bulb");
  if (lampBulb) {
    lampBulb.traverse((object) => {
      if (!object.isMesh || !object.material) return;
      object.material = object.material.clone();
      object.material.emissive.set("#ffe2a6");
      lampBulbMaterials.push(object.material);
    });
    const bulbCenter = new THREE.Box3()
      .setFromObject(lampBulb)
      .getCenter(new THREE.Vector3());
    // Sin sombras, la luz atravesaría la mesa hasta el piso: se apaga a 60 cm
    // del foco, que queda unos 23 cm sobre la mesa y 1 m sobre el piso.
    lampLight = new THREE.SpotLight(
      "#ffd9a0",
      0,
      0.6,
      THREE.MathUtils.degToRad(40),
      0.6,
      2,
    );
    lampLight.position.copy(bulbCenter);
    lampLight.target.position.set(...LAMP_TARGET);
    scene.add(lampLight, lampLight.target);
  }

  let screen = null;
  let screenMaterial = null;
  let monitorLight = null;
  const monitorScreen = roomModel.getObjectByName("monitor_screen");
  if (monitorScreen) {
    screen = createMonitorScreen();
    screenMaterial = new THREE.MeshStandardMaterial({
      map: screen.texture,
      emissive: new THREE.Color("#ffffff"),
      emissiveMap: screen.texture,
      emissiveIntensity: 0,
      vertexColors: false,
      flatShading: true,
    });
    monitorScreen.traverse((object) => {
      if (!object.isMesh) return;
      applyPlanarUVs(object.geometry);
      object.material = screenMaterial;
    });
    const screenCenter = new THREE.Box3()
      .setFromObject(monitorScreen)
      .getCenter(new THREE.Vector3());
    monitorLight = new THREE.PointLight("#82aaff", 0, 1.5, 2);
    monitorLight.position.set(
      screenCenter.x,
      screenCenter.y,
      screenCenter.z + 0.3,
    );
    scene.add(monitorLight);
  }

  const mug = roomModel.getObjectByName("mug");
  const mugSize = measureMug(mug);
  const showPose = createPoser(scene, avatarModel, mug, mugSize);
  const showStella = createStella(scene, stellaModel);
  const steam = createSteam(mugSize);
  scene.add(steam.mesh);

  const roomBox = new THREE.Box3().setFromObject(roomModel);
  const centerVec = roomBox.getCenter(new THREE.Vector3());
  const roomCenter = [centerVec.x, centerVec.y, centerVec.z];
  const corners = [];
  for (const x of [roomBox.min.x, roomBox.max.x]) {
    for (const y of [roomBox.min.y, roomBox.max.y]) {
      for (const z of [roomBox.min.z, roomBox.max.z]) {
        corners.push([x, y, z]);
      }
    }
  }
  const fit = fitHalfSize(corners, roomCenter);

  let currentTheme =
    document.documentElement.dataset.theme === "night" ? "night" : "light";
  let currentAzimuth = 0;
  let currentPolar = 0;
  let targetAzimuth = 0;
  let targetPolar = 0;
  let frameId = null;
  let lastFrameTime = 0;
  let sceneSeconds = 0;
  let avatar = startAvatar(Math.random);
  let stella = startStella(Math.random);
  let writing = startWriting();
  const rateLabel = createRateLabel(canvas.parentElement);

  function applyTheme(name) {
    const theme = THEMES[name];
    document.documentElement.dataset.theme = name;
    themeButton.textContent = theme.label;
    keyLight.color.set(theme.keyColor);
    keyLight.intensity = theme.keyIntensity;
    hemisphereLight.color.set(theme.skyColor);
    hemisphereLight.groundColor.set(theme.groundColor);
    hemisphereLight.intensity = theme.hemisphereIntensity;
    scene.environmentIntensity = theme.environmentIntensity;

    const glass = new THREE.Color(theme.windowGlass);
    for (const material of windowGlassMaterials) {
      material.color.setRGB(
        glass.r / DAY_WINDOW_GLASS.r,
        glass.g / DAY_WINDOW_GLASS.g,
        glass.b / DAY_WINDOW_GLASS.b,
      );
    }
    for (const material of lampBulbMaterials) {
      material.emissiveIntensity = theme.lampBulb;
    }
    if (lampLight) {
      lampLight.intensity = theme.lampLight;
    }
    if (monitorLight) {
      monitorLight.intensity = theme.monitorLight;
    }
    if (screenMaterial) {
      screenMaterial.emissiveIntensity = theme.screenGlow;
    }
  }

  function render() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;

    const [ox, oy, oz] = cameraOffset(
      BASE_AZIMUTH + currentAzimuth,
      BASE_POLAR + currentPolar,
      CAMERA_DISTANCE,
    );
    camera.position.set(
      roomCenter[0] + ox,
      roomCenter[1] + oy,
      roomCenter[2] + oz,
    );
    camera.lookAt(roomCenter[0], roomCenter[1], roomCenter[2]);

    const aspect = width / height;
    const halfHeight = frustumHalfHeight(fit, aspect);
    camera.left = -halfHeight * aspect;
    camera.right = halfHeight * aspect;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.updateProjectionMatrix();

    renderer.render(scene, camera);
  }

  /** Avanza lo que se mueve: Stella, mi avatar, lo que escribe y su café. */
  function moveScene(seconds) {
    sceneSeconds += seconds;
    stella = advanceStella(stella, seconds, Math.random);
    showStella(stellaPose(stella));
    avatar = advanceAvatar(avatar, seconds, Math.random, deskVisit(stella));
    const written = advanceWriting(CODE_LINES, writing, seconds, isTyping(avatar));
    if (screen && hasChanged(writing, written)) screen.show(written);
    writing = written;
    const pose = avatarPose(avatar);
    showPose(pose);
    steam.show(sceneSeconds, pose.steam);
  }

  function step(now) {
    frameId = requestAnimationFrame(step);
    const elapsed = Math.max((now - lastFrameTime) / 1000, 0);
    const seconds = Math.min(elapsed, MAX_FRAME_SECONDS);
    lastFrameTime = now;

    currentAzimuth = approach(currentAzimuth, targetAzimuth, seconds, APPROACH_RATE);
    currentPolar = approach(currentPolar, targetPolar, seconds, APPROACH_RATE);
    moveScene(seconds);
    render();
    rateLabel?.count(now);
  }

  function resetTarget() {
    targetAzimuth = 0;
    targetPolar = 0;
  }

  /** Deja la escena como una foto: los dos en su sitio, la pantalla llena y sin vapor. */
  function showStillScene() {
    cancelAnimationFrame(frameId);
    frameId = null;
    resetTarget();
    currentAzimuth = 0;
    currentPolar = 0;
    screen?.show(stillWriting(PANELS[0]));
    showPose(STILL_POSE);
    showStella(STILL_STELLA);
    steam.mesh.visible = false;
    rateLabel?.showStill();
    render();
  }

  /** Echa a andar la escena. El navegador para el bucle si la pestaña no se ve. */
  function startMotion() {
    screen?.show(writing);
    moveScene(0);
    render();
    lastFrameTime = performance.now();
    frameId = requestAnimationFrame(step);
  }

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  function updateMotion() {
    if (reducedMotion.matches) {
      showStillScene();
    } else if (frameId === null) {
      startMotion();
    }
  }

  window.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse" || reducedMotion.matches) return;
    const offset = pointerOffset(
      event.clientX,
      event.clientY,
      window.innerWidth,
      window.innerHeight,
    );
    targetAzimuth = offset.azimuth;
    targetPolar = offset.polar;
  });
  document.documentElement.addEventListener("pointerleave", resetTarget);
  window.addEventListener("blur", resetTarget);

  themeButton.addEventListener("click", () => {
    currentTheme = nextTheme(currentTheme);
    try {
      localStorage.setItem("room-theme", currentTheme);
    } catch {
      // Safari con cookies bloqueadas lanza al escribir en localStorage.
    }
    applyTheme(currentTheme);
    render();
  });

  applyTheme(currentTheme);
  if (canvas.clientWidth && canvas.clientHeight) {
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
  }
  updateMotion();
  reducedMotion.addEventListener("change", updateMotion);

  new ResizeObserver(() => {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    render();
  }).observe(canvas);

  statusElement.hidden = true;
  themeButton.hidden = false;
  document.body.dataset.ready = "yes";
}

/** Lo que falle al cargar o al armar la escena se dice: no se queda en «Cargando…».
 * El aviso está en la página, porque también lo muestra ella si un módulo no baja. */
function showFailure(error) {
  console.error(error);
  const status = document.getElementById("room-status");
  status.textContent = status.dataset.failure;
  document.body.dataset.error = error?.message || String(error);
}

initRoom().catch(showFailure);
