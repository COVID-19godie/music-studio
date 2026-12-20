# Music Studio — Architecture & Implementation Plan (v1)

> 设计灵感源自本地 [`brush`](file:///Users/zmg/Documents/brush/README.zh-CN.md) 项目：
> **本地常驻 Daemon + 薄 CLI + FastMCP + 会话工作区 + 可撤销快照 + 标准开放格式人机双向接力**。
> 全程采用**纯传统数学 DSP / 开源 MIDI 引擎（零神经网络）**，让 AI 可以编曲、铺和弦、调音色、合成纯数学人声哼唱，人类也可以用库乐队（GarageBand）/ Logic / MuseScore 打开 `.mid` 继续编辑，或在内置轻量 Web 试听页面实时预览。

---

## 1. 核心定位与设计共识

- **多轨 MIDI + 纯 DSP 合成工作室**：支持 MIDI 乐器轨（伴奏/主旋律/鼓组/民乐/弦乐）与纯数学 DSP 人声轨（`vocal_dsp`：傅立叶加法 + 共振峰滤波器 + WORLD 声码器重合成）。
- **人机双向接力格式**：
  - `project.json`：完整工程状态真源（BPM/变速映射、拍号、调式、轨道、音符、CC、乐器音色、混音参数、DSP 人声参数、操作快照）。
  - `project.mid`：标准 SMF Type-1 MIDI，用于与库乐队等 DAW 双向导入/导出（含变速、拍号、踏板 CC64、轨道名与 GM 音色 Program Change）。
  - `stems/*.wav` & `master.wav`：按轨分轨音频 + 母带混音成品（供视频/游戏配乐交付）。
  - `preview_pianoroll.png` & `preview_spectrum.png`：自动生成的钢琴卷帘图与频谱图，供 AI 视觉自检音域、撞音与频率分布。
- **风格预设（不含虚拟歌姬）**：
  1. `chinese_traditional`（中国风：五声音阶、古筝/二胡/笛子/琵琶/打击乐织体与调式辅助）
  2. `classical`（古典：钢琴/弦乐四重奏/管弦乐声部与和声进行规则）
  3. `pop_piano`（流行钢琴弹唱：钢琴分解和弦/柱式和弦 + Bass + 轻鼓组 + 人声哼唱主旋律）
  4. `lofi`（Lo-Fi 轻音乐：七和弦电钢琴 + 摇摆鼓组 + 柔和低音）
  5. `chiptune_8bit`（8-bit 复古游戏配乐：方波/三角波/噪声纯数学合成或对应 SF2）
  6. `ambient_score`（游戏/视频氛围配乐：弦乐铺底 + 钢琴点缀 + 情绪/能量切换 + 分轨 Stems 导出）
- **纯数学 DSP 人声（零神经网络）**：
  - `formant` 模式（开箱零外部声库）：基于 Python/NumPy/SciPy 的傅立叶谐波源 + F1–F4 共振峰滤波 + 颤音/滑音/气声/ADSR 包络，直接按 MIDI 旋律“唱”出 `a / e / i / o / u / m / la` 等元音与哼唱旋律。
  - `world` 模式（可选进阶）：集成 `pyworld`（WORLD 声码器：F0 / CheapTrick 频谱包络 / D4C 非周期性分量），支持将一段录制的干声元音/采样按 MIDI 旋律做纯数学变调与拉伸重合成。

---

## 2. 技术栈与系统架构

```text
music-studio/
├── music_cli.py            # 薄 CLI 客户端（镜像 brush_cli.py，含 agent_log）
├── music_mcp.py            # FastMCP Server（stdio，复用同一套 HTTP Daemon 接口）
├── engine/
│   ├── daemon.py           # 本地 HTTP 常驻 Daemon（127.0.0.1:18924）
│   ├── state.py            # 会话工作区（sessions/<id>）、撤销/重做快照、agent_log
│   ├── project.py          # project.json 数据模型（轨道/音符/CC/变速/拍号/混音）
│   ├── midi_io.py          # mido 双向读写 .mid（完整保留 tempo/time_sig/CC64/program）
│   ├── theory.py           # 乐理原语与约束（调式/五声音阶/和弦进行/鼓组/音域检查）
│   ├── styles.py           # 6 大风格预设加载与编曲模板
│   ├── synth_sf2.py        # FluidSynth + 固定 .sf2 音色库离线分轨渲染
│   ├── synth_vocal_dsp.py  # 纯数学 DSP 人声（傅立叶加法 + 共振峰 + 可选 pyworld）
│   ├── synth_chip.py       # 纯 NumPy 8-bit 波形合成（方波/三角波/锯齿波/白噪）
│   ├── mixer.py            # FFmpeg/NumPy 对齐、声像、音量、限幅与分轨 Stems/母带导出
│   ├── visualize.py        # 生成钢琴卷帘图与频谱图 PNG（供 AI 自检）
│   └── diagnostics.py      # 音乐质量检查（撞音、音域越界、节奏量化、响度/削波）
├── web/                    # 轻量 Web 试听页面（由 Daemon 静态托管）
│   ├── index.html          # 极简库乐队风格：多轨 M/S、音量条、波形/钢琴卷帘、播放/暂停
│   └── app.js
├── presets/                # 风格 JSON 预设与音色映射
├── soundfonts/             # 开源 SF2 音色库存放目录（如 GeneralUser GS）
├── sessions/               # 会话工作区（每首曲子独立目录）
├── tests/                  # 单元测试 + DAW 往返验收脚本
├── pyproject.toml          # uv 依赖管理
└── PLAN.md                 # 本规划文档
```

---

## 3. AI 接口分层设计（CLI & MCP 共用）

### 高层编曲原语（按轨道 / 小节 / 段落）
- `init` / `open` / `import-midi` / `export-midi` / `status` / `undo` / `redo`
- `add-track`（指定类型：`midi` / `drums` / `chip` / `vocal_dsp`，GM 音色或 DSP 参数）
- `add-chords`（按调式、罗马数字级数/和弦名、小节范围与织体铺和弦）
- `add-drum-pattern`（按风格和节奏型生成鼓组小节）
- `add-melody`（支持简谱/音名 + 节奏写入主旋律或 DSP 人声轨）
- `transpose` / `apply-style` / `set-mood`（移调、套用风格、切换游戏配乐情绪密度）
- `render`（渲染各轨 Stems、母带 WAV/MP3 与钢琴卷帘/频谱 PNG）
- `check`（乐理/音域/撞音/削波诊断）

### 底层精细控制（音符 / CC / 混音）
- `add-notes` / `delete-notes` / `set-cc`（支持踏板 CC64、表情 CC11、音量 CC7、声像 CC10）
- `set-tempo-map`（支持曲中变速与拍号切换）
- `set-mixer`（单轨音量、声像、Mute/Solo、简单 EQ/混响参数）
- `set-vocal-params`（基频曲线、颤音速度/深度、共振峰偏移、气声比例、元音序列）

---

## 4. 环境依赖与前置准备

- 已就绪：`python3`、`uv`、`ffmpeg`
- 需安装：
  - `brew install fluidsynth`
  - 下载一个开源 GM SoundFont（如 `GeneralUser GS` 或 `FluidR3_GM`）至 `soundfonts/`
  - Python 依赖（通过 `uv` 管理）：`mido`、`numpy`、`scipy`、`matplotlib`、`pillow`、`pydantic`、`fastapi` / `uvicorn`（或标准库 HTTP）、`mcp`（FastMCP）、可选 `pyworld`

---

## 5. 分阶段实施路线图

- **Phase 1：骨架与工程核心 + DAW 往返验收**
  - 初始化 `pyproject.toml` 与项目目录
  - 实现 `project.py`、`midi_io.py`、`state.py`（会话 + 快照 + `agent_log`）
  - **关键验收**：写一首含**变速、拍号变化、踏板 CC64、多轨 GM 音色**的测试 MIDI，验证导出 → 重导入后拍点、轨道对应、CC 全部无损保留
- **Phase 2：渲染引擎（FluidSynth + 纯数学 DSP 人声 + 8-bit）**
  - 安装 `fluidsynth` + 开源 `.sf2`
  - 实现 `synth_sf2.py`、`synth_chip.py`、`synth_vocal_dsp.py`（`formant` 模式默认可用，预留 `world` 扩展）
  - 实现 `mixer.py`（分轨 Stems + 母带 WAV/MP3 + 限幅防削波）
- **Phase 3：乐理原语、6 大风格预设与自检可视化**
  - 实现 `theory.py`、`styles.py`（中国风/古典/流行钢琴/Lo-Fi/8-bit/游戏氛围配乐）
  - 实现 `diagnostics.py`、`visualize.py`（钢琴卷帘图 + 频谱图 PNG）
- **Phase 4：Daemon + 薄 CLI + FastMCP + 轻量 Web 试听 UI**
  - 实现 `daemon.py`、`music_cli.py`、`music_mcp.py`
  - 实现 `web/index.html` + `web/app.js`（极简库乐队风格：多轨静音/独奏、音量调节、波形/钢琴卷帘预览、实时播放）
- **Phase 5：端到端 Demo 验收**
  - 用 AI 通过 CLI/MCP 创作一首完整 Demo（例如带纯数学 DSP 哼唱的流行钢琴/中国风曲目），渲染分轨与成品，生成预览图，并在 Web UI 试听验证。
- **Phase 6（可选实验）：`svc_classical_lab` 纯算法歌声转换基准**
  - 不使用任何神经网络，基于获授权的双人平行干声对比盲听三版基线：① `WORLD` 原样重合成（测高音/包络重建上限）→ ② `DTW + GMM` 对数频谱包络映射 → ③ 带连续性惩罚的片段检索合成（含源瞬态包络差值滤波对照）。

---

## 7. 待办与好点子池（Ideas & Backlog — 随时修订）

- **可插拔声库注册表（`engine/voicebanks.py`）**：统一扫描 `voicebanks/` 下任意 DiffSinger ONNX 目录（自动读取 `dsconfig.yaml` / `dsdur` / `dspitch` / `dsvariance`），CLI / MCP / Web UI 一键切换歌手（如 `qixuan` ↔ `chiaki`）做同条件盲听对比。
- **可插拔人声效果预设（`engine/vocal_fx.py`）**：提供克制、真实的混响/EQ 预设（`dry` / `intimate_room` / `vocal_plate` / `ballad_hall`），默认克制不滥用大厅混响。
- **可插拔原唱驱动对齐器**：支持 `GTSinger json` / `SOFA`（自动中文歌词强制对齐）/ `WORLD Harvest`（纯数学 F0 + 乐句起音），统一输出 `vocal_blueprint.json` 并默认**韵母卡拍锚定（Vowel-Anchored Preutterance）**。
- **可插拔音色转换后端（可选 `RVC / Applio`）**：等 Windows RTX 5060 在线后，把白盒 `DiffSinger` 渲染出的干声接入 RVC CLI 洗成目标真人音色。
- **非二次元真·华语流行人声路线（避开 ACG/游戏角色声库）**：
  - 开源路线：用魔搭 `wenet/opencpop` 或 `GTSinger`（`ZH-Alto-1` / `ZH-Tenor-1`）在 RTX 5060 上自训/微调专属 `DiffSinger` 声库（或用本人/获授权干声）。
  - 商用白盒插槽：预留外部 `.mid`/`.ustx` → WAV 分轨接入（如 ACE Studio / Synthesizer V）。

---

## 6. 变更记录

- `2026-12-20`：完成 `/grill-me` 需求对齐与 Codex 架构咨询，确立「纯传统数学 DSP（零神经网络）+ 多轨 MIDI/库乐队接力 + 6 大风格预设 + 轻量 Web 试听 UI」v1 方案。
- `2026-12-20`：补充非神经歌声转换调研结论（与 Codex 交叉分析 VocaListener / Sinsy / Sprocket / WORLD / kNN-VC），新增可选 Phase 6 `svc_classical_lab` 实验路线。
- `2026-12-20`：在分支 `feat/musicir-mix-ab` 落地 **`MusicIR` 语义提取（`engine/music_ir.py`）** + **纯 DSP 混音/母带链（`engine/dsp_chain.py`：分频 EQ 避让、压缩、动态主奏 Ducking、RMS 归一化软限幅）**，并生成 `demo_jiangnan` vs `demo_jiangnan_v2_clean` 同流程 A/B 对比成品；新增 `PROJECT_MEMORY.md` 与 `AGENTS.md`。
- `2026-12-20`：音源升级至 **206 MB `MuseScore_General.sf2`**（`engine/synth_sf2.py` 自动优先选择）；修复 `engine/midi_io.py` 中文轨道名 `latin-1` 编码报错；完成两首高质量样片渲染：《星际穿越 · Cornfield Chase》（真实开源 MIDI，1,311 音符，`128.6s`）与《渔舟唱晚》（D 宫五声多段 Rubato/刮奏/摇指/竹笛呼应，`39.2s`）。
- `2026-12-20`：修复 FluidSynth 默认双重混响/合唱导致发糊的问题（`-R 0 -C 0` + 短早期反射 + 低中频去闷 + 高频提亮）；安装 **OpenUtau 0.1.576** + 中文 CVVC 声库 **`hitsuboku-kumi-chn`**（A3/D4/A4/D5），用纯数学 **WORLD 声码器（零神经网络）** 成功合成真唱中文歌词的《茉莉花》试听成品。
- `2026-12-20`：`/grill-me` 达成新架构共识：**拒绝黑盒端到端（Suno/Udio），拥抱「白盒可控」神经组件**。优先级：① **DiffSinger 中文歌声**（双分支：`feat/diffsinger-openutau-onnx` 本地 MacBook 秒级推理 + `feat/diffsinger-pytorch-lab` 独立 PyTorch / RTX 5060 实验），保留 `WORLD` 作纯数学对照；② **Demucs + Basic Pitch 逆向拆歌**（优先调度 Windows RTX 5060，离线回退本地）。
- `2026-12-20`：在 `feat/diffsinger-openutau-onnx` 分支跑通 **绮萱 `Qixuan v2.7.0` DiffSinger ONNX + `NSF-HiFiGAN 2025.02` 声码器**（本机 MacBook Air CPU 全程仅 **13 秒**），输出与 `molihua_world` 同曲、同伴奏、同响度（`target_rms=0.15`）的 A/B 对比成品。
- `2026-12-20`：定位并修复 DiffSinger v1 硬编码 `breathiness/voicing` 偏高 +47 dB 导致的噪墙问题，接齐完整 **4 阶段白盒管线（显式 `SP/AP` 断句换气 → `dspitch` 真人滑音/颤音 → `dsvariance` 气声/清浊音 → `acoustic` 32 步扩散 → `NSF-HiFiGAN`）**，输出 `molihua_diffsinger_v3`（20 秒）。
- `2026-12-20`：完成 **`DiffSinger v4` 完整 5 阶段管线**（补齐 **`dsdur` 真人音素时长预测器** + 移除生硬句中停顿 + 36 步扩散，`23s` 出成品）；确认下一步 **2+3 路线**：换成熟中文声库（`CHiAKi` / `LIEE`）+ 接 **Windows RTX 5060 `Applio/RVC` 无头 CLI** 洗音色（当前 `win` 暂离线/超时，待唤醒或走 `macmini` 跳板 `192.168.9.131`）。
- `2026-12-20`：验证「原唱驱动」拍子与音高提取模块 **[`engine/vocal_extract.py`](engine/vocal_extract.py)**（`WORLD Harvest` 逐帧 F0 + 乐句停顿 + 音节起音检测，对齐 DiffSinger `512/44100` 帧网格）；在 `molihua_diffsinger_v4` 上实测精准抓出 `18/19` 个起音点、音高误差 `< 0.08` 半音；已定位官方中文歌声强制对齐器 **`qiuqiao/SOFA v1.0.1` (`pretrained_mandarin_singing.zip`, 359.4 MB)**。
- `2026-12-20`：**端到端验证成功（`GTSinger` 真人原唱《大鱼》驱动白盒 `DiffSinger`）**：提取 `Chinese/ZH-Alto-1/Vibrato/大鱼` 的真实音素时长 + 真实 `F0` 曲线 + 真实 `<AP>` 换气，13 秒渲染出与原唱逐字咬合、同响度的 `sessions/dayu_ab/diffsinger_driven.mp3`（脚本 [`examples/render_dayu_driven.py`](examples/render_dayu_driven.py)）。
- `2026-12-20`：落实「韵母卡拍锚定」+「去沙哑（气声 `-10 dB`）」+「克制混响 + 可插拔架构」共识；启动下载成熟中文多语种声库 **`CHiAKi`（`chiakic/chiaki-diffsinger`）** 进行同条件 A/B 对比。
- `2026-12-20`：落地可插拔模块 [`engine/voicebanks.py`](engine/voicebanks.py)（自动扫描发现 `chiaki` 与 `qixuan`）与 [`engine/vocal_fx.py`](engine/vocal_fx.py)（`dry` / `intimate_room` / `vocal_plate` / `ballad_hall`）；完成 **《大鱼》同调同蓝图同混响 `Qixuan` vs `CHiAKi` 对比渲染**（`CHiAKi` 全程仅 **8 秒**，中低音胸腔共鸣明显更厚实成熟）。
- `2026-12-20`：将 `feat/diffsinger-openutau-onnx`（含 `feat/musicir-mix-ab`）正式合并回 **`main`**，并在 `daemon.py` / `music_cli.py` / `music_mcp.py` 暴露 `/voicebanks` 与 `/fx-presets` 可插拔槽位接口（预留 `openutau` / `synthesizer_v` / `ace_studio` / `rvc`）。
- `2026-12-20`：按「禁用米哈游/原神/星铁」规则排查独立中文声库：`Ria v0.4-tpse` 已下载并被 `voicebanks.py` 自动发现，但实查其 `dsdict.yaml` 为粤语为主（缺普通话音素 `sheng/jiang/ye/mu/shen/yan`）；后续推荐人工从网盘放入 **姜柯 JiangKe**（男声/中性）或 **东方栀子 Era/Nectar**（女声）至 `voicebanks/` 即插即用。
- `2026-12-20`：通过官方 Google Drive 下载并接入 **`东方栀子 Era 26.10.13`**（688 MB，非米哈游原生中文，`normal`/`soft`/`shallow` 3 种音色，**零改动自动被 `voicebanks.py` 发现**），在《大鱼》同蓝图+克制 `vocal_plate` 下 21 秒完成渲染并亲耳听验——咬字纯正、中低音空灵温润，`dfzz_soft_plate.mp3` 为当前最佳成品。
- `2026-12-20`：完成抒情流行标准混音精修 **`dfzz_soft_fullmix_v2.mp3`**（[render_dayu_dfzz_mix_v2.py](examples/render_dayu_dfzz_mix_v2.py)）：原唱包络跟随自然收弱“淹没”尾音（`7.0–7.5s` RMS `0.113 → 0.083`）+ 移除回声 + `45ms` 预延迟 + `17%` 湿声 + **`-4.5 dB` 混响避让（Ducking）**。
- `2026-12-20`：**用户试听确认通过！** 纯净近麦录音棚原声 `dfzz_soft_studio_raw.mp3`（原唱包络跟随 + `80 Hz` HPF + `+1.8 dB @ 250 Hz` 胸腔暖感，零混响零回声）获得满意验收，正式确立 **`东方栀子 Era soft` + 原唱蓝图 + 韵母卡拍锚定 + `studio_raw`/`studio_ballad`** 为当前 `music-studio` 默认白盒人声基准。
- `2026-12-20`：正式收编 **`engine/synth_vocal_diffsinger.py`** 与 **`engine/vocal_fx.py`**（新增 `studio_raw` / `studio_ballad` / 参考包络跟随 / 混响避让）；升级 **现代模块化 Web UI**（`web/styles.css` + `web/store.js` + `web/app.js` 4 标签：Mixer / MusicIR / Voicebanks & FX / AI Control & Logs），新增 **实时 AI 控制总线**（`WebSocket /ws/ui` + `POST /ai/ui-command` + `GET /ai/ui-state` + CLI `ui-cmd`/`ui-state` + MCP `music_ui_control`/`music_ui_state` + `window.__MUSIC_STUDIO_AI__`）。
