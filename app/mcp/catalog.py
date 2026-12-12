# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Die Funktionen, die der MCP-Server anbietet: Name -> Bereich, Art, kurze Beschreibung fuer die KI.

Ausgefuehrt werden dieselben Funktionen wie beim eingebauten KI-Assistenten (app/ai/tools); die langen Beschreibungen dort sind fuer kleine lokale Modelle geschrieben (Beispielsaetze,
"der Benutzer wird gefragt") und werden hier durch kurze, zutreffende ersetzt. Drei Funktionen gibt es nur hier (Programmer lesen / leeren, Cue direkt mit Werten), das Handbuch
(`find_help`) kommt aus dem Wegweiser. Art: read = nur ansehen, write = aendern und bedienen, critical = loeschen, ueberschreiben, Show wechseln, freie Befehlszeile, DMX-Ausgabe umstellen.
Jede Funktion ist in den Einstellungen einzeln schaltbar; die drei Vorlagen (nur lesen / schreiben / alles) fuellen die Schalter nur aus. Zusaetzlich gibt es Schalter, die keine
eigene Funktion sind, sondern eine Angabe freigeben (OPTIONS: z. B. eine Datei ueberschreiben)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.ai import tools as ai_tools
from app.ai.guide import tools as _guide_tools  # noqa: F401  (meldet find_help an)
from app.ai.tools.base import ToolContext, schema
from app.mcp import controller_tools, fixture_tools, guide_tools, input_tools, layout_tools, map_tools, media_tools, more_tools, net_tools, script_tools, settings_tools, show_tools, signpost, stage_tools, trash_tools

AREAS = ("show", "patch", "library", "programmer", "variables", "cues", "effects", "scripts", "control", "timeline", "schedule", "keys", "midi", "dj", "osc", "dmxin", "output",
         "stage", "layout", "settings", "notes", "trash", "help")
LEVEL_RANK = {"read": 0, "write": 1, "critical": 2}
MODULES = (stage_tools, layout_tools, fixture_tools, media_tools, guide_tools, input_tools, settings_tools, script_tools, more_tools, signpost, trash_tools, show_tools, net_tools, map_tools, controller_tools)


@dataclass
class Entry:
    name: str
    area: str
    level: str                  # read | write | critical
    description: str
    parameters: Dict[str, Any]
    handler: Any
    option: bool = False        # nur ein Schalter (gibt eine Angabe frei), keine Funktion fuer die KI


# ------------------------------------------------------------------------------------------------------------------ Funktionen nur fuer MCP
def _clean(args: Dict[str, Any], *keys: str) -> Dict[str, Any]:
    return {k: args[k] for k in keys if args.get(k) not in (None, "")}


