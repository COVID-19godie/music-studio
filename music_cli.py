#!/usr/bin/env python3
"""Thin CLI client for Music Studio daemon (inspired by Brush's brush_cli.py)."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
HOST = os.environ.get("MUSIC_DAEMON_HOST", "127.0.0.1")
PORT = int(os.environ.get("MUSIC_DAEMON_PORT", "18924"))
BASE_URL = f"http://{HOST}:{PORT}"
SESSIONS_DIR = Path(os.environ.get("MUSIC_SESSIONS_DIR", str(ROOT_DIR / "sessions"))).resolve()
DAEMON_LOG = SESSIONS_DIR / ".daemon.log"


def http_json(method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 120.0) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code}: {detail}") from exc


def ensure_daemon() -> None:
    try:
        http_json("GET", "/health", timeout=2.0)
        return
    except Exception:
        pass
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    uv_py = ROOT_DIR / ".venv" / "bin" / "python"
    py = str(uv_py) if uv_py.exists() else sys.executable
    with DAEMON_LOG.open("a", encoding="utf-8") as log_f:
        subprocess.Popen(
            [py, "-m", "uvicorn", "engine.daemon:app", "--host", HOST, "--port", str(PORT)],
            cwd=str(ROOT_DIR),
            stdout=log_f,
            stderr=log_f,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    for _ in range(30):
        time.sleep(0.25)
        try:
            http_json("GET", "/health", timeout=1.5)
            return
        except Exception:
            continue
    raise SystemExit(f"Failed to start Music Studio daemon. Check {DAEMON_LOG}")


def _print(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(prog="music-studio", description="AI-ready MIDI + pure-DSP Music Studio CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health")
    sub.add_parser("styles")
    sub.add_parser("voicebanks")
    sub.add_parser("list")

    p_init = sub.add_parser("init")
    p_init.add_argument("session")
    p_init.add_argument("--title")
    p_init.add_argument("--style", default="pop_piano")
    p_init.add_argument("--bpm", type=float)
    p_init.add_argument("--key")
    p_init.add_argument("--scale")

    p_imp = sub.add_parser("import-midi")
    p_imp.add_argument("session")
    p_imp.add_argument("midi_path")
    p_imp.add_argument("--title")

    p_stat = sub.add_parser("status")
    p_stat.add_argument("session")

    p_trk = sub.add_parser("add-track")
    p_trk.add_argument("session")
    p_trk.add_argument("name")
    p_trk.add_argument("--type", default="midi", choices=["midi", "drums", "chip", "vocal_dsp"])
    p_trk.add_argument("--program", type=int, default=0)
    p_trk.add_argument("--volume", type=float, default=0.82)
    p_trk.add_argument("--pan", type=float, default=0.0)
    p_trk.add_argument("--reverb", type=float, default=0.22)
    p_trk.add_argument("--waveform")

    p_ch = sub.add_parser("add-chords")
    p_ch.add_argument("session")
    p_ch.add_argument("track")
    p_ch.add_argument("chords", nargs="+")
    p_ch.add_argument("--start", type=float, default=0.0)
    p_ch.add_argument("--beats-per-chord", type=float, default=4.0)
    p_ch.add_argument("--octave", type=int, default=3)
    p_ch.add_argument("--pattern", default="broken")
    p_ch.add_argument("--velocity", type=int, default=80)

    p_dr = sub.add_parser("add-drums")
    p_dr.add_argument("session")
    p_dr.add_argument("track")
    p_dr.add_argument("--pattern", default="pop_basic")
    p_dr.add_argument("--bars", type=int, default=4)
    p_dr.add_argument("--start", type=float, default=0.0)
    p_dr.add_argument("--velocity", type=int, default=92)

    p_mel = sub.add_parser("add-melody")
    p_mel.add_argument("session")
    p_mel.add_argument("track")
    p_mel.add_argument("json_items", help='JSON array e.g. \'[{"pitch":"C5","dur":1,"vowel":"a"}]\'')
    p_mel.add_argument("--start", type=float, default=0.0)
    p_mel.add_argument("--octave", type=int, default=4)

    p_mix = sub.add_parser("mixer")
    p_mix.add_argument("session")
    p_mix.add_argument("track")
    p_mix.add_argument("--volume", type=float)
    p_mix.add_argument("--pan", type=float)
    p_mix.add_argument("--reverb", type=float)
    p_mix.add_argument("--mute", action="store_true", default=None)
    p_mix.add_argument("--unmute", action="store_true")
    p_mix.add_argument("--solo", action="store_true", default=None)
    p_mix.add_argument("--unsolo", action="store_true")

    p_tr = sub.add_parser("transpose")
    p_tr.add_argument("session")
    p_tr.add_argument("semitones", type=int)
    p_tr.add_argument("--track")

    p_undo = sub.add_parser("undo")
    p_undo.add_argument("session")
    p_redo = sub.add_parser("redo")
    p_redo.add_argument("session")

    p_chk = sub.add_parser("check")
    p_chk.add_argument("session")

    p_ir = sub.add_parser("ir")
    p_ir.add_argument("session")

    p_ui = sub.add_parser("ui-cmd")
    p_ui.add_argument("action", help="switch_session|show_tab|play|pause|seek|set_voicebank|set_fx_preset|highlight_track|toast|refresh")
    p_ui.add_argument("--payload", default="{}")

    sub.add_parser("ui-state")

    p_exp = sub.add_parser("export-midi")
    p_exp.add_argument("session")

    p_ren = sub.add_parser("render")
    p_ren.add_argument("session")
    p_ren.add_argument("--no-mp3", action="store_true")
    p_ren.add_argument("--no-visuals", action="store_true")

    args = parser.parse_args()
    ensure_daemon()

    if args.cmd == "health":
        _print(http_json("GET", "/health"))
    elif args.cmd == "styles":
        _print(http_json("GET", "/styles"))
    elif args.cmd == "voicebanks":
        _print(http_json("GET", "/voicebanks"))
    elif args.cmd == "list":
        _print(http_json("GET", "/sessions"))
    elif args.cmd == "init":
        _print(http_json("POST", "/sessions/init", {"session_id": args.session, "title": args.title, "style": args.style, "bpm": args.bpm, "key": args.key, "scale": args.scale, "actor": "cli"}))
    elif args.cmd == "import-midi":
        _print(http_json("POST", "/sessions/import-midi", {"session_id": args.session, "midi_path": args.midi_path, "title": args.title, "actor": "cli"}))
    elif args.cmd == "status":
        _print(http_json("GET", f"/sessions/{args.session}"))
    elif args.cmd == "add-track":
        _print(http_json("POST", f"/sessions/{args.session}/tracks", {"name": args.name, "type": args.type, "program": args.program, "volume": args.volume, "pan": args.pan, "reverb": args.reverb, "waveform": args.waveform, "actor": "cli"}))
    elif args.cmd == "add-chords":
        _print(http_json("POST", f"/sessions/{args.session}/chords", {"track": args.track, "chords": args.chords, "start_beat": args.start, "beats_per_chord": args.beats_per_chord, "octave": args.octave, "pattern": args.pattern, "velocity": args.velocity, "actor": "cli"}))
    elif args.cmd == "add-drums":
        _print(http_json("POST", f"/sessions/{args.session}/drums", {"track": args.track, "pattern": args.pattern, "bars": args.bars, "start_beat": args.start, "velocity": args.velocity, "actor": "cli"}))
    elif args.cmd == "add-melody":
        items = json.loads(args.json_items)
        _print(http_json("POST", f"/sessions/{args.session}/melody", {"track": args.track, "items": items, "start_beat": args.start, "default_octave": args.octave, "actor": "cli"}))
    elif args.cmd == "mixer":
        body: dict[str, Any] = {"track": args.track, "actor": "cli"}
        if args.volume is not None:
            body["volume"] = args.volume
        if args.pan is not None:
            body["pan"] = args.pan
        if args.reverb is not None:
            body["reverb"] = args.reverb
        if args.mute:
            body["mute"] = True
        if args.unmute:
            body["mute"] = False
        if args.solo:
            body["solo"] = True
        if args.unsolo:
            body["solo"] = False
        _print(http_json("POST", f"/sessions/{args.session}/mixer", body))
    elif args.cmd == "transpose":
        _print(http_json("POST", f"/sessions/{args.session}/transpose", {"semitones": args.semitones, "track": args.track, "actor": "cli"}))
    elif args.cmd == "undo":
        _print(http_json("POST", f"/sessions/{args.session}/undo"))
    elif args.cmd == "redo":
        _print(http_json("POST", f"/sessions/{args.session}/redo"))
    elif args.cmd == "check":
        _print(http_json("GET", f"/sessions/{args.session}/check"))
    elif args.cmd == "ir":
        _print(http_json("GET", f"/sessions/{args.session}/ir"))
    elif args.cmd == "ui-cmd":
        _print(http_json("POST", "/ai/ui-command", {"action": args.action, "payload": json.loads(args.payload), "actor": "cli"}))
    elif args.cmd == "ui-state":
        _print(http_json("GET", "/ai/ui-state"))
    elif args.cmd == "export-midi":
        _print(http_json("POST", f"/sessions/{args.session}/export-midi"))
    elif args.cmd == "render":
        _print(http_json("POST", f"/sessions/{args.session}/render", {"export_mp3": not args.no_mp3, "export_visuals": not args.no_visuals, "actor": "cli"}))


if __name__ == "__main__":
    main()
