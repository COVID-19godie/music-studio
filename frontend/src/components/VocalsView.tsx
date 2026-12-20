import { CheckCircle2, Mic2, SlidersHorizontal, Plug } from "lucide-react";
import type { I18nMessages } from "../i18n";
import { formatFxPreset, formatVoicebankName } from "../i18n";
import type { Locale, VoicebankInfo } from "../types";

interface Props {
  t: I18nMessages;
  locale: Locale;
  voicebanks: VoicebankInfo[];
  fxPresets: string[];
  externalSlots: string[];
  activeVoicebank: string;
  activeFx: string;
  onSelectVoicebank: (id: string) => void;
  onSelectFx: (fx: string) => void;
}

export function VocalsView({
  t,
  locale,
  voicebanks,
  fxPresets,
  externalSlots,
  activeVoicebank,
  activeFx,
  onSelectVoicebank,
  onSelectFx,
}: Props) {
  return (
    <div className="space-y-5">
      {/* Voicebanks */}
      <div className="apple-card p-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
            <Mic2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-[19px] font-semibold text-[var(--text)]">{t.vocals.title}</h2>
            <p className="text-[13px] text-[var(--text-secondary)]">{t.vocals.subtitle}</p>
          </div>
        </div>

        <div className="mt-5 grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
          {voicebanks.map((vb) => {
            const selected = vb.id === activeVoicebank;
            const info = formatVoicebankName(vb.id, locale);
            return (
              <button
                key={vb.id}
                onClick={() => onSelectVoicebank(vb.id)}
                className="flex flex-col justify-between rounded-2xl border p-4 text-left transition cursor-pointer"
                style={{
                  background: selected ? "var(--accent-soft)" : "var(--surface-subtle)",
                  borderColor: selected ? "var(--accent)" : "var(--border)",
                }}
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[15px] font-semibold text-[var(--text)]">
                      {info.title}
                    </span>
                    {selected && (
                      <span
                        className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold"
                        style={{ background: "var(--accent)", color: "#fff" }}
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        {t.vocals.activeBadge}
                      </span>
                    )}
                    {!selected && info.isBaseline && (
                      <span
                        className="rounded-full px-2 py-0.5 text-[11px] font-medium"
                        style={{ background: "var(--success-soft)", color: "var(--success)" }}
                      >
                        {t.vocals.recommendedBadge}
                      </span>
                    )}
                  </div>
                  <div className="mt-1.5 truncate font-mono text-[11px] text-[var(--text-muted)]">
                    {vb.id}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="rounded-md bg-[var(--surface)] px-2 py-0.5 text-[var(--text-secondary)] tabular-nums">
                    {vb.sample_rate} Hz
                  </span>
                  {vb.has_dur && (
                    <span className="rounded-md bg-[var(--surface)] px-2 py-0.5 text-[var(--text-secondary)]">
                      dsdur
                    </span>
                  )}
                  {vb.has_pitch && (
                    <span className="rounded-md bg-[var(--surface)] px-2 py-0.5 text-[var(--text-secondary)]">
                      dspitch
                    </span>
                  )}
                  {vb.has_variance && (
                    <span className="rounded-md bg-[var(--surface)] px-2 py-0.5 text-[var(--text-secondary)]">
                      dsvariance
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* FX Presets */}
      <div className="apple-card p-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--success-soft)] text-[var(--success)]">
            <SlidersHorizontal className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-[19px] font-semibold text-[var(--text)]">{t.vocals.fxTitle}</h2>
            <p className="text-[13px] text-[var(--text-secondary)]">{t.vocals.fxSubtitle}</p>
          </div>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {fxPresets.map((fx) => {
            const selected = fx === activeFx;
            const info = formatFxPreset(fx, locale);
            return (
              <button
                key={fx}
                onClick={() => onSelectFx(fx)}
                className="rounded-2xl border p-4 text-left transition cursor-pointer"
                style={{
                  background: selected ? "var(--success-soft)" : "var(--surface-subtle)",
                  borderColor: selected ? "var(--success)" : "var(--border)",
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[14px] font-semibold text-[var(--text)]">{info.label}</span>
                  {selected && <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />}
                </div>
                <p className="mt-1.5 text-[12px] text-[var(--text-secondary)] leading-relaxed">
                  {info.desc}
                </p>
              </button>
            );
          })}
        </div>
      </div>

      {/* External Slots */}
      <div className="apple-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Plug className="h-4 w-4 text-[var(--text-muted)]" />
            <div>
              <div className="text-[14px] font-semibold text-[var(--text)]">
                {t.vocals.externalSlotsTitle}
              </div>
              <div className="text-[12px] text-[var(--text-muted)]">
                {t.vocals.externalSlotsDesc}
              </div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {externalSlots.map((slot) => (
              <span
                key={slot}
                className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 text-[12px] font-medium text-[var(--text-secondary)]"
              >
                {slot}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
