"""Fixed White-box DiffSinger ONNX Mandarin renderer (Qixuan v2.7.0 + dsvariance + NSF-HiFiGAN 2025.02).

Fixes the two bugs from v1:
1. Runs `dsvariance` (linguistic.onnx + variance.onnx) to predict REAL `breathiness` and `voicing`
   curves instead of hard-coding flat (-0.1, 0.0) values that created a harsh noisy brick wall.
2. Balances vocal vs piano by actual RMS before mixing so piano clearly breathes behind the voice.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.dsp_chain import apply_dynamic_ducking, compute_lead_envelope, master_normalize, process_track_dsp
from engine.visualize import render_spectrum_png

VB_DIR = ROOT / "voicebanks" / "qixuan_diffsinger" / "Qixuan_v2.7.0_DiffSinger_OpenUtau"
VAR_DIR = VB_DIR / "dsvariance"
VAR_LING_ONNX = VAR_DIR / "0102_qixuan_muon1_multivar.qixuan.linguistic.onnx"
VAR_PRED_ONNX = VAR_DIR / "0102_qixuan_muon1_multivar.qixuan.variance.onnx"
VAR_PHONES_JSON = VAR_DIR / "0102_qixuan_muon1_multivar.phonemes.json"
VAR_LANGS_JSON = VAR_DIR / "0102_qixuan_muon1_multivar.languages.json"

ACOUSTIC_ONNX = VB_DIR / "0101_qixuan_muon1_acoustic.qixuan.onnx"
AC_PHONES_JSON = VB_DIR / "0101_qixuan_muon1_acoustic.phonemes.json"
AC_LANGS_JSON = VB_DIR / "0101_qixuan_muon1_acoustic.languages.json"
VOCODER_ONNX = Path.home() / "Documents" / "OpenUtau" / "Dependencies" / "pc_nsf_hifigan_44.1k_hop512_128bin_2025.02.onnx"

SR = 44100
HOP = 512
FRAME_SEC = HOP / SR

PINYIN_TO_PHONES: dict[str, list[str]] = {
    "hao": ["zh/h", "zh/ao"],
    "yi":  ["zh/y", "zh/i"],
    "duo": ["zh/d", "zh/uo"],
    "mei": ["zh/m", "zh/ei"],
    "li":  ["zh/l", "zh/i"],
    "de":  ["zh/d", "zh/e"],
    "mo":  ["zh/m", "zh/uo"],
    "hua": ["zh/h", "zh/ua"],
    "a":   ["zh/a"],
}
CONS_FRAMES: dict[str, int] = {
    "zh/h": 9, "zh/y": 6, "zh/d": 6, "zh/m": 8, "zh/l": 7,
}


def main() -> None:
    ac_phones: dict[str, int] = json.loads(AC_PHONES_JSON.read_text(encoding="utf-8"))
    ac_langs: dict[str, int] = json.loads(AC_LANGS_JSON.read_text(encoding="utf-8"))
    var_phones: dict[str, int] = json.loads(VAR_PHONES_JSON.read_text(encoding="utf-8"))
    var_langs: dict[str, int] = json.loads(VAR_LANGS_JSON.read_text(encoding="utf-8"))

    bpm = 78.0
    beat_sec = 60.0 / bpm
    lyrics = [
        (0.0, 1.0, 64, "hao", "好"),
        (1.0, 0.5, 64, "yi",  "一"),
        (1.5, 0.5, 67, "duo", "朵"),
        (2.0, 0.5, 69, "mei", "美"),
        (2.5, 0.5, 72, "li",  "丽"),
        (3.0, 0.5, 72, "de",  "的"),
        (3.5, 0.5, 69, "mo",  "茉"),
        (4.0, 1.0, 67, "li",  "莉"),
        (5.0, 3.0, 67, "hua", "花"),
        (8.0, 1.0, 64, "hao", "好"),
        (9.0, 0.5, 64, "yi",  "一"),
        (9.5, 0.5, 67, "duo", "朵"),
        (10.0, 0.5, 69, "mei", "美"),
        (10.5, 0.5, 72, "li",  "丽"),
        (11.0, 0.5, 72, "de",  "的"),
        (11.5, 0.5, 69, "mo",  "茉"),
        (12.0, 1.0, 67, "li",  "莉"),
        (13.0, 1.0, 69, "hua", "花"),
        (14.0, 2.0, 64, "a",   "啊"),
    ]

    ph_names: list[str] = ["SP"]
    ph_lang_names: list[str] = [""]
    durs: list[int] = [20]
    frame_pitches: list[float] = [64.0] * 20

    prev_pitch = 64.0
    for idx, (b0, dur_b, pitch, py, _hz) in enumerate(lyrics):
        ph_list = PINYIN_TO_PHONES[py]
        note_frames = max(12, int(round((dur_b * beat_sec) / FRAME_SEC)))
        if len(ph_list) == 2:
            c_ph, v_ph = ph_list
            c_len = min(note_frames // 3, CONS_FRAMES.get(c_ph, 7))
            v_len = max(6, note_frames - c_len)
            ph_names.extend([c_ph, v_ph])
            ph_lang_names.extend(["zh", "zh"])
            durs.extend([c_len, v_len])
            glide = np.linspace(prev_pitch, float(pitch), c_len).tolist()
            frame_pitches.extend(glide)
            frame_pitches.extend([float(pitch)] * v_len)
        else:
            ph_names.append(ph_list[0])
            ph_lang_names.append("zh")
            durs.append(note_frames)
            frame_pitches.extend([float(pitch)] * note_frames)

        if idx == 8:
            ph_names.append("AP")
            ph_lang_names.append("")
            durs.append(18)
            frame_pitches.extend([float(pitch)] * 18)
        prev_pitch = float(pitch)

    ph_names.append("SP")
    ph_lang_names.append("")
    durs.append(30)
    frame_pitches.extend([prev_pitch] * 30)

    n_frames = sum(durs)
    pitches = np.array(frame_pitches[:n_frames], dtype=np.float32)

    # Smooth gentle vibrato
    t = np.arange(n_frames, dtype=np.float32) * FRAME_SEC
    pitches_vib = pitches + 0.14 * np.sin(2.0 * np.pi * 5.2 * t)
    f0_hz = (440.0 * (2.0 ** ((pitches_vib - 69.0) / 12.0))).astype(np.float32)

    # 1. Run dsvariance to predict REAL breathiness & voicing curves!
    print("Step 1/3: Predicting real breathiness & voicing via dsvariance ONNX...")
    v_tokens = np.array([[var_phones[p] for p in ph_names]], dtype=np.int64)
    v_langs = np.array([[var_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    ph_dur_arr = np.array([durs], dtype=np.int64)

    ling_sess = ort.InferenceSession(str(VAR_LING_ONNX), providers=["CPUExecutionProvider"])
    enc_out, _xmask = ling_sess.run(
        ["encoder_out", "x_masks"],
        {"tokens": v_tokens, "languages": v_langs, "ph_dur": ph_dur_arr},
    )

    var_sess = ort.InferenceSession(str(VAR_PRED_ONNX), providers=["CPUExecutionProvider"])
    zeros_f = np.zeros((1, n_frames), dtype=np.float32)
    retake_all = np.ones((1, n_frames, 2), dtype=bool)
    breath_pred, voice_pred = var_sess.run(
        ["breathiness_pred", "voicing_pred"],
        {
            "encoder_out": enc_out,
            "ph_dur": ph_dur_arr,
            "pitch": pitches_vib[None, :],
            "breathiness": zeros_f,
            "voicing": zeros_f,
            "retake": retake_all,
            "steps": np.array(12, dtype=np.int64),
        },
    )
    print(f"  breathiness_pred: min={breath_pred.min():.2f} mean={breath_pred.mean():.2f} max={breath_pred.max():.2f}")
    print(f"  voicing_pred    : min={voice_pred.min():.2f} mean={voice_pred.mean():.2f} max={voice_pred.max():.2f}")

    # 2. Run DiffSinger acoustic renderer with REAL predicted curves + 32 diffusion steps
    print("Step 2/3: Running Qixuan acoustic diffusion (steps=32)...")
    a_tokens = np.array([[ac_phones[p] for p in ph_names]], dtype=np.int64)
    a_langs = np.array([[ac_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    ac_sess = ort.InferenceSession(str(ACOUSTIC_ONNX), providers=["CPUExecutionProvider"])
    mel = ac_sess.run(
        ["mel"],
        {
            "tokens": a_tokens,
            "languages": a_langs,
            "durations": ph_dur_arr,
            "f0": f0_hz[None, :],
            "breathiness": breath_pred.astype(np.float32),
            "voicing": voice_pred.astype(np.float32),
            "gender": np.zeros((1, n_frames), dtype=np.float32),
            "velocity": np.ones((1, n_frames), dtype=np.float32),
            "depth": np.array(0.6, dtype=np.float32),
            "steps": np.array(32, dtype=np.int64),
        },
    )[0]
    print(f"  mel: shape={mel.shape} min={mel.min():.2f} mean={mel.mean():.2f} max={mel.max():.2f}")

    # 3. Run NSF-HiFiGAN 2025.02 vocoder
    print("Step 3/3: Running NSF-HiFiGAN 2025.02 vocoder...")
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])
    wav = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz[None, :]})[0][0].astype(np.float32)

    out_dir = ROOT / "sessions" / "molihua_diffsinger_v2"
    out_dir.mkdir(parents=True, exist_ok=True)
    v_rms = float(np.sqrt(np.mean(wav * wav)) + 1e-8)
    wav_norm = wav * min(10.0, 0.16 / v_rms)
    peak_v = float(np.max(np.abs(wav_norm)))
    if peak_v > 0.88:
        wav_norm *= 0.88 / peak_v
    vocal_stereo = np.stack([wav_norm, wav_norm], axis=-1)
    wavfile.write(str(out_dir / "vocal_solo.wav"), SR, np.clip(vocal_stereo * 32767.0, -32768, 32767).astype(np.int16))
    print(f"  vocal_solo: peak={np.max(np.abs(vocal_stereo)):.3f} rms={np.sqrt(np.mean(vocal_stereo**2)):.3f}")

    # Balance piano by REAL RMS so it's warm and clear behind the vocal
    piano_src = ROOT / "sessions" / "molihua_world" / "piano.wav"
    sr_p, p_data = wavfile.read(str(piano_src))
    p_arr = p_data.astype(np.float32) / 32768.0
    if p_arr.ndim == 1:
        p_arr = np.stack([p_arr, p_arr], axis=-1)
    p_rms = float(np.sqrt(np.mean(p_arr * p_arr)) + 1e-8)
    p_arr = p_arr * min(12.0, 0.085 / p_rms)

    max_len = max(len(vocal_stereo), len(p_arr))
    v_pad = np.pad(vocal_stereo, ((0, max_len - len(vocal_stereo)), (0, 0)))
    p_pad = np.pad(p_arr, ((0, max_len - len(p_arr)), (0, 0)))

    v_proc = process_track_dsp(v_pad, SR, "vocal")
    p_proc = process_track_dsp(p_pad, SR, "accompaniment")
    env = compute_lead_envelope([v_proc], max_len, SR)
    p_ducked = apply_dynamic_ducking(p_proc, env, "accompaniment")

    # Clean light early-reflection room reverb on vocal
    wet = np.zeros_like(v_proc)
    for delay_s, g in [(0.022, 0.24), (0.041, 0.14), (0.068, 0.08)]:
        d = int(delay_s * SR)
        wet[d:] += g * v_proc[:-d]
    v_final = v_proc * 0.90 + wet * 0.26

    master = v_final + p_ducked
    master = master_normalize(master, target_rms=0.14, max_peak=0.88)
    master_wav = out_dir / "master.wav"
    wavfile.write(str(master_wav), SR, np.clip(master * 32767.0, -32768, 32767).astype(np.int16))
    render_spectrum_png(master_wav, out_dir / "preview_spectrum.png", "Mo Li Hua — DiffSinger v2 (Real dsvariance + Balanced Piano)")
    print(f"Done! master: peak={np.max(np.abs(master)):.3f} rms={np.sqrt(np.mean(master**2)):.3f} -> {master_wav}")


if __name__ == "__main__":
    main()
