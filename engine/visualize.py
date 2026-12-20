"""Generate piano-roll and spectrogram PNG previews so AI agents can visually inspect music."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from scipy.io import wavfile
from scipy.signal import spectrogram

from engine.project import Project

TRACK_COLORS = ["#4f8cff", "#ff7a59", "#35c48c", "#f5b041", "#b07cff", "#ff5c93", "#4cd4e0"]


def render_pianoroll_png(project: Project, out_png: Path) -> Path:
    fig, ax = plt.subplots(figsize=(12, 5.2), dpi=130)
    fig.patch.set_facecolor("#11151d")
    ax.set_facecolor("#161c27")

    all_pitches = [n.pitch for t in project.tracks for n in t.notes]
    if not all_pitches:
        p_min, p_max = 48, 72
    else:
        p_min = max(0, min(all_pitches) - 4)
        p_max = min(127, max(all_pitches) + 4)

    max_beat = max(4.0, project.total_beats())
    beats_per_bar = max(1, project.time_sig_num)

    # Bar grid lines
    for b in range(0, int(np.ceil(max_beat)) + 1):
        is_bar = (b % beats_per_bar) == 0
        ax.axvline(b, color="#2e394d" if is_bar else "#1f2736", linewidth=1.1 if is_bar else 0.5, zorder=1)

    for idx, trk in enumerate(project.tracks):
        color = TRACK_COLORS[idx % len(TRACK_COLORS)]
        for n in trk.notes:
            alpha = 0.42 + 0.55 * (n.velocity / 127.0)
            rect = Rectangle(
                (n.start_beat, n.pitch - 0.4),
                max(0.08, n.duration_beat),
                0.8,
                facecolor=color,
                edgecolor="#0e1218",
                linewidth=0.35,
                alpha=alpha,
                zorder=3,
            )
            ax.add_patch(rect)
        # Legend proxy
        ax.plot([], [], color=color, linewidth=5, label=f"{trk.name} ({trk.type})")

    ax.set_xlim(0, max_beat)
    ax.set_ylim(p_min, p_max)
    ax.set_xlabel("Beats", color="#cfd8e8")
    ax.set_ylabel("MIDI Pitch", color="#cfd8e8")
    ax.set_title(f"{project.title} — {project.key} {project.scale} · {project.bpm:.0f} BPM", color="#edf2fb", fontsize=12)
    ax.tick_params(colors="#a7b4cc")
    for spine in ax.spines.values():
        spine.set_color("#2e394d")
    if project.tracks:
        ax.legend(loc="upper right", facecolor="#11151d", edgecolor="#2e394d", labelcolor="#dce4f2", fontsize=8)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(str(out_png), facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_png


def render_spectrum_png(wav_path: Path, out_png: Path, title: str = "Master Spectrogram") -> Path:
    sr, data = wavfile.read(str(wav_path))
    if data.ndim > 1:
        mono = data.mean(axis=1)
    else:
        mono = data
    mono = mono.astype(np.float32)
    if np.max(np.abs(mono)) > 1.0:
        mono /= 32768.0

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 5.2), dpi=130, gridspec_kw={"height_ratios": [1, 2.2]})
    fig.patch.set_facecolor("#11151d")

    t_axis = np.arange(len(mono)) / sr
    step = max(1, len(mono) // 4000)
    ax1.set_facecolor("#161c27")
    ax1.plot(t_axis[::step], mono[::step], color="#4f8cff", linewidth=0.7)
    ax1.set_xlim(0, max(0.1, t_axis[-1] if len(t_axis) else 0.1))
    ax1.set_ylim(-1.05, 1.05)
    ax1.set_ylabel("Amp", color="#cfd8e8")
    ax1.set_title(title, color="#edf2fb", fontsize=12)
    ax1.tick_params(colors="#a7b4cc")

    ax2.set_facecolor("#161c27")
    if len(mono) > 512:
        f, tt, sxx = spectrogram(mono, fs=sr, nperseg=1024, noverlap=512)
        db = 10.0 * np.log10(np.maximum(sxx, 1e-10))
        ax2.pcolormesh(tt, f, db, shading="gouraud", cmap="magma", vmin=-95, vmax=-15)
        ax2.set_ylim(0, min(8000, sr / 2))
    ax2.set_xlabel("Time (s)", color="#cfd8e8")
    ax2.set_ylabel("Freq (Hz)", color="#cfd8e8")
    ax2.tick_params(colors="#a7b4cc")

    for ax in (ax1, ax2):
        for spine in ax.spines.values():
            spine.set_color("#2e394d")

    out_png.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(str(out_png), facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_png
