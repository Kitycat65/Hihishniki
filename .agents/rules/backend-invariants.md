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
- В `visual.py` и `moderator.py` поддерживайте `copies` для `content` и `style` (`background`/`text`/`frame`) с обязательной сверкой `approved_targets`.
- В `GitSandbox.delete_asset` / `DELETE /api/projects/{project_key}/assets` разрешайте удаление только tracked-изображений (`.png/.jpg/.jpeg/.gif/.webp/.svg`) с валидацией пути и Git-коммитом.
- В `backend/app/preview_scripts/compare.js` не добавляйте `!important` на анимируемые свойства `[data-review-current]` (`outline-color`, `box-shadow`).
- В `backend/app/preview_scripts/picker.js` обновляйте `data-page-frame` через `toggleAttribute` по `nextQueued`, корректно откатывайте `restoreQueued()` перед `querySelectorAll` и сохраняйте `stayingInline` при inline-вводе.
- Ретраи LLM делайте только в `checked.py::propose_with_retry` (не в `Editor.generate()`), уважая `Retry-After` и транслируя таймауты в `TimeoutError`.
- Перед завершением прогоняйте `node --check backend/app/preview_scripts/*.js`, `cd backend && python -m unittest discover -s tests -p "test_*.py"` и `python -m unittest discover -s agent/tests -p "test_*.py"`.
