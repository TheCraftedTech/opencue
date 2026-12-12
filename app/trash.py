# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Papierkorb: was der Nutzer (oder die KI) im Programm loescht, wird zuerst nur verschoben und erst nach KEEP_DAYS Tagen wirklich geloescht.

Ablage: <Datenordner>/trash/<id>/ mit info.json (was, woher, WANN verschoben) und den verschobenen Dateien. Die Zeit steht in info.json - das Aenderungsdatum der Datei
sagt nichts darueber, wann sie in den Papierkorb kam. Geraeumt wird beim Programmstart und beim Ansehen des Papierkorbs (purge_expired).

  discard(kind, name, files, extra)   Dateien in einen neuen Eintrag verschieben  (die Loesch-Stellen des Programms rufen das statt unlink)
  entries() / restore(id) / delete(id) / empty()
  GET  /api/trash                     Eintraege
  POST /api/trash/restore|delete      {"ids": [...]}
  POST /api/trash/empty

Wiederherstellen ueberschreibt nie etwas: ist der Name inzwischen wieder vergeben, kommt die Datei als "Name (2)" zurueck.
Geloescht wird ausschliesslich innerhalb des trash-Ordners, und nur Ordner mit gueltiger Id UND lesbarer info.json.
"""
from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app import paths as _paths

logger = logging.getLogger("opencue.trash")
router = APIRouter()

KEEP_DAYS = 7
FOLDER = "trash"
INFO = "info.json"
_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}$")
_lock = threading.RLock()

# Ordner im Datenordner -> Art (fuer Loeschen ueber den OpenCue-Explorer und fuer die Anzeige)
_FOLDER_KINDS = {"showfiles": "shows", "layouts": "layouts", "stages": "stages", "models": "models", "effects": "effects", "themes": "themes",
                 "controller": "controller",
                 "fixtures": "fixtures", "notebook": "notebook", "chats": "assistant", "backups": "backups"}


class TrashError(Exception):
    def __init__(self, code: str, message: str = "", status: int = 400) -> None:
        super().__init__(message or code)
        self.code, self.message, self.status = code, message or code, status


def folder() -> Path:
    return Path(_paths.get_data_root()) / FOLDER


def kind_of(path: Path) -> str:
    """Art einer Datei im Datenordner ("file" / "folder" fuer alles andere)."""
    try:
        parts = path.resolve().relative_to(Path(_paths.get_data_root()).resolve()).parts
    except (OSError, ValueError):
        parts = ()
    if len(parts) == 2 and parts[0] in _FOLDER_KINDS and path.is_file():
        return _FOLDER_KINDS[parts[0]]
    return "folder" if path.is_dir() else "file"


def inside_trash(path: Path) -> bool:
    try:
        base, target = folder().resolve(), path.resolve()
    except OSError:
        return False
    return target == base or base in target.parents


# ------------------------------------------------------------------------------------------------------------------ Orte merken
def _origin(path: Path) -> Dict[str, str]:
    """Woher eine Datei kam: relativ zum Datenordner (der kann verlegt werden), sonst zum Protokoll-Ordner."""
    target = path.resolve()
    for area, base in _areas():
        try:
            return {"area": area, "rel": target.relative_to(base).as_posix()}
        except ValueError:
            continue
    raise TrashError("outside", "Only files of the OpenCue data folder can go to the trash.", 403)


def _areas() -> List[Tuple[str, Path]]:
    areas = [("data", Path(_paths.get_data_root()).resolve())]
    try:
        from app import logsetup
        areas.append(("logs", Path(logsetup.log_dir()).resolve()))
    except Exception:                                        # noqa: BLE001
        pass
    return areas


def _target_of(origin: Dict[str, str]) -> Path:
    base = dict(_areas()).get(str(origin.get("area")))
    rel = str(origin.get("rel") or "")
    parts = [p for p in rel.split("/") if p]
    if base is None or not parts or any(p in (".", "..") or ":" in p or "\\" in p for p in parts):
        raise TrashError("bad_entry", "The trash entry is damaged.")
    return base.joinpath(*parts)


def _size_of(path: Path) -> int:
    try:
        if path.is_file():
            return path.stat().st_size
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    except OSError:
        return 0


# ------------------------------------------------------------------------------------------------------------------ Hineinlegen
def _new_entry() -> Path:
    base = folder()
    base.mkdir(parents=True, exist_ok=True)
    while True:
        entry = base / (time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(4))
        try:
            entry.mkdir()
            return entry
        except FileExistsError:
            continue


def _move(source: Path, target: Path) -> None:
    """Verschieben ohne halbe Ergebnisse: gesperrte Dateien bleiben, wo sie sind (shutil.move wuerde dann erst kopieren und am Loeschen scheitern)."""
    try:
        os.rename(source, target)
    except OSError as exc:
        if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != 17:      # nur ueber Laufwerksgrenzen kopieren
            raise
        shutil.move(str(source), str(target))


def _write_info(entry: Path, info: Dict[str, Any]) -> None:
    partial = entry / (INFO + ".part")
    partial.write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(partial, entry / INFO)


def discard(kind: str, name: str, files: Iterable[Path] = (), extra: Optional[Dict[str, Any]] = None) -> str:
    """Verschiebt die Dateien / Ordner in einen neuen Eintrag. Die erste ist die Hauptdatei. Gibt die Id zurueck. Wirft OSError, wenn die Hauptdatei sich nicht bewegen
    laesst (dann bleibt alles, wo es war). Ohne Dateien entsteht ein Eintrag, der nur aus `extra` besteht (z. B. ein Medium, dessen Datei eine andere Show noch braucht)."""
    sources = [Path(p) for p in files if Path(p).exists()]
    origins = [_origin(p) for p in sources]
    with _lock:
        entry = _new_entry()
        info: Dict[str, Any] = {"id": entry.name, "kind": kind, "name": str(name), "deleted_at": time.time(), "files": [], "extra": extra or {}}
        try:
            for index, (source, origin) in enumerate(zip(sources, origins)):
                stored = f"{index}-{source.name}"[:200]
                is_dir, size = source.is_dir(), _size_of(source)
                try:
                    _move(source, entry / stored)
                except OSError:
                    if index == 0:
                        raise
                    logger.warning("[TRASH] %s could not be moved", source.name)
                    continue
                info["files"].append({"stored": stored, "dir": is_dir, "size": size, **origin})
                _write_info(entry, info)                            # nach jedem Schritt: ein Absturz laesst keine namenlose Datei zurueck
            _write_info(entry, info)
        except OSError:
            if not info["files"]:
                _remove_entry_dir(entry)
            raise
    logger.info("[TRASH] %s '%s' moved to the trash (%s)", kind, name, entry.name)
    return entry.name


# ------------------------------------------------------------------------------------------------------------------ Lesen und raeumen
def _entry_dir(entry_id: str) -> Path:
    if not isinstance(entry_id, str) or not _ID.match(entry_id):
        raise TrashError("not_found", "No such entry in the trash.", 404)
    entry = folder() / entry_id
    if not entry.is_dir():
        raise TrashError("not_found", "No such entry in the trash.", 404)
    return entry


def _read_info(entry: Path) -> Optional[Dict[str, Any]]:
    try:
        info = json.loads((entry / INFO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict) or not isinstance(info.get("deleted_at"), (int, float)) or not isinstance(info.get("files"), list):
        return None
    return info


def _remove_entry_dir(entry: Path) -> None:
    """Einen Eintrag endgueltig entfernen. Nur ein direkter Unterordner von trash mit gueltiger Id."""
    if not _ID.match(entry.name) or entry.resolve().parent != folder().resolve():
        raise TrashError("bad_entry", "Not a trash entry.")
    shutil.rmtree(entry)


def _all() -> List[Tuple[Path, Dict[str, Any]]]:
    base = folder()
    if not base.is_dir():
        return []
    found = []
    for entry in base.iterdir():
        if entry.is_dir() and _ID.match(entry.name):
            info = _read_info(entry)
            if info is not None:
                found.append((entry, info))
    found.sort(key=lambda pair: pair[1]["deleted_at"], reverse=True)
    return found


def entries() -> List[Dict[str, Any]]:
    with _lock:
        now = time.time()
        out = []
        for entry, info in _all():
            expires = info["deleted_at"] + KEEP_DAYS * 86400
            first = info["files"][0] if info["files"] else {}
            out.append({"id": entry.name, "kind": str(info.get("kind", "file")), "name": str(info.get("name", "")), "deleted_at": int(info["deleted_at"]),
                        "expires_at": int(expires), "days_left": max(0, int((expires - now + 86399) // 86400)),
                        "size": sum(int(f.get("size", 0) or 0) for f in info["files"]), "files": len(info["files"]), "was": str(first.get("rel", ""))})
        return out


def purge_expired(now: Optional[float] = None) -> int:
    """Alles, was laenger als KEEP_DAYS im Papierkorb liegt, endgueltig loeschen. Rueckgabe: Anzahl."""
    limit = (time.time() if now is None else now) - KEEP_DAYS * 86400
    removed = 0
    with _lock:
        for entry, info in _all():
            if info["deleted_at"] <= limit:
                try:
                    _remove_entry_dir(entry)
                    removed += 1
                except (OSError, TrashError) as exc:
                    logger.warning("[TRASH] %s could not be removed: %s", entry.name, exc)
    if removed:
        logger.info("[TRASH] %d old entr%s removed for good", removed, "y" if removed == 1 else "ies")
    return removed


def delete(entry_id: str) -> None:
    with _lock:
        _remove_entry_dir(_entry_dir(entry_id))


def empty() -> int:
    with _lock:
        found = _all()
        for entry, _info in found:
            _remove_entry_dir(entry)
        return len(found)


# ------------------------------------------------------------------------------------------------------------------ Wiederherstellen
def _free_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    if path.is_dir():
        stem, suffix = path.name, ""
    n = 2
    while True:
        candidate = path.with_name(f"{stem} ({n}){suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def _digest(path: Path) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def _rewrite_name(path: Path, key: str, value: str) -> None:
    """Der Anzeigename steht auch in der Datei (Show, Layout, Buehne, Farbprofil): bei "Name (2)" mitaendern."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and key in data:
            data[key] = value
            partial = path.with_name("." + path.name + ".part")
            partial.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(partial, path)
    except (OSError, ValueError):
        pass


