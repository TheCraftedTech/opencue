# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer alles, womit OpenCue von aussen oder zeitgesteuert etwas ausloest: Tastenkuerzel, MIDI, Zeitplan, OSC und DMX-Eingang.

Gespeichert wird ueber dieselben Wege wie in den Dialogen (dieselbe Bereinigung, dieselben Meldungen an alle Geraete). set_* ergaenzt oder aendert, entfernt nie etwas;
Entfernen ist eine eigene, kritische Funktion. Befehle, die loeschen oder ueberschreiben, brauchen den Schalter delete_commands (common.command)."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, List, Tuple

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

# ------------------------------------------------------------------------------------------------------------------ Tastenkuerzel
# Standardtasten der eingebauten Kuerzel (= static/js/shortcuts.js) und was das Programm sonst fest belegt (= static/js/hotkeys.js)
BUILTIN_KEYS = {"new": "Ctrl+N", "open": "Ctrl+O", "save": "Ctrl+S", "save_as": "Ctrl+Shift+S", "exit": "Ctrl+Q", "help": "F1", "fullscreen": "F11", "scale_up": "Ctrl+=",
                "scale_down": "Ctrl+-", "scale_reset": "Ctrl+0", "cmd_window": "Ctrl+F", "edit_mode": "Ctrl+E", "undo": "Ctrl+Z", "redo": "Ctrl+Y", "language": "Ctrl+Shift+L",
                "file_manager": "Ctrl+M", "lock": "Ctrl+L", "reload_layout": "F5", "reload_ui": "Ctrl+F5"}
FIXED = ["Esc", "Left", "Right", "Ctrl+C", "Ctrl+X", "Ctrl+V"] + [f"Ctrl+{n}" for n in range(1, 10)] + [f"Ctrl+Num{n}" for n in range(1, 10)]
SYSTEM = ["Ctrl+A", "Ctrl+W", "Ctrl+T", "Ctrl+R", "Ctrl+P", "Ctrl+Tab", "Ctrl+Shift+T", "Ctrl+Shift+N", "Ctrl+Shift+I", "F12", "Alt+F4", "Alt+Tab", "Ctrl+Shift+Tab"]
MODIFIERS = {"ctrl": "Ctrl", "control": "Ctrl", "strg": "Ctrl", "alt": "Alt", "shift": "Shift", "umschalt": "Shift", "meta": "Meta", "win": "Meta"}
ORDER = ("Ctrl", "Alt", "Shift", "Meta")
NAMED = ["Space", "Enter", "Tab", "Backspace", "Delete", "Insert", "Home", "End", "PageUp", "PageDown", "Up", "Down", "Left", "Right", "Esc", "CapsLock", "ScrollLock", "NumLock",
         "PrintScreen", "NumAdd", "NumSub", "NumMul", "NumDiv", "NumDec", "NumEnter"]
ALIASES = {"return": "Enter", "del": "Delete", "escape": "Esc", "arrowup": "Up", "arrowdown": "Down", "arrowleft": "Left", "arrowright": "Right", "leertaste": "Space", "spacebar": "Space"}


def key_combo(value: Any) -> str:
    """ "strg + shift + h" -> "Ctrl+Shift+H" (Schreibweise wie in der Oberflaeche). ValueError bei Unbekanntem."""
    parts = [p.strip() for p in str(value or "").split("+") if p.strip()]
    mods, keys = set(), []
    for part in parts:
        low = part.lower()
        if low in MODIFIERS:
            mods.add(MODIFIERS[low])
            continue
        name = ALIASES.get(low) or next((n for n in NAMED if n.lower() == low), "")
        if not name:
            if len(part) == 1 and (part.isalnum() or part in "-=[]\\;',./`<"):
                name = part.upper()
            elif low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
                name = "F" + low[1:]
            elif low.startswith("num") and low[3:].isdigit() and len(low) == 4:
                name = "Num" + low[3:]
        if not name:
            raise ValueError(f"Unknown key '{part}'. Examples: H, 5, F5, Num1, Space, Up, Ctrl+Shift+H.")
        keys.append(name)
    if not keys:
        raise ValueError("A shortcut needs at least one key besides Ctrl / Alt / Shift.")
    return "+".join([m for m in ORDER if m in mods] + sorted(keys))


