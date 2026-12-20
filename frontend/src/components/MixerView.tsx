import { Check, Volume2, VolumeX, Headphones, Wand2 } from "lucide-react";
import type { I18nMessages } from "../i18n";
import { formatRole } from "../i18n";
import type { Locale, MusicIR, Track } from "../types";

interface Props {
  t: I18nMessages;
  locale: Locale;
  tracks: Track[];
  ir: MusicIR | null;
  highlightTrack: string | null;
  selectedTrack: string | null;
  onSelectTrack: (trackName: string) => void;
  onUpdateMixer: (
    trackId: string,
    patch: { volume?: number; pan?: number; mute?: boolean; solo?: boolean; reverb?: number }
  ) => void;
  onApplyPreset: (preset: "balanced" | "vocal_focus" | "soft_ambient") => void;
}

function formatPanLabel(pan: number, t: I18nMessages): string {
  if (Math.abs(pan) < 0.04) return t.mixer.panCenter;
  const pct = Math.round(Math.abs(pan) * 100);
  return pan < 0 ? t.mixer.panLeft(pct) : t.mixer.panRight(pct);
}

export function MixerView({
  t,
  locale,
  tracks,
  ir,
  highlightTrack,
  selectedTrack,
  onSelectTrack,
  onUpdateMixer,
  onApplyPreset,
}: Props) {
  const roleMap = Object.fromEntries((ir?.tracks || []).map((tr) => [tr.id, tr.role]));

  return (
    <div className="space-y-5">
      <div className="apple-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[20px] font-semibold tracking-tight text-[var(--text)]">
              {t.mixer.title}
            </h2>
            <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
              {t.mixer.subtitle}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 text-[12px] font-medium text-[var(--text-muted)] mr-1">
              <Wand2 className="h-3.5 w-3.5" />
              {t.mixer.presetsLabel}
            </span>
            {(
              [
                { id: "balanced", label: t.mixer.presetBalanced },
                { id: "vocal_focus", label: t.mixer.presetVocalFocus },
                { id: "soft_ambient", label: t.mixer.presetSoftAmbient },
              ] as const
            ).map((preset) => (
              <button
                key={preset.id}
                onClick={() => onApplyPreset(preset.id)}
                className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1.5 text-[12px] font-medium text-[var(--text)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] cursor-pointer"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-5 space-y-3">
          {tracks.length === 0 ? (
            <div className="py-10 text-center text-[13px] text-[var(--text-muted)]">
              {t.mixer.noTracks}
            </div>
          ) : (
            tracks.map((trk) => {
              const role = roleMap[trk.id] || trk.type;
              const isHighlighted =
                Boolean(highlightTrack) &&
                (trk.id === highlightTrack || trk.name.toLowerCase() === String(highlightTrack).toLowerCase());
              const isSelected = selectedTrack === trk.name;

              return (
                <div
                  key={trk.id}
                  onClick={() => onSelectTrack(trk.name)}
                  data-track={trk.name}
                  className="group rounded-2xl border p-4 transition cursor-pointer"
                  style={{
                    background: isSelected || isHighlighted ? "var(--accent-soft)" : "var(--surface-subtle)",
                    borderColor: isSelected || isHighlighted ? "var(--accent)" : "var(--border)",
                  }}
                >
                  <div className="grid grid-cols-1 items-center gap-4 lg:grid-cols-[240px_110px_1fr_1fr_1fr]">
                    {/* Track identity */}
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-[15px] font-semibold text-[var(--text)]">
                          {trk.name}
                        </span>
                        {isSelected && (
                          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[var(--accent)] px-2 py-0.5 text-[10px] font-semibold text-white">
                            <Check className="h-2.5 w-2.5" />
                            AI
                          </span>
                        )}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                        <span className="rounded-md bg-[var(--surface)] px-1.5 py-0.5 font-medium text-[var(--text-secondary)]">
                          {formatRole(role, locale)}
                        </span>
                        <span>· {t.mixer.notesCount(trk.notes.length)}</span>
                        <span>· {t.mixer.channelLabel(trk.channel)}</span>
                      </div>
                    </div>

                    {/* Mute / Solo */}
                    <div
                      className="flex items-center gap-2"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        onClick={() => onUpdateMixer(trk.id, { mute: !trk.mixer.mute })}
                        title={t.mixer.mute}
                        className="inline-flex h-8 min-w-[44px] items-center justify-center gap-1 rounded-lg border px-2 text-[12px] font-semibold transition cursor-pointer"
                        style={{
                          background: trk.mixer.mute ? "var(--danger)" : "var(--surface)",
                          borderColor: trk.mixer.mute ? "var(--danger)" : "var(--border)",
                          color: trk.mixer.mute ? "#fff" : "var(--text-secondary)",
                        }}
                      >
                        {trk.mixer.mute ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
                        M
                      </button>
                      <button
                        onClick={() => onUpdateMixer(trk.id, { solo: !trk.mixer.solo })}
                        title={t.mixer.solo}
                        className="inline-flex h-8 min-w-[44px] items-center justify-center gap-1 rounded-lg border px-2 text-[12px] font-semibold transition cursor-pointer"
                        style={{
                          background: trk.mixer.solo ? "var(--warning)" : "var(--surface)",
                          borderColor: trk.mixer.solo ? "var(--warning)" : "var(--border)",
                          color: trk.mixer.solo ? "#fff" : "var(--text-secondary)",
                        }}
                      >
                        <Headphones className="h-3.5 w-3.5" />
                        S
                      </button>
                    </div>

                    {/* Volume */}
                    <div className="space-y-1.5" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-between text-[12px]">
                        <span className="text-[var(--text-secondary)]">{t.mixer.volume}</span>
                        <span className="font-medium text-[var(--text)] tabular-nums">
                          {Math.round(trk.mixer.volume * 100)}%
                        </span>
                      </div>
                      <input
                        type="range"
                        min={0}
                        max={1.5}
                        step={0.02}
                        value={trk.mixer.volume}
                        onChange={(e) =>
                          onUpdateMixer(trk.id, { volume: parseFloat(e.target.value) })
                        }
                        className="apple-range w-full"
                      />
                    </div>

                    {/* Pan */}
                    <div className="space-y-1.5" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-between text-[12px]">
                        <span className="text-[var(--text-secondary)]">{t.mixer.pan}</span>
                        <span className="font-medium text-[var(--text)] tabular-nums">
                          {formatPanLabel(trk.mixer.pan, t)}
                        </span>
                      </div>
                      <input
                        type="range"
                        min={-1}
                        max={1}
                        step={0.05}
                        value={trk.mixer.pan}
                        onChange={(e) =>
                          onUpdateMixer(trk.id, { pan: parseFloat(e.target.value) })
                        }
                        className="apple-range w-full"
                      />
                    </div>

                    {/* Reverb / Space */}
                    <div className="space-y-1.5" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-between text-[12px]">
                        <span className="text-[var(--text-secondary)]">{t.mixer.reverb}</span>
                        <span className="font-medium text-[var(--text)] tabular-nums">
                          {Math.round(trk.mixer.reverb * 100)}%
                        </span>
                      </div>
                      <input
                        type="range"
                        min={0}
                        max={1}
                        step={0.02}
                        value={trk.mixer.reverb}
                        onChange={(e) =>
                          onUpdateMixer(trk.id, { reverb: parseFloat(e.target.value) })
                        }
                        className="apple-range w-full"
                      />
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
