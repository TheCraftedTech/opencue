// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* 3D-Simulation: ZIELLINIEN. Je Scheinwerfer eine Linie vom Licht-Austritt in Strahlrichtung bis zur ersten Flaeche (Koerper oder Boden), mit Punkt am Treffer - so sieht man auch bei
 * ausgeschalteter Lampe, wohin sie zeigt. Eingeschaltet fuer alle (Raum & Licht, gehoert zur Buehne) oder je Scheinwerfer (Eigenschaften, gehoert zur Show). Die Stellung kommt aus
 * demselben Modell wie das Licht (Pan/Tilt der Live-Werte). Die Linien liegen immer obenauf. */
import * as THREE from "three";

const COLOR = 0x39ff88;
const OPEN_LENGTH = 8;               // m: trifft der Strahl nichts, endet die Linie hier (ohne Punkt)
const MAX_LENGTH = 100;

export function createAimLines(sim, ctx) {          // ctx: entries() Map Id -> Eintrag, targets() Trefferflaechen, all() Schalter "alle", nameOf(mesh)
  const group = new THREE.Group();
  sim.scene.add(group);
  const tubeGeometry = new THREE.CylinderGeometry(1, 1, 1, 6, 1, true);
  const dotGeometry = new THREE.SphereGeometry(1, 12, 10);
  const material = new THREE.MeshBasicMaterial({ color: COLOR, depthTest: false, depthWrite: false, transparent: true, opacity: 0.75, fog: false, toneMapped: false });
  const lines = new Map();            // Scheinwerfer-Id -> {tube, dot, key, hit}
  const raycaster = new THREE.Raycaster();
  const origin = new THREE.Vector3();
  const quaternion = new THREE.Quaternion();
  const scale = new THREE.Vector3();
  const direction = new THREE.Vector3();
  const yAxis = new THREE.Vector3(0, 1, 0);
  let forced = null;                  // fuer ein Bild: null = nach den Einstellungen, "all" oder Set von Ids

  const wanted = (id, entry) => {
    if (entry.data.hidden || !(entry.beams && entry.beams[0])) return false;
    if (forced) return forced === "all" || forced.has(id);
    return ctx.all() || !!entry.data.aim;
  };

  function drop(id) {
    const line = lines.get(id);
    if (!line) return;
    group.remove(line.tube, line.dot);
    lines.delete(id);
  }

  function lineFor(id) {
    let line = lines.get(id);
    if (line) return line;
    const tube = new THREE.Mesh(tubeGeometry, material);
    const dot = new THREE.Mesh(dotGeometry, material);
    [tube, dot].forEach((m) => { m.renderOrder = 996; m.raycast = () => {}; });
    group.add(tube, dot);
    line = { tube, dot, key: "", hit: null };
    lines.set(id, line);
    return line;
  }

  function update() {
    const entries = ctx.entries();
    for (const id of [...lines.keys()]) if (!entries.has(id) || !wanted(id, entries.get(id))) drop(id);
    let surfaces = null;
    let surfaceKey = "";
    for (const [id, entry] of entries) {
      if (!wanted(id, entry)) continue;
      if (!surfaces) {                // erst wenn es ueberhaupt eine Linie gibt
        surfaces = ctx.targets();
        surfaces.forEach((mesh) => { mesh.updateWorldMatrix(true, false); const e = mesh.matrixWorld.elements; surfaceKey += (e[0] + e[5] + e[10] + 3 * e[12] + 5 * e[13] + 7 * e[14]).toFixed(3) + ";"; });
      }
      entry.group.updateMatrixWorld(true);
      entry.beams[0].object.matrixWorld.decompose(origin, quaternion, scale);
      direction.set(0, 0, -1).applyQuaternion(quaternion);
      const line = lineFor(id);
      const key = [origin.x, origin.y, origin.z, direction.x, direction.y, direction.z].map((v) => v.toFixed(3)).join(",") + "|" + surfaceKey;
      if (key === line.key) continue;
      line.key = key;
      raycaster.set(origin, direction);
      raycaster.near = 0.05;
      raycaster.far = MAX_LENGTH;
      const hit = raycaster.intersectObjects(surfaces, false)[0] || null;
      const length = hit ? hit.distance : OPEN_LENGTH;
      line.tube.position.copy(origin).addScaledVector(direction, length / 2);
      line.tube.quaternion.setFromUnitVectors(yAxis, direction);
      line.tube.scale.set(0.012, length, 0.012);
      line.dot.visible = !!hit;
      if (hit) { line.dot.position.copy(hit.point); line.dot.scale.setScalar(0.07); }
      line.hit = { point: (hit ? hit.point : origin.clone().addScaledVector(direction, OPEN_LENGTH)).toArray(), on: hit ? ctx.nameOf(hit.object) : "" };
    }
  }
  sim.frameHooks.push(update);

  return {
    update,
    /** Fuer ein Bild: "all", Liste von Ids oder null (wieder nach den Einstellungen). */
    force(value) { forced = Array.isArray(value) ? new Set(value) : value || null; update(); },
    /** Wohin die gezeigten Linien gehen: Map Id -> {point: [x, y, z], on: Name der Flaeche oder ""}. */
    hits() { return new Map([...lines].map(([id, line]) => [id, line.hit])); },
    get count() { return lines.size; },
    dispose() {
      const i = sim.frameHooks.indexOf(update);
      if (i >= 0) sim.frameHooks.splice(i, 1);
      [...lines.keys()].forEach(drop);
      sim.scene.remove(group);
      tubeGeometry.dispose();
      dotGeometry.dispose();
      material.dispose();
    },
  };
}
