import type {
  AiEditResponse,
  EnsembleCatalog,
  MusicIR,
  SessionDetail,
  SessionLogItem,
  SessionSummary,
  StemsResponse,
  VoicebanksResponse,
} from "./types";

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

export const api = {
  listSessions: () => request<{ sessions: SessionSummary[] }>("GET", "/sessions"),
  getSession: (sid: string) => request<SessionDetail>("GET", `/sessions/${encodeURIComponent(sid)}`),
  getIr: (sid: string) => request<MusicIR>("GET", `/sessions/${encodeURIComponent(sid)}/ir`),
  getLogs: (sid: string, limit = 30) =>
    request<{ logs: SessionLogItem[] }>("GET", `/sessions/${encodeURIComponent(sid)}/logs?limit=${limit}`),
  getVoicebanks: () => request<VoicebanksResponse>("GET", "/voicebanks"),
  setMixer: (
    sid: string,
    payload: {
      track: string;
      volume?: number;
      pan?: number;
      mute?: boolean;
      solo?: boolean;
      reverb?: number;
      actor?: string;
    }
  ) => request("POST", `/sessions/${encodeURIComponent(sid)}/mixer`, { actor: "web", ...payload }),
  renderSession: (sid: string) =>
    request<{ duration_sec: number; warnings?: string[] }>(
      "POST",
      `/sessions/${encodeURIComponent(sid)}/render`,
      { export_mp3: true, export_midi_file: true, export_visuals: true, actor: "web" }
    ),
  undo: (sid: string) => request("POST", `/sessions/${encodeURIComponent(sid)}/undo`),
  redo: (sid: string) => request("POST", `/sessions/${encodeURIComponent(sid)}/redo`),
  getStems: (sid: string, autoRender = true) =>
    request<StemsResponse>("GET", `/sessions/${encodeURIComponent(sid)}/stems?auto_render=${autoRender}`),
  previewRender: (sid: string, track?: string, revision = 0) =>
    request<{ ok: boolean; tracks: StemsResponse["stems"] }>(
      "POST",
      `/sessions/${encodeURIComponent(sid)}/preview/render`,
      { track: track ?? null, revision, actor: "web_preview" }
    ),
  aiEdit: (
    sid: string,
    payload: { prompt: string; track?: string | null; bar_start?: number | null; bar_end?: number | null }
  ) =>
    request<AiEditResponse>("POST", `/sessions/${encodeURIComponent(sid)}/ai-edit`, {
      actor: "studio_ai",
      ...payload,
    }),
  getEnsembles: () => request<EnsembleCatalog>("GET", "/ensembles"),
  reorchestrate: (
    sid: string,
    payload: { ensemble_id: string; slot_overrides?: Record<string, { from_ensemble: string }> | null }
  ) =>
    request<{ ok: boolean; ensemble_id: string; tracks: unknown[] }>(
      "POST",
      `/sessions/${encodeURIComponent(sid)}/reorchestrate`,
      { render_stems: true, actor: "studio_ui", ...payload }
    ),
  restoreOriginal: (sid: string) =>
    request<{ ok: boolean; tracks: number }>("POST", `/sessions/${encodeURIComponent(sid)}/restore-original`),
};
