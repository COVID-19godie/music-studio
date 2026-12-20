import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Sparkles, Image as ImageIcon } from "lucide-react";
import { useState } from "react";
import type { I18nMessages } from "../i18n";
import { formatScaleName, formatStyleName } from "../i18n";
import type { Locale, MusicIR, SessionDetail } from "../types";

interface Props {
  t: I18nMessages;
  locale: Locale;
  detail: SessionDetail | null;
  ir: MusicIR | null;
  selectedBar: number | null;
  onSelectBar: (bar: number | null) => void;
  onGoToAi: () => void;
  bust: string;
}

export function OverviewView({ t, locale, detail, ir, selectedBar, onSelectBar, onGoToAi, bust }: Props) {
  const [showVisuals, setShowVisuals] = useState(true);

  if (!detail) {
    return (
      <div className="apple-card p-10 text-center text-[var(--text-muted)]">
        {t.noSessions}
      </div>
    );
  }

  const { project: p, diagnostics: diag, files } = detail;
  const bars = ir?.bars || [];
  const maxDensity = Math.max(1, ...bars.map((b) => b.note_density || 0));
  const warnings = ir?.mix_warnings || [];

  return (
    <div className="space-y-5">
      {/* Hero Summary Card */}
      <div className="apple-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-[26px] font-semibold tracking-tight text-[var(--text)] leading-tight">
              {p.title}
            </h1>
            <p className="mt-1.5 text-[14px] text-[var(--text-secondary)]">
              {t.overview.heroHint}
            </p>
          </div>
          <div
            className="inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-[13px] font-medium"
            style={{
              background: warnings.length ? "var(--warning-soft)" : "var(--success-soft)",
              color: warnings.length ? "var(--warning)" : "var(--success)",
            }}
          >
            {warnings.length ? (
              <>
                <AlertTriangle className="h-4 w-4" />
                {t.overview.mixHealthWarn(warnings.length)}
              </>
            ) : (
              <>
                <CheckCircle2 className="h-4 w-4" />
                {t.overview.mixHealthOk(ir?.total_bars || bars.length)}
              </>
            )}
          </div>
        </div>

        {/* Clean metric chips */}
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: t.meta.style, value: formatStyleName(p.style, locale) },
            { label: t.meta.key, value: `${p.key} ${formatScaleName(p.scale, locale)}` },
            { label: t.meta.bpm, value: `${Math.round(p.bpm)}` },
            { label: t.meta.meter, value: `${p.time_sig_num}/${p.time_sig_den}` },
            { label: t.meta.duration, value: `${diag.duration_sec}s` },
            { label: t.meta.notes, value: `${diag.total_notes}` },
          ].map((m) => (
            <div
              key={m.label}
              className="rounded-xl bg-[var(--surface-subtle)] px-3.5 py-2.5"
            >
              <div className="text-[11px] font-medium text-[var(--text-muted)]">{m.label}</div>
              <div className="mt-0.5 text-[15px] font-semibold text-[var(--text)] tabular-nums">
                {m.value}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Structure & Energy Cards */}
      <div className="apple-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[16px] font-semibold text-[var(--text)]">
            {t.overview.structureTitle}
          </h2>
          <button
            onClick={onGoToAi}
            className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-soft)] px-3 py-1 text-[12px] font-medium text-[var(--accent)] transition hover:opacity-85 cursor-pointer"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {selectedBar !== null
              ? `${t.overview.barLabel(selectedBar)} → AI`
              : t.nav.ai}
          </button>
        </div>

        {warnings.length > 0 && (
          <div className="mt-3 space-y-1.5">
            {warnings.slice(0, 4).map((w, i) => (
              <div
                key={i}
                className="flex items-start gap-2 rounded-xl px-3.5 py-2 text-[13px]"
                style={{ background: "var(--warning-soft)", color: "var(--warning)" }}
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{w}</span>
              </div>
            ))}
          </div>
        )}

        {bars.length === 0 ? (
          <div className="py-8 text-center text-[13px] text-[var(--text-muted)]">
            {t.overview.noBars}
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-8">
            {bars.slice(0, 32).map((b) => {
              const pct = Math.max(8, Math.round(((b.note_density || 0) / maxDensity) * 100));
              const isSelected = selectedBar === b.bar;
              return (
                <button
                  key={b.bar}
                  onClick={() => onSelectBar(isSelected ? null : b.bar)}
                  className="rounded-xl border p-3 text-left transition cursor-pointer"
                  style={{
                    background: isSelected ? "var(--accent-soft)" : "var(--surface-subtle)",
                    borderColor: isSelected ? "var(--accent)" : "transparent",
                  }}
                >
                  <div className="text-[11px] text-[var(--text-muted)] tabular-nums">
                    {t.overview.barLabel(b.bar)}
                  </div>
                  <div className="mt-1 truncate text-[16px] font-semibold text-[var(--text)]">
                    {b.chord_guess || "—"}
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-hover)]">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${pct}%`,
                        background: isSelected ? "var(--accent)" : "var(--success)",
                      }}
                    />
                  </div>
                  <div className="mt-1.5 text-[11px] text-[var(--text-muted)] tabular-nums">
                    {t.overview.notesUnit(b.note_density || 0)}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        <p className="mt-4 text-[12px] text-[var(--text-muted)]">
          {t.overview.askAiTip}
        </p>
      </div>

      {/* Collapsible Visual Preview */}
      <div className="apple-card p-5">
        <button
          onClick={() => setShowVisuals((v) => !v)}
          className="flex w-full items-center justify-between text-left cursor-pointer"
        >
          <span className="inline-flex items-center gap-2 text-[15px] font-semibold text-[var(--text)]">
            <ImageIcon className="h-4 w-4 text-[var(--text-muted)]" />
            {t.overview.visualTitle}
          </span>
          {showVisuals ? (
            <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" />
          ) : (
            <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />
          )}
        </button>

        {showVisuals && (
          <div className="mt-4 grid gap-4">
            {!files.pianoroll_png && !files.spectrum_png ? (
              <div className="py-6 text-center text-[13px] text-[var(--text-muted)]">
                {t.overview.noVisuals}
              </div>
            ) : (
              <>
                {files.pianoroll_png && (
                  <div>
                    <div className="mb-1.5 text-[12px] font-medium text-[var(--text-secondary)]">
                      {t.overview.pianoroll}
                    </div>
                    <img
                      src={`${files.pianoroll_png}${bust}`}
                      alt={t.overview.pianoroll}
                      className="w-full rounded-xl border border-[var(--border)] bg-[#0f0f12]"
                    />
                  </div>
                )}
                {files.spectrum_png && (
                  <div>
                    <div className="mb-1.5 text-[12px] font-medium text-[var(--text-secondary)]">
                      {t.overview.spectrum}
                    </div>
                    <img
                      src={`${files.spectrum_png}${bust}`}
                      alt={t.overview.spectrum}
                      className="w-full rounded-xl border border-[var(--border)] bg-[#0f0f12]"
                    />
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
