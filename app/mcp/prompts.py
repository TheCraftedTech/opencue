# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fertige Vorlagen (MCP "prompts"): haeufige Aufgaben, die man in Claude direkt auswaehlen kann, statt sie zu beschreiben. Claude Desktop zeigt sie beim Plus-Zeichen, Claude Code
als Befehl /mcp__opencue__<name>. Titel und Beschreibung stehen in den Sprachdateien (MCP_PROMPT_<NAME> / _DESC), der Auftrag selbst ist Englisch und verlangt die Antwort in der
Sprache von OpenCue. Vorlagen geben keine Rechte: was die KI dabei darf, bestimmen weiter die Schalter."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app import paths

_LANGUAGES = {"de": "German", "en": "English", "fr": "French", "nl": "Dutch", "it": "Italian", "es": "Spanish"}

# Name -> (Angaben [(Name, Beschreibung, noetig)], Auftrag)
PROMPTS: Dict[str, tuple] = {
    "check_show": ([],
                   "Check my OpenCue show. Call check_show, show_overview and read_all_cues. Report what is really a problem first, then what could be better, in short plain words "
                   "(cue numbers and fixture numbers, no internal names). Do not change anything: at the end, offer what you could fix and wait for my answer."),
    "cue_overview": ([("cuelist", "Name of a cue list (empty = all).", False)],
                     "Give me an overview of my cues{in_list}. Call read_all_cues. For every cue list a compact table: number, name, what it does in a few words, fade, trigger. "
                     "Mention cues that look wrong or identical. Do not change anything."),
    "name_cues": ([("cuelist", "Name of a cue list (empty = all).", False), ("style", "How the names should sound (optional).", False)],
                  "Give my cues sensible names{in_list}. Call read_all_cues and derive each name from what the cue does (colour, brightness, position, effects) and from its place in the "
                  "show; keep names that already say something meaningful. Names are short (2-4 words), in {language}, and different from each other.{style} First show me a table with "
                  "number, old name, new name and wait for my OK. Then rename them all in one call of edit_cues."),
    "music_to_cues": ([("song", "Name of the audio file in the show (list_media).", True), ("mood", "Mood or idea (optional).", False)],
                      "Build a light show to the music '{song}'.{mood} Look at the show first (list_fixtures, list_groups, list_variables, list_effects, read_all_cues). Analyse the music "
                      "with analyze_music, then propose the plan (sections, looks, cue times) and wait for my OK. Then create a new cue list with create_cue, put the cues on the global "
                      "timecode with set_timeline_cues and tell me how to play it. Do not touch existing cue lists and do not save the show."),
    "build_stage": ([("description", "What the venue looks like: size, stage, trusses, where the lamps hang.", True)],
                    "Build my 3D stage: {description}. Read the stage first (read_stage, list_fixtures). If important measures are missing, ask me. Then add the objects, place the "
                    "patched fixtures where they hang, check the result with stage_picture (overview) and correct it until it looks right. Save the stage only if I ask."),
    "tidy_layout": ([("purpose", "What the screen is used for (optional).", False)],
                    "Make my user interface layout clear and practical.{purpose} Look at it first (read_layout, layout_picture, list_panel_types). Tell me what you would change and wait "
                    "for my OK. Then arrange the panels without overlaps, use dividers and text boxes for headings, and check with layout_picture. Do not save the layout unless I ask."),
}


def _texts(language: str) -> Dict[str, str]:
    found: Dict[str, str] = {}
    for code in ("en", language):
        try:
            data = json.loads((paths.project_root() / "static" / "locales" / f"{code}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        found.update({k: v for k, v in data.items() if k.startswith("MCP_PROMPT_")})
    return found


def listing(language: str) -> List[Dict[str, Any]]:
    texts = _texts(language)
    return [{"name": name, "title": texts.get(f"MCP_PROMPT_{name.upper()}", name), "description": texts.get(f"MCP_PROMPT_{name.upper()}_DESC", ""),
             "arguments": [{"name": a, "description": d, "required": needed} for a, d, needed in arguments]} for name, (arguments, _text) in PROMPTS.items()]


def get(name: str, given: Dict[str, Any], language: str) -> Optional[Dict[str, Any]]:
    if name not in PROMPTS:
        return None
    value = {key: " ".join(str(given.get(key) or "").split())[:600] for key in ("cuelist", "style", "song", "mood", "description", "purpose")}
    spoken = _LANGUAGES.get(language, "English")
    fill = {
        "in_list": f" in the cue list '{value['cuelist']}'" if value["cuelist"] else "",
        "style": f" Style: {value['style']}." if value["style"] else "",
        "song": value["song"] or "(ask me which one)",
        "mood": f" Mood: {value['mood']}." if value["mood"] else "",
        "description": value["description"] or "(ask me what it looks like)",
        "purpose": f" It is used for: {value['purpose']}." if value["purpose"] else "",
        "language": spoken,
    }
    text = PROMPTS[name][1].format(**fill) + f"\n\nAnswer in {spoken}."
    return {"description": _texts(language).get(f"MCP_PROMPT_{name.upper()}_DESC", ""), "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
