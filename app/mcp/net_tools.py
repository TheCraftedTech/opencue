# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen, die etwas von aussen holen: eine Datei von einem Link in den Dateimanager laden (download_file), Scheinwerfer von GDTF Share (mit dem Konto, mit dem der
Nutzer selbst angemeldet ist) und Livestream-Quellen (Kameras). Nie Passwoerter.

download_file holt nur von oeffentlichen Internet-Adressen (nie von diesem Rechner oder aus dem eigenen Netz - auch nicht ueber eine Weiterleitung) und nimmt nur an, was der
Dateimanager kennt: 3D-Modelle (STL / OBJ), Medien (Bild, Ton, Video) und Scheinwerfer-Dateien (GDTF). Nichts davon wird ausgefuehrt."""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from app import media_store
from app.ai.tools.base import ToolContext, schema
from app.mcp import common

MAX_DOWNLOAD = 300 * 1024 * 1024
DEADLINE_S = 50.0                   # unter der Zeitgrenze eines Aufrufs
USER_AGENT = "OpenCue-Download/1.0"


class DownloadError(ValueError):
    pass


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast


def check_url(url: str) -> str:
    """Nur http/https zu einem oeffentlichen Server, ohne Zugangsdaten in der Adresse."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise DownloadError("The link must start with http:// or https://.")
    if parts.username or parts.password:
        raise DownloadError("Links with a user name or password are not accepted.")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise DownloadError(f"The server '{parts.hostname}' was not found ({exc}).") from None
    if not all(is_public(info[4][0]) for info in found):
        raise DownloadError("Only files from the internet: addresses of this computer or the local network are not loaded.")
    return url


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _name_from(url: str, disposition: str) -> str:
    found = re.search(r"filename\*\s*=\s*[\w-]+''([^;]+)", disposition) or re.search(r'filename\s*=\s*"?([^";]+)"?', disposition)
    name = urllib.parse.unquote(found.group(1)) if found else urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1])
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name.replace("\\", "/")).name).strip(" .")
    return name[:120]


