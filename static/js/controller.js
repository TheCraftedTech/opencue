// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* DJ-Pult (Steuerung -> DJ-Pult ...): das Pult als Bild, live mitbewegt, und je Teil der Befehl, den es ausloest (Anleitung "DJ-Pult").
 *
 * - Die Belegung liegt am Server, je Modus eine (app/controller_modes.py: Programmieren, Abspielen, eigene; gilt fuer alle Geraete); Aenderungen kommen als `controller-changed`.
 *   Ausgeloest wird NUR am Server (er liest das Pult ueber HID); dieses Skript zeichnet, bearbeitet und zeigt die Bewegungen.
 * - Dasselbe Bild gibt es als Panel "DJ-Pult" zum Bedienen (static/js/controller_panel.js); jede Ansicht baut createView().
 * - Masse und Beschriftungen: eine Zeichnung auf 1600 x 1120 Einheiten; nur die linke Haelfte ist von Hand festgelegt, die rechte wird gespiegelt.
 * Klassisches Skript, laeuft nach app.js. */
(function () {
  "use strict";

  const SVG = "http://www.w3.org/2000/svg";
  const WATCH_KEEPALIVE_MS = 5000;
  const WIDTH = 1600;
  const MID = WIDTH / 2;
  const mirror = (x) => WIDTH - x;
  const t = (key, vars) => {
    let text = typeof i18n === "function" ? i18n(key) : key;
    Object.keys(vars || {}).forEach((name) => { text = text.split("{" + name + "}").join(String(vars[name])); });
    return text;
  };
  const el = (tag, cls, text) => { const node = document.createElement(tag); if (cls) node.className = cls; if (text != null) node.textContent = text; return node; };
  const svg = (tag, attrs, parent) => {
    const node = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach((name) => node.setAttribute(name, attrs[name]));
    if (parent) parent.appendChild(node);
    return node;
  };
  const send = (type, payload) => { if (typeof client !== "undefined" && client && client.send) client.send(type, payload || {}); };
  const $ = (id) => document.getElementById(id);
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const toast = (text, kind) => { if (typeof _showToast === "function") _showToast(text, kind || "info", 3500, true); };

  // ------------------------------------------------------------------ Geometrie
  const Y_TOP = 165, Y_MID = 310, Y_LOW = 445, Y_PADS = [312, 378, 444], Y_PREV = 540, Y_CUESEL = 594, Y_SYNC = 655, Y_JOG = 808, Y_TRANSPORT = 1030;
  const X_PITCH = 130, X_JOG = 290, X_PAD = [310, 405], X_KILL = 540, X_EQ = 650;
  const PAD = [74, 46], BIG = [86, 64], NAV = [52, 36], KNOB_R = 40, JOG_R = 155;

  function buttons() {
    const left = {
      source: [350, Y_TOP, ...PAD], killhigh: [X_KILL, Y_TOP, ...PAD], killmid: [X_KILL, Y_MID, ...PAD], killbass: [X_KILL, Y_LOW, ...PAD],
      pitchreset: [X_PITCH - 49, Y_MID, ...PAD], beatlock: [X_PITCH + 49, Y_MID, ...PAD],
      keypad1: [X_PAD[0], Y_PADS[0], ...PAD], keypad2: [X_PAD[0], Y_PADS[1], ...PAD], keypad3: [X_PAD[0], Y_PADS[2], ...PAD],
      keypad4: [X_PAD[1], Y_PADS[0], ...PAD], keypad5: [X_PAD[1], Y_PADS[1], ...PAD], keypad6: [X_PAD[1], Y_PADS[2], ...PAD],
      prev: [X_PAD[0], Y_PREV, ...PAD], next: [X_PAD[1], Y_PREV, ...PAD], cueselect: [X_KILL, Y_CUESEL, ...PAD], load: [MID - 115, Y_CUESEL, ...PAD],
      sync: [X_PITCH, Y_SYNC, ...PAD], cue: [X_JOG - 130, Y_TRANSPORT, ...BIG], stop: [X_JOG, Y_TRANSPORT, ...BIG], play: [X_JOG + 130, Y_TRANSPORT, ...BIG],
    };
    const right = {};
    Object.keys(left).forEach((name) => { const [x, y, w, h] = left[name]; right[name] = [mirror(x), y, w, h]; });
    // Gruppen, die auf beiden Decks dieselbe Links-nach-rechts-Reihenfolge haben
    [["keypad1", "keypad4"], ["keypad2", "keypad5"], ["keypad3", "keypad6"], ["prev", "next"], ["pitchreset", "beatlock"], ["cue", "stop", "play"]].forEach((group) => {
      const places = group.map((name) => right[name]).sort((a, b) => a[0] - b[0]);
      group.forEach((name, i) => { right[name] = places[i]; });
    });
    const out = {};
    Object.keys(left).forEach((name) => { out["a." + name] = left[name]; out["b." + name] = right[name]; });
    Object.assign(out, {
      "m.mic": [255, Y_TOP, ...PAD], "m.scratch": [MID, Y_MID, ...PAD], "m.up": [MID, 390, ...NAV], "m.left": [MID - 66, 447, ...NAV],
      "m.right": [MID + 66, 447, ...NAV], "m.down": [MID, 503, ...NAV],
    });
    return out;
  }
  const BUTTONS = buttons();
  const KNOBS = {};
  Object.entries({ gain: [455, Y_TOP], high: [X_EQ, Y_TOP], mid: [X_EQ, Y_MID], bass: [X_EQ, Y_LOW] }).forEach(([name, [x, y]]) => {
    KNOBS["a." + name] = [x, y, KNOB_R];
    KNOBS["b." + name] = [mirror(x), y, KNOB_R];
  });
  KNOBS["m.balance"] = [MID, Y_TOP, KNOB_R];
  KNOBS["m.headmix"] = [mirror(BUTTONS["m.mic"][0]), Y_TOP, KNOB_R];
  const FADERS = {                                    // [x, oben, unten, Kappenbreite, Kappenhoehe]
    "a.pitch": [X_PITCH, 385, 585, 124, 46], "b.pitch": [mirror(X_PITCH), 385, 585, 124, 46],
    "a.vol": [X_EQ, 700, 880, 100, 52], "m.volume": [MID, 700, 880, 100, 52], "b.vol": [mirror(X_EQ), 700, 880, 100, 52],
  };
  const CROSS = [MID - 74, MID + 74, 1008];
  const JOGS = { "a.jog": [X_JOG, Y_JOG, JOG_R], "b.jog": [mirror(X_JOG), Y_JOG, JOG_R] };

  // ------------------------------------------------------------------ Zustand
  let cfg = { enabled: true, echo: true, mode: "program", bindings: {}, modes: [] };
  let status = { available: true, error: "", connected: false, enabled: true, device: "Hercules DJ Console RMX", values: {}, lit: [], controls: [] };
  let selected = "";
  let selectByDevice = false;
  let sendTimer = null;
  let watchTimer = null;
  let filterSide = "all";                             // Liste: alle | a | m | b
  let search = "";
  let hovered = "";                                   // Teil, auf dessen Listenzeile der Zeiger steht
  let last = null;                                    // zuletzt bewegt: {key, command}
  const LABELS_KEY = "opencue.ctl.labels";
  let showLabels = true;
  try { showLabels = localStorage.getItem(LABELS_KEY) !== "0"; } catch (e) { /* privates Fenster */ }
  const sentSigs = [];
  let dlg = null;                                     // Bild im Dialog (createView)
  let viewCount = 0;

  const control = (key) => status.controls.find((c) => c.key === key) || null;
  const squash = (text) => String(text || "").split(/\s+/).filter(Boolean).join(" ");
  const DEFAULTS = { enabled: true, mode: "trigger", command: "", command_off: "", label: "", feedback: "", min: 0, max: 100, invert: false, pickup: false, curve: "linear", step: 1, hold_ms: 600, run: true, log: true };
  const hasContent = (b) => !!(squash(b.command) || squash(b.command_off) || squash(b.label) || b.feedback);
  /** Abdruck ueber das, was der Server zurueckgibt (er laesst leere Eintraege weg): so erkennt man das Echo der eigenen Aenderung. */
  const sig = (value) => JSON.stringify([value.mode, value.enabled !== false, value.echo !== false, Object.keys(value.bindings || {}).sort().filter((k) => hasContent(value.bindings[k])).map((k) => {
    const b = Object.assign({}, DEFAULTS, value.bindings[k]);
    return [k, b.enabled !== false, b.mode, squash(b.command), squash(b.command_off), squash(b.label), b.feedback, +b.min, +b.max, !!b.invert, !!b.pickup, b.curve, +b.step, +b.hold_ms, b.run !== false, b.log !== false];
  })]);
  const normalized = (value) => ({ enabled: !value || value.enabled !== false, echo: !value || value.echo !== false, mode: (value && value.mode) || "program",
    bindings: (value && value.bindings) || {}, modes: (value && value.modes) || [] });
  const modeName = (entry) => (!entry ? "" : entry.builtin ? t("CTL_MODE_" + entry.id.toUpperCase()) : entry.name);
  const activeMode = () => cfg.modes.find((m) => m.id === cfg.mode) || { id: cfg.mode, name: cfg.mode, builtin: cfg.mode === "program" || cfg.mode === "play" };

  function persist(immediate) {
    clearTimeout(sendTimer);
    const go = () => {
      sendTimer = null;
      sentSigs.push(sig(cfg));
      if (sentSigs.length > 30) sentSigs.shift();
      send("set_controller", { controller: { enabled: cfg.enabled, echo: cfg.echo, mode: cfg.mode, bindings: clone(cfg.bindings) } });
      paintAssigned();
    };
    if (immediate) go(); else sendTimer = setTimeout(go, 350);
  }
  function flush() { if (sendTimer) persist(true); }

  // ------------------------------------------------------------------ Namen
  function partName(key) {
    const item = control(key);
    const [side, name] = key.split(".");
    let label = item ? item.label : name;
    if (name.startsWith("keypad")) label = "Keypad " + label;
    else if (name === "prev") label = "Prev ⏮";
    else if (name === "next") label = "Next ⏭";
    else if (name === "jog") label = "Jogwheel";
    else if (side === "m" && name === "volume") label = "Vol. Main";
    else if (name === "vol") label = "Vol.";
    return side === "m" ? label : label + " · Deck " + side.toUpperCase();
  }

  const COLORS = { red: "RED", green: "GREEN", blue: "BLUE", white: "WHITE", amber: "AMBER", magenta: "MAGENTA", yellow: "YELLOW", cyan: "CYAN" };
  const ATTRIBUTES = { pan: "PAN", tilt: "TILT", zoom: "ZOOM", focus: "FOCUS", gobo: "GOBO", prism: "PRISM", frost: "FROST", strobe: "STROBE" };
  const l = (key, vars) => t("CTL_L_" + key, vars);

  /** Was ein Befehl tut, in Worten - fuer das Bild. "\n" trennt Ziel und Aktion (zwei Zeilen). Unbekannte Befehle stehen woertlich da. */
  function autoLabel(key, b) {
    if (!b) return "";
    const cmd = squash(b.command);
    if (!cmd) return "";
    const two = (a, c) => a + "\n" + c;
    let m = cmd.match(/^(?:cuelist|qlist|list|exec) ("[^"]*"|\S+)(?: (.*))?$/i);
    if (m) {
      const list = l("LIST", { n: m[1].replace(/"/g, "") });
      const rest = (m[2] || "").toLowerCase();
      const jump = rest.match(/^go cue (\S+)/);
      if (!rest) return two(list, l("SELECT"));
      if (jump) return two(list, l("CUE", { n: jump[1] }));
      if (rest.startsWith("fader")) return two(list, l("FADER"));
      if (rest === "pause" && b.mode === "toggle") return two(list, l("PAUSE") + " / " + l("RESUME"));
      const word = { go: "GO", back: "BACK", pause: "PAUSE", resume: "RESUME", stop: "STOP" }[rest];
      return two(list, word ? l(word) : m[2]);
    }
    if (/^color \{/i.test(cmd)) {
      const at = cmd.split(" ").slice(1).indexOf("{" + key + "}");
      const color = ["RED", "GREEN", "BLUE"][at];
      return color ? two(l("COLOR"), l(color)) : l("COLOR");
    }
    if ((m = cmd.match(/^dj (?:mode )?"?(.*?)"?$/i))) {
      if (m[1].toLowerCase() === "next") return two(l("MODE"), l("NEXT"));
      const found = cfg.modes.find((x) => x.id.toLowerCase() === m[1].toLowerCase());
      return two(l("MODE"), found ? modeName(found) : m[1]);
    }
    if (/^pan 50% tilt 50%$/i.test(cmd)) return two("Pan / Tilt", l("CENTER"));
    if (/^at at$/i.test(cmd)) return l("ALL_ON");
    if ((m = cmd.match(/^color (\S+)$/i))) return two(l("COLOR"), COLORS[m[1].toLowerCase()] ? l(COLORS[m[1].toLowerCase()]) : m[1]);
    if ((m = cmd.match(/^group (.+)$/i))) return l("GROUP", { n: m[1].replace(/"/g, "") });
    if ((m = cmd.match(/^go cue (\S+)$/i))) return l("CUE", { n: m[1] });
    if (/^at \{(value|delta)\}$/i.test(cmd)) return l("DIMMER");
    if (/^at full$/i.test(cmd)) return two(l("DIMMER"), "100 %");
    if ((m = cmd.match(/^at ([+-]?\d+)$/i))) return two(l("DIMMER"), m[1] + " %");
    if ((m = cmd.match(/^(\S+) \{(value|delta)\}$/i))) {
      const name = m[1].toLowerCase();
      if (name === "master") return l("MASTER");
      if (name === "bpm") return two(l("TEMPO"), "BPM");
      if (name === "timecode") return two("Timecode", l("SCRUB"));
      if (name === "pan") return two("Pan", l("PAN"));
      if (name === "tilt") return two("Tilt", l("TILT"));
      return ATTRIBUTES[name] ? l(ATTRIBUTES[name]) : m[1];
    }
    if (/^blackout$/i.test(cmd)) return "Blackout";
    if (/^blackout on$/i.test(cmd)) return b.mode === "hold" ? two("Blackout", l("HOLD")) : "Blackout";
    if (/^clear$/i.test(cmd)) return l("CLEAR");
    if (/^clear clear$/i.test(cmd)) return l("CLEAR_ALL");
    if (/^effect off$/i.test(cmd)) return l("FX_OFF");
    if (/^tap$/i.test(cmd)) return two(l("TEMPO"), l("TAP"));
    if (/^bpm auto$/i.test(cmd)) return two(l("TEMPO"), l("AUTO"));
    if ((m = cmd.match(/^timecode (play|stop|pause)$/i))) return two("Timecode", l({ play: "START", stop: "STOP", pause: "PAUSE" }[m[1].toLowerCase()]));
    if (/^next$/i.test(cmd)) return l("NEXT_FIXTURE");
    if (/^previous$/i.test(cmd)) return l("PREV_FIXTURE");
    if (/^go$/i.test(cmd)) return l("NEXT_CUE");
    if (/^back$/i.test(cmd)) return l("PREV_CUE");
    if (/^pause$/i.test(cmd)) return b.mode === "toggle" ? l("PAUSE") + " / " + l("RESUME") : l("PAUSE");
    if (/^stop$/i.test(cmd)) return l("STOP");
    return cmd;
  }

  /** Beschriftung eines Teils: die eigene, sonst die aus dem Befehl. */
  function labelText(key, b) {
    if (!b || b.enabled === false) return "";
    return squash(b.label) || autoLabel(key, b);
  }
  const flat = (text) => String(text).split("\n").join(" · ");

  const LABEL_FONT = 16, JOG_FONT = 22, LINE = 1.15;
  const meter = document.createElement("canvas").getContext("2d");
  const measure = (text, size) => { meter.font = `600 ${size}px "Segoe UI", system-ui, sans-serif`; return meter.measureText(text).width; };

  /** In hoechstens `count` Zeilen umbrechen; "\n" ist ein gewuenschter Umbruch. Zu lange Zeilen werden gestaucht, sehr lange gekuerzt. */
  function wrapLabel(text, max, size, count) {
    const lines = [];
    text.split("\n").forEach((block) => {
      let line = "";
      block.split(" ").filter(Boolean).forEach((word) => {
        const longer = line ? line + " " + word : word;
        if (!line || measure(longer, size) <= max) line = longer;
        else { lines.push(line); line = word; }
      });
      if (line) lines.push(line);
    });
    if (lines.length > count) lines.splice(count - 1, lines.length, lines.slice(count - 1).join(" "));
    return lines.map((line) => {
      if (measure(line, size) <= max * 1.5) return line;
      let cut = line;
      while (cut.length > 1 && measure(cut + "…", size) > max * 1.5) cut = cut.slice(0, -1);
      return cut + "…";
    });
  }

  /** Wo das Schildchen eines Teils sitzt: [x, y, groesste Breite, Elterngruppe, Schriftgroesse]. Beim Fader auf der Kappe (es faehrt mit). */
  function labelPlace(view, key) {
    const nodes = view.nodes;
    if (BUTTONS[key]) { const [x, y, w] = BUTTONS[key]; return [x, y, w < 60 ? 66 : w + 20, nodes[key].root, LABEL_FONT]; }
    if (KNOBS[key]) { const [x, y, r] = KNOBS[key]; return [x, y + r * 0.25, 108, nodes[key].root, LABEL_FONT]; }
    if (JOGS[key]) { const [x, y] = JOGS[key]; return [x, y, 220, nodes[key].root, JOG_FONT]; }
    if (FADERS[key]) { const [x, top, , w] = FADERS[key]; return [x, top, w + 14, nodes[key].move, LABEL_FONT]; }
    return [MID, CROSS[2] + 74, 220, nodes[key].root, LABEL_FONT];
  }

  function paintLabel(view, key) {
    const node = view.nodes[key];
    if (node.label) { node.label.remove(); node.label = null; }
    const content = view.labels ? labelText(key, cfg.bindings[key]) : "";
    if (!content) return;
    const [x, y, max, parent, size] = labelPlace(view, key);
    const own = !!squash(cfg.bindings[key].label);
    const lines = wrapLabel(content, max - 8, size, 2);
    const height = lines.length * size * LINE + 6;
    const group = svg("g", { class: "ctl-label" + (own ? " ctl-label--own" : "") }, parent);
    const box = svg("rect", { rx: 6, y: y - height / 2, height }, group);
    let widest = 0;
    lines.forEach((line, i) => {
      const word = svg("text", { x, y: y + (i - (lines.length - 1) / 2) * size * LINE + 1, "text-anchor": "middle", "dominant-baseline": "central", "font-size": size }, group);
      word.textContent = line;
      let width = measure(line, size);
      if (width > max - 8) { word.setAttribute("textLength", max - 8); word.setAttribute("lengthAdjust", "spacingAndGlyphs"); width = max - 8; }
      widest = Math.max(widest, width);
    });
    box.setAttribute("x", x - widest / 2 - 5);
    box.setAttribute("width", widest + 10);
    node.label = group;
  }

  // ------------------------------------------------------------------ Bild: fester Hintergrund
  function text(parent, x, y, content, size, extra) {
    const node = svg("text", Object.assign({ x, y, "font-size": size, "text-anchor": "middle", "dominant-baseline": "central", class: "ctl-ink" }, extra || {}), parent);
    node.textContent = content;
    return node;
  }

  function drawBackground(root, uid) {
    const defs = svg("defs", {}, root);
    const gradient = (id, tag, attrs, stops) => {
      const g = svg(tag, Object.assign({ id: id + uid }, attrs), defs);
      stops.forEach(([offset, color]) => svg("stop", { offset, "stop-color": color }, g));
    };
    gradient("ctl-metal", "linearGradient", { x1: 0, y1: 0, x2: 0, y2: 1 }, [[0, "#c4c3bf"], [0.45, "#dddcd7"], [1, "#b9b8b4"]]);
    gradient("ctl-chrome", "radialGradient", { cx: 0.35, cy: 0.32, r: 0.75 }, [[0, "#f4f4f2"], [0.6, "#bdbdbd"], [1, "#8b8b8d"]]);
    gradient("ctl-disc", "radialGradient", { cx: 0.38, cy: 0.34, r: 0.75 }, [[0, "#2e2e30"], [1, "#0c0c0d"]]);
    gradient("ctl-cap", "linearGradient", { x1: 0, y1: 0, x2: 0, y2: 1 }, [[0, "#e9e9e7"], [0.35, "#a7a7a9"], [0.5, "#d8d8d8"], [0.65, "#a2a2a4"], [1, "#dededc"]]);
    gradient("ctl-capx", "linearGradient", { x1: 0, y1: 0, x2: 1, y2: 0 }, [[0, "#e9e9e7"], [0.35, "#a7a7a9"], [0.5, "#d8d8d8"], [0.65, "#a2a2a4"], [1, "#dededc"]]);

    const left = [[8, 34], [222, 34], [252, 60]];
    const foot = [[260, 1102], [8, 1102]];
    const outline = left.concat(left.slice().reverse().map(([x, y]) => [mirror(x), y]), foot.slice().reverse().map(([x, y]) => [mirror(x), y]), [[mirror(290), 1084], [290, 1084]], foot);
    svg("polygon", { points: outline.map((p) => p.join(",")).join(" "), fill: `url(#ctl-metal${uid})`, stroke: "#77767a", "stroke-width": 2 }, root);

    const screws = [[40, 80], [560, 92], [715, 240], [40, 605], [525, 672], [40, 1064], [565, 1055]];
    screws.concat(screws.map(([x, y]) => [mirror(x), y])).forEach(([x, y]) => {
      svg("circle", { cx: x, cy: y, r: 13, fill: "#a9a8a2", stroke: "#6f6e6a", "stroke-width": 1.5 }, root);
      svg("path", { d: `M${x - 6} ${y - 5}L${x + 6} ${y + 5}M${x - 5} ${y + 6}L${x + 5} ${y - 6}`, stroke: "#56554f", "stroke-width": 3 }, root);
    });

    // Fader-Skalen und -Schlitze
    Object.values(FADERS).forEach(([x, top, bottom]) => {
      for (let i = 0; i <= 16; i += 1) {
        const y = top + (bottom - top) * i / 16;
        svg("path", { d: `M${x - 64} ${y}H${x - 9}M${x + 9} ${y}H${x + 64}`, stroke: "#161616", "stroke-width": i % 4 === 0 ? 3 : 1.2 }, root);
      }
      svg("rect", { x: x - 5, y: top - 12, width: 10, height: bottom - top + 24, rx: 4, fill: "#161616" }, root);
    });
    const [from, to, cy] = CROSS;
    for (let i = 0; i <= 16; i += 1) {
      const x = from - 26 + (to - from + 52) * i / 16;
      svg("path", { d: `M${x} ${cy - 60}V${cy - 9}M${x} ${cy + 9}V${cy + 60}`, stroke: "#161616", "stroke-width": i % 4 === 0 ? 3 : 1.2 }, root);
    }
    svg("rect", { x: from - 36, y: cy - 5, width: to - from + 72, height: 10, rx: 4, fill: "#161616" }, root);

    // rein analoge Regler und Buchsen (ohne Signal)
    [145, mirror(145)].forEach((x) => {
      svg("circle", { cx: x, cy: Y_TOP, r: 40, fill: `url(#ctl-chrome${uid})`, stroke: "#8a8a8c", "stroke-width": 1.5 }, root);
      svg("rect", { x: x - 17, y: Y_TOP - 42, width: 34, height: 74, rx: 14, fill: `url(#ctl-chrome${uid})`, stroke: "#8a8a8c" }, root);
      text(root, x, Y_TOP + 4, "analog", 15, { class: "ctl-faint", "font-style": "italic" });
      text(root, x - 28, Y_TOP + 46, "-", 22);
      text(root, x + 28, Y_TOP + 46, "+", 22);
      text(root, x, Y_TOP + 64, "Vol.", 18);
    });
    [58, mirror(58)].forEach((x) => svg("circle", { cx: x, cy: Y_TOP, r: 20, fill: "#1b1b1b", stroke: "#8d7a3a", "stroke-width": 4 }, root));
    text(root, 58, 212, "Mic", 18);
    text(root, mirror(58), 212, "Phones", 18);

    // Beschriftungen
    text(root, BUTTONS["m.mic"][0], 122, "Mic On/Off", 18);
    text(root, BUTTONS["a.source"][0], 122, "Source 1", 18);
    text(root, BUTTONS["b.source"][0], 122, "Source 2", 18);
    const names = { gain: "Gain", high: "Treble", mid: "Medium", bass: "Bass" };
    Object.entries(KNOBS).forEach(([key, [x, y, r]]) => {
      const name = key.split(".")[1];
      if (name === "balance") { text(root, x - 40, y + 48, "Left", 18); text(root, x + 40, y + 48, "Right", 18); text(root, x, y + 68, "Balance", 18); }
      else if (name === "headmix") { text(root, x - 40, y + 48, "Cue", 18); text(root, x + 40, y + 48, "Mix", 18); text(root, x, y + 68, "Monitor", 18); }
      else { text(root, x - 28, y + r + 6, "-", 22); text(root, x + 28, y + r + 6, "+", 22); text(root, x, y + r + 24, names[name], 18); }
    });
    ["a", "b"].forEach((deck) => {
      ["high", "mid", "bass"].forEach((band) => { const [x, y] = BUTTONS[deck + ".kill" + band]; text(root, x, y + 46, "Kill", 18); });
      [["pitchreset", "Pitch Reset"], ["beatlock", "Beat Lock"]].forEach(([name, label]) => { const [x, y] = BUTTONS[deck + "." + name]; text(root, x, y - 42, label, 18); });
      for (let n = 1; n <= 6; n += 1) {
        const [x, y, w] = BUTTONS[deck + ".keypad" + n];
        text(root, x + (n <= 3 ? -(w / 2 + 14) : w / 2 + 14), y, String(n), 17);
      }
      text(root, BUTTONS[deck + ".sync"][0], Y_SYNC + 42, "Sync", 18);
      text(root, BUTTONS[deck + ".load"][0], Y_CUESEL - 58, "Load", 18);
      text(root, BUTTONS[deck + ".load"][0], Y_CUESEL - 38, "Deck " + deck.toUpperCase(), 18);
      text(root, BUTTONS[deck + ".cue"][0], Y_TRANSPORT - 48, "CUE", 18);
      text(root, BUTTONS[deck + ".cueselect"][0], Y_CUESEL - 42, "Cue Select", 18, { "font-weight": "700", "font-style": "italic" });
      text(root, FADERS[deck + ".pitch"][0], 355, "Pitch", 18);
      text(root, BUTTONS[deck + ".stop"][0], Y_TRANSPORT - 48, "■", 18);
      text(root, BUTTONS[deck + ".play"][0], Y_TRANSPORT - 48, "▶❙❙", 18);
      text(root, BUTTONS[deck + ".prev"][0], Y_PREV + 42, "⏮", 18);
      text(root, BUTTONS[deck + ".next"][0], Y_PREV + 42, "⏭", 18);
    });
    [["a.vol", "Deck A"], ["m.volume", "Main"], ["b.vol", "Deck B"]].forEach(([key, label]) => {
      const [x, top] = FADERS[key];
      text(root, x, top - 58, "Vol.", 18);
      text(root, x, top - 38, label, 18);
    });
    [[MID, 268, "Scratch"], [MID, 358, "Up"], [MID - 66, 415, "Left"], [MID + 66, 415, "Right"], [MID, 537, "Down"], [MID, CROSS[2] - 74, "Cross-Fader"]]
      .forEach(([x, y, label]) => text(root, x, y, label, 18));
    text(root, 1365, 90, "Hercules DJ Console RMX", 26);
  }

  // ------------------------------------------------------------------ Bild: bewegliche Teile
  function part(root, nodes, key) {
    const group = svg("g", { class: "ctl-part ctl-part--" + key.split(".")[0], "data-key": key, tabindex: 0, role: "button" }, root);
    group.appendChild(document.createElementNS(SVG, "title"));
    nodes[key] = { root: group };
    return group;
  }

  function drawParts(root, nodes, uid) {
    Object.entries(BUTTONS).forEach(([key, [x, y, w, h]]) => {
      const g = part(root, nodes, key);
      const inset = w > 60 ? 8 : 6;
      svg("rect", { x: x - w / 2, y: y - h / 2, width: w, height: h, rx: 7, class: "ctl-frame" }, g);
      svg("rect", { x: x - w / 2 + inset, y: y - h / 2 + inset - 1, width: w - 2 * inset, height: h - 2 * inset + 2, rx: 4, class: "ctl-key" }, g);
      nodes[key].marker = svg("circle", { cx: x + w / 2 - 4, cy: y - h / 2 + 4, r: 7, class: "ctl-marker" }, g);
    });
    Object.entries(KNOBS).forEach(([key, [x, y, r]]) => {
      const g = part(root, nodes, key);
      svg("circle", { cx: x, cy: y, r, fill: `url(#ctl-chrome${uid})`, stroke: "#86868a", "stroke-width": 1.5, class: "ctl-frame-round" }, g);
      const cap = r * 0.73;
      svg("circle", { cx: x, cy: y - 5, r: cap, fill: `url(#ctl-chrome${uid})`, stroke: "#86868a" }, g);
      nodes[key].move = svg("line", { x1: x, y1: y - 5 - cap * 0.55, x2: x, y2: y - 5 - cap * 0.98, class: "ctl-hand" }, g);
      nodes[key].pivot = [x, y - 5];
      nodes[key].marker = svg("circle", { cx: x + r - 4, cy: y - r + 4, r: 7, class: "ctl-marker" }, g);
    });
    Object.entries(JOGS).forEach(([key, [x, y, r]]) => {
      const g = part(root, nodes, key);
      const wheel = svg("g", {}, g);
      for (let i = 0; i < 24; i += 1) {
        const a = i * Math.PI / 12;
        svg("circle", { cx: x + Math.cos(a) * (r - 4), cy: y + Math.sin(a) * (r - 4), r: 11, fill: "#b7b7b9", stroke: "#7d7d80" }, wheel);
      }
      svg("circle", { cx: x, cy: y, r: r - 7, fill: `url(#ctl-chrome${uid})`, class: "ctl-frame-round" }, g);
      svg("circle", { cx: x, cy: y, r: r - 24, fill: `url(#ctl-disc${uid})` }, g);
      nodes[key].move = svg("g", {}, g);
      svg("circle", { cx: x, cy: y - (r - 56), r: 15, fill: "#ffffff", opacity: 0.3 }, nodes[key].move);
      nodes[key].wheel = wheel;
      nodes[key].pivot = [x, y];
      nodes[key].marker = svg("circle", { cx: x + r * 0.72, cy: y - r * 0.72, r: 9, class: "ctl-marker" }, g);
    });
    Object.entries(FADERS).forEach(([key, [x, top, bottom, w, h]]) => {
      const g = part(root, nodes, key);
      svg("rect", { x: x - w / 2, y: top - h / 2, width: w, height: bottom - top + h, fill: "transparent", class: "ctl-slot" }, g);
      const cap = svg("g", {}, g);
      svg("rect", { x: x - w / 2, y: top - h / 2, width: w, height: h, rx: 7, fill: `url(#ctl-cap${uid})`, stroke: "#66666a", "stroke-width": 1.5, class: "ctl-frame-round" }, cap);
      svg("line", { x1: x - w / 2 + 4, x2: x + w / 2 - 4, y1: top, y2: top, class: "ctl-hand" }, cap);
      nodes[key].marker = svg("circle", { cx: x + w / 2 - 4, cy: top - h / 2 + 4, r: 7, class: "ctl-marker" }, cap);
      nodes[key].move = cap;
    });
    const [from, to, y] = CROSS;
    const g = part(root, nodes, "m.crossfader");
    svg("rect", { x: from - 30, y: y - 58, width: to - from + 60, height: 116, fill: "transparent", class: "ctl-slot" }, g);
    const cap = svg("g", {}, g);
    svg("rect", { x: from - 26, y: y - 56, width: 52, height: 112, rx: 7, fill: `url(#ctl-capx${uid})`, stroke: "#66666a", "stroke-width": 1.5, class: "ctl-frame-round" }, cap);
    svg("line", { x1: from, x2: from, y1: y - 52, y2: y + 52, class: "ctl-hand" }, cap);
    nodes["m.crossfader"].marker = svg("circle", { cx: from + 22, cy: y - 52, r: 7, class: "ctl-marker" }, cap);
    nodes["m.crossfader"].move = cap;
  }

  /** Ein Bild des Pults in `host`: {root, nodes, angles, labels}. Jede Ansicht (Dialog, Panel, Bild fuer die KI) hat ihre eigene. */
  function createView(host) {
    viewCount += 1;
    const uid = "-" + viewCount;                        // Verlaeufe je Ansicht: eine versteckte Zeichnung darf die anderen nicht leer machen
    const root = svg("svg", { viewBox: "-12 22 1624 1092", class: "ctl-svg", preserveAspectRatio: "xMidYMid meet" }, host);
    const view = { root, nodes: {}, angles: {}, labels: true };
    drawBackground(root, uid);
    drawParts(root, view.nodes, uid);
    return view;
  }

  /** Stellung eines Teils: value 0-255 (Geraet), undefined = unbekannt (Mitte). */
  function paintValue(view, key, value) {
    const node = view.nodes[key];
    const item = control(key);
    if (!node || !item) return;
    if (item.kind === "button") { node.root.classList.toggle("ctl-part--down", value > 0); return; }
    if (item.kind === "jog") return;
    const fraction = value === undefined ? 0.5 : value / 255;
    if (KNOBS[key]) node.move.setAttribute("transform", `rotate(${-135 + 270 * fraction} ${node.pivot[0]} ${node.pivot[1]})`);
    else if (FADERS[key]) { const [, top, bottom] = FADERS[key]; node.move.setAttribute("transform", `translate(0 ${(bottom - top) * (1 - fraction)})`); }
    else node.move.setAttribute("transform", `translate(${(CROSS[1] - CROSS[0]) * fraction} 0)`);
  }

  function paintJog(view, key, delta) {
    const node = view.nodes[key];
    if (!node) return;
    view.angles[key] = ((view.angles[key] || 0) + delta * 3) % 360;
    const spin = `rotate(${view.angles[key]} ${node.pivot[0]} ${node.pivot[1]})`;
    node.move.setAttribute("transform", spin);
    node.wheel.setAttribute("transform", spin);
  }

  function paintLamps(view) {
    status.controls.forEach((c) => { if (c.lamp && view.nodes[c.key]) view.nodes[c.key].root.classList.toggle("ctl-part--lit", status.lit.includes(c.key)); });
  }

  function flash(view, key) {
    const node = view.nodes[key];
    if (!node) return;
    node.root.classList.add("ctl-part--touched");
    clearTimeout(node.timer);
    node.timer = setTimeout(() => node.root.classList.remove("ctl-part--touched"), 600);
  }

  /** Belegt / markiert / beschriftet. Markierung (ausgewaehlt, Zeiger auf der Listenzeile) nur im Dialog. */
  function paintAssigned(view) {
    const target = view || dlg;
    if (!target) return;
    status.controls.forEach((c) => {
      const node = target.nodes[c.key];
      if (!node) return;
      const b = cfg.bindings[c.key];
      const assigned = !!(b && squash(b.command) && b.enabled !== false);
      node.root.classList.toggle("ctl-part--assigned", assigned);
      node.root.classList.toggle("ctl-part--selected", target === dlg && c.key === selected);
      node.root.classList.toggle("ctl-part--hover", target === dlg && c.key === hovered);
      const does = assigned ? (squash(b.label) ? squash(b.label) + " (" + squash(b.command) + ")" : squash(b.command)) : t("CTL_NOTHING");
      node.root.firstChild.textContent = partName(c.key) + ": " + does;
      node.root.setAttribute("aria-label", node.root.firstChild.textContent);
      paintLabel(target, c.key);
    });
  }

  function paintAll(view) {
    const target = view || dlg;
    if (!target) return;
    status.controls.forEach((c) => paintValue(target, c.key, status.values[c.key] === undefined ? (c.kind === "button" ? 0 : undefined) : status.values[c.key]));
    paintLamps(target);
    paintAssigned(target);
  }

  // ------------------------------------------------------------------ Leiste oben
  function renderBar() {
    const toggles = [["ctl-enabled-slot", "ctl-enabled", "enabled", "CTL_ON"], ["ctl-echo-slot", "ctl-echo", "echo", "CTL_ECHO_TIP"]];
    toggles.forEach(([slotId, id, field, tip]) => {
      const slot = $(slotId);
      if (slot && !slot.firstChild) {
        const { label, input } = makeToggleSwitch(id, true);
        input.addEventListener("change", () => { cfg[field] = input.checked; persist(true); renderState(); });
        slot.appendChild(label);
      }
      const input = $(id);
      if (input) { input.checked = cfg[field] !== false; input.setAttribute("aria-label", t(tip)); input.parentElement.title = t(tip); }
    });
    const pick = $("ctl-pick-slot");
    if (pick && !pick.firstChild) {
      const { label, input } = makeToggleSwitch("ctl-pick", selectByDevice);
      input.addEventListener("change", () => { selectByDevice = input.checked; watch(); });
      pick.appendChild(label);
    }
    const input = $("ctl-pick");
    if (input) { input.checked = selectByDevice; input.setAttribute("aria-label", t("CTL_PICK_TIP")); input.parentElement.title = t("CTL_PICK_TIP"); }
    const slot = $("ctl-labels-slot");
    if (slot && !slot.firstChild) {
      const { label, input: box } = makeToggleSwitch("ctl-labels", showLabels);
      box.addEventListener("change", () => {
        showLabels = box.checked;
        try { localStorage.setItem(LABELS_KEY, showLabels ? "1" : "0"); } catch (e) { /* privates Fenster */ }
        if (dlg) dlg.labels = showLabels;
        paintAssigned();
      });
      slot.appendChild(label);
    }
    if ($("ctl-labels")) { $("ctl-labels").checked = showLabels; $("ctl-labels").setAttribute("aria-label", t("CTL_LABELS")); }
    renderState();
    renderModes();
    renderLast();
  }

  function renderModes() {
    const box = $("ctl-modes");
    if (!box) return;
    box.textContent = "";
    cfg.modes.forEach((entry) => {
      const button = el("button", "ctl-mode", modeName(entry));
      button.type = "button";
      button.dataset.mode = entry.id;
      button.setAttribute("aria-pressed", entry.id === cfg.mode ? "true" : "false");
      button.addEventListener("click", () => { if (entry.id !== cfg.mode) modeAction("select", { id: entry.id }); });
      box.appendChild(button);
    });
    const own = !activeMode().builtin;
    if ($("ctl-mode-rename")) $("ctl-mode-rename").disabled = !own;
    if ($("ctl-mode-delete")) $("ctl-mode-delete").disabled = !own;
    if ($("ctl-defaults")) $("ctl-defaults").disabled = own;
  }

  function modeAction(action, data) {
    flush();                                                           // offene Aenderungen gehoeren noch zum bisherigen Modus
    send("controller_mode", Object.assign({ action }, data));
  }

  /** Name fuer einen neuen oder umbenannten Modus erfragen; ein vergebener Name wird mit Hinweis erneut gefragt. */
  async function askModeName(titleKey, confirmKey, value, own) {
    let note = "";
    for (;;) {
      const name = await _askLayoutName({ title: t(titleKey), confirmKey, value, labelKey: "FM_NAME_LABEL", note });
      if (!name) return "";
      const low = name.trim().toLowerCase();
      if (!cfg.modes.some((m) => m.id !== own && (m.id.toLowerCase() === low || modeName(m).toLowerCase() === low)) && low !== "next" && low !== "mode") return name.trim();
      value = name;
      note = t("CTL_MODE_EXISTS");
    }
  }

  async function newMode() {
    const name = await askModeName("CTL_MODE_NEW_TITLE", "CTL_MODE_CREATE", "", "");
    if (name) modeAction("new", { id: cfg.mode, name });
  }

  async function renameMode() {
    const current = activeMode();
    if (current.builtin) return;
    const name = await askModeName("CTL_MODE_RENAME_TITLE", "FM_RENAME_CONFIRM", current.name, current.id);
    if (name && name !== current.name) modeAction("rename", { id: current.id, name });
  }

  async function deleteMode() {
    const current = activeMode();
    if (current.builtin) return;
    if (await _askDelete("files", { title: t("CTL_MODE_DELETE_TITLE"), body: t("CTL_MODE_DELETE_BODY", { name: current.name }), confirmKey: "FM_DELETE_CONFIRM" })) modeAction("delete", { id: current.id });
  }

  function renderLast() {
    const box = $("ctl-last");
    if (!box) return;
    box.textContent = "";
    if (!last || !control(last.key)) { box.appendChild(el("span", "ctl-last__none", t("CTL_LAST_NONE"))); return; }
    const item = control(last.key);
    const b = cfg.bindings[last.key];
    const value = status.values[last.key];
    box.append(el("span", "ctl-last__label", t("CTL_LAST")), el("span", "ctl-last__part", partName(last.key)));
    if ((item.kind === "knob" || item.kind === "fader") && value !== undefined) box.appendChild(el("span", "ctl-last__value", Math.round(value / 2.55 * 2) / 2 + " %"));
    const does = last.command || (b && squash(b.command));
    box.appendChild(el("span", "ctl-last__cmd" + (does ? "" : " ctl-last__cmd--none"), does ? "→ " + does : t("CTL_NOTHING")));
  }

  function renderState() {
    const box = $("ctl-state");
    if (!box) return;
    let key = "CTL_SEARCHING", cls = "ctl-state";
    if (!status.available) { key = "CTL_UNAVAILABLE"; cls += " ctl-state--bad"; }
    else if (cfg.enabled === false) key = "CTL_OFF";
    else if (status.connected) { key = "CTL_CONNECTED"; cls += " ctl-state--ok"; }
    else if (status.error) { key = "CTL_BUSY"; cls += " ctl-state--bad"; }
    box.className = cls;
    box.textContent = t(key, { e: status.error || "" });
    const lamps = $("ctl-lamps");
    if (lamps) lamps.disabled = !status.connected || cfg.enabled === false;
  }

  // ------------------------------------------------------------------ Seitenleiste
  const BUTTON_MODES = ["trigger", "toggle", "hold", "double", "long"];
  const CURVES = [["linear", "MIDI_CURVE_LINEAR"], ["square", "MIDI_CURVE_SQUARE"], ["sqrt", "MIDI_CURVE_SQRT"], ["upper", "CTL_CURVE_UPPER"]];
  const FEEDBACKS = [["", "MIDI_FB_NONE"], ["blackout", "MIDI_FB_BLACKOUT"], ["selection", "MIDI_FB_SELECTION"], ["cue_active", "MIDI_FB_CUE"], ["timecode_running", "MIDI_FB_TIMECODE"],
    ["list1_active", "CTL_FB_ACTIVE1"], ["list2_active", "CTL_FB_ACTIVE2"], ["list1_paused", "CTL_FB_PAUSED1"], ["list2_paused", "CTL_FB_PAUSED2"],
    ["list1_selected", "CTL_FB_SELECTED1"], ["list2_selected", "CTL_FB_SELECTED2"], ["toggle", "CTL_FB_TOGGLE"]];
  const PRESETS = {
    button: [{ command: "Go" }, { command: "Back" }, { command: "Pause", mode: "toggle", command_off: "Resume" }, { command: "Stop" }, { command: "Cuelist 1 Go", feedback: "list1_active" },
      { command: "Cuelist 2 Go", feedback: "list2_active" }, { command: "Blackout", feedback: "blackout" }, { command: "Blackout On", mode: "hold", command_off: "Blackout Off", feedback: "blackout" },
      { command: "Clear" }, { command: "Clear Clear", mode: "double" }, { command: "At Full" }, { command: "At 0" }, { command: "At +10" }, { command: "At -10" }, { command: "Next" }, { command: "Previous" },
      { command: "Group 1" }, { command: "Color Red" }, { command: "Effect Off" }, { command: "Tap" }, { command: "Timecode Play" }],
    fader: [{ command: "Master {value}", pickup: true }, { command: "Cuelist 1 Fader {value}", pickup: true }, { command: "Cuelist 2 Fader {value}", pickup: true }, { command: "At {value}" },
      { command: "Zoom {value}" }, { command: "Focus {value}" }, { command: "Gobo {value}" }, { command: "Prism {value}" }, { command: "Strobe {value}" }, { command: "Fixture 1 At {value}", pickup: true },
      { command: "BPM {value}", min: 60, max: 180 }],
    jog: [{ command: "Pan {delta}", step: 0.5 }, { command: "Tilt {delta}", step: 0.5 }, { command: "At {delta}", step: 0.5 }, { command: "Zoom {delta}", step: 0.5 }, { command: "Timecode {delta}", step: 0.1 }],
  };
  const family = (kind) => (kind === "button" ? "button" : kind === "jog" ? "jog" : "fader");

  function newBinding(kind) {
    const mode = family(kind) === "button" ? "trigger" : family(kind) === "jog" ? "relative" : "fader";
    return Object.assign({}, DEFAULTS, { mode, log: mode === "trigger", step: mode === "relative" ? 0.5 : 1 });
  }

  function field(labelKey, controlNode, cls) {
    const wrap = el("label", "ctl-field" + (cls ? " " + cls : ""));
    wrap.append(el("span", "ctl-field__label", t(labelKey)), controlNode);
    return wrap;
  }

  function select(options, value, onChange) {
    const node = el("select", "modal__input ctl-select");
    options.forEach(([v, key]) => { const o = el("option", "", t(key)); o.value = v; o.selected = v === value; node.appendChild(o); });
    node.addEventListener("change", () => onChange(node.value));
    return node;
  }

  const DECK_GROUPS = [
    ["CTL_AREA_TRANSPORT", ["play", "cue", "stop", "prev", "next", "cueselect", "load", "sync"]],
    ["CTL_AREA_KEYPADS", ["keypad1", "keypad2", "keypad3", "keypad4", "keypad5", "keypad6"]],
    ["CTL_AREA_KNOBS", ["high", "mid", "bass", "gain", "killhigh", "killmid", "killbass"]],
    ["CTL_AREA_OTHER", ["vol", "jog", "pitch", "pitchreset", "beatlock", "source"]],
  ];
  const MIDDLE = ["volume", "crossfader", "scratch", "up", "down", "left", "right", "mic", "balance", "headmix"];
  /** [[Ueberschrift, [Kennungen]]] in der Reihenfolge der Liste. */
  function sections() {
    const out = [];
    const deck = (side) => DECK_GROUPS.forEach(([area, names]) => out.push(["Deck " + side.toUpperCase() + " · " + t(area), names.map((n) => side + "." + n)]));
    if (filterSide === "all" || filterSide === "a") deck("a");
    if (filterSide === "all" || filterSide === "m") out.push([t("CTL_FILTER_MID"), MIDDLE.map((n) => "m." + n)]);
    if (filterSide === "all" || filterSide === "b") deck("b");
    return out;
  }

  function fillList(list) {
    list.textContent = "";
    const q = search.trim().toLowerCase();
    let shown = 0;
    sections().forEach(([title, keys]) => {
      const rows = keys.filter((key) => {
        if (!control(key)) return false;
        const command = squash((cfg.bindings[key] || {}).command);
        return !q || (partName(key) + " " + command + " " + flat(labelText(key, cfg.bindings[key]))).toLowerCase().includes(q);
      });
      if (!rows.length) return;
      list.appendChild(el("div", "ctl-group", title));
      rows.forEach((key) => {
        const b = cfg.bindings[key];
        const command = b ? squash(b.command) : "";
        const row = el("button", "ctl-row" + (!command || b.enabled === false ? " ctl-row--off" : ""));
        row.type = "button";
        row.dataset.key = key;
        const own = b ? squash(b.label) : "";
        row.append(el("span", "ctl-row__part", partName(key).replace(/ · Deck [AB]$/, "") + (own ? " · " + own : "")), el("span", "ctl-row__cmd", command || t("CTL_NOTHING")));
        row.addEventListener("click", () => choose(key));
        const hover = (on) => { hovered = on ? key : ""; if (dlg && dlg.nodes[key]) dlg.nodes[key].root.classList.toggle("ctl-part--hover", on); };
        row.addEventListener("pointerenter", () => hover(true));
        row.addEventListener("pointerleave", () => hover(false));
        row.addEventListener("focus", () => hover(true));
        row.addEventListener("blur", () => hover(false));
        list.appendChild(row);
        shown += 1;
      });
    });
    if (!shown) list.appendChild(el("div", "hk__empty", t("CTL_LIST_EMPTY")));
  }

  function renderList(box) {
    const current = activeMode();
    box.appendChild(el("div", "ctl-side__title", t("CTL_LIST_TITLE") + " · " + modeName(current)));
    box.appendChild(el("p", "ctl-hint", t(current.builtin ? "CTL_MODE_" + current.id.toUpperCase() + "_DESC" : "CTL_MODE_OWN_DESC")));
    box.appendChild(el("p", "ctl-hint", t("CTL_MODE_SWITCH_HINT")));
    box.appendChild(el("p", "ctl-hint", t("CTL_HINT")));
    const find = el("input", "modal__input ctl-input ctl-search");
    find.type = "search";
    find.placeholder = t("CTL_SEARCH");
    find.setAttribute("aria-label", t("CTL_SEARCH"));
    find.value = search;
    const filter = el("div", "ctl-modes ctl-filter");
    const list = el("div", "ctl-list");
    [["all", t("CTL_FILTER_ALL")], ["a", "Deck A"], ["m", t("CTL_FILTER_MID")], ["b", "Deck B"]].forEach(([id, label]) => {
      const button = el("button", "ctl-mode", label);
      button.type = "button";
      button.dataset.side = id;
      button.setAttribute("aria-pressed", filterSide === id ? "true" : "false");
      button.addEventListener("click", () => {
        filterSide = id;
        filter.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x.dataset.side === id ? "true" : "false"));
        fillList(list);
      });
      filter.appendChild(button);
    });
    find.addEventListener("input", () => { search = find.value; fillList(list); });
    box.append(find, filter, list);
    fillList(list);
  }

  function renderSide() {
    const box = $("ctl-side");
    if (!box) return;
    box.textContent = "";
    hovered = "";
    const item = selected ? control(selected) : null;
    if (!item) { renderList(box); return; }
    const kind = family(item.kind);
    const binding = cfg.bindings[selected] || newBinding(item.kind);
    const change = (patch, redraw) => {
      Object.assign(binding, patch);
      cfg.bindings[selected] = binding;
      persist(redraw);
      if (redraw) { renderSide(); paintAssigned(); }
    };

    const back = el("button", "modal__button ctl-back", t("CTL_BACK"));
    back.type = "button";
    back.addEventListener("click", () => choose(""));
    box.append(back, el("div", "ctl-side__title", partName(selected)));

    const command = el("input", "modal__input ctl-input");
    command.type = "text";
    command.maxLength = 1000;
    command.value = binding.command || "";
    command.placeholder = t("MIDI_CMD_PH_" + String(binding.mode).toUpperCase());
    command.addEventListener("input", () => change({ command: command.value }, false));
    command.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); command.blur(); } });
    box.appendChild(field("CTL_CMD", command));

    const preset = el("select", "modal__input ctl-select");
    const first = el("option", "", t("CTL_PRESET")); first.value = ""; preset.appendChild(first);
    PRESETS[kind].forEach((spec, i) => { const o = el("option", "", spec.command); o.value = String(i); preset.appendChild(o); });
    preset.addEventListener("change", () => {
      if (preset.value === "") return;
      const fresh = Object.assign(newBinding(item.kind), PRESETS[kind][+preset.value]);
      if (!item.lamp) fresh.feedback = "";
      fresh.label = binding.label || "";                                // die eigene Beschriftung bleibt stehen
      cfg.bindings[selected] = fresh;
      persist(true);
      renderSide();
      paintAssigned();
    });
    box.appendChild(preset);

    const own = el("input", "modal__input ctl-input ctl-label-input");
    own.type = "text";
    own.maxLength = 40;
    own.value = binding.label || "";
    own.placeholder = flat(autoLabel(selected, binding)) || t("CTL_LABEL_PH");
    own.addEventListener("input", () => change({ label: own.value }, false));
    own.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); own.blur(); } });
    command.addEventListener("input", () => { own.placeholder = flat(autoLabel(selected, binding)) || t("CTL_LABEL_PH"); });
    box.appendChild(field("CTL_LABEL_FIELD", own));

    if (kind === "button") {
      const mode = select(BUTTON_MODES.map((m) => [m, "MIDI_M_" + m.toUpperCase()]), binding.mode, (v) => change({ mode: v }, true));
      mode.title = t("MIDI_M_" + String(binding.mode).toUpperCase() + "_TIP");
      box.appendChild(field("MIDI_COL_MODE", mode));
      box.appendChild(el("p", "ctl-hint", mode.title));
      if (binding.mode === "toggle" || binding.mode === "hold") {
        const off = el("input", "modal__input ctl-input");
        off.type = "text";
        off.value = binding.command_off || "";
        off.placeholder = t(binding.mode === "toggle" ? "MIDI_OFF_CMD_PH" : "MIDI_RELEASE_CMD_PH");
        off.addEventListener("input", () => change({ command_off: off.value }, false));
        box.appendChild(field(binding.mode === "toggle" ? "MIDI_OFF_CMD" : "MIDI_RELEASE_CMD", off));
      }
    }

    const number = (name, step) => {
      const input = el("input", "modal__input ctl-input");
      input.type = "number";
      input.step = step || "any";
      input.value = binding[name];
      input.addEventListener("input", () => { const v = parseFloat(input.value); if (!isNaN(v)) change({ [name]: v }, false); });
      return input;
    };
    const flag = (name, labelKey, tipKey) => {
      const { label, input } = makeToggleSwitch("ctl-flag-" + name, name === "log" || name === "enabled" ? binding[name] !== false : binding[name] === true);
      input.setAttribute("aria-label", t(labelKey));
      input.addEventListener("change", () => change({ [name]: input.checked }, true));
      const wrap = field(labelKey, label, "ctl-field--switch");
      if (tipKey) wrap.title = t(tipKey);
      return wrap;
    };

    if (binding.mode === "long") box.appendChild(field("MIDI_HOLD_MS", number("hold_ms", "50")));
    if (kind === "fader") {
      const range = el("div", "ctl-pair");
      range.append(field("MIDI_MIN", number("min")), field("MIDI_MAX", number("max")));
      box.append(range, field("MIDI_CURVE", select(CURVES, binding.curve, (v) => change({ curve: v }, true))));
      box.append(flag("invert", "MIDI_INVERT"), flag("pickup", "MIDI_PICKUP", "MIDI_PICKUP_TIP"));
    }
    if (kind === "jog") {
      box.appendChild(field("CTL_STEP", number("step", "0.1")));
      box.appendChild(el("p", "ctl-hint", t("CTL_STEP_HINT")));
    }
    if (item.lamp) box.appendChild(field("CTL_LAMP", select(FEEDBACKS, binding.feedback || "", (v) => change({ feedback: v }, true))));
    box.append(flag("log", "MIDI_LOG", "MIDI_LOG_TIP"), flag("enabled", "CTL_ACTIVE"));

    const tryRow = el("div", "ctl-try");
    const tryButton = (label, payload) => {
      const b = el("button", "modal__button", label);
      b.type = "button";
      b.addEventListener("click", () => { flush(); send("controller_test", Object.assign({ key: selected }, payload)); });
      return b;
    };
    if (kind === "button") tryRow.appendChild(tryButton(t("CTL_TRY"), {}));
    else if (kind === "jog") tryRow.append(tryButton("◀", { delta: -2 }), el("span", "ctl-try__label", t("CTL_TRY")), tryButton("▶", { delta: 2 }));
    else {
      const slider = el("input", "ctl-range");
      slider.type = "range";
      slider.min = 0; slider.max = 100;
      slider.value = status.values[selected] === undefined ? 50 : Math.round(status.values[selected] / 2.55);
      slider.addEventListener("input", () => { flush(); send("controller_test", { key: selected, value: +slider.value }); paintValue(dlg, selected, slider.value * 2.55); });
      tryRow.append(el("span", "ctl-try__label", t("CTL_TRY")), slider);
      if (window.ocRangeFill) window.ocRangeFill(slider);
    }
    box.appendChild(tryRow);

    if (cfg.bindings[selected]) {
      const remove = el("button", "modal__button ctl-remove", t("CTL_REMOVE"));
      remove.type = "button";
      remove.addEventListener("click", () => { delete cfg.bindings[selected]; persist(true); renderSide(); paintAssigned(); });
      box.appendChild(remove);
    }
  }

  function choose(key) {
    flush();
    selected = key;
    renderSide();
    paintAssigned();
  }

  // ------------------------------------------------------------------ Dialog
  function watch() {
    send("controller_watch", { on: true, mute: selectByDevice });
  }

  function openDialog() {
    if (typeof Modal === "undefined") return;
    if (Modal.isOpen("keyboard-shortcuts")) Modal.close("keyboard-shortcuts");
    cfg = clone(normalized(window.__controller));
    selected = "";
    selectByDevice = false;
    last = null;
    search = "";
    if (!dlg) dlg = createView($("ctl-picture"));
    dlg.labels = showLabels;
    renderBar();
    paintAll();
    renderSide();
    Modal._hooks.controller = () => {
      flush();
      clearInterval(watchTimer);
      watchTimer = null;
      send("controller_watch", { on: false });
    };
    Modal.open("controller");
    watch();
    clearInterval(watchTimer);
    watchTimer = setInterval(watch, WATCH_KEEPALIVE_MS);
    send("controller_status");
  }

  /** Belegung des aktiven Modus ersetzen (Vorbelegung, leeren) - immer erst fragen. */
  async function replace(titleKey, bodyKey, confirmKey, apply) {
    if (!(await _askDelete("other", { title: t(titleKey), body: t(bodyKey), confirmKey }))) return;
    selected = "";
    apply();
  }
  const restoreDefaults = () => replace("CTL_DEFAULTS_TITLE", "CTL_REPLACE_BODY", "CTL_DEFAULTS_CONFIRM", () => { modeAction("restore", { id: cfg.mode }); renderSide(); });
  const clearAll = () => replace("CTL_CLEAR_TITLE", "CTL_CLEAR_BODY", "CTL_CLEAR_CONFIRM", () => { cfg.bindings = {}; persist(true); renderSide(); paintAssigned(); });

  function exportFile() {
    flush();
    const current = activeMode();
    const name = modeName(current);
    window.OCTransfer.save("opencue-dj-" + name.replace(/[^\p{L}\p{N}_-]+/gu, "-") + ".json",
      { opencue_controller: 1, device: "hercules_rmx", name, builtin: current.builtin ? current.id : "", bindings: clone(cfg.bindings) });
  }

  /** Eine Datei kommt als eigener Modus dazu (nichts wird ueberschrieben) und ist dann aktiv. */
  async function importFile() {
    const data = await window.OCTransfer.pickJson();
    if (data === null) return;
    const ok = data && data.opencue_controller && data.device === "hercules_rmx" && data.bindings && typeof data.bindings === "object" && !Array.isArray(data.bindings);
    if (!ok) { toast(t("CTL_IMPORT_FAILED"), "error"); return; }
    modeAction("import", { data, name: "Import" });
  }

  // ------------------------------------------------------------------ Bild fuer die KI (MCP-Funktion dj_controller_picture, laeuft in der unsichtbaren Zuschauer-Seite)
  function renderShot(data) {
    status = Object.assign(status, { controls: data.controls, values: data.values || {}, lit: data.lit || [] });
    cfg = normalized(data);
    selected = "";
    const host = el("div", "ctl-shot");
    host.appendChild(el("div", "ctl-shot__title", data.title || ""));
    const picture = el("div", "ctl-picture");
    host.appendChild(picture);
    document.body.appendChild(host);
    paintAll(createView(picture));
    return true;
  }

  // ------------------------------------------------------------------ Ereignisse
  document.addEventListener("oc-controller-event", (e) => {
    const message = e.detail || {};
    const payload = message.payload || {};
    if (message.type === "controller_status") {
      status = Object.assign(status, payload);
      if (Modal.isOpen("controller")) { renderState(); paintAll(); if (!document.activeElement || !$("ctl-side").contains(document.activeElement)) renderSide(); }
    } else if (message.type === "controller_input") {
      Object.assign(status.values, payload.values || {});
      status.lit = payload.lit || status.lit;
      status.levels = payload.levels || status.levels;
      if (!Modal.isOpen("controller")) return;
      let touched = "";
      const before = last;
      Object.entries(payload.values || {}).forEach(([key, value]) => {
        paintValue(dlg, key, value);
        const item = control(key);
        if (item && item.kind !== "jog" && !(item.kind === "button" && !value)) { flash(dlg, key); touched = key; }
      });
      Object.entries(payload.jog || {}).forEach(([key, delta]) => { paintJog(dlg, key, delta); flash(dlg, key); touched = key; });
      paintLamps(dlg);
      if (touched) { last = { key: touched, command: before && before.key === touched ? before.command : "" }; renderLast(); }
      if (selectByDevice && touched && touched !== selected) choose(touched);
    } else if (message.type === "controller_fired") {
      last = { key: payload.key, command: payload.command };
      if (Modal.isOpen("controller")) renderLast();
    } else if (message.type === "controller_mode_result") {
      if (!payload.ok) toast(t("CTL_MODE_ERROR", { e: payload.message || payload.error || "" }), "error");
      else if (payload.action === "import") toast(t("CTL_IMPORTED", { name: modeName(cfg.modes.find((m) => m.id === payload.id)) || payload.id }));
    } else if (message.type === "controller_blocked") {
      toast(t("CTL_BLOCKED", { command: payload.command || "" }), "error");
    }
  });

  document.addEventListener("controller-changed", () => {
    const incoming = normalized(window.__controller);
    const switched = incoming.mode !== cfg.mode;
    const listed = JSON.stringify(incoming.modes) !== JSON.stringify(cfg.modes);
    if (switched) flush();                                                              // am Pult umgeschaltet: Offenes gehoert zum alten Modus
    const same = !switched && (sentSigs.includes(sig(incoming)) || sig(incoming) === sig(cfg));          // das Echo der eigenen Aenderung
    const active = document.activeElement;
    const typing = !switched && active && active.classList && active.classList.contains("ctl-input") && !active.classList.contains("ctl-search");
    if (same || typing) {                                                               // gerade getippt: die eigene Fassung bleibt
      cfg.modes = incoming.modes;
      if (listed && Modal.isOpen("controller")) renderModes();
      return;
    }
    cfg = clone(incoming);
    if (switched) { last = null; sentSigs.length = 0; }
    if (Modal.isOpen("controller")) { renderBar(); paintAssigned(); renderSide(); }
  });

  document.addEventListener("i18n-applied", () => { if (Modal.isOpen("controller")) { renderBar(); paintAssigned(); renderSide(); } });

  document.addEventListener("click", (e) => {
    const target = e.target && e.target.closest ? e.target : null;
    if (!target) return;
    if (target.closest('[data-action="open-controller-modal"]')) { if (typeof _closeAllMenus === "function") _closeAllMenus(); openDialog(); return; }
    const picked = target.closest("#ctl-picture .ctl-part");
    if (picked) { choose(picked.dataset.key); return; }
    if (target.closest("#ctl-lamps")) { send("controller_lamps"); return; }
    if (target.closest("#ctl-export")) { exportFile(); return; }
    if (target.closest("#ctl-import")) { importFile(); return; }
    if (target.closest("#ctl-defaults")) { restoreDefaults(); return; }
    if (target.closest("#ctl-clear")) { clearAll(); return; }
    if (target.closest("#ctl-mode-new")) { newMode(); return; }
    if (target.closest("#ctl-mode-rename")) { renameMode(); return; }
    if (target.closest("#ctl-mode-delete")) deleteMode();
  });

  document.addEventListener("keydown", (e) => {
    const picked = e.target && e.target.closest ? e.target.closest("#ctl-picture .ctl-part") : null;
    if (picked && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); choose(picked.dataset.key); }
  });

  window.OCController = {
    open: openDialog, renderShot, createView, paintAll, paintAssigned, paintValue, paintJog, paintLamps, flash, control, partName, modeName, autoLabel, labelText, flat,
    geometry: { FADERS, CROSS, KNOBS, JOGS },
    get config() { return cfg; }, get status() { return status; },
  };
})();
