# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
controller_engine.py
DJ-Pult als Eingabe (HID, app/controllers/): Tasten, Regler, Fader und Jogwheels loesen Befehle der Befehlszeile aus, die Tastenlampen zeigen den Zustand.

Die Arten (Taste, Schalter, Halten, Doppelt, Lang, Regler, Drehgeber) kommen aus app/midi_engine.py; hier liegen nur die Unterschiede: HID statt MIDI, Lampen statt Noten,
zusammengefasste Jog-Schritte und Platzhalter auf andere Regler ("Color {a.high} {a.mid} {a.bass}").

Die Belegung gehoert dem Programm (App-Config `controller`, nicht der Show):

    {"enabled": bool, "echo": bool (Lampe leuchtet beim Druecken), "bindings": {Kennung: Eintrag}}
    Die Belegung ist die des aktiven Modus (app/controller_modes.py: Programmieren, Abspielen, eigene).

    Eintrag: {mode, command, command_off, label (eigene Beschriftung), feedback, min, max, invert, pickup, curve, step, hold_ms, run, log, enabled}
    feedback (nur Tasten mit Lampe): blackout | selection | cue_active | timecode_running | list1_active | list2_active | list1_paused | list2_paused |
             list1_selected | list2_selected | toggle (Stellung des Schalters) | mode (der Modus im Befehl "DJ ..." ist aktiv)
    curve    zusaetzlich "upper": ab der Mitte voll, darunter wird weggenommen (Klangregler mit Raststellung)
    Ohne "bindings" gilt die Vorbelegung des Geraets; ein leeres {} heisst: nichts belegt.

Gelesen und geschrieben wird in einem eigenen Thread; alles Zuordnen und Ausloesen laeuft im asyncio-Thread des Servers. `handle_report()` ist ohne Geraet testbar.
Umgebungsvariable OPENCUE_NO_HID=1: das Geraet wird nie geoeffnet (Tests).
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import threading
import time
from typing import Any, Dict, Optional

from app.controllers import rmx
from app.midi_engine import MidiEngine, _fmt, normalize_config

logger = logging.getLogger("opencue.controller")

try:                                                            # hidapi (Windows: eingebauter HID-Treiber)
    import hid                                                  # type: ignore
    _IMPORT_ERROR = ""
except Exception as exc:                                        # pragma: no cover - nur ohne Bibliothek
    hid = None
    _IMPORT_ERROR = f"{type(exc).__name__}: {exc}"

BUTTON_MODES = ("trigger", "toggle", "hold", "double", "long")
FEEDBACKS = ("blackout", "selection", "cue_active", "timecode_running", "list1_active", "list2_active", "list1_paused", "list2_paused",
             "list1_selected", "list2_selected", "toggle", "mode")
FIELDS = ("mode", "command", "command_off", "min", "max", "invert", "pickup", "curve", "step", "hold_ms", "run", "log", "enabled")
REVERSE_STEP = 2                                                # ein Richtungswechsel zaehlt erst ab so vielen Stufen (Zittern loest nichts aus, die Aufloesung bleibt voll)
UI_FLUSH_S = 0.04
SCAN_S = 2.0
LAMP_TEST_S = 2.0
LABEL_MAX = 40                                                  # eigene Beschriftung eines Teils
_REFERENCE = re.compile(r"\{([abm]\.[a-z0-9]+)\}")
_MODE_COMMAND = re.compile(r'^\s*dj\s+(?:mode\s+)?"?(.*?)"?\s*$', re.IGNORECASE)


def quantum_for(low: float, high: float) -> float:
    """Schrittweite eines Reglerwerts: Prozent in halben Schritten, grosse Bereiche (Farbe 0-255) ganz, kleine (0-1) unveraendert."""
    span = abs(high - low)
    return 0.0 if span <= 10 else 0.5 if span <= 200 else 1.0


