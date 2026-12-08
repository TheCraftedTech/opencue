# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer die 3D-Simulation: Buehne lesen und bauen, Scheinwerfer platzieren, Buehnen-Dateien, Bilder aus beliebigen Blickwinkeln, Scheinwerfer auf einen Punkt richten.

Alles laeuft ueber die aktive Buehne des Servers (app/sim_stages.store) - offene 3D-Panels folgen sofort. Bilder und Zielwinkel rechnet eine verbundene Oberflaeche (app/sim_shot.py).
Eigenes Rueckgaengig (undo_stage), weil das globale Strg+Z die Buehne nicht kennt."""
from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional, Tuple

from app import sim_models, sim_shot, sim_stages
from app.ai.tools.base import ToolContext, schema
from app.ai.tools.selection import resolve
from app.mcp import common

COORDINATES = ("Metres and degrees, Z is up, the floor is z = 0. The audience looks towards +Y: +X is to the audience's right, +Y is upstage (back). "
               "An object's position is the centre of its bottom face; its size is [width x, depth y, height z]. Rotation is [x, y, z] in degrees. "
               "A fixture's position is its mounting point; rotation [0,0,0] = hanging with the lens down, [180,0,0] = standing on the floor with the lens up. "
               "Where a fixture shines depends on this mounting AND on its pan / tilt, so never guess it: use aim_fixtures to point it, and check with stage_picture aim_lines = \"all\" "
               "(green lines and the returned hit points). The stage usually lies around x = 0 with the audience at negative y.")
SIZES = {"box": [2, 2, 1], "screen": [3.2, 0.02, 1.8], "cylinder": [1, 1, 2], "sphere": [1, 1, 1], "wedge": [2, 2, 1], "model": [1, 1, 1]}          # wie SHAPES in sim3d_build.js
UNIT_METRES = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254}
OBJECT_FIELDS = ("name", "position", "rotation", "size", "color", "material")
SCREEN_FIELDS = ("media", "fit", "sync", "loop", "muted", "emissive", "tc_start_ms", "look")              # nur Objekte vom Typ "screen"
MAX_HISTORY = 50
PICTURE_LIGHT = {"room_light": (0, 500), "haze": (0, 100), "exposure": (50, 200)}          # nur fuer das eine Bild (sim3d_shot.js)
PRESETS = {"front": (0, 12), "audience": (0, 4), "back": (180, 12), "left": (-90, 12), "right": (90, 12), "top": (0, 89.5), "iso": (35, 30), "iso_left": (-35, 30)}
# Sammelbild 3x3, zeilenweise: wie ein Plan von oben mit dem Publikum unten - jedes Feld zeigt den Blick von der Seite, auf der es liegt; in der Mitte die Draufsicht
OVERVIEW = (("from back left", -135), ("from the back", 180), ("from back right", 135),
            ("from the left", -90), ("top view (audience at the bottom)", None), ("from the right", 90),
            ("from front left", -45), ("from the audience", 0), ("from front right", 45))

# Je Aenderung: {"where": (Show, Buehnen-Datei), "before": Stand davor, "after": Stand danach}. Zurueck geht es nur, wenn seitdem niemand sonst etwas geaendert hat.
_history: List[Dict[str, Any]] = []


def _state():
    from app.state_manager import state
    return state


def _snapshot() -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any]]:
    store = sim_stages.store
    return copy.deepcopy(store.objects), copy.deepcopy(store.layout), dict(store.room)


def _where() -> Tuple[Any, Any]:
    return _state().show_epoch, sim_stages.store.filename


def _remember() -> None:
    """VOR einer Aenderung aufrufen; _announce traegt danach den neuen Stand ein."""
    sim_stages.store.ensure()
    if _history and _history[-1]["where"] != _where():
        _history.clear()
    _history.append({"where": _where(), "before": _snapshot(), "after": None})
    del _history[:-MAX_HISTORY]


def forget_history() -> None:
    _history.clear()


async def _announce(touch: bool = True) -> None:
    if _history and _history[-1]["after"] is None:
        _history[-1]["after"] = _snapshot()
    await sim_stages._broadcast(source="mcp", touch=touch)


def _unsaved() -> bool:
    store = sim_stages.store
    return sim_stages.digest(store.objects) != sim_stages.digest(store.saved_objects)


def _yes(value: Any) -> bool:
    return value is True or str(value).strip().lower() in ("true", "1", "yes")


def _items(value: Any) -> List[Any]:
    """Manche Programme schicken Listen als JSON-Text."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return [value]
    return value if isinstance(value, list) else ([value] if value not in (None, "") else [])


