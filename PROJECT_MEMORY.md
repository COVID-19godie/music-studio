# Project Memory — Music Studio

## User Preferences & Core Principles
- **只要结果，技术细节由 Agent 与 GPT（Codex `gpt-6.3-astra`）商量决策**；用户懂一点图形学，完全不懂乐理，汇报时多用「图形学 / 摄影 / 音乐团队」类比，少堆砌术语。
- **类似图形学 `SceneIR` 的 `MusicIR` 思路**：不要让 LLM 从零盲写大量原始音符。优先把现有音乐（首选 `.mid` / 开源曲谱）提取为高层语义标签（段落、和弦、声部角色、时间区间、频段槽位、混音快照），让 LLM 只改高层 `MusicIR JSON`，再由程序渲染成好听的声音。
- **「把整个音乐团队搬进来」流水线**：
  - 编曲师（Arranger）：控制主次、留白、轮流主奏（避免所有乐器同时挤在中频）。
  - 演奏家（Performer）：力度起伏、微时差人性化、踏板/表情。
  - 声卡修音 / 效果器链（Audio Interface / DSP FX）：音准修正（Auto-Tune/基频吸附音阶）、高通/低通滤波、均衡（EQ）、压缩器（Compressor）、混响（Reverb）。
  - 混音师（Mixing Engineer）：按声部分配频段槽位（低/中/中高频避让）、声像（Pan）、动态避让。
  - 母带师（Mastering Engineer）：同响度校准、软限幅防削波。
- **实验路线规范**：大胆开 Git 分支试验（如 `feat/musicir-mix-ab`），保留同响度 A/B 试听成品，效果确实更好再合并回 `main`。
- **引擎原则（拒绝黑盒端到端，拥抱「白盒可控」神经组件）**：
  - 坚决拒绝 Suno/Udio 式端到端黑盒生成；保留 `MusicIR` + `project.json` + `.mid` + 分轨 Stems 的 100% 白盒可编辑工程。
  - **允许在传统数学撞墙的环节接入白盒神经组件**：
    1. **中文歌声渲染**：优先 **DiffSinger**（吃精确 MIDI/歌词/F0/时长/气声，可插拔声库；**禁用米哈游/原神/星铁等角色声库**，可选独立开源中文声库），保留 `WORLD` 声码器作纯数学 A/B 对照。
    2. **逆向拆歌（音频 → 白盒工程）**：**Demucs** 分轨 + **Basic Pitch** 转 MIDI（默认优先调度 **Windows RTX 5060**，离线回退本地）。
  - 编曲、混音、EQ/压缩/避让/母带仍坚持纯 DSP 可解释管线。
- **开发计划同步**：每次达成新共识、与 Codex `gpt-6.3-astra` 商量完、出现阶段进展或**冒出有价值的新点子**，**主动自动同步更新 [`PLAN.md`](PLAN.md)**，无需等用户提醒；后期路线调整直接修订 `PLAN.md` 即可。
- **乐队重编与跨风格融合原则（Ensemble Re-Orchestration）**：
  - 绝不只改 GM `program`；坚持**「弹什么（Role） × 谁来弹（Instrument） × 怎么弹（Technique）」三层解耦**（图形学类比：MIDI = OBJ、`MusicIR` = SceneIR、Role = 物体分类、乐器 = Material、演奏法 = Shader、乐队编制 = 渲染风格预设）。
  - 乐队模板统一以纯数据 JSON 存放在 `presets/ensembles/*.json`，支持丰富的风格家族（交响/史诗电影/室内弦乐/中国风民乐/国风摇滚/日式和风/凯尔特/摇滚/朋克/重金属/后摇/木吉他民谣/爵士三重奏/爵士大乐队/Lo-Fi/Synthwave/8-bit/EDM）及按角色槽位**跨乐队自由混搭融合**。
  - 所有重编/鼓组生成必须严格读取工程 `time_sig_map`（支持如《星际穿越》`6/8 → 3/8 → 6/8` 变拍），并按段落控制乐手进场顺序，避免全曲从头到尾全乐器齐响。
- **可插拔架构原则（Pluggable Architecture）**：声库（Qixuan / CHiAKi / 任意 DiffSinger ONNX）、声码器（NSF-HiFiGAN / WORLD）、对齐器（SOFA / Harvest）、效果器与混响预设（dry / room / plate / hall）、音色转换（可选 RVC）以及伴奏音源（SF2 / Chip）均应设计为**可热插拔模块/配置项**，方便零侵入地切换与同条件 A/B 对比。
