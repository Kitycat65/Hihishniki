# Дизайн: стандартизация структуры репозитория, деклараций ИИ и фикс 4 Critical-багов

**Ветка:** `refactor/ai-docs-and-structure` (база: `origin/main` @ `dae6ae3`)
**Статус:** Одобрено к реализации

## 1. Цель и мотивация
Привести репозиторий «Открытый город» к чистому инженерному стандарту после интенсивного хакатонного спринта:
1. Убрать структурный шум из корня, `src/`, `backend/` и Git (кеш `.vs/`, мёртвый `src/index.html`, неиспользуемый `framer-motion`).
2. Разложить фронтенд `src/` по Feature-First структуре (`features/`, `shared/`, `styles/`) и вынести браузерные JS-инжекты бэкенда в `backend/app/preview_scripts/`.
3. Построить современную многоуровневую систему контекста для ИИ-агентов (Antigravity, Codex, Claude Code, Cursor): компактный роутер `AGENTS.md` + `CLAUDE.md`, локальные `AGENTS.md`, базу знаний `docs/agents/` (архитектура, контракты API, ADR, тестирование), glob-правила `.agents/rules/` и локальные скиллы `.agents/skills/`.
4. Исправить 4 Critical-бага, найденных независимым код-ревью в `main`:
   - Залипание `data-page-frame` на `<body>` в `picker.js`.
   - Затирание `visual_edits` через `/api/tasks/{tid}/clarify` и `/questions` в `moderator.py`.
   - Хардкод оранжевых цветов поверх бирюзовой светлой темы в `SiteFolders.css` и `Integration.css`.
   - Проваливание закрывающегося `<dialog.tasks-drawer>` под `<main>` в iOS Safari и Firefox.

## 2. Не-цели и ограничения
- **Никаких изменений на ветке `main`** — вся работа идёт в изолированном worktree на `refactor/ai-docs-and-structure`.
- **100% совместимость точек входа:** `START.bat`, `DEPLOY_OPI.bat`, `start.sh`, `run.py`, `deploy_opi.py`, `backend/start_mvp.py`, `backend/start_gemini.py` остаются на своих местах (не ломают `systemd` на Orange Pi, `package.json` и `qa/`).
- **Никаких секретов в Git** (`.env`, `.deploy.env`, токены `#<token>`, БД).
- Все существующие тесты (`backend/tests`, `backend/agent/tests`, `qa/` unit-тесты, `npm run lint`, `npm run build`) обязаны проходить полностью.

## 3. Рассмотренные подходы
1. **Только ИИ-доки + чистка мусора** — минимальный риск конфликтов, но оставляет 27 файлов плоской кучей в `src/` и JS-инжекты в `backend/app/`.
2. **Полный структурный рефакторинг + ИИ-декларации + фикс 4 Critical-багов (выбран)** — приводит и код, и документацию, и качество к единому чистому стандарту в отдельной ветке.

## 4. Целевая архитектура файлов
- Корень: `AGENTS.md`, `CLAUDE.md`, `README.md`, 1-клик лаунчеры (`START.bat`, `DEPLOY_OPI.bat`, `start.sh`, `run.py`, `deploy_opi.py`), конфиги сборки (`package.json`, `vite.config.ts`, `tsconfig*.json`, `eslint.config.js`, `index.html`).
- `docs/`: `TEAM_START.md`, `TEAM_MVP.md`, `VISUAL_PICKER.md`, `CASE_AUDIT.md`, `agents/{architecture,api-contracts,decisions,testing}.md`, `superpowers/{specs,plans}/`.
- `.agents/`: `rules/{backend-invariants,frontend-guidelines,docs-and-git}.md`, `skills/{review-pr,add-endpoint,deploy-opi}/SKILL.md`.
- `src/`:
  - `styles/{theme,index,app,integration}.css`
  - `shared/{api,previewViewport,blockText,toolHints}.ts`, `shared/hooks/{useDictation,usePastedPhoto}.ts`
  - `features/editor/{VisualPicker.tsx,VisualPicker.css,BlockEditor.tsx,ToolChoice.tsx}`
  - `features/review/{Result.tsx,PreviewPair.tsx,PreviewPair.css,PageCheck.tsx,PageCheck.css,attempt-comparison/}`
  - `features/tasks/{TaskBoard.tsx,FreeChat.tsx,ChatPhoto.tsx,ChatPhoto.css,ClarifyScope.tsx,ClarifyScope.css,scope-extension/}`
  - `features/projects/{ProjectPanel.tsx,SiteFolders.tsx,SiteFolders.css,Journal.tsx,Journal.css,customer-report/}`
  - `features/conversation/`
- `backend/app/preview_scripts/{picker,compare,measure}.js` (обновлён `moderator.py`).
- `qa/smoke.cjs` (перенесён из корня) + обновлённые импорты в `qa/`.
