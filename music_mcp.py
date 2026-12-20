#!/usr/bin/env python3
"""FastMCP server exposing Music Studio tools over stdio (reuses the same HTTP daemon as CLI)."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from music_cli import ensure_daemon, http_json

mcp = MCPServer("music-studio")


@mcp.tool()
def music_health() -> dict[str, Any]:
    """Check Music Studio daemon status, FluidSynth, SoundFont, and available style presets."""
    ensure_daemon()
    return http_json("GET", "/health")


@mcp.tool()
def music_list_styles() -> dict[str, Any]:
    """List built-in musical style presets (Chinese traditional, classical, pop piano, lo-fi, 8-bit, ambient)."""
    ensure_daemon()
    return http_json("GET", "/styles")


@mcp.tool()
def music_list_voicebanks() -> dict[str, Any]:
    """List pluggable DiffSinger ONNX voicebanks, vocal FX presets, and external vocal backend slots."""
    ensure_daemon()
    return http_json("GET", "/voicebanks")


@mcp.tool()
def music_init(
    session_id: str,
    style: str = "pop_piano",
    title: str | None = None,
    bpm: float | None = None,
    key: str | None = None,
    scale: str | None = None,
) -> dict[str, Any]:
    """Create a new music studio session initialized with a style preset."""
    ensure_daemon()
    return http_json(
        "POST",
        "/sessions/init",
        {"session_id": session_id, "style": style, "title": title, "bpm": bpm, "key": key, "scale": scale, "actor": "mcp"},
    )


@mcp.tool()
def music_import_midi(session_id: str, midi_path: str, title: str | None = None) -> dict[str, Any]:
    """Import an existing .mid file (e.g. edited in GarageBand) into a session."""
    ensure_daemon()
    return http_json(
        "POST",
        "/sessions/import-midi",
        {"session_id": session_id, "midi_path": midi_path, "title": title, "actor": "mcp"},
    )


@mcp.tool()
def music_status(session_id: str) -> dict[str, Any]:
    """Get full project state, output files, and diagnostics for a session."""
    ensure_daemon()
    return http_json("GET", f"/sessions/{session_id}")


@mcp.tool()
def music_add_track(
    session_id: str,
    name: str,
    track_type: str = "midi",
    program: int = 0,
    volume: float = 0.82,
    pan: float = 0.0,
    reverb: float = 0.22,
    waveform: str | None = None,
) -> dict[str, Any]:
    """Add a track (midi, drums, chip, or vocal_dsp) to a session."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/tracks",
        {"name": name, "type": track_type, "program": program, "volume": volume, "pan": pan, "reverb": reverb, "waveform": waveform, "actor": "mcp"},
    )


@mcp.tool()
def music_add_chords(
    session_id: str,
    track: str,
    chords: list[str],
    start_beat: float = 0.0,
    beats_per_chord: float = 4.0,
    octave: int = 3,
    pattern: str = "broken",
    velocity: int = 80,
) -> dict[str, Any]:
    """Write a chord progression (e.g. ['C','G','Am','F']) using block, arp_up, arp_updown, broken, or waltz patterns."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/chords",
        {"track": track, "chords": chords, "start_beat": start_beat, "beats_per_chord": beats_per_chord, "octave": octave, "pattern": pattern, "velocity": velocity, "actor": "mcp"},
    )


@mcp.tool()
def music_add_drums(
    session_id: str,
    track: str,
    pattern: str = "pop_basic",
    bars: int = 4,
    start_beat: float = 0.0,
    velocity: int = 92,
) -> dict[str, Any]:
    """Write drum bars using patterns: pop_basic, lofi_swing, chinese_perc, chiptune, ambient_pulse."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/drums",
        {"track": track, "pattern": pattern, "bars": bars, "start_beat": start_beat, "velocity": velocity, "actor": "mcp"},
    )


