"""Multi-track stem renderer, pan/volume/reverb mixer, soft limiter, and MP3 export."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import wavfile

from engine.dsp_chain import (
    apply_dynamic_ducking,
    compute_lead_envelope,
    infer_track_role,
    master_normalize,
    process_track_dsp,
)
from engine.project import Project, Track
from engine.synth_chip import render_chip_track
from engine.synth_sf2 import find_soundfont, fluidsynth_available, render_sf2_track
from engine.synth_vocal_dsp import render_vocal_dsp_track


def _load_stereo_float(path: Path, target_sr: int) -> np.ndarray:
    sr, data = wavfile.read(str(path))
    if data.dtype == np.int16:
        arr = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        arr = data.astype(np.float32) / 2147483648.0
    else:
        arr = data.astype(np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=-1)
    elif arr.shape[1] > 2:
        arr = arr[:, :2]
    # Simple linear resample if needed
    if sr != target_sr and len(arr) > 1:
        n_new = max(1, int(round(len(arr) * target_sr / sr)))
        x_old = np.linspace(0.0, 1.0, len(arr))
        x_new = np.linspace(0.0, 1.0, n_new)
        arr = np.stack(
            [np.interp(x_new, x_old, arr[:, 0]), np.interp(x_new, x_old, arr[:, 1])],
            axis=-1,
        ).astype(np.float32)
    return arr


def _apply_simple_reverb(stereo: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """Clean, subtle early-reflection room reverb (prevents muddy comb wash)."""
    if amount <= 0.02:
        return stereo
    wet = np.zeros_like(stereo)
    taps = [(0.019, 0.34), (0.031, 0.26), (0.047, 0.18), (0.071, 0.11)]
    for delay_sec, gain in taps:
        d = int(delay_sec * sr)
        if d <= 0 or d >= len(stereo):
            continue
        wet[d:, 0] += gain * (0.7 * stereo[:-d, 0] + 0.3 * stereo[:-d, 1])
        wet[d:, 1] += gain * (0.7 * stereo[:-d, 1] + 0.3 * stereo[:-d, 0])
    # High-pass the wet tail softly so reverb never adds low-mid mud
    from scipy.signal import butter, sosfilt
    sos_hp = butter(1, 320.0, btype="highpass", fs=sr, output="sos")
    wet[:, 0] = sosfilt(sos_hp, wet[:, 0])
    wet[:, 1] = sosfilt(sos_hp, wet[:, 1])
    return stereo * (1.0 - 0.12 * amount) + wet * (0.28 * amount)


def _apply_pan_gain(stereo: np.ndarray, volume: float, pan: float) -> np.ndarray:
    # Equal-power stereo pan law
    angle = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * (np.pi / 4.0)
    gl = float(np.cos(angle)) * volume
    gr = float(np.sin(angle)) * volume
    out = stereo.copy()
    out[:, 0] *= gl
    out[:, 1] *= gr
    return out


def _apply_concert_hall_bus(send_bus: np.ndarray, sr: int, decay_sec: float = 1.9, predelay_ms: float = 24.0) -> np.ndarray:
    """Shared diffused concert hall reverb (FFT convolution with clean synthetic stereo hall IR)."""
    from scipy.signal import butter, fftconvolve, sosfilt

    n_ir = max(1, int(sr * decay_sec))
    pd = int(sr * (predelay_ms / 1000.0))
    ir = np.zeros((n_ir, 2), dtype=np.float32)
    t = np.arange(max(1, n_ir - pd), dtype=np.float32) / float(sr)

    for ch, seed in ((0, 20261), (1, 90977)):
        rng = np.random.default_rng(seed)
        noise = rng.standard_normal(len(t)).astype(np.float32)
        env = np.exp(-t * (4.6 / decay_sec)) * np.minimum(1.0, t / 0.018)
        tail = noise * env * 0.22
        # Add clean early reflections inside first 70ms
        for ms, g in ((14, 0.34), (27, 0.24), (43, 0.18), (61, 0.13)):
            idx = int(sr * ms / 1000.0)
            if idx < len(tail):
                tail[idx] += g if ch == 0 else g * 0.88
        ir[pd:, ch] = tail

    # Band-limit hall tail (210 Hz HPF to kill mud, 4.6 kHz LPF for silky quiet air)
    sos_hp = butter(2, 210.0, btype="highpass", fs=sr, output="sos")
    sos_lp = butter(2, 4600.0, btype="lowpass", fs=sr, output="sos")
    for ch in (0, 1):
        ir[:, ch] = sosfilt(sos_lp, sosfilt(sos_hp, ir[:, ch]))

    wet_l = fftconvolve(send_bus[:, 0], ir[:, 0], mode="full")[: len(send_bus)]
    wet_r = fftconvolve(send_bus[:, 1], ir[:, 1], mode="full")[: len(send_bus)]
    wet = np.stack([wet_l, wet_r], axis=-1).astype(np.float32)
    return wet * 0.17


def render_project(
    project: Project,
    session_dir: Path,
    export_mp3: bool = True,
    concert_hall: bool = False,
) -> dict[str, Any]:
    """Render each track to stems/*.wav, mix master.wav (+ optional master.mp3), return stats."""
    sr = project.sample_rate
    stems_dir = session_dir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    total_sec = project.beat_to_sec(project.total_beats()) + 1.2

    has_solo = any(t.mixer.solo for t in project.tracks)
    sf2_ok = fluidsynth_available() and (find_soundfont() is not None)

    stem_paths: dict[str, str] = {}
    stem_arrays: list[tuple[Track, np.ndarray]] = []
    warnings: list[str] = []

    for trk in project.tracks:
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in trk.name).strip("_") or trk.id
        stem_file = stems_dir / f"{trk.id}_{safe_name}.wav"

        if trk.type == "vocal_dsp":
            render_vocal_dsp_track(project, trk, stem_file, total_sec=total_sec)
        elif trk.type == "chip":
            render_chip_track(project, trk, stem_file, total_sec=total_sec)
        else:
            if sf2_ok:
                render_sf2_track(project, trk, stem_file, sample_rate=sr)
            else:
                # Graceful fallback: render via pure-NumPy synth so tests/demos never crash
                warnings.append(
                    f"FluidSynth or .sf2 unavailable; track '{trk.name}' fell back to basic synth."
                )
                tmp_chip = trk.model_copy(deep=True)
                tmp_chip.chip.waveform = "triangle" if trk.type == "midi" else "noise"
                render_chip_track(project, tmp_chip, stem_file, total_sec=total_sec)

        arr = _load_stereo_float(stem_file, sr)
        if not concert_hall:
            arr = _apply_simple_reverb(arr, sr, trk.mixer.reverb)
        stem_paths[trk.id] = str(stem_file.relative_to(session_dir))
        stem_arrays.append((trk, arr))

    max_len = int(np.ceil((project.beat_to_sec(project.total_beats()) + 2.2) * sr))

    # Step 1 (Mixing Engineer): infer role per track & run EQ carving + compression
    processed: list[tuple[Track, str, np.ndarray]] = []
    lead_arrays: list[np.ndarray] = []
    for trk, arr in stem_arrays:
        avg_p = float(np.mean([n.pitch for n in trk.notes])) if trk.notes else 60.0
        role = infer_track_role(trk.name, trk.type, avg_p)
        dsp_arr = process_track_dsp(arr[:max_len], sr, role)
        processed.append((trk, role, dsp_arr))
        audible = trk.mixer.solo if has_solo else (not trk.mixer.mute)
        if audible and role in ("lead", "vocal"):
            lead_arrays.append(dsp_arr)

    # Step 2 (Dynamic Ducking): carve breathing room whenever lead/vocal plays
    lead_env = compute_lead_envelope(lead_arrays, max_len, sr)
    master = np.zeros((max_len, 2), dtype=np.float32)
    hall_send = np.zeros((max_len, 2), dtype=np.float32) if concert_hall else None

    for trk, role, dsp_arr in processed:
        audible = trk.mixer.solo if has_solo else (not trk.mixer.mute)
        if not audible:
            continue
        ducked = apply_dynamic_ducking(dsp_arr, lead_env, role)
        panned = _apply_pan_gain(ducked, trk.mixer.volume, trk.mixer.pan)
        master[: len(panned)] += panned
        if hall_send is not None and trk.mixer.reverb > 0.02:
            hall_send[: len(panned)] += panned * float(np.clip(trk.mixer.reverb, 0.0, 1.0))

    if hall_send is not None:
        master += _apply_concert_hall_bus(hall_send, sr, decay_sec=1.9, predelay_ms=24.0)

    # Gentle fade-out on the last 0.7s so reverb tail closes cleanly
    fade_len = min(max_len, int(0.7 * sr))
    if fade_len > 1:
        fade = np.linspace(1.0, 0.0, fade_len, dtype=np.float32)[:, None]
        master[-fade_len:] *= fade

    # Step 3 (Mastering Engineer): sub-sonic safety HPF (55 Hz) kills infrasound rumble
    # before makeup gain, then loudness-matched RMS target + soft tanh limiter
    from scipy.signal import butter, sosfilt
    sos_sub = butter(4, 55.0, btype="highpass", fs=sr, output="sos")
    master[:, 0] = sosfilt(sos_sub, master[:, 0])
    master[:, 1] = sosfilt(sos_sub, master[:, 1])
    master *= project.master_gain
    peak_before = float(np.max(np.abs(master))) if len(master) else 0.0
    master = master_normalize(master, target_rms=0.16, max_peak=0.88)
    peak_after = float(np.max(np.abs(master))) if len(master) else 0.0
    rms = float(np.sqrt(np.mean(master * master))) if len(master) else 0.0

    master_wav = session_dir / "master.wav"
    pcm16 = np.clip(master * 32767.0, -32768, 32767).astype(np.int16)
    wavfile.write(str(master_wav), sr, pcm16)

    master_mp3_rel: str | None = None
    if export_mp3 and shutil.which("ffmpeg"):
        mp3_path = session_dir / "master.mp3"
        res = subprocess.run(
            ["ffmpeg", "-y", "-i", str(master_wav), "-b:a", "192k", str(mp3_path)],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            master_mp3_rel = "master.mp3"

    return {
        "master_wav": "master.wav",
        "master_mp3": master_mp3_rel,
        "stems": stem_paths,
        "duration_sec": round(max_len / sr, 3),
        "sample_rate": sr,
        "peak_before_limit": round(peak_before, 4),
        "peak_after_limit": round(peak_after, 4),
        "rms": round(rms, 4),
        "warnings": warnings,
    }
