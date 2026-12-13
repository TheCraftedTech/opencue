# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Start-Test fuer den Betrieb ohne Fenster aus dem Quelltext (gedacht fuer Linux; laeuft auf GitHub in .github/workflows/linux.yml und von Hand: venv/bin/python packaging/linux_smoke.py).

Startet main.py mit eigenem, leerem Datenordner (die echten Daten bleiben unberuehrt) und prueft: Server antwortet, erzeugtes Passwort (nur Linux), Anmeldung ueber die Netzwerk-Adresse,
DMX-Wert kommt per Art-Net an (Empfang auf 127.0.0.1) - auch noch, nachdem der Ausgabe-Prozess abgeschossen wurde -, ein zweiter Start stoert nicht, sauberes Beenden.
Dazu (Linux): Passwort spaeter anzeigen und zuruecksetzen, und ein Geraet aus dem Netzwerk kann den letzten Zugang nicht abschalten.
Exit-Code 0 = alles in Ordnung.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER = json.loads(os.environ.get("OPENCUE_SMOKE_LAUNCHER") or "null")      # nur zum Pruefen unter Windows: startet main.py in einer Linux-Nachstellung
REAL_LINUX = sys.platform.startswith("linux")
LINUX = REAL_LINUX or bool(LAUNCHER)
FAILED: list = []


def check(name: str, ok: bool, detail="") -> None:
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f"  [{detail}]" if detail != "" else ""), flush=True)
    if not ok:
        FAILED.append(name)


def request(url: str, body=None, headers=None, method=None, timeout: float = 10):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, response.read()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def artnet_receives(value: int, seconds: float = 6.0) -> bool:
    """Wartet auf ein ArtDMX-Paket, dessen erster Kanal `value` ist."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", 6454))
        s.settimeout(0.5)
        end = time.time() + seconds
        while time.time() < end:
            try:
                data = s.recv(2048)
            except socket.timeout:
                continue
            if data[:8] == b"Art-Net\x00" and len(data) > 18 and data[9] == 0x50 and data[18] == value:
                return True
    return False


def output_process_pids(parent: int) -> list:
    """(nur Linux) Prozesse mit --dmx-output, die zum Programm `parent` gehoeren."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as fh:
                args = fh.read().split(b"\x00")
        except OSError:
            continue
        if b"--dmx-output" in args and str(parent).encode() in args:
            found.append(int(entry))
    return found


