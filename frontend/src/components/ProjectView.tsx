import { useState } from "react";
import { ChevronDown, ChevronUp, Code2, Copy, Download, Terminal } from "lucide-react";
import { formatScaleName, formatStyleName } from "../i18n";
import type { AiLogEntry, Locale, MusicIR, SessionDetail } from "../types";

interface Props {
  locale: Locale;
  detail: SessionDetail | null;
  ir: MusicIR | null;
  aiLogs: AiLogEntry[];
  bust: string;
  onToast: (msg: string) => void;
}

export function ProjectView({ locale, detail, ir, aiLogs, bust, onToast }: Props) {
  const [showDev, setShowDev] = useState(false);
  const zh = locale === "zh";

  if (!detail) {
    return (
      <div className="apple-card p-10 text-center text-[var(--text-muted)]">
        {zh ? "请先在左侧选择一个作品。" : "Select a session from the sidebar."}
      </div>
    );
  }

  const { project: p, diagnostics: diag, files } = detail;

  const copyIr = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(ir || {}, null, 2));
      onToast(zh ? "已复制 MusicIR JSON" : "Copied MusicIR JSON");
    } catch {
      onToast(zh ? "已复制 MusicIR JSON" : "Copied MusicIR JSON");
    }
  };

  return (
    <div className="space-y-5">
      <div className="apple-card p-6">
        <h2 className="text-[22px] font-semibold tracking-tight text-[var(--text)]">
          {p.title}
        </h2>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: zh ? "风格 · Style" : "Style", value: formatStyleName(p.style, locale) },
            { label: zh ? "调式 · Key" : "Key", value: `${p.key} ${formatScaleName(p.scale, locale)}` },
            { label: zh ? "速度 · BPM" : "BPM", value: `${Math.round(p.bpm)}` },
            { label: zh ? "拍号 · Time" : "Time", value: `${p.time_sig_num}/${p.time_sig_den}` },
            { label: zh ? "时长 · Duration" : "Duration", value: `${diag.duration_sec}s` },
            { label: zh ? "音符 · Notes" : "Notes", value: `${diag.total_notes}` },
          ].map((m) => (
            <div key={m.label} className="rounded-xl bg-[var(--surface-subtle)] px-3.5 py-2.5">
              <div className="text-[11px] font-medium text-[var(--text-muted)]">{m.label}</div>
              <div className="mt-0.5 text-[15px] font-semibold text-[var(--text)] tabular-nums">
                {m.value}
              </div>
            </div>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap gap-2.5">
          {files.project_mid && (
            <a
              href={files.project_mid}
              download
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-4 py-2 text-[13px] font-medium text-[var(--text)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
            >
              <Download className="h-4 w-4" />
              {zh ? "导出 MIDI 工程 (.mid)" : "Download MIDI (.mid)"}
            </a>
          )}
          {files.master_wav && (
            <a
              href={files.master_wav}
              download
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-4 py-2 text-[13px] font-medium text-[var(--text)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
            >
              <Download className="h-4 w-4" />
              {zh ? "导出无损母带 (WAV)" : "Download Master WAV"}
            </a>
          )}
          {files.master_mp3 && (
            <a
              href={files.master_mp3}
              download
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-4 py-2 text-[13px] font-medium text-[var(--text)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
            >
              <Download className="h-4 w-4" />
              {zh ? "导出试听成品 (MP3)" : "Download Preview MP3"}
            </a>
          )}
        </div>
      </div>

      {/* Visual Previews */}
      {(files.pianoroll_png || files.spectrum_png) && (
        <div className="apple-card p-6 space-y-4">
          <h3 className="text-[15px] font-semibold text-[var(--text)]">
            {zh ? "音符与频谱图 · Visual Export" : "Piano Roll & Spectrum"}
          </h3>
          {files.pianoroll_png && (
            <img
              src={`${files.pianoroll_png}${bust}`}
              alt="Piano Roll"
              className="w-full rounded-xl border border-[var(--border)] bg-[#0f0f12]"
            />
          )}
          {files.spectrum_png && (
            <img
              src={`${files.spectrum_png}${bust}`}
              alt="Spectrum"
              className="w-full rounded-xl border border-[var(--border)] bg-[#0f0f12]"
            />
          )}
        </div>
      )}

      {/* Collapsible Developer / AI Inspector */}
      <div className="apple-card p-5">
        <button
          onClick={() => setShowDev((v) => !v)}
          className="flex w-full items-center justify-between text-left cursor-pointer"
        >
          <span className="inline-flex items-center gap-2 text-[14px] font-semibold text-[var(--text-secondary)]">
            <Code2 className="h-4 w-4" />
            {zh ? "开发者与 AI 诊断视图（MusicIR / 日志）" : "Developer & AI Inspector (MusicIR / Logs)"}
          </span>
          {showDev ? <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />}
        </button>

        {showDev && (
          <div className="mt-4 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-medium text-[var(--text-muted)]">
                WS /ws/ui · POST /ai/ui-command · POST /sessions/{p.id}/ai-edit
              </span>
              <button
                onClick={copyIr}
                className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 text-[12px] text-[var(--text-secondary)] cursor-pointer hover:border-[var(--accent)]"
              >
                <Copy className="h-3 w-3" />
                {zh ? "复制 JSON" : "Copy JSON"}
              </button>
            </div>
            <pre className="max-h-72 overflow-auto rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-4 font-mono text-[11px] text-[var(--text-secondary)]">
              {JSON.stringify(ir || {}, null, 2)}
            </pre>
            <div>
              <div className="mb-2 flex items-center gap-1.5 text-[13px] font-semibold text-[var(--text)]">
                <Terminal className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                {zh ? "协同记录 · Activity Log" : "Activity Log"}
              </div>
              <div className="max-h-60 space-y-1.5 overflow-y-auto">
                {aiLogs.map((entry, idx) => (
                  <div
                    key={`${entry.ts}-${idx}`}
                    className="flex items-center justify-between gap-2 rounded-lg bg-[var(--surface-subtle)] px-3 py-1.5 font-mono text-[11px]"
                  >
                    <span className="truncate">
                      <b className="text-[var(--accent)]">{entry.action}</b>{" "}
                      <span className="text-[var(--text-secondary)]">{entry.detail}</span>
                    </span>
                    <span className="shrink-0 text-[var(--text-muted)]">
                      {entry.actor} · {entry.ts}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
