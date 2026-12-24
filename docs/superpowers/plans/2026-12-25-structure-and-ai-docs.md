# Стандартизация структуры, деклараций ИИ и фикс 4 Critical-багов — План реализации

> **For agentic workers:** Используйте `superpowers:executing-plans` для пошагового выполнения в изолированном worktree `refactor/ai-docs-and-structure`.

**Goal:** Привести репозиторий к чистому Feature-First стандарту, актуализировать всю систему контекста для ИИ-агентов и исправить 4 Critical-бага без регрессий.

**Architecture:** Чистый перенос файлов с обновлением всех импортов (фронт, бэк, QA, CI), удаление мёртвых артефактов, TDD-фиксы для бэкенд/фронтенд багов и многоуровневая документация `AGENTS.md` + `docs/agents/` + `.agents/{rules,skills}/`.

**Tech Stack:** React 19, TypeScript, Vite 8, ESLint 10, Python 3.12+/3.13, FastAPI, SQLAlchemy, GitSandbox.

**Spec:** `docs/superpowers/specs/2026-12-25-structure-and-ai-docs-design.md`

## Global Constraints
- `main` не изменяется; вся работа только в ветке `refactor/ai-docs-and-structure`.
- Совместимость `START.bat`, `DEPLOY_OPI.bat`, `start.sh`, `run.py`, `deploy_opi.py`, `backend/start_mvp.py`, `backend/start_gemini.py` сохраняется.
- Все цвета в CSS/TSX — только через `var(--theme-..., #dark-fallback)` из `src/styles/theme.css`.
- Никаких секретов, `.vs/`, `.env`, `.deploy.env` в Git.

## Review Focus
- Импорты в `qa/` (`compare.test.mjs`, `demo.tsx`, `main.tsx`, `logic.mjs`) после переезда `src/` в `features/` и `styles/`.
- Пути к `preview_scripts/{picker,compare,measure}.js` в `backend/app/moderator.py`.
- Защита `/api/tasks/{tid}/clarify` и `/api/tasks/{tid}/questions` от затирания `visual_edits`.
- Снятие `data-page-frame` при выходе из режима контура всей страницы в `picker.js`.
- Темизация `.folder-marker`, `.request-mode-switch` и `z-index` закрытия `dialog.tasks-drawer` в светлой и тёмной темах.

---

### Task 1: Чистка репозитория, перенос доков в `docs/`, `smoke.cjs` в `qa/` и `preview_scripts/` в `backend/app/`
- [ ] Удалить `.vs/` из индекса Git, добавить `.vs/` и `.worktrees/` в `.gitignore`.
- [ ] Удалить `src/index.html` и убрать неиспользуемый `framer-motion` из `package.json`.
- [ ] Перенести `CASE_AUDIT.md`, `TEAM_MVP.md`, `TEAM_START.md`, `VISUAL_PICKER.md` → `docs/` и обновить ссылки в `README.md`, `docs/*`, `qa/*`.
- [ ] Перенести `smoke.cjs` → `qa/smoke.cjs` и `backend/app/{picker,compare,measure}.js` → `backend/app/preview_scripts/`, обновить `backend/app/moderator.py:1094-1104`.
- [ ] Проверить `npm run build` и `test_mvp` + закоммитить.

### Task 2: Feature-First рефакторинг `src/` и обновление импортов `qa/`
- [ ] Перенести файлы в `src/styles/`, `src/shared/`, `src/shared/hooks/`, `src/features/{editor,review,tasks,projects,conversation}/`.
- [ ] Обновить все относительные импорты в `src/` и в 4 файлах `qa/` (`qa/attempt-comparison/compare.test.mjs`, `qa/conversation-ui/{demo.tsx,main.tsx}`, `qa/customer-report/logic.mjs`).
- [ ] Проверить `npm run lint`, `npm run build` и `node --test qa/attempt-comparison/compare.test.mjs` + закоммитить.

### Task 3: Исправление всех 4 Critical-багов (с тестами)
- [ ] **Backend test (Red → Green):** добавить тест в `backend/tests/test_mvp.py`, проверяющий, что `/clarify` и `/questions` возвращают `409` при наличии `visual_edits` и не стирают сохранённый список правок.
- [ ] Поправить `backend/app/moderator.py` (`/questions` и `/clarify` → `and not current["visual_edits"]`).
- [ ] Поправить `backend/app/preview_scripts/picker.js` (перенести `document.body.removeAttribute('data-page-frame')` в `renderSelection()`).
- [ ] Поправить `src/features/projects/SiteFolders.css` и `src/styles/integration.css` (убрать хардкод оранжевых цветов, перевести на `var(--theme-accent-...)`, добавить `z-index: 1100` на `dialog.tasks-drawer` в `@supports (transition-behavior: allow-discrete)`).
- [ ] Проверить новые тесты, `npm run lint`, `npm run build` + закоммитить.

### Task 4: Полная пересборка ИИ-деклараций, правил и скиллов
- [ ] Переписать корневой `AGENTS.md` (матрица маршрутизации контекста, правила Git, команды проверки, карта структуры) + создать `CLAUDE.md`.
- [ ] Актуализировать `backend/AGENTS.md`, `backend/agent/AGENTS.md`, `src/AGENTS.md`.
- [ ] Наполнить `docs/agents/`: `architecture.md`, `api-contracts.md`, `decisions.md` (ADR-01..ADR-10), `testing.md`.
- [ ] Обновить `.agents/rules/{backend-invariants,frontend-guidelines,docs-and-git}.md`.
- [ ] Создать проектные скиллы `.agents/skills/{review-pr,add-endpoint,deploy-opi}/SKILL.md`.
- [ ] Закоммитить.

### Task 5: Финальная верификация (Verification Before Completion)
- [ ] Запустить свежие полные прогоны: `npm run lint`, `npm run build`, `node --test qa/attempt-comparison/compare.test.mjs`, `backend/tests` (все тесты), `backend/agent/tests` (все тесты), `python run.py --check`.
- [ ] Проверить `git status` на `main` (не тронут) и `git log --stat origin/main..HEAD` в worktree.
