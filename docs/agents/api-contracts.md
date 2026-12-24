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
- `GET /api/projects/{project_key}/report` — данные отчёта для заказчика по принятым задачам.

### Задачи (`Task` и `Attempt`)
- `POST /api/tasks` — создание задачи (`text`, `project_id`, `request_mode: "free" | "strict"`, `photo`).
- `GET /api/tasks/{tid}` — полная карточка задачи, история версий, попытки, диалог, `visual_edits`, `locations`.
- `POST /api/tasks/{tid}/archive` — архивация / разархивация (`{ "archived": true | false }`).
- `GET /api/tasks/{tid}/elements?unified=true` — каталог доступных страниц, элементов, изображений и занятий (`lesson.html?id=N`) для `VisualPicker`.
- `POST /api/tasks/{tid}/save` — сохранение черновика карточки (`Fields`, включая `visual` или `visual_edits`).
- `POST /api/tasks/{tid}/confirm` — подтверждение границ правки (`human_confirmed = True`).
- `POST /api/tasks/{tid}/dialogue` / `clarify` / `questions` — уточнение задачи (блокируются `409`, если уже выбран `visual`, `visual_edits` или `anchor`).
- `POST /api/tasks/{tid}/run` — запуск генерации в staging.
- `POST /api/tasks/{tid}/{aid}/review` — получение проверок, токена приёмки и превью.
- `POST /api/tasks/{tid}/{aid}/accept` — применение staging в `live` (`token`, `reviewed_files`, `marks`).
- `POST /api/tasks/{tid}/{aid}/reject` — отклонение попытки с комментарием.
- `POST /api/tasks/{tid}/rollback/preview` и `rollback/confirm` — двухшаговый откат.

### Предпросмотр
- `GET /view/{key}/preview/{live|staging}/{owner}/{name:path}?pick=1&compare=1&measure=1` — отдача файлов сайта в sandboxed `iframe`.

## 3. Каналы `window.postMessage` (iframe ↔ React)

- **`channel: 'visual'`** (`src/features/editor/VisualPicker.tsx` ↔ `backend/app/preview_scripts/picker.js`):
  - Родитель → iframe: выбранный элемент, эффект, цвет, `wholePage`, `original`, `position`, `preview`, `copies`.
  - iframe → родитель: `{ ready }`, `{ select }`, `{ contextMenu }`, `{ inlineEdit }`, `{ dragMove }`, `{ bounds }`, `{ lowContrast }`.
- **`channel: 'compare'`** (`src/features/review/PreviewPair.tsx` ↔ `backend/app/preview_scripts/compare.js`):
  - Родитель → iframe: список селекторов подсветки, активный индекс, синхронный скролл.
  - iframe → родитель: `{ scroll }`, `{ navigate }` (переход по внутренней ссылке с сохранением `?compare=1`), `{ marks }`.
