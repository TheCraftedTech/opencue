// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* Panel "DJ-Pult" (Typ dj_controller): das Pult als Bild zum Anschauen und Bedienen - ohne die Belegung zu aendern (das macht der Dialog, static/js/controller.js).
 *
 * - Tasten druecken (Maus / Finger halten = Taste halten), Fader ziehen, Drehregler ziehen oder Mausrad, Jogwheels im Kreis drehen. Geht auch ohne angeschlossenes Geraet.
 * - Ausgeloest wird am Server (`controller_touch`), genau wie beim echten Pult; Stellungen und Lampen kommen von dort zurueck (`controller_input`).
 * - Fader zeigen, wo moeglich, den echten Wert der Konsole (`levels`: Master, Cue-Listen, Dimmer ...), sonst die zuletzt bewegte Stellung.
 * Klassisches Skript, laeuft nach controller.js. */
(function () {
  "use strict";

  const C = window.OCController;
  if (!C || !window.__panelPlugins) return;

  const KEEPALIVE_MS = 5000;
  const SEND_GAP_MS = 40;                                   // beim Ziehen hoechstens so oft senden (die letzte Stellung geht immer raus)
  const KNOB_TRAVEL_PX = 220;                               // so weit ziehen = ganzer Drehweg
  const JOG_DEGREES = 5;                                    // je so viel Grad ein Schritt
  const t = (key) => (typeof i18n === "function" ? i18n(key) : key);
  const el = (tag, cls, text) => { const node = document.createElement(tag); if (cls) node.className = cls; if (text != null) node.textContent = text; return node; };
  const send = (type, payload) => { if (typeof client !== "undefined" && client && client.send) client.send(type, payload || {}); };
  const clamp = (v) => Math.max(0, Math.min(100, v));
  const half = (v) => Math.round(v * 2) / 2;

  const views = new Set();                                  // offene Panels
  let timer = null;

  const binding = (key) => (C.config.bindings || {})[key] || null;
  const usable = (key) => { const b = binding(key); return !!(b && b.enabled !== false && String(b.command || "").trim()); };

  /** Stellung eines Reglers in Prozent: beim Ziehen die eigene, sonst der Wert der Konsole, sonst die letzte Stellung. undefined = unbekannt. */
  function percent(view, key) {
    if (view.drag[key] !== undefined) return view.drag[key];
    const level = (C.status.levels || {})[key];
    if (level !== undefined) return level;
    const raw = C.status.values[key];
    return raw === undefined ? undefined : half(raw / 2.55);
  }

  function prune() {
    views.forEach((view) => {
      if (view.root.isConnected) view.seen = true;
      else if (view.seen) { releaseAll(view); views.delete(view); }
    });
    if (!views.size && timer) { clearInterval(timer); timer = null; }
  }

  function keepalive() {
    prune();
    if (views.size) send("controller_watch", { on: true });
  }

  // ------------------------------------------------------------------ Zeichnen
  function paintPosition(view, key) {
    const item = C.control(key);
    if (!item || (item.kind !== "knob" && item.kind !== "fader")) return;
    const value = percent(view, key);
    C.paintValue(view.picture, key, value === undefined ? undefined : value * 2.55);
  }

  function paintBar(view) {
    view.modes.textContent = "";
    (C.config.modes || []).forEach((entry) => {
      const button = el("button", "ctl-mode", C.modeName(entry));
      button.type = "button";
      button.dataset.mode = entry.id;
      button.setAttribute("aria-pressed", entry.id === C.config.mode ? "true" : "false");
      button.addEventListener("click", () => { if (entry.id !== C.config.mode) send("controller_select", { id: entry.id }); });
      view.modes.appendChild(button);
    });
    view.state.textContent = t(C.status.connected ? "CTL_CONNECTED" : "CTL_PANEL_MOUSE");
    view.state.className = "ctlp__state" + (C.status.connected ? " ctlp__state--ok" : "");
  }

  function paintInfo(view) {
    const box = view.info;
    box.textContent = "";
    const key = view.active || view.hover;
    const item = key ? C.control(key) : null;
    if (!item) { box.appendChild(el("span", "ctlp__hint", t("CTL_PANEL_HINT"))); return; }
    box.appendChild(el("span", "ctlp__part", C.partName(key)));
    const b = binding(key);
    if (!usable(key)) { box.appendChild(el("span", "ctlp__hint", t("CTL_NOTHING"))); return; }
    box.appendChild(el("strong", "ctlp__does", C.flat(C.labelText(key, b))));
    const value = item.kind === "knob" || item.kind === "fader" ? percent(view, key) : undefined;
    if (value !== undefined) box.appendChild(el("span", "ctlp__value", value + " %"));
    box.appendChild(el("span", "ctlp__cmd", "→ " + b.command));
  }

  function paint(view) {
    if (!C.status.controls.length) return;
    if (!view.picture) view.picture = C.createView(view.host);
    C.paintAll(view.picture);
    C.status.controls.forEach((c) => paintPosition(view, c.key));
    paintBar(view);
    paintInfo(view);
  }

  // ------------------------------------------------------------------ Bedienen
  /** Zeiger in Einheiten der Zeichnung. */
  function point(view, event) {
    const matrix = view.picture.root.getScreenCTM();
    if (!matrix) return { x: 0, y: 0 };
    return new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
  }

  function setValue(view, key, value, final) {
    const next = half(clamp(value));
    view.drag[key] = next;
    paintPosition(view, key);
    paintInfo(view);
    const now = Date.now();
    const slot = view.pending[key] || (view.pending[key] = { last: 0, timer: null, sent: undefined });
    const flush = () => {
      clearTimeout(slot.timer);
      slot.timer = null;
      slot.last = Date.now();
      if (view.drag[key] !== undefined && view.drag[key] !== slot.sent) { slot.sent = view.drag[key]; send("controller_touch", { key, value: slot.sent }); }
    };
    if (final || now - slot.last >= SEND_GAP_MS) flush();
    else if (!slot.timer) slot.timer = setTimeout(flush, SEND_GAP_MS);
  }

  /** Nach dem Loslassen die eigene Stellung noch kurz halten, bis der Server geantwortet hat (sonst zuckt der Regler zurueck). */
  function settle(view, key) {
    clearTimeout(view.settling[key]);
    view.settling[key] = setTimeout(() => {
      delete view.drag[key];
      delete view.pending[key];
      if (view.picture) paintPosition(view, key);
    }, 700);
  }

  function faderPercent(key, at) {
    if (C.geometry.FADERS[key]) { const [, top, bottom] = C.geometry.FADERS[key]; return (bottom - at.y) / (bottom - top) * 100; }
    const [from, to] = C.geometry.CROSS;
    return (at.x - from) / (to - from) * 100;
  }

  function start(view, event) {
    if (event.button > 0 || !view.picture) return;
    const node = event.target.closest(".ctl-part");
    if (!node) return;
    const key = node.dataset.key;
    const item = C.control(key);
    if (!item || !usable(key)) return;
    event.preventDefault();
    const action = { key, kind: item.kind };
    if (item.kind === "button") {
      node.classList.add("ctl-part--down");
      send("controller_touch", { key, value: 1 });
    } else if (item.kind === "jog") {
      const [x, y] = C.geometry.JOGS[key];
      const at = point(view, event);
      action.angle = Math.atan2(at.y - y, at.x - x) * 180 / Math.PI;
      action.rest = 0;
    } else {
      clearTimeout(view.settling[key]);
      const current = percent(view, key);
      action.value = current === undefined ? 50 : current;
      action.x = event.clientX;
      action.y = event.clientY;
      if (item.kind === "fader") {                                // am Knopf gefasst: mitziehen; daneben getippt: dorthin springen
        const at = point(view, event);
        action.offset = faderPercent(key, at) - action.value;
        if (Math.abs(action.offset) > 14) action.offset = 0;
        setValue(view, key, faderPercent(key, at) - action.offset);
      } else {
        view.drag[key] = action.value;
      }
    }
    view.actions.set(event.pointerId, action);
    view.active = key;
    paintInfo(view);
    try { view.host.setPointerCapture(event.pointerId); } catch (e) { /* kuenstliche Ereignisse */ }
  }

  function move(view, event) {
    const action = view.actions.get(event.pointerId);
    if (!action) return;
    if (action.kind === "knob") {
      setValue(view, action.key, action.value + ((action.y - event.clientY) + (event.clientX - action.x)) * 100 / KNOB_TRAVEL_PX);
    } else if (action.kind === "fader") {
      setValue(view, action.key, faderPercent(action.key, point(view, event)) - action.offset);
    } else if (action.kind === "jog") {
      const [x, y] = C.geometry.JOGS[action.key];
      const at = point(view, event);
      const angle = Math.atan2(at.y - y, at.x - x) * 180 / Math.PI;
      let turned = angle - action.angle;
      if (turned > 180) turned -= 360;
      if (turned < -180) turned += 360;
      action.angle = angle;
      action.rest += turned / JOG_DEGREES;
      const steps = Math.trunc(action.rest);
      if (steps) { action.rest -= steps; send("controller_touch", { key: action.key, delta: steps }); }
    }
  }

  function finish(view, pointerId) {
    const action = view.actions.get(pointerId);
    if (!action) return;
    view.actions.delete(pointerId);
    if (action.kind === "button") {
      if (view.picture) view.picture.nodes[action.key].root.classList.remove("ctl-part--down");
      send("controller_touch", { key: action.key, value: 0 });
    } else if (action.kind === "knob" || action.kind === "fader") {
      if ((view.pending[action.key] || {}).timer) setValue(view, action.key, view.drag[action.key], true);   // die letzte Stellung wartet noch
      settle(view, action.key);
    }
    view.active = "";
    paintInfo(view);
  }

  function releaseAll(view) {
    Array.from(view.actions.keys()).forEach((id) => finish(view, id));
  }

  /** Mausrad und Pfeiltasten: ein Schritt. */
  function nudge(view, key, direction, big) {
    const item = C.control(key);
    if (!item || !usable(key)) return false;
    if (item.kind === "jog") send("controller_touch", { key, delta: direction * (big ? 5 : 1) });
    else if (item.kind === "knob" || item.kind === "fader") {
      clearTimeout(view.settling[key]);
      const current = percent(view, key);
      setValue(view, key, (current === undefined ? 50 : current) + direction * (big ? 10 : 2), true);
      settle(view, key);
    } else return false;
    return true;
  }

  function build() {
    const root = el("div", "ctlp");
    const bar = el("div", "ctlp__bar");
    const modes = el("div", "ctl-modes ctlp__modes");
    modes.setAttribute("role", "group");
    const state = el("span", "ctlp__state");
    bar.append(modes, state);
    const host = el("div", "ctlp__picture");
    const info = el("div", "ctlp__info");
    root.append(bar, host, info);
    const view = { root, host, modes, state, info, picture: null, actions: new Map(), drag: {}, pending: {}, settling: {}, hover: "", active: "", seen: false };
    const keyAt = (event) => { const node = event.target.closest && event.target.closest(".ctl-part"); return node ? node.dataset.key : ""; };

    host.addEventListener("pointerdown", (e) => start(view, e));
    host.addEventListener("pointermove", (e) => move(view, e));
    ["pointerup", "pointercancel", "lostpointercapture"].forEach((name) => host.addEventListener(name, (e) => finish(view, e.pointerId)));
    host.addEventListener("pointerover", (e) => { view.hover = keyAt(e); paintInfo(view); });
    host.addEventListener("pointerleave", () => { view.hover = ""; paintInfo(view); });
    host.addEventListener("focusin", (e) => { view.hover = keyAt(e); paintInfo(view); });
    host.addEventListener("wheel", (e) => {
      const key = keyAt(e);
      if (key && nudge(view, key, e.deltaY < 0 ? 1 : -1, e.shiftKey)) e.preventDefault();
    }, { passive: false });
    host.addEventListener("keydown", (e) => {
      const key = keyAt(e);
      if (!key) return;
      const item = C.control(key);
      if (item && item.kind === "button" && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault(); e.stopPropagation();
        if (!e.repeat && usable(key)) { view.keyDown = key; send("controller_touch", { key, value: 1 }); }
      } else if (["ArrowUp", "ArrowRight", "ArrowDown", "ArrowLeft"].includes(e.key) && nudge(view, key, e.key === "ArrowUp" || e.key === "ArrowRight" ? 1 : -1, e.shiftKey)) {
        e.preventDefault(); e.stopPropagation();
      }
    });
    const keyRelease = () => { if (view.keyDown) { send("controller_touch", { key: view.keyDown, value: 0 }); view.keyDown = ""; } };
    host.addEventListener("keyup", (e) => { if (e.key === "Enter" || e.key === " ") keyRelease(); });
    host.addEventListener("focusout", keyRelease);
    host.addEventListener("contextmenu", (e) => { if (keyAt(e)) e.preventDefault(); });

    views.add(view);
    if (!timer) timer = setInterval(keepalive, KEEPALIVE_MS);
    send("controller_watch", { on: true });
    send("controller_status");
    paint(view);
    return root;
  }

  document.addEventListener("oc-controller-event", (e) => {                // controller.js hat status schon aktualisiert
    prune();
    if (!views.size) return;
    const message = e.detail || {};
    const payload = message.payload || {};
    views.forEach((view) => {
      if (message.type === "controller_status") paint(view);
      else if (message.type === "controller_input" && view.picture) {
        Object.entries(payload.values || {}).forEach(([key, value]) => {
          const item = C.control(key);
          if (!item || item.kind === "jog") return;
          if (item.kind === "button") C.paintValue(view.picture, key, value);
          else { if (view.drag[key] === undefined) C.flash(view.picture, key); paintPosition(view, key); }
        });
        Object.entries(payload.jog || {}).forEach(([key, delta]) => { C.paintJog(view.picture, key, delta); C.flash(view.picture, key); });
        if (payload.levels) C.status.controls.forEach((c) => { if (c.kind === "knob" || c.kind === "fader") paintPosition(view, c.key); });
        C.paintLamps(view.picture);
        if (view.hover || view.active) paintInfo(view);
      }
    });
    if (message.type === "controller_blocked" && typeof _showToast === "function" && typeof Modal !== "undefined" && !Modal.isOpen("controller"))
      _showToast(t("CTL_BLOCKED").split("{command}").join(payload.command || ""), "error", 3500, true);
  });

  document.addEventListener("controller-changed", () => { prune(); views.forEach((view) => { if (!C.status.controls.length) send("controller_status"); else paint(view); }); });
  document.addEventListener("i18n-applied", () => { prune(); views.forEach(paint); });
  window.addEventListener("blur", () => views.forEach(releaseAll));

  window.__panelPlugins.register({ type: "dj_controller", buildContent: build });
  if (typeof PANEL_TITLE_KEYS !== "undefined") PANEL_TITLE_KEYS.dj_controller = "PANEL_DJ_CONTROLLER";
})();