def _json_value(path: Path, key: str) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return str(data.get(key, "")) if isinstance(data, dict) else ""
    except (OSError, ValueError):
        return ""


_NAME_KEY = {"shows": "showfile_name", "layouts": "name", "stages": "name", "themes": "name", "controller": "name"}


def _names_in(directory: Path, key: str) -> set:
    return {_json_value(p, key).lower() for p in directory.glob("*.json")} if directory.is_dir() else set()


def restore_media_file(media_id: str) -> bool:
    """Fehlt die Kopie eines Mediums, aber sie liegt in einem Papierkorb-Eintrag (auch eines anderen): zurueckholen (kopieren)."""
    from app import media_store
    target = media_store.path_for(media_id)
    if target is None or target.is_file():
        return target is not None
    for entry, info in _all():
        for item in info["files"]:
            if item.get("rel", "").rsplit("/", 1)[-1] == media_id:
                source = entry / str(item.get("stored", ""))
                if source.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
                    return True
    return False


def restore(entry_id: str) -> Dict[str, Any]:
    """Zurueck an den alten Ort. Rueckgabe: {kind, name, renamed, note?, extra}. Nie wird etwas ueberschrieben."""
    with _lock:
        entry = _entry_dir(entry_id)
        info = _read_info(entry)
        if info is None:
            raise TrashError("bad_entry", "The trash entry is damaged.")
        kind, name = str(info.get("kind", "file")), str(info.get("name", ""))
        result: Dict[str, Any] = {"id": entry_id, "kind": kind, "name": name, "renamed": False, "extra": info.get("extra") or {}}
        for index, item in enumerate(info["files"]):
            source = entry / str(item.get("stored", ""))
            if source.parent != entry or not source.exists():
                if index == 0:
                    raise TrashError("bad_entry", "The file is missing from the trash.")
                continue
            target = _target_of(item)
            if target.exists() and source.is_file() and target.is_file() and _digest(source) == _digest(target):
                if index == 0:
                    result["note"] = "already_there"
                continue                                              # genau diese Datei ist schon wieder da
            if index == 0:
                key = _NAME_KEY.get(kind) if source.is_file() else None
                inner = _json_value(source, key) if key else ""
                taken = _names_in(target.parent, key) if inner else set()
                free, n = inner, 2
                while free and free.lower() in taken:
                    free, n = f"{inner} ({n})", n + 1
                wanted, target = target, _free_path(target)
                target.parent.mkdir(parents=True, exist_ok=True)
                _move(source, target)
                if free != inner:
                    _rewrite_name(target, key, free)
                    result["name"] = free
                elif target != wanted and not key:
                    result["name"] = target.stem
                result["renamed"] = target != wanted or result["name"] != name
                result["path"] = str(target)
                result["file"] = target.name
            else:
                if target.exists():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                _move(source, target)
        _remove_entry_dir(entry)
    logger.info("[TRASH] %s '%s' restored", kind, result["name"])
    return result


