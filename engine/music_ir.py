"""MusicIR — Semantic Intermediate Representation (the 'SceneIR' for Music).

Decomposes a MIDI / Project into compact, human- & LLM-readable semantic tags:
- Global structure (key, scale, BPM, bars, duration)
- Per-bar energy & chord guess (pitch-class chroma matching)
- Per-track semantic role (lead / accompaniment / pad / bass / percussion / vocal),
  active bar ranges, register, note density, EQ frequency slot, and mix recommendations.
"""
from __future__ import annotations

from typing import Any

from engine.dsp_chain import ROLE_MIX_PROFILES, infer_track_role
from engine.project import Project
from engine.theory import CHORD_INTERVALS, PC_TO_NAME


def _guess_bar_chord(pitches: list[int]) -> str:
    if not pitches:
        return "N.C."
    pcs = [p % 12 for p in pitches]
    best_name = PC_TO_NAME[pcs[0]]
    best_score = -1.0
    for root in range(12):
        for qual in ("", "m", "m7", "maj7", "7", "sus4"):
            template = {(root + iv) % 12 for iv in CHORD_INTERVALS[qual]}
            hits = sum(1 for pc in pcs if pc in template)
            misses = len(pcs) - hits
            # Prefer simpler triads slightly on ties
            score = hits - 0.65 * misses - 0.08 * len(template)
            if score > best_score:
                best_score = score
                best_name = f"{PC_TO_NAME[root]}{qual}"
    return best_name


def extract_music_ir(project: Project) -> dict[str, Any]:
    """Extract a compact MusicIR JSON suitable for LLM reasoning and editing."""
    beats_per_bar = max(1.0, float(project.time_sig_num))
    total_beats = max(beats_per_bar, project.total_beats())
    total_bars = int((total_beats + beats_per_bar - 0.01) // beats_per_bar)

    # Bar-level chord & density summary
    bars_ir: list[dict[str, Any]] = []
    for bar in range(total_bars):
        b0 = bar * beats_per_bar
        b1 = b0 + beats_per_bar
        pitches_in_bar: list[int] = []
        note_count = 0
        for t in project.tracks:
            if t.type == "drums":
                continue
            for n in t.notes:
                if n.start_beat < b1 and (n.start_beat + n.duration_beat) > b0:
                    pitches_in_bar.append(n.pitch)
                    note_count += 1
        bars_ir.append(
            {
                "bar": bar + 1,
                "start_beat": round(b0, 2),
                "chord_guess": _guess_bar_chord(pitches_in_bar),
                "note_density": note_count,
            }
        )

    # Track-level semantic roles & masking diagnostics
    tracks_ir: list[dict[str, Any]] = []
    for t in project.tracks:
        if t.notes:
            avg_p = sum(n.pitch for n in t.notes) / len(t.notes)
            lo_p = min(n.pitch for n in t.notes)
            hi_p = max(n.pitch for n in t.notes)
            active_bars = sorted(
                {int(n.start_beat // beats_per_bar) + 1 for n in t.notes}
            )
            density = round(len(t.notes) / max(1, total_bars), 2)
        else:
            avg_p, lo_p, hi_p, active_bars, density = 60.0, 0, 0, [], 0.0

        role = infer_track_role(t.name, t.type, avg_p)
        prof = ROLE_MIX_PROFILES.get(role, ROLE_MIX_PROFILES["accompaniment"])
        tracks_ir.append(
            {
                "id": t.id,
                "name": t.name,
                "type": t.type,
                "role": role,
                "program": t.program,
                "notes_count": len(t.notes),
                "notes_per_bar": density,
                "active_bars": active_bars,
                "pitch_range": [lo_p, hi_p],
                "eq_slot_hz": [prof["hpf_hz"], prof["lpf_hz"]],
                "ducking_db": prof["duck_db"],
                "mixer": t.mixer.model_dump(),
            }
        )

    # Detect crowding / masking warnings (the #1 reason generated songs sound messy!)
    lead_like = [t for t in tracks_ir if t["role"] in ("lead", "vocal") and t["notes_count"] > 0]
    warnings: list[str] = []
    if len(lead_like) >= 2:
        overlaps = set(lead_like[0]["active_bars"]).intersection(lead_like[1]["active_bars"])
        if overlaps:
            warnings.append(
                f"Frequency clash risk: '{lead_like[0]['name']}' and '{lead_like[1]['name']}' both play lead/vocal in bars {sorted(overlaps)}."
            )

    return {
        "schema": "music_ir.v1",
        "title": project.title,
        "style": project.style,
        "key": project.key,
        "scale": project.scale,
        "bpm": project.bpm,
        "time_sig": f"{project.time_sig_num}/{project.time_sig_den}",
        "total_bars": total_bars,
        "duration_sec": round(project.beat_to_sec(total_beats), 2),
        "bars": bars_ir,
        "tracks": tracks_ir,
        "mix_warnings": warnings,
    }
