# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
controller_modes.py
Die Modi des DJ-Pults: je Modus eine vollstaendige Belegung. Zwei feste ("program" = Programmieren, "play" = Abspielen) und beliebig viele eigene.

Jeder Modus ist eine Datei im Ordner controller/ des Datenordners (der Dateimanager zeigt ihn als "DJ-Pult"):

    {"opencue_controller": 1, "device": "hercules_rmx", "name": "...", "builtin": "program" | "play" | "", "bindings": {...}}

Ein fester Modus hat nur dann eine Datei, wenn er geaendert wurde; ohne Datei gilt die Vorbelegung des Geraets. Die Kennung eines Modus ist "program", "play" oder
der Name des eigenen Modus. Welcher Modus aktiv ist, steht in der App-Config (`controller`: {"enabled", "echo", "mode"}).
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app import paths as _paths
from app import trash
from app.controller_engine import normalize
from app.controllers import rmx

logger = logging.getLogger("opencue.controller")

BUILTIN = rmx.BUILTIN_MODES
BUILTIN_NAMES = {"program": "Programmieren", "play": "Abspielen"}         # nur Ersatz; die Oberflaeche uebersetzt selbst
_BUILTIN_FILES = {mode: f"builtin-{mode}.json" for mode in BUILTIN}
_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
RESERVED_NAMES = {"program", "play", "next", "mode"}                      # Woerter des Befehls "DJ ..."
MAX_MODES = 50
MAX_FILE_BYTES = 512 * 1024


class ModeError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code, self.message = code, message or code


def clean_name(value: Any) -> str:
    return re.sub(r"\s+", " ", value if isinstance(value, str) else "").replace('"', "'").strip()[:40]


def _stem(name: str) -> str:
    text = _FORBIDDEN.sub("_", name).strip(". ")[:40]
    if not text or text.split(".")[0].upper() in _RESERVED or text.lower().startswith("builtin-"):
        return "Modus"
    return text


