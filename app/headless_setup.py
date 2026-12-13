# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Erste Einrichtung auf einem Server ohne Bildschirm (Linux).

Netzwerk-Zugriff geht nur mit Passwort, und setzen liess es sich bisher nur am Rechner selbst - auf einem Server ohne Bildschirm also gar nicht. Deshalb:
  * erster Start ohne Passwort (und ohne Bildschirm oder mit --remote): ein zufaelliges Passwort wird erzeugt, der Netzwerk-Zugriff eingeschaltet und beides im Terminal angezeigt.
    Bewusst KEIN festes Standard-Passwort: das stuende im oeffentlichen Quelltext, und jeder im Netzwerk koennte die Konsole samt Dateien bedienen.
  * `--set-password`: ein eigenes Passwort im Terminal festlegen (Eingabe unsichtbar).
  * `--show-password`: Adresse und Passwort spaeter wieder nachsehen (liest nur die Einstellungsdatei, auch waehrend OpenCue laeuft).
  * `--reset-password`: ein neues zufaelliges Passwort, wenn man das alte nicht mehr will oder kennt; schaltet den Netzwerk-Zugriff ein.
Unter Windows passiert beim Start nichts (die drei Parameter gehen auch dort).
"""
from __future__ import annotations

import getpass
import json
import secrets
import sys
from typing import Iterable, List

from app.platform_support import IS_WINDOWS, has_display

_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"                              # ohne verwechselbare Zeichen (i/l/1, o/0)


def generate_password() -> str:
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(3))


def first_start_password(state, options) -> str:
    """Erzeugt beim ersten Start ein Passwort und schaltet den Netzwerk-Zugriff ein. Rueckgabe: das neue Passwort, sonst ""."""
    if IS_WINDOWS or state.remote_password:
        return ""
    if not (options.remote or not has_display()):
        return ""                                                          # Linux mit Bildschirm: der Browser oeffnet sich hier, das Passwort legt man dort fest
    password = generate_password()
    if not state.set_remote_password(password):
        return ""
    state.set_remote_enabled(True)
    return password


def announce_password(password: str, urls: Iterable[str]) -> None:
    """Zeigt Adresse und Passwort an - absichtlich am Protokoll vorbei (sys.__stdout__): es soll weder in opencue.log noch in einem Fehlerbericht stehen."""
    out = sys.__stdout__
    if out is None:
        return
    lines = ["", "=" * 66, "  Network access was switched on for this first start.", ""]
    lines += [f"  Open in a browser:  {url}" for url in urls] or ["  No network address found yet - check the network connection."]
    lines += [f"  Password:           {password}", "",
              "  Show it again:     bash opencue.sh password" if not IS_WINDOWS else "  Show it again:     main.py --show-password",
              "  Please change it:  Settings -> Security in the browser", "=" * 66, ""]
    out.write("\n".join(lines) + "\n")
    out.flush()


def _addresses() -> List[str]:
    """IPv4-Adressen dieses Rechners, die mit dem Weg ins Netzwerk zuerst (ohne app.remote: das wuerde die Zustandsverwaltung laden, die hier nichts zu suchen hat)."""
    import socket
    found: List[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))                              # es wird nichts gesendet; so verraet das System seine Hauptadresse
            ip = sock.getsockname()[0]
            if not ip.startswith(("127.", "169.254.", "0.")):
                found.append(ip)
    except OSError:
        pass
    try:
        import ifaddr
        for adapter in ifaddr.get_adapters():
            for ip in adapter.ips:
                if isinstance(ip.ip, str) and not ip.ip.startswith(("127.", "169.254.")) and ip.ip not in found:
                    found.append(ip.ip)
    except Exception:                                                        # noqa: BLE001 - z. B. Windows ohne ifaddr
        try:
            found += [ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith(("127.", "169.254.")) and ip not in found]
        except OSError:
            pass
    return found


def show_access(port_override=None) -> int:
    """`--show-password`: unter welcher Adresse und mit welchem Passwort erreichbar? Nur lesen. Rueckgabe = Exit-Code."""
    from app import paths
    try:
        config = json.loads(paths.APP_CONFIG_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        config = {}
    password = str(config.get("remote_password") or "")
    port = port_override or config.get("server_port") or 8000
    http = bool(config.get("http_enabled", config.get("remote_enabled", False)))
    https = bool(config.get("https_enabled", False))
    print("")
    print(f"  Settings file:     {paths.APP_CONFIG_PATH}")
    if not password:
        print("  Password:          none set yet (bash opencue.sh set-password)" if not IS_WINDOWS else "  Password:          none set yet")
        return 1
    if http:
        for ip in _addresses():
            print(f"  Open in a browser: http://{ip}:{port}")
    if https:
        for ip in _addresses():
            print(f"  Encrypted:         https://{ip}:{config.get('https_port') or 8001}")
    print(f"  On this computer:  http://127.0.0.1:{port}  (no password)")
    print(f"  Password:          {password}")
    if not (http or https):
        print("  Network access is OFF, other devices cannot connect (bash opencue.sh set-password switches it on)." if not IS_WINDOWS else "  Network access is OFF.")
    print("")
    return 0


def reset_password(state) -> int:
    """`--reset-password`: neues zufaelliges Passwort, Netzwerk-Zugriff ein. Rueckgabe = Exit-Code."""
    password = generate_password()
    if not state.set_remote_password(password):
        return 1
    state.set_remote_enabled(True)
    announce_password(password, [f"http://{ip}:{state.server_port}" for ip in _addresses()])
    return 0


def set_password_interactive(state) -> int:
    """`--set-password`: Passwort im Terminal festlegen. Rueckgabe = Exit-Code."""
    try:
        create = not IS_WINDOWS and not has_display() and not state.remote_password
        first = getpass.getpass(f"New password for remote access (4-64 characters, empty = {'generate one' if create else 'cancel'}): ")
        if not first and create:
            first = generate_password()
            if not state.set_remote_password(first):
                return 1
            state.set_remote_enabled(True)
            announce_password(first, [f"http://<address of this computer>:{state.server_port}"])
            return 0
        if not first:
            print("Cancelled, nothing changed.")
            return 1
        if getpass.getpass("Repeat the password: ") != first:
            print("The two entries differ, nothing changed.")
            return 1
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled, nothing changed.")
        return 1
    if not state.set_remote_password(first):
        print("The password must have 4 to 64 characters, nothing changed.")
        return 1
    if not IS_WINDOWS and not has_display():                               # Server ohne Bildschirm: ohne Netzwerk-Zugriff waere er nicht zu bedienen
        state.set_remote_enabled(True)
        print("Password saved, network access is on.")
    else:
        print("Password saved. Switch network access on with --remote or in Settings -> Remote access.")
    return 0
