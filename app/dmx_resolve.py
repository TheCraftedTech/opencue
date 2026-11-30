# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""
dmx_resolve.py
Abstrakte Werte (dimmer/pan/tilt/color/beam-Attribute) <-> DMX-Byte-Werte.

Gemeinsam genutzt von server.py (Live-Programmer-Pfad, set_fixture_values)
und cue_engine.py (Cue-Firing samt Fade-Interpolation) - GENAU EINE Stelle
fuer die GDTF-Kanalaufloesung, damit Live-Programmer, Presets und Cues
niemals auseinanderlaufen (z.B. bei CMY- vs. RGB-Farbmischern).

"Abstrakte Werte" = GDTF-Profil-unabhaengiges Format:
  dimmer/pan/tilt/beam-Attribute (strobe/gobo/prism/focus/zoom): 0-100 (%)
  color: {"r": 0-255, "g": 0-255, "b": 0-255}
Dieses Format speichern sowohl Preset.values als auch
Cue.fixture_values[...]["values"].
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from typing import Any, Dict, List, Optional

# Kanaele, deren rohes DMX-Byte die 3D-Simulation braucht (Slot des Farbrads nachschlagen); sie gehen als "wheels" im Live-Strom (fixtures_live) mit
WHEEL_CHANNELS = ("Color1", "Color2", "Shutter1", "Shutter1Strobe")      # Shutter/Strobe: Bereiche nachschlagen (/api/fixture-types/<Typ>/shutter)
WHEEL_PREFIXES = ("Gobo", "Prism")        # alle Gobo-/Prismen-Kanaele (Rad, Drehung, Position): Bereiche nachschlagen (/api/fixture-types/<Typ>/beamfx)

# Rohe Kanaele im Cue: jeder DMX-Kanal ohne eigenes abstraktes Attribut (Gobo-Rad 2, Drehung, Frost, Iris, Fein-Kanaele, Farbrad ...) steht als "ch<Offset>" (Byte 0-255) in den
# Werten des Programmers und der Cues - neben den abstrakten Attributen (dimmer, color, pan, tilt, strobe, gobo, prism, focus, zoom).
RAW_KEY = re.compile(r"^ch(\d{1,3})$")
DISCRETE_ATTRS = ("strobe", "gobo", "gobo_spin", "gobo2", "gobo2_spin", "prism")          # Raeder/Bereiche: nie ueberblenden (Zwischenwerte waeren andere Slots), sondern am Beginn der Gruppenzeit umschalten


def raw_offset(attr: Any) -> Optional[int]:
    """Kanal-Offset eines rohen Cue-Werts ("ch12" -> 12), sonst None."""
    match = RAW_KEY.match(attr) if isinstance(attr, str) else None
    return int(match.group(1)) if match else None


BEAM_ATTRS: Dict[str, str] = {
    "strobe": "Shutter1",
    "gobo": "Gobo1",                  # Gobo-Rad 1: Auswahl
    "gobo_spin": "Gobo1SelectSpin",   # Gobo-Rad 1: Drehung / Position (je nach Geraet ein anderer Kanalname, siehe BEAM_CANDIDATES)
    "gobo2": "Gobo2",                 # Gobo-Rad 2: Auswahl
    "gobo2_spin": "Gobo2SelectSpin",
    "prism": "Prism1",
    "focus": "Focus1",
    "zoom": "Zoom",
}
# Kanalnamen (GDTF-Attribute), die ein abstraktes Attribut bedeuten koennen - der erste, den das Geraet hat, gilt. Ohne Eintrag gilt BEAM_ATTRS.
BEAM_CANDIDATES: Dict[str, tuple] = {
    "gobo_spin": ("Gobo1PosRotate", "Gobo1Pos", "Gobo1SelectSpin"),
    "gobo2_spin": ("Gobo2PosRotate", "Gobo2Pos", "Gobo2SelectSpin"),
}


