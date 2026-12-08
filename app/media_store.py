# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
media_store.py
Medien (Video/Audio) der Show: Ablage und Pruefung.

- Jedes Medium wird beim Hinzufuegen in den lokalen Ordner "media" im Datenordner KOPIERT (Dateiname = SHA-256 des Inhalts, ohne Endung): gleiche Datei = ein Eintrag,
  nichts liegt doppelt, ein Name kann nie auf andere Ordner zeigen. Es gibt kein Verknuepfen und kein Einbetten in die Showfile.
- Die Show kennt nur Metadaten (Id, Name, Typ, Groesse, Dauer). Die Bytes gehen nie in WebSocket-Schnappschuesse oder die Showfile; abgespielt wird ueber
  GET /api/media/<id> (mit Bereichsanfragen, damit Vor-/Zurueckspulen geht). Wer eine Show weitergibt, nimmt die Medien im Export-Paket (ZIP) mit (app/file_manager.py).
- BIBLIOTHEK: Alle Dateien im Medien-Ordner stehen in jeder Show zur Verfuegung (Dateimanager, Auswahl). Weil die Dateien nur ihre Pruefsumme heissen, merkt sich
  media/library.json Name, Art und Dauer (fehlt ein Eintrag, kommt er aus den gespeicherten Shows). Benutzt eine Show ein Medium, wird es in ihre Liste aufgenommen.
- Loeschen im Dateimanager nimmt die Datei wirklich weg (Papierkorb); eine Show zu loeschen laesst die Medien stehen.
- Dateitypen werden am Inhalt erkannt (Magic Bytes), nicht an der Endung.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app import paths as _paths

MAX_FILE_BYTES = 1024 * 1024 * 1024        # 1 GB: groesser wird nicht angenommen/verknuepft
ID_RE = re.compile(r"^[0-9a-f]{64}$")


def store_dir() -> Path:
    return _paths.FIXTURES_DIR.parent / "media"


def path_for(media_id: str) -> Optional[Path]:
    """Pfad der gespeicherten Datei - nur fuer eine gueltige ID (64 Hex-Zeichen), sonst None."""
    if not isinstance(media_id, str) or not ID_RE.match(media_id):
        return None
    return store_dir() / media_id
def file_path(meta: Dict[str, Any]) -> Optional[Path]:
    """Wo die Datei zu diesem Medium liegt: die Kopie im Medien-Ordner."""
    return path_for(str(meta.get("id", "")))
def sniff(head: bytes, filename: str = "") -> Optional[Tuple[str, str, str]]:
    """Erkennt Video/Audio/Bild am Dateianfang. Rueckgabe (mime, art, kuerzel) oder None.
    art: 'video' | 'audio' (bei mp4/ogg/webm nach Dateiendung/Marke; abgespielt wird immer in einem <video>-Element) | 'image' (PNG, JPEG, GIF, WebP - fuer Bildschirme in der 3D-Simulation;
    kein SVG: das koennte Skripte enthalten)."""
    ext = Path(filename).suffix.lower()
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return ("image/png", "image", "png")
    if head[:3] == b"\xff\xd8\xff":
        return ("image/jpeg", "image", "jpg")
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return ("image/gif", "image", "gif")
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ("image/webp", "image", "webp")
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        audio_brand = brand in (b"M4A ", b"M4B ", b"F4A ") or ext in (".m4a", ".m4b")
        return ("audio/mp4", "audio", "m4a") if audio_brand else ("video/mp4", "video", "mp4")
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ("audio/webm", "audio", "weba") if ext in (".weba", ".mka") else ("video/webm", "video", "webm")
    if head[:4] == b"OggS":
        return ("audio/ogg", "audio", "ogg") if ext in (".oga", ".ogg", ".opus", ".spx") else ("video/ogg", "video", "ogv")
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return ("audio/wav", "audio", "wav")
    if len(head) >= 2 and head[0] == 0xFF and head[1] in (0xF1, 0xF9):          # AAC (ADTS)
        return ("audio/aac", "audio", "aac")
    if head[:3] == b"ID3" or (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0 and (head[1] & 0x06) != 0):
        return ("audio/mpeg", "audio", "mp3")
    if head[:4] == b"fLaC":
        return ("audio/flac", "audio", "flac")
    return None