async def _read_programmer(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import api_v1_system
    return {"ok": True, **(await api_v1_system.get_programmer())}


async def _clear_programmer(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import api_v1_system as system
    body = system.ProgrammerClearBody(**_clean(args, "all", "fixtures", "group"))
    if not (body.all or args.get("fixtures") or args.get("group")):
        return {"ok": False, "error": "Say which: fixtures, a group, or all = true (everything back to dark)."}
    return {"ok": True, **(await system.post_programmer_clear(body))}


CUE_PROPS = ("name", "fade", "delay", "trigger", "timecode", "play_mode", "command", "times")


async def _create_cue(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import api_v1_manage as manage
    body = manage.CueCreateBody(**_clean(args, "number", "changes", "effects", "on_conflict", *CUE_PROPS))
    return {"ok": True, **(await manage.post_cue(str(args["cuelist"]), body))}


async def _set_cue_values(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import api_v1_manage as manage
    if not args.get("changes") and not args.get("effects"):
        return {"ok": False, "error": "Give 'changes' and / or 'effects'."}
    body = manage.CueUpdateBody(**_clean(args, "changes", "effects", "content"))
    number = args["cue"]
    if isinstance(number, float) and number.is_integer():
        number = int(number)
    return {"ok": True, **(await manage.put_cue(str(args["cuelist"]), str(number), body))}


_CHANGES = {"type": "array", "items": {"type": "object"},
            "description": 'What the cue sets: [{"fixtures": [1, 2] (or "group": "Front"), "values": {"dimmer": 80, "color": "#ff0000", "pan": 40, "tilt": 60, "zoom": 30}, '
                           '"variables": {"color": "Red"}}]. Values in percent, colour as hex, a raw channel as "ch<N>": 0-255.'}
_EFFECTS = {"type": "array", "items": {"type": "object"}, "description": 'Effects the cue starts: [{"fixtures": [1, 2], "effects": {"dimmer": "Strobe 1"}}] (category -> effect name).'}

OWN = {
    "read_programmer": (schema(), _read_programmer),
    "clear_programmer": (schema({"fixtures": {"type": "array", "items": {"type": "integer"}, "description": "Fixture numbers."},
                                 "group": {"type": "string", "description": "Name of a fixture group."},
                                 "all": {"type": "boolean", "description": "true = Clear Clear: every fixture back to its base state, all effects end."}}), _clear_programmer),
    "create_cue": (schema({"cuelist": {"type": "string", "description": "Name of the cue list (create_cuelist if missing)."},
                           "number": {"type": "number", "description": "Cue number, e.g. 3 or 2.5. Left out: the next free number."},
                           "name": {"type": "string"}, "fade": {"type": "number", "description": "Fade time in seconds."}, "delay": {"type": "number"},
                           "trigger": {"type": "string", "description": "go | follow | timecode"},
                           "timecode": {"type": "string", "description": "With trigger timecode: seconds or '1:04.300'."},
                           "changes": _CHANGES, "effects": _EFFECTS,
                           "on_conflict": {"type": "string", "description": "If the number exists: merge | overwrite."}}, ["cuelist"]), _create_cue),
    "set_cue_values": (schema({"cuelist": {"type": "string"}, "cue": {"type": "number", "description": "Cue number."},
                               "changes": _CHANGES, "effects": _EFFECTS,
                               "content": {"type": "string", "description": "merge (default) = add / replace these attributes; replace = the cue contains exactly this."}},
                              ["cuelist", "cue"]), _set_cue_values),
    **{name: tool for module in MODULES for name, tool in module.TOOLS.items()},
}

# ------------------------------------------------------------------------------------------------------------------ Katalog
# (Name, Bereich, Art, Beschreibung)
_TABLE = [
    ("show_overview", "show", "read", "Name and state of the loaded show, blackout, grand master and the counts of fixtures, groups, cue lists, cues, effects and variables."),
    ("list_showfiles", "show", "read", "Saved showfiles on this computer and which one is loaded."),
    ("save_show", "show", "write", "Saves the loaded show under its current name."),
    ("save_show_as", "show", "write", "Saves the show as a showfile with this name."),
    ("rename_showfile", "show", "write", "Renames a saved showfile."),
    ("load_show", "show", "critical", "Loads a saved show and replaces the running one. Unsaved changes are refused unless discard_changes is true."),
    ("new_show", "show", "critical", "Starts a new, empty show and closes the running one."),
    ("delete_showfile", "show", "critical", "Deletes a saved showfile (it goes to the trash for 7 days)."),

    ("list_fixtures", "patch", "read", "Fixtures of the show: number, name, type, DMX address, group, current values."),
    ("read_fixtures", "patch", "read", "Details of fixtures: model, manufacturer, mode, address, group and all current values (pan / tilt in percent of the range, 50 = centre)."),
    ("list_groups", "patch", "read", "Fixture groups with their fixture numbers."),
    ("add_fixtures", "patch", "write", "Patches new fixtures (type, quantity, universe, first DMX address)."),
    ("change_fixture", "patch", "write", "Changes name, DMX address, universe or group of one fixture."),
    ("create_group", "patch", "write", "Creates a fixture group. A fixture is in AT MOST ONE group: putting it into this group takes it out of its old one, so plan groups that do not overlap (no extra group 'All')."),
    ("change_group", "patch", "write", "Renames a fixture group and / or replaces its members. A fixture is in at most one group: new members leave their old group."),
    ("delete_group", "patch", "critical", "Deletes a fixture group (the fixtures stay)."),
    ("delete_fixtures", "patch", "critical", "Removes fixtures from the show, also from all cues."),

    ("list_fixture_types", "library", "read", "Searches the installed fixture library by name or manufacturer."),

    ("read_selection", "programmer", "read", "Which fixtures are selected in the user interface."),
    ("read_programmer", "programmer", "read", "The programmer: values set since the last store / clear, linked variables and running effects."),
    ("set_fixtures", "programmer", "write", "Sets values on fixtures in the programmer; the lights change at once. Careful with pan / tilt: a plain number is DEGREES from the centre (0 = centre), "
     "\"50%\" is percent of the range (50% = centre). Cue values and read values are percent. To point at a spot use aim_fixtures."),
    ("select_fixtures", "programmer", "write", "Selects fixtures in the user interface."),
    ("release_fixtures", "programmer", "write", "Releases variables and effects from fixtures (values stay)."),
    ("clear_programmer", "programmer", "write", "Forgets programmer values of fixtures, or all = true to bring everything back to the base state."),

    ("list_variables", "variables", "read", "Variables (reusable presets: colour, position, dimmer, zoom, focus, gobo) with their values."),
    ("apply_variable", "variables", "write", "Puts a variable on fixtures."),
    ("create_variable", "variables", "write", "Creates a variable."),
    ("change_variable", "variables", "write", "Changes a variable; everything that uses it follows."),
    ("delete_variable", "variables", "critical", "Deletes a variable; cues that used it lose it."),

    ("list_cuelists", "cues", "read", "Cue lists with number of cues, active cue and fader."),
    ("read_cuelist", "cues", "read", "All cues of one cue list: number, name, trigger, times, content size."),
    ("create_cuelist", "cues", "write", "Creates an empty cue list. Cues always live in a cue list, so do this before the first cue."),
    ("rename_cuelist", "cues", "write", "Renames a cue list."),
    ("duplicate_cuelist", "cues", "write", "Copies a cue list with all cues."),
    ("create_cue", "cues", "write", "Creates a cue directly from values, without changing the live output. Best way to program a show. The cue list must exist (create_cuelist)."),
    ("store_cue", "cues", "write", "Stores the current programmer values as a cue."),
    ("update_cue", "cues", "write", "Takes the programmer values into the active cue of a list."),
    ("set_cue", "cues", "write", "Changes properties of a cue: name, fade, delay, trigger ..."),
    ("set_cue_values", "cues", "write", "Changes the content (values, effects) of an existing cue."),
    ("duplicate_cue", "cues", "write", "Copies a cue within its list."),
    ("delete_cue", "cues", "critical", "Deletes one cue."),
    ("delete_cuelist", "cues", "critical", "Deletes a cue list with all its cues."),

    ("list_effects", "effects", "read", "Effects of the show with type, settings and whether they run."),
    ("list_effect_types", "effects", "read", "Available effect types and their settings."),
    ("create_effect", "effects", "write", "Creates a saved effect from an effect type (start it with apply_effect)."),
    ("change_effect", "effects", "write", "Changes settings, name or group of an effect."),
    ("apply_effect", "effects", "write", "Starts an effect on fixtures."),
    ("stop_effects", "effects", "write", "Stops all effects on fixtures."),
    ("delete_effect", "effects", "critical", "Deletes an effect."),

    ("control_cuelist", "control", "write", "Plays a cue list: go, back, pause, resume, stop, or jump to a cue."),
    ("set_cuelist_fader", "control", "write", "Sets the fader of a cue list in percent."),
    ("set_master", "control", "write", "Sets the grand master in percent."),
    ("set_blackout", "control", "write", "Switches blackout on or off."),
    ("timecode_control", "control", "write", "Global timecode: play, pause, stop, seek."),
    ("run_command", "control", "critical", "Runs any command of the OpenCue command line (read command_help first). Can delete and replace things."),

    ("read_dmx", "output", "read", "DMX output values (0-255) of a universe, only channels that are not zero."),

    *[row for module in MODULES for row in module.TABLE],

    ("command_help", "help", "read", "Syntax of the command line from the user guide. Topics: selection, values, color, channels, effects, combine, clear, cuelists, cues."),
    ("find_help", "help", "read", "Searches the OpenCue user guide. Give a question or topic."),
]

# Schalter ohne eigene Funktion: (Name, Bereich, was er freigibt) - alle kritisch
OPTIONS = [
    ("overwrite_showfile", "show", "save_show_as may overwrite another showfile."),
    ("replace_fixture_type", "library", "create_fixture_type may replace an own fixture type."),
    ("overwrite_effect_script", "scripts", "save_effect_script may replace scripts it did not create."),
    ("delete_commands", "control", "Buttons, keys, MIDI, OSC, DMX triggers, schedule and timeline may get commands that delete or overwrite."),
    ("osc_any_command", "osc", "set_osc may allow every command over the network."),
    ("overwrite_stage", "stage", "Other saved stages may be overwritten, unsaved changes of the stage discarded."),
    ("overwrite_layout", "layout", "Saved layouts may be replaced, unsaved changes of the layout discarded."),
]


def _one_group_each(handler):
    """Gruppen-Funktionen: sagen, welche Scheinwerfer dabei aus ihrer alten Gruppe genommen wurden (jeder ist in hoechstens einer)."""
    async def run(args: Dict[str, Any], ctx: ToolContext) -> Any:
        from app.state_manager import state
        before = {name: list(members) for name, members in state.groups.items()}
        result = await handler(args, ctx)
        lost = {}
        for name, members in before.items():
            gone = [state.fixtures[i].fid for i in members if name in state.groups and i not in state.groups[name] and i in state.fixtures
                    and any(i in other for other in state.groups.values())]
            if gone:
                lost[name] = gone
        if lost and isinstance(result, dict) and result.get("ok") is not False:
            empty = [name for name in lost if not state.groups.get(name)]
            result = {**result, "moved_out_of_other_groups": lost,
                      "note": "A fixture can only be in one group." + (f" Now empty: {', '.join(empty)} - delete or refill them." if empty else " Check that this is what the user wants.")}
        return result
    return run


def _needs_cuelist(handler):
    """Cue anlegen / speichern ohne passende Cue-Liste: sagen, dass zuerst eine angelegt werden muss."""
    async def run(args: Dict[str, Any], ctx: ToolContext) -> Any:
        from app.state_manager import state
        wanted = str(args.get("cuelist", args.get("list")) or "").strip().lower()
        names = [cl.name for cl in state.cuelists.values()]
        known = any(wanted and (wanted == n.lower() or wanted in n.lower()) for n in names) or wanted in {i.lower() for i in state.cuelists}
        if not names or (wanted and not known):
            return {"ok": False, "error": (f"There is no cue list '{args.get('cuelist', args.get('list'))}'. " if wanted else "The show has no cue list. ")
                    + "A cue always lives in a cue list: create it first with create_cuelist, then add the cue. Cue lists now: " + (", ".join(names) or "none") + "."}
        return await handler(args, ctx)
    return run


def _build() -> Dict[str, Entry]:
    found: List[Entry] = []
    for name, area, level, description in _TABLE:
        if name in OWN:
            parameters, handler = OWN[name]
        else:
            tool = ai_tools.base.get_tool(name)
            if tool is None:
                raise RuntimeError(f"MCP catalog: unknown function '{name}'")
            parameters, handler = tool.parameters, tool.handler
        if name in ("create_group", "change_group"):
            handler = _one_group_each(handler)
        elif name in ("create_cue", "store_cue"):
            handler = _needs_cuelist(handler)
        found.append(Entry(name, area, level, description, parameters, handler))
    found += [Entry(name, area, "critical", description, schema(), None, True) for name, area, description in OPTIONS]
    found.sort(key=lambda e: AREAS.index(e.area))                     # nach Bereich, innerhalb in der Reihenfolge der Tabelle
    return {e.name: e for e in found}


_ENTRIES: Optional[Dict[str, Entry]] = None


def entries() -> Dict[str, Entry]:
    global _ENTRIES
    if _ENTRIES is None:
        _ENTRIES = _build()
    return _ENTRIES


def preset(level: str) -> List[str]:
    """Alle Schalter bis zu dieser Art (Vorlage zum Ausfuellen)."""
    return [e.name for e in entries().values() if LEVEL_RANK[e.level] <= LEVEL_RANK[level]]


def allowed(config: Dict[str, Any]) -> List[str]:
    """Die eingeschalteten Funktionen und Schalter laut Einstellungen, in der Reihenfolge des Katalogs."""
    if config.get("level") == "custom":
        wanted = set(config.get("custom") or [])
        return [name for name in entries() if name in wanted]
    return preset(config.get("level") if config.get("level") in LEVEL_RANK else "read")
