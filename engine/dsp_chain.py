"""Pure-DSP 'Audio Interface + Mixing + Mastering' chain (ZERO neural networks).

Acts as the virtual Music Team post-production stage:
- Track roles: lead / accompaniment / pad / bass / percussion / vocal
- Frequency-slot carving (HPF, LPF, gentle peaking dip to avoid midrange mud)
- Soft-knee compressor for even, studio-like dynamics
- Dynamic ducking: gently dips pad/accompaniment whenever lead melody plays
- Loudness-matched mastering (RMS target + soft tanh limiter)
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfilt

# Per-role default EQ & dynamics profile (think: "mixing engineer preset")
ROLE_MIX_PROFILES: dict[str, dict[str, float]] = {
    "lead": {
        "hpf_hz": 200.0,
        "lpf_hz": 16500.0,
        "mid_dip_hz": 0.0,
        "mid_dip_db": 0.0,
        "air_boost_hz": 3800.0,
        "air_boost_db": 2.6,
        "comp_thresh": 0.38,
        "comp_ratio": 2.0,
        "duck_db": 0.0,
    },
    "vocal": {
        "hpf_hz": 170.0,
        "lpf_hz": 14000.0,
        "mid_dip_hz": 0.0,
        "mid_dip_db": 0.0,
        "air_boost_hz": 3500.0,
        "air_boost_db": 2.2,
        "comp_thresh": 0.32,
        "comp_ratio": 2.6,
        "duck_db": 0.0,
    },
    "accompaniment": {
        "hpf_hz": 145.0,
        "lpf_hz": 15000.0,
        "mid_dip_hz": 340.0,    # Trim boxy low-mid mud instead of dulling highs
        "mid_dip_db": -2.8,
        "air_boost_hz": 4500.0,
        "air_boost_db": 2.0,
        "comp_thresh": 0.42,
        "comp_ratio": 1.8,
        "duck_db": 1.8,
    },
    "plucked_chinese": {
        # GM 107 (Koto/Guzheng) in MuseScore_General.sf2 has a harsh metallic twang at 2-5 kHz
        "hpf_hz": 130.0,
        "lpf_hz": 3400.0,
        "mid_dip_hz": 2400.0,
        "mid_dip_db": -5.5,
        "air_boost_hz": 0.0,
        "air_boost_db": 0.0,
        "comp_thresh": 0.34,
        "comp_ratio": 2.4,
        "duck_db": 0.0,
    },
    "pad": {
        "hpf_hz": 240.0,
        "lpf_hz": 3800.0,
        "mid_dip_hz": 440.0,
        "mid_dip_db": -5.2,
        "air_boost_hz": 0.0,
        "air_boost_db": 0.0,
        "comp_thresh": 0.36,
        "comp_ratio": 2.0,
        "duck_db": 5.5,
    },
    "bass": {
        "hpf_hz": 65.0,
        "lpf_hz": 900.0,
        "mid_dip_hz": 0.0,
        "mid_dip_db": 0.0,
        "air_boost_hz": 0.0,
        "air_boost_db": 0.0,
        "comp_thresh": 0.35,
        "comp_ratio": 2.8,
        "duck_db": 0.0,
    },
    "percussion": {
        "hpf_hz": 90.0,
        "lpf_hz": 14000.0,
        "mid_dip_hz": 380.0,
        "mid_dip_db": -2.4,
        "air_boost_hz": 5500.0,
        "air_boost_db": 1.6,
        "comp_thresh": 0.32,
        "comp_ratio": 3.0,
        "duck_db": 0.0,
    },
}


def infer_track_role(name: str, trk_type: str, avg_pitch: float = 60.0) -> str:
    n = name.lower()
    if trk_type == "drums" or any(k in n for k in ("drum", "perc", "kick", "snare")):
        return "percussion"
    if trk_type == "vocal_dsp" or any(k in n for k in ("vocal", "hum", "voice", "choir")):
        return "vocal"
    if any(k in n for k in ("bass", "sub", "cello")) or avg_pitch < 46:
        return "bass"
    if any(k in n for k in ("pad", "strings", "bed", "ambient")):
        return "pad"
    if any(k in n for k in ("dizi", "flute", "lead", "violin", "erhu", "melody")):
        return "lead"
    if any(k in n for k in ("guzheng", "koto", "pipa", "shamisen")):
        return "plucked_chinese"
    return "accompaniment"


def _apply_hpf(stereo: np.ndarray, sr: int, freq_hz: float) -> np.ndarray:
    if freq_hz <= 20.0 or freq_hz >= sr * 0.45:
        return stereo
    sos = butter(2, freq_hz, btype="highpass", fs=sr, output="sos")
    return np.stack([sosfilt(sos, stereo[:, 0]), sosfilt(sos, stereo[:, 1])], axis=-1).astype(np.float32)


def _apply_lpf(stereo: np.ndarray, sr: int, freq_hz: float) -> np.ndarray:
    if freq_hz <= 100.0 or freq_hz >= sr * 0.46:
        return stereo
    sos = butter(2, freq_hz, btype="lowpass", fs=sr, output="sos")
    return np.stack([sosfilt(sos, stereo[:, 0]), sosfilt(sos, stereo[:, 1])], axis=-1).astype(np.float32)


def _apply_peaking_cut(stereo: np.ndarray, sr: int, center_hz: float, gain_db: float, q: float = 1.1) -> np.ndarray:
    """Gentle 2nd-order peaking EQ filter (RBJ Audio EQ Cookbook)."""
    if abs(gain_db) < 0.2 or center_hz <= 40.0 or center_hz >= sr * 0.45:
        return stereo
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * center_hz / sr
    alpha = np.sin(w0) / (2.0 * q)
    cos_w0 = np.cos(w0)

    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A
    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)
    return np.stack([sosfilt(sos, stereo[:, 0]), sosfilt(sos, stereo[:, 1])], axis=-1).astype(np.float32)


def _apply_compressor(stereo: np.ndarray, sr: int, threshold: float = 0.35, ratio: float = 2.5) -> np.ndarray:
    """Fast vectorized RMS-envelope compressor (pure NumPy)."""
    mono_sq = 0.5 * (stereo[:, 0] ** 2 + stereo[:, 1] ** 2)
    win = max(16, int(0.025 * sr))
    kernel = np.ones(win, dtype=np.float32) / win
    rms = np.sqrt(np.convolve(mono_sq, kernel, mode="same") + 1e-10)

    over = rms > threshold
    gain = np.ones_like(rms, dtype=np.float32)
    compressed = threshold + (rms[over] - threshold) / max(1.0, ratio)
    gain[over] = compressed / np.maximum(rms[over], 1e-6)
    return (stereo * gain[:, None]).astype(np.float32)


def process_track_dsp(stereo: np.ndarray, sr: int, role: str) -> np.ndarray:
    """Run EQ carving, subtle presence clarity, and gentle compression based on track role."""
    prof = ROLE_MIX_PROFILES.get(role, ROLE_MIX_PROFILES["accompaniment"])
    out = _apply_hpf(stereo, sr, prof["hpf_hz"])
    out = _apply_lpf(out, sr, prof["lpf_hz"])
    if prof["mid_dip_db"] != 0.0:
        out = _apply_peaking_cut(out, sr, prof["mid_dip_hz"], prof["mid_dip_db"], q=1.0)
    if prof.get("air_boost_db", 0.0) > 0.0:
        out = _apply_peaking_cut(out, sr, prof["air_boost_hz"], prof["air_boost_db"], q=0.75)
    out = _apply_compressor(out, sr, prof["comp_thresh"], prof["comp_ratio"])
    return out


def compute_lead_envelope(lead_tracks: list[np.ndarray], max_len: int, sr: int) -> np.ndarray:
    """Compute smooth 0..1 activity envelope from lead/vocal tracks for dynamic ducking."""
    if not lead_tracks:
        return np.zeros(max_len, dtype=np.float32)
    mix = np.zeros(max_len, dtype=np.float32)
    for arr in lead_tracks:
        n = min(max_len, len(arr))
        mix[:n] += 0.5 * (np.abs(arr[:n, 0]) + np.abs(arr[:n, 1]))
    win = max(64, int(0.16 * sr))
    kernel = np.ones(win, dtype=np.float32) / win
    env = np.convolve(mix, kernel, mode="same")
    # Normalize smoothly
    ref = float(np.percentile(env, 92)) if len(env) else 0.0
    if ref < 1e-5:
        return np.zeros(max_len, dtype=np.float32)
    return np.clip(env / ref, 0.0, 1.0).astype(np.float32)


def apply_dynamic_ducking(stereo: np.ndarray, lead_env: np.ndarray, role: str) -> np.ndarray:
    prof = ROLE_MIX_PROFILES.get(role, ROLE_MIX_PROFILES["accompaniment"])
    duck_db = prof["duck_db"]
    if duck_db <= 0.05:
        return stereo
    min_gain = 10.0 ** (-duck_db / 20.0)
    n = min(len(stereo), len(lead_env))
    gain = 1.0 - (1.0 - min_gain) * lead_env[:n]
    out = stereo.copy()
    out[:n] *= gain[:, None]
    return out


def master_normalize(master: np.ndarray, target_rms: float = 0.16, max_peak: float = 0.88) -> np.ndarray:
    """Loudness-match master output toward target_rms with soft tanh ceiling (for fair A/B tests)."""
    rms = float(np.sqrt(np.mean(master * master))) if len(master) else 0.0
    if rms > 1e-5:
        gain = min(10.0, target_rms / rms)
        master = master * gain
    peak = float(np.max(np.abs(master))) if len(master) else 0.0
    if peak > max_peak:
        master = np.tanh(master * (max_peak / peak) * 1.12).astype(np.float32)
        p2 = float(np.max(np.abs(master)))
        if p2 > max_peak:
            master *= max_peak / p2
    return master.astype(np.float32)
