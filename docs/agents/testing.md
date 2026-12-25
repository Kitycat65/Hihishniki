# Testing & Verification Guide

Before any PR or Orange Pi deployment, verify every layer touched by your changes.

## 1. Frontend (ESLint + TypeScript + Vite)

From the repository root:
```sh
npm run lint
npm run build
```
Both commands must exit with code `0` (0 ESLint errors and warnings).

## 2. Backend Unit & Integration Tests (`unittest`)

From `backend/`:
```sh
# Main suite (API, GitSandbox, visual editor, strict mode & dynamic questions, T3 form, T7/off_topic, live-model switching, rollbacks, security)
python -m unittest discover -s tests -p "test_*.py" -v

# AI agent suite (card validation, JSON transport, demo scenarios)
python -m unittest discover -s agent/tests -p "test_*.py" -v
```

> On Windows without Developer Mode, `agent/tests/test_agent.py::test_symlink` auto-skips (`skipTest` on `WinError 1314`). In GitHub Actions CI (Ubuntu), 100% of tests pass.

## 3. Fast QA Unit Tests & Preview Script Syntax (Node.js)

From the repository root:
```sh
node --test qa/attempt-comparison/compare.test.mjs
node --test qa/customer-report/logic.mjs
node --check backend/app/preview_scripts/picker.js
node --check backend/app/preview_scripts/compare.js
node --check backend/app/preview_scripts/measure.js
```

## 4. Launcher & Environment Check

```sh
python run.py --check
```

## 5. E2E Smoke Test (Playwright, optional)

```sh
node qa/smoke.cjs --edge
```

## 6. GitHub Actions CI (`.github/workflows/ci.yml`)

Runs automatically on every `push` and `pull_request` to `main`:
1. `frontend`: `npm ci` -> `npm run lint` -> `npm run build` -> `node --test qa/attempt-comparison/compare.test.mjs` -> `node --test qa/customer-report/logic.mjs` -> `node --check backend/app/preview_scripts/{picker,compare,measure}.js`
2. `backend`: build `dist/` -> `pip install -r backend/requirements.txt` -> `python run.py --check` -> `unittest discover -s tests` -> `unittest discover -s agent/tests`
