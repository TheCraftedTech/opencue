# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gemeinsames der MCP-Funktionen: dieselben Nachrichten schicken wie die Oberflaeche (damit dieselben Pruefungen und Meldungen an alle Geraete gelten), Angaben saeubern,
Listen-Eintraege (Zeitplan, MIDI, OSC ...) ergaenzen und der Schutz fuer Befehle, die loeschen oder ueberschreiben."""
from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace
from typing import Any, Dict, List

DESTRUCTIVE = re.compile(r"\b(delete|overwrite)\b", re.IGNORECASE)


def allowed(name: str) -> bool:
    from app.mcp.service import mcp_service
    return name in mcp_service.allowed()


def need(name: str, what: str) -> None:
    """ValueError, wenn der Schalter (Einstellungen -> MCP-Server) nicht an ist."""
    if not allowed(name):
        raise ValueError(f"{what} needs the switch '{name}' (critical) under Settings -> MCP server. The user has to turn it on.")


def command(value: Any, where: str = "command") -> str:
    """Ein Befehl der Befehlszeile, der spaeter von allein oder per Tastendruck laeuft: loeschende nur mit dem Schalter delete_commands."""
    text = " ".join(str(value or "").split())
    if text and DESTRUCTIVE.search(text):
        need("delete_commands", f"'{where}': a command that deletes or overwrites")
    return text


def yes(value: Any) -> bool:
    return value is True or str(value).strip().lower() in ("true", "1", "yes", "on")


def decoded(value: Any) -> Any:
    """Manche Programme schicken Listen und Objekte als Text."""
    if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def given(args: Dict[str, Any], *keys: str) -> Dict[str, Any]:
    return {k: decoded(args[k]) for k in keys if args.get(k) not in (None, "")}


def items(args: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    raw = decoded(args.get(key))
    if raw in (None, ""):
        return []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise ValueError(f"'{key}' must be a list of objects.")
    return raw


def upsert(current: List[Dict[str, Any]], new: List[Dict[str, Any]], what: str) -> List[Dict[str, Any]]:
    """Eintraege mit vorhandener id aendern (nur die genannten Felder), Eintraege ohne id anhaengen. Nichts wird entfernt."""
    result = [dict(entry) for entry in current]
    index = {entry.get("id"): n for n, entry in enumerate(result)}
    for item in new:
        key = str(item.get("id") or "").strip()
        if key:
            if key not in index:
                raise ValueError(f"There is no {what} with the id '{key}'. Leave 'id' out to add a new one.")
            result[index[key]] = {**result[index[key]], **item}
        else:
            result.append({k: v for k, v in item.items() if k != "id"})
    return result


def without(current: List[Dict[str, Any]], ids: Any, what: str) -> List[Dict[str, Any]]:
    wanted = decoded(ids)
    wanted = {str(x) for x in (wanted if isinstance(wanted, list) else [wanted]) if x not in (None, "")}
    if not wanted:
        raise ValueError("Give the ids of the entries to remove.")
    unknown = wanted - {str(e.get("id")) for e in current}
    if unknown:
        raise ValueError(f"No {what} with the id(s): " + ", ".join(sorted(unknown)))
    return [dict(e) for e in current if str(e.get("id")) not in wanted]


# ------------------------------------------------------------------------------------------------------------------ Nachrichten wie die Oberflaeche
class _Outbox:
    dead = False

    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.messages: List[Dict[str, Any]] = []

    def push(self, text: str, droppable: bool, live: Any) -> None:
        self.messages.append(json.loads(text))


async def ui(message_type: str, payload: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Eine Nachricht verarbeiten, als kaeme sie vom Fenster der Konsole. Zurueck: {Antwort-Typ: Inhalt} - nur die Antworten an den Absender."""
    from app import server
    window = SimpleNamespace(state=SimpleNamespace(is_local=True, cid="mcp", outbox=_Outbox()))
    await server._process_client_message(window, message_type, payload)
    return {m.get("type"): m.get("payload") for m in window.state.outbox.messages}


class Request:
    """Fuer vorhandene HTTP-Funktionen, die ihren Inhalt aus der Anfrage lesen."""

    def __init__(self, body: Dict[str, Any]) -> None:
        self._body = body
        self.client = SimpleNamespace(host="127.0.0.1")
        self.query_params: Dict[str, str] = {}

    async def json(self) -> Dict[str, Any]:
        return self._body


def reply(response: Any) -> Dict[str, Any]:
    """Inhalt einer JSONResponse."""
    return json.loads(bytes(response.body).decode("utf-8")) if hasattr(response, "body") else dict(response)