def beam_channels(names) -> Dict[str, str]:
    """abstraktes Beam-Attribut -> Kanalname fuer ein Geraet mit diesen Kanalnamen (nur vorhandene)."""
    present = set(names)
    out: Dict[str, str] = {}
    for attr, primary in BEAM_ATTRS.items():
        channel = next((c for c in BEAM_CANDIDATES.get(attr, (primary,)) if c in present), None)
        if channel is not None:
            out[attr] = channel
    return out


def beam_attr_by_channel(names) -> Dict[str, str]:
    """Kanalname -> abstraktes Beam-Attribut (Umkehrung von beam_channels fuer dieses Geraet)."""
    return {channel: attr for attr, channel in beam_channels(names).items()}


def pct_to_byte(pct: Any) -> float:
    """Wandelt einen 0-100%-Wert (Cue-/Preset-Speicherformat) in 0-255 um."""
    try:
        return max(0.0, min(255.0, float(pct) / 100.0 * 255.0))
    except (TypeError, ValueError):
        return 0.0


def byte_to_pct(byte: Any) -> float:
    """Kehrfunktion zu pct_to_byte() - ermittelt den Fade-Startpunkt aus dem
    zuletzt geschriebenen Fixture.values-Byte-Wert (siehe current_abstract_values)."""
    try:
        return max(0.0, min(100.0, float(byte) / 255.0 * 100.0))
    except (TypeError, ValueError):
        return 0.0


def fixture_channel_offsets(fx) -> Dict[str, int]:
    """GDTF-Kanalname -> Byte-Offset fuer den aktuell gepatchten Modus einer Fixture."""
    from app.fixture_manager import get_fixture_type_by_id
    fixture_type = get_fixture_type_by_id(fx.fixture_type)
    channels = []
    if fixture_type:
        modes = fixture_type.get("modes", [])
        mode_def = next((m for m in modes if m.get("name") == fx.mode), modes[0] if modes else None)
        if mode_def:
            channels = mode_def.get("channels", [])
    return {c["name"]: c["offset"] for c in channels}