def login_and_try_lockout(address: str, password: str, config: str) -> None:
    """Wie ein Tablet im Netzwerk: anmelden und den Netzwerk-Zugriff abschalten - ohne Bildschirm muss er an bleiben."""
    from websockets.sync.client import connect
    req = urllib.request.Request(address + "/auth/login", data=json.dumps({"password": password}).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as response:
        cookie = "; ".join(value.split(";", 1)[0] for name, value in response.headers.items() if name.lower() == "set-cookie")
    with connect(address.replace("http://", "ws://") + "/ws", additional_headers={"Cookie": cookie, "Origin": address}, max_size=None) as ws:
        ws.send(json.dumps({"type": "set_remote_enabled", "payload": {"enabled": False}}))
        time.sleep(1.5)
    with open(config, encoding="utf-8-sig") as fh:
        still = json.load(fh).get("http_enabled")
    check("Aus dem Netzwerk kann man den letzten Zugang nicht abschalten", still is True and request(address + "/auth/login", {"password": password}, method="POST")[0] == 200, still)


def main() -> int:
    data = tempfile.mkdtemp(prefix="oc-linux-smoke-")
    os.makedirs(os.path.join(data, "config"))
    with open(os.path.join(data, "config", "app_config.json"), "w", encoding="utf-8") as fh:
        json.dump({"first_start_done": True, "mdns_enabled": False, "update_check_enabled": False, "artnet_enabled": True, "artnet_ip": "127.0.0.1"}, fh)
    port = free_port()
    env = dict(os.environ, OPENCUE_NO_HID="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "OPENCUE_DATA_DIR"):        # wie ein Server ohne Bildschirm
        env.pop(name, None)
    program = [part.replace("{root}", ROOT) for part in LAUNCHER] if LAUNCHER else [sys.executable, os.path.join(ROOT, "main.py")]
    args = program + ["--no-ui", "--no-browser", "--port", str(port), "--data-dir", data]
    if LINUX:
        args.append("--remote")
    output = os.path.join(data, "stdout.txt")
    out = open(output, "wb")
    proc = subprocess.Popen(args, env=env, stdout=out, stderr=subprocess.STDOUT, cwd=ROOT)
    base = f"http://127.0.0.1:{port}"

    def command(option: str):
        done = subprocess.run(program + [option, "--data-dir", data], env=env, capture_output=True, timeout=90, cwd=ROOT)
        return done.returncode, done.stdout.decode("utf-8", "replace")

    def read(path: str) -> str:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    try:
        up = False
        started = time.time()
        while time.time() - started < 90 and proc.poll() is None:
            try:
                up = request(base + "/", timeout=3)[0] == 200
                if up:
                    break
            except (OSError, urllib.error.URLError):
                time.sleep(0.5)
        check("Server antwortet", up, f"{time.time() - started:.1f} s, Exit-Code {proc.poll()}")
        if not up:
            return 1
        time.sleep(2)
        check("Zustand lesbar", isinstance(json.loads(request(base + "/api/state")[1]), dict))

        if LINUX:
            text = read(output)
            found = re.search(r"Password:\s+(\S+)", text)
            check("Passwort beim ersten Start erzeugt und angezeigt", bool(found))
            address = re.search(r"Open in a browser:\s+(http://\S+)", text)
            check("Netzwerk-Adresse gefunden", bool(address), address.group(1) if address else "")
            if found and address:
                check("Passwort steht nicht im Protokoll", found.group(1) not in read(os.path.join(data, "logs", "opencue.log")))
                try:
                    status, body = request(address.group(1) + "/auth/login", {"password": found.group(1)}, method="POST")
                    check("Anmeldung ueber die Netzwerk-Adresse", status == 200 and json.loads(body).get("ok") is True, body[:120])
                except (OSError, urllib.error.URLError) as exc:
                    check("Anmeldung ueber die Netzwerk-Adresse", False, exc)
                login_and_try_lockout(address.group(1), found.group(1), os.path.join(data, "config", "app_config.json"))
                code, shown = command("--show-password")
                check("Passwort laesst sich spaeter anzeigen (auch waehrend OpenCue laeuft)", code == 0 and found.group(1) in shown, code)
                code, shown = command("--reset-password")
                check("Zuruecksetzen wird abgelehnt, solange OpenCue laeuft", code == 1 and "stop it first" in shown, code)

        token = json.loads(request(base + "/api/apikeys", {"name": "smoke", "capabilities": ["read.status", "read.dmx", "write.dmx"]}, method="POST")[1])["token"]
        auth = {"Authorization": f"Bearer {token}"}
        request(base + "/api/v1/dmx/1/1", {"value": 201}, headers=auth, method="PUT")
        check("DMX-Wert kommt per Art-Net an", artnet_receives(201))

        if REAL_LINUX:
            pids = output_process_pids(proc.pid)
            check("Ausgabe-Prozess laeuft", len(pids) == 1, pids)
            if pids:
                os.kill(pids[0], signal.SIGKILL)
                time.sleep(5)
                again = output_process_pids(proc.pid)
                check("Ausgabe-Prozess wurde neu gestartet", len(again) == 1 and again != pids, again)
                request(base + "/api/v1/dmx/1/1", {"value": 202}, headers=auth, method="PUT")
                check("DMX kommt auch nach dem Neustart an", artnet_receives(202))

        second = subprocess.run(args, env=env, capture_output=True, timeout=60, cwd=ROOT)
        check("Zweiter Start beendet sich", second.returncode in (0, 1) and b"already running" in second.stdout, second.returncode)
        check("Erster Server laeuft danach weiter", request(base + "/")[0] == 200)
    finally:
        if proc.poll() is None:
            if REAL_LINUX:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    check("Beenden mit SIGTERM", False, "haengt")
                else:
                    check("Beenden mit SIGTERM", proc.returncode == 0 and "Shutdown complete" in read(output), proc.returncode)
            else:                                                            # Windows (nur zum Pruefen des Tests selbst): samt Ausgabe-Prozess beenden
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
                proc.wait(timeout=20)
        out.close()
        if LINUX:
            before = re.search(r"Password:\s+(\S+)", read(output))
            code, shown = command("--reset-password")
            fresh = re.search(r"Password:\s+(\S+)", shown)
            check("Neues Passwort nach dem Beenden", code == 0 and bool(fresh) and bool(before) and fresh.group(1) != before.group(1), code)
            code, shown = command("--show-password")
            check("Angezeigt wird das neue Passwort", code == 0 and bool(fresh) and fresh.group(1) in shown, code)
        text = read(os.path.join(data, "logs", "opencue.log"))
        lines = text.splitlines()
        bad = [line for line in lines if "Traceback" in line or " ERROR " in line or "OC-2" in line]
        check("Protokoll ohne Fehler", bool(text) and not bad, bad[:3])
        if FAILED:                                                           # der Datenordner wird gleich geloescht: die Ausgabe vorher zeigen
            print("----- Ausgabe des Programms (Ende) -----")
            print(re.sub(r"(Password:\s+)\S+", r"\1***", "\n".join(read(output).splitlines()[-80:])))
        shutil.rmtree(data, ignore_errors=True)
    print(f"\n{'ALLES IN ORDNUNG' if not FAILED else 'FEHLGESCHLAGEN: ' + ', '.join(FAILED)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
