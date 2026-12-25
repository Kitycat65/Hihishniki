# AGENTS.md — AI Agent Instructions ("Open City" Project)

The **"Open City"** project (team **Hihishniki**) is a moderator cabinet for controlled edits to static websites using an AI agent (**Human-in-the-loop**: `Draft -> Confirm -> Staging -> Review -> Live / Rollback`).

## 1. Context Routing (Read Only What You Need)

Do not load the entire repository at once. Pick the row matching your task:

| Task Type | Must Read | Do NOT Read |
| --- | --- | --- |
| UI, CSS, themes, React components (`src/`) | [`src/AGENTS.md`](src/AGENTS.md) | `backend/app/services/git_sandbox.py`, `backend/agent/` |
| API, DB, GitSandbox, visual compiler (`backend/app/`) | [`backend/AGENTS.md`](backend/AGENTS.md), [`docs/agents/api-contracts.md`](docs/agents/api-contracts.md) | `src/styles/`, `src/features/projects/` |
| AI agent, prompts, models, retries, `forbidden()` (`backend/agent/`) | [`backend/agent/AGENTS.md`](backend/agent/AGENTS.md), [`docs/agents/decisions.md`](docs/agents/decisions.md) | `src/` |
| End-to-end architecture, new features, refactoring | [`docs/agents/architecture.md`](docs/agents/architecture.md), [`docs/agents/decisions.md`](docs/agents/decisions.md) | `qa/windows/` |
| Testing, CI, startup, Orange Pi deployment | [`docs/agents/testing.md`](docs/agents/testing.md), [`README.md`](README.md), [`docs/TEAM_START.md`](docs/TEAM_START.md) | `backend/site_seed/` |

Local project skills for repeatable workflows live in `.agents/skills/`: `commit-and-push`, `verify-suite`, `triage-discord-task`, `sync-docs-and-smoke`, `visual-editor-change`, `theme-and-ui-check`, `merge-team-branch`, `review-pr`, `add-endpoint`, `deploy-opi`. Auto-loaded glob rules live in `.agents/rules/`.

## 2. Repository Map

```text
├── AGENTS.md / CLAUDE.md / README.md
├── START.bat / DEPLOY_OPI.bat / start.sh / run.py / deploy_opi.py
├── .agents/
│   ├── rules/          # Glob rules (backend-invariants, frontend-guidelines, docs-and-git)
│   └── skills/         # Project skills (commit-and-push, verify-suite, triage-discord-task, sync-docs-and-smoke, visual-editor-change, theme-and-ui-check, merge-team-branch, review-pr, add-endpoint, deploy-opi)
├── docs/
│   ├── TEAM_START.md, TEAM_MVP.md, VISUAL_PICKER.md, CASE_AUDIT.md
│   └── agents/         # architecture.md, api-contracts.md, decisions.md, testing.md
├── src/                # React 19 + TypeScript + Vite (Feature-First)
│   ├── styles/         # theme.css (dark orange + light teal), index.css, app.css, integration.css
│   ├── shared/         # api.ts, previewViewport.ts, blockText.ts, toolHints.ts, hooks/
│   └── features/       # editor/, review/, tasks/, projects/, conversation/
├── backend/            # FastAPI + SQLAlchemy (SQLite) + GitSandbox
│   ├── start_mvp.py, start_gemini.py
│   ├── app/            # moderator.py, routers/, services/, preview_scripts/
│   ├── agent/          # editors.py, cards.py, dialogue.py, blocks.py, questions.py, tests/
│   ├── site_seed/      # Training static website ("Open City")
│   └── tests/          # Integration and unit tests (unittest)
└── qa/                 # End-to-end scenarios, smoke.cjs, browser checks
```

## 3. Core Git & Repository Rules

1. **Always branch from fresh `main`.** Use short-lived feature branches and Pull Requests; delete branches after merging.
2. **No secrets or generated clutter in Git:** never commit `.env`, `.deploy.env`, API keys (`LLM_API_KEY`, `GEMINI_API_KEY`), private `#<token>` URLs, `*.db/*.sqlite`, `dist/`, `node_modules/`, `.venv/`, `.vs/`, or `.worktrees/`.
3. **Never break entrypoints:** `START.bat`, `DEPLOY_OPI.bat`, `start.sh`, `run.py`, `deploy_opi.py`, `backend/start_mvp.py`, and `backend/start_gemini.py` are used by the team, CI, QA scripts, and Orange Pi `systemd` services.
4. **Keep docs synchronized:** when changing architecture, API contracts, DB schema, or invariants, update the corresponding `AGENTS.md` and `docs/agents/` in the same PR.

## 4. Mandatory Verification Before Finishing

- **Frontend:** `npm run lint` (0 errors) and `npm run build` (`tsc -b && vite build`, exit code 0).
- **Backend:** from `backend/`:
  - `python -m unittest discover -s tests -p "test_*.py"`
  - `python -m unittest discover -s agent/tests -p "test_*.py"`
- **QA unit tests & preview scripts:**
  - `node --test qa/attempt-comparison/compare.test.mjs`
  - `node --test qa/customer-report/logic.mjs`
  - `node --check backend/app/preview_scripts/picker.js` (and `compare.js`, `measure.js`)
- **Launcher:** `python run.py --check`
