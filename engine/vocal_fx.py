"""Pluggable vocal FX & space presets (restrained, studio-grade, zero neural networks).

Presets:
- `dry`           : clean EQ only, no reverb (for raw A/B inspection or external RVC/DAW)
- `intimate_room` : ultra-subtle close-mic room air (decay 0.38s, wet 9%)
- `vocal_plate`   : tasteful pop vocal plate (decay 0.68s, wet 15%, default)
- `ballad_hall`   : spacious ballad hall (decay 1.45s, wet 22%)
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfilt

FX_PRESETS: dict[str, dict[str, float]] = {
    "dry": {"hpf_hz": 100.0, "decay_sec": 0.0, "wet_level": 0.0, "lp_hz": 12000.0, "hp_wet_hz": 300.0},
    "intimate_room": {"hpf_hz": 110.0, "decay_sec": 0.38, "wet_level": 0.09, "lp_hz": 5800.0, "hp_wet_hz": 350.0},
    "vocal_plate": {"hpf_hz": 110.0, "decay_sec": 0.68, "wet_level": 0.15, "lp_hz": 5200.0, "hp_wet_hz": 320.0},
    "ballad_hall": {"hpf_hz": 110.0, "decay_sec": 1.45, "wet_level": 0.22, "lp_hz": 4200.0, "hp_wet_hz": 280.0},
}


def list_fx_presets() -> list[str]:
    return list(FX_PRESETS.keys())


def apply_vocal_fx(mono_or_stereo: np.ndarray, sr: int, preset: str = "vocal_plate") -> np.ndarray:
    """Apply pluggable vocal EQ + subtle convolution reverb preset; returns stereo float32."""
    cfg = FX_PRESETS.get(preset, FX_PRESETS["vocal_plate"])
    arr = mono_or_stereo.astype(np.float32)
    if arr.ndim == 2:
        mono = arr.mean(axis=1)
    else:
        mono = arr

    # Gentle high-pass to clear rumble without thinning voice body
    sos_hp = butter(2, cfg["hpf_hz"], btype="highpass", fs=sr, output="sos")
    dry = sosfilt(sos_hp, mono).astype(np.float32)

    if cfg["wet_level"] <= 0.0 or cfg["decay_sec"] <= 0.0:
        return np.stack([dry, dry], axis=-1)

    # Decorrelated stereo impulse response for subtle width without washing out articulation
    rng = np.random.default_rng(17)
    ir_len = max(128, int(cfg["decay_sec"] * sr))
    t = np.arange(ir_len, dtype=np.float32) / sr
    env = np.exp(-5.0 * t / cfg["decay_sec"]).astype(np.float32)
    ir_l = rng.standard_normal(ir_len).astype(np.float32) * env
    ir_r = rng.standard_normal(ir_len).astype(np.float32) * env

    sos_lp = butter(2, min(cfg["lp_hz"], sr * 0.45), btype="lowpass", fs=sr, output="sos")
    sos_whp = butter(2, cfg["hp_wet_hz"], btype="highpass", fs=sr, output="sos")
    ir_l = sosfilt(sos_lp, sosfilt(sos_whp, ir_l))
    ir_r = sosfilt(sos_lp, sosfilt(sos_whp, ir_r))

    # Normalize IR energy cleanly
    ir_l /= float(np.sqrt(np.sum(ir_l * ir_l)) + 1e-8)
    ir_r /= float(np.sqrt(np.sum(ir_r * ir_r)) + 1e-8)

    tail_pad = int(min(0.8, cfg["decay_sec"]) * sr)
    n_out = len(dry) + tail_pad
    n_fft = 1 << int(np.ceil(np.log2(len(dry) + ir_len)))
    X = np.fft.rfft(dry, n_fft)
    wet_l = np.fft.irfft(X * np.fft.rfft(ir_l, n_fft), n_fft)[:n_out].astype(np.float32)
    wet_r = np.fft.irfft(X * np.fft.rfft(ir_r, n_fft), n_fft)[:n_out].astype(np.float32)

    dry_pad = np.pad(dry, (0, n_out - len(dry)))
    w = cfg["wet_level"]
    out = np.stack([dry_pad * (1.0 - w * 0.25) + wet_l * w, dry_pad * (1.0 - w * 0.25) + wet_r * w], axis=-1)
    peak = float(np.max(np.abs(out)))
    if peak > 0.88:
        out *= 0.88 / peak
    return out.astype(np.float32)
