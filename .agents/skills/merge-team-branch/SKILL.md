---
name: merge-team-branch
description: Safe review and merge of teammate branches (e.g. frontend_2 or backend/*) into main with theme, UI-duplication, test, and branch-hygiene checks.
---

# Merge Team Branch

1. **Sync & inspect:** run `git fetch --all --prune`, then review `git log --oneline origin/main..origin/<branch>` and `git diff --stat origin/main...origin/<branch>`.
2. **Pre-merge checklist:**
   - Did the branch accidentally overwrite recent fixes in `src/App.tsx`, `TaskBoard.tsx`, `VisualPicker.tsx`, or `moderator.py`?
   - Are there any hardcoded orange/dark hex colors in CSS that break the light teal theme?
   - Are there any duplicate buttons between the top bar and `SiteActionsMenu`?
   - Are `.env`, `*.db`, `.vs/`, or `dist/` accidentally tracked?
3. **Merge & verify:**
   - Merge onto up-to-date `main` and run `verify-suite` (`npm run lint`, `npm run build`, QA tests, `backend/tests`).
   - If UI buttons or navigation changed, check `qa/smoke.cjs` and `src/AGENTS.md` (via `sync-docs-and-smoke`).
4. **Post-merge cleanup:**
   - Delete the local merged branch (`git branch -d <branch>`) and one-off remote feature branches (`git push origin --delete <branch>`). Only delete persistent teammate branches (such as `frontend_2`) with explicit approval.
