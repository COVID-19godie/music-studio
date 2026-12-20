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

## 8. 现代交互前端与人机共创工作台路线图（`feat/modern-apple-ui`）

> 设计理念：**Apple 极简交互美学 + 「指哪改哪、边听边聊」+ 零点击自动实时/半实时试听**（与 Codex `gpt-6.3-astra` 共同对齐）。

- **技术栈**：`React 19 + TypeScript + Vite + Tailwind CSS + Lucide 图标`，构建产物输出至 `web/dist`，继续由现有 FastAPI Daemon（`:18924`）统一静态托管，零额外常驻进程。
- **视觉与主题**：Apple App 极简交互（留白、圆角毛玻璃、低门槛语言），原生支持 **暗色 / 亮色双主题一键切换**（持久化于 `localStorage`）。
- **原生双语 i18n（中 / EN）**：默认简体中文，右上角一键切换 `中 / EN`；中文模式保留英文专业名词（如 `人声 · Vocal`、`空间感 · Reverb`、`节拍速度 · BPM`）。
- **去独立 AI Tab 的新空间布局（统一主工作台）**：
  - **创作 · Studio**（默认主画布）：顶部走带 + 中央多轨时间轴/混音/波形（可直接框选小节/轨道浮现 `✦ AI 修改`）+ **底部常驻一行轻对话输入框**（自动继承当前选中轨道/小节标签，可删除）。
  - **声音 · Sound**（按需展开的音色与棚感检查器，默认 **东方栀子 Era `soft` + `studio_raw`/`studio_ballad`**）。
  - **工程 · Project**（作品信息、历史版本与高质量导出）。
  - WebSocket 日志、原始 `MusicIR JSON` 与开发者诊断折叠收纳，不再独占用户主导航。
- **自动实时 / 半实时试听（三级音频架构）**：
  - **L0 真正实时混音（Web Audio API，`< 30ms`）**：前端加载对齐的干声 Stems，推子直接驱动 `GainNode` / `StereoPannerNode` / `Convolver`（音量 / 声像 / Mute / Solo / Loop / Reverb 即拖即听，后端异步落盘）。
  - **L1 自动局部重渲染（FluidSynth，后台防抖 `300ms`）**：改音符/和弦/节奏时仅重渲染受影响轨道，通过 `/ws/ui` 通知前端下载并在节拍边界交叉淡化热替换，全程不停播。
  - **L2 人声异步更新（DiffSinger ONNX 独立 Worker）**：模型常驻、按乐句缓存，计算期间继续播放旧人声并温和提示「人声更新中」，绝不阻塞主流程。
  - **预览 vs 导出分离**：实时预览（`Preview`，默认自动开启 `Auto`）与高质量完整 DSP 母带导出（`Export`）并行。
- **关键体验闭环**：
  - **选区即上下文**：框选浮现 `[▶ 试听选区] [↻ 循环] [✦ AI 修改] [💬 留言]`。
  - **AI 修改永远可一键同响度 A/B 对比**：默认试听 B 版，`A 原版 / B 修改版` 保持播放位置无缝切换 + `[保留] / [撤销]`。
  - **状态直接画在音乐上**：正在处理/正在生成/新旧波形高亮均直接在时间轴呈现，拒绝全屏 Loading。
- **分阶段实施（Git 分支 `feat/modern-apple-ui`）**：
  - **Phase A（已完成）**：React + Vite + TS + Tailwind 脚手架、原生双语 i18n、亮暗双主题、基础壳与 `/ws/ui` 兼容。
  - **B1 + B2 + B3（优先最小惊艳闭环）**：干声 Stems + Web Audio 多轨实时播放引擎（L0）、时间轴/选区/Loop + 底部常驻 AI 输入框、后台自动防抖分轨渲染与热替换（L1）。
  - **B4 + B5 + B6**：快照与同响度 A/B 一键对比 + 撤销事务、DiffSinger 常驻 Worker 异步乐句缓存（L2）、小节级增量渲染与预览/导出听感对齐。
  - **验收场景**：打开曲子 → 首次点播放 → 拖低钢琴/Solo 弦乐立刻生效 → 框选副歌循环 → 底部说「钢琴少一点」→ 播放不中断自动热替换 → 一键 A/B 对比，全程无需点一次 Render & Export。

