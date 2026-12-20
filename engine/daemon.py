"""Local HTTP daemon for Music Studio (mirroring Brush's daemon architecture)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine.diagnostics import diagnose_project
from engine.music_ir import extract_music_ir
from engine.midi_io import export_midi, import_midi
from engine.mixer import render_project
from engine.orchestrator import (
    ensure_original_backup,
    load_ensemble_catalog,
    load_instrument_catalog,
    reorchestrate_project,
)
from engine.preview.stem_renderer import (
    compute_waveform_peaks,
    list_or_render_stems,
    render_single_dry_stem,
    stem_filename_for,
)
from engine.project import CCEvent, NoteEvent, Project, TempoEvent, TimeSignatureEvent, Track
from engine.state import SessionStore, safe_session_id
from engine.styles import get_style, list_styles
from engine.synth_sf2 import find_soundfont, fluidsynth_available
from engine.theory import build_chord_notes, build_drum_notes, build_melody_notes
from engine.visualize import render_pianoroll_png, render_spectrum_png
from engine.vocal_fx import list_fx_presets
from engine.voicebanks import discover_voicebanks

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
SESSIONS_ROOT = Path(os.environ.get("MUSIC_SESSIONS_DIR", str(ROOT_DIR / "sessions"))).resolve()
store = SessionStore(SESSIONS_ROOT)

app = FastAPI(title="Music Studio Daemon", version="0.2.0")


# ---------- Real-Time AI UI Control Hub (WebSocket + HTTP) ----------
class UIHub:
    def __init__(self) -> None:
        self.clients: list[WebSocket] = []
        self.last_state: dict[str, Any] = {
            "session_id": None,
            "active_tab": "mixer",
            "playing": False,
            "current_time": 0.0,
            "voicebank": "dongfangzhizi_era_diffsinger_ce_26.10.13",
            "speaker_mode": "soft",
            "fx_preset": "studio_raw",
        }
        self.history: list[dict[str, Any]] = []

    async def broadcast(self, cmd: dict[str, Any]) -> int:
        self.history.append(cmd)
        self.history = self.history[-50:]
        dead: list[WebSocket] = []
        sent = 0
        for ws in self.clients:
            try:
                await ws.send_json(cmd)
                sent += 1
            except Exception:
                dead.append(ws)
        for ws in dead:
            if ws in self.clients:
                self.clients.remove(ws)
        return sent


ui_hub = UIHub()


# ---------- Request Schemas ----------
class InitReq(BaseModel):
    session_id: str
    title: str | None = None
    style: str = "pop_piano"
    bpm: float | None = None
    key: str | None = None
    scale: str | None = None
    actor: str = "agent"


class ImportMidiReq(BaseModel):
    session_id: str
    midi_path: str
    title: str | None = None
    actor: str = "agent"


class AddTrackReq(BaseModel):
    name: str
    type: str = "midi"
    program: int = 0
    volume: float = 0.82
    pan: float = 0.0
    reverb: float = 0.22
    waveform: str | None = None
    actor: str = "agent"


class AddChordsReq(BaseModel):
    track: str
    chords: list[str]
    start_beat: float = 0.0
    beats_per_chord: float = 4.0
    octave: int = 3
    pattern: str = "broken"
    velocity: int = 80
    actor: str = "agent"


class AddDrumsReq(BaseModel):
    track: str
    pattern: str = "pop_basic"
    bars: int = 4
    start_beat: float = 0.0
    velocity: int = 92
    actor: str = "agent"


class AddMelodyReq(BaseModel):
    track: str
    items: list[dict[str, Any] | str]
    start_beat: float = 0.0
    default_octave: int = 4
    actor: str = "agent"


class AddNotesReq(BaseModel):
    track: str
    notes: list[dict[str, Any]]
    actor: str = "agent"


class DeleteNotesReq(BaseModel):
    track: str
    start_beat: float = 0.0
    end_beat: float = 9999.0
    pitch: int | None = None
    actor: str = "agent"


class SetCCReq(BaseModel):
    track: str
    control: int = Field(ge=0, le=127)
    value: int = Field(ge=0, le=127)
    beat: float = Field(ge=0.0)
    actor: str = "agent"


class SetMixerReq(BaseModel):
    track: str
    volume: float | None = None
    pan: float | None = None
    mute: bool | None = None
    solo: bool | None = None
    reverb: float | None = None
    actor: str = "agent"


class SetVocalReq(BaseModel):
    track: str
    mode: str | None = None
    default_vowel: str | None = None
    vibrato_rate_hz: float | None = None
    vibrato_depth_cents: float | None = None
    breathiness: float | None = None
    formant_shift: float | None = None
    portamento_sec: float | None = None
    reference_wav: str | None = None
    actor: str = "agent"


class TransposeReq(BaseModel):
    semitones: int
    track: str | None = None
    actor: str = "agent"


class SetTempoMapReq(BaseModel):
    tempos: list[dict[str, Any]]
    time_sigs: list[dict[str, Any]] | None = None
    actor: str = "agent"


class RenderReq(BaseModel):
    export_mp3: bool = True
    export_midi_file: bool = True
    export_visuals: bool = True
    actor: str = "agent"


# ---------- Helpers ----------
def _get_proj(sid: str) -> Project:
    try:
        return store.load(sid)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _get_track(proj: Project, ref: str) -> Track:
    trk = proj.get_track(ref)
    if trk is None:
        raise HTTPException(status_code=404, detail=f"Track '{ref}' not found")
    return trk


# ---------- Endpoints ----------
@app.get("/health")
def health() -> dict[str, Any]:
    sf2 = find_soundfont()
    return {
        "ok": True,
        "service": "music-studio-daemon",
        "sessions_root": str(store.root),
        "fluidsynth": fluidsynth_available(),
        "soundfont": str(sf2) if sf2 else None,
        "styles": [s["id"] for s in list_styles()],
    }


@app.get("/styles")
def api_styles() -> dict[str, Any]:
    return {"styles": list_styles()}


@app.get("/ensembles")
def api_ensembles() -> dict[str, Any]:
    """Return the full catalog of pluggable ensemble / band presets (6 families, 19+ templates)."""
    return load_ensemble_catalog()


@app.get("/instruments")
def api_instruments() -> dict[str, Any]:
    """Return all individual instrument unit definitions from presets/instruments/*.json."""
    items = load_instrument_catalog()
    return {"count": len(items), "instruments": list(items.values())}


class ReorchestrateReq(BaseModel):
    ensemble_id: str
    slot_overrides: dict[str, dict[str, Any]] | None = None
    render_stems: bool = True
    actor: str = "studio_ui"


@app.post("/sessions/{sid}/reorchestrate")
async def api_reorchestrate(sid: str, req: ReorchestrateReq) -> dict[str, Any]:
    """Re-orchestrate a session from its untouched original_project.json using an ensemble preset + optional slot overrides."""
    proj = _get_proj(sid)
    sdir = store.session_dir(sid)
    source = ensure_original_backup(proj, sdir)

    try:
        new_proj = reorchestrate_project(source, req.ensemble_id, slot_overrides=req.slot_overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    store.save(new_proj, push_history=True)
    store.log_action(
        sid,
        req.actor,
        "reorchestrate",
        {"ensemble_id": req.ensemble_id, "slot_overrides": req.slot_overrides or {}},
    )

    stems_info: dict[str, Any] | None = None
    if req.render_stems:
        # Remove stale stem files so newly re-orchestrated stems are clean
        stems_dir = sdir / "stems"
        if stems_dir.exists():
            for old in stems_dir.glob("*.wav"):
                try:
                    old.unlink()
                except Exception:
                    pass
        for trk in new_proj.tracks:
            render_single_dry_stem(new_proj, trk, sdir)
        stems_info = list_or_render_stems(new_proj, sdir, auto_render_missing=False, bins=120)
        await ui_hub.broadcast(
            {
                "type": "ui_command",
                "action": "refresh",
                "payload": {"session_id": sid, "ensemble_id": req.ensemble_id},
                "actor": req.actor,
            }
        )

    return {
        "ok": True,
        "session_id": sid,
        "ensemble_id": req.ensemble_id,
        "tracks": [{"id": t.id, "name": t.name, "type": t.type, "program": t.program, "notes": len(t.notes)} for t in new_proj.tracks],
        "stems": stems_info,
    }


@app.post("/sessions/{sid}/restore-original")
async def api_restore_original(sid: str) -> dict[str, Any]:
    """Restore the untouched original MIDI tracks backed up before first re-orchestration."""
    sdir = store.session_dir(sid)
    orig_path = sdir / "original_project.json"
    if not orig_path.exists():
        raise HTTPException(status_code=404, detail="No original backup found for this session")
    orig = Project.model_validate_json(orig_path.read_text(encoding="utf-8"))
    store.save(orig, push_history=True)
    stems_dir = sdir / "stems"
    if stems_dir.exists():
        for old in stems_dir.glob("*.wav"):
            try:
                old.unlink()
            except Exception:
                pass
    for trk in orig.tracks:
        render_single_dry_stem(orig, trk, sdir)
    store.log_action(sid, "studio_ui", "restore-original", {})
    await ui_hub.broadcast({"type": "ui_command", "action": "refresh", "payload": {"session_id": sid}, "actor": "studio_ui"})
    return {"ok": True, "session_id": sid, "tracks": len(orig.tracks)}


@app.get("/voicebanks")
def api_voicebanks() -> dict[str, Any]:
    """List pluggable DiffSinger ONNX voicebanks discovered under voicebanks/."""
    vbs = discover_voicebanks()
    return {
        "voicebanks": [
            {
                "id": v.id,
                "sample_rate": v.sample_rate,
                "hop_size": v.hop_size,
                "vocoder": v.vocoder_name,
                "has_dur": v.dur_dir is not None,
                "has_pitch": v.pitch_dir is not None,
                "has_variance": v.var_dir is not None,
            }
            for v in vbs.values()
        ],
        "fx_presets": list_fx_presets(),
        "external_slots": ["openutau", "synthesizer_v", "ace_studio", "rvc"],
    }


@app.get("/fx-presets")
def api_fx_presets() -> dict[str, Any]:
    return {"fx_presets": list_fx_presets()}


class UICommandReq(BaseModel):
    action: str = Field(description="switch_session|show_tab|play|pause|seek|set_voicebank|set_fx_preset|highlight_track|toast|refresh")
    payload: dict[str, Any] = Field(default_factory=dict)
    actor: str = "ai"


@app.post("/ai/ui-command")
async def api_ui_command(req: UICommandReq) -> dict[str, Any]:
    """Send a real-time control command to all connected Music Studio Web UI tabs."""
    cmd = {"type": "ui_command", "action": req.action, "payload": req.payload, "actor": req.actor}
    sent = await ui_hub.broadcast(cmd)
    return {"ok": True, "delivered_tabs": sent, "command": cmd}


@app.get("/ai/ui-state")
def api_ui_state() -> dict[str, Any]:
    """Inspect the latest UI state reported by the open Music Studio frontend."""
    return {
        "connected_tabs": len(ui_hub.clients),
        "state": ui_hub.last_state,
        "recent_commands": ui_hub.history[-15:],
    }


@app.post("/ai/ui-state")
def api_post_ui_state(state: dict[str, Any]) -> dict[str, Any]:
    ui_hub.last_state.update(state)
    return {"ok": True, "state": ui_hub.last_state}


@app.websocket("/ws/ui")
async def ws_ui(websocket: WebSocket) -> None:
    await websocket.accept()
    ui_hub.clients.append(websocket)
    await websocket.send_json({"type": "hello", "state": ui_hub.last_state, "recent_commands": ui_hub.history[-10:]})
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
                if msg.get("type") == "state_update" and isinstance(msg.get("state"), dict):
                    ui_hub.last_state.update(msg["state"])
            except Exception:
                continue
    except WebSocketDisconnect:
        if websocket in ui_hub.clients:
            ui_hub.clients.remove(websocket)


@app.get("/sessions/{sid}/logs")
def api_session_logs(sid: str, limit: int = 40) -> dict[str, Any]:
    lp = store.log_path(sid)
    if not lp.exists():
        return {"logs": []}
    lines = lp.read_text(encoding="utf-8").splitlines()[-max(1, limit) :]
    items: list[dict[str, Any]] = []
    for ln in lines:
        try:
            items.append(json.loads(ln))
        except Exception:
            continue
    items.reverse()
    return {"logs": items}


@app.get("/sessions")
def api_list_sessions() -> dict[str, Any]:
    return {"sessions": store.list_sessions()}


@app.post("/sessions/init")
def api_init(req: InitReq) -> dict[str, Any]:
    sid = safe_session_id(req.session_id)
    st = get_style(req.style)
    proj = Project(
        id=sid,
        title=req.title or sid,
        style=req.style if req.style in {s["id"] for s in list_styles()} else "pop_piano",
        bpm=req.bpm or float(st["bpm"]),
        key=req.key or str(st["key"]),
        scale=req.scale or str(st["scale"]),
        time_sig_num=int(st["time_sig_num"]),
        time_sig_den=int(st["time_sig_den"]),
    )
    proj.ensure_maps()
    for t_spec in st.get("tracks", []):
        is_drums = t_spec["type"] == "drums"
        trk = Track(
            name=t_spec["name"],
            type=t_spec["type"],
            channel=proj.next_midi_channel(is_drums=is_drums),
            program=int(t_spec.get("program", 0)),
        )
        trk.mixer.volume = float(t_spec.get("volume", 0.8))
        trk.mixer.pan = float(t_spec.get("pan", 0.0))
        trk.mixer.reverb = float(t_spec.get("reverb", 0.2))
        if t_spec.get("waveform"):
            trk.chip.waveform = t_spec["waveform"]
        proj.tracks.append(trk)
    store.save(proj, push_history=False)
    store.log_action(sid, req.actor, "init", req.model_dump())
    return proj.model_dump()


@app.post("/sessions/import-midi")
def api_import_midi(req: ImportMidiReq) -> dict[str, Any]:
    mp = Path(req.midi_path).expanduser().resolve()
    if not mp.exists():
        raise HTTPException(status_code=404, detail=f"MIDI file not found: {mp}")
    sid = safe_session_id(req.session_id)
    proj = import_midi(mp, project_id=sid, title=req.title)
    store.save(proj, push_history=False)
    store.log_action(sid, req.actor, "import-midi", {"midi_path": str(mp)})
    return proj.model_dump()


@app.get("/sessions/{sid}")
def api_get_session(sid: str) -> dict[str, Any]:
    proj = _get_proj(sid)
    sdir = store.session_dir(sid)
    files = {
        "master_wav": f"/files/{sid}/master.wav" if (sdir / "master.wav").exists() else None,
        "master_mp3": f"/files/{sid}/master.mp3" if (sdir / "master.mp3").exists() else None,
        "project_mid": f"/files/{sid}/project.mid" if (sdir / "project.mid").exists() else None,
        "pianoroll_png": f"/files/{sid}/preview_pianoroll.png" if (sdir / "preview_pianoroll.png").exists() else None,
        "spectrum_png": f"/files/{sid}/preview_spectrum.png" if (sdir / "preview_spectrum.png").exists() else None,
    }
    return {"project": proj.model_dump(), "files": files, "diagnostics": diagnose_project(proj)}


@app.post("/sessions/{sid}/undo")
def api_undo(sid: str) -> dict[str, Any]:
    try:
        proj = store.undo(sid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.log_action(sid, "agent", "undo")
    return proj.model_dump()


@app.post("/sessions/{sid}/redo")
def api_redo(sid: str) -> dict[str, Any]:
    try:
        proj = store.redo(sid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.log_action(sid, "agent", "redo")
    return proj.model_dump()


@app.post("/sessions/{sid}/tracks")
def api_add_track(sid: str, req: AddTrackReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    is_drums = req.type == "drums"
    trk = Track(
        name=req.name,
        type=req.type,  # type: ignore[arg-type]
        channel=proj.next_midi_channel(is_drums=is_drums),
        program=req.program,
    )
    trk.mixer.volume = req.volume
    trk.mixer.pan = req.pan
    trk.mixer.reverb = req.reverb
    if req.waveform:
        trk.chip.waveform = req.waveform  # type: ignore[assignment]
    proj.tracks.append(trk)
    store.save(proj)
    store.log_action(sid, req.actor, "add-track", req.model_dump())
    return trk.model_dump()


@app.post("/sessions/{sid}/chords")
def api_add_chords(sid: str, req: AddChordsReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    notes = build_chord_notes(
        req.chords,
        start_beat=req.start_beat,
        beats_per_chord=req.beats_per_chord,
        octave=req.octave,
        pattern=req.pattern,
        velocity=req.velocity,
    )
    trk.notes.extend(notes)
    store.save(proj)
    store.log_action(sid, req.actor, "add-chords", {"track": trk.name, "chords": req.chords, "added": len(notes)})
    return {"track": trk.name, "added": len(notes)}


@app.post("/sessions/{sid}/drums")
def api_add_drums(sid: str, req: AddDrumsReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    notes = build_drum_notes(
        req.pattern,
        bars=req.bars,
        start_beat=req.start_beat,
        beats_per_bar=float(proj.time_sig_num),
        velocity=req.velocity,
    )
    trk.notes.extend(notes)
    store.save(proj)
    store.log_action(sid, req.actor, "add-drums", {"track": trk.name, "pattern": req.pattern, "added": len(notes)})
    return {"track": trk.name, "added": len(notes)}


@app.post("/sessions/{sid}/melody")
def api_add_melody(sid: str, req: AddMelodyReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    notes = build_melody_notes(req.items, start_beat=req.start_beat, default_octave=req.default_octave)
    trk.notes.extend(notes)
    store.save(proj)
    store.log_action(sid, req.actor, "add-melody", {"track": trk.name, "added": len(notes)})
    return {"track": trk.name, "added": len(notes)}


@app.post("/sessions/{sid}/notes")
def api_add_notes(sid: str, req: AddNotesReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    added = [NoteEvent.model_validate(n) for n in req.notes]
    trk.notes.extend(added)
    store.save(proj)
    store.log_action(sid, req.actor, "add-notes", {"track": trk.name, "added": len(added)})
    return {"track": trk.name, "added": len(added)}


@app.post("/sessions/{sid}/notes/delete")
def api_delete_notes(sid: str, req: DeleteNotesReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    before = len(trk.notes)
    trk.notes = [
        n
        for n in trk.notes
        if not (
            req.start_beat <= n.start_beat < req.end_beat
            and (req.pitch is None or n.pitch == req.pitch)
        )
    ]
    removed = before - len(trk.notes)
    store.save(proj)
    store.log_action(sid, req.actor, "delete-notes", {"track": trk.name, "removed": removed})
    return {"track": trk.name, "removed": removed}


@app.post("/sessions/{sid}/cc")
def api_set_cc(sid: str, req: SetCCReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    ev = CCEvent(control=req.control, value=req.value, beat=req.beat)
    trk.ccs.append(ev)
    store.save(proj)
    store.log_action(sid, req.actor, "set-cc", req.model_dump())
    return ev.model_dump()


@app.post("/sessions/{sid}/mixer")
def api_set_mixer(sid: str, req: SetMixerReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    if req.volume is not None:
        trk.mixer.volume = max(0.0, min(2.0, req.volume))
    if req.pan is not None:
        trk.mixer.pan = max(-1.0, min(1.0, req.pan))
    if req.mute is not None:
        trk.mixer.mute = req.mute
    if req.solo is not None:
        trk.mixer.solo = req.solo
    if req.reverb is not None:
        trk.mixer.reverb = max(0.0, min(1.0, req.reverb))
    store.save(proj)
    store.log_action(sid, req.actor, "set-mixer", req.model_dump())
    return trk.mixer.model_dump()


@app.post("/sessions/{sid}/vocal")
def api_set_vocal(sid: str, req: SetVocalReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    trk = _get_track(proj, req.track)
    for field in ("mode", "default_vowel", "vibrato_rate_hz", "vibrato_depth_cents", "breathiness", "formant_shift", "portamento_sec", "reference_wav"):
        val = getattr(req, field)
        if val is not None:
            setattr(trk.vocal, field, val)
    store.save(proj)
    store.log_action(sid, req.actor, "set-vocal", req.model_dump())
    return trk.vocal.model_dump()


@app.post("/sessions/{sid}/transpose")
def api_transpose(sid: str, req: TransposeReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    targets = [_get_track(proj, req.track)] if req.track else [t for t in proj.tracks if t.type != "drums"]
    count = 0
    for trk in targets:
        for n in trk.notes:
            n.pitch = max(0, min(127, n.pitch + req.semitones))
            count += 1
    store.save(proj)
    store.log_action(sid, req.actor, "transpose", req.model_dump())
    return {"transposed_notes": count, "semitones": req.semitones}


@app.post("/sessions/{sid}/tempo-map")
def api_tempo_map(sid: str, req: SetTempoMapReq) -> dict[str, Any]:
    proj = _get_proj(sid)
    proj.tempo_map = [TempoEvent.model_validate(t) for t in req.tempos]
    if req.time_sigs is not None:
        proj.time_sig_map = [TimeSignatureEvent.model_validate(ts) for ts in req.time_sigs]
    proj.ensure_maps()
    store.save(proj)
    store.log_action(sid, req.actor, "set-tempo-map", req.model_dump())
    return {"tempo_map": [t.model_dump() for t in proj.tempo_map], "time_sig_map": [t.model_dump() for t in proj.time_sig_map]}


@app.get("/sessions/{sid}/check")
def api_check(sid: str) -> dict[str, Any]:
    proj = _get_proj(sid)
    return diagnose_project(proj)


@app.get("/sessions/{sid}/ir")
def api_get_ir(sid: str) -> dict[str, Any]:
    """Return compact semantic MusicIR (SceneIR for music) for LLM reasoning & editing."""
    proj = _get_proj(sid)
    return extract_music_ir(proj)


@app.get("/sessions/{sid}/stems")
def api_get_stems(sid: str, auto_render: bool = True, bins: int = 120) -> dict[str, Any]:
    """Return aligned dry stem URLs + waveform peaks for Web Audio L0 real-time mixing."""
    proj = _get_proj(sid)
    return list_or_render_stems(proj, store.session_dir(sid), auto_render_missing=auto_render, bins=bins)


class PreviewRenderReq(BaseModel):
    track: str | None = None
    bins: int = 120
    revision: int = 0
    actor: str = "preview"


@app.post("/sessions/{sid}/preview/render")
async def api_preview_render(sid: str, req: PreviewRenderReq | None = None) -> dict[str, Any]:
    """L1 fast dry stem re-render (single track or all) + broadcast hot-swap event over /ws/ui."""
    req = req or PreviewRenderReq()
    proj = _get_proj(sid)
    sdir = store.session_dir(sid)
    targets = [_get_track(proj, req.track)] if req.track else list(proj.tracks)
    updated: list[dict[str, Any]] = []

    for trk in targets:
        wav_path = render_single_dry_stem(proj, trk, sdir)
        peaks, dur = compute_waveform_peaks(wav_path, bins=req.bins)
        fname = stem_filename_for(trk)
        updated.append(
            {
                "track_id": trk.id,
                "track_name": trk.name,
                "url": f"/files/{sid}/stems/{fname}",
                "duration_sec": dur,
                "mtime": round(wav_path.stat().st_mtime, 3),
                "peaks": peaks,
            }
        )

    await ui_hub.broadcast(
        {
            "type": "stem_updated",
            "session_id": sid,
            "revision": req.revision,
            "tracks": updated,
            "actor": req.actor,
        }
    )
    return {"ok": True, "session_id": sid, "revision": req.revision, "tracks": updated}


class AiEditReq(BaseModel):
    prompt: str
    track: str | None = None
    bar_start: int | None = None
    bar_end: int | None = None
    actor: str = "studio_ai"


def _resolve_target_track(proj: Project, req: AiEditReq) -> Track | None:
    if req.track:
        found = proj.get_track(req.track)
        if found:
            return found
    low = req.prompt.lower()
    keywords = [
        (["人声", "vocal", "唱", "歌"], ["vocal", "hum", "voice", "lead"]),
        (["钢琴", "piano"], ["piano", "keys"]),
        (["古筝", "guzheng", "筝"], ["guzheng"]),
        (["笛", "dizi", "flute"], ["dizi", "flute"]),
        (["弦乐", "strings", "pad", "铺底"], ["strings", "pad"]),
        (["鼓", "drum", "节奏", "打击"], ["drum", "perc"]),
        (["低音", "bass", "贝斯"], ["bass"]),
    ]
    for prompt_words, name_words in keywords:
        if any(w in low for w in prompt_words):
            for trk in proj.tracks:
                tl = trk.name.lower()
                if any(nw in tl for nw in name_words):
                    return trk
    return proj.tracks[0] if proj.tracks else None


@app.post("/sessions/{sid}/ai-edit")
async def api_ai_edit(sid: str, req: AiEditReq) -> dict[str, Any]:
    """Contextual natural-language edit: instant local DSP/MIDI edit + L1 stem hot-swap, or queue for external AI CLI."""
    proj = _get_proj(sid)
    sdir = store.session_dir(sid)
    text = req.prompt.strip()
    low = text.lower()
    trk = _resolve_target_track(proj, req)
    if trk is None:
        raise HTTPException(status_code=400, detail="Project has no tracks")

    bar_s = req.bar_start
    bar_e = req.bar_end if req.bar_end is not None else bar_s
    beats_per_bar = float(proj.time_sig_num)
    start_b = (bar_s - 1) * beats_per_bar if bar_s is not None else 0.0
    end_b = bar_e * beats_per_bar if bar_e is not None else 1e9

    actions_done: list[str] = []
    needs_stem_rerender = False
    before_state = {"track": trk.name, "mixer": trk.mixer.model_dump(), "note_count": len(trk.notes)}

    # Check if we should save a snapshot before mutating
    will_mutate = any(
        k in low
        for k in (
            "轻", "小声", "弱", "quiet", "softer", "lower", "down",
            "响", "大声", "突出", "louder", "up", "boost",
            "混响", "空间", "温暖", "reverb", "warm", "space", "干", "dry",
            "少", "稀疏", "空一点", "sparse", "less", "thin",
            "静音", "mute", "独奏", "solo", "恢复", "unmute",
        )
    )

    if will_mutate:
        if any(k in low for k in ("静音", "mute")) and "取消" not in low and "unmute" not in low:
            trk.mixer.mute = True
            actions_done.append(f"静音 {trk.name}")
        if any(k in low for k in ("取消静音", "恢复", "unmute")):
            trk.mixer.mute = False
            trk.mixer.solo = False
            actions_done.append(f"恢复 {trk.name}")
        if any(k in low for k in ("独奏", "solo")) and "取消" not in low:
            trk.mixer.solo = True
            actions_done.append(f"独奏 {trk.name}")
        if any(k in low for k in ("轻", "小声", "弱", "quiet", "softer", "lower", "down")):
            trk.mixer.volume = round(max(0.08, trk.mixer.volume * 0.72), 2)
            actions_done.append(f"{trk.name} 音量 → {int(trk.mixer.volume * 100)}%")
        if any(k in low for k in ("响", "大声", "突出", "louder", "up", "boost")):
            trk.mixer.volume = round(min(1.5, trk.mixer.volume * 1.25), 2)
            actions_done.append(f"{trk.name} 音量 → {int(trk.mixer.volume * 100)}%")
        if any(k in low for k in ("温暖", "混响", "空间", "reverb", "warm", "space")) and not any(
            k in low for k in ("少", "干", "dry", "less space")
        ):
            trk.mixer.reverb = round(min(1.0, trk.mixer.reverb + 0.16), 2)
            actions_done.append(f"{trk.name} 空间感 → {int(trk.mixer.reverb * 100)}%")
        if any(k in low for k in ("干一点", "少一点空间", "少一点混响", "dry", "drier", "less reverb")):
            trk.mixer.reverb = round(max(0.0, trk.mixer.reverb - 0.16), 2)
            actions_done.append(f"{trk.name} 空间感 → {int(trk.mixer.reverb * 100)}%")
        if any(k in low for k in ("稀疏", "少一点", "太挤", "sparse", "less note", "thin")):
            in_range = [n for n in trk.notes if start_b <= n.start_beat < end_b]
            kept: list[NoteEvent] = []
            removed = 0
            idx = 0
            for n in trk.notes:
                if start_b <= n.start_beat < end_b:
                    # Keep strong beats / alternating notes cleanly
                    if idx % 2 == 0 or (n.start_beat % 2.0 == 0):
                        kept.append(n)
                    else:
                        removed += 1
                    idx += 1
                else:
                    kept.append(n)
            if removed > 0 and len(in_range) >= 2:
                trk.notes = kept
                needs_stem_rerender = True
                scope = f"第 {bar_s}–{bar_e} 小节" if bar_s is not None else "全曲"
                actions_done.append(f"{trk.name}（{scope}）精简 {removed} 个音符")

    if not actions_done:
        # Queue structured edit request for external AI CLI
        qpath = sdir / "ai_edits.jsonl"
        import time

        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "session_id": sid,
            "track": trk.name,
            "bar_start": bar_s,
            "bar_end": bar_e,
            "prompt": text,
            "status": "queued",
        }
        with qpath.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        store.log_action(sid, req.actor, "ai-edit-queued", entry)
        return {
            "ok": True,
            "status": "queued",
            "summary": f"已记录指令并排队（{trk.name}），可一键复制给外部 AI CLI 执行",
            "track_id": trk.id,
            "track_name": trk.name,
            "needs_stem_rerender": False,
        }

    # Save snapshot for instant Undo / A/B compare
    store.save(proj, push_history=True)
    summary = "；".join(actions_done)
    store.log_action(sid, req.actor, "ai-edit", {"prompt": text, "summary": summary, "before": before_state})

    updated_stem: dict[str, Any] | None = None
    if needs_stem_rerender:
        wav_path = render_single_dry_stem(proj, trk, sdir)
        peaks, dur = compute_waveform_peaks(wav_path, bins=120)
        fname = stem_filename_for(trk)
        updated_stem = {
            "track_id": trk.id,
            "track_name": trk.name,
            "url": f"/files/{sid}/stems/{fname}",
            "duration_sec": dur,
            "mtime": round(wav_path.stat().st_mtime, 3),
            "peaks": peaks,
        }
        await ui_hub.broadcast(
            {"type": "stem_updated", "session_id": sid, "tracks": [updated_stem], "actor": req.actor}
        )

    return {
        "ok": True,
        "status": "applied",
        "summary": summary,
        "track_id": trk.id,
        "track_name": trk.name,
        "mixer": trk.mixer.model_dump(),
        "needs_stem_rerender": needs_stem_rerender,
        "updated_stem": updated_stem,
        "can_undo": True,
    }


@app.post("/sessions/{sid}/export-midi")
def api_export_midi(sid: str) -> dict[str, Any]:
    proj = _get_proj(sid)
    out = store.session_dir(sid) / "project.mid"
    export_midi(proj, out)
    store.log_action(sid, "agent", "export-midi", {"path": str(out)})
    return {"midi_path": str(out), "url": f"/files/{sid}/project.mid"}


@app.post("/sessions/{sid}/render")
def api_render(sid: str, req: RenderReq | None = None) -> dict[str, Any]:
    req = req or RenderReq()
    proj = _get_proj(sid)
    sdir = store.session_dir(sid)
    if req.export_midi_file:
        export_midi(proj, sdir / "project.mid")
    result = render_project(proj, sdir, export_mp3=req.export_mp3)
    if req.export_midi_file:
        result["project_mid"] = "project.mid"
    if req.export_visuals:
        pr = sdir / "preview_pianoroll.png"
        sp = sdir / "preview_spectrum.png"
        render_pianoroll_png(proj, pr)
        render_spectrum_png(sdir / "master.wav", sp, title=f"{proj.title} — Spectrum")
        result["pianoroll_png"] = "preview_pianoroll.png"
        result["spectrum_png"] = "preview_spectrum.png"
    result["diagnostics"] = diagnose_project(proj)
    store.log_action(sid, req.actor, "render", {"duration_sec": result["duration_sec"], "warnings": result["warnings"]})
    return result


@app.get("/files/{sid}/{filename:path}")
def api_serve_file(sid: str, filename: str) -> FileResponse:
    sdir = store.session_dir(sid).resolve()
    target = (sdir / filename).resolve()
    if not str(target).startswith(str(sdir)) or not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(target))


WEB_DIST_DIR = WEB_DIR / "dist"
if (WEB_DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST_DIR / "assets")), name="assets")
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def serve_ui() -> FileResponse:
    dist_index = WEB_DIST_DIR / "index.html"
    if dist_index.exists():
        return FileResponse(str(dist_index))
    index = WEB_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="Web UI not built yet")
    return FileResponse(str(index))
