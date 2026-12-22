/* Sirve dist/ por HTTP con un servidor propio, abre cada página en un navegador sin
   ventana y revisa desborde, letras, contraste, imágenes, los saltos de Stella, el
   movimiento del cuarto, enlaces, teclado, carga sin JavaScript, consola y peso comprimido
   en celular y escritorio, y que el cuarto avise si uno de sus archivos no baja. De una
   dirección vieja, como /cuarto/, solo revisa que lleve a la nueva. Deja capturas para
   mirarlas a ojo.

   Usa un perfil desechable: no toca tu navegador de uso diario.
   Antes de correrlo, genera el sitio con:  .venv/bin/python build_site.py

   Uso:  node tools/check-page.mjs [carpeta-de-capturas]
   Otro navegador:  BROWSER_PATH="/ruta" node tools/check-page.mjs */

import { spawn } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  realpathSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { gzipSync } from "node:zlib";

const BROWSER_CANDIDATES = [
  process.env.BROWSER_PATH,
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
];
const PORT = 9466;
const TIMEOUT_MS = 180_000;
const PROJECT = path.resolve(import.meta.dirname, "..");
const DIST_DIR = path.join(PROJECT, "dist");
const SHOTS_DIR = process.argv[2]
  ? path.resolve(process.argv[2])
  : path.join(PROJECT, "screenshots");

const VIEWPORTS = [
  { name: "celular", width: 390, height: 844, mobile: true, scale: 2 },
  { name: "escritorio", width: 1440, height: 900, mobile: false, scale: 1 },
];

// Topes en bytes comprimidos por página (salen de «Topes» en el plan del proyecto).
const WEIGHT_LIMITS = {
  "/workspace/": 1_500_000,
  default: 200_000,
};

// Una dirección vieja trae este <meta>, que dice a dónde lleva (templates/redirect.html).
const REDIRECT_META = /<meta http-equiv="refresh" content="0; url=([^"]+)">/;

// Un módulo que room.js importa y un modelo: si no bajan, cada uno falla por su lado.
const ROOM_FILES_TO_BLOCK = ["three.core.js", "avatar.glb"];

const CONTENT_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".glb": "model/gltf-binary",
  ".pdf": "application/pdf",
  ".ico": "image/x-icon",
};
// Lo que GitHub Pages sirve comprimido con gzip. También los .glb (model/gltf-binary):
// se comprobó con curl el 2026-12-17 en threejs.org, que se publica con GitHub Pages.
const GZIP_EXTENSIONS = new Set([
  ".html",
  ".css",
  ".js",
  ".mjs",
  ".json",
  ".svg",
  ".txt",
  ".glb",
]);

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  'input:not([disabled]):not([type="hidden"])',
  "select:not([disabled])",
  "textarea:not([disabled])",
  "summary",
  '[tabindex]:not([tabindex="-1"])',
].join(", ");

const FOCUS_PROPS = [
  "outline-style",
  "outline-width",
  "outline-color",
  "box-shadow",
  "background-color",
  "color",
  "border-color",
  "text-decoration-line",
];

/* Mide el contraste de cada texto visible contra el color de fondo que tiene detrás
   (WCAG 2.2, nivel AA: 4,5 en texto normal y 3 en texto grande). Las imágenes y los
   degradados de fondo no se miden, como en vitrina: detrás de lo transparente se
   asume fondo blanco. */
const CONTRAST_CHECK = `(() => {
  const parseColor = value => {
    const match = /rgba?\\(([^)]+)\\)/.exec(value);
    if (!match) return null;
    const parts = match[1].split(/[\\s,\\/]+/).filter(Boolean).map(Number);
    return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 };
  };
  const blend = (top, bottom) => ({
    r: top.r * top.a + bottom.r * (1 - top.a),
    g: top.g * top.a + bottom.g * (1 - top.a),
    b: top.b * top.a + bottom.b * (1 - top.a),
    a: 1,
  });
  const luminance = ({ r, g, b }) => {
    const linear = channel => {
      const value = channel / 255;
      return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
  };
  const backgroundOf = element => {
    const layers = [];
    for (let node = element; node; node = node.parentElement) {
      const color = parseColor(getComputedStyle(node).backgroundColor);
      if (color && color.a > 0) {
        layers.push(color);
        if (color.a === 1) break;
      }
    }
    let result = { r: 255, g: 255, b: 255, a: 1 };
    layers.reverse().forEach(layer => { result = blend(layer, result); });
    return result;
  };
  const ignoredTags = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE"]);
  const elements = document.body
    ? [document.body, ...document.body.querySelectorAll("*")]
    : [];
  const failures = [];
  let measured = 0;
  for (const element of elements) {
    if (ignoredTags.has(element.tagName)) continue;
    if (!element.getClientRects().length) continue;
    const style = getComputedStyle(element);
    if (style.visibility === "hidden") continue;
    const ownText = [...element.childNodes]
      .filter(node => node.nodeType === Node.TEXT_NODE)
      .map(node => node.textContent)
      .join(" ")
      .replace(/\\s+/g, " ")
      .trim();
    if (!ownText) continue;
    const textColor = parseColor(style.color);
    if (!textColor) continue;
    const background = backgroundOf(element);
    const text = blend(textColor, background);
    const [lighter, darker] = [luminance(text), luminance(background)].sort((a, b) => b - a);
    const ratio = (lighter + 0.05) / (darker + 0.05);
    const size = parseFloat(style.fontSize);
    const isLarge = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    const needed = isLarge ? 3 : 4.5;
    measured += 1;
    if (ratio < needed) {
      const snippet = ownText.slice(0, 40);
      failures.push('"' + snippet + '" ' + ratio.toFixed(2) + ' (pide ' + needed + ')');
    }
  }
  return { measured, failures };
})()`;

