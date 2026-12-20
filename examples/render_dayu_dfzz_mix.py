"""Studio-polished 《大鱼》 full mix with 东方栀子 Era `soft`:
1. Chest resonance body EQ (+2.8 dB @ 250 Hz), silky de-harsh (-2.0 dB @ 3.2 kHz),
   air shimmer (+1.8 dB @ 8 kHz), gentle compression.
2. Clean pre-delayed stereo reverb (25ms pre-delay keeps consonants razor-sharp
   while the 1.15s bloom fills the space warmly) + subtle 280ms echo.
3. Real MuseScore_General.sf2 Grand Piano + low Cello pad accompaniment in the exact
   harmonic key of 《大鱼》 with dynamic ducking so mix balance genuinely shines!
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.dsp_chain import (
    _apply_compressor,
    _apply_peaking_cut,
    apply_dynamic_ducking,
    compute_lead_envelope,
    master_normalize,
    process_track_dsp,
)
from engine.project import NoteEvent, Project, Track
from engine.synth_sf2 import render_sf2_track
from engine.visualize import render_spectrum_png

SR = 44100


def apply_cinema_vocal_chain(mono: np.ndarray, sr: int) -> np.ndarray:
    """Warm chest resonance + silky highs + pre-delayed lush-but-clean stereo space."""
    # High-pass rumble only (75 Hz, keeps full chest warmth!)
    x = sosfilt(butter(2, 75.0, btype="highpass", fs=sr, output="sos"), mono).astype(np.float32)
    stereo = np.stack([x, x], axis=-1)

    # Chest resonance (+2.8 dB @ 250 Hz)
    stereo = _apply_peaking_cut(stereo, sr, 250.0, +2.8, q=0.85)
    # Remove any slight thin/nasal bite (-2.0 dB @ 3.2 kHz)
    stereo = _apply_peaking_cut(stereo, sr, 3200.0, -2.0, q=1.4)
    # Gentle silk air (+1.8 dB @ 7.5 kHz)
    stereo = _apply_peaking_cut(stereo, sr, 7500.0, +1.8, q=0.7)
    # Smooth optical-like compression
    stereo = _apply_compressor(stereo, sr, threshold=0.28, ratio=2.4)

    # Pre-delayed stereo plate/hall reverb (26ms pre-delay preserves crisp diction!)
    pre_s = int(0.026 * sr)
    ir_len = int(1.15 * sr)
    t = np.arange(ir_len, dtype=np.float32) / sr
    env = np.exp(-3.6 * t).astype(np.float32)
    rng = np.random.default_rng(42)
    ir_l = rng.standard_normal(ir_len).astype(np.float32) * env
    ir_r = rng.standard_normal(ir_len).astype(np.float32) * env
    sos_lp = butter(2, 4600.0, btype="lowpass", fs=sr, output="sos")
    sos_hp = butter(2, 220.0, btype="highpass", fs=sr, output="sos")
    ir_l = sosfilt(sos_lp, sosfilt(sos_hp, ir_l))
    ir_r = sosfilt(sos_lp, sosfilt(sos_hp, ir_r))
    ir_l /= float(np.sqrt(np.sum(ir_l * ir_l)) + 1e-8)
    ir_r /= float(np.sqrt(np.sum(ir_r * ir_r)) + 1e-8)

    dry = stereo[:, 0]
    tail_pad = int(1.8 * sr)
    n_out = len(dry) + tail_pad
    n_fft = 1 << int(np.ceil(np.log2(len(dry) + ir_len + pre_s)))
    X = np.fft.rfft(dry, n_fft)
    wet_l = np.fft.irfft(X * np.fft.rfft(ir_l, n_fft), n_fft)[: n_out - pre_s].astype(np.float32)
    wet_r = np.fft.irfft(X * np.fft.rfft(ir_r, n_fft), n_fft)[: n_out - pre_s].astype(np.float32)
    wet = np.zeros((n_out, 2), dtype=np.float32)
    wet[pre_s : pre_s + len(wet_l), 0] = wet_l
    wet[pre_s : pre_s + len(wet_r), 1] = wet_r

    # Subtle ping-pong delay throw (280ms L, 420ms R)
    d_l = int(0.28 * sr)
    d_r = int(0.42 * sr)
    echo = np.zeros((n_out, 2), dtype=np.float32)
    echo[d_l : d_l + len(dry), 0] += dry * 0.11
    echo[d_r : d_r + len(dry), 1] += dry * 0.08
    echo[:, 0] = sosfilt(butter(2, 3200.0, btype="lowpass", fs=sr, output="sos"), echo[:, 0])
    echo[:, 1] = sosfilt(butter(2, 3200.0, btype="lowpass", fs=sr, output="sos"), echo[:, 1])

    out = np.pad(stereo, ((0, tail_pad), (0, 0))) * 0.86 + wet * 0.28 + echo
    return out.astype(np.float32)


def main() -> None:
    out_dir = ROOT / "sessions" / "dayu_ab"
    v_path = out_dir / "dfzz_soft_dry.wav"
    sr, v_raw = wavfile.read(str(v_path))
    v_mono = (v_raw.mean(axis=1) if v_raw.ndim > 1 else v_raw).astype(np.float32) / 32768.0
    vocal_stereo = apply_cinema_vocal_chain(v_mono, sr)
    total_len = len(vocal_stereo)

    # Lush sparse Grand Piano + warm low Cello ballad bed matching 《大鱼》 (F#m -> D -> E -> C#m/F#m)
    piano_notes = [
        # 0.0s - 2.65s: F#m arpeggio (海浪无声将)
        NoteEvent(pitch=42, start_beat=0.0, duration_beat=3.5, velocity=56),
        NoteEvent(pitch=49, start_beat=0.5, duration_beat=3.0, velocity=48),
        NoteEvent(pitch=54, start_beat=1.0, duration_beat=2.5, velocity=52),
        NoteEvent(pitch=57, start_beat=1.5, duration_beat=2.0, velocity=46),
        NoteEvent(pitch=61, start_beat=2.2, duration_beat=1.4, velocity=50),
        # 2.65s - 5.13s: Dmaj7 / Bm swell (夜幕深深)
        NoteEvent(pitch=38, start_beat=3.2, duration_beat=3.0, velocity=54),
        NoteEvent(pitch=45, start_beat=3.7, duration_beat=2.6, velocity=46),
        NoteEvent(pitch=50, start_beat=4.2, duration_beat=2.2, velocity=50),
        NoteEvent(pitch=54, start_beat=4.7, duration_beat=1.8, velocity=48),
        NoteEvent(pitch=61, start_beat=5.2, duration_beat=1.5, velocity=44),
        # 5.45s - 9.2s: E -> F#m tender resolution (淹没——)
        NoteEvent(pitch=40, start_beat=6.6, duration_beat=2.6, velocity=54),
        NoteEvent(pitch=47, start_beat=7.1, duration_beat=2.2, velocity=48),
        NoteEvent(pitch=52, start_beat=7.6, duration_beat=2.0, velocity=50),
        NoteEvent(pitch=59, start_beat=8.1, duration_beat=1.8, velocity=46),
        NoteEvent(pitch=42, start_beat=9.0, duration_beat=3.5, velocity=50),
        NoteEvent(pitch=54, start_beat=9.4, duration_beat=3.2, velocity=44),
        NoteEvent(pitch=61, start_beat=9.9, duration_beat=2.8, velocity=42),
    ]
    cello_notes = [
        NoteEvent(pitch=42, start_beat=0.0, duration_beat=3.3, velocity=54),
        NoteEvent(pitch=38, start_beat=3.2, duration_beat=3.3, velocity=52),
        NoteEvent(pitch=40, start_beat=6.6, duration_beat=2.5, velocity=50),
        NoteEvent(pitch=42, start_beat=9.0, duration_beat=3.5, velocity=48),
    ]
    proj = Project(
        id="dayu_mix",
        title="Da Yu (东方栀子 Era soft + Studio Mix)",
        style="ambient_score",
        key="F#",
        scale="minor",
        bpm=74.0,
        tracks=[
            Track(name="Piano", type="midi", channel=0, program=0, notes=piano_notes),
            Track(name="Cello", type="midi", channel=1, program=42, notes=cello_notes),
        ],
    )
    piano_wav = out_dir / "_dayu_piano.wav"
    cello_wav = out_dir / "_dayu_cello.wav"
    render_sf2_track(proj, proj.tracks[0], piano_wav, sample_rate=sr)
    render_sf2_track(proj, proj.tracks[1], cello_wav, sample_rate=sr)

    def load_pad(p: Path) -> np.ndarray:
        _, raw = wavfile.read(str(p))
        arr = raw.astype(np.float32) / 32768.0
        if arr.ndim == 1:
            arr = np.stack([arr, arr], axis=-1)
        arr = arr[:total_len]
        if len(arr) < total_len:
            arr = np.pad(arr, ((0, total_len - len(arr)), (0, 0)))
        return arr

    piano_arr = process_track_dsp(load_pad(piano_wav), sr, "accompaniment")
    cello_arr = process_track_dsp(load_pad(cello_wav), sr, "bass")

    # Normalize each bed to warm balanced RMS beneath vocal
    def scale_rms(a: np.ndarray, target: float) -> np.ndarray:
        r = float(np.sqrt(np.mean(a * a)) + 1e-8)
        return a * min(12.0, target / r)

    piano_arr = scale_rms(piano_arr, 0.068)
    cello_arr = scale_rms(cello_arr, 0.052)

    # Dynamic sidechain ducking so piano & cello breathe gracefully under vocal!
    env = compute_lead_envelope([vocal_stereo], total_len, sr)
    piano_ducked = apply_dynamic_ducking(piano_arr, env, "accompaniment")
    cello_ducked = apply_dynamic_ducking(cello_arr, env, "pad")

    # Slight stereo widening for piano
    piano_ducked[:, 0] *= 1.08
    piano_ducked[:, 1] *= 0.92

    mix = vocal_stereo * 1.0 + piano_ducked + cello_ducked
    # Gentle fade-out at end
    fade_len = min(total_len, int(0.9 * sr))
    mix[-fade_len:] *= np.linspace(1.0, 0.0, fade_len, dtype=np.float32)[:, None]
    mix = master_normalize(mix, target_rms=0.145, max_peak=0.88)

    out_wav = out_dir / "dfzz_soft_fullmix.wav"
    wavfile.write(str(out_wav), sr, np.clip(mix * 32767.0, -32768, 32767).astype(np.int16))
    render_spectrum_png(out_wav, out_dir / "preview_spectrum_dfzz_mix.png", "Da Yu — 东方栀子 Era soft + Studio Vocal Chain + Piano/Cello Mix")
    print(f"Saved {out_wav}  peak={np.max(np.abs(mix)):.3f}  rms={np.sqrt(np.mean(mix**2)):.3f}  dur={len(mix)/sr:.2f}s")


if __name__ == "__main__":
    main()
