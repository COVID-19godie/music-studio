"""ULTIMATE PROOF: Real human singing (GTSinger 《大鱼》) -> extract EXACT real F0 + phoneme timing
-> drive white-box Qixuan DiffSinger ONNX (dsvariance + acoustic 36-step + NSF-HiFiGAN 2025.02).

Produces loudness-matched side-by-side A/B:
  - sessions/dayu_ab/original_human.mp3
  - sessions/dayu_ab/diffsinger_driven.mp3
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pyworld as pw
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.visualize import render_spectrum_png

DAYU_WAV = ROOT / "examples" / "gtsinger_dayu" / "0000.wav"
DAYU_JSON = ROOT / "examples" / "gtsinger_dayu" / "0000.json"

VB_DIR = ROOT / "voicebanks" / "qixuan_diffsinger" / "Qixuan_v2.7.0_DiffSinger_OpenUtau"
VAR_DIR = VB_DIR / "dsvariance"
V_LING = VAR_DIR / "0102_qixuan_muon1_multivar.qixuan.linguistic.onnx"
V_PRED = VAR_DIR / "0102_qixuan_muon1_multivar.qixuan.variance.onnx"
V_PHONES = VAR_DIR / "0102_qixuan_muon1_multivar.phonemes.json"
V_LANGS = VAR_DIR / "0102_qixuan_muon1_multivar.languages.json"

AC_ONNX = VB_DIR / "0101_qixuan_muon1_acoustic.qixuan.onnx"
AC_PHONES = VB_DIR / "0101_qixuan_muon1_acoustic.phonemes.json"
AC_LANGS = VB_DIR / "0101_qixuan_muon1_acoustic.languages.json"
VOCODER_ONNX = Path.home() / "Documents" / "OpenUtau" / "Dependencies" / "pc_nsf_hifigan_44.1k_hop512_128bin_2025.02.onnx"

SR = 44100
HOP = 512
FRAME_SEC = HOP / SR


def _map_ph(ph: str, ac_phones: dict[str, int]) -> tuple[str, str]:
    p = ph.strip()
    if p in ("SP", "AP", "<AP>", "<SP>", "sil", "sp", "pau", ""):
        return ("AP" if "AP" in p else "SP"), ""
    cand = f"zh/{p}"
    if cand in ac_phones:
        return cand, "zh"
    # Common GTSinger -> OpenVPI zh alias fallbacks
    aliases = {
        "zh/e": "zh/e",
        "zh/v": "zh/v",
        "zh/u": "zh/u",
        "zh/i": "zh/i",
        "zh/ir": "zh/ir",
        "zh/ix": "zh/ix",
        "zh/iz": "zh/iz",
    }
    if cand in aliases and aliases[cand] in ac_phones:
        return aliases[cand], "zh"
    if p in ac_phones:
        return p, "zh"
    print(f"  [WARN] unknown phoneme '{ph}' -> fallback 'zh/e'")
    return "zh/e", "zh"


def main() -> None:
    ac_phones = json.loads(AC_PHONES.read_text(encoding="utf-8"))
    ac_langs = json.loads(AC_LANGS.read_text(encoding="utf-8"))
    v_phones = json.loads(V_PHONES.read_text(encoding="utf-8"))
    v_langs = json.loads(V_LANGS.read_text(encoding="utf-8"))

    # 1. Load real studio human vocal 《大鱼》
    sr_in, raw = wavfile.read(str(DAYU_WAV))
    mono = (raw.mean(axis=1) if raw.ndim > 1 else raw).astype(np.float64)
    if np.max(np.abs(mono)) > 1.0:
        mono /= 32768.0
    if sr_in != SR:
        n_new = int(round(len(mono) * SR / sr_in))
        mono = np.interp(np.linspace(0, 1, n_new), np.linspace(0, 1, len(mono)), mono)
    dur_sec = len(mono) / SR

    # 2. Extract REAL exact human F0 curve via WORLD Harvest
    print(f"Step 1/4: Extracting REAL human F0 from 《大鱼》 ({dur_sec:.2f}s, sr={SR})...")
    f0_raw, t_raw = pw.harvest(mono, SR, frame_period=5.0, f0_floor=80.0, f0_ceil=750.0)
    voiced = f0_raw > 55.0
    midi_raw = np.zeros_like(f0_raw)
    midi_raw[voiced] = 69.0 + 12.0 * np.log2(f0_raw[voiced] / 440.0)
    idx_all = np.arange(len(f0_raw))
    midi_interp = np.interp(idx_all, idx_all[voiced], midi_raw[voiced]) if np.any(voiced) else np.full_like(f0_raw, 60.0)

    # Shift key UP +12 semitones if original Alto sits low for Qixuan (check avg MIDI)
    avg_m = float(np.mean(midi_raw[voiced])) if np.any(voiced) else 60.0
    shift = 12.0 if avg_m < 59.0 else 0.0
    print(f"  Real singer avg MIDI={avg_m:.1f}, applying key shift={shift:+.0f} semitones for Qixuan register")

    # 3. Parse EXACT real phoneme timestamps from GTSinger 0000.json
    words = json.loads(DAYU_JSON.read_text(encoding="utf-8"))
    print("  Lyrics:", "".join(w["word"] for w in words))
    ph_names: list[str] = []
    ph_lang_names: list[str] = []
    ph_durs: list[int] = []
    cur_frame = 0
    for w in words:
        for ph, t0, t1 in zip(w["ph"], w["ph_start"], w["ph_end"]):
            f_start = int(round(float(t0) / FRAME_SEC))
            f_end = int(round(float(t1) / FRAME_SEC))
            if f_start > cur_frame:
                ph_names.append("SP")
                ph_lang_names.append("")
                ph_durs.append(f_start - cur_frame)
                cur_frame = f_start
            dur_f = max(2, f_end - cur_frame)
            mapped_ph, mapped_lang = _map_ph(ph, ac_phones)
            if mapped_ph not in v_phones:
                mapped_ph = "SP"
                mapped_lang = ""
            ph_names.append(mapped_ph)
            ph_lang_names.append(mapped_lang)
            ph_durs.append(dur_f)
            cur_frame += dur_f

    # Pad trailing silence to match exact wav duration
    target_frames = max(cur_frame, int(round(dur_sec / FRAME_SEC)))
    if target_frames > cur_frame:
        ph_names.append("SP")
        ph_lang_names.append("")
        ph_durs.append(target_frames - cur_frame)

    n_frames = sum(ph_durs)
    t_grid = np.arange(n_frames, dtype=np.float64) * FRAME_SEC
    midi_grid = (np.interp(t_grid, t_raw, midi_interp) + shift).astype(np.float32)
    f0_hz_grid = (440.0 * (2.0 ** ((midi_grid - 69.0) / 12.0))).astype(np.float32)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)

    print(f"Step 2/4: Predicting dsvariance ({len(ph_names)} real aligned phonemes, {n_frames} frames)...")
    v_tok = np.array([[v_phones[p] for p in ph_names]], dtype=np.int64)
    v_lng = np.array([[v_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    v_ling = ort.InferenceSession(str(V_LING), providers=["CPUExecutionProvider"])
    v_enc, _ = v_ling.run(["encoder_out", "x_masks"], {"tokens": v_tok, "languages": v_lng, "ph_dur": ph_dur_arr})
    v_pred = ort.InferenceSession(str(V_PRED), providers=["CPUExecutionProvider"])
    zeros_f = np.zeros((1, n_frames), dtype=np.float32)
    breath_pred, voice_pred = v_pred.run(
        ["breathiness_pred", "voicing_pred"],
        {
            "encoder_out": v_enc,
            "ph_dur": ph_dur_arr,
            "pitch": midi_grid[None, :],
            "breathiness": zeros_f,
            "voicing": zeros_f,
            "retake": np.ones((1, n_frames, 2), dtype=bool),
            "steps": np.array(16, dtype=np.int64),
        },
    )

    print("Step 3/4: Running Qixuan acoustic diffusion (steps=36) driven by REAL singer timing + F0...")
    a_tok = np.array([[ac_phones[p] for p in ph_names]], dtype=np.int64)
    a_lng = np.array([[ac_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    ac_sess = ort.InferenceSession(str(AC_ONNX), providers=["CPUExecutionProvider"])
    mel = ac_sess.run(
        ["mel"],
        {
            "tokens": a_tok,
            "languages": a_lng,
            "durations": ph_dur_arr,
            "f0": f0_hz_grid[None, :],
            "breathiness": breath_pred.astype(np.float32),
            "voicing": voice_pred.astype(np.float32),
            "gender": np.zeros((1, n_frames), dtype=np.float32),
            "velocity": np.ones((1, n_frames), dtype=np.float32),
            "depth": np.array(0.6, dtype=np.float32),
            "steps": np.array(36, dtype=np.int64),
        },
    )[0]

    print("Step 4/4: Running NSF-HiFiGAN 2025.02 vocoder...")
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])
    wav_ds = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz_grid[None, :]})[0][0].astype(np.float32)

    out_dir = ROOT / "sessions" / "dayu_ab"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Loudness-match BOTH to RMS = 0.16 for a 100% fair A/B comparison!
    for name, arr in (("original_human", mono.astype(np.float32)), ("diffsinger_driven", wav_ds)):
        rms = float(np.sqrt(np.mean(arr * arr)) + 1e-8)
        norm = arr * min(10.0, 0.16 / rms)
        pk = float(np.max(np.abs(norm)))
        if pk > 0.88:
            norm *= 0.88 / pk
        wavfile.write(str(out_dir / f"{name}.wav"), SR, np.clip(norm * 32767.0, -32768, 32767).astype(np.int16))
        print(f"  Saved {name}.wav  peak={np.max(np.abs(norm)):.3f} rms={np.sqrt(np.mean(norm**2)):.3f}")

    render_spectrum_png(out_dir / "diffsinger_driven.wav", out_dir / "preview_spectrum_driven.png", "Da Yu — Real Human F0+Timing Driven DiffSinger")
    print("DONE!")


if __name__ == "__main__":
    main()
