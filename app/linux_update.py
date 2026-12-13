# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Update unter Linux (dort gibt es kein Setup). Zwei Arten von Installation: aus einem `git clone` oder aus dem Paket OpenCue-Linux-Beta-v<Version>.tar.gz (packaging/linux_package.py).

  1. prepare(tag): solange OpenCue noch laeuft - den Release-Stand holen (git fetch bzw. Paket laden, Pruefsumme, nach .update-new entpacken) und seine Pakete installieren.
     Alles, was scheitern kann (Netz, Pakete, veraenderte Dateien), passiert hier; die Programmdateien bleiben dabei unveraendert.
  2. Der Benutzer beendet OpenCue ueber den normalen Dialog (Speichern?).
  3. apply_and_restart(tag): nach dem Beenden auf den Release-Stand wechseln (git merge --ff-only bzw. Ordner tauschen, braucht kein Netz) und OpenCue neu starten.
     Beim Paket bleiben die ersetzten Dateien bis zum naechsten Update in .update-old liegen; venv und alles, was nicht zum Paket gehoert, werden nicht angefasst.
Fortschritt und Vormerken laufen ueber app/updater.py (dieselbe Oberflaeche wie unter Windows).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from pathlib import Path
from typing import Optional

from app import paths, updater
from app.platform_support import IS_WINDOWS

logger = logging.getLogger("opencue.updater")

PACKAGE_MARKER = ".opencue-package"
NEW_DIR, OLD_DIR = ".update-new", ".update-old"


class UpdateError(Exception):
    """str(exc) ist der Fehlerschluessel fuer die Oberflaeche: local_changes | git | diverged | pip | checksum | network."""


def program_dir() -> Path:
    return paths.project_root()


def mode() -> str:
    """"git" (Klon), "package" (aus dem Archiv) oder "" (beides nicht: Update von Hand)."""
    if IS_WINDOWS:
        return ""
    folder = program_dir()
    if (folder / ".git").exists():
        return "git" if shutil.which("git") else ""
    return "package" if (folder / PACKAGE_MARKER).is_file() and os.access(folder, os.W_OK) else ""


def can_update(info: dict) -> bool:
    """Geht der Knopf fuer diesen Stand? Beim Paket nur, wenn das Release den Anhang (mit Pruefsumme) hat."""
    how = mode()
    return how == "git" or (how == "package" and bool((info.get("linux_package") or {}).get("sha256")))


def _git(*args: str, timeout: float = 60, error: str = "git") -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")                        # nie auf eine Passwort-Eingabe warten
    try:
        done = subprocess.run(["git", "-C", str(program_dir()), *args], capture_output=True, text=True, timeout=timeout, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateError(error) from exc
    if done.returncode != 0:
        logger.warning("[Update] git %s: %s", args[0], done.stderr.strip()[:300])
        raise UpdateError(error)
    return done.stdout


def _install_requirements(text: str) -> None:
    with tempfile.TemporaryDirectory(prefix="opencue-update-") as folder:
        target = Path(folder) / "requirements.txt"
        target.write_text(text, encoding="utf-8")
        try:
            done = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(target)], capture_output=True, text=True, timeout=1200, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise UpdateError("pip") from exc
        if done.returncode != 0:
            logger.warning("[Update] pip: %s", done.stderr.strip()[-600:])
            raise UpdateError("pip")


def _prepare_package(tag: str, asset: Optional[dict]) -> None:
    if not asset or not asset.get("sha256"):                              # ohne Pruefsumme wird nichts entpackt
        raise UpdateError("checksum")
    staging = program_dir() / NEW_DIR
    shutil.rmtree(staging, ignore_errors=True)
    try:
        archive = updater.download_blocking(asset, updater.PACKAGE_NAME, ready=False, step="fetch")
    except (ValueError, OSError) as exc:
        raise UpdateError("checksum" if str(exc) in ("checksum", "too_big", "invalid_installer") else "network") from exc
    try:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(staging, filter="data")                        # nichts ausserhalb des Zielordners, keine Geraetedateien
        fresh = staging / "OpenCue"
        number = json.loads((fresh / PACKAGE_MARKER).read_text(encoding="utf-8"))["version"]
        if number != tag.lstrip("v") or not (fresh / "main.py").is_file() or not (fresh / "requirements.txt").is_file():
            raise UpdateError("checksum")
    except (OSError, tarfile.TarError, ValueError, KeyError) as exc:
        logger.warning("[Update] Paket nicht lesbar: %s", exc)
        raise UpdateError("checksum") from exc
    finally:
        shutil.rmtree(archive.parent, ignore_errors=True)
    updater._set_progress(state="downloading", step="install", done=0, total=0)
    _install_requirements((fresh / "requirements.txt").read_text(encoding="utf-8"))
    updater._set_progress(state="ready", tag=tag, done=0, total=0, verified=True)


