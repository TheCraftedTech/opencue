"""
Baut das Linux-Paket:  python packaging/linux_package.py [Zielordner]     (Standard: dist/installer; laeuft unter Windows und Linux)

Ergebnis: OpenCue-Linux-Beta-v<Version>.tar.gz (+ .sha256) mit einem Ordner OpenCue/ (darin LINUX-BETA.txt mit den ersten Schritten). Auf dem Zielrechner:
    tar xzf OpenCue-Linux-Beta-v<Version>.tar.gz && bash OpenCue/install.sh --service
Ein tar.gz (kein ZIP), weil es die Ausfuehr-Rechte behaelt. Drin ist nur, was OpenCue unter Linux braucht - kein ffmpeg.exe, keine Website, keine Windows-Baudateien; die
Bibliotheken holt install.sh aus dem Internet. Die Datei .opencue-package kennzeichnet eine Installation aus dem Paket: an ihr erkennt der Update-Knopf, dass er das naechste
Paket laden darf (app/linux_update.py).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = "OpenCue"                                                       # Ordner im Archiv (ohne Version: ein Update ersetzt darin die Dateien)
MARKER = ".opencue-package"
DIRS = ("app/", "static/", "templates/", "defaults/", "packaging/third_party/")
FILES = ("main.py", "requirements.txt", "install.sh", "run.sh", "opencue.sh", "LICENSE", "README.md", "CHANGELOG.md", ".gitattributes",
         "packaging/linux_smoke.py", "packaging/linux_update_smoke.py", "packaging/linux_package.py")
NAME = "OpenCue-Linux-Beta-v{}.tar.gz"                                   # muss zu PACKAGE_NAME in app/updater.py passen
NOTE_NAME = "LINUX-BETA.txt"
NOTE = """OpenCue {} for Linux - BETA

The Linux version is new. Installation, start and update are tested automatically on Ubuntu 24.04 (x86 and ARM),
but it has not been used with real lighting hardware yet. Try it before you rely on it for a show.

Install (64-bit, Python 3.12 or newer) - unpack the folder where it should stay, then run inside it:

    bash install.sh --service

Open the address it prints in a web browser. Later:

    bash opencue.sh password     shows address and password again
    bash opencue.sh help         all commands

Something does not work? Please open an issue with the output of "bash opencue.sh log":
https://github.com/TheCraftedTech/opencue/issues
"""


def version() -> str:
    text = (ROOT / "app" / "version.py").read_text(encoding="utf-8")
    return re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', text, re.M).group(1)


def source_files() -> list:
    """Was Git kennt (versioniert oder neu und nicht ignoriert); ohne Git alles im Ordner. So kommen keine lokalen Dateien ins Paket."""
    try:
        done = subprocess.run(["git", "-C", str(ROOT), "-c", "core.quotepath=off", "ls-files", "-z", "-c", "-o", "--exclude-standard"], capture_output=True, check=True)
        names = [n for n in done.stdout.decode("utf-8").split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = []
    if "main.py" not in names:                                           # kein Git, oder der Ordner gehoert zu keinem Repository
        names = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()]
    return sorted(n for n in names if (n in FILES or n.startswith(DIRS)) and "__pycache__" not in n and not n.endswith((".pyc", ".log")) and (ROOT / n).is_file())


def _entry(name: str, size: int, mode: int, mtime: float) -> tarfile.TarInfo:
    info = tarfile.TarInfo(f"{FOLDER}/{name}")
    info.size, info.mode, info.mtime = size, mode, int(mtime)
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def build(target_dir: Path, as_version: str = "") -> Path:
    """Paket bauen; as_version nur fuer Tests (eine erfundene neuere Version)."""
    number = as_version or version()
    names = source_files()
    missing = [n for n in ("main.py", "install.sh", "opencue.sh", "requirements.txt", "app/version.py", "templates/index.html") if n not in names]
    if missing:
        raise SystemExit(f"Dateiliste unvollstaendig, es fehlt: {', '.join(missing)}")
    target_dir.mkdir(parents=True, exist_ok=True)
    archive = target_dir / NAME.format(number)
    with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
        for name in names:
            path = ROOT / name
            data = path.read_bytes()
            if name.endswith(".sh"):                                     # bash bricht an Windows-Zeilenenden ab
                data = data.replace(b"\r\n", b"\n")
            if as_version and name == "app/version.py":
                data = re.sub(rb'APP_VERSION = "[^"]+"', f'APP_VERSION = "{number}"'.encode(), data)
            tar.addfile(_entry(name, len(data), 0o755 if name.endswith(".sh") else 0o644, path.stat().st_mtime), io.BytesIO(data))
        note = NOTE.format(number).encode("utf-8")
        tar.addfile(_entry(NOTE_NAME, len(note), 0o644, os.path.getmtime(ROOT / "app" / "version.py")), io.BytesIO(note))
        marker = json.dumps({"version": number}).encode("utf-8")
        tar.addfile(_entry(MARKER, len(marker), 0o644, os.path.getmtime(ROOT / "app" / "version.py")), io.BytesIO(marker))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    Path(str(archive) + ".sha256").write_bytes(f"{digest}  {archive.name}\n".encode("ascii"))
    return archive


if __name__ == "__main__":
    out = build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "installer")
    print(f"{out}  ({out.stat().st_size / 1_000_000:.1f} MB)")
