# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
controllers/rmx.py
Hercules DJ Console RMX (erste Ausfuehrung) ueber HID - ohne Treiber des Herstellers.

Eingang: ein 25-Byte-Report (Kennung 0x01). Byte 1-6 Tasten (ein Bit je Taste), Byte 7/8 die Jogwheels (umlaufende 8-Bit-Zaehler), Byte 9-24 Fader und Drehregler (0-255).
Das Geraet sendet den Report etwa achtmal pro Sekunde auch ohne Bewegung; der erste nach dem Oeffnen ist damit der Ausgangszustand.
Ausgang: Report 0x01 mit 4 Bytes; Byte 1 und 2 schalten die 15 Lampen (Byte 3 und 4 liessen sie blinken, werden nicht benutzt).

Byte-Positionen und Lampen nach https://github.com/jfrench206/mixxx-Hercules-DJ-Console-RMX, am Geraet geprueft.
"Mic Vol." und "Phones Vol." sind rein analog und melden nichts.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Tuple

ID = "hercules_rmx"
NAME = "Hercules DJ Console RMX"
VENDOR = 0x06F8
PRODUCT = 0xB101
USAGE_PAGE = 0x0C                                # die Schnittstelle mit den Bedienelementen (es gibt daneben eine "Maus")
REPORT_ID = 0x01
REPORT_LEN = 25
BUTTON_BYTES = range(1, 7)
JOG_BYTES = (7, 8)
ANALOG_BYTES = range(9, 25)

BUTTON, KNOB, FADER, JOG = "button", "knob", "fader", "jog"


class Control(NamedTuple):
    key: str            # "a.play" (Deck A), "b.play" (Deck B), "m.volume" (Mitte)
    label: str          # Beschriftung am Geraet
    kind: str
    byte: int
    mask: int


def _controls() -> List[Control]:
    decks = (                                    # (Kennung, Beschriftung, Art, Byte/Maske Deck A, Byte/Maske Deck B)
        ("keypad1", "1", BUTTON, (1, 0x01), (4, 0x01)), ("keypad2", "2", BUTTON, (1, 0x02), (4, 0x02)),
        ("keypad3", "3", BUTTON, (1, 0x04), (4, 0x04)), ("keypad4", "4", BUTTON, (1, 0x08), (4, 0x08)),
        ("keypad5", "5", BUTTON, (1, 0x10), (4, 0x10)), ("keypad6", "6", BUTTON, (1, 0x20), (4, 0x20)),
        ("sync", "Sync", BUTTON, (1, 0x40), (4, 0x40)), ("beatlock", "Beat Lock", BUTTON, (1, 0x80), (3, 0x10)),
        ("prev", "⏮", BUTTON, (2, 0x01), (5, 0x01)), ("next", "⏭", BUTTON, (2, 0x02), (5, 0x02)),
        ("play", "Play", BUTTON, (2, 0x04), (5, 0x04)), ("cue", "Cue", BUTTON, (2, 0x08), (5, 0x08)),
        ("stop", "Stop", BUTTON, (2, 0x10), (5, 0x10)), ("killhigh", "Kill Treble", BUTTON, (2, 0x20), (5, 0x20)),
        ("killmid", "Kill Medium", BUTTON, (2, 0x40), (5, 0x40)), ("killbass", "Kill Bass", BUTTON, (2, 0x80), (5, 0x80)),
        ("pitchreset", "Pitch Reset", BUTTON, (3, 0x01), (4, 0x80)), ("load", "Load", BUTTON, (3, 0x02), (3, 0x20)),
        ("source", "Source", BUTTON, (3, 0x04), (3, 0x40)), ("cueselect", "Cue Select", BUTTON, (3, 0x08), (3, 0x80)),
        ("jog", "Jog", JOG, (7, 0xFF), (8, 0xFF)), ("pitch", "Pitch", FADER, (9, 0xFF), (19, 0xFF)),
        ("vol", "Vol.", FADER, (10, 0xFF), (20, 0xFF)), ("gain", "Gain", KNOB, (11, 0xFF), (21, 0xFF)),
        ("high", "Treble", KNOB, (12, 0xFF), (22, 0xFF)), ("mid", "Medium", KNOB, (13, 0xFF), (23, 0xFF)),
        ("bass", "Bass", KNOB, (14, 0xFF), (24, 0xFF)),
    )
    out: List[Control] = []
    for cid, label, kind, a, b in decks:
        out.append(Control(f"a.{cid}", label, kind, *a))
        out.append(Control(f"b.{cid}", label, kind, *b))
    out += [
        Control("m.balance", "Balance", KNOB, 15, 0xFF), Control("m.volume", "Main", FADER, 16, 0xFF),
        Control("m.crossfader", "Crossfader", FADER, 17, 0xFF), Control("m.headmix", "Cue/Mix", KNOB, 18, 0xFF),
        Control("m.scratch", "Scratch", BUTTON, 6, 0x01), Control("m.up", "Up", BUTTON, 6, 0x02),
        Control("m.down", "Down", BUTTON, 6, 0x04), Control("m.left", "Left", BUTTON, 6, 0x08),
        Control("m.right", "Right", BUTTON, 6, 0x10), Control("m.mic", "Mic", BUTTON, 6, 0x20),
    ]
    return out