# ------------------------------------------------------------------------------------------------------------------ Lesen
def _fixture_rows() -> Tuple[List[Dict[str, Any]], List[int]]:
    store, st = sim_stages.store, _state()
    placed, missing = [], []
    for fx in sorted(st.fixtures.values(), key=lambda f: (f.fid or 10 ** 9, f.start_channel)):
        item = store.layout.get(fx.id)
        if item is None:
            missing.append(fx.fid)
            continue
        placed.append({"fixture": fx.fid, "name": fx.name, "type": fx.fixture_type, **item})
    return placed, missing


def _object_row(obj: Dict[str, Any]) -> Dict[str, Any]:
    keep = ("id", "type", "name", "color", "position", "rotation", "size", "material", "model", "unit")
    row = {k: obj[k] for k in keep if k in obj and obj[k] not in ("", None)}
    if obj.get("type") == "screen" and obj.get("media"):
        row["media"] = str((_state().media.get(obj["media"]) or {}).get("name") or "(missing)")
        row.update({"fit": obj.get("fit"), "sync": obj.get("sync")})
    return row


async def _read_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    placed, missing = _fixture_rows()
    return {"ok": True, "coordinates": COORDINATES, "stage": store.name, "saved_as": store.filename, "unsaved_changes": _unsaved(),
            "objects": [_object_row(o) for o in store.objects], "fixtures_on_stage": placed, "fixture_numbers_not_on_stage": missing, "light_settings": store.room}


async def _list_stages(args: Dict[str, Any], ctx: ToolContext) -> Any:
    sim_stages.store.ensure()
    return {"ok": True, "current": sim_stages.store.name, "current_file": sim_stages.store.filename, "unsaved_changes": _unsaved(), "saved_stages": sim_stages.list_files()}


async def _list_stage_models(args: Dict[str, Any], ctx: ToolContext) -> Any:
    out = []
    for m in sim_models.list_models():
        unit = "mm" if max(m.get("size") or [0]) > 50 else "m"
        out.append({"model": m["id"], "size_metres": [round(v * UNIT_METRES[unit], 3) for v in m.get("size", [0, 0, 0])], "triangles": m.get("triangles"), "on_stage": m.get("in_use")})
    return {"ok": True, "models": out, "hint": "Place one with add_stage_objects: {\"type\": \"model\", \"model\": \"<file>\", \"position\": [x, y, 0]}. The user imports new STL / OBJ files in the file manager."}


# ------------------------------------------------------------------------------------------------------------------ Objekte
def _find_model(name: str) -> Optional[Dict[str, Any]]:
    wanted = str(name or "").strip().lower()
    for m in sim_models.list_models():
        if wanted in (m["id"].lower(), m["name"].lower()):
            return m
    return None


def _screen_values(item: Dict[str, Any]) -> Dict[str, Any]:
    """Angaben fuer eine Leinwand: das Medium nach seinem Namen (Bild oder Video der Show; "" = leer), "start" in Sekunden / "1:04" -> tc_start_ms."""
    values = {k: item[k] for k in SCREEN_FIELDS if k in item}
    if "media" in values:
        text = str(values["media"] or "").strip()
        if text and text.lower() != "none":
            from app.mcp import media_tools
            values["media"] = media_tools.use_media(text, ("video", "image"))
        else:
            values["media"] = ""
    if item.get("start") not in (None, ""):
        from app.mcp import media_tools
        values["tc_start_ms"] = round(media_tools.seconds_of(item["start"]) * 1000)
    return values


def _next_name(kind: str, taken: set) -> str:
    n = 1
    while f"{kind.title()} {n}" in taken:
        n += 1
    return f"{kind.title()} {n}"


