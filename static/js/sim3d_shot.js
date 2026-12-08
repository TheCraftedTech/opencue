// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* 3D-Simulation: BILDER UND ZIELWINKEL auf Anforderung des Servers (MCP, app/sim_shot.py). Gezeichnet wird in einer eigenen, unsichtbaren Szene mit derselben Buehne, denselben
 * Scheinwerfer-Modellen und denselben DMX-Werten - die Ansicht des Benutzers bleibt unberuehrt, es muss kein 3D-Panel offen sein. Die Szene bleibt kurz erhalten (naechstes Bild
 * schneller) und wird dann abgebaut.
 * Auftraege: {id, op: "render", mode: "plan" | "live", views: [{label, azimuth, elevation, zoom, fov, position, target, rotation: [Schwenk, Neigung, Rollen], names}], sheet, overview, labels, glow, light, aim: "all" | [Ids]}
 *            {id, op: "aim", fixtures: [Ids], target: [x, y, z]} */
import * as THREE from "three";
import { createCapture } from "/static/js/sim3d.js";
import { solveAim, canAim } from "/static/js/sim3d_aim.js";

const KEEP_MS = 45000;
const SINGLE = [1280, 720];
const SEVERAL = [960, 540];
const TILE = [640, 360];                       // Feld des Sammelbilds (3 x 3 = 1920 x 1080)
const GLOW_COLOR = "#00e5ff";
const GLOW_LAYER = 29;                         // eigene Ebene fuer den Masken-Durchgang des Leuchtrands (Ebene 1 gehoert dem Tiefenbild der 3D-Ansicht: Buehne und Boden)
let scene = null;                  // { host, sim, builder, timer }
let queue = Promise.resolve();

/* Im minimierten oder verdeckten Fenster drosselt der Browser die Zeitgeber der Seite (1x je Sekunde, nach 5 Minuten 1x je Minute) und zeichnet keine Bilder mehr. Bilder fuer die KI muessen trotzdem
 * sofort fertig werden: gewartet wird deshalb ueber einen Zeitgeber in einem eigenen Worker (nicht gedrosselt). */
let ticker = null;
const waiting = new Map();
let ticks = 0;
function sleep(ms) {
  if (ticker === null) {
    try {
      ticker = new Worker(URL.createObjectURL(new Blob(["onmessage = (e) => setTimeout(() => postMessage(e.data.id), e.data.ms);"], { type: "text/javascript" })));
      ticker.onmessage = (e) => { const done = waiting.get(e.data); waiting.delete(e.data); if (done) done(); };
    } catch (err) { ticker = false; }
  }
  if (!ticker) return new Promise((resolve) => setTimeout(resolve, ms));
  return new Promise((resolve) => { waiting.set(++ticks, resolve); ticker.postMessage({ id: ticks, ms }); });
}
const reply = (payload) => { if (window.__panelAPI && window.__panelAPI.sendToServer) window.__panelAPI.sendToServer("sim_shot_reply", payload); };
const showFixtures = () => { try { return (typeof client !== "undefined" && client.state && client.state.fixtures) || {}; } catch (err) { return {}; } };

function close() {
  if (!scene) return;
  clearTimeout(scene.timer);
  try { scene.sim.destroy(); } catch (err) { console.error(err); }
  scene.host.remove();
  scene = null;
}

/** Szene aufbauen (oder die noch vorhandene nehmen) und auf den Stand des Servers bringen. */
async function open() {
  if (!scene) {
    const host = document.createElement("div");
    host.className = "sim3d";
    host.setAttribute("aria-hidden", "true");
    host.style.cssText = "position:fixed;left:-20000px;top:0;width:" + SINGLE[0] + "px;height:" + SINGLE[1] + "px;pointer-events:none;overflow:hidden";
    document.body.appendChild(host);
    const made = createCapture(host);
    if (!made) { host.remove(); throw new Error("This computer's browser cannot draw 3D (WebGL)."); }
    // eigenes Fotolicht, nur in dieser unsichtbaren Szene (die Raum-Einstellungen der Show bleiben): von oben und schraeg von vorn, damit Koerper Kontur bekommen
    const fill = new THREE.HemisphereLight(0xffffff, 0x777780, 0);
    const key = new THREE.DirectionalLight(0xffffff, 0);
    made.sim.scene.add(fill, key, key.target);
    scene = { host, sim: made.sim, builder: made.builder, timer: 0, fill, key };
  }
  clearTimeout(scene.timer);
  const response = await fetch("/api/sim-stage", { cache: "no-store" });
  const stage = await response.json();
  scene.room = stage.room || {};
  scene.sim.room.apply(scene.room);
  scene.builder.captureLoad(stage);
  await scene.builder.ready();                       // Scheinwerfer-Modelle und eigene 3D-Dateien
  await sleep(250);
  return scene;
}