def read_file(path: Path) -> Optional[Dict[str, Any]]:
    """Inhalt einer Modus-Datei oder None (kaputt, fremdes Geraet, zu gross)."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or not data.get("opencue_controller") or data.get("device", rmx.ID) != rmx.ID or not isinstance(data.get("bindings"), dict):
        return None
    return data


def _payload(name: str, builtin: str, bindings: Dict[str, Any]) -> str:
    return json.dumps({"opencue_controller": 1, "device": rmx.ID, "name": name, "builtin": builtin, "bindings": bindings}, indent=2, ensure_ascii=False)


def _write(path: Path, name: str, builtin: str, bindings: Dict[str, Any]) -> None:
    partial = path.with_name("." + path.name + ".part")
    partial.write_text(_payload(name, builtin, bindings), encoding="utf-8")
    partial.replace(path)


def clean_bindings(bindings: Any) -> Dict[str, Any]:
    return normalize({"bindings": bindings if isinstance(bindings, dict) else {}})["bindings"]


def builtin_of(path: Path) -> str:
    return next((mode for mode, filename in _BUILTIN_FILES.items() if path.name == filename), "")


def _own() -> Dict[str, Path]:
    """Eigene Modi: Name -> Datei (bei gleichem Namen gewinnt die erste, die anderen bleiben unsichtbar liegen)."""
    found: Dict[str, Path] = {}
    taken = set(RESERVED_NAMES)
    for path in sorted(_paths.controller_dir().glob("*.json"), key=lambda p: p.name.lower()):
        if path.name.startswith(".") or builtin_of(path):
            continue
        data = read_file(path)
        name = clean_name(data.get("name") or path.stem) if data else ""
        if not name or len(found) >= MAX_MODES:
            continue
        unique, n = name, 2
        while unique.lower() in taken:
            unique, n = f"{name} ({n})", n + 1
        taken.add(unique.lower())
        found[unique] = path
    return found


def path_of(mode_id: str) -> Optional[Path]:
    """Die Datei eines Modus (None: fester Modus ohne eigene Aenderung oder unbekannt)."""
    if mode_id in BUILTIN:
        path = _paths.controller_dir() / _BUILTIN_FILES[mode_id]
        return path if path.is_file() else None
    return _own().get(mode_id)


def exists(mode_id: str) -> bool:
    return mode_id in BUILTIN or mode_id in _own()


def listing() -> List[Dict[str, Any]]:
    """Alle Modi in der Reihenfolge, in der "DJ Next" sie durchlaeuft: die festen, dann die eigenen nach Namen."""
    out = [{"id": mode, "name": BUILTIN_NAMES[mode], "builtin": True, "changed": path_of(mode) is not None} for mode in BUILTIN]
    out += [{"id": name, "name": name, "builtin": False, "changed": True} for name in sorted(_own(), key=str.lower)]
    return out


def bindings(mode_id: str) -> Optional[Dict[str, Any]]:
    """Die bereinigte Belegung eines Modus; None, wenn es ihn nicht gibt."""
    if not exists(mode_id):
        return None
    path = path_of(mode_id)
    data = read_file(path) if path is not None else None
    if data is None:
        return clean_bindings(rmx.default_bindings(mode_id)) if mode_id in BUILTIN else {}
    return clean_bindings(data["bindings"])


def export_file(mode_id: str) -> Optional[Tuple[str, bytes]]:
    """(Dateiname, Inhalt) eines Modus fuer das Export-Paket einer Show; ein unveraenderter fester Modus hat keine Datei und wird hier erzeugt."""
    if not exists(mode_id):
        return None
    path = path_of(mode_id)
    if path is not None:
        return path.name, path.read_bytes()
    if mode_id not in BUILTIN:
        return None
    return _BUILTIN_FILES[mode_id], _payload(BUILTIN_NAMES[mode_id], mode_id, bindings(mode_id) or {}).encode("utf-8")


def resolve(word: Any) -> Optional[str]:
    """Kennung zu einem getippten Namen (gross / klein egal; die festen auch mit ihrem deutschen Namen)."""
    text = clean_name(word).lower()
    for entry in listing():
        if text in (entry["id"].lower(), entry["name"].lower()):
            return entry["id"]
    return None


def save(mode_id: str, new_bindings: Any) -> None:
    """Belegung eines vorhandenen Modus schreiben. Ein fester Modus, der wieder der Vorbelegung entspricht, braucht keine Datei."""
    if not exists(mode_id):
        raise ModeError("unknown", f"There is no mode '{mode_id}'.")
    clean = clean_bindings(new_bindings)
    if mode_id in BUILTIN:
        path = _paths.controller_dir() / _BUILTIN_FILES[mode_id]
        if clean == clean_bindings(rmx.default_bindings(mode_id)):
            path.unlink(missing_ok=True)                                # nichts Eigenes darin: die Vorbelegung steht im Programm
            return
        _write(path, BUILTIN_NAMES[mode_id], mode_id, clean)
    else:
        _write(_own()[mode_id], mode_id, "", clean)


def _free_path(name: str) -> Path:
    directory, stem = _paths.controller_dir(), _stem(name)
    path, n = directory / f"{stem}.json", 2
    while path.exists():
        path, n = directory / f"{stem} ({n}).json", n + 1
    return path


def _check_new_name(name: Any, own: str = "") -> str:
    text = clean_name(name)
    if not text:
        raise ModeError("name", "The name is missing.")
    taken = {n.lower() for n in _own() if n != own} | RESERVED_NAMES | {v.lower() for v in BUILTIN_NAMES.values()}
    if text.lower() in taken:
        raise ModeError("exists", f"The name '{text}' is already used.")
    return text


def create(name: Any, new_bindings: Any) -> str:
    text = _check_new_name(name)
    if len(_own()) >= MAX_MODES:
        raise ModeError("too_many", f"At most {MAX_MODES} own modes.")
    _write(_free_path(text), text, "", clean_bindings(new_bindings))
    return text


def rename(mode_id: str, name: Any) -> str:
    own = _own()
    if mode_id not in own:
        raise ModeError("unknown" if mode_id not in BUILTIN else "builtin", "Only own modes can be renamed.")
    text = _check_new_name(name, own=mode_id)
    old = own[mode_id]
    data = read_file(old) or {}
    target = old if _stem(text).lower() == old.stem.lower() else _free_path(text)
    _write(target, text, "", clean_bindings(data.get("bindings")))
    if target != old:
        old.unlink(missing_ok=True)
    return text


def delete(mode_id: str) -> None:
    """Eigener Modus: in den Papierkorb. Fester Modus: die eigene Fassung in den Papierkorb, es gilt wieder die Vorbelegung."""
    path = path_of(mode_id)
    if path is None:
        if mode_id in BUILTIN:
            return
        raise ModeError("unknown", f"There is no mode '{mode_id}'.")
    try:
        trash.discard("controller", BUILTIN_NAMES.get(mode_id, mode_id), [path])
    except (OSError, trash.TrashError) as exc:
        raise ModeError("delete_failed", f"The mode could not be moved to the trash: {exc}") from exc


def import_data(data: Any, fallback_name: str) -> Dict[str, Any]:
    """Eine Modus-Datei aufnehmen (Dateimanager-Upload, ZIP, Import im Dialog), ohne je etwas zu ueberschreiben:
    gleicher Inhalt = "identical", Name belegt = "copy" unter freiem Namen, sonst "created". -> {"id", "status", "original"}"""
    if not isinstance(data, dict) or not data.get("opencue_controller") or data.get("device", rmx.ID) != rmx.ID or not isinstance(data.get("bindings"), dict):
        raise ModeError("invalid", "This is not a mapping file of the DJ console.")
    clean = clean_bindings(data["bindings"])
    builtin = data.get("builtin") if data.get("builtin") in BUILTIN else ""
    if builtin:                                                          # Sicherung eines festen Modus
        if clean == bindings(builtin):
            return {"id": builtin, "status": "identical", "original": None}
        if path_of(builtin) is None:
            _write(_paths.controller_dir() / _BUILTIN_FILES[builtin], BUILTIN_NAMES[builtin], builtin, clean)
            return {"id": builtin, "status": "created", "original": None}
    original = clean_name(data.get("name") or fallback_name) or "Modus"
    own = {name.lower(): name for name in _own()}
    taken = set(own) | RESERVED_NAMES | {v.lower() for v in BUILTIN_NAMES.values()}
    name, n = original, 1
    while name.lower() in taken:
        if name.lower() in own and bindings(own[name.lower()]) == clean:
            return {"id": own[name.lower()], "status": "identical", "original": None}
        n += 1
        name = f"{original} ({n})"
    create(name, clean)
    return {"id": name, "status": "created" if name == original else "copy", "original": original if name != original else None}


def migrate(stored: Dict[str, Any]) -> bool:
    """Aeltere Fassung: die eine Belegung stand in der App-Config. Sie wird zum Modus "Programmieren"; unveraenderte Vorbelegungen ruecken auf den neuen Stand,
    eigene Aenderungen bleiben. -> True, wenn `stored` geaendert wurde (dann speichern)."""
    old = stored.get("bindings")
    if not isinstance(old, dict):
        return False
    before = clean_bindings(_first_defaults())
    current = clean_bindings(rmx.default_bindings("program"))
    mine = clean_bindings(old)
    merged: Dict[str, Any] = {}
    for key in rmx.BY_KEY:
        entry = mine.get(key)
        if entry == before.get(key):                                    # nie angefasst: neuer Stand (auch die neuen Modus-Tasten)
            entry = current.get(key)
        if entry is not None:
            merged[key] = entry
    if merged != current and path_of("program") is None:
        save("program", merged)
    del stored["bindings"]
    stored.setdefault("mode", "program")
    return True


def action(name: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Die Modus-Aktionen der Oberflaeche und der KI. -> {"ok", "action", "id", ...} oder {"ok": False, "error": Kennung, "message"}."""
    from app.state_manager import state
    mode = str(data.get("id") or "")
    try:
        if name == "select":
            if not state.select_controller_mode(mode):
                raise ModeError("unknown", f"There is no mode '{mode}'.")
        elif name == "new":                                             # Kopie eines Modus (sonst des aktiven) und gleich dorthin wechseln
            source = bindings(mode) if mode else bindings(state.controller_mode())
            if source is None:
                raise ModeError("unknown", f"There is no mode '{mode}'.")
            mode = create(data.get("name"), source)
            state.select_controller_mode(mode)
        elif name == "copy":                                            # Kopie anlegen, ohne dorthin zu wechseln (Dateimanager)
            source = bindings(mode)
            if source is None:
                raise ModeError("unknown", f"There is no mode '{mode}'.")
            mode = create(data.get("name"), source)
        elif name == "rename":
            active = state.controller_mode() == mode
            mode = rename(mode, data.get("name"))
            if active:
                state.select_controller_mode(mode)
        elif name in ("delete", "restore"):
            if name == "restore" and mode not in BUILTIN:
                raise ModeError("builtin", "Only the fixed modes have a default mapping.")
            delete(mode)
            if state.controller_mode() != mode:                         # der aktive Modus ist weg
                state.select_controller_mode("program")
        elif name == "import":
            result = import_data(data.get("data"), str(data.get("name") or ""))
            state.select_controller_mode(result["id"])
            return {"ok": True, "action": name, **result}
        else:
            raise ModeError("unknown_action", "Unknown action.")
    except ModeError as exc:
        return {"ok": False, "action": name, "error": exc.code, "message": exc.message}
    except OSError as exc:
        return {"ok": False, "action": name, "error": "write_failed", "message": str(exc)}
    return {"ok": True, "action": name, "id": mode}


def _first_defaults() -> Dict[str, Any]:
    """Die Vorbelegung der ersten Fassung (nur fuer migrate): ohne Modus-Tasten, die Klangregler von Deck A mit der Kennlinie "upper"."""
    out = rmx.default_bindings("program")
    del out["a.beatlock"], out["b.beatlock"]
    for band in ("high", "mid", "bass"):
        out[f"a.{band}"] = dict(out[f"a.{band}"], curve="upper")
    return out
