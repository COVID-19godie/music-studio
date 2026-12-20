"""Ensemble / Band Re-Orchestration & Cross-Style Fusion Engine.

Core design: decouple
  Role Layer (what to play: lead / arp / harmony / bass / drums)
  x Instrument (who plays it: GM program / chip waveform)
  x Technique (how to play it: legato / pluck_flow / power_chord / punk_strum / sustain_pad / variable-meter drums)

Strictly respects project.time_sig_map (e.g. Interstellar's 6/8 -> 3/8 -> 6/8 changes).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from engine.conductor import apply_conductor_to_track
from engine.project import NoteEvent, Project, Track

ROOT_DIR = Path(__file__).resolve().parent.parent
ENSEMBLES_DIR = ROOT_DIR / "presets" / "ensembles"
INSTRUMENTS_DIR = ROOT_DIR / "presets" / "instruments"


def load_instrument_catalog() -> dict[str, dict[str, Any]]:
    """Load all individual instrument unit definitions from presets/instruments/*.json."""
    items: dict[str, dict[str, Any]] = {}
    if not INSTRUMENTS_DIR.exists():
        return items
    for p in sorted(INSTRUMENTS_DIR.glob("*.json")):
        if p.name == "INDEX.json":
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and obj.get("id"):
                items[str(obj["id"])] = obj
        except Exception:
            continue
    return items


def _resolve_slot_spec(raw: dict[str, Any], instruments: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Merge an instrument unit JSON with ensemble-level overrides (technique, enter_at, mix)."""
    inst_id = raw.get("instrument")
    if inst_id and str(inst_id) in instruments:
        inst = instruments[str(inst_id)]
        mix = inst.get("default_mix", {})
        resolved: dict[str, Any] = {
            "instrument": str(inst_id),
            "name": raw.get("name", inst.get("name", str(inst_id))),
            "type": raw.get("type", inst.get("type", "midi")),
            "program": int(raw.get("program", inst.get("program", 0))),
            "technique": raw.get("technique", inst.get("default_technique", "legato")),
            "volume": float(raw.get("volume", mix.get("volume", 0.8))),
            "pan": float(raw.get("pan", mix.get("pan", 0.0))),
            "reverb": float(raw.get("reverb", mix.get("reverb", 0.25))),
            "enter_at": float(raw.get("enter_at", 0.0)),
            "exit_at": float(raw.get("exit_at", 1.0)),
            "octave_shift": int(raw.get("octave_shift", 0)),
        }
        if raw.get("waveform") or inst.get("waveform"):
            resolved["waveform"] = raw.get("waveform") or inst.get("waveform")
        return resolved
    return dict(raw)


def load_ensemble_catalog() -> dict[str, Any]:
    """Load families from INDEX.json and every ensemble unit from presets/ensembles/*.json."""
    instruments = load_instrument_catalog()
    index_path = ENSEMBLES_DIR / "INDEX.json"
    families: list[dict[str, Any]] = []
    ordered_ids: list[str] = []
    if index_path.exists():
        idx_data = json.loads(index_path.read_text(encoding="utf-8"))
        families = list(idx_data.get("families", []))
        ordered_ids = [str(x["id"]) for x in idx_data.get("ensembles", []) if isinstance(x, dict) and x.get("id")]

    raw_by_id: dict[str, dict[str, Any]] = {}
    for p in sorted(ENSEMBLES_DIR.glob("*.json")):
        if p.name in ("INDEX.json", "catalog.json"):
            continue
        try:
            item = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(item, dict) and item.get("id"):
                # Resolve each slot's instrument unit reference
                resolved_slots = {
                    role: _resolve_slot_spec(spec, instruments)
                    for role, spec in item.get("slots", {}).items()
                }
                item["slots"] = resolved_slots
                raw_by_id[str(item["id"])] = item
        except Exception:
            continue

    ensembles: list[dict[str, Any]] = []
    seen: set[str] = set()
    for eid in ordered_ids:
        if eid in raw_by_id:
            ensembles.append(raw_by_id[eid])
            seen.add(eid)
    for eid in sorted(raw_by_id):
        if eid not in seen:
            ensembles.append(raw_by_id[eid])
    return {"families": families, "ensembles": ensembles}


def get_ensemble(ensemble_id: str) -> dict[str, Any] | None:
    for e in load_ensemble_catalog()["ensembles"]:
        if e["id"] == ensemble_id:
            return e
    return None


@dataclass
class BarSpan:
    bar: int
    start_beat: float
    end_beat: float
    num: int
    den: int

    @property
    def beats(self) -> float:
        return self.end_beat - self.start_beat


def build_bar_grid(project: Project) -> list[BarSpan]:
    """Build exact variable-meter bar spans from project.time_sig_map + ppq."""
    ppq = max(1, int(project.ppq))
    total_beats = max(4.0, project.total_beats())
    ts_map = sorted(project.time_sig_map or [], key=lambda t: t.tick)
    if not ts_map:
        beats_per_bar = project.time_sig_num * (4.0 / max(1, project.time_sig_den))
        spans: list[BarSpan] = []
        b = 0.0
        idx = 1
        while b < total_beats - 1e-4:
            spans.append(BarSpan(idx, b, b + beats_per_bar, project.time_sig_num, project.time_sig_den))
            b += beats_per_bar
            idx += 1
        return spans

    spans = []
    beat = 0.0
    bar_idx = 1
    seg_idx = 0
    while beat < total_beats - 1e-4:
        cur_tick = beat * ppq
        while seg_idx + 1 < len(ts_map) and ts_map[seg_idx + 1].tick <= cur_tick + 1e-2:
            seg_idx += 1
        ts = ts_map[seg_idx]
        beats_per_bar = max(0.5, float(ts.numerator) * (4.0 / max(1, float(ts.denominator))))
        spans.append(BarSpan(bar_idx, beat, beat + beats_per_bar, int(ts.numerator), int(ts.denominator)))
        beat += beats_per_bar
        bar_idx += 1
    return spans


def extract_role_layers(project: Project, bars: list[BarSpan]) -> dict[str, list[NoteEvent]]:
    """Decompose raw multi-track MIDI (e.g. 2-track piano) into semantic Role Layers."""
    all_notes: list[NoteEvent] = []
    for trk in project.tracks:
        if trk.type == "drums":
            continue
        all_notes.extend(trk.notes)
    all_notes.sort(key=lambda n: (n.start_beat, -n.pitch))

    if not all_notes:
        return {"lead": [], "arp": [], "harmony": [], "bass": []}

    lead: list[NoteEvent] = []
    arp: list[NoteEvent] = []
    harmony: list[NoteEvent] = []
    bass: list[NoteEvent] = []

    prev_lead_pitch: int | None = None
    last_arp_t = -99.0
    for bar in bars:
        bn = [n for n in all_notes if bar.start_beat - 1e-3 <= n.start_beat < bar.end_beat - 1e-3]
        if not bn:
            continue

        # Bass: lowest note near bar start (and midpoint for longer bars)
        low_notes = [n for n in bn if n.pitch < 60] or bn
        first_low = min(low_notes, key=lambda n: (n.pitch, n.start_beat))
        bass.append(
            NoteEvent(
                pitch=max(28, min(52, first_low.pitch)),
                start_beat=bar.start_beat,
                duration_beat=bar.beats,
                velocity=min(110, max(62, first_low.velocity)),
            )
        )

        # Harmony: unique pitch classes voiced cleanly in warm mid-register (G3-F#4)
        # so pads & chords never collide with bass low-end mud
        pcs: list[int] = []
        for n in bn:
            pc = n.pitch % 12
            if pc not in pcs:
                pcs.append(pc)
            if len(pcs) >= 4:
                break
        if pcs:
            root_pc = first_low.pitch % 12
            chord_pcs = [root_pc] + [p for p in pcs if p != root_pc][:2]
            for pc in chord_pcs:
                voicing = 55 + ((pc - 7) % 12)  # G3..F#4
                harmony.append(
                    NoteEvent(
                        pitch=voicing,
                        start_beat=bar.start_beat,
                        duration_beat=bar.beats,
                        velocity=64,
                    )
                )

        # Lead: pick a musically continuous melody note per half-bar window
        lead_used: set[tuple[float, int]] = set()
        step = max(1.0, bar.beats / 2.0)
        t = bar.start_beat
        while t < bar.end_beat - 1e-3:
            win = [n for n in bn if t - 1e-3 <= n.start_beat < t + step - 1e-3 and n.pitch >= 60]
            if win:
                def score(cand: NoteEvent) -> float:
                    cont = -abs(cand.pitch - prev_lead_pitch) * 0.45 if prev_lead_pitch is not None else 0.0
                    return cand.pitch * 0.8 + cand.duration_beat * 6.0 + cand.velocity * 0.06 + cont

                chosen = max(win, key=score)
                prev_lead_pitch = chosen.pitch
                lead_used.add((round(chosen.start_beat, 2), chosen.pitch))
                lead.append(
                    NoteEvent(
                        pitch=chosen.pitch,
                        start_beat=t,
                        duration_beat=min(step * 0.96, bar.end_beat - t),
                        velocity=min(118, max(82, chosen.velocity + 10)),
                    )
                )
            t += step

        # Arp: clean, EXCLUSIVE monophonic flow (never duplicates lead or stacks thick chord clusters!)
        # Note: last_arp_t is tracked ACROSS bar boundaries so beats never rush/stutter at bar lines.
        for n in bn:
            if n.pitch < 52:
                continue
            key = (round(n.start_beat, 2), n.pitch)
            if key in lead_used:
                continue
            # Enforce clean rhythmic spacing (at most 1 arp note per ~1/4 beat slot)
            if n.start_beat - last_arp_t < 0.22:
                continue
            last_arp_t = n.start_beat
            arp.append(
                NoteEvent(
                    pitch=n.pitch,
                    start_beat=n.start_beat,
                    duration_beat=min(n.duration_beat, 0.45),
                    velocity=max(42, min(86, int(n.velocity * 0.78))),
                )
            )

    return {"lead": lead, "arp": arp, "harmony": harmony, "bass": bass}


def _energy_curve(bar_idx: int, total_bars: int) -> float:
    """Natural arc: quiet intro -> rising middle -> soaring climax -> gentle resolve."""
    if total_bars <= 2:
        return 0.85
    x = bar_idx / float(max(1, total_bars - 1))
    if x < 0.2:
        return 0.52 + (x / 0.2) * 0.20
    if x < 0.72:
        return 0.72 + ((x - 0.2) / 0.52) * 0.28
    if x < 0.9:
        return 1.0
    return 0.76


def _apply_melodic_technique(
    notes: list[NoteEvent],
    technique: str,
    bars: list[BarSpan],
    octave_shift: int,
    enter_at: float,
    exit_at: float = 1.0,
) -> list[NoteEvent]:
    if not notes:
        return []
    total_bars = len(bars)
    start_bar = int(total_bars * max(0.0, min(0.85, enter_at)))
    end_bar = int(math.ceil(total_bars * max(0.15, min(1.0, exit_at))))
    min_beat = bars[start_bar].start_beat if start_bar < total_bars else 0.0
    max_beat = bars[end_bar - 1].end_beat if 0 < end_bar <= total_bars else float("inf")
    total_beats = bars[-1].end_beat if bars else 1.0
    shift = octave_shift * 12

    out: list[NoteEvent] = []
    filtered = [n for n in notes if min_beat - 1e-3 <= n.start_beat < max_beat - 1e-3]

    if technique in ("legato", "heroic_legato"):
        # Smooth baseline note shaping; fine micro-overlap & phrase CC11 arcs handled by engine/conductor.py
        for i, n in enumerate(filtered):
            next_start = filtered[i + 1].start_beat if i + 1 < len(filtered) else n.start_beat + n.duration_beat
            raw_dur = max(n.duration_beat, min(next_start - n.start_beat, 3.5))
            pos = n.start_beat / max(1.0, total_beats)
            bar_i = min(total_bars - 1, int(pos * total_bars))
            vel = int(min(106, max(48, n.velocity * 0.84 * _energy_curve(bar_i, total_bars) + (6 if technique == "heroic_legato" else 0))))
            out.append(NoteEvent(pitch=max(24, min(108, n.pitch + shift)), start_beat=n.start_beat, duration_beat=round(raw_dur, 4), velocity=vel))
        return out

    if technique in ("pluck_flow", "pizz_or_short", "driving_pulse"):
        for n in filtered:
            bar_i = min(total_bars - 1, int((n.start_beat / max(1.0, total_beats)) * total_bars))
            dur_cap = 0.42 if technique == "pizz_or_short" else (0.55 if technique == "driving_pulse" else 0.85)
            vel = int(min(118, max(48, n.velocity * _energy_curve(bar_i, total_bars))))
            out.append(NoteEvent(pitch=max(24, min(108, n.pitch + shift)), start_beat=n.start_beat, duration_beat=round(min(n.duration_beat, dur_cap), 4), velocity=vel))
        return out

    if technique == "sustain_pad":
        for n in filtered:
            bar_i = min(total_bars - 1, int((n.start_beat / max(1.0, total_beats)) * total_bars))
            vel = int(min(104, max(42, 74 * _energy_curve(bar_i, total_bars))))
            out.append(NoteEvent(pitch=max(36, min(96, n.pitch + shift)), start_beat=n.start_beat, duration_beat=round(max(0.5, n.duration_beat * 0.98), 4), velocity=vel))
        return out

    if technique == "sustain_bass":
        for n in filtered:
            bar_i = min(total_bars - 1, int((n.start_beat / max(1.0, total_beats)) * total_bars))
            vel = int(min(94, max(48, 72 * _energy_curve(bar_i, total_bars))))
            out.append(NoteEvent(pitch=max(33, min(55, n.pitch + shift)), start_beat=n.start_beat, duration_beat=round(n.duration_beat, 4), velocity=vel))
        return out

    if technique in ("root_pluck", "root_eighth"):
        step = 0.5 if technique == "root_eighth" else 1.0
        for n in filtered:
            bar_i = min(total_bars - 1, int((n.start_beat / max(1.0, total_beats)) * total_bars))
            energy = _energy_curve(bar_i, total_bars)
            t = n.start_beat
            end_t = n.start_beat + n.duration_beat
            first = True
            while t < end_t - 0.05:
                vel = int(min(98, max(46, (80 if first else 62) * energy)))
                out.append(NoteEvent(pitch=max(33, min(55, n.pitch + shift)), start_beat=round(t, 4), duration_beat=round(step * 0.80, 4), velocity=vel))
                t += step
                first = False
        return out

    if technique in ("power_chord", "punk_strum"):
        step = 0.5 if technique == "punk_strum" else 1.5
        for n in filtered:
            bar_i = min(total_bars - 1, int((n.start_beat / max(1.0, total_beats)) * total_bars))
            energy = _energy_curve(bar_i, total_bars)
            root = max(45, min(60, (n.pitch % 12) + 48)) + shift
            root = max(43, min(64, root))
            t = n.start_beat
            end_t = n.start_beat + n.duration_beat
            while t < end_t - 0.05:
                dur = min(step * (0.76 if technique == "punk_strum" else 0.92), end_t - t)
                vel = int(min(104, max(50, (82 if technique == "punk_strum" else 74) * energy)))
                intervals = (0, 7, 12) if technique == "punk_strum" else (0, 7)
                for iv in intervals:
                    out.append(NoteEvent(pitch=max(40, min(88, root + iv)), start_beat=round(t, 4), duration_beat=round(dur, 4), velocity=vel))
                t += step
        return out

    # Fallback: preserve original notes shifted
    return [NoteEvent(pitch=max(24, min(108, n.pitch + shift)), start_beat=n.start_beat, duration_beat=n.duration_beat, velocity=n.velocity) for n in filtered]


def _generate_drums(bars: list[BarSpan], technique: str, enter_at: float, exit_at: float = 1.0) -> list[NoteEvent]:
    """Generate variable-meter GM channel 9 drum notes respecting every bar's num/den."""
    out: list[NoteEvent] = []
    total_bars = len(bars)
    start_bar = int(total_bars * max(0.0, min(0.85, enter_at)))
    end_bar = int(math.ceil(total_bars * max(0.15, min(1.0, exit_at))))

    for idx, bar in enumerate(bars):
        if idx < start_bar or idx >= end_bar:
            continue
        e = _energy_curve(idx, total_bars)
        b0 = bar.start_beat
        b_len = bar.beats
        is_compound = bar.den == 8 and bar.num % 3 == 0

        if technique == "orchestral_build":
            # Low tom/timpani roll pulse on bar downbeat (plus mid-bar in 6/8)
            out.append(NoteEvent(pitch=41, start_beat=b0, duration_beat=0.5, velocity=int(88 * e)))
            if is_compound and bar.num >= 6:
                out.append(NoteEvent(pitch=45, start_beat=b0 + b_len * 0.5, duration_beat=0.4, velocity=int(72 * e)))
            if idx % 4 == 0 and e >= 0.85:
                out.append(NoteEvent(pitch=49, start_beat=b0, duration_beat=0.6, velocity=int(84 * e)))

        elif technique in ("trailer_epic", "taiko_epic"):
            out.append(NoteEvent(pitch=36, start_beat=b0, duration_beat=0.4, velocity=int(108 * e)))
            out.append(NoteEvent(pitch=41, start_beat=b0, duration_beat=0.4, velocity=int(98 * e)))
            if b_len >= 2.0:
                out.append(NoteEvent(pitch=43, start_beat=b0 + b_len * 0.5, duration_beat=0.35, velocity=int(90 * e)))
            if idx % 2 == 0 and e >= 0.8:
                out.append(NoteEvent(pitch=49, start_beat=b0, duration_beat=0.5, velocity=int(96 * e)))

        elif technique == "folk_pulse":
            out.append(NoteEvent(pitch=41, start_beat=b0, duration_beat=0.35, velocity=int(82 * e)))
            if b_len >= 2.0:
                out.append(NoteEvent(pitch=45, start_beat=b0 + b_len * 0.5, duration_beat=0.25, velocity=int(64 * e)))
                out.append(NoteEvent(pitch=56, start_beat=b0 + b_len * 0.75, duration_beat=0.2, velocity=int(58 * e)))

        elif technique == "rock_groove":
            step = 0.5 if is_compound else 0.5
            t = 0.0
            i = 0
            while t < b_len - 0.05:
                out.append(NoteEvent(pitch=42, start_beat=round(b0 + t, 4), duration_beat=0.2, velocity=int((76 if i % 3 == 0 else 58) * e)))
                if i == 0:
                    out.append(NoteEvent(pitch=36, start_beat=round(b0 + t, 4), duration_beat=0.25, velocity=int(108 * e)))
                    if idx % 4 == 0 and e >= 0.78:
                        out.append(NoteEvent(pitch=49, start_beat=round(b0 + t, 4), duration_beat=0.4, velocity=int(92 * e)))
                elif is_compound and bar.num >= 6 and i == 3:
                    out.append(NoteEvent(pitch=38, start_beat=round(b0 + t, 4), duration_beat=0.25, velocity=int(98 * e)))
                elif not is_compound and i in (2, 6):
                    out.append(NoteEvent(pitch=38, start_beat=round(b0 + t, 4), duration_beat=0.25, velocity=int(98 * e)))
                elif not is_compound and i == 4:
                    out.append(NoteEvent(pitch=36, start_beat=round(b0 + t, 4), duration_beat=0.25, velocity=int(96 * e)))
                t += step
                i += 1

        elif technique == "punk_fast":
            step = 0.25
            t = 0.0
            i = 0
            while t < b_len - 0.05:
                if i % 2 == 0:
                    out.append(NoteEvent(pitch=46 if e > 0.8 else 42, start_beat=round(b0 + t, 4), duration_beat=0.18, velocity=int(88 * e)))
                if i % 4 == 0:
                    out.append(NoteEvent(pitch=36, start_beat=round(b0 + t, 4), duration_beat=0.2, velocity=int(114 * e)))
                elif i % 4 == 2:
                    out.append(NoteEvent(pitch=38, start_beat=round(b0 + t, 4), duration_beat=0.2, velocity=int(108 * e)))
                t += step
                i += 1

        elif technique == "jazz_swing":
            step = 0.5
            t = 0.0
            i = 0
            while t < b_len - 0.05:
                out.append(NoteEvent(pitch=51, start_beat=round(b0 + t, 4), duration_beat=0.25, velocity=int((76 if i % 3 == 0 else 54) * e)))
                if i == 0:
                    out.append(NoteEvent(pitch=36, start_beat=round(b0 + t, 4), duration_beat=0.2, velocity=int(64 * e)))
                if is_compound and bar.num >= 6 and i == 3:
                    out.append(NoteEvent(pitch=44, start_beat=round(b0 + t, 4), duration_beat=0.15, velocity=int(62 * e)))
                t += step
                i += 1

        else:  # lofi_groove
            out.append(NoteEvent(pitch=36, start_beat=b0, duration_beat=0.25, velocity=int(88 * e)))
            out.append(NoteEvent(pitch=42, start_beat=b0, duration_beat=0.2, velocity=int(56 * e)))
            if b_len >= 1.5:
                out.append(NoteEvent(pitch=38, start_beat=b0 + b_len * 0.5, duration_beat=0.2, velocity=int(72 * e)))
                out.append(NoteEvent(pitch=42, start_beat=b0 + b_len * 0.5, duration_beat=0.2, velocity=int(52 * e)))
            if b_len >= 2.5:
                out.append(NoteEvent(pitch=42, start_beat=b0 + b_len * 0.75, duration_beat=0.18, velocity=int(48 * e)))

    return out


def ensure_original_backup(project: Project, session_dir: Path) -> Project:
    """Persist untouched original MIDI snapshot once so re-orchestration is always reversible."""
    orig_path = session_dir / "original_project.json"
    if orig_path.exists():
        return Project.model_validate_json(orig_path.read_text(encoding="utf-8"))
    orig_path.write_text(project.model_dump_json(indent=2), encoding="utf-8")
    return project.model_copy(deep=True)


SCALE_INTERVALS: dict[str, tuple[int, ...]] = {
    "pentatonic_major": (0, 2, 4, 7, 9),      # 宫商角徵羽 (C D E G A)
    "pentatonic_minor": (0, 3, 5, 7, 10),     # 羽宫商角徵 (A C D E G)
    "chinese_gong": (0, 2, 4, 7, 9),
    "japanese_yo": (0, 2, 5, 7, 9),
}


def _quantize_pitch_to_scale(pitch: int, root_pc: int, intervals: tuple[int, ...]) -> int:
    """Snap a MIDI pitch to the nearest note in the target traditional scale."""
    pc = (pitch - root_pc) % 12
    best_diff = 99
    best_shift = 0
    for iv in intervals:
        diff = iv - pc
        if diff > 6:
            diff -= 12
        elif diff < -6:
            diff += 12
        if abs(diff) < abs(best_diff) or (abs(diff) == abs(best_diff) and diff < best_shift):
            best_diff = diff
            best_shift = diff
    return max(24, min(108, pitch + best_shift))


def _quantize_notes_scale(notes: list[NoteEvent], scale_name: str, key_name: str = "C") -> list[NoteEvent]:
    intervals = SCALE_INTERVALS.get(scale_name)
    if not intervals:
        return notes
    key_map = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
    root_pc = key_map.get(key_name.strip(), 0)
    return [
        NoteEvent(
            pitch=_quantize_pitch_to_scale(n.pitch, root_pc, intervals),
            start_beat=n.start_beat,
            duration_beat=n.duration_beat,
            velocity=n.velocity,
        )
        for n in notes
    ]


def reorchestrate_project(
    source_project: Project,
    ensemble_id: str,
    slot_overrides: dict[str, dict[str, Any]] | None = None,
) -> Project:
    """Apply an ensemble preset (+ optional custom cross-ensemble slot overrides) to source_project."""
    ens = get_ensemble(ensemble_id)
    if ens is None:
        raise ValueError(f"Unknown ensemble '{ensemble_id}'")

    bars = build_bar_grid(source_project)
    roles = extract_role_layers(source_project, bars)

    new_proj = source_project.model_copy(deep=True)
    new_proj.tracks = []
    new_proj.style = ensemble_id

    slots: dict[str, dict[str, Any]] = {k: dict(v) for k, v in ens.get("slots", {}).items()}
    if slot_overrides:
        for role_key, ov in slot_overrides.items():
            if not ov:
                continue
            if ov.get("from_ensemble"):
                other = get_ensemble(str(ov["from_ensemble"]))
                if other and role_key in other.get("slots", {}):
                    slots[role_key] = dict(other["slots"][role_key])
            else:
                base = dict(slots.get(role_key, {}))
                base.update(ov)
                slots[role_key] = base

    for role_key, spec in slots.items():
        if not spec:
            continue
        is_drums = role_key == "drums" or spec.get("type") == "drums"
        trk_type = "drums" if is_drums else str(spec.get("type", "midi"))
        channel = new_proj.next_midi_channel(is_drums=is_drums)
        trk = Track(
            name=str(spec.get("name", role_key.title())),
            type=trk_type,  # type: ignore[arg-type]
            channel=channel,
            program=int(spec.get("program", 0)),
        )
        trk.mixer.volume = float(spec.get("volume", 0.82))
        trk.mixer.pan = float(spec.get("pan", 0.0))
        trk.mixer.reverb = float(spec.get("reverb", 0.25))
        if trk_type == "chip" and spec.get("waveform"):
            trk.chip.waveform = str(spec["waveform"])  # type: ignore[assignment]

        tech = str(spec.get("technique", "legato"))
        enter_at = float(spec.get("enter_at", 0.0))
        exit_at = float(spec.get("exit_at", 1.0))
        oct_shift = int(spec.get("octave_shift", 0))

        base_role = "lead" if role_key.startswith("lead") else ("harmony" if role_key.startswith("harmony") else role_key)
        if is_drums:
            trk.notes = _generate_drums(bars, tech, enter_at, exit_at=exit_at)
        else:
            # Never feed dense raw arp into power_chord / punk_strum (prevents 3000-note distortion mud!)
            if tech in ("power_chord", "punk_strum"):
                src_notes = roles.get("bass", [])
            else:
                src_notes = roles.get(base_role, [])
            trk.notes = _apply_melodic_technique(src_notes, tech, bars, oct_shift, enter_at, exit_at=exit_at)
            scale_q = ens.get("scale_quantize")
            if scale_q and trk.notes:
                trk.notes = _quantize_notes_scale(trk.notes, str(scale_q), key_name=new_proj.key)

        # Conductor / Transition Engine: smooth multi-bar CC11 arcs, true legato, fade-in entries, timpani pickup
        avg_bpb = (sum(b.beats for b in bars) / len(bars)) if bars else float(new_proj.time_sig_num)
        apply_conductor_to_track(
            new_proj,
            trk,
            technique=tech,
            enter_at=enter_at,
            total_bars=len(bars),
            beats_per_bar_avg=avg_bpb,
            is_drums=is_drums,
        )

        new_proj.tracks.append(trk)

    new_proj.ensure_maps()
    return new_proj
