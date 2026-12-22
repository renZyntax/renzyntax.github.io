// Escena 3D de /cuarto/: carga cuarto.glb y avatar.glb, enciende la lámpara y el
// monitor de noche, cambia de tema y gira suavemente la cámara con el cursor.

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { CODE_LINES } from "./monitor-code.js";
import {
  BASE_AZIMUTH,
  BASE_POLAR,
  THEMES,
  approach,
  cameraOffset,
  fitHalfSize,
  frustumHalfHeight,
  nextTheme,
  pointerOffset,
} from "./room-view.js";

const LAMP_TARGET = [1.4, 0.76, 0.48];

const CAMERA_DISTANCE = 10;
const APPROACH_RATE = 6;
const ANGLE_EPSILON = 0.01;
const DAY_WINDOW_GLASS = new THREE.Color("#9cc6e4");
const SCREEN_WIDTH = 512;
const SCREEN_HEIGHT = 288;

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

/** Dibuja el layout dwindle de kitty con las barras de CODE_LINES en una textura. */
function createMonitorTexture() {
  const screenCanvas = document.createElement("canvas");
  screenCanvas.width = SCREEN_WIDTH;
  screenCanvas.height = SCREEN_HEIGHT;
  const ctx = screenCanvas.getContext("2d");

  ctx.fillStyle = "#011627";
  ctx.fillRect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT);

  const margin = 8;
  const gap = 8;
  const border = 2;
  const radius = 6;
  const titleHeight = 8;
  const colWidth = (SCREEN_WIDTH - margin * 2 - gap) / 2;
  const fullHeight = SCREEN_HEIGHT - margin * 2;
  const rightHeight = (fullHeight - gap) / 2;
  const rightX = margin + colWidth + gap;

  const panels = [
    {
      x: margin,
      y: margin,
      width: colWidth,
      height: fullHeight,
      borderColor: "#00ffff",
      titleColor: "#00ffff",
    },
    {
      x: rightX,
      y: margin,
      width: colWidth,
      height: rightHeight,
      borderColor: "#ff3333",
      titleColor: "#125461",
    },
    {
      x: rightX,
      y: margin + rightHeight + gap,
      width: colWidth,
      height: rightHeight,
      borderColor: "#ff3333",
      titleColor: "#125461",
    },
  ];

  const padX = 8;
  const padY = 6;
  const charWidth = 3;
  const barHeight = 4;
  const lineStep = 7;
  let lineIndex = 0;

  for (const panel of panels) {
    ctx.save();
    traceRoundedRect(ctx, panel.x, panel.y, panel.width, panel.height, radius);
    ctx.clip();

    ctx.fillStyle = panel.titleColor;
    ctx.fillRect(panel.x, panel.y, panel.width, titleHeight);

    const contentLeft = panel.x + padX;
    const contentRight = panel.x + panel.width - padX;
    const maxY = panel.y + panel.height - padY;
    let y = panel.y + titleHeight + padY;

    while (lineIndex < CODE_LINES.length && y + barHeight <= maxY) {
      const line = CODE_LINES[lineIndex];
      for (const [column, length, token] of line) {
        const barX = contentLeft + column * charWidth;
        const barWidth = Math.min(length * charWidth, contentRight - barX);
        if (barWidth <= 0) continue;
        ctx.fillStyle = CODE_COLORS[token] ?? "#d6deeb";
        ctx.fillRect(barX, y, barWidth, barHeight);
      }
      y += lineStep;
      lineIndex += 1;
    }
    ctx.restore();

    traceRoundedRect(
      ctx,
      panel.x + border / 2,
      panel.y + border / 2,
      panel.width - border,
      panel.height - border,
      radius,
    );
    ctx.strokeStyle = panel.borderColor;
    ctx.lineWidth = border;
    ctx.stroke();
  }

  const texture = new THREE.CanvasTexture(screenCanvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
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
    statusElement.textContent = "Tu navegador no puede mostrar mi workspace en 3D.";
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
  let roomModel;
  let avatarModel;
  try {
    const [roomGltf, avatarGltf] = await Promise.all([
      loader.loadAsync("/models/cuarto.glb"),
      loader.loadAsync("/models/avatar.glb"),
    ]);
    roomModel = roomGltf.scene;
    avatarModel = avatarGltf.scene;
  } catch (error) {
    statusElement.textContent =
      "No se pudo cargar mi workspace. Vuelve a intentarlo en un momento.";
    document.body.dataset.error = error?.message || String(error);
    return;
  }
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

  let screenMaterial = null;
  let monitorLight = null;
  const monitorScreen = roomModel.getObjectByName("monitor_screen");
  if (monitorScreen) {
    const screenTexture = createMonitorTexture();
    screenMaterial = new THREE.MeshStandardMaterial({
      map: screenTexture,
      emissive: new THREE.Color("#ffffff"),
      emissiveMap: screenTexture,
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

  function needsMotion() {
    return (
      Math.abs(currentAzimuth - targetAzimuth) >= ANGLE_EPSILON ||
      Math.abs(currentPolar - targetPolar) >= ANGLE_EPSILON
    );
  }

  function step(now) {
    frameId = null;
    const seconds = Math.min(Math.max((now - lastFrameTime) / 1000, 0), 0.1);
    lastFrameTime = now;

    currentAzimuth = approach(currentAzimuth, targetAzimuth, seconds, APPROACH_RATE);
    currentPolar = approach(currentPolar, targetPolar, seconds, APPROACH_RATE);

    if (needsMotion()) {
      render();
      frameId = requestAnimationFrame(step);
    } else {
      currentAzimuth = targetAzimuth;
      currentPolar = targetPolar;
      render();
    }
  }

  function requestMotion() {
    if (frameId !== null || !needsMotion()) return;
    lastFrameTime = performance.now();
    frameId = requestAnimationFrame(step);
  }

  function resetTarget() {
    targetAzimuth = 0;
    targetPolar = 0;
    requestMotion();
  }

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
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
    requestMotion();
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
  themeButton.hidden = false;
  if (canvas.clientWidth && canvas.clientHeight) {
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
  }
  render();

  new ResizeObserver(() => {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    render();
  }).observe(canvas);

  statusElement.hidden = true;
  document.body.dataset.ready = "yes";
}

initRoom();