/* Dice qué está mal en cada <img>. A un archivo cortado el navegador lo da por bueno si su
   cabecera llegó: por eso se decodifica entero con ImageDecoder, que sí lo rechaza. El ancho
   y el alto escritos deben ser los del archivo; con otros, la página salta cuando la imagen
   llega. */
const IMAGE_CHECK = `(async () => {
  const isWhole = async image => {
    try {
      await image.decode();
      const response = await fetch(image.currentSrc);
      const type = response.headers.get("content-type");
      if (await ImageDecoder.isTypeSupported(type)) {
        await new ImageDecoder({ data: await response.arrayBuffer(), type }).decode();
      }
      return true;
    } catch {
      return false;
    }
  };
  const failures = [];
  for (const image of document.images) {
    const source = image.getAttribute("src");
    if (!await isWhole(image)) {
      failures.push(source + " no carga entera");
      continue;
    }
    const { naturalWidth, naturalHeight } = image;
    const written = (image.getAttribute("width") ?? "?") + " × "
      + (image.getAttribute("height") ?? "?");
    const real = naturalWidth + " × " + naturalHeight;
    if (written !== real) {
      failures.push(source + " dice medir " + written + " y mide " + real);
    }
    const { width, height } = image.getBoundingClientRect();
    const expectedHeight = width * naturalHeight / naturalWidth;
    if (width === 0 || Math.abs(height - expectedHeight) > 1) {
      failures.push(source + " sale deformada: " + width.toFixed() + " × " + height.toFixed()
        + " px, y le tocan " + expectedHeight.toFixed() + " de alto");
    }
  }
  return { count: document.images.length, failures };
})()`;

/* Dice en qué línea está Stella, a cuántos px de ella, qué pose se ve y si se mueve. Las
   líneas son la de .sep y el borde de arriba de cada sección que tiene otra encima. En su
   dibujo, la línea queda a 59 px. Su cola se mueve sola con una animación de CSS: no cuenta. */
const STELLA_STATE = `(() => {
  const stella = document.querySelector(".stella");
  const first = document.querySelector(".sep");
  if (!stella || !first) return null;
  const lines = [first, ...document.querySelectorAll(".sec + .sec")];
  const line = lines.indexOf(stella.parentElement);
  const holder = stella.parentElement.getBoundingClientRect().top;
  const inset = line === 0 ? parseFloat(getComputedStyle(first, "::before").top) : 0;
  return {
    lineCount: lines.length,
    line,
    gap: stella.getBoundingClientRect().top + 59 - holder - inset,
    pose: stella.dataset.pose,
    visiblePoses: [...stella.querySelectorAll(".stella-body > g")]
      .filter(pose => getComputedStyle(pose).display !== "none").length,
    isMoving: stella.getAnimations({ subtree: true }).some(
      animation => !(animation instanceof CSSAnimation) && animation.playState === "running",
    ),
    canScroll: document.documentElement.scrollHeight > innerHeight,
  };
})()`;

/* En cada cambio de pose compara hacia dónde mira Stella con hacia dónde fue su último
   salto, y guarda las veces que no coinciden. Si cae derecho, debe seguir mirando igual. */
const WATCH_TURNS = `(() => {
  const stella = document.querySelector(".stella");
  const body = stella.querySelector(".stella-body");
  let expected = "left";
  window.wrongTurns = [];
  new MutationObserver(() => {
    const { pose } = stella.dataset;
    if (pose === "leap") {
      const [start] = stella.getAnimations()[0].effect.getKeyframes();
      const startX = new DOMMatrix(start.transform).e;
      if (Math.abs(startX) >= 1) expected = startX < 0 ? "right" : "left";
    }
    const facing = getComputedStyle(body).scale.startsWith("-1") ? "right" : "left";
    if (facing !== expected) window.wrongTurns.push(pose + " hacia " + facing);
  }).observe(stella, { attributes: true, attributeFilter: ["data-pose"] });
})()`;

// Baja por pasos desde arriba, como un lector: de un solo brinco, Stella no despierta antes.
const SCROLL_DOWN = `(async () => {
  const end = document.documentElement.scrollHeight - innerHeight;
  for (let top = 0; top < end; top += innerHeight / 3) {
    scrollTo({ top, behavior: "instant" });
    await new Promise(resolve => setTimeout(resolve, 50));
  }
  scrollTo({ top: end, behavior: "instant" });
})()`;

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const formatKb = bytes => (bytes / 1000).toFixed(1);

function safeStat(targetPath) {
  try {
    return statSync(targetPath);
  } catch {
    return null;
  }
}

function safeRealpath(targetPath) {
  try {
    return realpathSync(targetPath);
  } catch {
    return null;
  }
}

function isInsideRoot(root, candidate) {
  const rel = path.relative(root, candidate);
  return rel === "" || (!rel.startsWith("..") && !path.isAbsolute(rel));
}

