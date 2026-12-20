"""DiffSinger v3 driven by GTSinger 《大鱼》 — fixes BOTH '淹没' rushing and raspy/breathy tone:
1. VOWEL-ANCHORED PREUTTERANCE TIMING (pro UTAU/DiffSinger rule):
   Clamping 'm' from 356ms -> 116ms previously pulled the vowel 'uo' 240ms EARLY (抢拍)!
   Now we anchor the vowel onset to the EXACT real human vowel timestamp (`ph_start[1]`),
   so the trimmed consonant leads smoothly INTO the beat!
2. SILKY, NON-RASPY TONE:
   Softens `breathiness_pred` by -10 dB and lifts `voicing_pred` slightly (+4 dB, clamped <= -12 dB)
   with neutral `velocity=1.0` to eliminate husky/sandpaper hiss.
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
    "zh/h": 12, "zh/l": 9, "zh/w": 8, "zh/sh": 13, "zh/j": 11, "zh/y": 8, "zh/m": 11,
}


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

    # VOWEL-ANCHORED alignment: keep exact real vowel start times!
    ph_names: list[str] = []
    ph_lang_names: list[str] = []
    ph_durs: list[int] = []
    cur_frame = 0

    for w in words:
        word_str = w["word"].strip()
        f_w_start = int(round(float(w["start_time"]) / FRAME_SEC))
        f_w_end = int(round(float(w["end_time"]) / FRAME_SEC))

        if word_str in ("<AP>", "AP", "<SP>", "SP", ""):
            if f_w_start > cur_frame:
                ph_names.append("SP")
                ph_lang_names.append("")
                ph_durs.append(f_w_start - cur_frame)
                cur_frame = f_w_start
            dur_f = max(4, f_w_end - cur_frame)
            ph_names.append("AP" if "AP" in word_str else "SP")
            ph_lang_names.append("")
            ph_durs.append(dur_f)
            cur_frame += dur_f
            continue

        c_ph, v_ph = WORD_PHONES[word_str]
        # Anchor vowel onset to REAL human vowel timestamp!
        if len(w["ph"]) == 2:
            f_v_start = int(round(float(w["ph_start"][1]) / FRAME_SEC))
            raw_c = f_v_start - f_w_start
            c_len = int(np.clip(raw_c, 4, CONS_MAX_FRAMES.get(c_ph, 10)))
            f_c_start = max(cur_frame, f_v_start - c_len)
        else:
            # Word had no explicit consonant in GTSinger (w/u, y/ie, y/ian)
            f_v_start = f_w_start + 6
            c_len = 6
            f_c_start = max(cur_frame, f_v_start - c_len)

        # If there's extra gap before trimmed consonant (like '没'!), extend previous vowel smoothly!
        if f_c_start > cur_frame:
            if ph_names and ph_names[-1] not in ("SP", "AP"):
                ph_durs[-1] += (f_c_start - cur_frame)
            else:
                ph_names.append("SP")
                ph_lang_names.append("")
                ph_durs.append(f_c_start - cur_frame)
            cur_frame = f_c_start

        actual_c = max(3, min(c_len, f_w_end - cur_frame - 3))
        actual_v = max(3, f_w_end - (cur_frame + actual_c))
        ph_names.extend([c_ph, v_ph])
        ph_lang_names.extend(["zh", "zh"])
        ph_durs.extend([actual_c, actual_v])
        cur_frame += actual_c + actual_v

    target_frames = max(cur_frame, int(round(dur_sec / FRAME_SEC)))
    if target_frames > cur_frame:
        ph_names.append("SP")
        ph_lang_names.append("")
        ph_durs.append(target_frames - cur_frame)

    n_frames = sum(ph_durs)
    t_grid = np.arange(n_frames, dtype=np.float64) * FRAME_SEC
    midi_grid = (np.interp(t_grid, t_raw, midi_interp) + 5.0).astype(np.float32)
    f0_hz_grid = (440.0 * (2.0 ** ((midi_grid - 69.0) / 12.0))).astype(np.float32)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)

    v_ling = ort.InferenceSession(str(V_LING), providers=["CPUExecutionProvider"])
    v_pred = ort.InferenceSession(str(V_PRED), providers=["CPUExecutionProvider"])
    ac_sess = ort.InferenceSession(str(AC_ONNX), providers=["CPUExecutionProvider"])
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])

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

    # Anti-raspy polish: lower breathiness by -10 dB, lift voicing slightly for clean silky tone
    breath_clean = np.clip(breath_pred - 10.0, -96.0, -25.0).astype(np.float32)
    voice_clean = np.clip(voice_pred + 3.5, -96.0, -12.0).astype(np.float32)
    print(f"  breathiness: {breath_pred.mean():.1f} -> {breath_clean.mean():.1f} dB")
    print(f"  voicing    : {voice_pred.mean():.1f} -> {voice_clean.mean():.1f} dB")

    a_tok = np.array([[ac_phones[p] for p in ph_names]], dtype=np.int64)
    a_lng = np.array([[ac_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    mel = ac_sess.run(
        ["mel"],
        {
            "tokens": a_tok,
            "languages": a_lng,
            "durations": ph_dur_arr,
            "f0": f0_hz_grid[None, :],
            "breathiness": breath_clean,
            "voicing": voice_clean,
            "gender": np.zeros((1, n_frames), dtype=np.float32),
            "velocity": np.ones((1, n_frames), dtype=np.float32),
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

    out_dir = ROOT / "sessions" / "dayu_ab"
    out_wav = out_dir / "diffsinger_v3_silky.wav"
    wavfile.write(str(out_wav), SR, np.clip(wav * 32767.0, -32768, 32767).astype(np.int16))
    print(f"Saved {out_wav}  peak={np.max(np.abs(wav)):.3f}  rms={np.sqrt(np.mean(wav**2)):.3f}")


if __name__ == "__main__":
    main()