---

## 9. 乐队重编与跨风格融合引擎（Ensemble Re-Orchestration & Fusion）

> 设计理念（与 Codex `gpt-6.3-astra` 共同对齐）：**「弹什么（Role） × 谁来弹（Instrument） × 怎么弹（Technique）」三层解耦**。用图形学类比：原始 MIDI = OBJ 网格，`MusicIR` = SceneIR，Role Layer = 物体分类，乐器 = Material，演奏法转译 = Shader，乐队编制 = 场景风格预设（写实/水墨/赛博朋克）。

- **为什么不能只改 GM Program**：乐器不只是音色不同，演奏动作完全不同（钢琴快音直接换小提琴会碎、换失真吉他会糊、换圆号会假）。
- **以《Interstellar - Cornfield Chase》为首发标杆**：
  - 实查原始工程仅 2 轨钢琴（`Piano` 802 notes + `Sound 2` 509 notes，均 `ch=0, prog=0`），且**含变拍 `time_sig_map`（`6/8` → `3/8` → `6/8`）**，所有鼓组与演奏法必须读取 `time_sig_map` 而非写死固定拍号。
- **核心流水线（纯白盒算法 + SoundFont/DSP）**：
  1. **声部自动拆解（Voice Separation → Role Layer）**：将生肉钢琴拆成 `lead`（主旋律）/ `arp`（流动琶音）/ `bass`（低音地基）/ `harmony`（和声长音）/ `rhythm`（节奏骨架），采用连续性/多特征评分（避免把琶音顶音误判为主旋律）。
  2. **可扩展乐队编制库（`presets/ensembles/*.json`，6 大家族 18+ 模板，零改代码扩充）**：
     - **交响管弦（Orchestral）**：`symphony`（大编制交响乐队）、`chamber_strings`（室内弦乐四重奏）、`cinematic_trailer`（史诗电影预告片：铜管+低音弦+合唱+巨鼓）
     - **国风与世界民族（Traditional & World）**：`chinese_traditional`（中国风民乐团：二胡/古筝/竹笛/琵琶/笙/大鼓）、`guofeng_rock`（国风摇滚）、`japanese_wagakki`（日式和风：三味线/尺八/筝/太鼓）、`celtic_folk`（凯尔特民谣：小提琴/长笛/竖琴/手鼓）
     - **摇滚与流行（Rock / Pop / Indie）**：`rock_band`（经典摇滚）、`punk_band`（高速朋克）、`metal_band`（重金属：失真双吉他+双踩底鼓）、`post_rock`（后摇：延音清音吉他渐强+氛围弦乐）、`acoustic_folk`（木吉他民谣）
     - **爵士与复古（Jazz / Retro）**：`jazz_trio`（爵士三重奏）、`big_band`（爵士大乐队）、`lofi_hiphop`（Lo-Fi Chillhop）
     - **电子与游戏（Electronic / Game）**：`synthwave_80s`（80s 合成器浪潮）、`chiptune_8bit`（8-bit 复古乐队）、`edm_festival`（电子舞曲）
     - **跨界融合（Cross-Style Fusion）**：`fusion_erhu_symph_rock`（二胡主旋律 + 古筝琶音 + 交响弦乐 + 摇滚鼓）+ **完全自由按槽位混搭（Custom Slots）**
     - *首发 MVP 优先实测渲染*：`symphony` / `chinese_traditional` / `rock_band` / `punk_band` / `cinematic_trailer` / `jazz_trio` / `synthwave_80s` / `guofeng_rock`（8 套鲜明对比 + 自由混搭槽位）。
  3. **演奏法转译（Idiomatic Rewrite）**：根据乐器自动做强力和弦 / 八分扫弦 / 长音铺底 / 滑音润饰 / 变拍适配鼓组，并按段落控制进场顺序（禁止全曲从头到尾全乐器齐响）。
  4. **统一试听与 A/B 验收**：6 个版本（原曲 + 交响 + 民乐 + 摇滚 + 朋克 + 融合）同起点、同响度（`±0.5 LU`），接入 Studio UI 一键切换与自由混搭槽位，在独立 Git 分支实验通过后再合并。

