# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Die Datei fuer Claude Desktop (MCP Bundle, .mcpb): ein ZIP aus manifest.json, dem Logo, einem Starter und der Bruecke static/mcp/bridge.js. Sie wird auf diesem Rechner erzeugt
und kennt den Ort der mcp.json (Port und Schluessel liest die Bruecke von dort - in der Datei selbst steht kein Schluessel).

Selbst aktuell: der Starter laedt <Datenordner>/mcp/bridge.js, die OpenCue bei jedem Start erneuert (refresh_bridge). Die Funktionsliste kommt ohnehin aus dem laufenden OpenCue.
Nur Name, Logo, Beschreibung und die angezeigte Versionsnummer stehen fest in der installierten Erweiterung.

Fuer ein anderes Geraet im Netzwerk (remote = {name, url, key}) entsteht eine eigene Datei mit Adresse und dem Schluessel DIESES Geraets darin."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

from app import paths, show_safety
from app.mcp import config
from app.version import APP_LICENSE_ID, APP_VERSION, CREATOR_URL, SOURCE_URL, WEBSITE_URL


def _shipped(*parts: str) -> Path:
    return paths.project_root().joinpath("static", *parts)


def folder() -> Path:
    return paths.default_data_root() / "mcp"


def bridge_target() -> Path:
    return folder() / "bridge.js"


def publish_bridge() -> None:
    """Die aktuelle Bruecke dorthin legen, wo der Starter sie sucht (nur bei Aenderung schreiben)."""
    text = _shipped("mcp", "bridge.js").read_text(encoding="utf-8")
    target = bridge_target()
    if target.exists() and target.read_text(encoding="utf-8") == text:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    show_safety._atomic_write(target, text)


def refresh_bridge() -> None:
    """Beim Programmstart: nur wer schon einmal eingerichtet hat, bekommt die neue Bruecke."""
    if (folder() / "OpenCue.mcpb").exists() or bridge_target().exists():
        publish_bridge()


def _texts(language: str) -> dict:
    """Beschreibung in der Sprache von OpenCue, fehlende Texte auf Englisch."""
    found: dict = {}
    for code in ("en", language):
        try:
            data = json.loads(_shipped("locales", f"{code}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        found.update({k: v for k, v in data.items() if k.startswith("MCP_BUNDLE_")})
    return found


def manifest(language: str = "en", remote: dict = None) -> dict:
    texts = _texts(language)
    return {
        "manifest_version": "0.3",
        "name": "opencue",
        "display_name": "OpenCue",
        "version": APP_VERSION,
        "description": texts.get("MCP_BUNDLE_DESCRIPTION", "Program your OpenCue lighting show with Claude."),
        "long_description": texts.get("MCP_BUNDLE_LONG", "Connects Claude with OpenCue on this computer."),
        "author": {"name": "TheCraftedTech", "url": CREATOR_URL},
        "repository": {"type": "git", "url": SOURCE_URL},
        "homepage": WEBSITE_URL,
        "documentation": WEBSITE_URL,
        "support": SOURCE_URL + "/issues",
        "icon": "icon.png",
        "license": APP_LICENSE_ID,
        "keywords": ["lighting", "dmx", "show control", "stage", "opencue"],
        "tools_generated": True,
        "server": {"type": "node", "entry_point": "server/index.js",
                   "mcp_config": {"command": "node", "args": ["${__dirname}/server/index.js"],
                                  "env": {"OPENCUE_MCP_URL": remote["url"], "OPENCUE_MCP_KEY": remote["key"]} if remote
                                         else {"OPENCUE_MCP_CONFIG": str(config.path()), "OPENCUE_MCP_BRIDGE": str(bridge_target())}}},
        "compatibility": {"platforms": ["win32", "darwin", "linux"] if remote else ["win32"], "runtimes": {"node": ">=16.0.0"}},
    }


def build(language: str = "en", remote: dict = None) -> Path:
    folder().mkdir(parents=True, exist_ok=True)
    publish_bridge()
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in remote["name"]).strip() if remote else ""
    target = folder() / (f"OpenCue - {safe or 'device'}.mcpb" if remote else "OpenCue.mcpb")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest(language, remote), indent=2, ensure_ascii=False))
        archive.writestr("icon.png", _shipped("icons", "logo-512.png").read_bytes())
        archive.writestr("server/index.js", _shipped("mcp", "loader.js").read_text(encoding="utf-8"))
        archive.writestr("server/bridge.js", _shipped("mcp", "bridge.js").read_text(encoding="utf-8"))
    return target