def normalize(raw: Any, device: Any = rmx) -> Dict[str, Any]:
    """Bereinigt die Belegung vom Client: nur bekannte Bedienelemente und Felder, zur Art passende Modi."""
    raw = raw if isinstance(raw, dict) else {}
    source = raw.get("bindings")
    if not isinstance(source, dict):
        source = device.default_bindings()
    out: Dict[str, Any] = {"enabled": raw.get("enabled", True) is not False, "echo": raw.get("echo", True) is not False, "bindings": {}}
    for control in device.CONTROLS:
        item = source.get(control.key)
        if not isinstance(item, dict):
            continue
        if control.kind == device.BUTTON:
            signal, allowed = "note", BUTTON_MODES
        else:
            signal, allowed = "cc", (("relative",) if control.kind == device.JOG else ("fader",))
        mode = str(item.get("mode", ""))
        probe = dict(item, id=control.key, type=signal, channel=0, number=device.INDEX[control.key], device="", feedback="",
                     mode=mode if mode in allowed else allowed[0])
        clean = normalize_config({"bindings": [probe]})["bindings"][0]
        entry = {name: clean[name] for name in FIELDS}
        if signal == "cc" and item.get("curve") == "upper":
            entry["curve"] = "upper"
        feedback = str(item.get("feedback", "") or "")
        entry["feedback"] = feedback if control.key in device.LAMPS and feedback in FEEDBACKS else ""
        label = item.get("label")
        entry["label"] = " ".join(label.split())[:LABEL_MAX] if isinstance(label, str) else ""
        if entry["command"] or entry["command_off"] or entry["feedback"] or entry["label"]:
            out["bindings"][control.key] = entry
    return out


