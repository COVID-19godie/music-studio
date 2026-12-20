# AGENTS.md — Ensemble Units (`presets/ensembles/`)

Every ensemble / band style is stored as its own standalone JSON unit referencing instrument unit IDs from [`presets/instruments/`](../instruments/). Zero Python edits are required to add a new band style.

## Fast Discovery
- Read [`INDEX.json`](INDEX.json) for the family list and ordered ensemble summary.
- Live API: `GET http://127.0.0.1:18924/ensembles`
- Apply via API: `POST http://127.0.0.1:18924/sessions/{sid}/reorchestrate` with `{"ensemble_id": "<id>", "slot_overrides": {...}}`
- Loaded by: [`engine/orchestrator.py`](../../engine/orchestrator.py) → `load_ensemble_catalog()`

## Ensemble Catalog Index (19 Units · 6 Families)

| Family | ID | 中文名 | English Name | File |
|---|---|---|---|---|
| `orchestral` | `symphony` | 大编制交响乐队 | Symphony Orchestra | `symphony.json` |
| `orchestral` | `chamber_strings` | 室内弦乐四重奏 | Chamber Strings | `chamber_strings.json` |
| `orchestral` | `cinematic_trailer` | 史诗电影预告片 | Cinematic Trailer | `cinematic_trailer.json` |
| `traditional` | `chinese_traditional` | 中国风民乐团 | Chinese Traditional | `chinese_traditional.json` |
| `traditional` | `guofeng_rock` | 国风摇滚 | Guofeng Rock | `guofeng_rock.json` |
| `traditional` | `japanese_wagakki` | 日式和风乐队 | Japanese Wagakki | `japanese_wagakki.json` |
| `traditional` | `celtic_folk` | 凯尔特民谣 | Celtic Folk | `celtic_folk.json` |
| `rock` | `rock_band` | 经典摇滚乐队 | Rock Band | `rock_band.json` |
| `rock` | `punk_band` | 高速朋克乐队 | Punk Band | `punk_band.json` |
| `rock` | `metal_band` | 重金属乐队 | Heavy Metal | `metal_band.json` |
| `rock` | `post_rock` | 氛围后摇 | Post-Rock | `post_rock.json` |
| `rock` | `acoustic_folk` | 木吉他民谣 | Acoustic Folk | `acoustic_folk.json` |
| `jazz` | `jazz_trio` | 爵士三重奏 | Jazz Trio | `jazz_trio.json` |
| `jazz` | `big_band` | 爵士大乐队 | Jazz Big Band | `big_band.json` |
| `jazz` | `lofi_hiphop` | Lo-Fi 放松律动 | Lo-Fi Chillhop | `lofi_hiphop.json` |
| `electronic` | `synthwave_80s` | 80s 合成器浪潮 | Synthwave 80s | `synthwave_80s.json` |
| `electronic` | `chiptune_8bit` | 8-bit 复古游戏 | 8-bit Chiptune | `chiptune_8bit.json` |
| `electronic` | `edm_festival` | 电子舞曲 EDM | EDM Festival | `edm_festival.json` |
| `fusion` | `fusion_erhu_symph_rock` | 跨界：二胡 × 古筝 × 交响 × 摇滚 | Fusion: Erhu × Guzheng × Symphony × Rock | `fusion_erhu_symph_rock.json` |

## Supported Roles & Techniques

- **Roles (`slots` keys)**: `lead`, `arp`, `harmony`, `bass`, `drums`
- **Melodic / harmonic techniques**: `legato`, `heroic_legato`, `pluck_flow`, `pizz_or_short`, `driving_pulse`, `sustain_pad`, `sustain_bass`, `root_pluck`, `root_eighth`, `power_chord`, `punk_strum`
- **Variable-meter drum techniques** (auto-adapt to `project.time_sig_map`, e.g. `6/8 → 3/8 → 6/8`): `orchestral_build`, `trailer_epic`, `taiko_epic`, `folk_pulse`, `rock_groove`, `punk_fast`, `jazz_swing`, `lofi_groove`
- **`enter_at`**: `0.0`–`0.8` fraction of song length when the player joins (prevents wall-of-sound from bar 1).

## Mixing & Voice Guardrails (Lessons Learned)
- **3-tier depth hierarchy**: keep the protagonist clear and closer (`volume ~1.0`, `reverb 0.20–0.22`), midground bass/drums tucked (`0.46–0.50`), and background pads soft (`0.26–0.30`, `reverb ~0.48` into the shared hall bus).
- **SF2 voice caution**: raw sustained GM `40` (solo violin) and GM `110` (fiddle/erhu) sound thin/harsh in `MuseScore_General.sf2`; prefer GM `48/49` (strings ensemble), `73` (flute), `46` (harp), and `107` (koto/guzheng) until real SFZ sample libraries are added.
- **Keep voices exclusive**: `power_chord` and `punk_strum` must be driven by the `bass` root harmony layer, never dense `arp` notes.

## How to Add a New Ensemble or Cross-Style Fusion
1. Create `presets/ensembles/<your_id>.json` referencing instrument IDs from `presets/instruments/`.
2. Add an entry to `INDEX.json` (optional for discovery, required for UI ordering and family labels).
3. For ad-hoc fusion without creating a file, call `POST /sessions/{sid}/reorchestrate` with `slot_overrides`:
   ```json
   {
     "ensemble_id": "chinese_traditional",
     "slot_overrides": {
       "harmony": { "from_ensemble": "symphony" },
       "drums": { "from_ensemble": "rock_band" }
     }
   }
   ```
