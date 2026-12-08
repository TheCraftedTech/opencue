# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bilder und Ziel-Berechnungen der 3D-Simulation auf Anforderung des Servers (fuer den MCP-Server).

Gerechnet wird in einer verbundenen Oberflaeche (static/js/sim3d_shot.js): sie baut dafuer eine eigene, unsichtbare 3D-Szene auf - die Ansicht des Benutzers bleibt unberuehrt, es muss
kein 3D-Panel offen sein. Der Server schickt EINEM Geraet `sim_shot_request` {id, op, ...} und wartet auf `sim_shot_reply` {id, ok, ...}. Bevorzugt wird der Rechner, auf dem OpenCue
laeuft."""
from __future__ import annotations

import asyncio
import itertools
from typing import Any, Dict, Optional, Tuple

TIMEOUT = 50.0                 # erstes Bild: Modelle laden und Shader uebersetzen dauert auf schwacher Grafik

_pending: Dict[str, Tuple[Any, "asyncio.Future"]] = {}
_ids = itertools.count(1)


def reply(connection: Any, payload: Dict[str, Any]) -> None:
    entry = _pending.get(str(payload.get("id")))
    if entry is not None and entry[0] is connection and not entry[1].done():          # nur das gefragte Geraet darf antworten
        entry[1].set_result(payload)


def drop(connection: Any) -> None:
    for owner, future in list(_pending.values()):
        if owner is connection and not future.done():
            future.set_result(None)


def _device() -> Optional[Any]:
    from app import server
    bus = server.event_bus
    from app import ui_shot
    connected = [c for c in list(bus._connections) if bus.is_connected(c) and not ui_shot.is_shot(c)]
    local = [c for c in connected if bus.is_local(c)]
    return (local or connected or [None])[0]


async def request(op: str, data: Dict[str, Any], timeout: float = TIMEOUT) -> Dict[str, Any]:
    """Antwort der Oberflaeche; {"ok": False, "error": ...} wenn keine da ist oder sie nicht antwortet."""
    from app import server
    connection = _device()
    if connection is None:
        return {"ok": False, "error": "No OpenCue window is open, so nothing can be drawn. The user has to open the OpenCue window (or the web page on this computer)."}
    request_id = "s" + str(next(_ids))
    future = asyncio.get_running_loop().create_future()
    _pending[request_id] = (connection, future)
    try:
        await server.event_bus.send_to(connection, {"type": "sim_shot_request", "payload": {**data, "id": request_id, "op": op}})
        answer = await asyncio.wait_for(future, timeout)
    except asyncio.TimeoutError:
        return {"ok": False, "error": "The OpenCue window did not answer in time. It may be minimised or busy - try again."}
    except Exception:                                  # noqa: BLE001 - Verbindung eben abgebrochen
        answer = None
    finally:
        _pending.pop(request_id, None)
    if not isinstance(answer, dict):
        return {"ok": False, "error": "The OpenCue window closed the connection. Try again."}
    if answer.get("ok") is not True:
        return {"ok": False, "error": str(answer.get("error") or "The 3D view could not be drawn.")[:300]}
    return answer