async def _add_stage_objects(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    wanted = _items(args.get("objects"))
    if not wanted:
        return {"ok": False, "error": "Give 'objects': a list such as [{\"type\": \"box\", \"position\": [0, 2, 0], \"size\": [8, 4, 0.6]}]."}
    if len(store.objects) + len(wanted) > sim_stages.MAX_OBJECTS:
        return {"ok": False, "error": f"A stage holds at most {sim_stages.MAX_OBJECTS} objects ({len(store.objects)} are there)."}
    taken = {o["name"] for o in store.objects}
    ids = {o["id"] for o in store.objects}
    fresh: List[Dict[str, Any]] = []
    for item in wanted:
        if not isinstance(item, dict) or item.get("type") not in sim_stages.TYPES:
            return {"ok": False, "error": "Every object needs a 'type': " + ", ".join(sim_stages.TYPES) + "."}
        obj = dict(item)
        obj.pop("id", None)
        kind = obj["type"]
        if kind == "model":
            model = _find_model(obj.get("model"))
            if model is None:
                return {"ok": False, "error": f"No 3D model '{obj.get('model')}'. Look with list_stage_models."}
            obj["model"] = model["id"]
            obj.setdefault("unit", "mm" if max(model["size"]) > 50 else "m")
            obj.setdefault("size", [max(0.01, round(v * UNIT_METRES.get(obj["unit"], 1.0), 4)) for v in model["size"]])          # Originalgroesse
            obj.setdefault("name", model["name"])
        obj.setdefault("size", SIZES[kind])
        obj.setdefault("position", [0, 0, 1 if kind == "screen" else 0])
        if kind == "screen":
            obj.setdefault("color", "#18181c")
            try:
                obj.update(_screen_values(obj))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
        obj["name"] = str(obj.get("name") or _next_name(kind, taken))
        taken.add(obj["name"])
        number = len(ids) + 1
        while f"ai{number}" in ids:
            number += 1
        obj["id"] = f"ai{number}"
        ids.add(obj["id"])
        fresh.append(obj)
    _remember()
    store.set_objects(store.objects + fresh)
    await _announce()
    added = {o["id"] for o in fresh}
    return {"ok": True, "added": [_object_row(o) for o in store.objects if o["id"] in added], "objects_on_stage": len(store.objects), "note": "Not saved yet (save_stage). Check the result with stage_picture."}


def _match_objects(keys: List[Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    store = sim_stages.store
    found: Dict[str, Dict[str, Any]] = {}
    unknown: List[str] = []
    for key in keys:
        text = str(key).strip()
        hits = [o for o in store.objects if o["id"] == text] or [o for o in store.objects if o["name"].lower() == text.lower()]
        if not hits:
            unknown.append(text)
        for obj in hits:
            found[obj["id"]] = obj
    return list(found.values()), unknown


async def _change_stage_objects(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    changes = _items(args.get("changes"))
    if not changes:
        return {"ok": False, "error": "Give 'changes': [{\"object\": \"<id or name>\", \"position\": [x, y, z], ...}]."}
    updates: Dict[str, Dict[str, Any]] = {}
    for change in changes:
        if not isinstance(change, dict):
            return {"ok": False, "error": "Every change is an object with 'object' (id or name) and the new values."}
        hits, unknown = _match_objects([change.get("object", change.get("id", ""))])
        if unknown:
            return {"ok": False, "error": f"No object '{unknown[0]}' on the stage. read_stage shows ids and names."}
        values = {k: change[k] for k in OBJECT_FIELDS if k in change}
        move = change.get("move")
        wants_screen = any(k in change for k in (*SCREEN_FIELDS, "start"))
        try:
            screen = _screen_values(change) if wants_screen else {}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        for obj in hits:
            if wants_screen and obj["type"] != "screen":
                return {"ok": False, "error": f"'{obj['name']}' is not a screen: media can only be put on objects of type 'screen'."}
            entry = updates.setdefault(obj["id"], {})
            entry.update(values)
            if screen:
                look = {**obj.get("look", {}), **screen["look"]} if isinstance(screen.get("look"), dict) else obj.get("look")
                entry.update({**screen, **({"look": look} if look is not None else {})})
            if isinstance(move, list) and len(move) == 3:
                base = entry.get("position", obj["position"])
                entry["position"] = [round(float(a) + float(b), 4) for a, b in zip(base, move)]
    _remember()
    store.set_objects([{**o, **updates.get(o["id"], {})} for o in store.objects])
    await _announce()
    return {"ok": True, "changed": [_object_row(o) for o in store.objects if o["id"] in updates]}


async def _remove_stage_objects(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    if _yes(args.get("all")):
        gone = list(store.objects)
    else:
        gone, unknown = _match_objects(_items(args.get("objects")))
        if unknown:
            return {"ok": False, "error": "Not on the stage: " + ", ".join(unknown) + ". Nothing was removed."}
    if not gone:
        return {"ok": False, "error": "Say which objects (ids or names), or all = true."}
    _remember()
    ids = {o["id"] for o in gone}
    store.set_objects([o for o in store.objects if o["id"] not in ids])
    await _announce()
    return {"ok": True, "removed": [o["name"] for o in gone], "objects_on_stage": len(store.objects), "note": "undo_stage brings them back."}


# ------------------------------------------------------------------------------------------------------------------ Scheinwerfer auf der Buehne
async def _place_fixtures(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store, st = sim_stages.store, _state()
    store.ensure()
    wanted = _items(args.get("fixtures"))
    if not wanted:
        return {"ok": False, "error": "Give 'fixtures': [{\"fixture\": 1, \"position\": [-2, 3, 4]}]."}
    layout = copy.deepcopy(store.layout)
    placed: List[Any] = []
    for item in wanted:
        if not isinstance(item, dict):
            return {"ok": False, "error": "Every entry needs 'fixture' (number, range or group) and 'position'."}
        fixtures, error = resolve(item.get("fixture", item.get("fixtures")), st)
        if error:
            return {"ok": False, "error": error}
        position = item.get("position")
        step = item.get("step") if isinstance(item.get("step"), list) and len(item["step"]) == 3 else None
        for index, fx in enumerate(fixtures):
            current = layout.get(fx.id, {"position": sim_stages.LAYOUT_DEFAULT_POSITION, "rotation": [0, 0, 0]})
            new = dict(current)
            if position is not None:
                if not (isinstance(position, list) and len(position) == 3):
                    return {"ok": False, "error": "'position' is [x, y, z] in metres."}
                new["position"] = [float(p) + index * float(step[i] if step else 0) for i, p in enumerate(position)]
                if len(fixtures) > 1 and not step:
                    return {"ok": False, "error": "Several fixtures at one position would overlap. Add 'step': [dx, dy, dz] (distance from one to the next) or give one entry per fixture."}
            if "aim_line" in item:
                new["aim"] = _yes(item["aim_line"])
            for key in ("rotation", "scale", "hidden"):
                if key in item:
                    new[key] = item[key]
            layout[fx.id] = new
            placed.append(fx)
    _remember()
    store.set_layout(layout)
    await _announce()
    rows, _ = _fixture_rows()
    numbers = {fx.fid for fx in placed}
    return {"ok": True, "placed": [r for r in rows if r["fixture"] in numbers], "note": "The positions belong to the show (save_show keeps them). Check with stage_picture."}


async def _remove_fixtures_from_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store, st = sim_stages.store, _state()
    store.ensure()
    fixtures, error = resolve("all" if _yes(args.get("all")) else args.get("fixtures"), st)
    if error:
        return {"ok": False, "error": error}
    _remember()
    ids = {fx.id for fx in fixtures}
    store.set_layout({k: v for k, v in store.layout.items() if k not in ids})
    await _announce()
    return {"ok": True, "taken_off_stage": [fx.fid for fx in fixtures], "note": "The fixtures stay patched in the show."}


async def _set_stage_lighting(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    values = {k: args[k] for k in sim_stages.ROOM_DEFAULTS if args.get(k) not in (None, "")}
    if not values:
        return {"ok": False, "error": "Give at least one setting."}
    _remember()
    store.set_room({**store.room, **values})
    await _announce()
    return {"ok": True, "light_settings": store.room}


async def _undo_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    if _history and _history[-1]["where"] != _where():
        _history.clear()
    if not _history:
        return {"ok": False, "error": "Nothing to undo: no change by you to this stage since OpenCue was started or another stage / show was opened."}
    if _history[-1]["after"] != _snapshot():
        _history.clear()
        return {"ok": False, "error": "The user changed the stage after your last change, so it is not taken back (that would also undo the user's work). Change it with the other functions instead."}
    objects, layout, room = _history.pop()["before"]
    store.set_objects(objects)
    store.set_layout(layout)
    if room != store.room:
        store.set_room(room)
    await _announce()
    return {"ok": True, "objects_on_stage": len(store.objects), "fixtures_on_stage": len(store.layout), "further_steps": len(_history)}


# ------------------------------------------------------------------------------------------------------------------ Buehnen-Dateien
def _refuse_unsaved(args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if _unsaved() and not _yes(args.get("discard_changes")):
        return {"ok": False, "error": f"The stage '{sim_stages.store.name}' has unsaved changes. Save it first (save_stage) or, if the user agrees, set discard_changes = true."}
    return None


async def _open_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    wanted = str(args.get("name", "")).strip().lower()
    match = next((f for f in sim_stages.list_files() if wanted in (f["filename"].lower(), f["name"].lower())), None)
    if match is None:
        return {"ok": False, "error": f"No saved stage '{args.get('name')}'. list_stages shows them."}
    refused = _refuse_unsaved(args)
    if refused:
        return refused
    store.load(match["filename"])
    forget_history()
    await _announce()
    return {"ok": True, "stage": store.name, "objects": len(store.objects)}


async def _new_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    refused = _refuse_unsaved(args)
    if refused:
        return refused
    name = sim_stages.clean_name(args.get("name"))
    try:
        store.new(name)
    except sim_stages.StageError as exc:
        return {"ok": False, "error": "A stage with this name exists already." if exc.code == "exists" else "This name is not possible."}
    forget_history()
    await _announce()
    return {"ok": True, "stage": store.name, "saved_as": store.filename}


async def _save_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store = sim_stages.store
    store.ensure()
    name = sim_stages.clean_name(args.get("name"), store.name)
    before = _where()
    own = sim_stages.filename_for(name).lower() == str(store.filename or "").lower()
    try:
        store.save(name, overwrite=own or _yes(args.get("overwrite")))
    except sim_stages.StageError as exc:
        return {"ok": False, "error": f"Another stage is already called '{name}'. Use another name or overwrite = true." if exc.code == "exists" else f"The stage could not be saved ({exc.code})."}
    for step in _history:                                   # nur der Dateiname ist neu: der Verlauf gilt weiter
        if step["where"] == before:
            step["where"] = _where()
    await _announce(touch=False)
    return {"ok": True, "stage": store.name, "saved_as": store.filename}


# ------------------------------------------------------------------------------------------------------------------ Bilder und Zielen
def _view(item: Any) -> Dict[str, Any]:
    """Eine Blickrichtung: Name aus PRESETS oder {azimuth, elevation, zoom, target, position, rotation}."""
    if isinstance(item, str):
        name = item.strip().lower()
        if name not in PRESETS:
            raise ValueError("Unknown view '" + item + "'. Use " + ", ".join(PRESETS) + " or {\"azimuth\": 30, \"elevation\": 20}.")
        return {"label": name, "azimuth": PRESETS[name][0], "elevation": PRESETS[name][1]}
    if not isinstance(item, dict):
        raise ValueError("A view is a name or an object.")
    out = dict(_view(item["preset"])) if item.get("preset") else {"azimuth": 0.0, "elevation": 15.0}
    for key in ("azimuth", "elevation", "zoom", "fov"):
        if item.get(key) is not None:
            out[key] = float(item[key])
    for key in ("position", "target"):
        if item.get(key) is not None:
            value = common.decoded(item[key])
            if not (isinstance(value, list) and len(value) == 3):
                raise ValueError(f"'{key}' is [x, y, z] in metres.")
            out[key] = [float(v) for v in value]
    if item.get("rotation") is not None:
        value = common.decoded(item["rotation"])
        if not (isinstance(value, list) and len(value) in (2, 3)):
            raise ValueError("'rotation' is [pan, tilt] or [pan, tilt, roll] in degrees.")
        if "position" not in out:
            raise ValueError("'rotation' turns your own camera point: give 'position' [x, y, z] too.")
        out["rotation"] = [float(v) for v in value] + [0.0] * (3 - len(value))
    if "position" in out:
        out.setdefault("label", "own camera")
    else:
        out.setdefault("label", f"azimuth {out['azimuth']:g}, elevation {out['elevation']:g}")
    if item.get("label"):
        out["label"] = str(item["label"])[:60]
    return out


async def _stage_picture(args: Dict[str, Any], ctx: ToolContext) -> Any:
    sim_stages.store.ensure()
    mode = str(args.get("mode") or "plan").lower()
    if mode not in ("plan", "live"):
        return {"ok": False, "error": "mode is 'plan' (everything bright, fixtures red and numbered) or 'live' (the light as it is output now)."}
    overview = _yes(args.get("overview"))
    try:
        turntable = 0 if overview else int(args.get("turntable") or 0)
        elevation = args.get("elevation")
        if overview:
            elevation = 35.0 if elevation in (None, "") else max(5.0, min(80.0, float(elevation)))
            views = [{"label": label, "azimuth": 0.0 if azimuth is None else float(azimuth), "elevation": 89.5 if azimuth is None else elevation,
                      "names": azimuth is None} for label, azimuth in OVERVIEW]          # Objektnamen nur in der Draufsicht, sonst werden die kleinen Felder voll
        elif turntable:
            turntable = max(3, min(12, turntable))
            elevation = 25.0 if elevation in (None, "") else float(elevation)
            views = [{"label": f"azimuth {round(i * 360 / turntable)}", "azimuth": i * 360 / turntable, "elevation": elevation} for i in range(turntable)]
        else:
            views = [_view(v) for v in (_items(args.get("views")) or ["iso"])]
            if len(views) > 4:
                return {"ok": False, "error": "At most 4 views at once (or use overview / turntable for many small pictures in one)."}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    labels = True if args.get("labels") is None else _yes(args.get("labels"))
    aim: Any = None
    wanted_lines = args.get("aim_lines")
    if wanted_lines not in (None, "", False):
        if wanted_lines is True or str(wanted_lines).strip().lower() in ("all", "true", "yes"):
            aim = "all"
        else:
            chosen, error = resolve(wanted_lines, _state())
            if error:
                return {"ok": False, "error": error}
            aim = [fx.id for fx in chosen]
    glow = mode == "plan" if args.get("glow") is None else _yes(args.get("glow"))
    light: Dict[str, float] = {}
    for key, (low, high) in PICTURE_LIGHT.items():
        if args.get(key) not in (None, ""):
            try:
                light[key] = max(low, min(high, float(args[key])))
            except (TypeError, ValueError):
                return {"ok": False, "error": f"'{key}' is a number from {low} to {high}."}
    answer = await sim_shot.request("render", {"mode": mode, "views": views, "sheet": bool(turntable), "overview": overview, "labels": labels, "glow": glow, "light": light, "aim": aim})
    if not answer.get("ok"):
        return answer
    images = [i for i in answer.get("images", []) if isinstance(i, dict) and str(i.get("data", "")).startswith("data:image/")]
    if not images:
        return {"ok": False, "error": "The 3D view returned no picture."}
    pictures = []
    for image in images[:4]:
        header, _, data = image["data"].partition(",")
        pictures.append((header[5:].split(";")[0], data))
    cameras = [c for c in (answer.get("cameras") or []) if isinstance(c, dict)][:12]
    out = {"ok": True, "mode": mode, "pictures": [str(i.get("label", ""))[:200] for i in images[:4]], "cameras": cameras,
           "notes": [str(n)[:200] for n in answer.get("notes", [])][:6]}
    if overview:
        out["layout"] = "One picture with 3x3 tiles, listed in 'cameras' row by row. Tiles lie like a plan seen from above: audience side at the bottom, upstage at the top, +X to the right."
    if aim:
        out["aims"] = _aim_rows(answer.get("aims"))
    out["_images"] = pictures
    return out


def _aim_rows(aims: Any) -> List[Dict[str, Any]]:
    """Trefferpunkte der Ziellinien mit den Nummern der Scheinwerfer."""
    st = _state()
    rows = [{"fixture": st.fixtures[a["id"]].fid, "points_at": a.get("point"), "hits": a.get("on") or "nothing (into the air)"}
            for a in (aims or []) if isinstance(a, dict) and a.get("id") in st.fixtures]
    return sorted(rows, key=lambda r: r["fixture"] or 0)


async def _aim_fixtures(args: Dict[str, Any], ctx: ToolContext) -> Any:
    store, st = sim_stages.store, _state()
    store.ensure()
    target = args.get("target")
    if isinstance(target, str):
        hits, _ = _match_objects([target])
        if not hits:
            target = _items(target)
        else:
            obj = hits[0]
            target = [obj["position"][0], obj["position"][1], obj["position"][2] + obj["size"][2]]          # Oberseite des Objekts
    if not (isinstance(target, list) and len(target) == 3):
        return {"ok": False, "error": "'target' is a point [x, y, z] in metres or the name of a stage object."}
    fixtures, error = resolve(args.get("fixtures"), st)
    if error:
        return {"ok": False, "error": error}
    missing = [fx.fid for fx in fixtures if fx.id not in store.layout]
    fixtures = [fx for fx in fixtures if fx.id in store.layout]
    if not fixtures:
        return {"ok": False, "error": "None of these fixtures is on the 3D stage. Place them first (place_fixtures)."}
    answer = await sim_shot.request("aim", {"fixtures": [fx.id for fx in fixtures], "target": [float(v) for v in target]})
    if not answer.get("ok"):
        return answer
    by_id = {str(r.get("id")): r for r in answer.get("results", []) if isinstance(r, dict)}
    results, cannot = [], []
    for fx in fixtures:
        r = by_id.get(fx.id)
        if r is None:
            cannot.append(fx.fid)
            continue
        results.append({"fixture": fx.fid, "pan": round(float(r["pan"]), 2), "tilt": round(float(r["tilt"]), 2), "distance_m": round(float(r["distance"]), 2), "off_target_degrees": round(float(r["error"]), 1)})
    out: Dict[str, Any] = {"ok": True, "target": target, "values_in_percent": results}
    if cannot:
        out["cannot_aim"] = cannot
        out["why"] = "No pan / tilt or no 3D model of this fixture type."
    if missing:
        out["not_on_stage"] = missing
    apply = True if args.get("apply") is None else _yes(args.get("apply"))
    if apply and results:
        from app.ai.tools import base
        setter = base.get_tool("set_fixtures").handler
        for row in results:
            done = await setter({"fixtures": str(row["fixture"]), "pan": f"{row['pan']}%", "tilt": f"{row['tilt']}%"}, ctx)
            if isinstance(done, dict) and done.get("ok") is False:
                return done
        out["applied"] = "Set in the programmer (live). store_cue saves it; or put these pan / tilt values into create_cue."
    return out


# ------------------------------------------------------------------------------------------------------------------ Beschreibung der Parameter
_VEC = {"type": "array", "items": {"type": "number"}}
_OBJECTS = {"type": "array", "items": {"type": "object"}, "description":
            'New objects: [{"type": "box|cylinder|sphere|wedge|screen|model", "name": "Drum riser", "position": [x, y, z], "size": [w, d, h], "rotation": [0, 0, 0], "color": "#808080", '
            '"material": "matt|satin|glossy|metal|mirror", "model": "<file from list_stage_models>"}]. position = centre of the bottom face. A screen (LED wall, projection surface) also takes '
            '"media": "<name of a picture or video from list_media>", "fit": "stretch|contain|cover", "sync": "timecode|free", "start": "1:04" (timecode at which it begins), "loop", "muted", '
            '"emissive": false = only lit by lamps, "look": {"brightness": 0-300, "contrast", "saturation", "hue", "tint": "#rrggbb", "flip"}.'}
_CHANGES = {"type": "array", "items": {"type": "object"}, "description":
            '[{"object": "<id or name>", "position": [x, y, z] or "move": [dx, dy, dz], "size": [w, d, h], "rotation": [...], "color": "#rrggbb", "material": "...", "name": "..."}]. '
            'Screens also: "media" (name of a picture or video, "" = empty), "fit", "sync", "start", "loop", "muted", "emissive", "look".'}
_PLACE = {"type": "array", "items": {"type": "object"}, "description":
          '[{"fixture": 1 (or "1-6" or a group name), "position": [x, y, z], "step": [dx, 0, 0] (needed for several: distance from one to the next), "rotation": [0, 0, 0], "scale": 1, "hidden": false, "aim_line": true (show a line to where it points; may be given without position)}]'}

TOOLS = {
    "read_stage": (schema(), _read_stage),
    "stage_picture": (schema({
        "mode": {"type": "string", "description": "plan (default): bright working light, fixtures red, outlined and numbered - to check positions. live: the light as it is output right now (shown a bit brighter than in the 3D view, so the stage stays visible)."},
        "overview": {"type": "boolean", "description": "Best way to understand a stage: ONE picture with a 3x3 grid - the 8 sides seen from diagonally above around a top view in the middle, each tile labelled with its camera position."},
        "views": {"type": "array", "description": 'Instead of overview, up to 4 bigger pictures: names (front, audience, back, left, right, top, iso, iso_left) or {"azimuth": deg (0 = from the audience, 90 = from the right), "elevation": deg (90 = from above), '
                                                  '"zoom": 1.5 (closer), "target": [x, y, z]} or your own camera {"position": [x, y, z], "rotation": [pan, tilt, roll]} (pan 0 = looking upstage +Y, 90 = looking to +X; tilt -90 = straight down) '
                                                  'or {"position": [x, y, z], "target": [x, y, z]}; "fov": 10-110. Default: iso.'},
        "turntable": {"type": "integer", "description": "Instead of views: 3-12 pictures all around the stage (360 degrees) in one sheet."},
        "elevation": {"type": "number", "description": "Camera elevation for overview (default 35) or turntable (default 25)."},
        "labels": {"type": "boolean", "description": "Write the fixture numbers (the same as in list_fixtures) and object names into the picture (default true)."},
        "glow": {"type": "boolean", "description": "Cyan glowing outline around every fixture, visible even in the dark and behind objects (default: on in plan, off in live)."},
        "room_light": {"type": "number", "description": "Room light for THIS picture only, 0-500 percent: 0 = room light off (only lamps, outlines and numbers), 100 = dim, 300-500 = bright. Use it if a picture is too dark to read. Does not change the stage."},
        "haze": {"type": "number", "description": "Haze for THIS picture only, 0-100 percent (live mode): 0 = clear air, higher = light beams more visible. Default: the setting of the stage."},
        "exposure": {"type": "number", "description": "Camera brightness for THIS picture only, 50-200 (default 100)."},
        "aim_lines": {"type": "string", "description": 'Draw a line from fixtures to where they point right now, for THIS picture: "all", "1-6" or a group. The answer lists the hit points. Use it to check every aiming.'}}), _stage_picture),
    "list_stages": (schema(), _list_stages),
    "list_stage_models": (schema(), _list_stage_models),
    "add_stage_objects": (schema({"objects": _OBJECTS}, ["objects"]), _add_stage_objects),
    "change_stage_objects": (schema({"changes": _CHANGES}, ["changes"]), _change_stage_objects),
    "remove_stage_objects": (schema({"objects": {"type": "array", "items": {"type": "string"}, "description": "Ids or names."}, "all": {"type": "boolean"}}), _remove_stage_objects),
    "place_fixtures": (schema({"fixtures": _PLACE}, ["fixtures"]), _place_fixtures),
    "remove_fixtures_from_stage": (schema({"fixtures": {"type": "string", "description": 'Numbers, range or group, e.g. "1-6".'}, "all": {"type": "boolean"}}), _remove_fixtures_from_stage),
    "aim_fixtures": (schema({"fixtures": {"type": "string", "description": 'Moving heads on the stage: "all", "1-6", a group.'},
                             "target": {"description": "[x, y, z] in metres, or the name of a stage object (aims at its top)."},
                             "apply": {"type": "boolean", "description": "true (default): set pan / tilt in the programmer. false: only calculate the values."}}, ["fixtures", "target"]), _aim_fixtures),
    "set_stage_lighting": (schema({"work": {"type": "number", "description": "Working light in build mode, 0-100."}, "house": {"type": "number", "description": "Base light of the room, 0-500 (0 = black, 100 = dim room, 500 = as bright as the editor)."},
                                   "haze": {"type": "number", "description": "Fog density, 0-100."}, "exposure": {"type": "number", "description": "50-200."}, "bounce": {"type": "number", "description": "Reflected room light, 0-300."},
                                   "helpers": {"type": "boolean", "description": "Floor grid and axes in the view."},
                                   "aim_lines": {"type": "boolean", "description": "Show in the 3D view, permanently, a line from EVERY fixture to where it points (single fixtures: place_fixtures aim_line)."}}), _set_stage_lighting),
    "undo_stage": (schema(), _undo_stage),
    "new_stage": (schema({"name": {"type": "string"}, "discard_changes": {"type": "boolean"}}), _new_stage),
    "open_stage": (schema({"name": {"type": "string", "description": "Name of a saved stage."}, "discard_changes": {"type": "boolean"}}, ["name"]), _open_stage),
    "save_stage": (schema({"name": {"type": "string", "description": "Left out: the current name."}, "overwrite": {"type": "boolean", "description": "Replace ANOTHER stage of this name."}}), _save_stage),
}

TABLE = [
    ("read_stage", "stage", "read", "The 3D stage: all objects, which fixtures are placed where, which are missing, coordinate system and light settings. Read this before building."),
    ("stage_picture", "stage", "read", "Takes pictures of the 3D stage (own camera position, or a 3x3 overview from all sides) and returns them as images. Use it to check your work."),
    ("list_stages", "stage", "read", "Saved 3D stages and the current one."),
    ("list_stage_models", "stage", "read", "Own 3D models (STL) that can be put on the stage."),
    ("add_stage_objects", "stage", "write", "Builds the stage: boxes (platforms, walls, trusses), cylinders, spheres, wedges, screens and own 3D models."),
    ("change_stage_objects", "stage", "write", "Moves, resizes, rotates, recolours or renames stage objects; puts pictures and videos on screens."),
    ("place_fixtures", "stage", "write", "Puts patched fixtures (e.g. moving heads) on the 3D stage or moves them. Patch new ones first with add_fixtures."),
    ("remove_fixtures_from_stage", "stage", "write", "Takes fixtures off the 3D stage (they stay patched)."),
    ("aim_fixtures", "stage", "write", "Points moving heads at a spot of the stage: calculates pan / tilt from their real 3D models."),
    ("set_stage_lighting", "stage", "write", "Light settings of the 3D view: working light, base light, fog, exposure."),
    ("undo_stage", "stage", "write", "Takes back the last change you made to the 3D stage."),
    ("new_stage", "stage", "write", "Starts a new empty stage."),
    ("open_stage", "stage", "write", "Opens a saved stage."),
    ("save_stage", "stage", "write", "Saves the stage as a file."),
    ("remove_stage_objects", "stage", "critical", "Removes objects from the stage."),
]
