"""Pluggable DiffSinger ONNX voicebank registry.

Automatically discovers any OpenUtau-format DiffSinger voicebank placed under `voicebanks/`
by scanning for `dsconfig.yaml` and optional `dsdur/`, `dspitch/`, `dsvariance/` subfolders.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICEBANKS_DIR = ROOT_DIR / "voicebanks"
OPENUTAU_DEPS_DIR = Path.home() / "Documents" / "OpenUtau" / "Dependencies"


@dataclass
class VoicebankSpec:
    id: str
    root: Path
    acoustic_onnx: Path
    phones_json: Path
    langs_json: Path | None
    vocoder_name: str
    sample_rate: int
    hop_size: int
    max_depth: float
    use_breathiness: bool
    use_voicing: bool
    use_gender: bool
    use_velocity: bool
    use_key_shift: bool
    var_dir: Path | None
    pitch_dir: Path | None
    dur_dir: Path | None

    def resolve_vocoder(self) -> Path | None:
        if OPENUTAU_DEPS_DIR.exists():
            exact = OPENUTAU_DEPS_DIR / f"{self.vocoder_name}.onnx"
            if exact.exists():
                return exact
            any_onnx = sorted(OPENUTAU_DEPS_DIR.glob("*.onnx"))
            if any_onnx:
                return any_onnx[0]
        return None


def discover_voicebanks(base_dir: Path | None = None) -> dict[str, VoicebankSpec]:
    root = base_dir or VOICEBANKS_DIR
    found: dict[str, VoicebankSpec] = {}
    if not root.exists():
        return found

    for cfg_path in sorted(root.rglob("dsconfig.yaml")):
        # Skip sub-module configs inside dsdur / dspitch / dsvariance
        if cfg_path.parent.name in ("dsdur", "dspitch", "dsvariance"):
            continue
        try:
            cfg: dict[str, Any] = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        except Exception:
            continue
        ac_rel = cfg.get("acoustic")
        ph_rel = cfg.get("phonemes")
        if not ac_rel or not ph_rel:
            continue
        ac_path = cfg_path.parent / ac_rel
        ph_path = cfg_path.parent / ph_rel
        if not ac_path.exists() or not ph_path.exists():
            continue

        lng_rel = cfg.get("languages")
        lng_path = (cfg_path.parent / lng_rel) if lng_rel else None
        if lng_path and not lng_path.exists():
            lng_path = None

        vb_id = cfg_path.parent.name.lower()
        found[vb_id] = VoicebankSpec(
            id=vb_id,
            root=cfg_path.parent,
            acoustic_onnx=ac_path,
            phones_json=ph_path,
            langs_json=lng_path,
            vocoder_name=str(cfg.get("vocoder", "pc_nsf_hifigan_44.1k_hop512_128bin_2025.02")),
            sample_rate=int(cfg.get("sample_rate", 44100)),
            hop_size=int(cfg.get("hop_size", 512)),
            max_depth=float(cfg.get("max_depth", 0.6)),
            use_breathiness=bool(cfg.get("use_breathiness_embed", False)),
            use_voicing=bool(cfg.get("use_voicing_embed", False)),
            use_gender=bool(cfg.get("use_gender_embed", True)),
            use_velocity=bool(cfg.get("use_speed_embed", False)),
            use_key_shift=bool(cfg.get("use_key_shift_embed", False)),
            var_dir=(cfg_path.parent / "dsvariance") if (cfg_path.parent / "dsvariance" / "dsconfig.yaml").exists() else None,
            pitch_dir=(cfg_path.parent / "dspitch") if (cfg_path.parent / "dspitch" / "dsconfig.yaml").exists() else None,
            dur_dir=(cfg_path.parent / "dsdur") if (cfg_path.parent / "dsdur" / "dsconfig.yaml").exists() else None,
        )
    return found


def find_voicebank(keyword: str, base_dir: Path | None = None) -> VoicebankSpec | None:
    vbs = discover_voicebanks(base_dir)
    kw = keyword.lower()
    for k, spec in vbs.items():
        if kw in k:
            return spec
    return None
