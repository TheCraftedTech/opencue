# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Der Verlauf "Was die KI getan hat": jeder Aufruf einer MCP-Funktion, gespeichert in <Datenordner>/mcp/activity.jsonl (eine Zeile je Aufruf), damit er auch nach einem
Neustart noch da ist. Behalten werden die letzten KEEP Aufrufe. Er gehoert nicht zur Show und nicht in Sicherungen."""
from __future__ import annotations

import json
import logging
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

logger = logging.getLogger("opencue.mcp")

KEEP = 1000                      # so viele Aufrufe bleiben erhalten
MAX_DETAIL = 300


def _short(value: Any) -> str:
    if isinstance(value, str):
        text = " ".join(value.split())
        return text if len(text) <= 60 else text[:57] + "..."
    if isinstance(value, (list, dict)):
        text = json.dumps(value, ensure_ascii=False, default=str)
        return text if len(text) <= 90 else (f"{len(value)} x " if isinstance(value, list) else "") + text[:80] + "..."
    return str(value)


def summary(args: Dict[str, Any]) -> str:
    """Die Angaben eines Aufrufs in einer lesbaren Zeile: "name: Wash, universe: 1"."""
    return ", ".join(f"{key}: {_short(value)}" for key, value in args.items() if value not in (None, ""))[:MAX_DETAIL]


class ActivityLog:
    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = path
        self._rows: Optional[Deque[Dict[str, Any]]] = None
        self._lines = 0                              # Zeilen in der Datei
        self._next = 1

    def _file(self) -> Path:
        if self._path is None:
            from app import paths
            self._path = paths.get_data_root() / "mcp" / "activity.jsonl"
        return self._path

    def _load(self) -> Deque[Dict[str, Any]]:
        if self._rows is not None:
            return self._rows
        self._rows = deque(maxlen=KEEP)
        try:
            with self._file().open("r", encoding="utf-8") as handle:
                for line in handle:
                    self._lines += 1
                    try:
                        row = json.loads(line)
                    except ValueError:               # halb geschriebene Zeile (Absturz): ueberlesen
                        continue
                    if isinstance(row, dict) and "name" in row:
                        self._rows.append(row)
        except OSError:
            pass
        self._next = 1 + max((int(row.get("id", 0)) for row in self._rows), default=0)
        return self._rows

    def add(self, name: str, area: str, level: str, ok: bool, detail: str, error: str = "", client: str = "") -> None:
        rows = self._load()
        row = {"id": self._next, "time": time.time(), "name": name, "area": area, "level": level, "ok": ok, "detail": detail}
        if error:
            row["error"] = " ".join(error.split())[:MAX_DETAIL]
        if client:
            row["client"] = client
        self._next += 1
        rows.append(row)
        try:
            path = self._file()
            path.parent.mkdir(parents=True, exist_ok=True)
            if self._lines >= KEEP * 2:              # Datei kuerzen, bevor sie endlos waechst
                partial = path.with_suffix(".part")
                partial.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
                partial.replace(path)
                self._lines = len(rows)
            else:
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                self._lines += 1
        except OSError as exc:
            logger.warning("[MCP] activity log not written: %s", exc)

    def newest(self, count: int) -> List[Dict[str, Any]]:
        return list(self._load())[::-1][:count]

    def __len__(self) -> int:
        return len(self._load())
