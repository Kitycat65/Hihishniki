---
name: sync-docs-and-smoke
description: Синхронизация деклараций ИИ (AGENTS.md, docs/agents/*) и E2E-селекторов qa/smoke.cjs после добавления фич или изменения UI/API.
---

# Sync Docs & Smoke

Выполняй в том же PR, когда меняются UI-кнопки, маршруты API, инварианты или структура папок:

1. **Посмотри `git diff --name-only origin/main...HEAD`** и сопоставь по таблице:
   - Изменены маршруты/схемы в `backend/app/moderator.py` или `preview_scripts/*.js` → обнови `docs/agents/api-contracts.md` и `backend/AGENTS.md`.
   - Изменены инварианты `forbidden()`, `visual_edits`, `GitSandbox`, ретраи LLM → обнови `backend/AGENTS.md`, `.agents/rules/backend-invariants.md`, `docs/agents/decisions.md`.
   - Добавлен/перенесён компонент UI, поменяны тексты кнопок или навигация в `src/App.tsx` / `TaskBoard.tsx` / `VisualPicker.tsx` → обнови `src/AGENTS.md` и проверь селекторы в `qa/smoke.cjs`!
   - Добавлен новый тестовый файл или скрипт проверки → обнови `AGENTS.md` (раздел 4), `docs/agents/testing.md` и `.github/workflows/ci.yml`.
   - Добавлены новые env-переменные → обнови `backend/.env.example`.
2. **Не раздувай `AGENTS.md`:** записывай только факты и инварианты (1–2 строки на правило), подробности — в `docs/agents/`.
3. **Проверка:** убедись, что в обновлённых документах нет битых относительных ссылок и старых путей (`src/VisualPicker.tsx`, `backend/app/picker.js`, `smoke.cjs`).
