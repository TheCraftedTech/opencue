# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer die Ansicht "Layout" der Scheinwerferauswahl (freie Kacheln in einem 2D-Raster, gehoert zur Show): ansehen und anordnen.

Geschrieben wird ueber dieselben Nachrichten wie aus dem Fenster (common.ui), damit Strg+Z und alle Geraete mitbekommen, was sich aendert."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from app import sim_stages
from app.ai.tools.base import ToolContext, schema
from app.ai.tools.selection import resolve
from app.mcp import common

SHAPES = ("row", "column", "grid", "circle", "arc")
ABOUT = ("One unit is one tile; x grows to the right, y grows DOWNWARDS, negative values are allowed. Convention: arrange it like a plan of the stage seen from above, "
         "audience at the bottom (larger y). Tiles must be at least 1 apart in x or y unless overlap is on.")


def _state():
    from app.state_manager import state
    return state


def _yes(value: Any) -> bool:
    return value is True or str(value).strip().lower() in ("true", "1", "yes")


def _list(value: Any) -> List[Any]:
    value = common.decoded(value)
    return value if isinstance(value, list) else ([value] if value not in (None, "") else [])


def _positions() -> Dict[str, Tuple[float, float]]:
    st = _state()
    st._ensure_layout_positions()
    return {fx.id: (float(fx.layout_x), float(fx.layout_y)) for fx in st.fixtures.values()}


def _map() -> Dict[str, Any]:
    st = _state()
    places = _positions()
    group_of = {i: name for name, members in st.groups.items() for i in members}
    rows = [{"fixture": fx.fid, "name": fx.name, "group": group_of.get(fx.id, ""), "x": places[fx.id][0], "y": places[fx.id][1]}
            for fx in sorted(st.fixtures.values(), key=lambda f: f.fid or 10 ** 9)]
    options = st.fixture_layout
    return {"fixtures": rows, "areas": [{k: v for k, v in view.items() if k != "id"} for view in options.get("views") or []],
            "snap": options.get("snap"), "overlap": bool(options.get("overlap"))}


async def _read_map(args: Dict[str, Any], ctx: ToolContext) -> Any:
    return {"ok": True, "about": "The free 2D map of the fixture selection (programmer panel, tab 'Layout'). Not the 3D stage. " + ABOUT, **_map()}


def _step(value: float) -> float:
    return round(value * 4) / 4                                     # feinstes Raster der Ansicht