CONTROLS: List[Control] = _controls()
BY_KEY: Dict[str, Control] = {c.key: c for c in CONTROLS}
INDEX: Dict[str, int] = {c.key: i for i, c in enumerate(CONTROLS)}          # Nummer des Bedienelements (0-63)
_BY_ADDRESS: Dict[Tuple[int, int], Control] = {(c.byte, c.mask): c for c in CONTROLS}

# Lampen: Kennung -> (Byte, Bit) im LED-Report
LAMPS: Dict[str, Tuple[int, int]] = {
    "m.scratch": (0, 0),
    "a.play": (0, 1), "a.cue": (0, 2), "a.cueselect": (0, 3), "a.source": (0, 4), "a.sync": (0, 5), "a.beatlock": (0, 6), "a.pitchreset": (0, 7),
    "b.play": (1, 1), "b.cue": (1, 2), "b.cueselect": (1, 3), "b.source": (1, 4), "b.sync": (1, 5), "b.pitchreset": (1, 6), "b.beatlock": (1, 7),
}


def led_report(lit: Iterable[str]) -> bytes:
    """Der vollstaendige Ausgabe-Report (Kennung + 4 Bytes) fuer die leuchtenden Tasten."""
    data = bytearray(4)
    for key in lit:
        if key in LAMPS:
            byte, bit = LAMPS[key]
            data[byte] |= 1 << bit
    return bytes([REPORT_ID]) + bytes(data)


class Change(NamedTuple):
    key: str
    value: int          # Taste: 255 gedrueckt / 0 losgelassen; Regler / Fader: 0-255; Jog: Zaehlerstand
    delta: int          # nur Jog: Schritte, + = im Uhrzeigersinn
    initial: bool       # Ausgangszustand beim Verbinden, keine Bedienung


class Decoder:
    """Vergleicht jeden Report mit dem vorigen und liefert die Aenderungen."""

    def __init__(self) -> None:
        self._last: Optional[bytes] = None

    def reset(self) -> None:
        self._last = None

    def feed(self, data: bytes) -> List[Change]:
        if len(data) != REPORT_LEN or data[0] != REPORT_ID:
            return []
        first = self._last is None
        last = self._last if self._last is not None else bytes(REPORT_LEN)
        self._last = bytes(data)
        out: List[Change] = []
        for i in BUTTON_BYTES:
            changed = data[i] ^ last[i]
            for bit in range(8):
                mask = 1 << bit
                control = _BY_ADDRESS.get((i, mask))
                if changed & mask and control is not None:
                    out.append(Change(control.key, 255 if data[i] & mask else 0, 0, first))
        if not first:                            # der Zaehlerstand eines Jogwheels ist erst im Vergleich etwas wert
            for i in JOG_BYTES:
                if data[i] != last[i]:
                    out.append(Change(_BY_ADDRESS[(i, 0xFF)].key, data[i], (data[i] - last[i] + 128) % 256 - 128, False))
        for i in ANALOG_BYTES:
            if first or data[i] != last[i]:
                out.append(Change(_BY_ADDRESS[(i, 0xFF)].key, data[i], 0, first))
        return out


# ------------------------------------------------------------------------------------------------ Vorbelegung
def _button(command: str, feedback: str = "", mode: str = "trigger", command_off: str = "", log: bool = True) -> Dict[str, Any]:
    return {"mode": mode, "command": command, "command_off": command_off, "feedback": feedback, "log": log}


def _fader(command: str, low: float = 0, high: float = 100, pickup: bool = False, curve: str = "linear") -> Dict[str, Any]:
    return {"mode": "fader", "command": command, "min": low, "max": high, "pickup": pickup, "curve": curve, "log": False}


def _jog(command: str, step: float) -> Dict[str, Any]:
    return {"mode": "relative", "command": command, "step": step, "log": False}


BUILTIN_MODES = ("program", "play")              # feste Modi: "Programmieren" und "Abspielen" (app/controller_modes.py)


