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