def apply_abstract_values(
    fx,
    abstract: Dict[str, Any],
    offsets: Dict[str, int],
    universe_batches: Dict[int, Dict[int, int]],
    *,
    pct_values: bool,
    grand_master: float,
) -> Dict[str, int]:
    """Loest abstrakte Werte (dimmer/pan/tilt/color/beam-Attribute) in rohe
    DMX-Kanalschreibvorgaenge auf und traegt sie in universe_batches ein.
    Gibt die aufgeloesten Werte zurueck (fuer Fixture.values).

    pct_values=False: dimmer/pan/tilt/beam-Attribute liegen bereits als
    0-255-Byte vor (Live-Programmer-Pfad - das Frontend konvertiert bereits
    vor dem Senden). pct_values=True: sie liegen als 0-100%-Werte vor
    (Cue-/Preset-Speicherformat, auch waehrend Fade-Interpolation) und
    werden hier zu Byte konvertiert. color liegt in beiden Faellen immer
    als 0-255-RGB vor.

    grand_master (0-100%) skaliert ausschliesslich den Dimmer-Kanal, der
    Rueckgabewert (Fixture.values) bleibt unskaliert - so laesst sich die
    Ausgabe bei einer Master-Aenderung aus den gespeicherten Werten neu
    berechnen.
    """

    def _write(ch_name: str, val: float) -> bool:
        offset = offsets.get(ch_name)
        if offset is None:
            return False
        if ch_name == "Dimmer":
            val = val * grand_master / 100.0
        channel = fx.start_channel + offset
        universe_batches.setdefault(fx.universe, {})[channel] = max(0, min(255, int(round(val))))
        return True

    def _conv(v: Any) -> float:
        return pct_to_byte(v) if pct_values else float(v)

    def _axis(attr: str, coarse: str, fine: str) -> None:
        """Pan/Tilt. Hat das Profil einen Fein-Kanal (16 Bit), liegt der Wert als 16-Bit-Zahl vor:
        Grob-Byte = hohes, Fein-Byte = niedriges Byte. Sonst wie bisher nur das Grob-Byte."""
        value = abstract.get(attr)
        if value is None:
            return
        if offsets.get(fine) is not None:
            v16 = abstract.get(attr + "16")           # Live-Pfad: das Frontend schickt den 16-Bit-Wert mit
            if v16 is None:
                v16 = float(value) * 655.35 if pct_values else float(value) * 256.0
            v16 = max(0, min(65535, int(round(float(v16)))))
            if _write(coarse, v16 >> 8):
                resolved[coarse] = v16 >> 8
                if _write(fine, v16 & 0xFF):
                    resolved[fine] = v16 & 0xFF
            return
        bv = _conv(value)
        if _write(coarse, bv):
            resolved[coarse] = int(bv)

    resolved: Dict[str, int] = {}
    dimmer = abstract.get("dimmer")
    if dimmer is not None:
        bv = _conv(dimmer)
        if _write("Dimmer", bv):
            resolved["Dimmer"] = int(bv)
    _axis("pan", "Pan", "PanFine")
    _axis("tilt", "Tilt", "TiltFine")
    color = abstract.get("color")
    if color is not None:
        r, g, b = float(color.get("r", 0)), float(color.get("g", 0)), float(color.get("b", 0))
        out_r, out_g, out_b = (0.0, 0.0, 0.0) if (grand_master <= 0 and "Dimmer" not in offsets) else (r, g, b)      # ohne Dimmer-Kanal dunkelt nur die Farbe ab (Master 0 / Blackout)
        wrote_rgb = _write("ColorAdd_R", out_r) and _write("ColorAdd_G", out_g) and _write("ColorAdd_B", out_b)
        if not wrote_rgb:
            # Fallback fuer subtraktive CMY-Farbmischer (z.B. TMH-S400)
            _write("ColorSub_C", 255 - r)
            _write("ColorSub_M", 255 - g)
            _write("ColorSub_Y", 255 - b)
        resolved["Red"], resolved["Green"], resolved["Blue"] = int(r), int(g), int(b)
    for attr, ch_name in beam_channels(offsets).items():
        val = abstract.get(attr)
        if val is not None:
            bv = _conv(val)
            if _write(ch_name, bv):
                resolved[ch_name] = int(bv)
    top = max(offsets.values()) if offsets else -1
    for attr, val in abstract.items():                       # rohe Kanaele zuletzt: sie gewinnen (z. B. Fein-Byte nach der 16-Bit-Position)
        offset = raw_offset(attr)
        if offset is None or val is None or offset > top:
            continue
        byte = max(0, min(255, int(round(float(val)))))      # immer Byte, auch bei pct_values
        universe_batches.setdefault(fx.universe, {})[fx.start_channel + offset] = byte
        resolved[attr] = byte
    return resolved


def preset_to_abstract(preset) -> Dict[str, Any]:
    """Wandelt ein Preset in das abstrakte Werte-Format um (0-100% fuer
    dimmer/pan/tilt, 0-255 RGB fuer color) - identisch zum Cue-Speicherformat."""
    v = preset.values or {}
    if preset.type == "dimmer":
        return {"dimmer": v.get("level", 0)}
    if preset.type == "position":
        return {"pan": v.get("pan", 50), "tilt": v.get("tilt", 50)}
    if preset.type == "color":
        return {"color": {"r": v.get("r", 0), "g": v.get("g", 0), "b": v.get("b", 0)}}
    if preset.type in ("focus", "zoom"):
        return {preset.type: v.get("level", 0)}
    if preset.type == "gobo":                       # Gobo-Rad 1 (level) und optional Drehung, Rad 2, Drehung Rad 2: nur was im Preset steht
        out = {"gobo": v.get("level", 0)}
        for key, attr in (("spin", "gobo_spin"), ("gobo2", "gobo2"), ("gobo2_spin", "gobo2_spin")):
            if v.get(key) is not None:
                out[attr] = v[key]
        if v.get("level") is None and any(k in v for k in ("spin", "gobo2", "gobo2_spin")):
            out.pop("gobo")                         # Auswahl von Rad 1 ausdruecklich nicht gesetzt
        return out
    return {}