def fetch(url: str, target: Path) -> Tuple[str, str, int]:
    """Nach `target` laden. Zurueck: (Dateiname laut Server oder Adresse, Inhaltsart, Groesse)."""
    check_url(url)
    opener = urllib.request.build_opener(_CheckedRedirect())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    started, size = time.monotonic(), 0
    try:
        with opener.open(request, timeout=15) as response:
            kind = str(response.headers.get("Content-Type", "")).split(";")[0].strip().lower()
            name = _name_from(response.geturl(), str(response.headers.get("Content-Disposition", "")))
            declared = str(response.headers.get("Content-Length", ""))
            if declared.isdigit() and int(declared) > MAX_DOWNLOAD:
                raise DownloadError(f"The file is larger than {MAX_DOWNLOAD // 1048576} MB.")
            with open(target, "wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_DOWNLOAD:
                        raise DownloadError(f"The file is larger than {MAX_DOWNLOAD // 1048576} MB.")
                    if time.monotonic() - started > DEADLINE_S:
                        raise DownloadError("The download took too long. The user can load the file and add it in the file manager.")
                    handle.write(chunk)
    except urllib.error.HTTPError as exc:
        raise DownloadError(f"The server answered {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DownloadError(f"The link could not be loaded ({getattr(exc, 'reason', exc)}).") from None
    if not size:
        raise DownloadError("The server sent an empty file.")
    return name, kind, size


async def _download_file(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import fixture_library, server, sim_models
    url = str(args.get("url") or "").strip()
    with tempfile.TemporaryDirectory(prefix="opencue-download-") as folder:
        raw = Path(folder) / "download.bin"
        name, content_type, size = await asyncio.to_thread(fetch, url, raw)
        wanted = str(args.get("name") or "").strip()
        if wanted:
            name = _name_from("http://x/" + urllib.parse.quote(wanted if Path(wanted).suffix else wanted + Path(name).suffix), "")
        head = raw.read_bytes()[:4096]
        suffix = Path(name).suffix.lower()
        if content_type == "text/html" or head.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise DownloadError("This link is a web page, not the file itself. Give the direct link to the file (many model sites need the user to download it by hand).")
        if suffix in (".stl", ".obj"):
            done = await asyncio.to_thread(sim_models.import_bytes, name, raw.read_bytes())
            await sim_models._announce()
            return {"ok": True, "category": "3D models", "model": done.get("id"), "status": done.get("status"), "next": "add_stage_objects with type 'model' and this model."}
        if suffix == ".gdtf":
            if size > fixture_library.MAX_GDTF_BYTES:
                raise DownloadError("The GDTF file is too large.")
            done = await asyncio.to_thread(fixture_library.install_bytes, raw.read_bytes(), name, "", server._fixture_usage(), "copy")      # nie eine vorhandene Datei ersetzen
            await server._broadcast_library_changed()
            return {"ok": True, "category": "fixtures", "fixture_type": done["id"], "already_there": done.get("identical", False), "next": "add_fixtures patches it."}
        sniffed = media_store.sniff(head, name)
        if sniffed is None:
            raise DownloadError(f"'{name}' is not a file OpenCue knows: STL or OBJ (3D model), picture, sound or video, or GDTF (fixture).")
        _mime, _kind, extension = sniffed
        if not name or suffix.lstrip(".") != extension:
            name = (Path(name).stem or "download") + "." + extension
        named = Path(folder) / name
        raw.rename(named)
        from app.mcp import media_tools
        done = await media_tools._add_media({"path": str(named)}, ctx)
        if done.get("ok"):
            done["category"] = "media"
        return done


# ------------------------------------------------------------------------------------------------------------------ GDTF Share
async def _share_ready() -> None:
    from app import fixture_library
    if not fixture_library.share.logged_in:
        await asyncio.to_thread(fixture_library.share.resume)                       # gespeicherte Anmeldung, falls der Nutzer das wollte
    if not fixture_library.share.logged_in:
        raise ValueError("Not signed in to GDTF Share. The user signs in once in OpenCue: menu Library -> fixture library -> GDTF Share (free account). You never get the password.")


async def _search_gdtf_share(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import fixture_library
    query = str(args.get("query") or "").strip()
    manufacturer = str(args.get("manufacturer") or "").strip()
    if not query and not manufacturer:
        raise ValueError("Give 'query' (model name) and / or 'manufacturer'.")
    await _share_ready()
    result = await asyncio.to_thread(fixture_library.search_online, query, "", manufacturer, 0, 25, False, False, "name", False, 0.0, True)
    rows = [{"rid": r["rid"], "manufacturer": r["manufacturer"], "name": r["name"], "revision": r["revision"], "from_manufacturer": bool(r.get("verified")),
             "rating": r.get("rating"), "installed": r.get("installed") or r.get("same_fixture_installed", False)} for r in result.get("items", [])]
    return {"ok": True, "found": result.get("total", len(rows)), "results": rows, "next": "install_gdtf_fixture with the rid."}


async def _install_gdtf_fixture(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    rid = str(args.get("rid") or "").strip()
    await _share_ready()
    done = common.reply(await server.library_online_install(common.Request({"rid": rid})))
    if done.get("ok") is not True and done.get("error"):
        return {"ok": False, "error": done.get("message") or done["error"]}
    return {"ok": True, "fixture_type": done.get("id"), "name": done.get("name"), "next": "add_fixtures patches it."}


# ------------------------------------------------------------------------------------------------------------------ Livestreams
def _cameras() -> list:
    from app import host_cameras
    try:
        return [{"id": "cam:" + d.id, "name": d.name} for d in host_cameras.list_devices()] if host_cameras.supported() else []
    except Exception:                                                               # noqa: BLE001 - ohne ffmpeg gibt es keine Kameraliste
        return []


def find_source(value: Any) -> str:
    """Quelle oder Kamera nach Name -> Kennung fuer die Panel-Einstellung."""
    from app import stream_sources
    wanted = str(value or "").strip().lower()
    if not wanted or wanted == "none":
        return ""
    known = [*stream_sources.public_list(), *_cameras()]
    hit = next((s for s in known if s["id"].lower() == wanted or s["name"].lower() == wanted), None)
    if hit is None:
        raise ValueError(f"There is no stream source '{value}'. There are: " + (", ".join(s["name"] for s in known) or "none (save_stream)"))
    return hit["id"]


async def _list_streams(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import stream_sources
    sources = [{"name": s["name"], "url": s["url"], "type": s["resolved_type"], "has_password": s["has_password"]} for s in stream_sources.public_list()]
    return {"ok": True, "sources": sources, "cameras_of_this_computer": [c["name"] for c in await asyncio.to_thread(_cameras)],
            "next": "Show one with a stream panel: add_panels / change_panels with settings {\"source\": \"<name>\"}."}


async def _save_stream(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import remote, server, stream_sources
    name = str(args.get("name") or "").strip()
    old = next((s for s in stream_sources.public_list() if s["name"].lower() == name.lower()), None)
    url = str(args.get("url") or (old or {}).get("url") or "").strip()
    try:
        clean, user, password = stream_sources.clean_url(url)
        if user or password:
            raise ValueError("No user names or passwords in the address. The user types them in the stream panel.")
        if old and old["has_password"] and not stream_sources.same_origin(old["url"], clean):
            raise ValueError("This source has a stored password: its address can only be moved to another server by the user.")
        body: Dict[str, Any] = {"name": str(args.get("new_name") or name), "url": clean, "type": str(args.get("type") or (old or {}).get("type") or "auto"),
                                "proxy": common.yes(args["proxy"]) if args.get("proxy") is not None else bool((old or {}).get("proxy")), "user": None}
        if old:
            body["id"] = old["id"]
        saved = await asyncio.to_thread(stream_sources.save, body, (remote.bound_port,))
    except stream_sources.StreamError as exc:
        return {"ok": False, "error": exc.message}
    await server._broadcast_stream_sources()
    return {"ok": True, "source": saved["name"], "type": saved["resolved_type"], "changed": bool(old)}


TOOLS = {
    "download_file": (schema({"url": {"type": "string", "description": "Direct link to the file (STL, OBJ, picture, sound, video or GDTF)."},
                              "name": {"type": "string", "description": "Name to store it under. Left out: the name from the link."}}, ["url"]), _download_file),
    "search_gdtf_share": (schema({"query": {"type": "string", "description": "Model name."}, "manufacturer": {"type": "string"}}), _search_gdtf_share),
    "install_gdtf_fixture": (schema({"rid": {"type": "string", "description": "rid from search_gdtf_share."}}, ["rid"]), _install_gdtf_fixture),
    "list_streams": (schema(), _list_streams),
    "save_stream": (schema({"name": {"type": "string", "description": "Name of the source (an existing name changes that source)."}, "url": {"type": "string", "description": "http(s) address of the stream (MJPEG, video, HLS, WebRTC/WHEP)."},
                            "type": {"type": "string", "description": "auto (default), mjpeg, video, hls or webrtc."}, "proxy": {"type": "boolean", "description": "true = OpenCue passes the stream on."},
                            "new_name": {"type": "string"}}, ["name"]), _save_stream),
}

TABLE = [
    ("search_gdtf_share", "library", "read", "Searches fixtures on GDTF Share (internet; the user has to be signed in there)."),
    ("install_gdtf_fixture", "library", "write", "Loads a fixture from GDTF Share into the library."),
    ("download_file", "library", "critical", "THE way to get a file from the internet into OpenCue: downloads it from a link straight into the right category of the file manager (3D model STL / OBJ, picture, sound, video, GDTF fixture). "
     "Always use this instead of downloading with your own tools (browser, shell, code): a file you download yourself does not appear in OpenCue."),
    ("list_streams", "layout", "read", "Livestream sources and cameras that a stream panel can show."),
    ("save_stream", "layout", "write", "Adds or changes a livestream source (address of a camera or stream)."),
]
