# AGENTS.md

Always read `PROJECT_MEMORY.md` and `PLAN.md` before making architecture or workflow decisions.
- Use Git branches for audio/arrangement experiments and provide side-by-side loudness-matched A/B renders before merging to `main`.
- Keep changes modular under `engine/`, run `uv run python -m pytest -q` after core edits, and update `PLAN.md` when milestones change.