def _common() -> Dict[str, Dict[str, Any]]:
    """In beiden festen Modi gleich: Deck A = erste Cue-Liste, Deck B = zweite; Master, Blackout und die Modus-Tasten."""
    out: Dict[str, Dict[str, Any]] = {}
    for deck, number in (("a", 1), ("b", 2)):
        cuelist = f"Cuelist {number}"
        out[f"{deck}.play"] = _button(f"{cuelist} Go", feedback=f"list{number}_active")
        out[f"{deck}.cue"] = _button(f"{cuelist} Pause", feedback=f"list{number}_paused", mode="toggle", command_off=f"{cuelist} Resume")
        out[f"{deck}.stop"] = _button(f"{cuelist} Stop")
        out[f"{deck}.prev"] = _button(f"{cuelist} Back")
        out[f"{deck}.next"] = _button(f"{cuelist} Go")
        out[f"{deck}.cueselect"] = _button(cuelist, feedback=f"list{number}_selected")
        out[f"{deck}.load"] = _button(f"{cuelist} Go Cue 1")
        out[f"{deck}.sync"] = _button("Tap", log=False)
        out[f"{deck}.vol"] = _fader(f"{cuelist} Fader {{value}}", pickup=True)
    out.update({
        "a.beatlock": _button("DJ Next", feedback="mode", log=False), "b.beatlock": _button("DJ Next", feedback="mode", log=False),
        "m.volume": _fader("Master {value}", pickup=True),
        "a.pitch": _fader("BPM {value}", low=60, high=180),
        "m.scratch": _button("Blackout", feedback="blackout"),
    })
    return out


def _program() -> Dict[str, Dict[str, Any]]:
    """Programmieren: Regler, Tasten und Jogwheels wirken auf die ausgewaehlten Scheinwerfer."""
    out = _common()
    for n in range(1, 7):
        out[f"a.keypad{n}"] = _button(f"Group {n}")
    for n, color in enumerate(("Red", "Green", "Blue", "White", "Amber", "Magenta"), start=1):
        out[f"b.keypad{n}"] = _button(f"Color {color}")
    out.update({
        "a.killhigh": _button("At Full"), "a.killmid": _button("At 50"), "a.killbass": _button("At 0"),
        "b.killhigh": _button("Color Yellow"), "b.killmid": _button("Color Cyan"), "b.killbass": _button("Effect Off"),
        "a.source": _button("Clear"), "b.source": _button("At At"),
        "a.pitchreset": _button("BPM Auto"), "b.pitchreset": _button("Pan 50% Tilt 50%"),
        "a.gain": _fader("At {value}"),
        "a.jog": _jog("Pan {delta}", 0.5), "b.jog": _jog("Tilt {delta}", 0.5),
        "b.gain": _fader("Gobo {value}"), "b.high": _fader("Focus {value}"), "b.mid": _fader("Prism {value}"), "b.bass": _fader("Frost {value}"),
        "m.crossfader": _fader("Zoom {value}"),
        "m.up": _button("At +10"), "m.down": _button("At -10"),
        "m.left": _button("Previous"), "m.right": _button("Next"),
    })
    # Die drei Klangregler von Deck A mischen gemeinsam die Farbe: jeder ueber seinen ganzen Drehweg (links aus, rechts voll).
    for band in ("high", "mid", "bass"):
        out[f"a.{band}"] = _fader("Color {a.high} {a.mid} {a.bass}", low=0, high=255)
    return out


def _play() -> Dict[str, Dict[str, Any]]:
    """Abspielen: Keypads links starten die Cue-Listen 3-8, die Klangregler sind deren Fader; Keypads rechts springen in der gewaehlten Liste zu Cue 1-6."""
    out = _common()
    for n in range(1, 7):
        out[f"a.keypad{n}"] = _button(f"Cuelist {n + 2} Go")
        out[f"b.keypad{n}"] = _button(f"Go Cue {n}")
    for number, key in enumerate(("a.high", "a.mid", "a.bass", "b.high", "b.mid", "b.bass"), start=3):
        out[key] = _fader(f"Cuelist {number} Fader {{value}}", pickup=True)
    out.update({
        "a.killhigh": _button("Clear"), "a.killmid": _button("Effect Off"),
        "b.killhigh": _button("At Full"), "b.killmid": _button("At 0"),
        "a.source": _button("Clear"), "a.pitchreset": _button("BPM Auto"),
        "m.up": _button("Timecode Play"), "m.down": _button("Timecode Stop"), "m.left": _button("Timecode Pause"),
    })
    for deck in ("a", "b"):                                      # "Kill Bass" = dunkel, solange gehalten
        out[f"{deck}.killbass"] = _button("Blackout On", mode="hold", command_off="Blackout Off", feedback="")
    return out


def default_bindings(mode: str = "program") -> Dict[str, Dict[str, Any]]:
    """Die Vorbelegung eines festen Modus."""
    return _play() if mode == "play" else _program()