def current_abstract_values(fx) -> Dict[str, Any]:
    """Extrahiert den aktuellen Live-Zustand einer Fixture im abstrakten
    Format (0-100% / 0-255-RGB) aus ihrem Fixture.values-Byte-Cache - der
    Ausgangspunkt fuer eine neue Fade-Transition (siehe cue_engine.py).
    Attribute, die noch nie gesetzt wurden, fehlen im Ergebnis-Dict."""
    v = fx.values
    abstract: Dict[str, Any] = {}
    if "Dimmer" in v:
        abstract["dimmer"] = byte_to_pct(v["Dimmer"])
    for attr, coarse, fine in (("pan", "Pan", "PanFine"), ("tilt", "Tilt", "TiltFine")):
        if coarse in v:
            if fine in v:   # 16 Bit: Grob- und Fein-Byte zusammen
                abstract[attr] = max(0.0, min(100.0, (int(v[coarse]) * 256 + int(v[fine])) / 65535.0 * 100.0))
            else:
                abstract[attr] = byte_to_pct(v[coarse])
    if "Red" in v or "Green" in v or "Blue" in v:
        abstract["color"] = {"r": v.get("Red", 0), "g": v.get("Green", 0), "b": v.get("Blue", 0)}
    for attr, ch_name in beam_channels(v).items():
        abstract[attr] = byte_to_pct(v[ch_name])
    return abstract


# Kanaele, die schon als abstraktes Attribut (Dimmer, Pan/Tilt samt Fein-Byte, Farbe) erfasst werden; alles andere kommt als roher Kanal "ch<Offset>" dazu
ABSTRACT_COVERED_CHANNELS = ("Dimmer", "Pan", "Tilt", "PanFine", "TiltFine",
                             "ColorAdd_R", "ColorAdd_G", "ColorAdd_B", "ColorSub_C", "ColorSub_M", "ColorSub_Y")

_OFFSET_CACHE: Dict[Any, Dict[str, int]] = {}


def clear_offset_cache() -> None:
    _OFFSET_CACHE.clear()
    _PLAN_CACHE.clear()


def _offsets_cached(fx) -> Dict[str, int]:
    key = (fx.fixture_type, getattr(fx, "mode", ""))
    offsets = _OFFSET_CACHE.get(key)
    if offsets is None:
        offsets = fixture_channel_offsets(fx)
        _OFFSET_CACHE[key] = offsets
    return offsets


def absolute_from_dmx(fx, buf, grand_master: float) -> Dict[str, Any]:
    """Der VOLLSTAENDIGE Zustand einer Fixture aus dem DMX-Puffer (fuer den absoluten Teil eines Cues): alle abstrakten Attribute
    (dimmer, color, pan, tilt, strobe, gobo, prism, focus, zoom ...) und jeder uebrige Kanal als "ch<Offset>" (Byte). Was der Puffer wegen
    Master 0 / Blackout nicht hergibt (Dimmer, Farbe), kommt aus dem ungedimmten Wertespeicher der Fixture (fx.values)."""
    out = abstract_from_dmx(fx, buf, grand_master)
    out.pop("wheels", None)
    for key, value in current_abstract_values(fx).items():
        out.setdefault(key, value)
    offsets = _offsets_cached(fx)
    covered = set(ABSTRACT_COVERED_CHANNELS) | set(beam_channels(offsets).values())
    base = fx.start_channel - 1
    for name, offset in offsets.items():
        if name in covered:
            continue
        index = base + offset
        if 0 <= index < len(buf):
            out[f"ch{offset}"] = int(buf[index])
    return out


_PLAN_CACHE: Dict[Any, Dict[str, Any]] = {}


