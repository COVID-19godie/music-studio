import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  AudioLines,
  CheckCircle2,
  Download,
  FolderOpen,
  Globe,
  Mic2,
  Moon,
  Music2,
  Pause,
  Play,
  Redo2,
  RefreshCw,
  Repeat,
  Sun,
  Undo2,
  Wand2,
} from "lucide-react";
import { api } from "./api";
import { AudioEngine } from "./audio/AudioEngine";
import { AIComposer, type ABState } from "./components/AIComposer";
import { EnsemblePicker } from "./components/EnsemblePicker";
import { ProjectView } from "./components/ProjectView";
import { Timeline } from "./components/Timeline";
import { VocalsView } from "./components/VocalsView";
import { formatStyleName, getMessages } from "./i18n";
import type {
  AiLogEntry,
  EnsembleCatalog,
  Locale,
  MusicIR,
  SessionDetail,
  SessionSummary,
  StemInfo,
  ThemeMode,
  TrackMixer,
  UiCommand,
  UiTab,
  VoicebankInfo,
} from "./types";

declare global {
  interface Window {
    __MUSIC_STUDIO_AI__?: {
      getState: () => Record<string, unknown>;
      sendCommand: (action: string, payload?: Record<string, unknown>) => Promise<void>;
    };
  }
}

function getInitialLocale(): Locale {
  const saved = localStorage.getItem("ms_locale");
  return saved === "zh" || saved === "en" ? saved : "zh";
}

