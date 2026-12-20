"""Music theory primitives: note parsing, scales (including Chinese pentatonic), chords, drum patterns."""
from __future__ import annotations

import re

from engine.project import NoteEvent

NOTE_NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
PC_TO_NAME = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

SCALES: dict[str, list[int]] = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "pentatonic_major": [0, 2, 4, 7, 9],        # 宫调式
    "pentatonic_minor": [0, 3, 5, 7, 10],       # 羽调式
    "pentatonic_shang": [0, 2, 5, 7, 10],       # 商调式
    "pentatonic_jue": [0, 3, 5, 8, 10],         # 角调式
    "pentatonic_zhi": [0, 2, 5, 7, 9],          # 徵调式
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
}

CHORD_INTERVALS: dict[str, list[int]] = {
    "": [0, 4, 7],
    "maj": [0, 4, 7],
    "m": [0, 3, 7],
    "min": [0, 3, 7],
    "dim": [0, 3, 6],
    "aug": [0, 4, 8],
    "sus2": [0, 2, 7],
    "sus4": [0, 5, 7],
    "5": [0, 7],
    "6": [0, 4, 7, 9],
    "7": [0, 4, 7, 10],
    "maj7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10],
    "m9": [0, 3, 7, 10, 14],
    "maj9": [0, 4, 7, 11, 14],
    "add9": [0, 4, 7, 14],
}

# GM Drum map constants
DRUM_MAP: dict[str, int] = {
    "kick": 36,
    "snare": 38,
    "rim": 37,
    "clap": 39,
    "hh": 42,
    "hh_open": 46,
    "tom_low": 45,
    "tom_mid": 47,
    "tom_hi": 50,
    "crash": 49,
    "ride": 51,
    "woodblock": 76,
    "gong": 55,
}


def parse_pitch(token: str | int, default_octave: int = 4) -> int:
    """Parse 'C4', 'F#5', 'Bb3', or MIDI int into 0..127."""
    if isinstance(token, int):
        return max(0, min(127, token))
    s = str(token).strip()
    if s.isdigit():
        return max(0, min(127, int(s)))
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d)?", s)
    if not m:
        raise ValueError(f"Invalid pitch token: '{token}'")
    letter = m.group(1).upper()
    acc = m.group(2)
    octv = int(m.group(3)) if m.group(3) is not None else default_octave
    pc = NOTE_NAMES[letter] + (1 if acc == "#" else -1 if acc == "b" else 0)
    midi = (octv + 1) * 12 + pc
    return max(0, min(127, midi))


def key_root_pc(key_name: str) -> int:
    m = re.fullmatch(r"([A-Ga-g])([#b]?)", key_name.strip())
    if not m:
        return 0
    pc = NOTE_NAMES[m.group(1).upper()]
    if m.group(2) == "#":
        pc += 1
    elif m.group(2) == "b":
        pc -= 1
    return pc % 12


def scale_pitches(key_name: str, scale_name: str, octave_low: int = 3, octave_high: int = 6) -> list[int]:
    root = key_root_pc(key_name)
    intervals = SCALES.get(scale_name, SCALES["major"])
    out: list[int] = []
    for octv in range(octave_low, octave_high + 1):
        for iv in intervals:
            p = (octv + 1) * 12 + root + iv
            if 0 <= p <= 127:
                out.append(p)
    return sorted(set(out))


def chord_pitches(chord_symbol: str, octave: int = 3) -> list[int]:
    """Parse chord symbols like 'C', 'Am7', 'Fmaj7', 'G7', 'Dsus4', 'Em9'."""
    s = chord_symbol.strip()
    m = re.fullmatch(r"([A-Ga-g][#b]?)([a-zA-Z0-9]*)", s)
    if not m:
        raise ValueError(f"Invalid chord symbol: '{chord_symbol}'")
    root_pc = key_root_pc(m.group(1))
    qual = m.group(2)
    intervals = CHORD_INTERVALS.get(qual)
    if intervals is None:
        intervals = CHORD_INTERVALS.get(qual.lower(), CHORD_INTERVALS[""])
    base = (octave + 1) * 12 + root_pc
    return [max(0, min(127, base + iv)) for iv in intervals]