function acceptsGzip(headerValue) {
  const value = String(headerValue ?? "");
  return /\bgzip\b/i.test(value) && !/\bgzip\s*;\s*q=0(?:\.0+)?(?:\s*,|\s*$)/i.test(value);
}

function sendNotFound(res, method) {
  res.writeHead(404, {
    "Content-Type": "text/plain; charset=utf-8",
    "Cache-Control": "no-store",
  });
  res.end(method === "HEAD" ? undefined : "No encontrado");
}

function createDistServer(distDir) {
  const distRoot = path.resolve(distDir);
  const distRealRoot = realpathSync(distRoot);

  return http.createServer((req, res) => {
    const method = req.method ?? "GET";
    if (method !== "GET" && method !== "HEAD") {
      res.writeHead(405, {
        Allow: "GET, HEAD",
        "Cache-Control": "no-store",
      });
      res.end();
      return;
    }

    const rawUrl = req.url ?? "/";
    const queryIndex = rawUrl.indexOf("?");
    const rawPath = queryIndex === -1 ? rawUrl : rawUrl.slice(0, queryIndex);

    let decodedPath;
    try {
      decodedPath = decodeURIComponent(rawPath);
    } catch {
      sendNotFound(res, method);
      return;
    }

    if (!decodedPath.startsWith("/") || decodedPath.includes("\0")) {
      sendNotFound(res, method);
      return;
    }

    const candidate = path.resolve(distRoot, `.${decodedPath}`);
    if (!isInsideRoot(distRoot, candidate)) {
      sendNotFound(res, method);
      return;
    }

    let filePath;
    if (decodedPath.endsWith("/")) {
      filePath = path.join(candidate, "index.html");
    } else {
      const stat = safeStat(candidate);
      if (!stat) {
        sendNotFound(res, method);
        return;
      }
      if (stat.isDirectory()) {
        const realDir = safeRealpath(candidate);
        if (!realDir || !isInsideRoot(distRealRoot, realDir)) {
          sendNotFound(res, method);
          return;
        }
        res.writeHead(301, {
          Location: `${rawPath}/`,
          "Cache-Control": "no-store",
        });
        res.end();
        return;
      }
      filePath = candidate;
    }

    const fileStat = safeStat(filePath);
    if (!fileStat || !fileStat.isFile()) {
      sendNotFound(res, method);
      return;
    }

    const realFile = safeRealpath(filePath);
    if (!realFile || !isInsideRoot(distRealRoot, realFile)) {
      sendNotFound(res, method);
      return;
    }

    const ext = path.extname(realFile).toLowerCase();
    const rawBody = readFileSync(realFile);
    const shouldGzip = GZIP_EXTENSIONS.has(ext) && acceptsGzip(req.headers["accept-encoding"]);
    const body = shouldGzip ? gzipSync(rawBody) : rawBody;
    const headers = {
      "Content-Type": CONTENT_TYPES[ext] ?? "application/octet-stream",
      "Content-Length": body.length,
      "Cache-Control": "no-store",
    };
    if (shouldGzip) {
      headers["Content-Encoding"] = "gzip";
      headers.Vary = "Accept-Encoding";
    }

    res.writeHead(200, headers);
    res.end(method === "HEAD" ? undefined : body);
  });
}

function findHtmlFiles(dir, prefix = "") {
  const files = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...findHtmlFiles(full, rel));
    } else if (entry.isFile() && entry.name.endsWith(".html")) {
      files.push(rel);
    }
  }
  return prefix ? files : files.sort();
}

function toWebRoute(relPath) {
  if (relPath === "index.html") return "/";
  if (relPath.endsWith("/index.html")) {
    return `/${relPath.slice(0, -"index.html".length)}`;
  }
  return `/${relPath}`;
}

function toShotName(route) {
  if (route === "/") return "inicio";
  return route
    .replace(/^\/+|\/+$/g, "")
    .replace(/\.html$/, "")
    .replaceAll("/", "-");
}

function sameList(first, second) {
  return first.length === second.length
    && first.every((value, index) => value === second[index]);
}