def _shape(item: Dict[str, Any], count: int) -> List[Tuple[float, float]]:
    shape = str(item.get("shape") or "row").lower()
    if shape not in SHAPES:
        raise ValueError(f"'shape' is one of {', '.join(SHAPES)}.")
    x, y = float(item.get("x") or 0), float(item.get("y") or 0)
    gap = max(0.25, float(item.get("spacing") or 1))
    if shape == "row":
        return [(x + i * gap, y) for i in range(count)]
    if shape == "column":
        return [(x, y + i * gap) for i in range(count)]
    if shape == "grid":
        columns = max(1, int(item.get("columns") or math.ceil(math.sqrt(count))))
        return [(x + (i % columns) * gap, y + (i // columns) * gap) for i in range(count)]
    start = float(item.get("start_angle", 180 if shape == "arc" else -90))          # Winkel: 0 = rechts, 90 = unten
    end = float(item.get("end_angle", 360 if shape == "arc" else start + 360))
    parts = max(1, count - 1) if shape == "arc" else max(1, count)
    sweep = math.radians(abs(end - start)) or math.tau
    radius = float(item.get("radius") or max(1.5, gap * 1.2 * parts / sweep))
    angles = [math.radians(start + (end - start) * i / parts) for i in range(count)]
    return [(x + radius * math.cos(a), y + radius * math.sin(a)) for a in angles]


def _from_stage(fixtures: List[Any]) -> Dict[str, Tuple[float, float]]:
    """Wie die 3D-Buehne von oben: Publikum unten. Massstab so, dass die engsten Nachbarn eine Kachel Abstand haben (hoechstens 4 Kacheln je Meter)."""
    sim_stages.store.ensure()
    spots = {fx.id: sim_stages.store.layout[fx.id]["position"] for fx in fixtures if fx.id in sim_stages.store.layout}
    if not spots:
        raise ValueError("None of these fixtures is on the 3D stage.")
    flat = [(p[0], -p[1]) for p in spots.values()]
    gaps = [max(abs(a[0] - b[0]), abs(a[1] - b[1])) for i, a in enumerate(flat) for b in flat[i + 1:]]
    closest = min((g for g in gaps if g > 0.05), default=1.0)
    scale = max(0.25, min(4.0, 1.05 / closest))
    out: Dict[str, Tuple[float, float]] = {}
    for fixture_id, p in spots.items():
        x, y = _step(p[0] * scale), _step(-p[1] * scale)
        while any(abs(x - ox) < 1 and abs(y - oy) < 1 for ox, oy in out.values()):           # uebereinander haengende Geraete nebeneinander
            x += 1.0
        out[fixture_id] = (x, y)
    return out


def _overlaps(a: Tuple[float, float], b: Tuple[float, float]) -> bool:
    return abs(a[0] - b[0]) < 1.0 and abs(a[1] - b[1]) < 1.0


async def _arrange_map(args: Dict[str, Any], ctx: ToolContext) -> Any:
    st = _state()
    if not st.fixtures:
        return {"ok": False, "error": "The show has no fixtures yet."}
    done: List[str] = []
    overlap = _yes(args["overlap"]) if args.get("overlap") not in (None, "") else bool(st.fixture_layout.get("overlap"))
    current = _positions()
    wanted: Dict[str, Tuple[float, float]] = {}
    try:
        if _yes(args.get("from_stage")):
            wanted.update(_from_stage(list(st.fixtures.values())))
        for item in _list(args.get("places")):
            if not isinstance(item, dict):
                raise ValueError("Every entry of 'places' is an object with 'fixtures', 'x' and 'y'.")
            fixtures, error = resolve(item.get("fixtures", item.get("fixture")), st)
            if error:
                raise ValueError(error)
            for fx, (x, y) in zip(fixtures, _shape(item, len(fixtures))):
                wanted[fx.id] = (_step(x), _step(y))
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}

    moved_aside: List[Any] = []
    if wanted:
        if not overlap:
            names = {fx.id: fx.fid for fx in st.fixtures.values()}
            pairs = [(names[a], names[b]) for i, (a, pa) in enumerate(wanted.items()) for b, pb in list(wanted.items())[i + 1:] if _overlaps(pa, pb)]
            if pairs:
                return {"ok": False, "error": f"These fixtures would lie on top of each other: {pairs[:8]}. Use more spacing or other places. Nothing was moved."}
        final = dict(wanted)
        taken = list(wanted.values())
        rest = [i for i in current if i not in wanted]
        blocked = [i for i in rest if not overlap and any(_overlaps(current[i], p) for p in wanted.values())]
        taken += [current[i] for i in rest if i not in blocked]
        left = min(x for x, _ in wanted.values())
        below = max(y for _, y in taken) + 2 if taken else 0
        for index, fixture_id in enumerate(blocked):                      # wer im Weg liegt, kommt in eine Reihe darunter
            final[fixture_id] = (left + index % 10, below + index // 10)
            moved_aside.append(st.fixtures[fixture_id].fid)
        await common.ui("set_fixture_layout", {"positions": {i: [x, y] for i, (x, y) in final.items()}})
        done.append(f"{len(wanted)} fixtures placed")
    elif _yes(args.get("reset")):
        await common.ui("reset_fixture_layout", {})
        done.append("all fixtures back in rows by number")

    snap = args.get("snap")
    if snap not in (None, "") or args.get("overlap") not in (None, ""):
        await common.ui("set_fixture_layout_options", {"snap": snap if snap not in (None, "") else None, "overlap": overlap})
        done.append("grid options set")

    areas = _list(args.get("areas"))
    remove = {str(n).strip().lower() for n in _list(args.get("remove_areas"))}
    if areas or remove:
        views = [v for v in st.fixture_layout.get("views") or [] if v["name"].lower() not in remove]
        places = _positions()
        for area in areas:
            if not isinstance(area, dict) or not str(area.get("name") or "").strip():
                return {"ok": False, "error": "Every area needs a 'name' and either 'fixtures' or 'x' and 'y'."}
            name = str(area["name"]).strip()
            x, y = area.get("x"), area.get("y")
            if area.get("fixtures") not in (None, ""):
                fixtures, error = resolve(area["fixtures"], st)
                if error:
                    return {"ok": False, "error": error}
                xs, ys = [places[f.id][0] for f in fixtures], [places[f.id][1] for f in fixtures]
                x, y = (min(xs) + max(xs)) / 2 + 0.5, (min(ys) + max(ys)) / 2 + 0.5          # Mitte der Kacheln
            if x is None or y is None:
                return {"ok": False, "error": f"The area '{name}' needs 'fixtures' or 'x' and 'y'."}
            views = [v for v in views if v["name"].lower() != name.lower()] + [{"name": name, "x": x, "y": y, "zoom": area.get("zoom", 1)}]
        await common.ui("set_fixture_layout_views", {"views": views})
        done.append("areas saved")

    if _yes(args.get("show")):
        from app import server
        await server.event_bus.broadcast({"type": "fixture_view", "payload": {"view": "layout"}})
        done.append("open programmer panels switched to the Layout tab")
    if not done:
        return {"ok": False, "error": "Nothing to do: give places, from_stage, reset, areas, remove_areas, snap, overlap or show."}
    out: Dict[str, Any] = {"ok": True, "done": done, **_map()}
    if moved_aside:
        out["moved_out_of_the_way"] = moved_aside
    return out


TOOLS = {
    "read_fixture_map": (schema(), _read_map),
    "arrange_fixture_map": (schema({
        "places": {"type": "array", "items": {"type": "object"}, "description":
                   '[{"fixtures": "1-8" (numbers, range or group), "x": 0, "y": 0, "shape": "row|column|grid|circle|arc", "spacing": 1, "columns": 4 (grid), '
                   '"radius": 3 (circle/arc), "start_angle": 180, "end_angle": 360 (arc; 0 = right, 90 = down)}]. For row/column/grid x, y is the first tile, for circle/arc the centre.'},
        "from_stage": {"type": "boolean", "description": "Take the arrangement from the 3D stage seen from above (audience at the bottom). 'places' may then correct single fixtures."},
        "reset": {"type": "boolean", "description": "All fixtures back into rows by number."},
        "areas": {"type": "array", "items": {"type": "object"}, "description": 'Saved views to jump to: [{"name": "Front truss", "fixtures": "1-6" (centre of them) or "x"/"y", "zoom": 1}].'},
        "remove_areas": {"type": "array", "items": {"type": "string"}},
        "snap": {"type": "number", "description": "Grid of the view: 1, 0.5 or 0.25."},
        "overlap": {"type": "boolean", "description": "May tiles overlap?"},
        "show": {"type": "boolean", "description": "Switch the open programmer panels to the Layout tab so the user sees it."}}), _arrange_map),
}

TABLE = [
    ("read_fixture_map", "patch", "read", "The 'Layout' view of the fixture selection: where each fixture tile lies in the free 2D map, the saved areas and grid options."),
    ("arrange_fixture_map", "patch", "write", "Builds the 'Layout' view of the fixture selection: places fixtures in rows, columns, grids, circles or arcs (or like the 3D stage) and saves named areas. " + ABOUT),
]
