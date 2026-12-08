# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Funktionen fuer die mitgelieferten Anleitungen (static/help/<seite>.<sprache>.md): auflisten und eine Seite (oder einen Abschnitt) ganz lesen.
find_help liefert nur Schnipsel; fuer die Befehlszeile oder die Effektsprache braucht die KI den ganzen Text."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from app import paths
from app.ai.tools.base import ToolContext, schema

MAX_CHARS = 24000


def _folder():
    return paths.project_root() / "static" / "help"


def _pages() -> List[str]:
    return sorted(p.name[:-len(".en.md")] for p in _folder().glob("*.en.md"))


def _read(page: str, language: str) -> str:
    for code in (language, "en"):
        path = _folder() / f"{page}.{code}.md"
        if path.is_file():
            return path.read_text(encoding="utf-8")
    return ""


def _sections(text: str) -> List[Tuple[str, str]]:
    """[(Ueberschrift, Text samt Ueberschrift)] nach den Ueberschriften der zweiten Ebene; der Vorspann hat keine."""
    out: List[Tuple[str, str]] = []
    for part in re.split(r"(?m)^(?=## )", text):
        title = part[3:].split("\n", 1)[0].strip() if part.startswith("## ") else ""
        out.append((title, part))
    return out


async def _list_guides(args: Dict[str, Any], ctx: ToolContext) -> Any:
    guides = []
    for page in _pages():
        text = _read(page, "en")
        title = next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), page)
        guides.append({"page": page, "title": title, "characters": len(text), "sections": [t for t, _ in _sections(text) if t]})
    return {"ok": True, "guides": guides, "hint": "read_guide(page) returns a page; with 'section' only that part."}


async def _read_guide(args: Dict[str, Any], ctx: ToolContext) -> Any:
    page = str(args.get("page", "")).strip().lower()
    if page not in _pages():
        return {"ok": False, "error": f"No guide '{page}'. Guides: " + ", ".join(_pages()) + "."}
    text = _read(page, str(args.get("language") or "en").lower()[:2])
    wanted = str(args.get("section") or "").strip().lower()
    if wanted:
        parts = [body for title, body in _sections(text) if title and wanted in title.lower()]
        if not parts:
            return {"ok": False, "error": "No such section. Sections: " + "; ".join(t for t, _ in _sections(text) if t)}
        text = "".join(parts)
    offset = max(0, int(args.get("offset") or 0))
    out: Dict[str, Any] = {"ok": True, "page": page, "text": text[offset:offset + MAX_CHARS]}
    if len(text) > offset + MAX_CHARS:
        out["continue_at_offset"] = offset + MAX_CHARS
    return out


TOOLS = {
    "list_guides": (schema(), _list_guides),
    "read_guide": (schema({"page": {"type": "string", "description": "E.g. commands, effect-studio, 3d-simulation, timeline (see list_guides)."},
                           "section": {"type": "string", "description": "Only the section(s) whose heading contains this."},
                           "language": {"type": "string", "description": "en (default), de, fr, nl, it, es."},
                           "offset": {"type": "integer", "description": "For long pages: continue here."}}, ["page"]), _read_guide),
}

TABLE = [
    ("list_guides", "help", "read", "All user guides with their sections."),
    ("read_guide", "help", "read", "Reads a whole user guide (command line, effect language, 3D simulation ...). Read it before using something you do not know."),
]
