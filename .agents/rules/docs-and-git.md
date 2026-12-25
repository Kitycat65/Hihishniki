---
trigger: glob
globs: "**/AGENTS.md, CLAUDE.md, README.md, docs/**/*.md, .agents/**, .github/workflows/*.yml"
description: Documentation synchronization, Git hygiene, and repository structure rules
---

When editing documentation, rules, or CI:

- Always keep `AGENTS.md`, local `*/AGENTS.md`, and `docs/agents/` synchronized with actual file paths and API contracts.
- Keep root `AGENTS.md` as a concise context router — do not duplicate detailed backend/frontend rules there.
- Never commit real API keys, SSH passwords, `.env` / `.deploy.env` files, or private `#<access_token>` URLs into docs or Git.
- Never commit IDE clutter (`.vs/`, `.idea/`) or build/runtime directories (`.worktrees/`, `dist/`, `backend/.venv/`).
