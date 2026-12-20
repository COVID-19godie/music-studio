# AGENTS.md — Music Studio AI Navigation Guide

Always read [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md) and [`PLAN.md`](PLAN.md) before making architecture or workflow decisions.
- Use Git branches for audio/arrangement experiments and provide side-by-side loudness-matched A/B renders before merging to `main`.
- Keep changes modular under `engine/`, run `uv run python -m pytest -q` after core edits, and automatically update `PLAN.md` whenever milestones, designs, or `gpt-6.3-astra` consultations conclude.

## Repository Map & Quick Index

| Path | Responsibility | Read When |
|---|---|---|
| `engine/daemon.py` | FastAPI HTTP + WebSocket daemon (`127.0.0.1:18924`), serves `web/dist` and all REST/WS APIs | Adding endpoints, UI bus events, or debugging daemon |
| `engine/orchestrator.py` | Voice separation (exclusive roles), `time_sig_map`-aware bar grid, idiomatic techniques, ensemble & cross-style fusion | Changing how MIDIs are re-orchestrated into bands |
| `engine/conductor.py` | Multi-bar CC11 phrase arcs, true legato micro-overlap, 2-bar fade-in entries, timpani roll pickup, natural harp/guzheng ring | Polishing transitions, phrasing, or player entrances |
| `engine/music_ir.py` | High-level semantic extraction (`MusicIR`, SceneIR for music) | Editing chord/bar/role analysis |
| `engine/preview/stem_renderer.py` | Dry WAV stem rendering & waveform peak arrays for Web Audio L0/L1 | Editing live preview or waveform generation |
| `engine/mixer.py` / `engine/dsp_chain.py` | Offline full DSP mix, EQ carving, ducking, RMS normalization, MP3 export | Improving final master sound quality |
| `engine/synth_sf2.py` | FluidSynth + `MuseScore_General.sf2` (206 MB) renderer | Changing SoundFont synthesis |
| `engine/voicebanks.py` / `engine/vocal_fx.py` / `engine/synth_vocal_diffsinger.py` | Pluggable DiffSinger ONNX vocals (baseline: **东方栀子 Era `soft` + `studio_raw`/`studio_ballad`**; no miHoYo voicebanks) | Working on singing synthesis or vocal FX |
| `presets/instruments/` | **89 independent instrument unit JSONs** + [`INDEX.json`](presets/instruments/INDEX.json) + [`AGENTS.md`](presets/instruments/AGENTS.md) | Adding or tweaking an instrument's GM program / default mix |
| `presets/ensembles/` | **19 independent ensemble unit JSONs** + [`INDEX.json`](presets/ensembles/INDEX.json) + [`AGENTS.md`](presets/ensembles/AGENTS.md) | Adding a band style, changing slot assignments, or cross-style fusion |
| `knowledge/` | External **DO / DON'T experience library** ([`good_patterns.json`](knowledge/good_patterns.json), [`anti_patterns.json`](knowledge/anti_patterns.json), [`AGENTS.md`](knowledge/AGENTS.md)) | **Always read** before arrangement, mixing, vocal, or UI changes; append new ear-verified lessons |
| `frontend/` | React 19 + TS + Vite + Tailwind v4 Apple-style Studio UI (builds into `web/dist`) | Editing UI, Web Audio `AudioEngine.ts`, Timeline, AI Composer, or Ensemble Picker |
| `sessions/` | Per-song workspaces (`project.json`, `original_project.json`, `stems/*.wav`, `.history/`) | Inspecting songs like `interstellar_cornfield` or `demo_jiangnan` |

## Key Live APIs (Daemon `:18924`)

- `GET /health` · `GET /sessions` · `GET /sessions/{sid}` · `GET /sessions/{sid}/ir`
- `GET /sessions/{sid}/stems` — dry stem URLs + 120-bin waveform peaks for Web Audio L0
- `POST /sessions/{sid}/preview/render` — L1 single-track dry stem re-render + WS `stem_updated` hot-swap
- `POST /sessions/{sid}/ai-edit` — contextual natural-language edit (saves undo snapshot + auto-rerenders if needed)
- `GET /instruments` · `GET /ensembles` — dynamically loaded from unit JSON files
- `POST /sessions/{sid}/reorchestrate` — applies any ensemble + optional `slot_overrides` (backs up `original_project.json` once)
- `POST /sessions/{sid}/restore-original` — restores untouched original MIDI tracks
- `WS /ws/ui` · `POST /ai/ui-command` · `GET /ai/ui-state` — real-time UI control bus (`window.__MUSIC_STUDIO_AI__`)

## Common Dev Commands

```bash
# Run core tests
/Users/zmg/Documents/music-studio/.venv/bin/python -m pytest -q

# Build frontend into web/dist
cd frontend && npm run build

# Restart daemon cleanly (detached)
pkill -f "uvicorn engine.daemon:app" || true
nohup /Users/zmg/Documents/music-studio/.venv/bin/python -m uvicorn engine.daemon:app --host 127.0.0.1 --port 18924 </dev/null >/Users/zmg/Documents/music-studio/sessions/.daemon.log 2>&1 &
```