function sceneBox(builder) {
  const box = new THREE.Box3();
  const grow = (entry) => { if (entry.group.visible !== false) { entry.group.updateMatrixWorld(true); box.expandByObject(entry.mesh); } };
  builder._api.entries.forEach(grow);
  builder._api.fixtureEntries.forEach(grow);
  if (box.isEmpty()) box.set(new THREE.Vector3(-5, -4, 0), new THREE.Vector3(5, 4, 4));
  return box;
}

/** Kamera setzen: Azimut 0 = vom Publikum (aus -Y), 90 = von rechts; Hoehe 90 = von oben. Ohne eigenen Standort so weit weg, dass die ganze Buehne ins Bild passt.
 * Mit Standort und `rotation` [Schwenk, Neigung, Rollen] schaut die Kamera in diese Richtung: Schwenk 0 = nach hinten (+Y), 90 = nach rechts (+X); Neigung negativ = nach unten. */
function aimCamera(camera, view, box, width, height) {
  camera.clearViewOffset();
  camera.up.set(0, 0, 1);
  camera.fov = Number.isFinite(view.fov) ? Math.max(10, Math.min(110, view.fov)) : 45;
  camera.aspect = width / height;
  let target = Array.isArray(view.target) ? new THREE.Vector3(...view.target) : box.getCenter(new THREE.Vector3());
  if (Array.isArray(view.position)) {
    camera.position.set(...view.position);
    if (camera.position.z < 0.05) camera.position.z = 0.05;
    if (Array.isArray(view.rotation)) {
      const [pan, tilt, roll] = [0, 1, 2].map((i) => THREE.MathUtils.degToRad(view.rotation[i] || 0));
      const forward = new THREE.Vector3(Math.sin(pan) * Math.cos(tilt), Math.cos(pan) * Math.cos(tilt), Math.sin(tilt));
      camera.up.set(-Math.sin(pan) * Math.sin(tilt), -Math.cos(pan) * Math.sin(tilt), Math.cos(tilt)).applyAxisAngle(forward, roll);       // auch senkrecht nach unten eindeutig
      target = camera.position.clone().add(forward);
    }
  } else {
    const az = THREE.MathUtils.degToRad(view.azimuth || 0);
    const el = THREE.MathUtils.degToRad(Math.max(-10, Math.min(89.5, view.elevation || 0)));
    const back = new THREE.Vector3(Math.sin(az) * Math.cos(el), -Math.cos(az) * Math.cos(el), Math.sin(el));          // vom Ziel zur Kamera
    const forward = back.clone().negate();
    const right = new THREE.Vector3().crossVectors(forward, camera.up).normalize();
    const up = new THREE.Vector3().crossVectors(right, forward);
    const tv = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2);
    const th = tv * camera.aspect;
    let distance = 2;
    for (let i = 0; i < 8; i++) {                      // alle Ecken der Buehne muessen ins Bild
      const corner = new THREE.Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(target);
      const depth = corner.dot(forward);
      distance = Math.max(distance, Math.abs(corner.dot(right)) / th - depth, Math.abs(corner.dot(up)) / tv - depth);
    }
    distance = (distance * 1.12) / Math.max(0.2, Math.min(10, view.zoom || 1));
    camera.position.copy(target).addScaledVector(back, distance);
    if (camera.position.z < 0.05) camera.position.z = 0.05;
  }
  camera.lookAt(target);
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld(true);
  return target;
}

