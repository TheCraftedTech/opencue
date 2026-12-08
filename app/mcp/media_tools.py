# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer Musik und Timeline: Medien der Show, Musik untersuchen (app/music_analysis.py), Timeline lesen, Cues auf Zeiten legen, Befehlsspuren schreiben.

Zeiten sind hier immer Sekunden (auch "1:04.5" wird angenommen). Die Musik laeuft zum Timecode ueber ein Medien-Player-Panel (layout_tools: Einstellung "media")."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app import media_store, music_analysis
from app.ai.tools import base as ai_base
from app.ai.tools.base import ToolContext, schema

MAX_BEATS = 600


def _state():
    from app.state_manager import state
    return state


def _items(value: Any) -> List[Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return [value]
    return value if isinstance(value, list) else ([value] if value not in (None, "") else [])


def seconds_of(value: Any) -> float:
    """12.5, "12.5", "1:04.3" oder "1:02:03" -> Sekunden."""
    if isinstance(value, bool) or value is None:
        raise ValueError("A time is needed (seconds or m:ss).")
    if isinstance(value, (int, float)):
        total = float(value)
    else:
        parts = str(value).strip().replace(",", ".").split(":")
        if len(parts) > 3:
            raise ValueError(f"'{value}' is not a time.")
        total = 0.0
        for part in parts:
            total = total * 60 + float(part)
    if not 0 <= total <= 360000:
        raise ValueError(f"The time {value} is out of range.")
    return total


def find_media(name: Any, kinds: Tuple[str, ...] = ("audio", "video")) -> Dict[str, Any]:
    """Medium nach Name oder Kennung: zuerst die der Show, sonst die der Bibliothek; ohne Angabe das einzige der Show."""
    show = [m for m in _state().media.values() if m.get("kind") in kinds]
    everything = [m for m in _state().library_media().values() if m.get("kind") in kinds]
    text = str(name or "").strip().lower()
    if not text and len(show or everything) == 1:
        return (show or everything)[0]
    for media in (show, everything):
        hits = [m for m in media if text and (m["id"] == text or m["name"].lower() == text)] or [m for m in media if text and text in m["name"].lower()]
        if len(hits) == 1:
            return hits[0]
    names = ", ".join(m["name"] for m in everything) or "none (add_media)"
    raise ValueError(f"Which media? Available: {names}.")


def use_media(name: Any, kinds: Tuple[str, ...]) -> str:
    """Kennung eines Mediums, das gleich benutzt wird (kommt dafuer in die Liste der Show)."""
    media_id = find_media(name, kinds)["id"]
    _state().adopt_media(media_id)
    return media_id


def _row(meta: Dict[str, Any]) -> Dict[str, Any]:
    row = {"media": meta["name"], "kind": meta.get("kind"), "size_mb": round(meta.get("size", 0) / 1048576, 1)}
    if meta.get("duration_ms"):
        row["duration"] = round(meta["duration_ms"] / 1000, 3)
    if not media_store.exists(meta):
        row["file_missing"] = True
    return row


async def _list_media(args: Dict[str, Any], ctx: ToolContext) -> Any:
    show = _state().media
    return {"ok": True, "media": [{**_row(m), "in_show": media_id in show} for media_id, m in _state().library_media().items()]}


def _ingest(path: Path) -> Tuple[Dict[str, Any], bool]:
    temp_path, handle = media_store.temp_file()
    sha, size = hashlib.sha256(), 0
    try:
        with open(path, "rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                size += len(chunk)
                if size > media_store.MAX_FILE_BYTES:
                    raise media_store.MediaError("too_large", "The file is too large (max. 1 GB)", 413)
                sha.update(chunk)
                handle.write(chunk)
        handle.close()
        known = sha.hexdigest() in _state().media
        return media_store.ingest(temp_path, path.name, size, sha.hexdigest()), known
    finally:
        if not handle.closed:
            handle.close()
        temp_path.unlink(missing_ok=True)


async def _add_media(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import media_peaks, server
    path = Path(str(args.get("path") or "").strip().strip('"'))
    if not path.is_absolute() or not path.is_file():
        return {"ok": False, "error": "Give the full path of a file on the computer OpenCue runs on."}
    try:
        meta, known = await asyncio.to_thread(_ingest, path)
    except media_store.MediaError as exc:
        return {"ok": False, "error": exc.message}
    if meta.get("kind") in ("audio", "video"):
        peaks = await asyncio.to_thread(media_peaks.peaks_for, meta["id"])                  # nebenbei: Dauer und Wellenform
        if peaks.get("duration_ms"):
            meta["duration_ms"] = peaks["duration_ms"]
    meta = _state().add_media(meta)
    await server._broadcast_media_changed()
    return {"ok": True, "added": _row(meta), "already_in_show": known}


async def _analyze_music(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app.host_cameras import find_ffmpeg
    meta = find_media(args.get("media"))
    path = media_store.path_for(meta["id"])
    ffmpeg = find_ffmpeg()
    if path is None or not path.is_file():
        return {"ok": False, "error": "The media file is missing."}
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg is missing, the sound cannot be read."}
    try:
        full = await asyncio.to_thread(music_analysis.analyse, path, ffmpeg, meta["id"])
    except Exception as exc:                                                    # noqa: BLE001
        return {"ok": False, "error": f"The sound could not be analysed: {exc}"}
    start = seconds_of(args["from"]) if args.get("from") not in (None, "") else 0.0
    end = seconds_of(args["to"]) if args.get("to") not in (None, "") else full["duration"]
    detail = str(args.get("detail") or "overview").lower()
    inside = lambda t: start <= t <= end                                        # noqa: E731
    out: Dict[str, Any] = {"ok": True, "media": meta["name"], "note": "Estimates, times in seconds from the start of the file. The tempo can be off by a factor of two; bar starts assume 4/4. tempo_confidence below 0.3 means there is no clear beat: use the sections and hits then.",
                           **{k: full[k] for k in ("duration", "tempo_bpm", "tempo_confidence")},
                           "sections": [s for s in full["sections"] if s["end"] > start and s["start"] < end], "highlights": [t for t in full["highlights"] if inside(t)]}
    if detail == "beats":
        out["beats"] = [t for t in full["beats"] if inside(t)][:MAX_BEATS]
        out["bar_starts"] = [t for t in full["bars"] if inside(t)]
    elif detail == "hits":
        strongest = sorted((h for h in full["hits"] if inside(h[0])), key=lambda h: -h[1])[:120]
        out["hits_time_strength"] = sorted(strongest)
    else:
        out["bar_starts"] = [t for t in full["bars"] if inside(t)][:MAX_BEATS]
        out["loudness_every_seconds"] = full["loudness_every_seconds"]
        out["loudness_0_100"] = full["loudness"]
    return out


def _timeline_data() -> Dict[str, Any]:
    state = _state()
    cues = []
    for cuelist in state.cuelists.values():
        for cue in (cuelist.cues.values() if isinstance(cuelist.cues, dict) else cuelist.cues):
            if cue.trigger == "timecode" and cue.timecode_ms is not None:
                cues.append({"time": cue.timecode_ms / 1000, "cuelist": cuelist.name, "cue": cue.number, "name": cue.name, "fade": getattr(cue, "fade", None)})
    tracks = [{"track": t["name"], "events": [{"time": e["ms"] / 1000, "command": e["command"]} for e in t["events"]]} for t in state.timeline_tracks]
    return {"cues_on_timecode": sorted(cues, key=lambda c: c["time"]), "command_tracks": tracks}


async def _read_timeline(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import media_peaks
    from app.timecode import timecode
    sources = json.loads((await media_peaks.timeline_sources()).body)["sources"]
    audio = [{"media": s["name"], "starts_at": s["tc_start_ms"] / 1000} for s in sources]
    clock = timecode.state()
    out = {"ok": True, **_timeline_data(), "audio_following_timecode": audio, "timecode_now": {"position": round(timecode.position_ms() / 1000, 3), "running": bool(clock.get("running"))}}
    if not audio:
        out["hint"] = "No media follows the timecode yet. Add one with add_panels: {\"type\": \"media_player\", \"settings\": {\"media\": \"<name>\", \"tc_start_ms\": 0}}."
    return out


async def _set_timeline_cues(args: Dict[str, Any], ctx: ToolContext) -> Any:
    wanted = _items(args.get("cues"))
    if not wanted or not all(isinstance(i, dict) for i in wanted):
        return {"ok": False, "error": "'cues' is a list like [{\"cuelist\": \"Song\", \"cue\": 1, \"time\": 12.5}]. time = null takes the cue off the timeline."}
    if len(wanted) > 300:
        return {"ok": False, "error": "At most 300 cues at once."}
    handler = ai_base.get_tool("set_cue").handler
    plan = []
    for item in wanted:                                              # erst alles pruefen
        if item.get("cuelist") in (None, "") or item.get("cue") in (None, ""):
            return {"ok": False, "error": "Each entry needs 'cuelist' and 'cue'."}
        off = item.get("time") in (None, "")
        values = {"cuelist": item["cuelist"], "cue": item["cue"], "trigger": "go" if off else "timecode"}
        if not off:
            values["timecode"] = f"{seconds_of(item['time']):.3f}"
        if item.get("fade") not in (None, ""):
            values["fade"] = float(item["fade"])
        plan.append(values)
    done, failed = 0, []
    for values in plan:
        try:
            result = await handler(dict(values), ctx)
        except Exception as exc:                                      # noqa: BLE001
            from app.ai.tools.manage import _text_of
            result = {"ok": False, "error": _text_of(exc)}
        if isinstance(result, dict) and result.get("ok") is False:
            failed.append({"cuelist": values["cuelist"], "cue": values["cue"], "error": str(result.get("error"))[:200]})
        else:
            done += 1
    return {"ok": not failed or done > 0, "set": done, **({"failed": failed[:20]} if failed else {}), **_timeline_data()}


async def _set_command_track(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    from app.mcp import layout_tools
    name = " ".join(str(args.get("name") or "").split())
    if not name:
        return {"ok": False, "error": "Give the track a name."}
    allow = layout_tools._destructive_allowed()
    events = []
    for item in _items(args.get("events")):
        if not isinstance(item, dict) or not str(item.get("command") or "").strip():
            return {"ok": False, "error": "'events' is a list like [{\"time\": 12.5, \"command\": \"Group Front At Full\"}]."}
        events.append({"ms": int(round(seconds_of(item.get("time")) * 1000)), "command": layout_tools._command(item["command"], "command", allow)})
    state = _state()
    tracks = copy.deepcopy(state.timeline_tracks)
    existing = next((t for t in tracks if t["name"].lower() == name.lower()), None)
    if existing is not None and str(args.get("mode") or "replace").lower() == "add":
        events = existing["events"] + events
    if existing is None and not events:
        return {"ok": False, "error": f"There is no command track '{name}'."}
    if existing is None:
        tracks.append({"name": name, "events": events})
    elif events:
        existing["events"] = events
    else:
        tracks.remove(existing)
    saved = state.set_timeline_tracks(tracks)
    await server.event_bus.broadcast({"type": "timeline_tracks_changed", "payload": {"tracks": saved, "is_dirty": True}})
    return {"ok": True, **_timeline_data()}


TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "list_media": (schema(), _list_media),
    "analyze_music": (schema({
        "media": {"type": "string", "description": "Name of a media of the show (list_media). May be left out if there is only one."},
        "detail": {"type": "string", "description": "overview (default): tempo, sections, highlights, bar starts, loudness curve. beats: every beat. hits: the strongest accents."},
        "from": {"type": "string", "description": "Only this part: start (seconds or m:ss)."}, "to": {"type": "string", "description": "End of the part."}}), _analyze_music),
    "read_timeline": (schema(), _read_timeline),
    "add_media": (schema({"path": {"type": "string", "description": "Full path of an audio, video or picture file on this computer."}}, ["path"]), _add_media),
    "set_timeline_cues": (schema({"cues": {"type": "array", "items": {"type": "object"}, "description": 'Each: {"cuelist": "<name>", "cue": 1, "time": 12.5 (seconds or "m:ss.mmm"; null = off the timeline), "fade": 0.5}. The cues must exist (create_cue).'}}, ["cues"]),
                          _set_timeline_cues),
    "set_command_track": (schema({"name": {"type": "string", "description": "Name of the track."},
                                  "events": {"type": "array", "items": {"type": "object"}, "description": 'Each: {"time": 30, "command": "Effect Off"}. An empty list removes the track.'},
                                  "mode": {"type": "string", "description": "replace (default) or add to the existing events."}}, ["name", "events"]), _set_command_track),
}

TABLE = [
    ("list_media", "timeline", "read", "All audio, video and picture files on this computer; in_show says which the loaded show already uses (the others can be used by name)."),
    ("analyze_music", "timeline", "read", "Listens to a song of the show: tempo, beats, bars, sections, highlights and loudness. Use it to find the right times for timecode cues."),
    ("read_timeline", "timeline", "read", "What happens on the global timecode: cues with their times, command tracks and the audio that follows it."),
    ("add_media", "timeline", "write", "Copies an audio / video / picture file that ALREADY lies on this computer into the show. For a file from the internet do not download it yourself: use download_file with the link."),
    ("set_timeline_cues", "timeline", "write", "Puts existing cues on times of the global timecode (many at once)."),
    ("set_command_track", "timeline", "write", "Writes commands onto the timeline that run at given times."),
]
