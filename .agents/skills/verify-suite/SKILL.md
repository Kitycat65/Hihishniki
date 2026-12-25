---
name: verify-suite
description: Targeted and full verification suite (lint, build, QA unit tests, preview_scripts syntax, backend/agent unittest, run.py --check) before commit or PR.
---

# Verify Suite

Run only the affected scopes (or the full matrix before release / merge to `main`):

1. **Frontend (`src/**`, `index.html`, `package.json`):**
   - `npm run lint` (0 errors)
   - `npm run build` (`tsc -b && vite build`, exit code 0)
   - `node --test qa/attempt-comparison/compare.test.mjs`
   - `node --test qa/customer-report/logic.mjs`
2. **Preview scripts (`backend/app/preview_scripts/*.js`):**
   - `node --check backend/app/preview_scripts/picker.js`
   - `node --check backend/app/preview_scripts/compare.js`
   - `node --check backend/app/preview_scripts/measure.js`
3. **Backend (`backend/app/**`, `backend/start_*.py`):**
   - From `backend/`: `python -m unittest discover -s tests -p "test_*.py"` (targeted test during iteration, full run before PR).
4. **AI agent (`backend/agent/**`):**
   - From `backend/`: `python -m unittest discover -s agent/tests -p "test_*.py"` (`test_symlink` auto-skips on Windows without Developer Mode).
5. **Launchers & infra (`run.py`, `START.bat`, `start.sh`):**
   - `python run.py --check`
6. **Rule:** never claim success without fresh command output after the final edit.