/** Standort und Blickrichtung der gerade gesetzten Kamera (fuer die Bildunterschrift und die Antwort an die KI). */
function cameraInfo(camera, label) {
  const forward = camera.getWorldDirection(new THREE.Vector3());
  const round = (v, d) => { const n = Math.round(v * d) / d; return n === 0 ? 0 : n; };
  const flat = Math.hypot(forward.x, forward.y) < 0.02;                   // senkrecht: der Schwenk steckt nur noch in der Bild-Oberkante
  const pan = flat ? Math.atan2(camera.up.x, camera.up.y) : Math.atan2(forward.x, forward.y);
  return { view: label, position: [round(camera.position.x, 10), round(camera.position.y, 10), round(camera.position.z, 10)],
    pan: round(THREE.MathUtils.radToDeg(pan), 1) === -180 ? 180 : round(THREE.MathUtils.radToDeg(pan), 1), tilt: round(THREE.MathUtils.radToDeg(Math.asin(Math.max(-1, Math.min(1, forward.z)))), 1) };
}

async function renderView(current, view, box, width, height) {
  const { sim } = current;
  current.host.style.width = width + "px";
  current.host.style.height = height + "px";
  sim.renderer.setPixelRatio(1);
  sim.renderer.setSize(width, height, false);
  const target = aimCamera(sim.camera, view, box, width, height);
  current.key.position.copy(sim.camera.position).add(new THREE.Vector3(-4, 0, 6));                  // aus Blickrichtung, etwas links oben
  current.key.target.position.copy(target);
  current.key.target.updateMatrixWorld(true);
  sim.invalidate();
  for (let i = 0; i < 3; i++) { sim.runHooks(); await sleep(i === 0 ? 120 : 30); }
  // sichtbar: Shader nebenher uebersetzen, damit die Oberflaeche nicht stockt. Versteckt fragt compileAsync mit gedrosselten Zeitgebern nach - dann einfach sofort uebersetzen.
  try { if (document.hidden) sim.renderer.compile(sim.scene, sim.camera); else await sim.renderer.compileAsync(sim.scene, sim.camera); } catch (err) { /* dann uebersetzt render() selbst */ }
  sim.renderer.setSize(width, height, false);          // eine Groessenmeldung dazwischen darf das Bild nicht aendern
  aimCamera(sim.camera, view, box, width, height);
  // zweimal: die Lichtkegel im Dunst brauchen die Schattenkarten, die erst beim ersten Zeichnen entstehen (in der Anzeige uebernimmt das das naechste Bild)
  for (let i = 0; i < 2; i++) {
    sim.runHooks();
    sim.renderer.shadowMap.needsUpdate = true;
    sim.renderer.render(sim.scene, sim.camera);
    sim.invalidate();
  }
}

/** Leuchtrand um jeden Scheinwerfer (wie ein "Glowing"-Effekt im Spiel): die Koerper allein weiss auf schwarz zeichnen, daraus einen Ring bilden und ueber das Bild legen.
 * Er liegt immer obenauf, ein Scheinwerfer hinter einer Wand oder in voelliger Dunkelheit bleibt also sichtbar. */
