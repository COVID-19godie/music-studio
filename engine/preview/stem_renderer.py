"""Fast dry stem rendering and waveform peak extraction for L0/L1 live preview."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import wavfile

from engine.project import Project, Track
from engine.synth_chip import render_chip_track
from engine.synth_sf2 import find_soundfont, fluidsynth_available, render_sf2_track
from engine.synth_vocal_dsp import render_vocal_dsp_track


def stem_filename_for(trk: Track) -> str:
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in trk.name).strip("_") or trk.id
    return f"{trk.id}_{safe_name}.wav"


def render_single_dry_stem(project: Project, trk: Track, session_dir: Path) -> Path:
    """Render one track's dry WAV stem (no pan/volume/reverb baked in)."""
    sr = project.sample_rate
    stems_dir = session_dir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    stem_file = stems_dir / stem_filename_for(trk)
    total_sec = max(2.0, project.beat_to_sec(project.total_beats()) + 1.2)
    sf2_ok = fluidsynth_available() and (find_soundfont() is not None)

    if trk.type == "vocal_dsp":
        render_vocal_dsp_track(project, trk, stem_file, total_sec=total_sec)
    elif trk.type == "chip":
        render_chip_track(project, trk, stem_file, total_sec=total_sec)
    else:
        if sf2_ok:
            render_sf2_track(project, trk, stem_file, sample_rate=sr)
        else:
            tmp_chip = trk.model_copy(deep=True)
            tmp_chip.chip.waveform = "triangle" if trk.type == "midi" else "noise"
            render_chip_track(project, tmp_chip, stem_file, total_sec=total_sec)
    return stem_file


def compute_waveform_peaks(wav_path: Path, bins: int = 120) -> tuple[list[float], float]:
    """Compute normalized RMS/peak buckets (0..1) and duration seconds for timeline drawing."""
    if not wav_path.exists():
        return [], 0.0
    try:
        sr, data = wavfile.read(str(wav_path))
    except Exception:
        return [], 0.0
    if sr <= 0 or len(data) == 0:
        return [], 0.0

    if data.dtype == np.int16:
        arr = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        arr = data.astype(np.float32) / 2147483648.0
    else:
        arr = data.astype(np.float32)

    mono = arr.mean(axis=1) if arr.ndim > 1 else arr
    duration_sec = float(len(mono)) / float(sr)
    n_bins = max(16, min(256, bins))
    chunk = max(1, len(mono) // n_bins)
    peaks: list[float] = []
    for i in range(n_bins):
        start = i * chunk
        end = len(mono) if i == n_bins - 1 else min(len(mono), start + chunk)
        seg = mono[start:end]
        peaks.append(float(np.max(np.abs(seg))) if len(seg) else 0.0)
    mx = max(peaks) if peaks else 0.0
    if mx > 1e-6:
        peaks = [round(p / mx, 3) for p in peaks]
    else:
        peaks = [0.0 for _ in peaks]
    return peaks, round(duration_sec, 3)


def list_or_render_stems(
    project: Project,
    session_dir: Path,
    auto_render_missing: bool = True,
    bins: int = 120,
) -> dict[str, Any]:
    """Return dry stem URLs + waveform peaks for every track in the project."""
    stems_dir = session_dir / "stems"
    stems: list[dict[str, Any]] = []
    max_duration = 0.0

    for trk in project.tracks:
        fname = stem_filename_for(trk)
        path = stems_dir / fname
        if not path.exists() and auto_render_missing and trk.notes:
            try:
                render_single_dry_stem(project, trk, session_dir)
            except Exception:
                pass
        exists = path.exists()
        peaks, dur = compute_waveform_peaks(path, bins=bins) if exists else ([], 0.0)
        if dur > max_duration:
            max_duration = dur
        stems.append(
            {
                "track_id": trk.id,
                "track_name": trk.name,
                "type": trk.type,
                "url": f"/files/{project.id}/stems/{fname}" if exists else None,
                "exists": exists,
                "duration_sec": dur,
                "mtime": round(path.stat().st_mtime, 3) if exists else 0.0,
                "peaks": peaks,
            }
        )

    if max_duration <= 0.0:
        max_duration = round(project.beat_to_sec(project.total_beats()) + 1.2, 3)

    return {
        "session_id": project.id,
        "duration_sec": round(max_duration, 3),
        "bpm": project.bpm,
        "time_sig_num": project.time_sig_num,
        "time_sig_den": project.time_sig_den,
        "stems": stems,
    }
