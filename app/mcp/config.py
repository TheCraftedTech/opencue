# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Einstellungen des MCP-Servers in <config>/mcp.json: {enabled, port, level, custom, key, network, devices, version}. level = eine Vorlage (read | write | critical) oder custom (custom = die eingeschalteten Namen).
network = auch aus dem lokalen Netzwerk erreichbar; devices = die Geraete dort, jedes mit eigenem Schluessel und eigenen Rechten (read | write | full = wie dieser PC).

Der Schluessel steht im Klartext darin: die Bruecke fuer Claude Desktop (static/mcp/bridge.js) liest die Datei selbst, damit niemand etwas abtippen muss. Die Datei liegt im
Benutzerprofil. Der Schluessel dieses PCs (key) gilt nur fuer Verbindungen von diesem Rechner, nie aus dem Netzwerk."""
from __future__ import annotations

import json
import logging
import secrets
from pathlib import Path
from typing import Any, Dict

from app import paths, show_safety

logger = logging.getLogger("opencue.mcp")

DEFAULT_PORT = 8765
LEVELS = ("read", "write", "critical", "custom")
VERSION = 2
DEFAULTS: Dict[str, Any] = {"enabled": False, "port": DEFAULT_PORT, "level": "read", "custom": [], "key": "", "network": False, "devices": [], "version": VERSION}
DEVICE_LEVELS = ("read", "write", "full")                      # full = alles, was auch dieser PC darf
MAX_DEVICES = 20
# Erste Fassung (2.5.0-beta): die Stufe hiess "high", und einige Funktionen gaben das Ueberschreiben gleich mit frei - jetzt sind das eigene Schalter
_FIRST_SWITCHES = {"delete_showfile": "overwrite_showfile", "delete_fixtures": "replace_fixture_type", "run_command": "delete_commands",
                   "remove_stage_objects": "overwrite_stage", "remove_panels": "overwrite_layout"}


def path() -> Path:
    return paths.APP_CONFIG_PATH.parent / "mcp.json"


def new_key() -> str:
    return "ocm_" + secrets.token_urlsafe(24)


def clean_device_name(value: Any) -> str:
    return " ".join(str(value or "").split())[:40]


def new_device(name: Any, level: Any = "read") -> Dict[str, str]:
    clean = clean_device_name(name)
    if not clean:
        raise ValueError("Give the device a name.")
    return {"id": secrets.token_hex(6), "name": clean, "key": new_key(), "level": level if level in DEVICE_LEVELS else "read"}


def clean_port(value: Any) -> int:
    """Port als Zahl 1024-65535; ValueError mit lesbarem Text."""
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("The port must be a number.") from None
    if not 1024 <= port <= 65535:
        raise ValueError("The port must be between 1024 and 65535.")
    return port


def load() -> Dict[str, Any]:
    data = dict(DEFAULTS)
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        raw = {}
    except (OSError, ValueError):
        logger.exception("[MCP] mcp.json unreadable, using the defaults (server off)")
        raw = {}
    if isinstance(raw, dict):
        data["enabled"] = raw.get("enabled") is True
        try:
            data["port"] = clean_port(raw.get("port", DEFAULT_PORT))
        except ValueError:
            pass
        level = "critical" if raw.get("level") == "high" else raw.get("level")
        if level in LEVELS:
            data["level"] = level
        if isinstance(raw.get("custom"), list):
            data["custom"] = [str(n) for n in raw["custom"]]
            if raw.get("version") != VERSION:
                data["custom"] += [switch for old, switch in _FIRST_SWITCHES.items() if old in data["custom"] and switch not in data["custom"]]
        data["key"] = str(raw.get("key") or "")
        data["network"] = raw.get("network") is True
        data["devices"] = [{"id": str(d["id"]), "name": clean_device_name(d.get("name")) or "Device", "key": str(d["key"]), "level": d.get("level") if d.get("level") in DEVICE_LEVELS else "read"}
                           for d in (raw.get("devices") if isinstance(raw.get("devices"), list) else []) if isinstance(d, dict) and d.get("id") and str(d.get("key") or "").startswith("ocm_")][:MAX_DEVICES]
    return data


def save(data: Dict[str, Any]) -> None:
    show_safety._atomic_write(path(), json.dumps({k: data[k] for k in DEFAULTS}, ensure_ascii=False, indent=2))
