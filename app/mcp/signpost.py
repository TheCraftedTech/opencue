# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Was die KI am Bildschirm des Menschen tun kann (static/js/ai_signpost.js), nur in den Fenstern des Hauptrechners:
  show_user_guide  eine Wegweiser-Karte mit Schritten; "Zeigen" oeffnet den Ort eines Schritts und hebt ihn hervor.
  open_dialog      ein Fenster des Programms oeffnen (Einstellungsseite, MIDI-Belegung, Tastatur, Dateimanager, Anleitung, Panel als Fenster ...). Es wird nur geoeffnet.
  ask_user         ein eigenes Dialogfenster mit Text und Knoepfen; die Antwort geht an die KI zurueck."""
from __future__ import annotations

import asyncio
import itertools
import re
from typing import Any, Dict, List, Tuple

from app import paths
from app.ai.tools.base import ToolContext, schema
from app.mcp import common

SETTINGS_PAGES = ("general", "appearance", "dmx-network", "io", "defaults", "keyboard", "midi", "osc", "timecode", "remote", "security", "mcp", "ai", "api", "voice", "dictation", "advanced")
MAX_STEPS = 12
_ids = itertools.count(1)


# Fenster, die sich oeffnen lassen: Name -> Menueeintrag (data-action). Nur Eintraege, die nichts tun ausser ein Fenster zu zeigen.
DIALOGS = {"midi": "open-midi-modal", "dj-controller": "open-controller-modal", "keyboard": "open-hotkeys-modal", "shortcuts": "open-shortcuts-modal", "osc": "open-osc-modal", "dmx-input": "open-dmx-in-modal",
           "schedule": "open-schedule-modal", "add-panel": "open-add-panel-modal", "fixture-library": "fixture-library", "fixture-import": "open-fixture-import",
           "mvr-import": "open-mvr-import", "mvr-export": "open-mvr-export", "stage-json": "open-sim-json", "gui-scale": "open-gui-scale-modal", "backups": "restore-backup",
           "open-show": "open-show", "save-show-as": "save-show-as", "print": "open-report-modal", "whats-new": "open-whats-new", "about": "open-about-modal"}
FILE_KINDS = ("shows", "layouts", "stages", "models", "media", "effects", "fixtures", "trash")
ASK_WAIT_S = 45
_asked: Dict[str, Any] = {}          # die zuletzt gestellte Frage: {"id", "done": asyncio.Event, "answer": Knopf | None, "payload": ...}


def _window_open(bus: Any) -> bool:
    from app import ui_shot
    return any(bus.is_local(c) and not ui_shot.is_shot(c) for c in list(bus._connections) if bus.is_connected(c))


def menu_actions() -> List[str]:
    """Die Eintraege der Menueleiste (data-action in der Seite)."""
    try:
        html = (paths.project_root() / "templates" / "index.html").read_text(encoding="utf-8")
    except OSError:
        return []
    bar = html[html.find('<nav class="menubar"'):]
    bar = bar[:bar.find("</nav>")]
    return sorted(set(re.findall(r'data-action="([a-z0-9-]+)"', bar)))


def _guides() -> List[str]:
    return sorted(p.name[:-len(".en.md")] for p in (paths.project_root() / "static" / "help").glob("*.en.md"))


def _place(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    kind, _, name = text.partition(":")
    if kind == "settings" and name in SETTINGS_PAGES:
        return text
    if kind == "menu" and name in menu_actions():
        return text
    if kind == "guide" and name in _guides():
        return text
    if kind == "panel":
        from app.panel_registry import PanelRegistry
        if PanelRegistry.is_known(name):
            return text
    raise ValueError(f"Unknown place '{value}'. Places: settings:<{' | '.join(SETTINGS_PAGES)}>, menu:<{' | '.join(menu_actions())}>, guide:<{' | '.join(_guides())}>, panel:<panel type>.")


def _target(value: Any) -> str:
    text = str(value or "").strip().lower()
    kind, _, name = text.partition(":")
    if text in DIALOGS:
        return "menu:" + DIALOGS[text]
    if kind == "files" and name in FILE_KINDS:
        return text
    if kind in ("settings", "guide"):
        return _place(text)
    if kind == "panel":
        from app.panel_registry import PanelRegistry
        if PanelRegistry.is_known(name) and name not in ("button", "fader", "toggle"):
            return text
    raise ValueError(f"Unknown window '{value}'. Windows: {', '.join(DIALOGS)}, files:<{' | '.join(FILE_KINDS)}>, settings:<{' | '.join(SETTINGS_PAGES)}>, guide:<{' | '.join(_guides())}>, "
                     "panel:<panel type> (that panel as a window, e.g. the effect studio or the timeline).")


async def _open_dialog(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    target = _target(args.get("window"))
    if not _window_open(server.event_bus):
        return {"ok": False, "error": "No OpenCue window is open on this computer."}
    await server.event_bus.broadcast({"type": "ai_open", "payload": {"target": target}})
    return {"ok": True, "opened": args.get("window"), "note": "The window is on the user's screen. Use ask_user or show_user_guide to say what to do there."}


def answer(question_id: Any, button: Any) -> bool:
    """Antwort aus dem Fenster (Route /api/mcp/answer). button None = Fenster geschlossen."""
    if not _asked or _asked["id"] != question_id or _asked["done"].is_set():
        return False
    _asked["answer"] = button if isinstance(button, str) and button in _asked["payload"]["buttons"] else None
    _asked["done"].set()
    return True


async def _ask_user(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    bus = server.event_bus
    text = str(args.get("text") or "").strip()[:2000]
    if text:
        if not _window_open(bus):
            return {"ok": False, "error": "No OpenCue window is open on this computer."}
        raw = common.decoded(args.get("buttons")) or []
        buttons = [b for b in (" ".join(str(x).split())[:40] for x in (raw if isinstance(raw, list) else [raw])) if b][:4] or ["OK"]
        payload = {"id": next(_ids), "title": " ".join(str(args.get("title") or "").split())[:100], "text": text, "buttons": buttons}
        _asked.clear()
        _asked.update({"id": payload["id"], "payload": payload, "answer": None, "done": asyncio.Event()})
        await bus.broadcast({"type": "ai_ask", "payload": payload})
    elif not _asked:
        return {"ok": False, "error": "There is no open question. Give 'text' to ask one."}
    question = dict(_asked)
    try:
        await asyncio.wait_for(question["done"].wait(), ASK_WAIT_S)
    except asyncio.TimeoutError:
        return {"ok": True, "answered": False, "note": "No answer yet; the dialog stays open. Call ask_user without 'text' to wait for it again."}
    chosen = _asked.get("answer") if _asked.get("id") == question["id"] else None
    await bus.broadcast({"type": "ai_ask", "payload": {"id": question["id"], "done": True}})
    return {"ok": True, "answered": chosen is not None, "button": chosen, **({} if chosen is not None else {"note": "The user closed the dialog without choosing."})}


async def _show_user_guide(args: Dict[str, Any], ctx: ToolContext) -> Any:
    from app import server
    raw = common.decoded(args.get("steps")) or []
    steps = [s if isinstance(s, dict) else {"text": s} for s in (raw if isinstance(raw, list) else [raw])]
    bus = server.event_bus
    if not _window_open(bus):
        return {"ok": False, "error": "No OpenCue window is open on this computer."}
    if not steps:
        await bus.broadcast({"type": "ai_signpost", "payload": {"id": 0, "steps": []}})
        return {"ok": True, "closed": True}
    clean = []
    for step in steps[:MAX_STEPS]:
        text = " ".join(str(step.get("text") or "").split())[:400]
        if not text:
            return {"ok": False, "error": "Every step needs a 'text'."}
        clean.append({"text": text, "place": _place(step.get("place"))})
    await bus.broadcast({"type": "ai_signpost", "payload": {"id": next(_ids), "title": " ".join(str(args.get("title") or "").split())[:100], "steps": clean}})
    return {"ok": True, "shown": len(clean), "note": "The card is on the user's screen. It does not tell you what the user does."}


TOOLS: Dict[str, Tuple[Dict[str, Any], Any]] = {
    "show_user_guide": (schema({"title": {"type": "string"},
                                "steps": {"type": "array", "items": {"type": "object"},
                                          "description": 'Short steps in the user\'s language: [{"text": "Open the DMX settings", "place": "settings:dmx-network"}]. place (optional): settings:<page>, menu:<entry>, '
                                                         "guide:<page>, panel:<type>. An empty list closes the card."}}, ["steps"]), _show_user_guide),
    "open_dialog": (schema({"window": {"type": "string", "description": "midi, keyboard, shortcuts, osc, dmx-input, schedule, add-panel, fixture-library, backups, ... | files:<kind> | "
                                                                       "settings:<page> | guide:<page> | panel:<type>"}}, ["window"]), _open_dialog),
    "ask_user": (schema({"title": {"type": "string"}, "text": {"type": "string", "description": "The question or message, in the user's language. Left out: wait again for the open question."},
                         "buttons": {"type": "array", "items": {"type": "string"}, "description": "1-4 answers (default OK)."}}), _ask_user),
}

TABLE = [
    ("show_user_guide", "help", "read", "Shows the user a signpost card in OpenCue: numbered steps, with buttons that show the place. Use it when the user has to do something (a password, plugging in a device, "
                                        "something you may not change) or wants to learn how it works."),
    ("open_dialog", "help", "read", "Opens a window of OpenCue on the user's screen (for example the MIDI or keyboard assignment, a settings page, the file manager, a guide). Nothing is changed."),
    ("ask_user", "help", "read", "Shows an own dialog with your text and up to four buttons and returns what the user pressed. For decisions the user has to make."),
]
