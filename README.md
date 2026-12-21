# 江城子 · 记梦

![苏轼《江城子》两首新曲的全曲波形，上为记梦，下为低诉](jiangchengzi/cover.png)

> 夜来幽梦忽还乡。小轩窗，正梳妆。

**[▶ 听《记梦》 · 1:45](https://raw.githubusercontent.com/COVID-19godie/music-studio/main/jiangchengzi/song.mp3)　 [▶ 听《自难忘·低诉》 · 1:49](https://raw.githubusercontent.com/COVID-19godie/music-studio/main/jiangchengzi/ballad.mp3)　 [阅读论文 · Zenodo](https://doi.org/10.5281/zenodo.25470811)**

两首歌都唱苏轼的七十个字。听第一遍，可以留意「鬓如霜」之后的四拍。拨弦先停下来，等一个「夜」字把人带入梦里。

### 《记梦》　宋韵拟唱

我们把 99 首《江城子》《江神子》上下阕逐字排齐，比较 6,930 个字位的平仄和入声分布，给笛声和拨弦安排长短。唱到「识」，人声提前收住，剩下的拍子由笛子接走。这是依据词牌和拟音资料写成的当代新曲。

### 《自难忘·低诉》　普通话钢琴版

「不思量」和「小轩窗」隔着半首词，唱的却是同一个上行动机。到了「相顾无言」，伴奏退去。「泪千行」顺势往下唱，让这句话听起来更像独白。

词 · 苏轼　｜　创作 · Zhang Mingge × Music Studio　｜　合成歌声 · 东方栀子 Era DiffSinger

[下载《记梦》](jiangchengzi/song.mp3) · [下载《低诉》](jiangchengzi/ballad.mp3) · [论文 PDF，含谱例和三组声道实验](https://zenodo.org/records/25470811/files/jiangchengzi-expanded.pdf?download=1)

论文扩充版采用 [MITNC-1.0](https://github.com/the-shop/mitnc/blob/main/LICENSE)。音乐录音由作者保留权利。

---

# Music Studio — White-Box Human-AI Co-Creation DAW

An Apple-inspired, white-box music studio where humans and AI co-create editable multi-track MIDI projects, re-orchestrate raw piano MIDIs into **19 modular ensembles** (Symphony, Chinese Traditional, Rock, Punk, Jazz, Synthwave, Cross-Style Fusion, and more), audition edits in **real time via Web Audio**, and plug in controllable **DiffSinger ONNX** singing voices.

> **Philosophy**: Refuse black-box end-to-end audio generation. Keep `MusicIR` + `project.json` + `.mid` + aligned dry stems 100% inspectable, reversible, and editable by both humans and AI agents.

## Highlights

- **Apple-Style Bilingual Studio UI (`frontend/` → `web/dist`)**
  - React 19 + TypeScript + Vite + Tailwind CSS v4 + Lucide icons.
  - Native **Chinese / English (`中 / EN`)** switch (Chinese mode preserves English musical terms) + **Light / Dark** dual theme.
  - **Unified Studio Workspace**: interactive multi-track waveform timeline, drag-select bar range with Loop toolbar, persistent contextual AI composer beneath the timeline, and one-click **A/B compare & Undo**.
- **Zero-Latency L0 + Hot-Swap L1 Preview**
  - Web Audio multi-track engine (`frontend/src/audio/AudioEngine.ts`) drives real-time Volume, Pan, Mute, Solo, Reverb Send, and Loop straight from aligned dry WAV stems.
  - Background single-track FluidSynth re-renders broadcast over WebSocket `/ws/ui` and hot-swap mid-playback.
- **Ensemble Re-Orchestration & Cross-Style Fusion (`engine/orchestrator.py`)**
  - Variable-meter aware (`time_sig_map`, e.g. `6/8 → 3/8 → 6/8`).
  - Exclusive voice separation (`lead` / `arp` / `harmony` / `bass` / `drums`) with cross-bar timing continuity.
  - **89 standalone instrument JSON units** (`presets/instruments/`) + **19 standalone ensemble JSON units** (`presets/ensembles/`) across 6 families — add new styles by dropping a JSON file, zero code changes needed.
  - Custom slot-by-slot fusion (e.g. `erhu` + `guzheng` + symphony strings + rock drums) with automatic original MIDI backup (`original_project.json`).
- **Conductor & Shared Concert Hall (`engine/conductor.py`, `engine/mixer.py`)**
  - Multi-bar raised-cosine CC11 phrase arcs, true legato micro-overlap, 2-bar fade-in entries, `exit_at` 4-act timbral handoff, timpani roll pickups, and natural harp/guzheng ring.
  - Shared FFT diffused concert hall reverb bus + strict 3-tier foreground/midground/background depth separation.
- **External AI Experience Knowledge Base (`knowledge/`)**
  - Structured [`good_patterns.json`](knowledge/good_patterns.json) (DOs) and [`anti_patterns.json`](knowledge/anti_patterns.json) (DON'Ts) captured from direct ear-verified iterations so future AI agents avoid past mistakes.

## Quick Start

```bash
# 1. Start Python daemon (serves API + WebSocket + built web UI at :18924)
uv run uvicorn engine.daemon:app --host 127.0.0.1 --port 18924

# 2. (Optional) Rebuild frontend into web/dist
cd frontend && npm install && npm run build

# 3. Run core tests
uv run python -m pytest -q
```

## AI & Developer Navigation

- [`AGENTS.md`](AGENTS.md) — repository map, APIs, and common commands
- [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md) — architecture principles and ear-verified lessons
- [`PLAN.md`](PLAN.md) — roadmap and milestone log
- [`presets/instruments/AGENTS.md`](presets/instruments/AGENTS.md) · [`presets/ensembles/AGENTS.md`](presets/ensembles/AGENTS.md) · [`knowledge/AGENTS.md`](knowledge/AGENTS.md)
