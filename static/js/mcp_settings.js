// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* Einstellungen -> Kategorie "MCP-Server": Hauptschalter und Port, Verbinden (Claude Desktop / Claude Code), Berechtigungen (je Bereich Lesen / Aendern / Kritisch und jede Funktion einzeln; drei Vorlagen) und der
 * Verlauf der Aufrufe. Schalter, Port und Berechtigungen sind ein ENTWURF und gelten erst mit "Speichern" (settings_tracker.js, Anbieter "mcp"); die Knoepfe zum Verbinden,
 * "Neuer Schluessel" und "Sofort trennen" wirken gleich. Server: app/mcp/routes.py. Klassisches Skript. */
(function () {
  "use strict";
  const t = (key, fallback) => { try { const v = typeof i18n === "function" ? i18n(key) : ""; return v && v !== key ? v : fallback; } catch (err) { return fallback; } };
  const toast = (message, type) => { if (typeof _showToast === "function") _showToast(message, type || "info", 4000); };
  const touch = () => { if (window.OCSettings) window.OCSettings.touch(); };
  const el = (tag, cls, text) => { const node = document.createElement(tag); if (cls) node.className = cls; if (text !== undefined) node.textContent = text; return node; };
  const root = () => document.getElementById("settings-mcp-root");
  const isLocal = () => !(typeof client !== "undefined" && client.state && client.state.is_local === false);
  const fnLabel = (name) => t("MCP_FN_" + name.toUpperCase(), name);
  const LEVELS = [["read", "MCP_LEVEL_READ", "Read only"], ["write", "MCP_LEVEL_WRITE", "Write"], ["critical", "MCP_LEVEL_CRITICAL", "Everything incl. critical"]];      // Vorlagen
  const KINDS = [["read", "MCP_KIND_READ", "Read"], ["write", "MCP_KIND_WRITE", "Change"], ["critical", "MCP_KIND_CRITICAL", "Critical"]];
  const DEVICE_LEVELS = { read: ["MCP_DEVICE_READ", "Read only"], write: ["MCP_DEVICE_WRITE", "Read and change"], full: ["MCP_DEVICE_FULL", "Like this PC"] };
  let firewall = null;            // Stand der Windows-Firewall-Regel (nur am Hauptrechner)

  let saved = null;               // Stand des Servers
  let draft = null;               // { enabled, port, level, custom: Set, network }
  const openAreas = new Set();
  let timer = 0;
  const rows = {};

  async function api(method, path, body) {
    const res = await fetch(path, { method, cache: "no-store", headers: body !== undefined ? { "Content-Type": "application/json" } : {}, body: body !== undefined ? JSON.stringify(body) : undefined });
    let json = null;
    try { json = await res.json(); } catch (err) { /* keine JSON-Antwort */ }
    if (!res.ok) throw new Error((json && json.error) || ("HTTP " + res.status));
    return json;
  }

  async function copy(text) {
    const ok = typeof _copyText === "function" ? await _copyText(text) : false;
    toast(ok ? t("SETTINGS_REMOTE_COPIED", "Copied") : t("SETTINGS_REMOTE_COPY_FAILED", "Copying is not possible"), ok ? "info" : "error");
  }

  const allowedOf = (level, custom) => new Set(level === "custom" ? custom : (saved.presets[level] || []));
  const sameSet = (a, b) => a.size === b.size && [...a].every((x) => b.has(x));
  const fresh = () => ({ enabled: saved.enabled, port: saved.port, level: saved.level, custom: new Set(saved.custom), network: saved.network });

  function permsChanged() {
    return draft.level !== saved.level || (draft.level === "custom" && !sameSet(draft.custom, new Set(saved.custom)));
  }

  // ------------------------------------------------------------------------------------------------ Entwurf
  function changes() {
    if (!draft || !saved) return [];
    const out = [];
    const add = (key, labelKey, fallback, differs, revert) => {
      if (differs && rows[key] && rows[key].isConnected) out.push({ key: "mcp:" + key, label: t(labelKey, fallback), row: rows[key], revert: () => { revert(); render(); } });
    };
    add("enabled", "MCP_ENABLE", "MCP server", draft.enabled !== saved.enabled, () => { draft.enabled = saved.enabled; });
    add("port", "MCP_PORT", "Port", String(draft.port) !== String(saved.port), () => { draft.port = saved.port; });
    add("perms", "MCP_PERMS", "Permissions", permsChanged(), () => { draft.level = saved.level; draft.custom = new Set(saved.custom); });
    add("network", "MCP_NETWORK_ENABLE", "Reachable in the network", draft.network !== saved.network, () => { draft.network = saved.network; });
    return out;
  }

  async function reset() {
    if (!draft) await refresh();
    if (!draft) return;
    draft.enabled = false;
    draft.port = saved.default_port;
    draft.level = "read";
    draft.custom = new Set();
    draft.network = false;
    render();
  }

  async function refresh() {
    try {
      const data = await api("GET", "/api/mcp");
      const keep = draft && saved && changes().length > 0;
      saved = data;
      if (!keep) draft = fresh();
      if (data.network && data.running && isLocal()) firewall = ((await api("GET", "/api/system")) || {}).firewall || null;
    } catch (err) { toast(err.message, "error"); }
    render();
  }

  async function commit() {
    if (!draft || !changes().length) return;
    try {
      saved = Object.assign({ apps: saved.apps }, await api("POST", "/api/mcp/apply", { enabled: draft.enabled, port: draft.port, level: draft.level, custom: [...draft.custom], network: draft.network }));
      draft = fresh();
      if (saved.error) toast(saved.error, "error");
      if (saved.network && saved.running && isLocal()) firewall = ((await api("GET", "/api/system")) || {}).firewall || null;
    } catch (err) { toast(err.message, "error"); }
    render();
  }

  async function now(path, body) {                       // Knoepfe, die sofort wirken: der Entwurf der Seite bleibt erhalten
    try {
      const keep = changes().length > 0;
      saved = Object.assign({ apps: saved.apps }, await api("POST", path, body || {}));
      if (!keep) draft = fresh();
      else if (body && body.enabled !== undefined) draft.enabled = body.enabled;
    } catch (err) { toast(err.message, "error"); }
    render();
  }

  // ------------------------------------------------------------------------------------------------ Aufbau
  function section(title) {
    const box = el("div", "settings-section");
    if (title) {
      const head = el("div", "settings-section__head");
      head.appendChild(el("div", "settings-section__title", title));
      box.appendChild(head);
    }
    return box;
  }

  function button(label, cls, onClick) {
    const b = el("button", "modal__button" + (cls ? " " + cls : ""), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  function field(label, control) {
    const row = el("div", "settings-field");
    row.appendChild(el("label", "", label));
    row.appendChild(control);
    return row;
  }

  function statusText() {
    if (saved.error) return saved.error;
    return saved.running ? t("MCP_STATUS_ON", "Running at {url}").replace("{url}", saved.url) : t("MCP_STATUS_OFF", "Off");
  }

  function mainSection() {
    const box = section("");
    const toggle = el("label", "toggle-switch");
    const check = el("input");
    check.type = "checkbox";
    check.id = "settings-mcp-enabled";
    check.checked = draft.enabled;
    check.addEventListener("change", () => { draft.enabled = check.checked; touch(); });
    toggle.append(check, el("span", "toggle-switch__track"));
    rows.enabled = field(t("MCP_ENABLE", "MCP server"), toggle);
    rows.enabled.classList.add("settings-master");
    box.appendChild(rows.enabled);
    box.appendChild(el("p", "settings-field-hint settings-keep", t("MCP_HINT", "An AI program (Claude Desktop, Claude Code ...) can program your show. It can connect from this computer; other devices only if you allow it below.")));

    const port = el("input");
    port.type = "number";
    port.id = "settings-mcp-port";
    port.min = "1024";
    port.max = "65535";
    port.value = draft.port;
    port.addEventListener("input", () => { draft.port = port.value === "" ? "" : Number(port.value); touch(); });
    rows.port = field(t("MCP_PORT", "Port"), port);
    box.appendChild(rows.port);
    const status = el("p", "settings-field-hint settings-keep mcp-status" + (saved.error ? " mcp-status--error" : saved.running ? " mcp-status--on" : ""), statusText());
    status.id = "settings-mcp-status";
    box.appendChild(status);
    return box;
  }

  // ------------------------------------------------------------------------------------------------ Netzwerk
  function select(value, onChange) {
    const node = el("select", "mcp-device__level");
    saved.device_levels.forEach((level) => {
      const option = el("option", "", t(DEVICE_LEVELS[level][0], DEVICE_LEVELS[level][1]));
      option.value = level;
      node.appendChild(option);
    });
    node.value = value;
    if (onChange) node.addEventListener("change", () => onChange(node.value));
    return node;
  }

  function shownPath(result, text, path) {
    result.hidden = false;
    result.textContent = "";
    result.appendChild(el("p", "settings-field-hint settings-keep", text));
    const where = el("div", "modal__field");
    const shown = el("input", "api-readonly");
    shown.type = "text";
    shown.readOnly = true;
    shown.value = path;
    shown.addEventListener("focus", () => shown.select());
    where.append(shown, button(t("SETTINGS_REMOTE_COPY", "Copy"), "", () => copy(path)));
    result.appendChild(where);
  }

  function deviceRow(device, result) {
    const row = el("div", "mcp-device");
    row.dataset.device = device.id;
    const head = el("div", "mcp-device__head");
    head.appendChild(el("span", "mcp-device__name", device.name));
    head.appendChild(el("span", "mcp-device__seen", device.last_seen ? t("MCP_LAST_SEEN", "Last used: {time}").replace("{time}", new Date(device.last_seen * 1000).toLocaleString()) : t("MCP_DEVICE_NEVER", "Not connected yet")));
    row.appendChild(head);
    const actions = el("div", "mcp-device__actions");
    actions.appendChild(select(device.level, (level) => now("/api/mcp/device", { id: device.id, level })));
    const line = button(t("MCP_DEVICE_COPY", "Copy Claude Code command"), "mcp-device__copy", () => copy(device.command));
    line.disabled = !device.command;
    actions.appendChild(line);
    if (isLocal()) {
      actions.appendChild(button(t("MCP_DEVICE_FILE", "File for Claude Desktop"), "mcp-device__file", async () => {
        try {
          const made = await api("POST", "/api/mcp/claude-desktop?device=" + encodeURIComponent(device.id), {});
          shownPath(result, t("MCP_DEVICE_FILE_HINT", "Copy this file to the other computer and drag it into Claude Desktop there (Settings → Desktop app → Manage extensions). It contains the key of this device."), made.path);
        } catch (err) { toast(err.message, "error"); }
      }));
    }
    actions.appendChild(button(t("MCP_DEVICE_REMOVE", "Remove"), "api-danger mcp-device__remove", async () => {
      const sure = await _askLayoutConfirm({ title: t("MCP_DEVICE_REMOVE_TITLE", "Remove this device?"), body: t("MCP_DEVICE_REMOVE_BODY", "“{name}” can no longer connect. Its key becomes invalid.").replace("{name}", device.name), confirmKey: "MCP_DEVICE_REMOVE" });
      if (sure) now("/api/mcp/device", { id: device.id, remove: true });
    }));
    row.appendChild(actions);
    return row;
  }

  function firewallLine() {
    const box = el("div", "mcp-firewall");
    box.appendChild(el("p", "settings-field-hint settings-keep mcp-status mcp-status--error", t("MCP_FIREWALL_MISSING", "The Windows Firewall has no rule for OpenCue yet. Without it other devices may not get through.")));
    box.appendChild(button(t("MCP_FIREWALL_ADD", "Allow in the Windows Firewall"), "mcp-firewall__add", async (event) => {
      event.target.disabled = true;
      try {
        const done = await api("POST", "/api/system/firewall", { enabled: true });
        firewall = done.firewall || firewall;
      } catch (err) { toast(err.message, "error"); }
      render();
    }));
    return box;
  }

  function networkSection() {
    const box = section(t("MCP_NETWORK", "Network"));
    box.id = "settings-mcp-network-section";
    const toggle = el("label", "toggle-switch");
    const check = el("input");
    check.type = "checkbox";
    check.id = "settings-mcp-network";
    check.checked = draft.network;
    check.addEventListener("change", () => { draft.network = check.checked; touch(); });
    toggle.append(check, el("span", "toggle-switch__track"));
    rows.network = field(t("MCP_NETWORK_ENABLE", "Reachable in the network"), toggle);
    box.appendChild(rows.network);
    box.appendChild(el("p", "settings-field-hint settings-keep", t("MCP_NETWORK_HINT", "Other devices in your network can connect, each with its own key and permissions. The connection is not encrypted: only use it in a network you trust. The key of this PC never works from the network.")));
    if (!saved.network || !saved.running) return box;
    const where = saved.lan_urls.length ? t("MCP_NETWORK_AT", "Other devices reach the server at {url}").replace("{url}", saved.lan_urls.join("  ·  ")) : t("MCP_NETWORK_NONE", "This computer is not in a network at the moment.");
    box.appendChild(el("p", "settings-field-hint settings-keep mcp-status" + (saved.lan_urls.length ? " mcp-status--on" : ""), where));
    if (isLocal() && firewall && firewall.available && !firewall.exists) box.appendChild(firewallLine());
    box.appendChild(el("div", "api-caps__title", t("MCP_DEVICES", "Devices")));
    const result = el("div", "mcp-bundle-result");
    result.hidden = true;
    if (!saved.devices.length) box.appendChild(el("p", "settings-field-hint settings-keep", t("MCP_DEVICES_EMPTY", "No device yet. Add one for every computer that should connect.")));
    saved.devices.forEach((device) => box.appendChild(deviceRow(device, result)));
    const add = el("div", "mcp-device__add");
    const name = el("input");
    name.type = "text";
    name.id = "settings-mcp-device-name";
    name.maxLength = 40;
    name.placeholder = t("MCP_DEVICE_NAME", "Name, e.g. Laptop");
    name.dataset.trackSkip = "1";
    const level = select("read");
    level.id = "settings-mcp-device-level";
    const create = () => { if (name.value.trim()) now("/api/mcp/device", { name: name.value.trim(), level: level.value }); else name.focus(); };
    name.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); create(); } });
    const go = button(t("MCP_DEVICE_ADD", "Add device"), "modal__button--primary", create);
    go.id = "settings-mcp-device-add";
    add.append(name, level, go);
    box.appendChild(add);
    box.appendChild(result);
    return box;
  }

  /** Wo das Programm auf diesem Rechner liegt - oder dass es fehlt. */
  function found(path, missing) {
    const line = el("div", "mcp-found" + (path ? "" : " mcp-found--missing"));
    line.textContent = path ? t("MCP_FOUND", "Installed: {path}").replace("{path}", path) : missing;
    return line;
  }

  function connectSection() {
    const box = section(t("MCP_CONNECT", "Connect"));
    if (!saved.running) {
      box.appendChild(el("p", "settings-field-hint settings-keep", t("MCP_CONNECT_FIRST", "Switch the server on and press Save, then you can connect.")));
      return box;
    }
    if (isLocal()) {
      const result = el("div", "mcp-bundle-result");
      result.hidden = true;
      const setup = button(t("MCP_DESKTOP_BUTTON", "Set up"), "modal__button--primary", async () => {
        setup.disabled = true;
        try {
          const made = await api("POST", "/api/mcp/claude-desktop", {});
          result.hidden = false;
          result.textContent = "";
          result.appendChild(el("p", "settings-field-hint settings-keep", made.how === "opened" ? t("MCP_DESKTOP_OPENED", "The file was opened. Confirm the installation in Claude Desktop.")
            : t("MCP_DESKTOP_FOLDER", "Open Claude Desktop → Settings → at the very bottom “Desktop app” → at the very bottom there “Manage extensions”. Then drag and drop this file into that page:")));
          const where = el("div", "modal__field");
          const shown = el("input", "api-readonly");
          shown.type = "text";
          shown.readOnly = true;
          shown.id = "settings-mcp-bundle-path";
          shown.value = made.path;
          shown.addEventListener("focus", () => shown.select());
          where.append(shown, button(t("SETTINGS_REMOTE_COPY", "Copy"), "", () => copy(made.path)));
          result.appendChild(where);
        } catch (err) { toast(err.message, "error"); }
        setup.disabled = false;
      });
      setup.id = "settings-mcp-desktop";
      box.appendChild(field("Claude Desktop", setup));
      box.appendChild(el("p", "settings-field-hint", t("MCP_DESKTOP_HINT", "Creates a small file that connects Claude Desktop with OpenCue. Nothing to type. Installing it once is enough: the connection then keeps itself up to date.")));
      if (saved.apps) box.appendChild(found(saved.apps.desktop, t("MCP_DESKTOP_MISSING", "Claude Desktop was not found on this computer. Free download: claude.ai/download")));
      box.appendChild(result);
    }
    const wrap = el("div", "modal__field");
    const input = el("input", "api-readonly");
    input.type = "text";
    input.id = "settings-mcp-command";
    input.readOnly = true;
    input.value = saved.command;
    input.addEventListener("focus", () => input.select());
    wrap.append(input, button(t("SETTINGS_REMOTE_COPY", "Copy"), "", () => copy(saved.command)));
    box.appendChild(field("Claude Code", wrap));
    box.appendChild(el("p", "settings-field-hint", t("MCP_CODE_HINT", "Run this once in a terminal. The line contains your key.")));
    if (saved.apps) box.appendChild(found(saved.apps.code || saved.apps.vscode, t("MCP_CODE_MISSING", "Claude Code was not found on this computer.")));
    box.appendChild(field(t("MCP_KEY", "Key"), button(t("MCP_KEY_NEW", "Generate new key"), "api-danger", async () => {
      const sure = await _askLayoutConfirm({ title: t("MCP_KEY_NEW_TITLE", "Generate a new key?"), body: t("MCP_KEY_NEW_BODY", "Claude Code has to be connected again with the new line. Claude Desktop reads the new key by itself."), confirmKey: "MCP_KEY_NEW" });
      if (sure) now("/api/mcp/key");
    })));
    return box;
  }

  /** Die fertigen Vorlagen (app/mcp/prompts.py): nur zum Nachsehen, ausgewaehlt werden sie in Claude. */
  function templatesSection() {
    const box = section(t("MCP_TEMPLATES", "Templates"));
    box.appendChild(el("p", "settings-field-hint settings-keep", t("MCP_TEMPLATES_HINT", "Ready-made tasks: in Claude Desktop under the plus button (OpenCue), in Claude Code by typing /mcp__opencue__ ...")));
    const list = el("ul", "mcp-templates settings-keep");
    saved.templates.forEach((name) => {
      const line = el("li", "", t("MCP_PROMPT_" + name.toUpperCase(), name) + " — " + t("MCP_PROMPT_" + name.toUpperCase() + "_DESC", ""));
      line.title = "/mcp__opencue__" + name;
      list.appendChild(line);
    });
    box.appendChild(list);
    return box;
  }

  function setAllowed(set) {
    const hit = LEVELS.find(([level]) => sameSet(set, new Set(saved.presets[level])));
    draft.level = hit ? hit[0] : "custom";
    draft.custom = draft.level === "custom" ? set : new Set();
  }

  /** Mehrere Schalter auf einmal an oder aus. */
  function switchMany(names, on) {
    const next = allowedOf(draft.level, draft.custom);
    names.forEach((name) => { if (on) next.add(name); else next.delete(name); });
    setAllowed(next);
    render();
  }

  function switchRow(tool, allowed) {
    const row = el("label", "api-cap");
    row.title = tool.name;
    const sw = el("span", "toggle-switch");
    const check = el("input");
    check.type = "checkbox";
    check.dataset.fn = tool.name;
    check.checked = allowed.has(tool.name);
    check.addEventListener("change", () => switchMany([tool.name], check.checked));
    sw.append(check, el("span", "toggle-switch__track"));
    row.append(sw, el("span", "api-cap__title mcp-fn", fnLabel(tool.name)));
    return row;
  }

  /** Ein Bereich: Kopf mit je einem Sammelschalter fuer Lesen / Aendern / Kritisch, darunter jede Funktion einzeln. */
  function areaBlock(area, allowed) {
    const tools = saved.tools.filter((tool) => tool.area === area);
    const block = el("details", "mcp-area");
    block.dataset.area = area;
    block.open = openAreas.has(area);
    block.addEventListener("toggle", () => { if (block.open) openAreas.add(area); else openAreas.delete(area); });
    const head = el("summary", "mcp-area__head");
    head.appendChild(el("span", "mcp-area__name", t("MCP_AREA_" + area.toUpperCase(), area)));
    const chips = el("span", "mcp-area__chips");
    const body = el("div", "mcp-area__body");
    KINDS.forEach(([kind, key, fallback]) => {
      const names = tools.filter((tool) => tool.level === kind).map((tool) => tool.name);
      const slot = el("span", "mcp-area__slot");
      chips.appendChild(slot);
      if (!names.length) return;
      const on = names.filter((name) => allowed.has(name)).length;
      const chip = el("button", "mcp-chip mcp-chip--" + kind + (on === names.length ? " mcp-chip--on" : on ? " mcp-chip--part" : ""), t(key, fallback) + (names.length > 1 ? " " + on + "/" + names.length : ""));
      chip.type = "button";
      chip.dataset.area = area;
      chip.dataset.kind = kind;
      chip.setAttribute("aria-pressed", on === names.length ? "true" : on ? "mixed" : "false");
      chip.addEventListener("click", (event) => { event.preventDefault(); event.stopPropagation(); switchMany(names, on !== names.length); });
      slot.appendChild(chip);
      const column = el("div", "mcp-area__col");
      column.appendChild(el("div", "api-caps__title" + (kind === "critical" ? " mcp-area__critical" : ""), t(key, fallback)));
      tools.filter((tool) => tool.level === kind).forEach((tool) => column.appendChild(switchRow(tool, allowed)));
      body.appendChild(column);
    });
    head.appendChild(chips);
    block.append(head, body);
    return block;
  }

  function permsSection() {
    const box = section(t("MCP_PERMS", "Permissions"));
    const allowed = allowedOf(draft.level, draft.custom);
    const bar = el("div", "api-presets");
    LEVELS.forEach(([level, key, fallback]) => {
      const b = button(t(key, fallback), "api-preset" + (draft.level === level ? " api-preset--on" : ""), () => { draft.level = level; draft.custom = new Set(); render(); });
      b.dataset.level = level;
      bar.appendChild(b);
    });
    const none = button(t("MCP_LEVEL_NONE", "All off"), "api-preset", () => switchMany(saved.tools.map((tool) => tool.name), false));
    none.dataset.level = "none";
    bar.appendChild(none);
    if (draft.level === "custom") bar.appendChild(el("span", "mcp-custom", t("MCP_LEVEL_CUSTOM", "Custom")));
    rows.perms = bar;
    box.appendChild(bar);
    const count = t("MCP_COUNT", "{n} of {total} switches on").replace("{n}", String(allowed.size)).replace("{total}", String(saved.tools.length));
    box.appendChild(el("p", "settings-field-hint settings-keep mcp-count", count));
    box.appendChild(el("p", "settings-field-hint", t("MCP_PERMS_HINT", "The buttons above only fill in the switches; every one can be changed. Open a category to see its functions. Passwords, remote access, API tokens and this page can never be changed by the AI.")));
    const list = el("div", "mcp-areas settings-keep");
    saved.areas.forEach((area) => list.appendChild(areaBlock(area, allowed)));
    box.appendChild(list);
    return box;
  }

  let paintedLog = "";                                   // was im Verlauf steht: nur neu zeichnen, wenn sich etwas getan hat (sonst springt die Bildlaufleiste)

  const logWhen = (s) => {
    const d = new Date(s * 1000);
    const time = d.toLocaleTimeString();
    return d.toDateString() === new Date().toDateString() ? time : d.toLocaleDateString(undefined, { day: "2-digit", month: "2-digit" }) + " " + time;
  };

  function logRow(entry) {
    const row = el("div", "mcp-log" + (entry.ok ? "" : " mcp-log--failed") + (entry.level === "read" ? " mcp-log--read" : ""));
    const name = el("span", "mcp-log__name", (entry.area ? t("MCP_AREA_" + entry.area.toUpperCase(), entry.area) + ": " : "") + fnLabel(entry.name));
    const detail = [entry.error, entry.detail].filter(Boolean).join(" — ");
    row.title = detail;
    row.append(el("span", "mcp-log__time", logWhen(entry.time)), name, el("span", "mcp-log__state", entry.ok ? "✓" : "✕"));
    if (detail) row.appendChild(el("span", "mcp-log__detail", detail));
    return row;
  }

  function paintActivity(force) {
    const host = document.getElementById("settings-mcp-activity");
    if (!host || !saved) return;
    const stamp = [saved.log_total, saved.log.length ? saved.log[0].id : 0, saved.last_seen].join("|");
    if (!force && stamp === paintedLog && host.childElementCount) return;
    paintedLog = stamp;
    const scrolled = host.scrollTop;
    host.textContent = "";
    host.appendChild(el("p", "settings-field-hint settings-keep", saved.last_seen
      ? t("MCP_LAST_SEEN", "Last used: {time}").replace("{time}", new Date(saved.last_seen * 1000).toLocaleString()) + (saved.client ? " · " + saved.client : "")
      : t("MCP_NEVER", "No program has connected yet.")));
    saved.log.forEach((entry) => host.appendChild(logRow(entry)));
    host.scrollTop = scrolled;
  }

  function activitySection() {
    const box = section(t("MCP_ACTIVITY", "What the AI did"));
    if (saved.enabled) box.querySelector(".settings-section__head").appendChild(button(t("MCP_DISCONNECT", "Disconnect now"), "api-danger mcp-disconnect", () => now("/api/mcp/apply", { enabled: false })));
    const list = el("div", "mcp-activity");
    list.id = "settings-mcp-activity";
    box.appendChild(list);
    return box;
  }

  function render() {
    const host = root();
    if (!host || !draft || !saved) return;
    host.textContent = "";
    Object.keys(rows).forEach((key) => delete rows[key]);
    host.append(mainSection(), networkSection(), connectSection(), templatesSection(), permsSection(), activitySection());
    paintActivity(true);
    if (window.OCSettings) window.OCSettings.bindMasters(host);
    touch();
  }

  /** Solange die Seite sichtbar ist: nur den Verlauf nachfuehren (nicht die Felder, in denen gerade getippt wird). */
  function watch() {
    clearInterval(timer);
    timer = setInterval(async () => {
      const host = root();
      if (!host || !host.offsetParent) { clearInterval(timer); return; }
      try {
        const data = await api("GET", "/api/mcp");
        if (saved) Object.assign(saved, { log: data.log, log_total: data.log_total, last_seen: data.last_seen, client: data.client });
        paintActivity();
      } catch (err) { /* naechster Versuch */ }
    }, 3000);
  }

  document.addEventListener("settings-category-shown", (e) => { if (e.detail && e.detail.category === "mcp") { refresh(); watch(); } });
  document.addEventListener("settings-opened", () => { draft = null; });
  document.addEventListener("settings-cancelled", () => { draft = null; if (root() && root().offsetParent) refresh(); });
  document.addEventListener("settings-saved", commit);
  const register = () => { if (window.OCSettings) window.OCSettings.register({ id: "mcp", category: "mcp", changes, reset }); else setTimeout(register, 50); };
  register();
})();
