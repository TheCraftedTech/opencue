# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen zum Loeschen von Dateien und zum Papierkorb (app/trash.py).

Die KI loescht nie endgueltig: jede Loesch-Funktion benutzt denselben Weg wie die Oberflaeche, die Datei liegt danach 7 Tage im Papierkorb. Den Papierkorb leeren oder
einen Eintrag endgueltig entfernen kann nur der Nutzer selbst. Je Dateiart eine eigene Funktion in ihrem Bereich, damit jede einzeln freigegeben werden kann."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List

from app.ai.tools.base import ToolContext, schema
from app.mcp import common

KEPT = "In the trash for 7 days: restore_from_trash brings it back."


def _names(args: Dict[str, Any]) -> List[str]:
    raw = common.decoded(args.get("names"))
    raw = raw if isinstance(raw, list) else [raw]
    names = [str(n).strip() for n in raw if str(n or "").strip()]
    if not names:
        raise ValueError("Give 'names': what to delete.")
    return names


def _find(rows: List[Dict[str, Any]], wanted: str, what: str) -> Dict[str, Any]:
    """Genau ein Eintrag zu einem Namen oder Dateinamen (nie raten, wenn mehrere passen)."""
    low = wanted.lower()
    hits = [r for r in rows if str(r["id"]).lower() == low]
    hits = hits or [r for r in rows if str(r["name"]).lower() == low or Path(str(r["id"])).stem.lower() == low]
    if not hits:
        known = ", ".join(sorted(str(r["name"]) for r in rows)[:30])
        raise ValueError(f"There is no {what} '{wanted}'." + (f" There are: {known}" if known else ""))
    if len(hits) > 1:
        raise ValueError(f"'{wanted}' fits {len(hits)} entries - give the exact file name: " + ", ".join(str(r["id"]) for r in hits))
    return hits[0]


async def _each(args: Dict[str, Any], kind: str, what: str, remove: Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]) -> Dict[str, Any]:
    from app import file_manager
    rows = [r for r in await asyncio.to_thread(file_manager.rows, kind) if not r.get("builtin")]
    targets = [_find(rows, name, what) for name in _names(args)]               # erst alle finden, dann loeschen
    deleted, failed = [], []
    for row in targets:
        try:
            result = await remove(row)
        except Exception as exc:                                              # noqa: BLE001
            result = {"error": getattr(exc, "message", str(exc))}
        error = result.get("error") if result.get("ok") is not True else None
        if error:
            failed.append({"name": row["name"], "error": result.get("message") or error})
        else:
            deleted.append(row["name"])
    if deleted:
        await file_manager._announce(kind)
    return {"ok": not failed, "deleted": deleted, **({"failed": failed} if failed else {}), **({"note": KEPT} if deleted else {})}


