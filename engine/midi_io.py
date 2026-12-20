"""Lossless SMF Type-1 MIDI export & import (tempo map, time sigs, CC64/CC11/CC7/CC10, GM programs)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import mido

from engine.project import (
    CCEvent,
    NoteEvent,
    Project,
    TempoEvent,
    TimeSignatureEvent,
    Track,
)


def _abs_to_delta(events: list[tuple[int, int, mido.Message]]) -> list[mido.Message]:
    """Sort (abs_tick, priority, msg) and convert to delta-time messages."""
    events.sort(key=lambda x: (x[0], x[1]))
    out: list[mido.Message] = []
    last = 0
    for tick, _prio, msg in events:
        tick = max(last, int(tick))
        msg.time = tick - last
        out.append(msg)
        last = tick
    return out


def _midi_safe_name(text: str) -> str:
    """SMF track_name expects latin-1; replace non-latin-1 characters safely."""
    safe = text.encode("latin-1", errors="ignore").decode("latin-1").strip()
    return safe or "Track"


def export_midi(
    project: Project,
    out_path: Path,
    include_types: set[str] | None = None,
    only_track_id: str | None = None,
) -> Path:
    """Export project (or a subset/single track) to standard SMF Type-1 MIDI."""
    project.ensure_maps()
    mid = mido.MidiFile(type=1, ticks_per_beat=project.ppq)

    # Track 0: conductor track (title, tempo map, time signatures)
    meta_events: list[tuple[int, int, mido.Message]] = [
        (0, 0, mido.MetaMessage("track_name", name=_midi_safe_name(project.title), time=0))
    ]
    for te in project.tempo_map:
        meta_events.append(
            (te.tick, 1, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(te.bpm), time=0))
        )
    for tse in project.time_sig_map:
        meta_events.append(
            (
                tse.tick,
                2,
                mido.MetaMessage(
                    "time_signature",
                    numerator=tse.numerator,
                    denominator=tse.denominator,
                    time=0,
                ),
            )
        )
    meta_track = mido.MidiTrack(_abs_to_delta(meta_events))
    meta_track.append(mido.MetaMessage("end_of_track", time=0))
    mid.tracks.append(meta_track)

    # Musical tracks
    for trk in project.tracks:
        if only_track_id is not None and trk.id != only_track_id:
            continue
        if include_types is not None and trk.type not in include_types:
            continue

        ch = 9 if trk.type == "drums" else trk.channel
        evs: list[tuple[int, int, mido.Message]] = [
            (0, 0, mido.MetaMessage("track_name", name=_midi_safe_name(trk.name), time=0)),
        ]
        # Store channel & program (for GM instruments and drum kit)
        evs.append(
            (0, 1, mido.Message("program_change", channel=ch, program=trk.program, time=0))
        )
        # Initial pan & volume if not explicitly overridden at tick 0
        has_cc7_0 = any(c.control == 7 and round(c.beat * project.ppq) == 0 for c in trk.ccs)
        has_cc10_0 = any(c.control == 10 and round(c.beat * project.ppq) == 0 for c in trk.ccs)
        if not has_cc7_0:
            vol_val = int(max(0, min(127, round(trk.mixer.volume * 100))))
            evs.append((0, 2, mido.Message("control_change", channel=ch, control=7, value=vol_val, time=0)))
        if not has_cc10_0:
            pan_val = int(max(0, min(127, round((trk.mixer.pan + 1.0) * 63.5))))
            evs.append((0, 2, mido.Message("control_change", channel=ch, control=10, value=pan_val, time=0)))

        for cc in trk.ccs:
            t = int(round(cc.beat * project.ppq))
            evs.append(
                (t, 3, mido.Message("control_change", channel=ch, control=cc.control, value=cc.value, time=0))
            )

        for n in trk.notes:
            t_on = int(round(n.start_beat * project.ppq))
            t_off = max(t_on + 1, int(round((n.start_beat + n.duration_beat) * project.ppq)))
            # note_off priority 4 before note_on priority 5 at same tick to prevent stuck overlapping notes
            evs.append((t_on, 5, mido.Message("note_on", channel=ch, note=n.pitch, velocity=n.velocity, time=0)))
            evs.append((t_off, 4, mido.Message("note_off", channel=ch, note=n.pitch, velocity=0, time=0)))

        midi_trk = mido.MidiTrack(_abs_to_delta(evs))
        midi_trk.append(mido.MetaMessage("end_of_track", time=0))
        mid.tracks.append(midi_trk)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_path))
    return out_path


def import_midi(midi_path: Path, project_id: str, title: str | None = None) -> Project:
    """Import a standard MIDI file into a Project, preserving tempo/time_sig/CC/tracks."""
    mid = mido.MidiFile(str(midi_path))
    ppq = mid.ticks_per_beat or 480

    tempo_map: list[TempoEvent] = []
    time_sig_map: list[TimeSignatureEvent] = []
    tracks: list[Track] = []
    proj_title = title or midi_path.stem

    for idx, mtrk in enumerate(mid.tracks):
        abs_tick = 0
        trk_name = mtrk.name or f"Track {idx}"
        program = 0
        channels_seen: set[int] = set()
        notes: list[NoteEvent] = []
        ccs: list[CCEvent] = []
        open_notes: dict[tuple[int, int], list[tuple[int, int]]] = {}

        for msg in mtrk:
            abs_tick += msg.time
            if msg.type == "track_name":
                if idx == 0 and title is None and msg.name:
                    proj_title = msg.name
                elif msg.name:
                    trk_name = msg.name
            elif msg.type == "set_tempo":
                bpm = round(float(mido.tempo2bpm(msg.tempo)), 4)
                tempo_map.append(TempoEvent(tick=abs_tick, bpm=bpm))
            elif msg.type == "time_signature":
                time_sig_map.append(
                    TimeSignatureEvent(
                        tick=abs_tick,
                        numerator=int(msg.numerator),
                        denominator=int(msg.denominator),
                    )
                )
            elif msg.type == "program_change":
                program = int(msg.program)
                channels_seen.add(int(msg.channel))
            elif msg.type == "control_change":
                channels_seen.add(int(msg.channel))
                ccs.append(
                    CCEvent(
                        control=int(msg.control),
                        value=int(msg.value),
                        beat=round(abs_tick / ppq, 6),
                    )
                )
            elif msg.type == "note_on" and msg.velocity > 0:
                ch = int(msg.channel)
                channels_seen.add(ch)
                open_notes.setdefault((ch, int(msg.note)), []).append((abs_tick, int(msg.velocity)))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                ch = int(msg.channel)
                key = (ch, int(msg.note))
                if open_notes.get(key):
                    t_on, vel = open_notes[key].pop(0)
                    dur_ticks = max(1, abs_tick - t_on)
                    notes.append(
                        NoteEvent(
                            pitch=int(msg.note),
                            start_beat=round(t_on / ppq, 6),
                            duration_beat=round(dur_ticks / ppq, 6),
                            velocity=vel,
                        )
                    )

        # Skip pure conductor track (no notes and no CCs)
        if not notes and not ccs:
            continue

        ch_main = sorted(channels_seen)[0] if channels_seen else 0
        is_drums = ch_main == 9
        notes.sort(key=lambda n: (n.start_beat, n.pitch))
        ccs.sort(key=lambda c: (c.beat, c.control))
        tracks.append(
            Track(
                name=trk_name,
                type="drums" if is_drums else "midi",
                channel=ch_main,
                program=program,
                notes=notes,
                ccs=ccs,
            )
        )

    proj = Project(
        id=project_id,
        title=proj_title,
        ppq=ppq,
        tempo_map=tempo_map,
        time_sig_map=time_sig_map,
        tracks=tracks,
    )
    proj.ensure_maps()
    return proj