def _builtin_now() -> Dict[str, str]:
    from app.state_manager import state
    return {action: state.shortcut_overrides.get(action, keys) for action, keys in BUILTIN_KEYS.items()}


def _taken_by(combo: str, builtin: Dict[str, str]) -> str:
    for action, keys in builtin.items():
        if keys == combo:
            return f"the built-in action '{action}'"
    return "OpenCue" if combo in FIXED else "the browser or Windows" if combo in SYSTEM else ""


def _own() -> List[Dict[str, Any]]:
    from app.state_manager import state
    return [{k: e[k] for k in ("id", "keys", "command", "run", "enabled", "log") if k in e} | ({"keyboard": e["device_name"]} if e.get("device") else {}) for e in state.hotkeys]


async def _read_shortcuts(args: Dict[str, Any], ctx: ToolContext) -> Any:
    return {"ok": True, "own": _own(), "builtin": _builtin_now(), "not_available": FIXED + SYSTEM,
            "note": "run = true executes the command, false only writes it into the command line. Own shortcuts apply to every device with a keyboard."}


async def _set_shortcuts(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    wanted = common.items(args, "shortcuts")
    changes = common.decoded(args.get("builtin")) or {}
    if not wanted and not changes:
        return {"ok": False, "error": "Give 'shortcuts' and / or 'builtin'."}
    builtin = _builtin_now()
    overrides = dict(state.shortcut_overrides)
    if changes:
        if not isinstance(changes, dict) or any(a not in BUILTIN_KEYS for a in changes):
            return {"ok": False, "error": "'builtin' is {action: keys}. Actions: " + ", ".join(BUILTIN_KEYS)}
        for action, keys in changes.items():
            combo = key_combo(keys) if str(keys or "").strip() else ""                  # leer = abgeschaltet
            if combo:
                other = _taken_by(combo, {a: k for a, k in builtin.items() if a != action})
                if other:
                    return {"ok": False, "error": f"{combo} is used by {other}."}
                if any(e.get("keys") == combo for e in state.hotkeys):
                    return {"ok": False, "error": f"{combo} is one of the user's own shortcuts."}
            builtin[action] = overrides[action] = combo
    entries = [dict(e) for e in state.hotkeys]
    for item in wanted:
        entry = next((e for e in entries if item.get("id") and e["id"] == item["id"]), None)
        if item.get("id") and entry is None:
            return {"ok": False, "error": f"There is no shortcut with the id '{item['id']}'."}
        combo = key_combo(item["keys"]) if item.get("keys") else (entry or {}).get("keys", "")
        if not combo:
            return {"ok": False, "error": "Every new shortcut needs 'keys' and 'command'."}
        if entry is None:
            entry = next((e for e in entries if e.get("keys") == combo and not e.get("device")), None)          # gleiche Taste: den vorhandenen Eintrag aendern
        if entry is None:
            entry = {"keys": combo, "command": "", "enabled": True, "run": True, "log": True}
            entries.append(entry)
        taken = _taken_by(combo, builtin)
        if taken:
            return {"ok": False, "error": f"{combo} is used by {taken}. Choose another key."}
        entry["keys"] = combo
        if "command" in item:
            entry["command"] = common.command(item["command"], f"shortcut {combo}")
        for key in ("enabled", "run", "log"):
            if key in item:
                entry[key] = common.yes(item[key])
        if not entry["command"]:
            return {"ok": False, "error": f"{combo}: the command is missing."}
    if changes:
        await common.ui("set_shortcut_overrides", {"overrides": overrides})
    if wanted:
        await common.ui("set_hotkeys", {"hotkeys": entries})
    return {"ok": True, "own": _own(), "builtin": _builtin_now()}


async def _remove_shortcuts(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    ids = list(common.decoded(args.get("ids")) or [])
    for keys in common.decoded(args.get("keys")) or []:
        combo = key_combo(keys)
        found = [e["id"] for e in state.hotkeys if e.get("keys") == combo]
        if not found:
            return {"ok": False, "error": f"No own shortcut on {combo}."}
        ids += found
    await common.ui("set_hotkeys", {"hotkeys": common.without(state.hotkeys, ids, "shortcut")})
    return {"ok": True, "own": _own()}


# ------------------------------------------------------------------------------------------------------------------ MIDI
MIDI_OPTIONS = ("enabled", "output", "ignore", "clock", "mtc", "msc", "msc_device", "mtc_out", "mtc_fps", "clock_out")


async def _midi_learn(args: Dict[str, Any], ctx: ToolContext) -> Any:
    """Warten, bis am MIDI-Geraet etwas gedrueckt oder bewegt wird (wie "Lernen" im Fenster) - ausgeloest wird dabei nichts."""
    from app.midi_engine import midi
    seconds = max(3.0, min(40.0, float(args.get("seconds") or 20)))
    if not midi.refresh_ports().get("inputs"):
        return {"ok": False, "error": "No MIDI input device is connected."}
    heard: asyncio.Future = asyncio.get_running_loop().create_future()
    previous = midi.on_emit

    async def listen(kind: str, payload: Dict[str, Any]) -> None:
        if kind == "learned":
            if not heard.done():
                heard.set_result(payload)
        elif previous is not None:
            await previous(kind, payload)

    midi.on_emit = listen
    try:
        midi.set_learning(True)
        found = await asyncio.wait_for(heard, seconds)
    except asyncio.TimeoutError:
        return {"ok": False, "error": f"Nothing arrived within {seconds:g} s. Tell the user which key or fader to move, then call again."}
    finally:
        midi.on_emit = previous
        midi.set_learning(False)
    return {"ok": True, "heard": {k: found[k] for k in ("type", "number", "channel", "value", "device", "text")}, "next": "Use type / number / channel in set_midi."}


async def _read_midi(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.midi_engine import midi
    from app.state_manager import state
    status = midi.refresh_ports()
    return {"ok": True, "options": {k: state.midi.get(k) for k in MIDI_OPTIONS}, "bindings": state.midi.get("bindings", []), "available": status.get("available"),
            "inputs": status.get("inputs"), "outputs": status.get("outputs")}


async def _set_midi(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import midi_engine
    from app.state_manager import state
    new = common.items(args, "bindings")
    options = common.given(args, *MIDI_OPTIONS)
    if not new and not options:
        return {"ok": False, "error": "Give 'bindings' and / or options."}
    for item in new:
        for key in ("command", "command_off"):
            if key in item:
                item[key] = common.command(item[key], f"MIDI {key}")
        if not item.get("id"):
            if str(item.get("type", "")).lower() not in midi_engine.TYPES or not item.get("command"):
                return {"ok": False, "error": "A new binding needs 'type' (" + ", ".join(midi_engine.TYPES) + ") and 'command'."}
    config = dict(state.midi)
    config.update(options)
    config["bindings"] = common.upsert(state.midi.get("bindings", []), new, "MIDI binding")
    await common.ui("set_midi", {"midi": config})
    return await _read_midi({}, ctx)


async def _remove_midi_bindings(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    await common.ui("set_midi", {"midi": {**state.midi, "bindings": common.without(state.midi.get("bindings", []), args.get("ids"), "MIDI binding")}})
    return {"ok": True, "bindings": state.midi.get("bindings", [])}


# ------------------------------------------------------------------------------------------------------------------ Zeitplan
async def _read_schedule(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    return {"ok": True, "entries": state.schedule, "now": time.strftime("%Y-%m-%d %H:%M:%S"), "weekday": time.localtime().tm_wday,
            "note": "days: 0 = Monday ... 6 = Sunday, empty = every day. An entry with a date runs once. The schedule is part of the show and runs while OpenCue runs."}


async def _set_schedule(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import schedule, timeofday
    from app.state_manager import state
    new = common.items(args, "entries")
    if not new:
        return {"ok": False, "error": "Give 'entries'."}
    for item in new:
        if "time" in item and timeofday.clean_time(item["time"]) is None:
            return {"ok": False, "error": f"'{item['time']}' is not a time. Use HH:MM or HH:MM:SS."}
        if item.get("date") and not timeofday.clean_date(item["date"]):
            return {"ok": False, "error": f"'{item['date']}' is not a date. Use YYYY-MM-DD."}
        if "command" in item:
            item["command"] = common.command(item["command"], "schedule")
        if not item.get("id") and not (item.get("time") and item.get("command")):
            return {"ok": False, "error": "A new entry needs 'time' and 'command'."}
    merged = common.upsert(state.schedule, new, "schedule entry")
    if len(schedule.normalize(merged)) != len(merged):
        return {"ok": False, "error": "An entry is invalid."}
    await common.ui("set_schedule", {"schedule": merged})
    return await _read_schedule({}, ctx)


async def _remove_schedule(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    await common.ui("set_schedule", {"schedule": common.without(state.schedule, args.get("ids"), "schedule entry")})
    return await _read_schedule({}, ctx)


# ------------------------------------------------------------------------------------------------------------------ OSC
async def _read_osc(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import osc
    data = common.reply(await osc.get_osc(0))
    data["config"]["mappings"] = data["config"].pop("bindings", [])
    return {"ok": True, "config": data["config"], "status": data["status"], "builtin_addresses": data["builtin"], "last_messages": data.get("recent", [])[-10:]}


async def _apply_osc(config: Dict[str, Any]) -> None:
    from app import osc
    common.reply(await osc.set_osc(common.Request(config)))


async def _set_osc(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import osc
    options = common.given(args, "enabled", "port", "allow", "raw", "send", "builtin", "feedback")
    new = common.items(args, "mappings")
    if not options and not new:
        return {"ok": False, "error": "Give 'mappings' and / or options."}
    config = {**osc.osc.config}
    for key, value in options.items():
        config[key] = {**config.get(key, {}), **value} if isinstance(value, dict) else common.yes(value) if key in ("enabled", "raw") else value
    if config.get("raw") and not osc.osc.config.get("raw"):
        common.need("osc_any_command", "Allowing every command over the network (OSC has no password)")
    for item in new:
        if "command" in item:
            item["command"] = common.command(item["command"], "OSC mapping")
        if not item.get("id") and not (item.get("address") and item.get("command")):
            return {"ok": False, "error": "A new mapping needs 'address' (e.g. /light/go) and 'command'."}
    config["bindings"] = common.upsert(osc.osc.config.get("bindings", []), new, "OSC mapping")
    if len(osc.normalize(config)["bindings"]) != len(config["bindings"]):
        return {"ok": False, "error": "An OSC address is invalid. It starts with / and may contain * and ?."}
    await _apply_osc(config)
    return await _read_osc({}, ctx)


async def _remove_osc(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import osc
    await _apply_osc({**osc.osc.config, "bindings": common.without(osc.osc.config.get("bindings", []), args.get("ids"), "OSC mapping")})
    return await _read_osc({}, ctx)


# ------------------------------------------------------------------------------------------------------------------ DMX-Eingang
DMX_IN_OPTIONS = ("enabled", "artnet", "sacn", "announce", "bind", "timeout", "allow")


async def _read_dmx_input(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import dmx_in
    config = dmx_in.manager.config
    return {"ok": True, "options": {k: config.get(k) for k in DMX_IN_OPTIONS}, "routes": config.get("merge", []), "triggers": config.get("triggers", []),
            "status": dmx_in.manager.status()}


async def _apply_dmx_input(config: Dict[str, Any]) -> None:
    from app import dmx_in
    common.reply(await dmx_in.set_dmx_in(common.Request(config)))


async def _set_dmx_input(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import dmx_in
    options = common.given(args, *DMX_IN_OPTIONS)
    routes, triggers = common.items(args, "routes"), common.items(args, "triggers")
    if not options and not routes and not triggers:
        return {"ok": False, "error": "Give options, 'routes' and / or 'triggers'."}
    for item in triggers:
        for key in ("command", "command_off"):
            if key in item:
                item[key] = common.command(item[key], f"DMX trigger {key}")
        if not item.get("id") and not (item.get("channel") and item.get("command")):
            return {"ok": False, "error": "A new trigger needs 'universe', 'channel' and 'command'."}
    config = {**dmx_in.manager.config, **options}
    config["merge"] = common.upsert(dmx_in.manager.config.get("merge", []), routes, "route")
    config["triggers"] = common.upsert(dmx_in.manager.config.get("triggers", []), triggers, "trigger")
    await _apply_dmx_input(config)
    return await _read_dmx_input({}, ctx)


async def _remove_dmx_input(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import dmx_in
    merge, triggers = dmx_in.manager.config.get("merge", []), dmx_in.manager.config.get("triggers", [])
    ids = common.decoded(args.get("ids")) or []
    ids = {str(i) for i in (ids if isinstance(ids, list) else [ids])}
    unknown = ids - {str(e["id"]) for e in merge + triggers}
    if not ids or unknown:
        return {"ok": False, "error": "Give ids of routes or triggers" + (": unknown " + ", ".join(sorted(unknown)) if unknown else "") + "."}
    await _apply_dmx_input({**dmx_in.manager.config, "merge": [e for e in merge if str(e["id"]) not in ids], "triggers": [e for e in triggers if str(e["id"]) not in ids]})
    return await _read_dmx_input({}, ctx)


# ------------------------------------------------------------------------------------------------------------------ Beschreibung
def _list(description: str) -> Dict[str, Any]:
    return {"type": "array", "items": {"type": "object"}, "description": description}


def _ids(what: str) -> Dict[str, Any]:
    return {"type": "array", "items": {"type": "string"}, "description": f"Ids of the {what} (from the read function)."}


_BOOL, _TEXT, _INT, _OBJECT = {"type": "boolean"}, {"type": "string"}, {"type": "integer"}, {"type": "object"}

TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "read_shortcuts": (schema(), _read_shortcuts),
    "set_shortcuts": (schema({"shortcuts": _list('[{"keys": "Ctrl+Shift+B", "command": "Blackout Toggle", "run": true}]. The same keys or an "id" change the existing entry. '
                                                 '"run": false writes the command into the command line instead of running it.'),
                              "builtin": {"type": "object", "description": 'Move a built-in shortcut: {"save": "Ctrl+Alt+S"}, "" switches it off.'}}), _set_shortcuts),
    "remove_shortcuts": (schema({"ids": _ids("shortcuts"), "keys": {"type": "array", "items": {"type": "string"}, "description": "Or by key combination."}}), _remove_shortcuts),
    "read_midi": (schema(), _read_midi),
    "midi_learn": (schema({"seconds": {"type": "number", "description": "How long to wait, 3-40 (default 20). Tell the user BEFORE calling what to press."}}), _midi_learn),
    "set_midi": (schema({"bindings": _list('[{"type": "note|cc|pc|pitch|aftertouch|pressure|start|stop|continue", "number": 36, "channel": 0 (any), "mode": "trigger|toggle|hold|fader|relative|double|long", '
                                           '"command": "Cuelist Main Go", "command_off": "...", "min": 0, "max": 100, "invert": false, "feedback": "blackout|master|selection|cue_active|timecode_running|cuelist_fader", '
                                           '"device": "port name"}]. Faders put {value} into the command: "Master {value}". With "id" an existing entry changes. Read the midi guide first.'),
                         "enabled": _BOOL, "output": _TEXT, "clock": _BOOL, "mtc": _BOOL, "msc": _BOOL, "msc_device": _INT, "mtc_out": _BOOL, "mtc_fps": _INT, "clock_out": _BOOL,
                         "ignore": {"type": "array", "items": {"type": "string"}, "description": "Devices OpenCue must not open."}}), _set_midi),
    "remove_midi_bindings": (schema({"ids": _ids("bindings")}, ["ids"]), _remove_midi_bindings),
    "read_schedule": (schema(), _read_schedule),
    "set_schedule": (schema({"entries": _list('[{"time": "19:00", "command": "Cuelist Main Go", "label": "Doors", "days": "Mon-Fri" or [4,5] (empty = every day), "date": "2026-12-24" (once), '
                                              '"enabled": true}]. With "id" an existing entry changes.')}, ["entries"]), _set_schedule),
    "remove_schedule_entries": (schema({"ids": _ids("entries")}, ["ids"]), _remove_schedule),
    "read_osc": (schema(), _read_osc),
    "set_osc": (schema({"enabled": {"type": "boolean", "description": "Receive OSC (UDP)."}, "port": _INT, "allow": {"type": "array", "items": {"type": "string"}, "description": "Allowed sender addresses, e.g. '192.168.1.'."},
                        "mappings": _list('[{"address": "/my/button", "command": "Cuelist Main Go", "mode": "press" or "always" (faders, "{value}" in the command), "min": 0, "max": 100}]'),
                        "send": {"type": "object", "description": '{"host": "...", "port": 9001}: target of OpenCue\'s own messages.'}, "builtin": {"type": "object", "description": '{"enabled", "prefix", "off": [names]}'},
                        "feedback": {"type": "object", "description": '{"enabled", "senders", "off": [names]}: report the state back.'},
                        "raw": {"type": "boolean", "description": "Allow every command through <prefix>/cmd (critical)."}}), _set_osc),
    "remove_osc_mappings": (schema({"ids": _ids("mappings")}, ["ids"]), _remove_osc),
    "read_dmx_input": (schema(), _read_dmx_input),
    "set_dmx_input": (schema({"enabled": _BOOL, "artnet": _BOOL, "sacn": _BOOL, "announce": _BOOL, "bind": _TEXT, "timeout": {"type": "number"}, "allow": {"type": "array", "items": {"type": "string"}},
                              "routes": _list('Merge an input universe into an output universe: [{"universe": 1, "target": 1, "mode": "htp" or "replace", "first": 1, "last": 512, "protocol": "any|artnet|sacn", "name": "..."}]'),
                              "triggers": _list('A DMX channel runs a command: [{"universe": 1, "channel": 5, "kind": "button" or "level" ("{value}" in the command), "threshold": 128, "command": "...", "command_off": "..."}]')}),
                      _set_dmx_input),
    "remove_dmx_input_entries": (schema({"ids": _ids("routes or triggers")}, ["ids"]), _remove_dmx_input),
}

TABLE = [
    ("read_schedule", "schedule", "read", "The schedule: commands that run by themselves at a time of day."),
    ("set_schedule", "schedule", "write", "Adds or changes schedule entries (for example: at 19:00 start a cue list)."),
    ("remove_schedule_entries", "schedule", "critical", "Removes schedule entries."),
    ("read_shortcuts", "keys", "read", "Own keyboard shortcuts (key -> command) and the built-in ones."),
    ("set_shortcuts", "keys", "write", "Puts a command on a key, or moves a built-in shortcut."),
    ("remove_shortcuts", "keys", "critical", "Removes own keyboard shortcuts."),
    ("read_midi", "midi", "read", "MIDI settings, bindings and the connected MIDI devices."),
    ("midi_learn", "midi", "write", "Waits until the user presses a key or moves a fader on the MIDI device and says what it was."),
    ("set_midi", "midi", "write", "Adds or changes MIDI bindings (pad, key or fader -> command) and MIDI settings."),
    ("remove_midi_bindings", "midi", "critical", "Removes MIDI bindings."),
    ("read_osc", "osc", "read", "OSC settings, own mappings, built-in addresses and the last messages."),
    ("set_osc", "osc", "write", "Switches OSC on and maps addresses to commands."),
    ("remove_osc_mappings", "osc", "critical", "Removes OSC mappings."),
    ("read_dmx_input", "dmxin", "read", "DMX input (Art-Net / sACN receiving): settings, routes, triggers and seen sources."),
    ("set_dmx_input", "dmxin", "write", "Configures the DMX input: merge into the output, or let a DMX channel run a command."),
    ("remove_dmx_input_entries", "dmxin", "critical", "Removes routes or triggers of the DMX input."),
]
