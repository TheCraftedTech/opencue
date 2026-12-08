// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* Bruecke fuer Claude Desktop: liest JSON-RPC-Zeilen von stdin und reicht sie an den MCP-Server der laufenden Konsole weiter (http://127.0.0.1:<Port>/mcp).
 * Port und Schluessel stehen in OpenCues config/mcp.json (Pfad in OPENCUE_MCP_CONFIG) und werden bei jeder Anfrage neu gelesen. Laeuft OpenCue nicht, bleibt die
 * Verbindung trotzdem bestehen; sobald es laeuft (oder sich die Freigaben aendern), meldet die Bruecke eine neue Funktionsliste. Nur Node-Bordmittel.
 * Auf einem anderen Geraet im Netzwerk stehen Adresse und Schluessel in OPENCUE_MCP_URL / OPENCUE_MCP_KEY (Datei aus den Einstellungen -> MCP-Server -> Geraete). */
"use strict";
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const readline = require("readline");

const CONFIG = process.env.OPENCUE_MCP_CONFIG
  || path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "OpenCue", "config", "mcp.json");
const OFFLINE = "OpenCue is not reachable. Start OpenCue and switch on Settings -> MCP server.";
let toolsSeen = null;       // Funktionsliste, die Claude zuletzt bekommen hat (als Text)
let watching = null;
let pollId = 0;

const out = (message) => process.stdout.write(JSON.stringify(message) + "\n");
const log = (text) => process.stderr.write("[opencue] " + text + "\n");

function connection() {
  if (process.env.OPENCUE_MCP_URL) {                     // anderes Geraet im Netzwerk
    const url = new URL(process.env.OPENCUE_MCP_URL);
    return { host: url.hostname, port: Number(url.port || 80), key: process.env.OPENCUE_MCP_KEY || "" };
  }
  const data = JSON.parse(fs.readFileSync(CONFIG, "utf8"));
  if (!data.enabled || !data.key) throw new Error("switched off");
  return { host: "127.0.0.1", port: data.port, key: data.key };
}

function post(message) {
  return new Promise((resolve, reject) => {
    let target;
    try { target = connection(); } catch (err) { reject(err); return; }
    const body = Buffer.from(JSON.stringify(message), "utf8");
    const request = http.request({
      host: target.host, port: target.port, path: "/mcp", method: "POST", timeout: 90000,
      headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", "Content-Length": body.length, Authorization: "Bearer " + target.key },
    }, (response) => {
      const parts = [];
      response.on("data", (chunk) => parts.push(chunk));
      response.on("end", () => {
        if (response.statusCode === 202) { resolve(null); return; }
        if (response.statusCode !== 200) { reject(new Error("HTTP " + response.statusCode)); return; }
        try { resolve(JSON.parse(Buffer.concat(parts).toString("utf8"))); } catch (err) { reject(err); }
      });
    });
    request.on("timeout", () => request.destroy(new Error("timeout")));
    request.on("error", reject);
    request.end(body);
  });
}

/** Alle paar Sekunden: hat sich die Funktionsliste geaendert (OpenCue gestartet / beendet, Freigaben geaendert)? */
function watch() {
  if (watching) return;
  watching = setInterval(async () => {
    let now = "[]";
    try {
      const answer = await post({ jsonrpc: "2.0", id: "watch-" + (++pollId), method: "tools/list" });
      if (answer && answer.result) now = JSON.stringify(answer.result.tools);
    } catch (err) { /* nicht erreichbar: leere Liste */ }
    if (toolsSeen !== null && now !== toolsSeen) {
      toolsSeen = now;
      out({ jsonrpc: "2.0", method: "notifications/tools/list_changed" });
    }
  }, 4000);
}

async function handle(message) {
  const { method, id } = message;
  if (id === undefined || method === undefined) {          // Benachrichtigung
    if (method === "notifications/initialized") watch();
    try { await post(message); } catch (err) { /* nicht wichtig */ }
    return;
  }
  let answer = null;
  try {
    answer = await post(message);
  } catch (err) {
    log(method + ": " + err.message);
    if (method === "initialize") {
      answer = { jsonrpc: "2.0", id, result: { protocolVersion: (message.params && message.params.protocolVersion) || "2025-06-18", capabilities: { tools: {}, prompts: {} }, serverInfo: { name: "opencue", version: "0" }, instructions: OFFLINE } };
    } else if (method === "tools/list") {
      answer = { jsonrpc: "2.0", id, result: { tools: [] } };
    } else if (method === "prompts/list") {
      answer = { jsonrpc: "2.0", id, result: { prompts: [] } };
    } else if (method === "tools/call") {
      answer = { jsonrpc: "2.0", id, result: { content: [{ type: "text", text: OFFLINE }], isError: true } };
    } else if (method === "ping") {
      answer = { jsonrpc: "2.0", id, result: {} };
    } else {
      answer = { jsonrpc: "2.0", id, error: { code: -32000, message: OFFLINE } };
    }
  }
  if (!answer) return;
  if (method === "initialize" && answer.result) answer.result.capabilities = Object.assign({}, answer.result.capabilities, { tools: { listChanged: true } });
  if (method === "tools/list" && answer.result) toolsSeen = JSON.stringify(answer.result.tools);
  out(answer);
}

const input = readline.createInterface({ input: process.stdin, terminal: false });
let queue = Promise.resolve();
input.on("line", (line) => {
  if (!line.trim()) return;
  let message;
  try { message = JSON.parse(line); } catch (err) { out({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }); return; }
  queue = queue.then(() => handle(message)).catch((err) => log(err.message));          // der Reihe nach
});
input.on("close", () => { queue.then(() => { if (watching) clearInterval(watching); process.exitCode = 0; }); });
