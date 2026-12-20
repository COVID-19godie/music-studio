import type { Locale } from "./types";

const MESSAGES = {
  zh: {
    appTitle: "Music Studio",
    appSubtitle: "人机共创工坊 · Co-Creation DAW",
    aiConnected: "AI 已连接 · Live",
    aiReconnecting: "AI 重连中…",
    aiConnecting: "AI 连接中…",
    sessionsHeading: "作品库 · Sessions",
    noSessions: "暂无作品，可先通过 CLI / MCP 新建。",
    refresh: "刷新 · Refresh",
    renderExport: "导出试听 · Render",
    rendering: "正在渲染…",
    renderedSec: (s: number | string) => `已导出 (${s}s)`,
    renderFailed: (m: string) => `渲染失败：${m}`,
    undo: "撤销 · Undo",
    redo: "重做 · Redo",
    themeLight: "浅色",
    themeDark: "深色",
    play: "播放",
    pause: "暂停",
    noAudioYet: "尚未生成音频，点击「导出试听」生成成品",
    downloadMidi: "工程 · MIDI",
    downloadWav: "无损 · WAV",
    downloadMp3: "试听 · MP3",
    nav: {
      overview: "作品总览",
      overviewSub: "Overview",
      mixer: "声音与混音",
      mixerSub: "Studio & Mixer",
      vocals: "人声与音色",
      vocalsSub: "Voicebanks & FX",
      ai: "AI 协同与诊断",
      aiSub: "AI Inspector",
    },
    meta: {
      key: "调式 · Key",
      bpm: "速度 · BPM",
      meter: "拍号 · Time",
      notes: "音符 · Notes",
      duration: "时长 · Duration",
      bars: "小节 · Bars",
      style: "风格 · Style",
    },
    overview: {
      heroHint: "用自然的方式听懂这首作品的结构与情绪，不需要懂乐理。",
      structureTitle: "段落与能量走向 · Structure & Energy",
      noBars: "当前作品尚未生成小节语义信息。",
      mixHealthOk: (bars: number) => `声音分布均衡，${bars} 个小节内未发现明显频率打架`,
      mixHealthWarn: (count: number) => `发现 ${count} 处可能发闷/拥挤的地方`,
      quickActions: "快捷操作 · Quick Actions",
      askAiTip: "听着不满意？选中小节或轨道后，可以直接叫 AI 帮忙改（Phase C 即将接入实时执行器）。",
      visualTitle: "音符与频谱预览 · Visual Preview",
      pianoroll: "钢琴卷帘 · Piano Roll",
      spectrum: "频谱分布 · Spectrum",
      noVisuals: "暂无预览图，点击「导出试听」自动生成。",
      barLabel: (n: number) => `第 ${n} 小节`,
      notesUnit: (n: number) => `${n} 音符`,
    },
    mixer: {
      title: "多轨控制台 · Multi-Track Console",
      subtitle: "拖动滑块调整每个声部的音量、左右声像和空间感，改动实时保存。",
      presetsLabel: "一键氛围 · Scene Presets",
      presetBalanced: "均衡原声 · Balanced",
      presetVocalFocus: "突出人声 · Vocal Focus",
      presetSoftAmbient: "柔和铺底 · Soft Ambient",
      volume: "音量 · Vol",
      pan: "声像 · Pan",
      panCenter: "居中 C",
      panLeft: (v: number) => `左 L${v}`,
      panRight: (v: number) => `右 R${v}`,
      reverb: "空间感 · Reverb",
      mute: "静音 · M",
      solo: "独奏 · S",
      noTracks: "当前作品还没有轨道。",
      notesCount: (n: number) => `${n} 个音符`,
      channelLabel: (ch: number) => `通道 Ch ${ch}`,
      selectedForAi: "已选中 · 供 AI 定位",
      selectTrackHint: "点击选中轨道",
      toastAppliedPreset: (name: string) => `已应用混音氛围：${name}`,
    },
    vocals: {
      title: "人声歌手 · Pluggable Voicebanks",
      subtitle: "白盒可控 DiffSinger ONNX 声库，热插拔切换并支持同条件对比试听。",
      activeBadge: "当前选用 · Active",
      recommendedBadge: "默认基准 · Baseline",
      fxTitle: "人声棚感与混响 · Vocal FX & Reverb",
      fxSubtitle: "默认克制真实，保留近麦人声质感，避免过度大厅混响发虚。",
      externalSlotsTitle: "外部白盒插槽 · External Slots",
      externalSlotsDesc: "预留与专业人声软件及音色转换的双向接力接口。",
      toastVb: (id: string) => `已切换声库：${id}`,
      toastFx: (fx: string) => `已切换棚感：${fx}`,
    },
    ai: {
      title: "AI 协同与诊断 · AI Co-Pilot & Inspector",
      subtitle: "这里是 AI 与开发者视角：实时控制总线、结构化 MusicIR JSON 与操作记录。",
      busLabel: "实时总线 · Control Bus",
      selectedContext: "当前选区上下文 · Context",
      noSelection: "尚未选中轨道（可在「声音与混音」点击任意轨道）",
      feedbackPlaceholder: "告诉 AI 哪里听着不满意，例如：「钢琴太挤了，轻一点、再暖一点」…（Phase C 将接入本机 CLI 自动执行）",
      copyPrompt: "复制指令 · Copy",
      copiedToast: "已复制带上下文的修改指令，可直接发给 AI 执行",
      irTitle: "结构化语义 · MusicIR JSON",
      irCopy: "复制 JSON",
      irCopied: "已复制 MusicIR JSON",
      logsTitle: "实时协同记录 · Activity Log",
      noLogs: "暂无 AI 或界面操作记录。",
      showRaw: "展开原始 JSON",
      hideRaw: "收起原始 JSON",
    },
  },
  en: {
    appTitle: "Music Studio",
    appSubtitle: "Human-AI Co-Creation DAW",
    aiConnected: "AI Live",
    aiReconnecting: "AI Reconnecting…",
    aiConnecting: "AI Connecting…",
    sessionsHeading: "Sessions",
    noSessions: "No sessions yet. Create one via CLI or MCP.",
    refresh: "Refresh",
    renderExport: "Render & Export",
    rendering: "Rendering…",
    renderedSec: (s: number | string) => `Rendered (${s}s)`,
    renderFailed: (m: string) => `Render failed: ${m}`,
    undo: "Undo",
    redo: "Redo",
    themeLight: "Light",
    themeDark: "Dark",
    play: "Play",
    pause: "Pause",
    noAudioYet: "No audio rendered yet. Click Render & Export to generate.",
    downloadMidi: "MIDI",
    downloadWav: "WAV",
    downloadMp3: "MP3",
    nav: {
      overview: "Overview",
      overviewSub: "Story & Playback",
      mixer: "Studio & Mixer",
      mixerSub: "Tracks & Tone",
      vocals: "Voicebanks & FX",
      vocalsSub: "Singers & Space",
      ai: "AI Inspector",
      aiSub: "IR & Live Bus",
    },
    meta: {
      key: "Key",
      bpm: "BPM",
      meter: "Time",
      notes: "Notes",
      duration: "Duration",
      bars: "Bars",
      style: "Style",
    },
    overview: {
      heroHint: "Understand your song structure and energy visually — no music theory required.",
      structureTitle: "Structure & Energy",
      noBars: "No bar semantics available yet.",
      mixHealthOk: (bars: number) => `Balanced spectrum — no frequency clash across ${bars} bars`,
      mixHealthWarn: (count: number) => `${count} potential crowding / muddiness note(s)`,
      quickActions: "Quick Actions",
      askAiTip: "Spot something off? Select a track or bar to direct AI edits (live CLI runner lands in Phase C).",
      visualTitle: "Visual Preview",
      pianoroll: "Piano Roll",
      spectrum: "Spectrum",
      noVisuals: "No preview images yet. Click Render & Export to generate.",
      barLabel: (n: number) => `Bar ${n}`,
      notesUnit: (n: number) => `${n} notes`,
    },
    mixer: {
      title: "Multi-Track Console",
      subtitle: "Balance level, stereo pan, and space per track. Changes save automatically.",
      presetsLabel: "Scene Presets",
      presetBalanced: "Balanced",
      presetVocalFocus: "Vocal Focus",
      presetSoftAmbient: "Soft Ambient",
      volume: "Vol",
      pan: "Pan",
      panCenter: "Center",
      panLeft: (v: number) => `L ${v}`,
      panRight: (v: number) => `R ${v}`,
      reverb: "Space",
      mute: "Mute",
      solo: "Solo",
      noTracks: "No tracks in this session yet.",
      notesCount: (n: number) => `${n} notes`,
      channelLabel: (ch: number) => `Ch ${ch}`,
      selectedForAi: "Selected for AI",
      selectTrackHint: "Click to target",
      toastAppliedPreset: (name: string) => `Applied preset: ${name}`,
    },
    vocals: {
      title: "Pluggable Voicebanks",
      subtitle: "White-box DiffSinger ONNX singers with hot-swap comparison.",
      activeBadge: "Active",
      recommendedBadge: "Default Baseline",
      fxTitle: "Vocal FX & Space Presets",
      fxSubtitle: "Restrained studio chains that preserve natural close-mic clarity.",
      externalSlotsTitle: "External White-Box Slots",
      externalSlotsDesc: "Reserved round-trip slots for external vocal engines and timbre conversion.",
      toastVb: (id: string) => `Voicebank selected: ${id}`,
      toastFx: (fx: string) => `FX preset selected: ${fx}`,
    },
    ai: {
      title: "AI Co-Pilot & Inspector",
      subtitle: "Machine-readable view for AI and power users: live bus, MusicIR JSON, and activity log.",
      busLabel: "Control Bus",
      selectedContext: "Selected Context",
      noSelection: "No track selected (click a track in Studio & Mixer)",
      feedbackPlaceholder: "Tell AI what to improve, e.g. 'Soften the piano in bar 5 and add warmth'… (auto CLI dispatch lands in Phase C)",
      copyPrompt: "Copy Prompt",
      copiedToast: "Copied context-rich edit prompt",
      irTitle: "Structured MusicIR JSON",
      irCopy: "Copy JSON",
      irCopied: "Copied MusicIR JSON",
      logsTitle: "Activity Log",
      noLogs: "No AI or UI commands yet.",
      showRaw: "Show Raw JSON",
      hideRaw: "Hide Raw JSON",
    },
  },
} as const;

