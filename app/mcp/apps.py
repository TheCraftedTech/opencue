# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Welche Claude-Programme sind auf diesem Rechner, und wo? Nur nachsehen (Registry und Dateien), nichts starten.

Claude Desktop kommt unter Windows als App-Paket (liegt in C:\\Program Files\\WindowsApps - diesen Ordner kann man in "App waehlen" nicht durchsuchen) oder als aeltere
Installation in %LOCALAPPDATA%\\AnthropicClaude. Claude Code ist das Programm `claude` (Terminal) bzw. die Erweiterung in VS Code."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger("opencue.mcp")

PACKAGES = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"


def _desktop_package() -> str:
    """Ordner des installierten App-Pakets "Claude_<Version>_..." oder ""."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PACKAGES) as root:
            names = [winreg.EnumKey(root, i) for i in range(winreg.QueryInfoKey(root)[0])]
            for name in sorted((n for n in names if n.startswith("Claude_")), reverse=True):
                with winreg.OpenKey(root, name) as key:
                    return str(winreg.QueryValueEx(key, "PackageRootFolder")[0])
    except (ImportError, OSError):
        pass
    return ""


def claude_desktop() -> str:
    package = _desktop_package()
    if package:
        return package
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        old = Path(local) / "AnthropicClaude" / "claude.exe"
        if old.is_file():
            return str(old)
    return ""


def claude_code() -> str:
    found = shutil.which("claude")
    if found:
        return found
    home = Path.home()
    candidates = [home / ".local" / "bin" / "claude.exe"]
    if os.environ.get("APPDATA"):
        candidates.append(Path(os.environ["APPDATA"]) / "npm" / "claude.cmd")
    return next((str(p) for p in candidates if p.is_file()), "")


def vscode_extension() -> str:
    try:
        folders = sorted((Path.home() / ".vscode" / "extensions").glob("anthropic.claude-code-*"))
    except OSError:
        return ""
    return str(folders[-1]) if folders else ""


def bundle_has_program() -> bool:
    """Ist .mcpb einem Programm zugeordnet? Sonst zeigt Windows beim Oeffnen nur "App waehlen", wo Claude nicht zu finden ist."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, ".mcpb"):
            return True
    except (ImportError, OSError):
        return False


def detect() -> Dict[str, Any]:
    try:
        return {"desktop": claude_desktop(), "code": claude_code(), "vscode": vscode_extension()}
    except Exception:                              # noqa: BLE001 - die Anzeige darf die Einstellungen nie stoeren
        logger.exception("[MCP] looking for Claude failed")
        return {"desktop": "", "code": "", "vscode": ""}
