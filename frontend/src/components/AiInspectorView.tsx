import { useState } from "react";
import { Copy, Code2, Sparkles, Terminal, ChevronDown, ChevronUp } from "lucide-react";
import type { I18nMessages } from "../i18n";
import type { AiLogEntry, MusicIR } from "../types";

interface Props {
  t: I18nMessages;
  sessionId: string | null;
  selectedTrack: string | null;
  selectedBar: number | null;
  ir: MusicIR | null;
  aiLogs: AiLogEntry[];
  wsConnected: boolean;
  onToast: (msg: string) => void;
}

export function AiInspectorView({
  t,
  sessionId,
  selectedTrack,
  selectedBar,
  ir,
  aiLogs,
  wsConnected,
  onToast,
}: Props) {
  const [feedback, setFeedback] = useState("");
  const [showRawIr, setShowRawIr] = useState(false);

  const contextParts = [
    sessionId ? `session=${sessionId}` : null,
    selectedTrack ? `track="${selectedTrack}"` : null,
    selectedBar !== null ? `bar=${selectedBar}` : null,
  ].filter(Boolean);

  const handleCopyPrompt = async () => {
    const promptText = [
      `[Music Studio Edit Request]`,
      contextParts.length ? `Context: ${contextParts.join(", ")}` : `Context: whole project`,
      `Request: ${feedback.trim() || "(please refine the balance and phrasing)"}`,
    ].join("\n");
    try {
      await navigator.clipboard.writeText(promptText);
      onToast(t.ai.copiedToast);
    } catch {
      onToast(t.ai.copiedToast);
    }
  };

  const handleCopyIr = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(ir || {}, null, 2));
      onToast(t.ai.irCopied);
    } catch {
      onToast(t.ai.irCopied);
    }
  };

  return (
    <div className="space-y-5">
      {/* Co-Creation Prompt Box */}
      <div className="apple-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-[19px] font-semibold text-[var(--text)]">{t.ai.title}</h2>
              <p className="text-[13px] text-[var(--text-secondary)]">{t.ai.subtitle}</p>
            </div>
          </div>

          <span
            className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-medium"
            style={{
              background: wsConnected ? "var(--success-soft)" : "var(--danger-soft)",
              color: wsConnected ? "var(--success)" : "var(--danger)",
            }}
          >
            <span className="h-2 w-2 rounded-full bg-current" />
            {wsConnected ? t.aiConnected : t.aiReconnecting}
          </span>
        </div>

        <div className="mt-5 rounded-2xl border border-[var(--border)] bg-[var(--surface-subtle)] p-4">
          <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--text-muted)]">
            <span className="font-medium text-[var(--text-secondary)]">{t.ai.selectedContext}:</span>
            {contextParts.length ? (
              contextParts.map((part) => (
                <span
                  key={part}
                  className="rounded-md bg-[var(--surface)] px-2 py-0.5 font-mono text-[11px] text-[var(--accent)] border border-[var(--border)]"
                >
                  {part}
                </span>
              ))
            ) : (
              <span>{t.ai.noSelection}</span>
            )}
          </div>

          <textarea
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            rows={3}
            placeholder={t.ai.feedbackPlaceholder}
            className="mt-3 w-full resize-none rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5 text-[14px] text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
          />

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              WS /ws/ui · POST /ai/ui-command · MCP music_ui_control
            </span>
            <button
              onClick={handleCopyPrompt}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] px-4 py-1.5 text-[13px] font-medium text-white transition hover:bg-[var(--accent-hover)] cursor-pointer"
            >
              <Copy className="h-3.5 w-3.5" />
              {t.ai.copyPrompt}
            </button>
          </div>
        </div>
      </div>

      {/* MusicIR JSON Collapsible */}
      <div className="apple-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <button
            onClick={() => setShowRawIr((v) => !v)}
            className="inline-flex items-center gap-2 text-[15px] font-semibold text-[var(--text)] cursor-pointer"
          >
            <Code2 className="h-4 w-4 text-[var(--text-muted)]" />
            {t.ai.irTitle}
            {showRawIr ? (
              <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" />
            ) : (
              <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />
            )}
          </button>
          <button
            onClick={handleCopyIr}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 text-[12px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent)] cursor-pointer"
          >
            <Copy className="h-3.5 w-3.5" />
            {t.ai.irCopy}
          </button>
        </div>

        {showRawIr && (
          <pre className="mt-4 max-h-96 overflow-auto rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-4 font-mono text-[12px] text-[var(--text-secondary)]">
            {JSON.stringify(ir || {}, null, 2)}
          </pre>
        )}
      </div>

      {/* Activity Logs */}
      <div className="apple-card p-5">
        <div className="flex items-center gap-2 text-[15px] font-semibold text-[var(--text)]">
          <Terminal className="h-4 w-4 text-[var(--text-muted)]" />
          {t.ai.logsTitle}
        </div>
        <div className="mt-3 max-h-80 space-y-2 overflow-y-auto">
          {aiLogs.length === 0 ? (
            <div className="py-6 text-center text-[13px] text-[var(--text-muted)]">
              {t.ai.noLogs}
            </div>
          ) : (
            aiLogs.map((entry, idx) => (
              <div
                key={`${entry.ts}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--surface-subtle)] px-3.5 py-2.5 text-[12px]"
              >
                <div className="min-w-0 flex-1 truncate font-mono">
                  <span className="font-semibold text-[var(--accent)]">{entry.action}</span>{" "}
                  <span className="text-[var(--text-secondary)]">{entry.detail}</span>
                </div>
                <span className="shrink-0 font-mono text-[11px] text-[var(--text-muted)]">
                  {entry.actor} · {entry.ts}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
