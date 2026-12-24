# backend/AGENTS.md — Правила и архитектура бэкенда

Стек: **FastAPI**, **SQLAlchemy + SQLite**, **GitSandbox** (локальные изолированные Git-репозитории и staging-клоны).

## 1. Ключевые файлы

- `app/moderator.py` — главный роутер кабинета (`/api/home`, `/api/tasks/*`, `/api/projects/*`, `/view/{key}/preview/*`).
- `app/models.py` — SQLite-схема: `Project`, `Task`, `Attempt`, `AuditLog`, `ArchivedChat`.
- `app/routers/projects.py` — загрузка `.zip`, статистика `/stats`, Git-журнал `/journal`, общая лента `/events`, диффы `/diff/{commit_hash}`, ассеты `/assets`.
- `app/services/visual.py` — парсер элементов HTML/каталога, генерация патчей (`style`, `content`, `image`, `background-image`, `block`, `move`), `review_locations`.
- `app/services/placement.py` — позиционирование элементов (`Слева Xpx, сверху Ypx` и слоты внутри блока).
- `app/services/git_sandbox.py` — песочница, staging, коммиты, выборочный откат (`git revert`) и отмена отката.
- `app/services/chat_plan.py` — детерминированный планировщик визуальных и фото-правок из чата.
- `app/picker.js`, `app/compare.js` — скрипты, инжектируемые только во временные sandbox-превью (`?pick=1`, `?compare=1`), никогда не сохраняются в сайт.

## 2. Архитектурные решения — НЕ ЛОМАТЬ

1. **Схема БД и обратная совместимость**:
   - `AuditLog` привязан к `Task` (`task_id`, nullable) и `Project` (`project_id`), а **не** к `Attempt`.
   - Архивация чатов вынесена в отдельную таблицу **`ArchivedChat(task_id PK FK)`** намеренно — чтобы `Base.metadata.create_all()` безопасно работал на уже существующих SQLite-базах без `ALTER TABLE`. Не переносите её в колонку `tasks`.
2. **Редактирование карточек каталога (`catalog.js`)**:
   - На учебном сайте карточки `index.html` генерируются циклом из `LESSONS` в `catalog.js`.
   - Поля `Название` (`h2`), `Дата и место` (`.meta`) и `Стоимость` (`.price`) редактируются **в первоисточнике `catalog.js`** (а не вставкой дублирующего HTML), чтобы не ломать фильтр «Бесплатно» (`lesson.price === 0`) и синхронно обновлять `lesson.html`.
   - Подсветка `review_locations` для `catalog.js` и `typo` привязывается к конкретному `lesson.html?id=<N>`, чтобы не подсвечивать чужие неизменённые занятия.
3. **Пиксельное перемещение (`placement.py`)**:
   - Свободное перемещение сохраняется в целых пикселях (`Слева Xpx, сверху Ypx`) относительно ближайшего стабильного контейнера (`main` / `header` / `footer`, иначе `body`), без `transform: translate(-@x%,-@y%)`, чтобы элементы не разъезжались при разной ширине окна. Старый `%`-формат сохранён только для совместимости со старыми черновиками.
4. **Точки вставки блоков и картинок (`visual.py`)**:
   - `Elements` выставляет `insert` (в т.ч. через `handle_endtag`) для `h1..h6`, `p`, `div.notice`, `#catalog`, `#lesson` и `footer`. При изменении парсера проверяйте, что на `index.html` остаются валидные точки вставки и проходит `test_visual_static_markup`.
5. **Пульсирующая подсветка (`compare.js`)**:
   - **Не ставьте `!important`** на `outline-color`, `outline-width` и `box-shadow` у `[data-review-current]` — в CSS каскад `!important` заглушает `@keyframes`-анимацию.
   - Внутренние ссылки в `compare.js` перехватываются и шлют `{navigate}` родителю, чтобы оба `iframe` переходили синхронно с сохранением `?compare=1`.
6. **Список правок редактора (`visual_edits`)**:
   - Карточка принимает до 16 правок, привязанных к одной ревизии сайта. `pages` перечисляет страницы для общего фона, цвета текста или контура. Старый флаг `all_pages` сохраняет значение для фоновых правок.
   - `editor_options` возвращает названия и идентификаторы занятий из каталога. Ссылки вида `lesson.html?id=N` позволяют ограничить оформление нужными занятиями в общем шаблоне.
   - Сервер сам вычисляет набор изменённых файлов и подготавливает общий предпросмотр. Приёмка требует `reviewed_files` для всех изменённых файлов.

## 3. Тестирование

```sh
cd backend
python -m unittest discover -s tests -p "test_*.py" -v
```

*(На Windows без Developer Mode тест симлинка `test_symlink` может требовать прав администратора; на Linux в CI проходят все тесты.)*
