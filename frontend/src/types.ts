export type Locale = "zh" | "en";
export type ThemeMode = "light" | "dark";
export type UiTab = "studio" | "sound" | "project";

export interface StemInfo {
  track_id: string;
  track_name: string;
  type: string;
  url: string | null;
  exists?: boolean;
  duration_sec: number;
  mtime: number;
  peaks: number[];
}

export interface StemsResponse {
  session_id: string;
  duration_sec: number;
  bpm: number;
  time_sig_num: number;
  time_sig_den: number;
  stems: StemInfo[];
}

export interface AiEditResponse {
  ok: boolean;
  status: "applied" | "queued";
  summary: string;
  track_id: string;
  track_name: string;
  mixer?: TrackMixer;
  needs_stem_rerender: boolean;
  updated_stem?: StemInfo | null;
  can_undo?: boolean;
}

export interface EnsembleFamily {
  id: string;
  zh: string;
  en: string;
}

export interface EnsembleSlotSpec {
  name: string;
  program?: number;
  type?: string;
  technique?: string;
  volume?: number;
  pan?: number;
  reverb?: number;
}

export interface EnsemblePreset {
  id: string;
  family: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  featured?: boolean;
  slots: Record<string, EnsembleSlotSpec>;
}

export interface EnsembleCatalog {
  families: EnsembleFamily[];
  ensembles: EnsemblePreset[];
}

export interface SessionSummary {
  id: string;
  title: string;
  style?: string;
  bpm: number;
  key?: string;
  scale?: string;
  tracks?: number;
  updated_at?: string;
}

export interface TrackMixer {
  volume: number;
  pan: number;
  mute: boolean;
  solo: boolean;
  reverb: number;
}

export interface NoteEvent {
  pitch: number;
  start_beat: number;
  duration_beats: number;
  velocity: number;
}

export interface Track {
  id: string;
  name: string;
  type: string;
  channel: number;
  program: number;
  notes: NoteEvent[];
  mixer: TrackMixer;
}

export interface Project {
  id: string;
  title: string;
  style: string;
  bpm: number;
  key: string;
  scale: string;
  time_sig_num: number;
  time_sig_den: number;
  tracks: Track[];
}

export interface SessionFiles {
  master_wav: string | null;
  master_mp3: string | null;
  project_mid: string | null;
  pianoroll_png: string | null;
  spectrum_png: string | null;
}

export interface Diagnostics {
  total_notes: number;
  duration_sec: number;
  warnings?: string[];
  [key: string]: unknown;
}

export interface SessionDetail {
  project: Project;
  files: SessionFiles;
  diagnostics: Diagnostics;
}

export interface MusicIRBar {
  bar: number;
  start_beat: number;
  chord_guess: string;
  note_density: number;
  energy?: number;
}

export interface MusicIRTrack {
  id: string;
  name: string;
  role: string;
  note_count?: number;
  pitch_min?: number;
  pitch_max?: number;
}

export interface MusicIR {
  title?: string;
  total_bars?: number;
  bars?: MusicIRBar[];
  tracks?: MusicIRTrack[];
  mix_warnings?: string[];
  [key: string]: unknown;
}

export interface VoicebankInfo {
  id: string;
  sample_rate: number;
  hop_size: number;
  vocoder: string;
  has_dur: boolean;
  has_pitch: boolean;
  has_variance: boolean;
}

export interface VoicebanksResponse {
  voicebanks: VoicebankInfo[];
  fx_presets: string[];
  external_slots: string[];
}

export interface AiLogEntry {
  action: string;
  actor: string;
  detail: string;
  ts: string;
}

export interface SessionLogItem {
  action: string;
  actor: string;
  note?: string;
  ts?: string;
  detail?: unknown;
}

export interface UiCommand {
  type?: string;
  action: string;
  payload?: Record<string, unknown>;
  actor?: string;
}
