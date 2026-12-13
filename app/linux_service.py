# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Autostart unter Linux: ein systemd-Dienst des Benutzers (~/.config/systemd/user/opencue.service). Bewusst kein Systemdienst: den koennte der Knopf in den Einstellungen nicht ohne
Administratorrechte ein- und ausschalten. Damit der Dienst schon beim Hochfahren startet (ohne dass sich jemand anmeldet), braucht der Benutzer "linger" (loginctl enable-linger).

Benutzt von app/autostart.py (Einstellungen -> Allgemein) und von install.sh:  python -m app.linux_service install | remove | status
"""
from __future__ import annotations

import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

UNIT = "opencue.service"
_LINGER_DIR = Path("/var/lib/systemd/linger")


def _program_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def unit_path() -> Path:
    config = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return (Path(config) if os.path.isabs(config) else Path.home() / ".config") / "systemd" / "user" / UNIT


def _quote(value: str) -> str:
    """Ein Argument in ExecStart: in Anfuehrungszeichen; %, $ und Anfuehrungszeichen haben bei systemd eine eigene Bedeutung."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def unit_text(python: Optional[str] = None, program_dir: Optional[Path] = None, data_dir: str = "") -> str:
    folder = program_dir or _program_dir()
    command: List[str] = [python or sys.executable, str(folder / "main.py"), "--no-browser"]
    if data_dir:
        command += ["--data-dir", data_dir]
    return f"""[Unit]
Description=OpenCue DMX lighting console

[Service]
WorkingDirectory={str(folder).replace("%", "%%")}
ExecStart={" ".join(_quote(part) for part in command)}
Restart=on-failure
RestartSec=3
# on stop, only the main program gets the signal: it ends the DMX output process itself
KillMode=mixed
TimeoutStopSec=20

[Install]
WantedBy=default.target
"""


def _environment() -> Dict[str, str]:
    env = dict(os.environ)
    if not env.get("XDG_RUNTIME_DIR") and hasattr(os, "getuid"):          # z. B. nach "su": der Benutzerdienst ist sonst nicht erreichbar
        runtime = f"/run/user/{os.getuid()}"
        if os.path.isdir(runtime):
            env["XDG_RUNTIME_DIR"] = runtime
    return env


def _run(*command: str, timeout: float = 20) -> Optional[subprocess.CompletedProcess]:
    try:
        return subprocess.run(list(command), capture_output=True, text=True, timeout=timeout, env=_environment(), check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _systemctl(*args: str) -> bool:
    done = _run("systemctl", "--user", *args)
    return done is not None and done.returncode == 0


def available() -> bool:
    """Gibt es hier systemd fuer den Benutzer? (Nicht in manchen Containern und auf Systemen ohne systemd.)"""
    return shutil.which("systemctl") is not None and _systemctl("show-environment")


def enabled() -> bool:
    return unit_path().is_file() and _systemctl("is-enabled", "--quiet", UNIT)


def user_name() -> str:
    return getpass.getuser()


def linger_enabled() -> bool:
    return (_LINGER_DIR / user_name()).exists()


def set_enabled(on: bool, data_dir: str = "") -> None:
    """Dienst anlegen und einschalten bzw. ausschalten. Ein laufendes OpenCue wird dabei weder gestartet noch beendet. OSError, wenn systemd nicht mitspielt."""
    path = unit_path()
    if on:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(unit_text(data_dir=data_dir), encoding="utf-8")
        if not (_systemctl("daemon-reload") and _systemctl("enable", UNIT)):
            raise OSError("systemctl --user could not enable the service")
        if not linger_enabled():
            _run("loginctl", "enable-linger", user_name())                 # geht meist ohne Rueckfrage; sonst zeigt die Oberflaeche den Befehl mit sudo
    elif path.is_file():
        _systemctl("disable", UNIT)
        path.unlink()
        _systemctl("daemon-reload")


def main(argv: List[str]) -> int:
    action = argv[0] if argv else "status"
    if not available():
        print("systemd for your user is not available here; start OpenCue yourself (bash run.sh).")
        return 1
    if action == "install":
        set_enabled(True, os.environ.get("OPENCUE_DATA_DIR", ""))
    elif action == "remove":
        set_enabled(False)
    elif action != "status":
        print("usage: python -m app.linux_service install | remove | status")
        return 2
    print(f"autostart: {'on' if enabled() else 'off'}, linger: {'on' if linger_enabled() else 'off'} ({unit_path()})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