class ControllerEngine(MidiEngine):
    def __init__(self, device: Any = rmx) -> None:
        super().__init__()
        self.device = device
        self.available = hid is not None and not os.environ.get("OPENCUE_NO_HID")
        self.error = _IMPORT_ERROR
        self.settings: Dict[str, Any] = {"enabled": True, "echo": True, "bindings": {}}
        self.config = {"enabled": True, "bindings": []}
        self._by_key: Dict[str, Dict[str, Any]] = {}
        self.connected = False
        self.values: Dict[str, int] = {}                        # Kennung -> letzter Wert (0-255)
        self.signals: Dict[str, Any] = {}                       # Zustaende der Konsole (fuer die Lampen)
        self.muted = False                                      # Zuordnen im Dialog: Bedienen loest nichts aus
        self.lit: frozenset = frozenset()
        self._decoder = device.Decoder()
        self._held: set = set()
        self._touched: Dict[str, Any] = {}                      # am Bildschirm gedrueckte Tasten: Kennung -> wer (Fenster)
        self._levels: Dict[str, float] = {}                     # Regler -> Stellung in Prozent nach dem echten Wert der Konsole
        self._mute_until = 0.0
        self._direction: Dict[str, int] = {}                    # letzte Drehrichtung je Regler
        self._acc: Dict[str, float] = {}                        # aufgelaufene Jog-Schritte je Kennung
        self._led_report: bytes = device.led_report(())
        self._ui: Dict[str, Any] = {"values": {}, "jog": {}}
        self._ui_scheduled = False
        self._test_until = 0.0
        self._hid_thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------ Start / Ende
    def attach(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._work_event = asyncio.Event()
        if self._worker is None or self._worker.done():
            self._worker = loop.create_task(self._work_loop())
        if self.available and (self._hid_thread is None or not self._hid_thread.is_alive()):
            self._stop.clear()
            self._hid_thread = threading.Thread(target=self._hid_loop, name="opencue-controller", daemon=True)
            self._hid_thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        if self._hid_thread is not None:
            self._hid_thread.join(timeout=1.5)
        if self._worker is not None:
            self._worker.cancel()

    def configure(self, config: Any) -> None:
        self.settings = normalize(config, self.device)
        bindings = []
        for key, entry in self.settings["bindings"].items():
            kind = self.device.BY_KEY[key].kind
            bindings.append(dict(entry, id=key, type="note" if kind == self.device.BUTTON else "cc", channel=0,
                                 number=self.device.INDEX[key], device=""))
        previous = self._by_key
        self.config = {"enabled": True, "bindings": bindings}     # "Pult an" sperrt nur das Geraet (_run), nicht die Bedienung am Bildschirm
        self._by_key = {b["id"]: b for b in bindings}
        for key in self._held:                                  # Modus gewechselt, waehrend eine Halten-Taste gedrueckt ist: ihr Ende jetzt ausfuehren
            old = previous.get(key)
            if old and old["mode"] == "hold" and old != self._by_key.get(key) and old["command_off"] and old["enabled"]:
                self._submit(old, old["command_off"], {}, key=None)
        for key in list(self._rt):
            if self._by_key.get(key) != previous.get(key):
                timer = self._rt.pop(key).get("timer")
                if timer is not None:
                    timer.cancel()
        self._update_lamps()

    # Die Anschluesse, der MIDI-Ausgang und das Einlernen der MIDI-Engine gibt es hier nicht
    def reconcile(self) -> None:
        return

    def ensure_out_thread(self) -> None:
        return

    def set_watching(self, on: bool, mute: Optional[bool] = None) -> None:
        """Dialog oder Panel offen: Bewegungen an die Fenster melden; `mute` = nur zuordnen (nur der Dialog sagt das). Ohne neues Lebenszeichen endet beides von selbst -
        "aus" beendet deshalb nur das Zuordnen: ein anderes Fenster kann weiter zuschauen."""
        if on:
            self.watching = True
            self._watch_until = time.monotonic() + 15.0
        if mute is not None or not on:
            self.muted = bool(on and mute)
            self._mute_until = time.monotonic() + 15.0

    def lamp_test(self) -> None:
        self._test_until = time.monotonic() + LAMP_TEST_S
        self._update_lamps()

    # ------------------------------------------------------------------ Geraet (eigener Thread)
    def _post(self, fn: Any, *args: Any) -> None:
        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(fn, *args)
            except RuntimeError:
                pass

    def _find_path(self) -> Optional[bytes]:
        for info in hid.enumerate(self.device.VENDOR, self.device.PRODUCT):
            if info.get("usage_page") == self.device.USAGE_PAGE:
                return info["path"]
        return None

    def _hid_loop(self) -> None:
        handle = None
        sent: Optional[bytes] = None
        previous: Optional[bytes] = None
        failed = ""
        try:
            while not self._stop.is_set():
                try:
                    if not self.settings["enabled"]:
                        if handle is not None:
                            self._close(handle)
                            handle = None
                            self._post(self._set_connected, False, "")
                        self._stop.wait(0.3)
                        continue
                    if handle is None:
                        path = self._find_path()
                        if path is None:
                            self._stop.wait(SCAN_S)
                            continue
                        handle = hid.device()
                        handle.open_path(path)
                        sent = previous = None
                        failed = ""
                        self._post(self._set_connected, True, "")
                    data = bytes(handle.read(64, 10))
                    if data and data != previous:               # das Geraet wiederholt seinen Zustand dauernd: nur Aenderungen weiterreichen
                        previous = data
                        self._post(self.handle_report, data)
                    report = self._led_report
                    if report != sent:
                        if handle.write(report) < 0:
                            raise OSError("LED-Report nicht gesendet")
                        sent = report
                except (OSError, ValueError) as exc:            # abgezogen oder von einem anderen Programm belegt
                    was_open = handle is not None and sent is not None
                    if handle is not None:
                        try:
                            handle.close()
                        except Exception:
                            pass
                        handle = None
                    message = str(exc) or type(exc).__name__
                    if was_open or message != failed:
                        failed = message
                        self._post(self._set_connected, False, "" if was_open else message)
                    self._stop.wait(SCAN_S)
        except Exception:                                       # noqa: BLE001 - der Thread darf den Server nie mitreissen
            logger.exception("Controller-Thread beendet")
        finally:
            if handle is not None:
                self._close(handle)

    def _close(self, handle: Any) -> None:
        """Nichts leuchtend zuruecklassen."""
        try:
            handle.write(self.device.led_report(()))
        except Exception:
            pass
        try:
            handle.close()
        except Exception:
            pass

    def _set_connected(self, on: bool, error: str) -> None:
        self.connected = on
        self.error = error or _IMPORT_ERROR
        self._decoder.reset()
        self._held = set(self._touched)
        self._direction.clear()
        self._acc.clear()
        if not on:
            self.values.clear()
        for runtime in self._rt.values():                       # nach dem Wiederverbinden faengt jeder Regler neu ein
            runtime.pop("picked", None)
            runtime.pop("prev_in", None)
            runtime["down"] = False
        self._update_lamps()
        self._spawn(self._emit("status", self.status()))

    # ------------------------------------------------------------------ Eingaben verarbeiten
    def handle_report(self, data: bytes) -> None:
        for change in self._decoder.feed(data):
            control = self.device.BY_KEY[change.key]
            if change.initial:
                self.values[change.key] = change.value
                if control.kind == self.device.BUTTON and change.value:
                    self._held.add(change.key)
                self._note(change.key, change.value, 0)
                continue
            if control.kind in (self.device.KNOB, self.device.FADER):
                last = self.values.get(change.key)
                if last is not None and change.value != last:
                    direction = 1 if change.value > last else -1
                    if abs(change.value - last) < REVERSE_STEP and direction != self._direction.get(change.key) and change.value not in (0, 255):
                        continue
                    self._direction[change.key] = direction
            self.handle_control(change.key, change.value, change.delta)
        self._update_lamps()

    def handle_control(self, key: str, value: int, delta: int = 0) -> None:
        """Eine Bedienung: Wert merken, an den Dialog melden, Belegung ausfuehren."""
        control = self.device.BY_KEY.get(key)
        if control is None:
            return
        self.values[key] = value
        if control.kind == self.device.BUTTON:
            (self._held.add if value else self._held.discard)(key)
        self._note(key, value, delta)
        if not self.muted:
            self._run(key, value, delta)

    def touch(self, key: str, value: Optional[float] = None, delta: int = 0, owner: Any = None) -> None:
        """Bedienung am Bildschirm (Panel "DJ-Pult"), auch ohne Geraet: Taste = value 1 (druecken) / 0 (loslassen), Regler = value in Prozent, Jog = delta in Schritten.
        Laeuft wie ein Griff ans Pult; nur das Einfangen (Pickup) entfaellt - mit der Maus setzt man den Wert direkt."""
        control = self.device.BY_KEY.get(key)
        if control is None:
            return
        if control.kind == self.device.BUTTON:
            down = bool(value)
            if down == (key in self._touched):
                return
            if down:
                self._touched[key] = owner
                self._held.add(key)
            else:
                self._touched.pop(key, None)
                self._held.discard(key)
            self.values[key] = 255 if down else 0
            self._note(key, self.values[key], 0)
            self._run(key, self.values[key], 0, virtual=True)
        elif control.kind == self.device.JOG:
            steps = int(max(-64, min(64, delta)))
            if steps:
                self._note(key, 0, steps)
                self._run(key, 0, steps, virtual=True)
        elif value is not None and value == value:              # nicht "nan"
            self.values[key] = int(round(max(0.0, min(100.0, value)) * 2.55))
            self._note(key, self.values[key], 0)
            binding = self._by_key.get(key)
            if binding is not None:
                runtime = self._runtime(binding)
                runtime.update({"picked": True, "last_cmd": None, "last_value": None})
                self._run(key, self.values[key], 0, virtual=True)
                runtime["picked"] = False                       # das Geraet muss seinen Regler danach neu einfangen
                runtime.pop("prev_in", None)
        self._update_lamps()

    def release(self, owner: Any) -> None:
        """Ein Fenster ist weg: seine noch gedrueckten Tasten loslassen (sonst bliebe z. B. ein "Halten"-Blackout an)."""
        for key, who in list(self._touched.items()):
            if who is owner:
                self.touch(key, 0, owner=owner)

    def refresh_levels(self) -> None:
        """Stellung der Regler nach dem echten Wert der Konsole (Master, Cue-Listen-Fader, Dimmer der Auswahl ...), damit das Panel zeigt, was gerade gilt."""
        levels: Dict[str, float] = {}
        for key, b in self._by_key.items():
            if b["mode"] != "fader" or self.value_of is None:
                continue
            try:
                target = self.value_of(b["command"])
            except Exception:                                   # noqa: BLE001
                target = None
            span = b["max"] - b["min"]
            if target is None or not span:
                continue
            fraction = max(0.0, min(1.0, (target - b["min"]) / span))
            if b["invert"]:
                fraction = 1.0 - fraction
            if b["curve"] == "square":
                fraction = fraction ** 0.5
            elif b["curve"] == "sqrt":
                fraction = fraction * fraction
            levels[key] = round(fraction * 200) / 2
        if levels != self._levels:
            self._levels = levels
            self._note()

    def _run(self, key: str, value: int, delta: int, virtual: bool = False) -> None:
        binding = self._by_key.get(key)
        if binding is None or not (virtual or self.settings["enabled"]) or not (binding["enabled"] and (binding["command"] or binding["command_off"])):
            return
        kind = self.device.BY_KEY[key].kind
        index = self.device.INDEX[key]
        if kind == self.device.BUTTON:
            event = {"type": "note_on" if value else "note_off", "value": 127 if value else 0, "raw": 127 if value else 0}
        else:
            event = {"type": "cc", "value": value, "raw": value, "top": 255, "delta": delta, "quantum": quantum_for(binding["min"], binding["max"])}
        event.update({"channel": 1, "number": index, "device": ""})
        try:
            self._apply(binding, event)
        except Exception:                                       # noqa: BLE001
            logger.exception("Controller-Eintrag %s", key)

    def inject(self, key: str, value: Optional[float] = None, delta: int = 0) -> None:
        """"Ausprobieren" im Dialog (auch ohne Geraet): Taste = druecken und loslassen, Regler = Wert in Prozent, Jog = Schritte."""
        control = self.device.BY_KEY.get(key)
        if control is None:
            return
        muted, self.muted = self.muted, False
        try:
            if control.kind == self.device.BUTTON:
                binding = self._by_key.get(key)
                if binding and binding["mode"] in ("double", "long"):
                    self._submit(binding, binding["command"], {}, key=None)
                else:
                    self._run(key, 255, 0)
                    self._run(key, 0, 0)
            elif control.kind == self.device.JOG:
                self._run(key, 0, int(max(-64, min(64, delta or 1))))
            else:
                percent = 50.0 if value is None else max(0.0, min(100.0, float(value)))
                self.values[key] = int(round(percent * 2.55))
                runtime = self._by_key.get(key)
                if runtime is not None:
                    self._runtime(runtime).update({"picked": True, "last_cmd": None, "last_fire_t": time.monotonic(), "last_value": None})
                self._run(key, self.values[key], 0)
        finally:
            self.muted = muted
        self._update_lamps()

    def _scaled(self, binding: Dict[str, Any], key: str) -> str:
        """Wert eines anderen Reglers, mit den Grenzen und der Kennlinie DIESES Eintrags."""
        raw = self.values.get(key, 128)
        if binding["curve"] == "upper":
            raw = 255 if raw >= 126 else raw * 2
        fraction = raw / 255.0
        if binding["curve"] == "square":
            fraction = fraction * fraction
        elif binding["curve"] == "sqrt":
            fraction = fraction ** 0.5
        if binding["invert"]:
            fraction = 1.0 - fraction
        value = binding["min"] + fraction * (binding["max"] - binding["min"])
        return str(int(round(value))) if abs(binding["max"] - binding["min"]) > 10 else _fmt(value)

    def _apply(self, b: Dict[str, Any], event: Dict[str, Any]) -> None:
        mode = b["mode"]
        if mode == "relative":                                  # Jog: Schritte zusammenzaehlen, solange der vorige Befehl noch laeuft
            step = event.get("delta", 0) * b["step"]
            if not step:
                return
            total = self._acc.get(b["id"], 0.0) + step
            self._acc[b["id"]] = total
            if not total:
                self._work.pop(b["id"], None)
                return
            self._submit(b, b["command"], {"delta": ("+" if total > 0 else "-") + _fmt(abs(total))}, key=b["id"])
            return
        if mode == "fader":
            raw = event["raw"]
            if b["curve"] == "upper":
                raw = 255 if raw >= 126 else raw * 2
            command = _REFERENCE.sub(lambda m: self._scaled(b, m.group(1)) if m.group(1) in self.device.BY_KEY else m.group(0), b["command"])
            super()._apply(dict(b, command=command, curve="linear" if b["curve"] == "upper" else b["curve"]), dict(event, raw=raw))
            return
        if mode == "toggle" and b["feedback"].endswith("_paused") and event["type"] == "note_on":
            self._runtime(b)["toggled"] = bool(self.signals.get(b["feedback"]))       # der Schalter folgt dem echten Zustand der Cue-Liste
        super()._apply(b, event)

    async def _fire(self, b: Dict[str, Any], text: str) -> None:
        self._acc.pop(b["id"], None)
        if self.watching:
            await self._emit("fired", {"key": b["id"], "command": text})
        await super()._fire(b, text)

    # ------------------------------------------------------------------ Lampen und Meldungen
    def set_signals(self, signals: Dict[str, Any]) -> None:
        self.signals = signals
        now = time.monotonic()
        if self.watching and now > self._watch_until:
            self.watching = self.muted = False
        elif self.muted and now > self._mute_until:
            self.muted = False
        self._update_lamps()

    def _update_lamps(self) -> None:
        """`lit` zeigt den Zustand (auch dem Panel am Bildschirm); an das Geraet geht er nur, wenn das Pult eingeschaltet ist."""
        lit = set()
        if time.monotonic() < self._test_until:
            lit = set(self.device.LAMPS)
        else:
            if self.settings["echo"]:
                lit = {key for key in self._held if key in self.device.LAMPS}
            for key, b in self._by_key.items():
                signal = b["feedback"]
                if not (signal and b["enabled"]):
                    continue
                if signal == "toggle":
                    on = self._rt.get(key, {}).get("toggled")
                elif signal == "mode":                          # Lampe der Modus-Taste: ihr Ziel ist der aktive Modus; Wechsel-Taste ("DJ Next"): an ausserhalb von "Programmieren"
                    target = _MODE_COMMAND.match(b["command"])
                    wanted = target.group(1).lower() if target else ""
                    mode = str(self.signals.get("mode", "")).lower()
                    on = mode not in ("", "program") if wanted == "next" else wanted == mode
                else:
                    on = self.signals.get(signal)
                if on:
                    lit.add(key)
        lit = frozenset(lit)
        self._led_report = self.device.led_report(lit if self.settings["enabled"] else ())
        if lit != self.lit:
            self.lit = lit
            self._note()

    def _note(self, key: str = "", value: int = 0, delta: int = 0) -> None:
        if not self.watching or self._loop is None:
            return
        if key:
            self._ui["values"][key] = value
            if delta:
                self._ui["jog"][key] = self._ui["jog"].get(key, 0) + delta
        if not self._ui_scheduled:
            self._ui_scheduled = True
            self._loop.call_later(UI_FLUSH_S, self._flush_ui)

    def _flush_ui(self) -> None:
        self._ui_scheduled = False
        payload, self._ui = self._ui, {"values": {}, "jog": {}}
        payload["lit"] = sorted(self.lit)
        payload["levels"] = dict(self._levels)
        self._spawn(self._emit("input", payload))

    def status(self) -> Dict[str, Any]:
        return {"available": self.available, "error": self.error, "connected": self.connected, "enabled": self.settings["enabled"],
                "device": self.device.NAME, "values": dict(self.values), "lit": sorted(self.lit), "levels": dict(self._levels),
                "controls": [{"key": c.key, "label": c.label, "kind": c.kind, "lamp": c.key in self.device.LAMPS} for c in self.device.CONTROLS]}


controller = ControllerEngine()
