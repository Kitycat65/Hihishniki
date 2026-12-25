# Контракты API и postMessage-каналов

## 1. Авторизация и заголовки (`backend/app/moderator.py::guard`)

- Все запросы `POST`/`PUT`/`DELETE` и любые запросы к `/api/*` обязаны передавать заголовок `x-mvp: <access_token>`.
- `Host` проверяется против `127.0.0.1:<port>` (плюс опциональные шаблоны `--public-host` / `OPEN_CITY_PUBLIC_HOSTS`).
- `Origin` (если передан) обязан совпадать с `http(s)://<Host>` (для sandboxed preview `/view/*` допускается `Origin: null`).

## 2. Основные REST-эндпоинты

### Кабинет и проекты
- `GET /api/home` — список проектов, режим редактора, примеры заявок, задачи и `archived_tasks`.
- `POST /api/projects/upload` — импорт `.zip`-архива статического сайта (недоступен при `--defense`).
- `GET /api/projects/{project_key}` — метаданные проекта.
- `GET /api/projects/{project_key}/stats` — статистика задач, попыток и откатов.
- `GET /api/projects/{project_key}/journal` — дерево Git-коммитов проекта.
- `GET /api/projects/{project_key}/events` — единая лента событий проекта (Админ + ИИ-агент).
- `GET /api/projects/{project_key}/diff/{commit_hash}` — diff выбранного коммита с текущим `HEAD`.
- `POST /api/projects/{project_key}/assets` — загрузка изображения в проект (`preview_url` возвращается с префиксом `/view/{key}`).
- `DELETE /api/projects/{project_key}/assets?path=<rel_path>` — удаление изображения из проекта с проверкой пути/расширения и коммитом в `GitSandbox` (`404` если файла нет, `422` для не-изображений и path traversal).
- `GET /api/projects/{project_key}/report` — данные отчёта для заказчика по принятым задачам.

### Задачи (`Task` и `Attempt`)
- `POST /api/tasks` — создание задачи (`text`, `project_id`, `request_mode: "free" | "strict"`, `photo`, опционально `acceptance_checks`; в `strict`-режиме явный пустой `acceptance_checks` возвращает `422`).
- `GET /api/tasks/{tid}` — полная карточка задачи, история версий, попытки, диалог, `visual_edits`, `locations`, `scope_clarification`, `scope_extension`.
- `POST /api/tasks/{tid}/archive` — архивация / разархивация (`{ "archived": true | false }`).
- `GET /api/tasks/{tid}/elements?unified=true` — каталог доступных страниц, элементов (включая `context` карточек), изображений и занятий (`lesson.html?id=N`) для `VisualPicker`.
- `POST /api/tasks/{tid}/save` — сохранение черновика карточки (`Fields`, `operation`: `label | color | typo | year | filter | form | visual`, включая `visual` или `visual_edits`; `copies` поддерживаются для `content` и `style`: `background`/`text`/`frame`).
- `POST /api/tasks/{tid}/confirm` — подтверждение границ правки (`human_confirmed = True`, проверка `acceptance_checks`, `approved_targets` для `content`/`style` с `copies`, `parse_form_spec` для `operation="form"`, `forbidden()`).
- `POST /api/tasks/{tid}/edit` — снятие подтверждения для редактирования карточки (`confirmed`/`rejected` → `draft`).
- `POST /api/tasks/{tid}/decline` — окончательная отмена задачи из `draft`, `confirmed`, `review` или `rejected` (`reason` от 3 до 1500 символов). Сохраняет статус `declined` и отклоняет ожидающую приёмки попытку.
- `POST /api/tasks/{tid}/dialogue` — свободный диалог с сохранением `visual_edits` / `visual` / `anchor`. Записи с `off_topic: true` остаются видимыми в истории, исключаются из контекста модели и не меняют карточку.
- `POST /api/tasks/{tid}/clarify` и `POST /api/tasks/{tid}/questions` — уточнение карточки (блокируются `409`, если уже выбран `visual`, `visual_edits` или `anchor`; `/clarify` также проверяет `forbidden()`).
- `POST /api/tasks/{tid}/pick-tool` и `POST /api/tasks/{tid}/block-draft` — подбор инструмента и черновик блока (доступны для любой живой модели `editor.mode != "test"`, advisory).
- `POST /api/tasks/{tid}/return-for-clarification` и `POST /api/tasks/{tid}/clarify-scope` — возврат запрещённой заявки на уточнение (с пояснением отсутствия БД пользователей для T7 и синхронным regex из `cards.py`) и создание новой связанной задачи.
- `GET /api/tasks/{tid}/scope-extension/candidates` и `POST /api/tasks/{tid}/scope-extension/{request|cancel|approve}` — согласование расширения области на дополнительные файлы.
- `POST /api/tasks/{tid}/run` — запуск генерации в staging (проверяет `modes_compatible()`: переключение между живыми моделями разрешено, смешивание с `test` возвращает `409`).
- `POST /api/tasks/{tid}/{aid}/review` — получение проверок (включая автопроверки `signup.html` для `operation="form"`), токена приёмки и превью.
- `POST /api/tasks/{tid}/{aid}/examine` — независимая проверка diff моделью (advisory, работает для любой живой модели через `modes_compatible()`).
- `POST /api/tasks/{tid}/{aid}/accept` — применение staging в `live` (`token`, `reviewed_files`, `marks`).
- `POST /api/tasks/{tid}/{aid}/reject` — отклонение попытки с комментарием.
- `POST /api/tasks/{tid}/rollback/preview` (алиас `/undo`), `rollback/confirm` (алиас `/restore`) и `rollback/undo/{preview|confirm}` — двухшаговый откат и отмена отката.

### Предпросмотр
- `GET /view/{key}/preview/{live|staging}/{owner}/{name:path}?pick=1&compare=1&measure=1` — отдача файлов сайта в sandboxed `iframe`.

## 3. Каналы `window.postMessage` (iframe ↔ React)

- **`channel: 'visual'`** (`src/features/editor/VisualPicker.tsx` ↔ `backend/app/preview_scripts/picker.js`):
  - Родитель → iframe: `{ channel: 'visual', targets?, focus?, moving?, insertOnly?, id, effect, copies, queuedIds, queuedPreview, hoverCopy, free, position, original, wholePage, color, scroll, preview }`, где элемент `queuedPreview` — `{ id, effect, after, layout?, copies?, wholePage? }`.
  - iframe → родитель: `{ channel: 'visual', ready }`, `{ id }`, `{ id, caption }`, `{ id, position, bounds }`, `{ bounds }`, `{ cancel }`, `{ lowContrast }`, `{ contextMenu }`.
- **`channel: 'compare'`** (`src/features/review/PreviewPair.tsx` ↔ `backend/app/preview_scripts/compare.js`):
  - Родитель → iframe: `{ channel: 'compare', action: 'init' | 'highlight' | 'focus' | 'scroll', selectors, next, enabled, right, index, ratio }`.
  - iframe → родитель: `{ channel: 'compare', ratio }`, `{ count }`, `{ navigate }` (переход по внутренней ссылке с сохранением `?compare=1`).
- **Измерения `measure.js`** (`src/features/review/PageCheck.tsx` ↔ `backend/app/preview_scripts/measure.js`, `?measure=1&check=label|color|filter`):
  - iframe → родитель: `{ kind: 'page-check', width, overflow, buttons?: [{ id, href, title, label, color }], lessons?: [{ id, price, title }], filtered?, restored? }`.