function getInitialTheme(): ThemeMode {
  const saved = localStorage.getItem("ms_theme");
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function normalizeTab(tab: string | undefined): UiTab {
  if (tab === "studio" || tab === "sound" || tab === "project") return tab;
  if (tab === "vocals") return "sound";
  if (tab === "ir" || tab === "ai") return "project";
  return "studio";
}

function formatTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function App() {
  const [locale, setLocale] = useState<Locale>(getInitialLocale);
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [activeTab, setActiveTab] = useState<UiTab>("studio");

  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [ir, setIr] = useState<MusicIR | null>(null);
  const [stems, setStems] = useState<StemInfo[]>([]);

  const [voicebanks, setVoicebanks] = useState<VoicebankInfo[]>([]);
  const [fxPresets, setFxPresets] = useState<string[]>([]);
  const [externalSlots, setExternalSlots] = useState<string[]>([]);
  const [activeVoicebank, setActiveVoicebank] = useState("dongfangzhizi_era_diffsinger_ce_26.10.13");
  const [activeFx, setActiveFx] = useState("studio_raw");
  const [ensembleCatalog, setEnsembleCatalog] = useState<EnsembleCatalog | null>(null);
  const [ensembleOpen, setEnsembleOpen] = useState(false);
  const [ensembleBusy, setEnsembleBusy] = useState(false);

  const [selectedTrack, setSelectedTrack] = useState<string | null>(null);
  const [highlightTrack, setHighlightTrack] = useState<string | null>(null);
  const [barStart, setBarStart] = useState<number | null>(null);
  const [barEnd, setBarEnd] = useState<number | null>(null);
  const [loopEnabled, setLoopEnabled] = useState(false);

  const [aiLogs, setAiLogs] = useState<AiLogEntry[]>([]);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiBusyTrack, setAiBusyTrack] = useState<string | null>(null);
  const [abState, setAbState] = useState<ABState | null>(null);
  const [snapshotA, setSnapshotA] = useState<{
    mixers: Record<string, TrackMixer>;
    stems: StemInfo[];
  } | null>(null);
  const [snapshotB, setSnapshotB] = useState<{
    mixers: Record<string, TrackMixer>;
    stems: StemInfo[];
  } | null>(null);

  const [wsConnected, setWsConnected] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [autoPreview, setAutoPreview] = useState(true);
  const [toast, setToast] = useState<string | null>(null);
  const [bust, setBust] = useState(() => `?t=${Date.now()}`);

  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [stemsLoading, setStemsLoading] = useState(false);

  const engineRef = useRef<AudioEngine | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const aiInputRef = useRef<HTMLInputElement | null>(null);
  const mixerDebounceRef = useRef<Map<string, number>>(new Map());

  const zh = locale === "zh";
  const t = useMemo(() => getMessages(locale), [locale]);

  useEffect(() => {
    const engine = new AudioEngine();
    engine.setCallbacks(
      (sec) => setCurrentTime(sec),
      () => setPlaying(false)
    );
    engineRef.current = engine;
    return () => {
      engine.dispose();
      engineRef.current = null;
    };
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    localStorage.setItem("ms_theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.lang = locale === "zh" ? "zh-CN" : "en";
    localStorage.setItem("ms_locale", locale);
  }, [locale]);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToast(null), 2800);
  }, []);

  const pushUiState = useCallback(
    (overrides?: Partial<Record<string, unknown>>) => {
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      ws.send(
        JSON.stringify({
          type: "state_update",
          state: {
            session_id: sessionId,
            active_tab: activeTab,
            playing,
            current_time: Number(currentTime.toFixed(2)),
            voicebank: activeVoicebank,
            fx_preset: activeFx,
            locale,
            theme,
            selected_track: selectedTrack,
            bar_start: barStart,
            bar_end: barEnd,
            auto_preview: autoPreview,
            ...overrides,
          },
        })
      );
    },
    [sessionId, activeTab, playing, currentTime, activeVoicebank, activeFx, locale, theme, selectedTrack, barStart, barEnd, autoPreview]
  );

  const appendLog = useCallback((entry: AiLogEntry) => {
    setAiLogs((prev) => [entry, ...prev].slice(0, 40));
  }, []);

  const secPerBar = useMemo(() => {
    const bpm = detail?.project.bpm || 120;
    const beats = detail?.project.time_sig_num || 4;
    return (beats * 60) / Math.max(20, bpm);
  }, [detail?.project.bpm, detail?.project.time_sig_num]);

  useEffect(() => {
    const engine = engineRef.current;
    if (!engine) return;
    if (loopEnabled && barStart !== null && barEnd !== null) {
      engine.setLoop(true, (barStart - 1) * secPerBar, barEnd * secPerBar);
    } else {
      engine.setLoop(false, 0, duration || 0);
    }
  }, [loopEnabled, barStart, barEnd, secPerBar, duration]);

  const loadVoicebanks = useCallback(async () => {
    try {
      const [data, ens] = await Promise.all([api.getVoicebanks(), api.getEnsembles()]);
      setVoicebanks(data.voicebanks || []);
      setFxPresets(data.fx_presets || []);
      setExternalSlots(data.external_slots || []);
      setEnsembleCatalog(ens);
    } catch {
      // non-fatal
    }
  }, []);

  const loadSession = useCallback(async (sid: string, keepPlayback = false) => {
    if (!keepPlayback) {
      engineRef.current?.pause();
      setPlaying(false);
      setCurrentTime(0);
    }
    setSessionId(sid);
    setBust(`?t=${Date.now()}`);
    setStemsLoading(true);
    try {
      const [det, irData, logsData, stemsData] = await Promise.all([
        api.getSession(sid),
        api.getIr(sid),
        api.getLogs(sid, 24),
        api.getStems(sid, true),
      ]);
      setDetail(det);
      setIr(irData);
      setStems(stemsData.stems || []);
      setAiLogs(
        (logsData.logs || []).map((x) => ({
          action: x.action,
          actor: x.actor,
          detail: x.note || "",
          ts: (x.ts || "").slice(11, 19),
        }))
      );

      const stemMap = Object.fromEntries((stemsData.stems || []).map((s) => [s.track_id, s]));
      const loadedDur = await engineRef.current?.loadStems(
        det.project.tracks.map((tr) => ({
          trackId: tr.id,
          url: stemMap[tr.id]?.url || null,
          mixer: tr.mixer,
          mtime: stemMap[tr.id]?.mtime,
        }))
      );
      setDuration(loadedDur || stemsData.duration_sec || det.diagnostics.duration_sec || 0);
    } finally {
      setStemsLoading(false);
    }
  }, []);

  const loadSessions = useCallback(
    async (preferId?: string | null) => {
      const data = await api.listSessions();
      const list = data.sessions || [];
      setSessions(list);
      if (!list.length) {
        setDetail(null);
        setIr(null);
        setStems([]);
        return;
      }
      const target = preferId && list.some((x) => x.id === preferId) ? preferId : list[0].id;
      await loadSession(target);
    },
    [loadSession]
  );

  const handleAiCommand = useCallback(
    async (cmd: UiCommand & { tracks?: StemInfo[]; session_id?: string }) => {
      if (cmd.type === "stem_updated" && Array.isArray(cmd.tracks)) {
        const updatedTracks = cmd.tracks;
        setStems((prev) => {
          const map = new Map(prev.map((s) => [s.track_id, s]));
          for (const u of updatedTracks) map.set(u.track_id, u);
          return Array.from(map.values());
        });
        for (const u of updatedTracks) {
          if (u.url) {
            await engineRef.current?.hotSwapTrack(u.track_id, u.url, u.mtime);
          }
        }
        return;
      }

      const { action, payload = {}, actor = "ai" } = cmd;
      appendLog({
        action,
        actor,
        detail: JSON.stringify(payload),
        ts: new Date().toTimeString().slice(0, 8),
      });

      if (action === "switch_session" && typeof payload.session_id === "string") {
        await loadSession(payload.session_id);
      } else if (action === "show_tab" && typeof payload.tab === "string") {
        setActiveTab(normalizeTab(payload.tab));
      } else if (action === "play") {
        await engineRef.current?.play();
        setPlaying(true);
      } else if (action === "pause") {
        engineRef.current?.pause();
        setPlaying(false);
      } else if (action === "seek" && typeof payload.time === "number") {
        engineRef.current?.seek(payload.time);
      } else if (action === "set_voicebank" && typeof payload.voicebank === "string") {
        setActiveVoicebank(payload.voicebank);
        showToast(t.vocals.toastVb(payload.voicebank));
      } else if (action === "set_fx_preset" && typeof payload.preset === "string") {
        setActiveFx(payload.preset);
        showToast(t.vocals.toastFx(payload.preset));
      } else if (action === "highlight_track") {
        const trk = typeof payload.track === "string" ? payload.track : null;
        setHighlightTrack(trk);
        setSelectedTrack(trk);
      } else if (action === "set_locale" && (payload.locale === "zh" || payload.locale === "en")) {
        setLocale(payload.locale);
      } else if (action === "set_theme" && (payload.theme === "light" || payload.theme === "dark")) {
        setTheme(payload.theme);
      } else if (action === "toast" && typeof payload.message === "string") {
        showToast(payload.message);
      } else if (action === "refresh") {
        await loadSessions(sessionId);
      }
      pushUiState();
    },
    [appendLog, loadSession, loadSessions, pushUiState, sessionId, showToast, t.vocals]
  );

  useEffect(() => {
    void Promise.all([loadVoicebanks(), loadSessions()]);
  }, [loadVoicebanks, loadSessions]);

  const handleAiCommandRef = useRef(handleAiCommand);
  handleAiCommandRef.current = handleAiCommand;

  useEffect(() => {
    let alive = true;
    let timer: number | null = null;
    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/ui`);
      wsRef.current = ws;
      ws.onopen = () => {
        if (!alive) return;
        setWsConnected(true);
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data) as UiCommand & { tracks?: StemInfo[] };
          if (msg.type === "ui_command" || msg.type === "stem_updated") {
            void handleAiCommandRef.current(msg);
          }
        } catch {
          // ignore
        }
      };
      ws.onclose = () => {
        if (!alive) return;
        setWsConnected(false);
        timer = window.setTimeout(connect, 2200);
      };
    };
    connect();
    return () => {
      alive = false;
      if (timer) window.clearTimeout(timer);
      wsRef.current?.close();
    };
  }, []);

  useEffect(() => {
    window.__MUSIC_STUDIO_AI__ = {
      getState: () => ({
        sessionId,
        activeTab,
        voicebank: activeVoicebank,
        fxPreset: activeFx,
        locale,
        theme,
        selectedTrack,
        barStart,
        barEnd,
        loopEnabled,
        autoPreview,
        playing,
        currentTime: Number(currentTime.toFixed(2)),
        duration: Number(duration.toFixed(2)),
        stemsCount: stems.length,
        abActive: abState?.active || null,
      }),
      sendCommand: (action, payload = {}) =>
        handleAiCommand({ action, payload, actor: "js_bridge" }),
    };
  }, [
    sessionId,
    activeTab,
    activeVoicebank,
    activeFx,
    locale,
    theme,
    selectedTrack,
    barStart,
    barEnd,
    loopEnabled,
    autoPreview,
    playing,
    currentTime,
    duration,
    stems.length,
    abState?.active,
    handleAiCommand,
  ]);

  const handleUpdateMixer = useCallback(
    (
      trackId: string,
      patch: { volume?: number; pan?: number; mute?: boolean; solo?: boolean; reverb?: number }
    ) => {
      engineRef.current?.updateMixer(trackId, patch);
      setDetail((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          project: {
            ...prev.project,
            tracks: prev.project.tracks.map((tr) =>
              tr.id === trackId ? { ...tr, mixer: { ...tr.mixer, ...patch } } : tr
            ),
          },
        };
      });

      if (!sessionId) return;
      const existing = mixerDebounceRef.current.get(trackId);
      if (existing) window.clearTimeout(existing);
      const timer = window.setTimeout(() => {
        void api.setMixer(sessionId, { track: trackId, ...patch });
      }, 120);
      mixerDebounceRef.current.set(trackId, timer);
    },
    [sessionId]
  );

  const handleApplyPreset = async (preset: "balanced" | "vocal_focus" | "soft_ambient") => {
    if (!sessionId || !detail) return;
    const roleMap = Object.fromEntries((ir?.tracks || []).map((tr) => [tr.id, tr.role.toLowerCase()]));
    for (const trk of detail.project.tracks) {
      const role = roleMap[trk.id] || trk.type.toLowerCase();
      const isVocal = role.includes("vocal") || role.includes("lead") || role.includes("melody");
      const patch =
        preset === "balanced"
          ? { volume: 0.85, reverb: 0.2, mute: false, solo: false }
          : preset === "vocal_focus"
          ? { volume: isVocal ? 1.12 : 0.62, reverb: isVocal ? 0.14 : 0.28, mute: false, solo: false }
          : { volume: isVocal ? 0.82 : 0.72, reverb: 0.38, mute: false, solo: false };
      handleUpdateMixer(trk.id, patch);
    }
    showToast(
      zh
        ? `已实时切换氛围：${preset === "balanced" ? "均衡原声" : preset === "vocal_focus" ? "突出人声" : "柔和铺底"}`
        : `Preset: ${preset}`
    );
  };

  const handleAiEdit = async (prompt: string) => {
    if (!sessionId || !detail || aiBusy) return;
    const prevMixers: Record<string, TrackMixer> = {};
    for (const tr of detail.project.tracks) prevMixers[tr.id] = { ...tr.mixer };
    const prevStems = stems.map((s) => ({ ...s }));

    setAiBusy(true);
    try {
      const res = await api.aiEdit(sessionId, {
        prompt,
        track: selectedTrack,
        bar_start: barStart,
        bar_end: barEnd,
      });

      appendLog({
        action: res.status === "applied" ? "ai-edit" : "ai-edit-queued",
        actor: "studio_ai",
        detail: `${prompt} → ${res.summary}`,
        ts: new Date().toTimeString().slice(0, 8),
      });

      if (res.status === "applied") {
        setSnapshotA({ mixers: prevMixers, stems: prevStems });

        const nextMixers = { ...prevMixers };
        if (res.mixer) {
          nextMixers[res.track_id] = { ...res.mixer };
          engineRef.current?.updateMixer(res.track_id, res.mixer);
          setDetail((prev) => {
            if (!prev) return prev;
            return {
              ...prev,
              project: {
                ...prev.project,
                tracks: prev.project.tracks.map((tr) =>
                  tr.id === res.track_id ? { ...tr, mixer: res.mixer! } : tr
                ),
              },
            };
          });
        }

        let nextStems = prevStems;
        if (res.needs_stem_rerender && res.updated_stem) {
          setAiBusyTrack(res.track_id);
          const u = res.updated_stem;
          nextStems = prevStems.map((s) => (s.track_id === u.track_id ? u : s));
          setStems(nextStems);
          if (u.url) {
            await engineRef.current?.hotSwapTrack(u.track_id, u.url, u.mtime);
          }
          setAiBusyTrack(null);
        }

        setSnapshotB({ mixers: nextMixers, stems: nextStems });
        setAbState({ summary: res.summary, active: "B" });

        if (autoPreview && !playing) {
          const startSec = barStart !== null ? (barStart - 1) * secPerBar : 0;
          await engineRef.current?.play(startSec);
          setPlaying(true);
        }
      } else {
        showToast(res.summary);
      }
    } catch (err) {
      showToast(String(err));
    } finally {
      setAiBusy(false);
      setAiBusyTrack(null);
    }
  };

  const handleSelectAB = async (ver: "A" | "B") => {
    const snap = ver === "A" ? snapshotA : snapshotB;
    if (!snap || !abState) return;
    engineRef.current?.setAllMixers(snap.mixers);
    setDetail((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        project: {
          ...prev.project,
          tracks: prev.project.tracks.map((tr) =>
            snap.mixers[tr.id] ? { ...tr, mixer: snap.mixers[tr.id] } : tr
          ),
        },
      };
    });
    setStems(snap.stems);
    for (const s of snap.stems) {
      const other = (ver === "A" ? snapshotB : snapshotA)?.stems.find((x) => x.track_id === s.track_id);
      if (s.url && other && (s.mtime !== other.mtime || s.peaks.length !== other.peaks.length)) {
        await engineRef.current?.hotSwapTrack(s.track_id, s.url, s.mtime);
      }
    }
    setAbState({ ...abState, active: ver });
  };

  const handleUndoAB = async () => {
    if (!sessionId) return;
    try {
      await api.undo(sessionId);
      setAbState(null);
      setSnapshotA(null);
      setSnapshotB(null);
      await loadSession(sessionId, true);
      showToast(zh ? "已撤销到上一版本" : "Reverted to previous version");
    } catch {
      showToast(zh ? "暂无可撤销记录" : "Nothing to undo");
    }
  };

  const handleExportMaster = async () => {
    if (!sessionId) return;
    setExporting(true);
    try {
      const res = await api.renderSession(sessionId);
      showToast(zh ? `高质量成品已导出 (${res.duration_sec}s)` : `Exported master (${res.duration_sec}s)`);
      await loadSession(sessionId, true);
    } catch (err) {
      showToast(String(err));
    } finally {
      setExporting(false);
    }
  };

  const togglePlay = async () => {
    const engine = engineRef.current;
    if (!engine) return;
    if (playing) {
      engine.pause();
      setPlaying(false);
    } else {
      await engine.play();
      setPlaying(true);
    }
  };

  const handlePlaySelection = async () => {
    const startSec = barStart !== null ? (barStart - 1) * secPerBar : 0;
    await engineRef.current?.play(startSec);
    setPlaying(true);
  };

  const navItems: { id: UiTab; label: string; sub: string; icon: typeof AudioLines }[] = [
    { id: "studio", label: zh ? "创作" : "Studio", sub: zh ? "Studio · 时间轴与混音" : "Timeline & Live AI", icon: AudioLines },
    { id: "sound", label: zh ? "声音" : "Sound", sub: zh ? "Sound · 歌手与棚感" : "Voicebanks & FX", icon: Mic2 },
    { id: "project", label: zh ? "工程" : "Project", sub: zh ? "Project · 导出与诊断" : "Export & Inspector", icon: FolderOpen },
  ];

  const warnings = ir?.mix_warnings || [];

  return (
    <div className="flex h-full flex-col bg-[var(--bg)] text-[var(--text)]">
      {/* Top Bar */}
      <header className="apple-glass sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-[var(--border)] px-5 py-2.5">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[var(--accent)] text-white shadow-sm">
            <Music2 className="h-4 w-4" />
          </div>
          <div className="flex items-center gap-2 min-w-0">
            <span className="text-[15px] font-semibold tracking-tight truncate">Music Studio</span>
            <span
              className="hidden sm:inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium"
              style={{
                background: wsConnected ? "var(--success-soft)" : "var(--danger-soft)",
                color: wsConnected ? "var(--success)" : "var(--danger)",
              }}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {wsConnected ? (zh ? "实时" : "Live") : (zh ? "重连" : "Sync")}
            </span>
          </div>

          {/* Inline Transport */}
          <div className="ml-2 flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-2 py-1">
            <button
              onClick={togglePlay}
              disabled={stemsLoading || !detail}
              className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--accent)] text-white transition hover:bg-[var(--accent-hover)] disabled:opacity-40 cursor-pointer"
              title={playing ? t.pause : t.play}
            >
              {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5 ml-0.5" />}
            </button>
            <button
              onClick={() => setLoopEnabled((v) => !v)}
              title={zh ? "循环选区 Loop" : "Loop Selection"}
              className="flex h-7 w-7 items-center justify-center rounded-full transition cursor-pointer"
              style={{
                background: loopEnabled ? "var(--accent-soft)" : "transparent",
                color: loopEnabled ? "var(--accent)" : "var(--text-muted)",
              }}
            >
              <Repeat className="h-3.5 w-3.5" />
            </button>
            <span className="pr-1.5 text-[12px] font-medium text-[var(--text-secondary)] tabular-nums">
              {formatTime(currentTime)} <span className="text-[var(--text-muted)]">/ {formatTime(duration)}</span>
            </span>
          </div>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap justify-end">
          <button
            onClick={() => setAutoPreview((v) => !v)}
            className="hidden md:inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[12px] font-medium transition cursor-pointer"
            style={{
              background: autoPreview ? "var(--success-soft)" : "var(--surface)",
              borderColor: autoPreview ? "var(--success)" : "var(--border)",
              color: autoPreview ? "var(--success)" : "var(--text-muted)",
            }}
            title={zh ? "修改后自动实时试听" : "Automatically audition edits"}
          >
            <span className="h-1.5 w-1.5 rounded-full bg-current" />
            {zh ? (autoPreview ? "自动试听" : "手动试听") : autoPreview ? "Auto Audition" : "Manual"}
          </button>

          <button
            onClick={() => void handleUndoAB()}
            title={t.undo}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--accent)] cursor-pointer"
          >
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => sessionId && void api.redo(sessionId).then(() => loadSession(sessionId, true)).catch(() => {})}
            title={t.redo}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--accent)] cursor-pointer"
          >
            <Redo2 className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => void loadSessions(sessionId)}
            title={t.refresh}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--accent)] cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setLocale((l) => (l === "zh" ? "en" : "zh"))}
            className="inline-flex h-8 items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface)] px-2.5 text-[12px] font-medium text-[var(--text)] hover:border-[var(--accent)] cursor-pointer"
          >
            <Globe className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            {zh ? "中/EN" : "EN/中"}
          </button>
          <button
            onClick={() => setTheme((m) => (m === "dark" ? "light" : "dark"))}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--accent)] cursor-pointer"
          >
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
          <button
            onClick={() => void handleExportMaster()}
            disabled={exporting || !sessionId}
            className="inline-flex h-8 items-center gap-1.5 rounded-full bg-[var(--text)] px-3.5 text-[12px] font-medium text-[var(--bg)] transition hover:opacity-90 disabled:opacity-40 cursor-pointer"
            title={zh ? "高质量母带导出" : "Export high-quality master"}
          >
            <Download className="h-3.5 w-3.5" />
            {exporting ? (zh ? "导出中…" : "Exporting…") : (zh ? "导出成品" : "Export")}
          </button>
        </div>
      </header>

      {/* Main Layout */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <aside className="hidden md:flex w-[240px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)]/70 p-3 overflow-y-auto">
          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition cursor-pointer"
                  style={{
                    background: active ? "var(--accent-soft)" : "transparent",
                    color: active ? "var(--accent)" : "var(--text)",
                  }}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <div className="min-w-0">
                    <div className="text-[13px] font-semibold truncate">{item.label}</div>
                    <div
                      className="text-[10px] truncate"
                      style={{ color: active ? "var(--accent)" : "var(--text-muted)" }}
                    >
                      {item.sub}
                    </div>
                  </div>
                </button>
              );
            })}
          </nav>

          <div className="mt-5 flex-1 min-h-0">
            <div className="mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
              {zh ? "作品库 · Sessions" : "Sessions"}
            </div>
            <div className="space-y-1 overflow-y-auto max-h-[calc(100vh-280px)]">
              {sessions.map((s) => {
                const selected = s.id === sessionId;
                return (
                  <button
                    key={s.id}
                    onClick={() => void loadSession(s.id)}
                    className="w-full rounded-xl px-2.5 py-2 text-left transition cursor-pointer"
                    style={{
                      background: selected ? "var(--surface-subtle)" : "transparent",
                      borderLeft: selected ? "3px solid var(--accent)" : "3px solid transparent",
                    }}
                  >
                    <div className="truncate text-[12px] font-medium text-[var(--text)]">
                      {s.title}
                    </div>
                    <div className="mt-0.5 truncate text-[10px] text-[var(--text-muted)] tabular-nums">
                      {formatStyleName(s.style, locale)} · {Math.round(s.bpm)} BPM
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </aside>

        {/* Central Canvas */}
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <main className="flex-1 overflow-y-auto p-4 md:p-6">
            <div className="mx-auto max-w-[1220px] space-y-4">
              {activeTab === "studio" && (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2.5 min-w-0">
                      <h1 className="text-[20px] font-semibold tracking-tight truncate">
                        {detail?.project.title || "Music Studio"}
                      </h1>
                      {detail && (
                        <span className="rounded-full bg-[var(--surface)] border border-[var(--border)] px-2.5 py-0.5 text-[11px] text-[var(--text-secondary)] tabular-nums">
                          {formatStyleName(detail.project.style, locale)} · {Math.round(detail.project.bpm)} BPM · {detail.project.key}
                        </span>
                      )}
                      {warnings.length > 0 ? (
                        <span
                          className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium"
                          style={{ background: "var(--warning-soft)", color: "var(--warning)" }}
                        >
                          <AlertTriangle className="h-3 w-3" />
                          {zh ? `${warnings.length} 处略挤` : `${warnings.length} clash`}
                        </span>
                      ) : (
                        detail && (
                          <span
                            className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium"
                            style={{ background: "var(--success-soft)", color: "var(--success)" }}
                          >
                            <CheckCircle2 className="h-3 w-3" />
                            {zh ? "频段均衡" : "Balanced"}
                          </span>
                        )
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        onClick={() => setEnsembleOpen(true)}
                        className="mr-1.5 inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] px-3.5 py-1 text-[12px] font-semibold text-white shadow-sm transition hover:bg-[var(--accent-hover)] cursor-pointer"
                      >
                        <Music2 className="h-3.5 w-3.5" />
                        {zh ? "换乐队 · Ensemble" : "Ensembles"}
                      </button>
                      <span className="mr-1 inline-flex items-center gap-1 text-[11px] font-medium text-[var(--text-muted)]">
                        <Wand2 className="h-3 w-3" />
                        {zh ? "氛围" : "Scene"}
                      </span>
                      {(
                        [
                          { id: "balanced", zh: "均衡原声", en: "Balanced" },
                          { id: "vocal_focus", zh: "突出人声", en: "Vocal Focus" },
                          { id: "soft_ambient", zh: "柔和铺底", en: "Soft Ambient" },
                        ] as const
                      ).map((p) => (
                        <button
                          key={p.id}
                          onClick={() => void handleApplyPreset(p.id)}
                          className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 text-[12px] font-medium text-[var(--text-secondary)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] cursor-pointer"
                        >
                          {zh ? p.zh : p.en}
                        </button>
                      ))}
                    </div>
                  </div>

                  {detail ? (
                    <Timeline
                      locale={locale}
                      tracks={detail.project.tracks}
                      stems={stems}
                      ir={ir}
                      bpm={detail.project.bpm}
                      timeSigNum={detail.project.time_sig_num}
                      durationSec={duration}
                      currentTime={currentTime}
                      selectedTrack={selectedTrack}
                      highlightTrack={highlightTrack}
                      barStart={barStart}
                      barEnd={barEnd}
                      loopEnabled={loopEnabled}
                      aiBusyTrack={aiBusyTrack}
                      onSelectTrack={setSelectedTrack}
                      onSelectBars={(s, e) => {
                        setBarStart(s);
                        setBarEnd(e);
                        if (s === null) setLoopEnabled(false);
                      }}
                      onSeek={(sec) => engineRef.current?.seek(sec)}
                      onPlaySelection={() => void handlePlaySelection()}
                      onToggleLoop={() => setLoopEnabled((v) => !v)}
                      onFocusAi={() => aiInputRef.current?.focus()}
                      onUpdateMixer={handleUpdateMixer}
                    />
                  ) : (
                    <div className="apple-card p-10 text-center text-[var(--text-muted)]">
                      {zh ? "正在加载干声轨道…" : "Loading stems…"}
                    </div>
                  )}

                  <p className="text-[12px] text-[var(--text-muted)]">
                    {zh
                      ? "拖动推子 / M / S 立刻生效（Web Audio 零延迟 L0）；拖拽小节尺框选片段；底部直接对 AI 说想怎么改，播放全程不中断。"
                      : "Faders, Mute & Solo apply instantly via Web Audio (L0). Drag bars to select a range and talk to AI directly below without interrupting playback."}
                  </p>
                </>
              )}

              {activeTab === "sound" && (
                <VocalsView
                  t={t}
                  locale={locale}
                  voicebanks={voicebanks}
                  fxPresets={fxPresets}
                  externalSlots={externalSlots}
                  activeVoicebank={activeVoicebank}
                  activeFx={activeFx}
                  onSelectVoicebank={(id) => {
                    setActiveVoicebank(id);
                    showToast(t.vocals.toastVb(id));
                  }}
                  onSelectFx={(fx) => {
                    setActiveFx(fx);
                    showToast(t.vocals.toastFx(fx));
                  }}
                />
              )}

              {activeTab === "project" && (
                <ProjectView
                  locale={locale}
                  detail={detail}
                  ir={ir}
                  aiLogs={aiLogs}
                  bust={bust}
                  onToast={showToast}
                />
              )}
            </div>
          </main>

          {activeTab === "studio" && (
            <div className="border-t border-[var(--border)] bg-[var(--bg)]/90 px-4 py-3 backdrop-blur-md">
              <div className="mx-auto max-w-[1220px]">
                <AIComposer
                  ref={aiInputRef}
                  locale={locale}
                  selectedTrack={selectedTrack}
                  barStart={barStart}
                  barEnd={barEnd}
                  busy={aiBusy}
                  abState={abState}
                  onClearTrack={() => setSelectedTrack(null)}
                  onClearBars={() => {
                    setBarStart(null);
                    setBarEnd(null);
                    setLoopEnabled(false);
                  }}
                  onSubmit={(prompt) => void handleAiEdit(prompt)}
                  onSelectAB={(v) => void handleSelectAB(v)}
                  onKeepAB={() => {
                    setAbState(null);
                    setSnapshotA(null);
                    setSnapshotB(null);
                    showToast(zh ? "已保留当前修改" : "Changes kept");
                  }}
                  onUndoAB={() => void handleUndoAB()}
                />
              </div>
            </div>
          )}
        </div>
      </div>

      <EnsemblePicker
        open={ensembleOpen}
        locale={locale}
        catalog={ensembleCatalog}
        currentStyle={detail?.project.style}
        busy={ensembleBusy}
        onClose={() => setEnsembleOpen(false)}
        onApply={async (ensembleId, slotOverrides) => {
          if (!sessionId) return;
          setEnsembleBusy(true);
          try {
            await api.reorchestrate(sessionId, { ensemble_id: ensembleId, slot_overrides: slotOverrides });
            setEnsembleOpen(false);
            await loadSession(sessionId, false);
            showToast(zh ? `已切换乐队：${ensembleId}` : `Applied ensemble: ${ensembleId}`);
            if (autoPreview) {
              await engineRef.current?.play(0);
              setPlaying(true);
            }
          } catch (err) {
            showToast(String(err));
          } finally {
            setEnsembleBusy(false);
          }
        }}
        onRestoreOriginal={async () => {
          if (!sessionId) return;
          setEnsembleBusy(true);
          try {
            await api.restoreOriginal(sessionId);
            setEnsembleOpen(false);
            await loadSession(sessionId, false);
            showToast(zh ? "已恢复原始钢琴 MIDI" : "Restored original MIDI");
          } catch (err) {
            showToast(String(err));
          } finally {
            setEnsembleBusy(false);
          }
        }}
      />

      {toast && (
        <div
          className="fixed bottom-24 right-6 z-50 rounded-2xl border border-[var(--border-strong)] bg-[var(--surface)] px-4 py-2 text-[13px] font-medium text-[var(--text)]"
          style={{ boxShadow: "var(--shadow-popover)" }}
        >
          {toast}
        </div>
      )}
    </div>
  );
}

export default App;
