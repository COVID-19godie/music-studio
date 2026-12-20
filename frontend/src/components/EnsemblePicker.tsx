import { useMemo, useState } from "react";
import { CheckCircle2, Loader2, RotateCcw, Shuffle, Sparkles, X } from "lucide-react";
import type { EnsembleCatalog, Locale } from "../types";

interface Props {
  open: boolean;
  locale: Locale;
  catalog: EnsembleCatalog | null;
  currentStyle?: string;
  busy: boolean;
  onClose: () => void;
  onApply: (ensembleId: string, slotOverrides: Record<string, { from_ensemble: string }> | null) => void;
  onRestoreOriginal: () => void;
}

const SLOT_LABELS: { key: string; zh: string; en: string }[] = [
  { key: "lead", zh: "主旋律 · Lead", en: "Lead" },
  { key: "arp", zh: "流动伴奏 · Arp", en: "Arpeggio" },
  { key: "harmony", zh: "和声铺底 · Harmony", en: "Harmony" },
  { key: "bass", zh: "低音 · Bass", en: "Bass" },
  { key: "drums", zh: "鼓组 · Drums", en: "Drums" },
];

export function EnsemblePicker({
  open,
  locale,
  catalog,
  currentStyle,
  busy,
  onClose,
  onApply,
  onRestoreOriginal,
}: Props) {
  const zh = locale === "zh";
  const [familyFilter, setFamilyFilter] = useState<string>("all");
  const [selectedId, setSelectedId] = useState<string>("symphony");
  const [showFusion, setShowFusion] = useState(false);
  const [overrides, setOverrides] = useState<Record<string, string>>({});

  const ensembles = catalog?.ensembles || [];
  const families = catalog?.families || [];

  const filtered = useMemo(() => {
    if (familyFilter === "all") return ensembles;
    return ensembles.filter((e) => e.family === familyFilter);
  }, [ensembles, familyFilter]);

  if (!open) return null;

  const handleApply = () => {
    const cleanOv: Record<string, { from_ensemble: string }> = {};
    for (const [k, v] of Object.entries(overrides)) {
      if (v && v !== selectedId) cleanOv[k] = { from_ensemble: v };
    }
    onApply(selectedId, Object.keys(cleanOv).length ? cleanOv : null);
  };

  const selectedEns = ensembles.find((e) => e.id === selectedId);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-sm">
      <div
        className="flex max-h-[88vh] w-full max-w-[980px] flex-col overflow-hidden rounded-3xl border border-[var(--border-strong)] bg-[var(--surface)]"
        style={{ boxShadow: "var(--shadow-popover)" }}
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-3 border-b border-[var(--border)] px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-[18px] font-semibold text-[var(--text)]">
                {zh ? "乐队重编与跨界融合 · Ensemble Studio" : "Ensemble Re-Orchestration & Fusion"}
              </h2>
              <p className="text-[12px] text-[var(--text-muted)]">
                {zh
                  ? `共 ${ensembles.length} 套专业乐队编制，保留原曲并支持按声部自由混搭。`
                  : `${ensembles.length} ensemble presets with cross-style slot mixing and safe original backup.`}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] text-[var(--text-secondary)] hover:border-[var(--accent)] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Family Filter Pills */}
        <div className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border)] bg-[var(--surface-subtle)]/60 px-6 py-3">
          <button
            onClick={() => setFamilyFilter("all")}
            className="rounded-full px-3 py-1 text-[12px] font-medium transition cursor-pointer"
            style={{
              background: familyFilter === "all" ? "var(--accent)" : "var(--surface)",
              color: familyFilter === "all" ? "#fff" : "var(--text-secondary)",
              border: `1px solid ${familyFilter === "all" ? "var(--accent)" : "var(--border)"}`,
            }}
          >
            {zh ? `全部 (${ensembles.length})` : `All (${ensembles.length})`}
          </button>
          {families.map((f) => {
            const active = familyFilter === f.id;
            return (
              <button
                key={f.id}
                onClick={() => setFamilyFilter(f.id)}
                className="rounded-full px-3 py-1 text-[12px] font-medium transition cursor-pointer"
                style={{
                  background: active ? "var(--accent)" : "var(--surface)",
                  color: active ? "#fff" : "var(--text-secondary)",
                  border: `1px solid ${active ? "var(--accent)" : "var(--border)"}`,
                }}
              >
                {zh ? f.zh : f.en}
              </button>
            );
          })}
          <button
            onClick={() => setShowFusion((v) => !v)}
            className="ml-auto inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[12px] font-medium transition cursor-pointer"
            style={{
              background: showFusion ? "var(--success-soft)" : "var(--surface)",
              borderColor: showFusion ? "var(--success)" : "var(--border)",
              color: showFusion ? "var(--success)" : "var(--text)",
            }}
          >
            <Shuffle className="h-3.5 w-3.5" />
            {zh ? "自由混搭槽位 · Fusion" : "Custom Slot Fusion"}
          </button>
        </div>

        {/* Scrollable Grid + Optional Fusion Mixer */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {showFusion && (
            <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface-subtle)] p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-[13px] font-semibold text-[var(--text)]">
                  {zh ? "跨乐队自由混搭（为每个声部指定乐手来源）" : "Cross-Ensemble Slot Mixing"}
                </span>
                <button
                  onClick={() => setOverrides({})}
                  className="text-[11px] font-medium text-[var(--accent)] hover:underline cursor-pointer"
                >
                  {zh ? "重置混搭" : "Reset overrides"}
                </button>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
                {SLOT_LABELS.map((slot) => (
                  <label key={slot.key} className="space-y-1">
                    <span className="block text-[11px] font-medium text-[var(--text-secondary)]">
                      {zh ? slot.zh : slot.en}
                    </span>
                    <select
                      value={overrides[slot.key] || selectedId}
                      onChange={(e) => setOverrides((prev) => ({ ...prev, [slot.key]: e.target.value }))}
                      className="w-full rounded-xl border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-[12px] text-[var(--text)] focus:border-[var(--accent)] focus:outline-none"
                    >
                      {ensembles.map((e) => (
                        <option key={e.id} value={e.id}>
                          {zh ? e.name_zh : e.name_en}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((ens) => {
              const isSelected = selectedId === ens.id;
              const isCurrent = currentStyle === ens.id;
              return (
                <button
                  key={ens.id}
                  onClick={() => {
                    setSelectedId(ens.id);
                    setOverrides({});
                  }}
                  className="flex flex-col justify-between rounded-2xl border p-4 text-left transition cursor-pointer"
                  style={{
                    background: isSelected ? "var(--accent-soft)" : "var(--surface-subtle)",
                    borderColor: isSelected ? "var(--accent)" : "var(--border)",
                  }}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-[14px] font-semibold text-[var(--text)] leading-snug">
                        {zh ? ens.name_zh : ens.name_en}
                      </span>
                      {isSelected && (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                      )}
                    </div>
                    {isCurrent && (
                      <span
                        className="mt-1 inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold"
                        style={{ background: "var(--success-soft)", color: "var(--success)" }}
                      >
                        {zh ? "当前编制" : "Active"}
                      </span>
                    )}
                    <p className="mt-1.5 text-[12px] text-[var(--text-secondary)] leading-relaxed">
                      {zh ? ens.desc_zh : ens.desc_en}
                    </p>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1">
                    {Object.entries(ens.slots).map(([role, spec]) => (
                      <span
                        key={role}
                        className="rounded-md bg-[var(--surface)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-muted)]"
                      >
                        {spec.name}
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/60 px-6 py-3.5">
          <button
            disabled={busy}
            onClick={onRestoreOriginal}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3.5 py-1.5 text-[12px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent)] hover:text-[var(--text)] disabled:opacity-50 cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {zh ? "恢复原始钢琴 MIDI" : "Restore Original MIDI"}
          </button>

          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-4 py-1.5 text-[13px] font-medium text-[var(--text-secondary)] cursor-pointer"
            >
              {zh ? "取消" : "Cancel"}
            </button>
            <button
              disabled={busy || !selectedEns}
              onClick={handleApply}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] px-5 py-1.5 text-[13px] font-medium text-white transition hover:bg-[var(--accent-hover)] disabled:opacity-50 cursor-pointer"
            >
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {busy
                ? zh
                  ? "正在重编并渲染…"
                  : "Re-orchestrating…"
                : zh
                ? `应用「${selectedEns?.name_zh || ""}」并试听`
                : `Apply ${selectedEns?.name_en || ""}`}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
