---
name: merge-team-branch
description: Безопасный разбор и вливание веток коллег (например frontend_2 или backend/*) в main с проверкой тем, дублей UI, тестов и уборкой влитых веток.
---

# Merge Team Branch

1. **Синхронизация:** `git fetch --all --prune` и просмотр `git log --oneline origin/main..origin/<branch>` + `git diff --stat origin/main...origin/<branch>`.
2. **Быстрый ревью-чек перед мержем:**
   - Нет ли затёртых недавних правок в `src/App.tsx`, `TaskBoard.tsx`, `VisualPicker.tsx`, `moderator.py`?
   - Нет ли жёстких оранжевых hex в CSS, ломающих бирюзовую светлую тему?
   - Нет ли дублирующихся кнопок в шапке и `SiteActionsMenu`?
   - Нет ли случайно попавших `.env`, `*.db`, `.vs/`, `dist/`?
3. **Мерж и верификация:**
   - Вливай на актуальный `main`, прогоняй `verify-suite` (`npm run lint`, `npm run build`, QA-тесты, `backend/tests`).
   - Если влились изменения кнопок/навигации — проверь `qa/smoke.cjs` и `src/AGENTS.md` (скилл `sync-docs-and-smoke`).
4. **Гигиена веток после мержа:**
   - Удали локальную влитую ветку (`git branch -d <branch>`) и одноразовую удалённую ветку фичи (`git push origin --delete <branch>`). Постоянные рабочие ветки коллег (например `frontend_2`) удаляй только по явному согласию.