async def _after_restore(result: Dict[str, Any]) -> None:
    """Was ausser der Datei noch dazugehoert, und alle Oberflaechen sagen Bescheid."""
    kind, extra = result["kind"], result.get("extra") or {}
    from app import file_manager, notebook
    from app.state_manager import state
    if kind == "media":
        meta = extra.get("media")
        if isinstance(meta, dict) and meta.get("id"):
            await asyncio.to_thread(restore_media_file, meta["id"])
            if extra.get("in_show", True):
                state.add_media(dict(meta))                       # zurueck in die Medienliste der GELADENEN Show
    elif kind == "shows" and result.get("path"):
        from app import media_store
        for media_id in await asyncio.to_thread(media_store.ids_in_showfile, result["path"]):
            await asyncio.to_thread(restore_media_file, media_id)
    elif kind == "effects" and extra.get("favorite") and result.get("file"):
        stem = Path(result["file"]).stem
        if stem not in state.fx_favorites:
            state.toggle_fx_favorite(stem)
    if kind == "notebook":
        await notebook.announce_reload()
    elif kind == "assistant":
        from app.ai.routes import announce_chats
        await announce_chats()
    elif kind in file_manager.LIST_KINDS:
        await file_manager._announce(kind)


async def restore_and_announce(entry_id: str) -> Dict[str, Any]:
    result = await asyncio.to_thread(restore, entry_id)
    await _after_restore(result)
    result.pop("extra", None)
    result.pop("path", None)
    return result


