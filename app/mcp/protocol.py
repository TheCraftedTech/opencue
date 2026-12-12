# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Protokoll (JSON-RPC 2.0), die Teile "Funktionen" und "Vorlagen": initialize, ping, tools/list, tools/call, prompts/list, prompts/get. Ohne Sitzung und ohne Server-Push (eine Anfrage = eine Antwort)."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from app import paths
from app.mcp import catalog, prompts
from app.version import APP_VERSION

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")          # neueste zuerst
_titles: Dict[str, Dict[str, str]] = {}
_INTERNET = ("download_file", "search_gdtf_share", "install_gdtf_fixture")          # diese greifen ins Internet

INSTRUCTIONS = """OpenCue is a DMX lighting console for stage and event lighting. You help prepare a show on the user's computer. Changes act on the running show at once and real lamps may be connected.

How OpenCue works:
- Fixtures (lamps) are patched with a number, a type and a DMX address. Groups collect fixtures; a fixture is in AT MOST ONE group, so plan groups that do not overlap.
- The programmer panel selects fixtures as a list or as a free 2D map ('Layout'): read_fixture_map / arrange_fixture_map.
- set_fixtures changes the programmer: the lights change live. store_cue saves the programmer values as a cue.
- create_cue writes values straight into a cue without touching the live output - prefer it when you program several cues.
- Cues live in cue lists: FIRST create_cuelist (a new show may have none), then create the cues in it. They are played with control_cuelist (go / back). Cues track: a cue only needs to contain what changes.
- Trigger 'follow' starts a cue by itself, 'delay' seconds after the one before is finished; trigger 'go' waits for the user.
- Variables are reusable presets (colour, position ...). Effects are started on fixtures and can be part of a cue.
- The 3D stage is a model of the venue: read_stage, then add_stage_objects / place_fixtures, then look at it with stage_picture and correct it. aim_fixtures points moving heads at a spot. Mind the direction: the audience looks towards +Y (upstage), pan / tilt values depend on how a lamp is mounted - never guess them, aim and then check with stage_picture aim_lines = "all". Units: set_fixtures takes pan / tilt in degrees (0 = centre) or as "50%"; cues and read values are percent of the range (50 = centre).
- Files from the internet (3D models, pictures, music, videos, GDTF): ALWAYS hand the link to download_file, it stores them in OpenCue. Never download them with your own tools. If you do not see download_file, ask the user to switch it on.
- The user interface is made of panels in a layout: read_layout, list_panel_types, then arrange_panels / add_panels / change_panels. Panel changes stay unsaved until save_layout; undo_layout takes yours back. Look at the result with layout_picture (any layout, also one that is not shown).
- Music: add_media, then analyze_music for tempo, bars and sections; create the cues and put them on the global timecode with set_timeline_cues; a media_player panel plays the song along.
- A lamp that is not in the library: create_fixture_type from its DMX chart (ask the user for it) or import_fixture_file.
- Before you write commands or effect scripts, read the matching guide (list_guides, read_guide).
- Own effects: read_guide effect-studio, look at a similar script (read_effect_script), check_effect_script until it is right, save_effect_script, create_effect, apply_effect.
- Triggers: commands can run from the schedule, a keyboard shortcut, MIDI, OSC or a DMX channel (read_... first, then set_...). Settings and the DMX output have their own functions.
- A DJ console (Hercules DJ Console RMX) can play the desk: read_dj_controller and dj_controller_picture show what every part does, set_dj_controller / create_dj_mode change it. Tell the user which physical part you assigned.
- When the user has to do something themselves (passwords, cables, anything you may not change), show them the way with show_user_guide or open the window with open_dialog. Decisions the user has to make can be asked with ask_user.

Rules:
- Look first (show_overview, list_fixtures, list_cuelists) before you change anything. read_all_cues and check_show give the overview of a whole show; edit_cues changes many cues at once.
- Do not delete, load or start a new show unless the user clearly asked for it.
- Deleted files go to the trash for 7 days (list_trash, restore_from_trash). Only the user can empty the trash.
- Do not save the show unless the user asks. After changes say briefly what you changed; the user can undo with Ctrl+Z (panel changes: Ctrl+Z in edit mode), and OpenCue made a backup before your first change. Changes to the 3D stage are taken back with undo_stage.
- Read command_help before run_command. Use find_help for questions about the program.
- Only the functions you see are switched on. If something is missing, the user can allow it in OpenCue under Settings -> MCP server."""


def _error(request_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def titles(language: str) -> Dict[str, str]:
    """"Bereich: Funktion" in der Sprache von OpenCue - so stehen die Funktionen auch in Claude Desktop beisammen wie in den Einstellungen."""
    if language not in _titles:
        texts: Dict[str, str] = {}
        for code in ("en", language):
            try:
                texts.update(json.loads((paths.project_root() / "static" / "locales" / f"{code}.json").read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        _titles[language] = {e.name: f"{texts.get('MCP_AREA_' + e.area.upper(), e.area)}: {texts.get('MCP_FN_' + e.name.upper(), e.name)}" for e in catalog.entries().values()}
    return _titles[language]


def tool_list(names, language: str = "en") -> list:
    found = catalog.entries()
    labels = titles(language)
    out = []
    for name in names:
        entry = found[name]
        if entry.option:                                                    # Schalter ohne eigene Funktion
            continue
        out.append({"name": entry.name, "title": labels[name], "description": entry.description, "inputSchema": entry.parameters,
                    "annotations": {"title": labels[name], "readOnlyHint": entry.level == "read", "destructiveHint": entry.level == "critical", "openWorldHint": entry.name in _INTERNET}})
    return out


async def handle(message: Any, service) -> Optional[Dict[str, Any]]:
    """Eine Nachricht -> Antwort (None bei Benachrichtigungen und Antworten des Gegenueber)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid request")
    method, request_id = message.get("method"), message.get("id")
    if method is None or "id" not in message:                      # Benachrichtigung (notifications/initialized ...) oder Antwort
        return None
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    if method == "initialize":
        wanted = params.get("protocolVersion")
        service.note_client(params.get("clientInfo"))
        result = {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0], "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                  "serverInfo": {"name": "opencue", "title": "OpenCue", "version": APP_VERSION}, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        from app.state_manager import state
        result = {"tools": tool_list(service.allowed(), state.language)}
    elif method == "prompts/list":
        from app.state_manager import state
        result = {"prompts": prompts.listing(state.language)}
    elif method == "prompts/get":
        from app.state_manager import state
        found = prompts.get(str(params.get("name", "")), params.get("arguments") if isinstance(params.get("arguments"), dict) else {}, state.language)
        if found is None:
            return _error(request_id, -32602, "Unknown template.")
        result = found
    elif method == "tools/call":
        name = str(params.get("name", ""))
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        outcome = await service.call(name, arguments)
        failed = isinstance(outcome, dict) and outcome.get("ok") is False
        pictures = outcome.pop("_images", []) if isinstance(outcome, dict) else []          # Bilder gehen als eigene Bild-Bloecke mit, nicht als Text
        content = [{"type": "text", "text": json.dumps(outcome, ensure_ascii=False, default=str)}]
        content += [{"type": "image", "data": data, "mimeType": mime} for mime, data in pictures]
        result = {"content": content, "isError": failed}
    else:
        return _error(request_id, -32601, f"Method not found: {method}")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}
