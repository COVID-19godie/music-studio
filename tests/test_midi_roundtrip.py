"""DAW round-trip verification test: tempo map, time signatures, CC64 pedal, multi-track GM."""
from __future__ import annotations

from pathlib import Path

from engine.midi_io import export_midi, import_midi
from engine.project import CCEvent, NoteEvent, Project, TempoEvent, TimeSignatureEvent, Track


def test_midi_roundtrip_preserves_tempo_timesig_cc_and_tracks(tmp_path: Path) -> None:
    proj = Project(
        id="rt_test",
        title="Roundtrip Etude",
        ppq=480,
        bpm=120.0,
        tempo_map=[
            TempoEvent(tick=0, bpm=120.0),
            TempoEvent(tick=4 * 480, bpm=92.0),
            TempoEvent(tick=8 * 480, bpm=138.0),
        ],
        time_sig_map=[
            TimeSignatureEvent(tick=0, numerator=4, denominator=4),
            TimeSignatureEvent(tick=4 * 480, numerator=3, denominator=4),
        ],
        tracks=[
            Track(
                name="Piano",
                type="midi",
                channel=0,
                program=0,
                notes=[
                    NoteEvent(pitch=60, start_beat=0.0, duration_beat=1.0, velocity=95),
                    NoteEvent(pitch=64, start_beat=1.0, duration_beat=1.0, velocity=88),
                    NoteEvent(pitch=67, start_beat=2.0, duration_beat=2.0, velocity=100),
                    NoteEvent(pitch=72, start_beat=4.0, duration_beat=3.0, velocity=105),
                ],
                ccs=[
                    CCEvent(control=64, value=127, beat=0.0),
                    CCEvent(control=64, value=0, beat=3.75),
                    CCEvent(control=11, value=96, beat=4.0),
                ],
            ),
            Track(
                name="Erhu",
                type="midi",
                channel=1,
                program=110,  # GM Fiddle / Erhu-like stand-in
                notes=[
                    NoteEvent(pitch=69, start_beat=4.0, duration_beat=1.5, velocity=82),
                    NoteEvent(pitch=71, start_beat=5.5, duration_beat=1.5, velocity=86),
                ],
            ),
            Track(
                name="Drums",
                type="drums",
                channel=9,
                program=0,
                notes=[
                    NoteEvent(pitch=36, start_beat=0.0, duration_beat=0.25, velocity=110),
                    NoteEvent(pitch=38, start_beat=1.0, duration_beat=0.25, velocity=100),
                    NoteEvent(pitch=42, start_beat=2.0, duration_beat=0.25, velocity=80),
                ],
            ),
        ],
    )

    mid_path = tmp_path / "roundtrip.mid"
    export_midi(proj, mid_path)
    reimported = import_midi(mid_path, project_id="rt_back")

    assert reimported.title == "Roundtrip Etude"
    assert len(reimported.tempo_map) == 3
    assert [round(t.bpm, 1) for t in reimported.tempo_map] == [120.0, 92.0, 138.0]
    assert [t.tick for t in reimported.tempo_map] == [0, 4 * 480, 8 * 480]

    assert len(reimported.time_sig_map) == 2
    assert (reimported.time_sig_map[1].numerator, reimported.time_sig_map[1].denominator) == (3, 4)

    assert len(reimported.tracks) == 3
    piano = reimported.get_track("Piano")
    assert piano is not None
    assert piano.program == 0
    assert [n.pitch for n in piano.notes] == [60, 64, 67, 72]
    assert [n.start_beat for n in piano.notes] == [0.0, 1.0, 2.0, 4.0]
    assert [n.duration_beat for n in piano.notes] == [1.0, 1.0, 2.0, 3.0]
    cc64 = [c for c in piano.ccs if c.control == 64]
    assert [(c.beat, c.value) for c in cc64] == [(0.0, 127), (3.75, 0)]
    cc11 = [c for c in piano.ccs if c.control == 11]
    assert [(c.beat, c.value) for c in cc11] == [(4.0, 96)]

    erhu = reimported.get_track("Erhu")
    assert erhu is not None and erhu.program == 110 and len(erhu.notes) == 2

    drums = reimported.get_track("Drums")
    assert drums is not None and drums.type == "drums" and drums.channel == 9
    assert [n.pitch for n in drums.notes] == [36, 38, 42]
