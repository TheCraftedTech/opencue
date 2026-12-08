# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Der laufende MCP-Server: ein eigener kleiner HTTP-Anschluss (Adresse http://127.0.0.1:<Port>/mcp) in der Ereignisschleife der Konsole, unabhaengig vom Port der Oberflaeche
und vom Fernzugriff. Normalerweise hoert er nur auf diesem Rechner; mit "Im Netzwerk erreichbar" auch im lokalen Netzwerk - dort gilt nur der eigene Schluessel eines
angelegten Geraets (mit dessen Rechten), nie der Schluessel dieses PCs, und nie eine Adresse aus dem oeffentlichen Internet. Jeder Aufruf braucht einen Schluessel. Veraendernde Aufrufe: nicht bei gesperrter Konsole, vorher eine Sicherung der Show, und jeder
Aufruf wird ein Schritt im globalen Rueckgaengig (Strg+Z)."""
from __future__ import annotations

import asyncio
import contextvars
import hmac
import ipaddress
import json
import logging
import time
from typing import Any, Dict, List, Optional

from app.mcp import activity, bundle, catalog, common, config, protocol

logger = logging.getLogger("opencue.mcp")

MAX_BODY = 1024 * 1024
CALL_TIMEOUT_S = 60
BACKUP_PAUSE_S = 1800            # nach so langer Ruhe gilt die naechste Aenderung als neue Sitzung (neue Sicherung)
LOCAL_NAMES = ("127.0.0.1", "localhost")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")                # Adressen von VPNs wie Tailscale
_device: contextvars.ContextVar[Optional[Dict[str, str]]] = contextvars.ContextVar("opencue_mcp_device", default=None)      # Geraet der laufenden Anfrage (None = dieser PC)


def in_local_network(host: str) -> bool:
    """Eine Adresse aus dem eigenen Netz (privat, link-lokal, VPN) - alles andere kommt aus dem Internet."""
    try:
        address = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    address = mapped or address
    return address.is_private or address.is_link_local or (address.version == 4 and address in _CGNAT)


class McpService:
    def __init__(self) -> None:
        self.config: Dict[str, Any] = dict(config.DEFAULTS)
        self.listener = None
        self.port = 0                              # Port des laufenden Anschlusses (0 = keiner)
        self.host = ""                             # woran er gebunden ist: 127.0.0.1 oder 0.0.0.0 (Netzwerk)
        self.seen_devices: Dict[str, float] = {}   # Geraete-Kennung -> zuletzt gesehen
        self.error = ""
        self.client = ""                           # Name / Version des zuletzt verbundenen Programms
        self.last_seen = 0.0
        self.log = activity.ActivityLog()
        self._loaded = False
        self._lock: Optional[asyncio.Lock] = None
        self._backup_epoch: Optional[int] = None
        self._last_write = 0.0

    # ---------------------------------------------------------------- Einstellungen
    def ensure_loaded(self) -> Dict[str, Any]:
        if not self._loaded:
            self.config = config.load()
            self._loaded = True
        return self.config

    def update(self, changes: Dict[str, Any]) -> None:
        data = dict(self.ensure_loaded())
        data.update(changes)
        if data["enabled"] and not data["key"]:
            data["key"] = config.new_key()
        config.save(data)
        self.config = data

    def url(self) -> str:
        return f"http://127.0.0.1:{self.ensure_loaded()['port']}/mcp"

    def allowed(self) -> List[str]:
        """Was gerade erlaubt ist: die Schalter der Einstellungen, fuer ein Netzwerk-Geraet zusaetzlich auf dessen Rechte begrenzt."""
        names = catalog.allowed(self.ensure_loaded())
        device = _device.get()
        if device is None or device["level"] == "full":
            return names
        limit = set(catalog.preset(device["level"]))
        return [name for name in names if name in limit]

    def note_client(self, info: Any) -> None:
        if isinstance(info, dict):
            self.client = " ".join(str(info.get(k, ""))[:60] for k in ("name", "version")).strip()

    def lan_urls(self) -> List[str]:
        """Adressen, unter denen andere Geraete den Server erreichen (leer, solange er nur auf diesem Rechner hoert)."""
        if self.listener is None or self.host != "0.0.0.0":
            return []
        from app import remote
        from app.mdns import mdns
        names = remote.lan_addresses()
        if mdns.host:                              # der Netzwerk-Name (opencue.local), solange er ausgerufen wird
            names = [mdns.host, *names]
        return [f"http://{name}:{self.port}/mcp" for name in names]

    # ---------------------------------------------------------------- Anschluss
    async def sync(self) -> None:
        """Anschluss auf den Soll-Zustand bringen (an / aus / neuer Port / Netzwerk)."""
        cfg = self.ensure_loaded()
        wanted = cfg["port"] if cfg["enabled"] else 0
        host = "0.0.0.0" if cfg["network"] else "127.0.0.1"
        if self.listener is not None and (self.port != wanted or self.host != host):
            self._close()
            await asyncio.sleep(0)                 # dem Betriebssystem die Gelegenheit geben, den Port freizugeben
        self.error = ""
        if not wanted or self.listener is not None:
            return
        try:
            import uvicorn
            from uvicorn.server import ServerState
            server_config = uvicorn.Config(self.asgi, host=host, port=wanted, log_config=None, lifespan="off", interface="asgi3")
            server_config.load()
            state = ServerState()
            loop = asyncio.get_running_loop()

            def factory():
                return server_config.http_protocol_class(config=server_config, server_state=state, app_state={}, _loop=loop)

            self.listener = await loop.create_server(factory, host=host, port=wanted)
            self.port, self.host = wanted, host
            logger.info("[MCP] listening on %s%s", self.url(), " and in the local network" if host == "0.0.0.0" else "")
        except OSError as exc:
            self.error = f"Port {wanted} is not available: {exc.strerror or exc}"
            logger.warning("[MCP] %s", self.error)

    def _close(self) -> None:
        if self.listener is not None:
            self.listener.close()
            logger.info("[MCP] stopped")
        self.listener, self.port, self.host = None, 0, ""

    async def start(self) -> None:
        try:
            await asyncio.to_thread(bundle.refresh_bridge)            # installierte Erweiterung in Claude Desktop bekommt die neue Bruecke
        except OSError as exc:
            logger.warning("[MCP] bridge for Claude Desktop: %s", exc)
        try:
            await self.sync()
        except Exception:                           # noqa: BLE001 - der MCP-Server darf den Start nie stoeren
            logger.exception("[MCP] could not start")

    def stop(self) -> None:
        self._close()

    # ---------------------------------------------------------------- HTTP (ASGI)
    @staticmethod
    async def _send(send, status: int, body: Any = None, headers=()) -> None:
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        head = [(b"content-length", str(len(data)).encode()), (b"cache-control", b"no-store"), *headers]
        if data:
            head.append((b"content-type", b"application/json"))
        await send({"type": "http.response.start", "status": status, "headers": head})
        await send({"type": "http.response.body", "body": data})

    def _refusal(self, headers: Dict[str, str], peer: str) -> tuple:
        """(None, Geraet) = angenommen (Geraet None = dieser PC) oder ((Status, Text), None): fremde Webseite (Origin / Host), Adresse aus dem Internet, falscher Schluessel, Server aus."""
        from app import remote
        cfg = self.ensure_loaded()
        local = remote.is_local(peer)
        origin = headers.get("origin")
        if local:
            if headers.get("host", "") not in {f"{name}:{self.port}" for name in LOCAL_NAMES}:
                return (403, "Only this computer."), None
            if origin and not any(origin == f"http://{name}" or origin.startswith(f"http://{name}:") for name in LOCAL_NAMES):
                return (403, "Web pages may not use the MCP server."), None
        else:
            if not cfg["network"] or not in_local_network(peer):
                return (403, "Only this computer." if not cfg["network"] else "Only the local network."), None
            if origin:
                return (403, "Web pages may not use the MCP server."), None
        if not cfg["enabled"]:
            return (503, "The MCP server is switched off."), None
        auth = headers.get("authorization", "")
        key = (auth[7:].strip() if auth[:7].lower() == "bearer " else headers.get("x-api-key", "")).encode("utf-8")
        if local and cfg["key"] and hmac.compare_digest(key, cfg["key"].encode("utf-8")):
            return None, None
        for device in cfg["devices"]:
            if hmac.compare_digest(key, device["key"].encode("utf-8")):
                return None, device
        return (401, "Missing or wrong key." if local else "Missing or wrong key. Add this device in OpenCue under Settings -> MCP server and use its own key."), None

    async def asgi(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return
        if scope.get("path", "").rstrip("/") != "/mcp":
            await self._send(send, 404, {"error": "Not found"})
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        peer = (scope.get("client") or ("", 0))[0]
        refused, device = self._refusal(headers, peer)
        if refused:
            await self._send(send, refused[0], {"error": refused[1]})
            return
        _device.set(device)                                # gilt fuer diese Anfrage (jede Anfrage hat ihren eigenen Kontext)
        if device is not None:
            self.seen_devices[device["id"]] = time.time()
        if scope.get("method") != "POST":
            await self._send(send, 405, {"error": "Use POST."}, [(b"allow", b"POST")])
            return
        body = b""
        while True:
            part = await receive()
            if part["type"] == "http.disconnect":
                return
            body += part.get("body", b"")
            if len(body) > MAX_BODY:
                await self._send(send, 413, {"error": "Request too large."})
                return
            if not part.get("more_body"):
                break
        try:
            message = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            await self._send(send, 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            return
        self.last_seen = time.time()
        try:
            if isinstance(message, list):
                answers = [a for a in [await protocol.handle(m, self) for m in message[:50]] if a is not None]
                answer: Any = answers or None
            else:
                answer = await protocol.handle(message, self)
        except Exception:                           # noqa: BLE001
            logger.exception("[MCP] request failed")
            answer = {"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None, "error": {"code": -32603, "message": "Internal error"}}
        if answer is None:
            await self._send(send, 202)
        else:
            await self._send(send, 200, answer)

    # ---------------------------------------------------------------- Funktionen ausfuehren
    def _note(self, name: str, ok: bool, args: Optional[Dict[str, Any]] = None, error: str = "") -> None:
        entry = catalog.entries().get(name)
        device = _device.get()
        who = self.client if device is None else " · ".join(part for part in (device["name"], self.client) if part)
        self.log.add(name, entry.area if entry else "", entry.level if entry else "", ok, activity.summary(args or {}), error, who)

    def _blocked(self, entry: "catalog.Entry", args: Dict[str, Any], allowed: List[str]) -> str:
        """Grenzen, die an den Angaben haengen: Umwege zur freien Befehlszeile und das Ueberschreiben oder Verwerfen von Gespeichertem."""
        if entry.name != "run_command" and args.get("command") and entry.level != "read" and "run_command" not in allowed:
            return "A console command on a cue needs the function run_command (critical) under Settings -> MCP server."
        for names, argument, switch, what in (
                (("save_show_as",), "overwrite", "overwrite_showfile", "Overwriting a showfile"),
                (("create_fixture_type",), "replace", "replace_fixture_type", "Replacing a fixture type"),
                (("save_stage",), "overwrite", "overwrite_stage", "Overwriting another stage"),
                (("new_stage", "open_stage"), "discard_changes", "overwrite_stage", "Discarding unsaved changes of the stage"),
                (("save_layout",), "overwrite", "overwrite_layout", "Replacing a saved layout"),
                (("new_layout", "load_layout"), "discard_changes", "overwrite_layout", "Discarding unsaved changes of the layout")):
            if entry.name in names and common.yes(args.get(argument)) and switch not in allowed:
                return f"{what} needs the switch '{switch}' (critical) under Settings -> MCP server. Use another name, or save first."
        return ""

    async def call(self, name: str, args: Dict[str, Any]) -> Any:
        allowed = self.allowed()
        entry = catalog.entries().get(name)
        if entry is None or entry.option or name not in allowed:
            self._note(name, False, args, "not allowed")
            return {"ok": False, "error": f"The function '{name}' is not available. The user can switch it on in OpenCue under Settings -> MCP server."}
        missing = [k for k in entry.parameters.get("required", []) if args.get(k) in (None, "")]
        if missing:
            self._note(name, False, args, "Missing value(s): " + ", ".join(missing))
            return {"ok": False, "error": "Missing value(s): " + ", ".join(missing)}
        problem = self._blocked(entry, args, allowed)
        if problem:
            self._note(name, False, args, problem)
            return {"ok": False, "error": problem}
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:                      # nacheinander: parallele Aufrufe duerfen sich beim Aendern nicht ueberholen
            result = await self._run(entry, args)
        ok = not (isinstance(result, dict) and result.get("ok") is False)
        self._note(name, ok, args, "" if ok else str(result.get("error", "")))
        return result

    async def _run(self, entry: "catalog.Entry", args: Dict[str, Any]) -> Any:
        from app.ai.tools.base import ToolContext
        from app.state_manager import state

        write = entry.level != "read"
        if write and state.locked and state.lock_enabled:
            return {"ok": False, "error": "The console is locked. The user has to unlock it first."}
        if write and "console" in state.kiosk_keys and entry.area != "control":
            return {"ok": False, "error": "The console is in operator mode: only playing and controlling is possible until the user leaves it."}
        context = ToolContext(chat_id="mcp", language=state.language, scope="guide" if entry.name == "find_help" else "work")
        held, epoch = None, state.show_epoch
        if write:
            await self._backup_once(state)
            from app.show_undo import show_undo
            show_undo.begin(state, "run_command", {})
            held = show_undo.hold()
        try:
            result = await asyncio.wait_for(entry.handler(dict(args), context), CALL_TIMEOUT_S)
        except asyncio.TimeoutError:
            result = {"ok": False, "error": f"The function took longer than {CALL_TIMEOUT_S} s."}
        except asyncio.CancelledError:
            raise
        except Exception as exc:                     # noqa: BLE001 - jeder Fehler wird zu einer Antwort, die die KI lesen kann
            from app.ai.tools.manage import _text_of
            logger.info("[MCP] %s failed: %s", entry.name, exc)
            result = {"ok": False, "error": _text_of(exc)}
        finally:
            if held is not None:
                await self._finish_undo(state, held, epoch)
        if entry.name == "find_help" and isinstance(result, dict):
            result = {k: v for k, v in result.items() if k not in ("instruction", "button_hint", "buttons_you_can_offer")}
        return result

    async def _finish_undo(self, state, held: Dict[str, Any], epoch: int) -> None:
        try:
            from app import server
            from app.show_undo import show_undo
            if state.show_epoch != epoch:            # andere Show geladen / neue Show: nichts davon darf sich in die neue Show zuruecknehmen lassen
                show_undo.reset()
                await server._broadcast_undo_state()
                return
            show_undo.resume(held)
            if show_undo.end(state, "run_command", {}):
                await server._broadcast_undo_state()
        except Exception:                            # noqa: BLE001
            logger.exception("[MCP] undo step not recorded")

    async def _backup_once(self, state) -> None:
        """Vor der ersten Aenderung (neue Show geladen oder lange Pause) den Stand der Show als Sicherung festhalten."""
        now = time.monotonic()
        fresh = self._backup_epoch != state.show_epoch or now - self._last_write > BACKUP_PAUSE_S
        self._last_write = now
        if not fresh:
            return
        try:
            from app import backups
            await backups.manager.take("mcp", force=True)
            self._backup_epoch = state.show_epoch
        except Exception:                            # noqa: BLE001
            logger.exception("[MCP] backup before the first change failed")


mcp_service = McpService()
