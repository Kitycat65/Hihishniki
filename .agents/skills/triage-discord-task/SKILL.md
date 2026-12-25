---
name: triage-discord-task
description: Token-efficient workflow for executing Discord task cards formatted as [T-XX | FRONT/BACK/FULLSTACK | KIND | P?]: minimal context, targeted fix, verification, and commit.
---

# Triage Discord Task

When the user provides a card formatted as `[T-XX | TEAM | KIND | P?] <paths>`:

1. **Minimal reading (save tokens):**
   - Follow the routing table in root `AGENTS.md`: read only the paths listed on the card and the relevant local `AGENTS.md` (`src/AGENTS.md` for `FRONT`, `backend/AGENTS.md` for `BACK`, both for `FULLSTACK`). Do not scan the whole repository.
2. **`Done:` is the primary contract:**
   - Implement exactly what `Task` and `Done:` specify. Avoid unrelated refactoring in neighboring modules.
3. **Verify by task scope:**
   - `FRONT` -> `npm run lint`, `npm run build` (plus dual-theme check via `theme-and-ui-check`).
   - `BACK` -> add/update a test in `backend/tests/` and run the targeted test + `tests.test_mvp`.
   - `FULLSTACK` -> both scopes + `node --check` if any `preview_scripts/*.js` changed.
4. **Wrap up:**
   - Report concisely against `Done:` with clickable file links, and offer (or run if requested) `commit-and-push` with `(T-XX)` in the commit subject.
