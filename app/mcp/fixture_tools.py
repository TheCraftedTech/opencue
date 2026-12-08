# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer Scheinwerfer-Typen: Kanalbelegung eines Typs lesen, eigene Typen aus einer Kanaltabelle bauen (wie der Editor "Eigener Scheinwerfer", app/fixture_editor.py)
und GDTF-Dateien von diesem Computer einbauen. Ein vorhandener Typ wird nur mit einem kritischen Schalter ersetzt (service._blocked)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Dict, Tuple

from app import fixture_editor, fixture_library, fixture_manager
from app.ai.tools.base import ToolContext, schema

MAX_GDTF_BYTES = 80 * 1024 * 1024


def _yes(value: Any) -> bool:
    return value is True or str(value).strip().lower() in ("true", "1", "yes")


def _json(value: Any) -> Any:
    if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _find_type(name: Any) -> Dict[str, Any]:
    text = str(name or "").strip().lower()
    types = fixture_manager.get_fixture_types()
    label = lambda t: f"{t.get('manufacturer', '')} {t.get('name', '')}".strip().lower()               # noqa: E731
    hits = [t for t in types if text in (str(t.get("id", "")).lower(), str(t.get("name", "")).lower(), label(t))] or [t for t in types if text and text in label(t)]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(f"'{name}' matches several types: " + ", ".join(str(t.get("id")) for t in hits[:8]) + ". Use the id.")
    raise ValueError(f"No fixture type '{name}'. list_fixture_types searches the library.")


async def _usage() -> Dict[str, int]:
    from app import server
    return server._fixture_usage()


async def _read_fixture_type(args: Dict[str, Any], ctx: ToolContext) -> Any:
    found = _find_type(args.get("type"))
    out: Dict[str, Any] = {"ok": True, "id": found.get("id"), "name": found.get("name"), "manufacturer": found.get("manufacturer"), "patched_in_show": (await _usage()).get(found.get("id"), 0)}
    try:
        path = fixture_library._path_for(str(found.get("id")))
    except fixture_library.LibraryError:
        out["modes"] = [{"name": m.get("name"), "dmx_channels": m.get("channel_count")} for m in found.get("modes", [])]
        out["note"] = "Built-in type: no channel table to read."
        return out
    spec = await asyncio.to_thread(fixture_editor.read_spec, path)
    out["own_type"] = spec is not None
    if spec is None:
        spec = await asyncio.to_thread(fixture_editor.derive_spec, path)
    wanted = str(args.get("mode") or "").strip().lower()
    modes = []
    for mode in spec.get("modes", []):
        if wanted and str(mode.get("name", "")).lower() != wanted:
            continue
        channels, address = [], 1
        for channel in mode.get("channels", []):
            bits = int(channel.get("bits", 8))
            row = {"channel": address, "attribute": channel.get("attribute")}
            if bits == 16:
                row["bits"] = 16
            if channel.get("label"):
                row["label"] = channel["label"]
            if channel.get("default"):
                row["default"] = channel["default"]
            if channel.get("ranges") and (wanted or len(spec["modes"]) == 1):
                row["ranges"] = [[r.get("from"), r.get("name")] for r in channel["ranges"]][:40]
            channels.append(row)
            address += bits // 8
        modes.append({"name": mode.get("name"), "dmx_channels": address - 1, "channels": channels})
    out["modes"] = modes
    if not wanted and len(spec.get("modes", [])) > 1:
        out["hint"] = "Give 'mode' for the named value ranges of its channels."
    return out