async def _delete_layout(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server

    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        return common.reply(await server.delete_layout(common.Request({"filename": row["id"]})))
    return await _each(args, "layouts", "layout", remove)


async def _delete_stage(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import sim_stages

    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        return common.reply(await sim_stages.delete_stage(common.Request({"filename": row["id"]})))
    return await _each(args, "stages", "stage", remove)


async def _delete_stage_model(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import sim_models

    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        return await asyncio.to_thread(sim_models.delete, row["id"])           # ein Modell auf der geladenen Buehne wird abgelehnt
    return await _each(args, "models", "3D model", remove)


async def _delete_media(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server

    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        return common.reply(await server.media_delete(row["id"]))
    return await _each(args, "media", "medium", remove)


async def _delete_effect_script(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server

    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        return common.reply(await server.delete_effect(Path(row["id"]).stem))
    return await _each(args, "effects", "effect script", remove)


async def _delete_fixture_type(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server

    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        result = common.reply(await server.library_uninstall(Path(row["id"]).stem))
        return result
    return await _each(args, "fixtures", "fixture type", remove)


async def _delete_color_profile(args: Dict[str, Any], ctx: ToolContext) -> Any:
    async def remove(row: Dict[str, Any]) -> Dict[str, Any]:
        await common.ui("delete_theme_profile", {"name": row["name"]})
        return {"ok": True}
    return await _each(args, "themes", "colour profile", remove)


async def _delete_note(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import notebook
    threads = [{"id": t["id"], "name": t.get("title") or t["id"]} for t in await asyncio.to_thread(notebook.list_threads)]
    targets = [_find(threads, name, "chat or note") for name in _names(args)]
    for row in targets:
        await asyncio.to_thread(notebook.delete, row["id"])
        await notebook._srv().event_bus.broadcast({"type": "notebook_event", "payload": {"op": "deleted", "id": row["id"], "by": "mcp-assistant"}})
    return {"ok": True, "deleted": [r["name"] for r in targets], "note": KEPT}


# ------------------------------------------------------------------------------------------------------------------ Papierkorb
def _when(ts: Any) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


async def _list_trash(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import trash
    await asyncio.to_thread(trash.purge_expired)
    rows = await asyncio.to_thread(trash.entries)
    return {"ok": True, "keep_days": trash.KEEP_DAYS, "count": len(rows),
            "entries": [{"id": r["id"], "kind": r["kind"], "name": r["name"], "deleted": _when(r["deleted_at"]), "days_left": r["days_left"], "bytes": r["size"]} for r in rows[:200]],
            "note": "Newest first. Only the user can empty the trash."}


async def _restore_from_trash(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import trash
    raw = common.decoded(args.get("ids"))
    wanted = [str(i) for i in (raw if isinstance(raw, list) else [raw]) if str(i or "").strip()]
    if not wanted:
        raise ValueError("Give 'ids' from list_trash.")
    restored, failed = [], []
    for entry_id in wanted:
        try:
            result = await trash.restore_and_announce(entry_id)
            restored.append({k: result.get(k) for k in ("kind", "name", "renamed", "file", "note") if result.get(k) not in (None, False)})
        except trash.TrashError as exc:
            failed.append({"id": entry_id, "error": exc.message})
        except OSError as exc:
            failed.append({"id": entry_id, "error": str(exc)})
    return {"ok": not failed, "restored": restored, **({"failed": failed} if failed else {})}


def _schema(what: str) -> Dict[str, Any]:
    return schema({"names": {"type": "array", "items": {"type": "string"}, "description": f"Names (or file names) of the {what}."}}, ["names"])


TOOLS = {
    "delete_layout": (_schema("layouts (list_layouts)"), _delete_layout),
    "delete_stage": (_schema("saved stages (list_stages)"), _delete_stage),
    "delete_stage_model": (_schema("3D models (list_stage_models)"), _delete_stage_model),
    "delete_media": (_schema("media files (list_media)"), _delete_media),
    "delete_effect_script": (_schema("own effect scripts (list_effect_scripts)"), _delete_effect_script),
    "delete_fixture_type": (_schema("installed fixture types (list_fixture_types)"), _delete_fixture_type),
    "delete_color_profile": (_schema("own colour profiles"), _delete_color_profile),
    "delete_note": (_schema("chats or notes (read_notes)"), _delete_note),
    "list_trash": (schema(), _list_trash),
    "restore_from_trash": (schema({"ids": {"type": "array", "items": {"type": "string"}, "description": "Entry ids from list_trash."}}, ["ids"]), _restore_from_trash),
}

TABLE = [
    ("delete_layout", "layout", "critical", "Deletes saved layouts (they go to the trash for 7 days)."),
    ("delete_stage", "stage", "critical", "Deletes saved 3D stages (trash). The stage on screen stays as an unsaved copy."),
    ("delete_stage_model", "stage", "critical", "Deletes own 3D models that are not on the loaded stage (trash)."),
    ("delete_media", "timeline", "critical", "Removes media (audio, video, images) from the show; the file goes to the trash."),
    ("delete_effect_script", "scripts", "critical", "Deletes own effect scripts (trash). Running effects of the script stop."),
    ("delete_fixture_type", "library", "critical", "Removes fixture types the show does not use from the library (trash)."),
    ("delete_color_profile", "settings", "critical", "Deletes own colour profiles (trash)."),
    ("delete_note", "notes", "critical", "Deletes whole chats or notes of the Chat & Notes panel (trash)."),
    ("list_trash", "trash", "read", "What is in the trash: deleted files of the last 7 days, with their ids and the days left."),
    ("restore_from_trash", "trash", "write", "Brings deleted files back from the trash. Nothing is overwritten (a taken name gets ' (2)')."),
]
