# AGENTS.md — Instrument Units (`presets/instruments/`)

Every instrument is stored as its own standalone JSON unit so AI agents and humans can add, inspect, or tune an instrument without touching Python code or other presets.

## Fast Discovery
- Read [`INDEX.json`](INDEX.json) first to browse all **89** instrument IDs, types, GM program numbers, and default roles without opening 89 files.
- Live API: `GET http://127.0.0.1:18924/instruments`
- Loaded by: [`engine/orchestrator.py`](../../engine/orchestrator.py) → `load_instrument_catalog()`

## Schema (`<instrument_id>.json`)

```json
{
  "id": "erhu_lead",
  "name": "Erhu_Lead",
  "family": "traditional",
  "default_role": "lead",
  "type": "midi",
  "program": 110,
  "default_technique": "legato",
  "default_mix": {
    "volume": 0.96,
    "pan": -0.12,
    "reverb": 0.34
  }
}
```

- `type`: `"midi"` (FluidSynth `MuseScore_General.sf2`), `"drums"` (GM channel 9), or `"chip"` (NumPy retro synth; add `"waveform": "square" | "triangle" | "sawtooth" | "noise"`).
- `program`: 0–127 General MIDI program number (ignored when `type == "drums"`).
- `default_technique`: fallback technique when referenced by an ensemble slot without overriding `technique`.

## How to Add a New Instrument
1. Create `presets/instruments/<your_id>.json` following the schema above.
2. Optionally add a summary entry to `INDEX.json` (the loader automatically discovers all `*.json` files even if omitted from `INDEX.json`).
3. Reference `"instrument": "<your_id>"` inside any ensemble file under [`presets/ensembles/`](../ensembles/).
