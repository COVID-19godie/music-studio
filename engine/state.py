"""Session workspace, undo/redo snapshots, and agent action logging (inspired by Brush)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.project import Project

ROOT_DIR = Path(__file__).resolve().parent.parent
SESSIONS_ROOT = ROOT_DIR / "sessions"
MAX_HISTORY = 40


def safe_session_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", raw.strip()).strip("._-")
    return cleaned or "untitled"


class SessionStore:
    def __init__(self, sessions_root: Path | None = None) -> None:
        self.root = (sessions_root or SESSIONS_ROOT).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def session_dir(self, session_id: str) -> Path:
        return self.root / safe_session_id(session_id)

    def project_path(self, session_id: str) -> Path:
        return self.session_dir(session_id) / "project.json"

    def history_dir(self, session_id: str) -> Path:
        d = self.session_dir(session_id) / ".history"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def redo_dir(self, session_id: str) -> Path:
        d = self.session_dir(session_id) / ".redo"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def log_path(self, session_id: str) -> Path:
        return self.session_dir(session_id) / "agent_log.jsonl"

    def list_sessions(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for p in sorted(self.root.iterdir()):
            if not p.is_dir() or p.name.startswith("."):
                continue
            pj = p / "project.json"
            if not pj.exists():
                continue
            try:
                data = json.loads(pj.read_text(encoding="utf-8"))
                out.append(
                    {
                        "id": data.get("id", p.name),
                        "title": data.get("title", p.name),
                        "style": data.get("style", ""),
                        "bpm": data.get("bpm", 120),
                        "tracks": len(data.get("tracks", [])),
                        "updated_at": data.get("updated_at", ""),
                    }
                )
            except Exception:
                continue
        return out

    def load(self, session_id: str) -> Project:
        pj = self.project_path(session_id)
        if not pj.exists():
            raise FileNotFoundError(f"Session '{session_id}' not found")
        return Project.model_validate_json(pj.read_text(encoding="utf-8"))

    def save(self, project: Project, push_history: bool = True) -> Path:
        sdir = self.session_dir(project.id)
        sdir.mkdir(parents=True, exist_ok=True)
        pj = sdir / "project.json"

        if push_history and pj.exists():
            hdir = self.history_dir(project.id)
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%f")
            snap = hdir / f"{ts}.json"
            snap.write_text(pj.read_text(encoding="utf-8"), encoding="utf-8")
            # Prune old snapshots
            snaps = sorted(hdir.glob("*.json"))
            for old in snaps[:-MAX_HISTORY]:
                old.unlink(missing_ok=True)
            # Clear redo stack on new mutation
            for r in self.redo_dir(project.id).glob("*.json"):
                r.unlink(missing_ok=True)

        project.touch()
        tmp = pj.with_suffix(".json.tmp")
        tmp.write_text(project.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(pj)
        return pj

    def undo(self, session_id: str) -> Project:
        hdir = self.history_dir(session_id)
        snaps = sorted(hdir.glob("*.json"))
        if not snaps:
            raise ValueError("Nothing to undo")
        pj = self.project_path(session_id)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%f")
        if pj.exists():
            (self.redo_dir(session_id) / f"{ts}.json").write_text(
                pj.read_text(encoding="utf-8"), encoding="utf-8"
            )
        prev = snaps[-1]
        data = prev.read_text(encoding="utf-8")
        prev.unlink(missing_ok=True)
        tmp = pj.with_suffix(".json.tmp")
        tmp.write_text(data, encoding="utf-8")
        tmp.replace(pj)
        return Project.model_validate_json(data)

    def redo(self, session_id: str) -> Project:
        rdir = self.redo_dir(session_id)
        snaps = sorted(rdir.glob("*.json"))
        if not snaps:
            raise ValueError("Nothing to redo")
        pj = self.project_path(session_id)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%f")
        if pj.exists():
            (self.history_dir(session_id) / f"{ts}.json").write_text(
                pj.read_text(encoding="utf-8"), encoding="utf-8"
            )
        nxt = snaps[-1]
        data = nxt.read_text(encoding="utf-8")
        nxt.unlink(missing_ok=True)
        tmp = pj.with_suffix(".json.tmp")
        tmp.write_text(data, encoding="utf-8")
        tmp.replace(pj)
        return Project.model_validate_json(data)

    def log_action(
        self,
        session_id: str,
        actor: str,
        action: str,
        payload: dict[str, Any] | None = None,
        ok: bool = True,
        note: str = "",
    ) -> None:
        sdir = self.session_dir(session_id)
        sdir.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "actor": actor,
            "action": action,
            "ok": ok,
            "note": note,
            "payload": payload or {},
        }
        with self.log_path(session_id).open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
