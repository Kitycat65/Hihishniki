# AGENTS.md — Инструкции для ИИ-агентов (проект «Открытый город»)

Проект «Открытый город» (команда «Хихишники») — кабинет модератора для контролируемого внесения правок на статические сайты с помощью ИИ-агента (**Human-in-the-loop**: `Draft → Confirm → Staging → Review → Live / Rollback`).

## 1. Маршрутизация контекста (читайте только нужное)

Не загружайте весь репозиторий сразу. Выберите строку по типу вашей задачи:

| Тип задачи | Что читать обязательно | Что НЕ нужно читать |
| --- | --- | --- |
| UI, CSS, темы, React-компоненты (`src/`) | [`src/AGENTS.md`](src/AGENTS.md) | `backend/app/services/git_sandbox.py`, `backend/agent/` |
| API, БД, GitSandbox, визуальный компилятор (`backend/app/`) | [`backend/AGENTS.md`](backend/AGENTS.md), [`docs/agents/api-contracts.md`](docs/agents/api-contracts.md) | `src/styles/`, `src/features/projects/` |
| ИИ-агент, промпты, модели, ретраи, `forbidden()` (`backend/agent/`) | [`backend/agent/AGENTS.md`](backend/agent/AGENTS.md), [`docs/agents/decisions.md`](docs/agents/decisions.md) | `src/` |
| Сквозная архитектура, новые фичи, рефакторинг | [`docs/agents/architecture.md`](docs/agents/architecture.md), [`docs/agents/decisions.md`](docs/agents/decisions.md) | `qa/windows/` |
| Тестирование, CI, запуск, деплой на Orange Pi | [`docs/agents/testing.md`](docs/agents/testing.md), [`README.md`](README.md), [`docs/TEAM_START.md`](docs/TEAM_START.md) | `backend/site_seed/` |

Локальные скиллы под повторяющиеся операции лежат в `.agents/skills/`: `commit-and-push`, `verify-suite`, `triage-discord-task`, `sync-docs-and-smoke`, `visual-editor-change`, `theme-and-ui-check`, `merge-team-branch`, `review-pr`, `add-endpoint`, `deploy-opi`. Автоподгружаемые glob-правила — в `.agents/rules/`.

## 2. Карта репозитория

```text
├── AGENTS.md / CLAUDE.md / README.md
├── START.bat / DEPLOY_OPI.bat / start.sh / run.py / deploy_opi.py
├── .agents/
│   ├── rules/          # Glob-правила (backend-invariants, frontend-guidelines, docs-and-git)
│   └── skills/         # Проектные скиллы (commit-and-push, verify-suite, triage-discord-task, sync-docs-and-smoke, visual-editor-change, theme-and-ui-check, merge-team-branch, review-pr, add-endpoint, deploy-opi)
├── docs/
│   ├── TEAM_START.md, TEAM_MVP.md, VISUAL_PICKER.md, CASE_AUDIT.md
│   └── agents/         # architecture.md, api-contracts.md, decisions.md, testing.md
├── src/                # React 19 + TypeScript + Vite (Feature-First)
│   ├── styles/         # theme.css (тёмная + бирюзовая светлая), index.css, app.css, integration.css
│   ├── shared/         # api.ts, previewViewport.ts, blockText.ts, toolHints.ts, hooks/
│   └── features/       # editor/, review/, tasks/, projects/, conversation/
├── backend/            # FastAPI + SQLAlchemy (SQLite) + GitSandbox
│   ├── start_mvp.py, start_gemini.py
│   ├── app/            # moderator.py, routers/, services/, preview_scripts/
│   ├── agent/          # editors.py, cards.py, dialogue.py, blocks.py, tests/
│   ├── site_seed/      # Учебный сайт «Открытый город»
│   └── tests/          # Интеграционные и юнит-тесты (unittest)
└── qa/                 # Сквозные сценарии, smoke.cjs, браузерные проверки
```

## 3. Главные правила работы с Git и репозиторием

1. **Единственная база для новых задач — свежий `main`.** Работайте через короткоживущую ветку и Pull Request; удаляйте ветку после мержа.
2. **Никаких секретов и мусора в Git:** запрещено коммитить `.env`, `.deploy.env`, API-ключи (`LLM_API_KEY`, `GEMINI_API_KEY`), приватные токены `#<token>`, `*.db/*.sqlite`, `dist/`, `node_modules/`, `.venv/`, `.vs/`, `.worktrees/`.
3. **Не ломайте точки входа:** `START.bat`, `DEPLOY_OPI.bat`, `start.sh`, `run.py`, `deploy_opi.py`, `backend/start_mvp.py`, `backend/start_gemini.py` используются командой, CI, QA-скриптами и `systemd` на Orange Pi.
4. **Синхронизация документации:** меняя архитектуру, API-контракт, схему БД или инвариант — обновите соответствующий `AGENTS.md` и `docs/agents/` в том же PR.

## 4. Обязательная проверка перед завершением задачи

- **Фронтенд:** `npm run lint` (0 ошибок) и `npm run build` (`tsc -b && vite build`, код 0).
- **Бэкенд:** из каталога `backend/`:
  - `python -m unittest discover -s tests -p "test_*.py"`
  - `python -m unittest discover -s agent/tests -p "test_*.py"`
- **QA юнит-тесты и превью-скрипты:**
  - `node --test qa/attempt-comparison/compare.test.mjs`
  - `node --test qa/customer-report/logic.mjs`
  - `node --check backend/app/preview_scripts/picker.js` (и `compare.js`, `measure.js`)
- **Лаунчер:** `python run.py --check`