@mcp.tool()
def music_add_melody(
    session_id: str,
    track: str,
    items: list[dict[str, Any] | str],
    start_beat: float = 0.0,
    default_octave: int = 4,
) -> dict[str, Any]:
    """Write melody notes (supports 'vowel' field like 'a'/'e'/'i'/'o'/'u'/'m'/'la' on vocal_dsp tracks)."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/melody",
        {"track": track, "items": items, "start_beat": start_beat, "default_octave": default_octave, "actor": "mcp"},
    )


@mcp.tool()
def music_set_mixer(
    session_id: str,
    track: str,
    volume: float | None = None,
    pan: float | None = None,
    mute: bool | None = None,
    solo: bool | None = None,
    reverb: float | None = None,
) -> dict[str, Any]:
    """Update mixer settings for a track."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/mixer",
        {"track": track, "volume": volume, "pan": pan, "mute": mute, "solo": solo, "reverb": reverb, "actor": "mcp"},
    )


@mcp.tool()
def music_set_vocal_params(
    session_id: str,
    track: str,
    mode: str | None = None,
    default_vowel: str | None = None,
    vibrato_rate_hz: float | None = None,
    vibrato_depth_cents: float | None = None,
    breathiness: float | None = None,
    formant_shift: float | None = None,
    portamento_sec: float | None = None,
    reference_wav: str | None = None,
) -> dict[str, Any]:
    """Tune pure-DSP vocal parameters (formant / world vocoder, zero neural networks)."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/vocal",
        {
            "track": track,
            "mode": mode,
            "default_vowel": default_vowel,
            "vibrato_rate_hz": vibrato_rate_hz,
            "vibrato_depth_cents": vibrato_depth_cents,
            "breathiness": breathiness,
            "formant_shift": formant_shift,
            "portamento_sec": portamento_sec,
            "reference_wav": reference_wav,
            "actor": "mcp",
        },
    )


@mcp.tool()
def music_transpose(session_id: str, semitones: int, track: str | None = None) -> dict[str, Any]:
    """Transpose one track or all non-drum tracks by N semitones."""
    ensure_daemon()
    return http_json("POST", f"/sessions/{session_id}/transpose", {"semitones": semitones, "track": track, "actor": "mcp"})


@mcp.tool()
def music_undo(session_id: str) -> dict[str, Any]:
    """Undo the last edit in a session."""
    ensure_daemon()
    return http_json("POST", f"/sessions/{session_id}/undo")


@mcp.tool()
def music_check(session_id: str) -> dict[str, Any]:
    """Run music quality diagnostics (scale, range, duplicate triggers)."""
    ensure_daemon()
    return http_json("GET", f"/sessions/{session_id}/check")


@mcp.tool()
def music_get_ir(session_id: str) -> dict[str, Any]:
    """Extract compact semantic MusicIR (roles, active bars, chords, EQ slots, clash warnings) for LLM editing."""
    ensure_daemon()
    return http_json("GET", f"/sessions/{session_id}/ir")


@mcp.tool()
def music_ui_control(action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Control the open Music Studio Web UI in real time (switch_session, show_tab, play, pause, seek, set_voicebank, set_fx_preset, highlight_track, toast, refresh)."""
    ensure_daemon()
    return http_json("POST", "/ai/ui-command", {"action": action, "payload": payload or {}, "actor": "mcp"})


@mcp.tool()
def music_ui_state() -> dict[str, Any]:
    """Inspect the live Music Studio Web UI state (connected tabs, active session/tab, playback position, voicebank, FX)."""
    ensure_daemon()
    return http_json("GET", "/ai/ui-state")


@mcp.tool()
def music_render(session_id: str, export_mp3: bool = True, export_visuals: bool = True) -> dict[str, Any]:
    """Render stems, master WAV/MP3, GarageBand-compatible project.mid, and piano-roll/spectrum PNG previews."""
    ensure_daemon()
    return http_json(
        "POST",
        f"/sessions/{session_id}/render",
        {"export_mp3": export_mp3, "export_visuals": export_visuals, "actor": "mcp"},
    )


if __name__ == "__main__":
    mcp.run()
