// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* Starter in der OpenCue.mcpb: laedt die Bruecke, die OpenCue bei jedem Start in seinen Datenordner legt (OPENCUE_MCP_BRIDGE). So kommt eine neue Bruecke mit dem
 * naechsten OpenCue-Update an, ohne die Erweiterung neu zu installieren. Fehlt sie oder ist sie kaputt, laeuft die mitgepackte. */
"use strict";
const fs = require("fs");

const newest = process.env.OPENCUE_MCP_BRIDGE;
let loaded = false;
if (newest && fs.existsSync(newest)) {
  try {
    require(newest);
    loaded = true;
  } catch (err) {
    process.stderr.write("[opencue] " + newest + ": " + err.message + "\n");
  }
}
if (!loaded) require("./bridge.js");