def _read_plan(fx) -> Dict[str, Any]:
    """Wo im Kanalbereich eines Geraetetyps (Offsets) welches abstrakte Attribut liegt - je Typ / Modus einmal berechnet (frueher bei JEDEM Aufruf: Kanalnamen
    durchsucht, Beam-Kanaele und Raeder neu bestimmt; die Live-Anzeige ruft das hundertfach je Sekunde und Geraet)."""
    key = (fx.fixture_type, getattr(fx, "mode", ""))
    plan = _PLAN_CACHE.get(key)
    offsets = _offsets_cached(fx)
    if plan is not None and plan["offsets"] is offsets:
        return plan
    plan = {
        "offsets": offsets,
        "dim": offsets.get("Dimmer"),
        "pan": (offsets.get("Pan"), offsets.get("PanFine")),
        "tilt": (offsets.get("Tilt"), offsets.get("TiltFine")),
        "rgb": (offsets.get("ColorAdd_R"), offsets.get("ColorAdd_G"), offsets.get("ColorAdd_B")),
        "cmy": (offsets.get("ColorSub_C"), offsets.get("ColorSub_M"), offsets.get("ColorSub_Y")),
        "beam": [(attr, offsets[name]) for attr, name in beam_channels(offsets).items()],
        "wheels": [(name, off) for name, off in offsets.items() if name in WHEEL_CHANNELS or name.startswith(WHEEL_PREFIXES)],
    }
    _PLAN_CACHE[key] = plan
    return plan


def abstract_from_dmx(fx, buf, grand_master: float) -> Dict[str, Any]:
    """Umkehrung von apply_abstract_values: liest die Werte einer Fixture aus dem DMX-Puffer (die Wahrheit - das, was der
    DMX-Monitor zeigt und ausgegeben wird) und liefert sie im abstrakten Format (0-100 % / RGB 0-255). Der Grand Master
    wird herausgerechnet (die Bedienelemente zeigen den Wert VOR dem Master); bei Master 0 ist der Dimmer nicht
    rekonstruierbar und fehlt dann."""
    plan = _read_plan(fx)
    base = fx.start_channel - 1
    size = len(buf)

    def byte(off):
        if off is None:
            return None
        idx = base + off
        return buf[idx] if 0 <= idx < size else None

    out: Dict[str, Any] = {}
    dim = byte(plan["dim"])
    if dim is not None and grand_master > 0:
        out["dimmer"] = round(min(100.0, dim / 255.0 * 100.0 / (grand_master / 100.0)), 2)
    for attr in ("pan", "tilt"):
        coarse, fine = plan[attr]
        c = byte(coarse)
        if c is None:
            continue
        f = byte(fine)
        out[attr] = round(((c * 256 + f) / 65535.0 if f is not None else c / 255.0) * 100.0, 4)       # 16 Bit = 0,0015 % Aufloesung: vier Stellen, sonst geht beim Speichern Genauigkeit verloren
    r, g, b = (byte(o) for o in plan["rgb"])
    if r is not None and g is not None and b is not None:
        if grand_master > 0 or dim is not None:             # ohne Dimmer-Kanal dunkelt der Master 0 / Blackout ueber die Farbe ab: dann nicht rekonstruierbar
            out["color"] = {"r": r, "g": g, "b": b}
    else:
        cy, ma, ye = (byte(o) for o in plan["cmy"])
        if cy is not None and ma is not None and ye is not None:
            out["color"] = {"r": 255 - cy, "g": 255 - ma, "b": 255 - ye}
    for attr, off in plan["beam"]:
        v = byte(off)
        if v is not None:
            out[attr] = round(v / 255.0 * 100.0, 2)
    wheels = {}
    for name, off in plan["wheels"]:
        v = byte(off)
        if v is not None:
            wheels[name] = v
    if wheels:
        out["wheels"] = wheels
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Aussehen des Lichts (REST-API: Feld "look") - dieselben Regeln wie look() in static/js/tile_beam.js, hier aus dem DMX-Stand:
#   Farbe = RGB / CMY, mit dem Filter der Farbraeder multipliziert; Gobos = Bilder der gewaehlten festen Slots; Shutter = offen / zu / Strobe.
# Die Typdaten (Raeder, Shutter, Gobo-Kanaele) kommen aus app/fixture_manager.py. Ihr erstes Einlesen liest die GDTF-Datei: load_look() deshalb NIE in der Ereignisschleife aufrufen.
GOBO_MAX_BYTES = 100_000
_OPEN_SLOT = re.compile(r"^(open|offen|white|weiss|wei(ss|\u00df))", re.IGNORECASE)
_PNG = b"\x89PNG\r\n\x1a\n"
_look_tables: Dict[str, tuple] = {}                  # Typ -> (die Typdaten, aus denen die Tabelle entstand; Tabelle)
_gobo_images: Dict[str, bytes] = {}                  # Kennung -> Bilddatei (unveraendert aus der GDTF)


