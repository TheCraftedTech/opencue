# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Ende-zu-Ende-Test des Linux-Updates (app/linux_update.py): venv/bin/python packaging/linux_update_smoke.py [git] [package]

Zwei Wege, beide in einem Temp-Ordner mit einer erfundenen Version 99.0.0: "git" baut ein eigenes Repository und startet OpenCue aus dem Klon, "package" baut mit
packaging/linux_package.py das Paket, entpackt es und startet OpenCue daraus (Download mit Pruefsumme von einem lokalen Server). Dann jeweils: holen, Pakete installieren, beenden,
umschalten, neu starten. Der eigene Programmordner und die eigenen Daten bleiben unberuehrt; braucht kein GitHub. Exit-Code 0 = alles in Ordnung.
"""
from __future__ import annotations

import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error

import linux_package
from linux_smoke import FAILED, ROOT, check, free_port, request

NEW = "99.0.0"


def git(folder: str, *args: str) -> str:
    command = ["git", "-C", folder, "-c", "user.name=smoke", "-c", "user.email=smoke@example.invalid", "-c", "core.autocrlf=false", *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def build_repositories(base: str) -> str:
    """origin (mit dem Tag v99.0.0) und ein Klon davon auf dem heutigen Stand; Rueckgabe: Ordner des Klons."""
    origin, clone = os.path.join(base, "origin"), os.path.join(base, "clone")
    shutil.copytree(ROOT, origin, ignore=shutil.ignore_patterns("venv", "dist", "build", "docs", "ffmpeg", "__pycache__", ".pycache", ".git"))
    git(origin, "init", "-q", "-b", "main")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "current")
    subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", origin, clone], check=True, capture_output=True)
    version_file = os.path.join(origin, "app", "version.py")
    with open(version_file, encoding="utf-8", newline="") as fh:
        text = fh.read()
    with open(version_file, "w", encoding="utf-8", newline="") as fh:
        fh.write(re.sub(r'APP_VERSION = "[^"]+"', f'APP_VERSION = "{NEW}"', text))
    git(origin, "commit", "-q", "-am", "release")
    git(origin, "tag", f"v{NEW}")
    return clone


def build_package_install(base: str) -> str:
    """Paket des heutigen Stands entpacken (= Installation) und das Paket der Version 99.0.0 fuer den Server bauen; Rueckgabe: Ordner der Installation."""
    from pathlib import Path
    current = linux_package.build(Path(base) / "packages")
    Release.asset = linux_package.build(Path(base) / "packages", as_version=NEW)
    with tarfile.open(current, "r:gz") as tar:
        tar.extractall(os.path.join(base, "install"), filter="data")
    return os.path.join(base, "install", "OpenCue")


class Release(http.server.BaseHTTPRequestHandler):
    """Spielt die GitHub-Adresse "neuestes Release" (mit asset: samt Anhang und Pruefsumme)."""
    asset = None

    def do_GET(self):                                                        # noqa: N802
        if self.asset and self.path == "/" + self.asset.name:
            body, kind = self.asset.read_bytes(), "application/gzip"
        else:
            release = {"tag_name": f"v{NEW}", "body": "smoke", "html_url": "http://127.0.0.1/"}
            if self.asset:
                release["assets"] = [{"name": self.asset.name, "size": self.asset.stat().st_size, "digest": "sha256:" + hashlib.sha256(self.asset.read_bytes()).hexdigest(),
                                      "browser_download_url": f"http://127.0.0.1:{self.server.server_port}/{self.asset.name}"}]
            body, kind = json.dumps(release).encode("utf-8"), "application/json"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def run(kind: str) -> None:
    print(f"\n--- Update einer Installation: {kind} ---")
    base_folder = tempfile.mkdtemp(prefix="oc-update-smoke-")
    Release.asset = None
    clone = build_repositories(base_folder) if kind == "git" else build_package_install(base_folder)
    data = os.path.join(base_folder, "data")
    os.makedirs(os.path.join(data, "config"))
    with open(os.path.join(data, "config", "app_config.json"), "w", encoding="utf-8") as fh:
        json.dump({"first_start_done": True, "mdns_enabled": False, "update_check_enabled": False, "remote_password": "smoke-test-only"}, fh)
    releases = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Release)
    threading.Thread(target=releases.serve_forever, daemon=True).start()
    port = free_port()
    env = dict(os.environ, OPENCUE_NO_HID="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", OPENCUE_UPDATE_URL=f"http://127.0.0.1:{releases.server_port}/latest")
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "OPENCUE_DATA_DIR"):
        env.pop(name, None)
    launcher = json.loads(os.environ.get("OPENCUE_SMOKE_LAUNCHER") or "null") or [sys.executable, "{root}/main.py"]
    args = [part.replace("{root}", clone) for part in launcher] + ["--no-ui", "--no-browser", "--port", str(port), "--data-dir", data]
    output = os.path.join(base_folder, "stdout.txt")
    out = open(output, "wb")
    proc = subprocess.Popen(args, env=env, stdout=out, stderr=subprocess.STDOUT, cwd=clone)
    base = f"http://127.0.0.1:{port}"

    def status() -> dict:
        return json.loads(request(base + "/api/update/status", timeout=3)[1])

    def wait_for(probe, seconds: float):
        end = time.time() + seconds
        while time.time() < end:
            try:
                value = probe()
                if value:
                    return value
            except (OSError, urllib.error.URLError, ValueError):
                pass
            time.sleep(0.5)
        return None

    try:
        first = wait_for(status, 90)
        check("Server antwortet", bool(first), first and first.get("version"))
        if not first:
            return
        found = json.loads(request(base + "/api/update/check", {}, method="POST")[1])
        check("Update gefunden und installierbar", found.get("state") == "available" and found.get("can_install") is True, {k: found.get(k) for k in ("state", "latest", "can_install", "manual")})
        request(base + "/api/update/download", {}, method="POST")
        done = wait_for(lambda: (p := json.loads(request(base + "/api/update/progress")[1])).get("state") in ("ready", "error") and p, 600)
        check("Neue Version geholt, Pakete installiert", bool(done) and done.get("state") == "ready", done)
        def installed() -> str:
            with open(os.path.join(clone, "app", "version.py"), encoding="utf-8") as fh:
                return re.search(r'APP_VERSION = "([^"]+)"', fh.read()).group(1)

        check("Vor dem Beenden ist der Programmordner unveraendert", installed() != NEW)
        armed = json.loads(request(base + "/api/update/arm", {}, method="POST")[1])
        check("Vorgemerkt", armed.get("ok") is True, armed)
        from websockets.sync.client import connect
        with connect(f"ws://127.0.0.1:{port}/ws", max_size=None) as ws:
            ws.send(json.dumps({"type": "close_decision", "payload": {"choice": "discard"}}))
            time.sleep(1.0)
        again = wait_for(lambda: (s := status()).get("version") == f"v{NEW}" and s, 90)
        check("Neu gestartet mit der neuen Version", bool(again), again and again.get("version"))
        if kind == "git":
            check("Programmordner steht auf dem Release-Stand", git(clone, "rev-parse", "HEAD").strip() == git(clone, "rev-parse", f"v{NEW}^{{commit}}").strip())
        else:
            check("Programmordner steht auf dem Release-Stand", installed() == NEW and not os.path.exists(os.path.join(clone, ".update-new"))
                  and os.path.isfile(os.path.join(clone, ".update-old", "main.py")))
    finally:
        releases.shutdown()
        if sys.platform == "win32":                                          # nur zum Pruefen des Tests selbst: auch das neu gestartete Programm beenden
            subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{os.path.basename(base_folder)}*' -and $_.Name -eq 'python.exe' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }}"], capture_output=True, check=False)
        else:
            proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(2)
        out.close()
        if FAILED:
            with open(output, encoding="utf-8", errors="replace") as fh:
                print("----- Ausgabe des Programms (Ende) -----\n" + "".join(fh.readlines()[-60:]))
        shutil.rmtree(base_folder, ignore_errors=True)


def main() -> int:
    for kind in sys.argv[1:] or ["git", "package"]:
        if kind == "git" and not shutil.which("git"):
            print("\n--- git ist nicht installiert: der Git-Weg wird uebersprungen ---")
            continue
        run(kind)
    print(f"\n{'ALLES IN ORDNUNG' if not FAILED else 'FEHLGESCHLAGEN: ' + ', '.join(FAILED)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
