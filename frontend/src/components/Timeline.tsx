import { useMemo, useRef, useState } from "react";
import { Headphones, Play, Repeat, Sparkles, Volume2, VolumeX, X } from "lucide-react";
import { formatRole } from "../i18n";
import type { Locale, MusicIR, StemInfo, Track } from "../types";

interface Props {
  locale: Locale;
  tracks: Track[];
  stems: StemInfo[];
  ir: MusicIR | null;
  bpm: number;
  timeSigNum: number;
  durationSec: number;
  currentTime: number;
  selectedTrack: string | null;
  highlightTrack: string | null;
  barStart: number | null;
  barEnd: number | null;
  loopEnabled: boolean;
  aiBusyTrack: string | null;
  onSelectTrack: (trackName: string | null) => void;
  onSelectBars: (start: number | null, end: number | null) => void;
  onSeek: (sec: number) => void;
  onPlaySelection: () => void;
  onToggleLoop: () => void;
  onFocusAi: () => void;
  onUpdateMixer: (
    trackId: string,
    patch: { volume?: number; pan?: number; mute?: boolean; solo?: boolean; reverb?: number }
  ) => void;
}

const TRACK_COLORS = [
  "#0071e3",
  "#34c759",
  "#ff9f0a",
  "#af52de",
  "#ff375f",
  "#32ade6",
  "#5856d6",
];

function formatPanShort(pan: number): string {
  if (Math.abs(pan) < 0.05) return "C";
  return `${pan < 0 ? "L" : "R"}${Math.round(Math.abs(pan) * 100)}`;
}