def _is_open(slot) -> bool:
    return not slot or bool(_OPEN_SLOT.match(str(slot.get("name") or "")))


def _gobo_id(image: Any) -> Optional[str]:
    """Kennung eines Slot-Bildes ("data:image/png;base64,..."): die ersten 16 Zeichen der SHA-1-Pruefsumme. None: kein PNG (SVG wird nicht ausgeliefert) oder zu gross."""
    if not isinstance(image, str) or not image.startswith("data:image/png;base64,"):
        return None
    try:
        data = base64.b64decode(image.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError):
        return None
    if not data.startswith(_PNG) or len(data) > GOBO_MAX_BYTES:
        return None
    key = hashlib.sha1(data).hexdigest()[:16]
    _gobo_images[key] = data
    return key


def look_ready(type_id: str) -> bool:
    """Liegen die Typdaten im Speicher (look_table liest dann keine Datei)?"""
    from app import fixture_manager
    return fixture_manager.derived_ready(type_id)


def load_look(type_id: str) -> Dict[str, Any]:
    """Nachschlagetabelle eines Typs (kann die GDTF-Datei einlesen: in einem Thread aufrufen)."""
    from app import fixture_manager
    source = (fixture_manager.get_fixture_wheels(type_id), fixture_manager.get_fixture_shutter(type_id), fixture_manager.get_fixture_beamfx(type_id))
    cached = _look_tables.get(type_id)
    if cached is not None and all(a is b for a, b in zip(cached[0], source)):
        return cached[1]
    wheels, shutter, beamfx = source
    for wheel in wheels or []:                            # alle Gobo- / Prismenbilder bekommen ihre Kennung (GET /gobos/{id}, auch fuer die Raeder-Liste)
        if wheel.get("type") in ("gobo", "prism"):
            for slot in wheel.get("slots") or []:
                _gobo_id(slot.get("image"))
    table: Dict[str, Any] = {"colors": [], "shutter": [], "gobos": []}
    for wheel in wheels or []:
        if wheel.get("type") == "color":
            table["colors"].append((wheel.get("attribute_name"), wheel.get("slots") or []))
    for attribute, ranges in (shutter or {}).items():
        table["shutter"].append((attribute, ranges))
    for attribute, channel in sorted((beamfx or {}).items()):                      # Rad 1 zuerst
        if channel.get("role") != "select" or channel.get("type") != "gobo":
            continue
        wheel = next((w for w in wheels or [] if w.get("type") == channel.get("type") and w.get("name") == channel.get("wheel")), None)
        wheel = wheel or next((w for w in wheels or [] if w.get("attribute_name") == attribute), None)
        images = {}
        for slot in (wheel or {}).get("slots") or []:
            if not _is_open(slot) and slot.get("image"):
                key = _gobo_id(slot["image"])
                if key:
                    images[slot.get("index")] = key
        table["gobos"].append((attribute, channel.get("ranges") or [], images))
    _look_tables[type_id] = (source, table)
    return table


def gobo_image(gobo_id: str) -> Optional[bytes]:
    return _gobo_images.get(gobo_id)


def _range_at(ranges, value):
    return next((r for r in ranges or [] if r["from"] <= value <= r["to"]), None)


