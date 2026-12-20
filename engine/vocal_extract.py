"""White-box vocal blueprint extractor: takes ANY vocal WAV and extracts:
- Exact frame-level F0 pitch curve (via WORLD Harvest, plus smooth MIDI curve)
- Phrase / breath / pause boundaries (RMS energy envelope)
- Syllable onset timestamps (for beat & rhythm alignment)
Exports a compact JSON blueprint that DiffSinger or an LLM can inspect & drive.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pyworld as pw
from scipy.io import wavfile
from scipy.signal import find_peaks


def extract_vocal_blueprint(
    wav_path: Path,
    hop_samples: int = 512,
    frame_period_ms: float = 5.0,
) -> dict[str, Any]:
    sr, data = wavfile.read(str(wav_path))
    if data.ndim > 1:
        mono = data.mean(axis=1)
    else:
        mono = data
    x = mono.astype(np.float64)
    if np.max(np.abs(x)) > 1.0:
        x = x / 32768.0

    dur_sec = len(x) / sr

    # 1. Exact F0 contour via WORLD Harvest
    f0, t_f0 = pw.harvest(x, sr, frame_period=frame_period_ms, f0_floor=75.0, f0_ceil=800.0)
    voiced = f0 > 55.0
    midi_raw = np.zeros_like(f0)
    midi_raw[voiced] = 69.0 + 12.0 * np.log2(f0[voiced] / 440.0)

    # Interpolate F0 smoothly across unvoiced consonants for continuous pitch driving
    if np.any(voiced):
        idx_all = np.arange(len(f0))
        midi_interp = np.interp(idx_all, idx_all[voiced], midi_raw[voiced])
    else:
        midi_interp = np.full_like(f0, 60.0)

    # 2. RMS energy envelope aligned to hop_samples (matching DiffSinger 512/44100 grid!)
    n_hop_frames = max(1, len(x) // hop_samples)
    rms_frames = np.zeros(n_hop_frames, dtype=np.float32)
    for i in range(n_hop_frames):
        seg = x[i * hop_samples : (i + 1) * hop_samples]
        rms_frames[i] = float(np.sqrt(np.mean(seg * seg) + 1e-10))

    max_rms = float(np.max(rms_frames) + 1e-8)
    rms_norm = rms_frames / max_rms
    active = rms_norm > 0.08

    # 3. Detect phrases (start_sec, end_sec, avg_midi, min_midi, max_midi)
    phrases: list[dict[str, Any]] = []
    frame_sec = hop_samples / sr
    in_seg = False
    seg_s = 0
    for i, a in enumerate(active):
        if a and not in_seg:
            seg_s = i
            in_seg = True
        elif not a and in_seg:
            if (i - seg_s) * frame_sec >= 0.08:
                t0, t1 = seg_s * frame_sec, i * frame_sec
                mask = (t_f0 >= t0) & (t_f0 <= t1) & voiced
                if np.any(mask):
                    p_vals = midi_raw[mask]
                    phrases.append(
                        {
                            "start_sec": round(t0, 3),
                            "end_sec": round(t1, 3),
                            "dur_sec": round(t1 - t0, 3),
                            "avg_midi": round(float(np.mean(p_vals)), 2),
                            "range_midi": [round(float(np.min(p_vals)), 2), round(float(np.max(p_vals)), 2)],
                        }
                    )
            in_seg = False
    if in_seg and (n_hop_frames - seg_s) * frame_sec >= 0.08:
        t0, t1 = seg_s * frame_sec, n_hop_frames * frame_sec
        mask = (t_f0 >= t0) & (t_f0 <= t1) & voiced
        if np.any(mask):
            p_vals = midi_raw[mask]
            phrases.append(
                {
                    "start_sec": round(t0, 3),
                    "end_sec": round(t1, 3),
                    "dur_sec": round(t1 - t0, 3),
                    "avg_midi": round(float(np.mean(p_vals)), 2),
                    "range_midi": [round(float(np.min(p_vals)), 2), round(float(np.max(p_vals)), 2)],
                }
            )

    # 4. Syllable onset detection via positive energy flux peaks
    flux = np.maximum(0.0, np.diff(rms_norm, prepend=rms_norm[0]))
    peaks, _ = find_peaks(flux, height=0.06, distance=max(1, int(0.18 / frame_sec)))
    onsets_sec = [round(float(p * frame_sec), 3) for p in peaks]

    # Resample continuous MIDI pitch onto DiffSinger hop grid
    t_hop = np.arange(n_hop_frames) * frame_sec
    f0_midi_hop = np.interp(t_hop, t_f0, midi_interp).round(3).tolist()

    return {
        "source_wav": str(wav_path),
        "sample_rate": sr,
        "duration_sec": round(dur_sec, 3),
        "hop_samples": hop_samples,
        "n_frames": n_hop_frames,
        "voiced_ratio": round(float(np.mean(voiced)), 3),
        "onsets_sec": onsets_sec,
        "phrases": phrases,
        "f0_midi_curve": f0_midi_hop,
    }


def save_blueprint(wav_path: Path, out_json: Path) -> dict[str, Any]:
    bp = extract_vocal_blueprint(wav_path)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(bp, indent=2, ensure_ascii=False), encoding="utf-8")
    return bp


if __name__ == "__main__":
    import sys
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".blueprint.json")
    info = save_blueprint(src, dst)
    print(f"Extracted blueprint -> {dst}")
    print(f"  duration={info['duration_sec']}s  voiced={info['voiced_ratio']:.1%}  phrases={len(info['phrases'])}  onsets={len(info['onsets_sec'])}")
    for idx, ph in enumerate(info["phrases"], 1):
        print(f"  Phrase {idx}: {ph['start_sec']:.2f}s–{ph['end_sec']:.2f}s ({ph['dur_sec']:.2f}s)  avg_midi={ph['avg_midi']}  range={ph['range_midi']}")
    print(f"  Onsets (s): {info['onsets_sec']}")
