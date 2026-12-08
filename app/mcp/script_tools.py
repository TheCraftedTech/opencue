# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer die Effekt-Skripte des Effekt-Studios: auflisten, lesen, pruefen (mit Probelauf ohne Scheinwerfer) und speichern.

Gespeichert wird nur, was sich uebersetzen laesst und den Probelauf besteht. Ein Skript, das die KI in dieser Sitzung selbst angelegt hat, darf sie weiter verbessern; andere
Dateien ersetzt sie nur mit dem Schalter overwrite_effect_script. Skripte loeschen gibt es hier nicht."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

MAX_TEXT = 60_000
_written: Set[str] = set()                     # in dieser Sitzung selbst angelegt (Dateiname klein)


def _files() -> List[Dict[str, Any]]:
    from app import server
    from app.fx_script import registry
    registry.load(server._effect_sources())
    return registry.files()


def _find(name: Any) -> Dict[str, Any]:
    wanted = str(name or "").strip().lower().removesuffix(".fx")
    files = _files()
    hit = next((f for f in files if f["name"].lower() == wanted), None) or next((f for f in files if str(f.get("label", "")).lower() == wanted), None)
    if hit is None:
        raise ValueError(f"No effect script '{name}'. list_effect_scripts shows them.")
    return hit


async def _list_scripts(args: Dict[str, Any], ctx: ToolContext) -> Any:
    wanted = str(args.get("search") or "").strip().lower()
    rows = []
    for f in _files():
        if wanted and wanted not in f"{f['name']} {f.get('label', '')} {f.get('category', '')} {f.get('description', '')}".lower():
            continue
        row = {"name": f["name"], "category": f.get("category"), "description": str(f.get("description", ""))[:110]}
        if f.get("default"):
            row["shipped"] = True
        if not f.get("ok"):
            row["error"] = f"line {f.get('line')}: {f.get('message')}"
        rows.append(row)
    return {"ok": True, "count": len(rows), "scripts": rows[:150], "hint": "read_effect_script shows a script. Shipped scripts are good examples. The language: read_guide effect-studio."}


async def _read_script(args: Dict[str, Any], ctx: ToolContext) -> Any:
    found = _find(args.get("name"))
    return {"ok": True, "name": found["name"], "category": found.get("category"), "text": Path(found["path"]).read_text(encoding="utf-8")[:MAX_TEXT]}


def _pick(values: List[float], count: int = 11) -> List[float]:
    if len(values) <= count:
        return values
    return [values[round(i * (len(values) - 1) / (count - 1))] for i in range(count)]


def _run(name: str, text: str, params: Any, fixtures: Any, duration: Any, bpm: Any) -> Dict[str, Any]:
    """Pruefen und durchrechnen; knappe Fassung der Kurven."""
    from app.fx_script import FxScriptError, FxScriptRuntimeError, preview_script
    try:
        result = preview_script(name, text, params, fixtures or 4, duration or 4.0, bpm or 120.0)
    except FxScriptError as exc:
        return {"ok": False, "error": f"Line {exc.line}: {exc.message}", "line": exc.line}
    except (FxScriptRuntimeError, ValueError, TypeError) as exc:
        return {"ok": False, "error": f"The script stops while running: {exc}"}
    outputs: Dict[str, Any] = {}
    silent = []
    for out, rows in result["series"].items():
        low, high = min(min(r) for r in rows), max(max(r) for r in rows)
        if low == high:
            silent.append(f"{out} stays {low:g}")
        shown = sorted({0, len(rows) // 3, 2 * len(rows) // 3, len(rows) - 1})
        outputs[out] = {"min": low, "max": high, "fixtures": {str(i + 1): _pick(rows[i]) for i in shown}}
    times = _pick(result["times"])
    answer = {"ok": True, "category": result["category"], "calls_per_second": result["rate"], "settings": [{"name": v["name"], "min": v["min"], "max": v["max"], "default": v["default"]} for v in result["variables"]],
              "preview": {"fixtures_simulated": result["count"], "seconds": times, "outputs": outputs}}
    if silent:
        answer["warning"] = "Nothing changes over time: " + "; ".join(silent) + ". Is that intended?"
    return answer


async def _check_script(args: Dict[str, Any], ctx: ToolContext) -> Any:
    text = str(args.get("text") or "")
    if not text.strip() and args.get("name"):
        text = Path(_find(args["name"])["path"]).read_text(encoding="utf-8")
    if not text.strip() or len(text) > MAX_TEXT:
        return {"ok": False, "error": "Give the script as 'text' (or the 'name' of a saved one)."}
    return await asyncio.to_thread(_run, "check", text, common.decoded(args.get("settings")), args.get("fixtures"), args.get("seconds"), args.get("bpm"))


async def _save_script(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import paths, server
    name = server._script_file_name(args.get("name", ""))
    text = str(args.get("text") or "")
    if not name or not text.strip() or len(text) > MAX_TEXT:
        return {"ok": False, "error": "Give a file name and the script text."}
    checked = await asyncio.to_thread(_run, name, text, None, 4, 2.0, 120.0)
    if not checked["ok"]:
        return {"ok": False, "error": "Not saved. " + checked["error"]}
    exists = (paths.effects_dir() / f"{name}.fx").exists()
    if exists:
        if name.lower() not in _written:
            common.need("overwrite_effect_script", f"Replacing the existing script '{name}'")
        if not common.yes(args.get("overwrite")):
            return {"ok": False, "error": f"A script '{name}' exists. Use another name, or overwrite = true."}
    replies = await common.ui("fx_script_save", {"name": name, "text": text, "overwrite": exists})
    result = replies.get("fx_script_result") or {}
    if not result.get("saved"):
        return {"ok": False, "error": str(result.get("message") or "Saving failed.")}
    if not exists:
        _written.add(name.lower())
    checked.pop("preview", None)
    return {**checked, "saved": name, "replaced": exists, "running_now": result.get("active", 0),
            "next": "create_effect (type = the script name), then apply_effect on fixtures. The user finds it in the Effect Studio."}


_SCRIPT_TEXT = {"type": "string", "description": "The whole .fx script. Read the effect-studio guide before writing one."}

TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "list_effect_scripts": (schema({"search": {"type": "string"}}), _list_scripts),
    "read_effect_script": (schema({"name": {"type": "string"}}, ["name"]), _read_script),
    "check_effect_script": (schema({"text": _SCRIPT_TEXT, "name": {"type": "string", "description": "Instead of text: a saved script."},
                                    "fixtures": {"type": "integer", "description": "Simulated fixtures 1-16 (default 4)."}, "seconds": {"type": "number", "description": "Simulated time 0.5-20 (default 4)."},
                                    "settings": {"type": "object", "description": "Values for its settings."}, "bpm": {"type": "number", "description": "Beat for audio effects."}}), _check_script),
    "save_effect_script": (schema({"name": {"type": "string", "description": "File name without .fx."}, "text": _SCRIPT_TEXT, "overwrite": {"type": "boolean"}}, ["name", "text"]), _save_script),
}

TABLE = [
    ("list_effect_scripts", "scripts", "read", "Effect scripts (.fx) with category and description."),
    ("read_effect_script", "scripts", "read", "The source text of an effect script."),
    ("check_effect_script", "scripts", "read", "Compiles a script and runs it without lamps: errors with line, settings and the values over time. Use it until the script does what you want."),
    ("save_effect_script", "scripts", "write", "Saves an effect script that passes the check. Afterwards create_effect and apply_effect use it."),
]
