"""Project data model (source of truth for project.json)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field

TrackType = Literal["midi", "drums", "chip", "vocal_dsp"]
ChipWave = Literal["square", "triangle", "sawtooth", "pulse25", "noise"]
VocalMode = Literal["formant", "world"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uid(prefix: str = "id") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


class TempoEvent(BaseModel):
    tick: int = Field(ge=0, description="Tick position from start")
    bpm: float = Field(gt=10.0, le=400.0)


class TimeSignatureEvent(BaseModel):
    tick: int = Field(ge=0)
    numerator: int = Field(ge=1, le=32, default=4)
    denominator: int = Field(ge=1, le=32, default=4)


class NoteEvent(BaseModel):
    id: str = Field(default_factory=lambda: _uid("n"))
    pitch: int = Field(ge=0, le=127)
    start_beat: float = Field(ge=0.0)
    duration_beat: float = Field(gt=0.0)
    velocity: int = Field(ge=1, le=127, default=90)
    vowel: str | None = Field(
        default=None,
        description="Optional vowel/syllable for vocal_dsp tracks (a, e, i, o, u, m, la)",
    )


class CCEvent(BaseModel):
    id: str = Field(default_factory=lambda: _uid("cc"))
    control: int = Field(ge=0, le=127, description="64=sustain, 7=volume, 10=pan, 11=expression")
    value: int = Field(ge=0, le=127)
    beat: float = Field(ge=0.0)


class VocalParams(BaseModel):
    mode: VocalMode = "formant"
    default_vowel: str = "a"
    vibrato_rate_hz: float = Field(default=5.4, ge=0.0, le=12.0)
    vibrato_depth_cents: float = Field(default=22.0, ge=0.0, le=150.0)
    vibrato_delay_sec: float = Field(default=0.14, ge=0.0, le=2.0)
    breathiness: float = Field(default=0.09, ge=0.0, le=0.6)
    formant_shift: float = Field(default=1.0, ge=0.65, le=1.55)
    portamento_sec: float = Field(default=0.045, ge=0.0, le=0.35)
    reference_wav: str | None = None


class ChipParams(BaseModel):
    waveform: ChipWave = "pulse25"
    attack_sec: float = Field(default=0.005, ge=0.0, le=0.5)
    decay_sec: float = Field(default=0.06, ge=0.0, le=1.0)
    sustain_level: float = Field(default=0.65, ge=0.0, le=1.0)
    release_sec: float = Field(default=0.04, ge=0.0, le=1.0)
    bit_depth: int = Field(default=8, ge=4, le=16)


class MixerSettings(BaseModel):
    volume: float = Field(default=0.85, ge=0.0, le=2.0)
    pan: float = Field(default=0.0, ge=-1.0, le=1.0)  # -1 left, 0 center, +1 right
    mute: bool = False
    solo: bool = False
    reverb: float = Field(default=0.18, ge=0.0, le=1.0)


class Track(BaseModel):
    id: str = Field(default_factory=lambda: _uid("trk"))
    name: str
    type: TrackType = "midi"
    channel: int = Field(default=0, ge=0, le=15)
    program: int = Field(default=0, ge=0, le=127, description="General MIDI program number")
    notes: list[NoteEvent] = Field(default_factory=list)
    ccs: list[CCEvent] = Field(default_factory=list)
    mixer: MixerSettings = Field(default_factory=MixerSettings)
    vocal: VocalParams = Field(default_factory=VocalParams)
    chip: ChipParams = Field(default_factory=ChipParams)


class Project(BaseModel):
    id: str
    title: str = "Untitled"
    style: str = "pop_piano"
    key: str = "C"
    scale: str = "major"
    ppq: int = Field(default=480, ge=96, le=960)
    bpm: float = Field(default=120.0, gt=10.0, le=400.0)
    time_sig_num: int = Field(default=4, ge=1, le=32)
    time_sig_den: int = Field(default=4, ge=1, le=32)
    tempo_map: list[TempoEvent] = Field(default_factory=list)
    time_sig_map: list[TimeSignatureEvent] = Field(default_factory=list)
    tracks: list[Track] = Field(default_factory=list)
    master_gain: float = Field(default=0.95, ge=0.05, le=2.0)
    sample_rate: int = 44100
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)

    def ensure_maps(self) -> None:
        if not self.tempo_map:
            self.tempo_map = [TempoEvent(tick=0, bpm=self.bpm)]
        else:
            self.tempo_map = sorted(self.tempo_map, key=lambda e: e.tick)
            if self.tempo_map[0].tick != 0:
                self.tempo_map.insert(0, TempoEvent(tick=0, bpm=self.bpm))
            self.bpm = self.tempo_map[0].bpm

        if not self.time_sig_map:
            self.time_sig_map = [
                TimeSignatureEvent(
                    tick=0, numerator=self.time_sig_num, denominator=self.time_sig_den
                )
            ]
        else:
            self.time_sig_map = sorted(self.time_sig_map, key=lambda e: e.tick)
            if self.time_sig_map[0].tick != 0:
                self.time_sig_map.insert(
                    0,
                    TimeSignatureEvent(
                        tick=0,
                        numerator=self.time_sig_num,
                        denominator=self.time_sig_den,
                    ),
                )
            self.time_sig_num = self.time_sig_map[0].numerator
            self.time_sig_den = self.time_sig_map[0].denominator

    def touch(self) -> None:
        self.updated_at = _now_iso()

    def get_track(self, track_id_or_name: str) -> Track | None:
        for trk in self.tracks:
            if trk.id == track_id_or_name or trk.name.lower() == track_id_or_name.lower():
                return trk
        return None

    def total_beats(self) -> float:
        end = 4.0
        for trk in self.tracks:
            for n in trk.notes:
                end = max(end, n.start_beat + n.duration_beat)
            for cc in trk.ccs:
                end = max(end, cc.beat)
        return end

    def tick_to_sec(self, target_tick: int) -> float:
        """Exact conversion from MIDI tick to seconds using tempo_map."""
        self.ensure_maps()
        sec = 0.0
        cur_tick = 0
        cur_bpm = self.tempo_map[0].bpm
        for ev in self.tempo_map[1:]:
            if ev.tick >= target_tick:
                break
            dt = ev.tick - cur_tick
            sec += (dt / self.ppq) * (60.0 / cur_bpm)
            cur_tick = ev.tick
            cur_bpm = ev.bpm
        dt = max(0, target_tick - cur_tick)
        sec += (dt / self.ppq) * (60.0 / cur_bpm)
        return sec

    def beat_to_sec(self, beat: float) -> float:
        return self.tick_to_sec(int(round(beat * self.ppq)))

    def next_midi_channel(self, is_drums: bool = False) -> int:
        if is_drums:
            return 9
        used = {t.channel for t in self.tracks if t.channel != 9}
        for ch in range(16):
            if ch != 9 and ch not in used:
                return ch
        return 0
