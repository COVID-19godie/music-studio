"""Conductor & Transition Engine — reusable musical phrasing across all ensembles.

Replaces choppy per-note CC11 pumping and hard `enter_at` cutoffs with:
  1. Smooth multi-bar CC11 expression phrase arcs (4-8 bars per swell)
  2. True legato micro-overlap (no mechanical 86%/62% chop)
  3. Graceful 2-bar fade-in entry ramps for late-entering players
  4. Timpani crescendo roll pickups before orchestral percussion entries
  5. Natural harp/guzheng ring and subtle human velocity phrasing
"""
from __future__ import annotations

import math
from typing import Iterable

from engine.project import CCEvent, NoteEvent, Project, Track


def _is_bowed_or_wind(tech: str) -> bool:
    return tech in ("legato", "heroic_legato", "sustain_pad", "sustain_bass")


def apply_conductor_to_track(
    project: Project,
    trk: Track,
    technique: str,
    enter_at: float,
    total_bars: int,
    beats_per_bar_avg: float,
    is_drums: bool = False,
) -> None:
    """In-place musical phrasing pass on a single track produced by orchestrator."""
    if not trk.notes:
        return

    trk.notes.sort(key=lambda n: (n.start_beat, n.pitch))

    if is_drums:
        if technique == "orchestral_build" and enter_at > 0.05:
            _inject_timpani_pickup(trk, beats_per_bar_avg)
        return

    # 1. Harp / Guzheng natural ring (extend notes gently without muddying harmony)
    if technique == "pluck_flow":
        _apply_natural_ring(trk.notes)
        return

    if not _is_bowed_or_wind(technique):
        return

    # 2. True legato micro-overlap on melodic lines (preserve real phrase rests > 1.8 beats)
    if technique in ("legato", "heroic_legato"):
        _apply_true_legato(trk.notes, overlap_beat=0.08)

    # 3. Clear old per-note pumping CCs and replace with smooth multi-bar phrase arcs
    trk.ccs = [c for c in trk.ccs if c.control != 11]
    trk.ccs.extend(
        _build_phrase_cc11_arcs(
            trk.notes,
            beats_per_bar=max(1.5, beats_per_bar_avg),
            fade_in_bars=2.0 if enter_at > 0.05 else 1.0,
            lo=48 if technique in ("legato", "heroic_legato") else 54,
            hi=112 if technique in ("legato", "heroic_legato") else 102,
            phrase_bars=6.0 if total_bars >= 12 else 4.0,
        )
    )
    trk.ccs.sort(key=lambda c: c.beat)


def _apply_true_legato(notes: list[NoteEvent], overlap_beat: float = 0.08) -> None:
    """Connect adjacent melodic notes with gentle micro-overlap; leave intentional rests open."""
    for i, n in enumerate(notes):
        if i + 1 >= len(notes):
            continue
        nxt = notes[i + 1]
        gap = nxt.start_beat - n.start_beat
        if gap <= 0.04:
            continue
        # Only bridge within the same phrase; leave long dramatic rests intact
        if gap <= 2.2:
            if nxt.pitch == n.pitch:
                # Repeated pitch gets a subtle bow change separation
                n.duration_beat = round(max(0.2, gap * 0.92), 4)
            else:
                n.duration_beat = round(min(4.0, gap + overlap_beat), 4)


def _apply_natural_ring(notes: list[NoteEvent]) -> None:
    """Let harp/guzheng arpeggios shimmer naturally instead of abruptly cutting short."""
    for i, n in enumerate(notes):
        n.duration_beat = round(min(2.2, max(n.duration_beat, 0.72)), 4)
        # Gentle musical wave velocity (subtle, preserves Cornfield Chase's crisp pulse)
        wave = math.sin(i * 0.35) * 4.5
        n.velocity = int(max(36, min(112, round(n.velocity + wave))))


def _build_phrase_cc11_arcs(
    notes: list[NoteEvent],
    beats_per_bar: float,
    fade_in_bars: float,
    lo: int,
    hi: int,
    phrase_bars: float,
) -> list[CCEvent]:
    """Generate continuous multi-bar CC11 expression curves (zero per-note pumping!)."""
    if not notes:
        return []
    t_start = notes[0].start_beat
    t_end = max(n.start_beat + n.duration_beat for n in notes)
    span = max(0.5, t_end - t_start)

    step = max(0.25, beats_per_bar / 4.0)  # 4 smooth control points per bar
    fade_in_beats = max(beats_per_bar * fade_in_bars, 2.0)
    fade_out_beats = max(beats_per_bar * 1.5, 2.0)
    phrase_beats = max(beats_per_bar * phrase_bars, 6.0)

    ccs: list[CCEvent] = []
    t = t_start
    while t <= t_end + 1e-4:
        rel = t - t_start
        # Smooth raised-cosine phrase arch (never dips back to silence mid-phrase)
        phase = (rel % phrase_beats) / phrase_beats
        arch = 0.70 + 0.30 * math.sin(math.pi * phase)

        # Graceful entry crescendo and ending decrescendo
        env_in = min(1.0, rel / fade_in_beats) if fade_in_beats > 0 else 1.0
        env_in = env_in * env_in * (3.0 - 2.0 * env_in)  # smoothstep
        env_out = min(1.0, max(0.0, (t_end - t) / fade_out_beats)) if fade_out_beats > 0 else 1.0
        env_out = env_out * env_out * (3.0 - 2.0 * env_out)

        shape = arch * env_in * (0.45 + 0.55 * env_out)
        val = int(max(18, min(116, round(lo + (hi - lo) * shape))))
        ccs.append(CCEvent(control=11, value=val, beat=round(t, 4)))
        t += step
    return ccs


def _inject_timpani_pickup(trk: Track, beats_per_bar: float) -> None:
    """Add a soft crescendo timpani roll right before the first orchestral percussion downbeat."""
    if not trk.notes:
        return
    first_beat = trk.notes[0].start_beat
    roll_len = min(first_beat, max(1.0, beats_per_bar * 0.75))
    if roll_len < 0.5:
        return
    pickup: list[NoteEvent] = []
    steps = 6
    for i in range(steps):
        frac = i / float(steps)
        bt = first_beat - roll_len + frac * roll_len
        vel = int(26 + (62 * (frac ** 1.4)))
        pickup.append(NoteEvent(pitch=41, start_beat=round(bt, 4), duration_beat=0.22, velocity=vel))
    trk.notes = pickup + trk.notes