def clean_name(name: str) -> str:
    base = Path(str(name or "").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f<>:\"|?*]+", "_", base).strip(" .")
    return (base or "media")[:120]


class MediaError(Exception):
    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def ingest(temp_path: Path, filename: str, size: int, digest: str, duration_ms: Any = None) -> Dict[str, Any]:
    """Nimmt eine vollstaendig empfangene Datei in den Speicher auf (verschiebt temp_path). Rueckgabe: Metadaten."""
    if size <= 0:
        raise MediaError("invalid_file", "The file is empty")
    if size > MAX_FILE_BYTES:
        raise MediaError("too_large", "The file is too large (max. 1 GB)", 413)
    with open(temp_path, "rb") as handle:
        head = handle.read(64)
    kind = sniff(head, filename)
    if kind is None:
        raise MediaError("invalid_type", "This is not a supported video, audio or image file (MP4, WebM, OGG, WAV, MP3, FLAC, AAC, M4A, PNG, JPEG, GIF, WebP)", 415)
    mime, art, _ = kind
    target = path_for(digest)
    if target is None:
        raise MediaError("invalid_file", "Ungueltige Pruefsumme")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        temp_path.unlink(missing_ok=True)            # gleicher Inhalt liegt schon da
    else:
        os.replace(temp_path, target)
    try:
        duration = max(0, int(float(duration_ms))) if duration_ms not in (None, "") else None
    except (TypeError, ValueError):
        duration = None
    meta = {"id": digest, "name": clean_name(filename), "mime": mime, "kind": art, "size": size, "duration_ms": duration}
    meta["name"] = remember(meta)["name"]                        # dieselbe Datei behaelt den Namen, unter dem sie schon bekannt ist
    return meta


def file_digest(path: Path) -> Tuple[str, int]:
    sha, total = hashlib.sha256(), 0
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
            total += len(chunk)
    return sha.hexdigest(), total


def temp_file() -> Tuple[Path, Any]:
    """Temporaere Zieldatei im selben Ordner (damit os.replace auf demselben Laufwerk bleibt)."""
    directory = store_dir()
    directory.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".upload-", suffix=".part", dir=str(directory))
    return Path(name), os.fdopen(handle, "wb")


def exists(meta_or_id: Any) -> bool:
    """Gibt es die Datei (noch)? Akzeptiert die Metadaten oder eine ID (Kopie)."""
    meta = meta_or_id if isinstance(meta_or_id, dict) else {"id": meta_or_id}
    path = file_path(meta)
    return bool(path and path.is_file())
def stored_file(media_id: str) -> Optional[Path]:
    """Die Kopie im Medien-Ordner, bevor sie in den Papierkorb geht (app/trash.py); die zwischengespeicherte Wellenform wird dabei verworfen."""
    path = path_for(media_id)
    if path is None or not path.is_file():
        return None
    try:
        path.with_name(path.name + ".peaks").unlink()                     # nur ein Zwischenspeicher (app/media_peaks.py), entsteht neu
    except OSError:
        pass
    return path


