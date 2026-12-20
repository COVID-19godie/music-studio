import { forwardRef, useState } from "react";
import { ArrowUp, Check, Loader2, Sparkles, Undo2, X } from "lucide-react";
import type { Locale } from "../types";

export interface ABState {
  summary: string;
  active: "A" | "B";
}

interface Props {
  locale: Locale;
  selectedTrack: string | null;
  barStart: number | null;
  barEnd: number | null;
  busy: boolean;
  abState: ABState | null;
  onClearTrack: () => void;
  onClearBars: () => void;
  onSubmit: (prompt: string) => void;
  onSelectAB: (version: "A" | "B") => void;
  onKeepAB: () => void;
  onUndoAB: () => void;
}

export const AIComposer = forwardRef<HTMLInputElement, Props>(function AIComposer(
  {
    locale,
    selectedTrack,
    barStart,
    barEnd,
    busy,
    abState,
    onClearTrack,
    onClearBars,
    onSubmit,
    onSelectAB,
    onKeepAB,
    onUndoAB,
  },
  inputRef
) {
  const [text, setText] = useState("");
  const zh = locale === "zh";

  const quickChips = zh
    ? ["轻一点", "更温暖", "稀疏一点", "突出一点"]
    : ["Softer", "Warmer", "More sparse", "Louder"];

  const submit = (val: string) => {
    const trimmed = val.trim();
    if (!trimmed || busy) return;
    onSubmit(trimmed);
    setText("");
  };

  return (
    <div className="space-y-2.5">
      {/* Inline A/B Compare Pill Bar */}
      {abState && (
        <div
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border px-4 py-2.5"
          style={{
            background: "var(--surface)",
            borderColor: "var(--accent)",
            boxShadow: "var(--shadow-card)",
          }}
        >
          <div className="flex items-center gap-2 min-w-0">
            <Sparkles className="h-4 w-4 shrink-0 text-[var(--accent)]" />
            <span className="truncate text-[13px] font-medium text-[var(--text)]">
              {abState.summary}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-full bg-[var(--surface-subtle)] p-0.5 border border-[var(--border)]">
              <button
                onClick={() => onSelectAB("A")}
                className="rounded-full px-3 py-1 text-[12px] font-medium transition cursor-pointer"
                style={{
                  background: abState.active === "A" ? "var(--surface)" : "transparent",
                  color: abState.active === "A" ? "var(--text)" : "var(--text-muted)",
                  boxShadow: abState.active === "A" ? "0 1px 3px rgba(0,0,0,0.12)" : "none",
                }}
              >
                {zh ? "A 原版" : "A Original"}
              </button>
              <button
                onClick={() => onSelectAB("B")}
                className="rounded-full px-3 py-1 text-[12px] font-medium transition cursor-pointer"
                style={{
                  background: abState.active === "B" ? "var(--accent)" : "transparent",
                  color: abState.active === "B" ? "#fff" : "var(--text-muted)",
                }}
              >
                {zh ? "B 修改版" : "B Edited"}
              </button>
            </div>
            <button
              onClick={onKeepAB}
              className="inline-flex items-center gap-1 rounded-full bg-[var(--success-soft)] px-3 py-1 text-[12px] font-semibold text-[var(--success)] cursor-pointer hover:opacity-85"
            >
              <Check className="h-3.5 w-3.5" />
              {zh ? "保留" : "Keep"}
            </button>
            <button
              onClick={onUndoAB}
              className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 text-[12px] font-medium text-[var(--text-secondary)] cursor-pointer hover:border-[var(--danger)] hover:text-[var(--danger)]"
            >
              <Undo2 className="h-3.5 w-3.5" />
              {zh ? "撤销" : "Undo"}
            </button>
          </div>
        </div>
      )}

      {/* Persistent Single-Line Contextual AI Prompt Bar */}
      <div
        className="apple-card flex flex-wrap items-center gap-2 px-3.5 py-2.5"
        style={{ borderColor: selectedTrack || barStart !== null ? "var(--accent)" : "var(--border)" }}
      >
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] text-[var(--accent)]">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
        </div>

        {/* Removable Context Chips */}
        {selectedTrack && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[var(--accent-soft)] px-2.5 py-1 text-[12px] font-medium text-[var(--accent)]">
            {selectedTrack}
            <button onClick={onClearTrack} className="cursor-pointer opacity-75 hover:opacity-100">
              <X className="h-3 w-3" />
            </button>
          </span>
        )}
        {barStart !== null && barEnd !== null && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[var(--accent-soft)] px-2.5 py-1 text-[12px] font-medium text-[var(--accent)] tabular-nums">
            {zh
              ? barStart === barEnd
                ? `第 ${barStart} 小节`
                : `第 ${barStart}–${barEnd} 小节`
              : barStart === barEnd
              ? `Bar ${barStart}`
              : `Bars ${barStart}–${barEnd}`}
            <button onClick={onClearBars} className="cursor-pointer opacity-75 hover:opacity-100">
              <X className="h-3 w-3" />
            </button>
          </span>
        )}
        {!selectedTrack && barStart === null && (
          <span className="rounded-full bg-[var(--surface-subtle)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-muted)]">
            {zh ? "全曲 · Whole Song" : "Whole Song"}
          </span>
        )}

        <input
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              submit(text);
            }
          }}
          placeholder={
            zh
              ? "想怎么调整这段音乐？（回车立刻生效，不用点渲染）"
              : "How should we adjust this part? (Press Enter for live update)"
          }
          className="min-w-[180px] flex-1 bg-transparent px-1.5 py-1 text-[14px] text-[var(--text)] placeholder:text-[var(--text-muted)] focus:outline-none"
        />

        {/* Quick Chips */}
        <div className="hidden lg:flex items-center gap-1.5">
          {quickChips.map((chip) => (
            <button
              key={chip}
              disabled={busy}
              onClick={() => submit(chip)}
              className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] cursor-pointer disabled:opacity-50"
            >
              {chip}
            </button>
          ))}
        </div>

        <button
          disabled={busy || !text.trim()}
          onClick={() => submit(text)}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--accent)] text-white transition hover:bg-[var(--accent-hover)] disabled:opacity-40 cursor-pointer"
          title={zh ? "发送指令" : "Send"}
        >
          <ArrowUp className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
});
