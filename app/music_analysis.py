# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ein ganzes Musikstueck untersuchen (fuer den MCP-Server: passende Zeiten fuer Timecode-Cues): Tempo, Schlaege (Beats), Takte, Abschnitte, Lautstaerke-Verlauf und Hoehepunkte.

Nicht zu verwechseln mit app/audio_engine.py (Live-Analyse eines Eingangs). Das mitgelieferte ffmpeg dekodiert die Datei (auch die Tonspur eines Videos), gerechnet wird mit numpy.
Alles sind SCHAETZUNGEN: das Tempo kann um den Faktor 2 danebenliegen, die Takt-Eins ist geraten (Takte zu vier Schlaegen angenommen)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

RATE = 22050
FRAME = 1024
HOP = 512
FPS = RATE / HOP
MAX_SECONDS = 20 * 60

_cache: Dict[str, Dict[str, Any]] = {}


def _decode(path: Path, ffmpeg: str):
    import numpy as np
    command = [ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", str(RATE), "-t", str(MAX_SECONDS), "-f", "f32le", "-"]
    done = subprocess.run(command, capture_output=True, timeout=90, creationflags=0x08000000 if sys.platform == "win32" else 0)
    samples = np.frombuffer(done.stdout[: len(done.stdout) // 4 * 4], dtype=np.float32)
    if samples.size < RATE:
        error = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(error[-1] if error else "No sound in this file (or shorter than one second).")
    return samples


def _features(samples):
    """Je Bild (~23 ms): Anstieg (Anschlaege) gesamt und im Bass, Lautstaerke, Bassanteil, Hoehenanteil."""
    import numpy as np
    count = 1 + max(0, samples.size - FRAME) // HOP
    window = np.hanning(FRAME).astype(np.float32)
    onset, kick, rms, bass, high = (np.zeros(count, dtype=np.float32) for _ in range(5))
    freqs = np.fft.rfftfreq(FRAME, 1 / RATE)
    low_band, high_band = freqs < 160, freqs > 4000
    band_starts = np.unique(np.searchsorted(freqs, np.geomspace(30, RATE / 2, 25)[:-1]))               # ~24 Baender, nach Gehoer gestaffelt
    low_count = int((freqs[band_starts] < 160).sum())
    previous = None
    for start in range(0, count, 2000):
        index = np.arange(start, min(count, start + 2000))
        frames = np.stack([samples[i * HOP: i * HOP + FRAME] for i in index])
        magnitude = np.abs(np.fft.rfft(frames * window, axis=1)).astype(np.float32)
        logmag = np.log1p(np.add.reduceat(magnitude, band_starts, axis=1))
        stacked = np.vstack([logmag[:1] if previous is None else previous, logmag])
        rise = np.maximum(0, np.diff(stacked, axis=0))
        previous = logmag[-1:]
        onset[index] = rise.sum(axis=1)
        kick[index] = rise[:, :low_count].sum(axis=1)
        rms[index] = np.sqrt((frames ** 2).mean(axis=1))
        bass[index] = magnitude[:, low_band].mean(axis=1)
        high[index] = magnitude[:, high_band].mean(axis=1)
    return onset, kick, rms, bass, high


def _smooth(values, size):
    import numpy as np
    size = max(1, int(size))
    return np.convolve(values, np.ones(size) / size, mode="same")


def _drive(onset, kick):
    """Worauf Tempo und Schlaege einrasten: alle Anschlaege plus die im Bass (sonst landen die Schlaege leicht auf dem Offbeat)."""
    import numpy as np
    out = np.zeros(onset.size)
    for part in (onset, kick):
        rise = np.maximum(0, part - _smooth(part, FPS))
        out += rise / (rise.std() or 1.0)
    return out


def _tempo(onset):
    """(Abstand der Schlaege in Bildern, Sicherheit 0..1) aus der Selbstaehnlichkeit der Anschlaege."""
    import numpy as np
    signal = np.maximum(0, onset - _smooth(onset, FPS))
    signal = signal - signal.mean()
    size = 1 << int(np.ceil(np.log2(signal.size * 2)))
    spectrum = np.fft.rfft(signal, size)
    auto = np.fft.irfft(spectrum * np.conj(spectrum), size)[: signal.size]
    if auto[0] <= 0:
        return None, 0.0
    lags = np.arange(int(FPS * 60 / 200), min(int(FPS * 60 / 60) + 2, auto.size - 1))
    if lags.size < 3:
        return None, 0.0
    bpm = 60 * FPS / lags
    prior = np.exp(-0.5 * (np.log2(bpm / 120) / 0.9) ** 2)                       # Tempo um 120 ist am wahrscheinlichsten (gegen halbes / doppeltes Tempo)
    best = int(lags[int(np.argmax(auto[lags] * prior))])
    left, mid, right = auto[best - 1], auto[best], auto[best + 1]
    shift = 0.5 * (left - right) / (left - 2 * mid + right) if (left - 2 * mid + right) != 0 else 0.0
    return best + float(np.clip(shift, -0.5, 0.5)), float(max(0.0, min(1.0, mid / auto[0] * 2.5)))


def _beats(onset, period):
    """Schlaege per dynamischer Programmierung (Ellis): moeglichst auf Anschlaegen und im gleichen Abstand."""
    import numpy as np
    signal = np.maximum(0, onset - _smooth(onset, FPS))
    signal = signal / (signal.std() or 1.0)
    count = signal.size
    score = signal.astype(float).copy()
    back = np.full(count, -1)
    offsets = np.arange(-int(round(period * 2)), -max(1, int(round(period / 2))) + 1)
    penalty = -100 * np.log(-offsets / period) ** 2
    for i in range(count):
        valid = offsets + i >= 0
        if not valid.any():
            continue
        total = score[offsets[valid] + i] + penalty[valid]
        k = int(np.argmax(total))
        if total[k] > 0:
            score[i] += total[k]
            back[i] = offsets[valid][k] + i
    tail = max(0, count - int(period * 4))
    index = tail + int(np.argmax(score[tail:]))
    found = []
    while index >= 0:
        found.append(index)
        index = back[index]
    return np.array(found[::-1], dtype=int)


def analyse(path: Path, ffmpeg: str, key: str = "") -> Dict[str, Any]:
    """Alles zu einer Datei; Zeiten in Sekunden ab Anfang der Datei. Blockiert (in einem Thread aufrufen)."""
    if key and key in _cache:
        return _cache[key]
    import numpy as np
    samples = _decode(path, ffmpeg)
    onset, kick, rms, bass, high = _features(samples)
    duration = samples.size / RATE
    peak = float(np.percentile(rms, 99)) or 1.0
    loud = np.clip(rms / peak, 0, 1)
    seconds = lambda frame: round(float(frame) * HOP / RATE + FRAME / RATE / 2, 3)                     # noqa: E731

    drive = _drive(onset, kick)
    struck = float(np.percentile(onset, 99)) >= 1.0                                                     # gibt es ueberhaupt Anschlaege? (Dauerton: nur Rechenrauschen)
    period, confidence = _tempo(drive) if struck else (None, 0.0)
    beats = _beats(drive, period) if period else np.array([], dtype=int)
    if beats.size:                                                                                       # keine Schlaege in die Stille (leises Intro zaehlt aber mit)
        half = max(1, int(period / 2))
        beats = beats[[loud[max(0, b - half): b + half + 1].max() > 0.03 for b in beats]]
    phase = 0
    if beats.size >= 8:
        near = lambda frame: float(kick[max(0, frame - 2): frame + 3].max())                             # noqa: E731
        phase = int(np.argmax([np.mean([near(b) for b in beats[p::4]]) for p in range(4)]))
    bars = beats[phase::4] if beats.size else beats

    # Abschnitte: wo sich Klang und Lautstaerke zwischen den Takten davor und danach deutlich aendern
    if bars.size >= 8:                                                                                   # Taktraster ueber die ganze Datei, auch vor dem ersten erkannten Takt
        step_bar = float(np.median(np.diff(bars)))
        before = [int(round(bars[0] - k * step_bar)) for k in range(int((bars[0] - 1) // step_bar), 0, -1)]
        edges = [0] + [e for e in before if e > step_bar / 2] + [int(b) for b in bars if b > 0]
    else:
        edges = list(range(0, onset.size, int(FPS * 2)))
    scale = lambda v: v / (float(np.percentile(v, 95)) or 1.0)                                           # noqa: E731
    stack = np.stack([loud, np.clip(scale(bass), 0, 1.5), np.clip(scale(high), 0, 1.5), np.clip(scale(_smooth(onset, FPS)), 0, 1.5)])
    blocks = np.array([stack[:, a:b].mean(axis=1) for a, b in zip(edges, edges[1:] + [onset.size]) if b > a])
    cuts: List[int] = []
    if len(blocks) > 8:
        novelty = np.array([np.linalg.norm(blocks[i:i + 4].mean(axis=0) - blocks[max(0, i - 4):i].mean(axis=0)) if 0 < i < len(blocks) else 0 for i in range(len(blocks))])
        limit = max(0.18, float(novelty.mean() + 0.8 * novelty.std()))
        for i in np.argsort(-novelty):
            if novelty[i] < limit or len(cuts) >= 15:
                break
            if 2 <= i <= len(blocks) - 2 and all(abs(i - c) >= 4 for c in cuts):
                cuts.append(int(i))
    starts = [0] + [int(edges[c]) for c in sorted(cuts)]
    sections = []
    for a, b in zip(starts, starts[1:] + [onset.size]):
        level = int(round(float(loud[a:b].mean()) * 100))
        sections.append({"start": 0.0 if a == 0 else seconds(a), "end": round(duration, 3) if b == onset.size else seconds(b), "loudness": level,
                         "bass": int(round(float(np.clip(scale(bass)[a:b].mean(), 0, 1)) * 100))})
    top = max((s["loudness"] for s in sections), default=0) or 1                                          # leise / laut gemessen an diesem Stueck
    for part in sections:
        part["character"] = "quiet" if part["loudness"] < 0.55 * top else "loud" if part["loudness"] >= 0.85 * top else "medium"

    # Hoehepunkte: ploetzlich deutlich lauter als in den zwei Sekunden davor
    span = int(FPS * 2)
    total = np.concatenate([[0], np.cumsum(loud)])
    jump = np.zeros(onset.size)
    for i in range(span, onset.size - span):
        jump[i] = (total[i + span] - total[i]) / span - (total[i] - total[i - span]) / span
    drops: List[int] = []
    for i in np.argsort(-jump):
        if jump[i] < 0.18 or len(drops) >= 12:
            break
        if all(abs(i - d) > FPS * 8 for d in drops):
            drops.append(int(i))
    if beats.size:
        drops = [int(beats[np.argmin(np.abs(beats - d))]) if np.min(np.abs(beats - d)) < (period or 0) else d for d in drops]          # auf den naechsten Schlag legen

    spacing = max(1, int(round(FPS * 0.15)))
    flux = np.maximum(0, onset - _smooth(onset, FPS / 2))
    hits: List[int] = []
    for i in np.argsort(-flux):
        if not struck or flux[i] <= 0 or len(hits) >= 600:
            break
        if all(abs(i - h) > spacing for h in hits):
            hits.append(int(i))
    strength = float(flux.max()) or 1.0

    step = max(1, int(np.ceil(duration / 120)))
    curve = [int(round(float(loud[int(t * FPS): int((t + step) * FPS) or None].mean()) * 100)) for t in range(0, int(duration), step)]
    result = {
        "duration": round(duration, 3),
        "tempo_bpm": round(60 * FPS / period, 1) if period and beats.size else None,
        "tempo_confidence": round(confidence, 2),
        "beats": [seconds(b) for b in beats],
        "bars": [seconds(b) for b in bars],
        "sections": sections,
        "highlights": sorted(seconds(d) for d in drops),
        "hits": [[seconds(h), int(round(float(flux[h]) / strength * 100))] for h in sorted(hits)],
        "loudness_every_seconds": step,
        "loudness": curve,
    }
    if key:
        if len(_cache) > 8:
            _cache.clear()
        _cache[key] = result
    return result
