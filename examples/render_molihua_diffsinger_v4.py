"""DiffSinger v4 — COMPLETE 5-stage white-box Mandarin pipeline:
  Score (smooth legato, single natural breath AP between phrases)
  -> dsdur (human consonant/vowel timing, scaled to lock exactly to piano beat grid)
  -> dspitch (human singing pitch contour, glides, scoops, natural vibrato)
  -> dsvariance (human breathiness & voicing dB curves)
  -> acoustic (36-step diffusion)
  -> NSF-HiFiGAN 2025.02 vocoder
  -> RMS-balanced crisp DSP mix with MuseScore_General.sf2 piano.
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

DUR_DIR = VB_DIR / "dsdur"
D_LING = DUR_DIR / "0102_qixuan_newdict_dur.qixuan.linguistic.onnx"
D_PRED = DUR_DIR / "0102_qixuan_newdict_dur.qixuan.dur.onnx"
D_PHONES = DUR_DIR / "0102_qixuan_newdict_dur.phonemes.json"
D_LANGS = DUR_DIR / "0102_qixuan_newdict_dur.languages.json"

PITCH_DIR = VB_DIR / "dspitch"
P_LING = PITCH_DIR / "0102_qixuan_muon1_pitch.qixuan.linguistic.onnx"
P_PRED = PITCH_DIR / "0102_qixuan_muon1_pitch.qixuan.pitch.onnx"
P_PHONES = PITCH_DIR / "0102_qixuan_muon1_pitch.phonemes.json"
P_LANGS = PITCH_DIR / "0102_qixuan_muon1_pitch.languages.json"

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


def main() -> None:
    d_phones = json.loads(D_PHONES.read_text(encoding="utf-8"))
    d_langs = json.loads(D_LANGS.read_text(encoding="utf-8"))
    p_phones = json.loads(P_PHONES.read_text(encoding="utf-8"))
    p_langs = json.loads(P_LANGS.read_text(encoding="utf-8"))
    v_phones = json.loads(V_PHONES.read_text(encoding="utf-8"))
    v_langs = json.loads(V_LANGS.read_text(encoding="utf-8"))
    a_phones = json.loads(AC_PHONES.read_text(encoding="utf-8"))
    a_langs = json.loads(AC_LANGS.read_text(encoding="utf-8"))

    bpm = 78.0
    beat_sec = 60.0 / bpm

    # REAL 《茉莉花》 melodic phrasing & rhythm:
    # 好(1.0) | 一(0.5) 朵(0.5) 美(1.0) 丽(1.0) | 的(0.5) 茉(0.5) 莉(1.0) 花——(2.0)
    score: list[tuple[float, float | None, str]] = [
        (0.35, None, "SP"),
        (1.00, 64.0, "hao"),      # 好—— (E4)
        (0.10, None, "SP"),       # Gentle breath separation after "好"
        (0.50, 64.0, "yi"),       # 一 (E4)
        (0.50, 67.0, "duo"),      # 朵 (G4)
        (1.00, 69.0, "mei"),      # 美 (A4)
        (1.00, 72.0, "li"),       # 丽—— (C5, stretched!)
        (0.50, 72.0, "de"),       # 的 (C5)
        (0.50, 69.0, "mo"),       # 茉 (A4)
        (1.00, 67.0, "li"),       # 莉 (G4)
        (2.00, 67.0, "hua"),      # 花—— (G4)
        (0.45, None, "AP"),       # Natural inhale breath between lines
        (1.00, 64.0, "hao"),      # 好—— (E4)
        (0.10, None, "SP"),
        (0.50, 64.0, "yi"),       # 一 (E4)
        (0.50, 67.0, "duo"),      # 朵 (G4)
        (1.00, 69.0, "mei"),      # 美 (A4)
        (1.00, 72.0, "li"),       # 丽—— (C5, stretched!)
        (0.50, 72.0, "de"),       # 的 (C5)
        (0.50, 69.0, "mo"),       # 茉 (A4)
        (1.00, 67.0, "li"),       # 莉 (G4)
        (1.00, 69.0, "hua"),      # 花 (A4)
        (1.80, 64.0, "a"),        # 啊—— (E4)
        (0.50, None, "SP"),
    ]

    ph_names: list[str] = []
    ph_lang_names: list[str] = []
    ph_midi: list[int] = []
    word_div: list[int] = []
    word_dur: list[int] = []
    note_midi: list[float] = []
    note_rest: list[bool] = []
    frame_base_pitch: list[float] = []

    last_pitch = 64.0
    for dur_b, pitch, tok in score:
        frames = max(8, int(round((dur_b * beat_sec) / FRAME_SEC)))
        if pitch is None:
            ph_names.append(tok)
            ph_lang_names.append("")
            ph_midi.append(int(round(last_pitch)))
            word_div.append(1)
            word_dur.append(frames)
            note_midi.append(last_pitch)
            note_rest.append(True)
            frame_base_pitch.extend([last_pitch] * frames)
        else:
            last_pitch = float(pitch)
            phs = PINYIN_TO_PHONES[tok]
            for ph in phs:
                ph_names.append(ph)
                ph_lang_names.append("zh")
                ph_midi.append(int(round(pitch)))
            word_div.append(len(phs))
            word_dur.append(frames)
            note_midi.append(float(pitch))
            note_rest.append(False)
            frame_base_pitch.extend([float(pitch)] * frames)

    # 1. dsdur -> REAL human consonant/vowel timing!
    print("Step 1/5: Predicting human consonant/vowel timing via dsdur ONNX...")
    d_tok_arr = np.array([[d_phones[p] for p in ph_names]], dtype=np.int64)
    d_lng_arr = np.array([[d_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    d_ling_sess = ort.InferenceSession(str(D_LING), providers=["CPUExecutionProvider"])
    d_enc, d_mask = d_ling_sess.run(
        ["encoder_out", "x_masks"],
        {
            "tokens": d_tok_arr,
            "languages": d_lng_arr,
            "word_div": np.array([word_div], dtype=np.int64),
            "word_dur": np.array([word_dur], dtype=np.int64),
        },
    )
    d_pred_sess = ort.InferenceSession(str(D_PRED), providers=["CPUExecutionProvider"])
    raw_ph_dur = d_pred_sess.run(
        ["ph_dur_pred"],
        {
            "encoder_out": d_enc,
            "x_masks": d_mask,
            "ph_midi": np.array([ph_midi], dtype=np.int64),
        },
    )[0][0]

    # Scale each word's predicted phoneme durations to fit EXACTLY inside word_dur (stays locked to beat!)
    # CRITICAL FIX: clamp consonant duration to natural human range (max 14 frames ≈ 0.16s) so long
    # sustained notes like "花——" NEVER stretch the initial 'h' into a creepy 0.6s silence hole!
    ph_durs: list[int] = []
    pos = 0
    for n_ph, w_frames in zip(word_div, word_dur):
        if n_ph == 1:
            ph_durs.append(int(w_frames))
        else:
            slice_pred = np.maximum(0.5, raw_ph_dur[pos : pos + n_ph].astype(np.float64))
            ratios = slice_pred / slice_pred.sum()
            alloc = np.maximum(3, np.round(ratios * w_frames).astype(np.int64))
            # Clamp initial consonant (h, d, m, l, y) to realistic ~0.06s - 0.15s regardless of note length
            max_cons = min(13, max(4, w_frames // 3))
            alloc[0] = int(np.clip(alloc[0], 4, max_cons))
            alloc[-1] = int(max(3, w_frames - alloc[:-1].sum()))
            ph_durs.extend(int(x) for x in alloc)
        pos += n_ph
    print(f"  fixed dsdur timings (frames): {list(zip(ph_names, ph_durs))}")

    n_frames = sum(ph_durs)
    ph_dur_arr = np.array([ph_durs], dtype=np.int64)
    base_pitch_arr = np.array(frame_base_pitch[:n_frames], dtype=np.float32)

    # 2. dspitch -> REAL human pitch contour & glides!
    print("Step 2/5: Predicting human pitch curve via dspitch ONNX...")
    p_tok_arr = np.array([[p_phones[p] for p in ph_names]], dtype=np.int64)
    p_lng_arr = np.array([[p_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    p_ling_sess = ort.InferenceSession(str(P_LING), providers=["CPUExecutionProvider"])
    p_enc, _ = p_ling_sess.run(["encoder_out", "x_masks"], {"tokens": p_tok_arr, "languages": p_lng_arr, "ph_dur": ph_dur_arr})
    p_pred_sess = ort.InferenceSession(str(P_PRED), providers=["CPUExecutionProvider"])
    pitches_human = p_pred_sess.run(
        ["pitch_pred"],
        {
            "encoder_out": p_enc,
            "ph_dur": ph_dur_arr,
            "note_midi": np.array([note_midi], dtype=np.float32),
            "note_rest": np.array([note_rest], dtype=bool),
            "note_dur": np.array([word_dur], dtype=np.int64),
            "pitch": base_pitch_arr[None, :],
            "expr": np.ones((1, n_frames), dtype=np.float32),
            "retake": np.ones((1, n_frames), dtype=bool),
            "steps": np.array(20, dtype=np.int64),
        },
    )[0][0].astype(np.float32)
    f0_hz = (440.0 * (2.0 ** ((pitches_human - 69.0) / 12.0))).astype(np.float32)

    # 3. dsvariance -> REAL breathiness & voicing dB curves!
    print("Step 3/5: Predicting breathiness & voicing via dsvariance ONNX...")
    v_tok_arr = np.array([[v_phones[p] for p in ph_names]], dtype=np.int64)
    v_lng_arr = np.array([[v_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    v_ling_sess = ort.InferenceSession(str(V_LING), providers=["CPUExecutionProvider"])
    v_enc, _ = v_ling_sess.run(["encoder_out", "x_masks"], {"tokens": v_tok_arr, "languages": v_lng_arr, "ph_dur": ph_dur_arr})
    v_pred_sess = ort.InferenceSession(str(V_PRED), providers=["CPUExecutionProvider"])
    zeros_f = np.zeros((1, n_frames), dtype=np.float32)
    breath_pred, voice_pred = v_pred_sess.run(
        ["breathiness_pred", "voicing_pred"],
        {
            "encoder_out": v_enc,
            "ph_dur": ph_dur_arr,
            "pitch": pitches_human[None, :],
            "breathiness": zeros_f,
            "voicing": zeros_f,
            "retake": np.ones((1, n_frames, 2), dtype=bool),
            "steps": np.array(16, dtype=np.int64),
        },
    )

    # 4. Acoustic diffusion (36 steps)
    print("Step 4/5: Running Qixuan acoustic diffusion (steps=36)...")
    a_tok_arr = np.array([[a_phones[p] for p in ph_names]], dtype=np.int64)
    a_lng_arr = np.array([[a_langs.get(l, 0) for l in ph_lang_names]], dtype=np.int64)
    ac_sess = ort.InferenceSession(str(AC_ONNX), providers=["CPUExecutionProvider"])
    mel = ac_sess.run(
        ["mel"],
        {
            "tokens": a_tok_arr,
            "languages": a_lng_arr,
            "durations": ph_dur_arr,
            "f0": f0_hz[None, :],
            "breathiness": breath_pred.astype(np.float32),
            "voicing": voice_pred.astype(np.float32),
            "gender": np.zeros((1, n_frames), dtype=np.float32),
            "velocity": np.ones((1, n_frames), dtype=np.float32),
            "depth": np.array(0.6, dtype=np.float32),
            "steps": np.array(36, dtype=np.int64),
        },
    )[0]

    # 5. NSF-HiFiGAN 2025.02 vocoder
    print("Step 5/5: Running NSF-HiFiGAN 2025.02 vocoder...")
    voc_sess = ort.InferenceSession(str(VOCODER_ONNX), providers=["CPUExecutionProvider"])
    wav = voc_sess.run(["waveform"], {"mel": mel, "f0": f0_hz[None, :]})[0][0].astype(np.float32)

    out_dir = ROOT / "sessions" / "molihua_diffsinger_v4"
    out_dir.mkdir(parents=True, exist_ok=True)
    v_rms = float(np.sqrt(np.mean(wav * wav)) + 1e-8)
    wav_norm = wav * min(10.0, 0.16 / v_rms)
    peak_v = float(np.max(np.abs(wav_norm)))
    if peak_v > 0.88:
        wav_norm *= 0.88 / peak_v
    vocal_stereo = np.stack([wav_norm, wav_norm], axis=-1)
    wavfile.write(str(out_dir / "vocal_solo.wav"), SR, np.clip(vocal_stereo * 32767.0, -32768, 32767).astype(np.int16))

    # Mix with clean RMS-balanced MuseScore_General.sf2 piano stem
    piano_src = ROOT / "sessions" / "molihua_world" / "piano.wav"
    _, p_data = wavfile.read(str(piano_src))
    p_arr = p_data.astype(np.float32) / 32768.0
    if p_arr.ndim == 1:
        p_arr = np.stack([p_arr, p_arr], axis=-1)
    p_rms = float(np.sqrt(np.mean(p_arr * p_arr)) + 1e-8)
    p_arr = p_arr * min(12.0, 0.08 / p_rms)

    max_len = max(len(vocal_stereo), len(p_arr))
    v_pad = np.pad(vocal_stereo, ((0, max_len - len(vocal_stereo)), (0, 0)))
    p_pad = np.pad(p_arr, ((0, max_len - len(p_arr)), (0, 0)))

    v_proc = process_track_dsp(v_pad, SR, "vocal")
    p_proc = process_track_dsp(p_pad, SR, "accompaniment")
    env = compute_lead_envelope([v_proc], max_len, SR)
    p_ducked = apply_dynamic_ducking(p_proc, env, "accompaniment")

    wet = np.zeros_like(v_proc)
    for delay_s, g in [(0.024, 0.24), (0.043, 0.14), (0.070, 0.08)]:
        d = int(delay_s * SR)
        wet[d:] += g * v_proc[:-d]
    v_final = v_proc * 0.90 + wet * 0.26

    master = master_normalize(v_final + p_ducked, target_rms=0.14, max_peak=0.88)
    master_wav = out_dir / "master.wav"
    wavfile.write(str(master_wav), SR, np.clip(master * 32767.0, -32768, 32767).astype(np.int16))
    render_spectrum_png(master_wav, out_dir / "preview_spectrum.png", "Mo Li Hua — DiffSinger v4 (Full 5-Stage: dsdur+dspitch+dsvariance)")
    print(f"Done! peak={np.max(np.abs(master)):.3f} rms={np.sqrt(np.mean(master**2)):.3f} dur={len(master)/SR:.2f}s")


if __name__ == "__main__":
    main()
