# AGENTS.md — External Experience Knowledge Base (`knowledge/`)

This folder is the persistent **DO / DON'T experience library** attached to Music Studio for AI agents.

## How to Use
- **Before changing orchestration, expression, mixing, vocals, or UI**: scan [`good_patterns.json`](good_patterns.json) and [`anti_patterns.json`](anti_patterns.json).
- **After any ear-verified win or newly caught mistake**: append a concise structured entry (`id`, `category`, `title`/`symptom`, `rule`/`root_cause`, `fix`, `evidence`) to the matching file and commit it alongside the code change.
- **Keep entries factual and grounded**: cite the actual song/version/commit where it was verified. Never delete historical anti-patterns; refine their `fix` if superseded.