- **核心路线（「先救配器，再练演奏，最后换琴」— 与 `gpt-6.3-astra` 共识）**：
  - **V4 / P0（立竿见影消灭“蚊子叫/死板拉弦”）**：
    - 亲耳听验发现 `V3` 最大祸首是 **`GM 40` 独奏小提琴** 与 **`GM 110` 干瘪二胡** 的 100% 持续无表情长音（零 CC11、零呼吸、盖死竖琴/古筝）。
    - **立刻修复**：① 交响改用温润弦乐群（`GM 48/49`）做呼吸铺陈 + 间歇性旋律响应，突出竖琴颗粒；② 民乐/跨界加入乐句休止留白与 **CC11 表情弧线（渐入→推高→渐收）**，并做 **`fusion_v4_no_erhu`** 无二胡对照版。
  - **V5 / P1（建立指挥家与演奏家系统）**：新增 `PhraseDetector`、`Conductor`（全局动态与主次交接）、`ExpressionEngine`（CC11/CC1/力度/音长）、`ArticulationEngine`、`SpotlightManager`、`StageEngine`（统一声场纵深）；演奏能力字段写入 `presets/instruments/*.json`（同类共享算法、单件独立调参）。
  - **V6 / P2（专业录音棚与 AI 听审闭环）**：按优先级升级核心音源（二胡 / 独奏小提琴 / 弦乐群 / 古筝 / 大提琴 / 铜管木管），扩展 **FluidSynth（实时预览）+ SFZ/专业采样（成品分轨）+ DiffSinger（人声）** 多渲染器架构，闭环 **「AI 编曲 → 指挥演奏 → 渲染 → 声学检测 + 亲耳听审 → 定位具体小节精修 → 盲听」**。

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
- `2026-12-20`：完成现代前端重构 `/grill-me` 对齐，确立 `feat/modern-apple-ui` 三阶段路线图：**React 19 + TS + Vite + Tailwind**、Apple 极简交互 + **暗色/亮色双主题**、原生 **中 / EN 双语 i18n（中文保留英文专业名词）**、「人看人话、AI 看结构」4 入口布局、可交互波形与 Canvas 钢琴卷帘，以及**可插拔 AI 执行器**（在 UI 中选中轨道/小节直接呼叫外部 AI CLI 或队列修改并自动刷新）。
- `2026-12-20`：在分支 `feat/modern-apple-ui` 完成 **Phase A**：落地 `frontend/`（React 19 + TS + Vite + Tailwind v4 + Lucide）、构建至 `web/dist` 并由 `engine/daemon.py` 直接托管；完成 **亮暗双主题**、**原生中/EN 双语 i18n（中文带英文术语）**、Apple 极简 4 入口布局（作品总览 / 声音与混音 / 人声与音色 / AI 协同与诊断），完整兼容 `/ws/ui` 与 `window.__MUSIC_STUDIO_AI__`；Playwright 4 视图双语双主题截屏验收零报错，`pytest -q` 全绿。
- `2026-12-20`：与 `gpt-6.3-astra` 商量并落地 **B1 + B2 + B3 实时共创最小闭环**（分支 `feat/modern-apple-ui`）：① 新增 [engine/preview/stem_renderer.py](engine/preview/stem_renderer.py) 与 `/sessions/{sid}/stems`、`/sessions/{sid}/preview/render`、`/sessions/{sid}/ai-edit` 接口（支持干声波形峰值、L1 单轨热更新广播与可撤销快照）；② 新增 Web Audio L0 零延迟多轨引擎 [AudioEngine.ts](frontend/src/audio/AudioEngine.ts)（实时 Gain/Pan/Mute/Solo/Reverb Send/Loop/热替换不停播）；③ 去掉独立 AI Tab，重构为「**创作 · Studio / 声音 · Sound / 工程 · Project**」，落地可框选多轨波形时间轴（`Timeline.tsx`）、浮动选区工具条、底部常驻上下文 AI 输入框（`AIComposer.tsx`）与 **自动试听 + 一键 A/B 对比条**；Playwright 验证 5 条干声加载、AI 指令自动生效、自动播放与 A/B 条零报错通过，`pytest -q` 全绿。
- `2026-12-20`：在分支 `feat/ensemble-orchestrator` 落地 **乐队重编与跨风格融合引擎 MVP**：① 创建 [presets/ensembles/catalog.json](presets/ensembles/catalog.json)（**6 大家族 19 套编制**，纯 JSON 热扩充）；② 实现 [engine/orchestrator.py](engine/orchestrator.py)（`time_sig_map` 变拍感知、`lead/arp/harmony/bass` 声部拆解、演奏法转译、段落渐进进场、变拍鼓组与跨乐队槽位混搭，自动备份 `original_project.json`）；③ 在 `daemon.py` 暴露 `/ensembles`、`/sessions/{sid}/reorchestrate`、`/sessions/{sid}/restore-original`；④ 在 Studio UI 新增 Apple 毛玻璃 **「换乐队 · Ensemble」** 弹窗（[EnsemblePicker.tsx](frontend/src/components/EnsemblePicker.tsx)）；已在《Interstellar - Cornfield Chase》（37 小节含 `(3,8)/(6,8)` 变拍）上验证 8 套编制音符/轨数生成正常，Playwright 截图验收零报错，`pytest -q` 全绿。
- `2026-12-20`：完成 **乐器与乐队预设彻底原子化拆分 + AI 索引文档**：移除单体 `catalog.json`，拆分为 **89 个独立乐器单元**（`presets/instruments/*.json` + `INDEX.json` + `AGENTS.md`）与 **19 个独立乐队单元**（`presets/ensembles/*.json` + `INDEX.json` + `AGENTS.md`，槽位通过 `"instrument"` 引用乐器单元），升级根级 [AGENTS.md](AGENTS.md) 仓库地图与 API 索引；`engine/orchestrator.py` 动态解析引用，`daemon.py` 新增 `GET /instruments`；实测全部 89/19 单元与 `fusion_erhu_symph_rock` 跨界重编全绿，`pytest -q` 通过。
- `2026-12-20`：完成 **《Interstellar - Cornfield Chase》6 版乐队 A/B 实测渲染与 V1→V2 声学精修**（`sessions/interstellar_cornfield/ab_ensembles/`）：修复和声低频打架与强力和弦过浑问题（和声抬至 `G3–F#4`、强力和弦抬至吉他音区并收紧贝斯力度），并直接微调 11 个独立乐器 JSON；实测低频轰鸣大幅下降 **24%–31%**（如 `symphony` `L: 67.9%→42.5%, M: 22.8%→40.3%`；`rock_band` `L: 73.7%→42.3%, M: 14.5%→29.2%`；`chinese_traditional` `H: 22.7%→12.5%` 且 RMS `0.056→0.101` 与交响 `0.102` 基本齐平），全部无削波。
- `2026-12-20`：根据用户听感反馈（「各声部杂乱」）完成 **V3 互斥声部去杂精修**（[engine/orchestrator.py](engine/orchestrator.py)）：① `arp` 排除已被 `lead` 占用的主旋律音并强制单音节拍间距（`983 → 327` 音符，减少 **67%**）；② `power_chord` / `punk_strum` 改由 `bass` 和声根音驱动（`punk_band` 从 **`3,273 → 603`** 音符，减少 **82%**；`rock_band` 强力和弦 `402 → 92`）；全部 6 版响度收拢至 `RMS 0.084–0.111`（`±1.2 dB` 内），`symphony` 达到黄金比例 `L=39.8% / M=41.7% / H=18.5%`。
- `2026-12-20`：**亲耳听审 V3 切片 + 与 `gpt-6.3-astra` 共商「专业虚拟乐团五角色」路线**：亲耳定位最大病根——`GM 40`（独奏小提琴）与 `GM 110`（二胡）在无 CC11 表情、无呼吸留白时持续满音量干吹，听感像死板长音/蚊子叫并淹没了竖琴与古筝（而跨界版底下的鼓+贝斯+古筝律动其实很带感）；确立 **「先救配器（V4/P0）→ 再练演奏（V5/P1）→ 最后换琴（V6/P2）」** 演进路线。
- `2026-12-20`：**V4 / P0 亲耳验收大获成功！** 在 [engine/orchestrator.py](engine/orchestrator.py) 新增 **CC11 呼吸表情弧线**（`fade-in → swell → fade-out`）与乐句换气留白，在 `presets/instruments/*.json` 替换刺耳干吹 `GM 40/110` 为温润群奏/木管并抬升竖琴/古筝透明度；**亲耳听审 4 版 V4 切片全部发生质变**（`symphony_v4` 竖琴晶莹+弦乐呼吸；`chinese_v4` 古筝清澈无蚊子叫；`fusion_v4_no_erhu` 古筝+交响+摇滚鼓极具电影感；`fusion_v4_expressive` 轻柔竹笛回应层层递进）。
- `2026-12-20`：**调研「交响过渡不自然」根因（与 `gpt-6.3-astra` 共商）**：结论明确——**后期混响/压缩仅能缓解约 20–30%，真正决定 70–80% 自然度的是指挥层 `Transition Engine`**。定位 4 个精确代码根因：① 逐音符 CC11 归零抽搐；② `legato` 机械截短 86% 与每 4 音 62% 断音；③ `enter_at` 硬切进场无渐入/滚奏预备；④ 竖琴缺自然余韵与全乐团缺共享音乐厅扩散尾音。下一步规划 **Symphony V5 三版对照**：`A · V4原版` vs `B · V5_perf（跨小节乐句弧线+微重叠连奏+渐入预备）` vs `C · V5_hall（叠加统一音乐厅混响）`。
- `2026-12-20`：**V5 / P1 指挥层 + 共享音乐厅 `/goal` 闭环验收通过！** ① 新增可复用 [engine/conductor.py](engine/conductor.py)（4–8 小节连贯 CC11 弧线、真实微重叠连奏、2 小节平滑渐入、定音鼓预备滚奏、竖琴/古筝自然余韵）；② 在 [engine/mixer.py](engine/mixer.py) 新增共享 FFT 音乐厅扩散混响总线（`1.9s` 尾音、`24ms` 预延迟、`190Hz–6.2kHz` 带限）；③ 修复 `dsp_chain.py` `master_normalize` 增益上限（`4.0 → 10.0`）与 CC11 地板（`32 → 48`）；④ **亲自逐段听审 5 段 V5「进场过渡 + 高潮」切片**（`symphony_v5_perf` / `symphony_v5_hall` / `chinese_v5_hall` / `fusion_v5_hall`），彻底消除抽搐与硬切，听感自然连贯、空间统一，`pytest -q` 全绿。
- `2026-12-20`：**V6 主次层次（前景/中景/远景）精修验收通过**：针对用户「环境音有点吵、没分出主副乐器」反馈，拉开三层纵深（前景主角 `harp_arp`/`guzheng_arp` `1.00` 低混响 `0.20–0.22`；中景低音/鼓 `0.46–0.50`；远景铺底 `0.26–0.30` + `LPF 3.8 kHz` + 动态避让加深至 `-5.5 dB`），收敛共享音乐厅湿声（`0.26 → 0.17`、`LPF 4.6 kHz`）；亲耳听审 3 版 V6 高潮切片，主次极为清晰、环境丝滑安静不吵。
- `2026-12-20`：**修复跨小节抢拍 bug**：用户敏锐听出交响版 1 分钟左右抢拍，实查第 18→19 小节（`56.785s → 56.938s`）因 `last_arp_t` 在 `for bar in bars:` 内重置导致 `0.125` 拍磕绊；移至循环外后全曲 `<0.22` 拍异常清零（`0`），已重渲染并亲耳复听 V6 三版确认丝滑稳拍。
- `2026-12-20`：**V7 四幕接力配器（`exit_at` 退场交接）验收通过**：针对用户「到最后还是有点杂乱、不同段落换不同乐器」直觉，在 [engine/orchestrator.py](engine/orchestrator.py) 新增 `exit_at` 与多段接力槽位（`lead_b`/`lead_c`），重配 [presets/ensembles/symphony.json](presets/ensembles/symphony.json)（竖琴独白开场 → 长笛+大提琴中段接力 → 弦乐 `-1` 八度+定音鼓高潮 → 逐层退场回归竖琴纯净落幕）；亲耳听审中段交接与尾声落幕干净通透、层次分明，经验已追加至 `knowledge/good_patterns.json`（`good-008`）。
