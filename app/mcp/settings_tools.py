# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer die Einstellungen: DMX-Ausgabe, Standardwerte, Aussehen, Verhalten, Timecode- und Audio-Eingang, Netzwerk.

Nie ueber MCP: die Einstellungen des MCP-Servers selbst, Passwoerter, Fernzugriff und https, Anmeldung von Hardware-Geraeten, API-Tokens, Sperre und Bedienmodus, KI-Assistent,
Updates, Datenordner, Autostart, Firewall, die Sicherheitsfragen vor dem Loeschen und die automatischen Sicherungen (ONLY_USER)."""
from __future__ import annotations

import asyncio
import ipaddress
from typing import Any, Dict, Tuple

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

ONLY_USER = ["this MCP server (on / off, port, key, permissions)", "passwords", "remote access and https", "sign-in for hardware controllers", "API tokens", "console lock and operator mode",
             "AI assistant", "updates", "data folder", "autostart and firewall", "safety questions before deleting", "automatic backups"]
HIDDEN_DEFAULTS = "confirm_delete"                    # Sicherheitsfragen gehoeren dem Nutzer


def _cue_defaults() -> Dict[str, Any]:
    from app.state_manager import state
    return {k: v for k, v in state.console_defaults.items() if not k.startswith(HIDDEN_DEFAULTS)}


# ------------------------------------------------------------------------------------------------------------------ lesen
def _output() -> Dict[str, Any]:
    from app import artnet_discovery
    from app.dmx_engine import dmx_engine
    from app.state_manager import state
    return {"artnet_enabled": state.artnet_enabled, "artnet_target": state.artnet_ip, "artnet_bind_ip": state.artnet_bind_ip, "sacn_enabled": state.sacn_enabled,
            "usb_enabled": state.enttec_enabled, "usb_port": state.enttec_port, "usb_universe": state.enttec_universe, "default_universe": state.default_universe,
            "status": {"artnet": dmx_engine.get_artnet_status(), "usb": dmx_engine.get_enttec_status()}, "artnet_devices_found": artnet_discovery.registry.list()}


async def _read_dmx_output(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.dmx_engine import dmx_engine
    return {"ok": True, **_output(), "serial_ports": await asyncio.to_thread(dmx_engine.scan_enttec_ports),
            "note": "artnet_target 'auto' = OpenCue finds the devices itself. usb_port '' = automatic."}


def _devices() -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    try:
        from app import ltc_routes
        out["timecode_inputs"], out["timecode_outputs"] = ltc_routes._devices(), ltc_routes._outputs()
        from app.audio_engine import list_devices
        out["audio_inputs"] = list_devices()
    except Exception as exc:                                                  # noqa: BLE001 - ohne Audio-Bibliothek: nur ohne Geraeteliste
        out["devices_error"] = str(exc)
    return out


async def _read_settings(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.audio_engine import audio_engine
    from app.state_manager import state
    devices = await asyncio.to_thread(_devices)
    return {"ok": True,
            "appearance": {"language": state.language, "theme": state.theme_payload(), "theme_profiles": list(state.theme_profiles), "new_panel_style": state.panel_defaults},
            "behaviour": {"keep_screen_awake": state.keep_awake, "undo_includes_playback": state.undo_playback, "command_suggestions": state.cmd_suggestions},
            "cue_defaults": _cue_defaults(),
            "timecode_input": {"config": state.ltc_config, "inputs": devices.get("timecode_inputs"), "outputs": devices.get("timecode_outputs")},
            "audio": {"state": audio_engine.status(), "devices": devices.get("audio_inputs")},
            "network": {"server_port": state.server_port, "network_name_opencue_local": state.mdns_enabled, "remote_access_on": state.remote_enabled},
            "only_the_user_can_change": ONLY_USER,
            "see_also": "DMX output: read_dmx_output. MIDI, OSC, DMX input, shortcuts and schedule have their own functions."}


# ------------------------------------------------------------------------------------------------------------------ DMX-Ausgabe
def _ip(value: Any, name: str, words: Tuple[str, ...]) -> str:
    text = str(value).strip()
    if text.lower() in words:
        return "" if text.lower() == "" else text.lower()
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        raise ValueError(f"'{name}': '{value}' is not an IP address.") from None


async def _set_dmx_output(args: Dict[str, Any], ctx: ToolContext) -> Any:
    wanted = {k: args[k] for k in ("artnet_enabled", "artnet_target", "artnet_bind_ip", "sacn_enabled", "usb_enabled", "usb_port", "usb_universe", "default_universe") if args.get(k) is not None}
    if not wanted:
        return {"ok": False, "error": "Say what to change."}
    steps = []                                                              # erst alles pruefen, dann umstellen
    if "artnet_target" in wanted:
        steps.append(("set_artnet_ip", {"ip": _ip(wanted["artnet_target"], "artnet_target", ("auto",))}))
    if "artnet_bind_ip" in wanted:
        steps.append(("set_artnet_bind_ip", {"ip": _ip(wanted["artnet_bind_ip"], "artnet_bind_ip", ("",))}))
    for key in ("usb_universe", "default_universe"):
        if key in wanted and not 1 <= int(wanted[key]) <= 63999:
            return {"ok": False, "error": f"'{key}' must be a universe number from 1 on."}
    if "usb_port" in wanted:
        steps.append(("set_enttec_port", {"port": str(wanted["usb_port"]).strip()}))
    if "usb_universe" in wanted:
        steps.append(("set_enttec_universe", {"universe": int(wanted["usb_universe"])}))
    if "default_universe" in wanted:
        steps.append(("set_default_universe", {"universe": int(wanted["default_universe"])}))
    for key, message in (("artnet_enabled", "set_artnet_enabled"), ("sacn_enabled", "set_sacn_enabled"), ("usb_enabled", "set_enttec_enabled")):
        if key in wanted:
            steps.append((message, {"enabled": common.yes(wanted[key])}))
    for message, payload in steps:
        await common.ui(message, payload)
    return {"ok": True, **_output()}


# ------------------------------------------------------------------------------------------------------------------ Standardwerte, Aussehen, Verhalten
async def _set_cue_defaults(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import console_defaults
    changes = common.decoded(args.get("values")) or {}
    if not isinstance(changes, dict) or not changes:
        return {"ok": False, "error": "Give 'values', e.g. {\"cue_fade\": 2}."}
    unknown = [k for k in changes if k not in console_defaults.DEFAULTS or k.startswith(HIDDEN_DEFAULTS)]
    if unknown:
        return {"ok": False, "error": "Not a default value: " + ", ".join(unknown) + ". Possible: " + ", ".join(_cue_defaults())}
    common.reply(await console_defaults.api_set(common.Request(changes)))
    stored = _cue_defaults()
    refused = [k for k, v in changes.items() if str(stored.get(k)).lower() != str(v).lower() and not isinstance(v, (int, float))]
    return {"ok": True, "values": stored, **({"not_accepted": refused} if refused else {})}


async def _set_appearance(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import SUPPORTED_LANGUAGES, state
    done = []
    language = str(args.get("language") or "").strip().lower()
    if language:
        if language not in SUPPORTED_LANGUAGES:
            return {"ok": False, "error": "Languages: " + ", ".join(sorted(SUPPORTED_LANGUAGES))}
        await common.ui("set_language", {"language": language})
        done.append("language")
    profile = str(args.get("theme_profile") or "").strip()
    colors = common.decoded(args.get("theme")) or {}
    if profile:
        found = next((name for name in state.theme_profiles if name.lower() == profile.lower()), None)
        if found is None:
            return {"ok": False, "error": "Colour profiles: " + (", ".join(state.theme_profiles) or "none saved")}
        await common.ui("set_theme", {**state.theme_profiles[found], "name": found})
        done.append("theme")
    elif colors:
        current = state.theme_payload()
        current.pop("name", None)                 # geaenderte Farben sind nicht mehr die gespeicherte Darstellung
        if colors.get("base") and colors["base"] != current["base"]:
            current = {"base": colors["base"], "tokens": {}, "radius": current["radius"]}          # anderes Grundthema: dessen Farben
        current["tokens"] = {**current["tokens"], **(colors.get("tokens") or {})}
        if "radius" in colors:
            current["radius"] = colors["radius"]
        await common.ui("set_theme", current)
        done.append("theme")
    panels = common.decoded(args.get("new_panel_style")) or {}
    if panels:
        await common.ui("set_panel_defaults", panels)
        done.append("new_panel_style")
    if not done:
        return {"ok": False, "error": "Say what to change: language, theme_profile, theme or new_panel_style."}
    return {"ok": True, "changed": done, "language": state.language, "theme": state.theme_payload(), "new_panel_style": state.panel_defaults}


async def _set_behaviour(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    done = False
    for key, message in (("keep_screen_awake", "set_keep_awake"), ("undo_includes_playback", "set_undo_playback"), ("command_suggestions", "set_cmd_suggestions")):
        if args.get(key) is not None:
            await common.ui(message, {"enabled": common.yes(args[key])})
            done = True
    if not done:
        return {"ok": False, "error": "Say which switch to change."}
    return {"ok": True, "keep_screen_awake": state.keep_awake, "undo_includes_playback": state.undo_playback, "command_suggestions": state.cmd_suggestions}


# ------------------------------------------------------------------------------------------------------------------ Eingaenge: Timecode (LTC) und Audio
async def _set_timecode_input(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import ltc_routes
    from app.state_manager import state
    body = common.given(args, "enabled", "device", "channel", "out")
    if "enabled" in body:
        body["enabled"] = common.yes(body["enabled"])
    if not body:
        return {"ok": False, "error": "Say what to change: enabled, device, channel, out."}
    result = common.reply(await ltc_routes.set_ltc(common.Request(body)))
    return {"ok": True, "timecode_input": state.ltc_config, "running": result.get("running"), "locked_to_signal": result.get("locked"), "error_text": result.get("error") or None}


async def _set_audio_input(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import audio_routes
    settings = common.decoded(args.get("settings")) or {}
    running = args.get("running")
    device = args.get("device")
    if not settings and running is None and device in (None, ""):
        return {"ok": False, "error": "Give 'settings', 'running' and / or 'device'."}
    if settings:
        common.reply(await audio_routes.post_config(settings))
    if running is not None and not common.yes(running):
        common.reply(await audio_routes.post_stop())
    elif running is not None or device not in (None, ""):
        result = common.reply(await audio_routes.post_start({"device": str(device)} if device not in (None, "") else {}))
        if not result.get("ok"):
            return {"ok": False, "error": "The audio input could not be opened: " + str(result.get("error") or "unknown device")}
    from app.audio_engine import audio_engine
    return {"ok": True, "state": audio_engine.status()}


# ------------------------------------------------------------------------------------------------------------------ Netzwerk
async def _set_network(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.state_manager import state
    out: Dict[str, Any] = {"ok": True}
    if args.get("server_port") not in (None, ""):
        port = int(args["server_port"])
        from app.mcp.service import mcp_service
        if port == mcp_service.ensure_loaded()["port"]:
            return {"ok": False, "error": "That port is used by the MCP server."}
        await common.ui("set_server_port", {"port": port})
        if state.server_port != port:
            return {"ok": False, "error": "That port is not possible (1024-65535, not the https port)."}
        out["note"] = "The new port applies after OpenCue is restarted."
    if args.get("network_name") is not None:
        await common.ui("set_mdns", {"enabled": common.yes(args["network_name"])})
    if len(out) == 1 and args.get("network_name") is None:
        return {"ok": False, "error": "Give server_port and / or network_name."}
    return {**out, "server_port": state.server_port, "network_name_opencue_local": state.mdns_enabled}


# ------------------------------------------------------------------------------------------------------------------ Beschreibung
_BOOL, _TEXT, _INT = {"type": "boolean"}, {"type": "string"}, {"type": "integer"}

TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "read_dmx_output": (schema(), _read_dmx_output),
    "set_dmx_output": (schema({"artnet_enabled": _BOOL, "artnet_target": {"type": "string", "description": "'auto' or an IP address."}, "artnet_bind_ip": {"type": "string", "description": "Network adapter to send from, '' = automatic."},
                               "sacn_enabled": _BOOL, "usb_enabled": _BOOL, "usb_port": {"type": "string", "description": "e.g. COM3, '' = automatic."}, "usb_universe": _INT,
                               "default_universe": {"type": "integer", "description": "Universe for new fixtures."}}), _set_dmx_output),
    "read_settings": (schema(), _read_settings),
    "set_cue_defaults": (schema({"values": {"type": "object", "description": "Names and values as in read_settings.cue_defaults."}}, ["values"]), _set_cue_defaults),
    "set_appearance": (schema({"language": {"type": "string", "description": "en, de, fr, nl, it, es"}, "theme_profile": {"type": "string", "description": "Name of a saved colour profile."},
                               "theme": {"type": "object", "description": '{"base": "dark" | "light", "tokens": {name: "#rrggbb"}, "radius": 0-16}'},
                               "new_panel_style": {"type": "object", "description": '{"background_color", "text_color", "header_background_color", "shadow_enabled"} for panels created later.'}}), _set_appearance),
    "set_behaviour": (schema({"keep_screen_awake": _BOOL, "undo_includes_playback": {"type": "boolean", "description": "Ctrl+Z also takes Go / Back back."}, "command_suggestions": _BOOL}), _set_behaviour),
    "set_timecode_input": (schema({"enabled": {"type": "boolean", "description": "Follow LTC timecode from an audio input."}, "device": {"type": "string", "description": "From read_settings."},
                                   "channel": {"type": "string", "description": "left | right | mix"}, "out": {"type": "object", "description": "LTC output settings as in read_settings."}}), _set_timecode_input),
    "set_audio_input": (schema({"running": _BOOL, "device": {"type": "string", "description": "Id from read_settings.audio.devices, or 'demo'."},
                                "settings": {"type": "object", "description": "Names as in read_settings.audio.config (gain, sensitivity, mode ...)."}}), _set_audio_input),
    "set_network": (schema({"server_port": {"type": "integer", "description": "Port of the OpenCue user interface (after a restart)."}, "network_name": {"type": "boolean", "description": "Reachable as opencue.local."}}), _set_network),
}

TABLE = [
    ("read_dmx_output", "output", "read", "Where the DMX goes: Art-Net, sACN, USB, found devices and serial ports."),
    ("set_dmx_output", "output", "critical", "Changes the DMX output (Art-Net, sACN, USB adapter, universes). Connected lamps react at once; ask before you switch an output off."),
    ("read_settings", "settings", "read", "The settings of OpenCue and which of them only the user may change."),
    ("set_cue_defaults", "settings", "write", "Defaults for new cues, Clear Clear and the program start."),
    ("set_appearance", "settings", "write", "Language, colour theme and the style of new panels."),
    ("set_behaviour", "settings", "write", "Keep the screen awake, what Ctrl+Z includes, command suggestions."),
    ("set_timecode_input", "settings", "write", "LTC timecode from an audio input (and LTC output)."),
    ("set_audio_input", "settings", "write", "Audio analysis: input device, start / stop, sensitivity."),
    ("set_network", "settings", "critical", "Port of the user interface and the network name opencue.local."),
]
