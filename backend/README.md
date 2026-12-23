# Hihishniki Backend — Сервис контролируемых изменений сайта (Notamedia)

Бэкенд на **FastAPI + SQLite + Git** для кейса *«Интеллектуальный агент для внесения изменений на сайт под контролем человека»*.

## Быстрый старт

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

После запуска:
- Панель статуса: `http://127.0.0.1:8000/`
- Swagger UI (все схемы для фронта): `http://127.0.0.1:8000/docs`
- Живое превью учебного сайта: `http://127.0.0.1:8000/preview/live/open-city/index.html`

При первом старте сервер автоматически распаковывает чистую копию учебного сайта *«Открытый город»* из `Кейс_агент.zip`, создаёт проект `open-city` и инициализирует в нём локальный **Git-репозиторий**.

---

## Откат и возврат правки

Маршруты ниже идут после `/api/tasks/{id}`. Для каждого действия сначала покажите человеку `diff` и `rollback_preview_url`. При `has_conflicts: true` подтверждение блокируется. После просмотра отправьте `{"stage_id": "...", "comment": "..."}` с идентификатором последнего предпросмотра. Комментарий необязателен.

| Статус задачи | Действие | Предпросмотр (POST) | Подтверждение (POST) | Новый статус |
| --- | --- | --- | --- | --- |
| `accepted` | Откатить правку | `/rollback/preview` | `/rollback/confirm` | `rolled_back` |
| `rolled_back` | Отменить откат | `/rollback/undo/preview` | `/rollback/undo/confirm` | `accepted` |

Каждое подтверждение создаёт новый коммит в локальном Git. При восстановлении сервер применяет обратные изменения к коммиту отката. Поздние независимые изменения сохраняются. Если сайт изменился после предпросмотра, нужен новый предпросмотр. Исходный хеш остаётся в `attempts[].commit_hash`, а для следующего отката сервер использует новый `active_commit_hash`.

- `GET /api/projects/open-city/journal` показывает цепочку «Принято → Откачено → Откат отменён». Поле `commit_hash` указывает на новый коммит, `reverted_commit` — на отменённый.
- `GET /api/tasks/{id}/audit` возвращает журнал задачи с датами, автором, предпросмотрами и комментариями. События решений — `attempt_accepted`, `task_rolled_back`, `task_rollback_undone`.

Из каталога `backend` запустите проверку HTTP API с временным сайтом и базой данных.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_rollback_api.py -v
```

## Импорт статического сайта и статистика

Откройте `/docs`, выберите **POST /api/projects/upload** и нажмите **Try it out**. Укажите уникальный `slug` латиницей, выберите ZIP в поле `file` и нажмите **Execute**. Поля `name` и `description` необязательны. Ответ содержит `id`, `files`, `head_commit` и `live_preview_url`. Для новой задачи передайте `id` проекта в поле `project_id`.

Из PowerShell можно использовать тот же маршрут.

```powershell
curl.exe --fail-with-body -F "slug=my-demo" -F "name=Мой сайт" -F "file=@C:/path/to/site.zip" http://127.0.0.1:8000/api/projects/upload
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/projects/my-demo/stats'
```

Проект хранится в `storage/projects/<slug>/site/`. Если весь архив лежит в одной внешней папке, сервер убирает этот уровень и сохраняет вложенную структуру. ZIP должен содержать хотя бы одну HTML-страницу. Лимиты составляют 16 МБ для архива, 24 МБ после распаковки и 300 записей. HTML, CSS, JS, JSON и TXT в UTF-8 доступны для правок. Изображения и веб-шрифты доступны в предпросмотре. Сервер отклоняет скрытые пути, ссылки, конфликтующие имена и расширения вне списка статических файлов.

`GET /api/projects/{slug}/stats` возвращает `total_tasks` и числа задач в текущих состояниях `accepted`, `rejected` и `rolled_back`. В `rejected` включены отклонённые попытки, которые ждут доработки, и задачи, отклонённые целиком. `top_rejection_reasons` содержит до пяти самых частых причин из истории отказов. Повторяющиеся причины группируются без учёта регистра и повторных пробелов.

## Архитектура и разделение ролей (Бэкендер 1 / Бэкендер 2)

- **Бэкендер 1 (`app/models.py`, `app/schemas.py`, `app/services/fsm.py`, `app/routers/*`, `app/main.py`)**:
  - БД (`Project`, `Task`, `Attempt`, `AuditLog`), 1-в-1 совместимая с `task_template.json`.
  - Машина состояний (`draft` → `confirmed` → `in_progress` → `review` → `accepted` / `rejected` / `rolled_back` / `declined`) и жёсткий гейт `handover_rule`.
  - Раздача живого превью (`/preview/live/{slug}/...`) и изолированного staging-превью (`/preview/staging/{staging_name}/...`) без кэша для `iframe`.
  - Полный журнал аудита и генерация отчёта для заказчика.
- **Бэкендер 2 (`app/services/agent_bridge.py`, `app/services/git_utils.py`)**:
  - Экспортирует 4 функции: `run_agent`, `apply_attempt`, `preview_rollback`, `confirm_rollback`.
  - Уже подключён OpenAI-совместимый клиент под **Qwen** (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` в `.env`), песочница путей, запрет удаления файлов, построчный `diff` и **двухшаговый откат через `git revert` с предпросмотром результата до подтверждения**.
  - Пока ключ Qwen не прописан, работает встроенный `mock`-режим (и режим `manual`), чтобы фронтенд мог разрабатывать весь интерфейс без блокировок.