export type I18nMessages = (typeof MESSAGES)["zh"];

export function getMessages(locale: Locale): I18nMessages {
  return MESSAGES[locale] as unknown as I18nMessages;
}

const ROLE_LABELS: Record<string, { zh: string; en: string }> = {
  lead: { zh: "主旋律 · Lead", en: "Lead" },
  melody: { zh: "主旋律 · Melody", en: "Melody" },
  vocal: { zh: "人声 · Vocal", en: "Vocal" },
  vocal_dsp: { zh: "人声 · Vocal", en: "Vocal" },
  harmony: { zh: "和声铺底 · Harmony", en: "Harmony" },
  chords: { zh: "和弦 · Chords", en: "Chords" },
  accompaniment: { zh: "伴奏 · Accomp.", en: "Accompaniment" },
  bass: { zh: "低音 · Bass", en: "Bass" },
  drums: { zh: "鼓组 · Drums", en: "Drums" },
  percussion: { zh: "打击乐 · Percussion", en: "Percussion" },
  pad: { zh: "氛围铺底 · Pad", en: "Pad" },
  midi: { zh: "乐器 · MIDI", en: "MIDI" },
  chip: { zh: "复古音色 · Chip", en: "Chip" },
};

export function formatRole(role: string, locale: Locale): string {
  const key = role.toLowerCase();
  const entry = ROLE_LABELS[key];
  if (entry) return entry[locale];
  return role;
}

