"""Pluggable vocal FX & space presets (restrained, studio-grade, zero neural networks).

Presets:
- `dry`           : clean EQ only, no reverb (for raw A/B inspection or external RVC/DAW)
- `studio_raw`    : close-mic studio vocal (80 Hz HPF + gentle +1.8 dB @ 250 Hz chest warmth, ZERO reverb)
- `intimate_room` : ultra-subtle close-mic room air (decay 0.38s, wet 9%)
- `vocal_plate`   : tasteful pop vocal plate (decay 0.68s, wet 15%)
- `studio_ballad` : pro ballad chain (chest EQ, 45ms pre-delay, 17% ducked reverb, zero echo)
- `ballad_hall`   : spacious ballad hall (decay 1.45s, wet 22%)
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfilt

from engine.dsp_chain import _apply_compressor, _apply_peaking_cut, compute_lead_envelope

FX_PRESETS: dict[str, dict[str, float]] = {
    "dry": {"hpf_hz": 100.0, "decay_sec": 0.0, "wet_level": 0.0, "pre_delay_ms": 0.0, "lp_hz": 12000.0, "hp_wet_hz": 300.0, "chest_db": 0.0, "duck_db": 0.0},
    "studio_raw": {"hpf_hz": 80.0, "decay_sec": 0.0, "wet_level": 0.0, "pre_delay_ms": 0.0, "lp_hz": 16000.0, "hp_wet_hz": 300.0, "chest_db": 1.8, "duck_db": 0.0},
    "intimate_room": {"hpf_hz": 110.0, "decay_sec": 0.38, "wet_level": 0.09, "pre_delay_ms": 18.0, "lp_hz": 5800.0, "hp_wet_hz": 350.0, "chest_db": 1.0, "duck_db": 0.0},
    "vocal_plate": {"hpf_hz": 110.0, "decay_sec": 0.68, "wet_level": 0.15, "pre_delay_ms": 28.0, "lp_hz": 5200.0, "hp_wet_hz": 320.0, "chest_db": 1.5, "duck_db": 2.5},
    "studio_ballad": {"hpf_hz": 80.0, "decay_sec": 0.95, "wet_level": 0.17, "pre_delay_ms": 45.0, "lp_hz": 5500.0, "hp_wet_hz": 280.0, "chest_db": 2.4, "duck_db": 4.5},
    "ballad_hall": {"hpf_hz": 110.0, "decay_sec": 1.45, "wet_level": 0.22, "pre_delay_ms": 38.0, "lp_hz": 4200.0, "hp_wet_hz": 280.0, "chest_db": 2.0, "duck_db": 3.5},
}


def list_fx_presets() -> list[str]:
    return list(FX_PRESETS.keys())


def apply_reference_envelope(target: np.ndarray, ref: np.ndarray, sr: int, strength: float = 0.80) -> np.ndarray:
    """Transfer slow loudness contour (e.g. natural phrase fades) from a reference vocal onto target."""
    n = min(len(target), len(ref))
    if n < 128:
        return target
    win = max(64, int(0.14 * sr))
    kernel = np.ones(win, dtype=np.float32) / win

    def smooth_rms(x: np.ndarray) -> np.ndarray:
        return np.sqrt(np.convolve(x * x, kernel, mode="same") + 1e-8)

    env_ref = smooth_rms(ref[:n])
    env_tgt = smooth_rms(target[:n])
    ref_norm = env_ref / (float(np.percentile(env_ref, 90)) + 1e-6)
    tgt_norm = env_tgt / (float(np.percentile(env_tgt, 90)) + 1e-6)
    ratio = np.clip((ref_norm + 0.04) / (tgt_norm + 0.04), 0.25, 1.85)
    gain = (1.0 - strength) + strength * ratio
    out = target.copy()
    out[:n] *= gain.astype(np.float32)
    return out


def apply_vocal_fx(
    mono_or_stereo: np.ndarray,
    sr: int,
    preset: str = "studio_raw",
    ref_mono: np.ndarray | None = None,
) -> np.ndarray:
    """Apply pluggable vocal EQ + optional reference envelope + ducked convolution reverb."""
    cfg = FX_PRESETS.get(preset, FX_PRESETS["studio_raw"])
    arr = mono_or_stereo.astype(np.float32)
    mono = arr.mean(axis=1) if arr.ndim == 2 else arr

    if ref_mono is not None:
        mono = apply_reference_envelope(mono, ref_mono.astype(np.float32), sr, strength=0.82)

    sos_hp = butter(2, cfg["hpf_hz"], btype="highpass", fs=sr, output="sos")
    dry = sosfilt(sos_hp, mono).astype(np.float32)
    stereo = np.stack([dry, dry], axis=-1)

    if cfg["chest_db"] != 0.0:
        stereo = _apply_peaking_cut(stereo, sr, 250.0, cfg["chest_db"], q=0.9)
    if preset in ("studio_ballad", "ballad_hall"):
        stereo = _apply_peaking_cut(stereo, sr, 3200.0, -1.8, q=1.4)
        stereo = _apply_peaking_cut(stereo, sr, 7500.0, +1.5, q=0.7)
        stereo = _apply_compressor(stereo, sr, threshold=0.34, ratio=1.9)

    if cfg["wet_level"] <= 0.0 or cfg["decay_sec"] <= 0.0:
        f = min(len(stereo) // 4, int(0.18 * sr))
        if f > 1:
            stereo[-f:] *= np.linspace(1.0, 0.0, f, dtype=np.float32)[:, None]
        peak = float(np.max(np.abs(stereo)))
        if peak > 0.88:
            stereo *= 0.88 / peak
        return stereo.astype(np.float32)

    pre_s = int((cfg["pre_delay_ms"] / 1000.0) * sr)
    ir_len = max(128, int(cfg["decay_sec"] * sr))
    t = np.arange(ir_len, dtype=np.float32) / sr
    env_ir = np.exp(-4.6 * t / cfg["decay_sec"]).astype(np.float32)
    rng = np.random.default_rng(42)
    ir_l = rng.standard_normal(ir_len).astype(np.float32) * env_ir
    ir_r = rng.standard_normal(ir_len).astype(np.float32) * env_ir

    sos_lp = butter(2, min(cfg["lp_hz"], sr * 0.45), btype="lowpass", fs=sr, output="sos")
    sos_whp = butter(2, cfg["hp_wet_hz"], btype="highpass", fs=sr, output="sos")
    ir_l = sosfilt(sos_lp, sosfilt(sos_whp, ir_l))
    ir_r = sosfilt(sos_lp, sosfilt(sos_whp, ir_r))
    ir_l /= float(np.sqrt(np.sum(ir_l * ir_l)) + 1e-8)
    ir_r /= float(np.sqrt(np.sum(ir_r * ir_r)) + 1e-8)

    dry_sig = stereo[:, 0]
    tail_pad = int(min(1.05, cfg["decay_sec"] + 0.1) * sr)
    n_out = len(dry_sig) + tail_pad
    n_fft = 1 << int(np.ceil(np.log2(len(dry_sig) + ir_len + pre_s)))
    X = np.fft.rfft(dry_sig, n_fft)
    wet_l = np.fft.irfft(X * np.fft.rfft(ir_l, n_fft), n_fft)[: n_out - pre_s].astype(np.float32)
    wet_r = np.fft.irfft(X * np.fft.rfft(ir_r, n_fft), n_fft)[: n_out - pre_s].astype(np.float32)

    wet = np.zeros((n_out, 2), dtype=np.float32)
    wet[pre_s : pre_s + len(wet_l), 0] = wet_l
    wet[pre_s : pre_s + len(wet_r), 1] = wet_r

    dry_pad = np.pad(stereo, ((0, tail_pad), (0, 0)))
    if cfg["duck_db"] > 0.1:
        v_env = compute_lead_envelope([dry_pad], n_out, sr)
        duck_gain = 1.0 - (1.0 - 10.0 ** (-cfg["duck_db"] / 20.0)) * v_env
        wet = wet * duck_gain[:, None]

    w = cfg["wet_level"]
    out = dry_pad * (1.0 - w * 0.25) + wet * w
    peak = float(np.max(np.abs(out)))
    if peak > 0.88:
        out *= 0.88 / peak
    return out.astype(np.float32)
