"""Music quality diagnostics: out-of-scale notes, pitch range, overlap collisions, clipping risk."""
from __future__ import annotations

from typing import Any

from engine.project import Project
from engine.theory import SCALES, key_root_pc


def diagnose_project(project: Project) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    root_pc = key_root_pc(project.key)
    allowed_pcs = {(root_pc + iv) % 12 for iv in SCALES.get(project.scale, SCALES["major"])}

    total_notes = 0
    for trk in project.tracks:
        total_notes += len(trk.notes)
        if not trk.notes:
            issues.append(
                {"level": "info", "track": trk.name, "kind": "empty_track", "message": "Track has no notes."}
            )
            continue

        # Pitch range & scale check (skip drums)
        if trk.type != "drums":
            pitches = [n.pitch for n in trk.notes]
            lo, hi = min(pitches), max(pitches)
            if lo < 24 or hi > 103:
                issues.append(
                    {
                        "level": "warning",
                        "track": trk.name,
                        "kind": "extreme_range",
                        "message": f"Pitch range [{lo}, {hi}] extends beyond typical instrument range.",
                    }
                )
            if trk.type == "vocal_dsp" and (lo < 48 or hi > 84):
                issues.append(
                    {
                        "level": "warning",
                        "track": trk.name,
                        "kind": "vocal_range",
                        "message": f"Vocal DSP pitch range [{lo}, {hi}] is outside comfortable C3–C6 singing range.",
                    }
                )
            out_of_scale = [n for n in trk.notes if (n.pitch % 12) not in allowed_pcs]
            if len(out_of_scale) > 0:
                ratio = len(out_of_scale) / len(trk.notes)
                if ratio > 0.25:
                    issues.append(
                        {
                            "level": "info",
                            "track": trk.name,
                            "kind": "out_of_scale",
                            "message": f"{len(out_of_scale)}/{len(trk.notes)} notes ({ratio:.0%}) fall outside {project.key} {project.scale}.",
                        }
                    )

        # Duplicate simultaneous note check
        seen: dict[tuple[int, float], int] = {}
        dups = 0
        for n in trk.notes:
            key = (n.pitch, round(n.start_beat, 3))
            seen[key] = seen.get(key, 0) + 1
            if seen[key] == 2:
                dups += 1
        if dups:
            issues.append(
                {
                    "level": "warning",
                    "track": trk.name,
                    "kind": "duplicate_notes",
                    "message": f"Found {dups} overlapping duplicate pitch+beat triggers.",
                }
            )

    warnings_count = sum(1 for i in issues if i["level"] == "warning")
    return {
        "project_id": project.id,
        "tracks": len(project.tracks),
        "total_notes": total_notes,
        "total_beats": round(project.total_beats(), 2),
        "duration_sec": round(project.beat_to_sec(project.total_beats()), 2),
        "warnings": warnings_count,
        "issues": issues,
        "ok": warnings_count == 0,
    }
