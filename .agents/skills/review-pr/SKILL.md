---
name: review-pr
description: Чеклист ревью Pull Request в репозитории «Открытый город» (темы, безопасность, инварианты, тесты, CI).
---

# Ревью PR в «Открытый город»

Выполняйте проверки строго по порядку:

1. **Git и чистота diff:**
   - Нет конфликтов с `origin/main` (`git merge-tree --write-tree origin/main <branch>`).
   - Нет секретов (`.env`, `.deploy.env`, `#<token>`), мусора IDE (`.vs/`), `dist/`, `node_modules/`, `*.db`.
2. **Фронтенд (если затронут `src/`):**
   - Нет хардкод-цветов вне `src/styles/theme.css` (проверить совместимость и с тёмной, и со светлой бирюзовой темой!).
   - Все анимации уважают `prefers-reduced-motion`, `<dialog>` имеет `z-index` для Safari/Firefox.
   - Нет синхронных `setState` внутри `useEffect`.
   - Проверить импорты в `qa/`, если менялись пути модулей.
3. **Бэкенд (если затронут `backend/`):**
   - Сохранены `guard` (`Host`/`Origin`/`x-mvp`), `forbidden()` (T7), `ArchivedChat`, `catalog.js` и защита `visual_edits` в `/dialogue`, `/questions`, `/clarify`.
   - Ретраи LLM не дублируются внутри `Editor.generate()`.
   - Скрипты в `backend/app/preview_scripts/` не ломают `@keyframes` и снимают временные атрибуты при перерисовке.
4. **Свежая верификация (до вердикта):**
   - `npm run lint && npm run build`
   - `node --test qa/attempt-comparison/compare.test.mjs`
   - `cd backend && python -m unittest discover -s tests -p "test_*.py"`
5. **Отчёт:** сначала `Strengths`, затем проблемы строго по серьёзности (`Critical` / `Important` / `Minor` с `file:line`), в конце чёткий вердикт (`Ready` / `With fixes` / `No`).
