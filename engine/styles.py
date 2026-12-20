"""6 built-in musical style presets (no Vocaloid/idol persona)."""
from __future__ import annotations

from typing import Any

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "chinese_traditional": {
        "name": "中国风 (Chinese Traditional)",
        "description": "五声音阶（宫/羽调式），古筝/琵琶拨弦、竹笛/二胡旋律与民乐打击乐。",
        "bpm": 78.0,
        "key": "G",
        "scale": "pentatonic_major",
        "time_sig_num": 4,
        "time_sig_den": 4,
        "suggested_chords": ["G", "Em7", "Cadd9", "Dsus4"],
        "chord_pattern": "arp_updown",
        "drum_pattern": "chinese_perc",
        "tracks": [
            {"name": "Guzheng", "type": "midi", "program": 107, "volume": 0.82, "pan": -0.2, "reverb": 0.32},
            {"name": "Dizi", "type": "midi", "program": 73, "volume": 0.78, "pan": 0.2, "reverb": 0.36},
            {"name": "Strings_Pad", "type": "midi", "program": 48, "volume": 0.52, "pan": 0.0, "reverb": 0.42},
            {"name": "Percussion", "type": "drums", "program": 0, "volume": 0.55, "pan": 0.0, "reverb": 0.22},
        ],
    },
    "classical": {
        "name": "古典 (Classical)",
        "description": "钢琴与弦乐四重奏声部，强调声部平衡、踏板与自然混响空间。",
        "bpm": 88.0,
        "key": "C",
        "scale": "major",
        "time_sig_num": 4,
        "time_sig_den": 4,
        "suggested_chords": ["C", "G", "Am", "F"],
        "chord_pattern": "broken",
        "drum_pattern": None,
        "tracks": [
            {"name": "Grand_Piano", "type": "midi", "program": 0, "volume": 0.88, "pan": -0.1, "reverb": 0.35},
            {"name": "Violin_I", "type": "midi", "program": 40, "volume": 0.74, "pan": -0.35, "reverb": 0.40},
            {"name": "Cello", "type": "midi", "program": 42, "volume": 0.70, "pan": 0.3, "reverb": 0.38},
        ],
    },
    "pop_piano": {
        "name": "流行钢琴 (Pop Piano)",
        "description": "流行钢琴分解和弦 + 温暖贝斯 + 轻鼓组 + 可选纯 DSP 人声哼唱。",
        "bpm": 96.0,
        "key": "C",
        "scale": "major",
        "time_sig_num": 4,
        "time_sig_den": 4,
        "suggested_chords": ["C", "G", "Am", "F"],
        "chord_pattern": "broken",
        "drum_pattern": "pop_basic",
        "tracks": [
            {"name": "Piano", "type": "midi", "program": 0, "volume": 0.84, "pan": -0.12, "reverb": 0.26},
            {"name": "Bass", "type": "midi", "program": 33, "volume": 0.72, "pan": 0.0, "reverb": 0.08},
            {"name": "Drums", "type": "drums", "program": 0, "volume": 0.65, "pan": 0.0, "reverb": 0.14},
            {"name": "Vocal_Hum", "type": "vocal_dsp", "program": 52, "volume": 0.82, "pan": 0.0, "reverb": 0.32},
        ],
    },
    "lofi": {
        "name": "Lo-Fi 轻音乐",
        "description": "七和弦/九和弦电钢琴 + 摇摆感鼓组 + 柔和低音，适合学习/Vlog 背景音。",
        "bpm": 74.0,
        "key": "F",
        "scale": "major",
        "time_sig_num": 4,
        "time_sig_den": 4,
        "suggested_chords": ["Fmaj7", "Em7", "Dm7", "Cmaj7"],
        "chord_pattern": "block",
        "drum_pattern": "lofi_swing",
        "tracks": [
            {"name": "EPiano", "type": "midi", "program": 4, "volume": 0.80, "pan": -0.15, "reverb": 0.30},
            {"name": "Sub_Bass", "type": "midi", "program": 32, "volume": 0.72, "pan": 0.0, "reverb": 0.05},
            {"name": "LoFi_Drums", "type": "drums", "program": 0, "volume": 0.58, "pan": 0.0, "reverb": 0.18},
        ],
    },
    "chiptune_8bit": {
        "name": "8-bit 复古游戏配乐",
        "description": "纯 NumPy 数学波形（方波/三角波/25%脉宽/噪声）合成，零外部音色依赖。",
        "bpm": 138.0,
        "key": "A",
        "scale": "minor",
        "time_sig_num": 4,
        "time_sig_den": 4,
        "suggested_chords": ["Am", "F", "C", "G"],
        "chord_pattern": "arp_up",
        "drum_pattern": "chiptune",
        "tracks": [
            {"name": "Lead_Pulse", "type": "chip", "program": 80, "volume": 0.72, "pan": 0.1, "reverb": 0.08, "waveform": "pulse25"},
            {"name": "Chord_Square", "type": "chip", "program": 80, "volume": 0.52, "pan": -0.25, "reverb": 0.08, "waveform": "square"},
            {"name": "Bass_Triangle", "type": "chip", "program": 38, "volume": 0.70, "pan": 0.0, "reverb": 0.04, "waveform": "triangle"},
        ],
    },
    "ambient_score": {
        "name": "游戏/视频氛围配乐 (Ambient Score)",
        "description": "宽阔弦乐铺底 + 钢琴点缀 + 轻微低音脉冲 + 空灵哼唱，适合分轨 Stems 与情绪切换。",
        "bpm": 68.0,
        "key": "D",
        "scale": "minor",
        "time_sig_num": 4,
        "time_sig_den": 4,
        "suggested_chords": ["Dm9", "Bb", "Fmaj7", "Csus4"],
        "chord_pattern": "block",
        "drum_pattern": "ambient_pulse",
        "tracks": [
            {"name": "Ambient_Pad", "type": "midi", "program": 89, "volume": 0.74, "pan": 0.0, "reverb": 0.55},
            {"name": "Strings_Bed", "type": "midi", "program": 48, "volume": 0.60, "pan": -0.2, "reverb": 0.48},
            {"name": "Felt_Piano", "type": "midi", "program": 0, "volume": 0.72, "pan": 0.18, "reverb": 0.42},
            {"name": "Air_Vocal", "type": "vocal_dsp", "program": 52, "volume": 0.58, "pan": 0.0, "reverb": 0.52},
        ],
    },
}


def get_style(name: str) -> dict[str, Any]:
    return STYLE_PRESETS.get(name, STYLE_PRESETS["pop_piano"])


def list_styles() -> list[dict[str, Any]]:
    return [
        {
            "id": k,
            "name": v["name"],
            "description": v["description"],
            "bpm": v["bpm"],
            "key": v["key"],
            "scale": v["scale"],
        }
        for k, v in STYLE_PRESETS.items()
    ]