async function connect(browser) {
  for (let attempt = 0; attempt < 60; attempt += 1) {
    if (browser.exitCode !== null || browser.signalCode !== null) {
      throw new Error("El navegador se cerró antes de responder");
    }
    try {
      const targets = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = targets.find(item => item.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch {
      /* el navegador aún está arrancando */
    }
    await sleep(250);
  }
  throw new Error("El navegador no respondió");
}

if (!existsSync(path.join(DIST_DIR, "index.html"))) {
  console.error("Falta dist/: genera el sitio con .venv/bin/python build_site.py");
  process.exit(2);
}

const browserPath = process.env.BROWSER_PATH
  ? (existsSync(process.env.BROWSER_PATH) ? process.env.BROWSER_PATH : undefined)
  : BROWSER_CANDIDATES.find(candidate => candidate && existsSync(candidate));
if (!browserPath) {
  console.error("No encontré Edge ni Chrome. Indica uno con BROWSER_PATH.");
  process.exit(2);
}

mkdirSync(SHOTS_DIR, { recursive: true });

let server = null;
let browser = null;
let socket = null;
let profile = null;
let cleanupPromise = null;
let timedOut = false;

function removeProfileSync() {
  if (!profile) return;
  try {
    rmSync(profile, { recursive: true, force: true, maxRetries: 8, retryDelay: 150 });
  } catch {
    /* si el navegador aún escribe, el sistema limpia la carpeta temporal */
  }
}

async function performCleanup() {
  if (socket) {
    const currentSocket = socket;
    socket = null;
    try {
      currentSocket.close();
    } catch {
      /* ya estaba cerrado */
    }
  }

  if (server) {
    const currentServer = server;
    server = null;
    try {
      currentServer.closeAllConnections?.();
    } catch {
      /* ignorar */
    }
    await new Promise(resolve => {
      if (!currentServer.listening) {
        resolve();
        return;
      }
      currentServer.close(() => resolve());
    });
  }

  if (browser) {
    const currentBrowser = browser;
    browser = null;
    if (currentBrowser.exitCode === null && currentBrowser.signalCode === null) {
      const exited = new Promise(resolve => currentBrowser.once("exit", resolve));
      try {
        currentBrowser.kill("SIGTERM");
      } catch {
        /* ya terminó */
      }
      await Promise.race([exited, sleep(3000)]);
      if (currentBrowser.exitCode === null && currentBrowser.signalCode === null) {
        try {
          currentBrowser.kill("SIGKILL");
        } catch {
          /* ya terminó */
        }
        await Promise.race([exited, sleep(1000)]);
      }
    }
  }

  removeProfileSync();
}

function cleanup() {
  if (!cleanupPromise) {
    cleanupPromise = performCleanup();
  }
  return cleanupPromise;
}

// Pase lo que pase, el navegador y el servidor se cierran y el perfil se borra.
process.on("exit", () => {
  if (browser && browser.exitCode === null && browser.signalCode === null) {
    try {
      browser.kill();
    } catch {
      /* ignorar */
    }
  }
  if (server?.listening) {
    try {
      server.close();
    } catch {
      /* ignorar */
    }
  }
  removeProfileSync();
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, async () => {
    await cleanup();
    process.exit(2);
  });
}

const timeout = setTimeout(async () => {
  timedOut = true;
  console.error(`La revisión no terminó en ${TIMEOUT_MS / 1000} s`);
  await cleanup();
  process.exit(2);
}, TIMEOUT_MS);
timeout.unref();

let exitCode = 2;

try {
  server = createDistServer(DIST_DIR);
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const baseUrl = `http://127.0.0.1:${server.address().port}`;

  profile = mkdtempSync(path.join(os.tmpdir(), "diorama-perfil-"));
  browser = spawn(browserPath, [
    "--headless=new",
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${profile}`,
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-extensions",
    "--window-size=1440,900",
    "about:blank",
  ], { stdio: "ignore" });

  socket = new WebSocket(await connect(browser));
  await new Promise((resolve, reject) => {
    socket.onopen = resolve;
    socket.onerror = () => reject(new Error("No se pudo conectar con el navegador"));
  });

  let nextId = 1;
  const waiting = new Map();
  const problems = [];
  const eventListeners = new Set();

  socket.onmessage = ({ data }) => {
    const message = JSON.parse(String(data));
    if (message.id) {
      waiting.get(message.id)?.resolve(message);
      waiting.delete(message.id);
      return;
    }
    const { method, params } = message;
    if (method === "Runtime.exceptionThrown") {
      problems.push(
        `excepción: ${params.exceptionDetails.exception?.description ?? params.exceptionDetails.text}`,
      );
    } else if (method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(params.type)) {
      problems.push(
        `consola ${params.type}: ${params.args.map(arg => arg.value ?? arg.description).join(" ")}`,
      );
    } else if (method === "Log.entryAdded" && params.entry.level === "error") {
      const urlPart = params.entry.url ? ` ${params.entry.url}` : "";
      problems.push(`registro: ${params.entry.text}${urlPart}`);
    }
    for (const listener of [...eventListeners]) {
      listener.onEvent(method, params);
    }
  };

  socket.onclose = () => {
    const error = new Error("Se cerró la conexión con el navegador");
    for (const pending of waiting.values()) pending.reject(error);
    waiting.clear();
    for (const listener of [...eventListeners]) {
      listener.onClose?.(error);
    }
    eventListeners.clear();
  };

  const send = (method, params = {}) => new Promise((resolve, reject) => {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      reject(new Error(`El navegador no está conectado (al enviar ${method})`));
      return;
    }
    const id = nextId;
    nextId += 1;
    waiting.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });

  const evaluate = async expression => {
    const response = await send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    if (response.error) {
      throw new Error(response.error.message ?? "falló la evaluación");
    }
    if (response.result.exceptionDetails) {
      throw new Error(
        response.result.exceptionDetails.exception?.description
          ?? response.result.exceptionDetails.text
          ?? "falló la evaluación",
      );
    }
    return response.result.result.value;
  };

  function waitForEvent(expectedMethod) {
    let entry;
    const promise = new Promise((resolve, reject) => {
      entry = {
        onEvent(method, params) {
          if (method === expectedMethod) {
            eventListeners.delete(entry);
            resolve(params);
          }
        },
        onClose(error) {
          eventListeners.delete(entry);
          reject(error);
        },
      };
      eventListeners.add(entry);
    });
    promise.catch(() => {});
    return {
      promise,
      cancel: () => eventListeners.delete(entry),
    };
  }

  let passed = 0;
  let failed = 0;
  function check(label, condition, detail = "", { showOnPass = false } = {}) {
    const suffix = detail ? ` → ${detail}` : "";
    if (condition) {
      passed += 1;
      console.log(`ok     ${label}${showOnPass ? suffix : ""}`);
    } else {
      failed += 1;
      console.log(`FALLA  ${label}${suffix}`);
    }
  }

  async function setViewport({ width, height, mobile, scale }) {
    await send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: scale,
      mobile,
    });
  }

  async function navigateAndWaitLoad(url) {
    const loaded = waitForEvent("Page.loadEventFired");
    const response = await send("Page.navigate", { url });
    if (response.error) {
      loaded.cancel();
      throw new Error(`No se pudo abrir ${url}: ${response.error.message}`);
    }
    if (response.result?.errorText) {
      loaded.cancel();
      throw new Error(`No se pudo abrir ${url}: ${response.result.errorText}`);
    }
    await loaded.promise;
  }

  async function open(url) {
    await navigateAndWaitLoad(url);
    await evaluate("document.fonts.ready.then(() => true)");
    await sleep(150);
  }

  /** Captura lo que se ve ahora, como PNG en base64. */
  async function capture() {
    const { result } = await send("Page.captureScreenshot", { format: "png" });
    return result.data;
  }

  async function shot(name) {
    await evaluate("window.scrollTo({ top: 0, behavior: 'instant' })");
    await sleep(150);
    writeFileSync(path.join(SHOTS_DIR, `${name}.png`), Buffer.from(await capture(), "base64"));
  }

  async function checkImages(label) {
    const images = await evaluate(IMAGE_CHECK);
    if (images.count === 0) return;
    check(
      `${label}: cargan las imágenes (${images.count}), con su tamaño y sin deformarse`,
      images.failures.length === 0,
      images.failures.join(" | "),
    );
  }

  async function checkLinks(route, pageUrl) {
    const links = await evaluate(`(() => [...document.querySelectorAll("a[href]")].map(anchor => {
      const rawAttr = anchor.getAttribute("href") ?? "";
      const raw = rawAttr.trim();
      let hashExists = null;
      if (raw.startsWith("#") && raw.length > 1) {
        const targetId = raw.slice(1);
        let decodedId = targetId;
        try { decodedId = decodeURIComponent(targetId); } catch {}
        hashExists = document.getElementById(targetId) !== null
          || document.getElementById(decodedId) !== null;
      }
      return { rawAttr, raw, hashExists };
    }))()`);

    const badLinks = [];
    for (const link of links) {
      const { raw, hashExists } = link;
      if (!raw) {
        badLinks.push("(vacío): href vacío");
        continue;
      }
      if (raw === "#") {
        badLinks.push("#: ancla vacía");
        continue;
      }
      if (raw.startsWith("#")) {
        if (!hashExists) {
          badLinks.push(`${raw}: no existe ese id en la página`);
        }
        continue;
      }

      let parsed;
      try {
        parsed = new URL(raw, pageUrl);
      } catch {
        badLinks.push(`${raw}: dirección inválida`);
        continue;
      }

      if (parsed.origin === baseUrl) {
        try {
          const response = await fetch(parsed.href, { redirect: "follow" });
          await response.body?.cancel();
          if (response.status !== 200) {
            badLinks.push(`${raw}: respondió ${response.status}`);
          }
        } catch (error) {
          badLinks.push(`${raw}: error al pedirlo (${error.message})`);
        }
      } else if (parsed.protocol === "mailto:") {
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(parsed.pathname)) {
          badLinks.push(`${raw}: no lleva una dirección de correo completa`);
        }
      } else if (parsed.protocol !== "https:") {
        badLinks.push(`${raw}: protocolo ${parsed.protocol} no permitido`);
      }
    }

    check(
      `${route}: los ${links.length} enlaces van a un lugar válido`,
      badLinks.length === 0,
      badLinks.join(" | "),
    );

    return links.map(link => link.rawAttr).sort();
  }

  async function checkKeyboard(route) {
    const setup = await evaluate(`(() => {
      if (document.activeElement && typeof document.activeElement.blur === "function") {
        document.activeElement.blur();
      }
      const props = ${JSON.stringify(FOCUS_PROPS)};
      const readStyles = element => {
        const computed = getComputedStyle(element);
        const values = {};
        for (const prop of props) values[prop] = computed.getPropertyValue(prop);
        return values;
      };
      const describe = element => {
        const text = (element.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 30);
        const tag = element.tagName.toLowerCase();
        const id = element.id ? "#" + element.id : "";
        return text ? tag + id + ' "' + text + '"' : tag + id;
      };
      const elements = [...document.querySelectorAll(${JSON.stringify(FOCUSABLE_SELECTOR)})]
        .filter(el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden");
      const before = elements.map(readStyles);
      const labels = elements.map(describe);
      window.__dioramaFocusCheck = { elements, labels };
      return { count: elements.length, before, labels };
    })()`);

    if (setup.count === 0) {
      await evaluate("delete window.__dioramaFocusCheck; true");
      check(
        `${route}: Tab recorre los 0 elementos en orden`,
        true,
        "sin elementos enfocables",
        { showOnPass: true },
      );
      check(
        `${route}: el foco se ve en cada uno`,
        true,
        "sin elementos enfocables",
        { showOnPass: true },
      );
      return;
    }

    const visited = [];
    try {
      await send("Page.bringToFront");
      for (let step = 0; step < setup.count; step += 1) {
        await send("Input.dispatchKeyEvent", {
          type: "rawKeyDown",
          key: "Tab",
          code: "Tab",
          windowsVirtualKeyCode: 9,
        });
        await send("Input.dispatchKeyEvent", {
          type: "keyUp",
          key: "Tab",
          code: "Tab",
          windowsVirtualKeyCode: 9,
        });
        await sleep(50);

        const activeInfo = await evaluate(`(() => {
          const state = window.__dioramaFocusCheck;
          const active = document.activeElement;
          const index = state.elements.indexOf(active);
          const props = ${JSON.stringify(FOCUS_PROPS)};
          const styles = {};
          if (active && active !== document.body && active !== document.documentElement) {
            const computed = getComputedStyle(active);
            for (const prop of props) styles[prop] = computed.getPropertyValue(prop);
          }
          const describe = element => {
            if (!element) return "ninguno";
            const text = (element.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 30);
            const tag = element.tagName.toLowerCase();
            const id = element.id ? "#" + element.id : "";
            return text ? tag + id + ' "' + text + '"' : tag + id;
          };
          return {
            index,
            label: index >= 0 ? state.labels[index] : describe(active),
            styles,
          };
        })()`);
        visited.push(activeInfo);
      }
    } finally {
      if (socket && socket.readyState === WebSocket.OPEN) {
        try {
          await evaluate("delete window.__dioramaFocusCheck; true");
        } catch {
          /* ignorar si se cerró la página */
        }
      }
    }

    const orderMismatches = [];
    for (let i = 0; i < setup.count; i += 1) {
      if (visited[i].index !== i) {
        orderMismatches.push(
          `paso ${i + 1}: esperaba ${setup.labels[i]}, recibió ${visited[i].label}`,
        );
      }
    }
    check(
      `${route}: Tab recorre los ${setup.count} elementos en orden`,
      orderMismatches.length === 0,
      orderMismatches.slice(0, 5).join(" | "),
    );

    const invisibleFocus = [];
    for (let i = 0; i < setup.count; i += 1) {
      const visit = visited.find(item => item.index === i);
      if (!visit) {
        invisibleFocus.push(`${setup.labels[i]} (no recibió foco)`);
        continue;
      }
      const changed = FOCUS_PROPS.some(prop => visit.styles[prop] !== setup.before[i][prop]);
      if (!changed) {
        invisibleFocus.push(setup.labels[i]);
      }
    }
    check(
      `${route}: el foco se ve en cada uno`,
      invisibleFocus.length === 0,
      invisibleFocus.join(" | "),
    );
  }

  async function checkWithoutJavaScript(route, pageUrl, jsHrefs) {
    await send("Emulation.setScriptExecutionDisabled", { value: true });
    try {
      await navigateAndWaitLoad(pageUrl);
      await sleep(150);
    } finally {
      if (socket && socket.readyState === WebSocket.OPEN) {
        try {
          await send("Emulation.setScriptExecutionDisabled", { value: false });
        } catch {
          /* ignorar si se cerró el navegador */
        }
      }
    }

    const noJs = await evaluate(`({
      hasH1: [...document.querySelectorAll("h1")].some(el => {
        if (!el.getClientRects().length) return false;
        if (getComputedStyle(el).visibility === "hidden") return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      }),
      hrefs: [...document.querySelectorAll("a[href]")]
        .map(anchor => anchor.getAttribute("href") ?? "")
        .sort(),
    })`);

    const issues = [];
    if (!noJs.hasH1) issues.push("no hay h1 visible");
    if (!sameList(jsHrefs, noJs.hrefs)) {
      issues.push(`enlaces distintos (con JS: ${jsHrefs.length}, sin JS: ${noJs.hrefs.length})`);
    }
    check(
      `${route}: sin JavaScript se ve el título y los mismos enlaces`,
      issues.length === 0,
      issues.join("; "),
    );
  }

  const isResting = (stella, line) => stella.line === line
    && Math.abs(stella.gap) <= 1
    && stella.visiblePoses === 1
    && ["awake", "sleep"].includes(stella.pose)
    && !stella.isMoving;

  const describeStella = stella => `línea ${stella.line} de 0 a ${stella.lineCount - 1}, a `
    + `${stella.gap.toFixed(1)} px, pose ${stella.pose}, ${stella.visiblePoses} a la vista`
    + (stella.isMoving ? ", en movimiento" : "");

  async function waitForStella(isReady, timeoutMs = 4000) {
    const deadline = Date.now() + timeoutMs;
    let stella = await evaluate(STELLA_STATE);
    while (!isReady(stella) && Date.now() < deadline) {
      await sleep(50);
      stella = await evaluate(STELLA_STATE);
    }
    return stella;
  }

  const setReducedMotion = value => send("Emulation.setEmulatedMedia", {
    features: [{ name: "prefers-reduced-motion", value }],
  });

  // Una vez en toda la corrida: esperar a que se duerma toma 5 s.
  let hasCheckedSleep = false;

  async function checkStella(label) {
    const start = await evaluate(STELLA_STATE);
    if (start === null || start.lineCount < 2) return;

    await setReducedMotion("reduce");
    await evaluate(SCROLL_DOWN);
    await sleep(500);
    const still = await evaluate(STELLA_STATE);
    check(
      `${label}: con menos movimiento, Stella sigue dormida en la primera línea`,
      isResting(still, 0) && still.pose === "sleep",
      describeStella(still),
    );

    await setReducedMotion("no-preference");
    await evaluate(WATCH_TURNS);
    const lastLine = start.canScroll ? start.lineCount - 1 : 0;
    await evaluate(SCROLL_DOWN);
    const below = await waitForStella(stella => isResting(stella, lastLine));
    check(
      `${label}: al bajar, Stella llega a la línea ${lastLine}`,
      isResting(below, lastLine),
      describeStella(below),
    );

    await evaluate("window.scrollTo({ top: 0, behavior: 'instant' })");
    const above = await waitForStella(stella => isResting(stella, 0));
    check(
      `${label}: al volver arriba, Stella vuelve a la primera línea`,
      isResting(above, 0),
      describeStella(above),
    );

    if (lastLine > 0) {
      const wrongTurns = await evaluate("window.wrongTurns");
      check(
        `${label}: Stella mira hacia donde salta y al caer no voltea`,
        wrongTurns.length === 0,
        wrongTurns.join(", "),
      );
    }

    if (!hasCheckedSleep && lastLine > 0) {
      hasCheckedSleep = true;
      const asleep = await waitForStella(stella => stella.pose === "sleep", 7000);
      check(
        `${label}: quieta, Stella se vuelve a dormir`,
        isResting(asleep, 0) && asleep.pose === "sleep",
        describeStella(asleep),
      );
    }
    await send("Emulation.setEmulatedMedia", { features: [] });
  }

  /** Espera a que el cuarto se dibuje. Devuelve "yes", o el error si no pudo. */
  async function waitForRoom(timeoutMs = 10_000) {
    const deadline = Date.now() + timeoutMs;
    let state = "";
    while (!state && Date.now() < deadline) {
      state = await evaluate(`document.body.dataset.error ?? document.body.dataset.ready ?? ""`);
      if (!state) await sleep(50);
    }
    return state || "no cargó a tiempo";
  }

  async function checkRoomMotion(label) {
    if (!await evaluate(`document.getElementById("room") !== null`)) return;
    const changesWith = async preference => {
      await setReducedMotion(preference);
      await sleep(200);
      const before = await capture();
      await sleep(500);
      return await capture() !== before;
    };

    const state = await waitForRoom();
    check(`${label}: el cuarto se dibuja`, state === "yes", state);
    if (state !== "yes") return;
    check(
      `${label}: el cuarto se mueve`,
      await changesWith("no-preference"),
      "dos capturas seguidas salieron iguales",
    );
    check(
      `${label}: con menos movimiento, el cuarto queda quieto`,
      !await changesWith("reduce"),
      "dos capturas seguidas salieron distintas",
    );
    await send("Emulation.setEmulatedMedia", { features: [] });
  }

  /** Espera a que el navegador llegue a una dirección y devuelve en cuál quedó. */
  async function waitForRoute(expected, timeoutMs = 5000) {
    const deadline = Date.now() + timeoutMs;
    let route = "";
    while (route !== expected && Date.now() < deadline) {
      await sleep(50);
      const { result } = await send("Page.getFrameTree");
      route = result.frameTree.frame.url.slice(baseUrl.length);
    }
    return route;
  }

  /** Una dirección vieja lleva a la nueva: el script guarda el «?»; sin él salta el <meta>. */
  async function checkRedirect({ route, url, target }) {
    await send("Page.navigate", { url: `${url}?medir` });
    const scripted = await waitForRoute(`${target}?medir`);
    check(
      `${route}: lleva a ${target} y guarda lo que va después del «?»`,
      scripted === `${target}?medir`,
      `quedó en ${scripted}`,
    );

    await send("Emulation.setScriptExecutionDisabled", { value: true });
    await send("Page.navigate", { url });
    const plain = await waitForRoute(target);
    check(
      `${route}: sin JavaScript también lleva a ${target}`,
      plain === target,
      `quedó en ${plain}`,
    );
    await sleep(300);
    await send("Emulation.setScriptExecutionDisabled", { value: false });
  }

  /** Si un archivo del cuarto no baja, la página lo dice y no se queda en «Cargando…». */
  async function checkRoomFailure({ route, url }) {
    if (!await evaluate(`document.getElementById("room") !== null`)) return;
    await send("Network.enable");
    await send("Network.setCacheDisabled", { cacheDisabled: true });
    for (const file of ROOM_FILES_TO_BLOCK) {
      await send("Network.setBlockedURLs", { urls: [`*/${file}*`] });
      await open(url);
      const state = await waitForRoom();
      const { shown, expected } = await evaluate(`(() => {
        const status = document.getElementById("room-status");
        return { shown: status.hidden ? "" : status.textContent, expected: status.dataset.failure };
      })()`);
      check(
        `${route}: si no baja ${file}, lo dice`,
        state !== "yes" && Boolean(expected) && shown === expected,
        `se lee «${shown}» (${state})`,
      );
    }
    await send("Network.setBlockedURLs", { urls: [] });
    await send("Network.setCacheDisabled", { cacheDisabled: false });
    await send("Network.disable");
  }

  async function measureWeight(pageUrl) {
    await send("Network.enable");
    await send("Network.setCacheDisabled", { cacheDisabled: true });

    let totalBytes = 0;
    const inFlight = new Set();
    let loadFired = false;
    let idleTimer = null;
    let resolveDone;
    let rejectDone;
    const done = new Promise((resolve, reject) => {
      resolveDone = resolve;
      rejectDone = reject;
    });
    done.catch(() => {});

    const scheduleIdle = () => {
      if (idleTimer !== null) {
        clearTimeout(idleTimer);
        idleTimer = null;
      }
      if (loadFired && inFlight.size === 0) {
        idleTimer = setTimeout(() => {
          resolveDone();
        }, 1000);
      }
    };

    const listener = {
      onEvent(method, params) {
        if (method === "Network.requestWillBeSent") {
          inFlight.add(params.requestId);
          if (idleTimer !== null) {
            clearTimeout(idleTimer);
            idleTimer = null;
          }
        } else if (method === "Network.loadingFinished") {
          totalBytes += params.encodedDataLength ?? 0;
          inFlight.delete(params.requestId);
          scheduleIdle();
        } else if (method === "Network.loadingFailed") {
          inFlight.delete(params.requestId);
          scheduleIdle();
        } else if (method === "Page.loadEventFired") {
          loadFired = true;
          scheduleIdle();
        }
      },
      onClose(error) {
        rejectDone(error);
      },
    };

    eventListeners.add(listener);
    try {
      const response = await send("Page.navigate", { url: pageUrl });
      if (response.error) {
        throw new Error(`No se pudo abrir ${pageUrl}: ${response.error.message}`);
      }
      if (response.result?.errorText) {
        throw new Error(`No se pudo abrir ${pageUrl}: ${response.result.errorText}`);
      }
      await done;
      return totalBytes;
    } finally {
      if (idleTimer !== null) clearTimeout(idleTimer);
      eventListeners.delete(listener);
      if (socket && socket.readyState === WebSocket.OPEN) {
        try {
          await send("Network.setCacheDisabled", { cacheDisabled: false });
          await send("Network.disable");
        } catch {
          /* ignorar si se cerró el navegador */
        }
      }
    }
  }

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Log.enable");

  const pages = findHtmlFiles(DIST_DIR).map(relPath => {
    const route = toWebRoute(relPath);
    return {
      route,
      shotName: toShotName(route),
      url: `${baseUrl}${encodeURI(route)}`,
      target: REDIRECT_META.exec(readFileSync(path.join(DIST_DIR, relPath), "utf8"))?.[1],
    };
  });

  for (const page of pages) {
    problems.length = 0;
    if (page.target) {
      await checkRedirect(page);
      continue;
    }

    for (const viewport of VIEWPORTS) {
      await setViewport(viewport);
      await open(page.url);

      const scroll = await evaluate(`({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
      })`);
      check(
        `${page.route} ${viewport.name}: sin desplazamiento horizontal`,
        scroll.scrollWidth <= scroll.clientWidth,
        `${scroll.scrollWidth} px > ${scroll.clientWidth} px`,
      );

      const fonts = await evaluate(`[...document.fonts].map(face => ({
        family: face.family.replaceAll('"', ""),
        status: face.status,
      }))`);
      const hasFontError = fonts.some(face => face.status === "error");
      const hasLoadedFont = fonts.some(face => face.status === "loaded");
      const fontsDetail = fonts.length > 0
        ? fonts.map(face => `${face.family}: ${face.status}`).join(", ")
        : "sin fuentes en document.fonts";
      check(
        `${page.route} ${viewport.name}: cargan las letras`,
        !hasFontError && hasLoadedFont,
        fontsDetail,
      );

      const contrast = await evaluate(CONTRAST_CHECK);
      check(
        `${page.route} ${viewport.name}: contraste AA en ${contrast.measured} textos`,
        contrast.failures.length === 0,
        contrast.failures.join(" | "),
      );
      await checkImages(`${page.route} ${viewport.name}`);

      await shot(`${page.shotName}-${viewport.name}`);
      await checkStella(`${page.route} ${viewport.name}`);
      await checkRoomMotion(`${page.route} ${viewport.name}`);
    }

    const desktopViewport = VIEWPORTS.find(viewport => viewport.name === "escritorio");
    if (VIEWPORTS.at(-1) !== desktopViewport) {
      await setViewport(desktopViewport);
      await open(page.url);
    }

    const jsHrefs = await checkLinks(page.route, page.url);
    await checkKeyboard(page.route);
    await checkWithoutJavaScript(page.route, page.url, jsHrefs);

    const weightBytes = await measureWeight(page.url);
    const weightLimit = WEIGHT_LIMITS[page.route] ?? WEIGHT_LIMITS.default;
    check(
      `${page.route}: pesa ${formatKb(weightBytes)} kB comprimido (tope ${formatKb(weightLimit)} kB)`,
      weightBytes <= weightLimit,
      `pasa el tope por ${formatKb(weightBytes - weightLimit)} kB`,
    );

    const uniqueProblems = [...new Set(problems)];
    check(
      `${page.route}: sin errores ni avisos en la consola`,
      problems.length === 0,
      uniqueProblems.join(" | "),
    );
    // Va después de mirar la consola: un archivo bloqueado escribe errores en ella.
    await checkRoomFailure(page);
    problems.length = 0;
  }

  const total = passed + failed;
  console.log(`${total} revisiones: ${passed} pasaron y ${failed} fallaron`);
  exitCode = failed === 0 ? 0 : 1;
} catch (error) {
  if (!timedOut) {
    console.error(error instanceof Error ? error.message : String(error));
  }
  exitCode = 2;
} finally {
  clearTimeout(timeout);
  await cleanup();
}

process.exit(exitCode);