async def _create_fixture_type(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    raw = {k: args.get(k) for k in ("manufacturer", "name", "short_name", "description", "category", "weight") if args.get(k) not in (None, "")}
    modes = _json(args.get("modes"))
    channels = _json(args.get("channels"))
    if not modes and isinstance(channels, list):
        modes = [{"name": "Standard", "channels": channels}]
    raw["modes"] = modes
    try:
        spec = fixture_editor.clean(raw)
        new_id = fixture_library.install_id(spec["manufacturer"], spec["name"], "Eigen")
        target = fixture_library._paths.FIXTURES_DIR / f"{new_id}.gdtf"
        previous = target if target.exists() else None
        if previous is not None and not _yes(args.get("replace", False)):
            return {"ok": False, "error": f"A type '{spec['manufacturer']} {spec['name']}' of your own exists already. Use another name, or replace = true if the user wants it changed."}
        if previous is not None and await asyncio.to_thread(fixture_editor.read_spec, previous) is None:
            return {"ok": False, "error": "That type was not made with the editor and is not replaced. Use another name."}
        data = await asyncio.to_thread(fixture_editor.build_gdtf, spec, previous, None)
        result = await asyncio.to_thread(fixture_library.install_bytes, data, "", "Eigen", await _usage(), "replace")
    except fixture_editor.EditorError as exc:
        return {"ok": False, "error": exc.message}
    except fixture_library.LibraryError as exc:
        return {"ok": False, "error": str(getattr(exc, "message", exc))}
    await server._broadcast_library_changed()
    footprint = {m["name"]: sum(c["bits"] // 8 for c in m["channels"]) for m in spec["modes"]}
    return {"ok": True, "id": result["id"], "name": spec["name"], "manufacturer": spec["manufacturer"], "replaced": result.get("replaced", False), "dmx_channels_per_mode": footprint,
            "next": "Patch it with add_fixtures (type = the id)."}


async def _import_fixture_file(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    path = Path(str(args.get("path") or "").strip().strip('"'))
    if not path.is_absolute() or path.suffix.lower() != ".gdtf" or not path.is_file():
        return {"ok": False, "error": "Give the full path of a .gdtf file on the computer OpenCue runs on."}
    if path.stat().st_size > MAX_GDTF_BYTES:
        return {"ok": False, "error": "The file is too large."}
    try:
        data = await asyncio.to_thread(path.read_bytes)
        result = await asyncio.to_thread(fixture_library.install_bytes, data, path.name, "", await _usage(), "copy")              # nie etwas ueberschreiben
    except fixture_library.LibraryError as exc:
        return {"ok": False, "error": str(getattr(exc, "message", exc))}
    await server._broadcast_library_changed()
    return {"ok": True, "id": result["id"], "name": result.get("name"), "manufacturer": result.get("manufacturer"), "already_installed": result.get("identical", False),
            "next": "Look at its channels with read_fixture_type, patch it with add_fixtures."}


_ATTRIBUTES = ", ".join(item["name"] for item in fixture_editor.PALETTE)
_CHANNEL = ('{"attribute": "Dimmer", "bits": 8 | 16, "default": 0-255, "label": "...", "ranges": [{"from": 0, "name": "Off"}, {"from": 11, "name": "Fog"}] (the first starts at 0), '
            '"physical_from" / "physical_to": degrees for Pan, Tilt, Zoom}. Channels in DMX order; a 16 bit channel takes two addresses. Attributes: ' + _ATTRIBUTES)

TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "read_fixture_type": (schema({"type": {"type": "string", "description": "Id or name of an installed fixture type."}, "mode": {"type": "string", "description": "Only this mode, with value ranges."}}, ["type"]), _read_fixture_type),
    "create_fixture_type": (schema({
        "manufacturer": {"type": "string"}, "name": {"type": "string", "description": "Model name."},
        "category": {"type": "string", "description": " | ".join(fixture_editor.CATEGORIES)},
        "channels": {"type": "array", "items": {"type": "object"}, "description": "For a fixture with one mode. Each: " + _CHANNEL},
        "modes": {"type": "array", "items": {"type": "object"}, "description": 'Instead of channels, several modes: [{"name": "8ch", "channels": [...]}].'},
        "short_name": {"type": "string"}, "description": {"type": "string"}, "weight": {"type": "number", "description": "kg"},
        "replace": {"type": "boolean", "description": "Change an own type of the same name."}}, ["manufacturer", "name"]), _create_fixture_type),
    "import_fixture_file": (schema({"path": {"type": "string", "description": "Full path of a .gdtf file on this computer."}}, ["path"]), _import_fixture_file),
}

TABLE = [
    ("read_fixture_type", "library", "read", "Channel table of an installed fixture type: DMX order, attributes, value ranges."),
    ("create_fixture_type", "library", "write", "Builds an own fixture type from a channel table (for example from a manual) and installs it. Ask for the real DMX chart, do not guess channels."),
    ("import_fixture_file", "library", "write", "Installs a GDTF fixture file that ALREADY lies on this computer. For a link use download_file, for GDTF Share search_gdtf_share."),
]
