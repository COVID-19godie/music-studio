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
- **引擎偏好**：优先纯传统数学 DSP / 开源 MIDI 引擎（零神经网络）；若某环节（如复杂混音分轨）纯算法确实弱于开源神经工具，必须诚实说明边界。
- **开发计划同步**：每次达成新共识或阶段进展，同步更新 [`PLAN.md`](PLAN.md)。
