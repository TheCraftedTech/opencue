# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer Sicherungen, eigene 3D-Modelle, MVR (Austausch mit Planungsprogrammen) und das Panel Chat & Notizen. Nichts davon loescht etwas."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Dict, Tuple

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

AUTHOR, CID = "KI", "mcp-assistant"


def _file(value: Any, suffixes: Tuple[str, ...], limit_mb: int) -> Path:
    path = Path(str(value or "").strip().strip('"'))
    if not path.is_absolute() or path.suffix.lower() not in suffixes or not path.is_file():
        raise ValueError("Give the full path of a " + " / ".join(suffixes) + " file on the computer OpenCue runs on.")
    if path.stat().st_size > limit_mb * 1024 * 1024:
        raise ValueError("The file is too large.")
    return path


# ------------------------------------------------------------------------------------------------------------------ Sicherungen
def _when(ts: Any) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if isinstance(ts, (int, float)) else str(ts)


async def _list_backups(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import backups
    rows = await asyncio.to_thread(backups.manager.list_items)
    out = [{k: row.get(k) for k in ("id", "name", "taken_at", "reason", "size")} for row in rows[:40]]
    return {"ok": True, "backups": out, "note": "Newest first. OpenCue takes one before your first change."}


async def _create_backup(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import backups
    path = await backups.manager.take("manual", force=True)
    return {"ok": path is not None, "id": path.name if path else None, **({} if path else {"error": backups.manager.last_error or "No backup possible."})}


async def _restore_backup(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import backups, server
    path = backups.manager.path_of(str(args.get("id") or ""))
    if path is None:
        return {"ok": False, "error": "No backup with this id (list_backups)."}
    await backups.manager.take("before-restore")                              # der jetzige Stand geht nicht verloren
    info = await server.restore_backup_file(path)
    return {"ok": True, "restored": path.name, **(info if isinstance(info, dict) else {})}


# ------------------------------------------------------------------------------------------------------------------ 3D-Modelle und MVR
async def _import_stage_model(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import sim_models
    path = _file(args.get("path"), (".stl", ".obj"), 100)
    try:
        result = await asyncio.to_thread(sim_models.import_bytes, path.name, path.read_bytes())
    except sim_models.ModelError as exc:
        return {"ok": False, "error": str(getattr(exc, "message", exc))}
    await sim_models._announce()
    return {"ok": True, "model": result.get("name"), "already_there": result.get("status") == "identical", "next": "list_stage_models shows its size; add_stage_objects puts it on the stage."}


async def _export_mvr(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import mvr_export
    from app.state_manager import state
    target = Path(str(args.get("path") or "").strip().strip('"'))
    if not target.is_absolute() or target.suffix.lower() != ".mvr" or not target.parent.is_dir():
        return {"ok": False, "error": "Give the full path of the new .mvr file; its folder has to exist."}
    if target.exists():
        return {"ok": False, "error": "That file exists already. Use another name."}
    opts = mvr_export.clean_options({"name": target.stem, "unplaced": common.yes(args.get("include_unplaced_fixtures"))})
    try:
        data, report = await asyncio.to_thread(mvr_export.build, state, opts, None)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    await asyncio.to_thread(target.write_bytes, data)
    return {"ok": True, "path": str(target), "bytes": len(data), **{k: v for k, v in report.items() if k in ("fixtures", "objects", "warnings")}}


async def _import_mvr(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import mvr_import
    path = _file(args.get("path"), (".mvr",), 500)
    stage = str(args.get("stage") or "replace").lower()
    if stage not in ("replace", "add", "none"):
        return {"ok": False, "error": "'stage' is replace, add or none."}
    data = await asyncio.to_thread(path.read_bytes)
    job: Dict[str, Any] = {"state": "running", "phase": "start", "done": 0, "total": 0, "result": None, "error": None, "started": time.time()}
    fixtures = args.get("fixtures") is None or common.yes(args.get("fixtures"))
    await mvr_import._run_job(job, {"data": data, "filename": path.name}, stage, fixtures, mvr_import.clean_options({}))
    if job["state"] != "done":
        return {"ok": False, "error": str((job.get("error") or {}).get("message") or "Import failed.")}
    result = dict(job["result"])
    result["warnings"] = result.get("warnings", [])[:15]
    return result


# ------------------------------------------------------------------------------------------------------------------ Chat und Notizen
def _thread(name: Any) -> Dict[str, Any]:
    from app import notebook
    wanted = str(name or "").strip().lower()
    rows = notebook.list_threads()
    hit = [t for t in rows if t["id"].lower() == wanted] or [t for t in rows if str(t.get("title", "")).lower() == wanted]
    if len(hit) != 1:
        raise ValueError(f"No single chat or note '{name}'. read_notes without a name lists them.")
    return hit[0]


async def _read_notes(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import notebook
    if not args.get("name"):
        return {"ok": True, "entries": [{"id": t["id"], "kind": t["kind"], "title": t.get("title"), "preview": t.get("snippet") or (t.get("last") or {}).get("text")} for t in notebook.list_threads()[:60]]}
    thread = notebook._load(_thread(args["name"])["id"])
    if thread["kind"] == "note":
        return {"ok": True, "kind": "note", "title": thread.get("title"), "text": thread.get("body", "")[:20000]}
    return {"ok": True, "kind": "chat", "title": thread.get("title"), "messages": [{"author": m.get("author"), "text": m.get("text"), "time": _when(m.get("ts"))} for m in thread.get("messages", [])[-40:]]}


async def _write_note(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import notebook
    text = str(args.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "The text is missing."}
    try:
        if args.get("new_title"):
            thread = notebook.create("note", str(args["new_title"]), text)
            await notebook._announce("created", thread, by=CID)
            return {"ok": True, "created": thread.get("title")}
        found = _thread(args.get("name"))
        if found["kind"] == "chat":
            result = notebook.add_message(found["id"], AUTHOR, CID, text)
            await notebook._announce("message", result["thread"], message=result["message"])
            return {"ok": True, "posted_in": found.get("title")}
        notebook.append_body(found["id"], text)                              # anhaengen, nie ersetzen
        await notebook._announce("saved", notebook._load(found["id"]), by=CID)
        return {"ok": True, "appended_to": found.get("title")}
    except notebook.NotebookError as exc:
        return {"ok": False, "error": str(getattr(exc, "message", exc))}


TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "list_backups": (schema(), _list_backups),
    "create_backup": (schema(), _create_backup),
    "restore_backup": (schema({"id": {"type": "string"}}, ["id"]), _restore_backup),
    "import_stage_model": (schema({"path": {"type": "string", "description": "Full path of an .stl or .obj file on this computer."}}, ["path"]), _import_stage_model),
    "export_mvr": (schema({"path": {"type": "string", "description": "Full path of the new .mvr file."}, "include_unplaced_fixtures": {"type": "boolean"}}, ["path"]), _export_mvr),
    "import_mvr": (schema({"path": {"type": "string", "description": "Full path of an .mvr file on this computer."}, "stage": {"type": "string", "description": "replace (default) | add | none"},
                           "fixtures": {"type": "boolean", "description": "Patch the fixtures of the file (default true)."}}, ["path"]), _import_mvr),
    "read_notes": (schema({"name": {"type": "string", "description": "Title or id; left out: list all."}}), _read_notes),
    "write_note": (schema({"text": {"type": "string", "description": "Markdown."}, "name": {"type": "string", "description": "Existing chat or note: post a message / append."},
                           "new_title": {"type": "string", "description": "Instead: create a new note."}}, ["text"]), _write_note),
}

TABLE = [
    ("list_backups", "show", "read", "Backups of the show with time and reason."),
    ("create_backup", "show", "write", "Takes a backup of the show now (do it before a big change)."),
    ("restore_backup", "show", "critical", "Replaces the running show with a backup. The current state is backed up first."),
    ("import_stage_model", "stage", "write", "Copies an own 3D model (.stl / .obj) into the model library."),
    ("export_mvr", "patch", "write", "Writes fixtures and 3D stage into an MVR file for planning programs."),
    ("import_mvr", "patch", "critical", "Imports an MVR file: patches its fixtures and builds its stage. Changes a lot at once."),
    ("read_notes", "notes", "read", "The chats and notes of the panel 'Chat & Notes'."),
    ("write_note", "notes", "write", "Posts into a chat, appends to a note or creates a note (for example a checklist for the user)."),
]