const maskMaterial = new THREE.MeshBasicMaterial({ color: 0xffffff, fog: false, toneMapped: false, side: THREE.DoubleSide });
function layerOf(width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  return canvas;
}
function ringOf(shape, radius, color) {
  const ring = layerOf(shape.width, shape.height);
  const g = ring.getContext("2d");
  for (let i = 0; i < 16; i++) g.drawImage(shape, Math.cos((i * Math.PI) / 8) * radius, Math.sin((i * Math.PI) / 8) * radius);
  g.globalCompositeOperation = "destination-out";
  g.drawImage(shape, 0, 0);
  g.globalCompositeOperation = "source-in";
  g.fillStyle = color;
  g.fillRect(0, 0, ring.width, ring.height);
  return ring;
}
function drawGlow(ctx, current, width, height) {
  const { sim } = current;
  const marked = [];
  current.builder._api.fixtureEntries.forEach((entry) => {
    if (entry.group.visible === false) return;
    entry.model.traverse((o) => {                       // nur feste Koerperteile: Lichtkegel und Markierungen (durchsichtig) gehoeren nicht zum Umriss
      const m = o.isMesh ? o.material : null;
      if (!m || m.transparent || m.visible === false || m.isShaderMaterial || o.userData.helper) return;
      o.layers.enable(GLOW_LAYER);
      marked.push(o);
    });
  });
  if (!marked.length) return;
  const { background, overrideMaterial, fog } = sim.scene;
  const layers = sim.camera.layers.mask;
  const shape = layerOf(width, height);
  const s = shape.getContext("2d");
  try {
    sim.scene.background = new THREE.Color(0x000000);
    sim.scene.overrideMaterial = maskMaterial;
    sim.scene.fog = null;
    sim.camera.layers.set(GLOW_LAYER);
    sim.renderer.render(sim.scene, sim.camera);
    s.drawImage(sim.renderer.domElement, 0, 0, width, height);
  } finally {
    Object.assign(sim.scene, { background, overrideMaterial, fog });
    sim.camera.layers.mask = layers;
    marked.forEach((o) => o.layers.disable(GLOW_LAYER));
  }
  const pixels = s.getImageData(0, 0, width, height);
  const data = pixels.data;
  for (let i = 0; i < data.length; i += 4) { data[i + 3] = data[i]; data[i] = data[i + 1] = data[i + 2] = 255; }          // Helligkeit -> Deckkraft
  s.putImageData(pixels, 0, 0);
  const radius = Math.max(2, Math.round(width / 400));
  const ring = ringOf(shape, radius, GLOW_COLOR);
  ctx.save();
  ctx.drawImage(ringOf(shape, radius + 1.5, "rgba(0,0,0,0.55)"), 0, 0);          // dunkle Kante: auch vor hellen Waenden erkennbar
  ctx.shadowColor = GLOW_COLOR;
  ctx.shadowBlur = radius * 4;
  ctx.drawImage(ring, 0, 0);
  ctx.drawImage(ring, 0, 0);
  ctx.restore();
}

/** Beschriftungen (Scheinwerfer-Nummern wie in der Patch-Liste, Namen der Objekte) in das fertige Bild schreiben. */
function writeLabels(ctx, current, width, height, names, top) {                    // names: auch Objektnamen; top: Platz der Bildunterschrift freihalten
  const taken = [top];
  const point = new THREE.Vector3();
  const put = (world, text, background, color, size, lift = 0, leader = false) => {
    point.copy(world).project(current.sim.camera);
    if (point.z > 1 || Math.abs(point.x) > 1.02 || Math.abs(point.y) > 1.02) return;
    ctx.font = "600 " + size + "px system-ui, sans-serif";
    const w = ctx.measureText(text).width + 8;
    const h = size + 6;
    const px = ((point.x + 1) / 2) * width, py = ((1 - point.y) / 2) * height;
    let x = Math.max(0, Math.min(width - w, px - w / 2));
    const first = Math.max(0, Math.min(height - h, py - h / 2 - lift));
    let y = first;
    for (let i = 0; i < 8 && taken.some((r) => x < r[0] + r[2] && r[0] < x + w && y < r[1] + r[3] && r[1] < y + h); i++) y += h;          // nicht uebereinander
    taken.push([x, y, w, h]);
    if (leader && y - first > h / 2) {                  // verschoben: Strich zum Geraet, damit die Nummer zugeordnet bleibt
      ctx.strokeStyle = background;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(x + w / 2, y);
      ctx.stroke();
    }
    ctx.fillStyle = background;
    ctx.fillRect(x, y, w, h);
    ctx.fillStyle = color;
    ctx.textBaseline = "middle";
    ctx.fillText(text, x + 4, y + h / 2 + 1);
  };
  const fixtures = showFixtures();
  const entries = [...current.builder._api.fixtureEntries.entries()].filter(([id, entry]) => entry.group.visible !== false && fixtures[id]);
  entries.sort(([a], [b]) => (fixtures[a].fid || 0) - (fixtures[b].fid || 0));
  entries.forEach(([id, entry]) => put(entry.group.position, String(fixtures[id].fid || fixtures[id].name), "rgba(255,176,0,0.92)", "#000", 14, 16, true));          // ueber dem Aufhaengepunkt: der Kopf bleibt sichtbar
  const hits = current.builder._api.aimLines.hits();                              // Ziellinien: die Nummer auch am Trefferpunkt
  entries.forEach(([id]) => { const hit = hits.get(id); if (hit) put(new THREE.Vector3(...hit.point), "\u2192" + (fixtures[id].fid || fixtures[id].name), "rgba(57,255,136,0.92)", "#000", 12, 0, true); });
  if (names) current.builder._api.entries.forEach((entry) => {
    const d = entry.data;
    put(new THREE.Vector3(d.position[0], d.position[1], d.position[2] + d.size[2]), String(d.name).slice(0, 24), "rgba(0,0,0,0.65)", "#e8e8ea", 12);
  });
}