def _apply_package(tag: str) -> bool:
    """Die Ordner und Dateien des neuen Pakets an die Stelle der alten setzen; scheitert etwas, kommt alles zurueck."""
    folder = program_dir()
    fresh, old = folder / NEW_DIR / "OpenCue", folder / OLD_DIR
    done: list = []                                                        # (Name, gab es vorher)
    try:
        if json.loads((fresh / PACKAGE_MARKER).read_text(encoding="utf-8"))["version"] != tag.lstrip("v"):
            raise OSError("prepared package does not match")
        shutil.rmtree(old, ignore_errors=True)
        old.mkdir(exist_ok=True)
        for entry in sorted(fresh.iterdir(), key=lambda p: p.name):
            target = folder / entry.name
            existed = target.exists()
            if existed:
                os.rename(target, old / entry.name)
            done.append((entry.name, existed))
            os.rename(entry, target)
    except (OSError, ValueError, KeyError) as exc:
        logger.error("[Update] OC-3502 Update auf %s nicht angewendet (%s); OpenCue startet mit dem bisherigen Stand", tag, exc)
        for name, existed in reversed(done):
            try:
                if existed:
                    if (folder / name).exists():
                        os.rename(folder / name, fresh / name)
                    os.rename(old / name, folder / name)
                elif (folder / name).exists():
                    os.rename(folder / name, fresh / name)
            except OSError:
                logger.exception("[Update] %s konnte nicht zurueckgesetzt werden (liegt in %s)", name, old)
        return False
    shutil.rmtree(folder / NEW_DIR, ignore_errors=True)
    return True


def prepare(tag: str, asset: Optional[dict] = None) -> None:
    """Blockiert (Thread). Holt `tag` und installiert seine Pakete; UpdateError, wenn etwas nicht geht."""
    updater._set_progress(state="downloading", step="fetch", done=0, total=0)
    if updater.parse_version(tag) is None or not tag.startswith("v"):
        raise UpdateError("git")
    if mode() == "package":
        _prepare_package(tag, asset)
        return
    if _git("status", "--porcelain", "--untracked-files=no").strip():      # selbst veraenderte Dateien nie ueberschreiben
        raise UpdateError("local_changes")
    _git("fetch", "--tags", "origin", timeout=600)
    _git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    _git("merge-base", "--is-ancestor", "HEAD", f"refs/tags/{tag}", error="diverged")
    updater._set_progress(state="downloading", step="install", done=0, total=0)
    _install_requirements(_git("show", f"refs/tags/{tag}:requirements.txt"))
    updater._set_progress(state="ready", tag=tag, done=0, total=0, verified=False)


def start(tag: str, asset: Optional[dict] = None) -> bool:
    """prepare() im Hintergrund; False, wenn schon eines laeuft."""
    if updater.progress().get("state") == "downloading":
        return False
    updater._set_progress(state="downloading", step="fetch", done=0, total=0)

    def run() -> None:
        try:
            prepare(tag, asset)
        except Exception as exc:                                             # noqa: BLE001
            logger.warning("[Update] OC-3501 Update nicht vorbereitet: %s", exc)
            updater._set_progress(state="error", error=str(exc) if isinstance(exc, UpdateError) else "git")

    threading.Thread(target=run, name="opencue-update-prepare", daemon=True).start()
    return True


def apply(tag: str) -> bool:
    if mode() == "package":
        return _apply_package(tag)
    try:
        _git("merge", "--ff-only", f"refs/tags/{tag}", timeout=120)
        return True
    except UpdateError:
        logger.error("[Update] OC-3502 Update auf %s nicht angewendet; OpenCue startet mit dem bisherigen Stand", tag)
        return False


def restart_arguments() -> list:
    """Dieselben Startparameter wie zuvor - ohne die, die nur einmal gelten sollen (leere Show), und ohne einen neuen Browser-Tab."""
    args = [a for a in sys.orig_argv[1:] if a not in ("--new-show", "--open-browser", "--no-browser")]
    return args + ["--no-browser"]


def apply_and_restart(tag: str) -> None:
    """Nach dem Beenden (main.py): Stand wechseln und den Prozess durch ein neues OpenCue ersetzen (gleiche Prozessnummer, ein Dienst bleibt also derselbe)."""
    apply(tag)
    print("[OpenCue] Restarting...", flush=True)
    sys.stderr.flush()
    os.execv(sys.executable, [sys.executable] + restart_arguments())
