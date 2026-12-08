# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verwaltung des MCP-Servers fuer Einstellungen -> MCP-Server (/api/mcp). Wie bei der REST-API darf jedes angemeldete Geraet die Einstellungen aendern (Schutz durch die
Anmeldung der Konsole); die Datei fuer Claude Desktop oeffnet sich nur am Hauptrechner."""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.mcp import apps, bundle, catalog, config, prompts
from app.mcp.service import mcp_service

logger = logging.getLogger("opencue.mcp")
router = APIRouter()


class ApplyBody(BaseModel):
    enabled: Optional[bool] = None
    port: Optional[Any] = None
    level: Optional[str] = None
    custom: Optional[List[str]] = None
    network: Optional[bool] = None


class DeviceBody(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    level: Optional[str] = None
    remove: bool = False


def _code_command(url: str, key: str) -> str:
    return f'claude mcp add --scope user --transport http opencue {url} --header "Authorization: Bearer {key}"'


def _error(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


def snapshot() -> Dict[str, Any]:
    cfg = mcp_service.ensure_loaded()
    command = _code_command(mcp_service.url(), cfg["key"]) if cfg["key"] else ""
    lan = mcp_service.lan_urls()
    devices = [{"id": d["id"], "name": d["name"], "level": d["level"], "last_seen": mcp_service.seen_devices.get(d["id"], 0),
                "command": _code_command(lan[0], d["key"]) if lan else ""} for d in cfg["devices"]]
    log = mcp_service.log.newest(300)
    newest = log[0] if log else {}                  # nach einem Neustart: "zuletzt benutzt" aus dem gespeicherten Verlauf
    return {
        "enabled": cfg["enabled"], "port": cfg["port"], "level": cfg["level"], "custom": cfg["custom"], "default_port": config.DEFAULT_PORT,
        "running": mcp_service.listener is not None, "error": mcp_service.error, "url": mcp_service.url(), "command": command,
        "client": mcp_service.client or newest.get("client", ""), "last_seen": mcp_service.last_seen or newest.get("time", 0), "log": log, "log_total": len(mcp_service.log),
        "templates": list(prompts.PROMPTS), "areas": list(catalog.AREAS), "network": cfg["network"], "lan_urls": lan, "devices": devices, "device_levels": list(config.DEVICE_LEVELS),
        "tools": [{"name": e.name, "area": e.area, "level": e.level, **({"option": True} if e.option else {})} for e in catalog.entries().values()],
        "presets": {level: catalog.preset(level) for level in ("read", "write", "critical")},
    }


def _used_ports(request: Request) -> List[int]:
    from app.state_manager import state
    ports = [int(state.https_port)]
    server = request.scope.get("server")
    if server and server[1]:
        ports.append(int(server[1]))
    return ports


class AnswerBody(BaseModel):
    id: int
    button: Optional[str] = None


@router.post("/api/mcp/answer")
async def answer(body: AnswerBody, request: Request):
    """Antwort auf eine Frage der KI (Dialog 'ai-ask'): nur aus einem Fenster dieses Rechners."""
    from app import remote
    from app.mcp import signpost
    if not remote.is_local(request.client.host if request.client else None):
        return _error("Only on this computer.", 403)
    return {"ok": signpost.answer(body.id, body.button)}


@router.get("/api/mcp")
async def get_mcp(request: Request) -> Dict[str, Any]:
    from app import remote
    data = snapshot()
    if remote.is_local(request.client.host if request.client else None):           # Pfade (mit Benutzernamen) nur am Hauptrechner
        data["apps"] = await asyncio.to_thread(apps.detect)
    return data


@router.post("/api/mcp/apply")
async def apply(body: ApplyBody, request: Request):
    changes: Dict[str, Any] = {}
    if body.enabled is not None:
        changes["enabled"] = body.enabled
    if body.port is not None:
        try:
            changes["port"] = config.clean_port(body.port)
        except ValueError as exc:
            return _error(str(exc))
        if changes["port"] in _used_ports(request):
            return _error(f"Port {changes['port']} is already used by OpenCue itself.")
    if body.level is not None:
        if body.level not in config.LEVELS:
            return _error("Unknown preset.")
        changes["level"] = body.level
    if body.custom is not None:
        changes["custom"] = [name for name in catalog.entries() if name in set(body.custom)]
    if body.network is not None:
        changes["network"] = body.network
    mcp_service.update(changes)
    await mcp_service.sync()
    return snapshot()


@router.post("/api/mcp/key")
async def new_key() -> Dict[str, Any]:
    mcp_service.update({"key": config.new_key()})
    return snapshot()


@router.post("/api/mcp/device")
async def device(body: DeviceBody, request: Request):
    """Ein Geraet im Netzwerk anlegen (ohne id), aendern oder entfernen - wirkt sofort (ein entferntes Geraet kommt schon mit der naechsten Anfrage nicht mehr hinein)."""
    devices = [dict(d) for d in mcp_service.ensure_loaded()["devices"]]
    if body.level is not None and body.level not in config.DEVICE_LEVELS:
        return _error("Unknown permission.")
    if body.id is None:
        if len(devices) >= config.MAX_DEVICES:
            return _error(f"At most {config.MAX_DEVICES} devices.")
        try:
            devices.append(config.new_device(body.name, body.level))
        except ValueError as exc:
            return _error(str(exc))
    else:
        found = next((d for d in devices if d["id"] == body.id), None)
        if found is None:
            return _error("This device does not exist.", 404)
        if body.remove:
            devices.remove(found)
        else:
            found["level"] = body.level or found["level"]
            found["name"] = config.clean_device_name(body.name) or found["name"]
    mcp_service.update({"devices": devices})
    return snapshot()


def _open_file(path: str) -> str:
    """Mit dem zugeordneten Programm oeffnen ("opened"), sonst die Datei im Explorer zeigen ("folder")."""
    if apps.bundle_has_program():                                  # ohne Zuordnung kaeme nur der Windows-Dialog "App waehlen"
        try:
            os.startfile(path)                                    # noqa: S606 - eigene, gerade erzeugte Datei
            return "opened"
        except (OSError, AttributeError):
            pass
    subprocess.Popen(["explorer", "/select,", path])              # noqa: S603, S607
    return "folder"


@router.post("/api/mcp/claude-desktop")
async def claude_desktop(request: Request, device: str = ""):
    from app import remote
    if not remote.is_local(request.client.host if request.client else None):
        return _error("Only possible on the main computer.", 403)
    if not mcp_service.ensure_loaded()["enabled"]:
        return _error("Switch the MCP server on and save first.")
    other = None
    if device:                                     # Datei zum Mitnehmen auf ein anderes Geraet: nur zeigen, nicht hier installieren
        entry = next((d for d in mcp_service.ensure_loaded()["devices"] if d["id"] == device), None)
        lan = mcp_service.lan_urls()
        if entry is None or not lan:
            return _error("Add the device and switch on the network access first (then Save).")
        ip = next((u for u in lan if ".local:" not in u), lan[0])              # die Bruecke (Node) findet .local-Namen nicht auf jedem Rechner
        other = {"name": entry["name"], "url": ip, "key": entry["key"]}
    try:
        from app.state_manager import state
        path = await asyncio.to_thread(bundle.build, state.language, other)
        if other:
            await asyncio.to_thread(subprocess.Popen, ["explorer", "/select,", str(path)])
            how = "folder"
        else:
            how = await asyncio.to_thread(_open_file, str(path))
    except OSError as exc:
        logger.warning("[MCP] bundle for Claude Desktop: %s", exc)
        return _error(str(exc), 500)
    return {"ok": True, "path": str(path), "how": how}