def build_chord_notes(
    chords: list[str],
    start_beat: float = 0.0,
    beats_per_chord: float = 4.0,
    octave: int = 3,
    pattern: str = "block",
    velocity: int = 82,
) -> list[NoteEvent]:
    """Generate NoteEvents for a chord progression with patterns: block, arp_up, arp_updown, broken, waltz."""
    notes: list[NoteEvent] = []
    for idx, ch in enumerate(chords):
        pitches = chord_pitches(ch, octave=octave)
        b0 = start_beat + idx * beats_per_chord
        if pattern == "block":
            for p in pitches:
                notes.append(NoteEvent(pitch=p, start_beat=b0, duration_beat=beats_per_chord * 0.96, velocity=velocity))
        elif pattern == "arp_up":
            step = beats_per_chord / max(1, len(pitches) * 2)
            seq = pitches + [p + 12 for p in pitches]
            for j, p in enumerate(seq):
                if j * step >= beats_per_chord:
                    break
                notes.append(NoteEvent(pitch=min(127, p), start_beat=b0 + j * step, duration_beat=step * 1.6, velocity=max(45, velocity - (j % 2) * 10)))
        elif pattern == "arp_updown":
            seq = pitches + pitches[-2:0:-1] if len(pitches) > 2 else pitches
            step = beats_per_chord / max(1, len(seq) * 2)
            full_seq = seq + seq
            for j, p in enumerate(full_seq):
                if j * step >= beats_per_chord:
                    break
                notes.append(NoteEvent(pitch=p, start_beat=b0 + j * step, duration_beat=step * 1.25, velocity=max(45, velocity - (j % 2) * 8)))
        elif pattern == "broken":
            # Classic piano ballad 1-5-8-5 / gentle arpeggio
            root = pitches[0]
            fifth = pitches[min(2, len(pitches) - 1)]
            third = pitches[min(1, len(pitches) - 1)]
            top = root + 12
            seq = [root, fifth, top, third, fifth, top, third, fifth]
            step = beats_per_chord / 8.0
            for j, p in enumerate(seq):
                vel = velocity if j in (0, 4) else max(48, velocity - 14)
                notes.append(NoteEvent(pitch=min(127, p), start_beat=b0 + j * step, duration_beat=step * 1.8, velocity=vel))
        elif pattern == "waltz":
            # 3/4 bass + two chord hits
            root = pitches[0] - 12
            upper = pitches
            notes.append(NoteEvent(pitch=max(24, root), start_beat=b0, duration_beat=beats_per_chord / 3.0, velocity=velocity + 6))
            for beat_off in (beats_per_chord / 3.0, 2.0 * beats_per_chord / 3.0):
                for p in upper:
                    notes.append(NoteEvent(pitch=p, start_beat=b0 + beat_off, duration_beat=beats_per_chord / 3.2, velocity=max(45, velocity - 12)))
        else:
            for p in pitches:
                notes.append(NoteEvent(pitch=p, start_beat=b0, duration_beat=beats_per_chord * 0.95, velocity=velocity))
    return notes


DRUM_PATTERNS: dict[str, dict[str, list[float]]] = {
    "pop_basic": {
        "kick": [0.0, 2.0],
        "snare": [1.0, 3.0],
        "hh": [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5],
    },
    "lofi_swing": {
        "kick": [0.0, 1.65, 2.5],
        "snare": [1.0, 3.02],
        "hh": [0.0, 0.62, 1.0, 1.62, 2.0, 2.62, 3.0, 3.62],
    },
    "chinese_perc": {
        "tom_low": [0.0, 2.5],
        "woodblock": [1.0, 2.0, 3.0, 3.5],
        "ride": [0.0],
    },
    "chiptune": {
        "kick": [0.0, 1.5, 2.0, 3.5],
        "snare": [1.0, 3.0],
        "hh": [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.25, 3.5, 3.75],
    },
    "ambient_pulse": {
        "tom_low": [0.0],
        "ride": [0.0, 2.0],
    },
}


def build_drum_notes(
    pattern_name: str,
    bars: int = 4,
    start_beat: float = 0.0,
    beats_per_bar: float = 4.0,
    velocity: int = 92,
) -> list[NoteEvent]:
    pat = DRUM_PATTERNS.get(pattern_name, DRUM_PATTERNS["pop_basic"])
    notes: list[NoteEvent] = []
    for bar in range(bars):
        b0 = start_beat + bar * beats_per_bar
        for inst, offsets in pat.items():
            pitch = DRUM_MAP.get(inst, 42)
            for off in offsets:
                if off < beats_per_bar:
                    vel = velocity if inst in ("kick", "snare", "tom_low") else max(40, velocity - 24)
                    notes.append(
                        NoteEvent(
                            pitch=pitch,
                            start_beat=round(b0 + off, 4),
                            duration_beat=0.25,
                            velocity=min(127, vel),
                        )
                    )
    return notes


def build_melody_notes(
    items: list[dict[str, object]],
    start_beat: float = 0.0,
    default_octave: int = 4,
) -> list[NoteEvent]:
    """Convert [{'pitch':'C5','dur':1.0,'vel':90,'vowel':'a'}, ...] or pitch strings into NoteEvents."""
    notes: list[NoteEvent] = []
    cur = start_beat
    for it in items:
        if isinstance(it, str):
            tok = it.strip()
            if tok in ("-", "R", "rest", "_"):
                cur += 1.0
                continue
            notes.append(NoteEvent(pitch=parse_pitch(tok, default_octave), start_beat=cur, duration_beat=0.95, velocity=92))
            cur += 1.0
            continue
        dur = float(it.get("dur", 1.0))  # type: ignore[arg-type]
        raw_p = it.get("pitch")
        if raw_p in (None, "-", "R", "rest", "_"):
            cur += dur
            continue
        b = float(it.get("beat", cur))  # type: ignore[arg-type]
        vel = int(it.get("vel", 92))  # type: ignore[arg-type]
        vowel = it.get("vowel")
        notes.append(
            NoteEvent(
                pitch=parse_pitch(raw_p, default_octave),  # type: ignore[arg-type]
                start_beat=b,
                duration_beat=max(0.05, dur),
                velocity=max(1, min(127, vel)),
                vowel=str(vowel) if vowel else None,
            )
        )
        cur = max(cur, b + dur)
    return notes
