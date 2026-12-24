---
trigger: glob
globs: backend/**/*.py, backend/app/*.js
description: Core backend invariants for FastAPI, SQLite, GitSandbox, visual editor, and agent safety
---

При работе с файлами в `backend/` обязательно соблюдайте правила из `backend/AGENTS.md` и `backend/agent/AGENTS.md`:

- Не удаляйте и не ослабляйте `forbidden()` в `backend/agent/cards.py` (обязательный кейс `T7`).
- Не переносите архивацию из таблицы `ArchivedChat` в колонки `tasks` (обратная совместимость SQLite).
- Правки полей каталога (`Название`, `Дата и место`, `Стоимость`) вносите в `catalog.js`, а подсветку `review_locations` привязывайте к `lesson.html?id=<N>`.
- В `compare.js` не добавляйте `!important` на анимируемые свойства `[data-review-current]` (`outline-color`, `box-shadow`), чтобы не ломать `@keyframes`.
- Перед завершением прогоняйте `cd backend && python -m unittest discover -s tests -p "test_*.py"`.
