# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer die Oberflaeche: Panels des Layouts am Hauptgeraet lesen, anlegen, verschieben, ausrichten, einstellen (auch Buttons / Fader / Schalter) und Layout-Dateien.

Es sind dieselben Wege wie beim Bedienen von Hand (state.add_panel / update_panel, "panels_changed"): die Aenderungen sind sofort zu sehen, liegen in der Panel-Rueckgaengig-Liste und
bleiben "ungespeichert", bis jemand das Layout speichert. Eine vorhandene Layout-Datei wird nur mit einem kritischen Schalter ueberschrieben (siehe service._blocked). Die Layouts anderer
Geraete (Remote) werden nicht angefasst."""
from __future__ import annotations

import copy
import json
import re
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from app import sim_shot
from app.ai.tools.base import ToolContext, schema
from app.panel_registry import PanelRegistry

UNITS = ("Positions and sizes are percent of the workspace (the area below the menu bar): x / width 0-100 from left to right, y / height 0-100 from top to bottom. "
         "x, y is the top left corner. The screen is usually landscape, so 1 % of the width is longer than 1 % of the height: a square on a 16:9 screen is e.g. width 9, height 16. "
         "A good layout fills the screen without overlaps and without gaps: neighbouring panels share an edge (x of the right one = x + width of the left one). arrange_panels does this arithmetic for you.")
MAX_HISTORY = 50
MIN_SIZE = {"command_line": (4, 3.5), "media_player": (3, 3), "stream": (3, 3)}          # wie PANEL_MIN_SIZE_BY_TYPE in app.js
COMPACT = ("button", "fader", "toggle", "executor", "divider", "textbox")
CONTROLS = ("button", "fader", "toggle")          # mit Befehlen, Quellen und Regeln
DECORATION = ("divider",)                         # darf ueber anderen Panels liegen
COLOR_FIELDS = {"background_color": "background_color", "text_color": "text_color", "border_color": "border_color", "header_color": "header_background_color", "accent_color": "accent_color"}
DEFAULT_COLORS = {"background_color": "#151517", "text_color": "#ededf0", "border_color": "#323237", "header_background_color": "#151517"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
# Befehle, die etwas wegwerfen: auf einem Button / Fader / Schalter nur mit einem kritischen Schalter (sonst waere das ein Umweg um die gesperrten Loesch-Funktionen).
from app.mcp.common import DESTRUCTIVE

ATTRS = ("dimmer", "pan", "tilt", "zoom", "focus", "strobe", "prism", "gobo", "color")
SIGNALS = ["blackout", "master", "sel.count", "cue.number", "cue.running", "tc.running", "tc.seconds", "panel", "audio.active", "audio.bpm"]
SIGNALS += ["audio." + a for a in ("level", "bass", "mid", "high", "kick", "snare", "hat", "beat")]
SIGNALS += [f"{scope}.{a}" for scope in ("sel", "fix") for a in ATTRS]
OWN_SIGNALS = ["own.value", "own.on", "own.pressed", "own.source"]
OPERATORS = ("on", "off", "gte", "lte", "between", "outside", "eq", "ne", "is", "isnot")


# ------------------------------------------------------------------------------------------------------------------ Einstellungen je Panel-Typ
def B(text: str) -> Tuple[str, Any, str]:
    return ("bool", None, text)


def I(lo: float, hi: float, text: str) -> Tuple[str, Any, str]:
    return ("number", (lo, hi), text)


def C(text: str) -> Tuple[str, Any, str]:
    return ("color", None, text)


def T(text: str) -> Tuple[str, Any, str]:
    return ("text", None, text)


def CE(text: str) -> Tuple[str, Any, str]:
    return ("color_or_empty", None, text)


def L(text: str) -> Tuple[str, Any, str]:
    return ("long_text", None, text)


def E(options: str, text: str) -> Tuple[str, Any, str]:
    return ("choice", tuple(options.split()), text)


def CMD(text: str) -> Tuple[str, Any, str]:
    return ("command", None, text)


_ACTION = {"action_mode": E("run write", "run = execute the command, write = only put it into the command line."), "write_append": B("With write: append instead of replace."),
           "log_to_history": B("Show the command in the command history.")}
_LINKED = {"source": ("signal", None, "The control mirrors this program state (fader moves with it, switch follows it). Empty = none. See 'signals'."),
           "source_fid": I(1, 100000, "Fixture number for a fix.* source."), "source_panel": ("panel", None, "Other control for source 'panel'."),
           "color_follow": E("sel.color fix.color none", "Take the colour of the selected fixtures / one fixture."), "color_follow_fid": I(1, 100000, "Fixture number for fix.color."),
           "color_target": E("bg text accent", "What gets the followed colour."),
           "rules": ("rules", None, 'Conditional looks and actions, see "rule_format".')}
SETTINGS: Dict[str, Dict[str, Tuple[str, Any, str]]] = {
    "button": {"label": T("Text on the button."), "command": CMD("Command line command run on press, e.g. 'Group Front At Full' (see command_help)."),
               "font_size": I(0.4, 5, "Text size (1 = normal)."), **_ACTION, **_LINKED},
    "fader": {"label": T("Caption."), "show_label": B("Show the caption."), "command": CMD("Command sent while moving; {value} is the fader value, e.g. 'Group Front At {value}' or 'Master {value}'."),
              "fader_min": I(-100000, 100000, "Value at the bottom (default 0)."), "fader_max": I(-100000, 100000, "Value at the top (default 100)."),
              "fader_value": I(-100000, 100000, "Position shown when the layout opens."), **_ACTION, **_LINKED},
    "toggle": {"label": T("Caption."), "label_on": T("Caption while on."), "label_off": T("Caption while off."), "show_label": B("Show the caption."),
               "command_on": CMD("Command when switched on."), "command_off": CMD("Command when switched off."), "look": E("switch_h switch_v lamp", "Horizontal switch, vertical switch or lamp (whole area lights up)."),
               "color_on": C("Colour while on."), "color_off": C("Colour while off."), "initial_state": E("off on", "State when opened (sends nothing)."),
               "listen_on": T("Switches itself on when this command is run anywhere."), "listen_off": T("Switches itself off when this command is run anywhere."),
               "font_size": I(0.4, 5, "Text size."), **_ACTION, **_LINKED},
    "divider": {"line_color": CE("Colour of the line, empty = grey."), "thickness": I(1, 40, "Thickness in pixels (default 2)."), "line_style": E("solid dashed dotted double", "Line style."),
                "orientation": E("auto horizontal vertical", "auto = follows the shape of the panel (wide = horizontal, tall = vertical)."), "label": T("Optional caption in the line, e.g. 'FRONT LIGHT'."),
                "label_align": E("center start end", "Where the caption sits."), "font_size": I(0.4, 5, "Size of the caption (default 0.85)."), "frame": B("Show the panel's background and border (default off: only the line).")},
    "textbox": {"text": L("The text; line breaks are kept."), "font_size": I(0.4, 12, "Text size (1 = normal, 2-4 = heading)."), "color": CE("Text colour, empty = the theme."),
                "align": E("left center right", "Horizontal position."), "valign": E("middle top bottom", "Vertical position."), "bold": B("Bold."),
                "frame": B("Show the panel's background and border (background_color, border_color), e.g. as a coloured card.")},
    "dmx_monitor": {"universe": I(1, 64, "DMX universe shown."), "highlight_color": C("Colour of channels with a value."), "color_mode": E("signal channel", "signal = one colour, channel = colour by channel function."),
                    "border_mode": E("uniform individual by_type", "How patched fixtures are framed."), "border_color": C("Frame colour with uniform.")},
    "programmer": {"view_mode": E("combined fixtures dimmer position color beam focus", "Which part the programmer shows."), "default_view_color": E("fader picker", "Colour page that opens first."),
                   "default_view_fixtures": E("list layout", "Fixture selection page that opens first: the list, or the free 2D map ('Layout', arrange it with arrange_fixture_map)."),
                   "default_view_position": E("coarse fine", "Position page."), "default_view_beam": E("shutter gobo prism", "Beam page."), "sel_color": C("Colour of selected fixtures."),
                   "sel_glow": B("Glow around selected fixtures."), "fader_color": C("Fader colour."), "dimmer_width_pct": I(0, 100, "Width of the dimmer area, 0 = automatic."),
                   "pan_width_pct": I(0, 100, "Width of the pan fader, 0 = automatic."), "tilt_width_pct": I(0, 100, "Width of the tilt fader, 0 = automatic."),
                   "show_hsv": B("HSV faders."), "show_cmy": B("CMY faders."), "show_rgb": B("RGB faders."), "show_picker": B("Colour picker.")},
    "cuelist": {"cuelist": ("cuelist", None, "Name of the cue list shown; empty = the active one."), "show_progress_bar": B("Fade progress bar."), "show_list_select": B("List selection.")},
    "executor": {"cuelist": ("cuelist", None, "Name of the cue list it plays; empty = the active one."), "show_fader": B("Fader."), "show_go": B("Go."), "show_pause": B("Pause."), "show_back": B("Back."),
                 "show_stop": B("Stop."), "size_go": E("small normal large", "Button size."), "size_pause": E("small normal large", ""), "size_back": E("small normal large", ""),
                 "size_stop": E("small normal large", ""), "show_title": B("Name of the cue list."), "compact": B("Narrow design."), "smart": B("Smart button behaviour."), "fader_color": ("color_or_empty", None, "Fader colour, empty = default.")},
    "command_line": {"text_color": C("Text."), "success_color": C("Successful commands."), "error_color": C("Failed commands.")},
    "timecode": {"show_goto": B("Jump field."), "show_speed": B("Speed control."), "show_step": B("Step buttons.")},
    "timeline": {"audio_on": B("Play the audio tracks."), "volume": I(0, 100, "Volume."), "snap_ms": I(0, 60000, "Snap in milliseconds."), "follow": B("Scroll with the playhead.")},
    "audio": {"show_settings": B("Show the settings.")},
    "media_player": {"media": ("media", None, "Name of a media file (list_media)."), "sync": E("timecode free", "Follow the global timecode or play freely."), "tc_start_ms": I(0, 360000000, "Timecode at which the media starts."), "muted": B("Muted."),
                     "volume": I(0, 100, "Volume."), "loop": B("Repeat."), "fit": E("contain cover", "How the picture fills the panel."), "show_tc": B("Show the timecode.")},
    "stream": {"source": ("stream", None, "Name of a stream source or camera (list_streams)."), "muted": B("Muted."), "fit": E("contain cover", "How the picture fills the panel."), "reconnect": B("Reconnect automatically."), "paused": B("Paused."), "quality": E("low medium high max", "Camera quality.")},
    "simple": {"show_groups": B("Group tiles."), "show_fixtures": B("Fixture tiles.")},
}
ABOUT = {
    "dmx_monitor": "Live DMX values of one universe as a grid.", "fixtures": "Patch list: all fixtures, select them here.", "programmer": "Faders for the selected fixtures: dimmer, position, colour, beam, focus.",
    "presets": "Stored presets / variables as tiles.", "fx_studio": "Editor for effect scripts.", "cuelist": "Cues of a cue list with Go / Back.",
    "executor": "Narrow strip with the fader and Go / Pause / Back / Stop of one cue list.", "command_line": "Text command line with history.", "command_numpad": "Number block for the command line.",
    "command_buttons": "Keyword keys for the command line.", "button": "One free button that runs a command.", "fader": "One free fader that sends a command with {value}.",
    "toggle": "One free on / off switch with a command each.", "sim3d": "3D view of the stage.", "simple": "Simple control surface (joystick, brightness, colour) to hand to somebody else.",
    "timecode": "The global timecode clock with transport.", "timeline": "Timecode cues on a time axis with audio.", "media_player": "Video / audio player.", "stream": "Live stream or camera.",
    "divider": "A line to separate the areas of a dashboard (colour, thickness, style, optional caption). It may lie across other panels.",
    "textbox": "A free text or heading for a dashboard.",
    "audio": "Audio analysis: spectrum, beat, tempo.", "assistant": "Chat with a local AI model.", "chat": "Chat between devices, notes and checklists.", "dj_controller": "The DJ console as a picture: shows what every part does and runs it with mouse or finger.",
}
RULE_FORMAT = ('rules = [{"match": "all"|"any", "conditions": [{"signal": <signal or own.value|own.on|own.pressed|own.source>, "op": on|off|gte|lte|between|outside|eq|ne|is|isnot, '
               '"a": 80, "b": 90, "hex": "#ff0000" (colour ops), "fid": 3 (fix.*), "panel": <panel> (signal panel)}], "bg": "#ff0000", "text": "#ffffff", "accent": "#00ff00", '
               '"label": "HOT {value}", "command": <once when it starts to match>, "command_leave": <once when it stops>, "set_state": "on"|"off" (switches only)}]. Later rules win.')


# ------------------------------------------------------------------------------------------------------------------ Hilfen
def _state():
    from app.state_manager import state
    return state


def _yes(value: Any) -> bool:
    return value is True or str(value).strip().lower() in ("true", "1", "yes")


def _json(value: Any) -> Any:
    """Manche Programme schicken Listen / Objekte als JSON-Text."""
    if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _items(value: Any) -> List[Any]:
    value = _json(value)
    return value if isinstance(value, list) else ([value] if value not in (None, "") else [])


def _short(panel_id: str) -> str:
    return panel_id[:8]


def _label_of(panel) -> str:
    return panel.title or str(panel.module_config.get("label") or panel.module_config.get("text") or "")


def _find(ref: Any):
    """Panel zu einer Angabe: Kennung (read_layout), Titel / Beschriftung, Typ oder 'typ#2' (von oben links gezaehlt)."""
    panels = _state().panels
    text = str(ref or "").strip()
    if not text:
        raise ValueError("Which panel? Give its id from read_layout.")
    hits = [p for p in panels if p.id == text or (len(text) >= 6 and p.id.startswith(text))]
    if not hits:
        hits = [p for p in panels if _label_of(p).lower() == text.lower()]
    if not hits:
        kind, _, number = text.lower().partition("#")
        same = sorted((p for p in panels if p.type == kind), key=lambda p: (round(p.y), round(p.x)))
        if number.isdigit() and 1 <= int(number) <= len(same):
            return same[int(number) - 1]
        hits = same
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(f"'{text}' matches {len(hits)} panels ({', '.join(_short(p.id) for p in hits)}). Use the id.")
    raise ValueError(f"No panel '{text}' in the layout. read_layout lists them.")


def _number(value: Any, name: str) -> float:
    try:
        return float(str(value).strip().rstrip("%").replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"'{name}' must be a number, not {value!r}.") from None


def _color(value: Any, name: str) -> str:
    text = str(value).strip()
    if not HEX.match(text):
        raise ValueError(f"'{name}' must be a colour like #ff8800, not {value!r}.")
    return text.lower()


def _command(value: Any, name: str, allow_destructive: bool) -> str:
    text = str(value or "").strip()
    if text and not allow_destructive and DESTRUCTIVE.search(text):
        raise ValueError(f"'{name}': a command that deletes or overwrites needs the switch 'delete_commands' (critical) under Settings -> MCP server.")
    return text


def _signal(value: Any, name: str, own: bool = False) -> str:
    text = str(value or "").strip()
    if text and text not in SIGNALS and not (own and text in OWN_SIGNALS):
        raise ValueError(f"'{name}': unknown signal '{text}'. Known: " + ", ".join((OWN_SIGNALS if own else []) + SIGNALS))
    return text


def _rules(value: Any, kind: str, allow_destructive: bool) -> List[Dict[str, Any]]:
    out = []
    for rule in _items(value):
        if not isinstance(rule, dict):
            raise ValueError("Each rule is an object. " + RULE_FORMAT)
        conditions = []
        for cond in _items(rule.get("conditions")):
            if not isinstance(cond, dict) or cond.get("op") not in OPERATORS:
                raise ValueError("Each condition needs 'signal' and 'op'. " + RULE_FORMAT)
            item = {"signal": _signal(cond.get("signal"), "signal", own=True), "op": cond["op"], "a": _number(cond.get("a", 0), "a"), "b": _number(cond.get("b", 0), "b")}
            if cond["op"] in ("is", "isnot"):
                item["hex"] = _color(cond.get("hex", "#ff0000"), "hex")
            if item["signal"].startswith("fix."):
                item["fid"] = int(_number(cond.get("fid", 1), "fid"))
            if item["signal"] == "panel":
                item["panel"] = _find(cond.get("panel")).id
            conditions.append(item)
        clean: Dict[str, Any] = {"match": "any" if rule.get("match") == "any" else "all", "conditions": conditions}
        for key in ("bg", "text", "accent"):
            clean[key] = _color(rule[key], key) if rule.get(key) else ""
        clean["label"] = str(rule.get("label") or "")
        clean["command"] = _command(rule.get("command"), "rule command", allow_destructive)
        clean["command_leave"] = _command(rule.get("command_leave"), "rule command_leave", allow_destructive)
        clean["set_state"] = rule.get("set_state") if kind == "toggle" and rule.get("set_state") in ("on", "off") else ""
        out.append(clean)
    return out


def _cuelist_id(name: Any) -> str:
    text = str(name or "").strip()
    if not text:
        return ""
    lists = _state().cuelists
    if text in lists:
        return text
    for list_id, cuelist in lists.items():
        if cuelist.name.lower() == text.lower():
            return list_id
    raise ValueError(f"No cue list '{text}'. Existing: " + ", ".join(c.name for c in lists.values()))


def _settings(kind: str, raw: Any, allow_destructive: bool) -> Dict[str, Any]:
    """Prueft die Einstellungen eines Panel-Typs und gibt sie so zurueck, wie sie im Panel stehen (module_config)."""
    raw = _json(raw)
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("'settings' is an object like {\"universe\": 2}.")
    known = SETTINGS.get(kind, {})
    out: Dict[str, Any] = {}
    for key, value in raw.items():
        if key not in known:
            raise ValueError(f"A {kind} panel has no setting '{key}'. " + (("Settings: " + ", ".join(known)) if known else "It has no settings."))
        form, extra, _ = known[key]
        if form == "bool":
            out[key] = _yes(value)
        elif form == "number":
            number = max(extra[0], min(extra[1], _number(value, key)))
            out[key] = int(number) if number == int(number) else number
        elif form == "color":
            out[key] = _color(value, key)
        elif form == "color_or_empty":
            out[key] = _color(value, key) if value else ""
        elif form == "long_text":
            out[key] = str(value if value is not None else "")[:2000]
        elif form == "choice":
            text = str(value).strip().lower()
            if text not in extra:
                raise ValueError(f"'{key}' must be one of: {', '.join(extra)}.")
            out[key] = "" if text == "none" else text
        elif form == "command":
            out[key] = _command(value, key, allow_destructive)
        elif form == "signal":
            out[key] = _signal(value, key)
        elif form == "panel":
            out[key] = _find(value).id if value else ""
        elif form == "rules":
            out[key] = _rules(value, kind, allow_destructive)
        elif form == "cuelist":
            out["cuelist_id"] = _cuelist_id(value)
        elif form == "stream":
            from app.mcp import net_tools
            out["source"] = net_tools.find_source(value)
        elif form == "media":
            from app.mcp import media_tools
            out["media_id"] = media_tools.use_media(value, ("audio", "video", "image")) if value else ""
        else:
            out[key] = str(value if value is not None else "")[:200]
    return out


def _destructive_allowed() -> bool:
    from app.mcp.service import mcp_service
    return "delete_commands" in mcp_service.allowed()


def _minimum(kind: str) -> Tuple[float, float]:
    return (1.0, 1.0) if kind in COMPACT else MIN_SIZE.get(kind, (3.0, 3.5))


def _geometry(kind: str, item: Dict[str, Any], x: float, y: float, w: float, h: float) -> Tuple[float, float, float, float]:
    """Neue Lage aus den Angaben; bleibt auf der Flaeche und nicht kleiner als die Oberflaeche zulaesst."""
    min_w, min_h = _minimum(kind)
    w = max(min_w, min(100.0, _number(item["width"], "width") if item.get("width") not in (None, "") else w))
    h = max(min_h, min(100.0, _number(item["height"], "height") if item.get("height") not in (None, "") else h))
    x = _number(item["x"], "x") if item.get("x") not in (None, "") else x
    y = _number(item["y"], "y") if item.get("y") not in (None, "") else y
    return (round(max(0.0, min(100.0 - w, x)), 4), round(max(0.0, min(100.0 - h, y)), 4), round(w, 4), round(h, 4))


def _appearance(item: Dict[str, Any]) -> Dict[str, Any]:
    fields: Dict[str, Any] = {}
    for key, field in COLOR_FIELDS.items():
        if item.get(key):
            fields[field] = _color(item[key], key)
            if key == "accent_color":
                fields["use_custom_accent"] = True
    if item.get("title") is not None:
        fields["title"] = str(item["title"])
    if item.get("header") is not None:
        fields["show_header"] = _yes(item["header"])
    if item.get("shadow") is not None:
        fields["drop_shadow"] = _yes(item["shadow"])
    if item.get("corners") not in (None, ""):
        if item["corners"] not in ("global", "round", "square"):
            raise ValueError("'corners' must be global, round or square.")
        fields["corner_style"] = item["corners"]
    if item.get("scale") not in (None, ""):
        fields["panel_scale"] = _number(item["scale"], "scale")
    return fields


# ------------------------------------------------------------------------------------------------------------------ Pruefen und beschreiben
def _row(panel) -> Dict[str, Any]:
    row: Dict[str, Any] = {"panel": _short(panel.id), "type": panel.type, "x": round(panel.x, 2), "y": round(panel.y, 2), "width": round(panel.width, 2), "height": round(panel.height, 2),
                           "layer": panel.z_index}
    if panel.title:
        row["title"] = panel.title
    if not panel.show_header:
        row["header"] = False
    for key, field in COLOR_FIELDS.items():
        value = str(getattr(panel, field)).lower()
        if (field == "accent_color" and panel.use_custom_accent) or (field != "accent_color" and value != DEFAULT_COLORS.get(field)):
            row[key] = value
    config = {k: v for k, v in panel.module_config.items() if k in SETTINGS.get(panel.type, {}) and v not in ("", [], None)}
    if panel.module_config.get("cuelist_id"):
        found = _state().cuelists.get(panel.module_config["cuelist_id"])
        config["cuelist"] = found.name if found else "(missing)"
    if panel.type == "stream" and str(config.get("source") or "") and not str(config["source"]).startswith("cam:"):
        from app import stream_sources
        config["source"] = next((s["name"] for s in stream_sources.public_list() if s["id"] == config["source"]), "(missing)")
    if panel.type == "media_player" and panel.module_config.get("media_id"):
        config["media"] = str((_state().media.get(panel.module_config["media_id"]) or {}).get("name") or "(missing)")
    if config:
        row["settings"] = config
    return row


def _problems() -> Tuple[List[str], float]:
    """Ueberlappungen und zu kleine Panels, dazu der freie Anteil der Flaeche."""
    panels = sorted(_state().panels, key=lambda p: (p.y, p.x))
    found: List[str] = []
    for i, a in enumerate(panels):
        min_w, min_h = _minimum(a.type)
        if a.width < min_w - 0.01 or a.height < min_h - 0.01:
            found.append(f"{a.type} {_short(a.id)} is smaller than usable ({min_w} x {min_h} %).")
        if a.x + a.width > 100.05 or a.y + a.height > 100.05:
            found.append(f"{a.type} {_short(a.id)} reaches out of the screen.")
        for b in panels[i + 1:]:
            w = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
            h = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
            if w > 0.15 and h > 0.15 and a.type not in DECORATION and b.type not in DECORATION:
                found.append(f"{a.type} {_short(a.id)} and {b.type} {_short(b.id)} overlap by {w:.1f} x {h:.1f} %.")
    free = sum(1 for gx in range(100) for gy in range(100) if not any(p.x <= gx + 0.5 <= p.x + p.width and p.y <= gy + 0.5 <= p.y + p.height for p in panels)) / 100.0
    return found[:15], round(free, 1)


def _result(extra: Dict[str, Any]) -> Dict[str, Any]:
    problems, free = _problems()
    return {"ok": True, **extra, "problems": problems or "none", "free_area_percent": free}


def _free_spot(w: float, h: float) -> Optional[Tuple[float, float]]:
    panels = _state().panels
    xs = sorted({0.0, *[p.x + p.width for p in panels], *[float(v) for v in range(0, 101, 2)]})
    ys = sorted({0.0, *[p.y + p.height for p in panels], *[float(v) for v in range(0, 101, 2)]})
    for y in ys:
        if y + h > 100.01:
            break
        for x in xs:
            if x + w > 100.01:
                break
            if not any(x < p.x + p.width - 0.01 and p.x < x + w - 0.01 and y < p.y + p.height - 0.01 and p.y < y + h - 0.01 for p in panels):
                return x, y
    return None


# ------------------------------------------------------------------------------------------------------------------ Aenderungen ausfuehren und zuruecknehmen
_history: List[Dict[str, Any]] = []          # {"layout": Datei, "before": Panels davor, "after": Panels danach}


def _stripped() -> List[Dict[str, Any]]:
    from app import server
    return server._strip_panels(_state().panels, positions=True)


def _layout_file() -> Optional[str]:
    from app import server
    return server._host_layout_filename()


async def _broadcast() -> None:
    from app import server
    await server.event_bus.broadcast({"type": "panels_changed", "payload": {"panels": _state().panels_as_dicts()}})


async def _edit(change) -> Any:
    """Fuehrt eine Aenderung an den Panels ganz oder gar nicht aus: bei einem Fehler bleibt alles wie vorher."""
    from app.state_manager import panels_from_dicts, undo_history
    state = _state()
    before, stripped = copy.deepcopy(state.panels_as_dicts()), _stripped()
    try:
        outcome = change()
    except Exception:
        state.panels = panels_from_dicts(before)
        state.save_app_config()
        raise
    if _stripped() != stripped:
        undo_history.record(before)
        _history.append({"layout": _layout_file(), "before": before, "after": _stripped()})
        del _history[:-MAX_HISTORY]
        await _broadcast()
    return outcome


async def _undo_layout(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import panels_from_dicts, undo_history
    if not _history:
        return {"ok": False, "error": "Nothing of yours to take back in the layout."}
    entry = _history[-1]
    if entry["layout"] != _layout_file() or entry["after"] != _stripped():
        _history.clear()
        return {"ok": False, "error": "The user has changed the layout (or loaded another one) since your change, so it cannot be taken back automatically. Change it by hand with change_panels."}
    _history.pop()
    state = _state()
    undo_history.record(copy.deepcopy(state.panels_as_dicts()))
    state.panels = panels_from_dicts(entry["before"])
    state.save_app_config()
    await _broadcast()
    return _result({"panels": len(state.panels)})


# ------------------------------------------------------------------------------------------------------------------ Funktionen
async def _list_panel_types(args: Dict[str, Any], ctx: ToolContext) -> Any:
    wanted = str(args.get("type") or "").strip().lower()
    if wanted and not PanelRegistry.is_known(wanted):
        return {"ok": False, "error": "Unknown panel type. Known: " + ", ".join(ABOUT)}
    rows = []
    for info in PanelRegistry.get_all_info():
        kind = info["type"]
        if wanted and kind != wanted:
            continue
        row = {"type": kind, "what": ABOUT.get(kind, ""), "default_size": [info["default_width"], info["default_height"]], "minimum_size": list(_minimum(kind))}
        if kind in SETTINGS:
            if wanted:
                row["settings"] = {k: (f"{' | '.join(extra)}. " if form == "choice" else f"{form}. ") + text for k, (form, extra, text) in SETTINGS[kind].items()}
            else:
                row["settings"] = list(SETTINGS[kind])
        rows.append(row)
    out: Dict[str, Any] = {"ok": True, "types": rows}
    if wanted in CONTROLS:
        out.update({"signals": SIGNALS, "rule_format": RULE_FORMAT})
    if not wanted:
        out["hint"] = "Give 'type' for the meaning and allowed values of the settings."
    return out


async def _read_layout(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    status = server._layout_status_for(None)
    screen = await sim_shot.request("workspace", {}, timeout=6)
    if screen.get("ok"):
        width, height = int(screen.get("width") or 0), int(screen.get("height") or 0)
        screen = {"workspace_pixels": [width, height], "aspect_ratio": round(width / height, 2) if height else None}
    else:
        screen = {"note": "No window answered; assume a landscape screen of about 16:9."}
    panels = sorted(_state().panels, key=lambda p: (round(p.y), round(p.x)))
    return _result({"units": UNITS, "layout": status["name"], "unsaved_changes": status["dirty"], "screen": screen, "panels": [_row(p) for p in panels]})


def _match(panels, ref: str):
    wanted = ref.strip().lower()
    for pick in (lambda p: p.id.lower() == wanted or _short(p.id).lower() == wanted, lambda p: str(p.title or "").lower() == wanted, lambda p: p.type.lower() == wanted):
        found = next((p for p in panels if pick(p)), None)
        if found is not None:
            return found
    return None


async def _layout_picture(args: Dict[str, Any], ctx: ToolContext) -> Any:
    """Bild der ganzen Oberflaeche mit einem Layout - auch eines, das gerade nicht gezeigt wird (app/ui_shot.py)."""
    import base64
    from dataclasses import asdict
    from app import paths, server, ui_shot
    from app.state_manager import panels_from_dicts
    if str(args.get("name") or "").strip():
        found = await _file_of(args["name"])
        if found is None:
            return {"ok": False, "error": "No such layout. Saved: " + ", ".join(f["name"] for f in await _files())}
        data = json.loads((paths.LAYOUTS_DIR / found["filename"]).read_text(encoding="utf-8"))
        panels, label = panels_from_dicts(data.get("panels", [])), found["name"]
    else:
        panels, label = list(_state().panels), server._layout_status_for(None)["name"] or ""
    panel = None
    if args.get("panel"):
        panel = _match(panels, str(args["panel"]))
        if panel is None:
            return {"ok": False, "error": "No such panel in this layout: " + ", ".join(sorted({p.type for p in panels}))}
    screen = await sim_shot.request("workspace", {}, timeout=4)              # so gross wie das Fenster des Nutzers; ohne Fenster Full HD
    def side(key: str, seen: str, fallback: int) -> int:
        value = args.get(key) or (screen.get(seen) if screen.get("ok") else None) or fallback
        return int(min(3840, max(640, float(value))))
    width, height = side("width", "window_width", 1920), side("height", "window_height", 1080)
    settle = 7.0 if any(p.type.startswith("sim3d") for p in panels) else 2.5
    try:
        mime, image = await ui_shot.take([asdict(p) for p in panels], label, width, height, settle=settle, panel_id=panel.id if panel else "")
    except ui_shot.ShotError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "layout": label, "window": [width, height], "showing": f"panel {panel.type}" if panel else "whole window",
            "panels": [{"panel": _short(p.id), "type": p.type, "title": p.title} for p in panels],
            "note": "Drawn by a second, invisible view with the live data of the show; the user's screen did not change.",
            "_images": [(mime, base64.b64encode(image).decode("ascii"))]}


def _new_panel(item: Dict[str, Any], allow: bool):
    state = _state()
    kind = str(item.get("type") or "").strip().lower()
    info = PanelRegistry.get(kind)
    if info is None:
        raise ValueError(f"Unknown panel type '{kind}'. Known: " + ", ".join(ABOUT))
    settings = _settings(kind, item.get("settings"), allow)
    fields = _appearance(item)
    w = _number(item["width"], "width") if item.get("width") not in (None, "") else info.default_width
    h = _number(item["height"], "height") if item.get("height") not in (None, "") else info.default_height
    if item.get("x") in (None, "") or item.get("y") in (None, ""):
        spot = _free_spot(min(100.0, w), min(100.0, h))
        x, y = spot if spot else (max(0.0, 50 - w / 2), max(0.0, 50 - h / 2))
    else:
        x, y = 0.0, 0.0
    x, y, w, h = _geometry(kind, item, x, y, w, h)
    panel = state.add_panel(kind)
    state.update_panel(panel.id, x=x, y=y, width=w, height=h, module_config=settings, **fields)
    return panel


async def _add_panels(args: Dict[str, Any], ctx: ToolContext) -> Any:
    wanted = _items(args.get("panels"))
    if not wanted or not all(isinstance(i, dict) for i in wanted):
        return {"ok": False, "error": "'panels' is a list like [{\"type\": \"dmx_monitor\", \"x\": 0, \"y\": 0, \"width\": 50, \"height\": 60}]."}
    if len(_state().panels) + len(wanted) > 200:
        return {"ok": False, "error": "Too many panels (at most 200)."}
    allow = _destructive_allowed()
    made = await _edit(lambda: [_new_panel(item, allow) for item in wanted])
    return _result({"added": [_row(p) for p in made]})


async def _change_panels(args: Dict[str, Any], ctx: ToolContext) -> Any:
    changes = _items(args.get("changes"))
    if not changes or not all(isinstance(i, dict) for i in changes):
        return {"ok": False, "error": "'changes' is a list like [{\"panel\": \"<id>\", \"x\": 0, \"width\": 40, \"settings\": {...}}]."}
    allow = _destructive_allowed()

    def change():
        state = _state()
        done = []
        for item in changes:
            panel = _find(item.get("panel"))
            x, y, w, h = _geometry(panel.type, item, panel.x, panel.y, panel.width, panel.height)
            settings = _settings(panel.type, item.get("settings"), allow)
            fields = _appearance(item)
            if any(item.get(k) not in (None, "") for k in ("x", "y", "width", "height")):
                fields.update({"x": x, "y": y, "width": w, "height": h})
            if settings:
                fields["module_config"] = settings
            state.update_panel(panel.id, **fields)
            if item.get("default_colors") and _yes(item["default_colors"]):
                state.update_panel(panel.id, **DEFAULT_COLORS, use_custom_accent=False)
            if item.get("layer") == "front":
                state.bring_panel_to_front(panel.id)
            elif item.get("layer") == "back":
                state.send_panel_to_back(panel.id)
            done.append(panel)
        return done

    done = await _edit(change)
    return _result({"changed": [_row(p) for p in done]})


def _split(node: Any, area: Tuple[float, float, float, float], gap: float, placed: List[Tuple[Dict[str, Any], Tuple[float, float, float, float]]], depth: int = 0) -> None:
    """Teilt die Flaeche nach dem Baum auf: columns = nebeneinander, rows = untereinander, size = Anteil."""
    if not isinstance(node, dict) or depth > 6:
        raise ValueError("Each part is an object: {\"rows\": [...]}, {\"columns\": [...]}, {\"panel\": \"<id>\"}, {\"type\": \"<new panel>\"} or {\"empty\": true}, each optionally with \"size\".")
    direction = "columns" if "columns" in node else "rows" if "rows" in node else None
    if direction is None:
        if not _yes(node.get("empty", False)):
            if not node.get("panel") and not node.get("type"):
                raise ValueError("A part needs 'panel' (existing), 'type' (new), 'rows', 'columns' or 'empty'.")
            placed.append((node, area))
        return
    parts = _items(node[direction])
    sizes = [max(0.01, _number(p.get("size", 1) if isinstance(p, dict) else 1, "size")) for p in parts]
    if not parts:
        return
    x, y, w, h = area
    length = (w if direction == "columns" else h) - gap * (len(parts) - 1)
    offset = x if direction == "columns" else y
    used = 0.0
    for i, (part, size) in enumerate(zip(parts, sizes)):
        start = offset + gap * i + round(length * used / sum(sizes), 4)
        used += size
        end = offset + gap * i + round(length * used / sum(sizes), 4)
        _split(part, (start, y, end - start, h) if direction == "columns" else (x, start, w, end - start), gap, placed, depth + 1)


async def _arrange_panels(args: Dict[str, Any], ctx: ToolContext) -> Any:
    tree = _json(args.get("layout"))
    if not isinstance(tree, dict):
        return {"ok": False, "error": "'layout' is a tree, e.g. {\"rows\": [{\"size\": 2, \"columns\": [{\"panel\": \"a1b2c3d4\", \"size\": 3}, {\"type\": \"dmx_monitor\"}]}, {\"size\": 1, \"panel\": \"cuelist\"}]}."}
    area = _json(args.get("area")) or {}
    if not isinstance(area, dict):
        return {"ok": False, "error": "'area' is {x, y, width, height} in percent."}
    box = (_number(area.get("x", 0), "x"), _number(area.get("y", 0), "y"), _number(area.get("width", 100), "width"), _number(area.get("height", 100), "height"))
    gap = max(0.0, min(5.0, _number(args.get("gap", 0) or 0, "gap")))
    allow = _destructive_allowed()

    def change():
        state = _state()
        placed: List[Tuple[Dict[str, Any], Tuple[float, float, float, float]]] = []
        _split(tree, box, gap, placed)
        done, seen = [], set()
        for node, (x, y, w, h) in placed:
            geometry = {"x": x, "y": y, "width": w, "height": h}
            if node.get("panel"):
                panel = _find(node["panel"])
                if panel.id in seen:
                    raise ValueError(f"Panel {_short(panel.id)} is used twice in the arrangement.")
                min_w, min_h = _minimum(panel.type)
                if w < min_w - 0.01 or h < min_h - 0.01:
                    raise ValueError(f"Too little room for the {panel.type} panel: {w:.1f} x {h:.1f} %, it needs {min_w} x {min_h} %.")
                gx, gy, gw, gh = _geometry(panel.type, geometry, x, y, w, h)
                settings = _settings(panel.type, node.get("settings"), allow)
                state.update_panel(panel.id, x=gx, y=gy, width=gw, height=gh, **_appearance(node), **({"module_config": settings} if settings else {}))
            else:
                panel = _new_panel({**node, **geometry}, allow)
            seen.add(panel.id)
            done.append(panel)
        if not done:
            raise ValueError("The arrangement contains no panel.")
        return done, [p for p in state.panels if p.id not in seen]

    done, others = await _edit(change)
    return _result({"arranged": [_row(p) for p in done], "panels_not_part_of_it": [_row(p) for p in others]})


async def _remove_panels(args: Dict[str, Any], ctx: ToolContext) -> Any:
    refs = _items(args.get("panels"))
    everything = _yes(args.get("all", False))
    if not refs and not everything:
        return {"ok": False, "error": "Say which panels (ids), or all = true."}

    def change():
        state = _state()
        ids = [p.id for p in state.panels] if everything else [_find(r).id for r in refs]
        gone = [{"panel": _short(p.id), "type": p.type} for p in state.panels if p.id in ids]
        state.panels = [p for p in state.panels if p.id not in ids]
        state.save_app_config()
        return gone

    gone = await _edit(change)
    return _result({"removed": gone, "panels": len(_state().panels)})


# ------------------------------------------------------------------------------------------------------------------ Layout-Dateien
class _Request:
    """Die Layout-Funktionen des Servers erwarten eine Anfrage; die KI handelt wie das Hauptgeraet."""

    def __init__(self, body: Dict[str, Any]) -> None:
        self.state = SimpleNamespace(cid=None)
        self._body = body

    async def json(self) -> Dict[str, Any]:
        return self._body


async def _server_call(function_name: str, body: Dict[str, Any]) -> Dict[str, Any]:
    from app import server
    response = await getattr(server, function_name)(_Request(body))
    data = json.loads(response.body)
    if response.status_code >= 400:
        return {"ok": False, "error": str(data.get("error"))}
    return {"ok": True, **data}


async def _files() -> List[Dict[str, Any]]:
    from app import server
    return json.loads((await server.list_layouts()).body)


async def _list_layouts(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    status = server._layout_status_for(None)
    return {"ok": True, "current": status["name"], "unsaved_changes": status["dirty"], "saved_layouts": [{"name": f["name"], "favorite": f["is_favorite"]} for f in await _files()]}


async def _file_of(name: Any) -> Optional[Dict[str, Any]]:
    from app import server
    wanted = str(name or "").strip().lower()
    if not wanted:
        return None
    safe = server._safe_layout_filename(str(name).strip()).lower() + ".json"
    files = await _files()
    return (next((f for f in files if f["name"].lower() == wanted), None) or next((f for f in files if f["filename"].lower() in (wanted, safe)), None))


def _unsaved_block(args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    from app import server
    status = server._layout_status_for(None)
    unsaved = status["dirty"] or (not status["name"] and bool(_state().panels))
    if unsaved and not _yes(args.get("discard_changes", False)):
        return {"ok": False, "error": "The current layout has unsaved changes. Save it first (save_layout with a new name), or discard_changes = true if the user does not want them."}
    return None


async def _load_layout(args: Dict[str, Any], ctx: ToolContext) -> Any:
    found = await _file_of(args.get("name"))
    if found is None:
        return {"ok": False, "error": "No such layout. Saved: " + ", ".join(f["name"] for f in await _files())}
    blocked = _unsaved_block(args)
    if blocked:
        return blocked
    answer = await _server_call("load_layout", {"filename": found["filename"]})
    if not answer["ok"]:
        return answer
    _history.clear()
    return _result({"loaded": found["name"], "panels": [_row(p) for p in _state().panels]})


async def _new_layout(args: Dict[str, Any], ctx: ToolContext) -> Any:
    name = str(args.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Give the layout a name."}
    if await _file_of(name):
        return {"ok": False, "error": f"A layout '{name}' exists already. Choose another name or load it."}
    blocked = _unsaved_block(args)
    if blocked:
        return blocked
    answer = await _server_call("new_layout", {"name": name})
    if answer["ok"]:
        _history.clear()
    return answer


async def _save_layout(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    status = server._layout_status_for(None)
    name = str(args.get("name") or status["name"] or "").strip()
    if not name:
        return {"ok": False, "error": "Give the layout a name."}
    found = await _file_of(name)
    if found and not _yes(args.get("overwrite", False)):
        return {"ok": False, "error": f"The layout '{found['name']}' exists already. Save under a new name, or overwrite = true if the user wants it replaced."}
    answer = await _server_call("save_layout", {"name": found["name"] if found else name, "overwrite": True})
    if answer["ok"]:
        _history.clear()
        return {"ok": True, "saved_as": name}
    return answer


# ------------------------------------------------------------------------------------------------------------------ Katalog
_PANEL_PROPS = ('type (new panel), x, y, width, height (percent), title, header (false hides the title bar), background_color, text_color, border_color, header_color, accent_color (#rrggbb), '
                'shadow, corners (global|round|square), scale (0.5-2, size of the content), settings (object, see list_panel_types)')

TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "list_panel_types": (schema({"type": {"type": "string", "description": "One panel type: its settings in detail."}}), _list_panel_types),
    "read_layout": (schema(), _read_layout),
    "list_layouts": (schema(), _list_layouts),
    "layout_picture": (schema({"name": {"type": "string", "description": "A saved layout (list_layouts); left out: the one shown now, with unsaved changes."},
                               "panel": {"type": "string", "description": "Only this panel, twice as sharp (id, title or type) - for small details."},
                               "width": {"type": "integer", "description": "Window width in pixels (default: like the user's window)."}, "height": {"type": "integer"}}), _layout_picture),
    "add_panels": (schema({"panels": {"type": "array", "items": {"type": "object"}, "description": f"Each: {_PANEL_PROPS}. Without x / y the panel goes to a free spot."}}, ["panels"]), _add_panels),
    "change_panels": (schema({"changes": {"type": "array", "items": {"type": "object"},
                                          "description": f"Each: panel (id from read_layout, title or type#n), any of {_PANEL_PROPS.replace('type (new panel), ', '')}, layer (front|back), default_colors (true = back to the theme)."}},
                             ["changes"]), _change_panels),
    "arrange_panels": (schema({"layout": {"type": "object", "description": 'Tree: {"columns": [parts side by side]} or {"rows": [parts below each other]}. A part is again such a tree, or {"panel": "<id>"} (move an existing one), '
                                                                          '{"type": "<type>", "settings": {...}} (create), or {"empty": true}; "size" = share of the space (default 1).'},
                               "area": {"type": "object", "description": "Part of the screen to fill: {x, y, width, height}. Default: all of it."},
                               "gap": {"type": "number", "description": "Space between neighbours in percent (default 0)."}}, ["layout"]), _arrange_panels),
    "remove_panels": (schema({"panels": {"type": "array", "items": {"type": "string"}, "description": "Panel ids."}, "all": {"type": "boolean"}}), _remove_panels),
    "undo_layout": (schema(), _undo_layout),
    "load_layout": (schema({"name": {"type": "string"}, "discard_changes": {"type": "boolean", "description": "Drop unsaved changes of the current layout."}}, ["name"]), _load_layout),
    "new_layout": (schema({"name": {"type": "string"}, "discard_changes": {"type": "boolean"}}, ["name"]), _new_layout),
    "save_layout": (schema({"name": {"type": "string", "description": "New name; left out = the current layout (needs overwrite)."}, "overwrite": {"type": "boolean", "description": "Replace the saved layout of this name."}}), _save_layout),
}

TABLE = [
    ("list_panel_types", "layout", "read", "The kinds of panels the user interface has, their default size and settings."),
    ("read_layout", "layout", "read", "The panels of the current layout with position, size, colours and settings, the screen format, and overlaps. Read this before changing the layout."),
    ("list_layouts", "layout", "read", "Saved layouts and which one is shown."),
    ("layout_picture", "layout", "read", "Screenshot of the whole OpenCue window (menu bar, toolbar, every panel) with any layout, also one that is not shown; the user's screen stays as it is. Use it to check your layout work."),
    ("add_panels", "layout", "write", "Adds panels (also buttons, faders, switches with their commands, dividers and text fields for dashboards) to the current layout."),
    ("change_panels", "layout", "write", "Moves, resizes, colours and configures panels."),
    ("arrange_panels", "layout", "write", "Tiles panels neatly: describe rows and columns with shares, the percentages are computed for you."),
    ("undo_layout", "layout", "write", "Takes back your last change of the panels."),
    ("load_layout", "layout", "write", "Shows a saved layout."),
    ("new_layout", "layout", "write", "Creates an empty layout under a new name and shows it."),
    ("save_layout", "layout", "write", "Saves the current layout. Use a new name unless the user wants the existing one replaced."),
    ("remove_panels", "layout", "critical", "Removes panels from the current layout."),
]
