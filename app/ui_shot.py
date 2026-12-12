# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bild der ganzen Oberflaeche mit einem beliebigen Layout (MCP-Funktion layout_picture), auch wenn es gerade nicht geladen ist.

Dafuer oeffnet OpenCue eine zweite, unsichtbare Seite in Edge / Chrome (headless) mit einem eigenen, leeren Profilordner im Temp-Verzeichnis, wartet bis sie steht und
macht ein Bildschirmfoto. Das Fenster des Nutzers merkt davon nichts. Die zweite Seite ist reine Zuschauerin: der Server erkennt sie an der Browser-Kennung (MARK +
Einmal-Schluessel), gibt ihr die Panels des gewuenschten Layouts, nimmt von ihr nur GET-Anfragen und keine aendernden Nachrichten an und schickt ihr keine Auftraege."""
from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("opencue.shot")

MARK = "OpenCueShot/"
READ_MESSAGES = {"ping", "pong", "get_state_snapshot", "request_full_state"}          # mehr darf die Zuschauer-Seite dem Server nicht sagen
TIMEOUT_S = 40
MAX_PNG = 3_500_000                    # groesser: als JPEG (die KI nimmt nur begrenzt grosse Bilder an)
_tickets: Dict[str, Dict[str, Any]] = {}
_port = 0


class ShotError(RuntimeError):
    pass


# ------------------------------------------------------------------------------------------------------------------ Seite des Servers
def note_port(server: Any) -> None:
    """Der Port, auf dem die Oberflaeche wirklich laeuft. Nur Anfragen an die lokale Adresse zaehlen (die Netzwerk-Listener koennen einen anderen Port haben, https)."""
    global _port
    if not _port and server and len(server) > 1 and server[0] in ("127.0.0.1", "::1", "localhost") and server[1]:
        _port = int(server[1])


def port() -> int:
    if _port:
        return _port
    from app import remote
    return int(remote.bound_port)               # von main.py gesetzt (auch mit --port)


def token_of(user_agent: Optional[str]) -> str:
    """Einmal-Schluessel aus der Browser-Kennung ("" = keine Zuschauer-Seite)."""
    text = user_agent or ""
    at = text.find(MARK)
    return text[at + len(MARK):].split(" ")[0] if at >= 0 else ""


def ticket(token: str) -> Optional[Dict[str, Any]]:
    return _tickets.get(token)


def is_shot(connection: Any) -> bool:
    return bool(getattr(getattr(connection, "state", None), "shot", ""))


# ------------------------------------------------------------------------------------------------------------------ der Browser
def find_browser() -> Optional[Path]:
    bases = [os.environ.get(name, "") for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for tail in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe")):
        for base in bases:
            path = Path(base, *tail) if base else None
            if path and path.is_file():
                return path
    for name in ("msedge", "chromium", "google-chrome", "chrome"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


class _Devtools:
    """Die noetigsten Befehle des DevTools-Protokolls ueber den WebSocket der Seite."""

    def __init__(self, url: str) -> None:
        from websockets.sync.client import connect
        self.socket = connect(url, max_size=None, open_timeout=10)
        self._id = 0

    def call(self, method: str, **params: Any) -> Dict[str, Any]:
        self._id += 1
        self.socket.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            message = json.loads(self.socket.recv(timeout=20))
            if message.get("id") == self._id:
                if "error" in message:
                    raise ShotError(f"{method}: {message['error'].get('message')}")
                return message.get("result", {})

    def value(self, expression: str) -> Any:
        return self.call("Runtime.evaluate", expression=expression, returnByValue=True).get("result", {}).get("value")


def _page_socket(profile: Path, process: subprocess.Popen, deadline: float) -> str:
    marker = profile / "DevToolsActivePort"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ShotError("The browser for the picture closed at once.")
        try:
            debug_port = int(marker.read_text(encoding="utf-8").splitlines()[0])
            with urllib.request.urlopen(f"http://127.0.0.1:{debug_port}/json/list", timeout=3) as reply:
                for target in json.load(reply):
                    if target.get("type") == "page":
                        return target["webSocketDebuggerUrl"]
        except (OSError, ValueError, IndexError):
            pass
        time.sleep(0.15)
    raise ShotError("The browser for the picture did not start in time.")


def _stop(process: subprocess.Popen) -> None:
    try:
        process.wait(timeout=5)
        return
    except subprocess.TimeoutExpired:
        pass
    if os.name == "nt":                          # nur der eigene Browser samt seinen Unterprozessen
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=0x08000000, check=False)
    process.kill()


def _capture(browser: Path, token: str, width: int, height: int, scale: float, panels: int, settle: float, panel_id: str, needs: str = "", prepare: str = "") -> Tuple[str, bytes]:
    profile = Path(tempfile.mkdtemp(prefix="opencue-shot-"))
    agent = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36 {MARK}{token}"
    command = [str(browser), "--headless=new", f"--user-data-dir={profile}", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check", "--disable-sync",
               "--disable-extensions", "--disable-background-networking", "--disable-features=msImplicitSignin,msEdgeSyncService", "--mute-audio", f"--user-agent={agent}",
               f"--window-size={width},{height}", "about:blank"]
    flags = (0x08000000 | 0x00004000) if os.name == "nt" else 0          # ohne Konsolenfenster, niedrigere Prioritaet (DMX geht vor)
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    devtools = None
    try:
        deadline = time.monotonic() + TIMEOUT_S
        devtools = _Devtools(_page_socket(profile, process, deadline))
        devtools.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=scale, mobile=False)
        devtools.call("Page.enable")
        devtools.call("Page.navigate", url=f"http://127.0.0.1:{port()}/")
        ready = f"!!window.__shotReady && document.fonts.status === 'loaded' && document.querySelectorAll('#app-root .workspace-panel').length >= {panels}"
        if needs:
            ready += f" && !!({needs})"
        while devtools.value(ready) is not True:
            if time.monotonic() > deadline - 8:
                raise ShotError("The page did not finish loading in time.")
            time.sleep(0.2)
        time.sleep(settle)                                    # Panels holen ihre Daten und zeichnen
        if prepare:                                            # z. B. einen Dialog als Vollbild zeichnen
            if devtools.value(prepare) is not True:
                raise ShotError("The page could not draw that picture.")
            time.sleep(0.5)
        options: Dict[str, Any] = {"format": "png"}
        if panel_id:
            box = devtools.value("(() => { const n = document.querySelector('#app-root [data-panel-id=' + JSON.stringify(%s) + ']'); if (!n) return null; const r = n.getBoundingClientRect(); "
                                 "return {x: r.left, y: r.top, width: r.width, height: r.height}; })()" % json.dumps(panel_id))
            if not box or box["width"] < 1:
                raise ShotError("That panel is not visible in the picture.")
            options["clip"] = {**box, "scale": 2}
        data = base64.b64decode(devtools.call("Page.captureScreenshot", **options)["data"])
        mime = "image/png"
        if len(data) > MAX_PNG:
            data = base64.b64decode(devtools.call("Page.captureScreenshot", **{**options, "format": "jpeg", "quality": 85})["data"])
            mime = "image/jpeg"
        return mime, data
    finally:
        if devtools is not None:
            try:
                devtools.socket.send(json.dumps({"id": 999999, "method": "Browser.close"}))
                time.sleep(0.2)
                devtools.socket.close()
            except Exception:                     # noqa: BLE001 - der Browser ist schon weg
                pass
        _stop(process)
        for _ in range(10):                       # Windows gibt die Dateien erst kurz nach dem Prozessende frei
            shutil.rmtree(profile, ignore_errors=True)      # nur der eben selbst angelegte Temp-Ordner
            if not profile.exists():
                break
            time.sleep(0.3)


async def take_dialog(needs: str, function: str, data: Dict[str, Any], width: int, height: int) -> Tuple[str, bytes]:
    """Bild von etwas, das die Oberflaeche selbst zeichnet: `function`(data) wird in der Zuschauer-Seite aufgerufen (muss true liefern), sobald `needs` da ist."""
    return await take([], "", width, height, settle=0.6, needs=needs, prepare=f"{function}({json.dumps(data)}) === true")


async def take(panels: List[Dict[str, Any]], layout_name: str, width: int, height: int, scale: float = 1.0, settle: float = 2.5, panel_id: str = "",
               needs: str = "", prepare: str = "") -> Tuple[str, bytes]:
    """(Bildart, Bytes) der Oberflaeche mit diesen Panels."""
    import asyncio
    browser = find_browser()
    if browser is None:
        raise ShotError("No Edge or Chrome found on this computer, so no picture of the screen can be made.")
    token = secrets.token_urlsafe(18)
    _tickets[token] = {"panels": panels, "layout": layout_name}
    try:
        return await asyncio.to_thread(_capture, browser, token, width, height, scale, len(panels), settle, panel_id, needs, prepare)
    except ShotError:
        raise
    except Exception as exc:                       # noqa: BLE001
        logger.warning("picture of the interface failed: %s", exc)
        raise ShotError(f"The picture could not be made: {exc}") from exc
    finally:
        _tickets.pop(token, None)