/** Bildunterschrift oben links: Name der Ansicht, darunter Standort und Blickrichtung der Kamera. Liefert das belegte Rechteck. */
function writeCaption(ctx, info) {
  const lines = [info.view, "camera x " + info.position[0] + "  y " + info.position[1] + "  z " + info.position[2] + " m  |  pan " + info.pan + "\u00b0, tilt " + info.tilt + "\u00b0"];
  const fonts = ["700 15px system-ui, sans-serif", "500 12px system-ui, sans-serif"];
  const width = Math.max(...lines.map((line, i) => { ctx.font = fonts[i]; return ctx.measureText(line).width; })) + 16;
  ctx.fillStyle = "rgba(0,0,0,0.72)";
  ctx.fillRect(0, 0, width, 40);
  ctx.textBaseline = "middle";
  lines.forEach((line, i) => {
    ctx.font = fonts[i];
    ctx.fillStyle = i ? "#c9c9ce" : "#fff";
    ctx.fillText(line, 8, i ? 29 : 12);
  });
  return [0, 0, width, 40];
}

/** Licht nur fuer dieses Bild (die Einstellungen der Show bleiben). Ohne Vorgabe ist ein Planbild immer hell und ein Live-Bild hat ein schwaches Grundlicht;
 * mit `room_light` bestimmt allein dieser Wert das Raumlicht: 0 = aus (stockdunkel bis auf Lampen, Leuchtrand und Nummern), 500 = hell wie im Editor. */
function photoLight(current, live, light) {
  const given = (value) => Number.isFinite(value);
  const room = current.room;
  const own = given(light.room_light);
  current.sim.room.apply({
    ...room,
    exposure: given(light.exposure) ? light.exposure : Math.max(room.exposure || 0, 100),
    ...(live ? { house: Math.max(room.house || 0, 30) } : { work: 100 }),
    ...(own ? { house: light.room_light, work: 0 } : {}),
    ...(given(light.haze) ? { haze: light.haze } : {}),
  });
  const extra = own ? Math.min(1, light.room_light / 100) : 0;          // etwas gerichtetes Fotolicht, damit Koerper Kontur behalten
  current.fill.intensity = extra * 0.6;
  current.key.intensity = extra * 0.7;
}

