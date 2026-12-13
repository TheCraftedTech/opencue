# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Unterschiede zwischen den Betriebssystemen an einer Stelle.

Windows: das Programm mit eigenem Fenster (wie immer). Linux: immer Server ohne Fenster (app/cli.py), bedient im Browser - kein Tray-Symbol, kein Startbild, keine Fehlerfenster
(Meldungen stehen im Terminal bzw. im Journal des Dienstes). Was nur Windows kann (Autostart, Firewall-Regel, Wachhalten, Update-Setup, DPAPI), prueft das selbst und meldet "nicht verfuegbar".

  IS_WINDOWS      True unter Windows.
  has_display()   gibt es hier eine Oberflaeche, in der sich ein Browser oder Ordner oeffnen laesst? (Linux-Server ohne Bildschirm: False)
  open_path(p)    Ordner / Datei mit dem zugeordneten Programm oeffnen (Explorer bzw. xdg-open); OSError, wenn das hier nicht geht.
"""
from __future__ import annotations

import os
import subprocess
import sys

IS_WINDOWS = sys.platform == "win32"


def has_display() -> bool:
    if IS_WINDOWS or sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def open_path(path) -> None:
    if IS_WINDOWS:
        os.startfile(str(path))                                          # noqa: S606 - Explorer / zugeordnetes Programm
        return
    if not has_display():
        raise OSError("This computer has no desktop to open folders on.")
    program = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen([program, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
