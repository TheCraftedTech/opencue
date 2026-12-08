# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer den Ueberblick und fuer Aenderungen in Mengen: alle Cues mit dem, was sie tun (read_all_cues), viele Cues auf einmal umbenennen oder umstellen (edit_cues)
und die Show auf Auffaelligkeiten pruefen (check_show)."""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

MAX_CUES = 300                      # je Aufruf (lesen und aendern)
MAX_FINDINGS = 40                   # je Art von Auffaelligkeit werden nur so viele einzeln genannt
EDIT_FIELDS = ("name", "fade", "delay", "trigger", "timecode")


def _state():
    from app.state_manager import state
    return state


def ranges(numbers: Iterable[int]) -> str:
    """[1, 2, 3, 5] -> "1-3, 5"."""
    out: List[str] = []
    start = last = None
    for n in sorted(set(numbers)) + [None]:
        if start is None:
            start = last = n
        elif n is not None and n == last + 1:
            last = n
        else:
            out.append(str(start) if start == last else f"{start}-{last}")
            start = last = n
    return ", ".join(out)


def _who(ids: List[str]) -> str:
    """Eine Menge von Scheinwerfern kurz benennen: Gruppenname oder Nummernbereiche."""
    st = _state()
    wanted = set(ids)
    for name, members in st.groups.items():
        if members and set(members) == wanted:
            return f"group {name}"
    numbers = [st.fixtures[i].fid for i in ids if i in st.fixtures and st.fixtures[i].fid]
    missing = len([i for i in ids if i not in st.fixtures])
    text = f"fixtures {ranges(numbers)}" if numbers else ""
    if missing:
        text = (text + f" +{missing} no longer patched").strip(" +")
    return text or "fixtures"


def _value(key: str, value: Any) -> str:
    if key == "color" and isinstance(value, dict):
        return "color #" + "".join(f"{max(0, min(255, int(round(float(value.get(c, 0)))))):02x}" for c in "rgb")
    if isinstance(value, float):
        value = round(value)
    return f"{key} {value}"


def _step_text(step: Dict[str, Any]) -> str:
    st = _state()
    parts: List[str] = []
    refs = dict(step.get("refs") or {})
    if step.get("preset_uuid"):
        preset = st.presets.get(step["preset_uuid"])
        refs.setdefault(preset.type if preset else "variable", step["preset_uuid"])
    for kind, preset_id in refs.items():
        preset = st.presets.get(preset_id)
        parts.append(f"{kind} = variable '{preset.name}'" if preset else f"{kind} = missing variable")
    for key, value in (step.get("values") or {}).items():
        if key not in refs:
            parts.append(_value(key, value))
    return ", ".join(parts)


def describe(cue) -> str:
    """Was der Cue tut, in einer Zeile: gleiche Werte werden je Scheinwerfermenge zusammengefasst."""
    st = _state()
    looks: Dict[str, List[str]] = {}
    for fixture_id, step in cue.fixture_values.items():
        text = _step_text(step)
        if text:
            looks.setdefault(text, []).append(fixture_id)
    effects: Dict[str, List[str]] = {}
    for fixture_id, assigned in cue.fx.items():
        for category, fx_id in assigned.items():
            definition = st.fx_effects.get(fx_id)
            effects.setdefault(f"{category} effect '{definition.get('name')}'" if definition else f"{category} effect (missing)", []).append(fixture_id)
    parts = [f"{_who(ids)}: {text}" for text, ids in list(looks.items())[:8]]
    if len(looks) > 8:
        parts.append(f"... {len(looks) - 8} more different looks")
    parts += [f"{_who(ids)}: {text}" for text, ids in list(effects.items())[:6]]
    if cue.cmd:
        parts.append(f"runs command: {cue.cmd}")
    return "; ".join(parts) or "(nothing stored)"


def _cue_row(cue) -> Dict[str, Any]:
    row: Dict[str, Any] = {"cue": int(cue.number) if float(cue.number).is_integer() else cue.number, "name": cue.name, "does": describe(cue)}
    if cue.fade:
        row["fade"] = cue.fade
    if cue.delay:
        row["delay"] = cue.delay
    if cue.trigger != "go":
        row["trigger"] = cue.trigger
    if cue.trigger == "timecode" and cue.timecode_ms is not None:
        row["timecode"] = round(cue.timecode_ms / 1000, 3)
    return row


def _lists(name: Any) -> List[Any]:
    st = _state()
    if name in (None, ""):
        return list(st.cuelists.values())
    wanted = str(name).strip().lower()
    hits = [c for c in st.cuelists.values() if c.id == str(name) or c.name.lower() == wanted]
    if not hits:
        raise ValueError(f"There is no cue list '{name}'. There are: " + (", ".join(c.name for c in st.cuelists.values()) or "none"))
    return hits[:1]


async def _read_all_cues(args: Dict[str, Any], ctx: ToolContext) -> Any:
    lists = _lists(args.get("cuelist"))
    offset = max(0, int(args.get("offset") or 0))
    total = sum(len(c.cues) for c in lists)
    out: List[Dict[str, Any]] = []
    skip, room = offset, MAX_CUES
    for cuelist in lists:
        cues = sorted(cuelist.cues, key=lambda q: q.number)
        if skip >= len(cues) and (cues or offset):
            skip -= len(cues)
            continue
        part = cues[skip:skip + room]
        skip, room = 0, room - len(part)
        out.append({"cuelist": cuelist.name, "cues_total": len(cues), "cues": [_cue_row(q) for q in part]})
        if room <= 0:
            break
    result: Dict[str, Any] = {"ok": True, "total_cues": total, "cuelists": out}
    if offset + MAX_CUES < total:
        result["more"] = f"Call again with offset = {offset + MAX_CUES}."
    return result


async def _edit_cues(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import api_v1_manage as manage
    entries = common.items(args, "cues")
    if not entries:
        raise ValueError('Give \'cues\': [{"cue": 1, "name": "Intro"}, ...] and the list in \'cuelist\' (or in every entry).')
    if len(entries) > MAX_CUES:
        raise ValueError(f"At most {MAX_CUES} cues in one call.")
    jobs = []
    for entry in entries:                                           # erst alles pruefen, dann aendern: nie halb
        lists = _lists(entry.get("cuelist") or args.get("cuelist"))
        if len(lists) != 1:
            raise ValueError("Say which cue list: 'cuelist' for all entries or in every entry.")
        number = float(entry.get("cue"))
        cue = next((q for q in lists[0].cues if abs(q.number - number) < 1e-6), None)
        if cue is None:
            raise ValueError(f"The list '{lists[0].name}' has no cue {entry.get('cue')}. Nothing was changed.")
        unknown = sorted(set(entry) - {"cue", "cuelist", *EDIT_FIELDS})
        if unknown:
            raise ValueError(f"edit_cues changes only {', '.join(EDIT_FIELDS)} - not {', '.join(unknown)}. Use set_cue for the rest. Nothing was changed.")
        changes = {k: entry[k] for k in EDIT_FIELDS if entry.get(k) is not None}
        if "trigger" in changes:
            changes["trigger"] = str(changes["trigger"]).strip().lower()
            if changes["trigger"] not in ("go", "follow", "timecode"):
                raise ValueError("'trigger' here is go, follow or timecode (set_cue for audio, midi, clock). Nothing was changed.")
        if "name" in changes:
            changes["name"] = " ".join(str(changes["name"]).split())
        if not changes:
            raise ValueError(f"Cue {entry.get('cue')}: nothing to change. Nothing was changed.")
        jobs.append((lists[0], str(int(number) if number.is_integer() else number), manage.CueUpdateBody(**changes)))
    done, failed = 0, []
    for cuelist, number, body in jobs:
        try:
            await manage.put_cue(cuelist.id, number, body)
            done += 1
        except Exception as exc:                                    # noqa: BLE001
            failed.append({"cuelist": cuelist.name, "cue": number, "error": getattr(exc, "message", str(exc))})
    return {"ok": not failed, "changed": done, **({"failed": failed[:20]} if failed else {}), "note": "One Ctrl+Z takes all of it back."}


# ------------------------------------------------------------------------------------------------------------------ Pruefen
_DEFAULT_NAME = re.compile(r"^(cue)?\s*[\d.]*$", re.IGNORECASE)


def _finding(out: List[Dict[str, Any]], severity: str, what: str, where: List[str]) -> None:
    if where:
        row: Dict[str, Any] = {"severity": severity, "what": what, "count": len(where), "where": where[:MAX_FINDINGS]}
        if len(where) > MAX_FINDINGS:
            row["more"] = len(where) - MAX_FINDINGS
        out.append(row)


async def _check_show(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import media_store, sim_stages
    st = _state()
    out: List[Dict[str, Any]] = []
    fixtures = sorted(st.fixtures.values(), key=lambda f: (f.universe, f.start_channel))
    label = lambda f: f"{f.fid} {f.name}"                                                                # noqa: E731
    overlap, beyond, numbers = [], [], {}
    for index, fx in enumerate(fixtures):
        end = fx.start_channel + fx.channel_count - 1
        if end > 512:
            beyond.append(f"{label(fx)}: universe {fx.universe}, channels {fx.start_channel}-{end}")
        for other in fixtures[index + 1:]:
            if other.universe != fx.universe or other.start_channel > end:
                break
            overlap.append(f"{label(fx)} and {label(other)} (universe {fx.universe}, from channel {other.start_channel})")
        numbers.setdefault(fx.fid, []).append(fx.name)
    _finding(out, "error", "DMX addresses overlap", overlap)
    _finding(out, "error", "Fixtures reach beyond channel 512", beyond)
    _finding(out, "warning", "Fixture number used twice", [f"{n}: {', '.join(names)}" for n, names in numbers.items() if n and len(names) > 1])
    if st.groups:
        grouped = {i for members in st.groups.values() for i in members}
        _finding(out, "info", "Fixtures in no group", [label(f) for f in fixtures if f.id not in grouped])

    empty_lists, empty, unnamed, orphans, lost, follow, no_time = [], [], [], [], [], [], []
    used: set = set()
    for cuelist in st.cuelists.values():
        cues = sorted(cuelist.cues, key=lambda q: q.number)
        if not cues:
            empty_lists.append(cuelist.name)
        for position, cue in enumerate(cues):
            where = f"{cuelist.name}: cue {cue.number:g}"
            used.update(cue.fixture_values)
            used.update(cue.fx)
            if not cue.fixture_values and not cue.fx and not cue.cmd and not (cue.play_mode == "absolute" and cue.absolute):
                empty.append(where)
            if _DEFAULT_NAME.match((cue.name or "").strip()):
                unnamed.append(where)
            if any(i not in st.fixtures for i in [*cue.fixture_values, *cue.fx]):
                orphans.append(where)
            text = describe(cue)
            if "missing variable" in text or "effect (missing)" in text:
                lost.append(where)
            if position == 0 and cue.trigger == "follow":
                follow.append(where)
            if cue.trigger == "timecode" and cue.timecode_ms is None:
                no_time.append(where)
    _finding(out, "info", "Cue lists without cues", empty_lists)
    _finding(out, "warning", "Cues that do nothing", empty)
    _finding(out, "info", "Cues without a name of their own", unnamed)
    _finding(out, "warning", "Cues that hold values for fixtures which are no longer patched", orphans)
    _finding(out, "warning", "Cues that point to a deleted variable or effect", lost)
    _finding(out, "warning", "First cue of a list waits for 'follow' (it only starts with Go)", follow)
    _finding(out, "warning", "Timecode cues without a time", no_time)
    if used:
        _finding(out, "info", "Fixtures that no cue uses", [label(f) for f in fixtures if f.id not in used])

    _finding(out, "error", "Media files that are missing", [str(m.get("name")) for m in st.media.values() if not media_store.exists(m)])
    sim_stages.store.ensure()
    placed = {i for i, item in sim_stages.store.layout.items() if i in st.fixtures and not item.get("hidden")}
    if placed:
        _finding(out, "info", "Fixtures that are not on the 3D stage", [label(f) for f in fixtures if f.id not in placed])
    if fixtures and not (st.artnet_enabled or st.sacn_enabled or st.enttec_enabled):
        _finding(out, "warning", "No DMX output is switched on", ["Art-Net, sACN and USB (Enttec) are all off"])
    if st.blackout:
        _finding(out, "warning", "Blackout is on", ["the lights stay dark"])
    if st.grand_master < 100:
        _finding(out, "info", "Grand master below 100 %", [f"{st.grand_master:g} %"])
    order = {"error": 0, "warning": 1, "info": 2}
    out.sort(key=lambda row: order[row["severity"]])
    return {"ok": True, "checked": {"fixtures": len(fixtures), "cuelists": len(st.cuelists), "cues": sum(len(c.cues) for c in st.cuelists.values())},
            "findings": out, **({} if out else {"note": "Nothing stands out."})}


TOOLS = {
    "read_all_cues": (schema({"cuelist": {"type": "string", "description": "Only this list. Left out: all lists."}, "offset": {"type": "integer", "description": "To continue after many cues."}}), _read_all_cues),
    "edit_cues": (schema({"cuelist": {"type": "string", "description": "The list the entries belong to (or give 'cuelist' in every entry)."},
                          "cues": {"type": "array", "items": {"type": "object"}, "description": '[{"cue": 1, "name": "Intro blue", "fade": 3, "delay": 0, "trigger": "go|follow|timecode", "timecode": "1:04"}] - only what changes.'}},
                         ["cues"]), _edit_cues),
    "check_show": (schema(), _check_show),
}

TABLE = [
    ("check_show", "show", "read", "Checks the whole show for problems: address clashes, empty or unnamed cues, missing media, variables or effects, output off ..."),
    ("read_all_cues", "cues", "read", "Every cue of every list with its name, times and a short description of WHAT it does. The overview for renaming or reviewing."),
    ("edit_cues", "cues", "write", "Renames or retimes many cues in one call (name, fade, delay, trigger, timecode)."),
]