def _color_slot(slots, value):
    best, best_distance = None, 1e9
    for slot in slots:
        if slot["dmx_from"] <= value <= slot["dmx_to"]:
            return slot
        distance = min(abs(value - slot["dmx_from"]), abs(value - slot["dmx_to"]))
        if distance < best_distance:
            best, best_distance = slot, distance
    return best if best_distance <= 2 else None


def light_look(fx, values: Dict[str, Any], table: Dict[str, Any]) -> Dict[str, Any]:
    """{"color": "#rrggbb", "gobos": [Kennungen], "shutter": "open" | "closed" | "strobe"} - unabhaengig von der Helligkeit. values = abstract_from_dmx(...) mit "wheels"."""
    color = values.get("color")
    if color:
        rgb: List[int] = [int(color["r"]), int(color["g"]), int(color["b"])]
    elif all(k in fx.values for k in ("Red", "Green", "Blue")):                    # ohne Dimmer-Kanal bei Master 0 / Blackout: die eingestellte Farbe
        rgb = [int(fx.values[k]) for k in ("Red", "Green", "Blue")]
    else:
        rgb = [255, 255, 255]
    raw = values.get("wheels") or {}
    for attribute, slots in table["colors"]:
        value = raw.get(attribute)
        if value is None:
            continue
        slot = _color_slot(slots, value)
        if slot is None or _is_open(slot) or not isinstance(slot.get("color"), (list, tuple)):
            continue
        rgb = [int(rgb[i] * slot["color"][i] / 255.0 + 0.5) for i in range(3)]
    closed = strobe = False
    for attribute, ranges in table["shutter"]:
        value = raw.get(attribute)
        if value is None:
            continue
        found = _range_at(ranges, value)
        if found is None:
            continue
        if found.get("kind") == "closed":
            closed = True
        elif found.get("kind") != "open":
            strobe = True
    gobos: List[str] = []
    for attribute, ranges, images in table["gobos"]:
        value = raw.get(attribute)
        if value is None:
            continue
        found = _range_at(ranges, value)
        if found is None or found.get("kind") == "scroll":
            continue
        key = images.get(found.get("slot"))
        if key:
            gobos.append(key)
    return {"color": "#%02x%02x%02x" % tuple(max(0, min(255, c)) for c in rgb), "gobos": gobos,
            "shutter": "closed" if closed else "strobe" if strobe else "open"}


# ---------------------------------------------------------------------------------------------------------------------
# Gobo- und Prismenraeder eines Scheinwerfers (REST-API GET /fixtures/{ref}/wheels) - dieselben Regeln wie _rebuildWheelFaders, _renderWheelStrip und _wheelChannel in static/js/app.js,
# fuer den gepatchten Modus. Liest die Typdaten (app/fixture_manager.py): nicht in der Ereignisschleife aufrufen.
MAX_WHEELS = 6
MAX_SLOTS = 40
MAX_ROTATIONS = 2
_WHEEL_FALLBACK = {"gobo": re.compile(r"^(Gobo1|Gobo)$", re.IGNORECASE), "prism": re.compile(r"^(Prism1|Prism)$", re.IGNORECASE)}
_SELECT_CHANNEL = re.compile(r"^(Gobo|Prism)(\d*)$")


def _byte_value(value: Any) -> int:
    try:
        return max(0, min(255, int(value)))
    except (TypeError, ValueError):
        return 0