const FX_LABELS: Record<string, { zh: string; en: string; descZh: string; descEn: string }> = {
  studio_raw: {
    zh: "录音棚原声 · Studio Raw",
    en: "Studio Raw",
    descZh: "近麦纯净暖感，零混响零回声（默认推荐）",
    descEn: "Clean close-mic warmth, zero reverb/delay (recommended).",
  },
  studio_ballad: {
    zh: "抒情棚感 · Studio Ballad",
    en: "Studio Ballad",
    descZh: "细腻预延迟 + 避让混响，适合抒情主歌与副歌",
    descEn: "Subtle pre-delay and ducked reverb tailored for ballads.",
  },
  dry: {
    zh: "纯干声 · Dry",
    en: "Dry",
    descZh: "完全未加效果的原始合成输出",
    descEn: "Completely unprocessed dry signal.",
  },
  intimate_room: {
    zh: "小房间 · Intimate Room",
    en: "Intimate Room",
    descZh: "轻柔自然早期反射，像坐在身边清唱",
    descEn: "Gentle short reflections for an up-close feel.",
  },
  vocal_plate: {
    zh: "板式混响 · Vocal Plate",
    en: "Vocal Plate",
    descZh: "克制人声亮泽空间，经典流行棚感",
    descEn: "Restrained classic plate sheen for pop vocals.",
  },
  ballad_hall: {
    zh: "厅堂空间 · Ballad Hall",
    en: "Ballad Hall",
    descZh: "更宽阔的尾音空间，适合空灵慢歌",
    descEn: "Wider tail suited for sparse slow ballads.",
  },
};