async function render(request) {
  const current = await open();
  const builder = current.builder;
  const live = request.mode === "live";
  builder.setMode(live ? "view" : "fixtures");
  photoLight(current, live, request.light || {});
  builder._api.aimLines.force(request.aim || null);
  const box = sceneBox(builder);
  const views = (Array.isArray(request.views) ? request.views : []).slice(0, 12);
  const overview = !!request.overview && views.length === 9;
  const sheet = overview || (!!request.sheet && views.length > 1);
  const columns = overview ? 3 : views.length <= 4 ? 2 : 3;
  const [width, height] = overview ? TILE : sheet ? (columns === 2 ? [640, 360] : [520, 292]) : views.length > 1 ? SEVERAL : SINGLE;
  const board = sheet ? layerOf(columns * width, Math.ceil(views.length / columns) * height) : null;
  if (board) {
    const g = board.getContext("2d");
    g.fillStyle = "#000";
    g.fillRect(0, 0, board.width, board.height);
  }
  const images = [];
  const cameras = [];
  const glow = typeof request.glow === "boolean" ? request.glow : !live;
  for (let i = 0; i < views.length; i++) {
    await renderView(current, views[i], box, width, height);
    const canvas = layerOf(width, height);
    const ctx = canvas.getContext("2d");
    ctx.drawImage(current.sim.renderer.domElement, 0, 0, width, height);          // sofort nach render(): der Bildpuffer ist noch da
    if (glow) drawGlow(ctx, current, width, height);
    const info = cameraInfo(current.sim.camera, String(views[i].label || ""));
    cameras.push(info);
    const taken = writeCaption(ctx, info);
    if (request.labels !== false) writeLabels(ctx, current, width, height, views[i].names !== undefined ? !!views[i].names : !live, taken);          // Live-Bild: Namen wuerden das Licht verdecken
    if (board) {
      const x = (i % columns) * width, y = Math.floor(i / columns) * height;
      const g = board.getContext("2d");
      g.drawImage(canvas, x, y);
      g.strokeStyle = "#8a8a90";
      g.lineWidth = 2;
      g.strokeRect(x + 1, y + 1, width - 2, height - 2);
    } else {
      images.push({ label: info.view, data: canvas.toDataURL("image/jpeg", 0.85) });
    }
  }
  if (board) images.push({ label: (overview ? "3x3 overview: " : "all around: ") + views.map((v) => v.label).join(" | "), data: board.toDataURL("image/jpeg", 0.82) });
  const notes = ["Floor grid 1 m. Axes at the origin: X red (audience's right), Y green (upstage), Z blue (up)."];
  if (request.labels !== false && builder._api.fixtureEntries.size) notes.push("Orange labels are the fixture numbers.");
  if (glow && builder._api.fixtureEntries.size) notes.push("The cyan outline marks fixtures; it is drawn on top, so it also shows fixtures hidden behind objects.");
  const missing = [...builder._api.entries.values()].filter((e) => e.missing).map((e) => e.data.name);
  if (missing.length) notes.push("3D model file missing for: " + missing.join(", "));
  if (!builder._api.fixtureEntries.size) notes.push("No fixtures are placed on the stage.");
  if (live && window.__blackout) notes.push("Blackout is on, so the lamps are dark.");
  const aims = [...builder._api.aimLines.hits()].map(([id, hit]) => ({ id, point: hit.point.map((v) => Math.round(v * 100) / 100), on: hit.on }));
  if (aims.length) notes.push("Green lines show where each fixture points right now (pan / tilt as output); they end at the first surface, marked \u2192number.");
  builder._api.aimLines.force(null);
  return { images, cameras, notes, aims };
}

async function aim(request) {
  const current = await open();
  const results = [];
  const target = new THREE.Vector3(...request.target);
  for (const id of request.fixtures || []) {
    const entry = current.builder._api.fixtureEntries.get(id);
    if (!canAim(entry)) continue;
    entry.group.updateMatrixWorld(true);
    const live = (window.__fixturesLive || {})[id];
    const now = live && live.pan !== undefined && live.tilt !== undefined ? { pan: live.pan, tilt: live.tilt } : null;
    const solved = solveAim(entry, target, now);
    results.push({ id, pan: solved.pan, tilt: solved.tilt, error: solved.error, distance: solved.distance });
  }
  return { results };
}

/** Fuer Tests: die gerade vorhandene Szene (oder null). */
export const current = () => scene;

export function handle(request) {
  queue = queue.then(async () => {
    try {
      const result = request.op === "aim" ? await aim(request) : await render(request);
      reply({ id: request.id, ok: true, ...result });
    } catch (error) {
      console.error("3D picture:", error);
      reply({ id: request.id, ok: false, error: String((error && error.message) || error) });
      close();
    }
    if (scene) { clearTimeout(scene.timer); scene.timer = setTimeout(close, KEEP_MS); }
  });
  return queue;
}
