---
trigger: glob
globs: backend/**/*.py, backend/app/preview_scripts/*.js
description: Core backend invariants for FastAPI, SQLite, GitSandbox, visual editor, preview scripts, and LLM retries
---

При работе с файлами в `backend/` обязательно соблюдайте правила из `backend/AGENTS.md` и `backend/agent/AGENTS.md`:

- Не удаляйте и не ослабляйте `forbidden()` и общие паттерны `DELETE_PATTERN`/`PUBLISH_PATTERN`/`COMMAND_PATTERN` в `backend/agent/cards.py` (обязательный кейс `T7`, синхронизированы с `clarify_scope.py`). Не используйте слова `удал*` в автогенерируемых `acceptance_checks`.
- Не переносите архивацию из таблицы `ArchivedChat` в колонки `tasks` (обратная совместимость SQLite; сохраняйте `timeout=15` в `database.py`).
- Все живые модели (`tusur`, `gemini`, `local`) разделяют общее хранилище `unified-live` / `defense-live` (`resolve_storage_dir`) и совместимы через `modes_compatible()`; режим `test` всегда остаётся изолированным.
- `Qwen.propose()` делегирует `Ollama.propose()` (без сырого HTML `files` для `visual`, с `BLOCK_LINES`). Все JSON-ответы `Editor.generate()` (включая `CONVERSE_KEYS`) должны содержать только строковые значения (`dict[str, str]`).
- Правки полей каталога (`Название`, `Дата и место`, `Стоимость`) вносите в `catalog.js`, а подсветку `review_locations` привязывайте к `lesson.html?id=<N>` (и `#signup` для `operation="form"`).
- В `/questions` и `/clarify` блокируйте черновик с `visual_edits` (`409`), а в `/dialogue` сохраняйте `visual_edits` / `visual` / `anchor` и исключайте `off_topic`-реплики из контекста модели.
- В `visual.py` и `moderator.py` поддерживайте `copies` для `content` и `style` (`background`/`text`/`frame`) с обязательной сверкой `approved_targets`.
- В `GitSandbox.delete_asset` / `DELETE /api/projects/{project_key}/assets` разрешайте удаление только tracked-изображений (`.png/.jpg/.jpeg/.gif/.webp/.svg`) с валидацией пути и Git-коммитом.
- В `backend/app/preview_scripts/compare.js` не добавляйте `!important` на анимируемые свойства `[data-review-current]` (`outline-color`, `box-shadow`).
- В `backend/app/preview_scripts/picker.js` обновляйте `data-page-frame` через `toggleAttribute` по `nextQueued`, корректно откатывайте `restoreQueued()` перед `querySelectorAll` и сохраняйте `stayingInline` при inline-вводе.
- Ретраи LLM делайте только в `checked.py::propose_with_retry` (не в `Editor.generate()`), уважая `Retry-After` и транслируя таймауты в `TimeoutError`.
- Перед завершением прогоняйте `node --check backend/app/preview_scripts/*.js`, `cd backend && python -m unittest discover -s tests -p "test_*.py"` и `python -m unittest discover -s agent/tests -p "test_*.py"`.
