---
trigger: glob
globs: backend/**/*.py, backend/app/preview_scripts/*.js
description: Core backend invariants for FastAPI, SQLite, GitSandbox, visual editor, preview scripts, and LLM retries
---

При работе с файлами в `backend/` обязательно соблюдайте правила из `backend/AGENTS.md` и `backend/agent/AGENTS.md`:

- Не удаляйте и не ослабляйте `forbidden()` в `backend/agent/cards.py` (обязательный кейс `T7`).
- Не переносите архивацию из таблицы `ArchivedChat` в колонки `tasks` (обратная совместимость SQLite).
- Правки полей каталога (`Название`, `Дата и место`, `Стоимость`) вносите в `catalog.js`, а подсветку `review_locations` привязывайте к `lesson.html?id=<N>`.
- В `/questions` и `/clarify` блокируйте черновик с `visual_edits` (`409`), а в `/dialogue` сохраняйте `visual_edits` / `visual` / `anchor` при продолжении свободного чата.
- В `backend/app/preview_scripts/compare.js` не добавляйте `!important` на анимируемые свойства `[data-review-current]` (`outline-color`, `box-shadow`).
- В `backend/app/preview_scripts/picker.js` снимайте `data-page-frame` в `renderSelection()`.
- Ретраи LLM делайте только в `checked.py::propose_with_retry` (не в `Editor.generate()`), уважая `Retry-After` и транслируя таймауты в `TimeoutError`.
- Перед завершением прогоняйте `cd backend && python -m unittest discover -s tests -p "test_*.py"`.
