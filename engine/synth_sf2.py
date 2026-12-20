"""FluidSynth + SoundFont (.sf2) offline track renderer."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from engine.midi_io import export_midi
from engine.project import Project, Track

ROOT_DIR = Path(__file__).resolve().parent.parent
SOUNDFONTS_DIR = ROOT_DIR / "soundfonts"


def find_soundfont() -> Path | None:
    """Locate a usable .sf2 soundfont in soundfonts/ or system paths."""
    candidates: list[Path] = []
    if SOUNDFONTS_DIR.exists():
        candidates.extend(sorted(SOUNDFONTS_DIR.glob("*.sf2")))
        candidates.extend(sorted(SOUNDFONTS_DIR.glob("*.SF2")))
    for extra in (
        Path("/opt/homebrew/share/soundfonts"),
        Path("/usr/local/share/soundfonts"),
        Path("/usr/share/sounds/sf2"),
    ):
        if extra.exists():
            candidates.extend(sorted(extra.glob("*.sf2")))
    return candidates[0] if candidates else None


def fluidsynth_available() -> bool:
    return shutil.which("fluidsynth") is not None


def render_sf2_track(
    project: Project,
    track: Track,
    out_wav: Path,
    sf2_path: Path | None = None,
    sample_rate: int | None = None,
) -> Path:
    """Render a single MIDI or drum track via FluidSynth into a stereo WAV."""
    sr = sample_rate or project.sample_rate
    fs_bin = shutil.which("fluidsynth")
    if not fs_bin:
        raise RuntimeError("FluidSynth binary not found. Install via: brew install fluid-synth")
    sf2 = sf2_path or find_soundfont()
    if not sf2 or not sf2.exists():
        raise RuntimeError(
            f"No .sf2 SoundFont found in {SOUNDFONTS_DIR}. Download GeneralUser GS or FluidR3_GM .sf2."
        )

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp_mid = Path(td) / "track.mid"
        # Export with dry mixer volume/pan so mixer.py owns final pan/volume/reverb cleanly
        export_midi(project, tmp_mid, only_track_id=track.id)
        cmd = [
            fs_bin,
            "-ni",
            "-g",
            "0.8",
            "-r",
            str(sr),
            "-F",
            str(out_wav),
            str(sf2),
            str(tmp_mid),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"FluidSynth failed: {res.stderr.strip() or res.stdout.strip()}")
    return out_wav