export function Timeline({
  locale,
  tracks,
  stems,
  ir,
  bpm,
  timeSigNum,
  durationSec,
  currentTime,
  selectedTrack,
  highlightTrack,
  barStart,
  barEnd,
  loopEnabled,
  aiBusyTrack,
  onSelectTrack,
  onSelectBars,
  onSeek,
  onPlaySelection,
  onToggleLoop,
  onFocusAi,
  onUpdateMixer,
}: Props) {
  const [draggingBar, setDraggingBar] = useState<number | null>(null);
  const barAnchorRef = useRef<number | null>(null);

  const secPerBar = useMemo(() => {
    const safeBpm = Math.max(20, bpm || 120);
    const beats = Math.max(1, timeSigNum || 4);
    return (beats * 60) / safeBpm;
  }, [bpm, timeSigNum]);

  const totalBars = useMemo(() => {
    const fromIr = ir?.total_bars || 0;
    const fromDur = Math.ceil(Math.max(durationSec, secPerBar * 4) / secPerBar);
    return Math.max(4, Math.min(64, Math.max(fromIr, fromDur)));
  }, [ir?.total_bars, durationSec, secPerBar]);

  const timelineDur = Math.max(durationSec, totalBars * secPerBar);
  const playheadPct = Math.min(100, Math.max(0, (currentTime / timelineDur) * 100));

  const stemMap = useMemo(
    () => Object.fromEntries(stems.map((s) => [s.track_id, s])),
    [stems]
  );
  const roleMap = useMemo(
    () => Object.fromEntries((ir?.tracks || []).map((t) => [t.id, t.role])),
    [ir?.tracks]
  );
  const chordMap = useMemo(
    () => Object.fromEntries((ir?.bars || []).map((b) => [b.bar, b.chord_guess])),
    [ir?.bars]
  );

  const selLeftPct =
    barStart !== null ? (((barStart - 1) * secPerBar) / timelineDur) * 100 : null;
  const selWidthPct =
    barStart !== null && barEnd !== null
      ? (((barEnd - barStart + 1) * secPerBar) / timelineDur) * 100
      : null;

  const zh = locale === "zh";

  const handleBarPointerDown = (barNum: number) => {
    barAnchorRef.current = barNum;
    setDraggingBar(barNum);
    onSelectBars(barNum, barNum);
  };

  const handleBarPointerEnter = (barNum: number) => {
    if (draggingBar === null || barAnchorRef.current === null) return;
    const a = barAnchorRef.current;
    onSelectBars(Math.min(a, barNum), Math.max(a, barNum));
  };

  const handleBarPointerUp = () => {
    barAnchorRef.current = null;
    setDraggingBar(null);
  };

  const handleLaneClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    onSeek(ratio * timelineDur);
  };

  return (
    <div
      className="apple-card overflow-hidden select-none"
      onPointerUp={handleBarPointerUp}
      onPointerLeave={handleBarPointerUp}
    >
      {/* Floating Selection Toolbar */}
      {barStart !== null && barEnd !== null && (
        <div
          className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] px-4 py-2"
          style={{ background: "var(--accent-soft)" }}
        >
          <div className="text-[12px] font-semibold text-[var(--accent)] tabular-nums">
            {zh
              ? barStart === barEnd
                ? `已选第 ${barStart} 小节`
                : `已选第 ${barStart}–${barEnd} 小节`
              : barStart === barEnd
              ? `Selected Bar ${barStart}`
              : `Selected Bars ${barStart}–${barEnd}`}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              onClick={onPlaySelection}
              className="inline-flex items-center gap-1 rounded-full bg-[var(--surface)] border border-[var(--border)] px-2.5 py-1 text-[12px] font-medium text-[var(--text)] hover:border-[var(--accent)] cursor-pointer"
            >
              <Play className="h-3 w-3" />
              {zh ? "试听选区" : "Play"}
            </button>
            <button
              onClick={onToggleLoop}
              className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[12px] font-medium cursor-pointer"
              style={{
                background: loopEnabled ? "var(--accent)" : "var(--surface)",
                borderColor: loopEnabled ? "var(--accent)" : "var(--border)",
                color: loopEnabled ? "#fff" : "var(--text)",
              }}
            >
              <Repeat className="h-3 w-3" />
              {zh ? "循环" : "Loop"}
            </button>
            <button
              onClick={onFocusAi}
              className="inline-flex items-center gap-1 rounded-full bg-[var(--accent)] px-2.5 py-1 text-[12px] font-medium text-white hover:bg-[var(--accent-hover)] cursor-pointer"
            >
              <Sparkles className="h-3 w-3" />
              {zh ? "AI 修改" : "Ask AI"}
            </button>
            <button
              onClick={() => onSelectBars(null, null)}
              className="inline-flex h-6 w-6 items-center justify-center rounded-full text-[var(--text-muted)] hover:bg-[var(--surface)] cursor-pointer"
              title={zh ? "清除选区" : "Clear selection"}
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Bar Ruler Header */}
      <div className="grid grid-cols-[230px_1fr] border-b border-[var(--border)] bg-[var(--surface-subtle)]/70">
        <div className="flex items-center justify-between px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)] border-r border-[var(--border)]">
          <span>{zh ? "轨道 · Tracks" : "Tracks"}</span>
          <span className="tabular-nums">{totalBars} {zh ? "小节" : "bars"}</span>
        </div>

        <div className="relative flex min-w-0">
          {Array.from({ length: totalBars }, (_, idx) => {
            const barNum = idx + 1;
            const inSel = barStart !== null && barEnd !== null && barNum >= barStart && barNum <= barEnd;
            const chord = chordMap[barNum];
            return (
              <button
                key={barNum}
                onPointerDown={() => handleBarPointerDown(barNum)}
                onPointerEnter={() => handleBarPointerEnter(barNum)}
                className="flex-1 min-w-[36px] border-r border-[var(--border)]/60 px-1 py-1.5 text-left transition cursor-col-resize"
                style={{
                  background: inSel ? "var(--accent-soft)" : "transparent",
                }}
              >
                <div
                  className="text-[10px] font-semibold tabular-nums"
                  style={{ color: inSel ? "var(--accent)" : "var(--text-muted)" }}
                >
                  {barNum}
                </div>
                <div className="truncate text-[10px] font-medium text-[var(--text-secondary)]">
                  {chord || ""}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Track Rows */}
      <div className="relative divide-y divide-[var(--border)]">
        {tracks.map((trk, idx) => {
          const color = TRACK_COLORS[idx % TRACK_COLORS.length];
          const stem = stemMap[trk.id];
          const peaks = stem?.peaks || [];
          const role = roleMap[trk.id] || trk.type;
          const isSelected = selectedTrack === trk.name;
          const isHighlighted =
            Boolean(highlightTrack) &&
            (trk.id === highlightTrack || trk.name.toLowerCase() === String(highlightTrack).toLowerCase());
          const isAiBusy = aiBusyTrack === trk.id;

          return (
            <div
              key={trk.id}
              data-track={trk.name}
              className="grid grid-cols-[230px_1fr] transition"
              style={{
                background: isSelected || isHighlighted ? "var(--accent-soft)" : "transparent",
              }}
            >
              {/* Track Controls Column */}
              <div
                onClick={() => onSelectTrack(isSelected ? null : trk.name)}
                className="border-r border-[var(--border)] px-3.5 py-2.5 cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ background: color }}
                    />
                    <span className="truncate text-[13px] font-semibold text-[var(--text)]">
                      {trk.name}
                    </span>
                  </div>
                  <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                    <button
                      onClick={() => onUpdateMixer(trk.id, { mute: !trk.mixer.mute })}
                      title={zh ? "静音 Mute" : "Mute"}
                      className="flex h-6 w-6 items-center justify-center rounded-md border text-[10px] font-bold transition cursor-pointer"
                      style={{
                        background: trk.mixer.mute ? "var(--danger)" : "var(--surface)",
                        borderColor: trk.mixer.mute ? "var(--danger)" : "var(--border)",
                        color: trk.mixer.mute ? "#fff" : "var(--text-secondary)",
                      }}
                    >
                      {trk.mixer.mute ? <VolumeX className="h-3 w-3" /> : <Volume2 className="h-3 w-3" />}
                    </button>
                    <button
                      onClick={() => onUpdateMixer(trk.id, { solo: !trk.mixer.solo })}
                      title={zh ? "独奏 Solo" : "Solo"}
                      className="flex h-6 w-6 items-center justify-center rounded-md border text-[10px] font-bold transition cursor-pointer"
                      style={{
                        background: trk.mixer.solo ? "var(--warning)" : "var(--surface)",
                        borderColor: trk.mixer.solo ? "var(--warning)" : "var(--border)",
                        color: trk.mixer.solo ? "#fff" : "var(--text-secondary)",
                      }}
                    >
                      <Headphones className="h-3 w-3" />
                    </button>
                  </div>
                </div>

                <div className="mt-1 flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                  <span className="truncate">{formatRole(role, locale)}</span>
                  <span className="tabular-nums shrink-0">
                    {formatPanShort(trk.mixer.pan)} · R{Math.round(trk.mixer.reverb * 100)}
                  </span>
                </div>

                {/* Live L0 Volume Fader */}
                <div
                  className="mt-1.5 flex items-center gap-2"
                  onClick={(e) => e.stopPropagation()}
                >
                  <input
                    type="range"
                    min={0}
                    max={1.5}
                    step={0.02}
                    value={trk.mixer.volume}
                    onChange={(e) =>
                      onUpdateMixer(trk.id, { volume: parseFloat(e.target.value) })
                    }
                    className="apple-range flex-1"
                  />
                  <span className="w-8 text-right text-[10px] text-[var(--text-secondary)] tabular-nums">
                    {Math.round(trk.mixer.volume * 100)}%
                  </span>
                </div>
              </div>

              {/* Waveform Lane */}
              <div
                onClick={handleLaneClick}
                className="relative flex min-h-[68px] items-center px-1 cursor-pointer overflow-hidden"
              >
                {/* Selection highlight overlay */}
                {selLeftPct !== null && selWidthPct !== null && (
                  <div
                    className="pointer-events-none absolute inset-y-0 border-x transition-all"
                    style={{
                      left: `${selLeftPct}%`,
                      width: `${selWidthPct}%`,
                      background: loopEnabled
                        ? "rgba(0, 113, 227, 0.14)"
                        : "rgba(0, 113, 227, 0.08)",
                      borderColor: "var(--accent)",
                    }}
                  />
                )}

                {/* AI Updating shimmer overlay */}
                {isAiBusy && (
                  <div className="pointer-events-none absolute inset-0 animate-pulse bg-[var(--accent)]/15 flex items-center justify-end pr-3">
                    <span className="rounded-full bg-[var(--accent)] px-2 py-0.5 text-[10px] font-medium text-white">
                      {zh ? "更新中…" : "Updating…"}
                    </span>
                  </div>
                )}

                {/* Crisp Waveform Bars */}
                <div className="flex h-[46px] w-full items-center gap-[1.5px]">
                  {peaks.length > 0 ? (
                    peaks.map((p, pi) => (
                      <div
                        key={pi}
                        className="flex-1 rounded-full transition-all"
                        style={{
                          height: `${Math.max(8, Math.round(p * 100))}%`,
                          background: color,
                          opacity: trk.mixer.mute ? 0.2 : 0.62,
                        }}
                      />
                    ))
                  ) : (
                    <div className="w-full text-center text-[11px] text-[var(--text-muted)]">
                      {zh ? "待渲染干声 · Pending stem" : "Pending stem"}
                    </div>
                  )}
                </div>

                {/* Live Playhead */}
                <div
                  className="pointer-events-none absolute inset-y-0 w-[2px]"
                  style={{
                    left: `${playheadPct}%`,
                    background: "var(--danger)",
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