def ids_in_showfile(path: Any) -> list:
    """IDs der Medien, die eine Showfile nennt."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    found = []
    for entry in ((data.get("media") or {}).values() if isinstance(data, dict) else []):
        if isinstance(entry, dict) and ID_RE.match(str(entry.get("id", ""))):
            found.append(str(entry["id"]))
    return found


# ------------------------------------------------------------------------------------------ Bibliothek (alle Dateien im Medien-Ordner)
_INDEX_LOCK = threading.RLock()


def _index_path() -> Path:
    return store_dir() / "library.json"


def _read_index() -> Dict[str, Dict[str, Any]]:
    try:
        data = json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    entries = (clean_entry(e) for e in (data.values() if isinstance(data, dict) else []))
    return {e["id"]: e for e in entries if e}


def _write_index(index: Dict[str, Dict[str, Any]]) -> None:
    try:
        store_dir().mkdir(parents=True, exist_ok=True)
        temp = _index_path().with_suffix(".tmp")
        temp.write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, _index_path())
    except OSError:
        pass                                                     # nur Namen: beim naechsten Mal neu aus den Shows


def remember(meta: Dict[str, Any], rename: bool = False) -> Dict[str, Any]:
    """Name und Art eines Mediums in der Bibliothek merken. Ein bekannter Name bleibt, ausser beim Umbenennen. Rueckgabe: der Bibliotheks-Eintrag."""
    entry = clean_entry(meta)
    if entry is None:
        return dict(meta)
    with _INDEX_LOCK:
        index = _read_index()
        old = index.get(entry["id"])
        if old is not None:
            entry = {**old, "name": entry["name"] if rename else old["name"], "duration_ms": entry["duration_ms"] or old["duration_ms"]}
        if entry != old:
            index[entry["id"]] = entry
            _write_index(index)
    return entry


def lookup(media_id: str) -> Optional[Dict[str, Any]]:
    """Ein Medium der Bibliothek, dessen Datei es gibt (schnell: ohne die Shows zu lesen)."""
    if not exists(media_id):
        return None
    return _read_index().get(media_id)


def library(show_dirs: Iterable[Any] = ()) -> Dict[str, Dict[str, Any]]:
    """Alle Medien im Ordner: {id: Metadaten}. Unbekannte Dateien bekommen ihren Namen aus den gespeicherten Shows (neueste zuerst), sonst aus dem Inhalt."""
    try:
        files = {p.name: p for p in store_dir().iterdir() if ID_RE.match(p.name) and p.is_file()}
    except OSError:
        return {}
    with _INDEX_LOCK:
        index = _read_index()
        unknown = set(files) - set(index)
        if unknown:
            shows: List[Path] = []
            for directory in show_dirs:
                shows += list(Path(directory).glob("*.json"))
            for path in sorted(shows, key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    entries = list((data.get("media") or {}).values())
                except (OSError, ValueError, AttributeError):
                    continue
                for raw in entries:
                    entry = clean_entry(raw)
                    if entry and entry["id"] in unknown:
                        index[entry["id"]] = entry
                        unknown.discard(entry["id"])
                if not unknown:
                    break
            for media_id in unknown:
                try:
                    with open(files[media_id], "rb") as handle:
                        kind = sniff(handle.read(64))
                except OSError:
                    continue
                if kind:
                    index[media_id] = {"id": media_id, "name": f"{kind[1]}-{media_id[:8]}.{kind[2]}", "mime": kind[0], "kind": kind[1], "size": 0, "duration_ms": None}
            _write_index(index)
    return {media_id: {**index[media_id], "size": path.stat().st_size} for media_id, path in files.items() if media_id in index}


def shows_using(media_ids: Iterable[str], directories: Iterable[Any], exclude: Optional[str] = None) -> Dict[str, List[str]]:
    """{id: [Namen der gespeicherten Shows, die das Medium nennen]} - jede Show wird nur einmal gelesen (Textsuche nach der ID)."""
    wanted = [m for m in media_ids if ID_RE.match(m)]
    found: Dict[str, List[str]] = {}
    skip = os.path.normcase(str(exclude)) if exclude else None
    for directory in directories:
        for path in sorted(Path(directory).glob("*.json")):
            if skip and os.path.normcase(str(path)) == skip:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            for media_id in wanted:
                if media_id.encode("ascii") in data:
                    found.setdefault(media_id, []).append(path.stem)
    return found


# ------------------------------------------------------------------------------------------ Showfile (nur Metadaten)
def public_meta(meta: Dict[str, Any]) -> Dict[str, Any]:
    """Eintrag fuer die Showfile: nur Metadaten."""
    return {k: meta[k] for k in ("id", "name", "mime", "kind", "size", "duration_ms") if k in meta}


def clean_entry(entry: Any) -> Optional[Dict[str, Any]]:
    """Eintrag aus einer Showfile pruefen. Rueckgabe: bereinigte Metadaten oder None (ungueltig). Die Datei selbst liegt (oder fehlt) im Medien-Ordner."""
    if not isinstance(entry, dict):
        return None
    media_id = str(entry.get("id", ""))
    if not ID_RE.match(media_id):
        return None
    mime = str(entry.get("mime", ""))
    if not re.match(r"^(audio|video|image)/[a-z0-9.+-]{1,30}$", mime):
        return None
    try:
        size = int(entry.get("size", 0))
    except (TypeError, ValueError):
        return None
    return {"id": media_id, "name": clean_name(str(entry.get("name", "media"))), "mime": mime, "kind": entry.get("kind") if entry.get("kind") in ("audio", "image") else "video", "size": size,
            "duration_ms": entry.get("duration_ms") if isinstance(entry.get("duration_ms"), int) else None}
