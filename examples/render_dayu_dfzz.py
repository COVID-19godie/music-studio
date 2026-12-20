"""东方栀子 Era DiffSinger (2026.10.13) on the EXACT SAME GTSinger 《大鱼》 vowel-anchored blueprint.
Renders `normal`, `soft`, and `shallow` speaker embeddings for an apples-to-apples A/B comparison
with pluggable `engine/vocal_fx.py` (restrained `vocal_plate`).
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

from engine.vocal_fx import apply_vocal_fx

DAYU_WAV = ROOT / "examples" / "gtsinger_dayu" / "0000.wav"
DAYU_JSON = ROOT / "examples" / "gtsinger_dayu" / "0000.json"

DFZZ = ROOT / "voicebanks" / "dfzz_era" / "DongFangZhiZi_Era_DiffSinger_CE_26.10.13"
AC_ONNX = DFZZ / "acoustic.onnx"
AC_PHONES = DFZZ / "phonemes.json"
AC_LANGS = DFZZ / "languages.json"

VAR_ASSETS = DFZZ / "variance_assets" / "variance_assets"
V_LING = VAR_ASSETS / "linguistic.onnx"
V_PRED = VAR_ASSETS / "variance.onnx"
V_PHONES = VAR_ASSETS / "phonemes.json"
V_LANGS = VAR_ASSETS / "languages.json"
VOCODER_ONNX = Path.home() / "Documents" / "OpenUtau" / "Dependencies" / "pc_nsf_hifigan_44.1k_hop512_128bin_2025.02.onnx"

SR = 44100
HOP = 512
FRAME_SEC = HOP / SR
LANG_ZH = 4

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
CONS_MAX: dict[str, int] = {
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

    # Vowel-anchored alignment (keeps exact real human beat timestamps!)
    ph_names: list[str] = []
    ph_lang_names: list[str] = []
    ph_durs: list[int] = []
    word_div: list[int] = []
    word_dur: list[int] = []
    cur_frame = 0

    for w in words:
        ws = w["word"].strip()
        f_w_start = int(round(float(w["start_time"]) / FRAME_SEC))
        f_w_end = int(round(float(w["end_time"]) / FRAME_SEC))
        if ws in ("<AP>", "AP", "<SP>", "SP", ""):
            if f_w_start > cur_frame:
                gap = f_w_start - cur_frame
                ph_names.append("SP"); ph_lang_names.append(""); ph_durs.append(gap)
                word_div.append(1); word_dur.append(gap); cur_frame = f_w_start
            df = max(4, f_w_end - cur_frame)
            ph_names.append("AP" if "AP" in ws else "SP"); ph_lang_names.append(""); ph_durs.append(df)
            word_div.append(1); word_dur.append(df); cur_frame += df
            continue

        c_ph, v_ph = WORD_PHONES[ws]
        if len(w["ph"]) == 2:
            f_v_start = int(round(float(w["ph_start"][1]) / FRAME_SEC))
            c_len = int(np.clip(f_v_start - f_w_start, 4, CONS_MAX.get(c_ph, 10)))
            f_c_start = max(cur_frame, f_v_start - c_len)
        else:
            f_v_start = f_w_start + 6
            c_len = 6
            f_c_start = max(cur_frame, f_v_start - c_len)

        if f_c_start > cur_frame:
            gap = f_c_start - cur_frame
            if ph_names and ph_names[-1] not in ("SP", "AP"):
                ph_durs[-1] += gap
                word_dur[-1] += gap
            else:
                ph_names.append("SP"); ph_lang_names.append(""); ph_durs.append(gap)
                word_div.append(1); word_dur.append(gap)
            cur_frame = f_c_start

        actual_c = max(3, min(c_len, f_w_end - cur_frame - 3))
        actual_v = max(3, f_w_end - (cur_frame + actual_c))
        ph_names.extend([c_ph, v_ph])
        ph_lang_names.extend(["zh", "zh"])
        ph_durs.extend([actual_c, actual_v])
        word_div.append(2)
        word_dur.append(actual_c + actual_v)
        cur_frame += actual_c + actual_v

    target_frames = max(cur_frame, int(round(dur_sec / FRAME_SEC)))
    if target_frames > cur_frame:
        gap = target_frames - cur_frame
        ph_names.append("SP"); ph_lang_names.append(""); ph_durs.append(gap)
        word_div.append(1); word_dur.append(gap)

    n_frames = sum(ph_durs)
    t_grid = np.arange(n_frames, dtype=np.float64) * FRAME_SEC
    midi_grid = np.interp(t_grid, t_raw, midi_interp).astype(np.float32)
    f0_hz_grid = (440.0 * (2.0 ** ((midi_grid - 69.0) / 12.0))).astype(np.float32)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)
    v_tok = np.array([[v_phones[p] for p in ph_names]], dtype=np.int64)
    v_lng = np.array([[v_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    a_tok = np.array([[ac_phones[p] for p in ph_names]], dtype=np.int64)
    a_lng = np.array([[ac_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)

    v_ling = ort.InferenceSession(str(V_LING), providers=["CPUExecutionProvider"])
    v_enc, _ = v_ling.run(
        ["encoder_out", "x_masks"],
        {
            "tokens": v_tok,
            "languages": v_lng,
            "word_div": np.array([word_div], dtype=np.int64),
            "word_dur": np.array([word_dur], dtype=np.int64),
        },
    )
    v_pred = ort.InferenceSession(str(V_PRED), providers=["CPUExecutionProvider"])
    ac_sess = ort.InferenceSession(str(AC_ONNX), providers=["CPUExecutionProvider"])
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])
    out_dir = ROOT / "sessions" / "dayu_ab"

    for mode in ("normal", "soft"):
        emb_ac = np.fromfile(str(DFZZ / f"dongfangzhizi-era-{mode}.emb"), dtype=np.float32)
        emb_var = np.fromfile(str(DFZZ / "dsvariance" / f"dongfangzhizi-era-{mode}.emb"), dtype=np.float32)
        spk_ac = np.tile(emb_ac[None, None, :], (1, n_frames, 1)).astype(np.float32)
        spk_var = np.tile(emb_var[None, None, :], (1, n_frames, 1)).astype(np.float32)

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
        print(f"[dfzz_{mode}] breath={breath_pred.mean():.1f} voice={voice_pred.mean():.1f} tension={tension_pred.mean():.2f}")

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
                "depth": np.array(0.7, dtype=np.float32),
                "steps": np.array(40, dtype=np.int64),
            },
        )[0]
        wav = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz_grid[None, :]})[0][0].astype(np.float32)
        rms = float(np.sqrt(np.mean(wav * wav)) + 1e-8)
        wav = wav * min(10.0, 0.16 / rms)
        pk = float(np.max(np.abs(wav)))
        if pk > 0.88:
            wav *= 0.88 / pk

        plate = apply_vocal_fx(wav, SR, preset="vocal_plate")
        wavfile.write(str(out_dir / f"dfzz_{mode}_dry.wav"), SR, np.clip(wav * 32767.0, -32768, 32767).astype(np.int16))
        wavfile.write(str(out_dir / f"dfzz_{mode}_plate.wav"), SR, np.clip(plate * 32767.0, -32768, 32767).astype(np.int16))
        print(f"Saved dfzz_{mode}_dry.wav & dfzz_{mode}_plate.wav")


if __name__ == "__main__":
    main()
