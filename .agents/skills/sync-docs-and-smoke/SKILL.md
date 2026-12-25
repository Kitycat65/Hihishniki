---
name: sync-docs-and-smoke
description: Synchronize AI declarations (AGENTS.md, docs/agents/*) and qa/smoke.cjs E2E selectors after adding features or changing UI/API.
---

# Sync Docs & Smoke

Run in the same PR whenever UI buttons, API routes, invariants, or folder structure change:

1. **Inspect `git diff --name-only origin/main...HEAD`** and apply the matching updates:
   - Routes or schemas changed in `backend/app/moderator.py` or `preview_scripts/*.js` -> update `docs/agents/api-contracts.md` and `backend/AGENTS.md`.
   - Invariants changed in `forbidden()`, `visual_edits`, `GitSandbox`, or LLM retries -> update `backend/AGENTS.md`, `.agents/rules/backend-invariants.md`, and `docs/agents/decisions.md`.
   - UI component added/moved or button labels/navigation changed in `src/App.tsx` / `TaskBoard.tsx` / `VisualPicker.tsx` -> update `src/AGENTS.md` and check selectors in `qa/smoke.cjs`.
   - New test file or verification script added -> update `AGENTS.md` (Section 4), `docs/agents/testing.md`, and `.github/workflows/ci.yml`.
   - New environment variables added -> update `backend/.env.example`.
2. **Keep `AGENTS.md` concise:** record only facts and invariants (1–2 lines per rule); put details in `docs/agents/`.
3. **Verify:** confirm updated docs have zero broken relative links and no stale legacy paths (`src/VisualPicker.tsx`, `backend/app/picker.js`, `smoke.cjs`).
