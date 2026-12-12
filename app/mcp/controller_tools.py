# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer das DJ-Pult (app/controller_engine.py, app/controller_modes.py): Belegung und Aufbau lesen, das Pult als Bild, Befehle zuweisen, Modi anlegen.

Gespeichert wird ueber dieselben Wege wie im Dialog "DJ-Pult". set_dj_controller ergaenzt oder aendert, entfernt nie etwas; Entfernen und Loeschen sind eigene,
kritische Funktionen. Befehle, die loeschen oder ueberschreiben, brauchen den Schalter delete_commands (common.command)."""
from __future__ import annotations

import base64
from typing import Any, Dict, List, Tuple

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

# Wo ein Teil am Pult sitzt (Deck A = linke Haelfte, Deck B = rechte Haelfte, m = Mitte)
_WHERE_DECK = {
    "cue": "bottom row of big buttons, left (CUE)", "stop": "bottom row of big buttons, middle (stop)", "play": "bottom row of big buttons, right (play/pause)",
    "keypad1": "keypad, left column, top", "keypad2": "keypad, left column, middle", "keypad3": "keypad, left column, bottom",
    "keypad4": "keypad, right column, top", "keypad5": "keypad, right column, middle", "keypad6": "keypad, right column, bottom",
    "prev": "below the keypad, left (previous)", "next": "below the keypad, right (next)", "sync": "button above the jog wheel", "jog": "large jog wheel",
    "pitch": "upright slider at the outer edge", "pitchreset": "button above the pitch slider, left one", "beatlock": "button above the pitch slider, right one (has a lamp)",
    "high": "Treble knob (top of the EQ column)", "mid": "Medium knob (middle of the EQ column)", "bass": "Bass knob (bottom of the EQ column)", "gain": "Gain knob, top row",
    "killhigh": "Kill button next to Treble", "killmid": "Kill button next to Medium", "killbass": "Kill button next to Bass",
    "source": "Source button, top row", "cueselect": "Cue Select button below the Kill buttons", "load": "Load button next to the centre",
    "vol": "upright channel fader in the lower middle",
}
_WHERE_MIDDLE = {
    "volume": "middle upright fader (Vol. Main)", "crossfader": "horizontal crossfader, bottom middle", "scratch": "Scratch button, centre", "up": "arrow button up, centre",
    "down": "arrow button down, centre", "left": "arrow button left, centre", "right": "arrow button right, centre", "mic": "Mic On/Off button, top left",
    "balance": "Balance knob, top centre", "headmix": "Cue/Mix knob, top right",
}
BEHAVIOURS = ("trigger", "toggle", "hold", "double", "long")
_FIELDS = ("command", "command_off", "label", "min", "max", "invert", "pickup", "curve", "step", "hold_ms", "feedback", "log", "enabled")


def _where(key: str) -> str:
    side, name = key.split(".", 1)
    if side == "m":
        return "centre: " + _WHERE_MIDDLE.get(name, name)
    return ("left deck A: " if side == "a" else "right deck B: ") + _WHERE_DECK.get(name, name)


def _target(args: Dict[str, Any]) -> str:
    """Kennung des gemeinten Modus ('mode' leer = der aktive). ValueError bei Unbekanntem."""
    from app import controller_modes
    from app.state_manager import state
    wanted = str(args.get("mode") or "").strip()
    if not wanted:
        return state.controller_mode()
    found = controller_modes.resolve(wanted)
    if found is None:
        raise ValueError(f"There is no mode '{wanted}'. Modes: " + ", ".join(m["id"] for m in controller_modes.listing()) + ".")
    return found


def _controls(keys: Any) -> List[str]:
    from app.controllers import rmx
    value = common.decoded(keys)
    value = value if isinstance(value, list) else [value] if value else []
    unknown = [str(k) for k in value if str(k) not in rmx.BY_KEY]
    if not value or unknown:
        raise ValueError("Give control keys from read_dj_controller (e.g. 'a.play', 'm.volume')" + (": unknown " + ", ".join(unknown) if unknown else "") + ".")
    return [str(k) for k in value]


def _describe(key: str, binding: Dict[str, Any]) -> Dict[str, Any]:
    from app.controllers import rmx
    control = rmx.BY_KEY[key]
    out: Dict[str, Any] = {"control": key, "name": control.label, "kind": control.kind, "where": _where(key), "lamp": key in rmx.LAMPS}
    if binding:
        out["command"] = binding["command"]
        if binding.get("label"):
            out["label"] = binding["label"]                              # eigene Beschriftung
        if control.kind == rmx.BUTTON:
            out["behaviour"] = binding["mode"]
            if binding["command_off"]:
                out["command_off"] = binding["command_off"]
            if binding["feedback"]:
                out["feedback"] = binding["feedback"]
        elif control.kind == rmx.JOG:
            out["step"] = binding["step"]
        else:
            out.update({k: binding[k] for k in ("min", "max", "pickup", "invert", "curve")})
        if not binding["enabled"]:
            out["enabled"] = False
    return out


async def _read(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import controller_modes
    from app.controller_engine import controller
    from app.controllers import rmx
    from app.state_manager import state
    mode = _target(args)
    bindings = controller_modes.bindings(mode) or {}
    return {"ok": True, "device": rmx.NAME, "connected": controller.connected, "enabled": state.controller.get("enabled", True) is not False,
            "active_mode": state.controller_mode(), "shown_mode": mode, "modes": controller_modes.listing(),
            "controls": [_describe(c.key, bindings.get(c.key)) for c in rmx.CONTROLS],
            "how": "Commands are lines of the OpenCue command line (command_help). Knobs and faders put {value} into the command, their whole travel goes from min to max. "
                   "Jog wheels put {delta} (+n / -n). Buttons: trigger = on press; toggle = command / command_off in turn; hold = command while held, command_off on release; "
                   "double = double press; long = long press. 'DJ Program' / 'DJ Play' / 'DJ \"<mode>\"' / 'DJ Next' switch the mode. Only buttons with lamp=true take a feedback. "
                   "Look at dj_controller_picture to see where everything is."}


async def _picture(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import controller_modes, languages, ui_shot
    from app.controller_engine import controller
    from app.state_manager import state
    mode = _target(args)
    status = controller.status()
    entry = next(m for m in controller_modes.listing() if m["id"] == mode)
    name = languages.tr("CTL_MODE_" + mode.upper(), state.language) if entry["builtin"] else entry["name"]
    data = {"title": f"{status['device']} - {name}", "mode": mode, "modes": controller_modes.listing(), "bindings": controller_modes.bindings(mode) or {},
            "controls": status["controls"], "values": status["values"], "lit": status["lit"]}
    try:
        mime, picture = await ui_shot.take_dialog("window.OCController", "window.OCController.renderShot", data, 1600, 1130)
    except ui_shot.ShotError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "mode": mode, "note": "The labels describe each part (the user's own labels where set); read_dj_controller has the commands. Deck A is the left half, deck B the right half.",
            "_images": [(mime, base64.b64encode(picture).decode("ascii"))]}


async def _apply() -> None:
    from app import server
    await server.apply_controller()


async def _set(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import controller_engine, controller_modes
    from app.controllers import rmx
    from app.state_manager import state
    mode = _target(args)
    wanted = common.items(args, "assign")
    options = {}
    if args.get("enabled") is not None:
        options["enabled"] = common.yes(args["enabled"])
    if args.get("lamps_on_press") is not None:
        options["echo"] = common.yes(args["lamps_on_press"])
    activate = common.yes(args.get("activate"))
    if not wanted and not options and not activate:
        return {"ok": False, "error": "Give 'assign', 'activate', 'enabled' or 'lamps_on_press'."}
    bindings = controller_modes.bindings(mode) or {}
    changed = []
    for item in wanted:
        key = _controls(item.get("control"))[0]
        control = rmx.BY_KEY[key]
        entry = dict(bindings.get(key) or {})
        behaviour = item.get("behaviour")
        if behaviour is not None:
            if control.kind != rmx.BUTTON or behaviour not in BEHAVIOURS:
                return {"ok": False, "error": f"{key}: 'behaviour' is only for buttons, one of {', '.join(BEHAVIOURS)}."}
            entry["mode"] = behaviour
        for name in _FIELDS:
            if name in item:
                entry[name] = item[name]
        for name in ("command", "command_off"):
            if name in item:
                entry[name] = common.command(item[name], f"DJ console {key}")
        if not str(entry.get("command") or "").strip():
            return {"ok": False, "error": f"{key}: the command is missing (to empty a control use remove_dj_bindings)."}
        if entry.get("feedback") and (key not in rmx.LAMPS or entry["feedback"] not in controller_engine.FEEDBACKS):
            return {"ok": False, "error": f"{key}: feedback needs a button with a lamp; values: {', '.join(controller_engine.FEEDBACKS)}."}
        if control.kind == rmx.JOG and "{delta}" not in entry["command"]:
            return {"ok": False, "error": f"{key} is a jog wheel: the command needs {{delta}}, e.g. 'Pan {{delta}}'."}
        if control.kind in (rmx.KNOB, rmx.FADER):
            entry.setdefault("min", 0)
            entry.setdefault("max", 100)
        bindings[key] = entry
        changed.append(key)
    payload: Dict[str, Any] = dict(options, mode=mode)
    if changed:
        payload["bindings"] = bindings
    state.set_controller(payload)
    if activate:
        state.select_controller_mode(mode)
    await _apply()
    now = controller_modes.bindings(mode) or {}
    return {"ok": True, "mode": mode, "active_mode": state.controller_mode(), "changed": [_describe(k, now.get(k)) for k in changed]}


async def _create(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import controller_modes
    from app.state_manager import state
    source = _target({"mode": args.get("copy_of")})
    try:
        mode = controller_modes.create(args.get("name"), controller_modes.bindings(source) or {})
    except controller_modes.ModeError as exc:
        return {"ok": False, "error": exc.message}
    if common.yes(args.get("activate")):
        state.select_controller_mode(mode)
    await _apply()
    return {"ok": True, "mode": mode, "copy_of": source, "active_mode": state.controller_mode(), "next": "Change it with set_dj_controller and mode = this name."}


async def _remove(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import controller_modes
    from app.state_manager import state
    mode = _target(args)
    keys = _controls(args.get("controls"))
    bindings = controller_modes.bindings(mode) or {}
    removed = [k for k in keys if bindings.pop(k, None) is not None]
    if removed:
        state.set_controller({"mode": mode, "bindings": bindings})
        await _apply()
    return {"ok": True, "mode": mode, "removed": removed}


async def _delete(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import controller_modes
    from app.state_manager import state
    if not str(args.get("mode") or "").strip():
        return {"ok": False, "error": "Say which 'mode'."}
    mode = _target(args)
    result = controller_modes.action("delete", {"id": mode})
    if not result.get("ok"):
        return {"ok": False, "error": result.get("message")}
    await _apply()
    return {"ok": True, "mode": mode, "note": "Default mapping restored." if mode in controller_modes.BUILTIN else "Moved to the trash (7 days).",
            "active_mode": state.controller_mode()}


_MODE = {"type": "string", "description": "Mode: program, play or the name of an own mode. Left out: the active one."}
_KEYS = {"type": "array", "items": {"type": "string"}, "description": "Control keys, e.g. ['a.keypad1', 'm.up']."}

TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "read_dj_controller": (schema({"mode": _MODE}), _read),
    "dj_controller_picture": (schema({"mode": _MODE}), _picture),
    "set_dj_controller": (schema({"mode": _MODE,
                                  "assign": {"type": "array", "items": {"type": "object"},
                                             "description": '[{"control": "a.keypad1", "command": "Cuelist 3 Go", "behaviour": "trigger|toggle|hold|double|long" (buttons), '
                                                            '"command_off": "...", "min": 0, "max": 100, "pickup": true (faders), "step": 0.5 (jog), "invert": false, '
                                                            '"label": "own text shown on the picture (max 40, empty = automatic)", '
                                                            '"feedback": "blackout|selection|cue_active|timecode_running|list1_active|list2_active|...|toggle|mode"}]'},
                                  "activate": {"type": "boolean", "description": "Make this mode the active one."},
                                  "enabled": {"type": "boolean", "description": "The console as a whole on / off."},
                                  "lamps_on_press": {"type": "boolean"}}), _set),
    "create_dj_mode": (schema({"name": {"type": "string"}, "copy_of": {"type": "string", "description": "Mode to copy (default: the active one)."},
                               "activate": {"type": "boolean"}}, ["name"]), _create),
    "remove_dj_bindings": (schema({"controls": _KEYS, "mode": _MODE}, ["controls"]), _remove),
    "delete_dj_mode": (schema({"mode": {"type": "string", "description": "Own mode (goes to the trash) or program / play (back to the default mapping)."}}, ["mode"]), _delete),
}

TABLE = [
    ("read_dj_controller", "dj", "read", "The DJ console: every button, knob, fader and jog wheel with its place and its command, and the modes."),
    ("dj_controller_picture", "dj", "read", "Picture of the DJ console with a label of what each part does."),
    ("set_dj_controller", "dj", "write", "Puts commands on buttons, knobs, faders and jog wheels of the DJ console and selects the mode."),
    ("create_dj_mode", "dj", "write", "Creates an own mode of the DJ console (a copy of an existing one)."),
    ("remove_dj_bindings", "dj", "critical", "Removes commands from controls of the DJ console."),
    ("delete_dj_mode", "dj", "critical", "Deletes an own mode of the DJ console, or restores the default mapping of program / play."),
]
