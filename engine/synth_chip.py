"""Pure NumPy 8-bit / chiptune waveform synthesizer (square, pulse25, triangle, sawtooth, noise)."""
from __future__ import annotations

import numpy as np
from scipy.io import wavfile

from engine.project import Project, Track


def _midi_to_hz(pitch: int) -> float:
    return 440.0 * (2.0 ** ((pitch - 69) / 12.0))


def _adsr(n_samples: int, sr: int, attack: float, decay: float, sustain: float, release: float) -> np.ndarray:
    a = max(1, int(attack * sr))
    d = max(1, int(decay * sr))
    r = max(1, int(release * sr))
    env = np.full(n_samples, sustain, dtype=np.float32)
    if n_samples <= a:
        return np.linspace(0.0, 1.0, n_samples, dtype=np.float32)
    env[:a] = np.linspace(0.0, 1.0, a, dtype=np.float32)
    d_end = min(n_samples, a + d)
    env[a:d_end] = np.linspace(1.0, sustain, d_end - a, dtype=np.float32)
    r_start = max(a, n_samples - r)
    env[r_start:] *= np.linspace(1.0, 0.0, n_samples - r_start, dtype=np.float32)
    return env


def render_chip_track(project: Project, track: Track, out_wav: Path, total_sec: float | None = None) -> Path:
    """Render a chiptune track using pure mathematical oscillators + bit-depth quantization."""
    from pathlib import Path  # local import guard for typing

    sr = project.sample_rate
    dur = total_sec if total_sec is not None else (project.beat_to_sec(project.total_beats()) + 1.0)
    n_total = max(1, int(np.ceil(dur * sr)))
    buf = np.zeros(n_total, dtype=np.float32)
    cp = track.chip
    rng = np.random.default_rng(42)

    for note in track.notes:
        t0 = project.beat_to_sec(note.start_beat)
        t1 = project.beat_to_sec(note.start_beat + note.duration_beat)
        s0 = max(0, int(round(t0 * sr)))
        s1 = min(n_total, int(round((t1 + cp.release_sec) * sr)))
        n_len = s1 - s0
        if n_len <= 1:
            continue

        freq = _midi_to_hz(note.pitch)
        t = np.arange(n_len, dtype=np.float64) / sr
        phase = (freq * t) % 1.0

        if cp.waveform == "square":
            sig = np.where(phase < 0.5, 1.0, -1.0)
        elif cp.waveform == "pulse25":
            sig = np.where(phase < 0.25, 1.0, -1.0)
        elif cp.waveform == "triangle":
            sig = 4.0 * np.abs(phase - 0.5) - 1.0
        elif cp.waveform == "sawtooth":
            sig = 2.0 * phase - 1.0
        else:  # noise
            step = max(1, int(sr / max(200.0, freq * 8.0)))
            raw = rng.uniform(-1.0, 1.0, size=(n_len + step - 1) // step)
            sig = np.repeat(raw, step)[:n_len]

        # Subtle bit quantization for authentic retro feel
        levels = float(max(4, (1 << cp.bit_depth) // 2))
        sig = np.round(sig * levels) / levels

        env = _adsr(n_len, sr, cp.attack_sec, cp.decay_sec, cp.sustain_level, cp.release_sec)
        amp = (note.velocity / 127.0) * 0.38
        buf[s0:s1] += (sig.astype(np.float32) * env * amp)

    peak = float(np.max(np.abs(buf)))
    if peak > 0.95:
        buf *= 0.95 / peak
    stereo = np.stack([buf, buf], axis=-1)
    pcm16 = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_wav), sr, pcm16)
    return out_wav
