"""CHiAKi DiffSinger renderer on the EXACT SAME GTSinger 《大鱼》 vowel-anchored blueprint
for an apples-to-apples A/B comparison against Qixuan & original_human!
Uses pluggable `engine/vocal_fx.py` (`dry` and restrained `vocal_plate`).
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

CK_DIR = ROOT / "voicebanks" / "chiaki_diffsinger" / "Chiaki"
AC_ONNX = CK_DIR / "files" / "acoustic.onnx"
V_LING = CK_DIR / "files" / "linguistic-variance.onnx"
V_PRED = CK_DIR / "files" / "variance.onnx"
PHONES_JSON = CK_DIR / "files" / "phonemes.json"
LANGS_JSON = CK_DIR / "files" / "languages.json"
SPK_EMB_AC = CK_DIR / "embeds" / "chiaki.emb"
SPK_EMB_VAR = CK_DIR / "dsvariance" / "embeds" / "chiaki.emb"
VOCODER_ONNX = CK_DIR / "dsvocoder" / "chiaki_vocoder_2026.12.1.onnx"

SR = 44100
HOP = 512
FRAME_SEC = HOP / SR
LANG_ZH = 14

# Exact CHiAKi Mandarin phoneme decomposition (from dictionary-zh.txt!)
# Returns list of (phoneme, role) where role in ('c', 'v', 'n')
WORD_PHONES: dict[str, list[tuple[str, str]]] = {
    "海": [("zh/h", "c"), ("zh/ai", "v")],
    "浪": [("zh/l", "c"), ("zh/a", "v"), ("zh/ng", "n")],
    "无": [("zh/w", "c"), ("zh/u", "v")],
    "声": [("zh/sh", "c"), ("zh/e", "v"), ("zh/ng", "n")],
    "将": [("zh/j", "c"), ("zh/ia", "v"), ("zh/ng", "n")],
    "夜": [("zh/y", "c"), ("zh/iE", "v")],
    "幕": [("zh/m", "c"), ("zh/u", "v")],
    "深": [("zh/sh", "c"), ("zh/e", "v"), ("zh/N", "n")],
    "淹": [("zh/y", "c"), ("zh/ia", "v"), ("zh/N", "n")],
    "没": [("zh/m", "c"), ("zh/uo", "v")],
}
CONS_MAX: dict[str, int] = {
    "zh/h": 12, "zh/l": 9, "zh/w": 8, "zh/sh": 13, "zh/j": 11, "zh/y": 8, "zh/m": 11,
}


def render_chiaki(shift_st: float = 0.0, tag: str = "chiaki_origkey") -> None:
    phones = json.loads(PHONES_JSON.read_text(encoding="utf-8"))
    emb_ac = np.fromfile(str(SPK_EMB_AC), dtype=np.float32)
    emb_var = np.fromfile(str(SPK_EMB_VAR), dtype=np.float32)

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
    ph_names: list[str] = []
    ph_langs: list[int] = []
    ph_durs: list[int] = []
    cur_frame = 0

    for w in words:
        ws = w["word"].strip()
        f_w_start = int(round(float(w["start_time"]) / FRAME_SEC))
        f_w_end = int(round(float(w["end_time"]) / FRAME_SEC))
        if ws in ("<AP>", "AP", "<SP>", "SP", ""):
            if f_w_start > cur_frame:
                ph_names.append("SP"); ph_langs.append(0); ph_durs.append(f_w_start - cur_frame); cur_frame = f_w_start
            df = max(4, f_w_end - cur_frame)
            ph_names.append("AP" if "AP" in ws else "SP"); ph_langs.append(0); ph_durs.append(df); cur_frame += df
            continue

        parts = WORD_PHONES[ws]
        c_ph = parts[0][0]
        if len(w["ph"]) == 2:
            f_v_start = int(round(float(w["ph_start"][1]) / FRAME_SEC))
            c_len = int(np.clip(f_v_start - f_w_start, 4, CONS_MAX.get(c_ph, 10)))
            f_c_start = max(cur_frame, f_v_start - c_len)
        else:
            f_v_start = f_w_start + 6
            c_len = 6
            f_c_start = max(cur_frame, f_v_start - c_len)

        if f_c_start > cur_frame:
            if ph_names and ph_names[-1] not in ("SP", "AP"):
                ph_durs[-1] += (f_c_start - cur_frame)
            else:
                ph_names.append("SP"); ph_langs.append(0); ph_durs.append(f_c_start - cur_frame)
            cur_frame = f_c_start

        rem = max(len(parts) * 3, f_w_end - cur_frame)
        if len(parts) == 2:
            ac = max(3, min(c_len, rem - 3))
            av = max(3, rem - ac)
            ph_names.extend([parts[0][0], parts[1][0]])
            ph_langs.extend([LANG_ZH, LANG_ZH])
            ph_durs.extend([ac, av])
        else:  # c + v + nasal coda (ng/N)
            ac = max(3, min(c_len, rem - 8))
            an = max(4, min(11, (rem - ac) // 3))
            av = max(3, rem - ac - an)
            ph_names.extend([parts[0][0], parts[1][0], parts[2][0]])
            ph_langs.extend([LANG_ZH, LANG_ZH, LANG_ZH])
            ph_durs.extend([ac, av, an])
        cur_frame += rem

    target_frames = max(cur_frame, int(round(dur_sec / FRAME_SEC)))
    if target_frames > cur_frame:
        ph_names.append("SP"); ph_langs.append(0); ph_durs.append(target_frames - cur_frame)

    n_frames = sum(ph_durs)
    t_grid = np.arange(n_frames, dtype=np.float64) * FRAME_SEC
    midi_grid = (np.interp(t_grid, t_raw, midi_interp) + shift_st).astype(np.float32)
    f0_hz_grid = (440.0 * (2.0 ** ((midi_grid - 69.0) / 12.0))).astype(np.float32)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)
    tok_arr = np.array([[phones[p] for p in ph_names]], dtype=np.int64)
    lng_arr = np.array([ph_langs], dtype=np.int64)

    spk_var_arr = np.tile(emb_var[None, None, :], (1, n_frames, 1)).astype(np.float32)
    spk_ac_arr = np.tile(emb_ac[None, None, :], (1, n_frames, 1)).astype(np.float32)

    print(f"[{tag}] Step 1/3: CHiAKi variance (shift={shift_st:+.0f}st, {len(ph_names)} ph, {n_frames} frames)...")
    v_ling = ort.InferenceSession(str(V_LING), providers=["CPUExecutionProvider"])
    v_enc, _ = v_ling.run(["encoder_out", "x_masks"], {"tokens": tok_arr, "languages": lng_arr, "ph_dur": ph_dur_arr})
    v_pred = ort.InferenceSession(str(V_PRED), providers=["CPUExecutionProvider"])
    zf = np.zeros((1, n_frames), dtype=np.float32)
    breath_pred, tension_pred = v_pred.run(
        ["breathiness_pred", "tension_pred"],
        {
            "encoder_out": v_enc,
            "ph_dur": ph_dur_arr,
            "pitch": midi_grid[None, :],
            "breathiness": zf,
            "tension": zf,
            "retake": np.ones((1, n_frames, 2), dtype=bool),
            "spk_embed": spk_var_arr,
            "steps": np.array(16, dtype=np.int64),
        },
    )
    print(f"  breathiness={breath_pred.mean():.1f}  tension={tension_pred.mean():.2f}")

    print(f"[{tag}] Step 2/3: CHiAKi acoustic diffusion...")
    ac_sess = ort.InferenceSession(str(AC_ONNX), providers=["CPUExecutionProvider"])
    mel = ac_sess.run(
        ["mel"],
        {
            "tokens": tok_arr,
            "languages": lng_arr,
            "durations": ph_dur_arr,
            "f0": f0_hz_grid[None, :],
            "tension": tension_pred.astype(np.float32),
            "breathiness": breath_pred.astype(np.float32),
            "gender": np.zeros((1, n_frames), dtype=np.float32),
            "velocity": np.ones((1, n_frames), dtype=np.float32),
            "spk_embed": spk_ac_arr,
            "depth": np.array(0.3, dtype=np.float32),
            "steps": np.array(40, dtype=np.int64),
        },
    )[0]

    print(f"[{tag}] Step 3/3: CHiAKi vocoder 2026.12.1...")
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])
    wav = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz_grid[None, :]})[0][0].astype(np.float32)

    rms = float(np.sqrt(np.mean(wav * wav)) + 1e-8)
    wav = wav * min(10.0, 0.16 / rms)
    pk = float(np.max(np.abs(wav)))
    if pk > 0.88:
        wav *= 0.88 / pk

    out_dir = ROOT / "sessions" / "dayu_ab"
    wavfile.write(str(out_dir / f"{tag}_dry.wav"), SR, np.clip(wav * 32767.0, -32768, 32767).astype(np.int16))
    plate = apply_vocal_fx(wav, SR, preset="vocal_plate")
    wavfile.write(str(out_dir / f"{tag}_plate.wav"), SR, np.clip(plate * 32767.0, -32768, 32767).astype(np.int16))
    print(f"Saved {tag}_dry.wav & {tag}_plate.wav")


if __name__ == "__main__":
    render_chiaki(0.0, "chiaki_origkey")
