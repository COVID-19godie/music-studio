"""Pure mathematical DSP vocal synthesizer (ZERO neural networks).

Modes:
1. `formant` (default, zero external dependencies):
   Fourier additive harmonic glottal source + vibrato/portamento pitch curve
   + shaped breathiness noise + parallel/cascade biquad formant filters (F1-F4)
   modeling human vocal tract resonances for vowels (a, e, i, o, u, m, la).
2. `world` (optional, requires `pyworld` + reference_wav):
   Classic WORLD vocoder (DIO/Harvest F0, CheapTrick spectral envelope, D4C aperiodicity)
   resynthesizing a recorded vowel/vocal sample across the MIDI melody.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

from engine.project import Project, Track

# Classic vowel formant table: [(freq_hz, bandwidth_hz, gain), ...] for F1, F2, F3, F4
FORMANTS: dict[str, list[tuple[float, float, float]]] = {
    "a": [(730, 80, 1.00), (1090, 95, 0.72), (2440, 140, 0.34), (3400, 180, 0.16)],
    "e": [(530, 70, 1.00), (1840, 100, 0.68), (2480, 130, 0.32), (3500, 180, 0.15)],
    "i": [(290, 55, 1.00), (2290, 100, 0.62), (3010, 135, 0.30), (3550, 180, 0.14)],
    "o": [(570, 75, 1.00), (840, 85, 0.68), (2410, 135, 0.25), (3350, 180, 0.12)],
    "u": [(320, 60, 1.00), (870, 85, 0.58), (2240, 130, 0.20), (3300, 180, 0.10)],
    "m": [(260, 65, 1.00), (1100, 120, 0.22), (2250, 170, 0.08), (3200, 220, 0.04)],
    "la": [(710, 80, 1.00), (1180, 95, 0.68), (2480, 140, 0.30), (3420, 180, 0.14)],
}


def _midi_to_hz(pitch: float) -> float:
    return 440.0 * (2.0 ** ((pitch - 69.0) / 12.0))


def _resonator_sos(freq_hz: float, bw_hz: float, sr: int) -> np.ndarray:
    """2nd-order bandpass resonator (formant filter) in second-order-sections form."""
    f = float(np.clip(freq_hz, 80.0, sr * 0.45))
    bw = float(np.clip(bw_hz, 25.0, sr * 0.2))
    r = np.exp(-np.pi * bw / sr)
    theta = 2.0 * np.pi * f / sr
    # Normalize peak gain to ~1
    b0 = (1.0 - r) * np.sqrt(1.0 - 2.0 * r * np.cos(2.0 * theta) + r * r)
    b0 = float(np.clip(b0, 1e-4, 1.0))
    return np.array([[b0, 0.0, 0.0, 1.0, -2.0 * r * np.cos(theta), r * r]], dtype=np.float64)


def _fourier_glottal_source(f0_hz: np.ndarray, sr: int, max_harmonics: int = 28) -> np.ndarray:
    """Band-limited Fourier additive harmonic synthesis with natural glottal spectral tilt."""
    phase = np.cumsum(2.0 * np.pi * f0_hz / sr)
    out = np.zeros_like(f0_hz, dtype=np.float64)
    nyq = sr * 0.45
    for k in range(1, max_harmonics + 1):
        # Amplitude roll-off (~1 / k^1.18) gives a warm human-like glottal buzz without harshness
        amp = 1.0 / (k ** 1.18)
        mask = (f0_hz * k) < nyq
        if not np.any(mask):
            break
        out += mask * amp * np.sin(k * phase)
    # Soft saturation for slight chest warmth
    return np.tanh(out * 0.85)


def _synth_formant_segment(
    n_len: int,
    f0_curve: np.ndarray,
    vowel: str,
    sr: int,
    breathiness: float,
    formant_shift: float,
    rng: np.random.Generator,
) -> np.ndarray:
    src = _fourier_glottal_source(f0_curve, sr)

    # Add shaped aspiration / breathiness noise
    if breathiness > 0.0:
        noise = rng.standard_normal(n_len)
        sos_bp = butter(2, [900.0, min(5500.0, sr * 0.42)], btype="bandpass", fs=sr, output="sos")
        breath = sosfilt(sos_bp, noise)
        src = src + breathiness * 0.45 * breath

    formants = FORMANTS.get(vowel.lower(), FORMANTS["a"])
    # Subtle consonant-like onset for "la"
    if vowel.lower() == "la" and n_len > int(0.05 * sr):
        l_len = int(0.045 * sr)
        l_env = np.linspace(0.25, 1.0, l_len)
        src[:l_len] *= l_env

    y = np.zeros(n_len, dtype=np.float64)
    for f_hz, bw_hz, gain in formants:
        sos = _resonator_sos(f_hz * formant_shift, bw_hz, sr)
        y += gain * sosfilt(sos, src)

    # Gentle warm lowpass to remove digital edge
    sos_lp = butter(2, min(6800.0, sr * 0.42), btype="lowpass", fs=sr, output="sos")
    y = sosfilt(sos_lp, y)
    return y


def _render_world_if_available(
    project: Project,
    track: Track,
    out_wav: Path,
    total_sec: float,
) -> Path | None:
    """Optional WORLD vocoder resynthesis when pyworld + reference_wav are available."""
    vp = track.vocal
    if vp.mode != "world" or not vp.reference_wav:
        return None
    ref = Path(vp.reference_wav)
    if not ref.exists():
        return None
    try:
        import pyworld as pw
    except ImportError:
        return None

    sr_ref, data = wavfile.read(str(ref))
    if data.ndim > 1:
        data = data.mean(axis=1)
    x = data.astype(np.float64)
    if np.max(np.abs(x)) > 1.0:
        x = x / 32768.0

    f0, t = pw.dio(x, sr_ref)
    f0 = pw.stonemask(x, f0, t, sr_ref)
    sp = pw.cheaptrick(x, f0, t, sr_ref)
    ap = pw.d4c(x, f0, t, sr_ref)

    # Pick representative steady voiced frame for timbre/formants
    voiced = np.where(f0 > 60.0)[0]
    if len(voiced) == 0:
        return None
    mid = voiced[len(voiced) // 2]
    sp_base = sp[mid]
    ap_base = ap[mid]

    frame_period = 5.0
    n_frames = max(10, int(np.ceil((total_sec * 1000.0) / frame_period)))
    f0_out = np.zeros(n_frames, dtype=np.float64)
    sp_out = np.tile(sp_base, (n_frames, 1))
    ap_out = np.tile(ap_base, (n_frames, 1))

    for note in track.notes:
        s0 = max(0, int(round(project.beat_to_sec(note.start_beat) * 1000.0 / frame_period)))
        s1 = min(n_frames, int(round(project.beat_to_sec(note.start_beat + note.duration_beat) * 1000.0 / frame_period)))
        if s1 <= s0:
            continue
        t_local = np.arange(s1 - s0) * (frame_period / 1000.0)
        vib_env = np.clip((t_local - vp.vibrato_delay_sec) / 0.18, 0.0, 1.0)
        vib_cents = vp.vibrato_depth_cents * vib_env * np.sin(2.0 * np.pi * vp.vibrato_rate_hz * t_local)
        f0_out[s0:s1] = _midi_to_hz(note.pitch) * (2.0 ** (vib_cents / 1200.0))

    y = pw.synthesize(f0_out, sp_out, ap_out, sr_ref, frame_period=frame_period)
    peak = float(np.max(np.abs(y)))
    if peak > 1e-6:
        y = y * (0.78 / peak)
    stereo = np.stack([y, y], axis=-1)
    pcm16 = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_wav), sr_ref, pcm16)
    return out_wav


def render_vocal_dsp_track(
    project: Project,
    track: Track,
    out_wav: Path,
    total_sec: float | None = None,
) -> Path:
    """Render a vocal_dsp track using pure mathematical DSP (zero neural networks)."""
    sr = project.sample_rate
    dur = total_sec if total_sec is not None else (project.beat_to_sec(project.total_beats()) + 1.0)

    world_out = _render_world_if_available(project, track, out_wav, dur)
    if world_out is not None:
        return world_out

    n_total = max(1, int(np.ceil(dur * sr)))
    buf = np.zeros(n_total, dtype=np.float64)
    vp = track.vocal
    rng = np.random.default_rng(7)

    notes = sorted(track.notes, key=lambda n: n.start_beat)
    prev_pitch: float | None = None
    prev_end_sec: float = -10.0

    for note in notes:
        t0 = project.beat_to_sec(note.start_beat)
        t1 = project.beat_to_sec(note.start_beat + note.duration_beat)
        release_sec = 0.08
        s0 = max(0, int(round(t0 * sr)))
        s1 = min(n_total, int(round((t1 + release_sec) * sr)))
        n_len = s1 - s0
        if n_len <= 16:
            continue

        t_local = np.arange(n_len, dtype=np.float64) / sr
        pitch_curve = np.full(n_len, float(note.pitch), dtype=np.float64)

        # Smooth portamento glide when legato-connected to the previous note
        if prev_pitch is not None and (t0 - prev_end_sec) < 0.08 and vp.portamento_sec > 0.0:
            p_len = min(n_len, max(1, int(vp.portamento_sec * sr)))
            pitch_curve[:p_len] = np.linspace(prev_pitch, float(note.pitch), p_len)

        # Delayed human-like vibrato
        vib_env = np.clip((t_local - vp.vibrato_delay_sec) / 0.18, 0.0, 1.0)
        vib_cents = vp.vibrato_depth_cents * vib_env * np.sin(2.0 * np.pi * vp.vibrato_rate_hz * t_local)
        f0_curve = 440.0 * (2.0 ** (((pitch_curve - 69.0) + vib_cents / 100.0) / 12.0))

        vowel = note.vowel or vp.default_vowel or "a"
        seg = _synth_formant_segment(
            n_len=n_len,
            f0_curve=f0_curve,
            vowel=vowel,
            sr=sr,
            breathiness=vp.breathiness,
            formant_shift=vp.formant_shift,
            rng=rng,
        )

        # Soft attack / sustain / release envelope
        a_len = min(n_len // 2, max(1, int(0.035 * sr)))
        r_len = min(n_len // 2, max(1, int(0.085 * sr)))
        env = np.ones(n_len, dtype=np.float64)
        env[:a_len] = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, a_len)))
        env[-r_len:] = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, r_len)))

        # Normalize per-segment energy so vowels stay balanced
        seg_rms = float(np.sqrt(np.mean(seg * seg)) + 1e-8)
        seg = seg / max(seg_rms, 0.15) * 0.24
        vel_scale = (note.velocity / 127.0) ** 1.15
        buf[s0:s1] += seg * env * vel_scale

        prev_pitch = float(note.pitch)
        prev_end_sec = t1

    peak = float(np.max(np.abs(buf)))
    if peak > 0.90:
        buf *= 0.90 / peak

    stereo = np.stack([buf, buf], axis=-1)
    pcm16 = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_wav), sr, pcm16)
    return out_wav
