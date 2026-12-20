"""Generate an expressive, multi-section D-pentatonic Guzheng & Dizi arrangement
inspired by the classic Chinese piece 《渔舟唱晚》 (Yu Zhou Chang Wan).
Uses real rubato tempo map, sweeping guzheng glissandos (刮奏), dynamic swells, and call-and-response phrasing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.midi_io import export_midi
from engine.project import CCEvent, NoteEvent, Project, TempoEvent, TimeSignatureEvent, Track
from engine.state import SessionStore

# D major pentatonic pitches across traditional 21-string Guzheng range
D_PENT = [
    50, 52, 54, 57, 59,   # D3 E3 F#3 A3 B3
    62, 64, 66, 69, 71,   # D4 E4 F#4 A4 B4
    74, 76, 78, 81, 83,   # D5 E5 F#5 A5 B5
    86,                   # D6
]


def add_glissando(notes: list[NoteEvent], start_beat: float, dur_beat: float, low_idx: int, high_idx: int, ascending: bool = True, vel_start: int = 44, vel_end: int = 86) -> None:
    indices = list(range(low_idx, high_idx + 1))
    if not ascending:
        indices.reverse()
    n = len(indices)
    if n < 2:
        return
    for i, idx in enumerate(indices):
        t = start_beat + (i / n) * dur_beat
        vel = int(vel_start + (vel_end - vel_start) * (i / max(1, n - 1)))
        notes.append(NoteEvent(pitch=D_PENT[idx], start_beat=round(t, 4), duration_beat=round(max(0.25, dur_beat / n * 2.2), 4), velocity=max(1, min(127, vel))))


def add_tremolo(notes: list[NoteEvent], pitch: int, start_beat: float, dur_beat: float, vel_mid: int = 84) -> None:
    """Classic Guzheng Yaozhi (摇指) shimmering sustained melody note."""
    step = 0.14
    count = max(2, int(dur_beat / step))
    for i in range(count):
        frac = i / max(1, count - 1)
        # Natural swell up then fade down
        swell = 0.72 + 0.28 * (1.0 - abs(frac * 2.0 - 1.0))
        vel = int(vel_mid * swell)
        notes.append(NoteEvent(pitch=pitch, start_beat=round(start_beat + i * step, 4), duration_beat=round(step * 1.35, 4), velocity=max(32, min(115, vel))))


def build_project() -> Project:
    ppq = 480
    proj = Project(
        id="yuzhou_changwan",
        title="Yu Zhou Chang Wan (渔舟唱晚 · Expressive Demo)",
        style="chinese_traditional",
        key="D",
        scale="pentatonic_major",
        ppq=ppq,
        bpm=56.0,
        time_sig_num=4,
        time_sig_den=4,
        # Real expressive Rubato tempo map across intro -> theme A -> flowing B -> serene coda
        tempo_map=[
            TempoEvent(tick=0, bpm=54.0),
            TempoEvent(tick=4 * ppq, bpm=60.0),
            TempoEvent(tick=8 * ppq, bpm=66.0),
            TempoEvent(tick=16 * ppq, bpm=72.0),
            TempoEvent(tick=24 * ppq, bpm=76.0),
            TempoEvent(tick=32 * ppq, bpm=64.0),
            TempoEvent(tick=36 * ppq, bpm=52.0),
        ],
        time_sig_map=[TimeSignatureEvent(tick=0, numerator=4, denominator=4)],
    )

    gz_notes: list[NoteEvent] = []
    dz_notes: list[NoteEvent] = []
    pad_notes: list[NoteEvent] = []

    # ---- Section 1: Poetic Sunset Intro (Bars 1-2, Beats 0-8) ----
    add_glissando(gz_notes, 0.0, 1.4, 2, 11, ascending=True, vel_start=40, vel_end=76)
    gz_notes.append(NoteEvent(pitch=74, start_beat=1.5, duration_beat=2.4, velocity=82))  # D5
    add_glissando(gz_notes, 4.0, 1.1, 10, 4, ascending=False, vel_start=72, vel_end=42)
    gz_notes.append(NoteEvent(pitch=62, start_beat=5.2, duration_beat=2.6, velocity=74))  # D4
    pad_notes.extend([
        NoteEvent(pitch=50, start_beat=0.0, duration_beat=7.8, velocity=38),  # D3 drone
        NoteEvent(pitch=57, start_beat=0.0, duration_beat=7.8, velocity=34),  # A3 fifth
    ])

    # ---- Section 2: Singing Theme A — Guzheng Solo (Bars 3-6, Beats 8-24) ----
    # Gentle bass plucks + shimmering high melody
    theme_a = [
        (8.0, 74, 2.0, 82), (10.0, 76, 1.0, 78), (11.0, 78, 1.0, 84),
        (12.0, 81, 2.5, 90), (14.5, 78, 0.5, 74), (15.0, 76, 1.0, 76),
        (16.0, 74, 1.5, 84), (17.5, 71, 0.5, 72), (18.0, 69, 2.0, 80),
        (20.0, 71, 1.0, 78), (21.0, 74, 1.0, 84), (22.0, 69, 2.0, 78),
    ]
    for b, p, d, v in theme_a:
        if d >= 2.0:
            add_tremolo(gz_notes, p, b, d * 0.92, vel_mid=v)
        else:
            gz_notes.append(NoteEvent(pitch=p, start_beat=b, duration_beat=d * 1.15, velocity=v))

    # Sparse left-hand harmonic support
    lh_arps = [
        (8.0, [50, 57, 62]), (12.0, [54, 57, 62]), (16.0, [47, 54, 59]), (20.0, [52, 57, 62]),
    ]
    for b, chord in lh_arps:
        for i, p in enumerate(chord):
            gz_notes.append(NoteEvent(pitch=p, start_beat=b + i * 0.45, duration_beat=3.2, velocity=56 - i * 4))

    # Warm string drone underneath
    pad_notes.extend([
        NoteEvent(pitch=50, start_beat=8.0, duration_beat=7.8, velocity=40),
        NoteEvent(pitch=47, start_beat=16.0, duration_beat=7.8, velocity=38),
        NoteEvent(pitch=54, start_beat=16.0, duration_beat=7.8, velocity=34),
    ])

    # ---- Section 3: Flowing Boat Waves — Dizi Enters & Guzheng Sweeps (Bars 7-8, Beats 24-32) ----
    # Call-and-response: Dizi sings high serene phrase while Guzheng plays water-like ripples
    dizi_phrase = [
        (24.0, 78, 1.5, 84), (25.5, 81, 0.5, 78), (26.0, 83, 1.5, 86), (27.5, 81, 0.5, 76),
        (28.0, 78, 1.0, 82), (29.0, 76, 1.0, 78), (30.0, 74, 2.0, 80),
    ]
    for b, p, d, v in dizi_phrase:
        dz_notes.append(NoteEvent(pitch=p, start_beat=b, duration_beat=d * 0.98, velocity=v))

    for bar_b in (24.0, 28.0):
        # Gentle rippling pentatonic water arpeggios
        ripple = [50, 57, 62, 64, 66, 64, 62, 57]
        for i, p in enumerate(ripple):
            gz_notes.append(NoteEvent(pitch=p, start_beat=bar_b + i * 0.5, duration_beat=1.2, velocity=52 + (i % 3) * 5))
    pad_notes.extend([
        NoteEvent(pitch=50, start_beat=24.0, duration_beat=7.8, velocity=42),
        NoteEvent(pitch=57, start_beat=24.0, duration_beat=7.8, velocity=36),
    ])

    # ---- Section 4: Sunset Coda (Bars 9-10, Beats 32-40) ----
    add_glissando(gz_notes, 32.0, 1.6, 0, 12, ascending=True, vel_start=38, vel_end=80)
    add_tremolo(gz_notes, 74, 33.8, 3.0, vel_mid=78)
    gz_notes.append(NoteEvent(pitch=62, start_beat=36.8, duration_beat=3.0, velocity=68))
    gz_notes.append(NoteEvent(pitch=50, start_beat=36.9, duration_beat=3.0, velocity=62))
    dz_notes.append(NoteEvent(pitch=86, start_beat=36.5, duration_beat=3.2, velocity=56))  # Distant flute harmonic

    proj.tracks = [
        Track(
            name="Guzheng",
            type="midi",
            channel=0,
            program=107,  # GM Koto / Guzheng
            notes=sorted(gz_notes, key=lambda n: (n.start_beat, n.pitch)),
            ccs=[CCEvent(control=64, value=95, beat=0.0), CCEvent(control=64, value=0, beat=39.8)],
        ),
        Track(
            name="Dizi",
            type="midi",
            channel=1,
            program=73,   # GM Flute / Bamboo Dizi
            notes=dz_notes,
            ccs=[CCEvent(control=11, value=96, beat=24.0)],
        ),
        Track(
            name="Strings_Pad",
            type="midi",
            channel=2,
            program=48,   # GM String Ensemble 1
            notes=pad_notes,
        ),
    ]
    proj.tracks[0].mixer.volume = 0.88
    proj.tracks[0].mixer.pan = -0.15
    proj.tracks[0].mixer.reverb = 0.36
    proj.tracks[1].mixer.volume = 0.82
    proj.tracks[1].mixer.pan = 0.22
    proj.tracks[1].mixer.reverb = 0.44
    proj.tracks[2].mixer.volume = 0.30
    proj.tracks[2].mixer.pan = 0.0
    proj.tracks[2].mixer.reverb = 0.52

    store = SessionStore(ROOT / "sessions")
    store.save(proj, push_history=False)
    export_midi(proj, ROOT / "examples" / "yuzhou_changwan_demo.mid")
    return proj


if __name__ == "__main__":
    p = build_project()
    print(f"Built {p.id}: {len(p.tracks)} tracks, {sum(len(t.notes) for t in p.tracks)} notes, {p.beat_to_sec(p.total_beats()):.1f}s")
