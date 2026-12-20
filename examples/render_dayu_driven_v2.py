"""Crisp DiffSinger v2 driven by GTSinger 《大鱼》:
Fixes all 3 causes of slurring/blurriness found in v1:
1. Uses Qixuan's EXACT native Mandarin phoneme inventory (w/u, y/ie, y/ian, m/uo — no missing glides!).
2. Clamps overly long consonants (m: 356ms -> 125ms, h: 256ms -> 145ms) so attacks snap cleanly.
3. Renders at BOTH original key (0 st) and Qixuan's sweet-spot (+5 st) with 48 diffusion steps + crisp velocity.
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

# Exact Qixuan Mandarin syllable decomposition (matching dsdict-zh.yaml!)
WORD_PHONES: dict[str, list[str]] = {
    "海": ["zh/h", "zh/ai"],
    "浪": ["zh/l", "zh/ang"],
    "无": ["zh/w", "zh/u"],
    "声": ["zh/sh", "zh/eng"],
    "将": ["zh/j", "zh/iang"],
    "夜": ["zh/y", "zh/ie"],
    "幕": ["zh/m", "zh/u"],
    "深": ["zh/sh", "zh/en"],
    "淹": ["zh/y", "zh/ian"],
    "没": ["zh/m", "zh/uo"],
}
CONS_MAX_FRAMES: dict[str, int] = {
    "zh/h": 12, "zh/l": 9, "zh/w": 8, "zh/sh": 13, "zh/j": 11, "zh/y": 8, "zh/m": 10,
}


def render_variant(
    label: str,
    shift_st: float,
    words: list[dict],
    t_raw: np.ndarray,
    midi_interp: np.ndarray,
    dur_sec: float,
    ac_phones: dict,
    ac_langs: dict,
    v_phones: dict,
    v_langs: dict,
    v_ling: ort.InferenceSession,
    v_pred: ort.InferenceSession,
    ac_sess: ort.InferenceSession,
    voc_sess: ort.InferenceSession,
    out_dir: Path,
) -> None:
    ph_names: list[str] = []
    ph_lang_names: list[str] = []
    ph_durs: list[int] = []
    ph_is_cons: list[bool] = []
    cur_frame = 0

    for w in words:
        word_str = w["word"].strip()
        f_start = int(round(float(w["start_time"]) / FRAME_SEC))
        f_end = int(round(float(w["end_time"]) / FRAME_SEC))
        if f_start > cur_frame:
            ph_names.append("SP")
            ph_lang_names.append("")
            ph_durs.append(f_start - cur_frame)
            ph_is_cons.append(False)
            cur_frame = f_start

        w_frames = max(4, f_end - cur_frame)
        if word_str in ("<AP>", "AP"):
            ph_names.append("AP")
            ph_lang_names.append("")
            ph_durs.append(w_frames)
            ph_is_cons.append(False)
            cur_frame += w_frames
            continue
        if word_str in ("<SP>", "SP", ""):
            ph_names.append("SP")
            ph_lang_names.append("")
            ph_durs.append(w_frames)
            ph_is_cons.append(False)
            cur_frame += w_frames
            continue

        phs = WORD_PHONES[word_str]
        c_ph, v_ph = phs[0], phs[1]
        # Use original consonant duration if present, but clamped cleanly so nothing smears!
        if len(w["ph"]) == 2:
            raw_c = int(round((float(w["ph_end"][0]) - float(w["ph_start"][0])) / FRAME_SEC))
        else:
            raw_c = 7
        c_len = int(np.clip(raw_c, 4, min(CONS_MAX_FRAMES.get(c_ph, 10), max(4, w_frames // 3))))
        v_len = max(3, w_frames - c_len)

        ph_names.extend([c_ph, v_ph])
        ph_lang_names.extend(["zh", "zh"])
        ph_durs.extend([c_len, v_len])
        ph_is_cons.extend([True, False])
        cur_frame += c_len + v_len

    target_frames = max(cur_frame, int(round(dur_sec / FRAME_SEC)))
    if target_frames > cur_frame:
        ph_names.append("SP")
        ph_lang_names.append("")
        ph_durs.append(target_frames - cur_frame)
        ph_is_cons.append(False)

    n_frames = sum(ph_durs)
    t_grid = np.arange(n_frames, dtype=np.float64) * FRAME_SEC
    midi_grid = (np.interp(t_grid, t_raw, midi_interp) + shift_st).astype(np.float32)
    f0_hz_grid = (440.0 * (2.0 ** ((midi_grid - 69.0) / 12.0))).astype(np.float32)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)

    # Sharper articulation velocity curve on consonants (1.12 vs 1.00)
    vel_curve = np.ones(n_frames, dtype=np.float32)
    pos = 0
    for d, is_c in zip(ph_durs, ph_is_cons):
        if is_c:
            vel_curve[pos : pos + d] = 1.12
        pos += d

    v_tok = np.array([[v_phones[p] for p in ph_names]], dtype=np.int64)
    v_lng = np.array([[v_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    v_enc, _ = v_ling.run(["encoder_out", "x_masks"], {"tokens": v_tok, "languages": v_lng, "ph_dur": ph_dur_arr})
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
            "steps": np.array(20, dtype=np.int64),
        },
    )

    a_tok = np.array([[ac_phones[p] for p in ph_names]], dtype=np.int64)
    a_lng = np.array([[ac_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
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
            "velocity": vel_curve[None, :],
            "depth": np.array(0.6, dtype=np.float32),
            "steps": np.array(48, dtype=np.int64),
        },
    )[0]

    wav = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz_grid[None, :]})[0][0].astype(np.float32)
    rms = float(np.sqrt(np.mean(wav * wav)) + 1e-8)
    wav = wav * min(10.0, 0.16 / rms)
    pk = float(np.max(np.abs(wav)))
    if pk > 0.88:
        wav *= 0.88 / pk
    out_wav = out_dir / f"{label}.wav"
    wavfile.write(str(out_wav), SR, np.clip(wav * 32767.0, -32768, 32767).astype(np.int16))
    print(f"Saved {label}.wav  shift={shift_st:+.0f}st  peak={np.max(np.abs(wav)):.3f}  rms={np.sqrt(np.mean(wav**2)):.3f}")


def main() -> None:
    ac_phones = json.loads(AC_PHONES.read_text(encoding="utf-8"))
    ac_langs = json.loads(AC_LANGS.read_text(encoding="utf-8"))
    v_phones = json.loads(V_PHONES.read_text(encoding="utf-8"))
    v_langs = json.loads(V_LANGS.read_text(encoding="utf-8"))

    sr_in, raw = wavfile.read(str(DAYU_WAV))
    mono = (raw.mean(axis=1) if raw.ndim > 1 else raw).astype(np.float64)
    if np.max(np.abs(mono)) > 1.0:
        mono /= 32768.0
    if sr_in != SR:
        n_new = int(round(len(mono) * SR / sr_in))
        mono = np.interp(np.linspace(0, 1, n_new), np.linspace(0, 1, len(mono)), mono)
    dur_sec = len(mono) / SR

    f0_raw, t_raw = pw.harvest(mono, SR, frame_period=5.0, f0_floor=80.0, f0_ceil=750.0)
    voiced = f0_raw > 55.0
    midi_raw = np.zeros_like(f0_raw)
    midi_raw[voiced] = 69.0 + 12.0 * np.log2(f0_raw[voiced] / 440.0)
    idx_all = np.arange(len(f0_raw))
    midi_interp = np.interp(idx_all, idx_all[voiced], midi_raw[voiced])

    words = json.loads(DAYU_JSON.read_text(encoding="utf-8"))
    v_ling = ort.InferenceSession(str(V_LING), providers=["CPUExecutionProvider"])
    v_pred = ort.InferenceSession(str(V_PRED), providers=["CPUExecutionProvider"])
    ac_sess = ort.InferenceSession(str(AC_ONNX), providers=["CPUExecutionProvider"])
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])

    out_dir = ROOT / "sessions" / "dayu_ab"
    out_dir.mkdir(parents=True, exist_ok=True)
    render_variant("diffsinger_v2_origkey", 0.0, words, t_raw, midi_interp, dur_sec, ac_phones, ac_langs, v_phones, v_langs, v_ling, v_pred, ac_sess, voc_sess, out_dir)
    render_variant("diffsinger_v2_plus5", 5.0, words, t_raw, midi_interp, dur_sec, ac_phones, ac_langs, v_phones, v_langs, v_ling, v_pred, ac_sess, voc_sess, out_dir)


if __name__ == "__main__":
    main()