export function formatFxPreset(preset: string, locale: Locale): { label: string; desc: string } {
  const entry = FX_LABELS[preset];
  if (!entry) {
    return {
      label: preset,
      desc: locale === "zh" ? "自定义人声效果预设" : "Custom vocal FX preset",
    };
  }
  return {
    label: entry[locale],
    desc: locale === "zh" ? entry.descZh : entry.descEn,
  };
}

export function formatVoicebankName(id: string, locale: Locale): { title: string; isBaseline: boolean } {
  const lower = id.toLowerCase();
  if (lower.includes("dongfangzhizi")) {
    return {
      title: locale === "zh" ? "东方栀子 Era · 26.10.13" : "Dongfangzhizi Era 26.10.13",
      isBaseline: true,
    };
  }
  if (lower.includes("chiaki")) {
    return {
      title: locale === "zh" ? "CHiAKi · 多语种声库" : "CHiAKi Multilingual",
      isBaseline: false,
    };
  }
  if (lower.includes("qixuan")) {
    return {
      title: locale === "zh" ? "绮萱 Qixuan · v2.7.0" : "Qixuan v2.7.0",
      isBaseline: false,
    };
  }
  return { title: id, isBaseline: false };
}

export function formatStyleName(style: string | undefined, locale: Locale): string {
  const map: Record<string, { zh: string; en: string }> = {
    chinese_traditional: { zh: "中国风", en: "Chinese Traditional" },
    classical: { zh: "古典", en: "Classical" },
    pop_piano: { zh: "流行钢琴", en: "Pop Piano" },
    lofi: { zh: "Lo-Fi", en: "Lo-Fi" },
    chiptune_8bit: { zh: "8-bit 复古", en: "8-bit Chiptune" },
    ambient_score: { zh: "氛围配乐", en: "Ambient Score" },
  };
  if (!style) return locale === "zh" ? "自定义" : "Custom";
  return map[style]?.[locale] || style;
}

export function formatScaleName(scale: string | undefined, locale: Locale): string {
  const map: Record<string, { zh: string; en: string }> = {
    major: { zh: "大调", en: "Major" },
    minor: { zh: "小调", en: "Minor" },
    pentatonic_major: { zh: "五声大调", en: "Pentatonic" },
    pentatonic_minor: { zh: "五声小调", en: "Pent. Minor" },
    dorian: { zh: "多利亚", en: "Dorian" },
    mixolydian: { zh: "混合利底亚", en: "Mixolydian" },
  };
  if (!scale) return "";
  return map[scale]?.[locale] || scale;
}