def wheel_controls(fx, buf) -> List[Dict[str, Any]]:
    """[{name, type: gobo | prism, select: {key, name, value}, rotation: [...], slots: [{name, from, to, value, image, facets}]}] - Gobo-Raeder zuerst, dann Prismen.
    `key`: das abstrakte Attribut (gobo, gobo_spin, gobo2, gobo2_spin, prism), sonst "ch<Offset>"; value = aktueller DMX-Wert aus buf."""
    from app import fixture_manager
    offsets = fixture_channel_offsets(fx)
    wheels = fixture_manager.get_fixture_wheels(fx.fixture_type) or []
    beamfx = fixture_manager.get_fixture_beamfx(fx.fixture_type) or {}
    known = beam_attr_by_channel(offsets)

    def channel(name: str) -> Dict[str, Any]:
        offset = offsets[name]
        index = fx.start_channel - 1 + offset
        return {"key": known.get(name) or f"ch{offset}", "name": name, "value": int(buf[index]) if 0 <= index < len(buf) else 0}

    def rotation(wtype: str, wheel_name: str, select_name: str) -> List[Dict[str, Any]]:
        names = [attr for attr, info in beamfx.items() if info.get("role") == "spin" and info.get("type") == wtype and info.get("wheel") == wheel_name and attr in offsets
                 and (wheel_name or attr.startswith(select_name))]
        spin_key = (known.get(select_name) or "") + "_spin"                  # gobo_spin / gobo2_spin gehoert zu diesem Kanal, auch ohne Angabe in der Datei
        own = next((name for name, attr in known.items() if attr == spin_key), None)
        if own is not None and own not in names and (own not in beamfx or not beamfx[own].get("wheel")):
            names.append(own)
        names.sort(key=lambda name: 0 if str(known.get(name, "")).endswith("_spin") else 1)          # der Kanal mit dem bekannten Namen zuerst (sonst Reihenfolge der Datei)
        return [channel(name) for name in names[:MAX_ROTATIONS]]

    found: Dict[str, List[Dict[str, Any]]] = {"gobo": [], "prism": []}
    typed = [w for w in wheels if w.get("type") in found]
    claimed: Dict[int, str] = {}
    for number, wheel in enumerate(typed):                                 # zuerst die Raeder, deren Kanal die Datei nennt ...
        if wheel.get("attribute_name") in offsets:
            claimed[number] = wheel["attribute_name"]
    for number, wheel in enumerate(typed):                                 # ... dann die Suche nach dem Namen (nie ein schon vergebener Kanal)
        if number not in claimed:
            pattern = _WHEEL_FALLBACK[wheel["type"]]
            name = next((c for c in offsets if pattern.match(c) and c not in claimed.values()), None)
            if name is not None:
                claimed[number] = name
    for number, wheel in enumerate(typed):
        name = claimed.get(number)
        if name is None:
            continue                                                       # dieser Modus hat keinen Kanal fuer das Rad
        prism = wheel["type"] == "prism"
        slots = []
        for slot in (wheel.get("slots") or [])[:MAX_SLOTS]:
            slots.append({"name": str(slot.get("name") or ""), "from": _byte_value(slot.get("dmx_from")), "to": _byte_value(slot.get("dmx_to")), "value": _byte_value(slot.get("dmx_center")),
                          "image": _gobo_id(slot.get("image")), "facets": int(slot.get("facets") or 0) if prism else 0})
        found[wheel["type"]].append({"name": str(wheel.get("name") or name)[:32], "type": wheel["type"], "select": channel(name), "rotation": rotation(wheel["type"], wheel.get("name"), name), "slots": slots})
    used = set(claimed.values())
    for name in offsets:                                                   # Gobo- / Prismenkanaele ohne Rad (bei Prismen haeufig): die Bereiche der Datei als Muster
        match = _SELECT_CHANNEL.match(name)
        if match is None or name in used:
            continue
        wtype = match.group(1).lower()
        info = beamfx.get(name) or {}
        slots = []
        for r in info.get("ranges") or []:
            if r.get("kind") == "slot":
                low, high = _byte_value(r.get("from")), _byte_value(r.get("to"))
                slots.append({"name": str(r.get("name") or ""), "from": low, "to": high, "value": (low + high) // 2, "image": None, "facets": 0})
        label = f"{match.group(1)} {match.group(2) or 1}"
        found[wtype].append({"name": label, "type": wtype, "select": channel(name), "rotation": rotation(wtype, info.get("wheel") or "", name), "slots": slots[:MAX_SLOTS]})
    return (found["gobo"] + found["prism"])[:MAX_WHEELS]

