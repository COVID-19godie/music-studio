"""Reusable white-box DiffSinger ONNX vocal renderer (defaults to accepted 东方栀子 Era `soft`).

Supports pluggable voicebanks discovered by `engine/voicebanks.py` and pluggable FX presets
from `engine/vocal_fx.py` (`studio_raw`, `studio_ballad`, `vocal_plate`, etc.).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
from scipy.io import wavfile

from engine.vocal_fx import apply_vocal_fx
from engine.voicebanks import find_voicebank

DEFAULT_VOICEBANK = "dongfangzhizi_era"
DEFAULT_SPEAKER_MODE = "soft"  # normal | soft | shallow
DEFAULT_FX_PRESET = "studio_raw"


def available_speaker_modes(voicebank_id: str = DEFAULT_VOICEBANK) -> list[str]:
    spec = find_voicebank(voicebank_id)
    if not spec:
        return []
    modes: list[str] = []
    for emb in sorted(spec.root.glob("*.emb")):
        stem = emb.stem
        for prefix in ("dongfangzhizi-era-",):
            if stem.startswith(prefix):
                stem = stem[len(prefix) :]
        modes.append(stem)
    return modes


def render_dfzz_phrase(
    ph_names: list[str],
    ph_lang_names: list[str],
    ph_durs: list[int],
    word_div: list[int],
    word_dur: list[int],
    midi_grid: np.ndarray,
    out_wav: Path,
    speaker_mode: str = DEFAULT_SPEAKER_MODE,
    fx_preset: str = DEFAULT_FX_PRESET,
    ref_mono: np.ndarray | None = None,
    diffusion_steps: int = 40,
) -> dict[str, Any]:
    """Render an aligned Mandarin phoneme phrase using 东方栀子 Era DiffSinger + pluggable FX."""
    spec = find_voicebank(DEFAULT_VOICEBANK)
    if spec is None:
        raise RuntimeError("东方栀子 Era voicebank not found under voicebanks/.")
    vocoder_path = spec.resolve_vocoder()
    if vocoder_path is None:
        raise RuntimeError("NSF-HiFiGAN vocoder ONNX not found under ~/Documents/OpenUtau/Dependencies/.")

    dfzz = spec.root
    var_assets = dfzz / "variance_assets" / "variance_assets"
    ac_phones = json.loads((dfzz / "phonemes.json").read_text(encoding="utf-8"))
    ac_langs = json.loads((dfzz / "languages.json").read_text(encoding="utf-8"))
    v_phones = json.loads((var_assets / "phonemes.json").read_text(encoding="utf-8"))
    v_langs = json.loads((var_assets / "languages.json").read_text(encoding="utf-8"))

    n_frames = sum(ph_durs)
    f0_hz_grid = (440.0 * (2.0 ** ((midi_grid - 69.0) / 12.0))).astype(np.float32)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)
    v_tok = np.array([[v_phones[p] for p in ph_names]], dtype=np.int64)
    v_lng = np.array([[v_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    a_tok = np.array([[ac_phones[p] for p in ph_names]], dtype=np.int64)
    a_lng = np.array([[ac_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)

    emb_ac_file = dfzz / f"dongfangzhizi-era-{speaker_mode}.emb"
    emb_var_file = dfzz / "dsvariance" / f"dongfangzhizi-era-{speaker_mode}.emb"
    if not emb_ac_file.exists():
        speaker_mode = DEFAULT_SPEAKER_MODE
        emb_ac_file = dfzz / f"dongfangzhizi-era-{speaker_mode}.emb"
        emb_var_file = dfzz / "dsvariance" / f"dongfangzhizi-era-{speaker_mode}.emb"

    emb_ac = np.fromfile(str(emb_ac_file), dtype=np.float32)
    emb_var = np.fromfile(str(emb_var_file), dtype=np.float32)
    spk_ac = np.tile(emb_ac[None, None, :], (1, n_frames, 1)).astype(np.float32)
    spk_var = np.tile(emb_var[None, None, :], (1, n_frames, 1)).astype(np.float32)

    v_ling = ort.InferenceSession(str(var_assets / "linguistic.onnx"), providers=["CPUExecutionProvider"])
    v_enc, _ = v_ling.run(
        ["encoder_out", "x_masks"],
        {
            "tokens": v_tok,
            "languages": v_lng,
            "word_div": np.array([word_div], dtype=np.int64),
            "word_dur": np.array([word_dur], dtype=np.int64),
        },
    )
    v_pred = ort.InferenceSession(str(var_assets / "variance.onnx"), providers=["CPUExecutionProvider"])
    zf = np.zeros((1, n_frames), dtype=np.float32)
    breath_pred, voice_pred, tension_pred = v_pred.run(
        ["breathiness_pred", "voicing_pred", "tension_pred"],
        {
            "encoder_out": v_enc,
            "ph_dur": ph_dur_arr,
            "pitch": midi_grid[None, :],
            "breathiness": zf,
            "voicing": zf,
            "tension": zf,
            "retake": np.ones((1, n_frames, 3), dtype=bool),
            "spk_embed": spk_var,
            "steps": np.array(16, dtype=np.int64),
        },
    )

    ac_sess = ort.InferenceSession(str(dfzz / "acoustic.onnx"), providers=["CPUExecutionProvider"])
    mel = ac_sess.run(
        ["mel"],
        {
            "tokens": a_tok,
            "languages": a_lng,
            "durations": ph_dur_arr,
            "f0": f0_hz_grid[None, :],
            "breathiness": breath_pred.astype(np.float32),
            "voicing": voice_pred.astype(np.float32),
            "tension": tension_pred.astype(np.float32),
            "gender": np.zeros((1, n_frames), dtype=np.float32),
            "velocity": np.ones((1, n_frames), dtype=np.float32),
            "spk_embed": spk_ac,
            "depth": np.array(spec.max_depth, dtype=np.float32),
            "steps": np.array(diffusion_steps, dtype=np.int64),
        },
    )[0]

    voc_sess = ort.InferenceSession(str(vocoder_path), providers=["CPUExecutionProvider"])
    wav = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz_grid[None, :]})[0][0].astype(np.float32)
    rms = float(np.sqrt(np.mean(wav * wav)) + 1e-8)
    wav *= min(10.0, 0.16 / rms)
    stereo = apply_vocal_fx(wav, spec.sample_rate, preset=fx_preset, ref_mono=ref_mono)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_wav), spec.sample_rate, np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16))
    return {
        "voicebank": spec.id,
        "speaker_mode": speaker_mode,
        "fx_preset": fx_preset,
        "sample_rate": spec.sample_rate,
        "duration_sec": round(len(stereo) / spec.sample_rate, 3),
        "out_wav": str(out_wav),
    }
