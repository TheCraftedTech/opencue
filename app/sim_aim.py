# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Anleuchten ueber die REST-API (Ziel setzen, Auto-Fokus, Auto-Zoom, z. B. vom Hardware-Controller).

Die Berechnung bleibt in der 3D-Simulation im Browser (static/js/sim3d_boot.js, sim3d_aim.js). Der Server merkt sich, welche verbundenen Geraete gerade eine Simulation anbieten
(Nachricht `sim_aim_status`), schickt EINEM davon den Auftrag (`sim_aim_request`) und wartet hoechstens TIMEOUT Sekunden auf die Antwort (`sim_aim_reply`).
Bevorzugt wird der Rechner, auf dem OpenCue laeuft, sonst das Geraet, das sich zuerst gemeldet hat (stabile Wahl: Zielmodus und Abfragen bleiben beim selben Geraet).
"""
from __future__ import annotations

import asyncio
import itertools
import math
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

TIMEOUT = 2.0                # laengstes Warten auf die Antwort eines Auftrags (Auto-Fokus / Zoom / Zielmodus)
STATUS_TIMEOUT = 1.0         # die Abfrage des Stands muss sofort kommen
CACHE_S = 1.0                # so lange gilt der zuletzt abgefragte Stand (die Vorgabe erlaubt hoechstens 1,5 s)
RADIUS_MIN, RADIUS_MAX = 0.05, 20.0
UNAVAILABLE: Dict[str, Any] = {"available": False, "aimable": 0, "armed": False, "radius": 0, "zoom": None}

Send = Callable[[Any, Dict[str, Any]], Awaitable[None]]


def _count(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def _number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return round(number, 3) if math.isfinite(number) else 0.0


def clean_status(reply: Dict[str, Any]) -> Dict[str, Any]:
    zoom = reply.get("zoom")
    if isinstance(zoom, dict) and zoom.get("kind") in ("one", "all", "span"):
        zoom = {"kind": zoom["kind"], "min": _number(zoom.get("min")), "max": _number(zoom.get("max"))}
    else:
        zoom = None
    return {"available": True, "aimable": _count(reply.get("aimable")), "armed": reply.get("armed") is True, "radius": _number(reply.get("radius")), "zoom": zoom}


class SimAimRelay:
    def __init__(self) -> None:
        self._offers: Dict[Any, float] = {}              # Verbindung -> seit wann sie eine Simulation anbietet
        self._failed: set = set()                        # Verbindungen, die zuletzt nicht geantwortet haben (stehen hinten an, bis sie sich neu melden oder antworten)
        self._pending: Dict[str, Tuple[Any, "asyncio.Future"]] = {}
        self._ids = itertools.count(1)
        self._cache: Optional[Tuple[float, tuple, Any, Dict[str, Any]]] = None       # (Zeit, Auswahl, Verbindung, Stand)
        self._asking: Optional[Tuple[tuple, "asyncio.Task"]] = None

    # ---- Meldungen der Geraete
    def offer(self, connection: Any, available: bool) -> None:
        """Meldung eines Geraets (sim_aim_status)."""
        self._failed.discard(connection)
        if available:
            self._offers.setdefault(connection, time.monotonic())
        else:
            self._offers.pop(connection, None)
        self._cache = None

    def drop(self, connection: Any) -> None:
        """Verbindung weg."""
        self.offer(connection, False)
        for owner, future in list(self._pending.values()):
            if owner is connection and not future.done():
                future.set_result(None)

    def reply(self, connection: Any, payload: Dict[str, Any]) -> None:
        entry = self._pending.get(str(payload.get("id")))
        if entry is not None and entry[0] is connection and not entry[1].done():             # nur das gefragte Geraet darf antworten
            entry[1].set_result(payload)

    # ---- Auftraege
    def candidates(self, usable: Callable[[Any], bool], is_local: Callable[[Any], bool]) -> List[Any]:
        found = [c for c in self._offers if usable(c)]
        found.sort(key=lambda c: (c in self._failed, not is_local(c), self._offers.get(c, 0.0)))
        return found

    async def _ask(self, send: Send, connection: Any, op: str, data: Dict[str, Any], timeout: float) -> Optional[Dict[str, Any]]:
        request_id = str(next(self._ids))
        future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = (connection, future)
        try:
            await send(connection, {"type": "sim_aim_request", "payload": {**data, "id": request_id, "op": op}})
            reply = await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError:
            reply = None
        except Exception:                                  # Verbindung eben abgebrochen
            reply = None
        finally:
            self._pending.pop(request_id, None)
        if reply is None:
            self._failed.add(connection)
        else:
            self._failed.discard(connection)
        return reply

    async def request(self, send: Send, devices: List[Any], op: str, data: Dict[str, Any], timeout: float = TIMEOUT) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
        """Auftrag an das erste Geraet, das wirklich eine Simulation hat. Antwortet eines nicht, wird KEIN anderes gefragt (es koennte den Auftrag noch ausfuehren)."""
        for connection in devices:
            reply = await self._ask(send, connection, op, data, timeout)
            if reply is None:
                return None, None
            if reply.get("available") is True:
                return connection, reply
            self.offer(connection, False)                  # die Simulation ist inzwischen weg (nichts ausgefuehrt): das naechste Geraet
        return None, None

    async def status(self, send: Send, devices: List[Any], selection: List[str]) -> Dict[str, Any]:
        key = tuple(selection)
        cache = self._cache
        if cache is not None and cache[1] == key and cache[2] in devices and time.monotonic() - cache[0] <= CACHE_S:
            return cache[3]
        if self._asking is None or self._asking[0] != key or self._asking[1].done():          # gleichzeitige Abfragen teilen sich eine
            self._asking = (key, asyncio.ensure_future(self._fetch_status(send, devices, key)))
        return await asyncio.shield(self._asking[1])

    async def _fetch_status(self, send: Send, devices: List[Any], key: tuple) -> Dict[str, Any]:
        connection, reply = await self.request(send, devices, "status", {"ids": list(key)}, STATUS_TIMEOUT)
        if reply is None:
            return dict(UNAVAILABLE)
        result = clean_status(reply)
        self._cache = (time.monotonic(), key, connection, result)
        return result

    def forget_status(self) -> None:
        self._cache = None


relay = SimAimRelay()