# ------------------------------------------------------------------------------------------------------------------ Schnittstelle
def _ids(body: Any) -> List[str]:
    ids = body.get("ids") if isinstance(body, dict) else None
    return [str(i) for i in ids] if isinstance(ids, list) else []


@router.get("/api/trash")
async def api_list() -> JSONResponse:
    await asyncio.to_thread(purge_expired)
    return JSONResponse({"ok": True, "keep_days": KEEP_DAYS, "path": str(folder()), "rows": await asyncio.to_thread(entries)})


@router.post("/api/trash/restore")
async def api_restore(request: Request) -> JSONResponse:
    done, failed = [], []
    for entry_id in _ids(await request.json()):
        try:
            done.append(await restore_and_announce(entry_id))
        except TrashError as exc:
            failed.append({"id": entry_id, "error": exc.code, "message": exc.message})
        except OSError as exc:
            failed.append({"id": entry_id, "error": "write_failed", "message": str(exc)})
    return JSONResponse({"ok": not failed, "restored": done, "failed": failed})


@router.post("/api/trash/delete")
async def api_delete(request: Request) -> JSONResponse:
    done, failed = 0, []
    for entry_id in _ids(await request.json()):
        try:
            await asyncio.to_thread(delete, entry_id)
            done += 1
        except TrashError as exc:
            failed.append({"id": entry_id, "error": exc.code, "message": exc.message})
        except OSError as exc:
            failed.append({"id": entry_id, "error": "write_failed", "message": str(exc)})
    return JSONResponse({"ok": not failed, "deleted": done, "failed": failed})


@router.post("/api/trash/empty")
async def api_empty() -> JSONResponse:
    try:
        return JSONResponse({"ok": True, "deleted": await asyncio.to_thread(empty)})
    except OSError as exc:
        return JSONResponse({"ok": False, "error": "write_failed", "message": str(exc)}, status_code=500)
