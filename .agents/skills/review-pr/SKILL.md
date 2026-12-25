---
name: review-pr
description: Pull Request review checklist for the Open City repository (themes, security, invariants, tests, CI).
---

# Review PR ("Open City")

Execute checks strictly in order:

1. **Git & diff hygiene:**
   - No merge conflicts with `origin/main` (`git merge-tree --write-tree origin/main <branch>`).
   - No secrets (`.env`, `.deploy.env`, `#<token>`), IDE clutter (`.vs/`), `dist/`, `node_modules/`, or `*.db`.
2. **Frontend (if `src/` changed):**
   - No hardcoded colors outside `src/styles/theme.css` (verify compatibility with both dark orange and light teal themes).
   - All animations respect `prefers-reduced-motion`, and `<dialog>` keeps proper `z-index` for Safari/Firefox.
   - No synchronous `setState` calls inside `useEffect`.
   - Verify `qa/` imports if any module paths changed.
3. **Backend (if `backend/` changed):**
   - Preserve `guard` (`Host`/`Origin`/`x-mvp`), `forbidden()` (T7), `ArchivedChat`, `catalog.js`, `copies` + `approved_targets` for `content` and `style`, image-only restrictions on `DELETE /api/projects/{project_key}/assets`, and `visual_edits` protection in `/dialogue`, `/questions`, and `/clarify`.
   - LLM retries are never duplicated inside `Editor.generate()`.
   - Scripts in `backend/app/preview_scripts/` do not break `@keyframes` and properly reset/update temporary layers and attributes on re-render.
4. **Fresh verification (before giving a verdict):**
   - `npm run lint && npm run build`
   - `node --test qa/attempt-comparison/compare.test.mjs && node --test qa/customer-report/logic.mjs`
   - `node --check backend/app/preview_scripts/picker.js` (and `compare.js`, `measure.js`)
   - `python run.py --check`
   - `cd backend && python -m unittest discover -s tests -p "test_*.py" && python -m unittest discover -s agent/tests -p "test_*.py"`
5. **Report:** list `Strengths` first, then issues ordered by severity (`Critical` / `Important` / `Minor` with `file:line`), ending with a clear verdict (`Ready` / `With fixes` / `No`).
